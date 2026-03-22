"""Rover - Spacecraft Systems Dashboard server."""

import asyncio
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from bleak import BleakScanner
from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect, Depends, HTTPException, status
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import APIKeyHeader
from starlette.websockets import WebSocketState

from devices import get_adapter
from devices.storage import HistoryStore
from devices.metrics import MetricsEngine
import devices.bmv  # noqa: register adapter
import devices.solar  # noqa: register adapter
import devices.litime  # noqa: register adapter
import devices.govee  # noqa: register adapter

# ── Config ──────────────────────────────────────────────────────────────

LITIME_ADDRESSES = [
    a.strip()
    for a in os.environ.get("LITIME_ADDRESSES", "").split(",")
    if a.strip()
]

DEVICES_CONFIG = {
    "smartshunt": {
        "address": os.environ.get("BMV_ADDRESS", ""),
        "key": os.environ.get("BMV_KEY", ""),
        "name": "SmartShunt 2000A",
    },
    "smartsolar": {
        "address": os.environ.get("SSC_ADDRESS", ""),
        "key": os.environ.get("SSC_KEY", ""),
        "name": "SmartSolar MPPT",
    },
}

# Add LiTime battery configs from LITIME_ADDRESSES
for i, addr in enumerate(LITIME_ADDRESSES):
    DEVICES_CONFIG[f"litime_{i}"] = {
        "type": "litime",
        "address": addr,
        "name": f"LiTime Battery {i + 1}",
    }

# Add Govee sensor if configured
GOVEE_ADDRESS = os.environ.get("GOVEE_ADDRESS", "")
if GOVEE_ADDRESS:
    DEVICES_CONFIG["govee"] = {
        "type": "govee",
        "address": GOVEE_ADDRESS,
        "name": "Govee H5103",
        "poll_interval": 30,
    }

# ── API Auth ───────────────────────────────────────────────────────────

API_KEY = os.environ.get("API_KEY", "")
_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def require_api_key(api_key: str = Depends(_api_key_header)):
    """Require X-API-Key header on API routes. Skipped if API_KEY is not set."""
    if not API_KEY:
        return  # no key configured — open access
    if api_key != API_KEY:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing API key")


# ── Shared state ────────────────────────────────────────────────────────

clients: set = set()
device_states: dict = {}
_adapters: list = []
_loop: asyncio.AbstractEventLoop = None
history_store = HistoryStore()
metrics_engine = MetricsEngine()


async def broadcast(message: dict):
    """Send a message to all connected WebSocket clients."""
    dead = []
    for ws in clients:
        try:
            await ws.send_json(message)
        except (RuntimeError, ConnectionError, WebSocketDisconnect):
            dead.append(ws)
    for ws in dead:
        clients.discard(ws)


def on_device_update(device_type: str, name: str, state: dict):
    """Called by device adapters when data updates (may be from another thread)."""
    device_states[name] = state
    history_store.add_sample(time.time(), state)
    if _loop:
        asyncio.run_coroutine_threadsafe(
            broadcast({"type": "update", "device": name, "state": state}),
            _loop,
        )


def _on_ble_advertisement(ble_device, advertisement_data):
    """Shared BLE callback that dispatches to all adapters."""
    for adapter in _adapters:
        adapter.on_advertisement(ble_device, advertisement_data)


# ── App with lifespan ──────────────────────────────────────────────────

async def _periodic_rollover():
    """Background task: attempt gzip rollover once per hour."""
    while True:
        await asyncio.sleep(3600)  # every hour
        try:
            history_store.rollover()
        except Exception as e:
            print(f"[Rover] Rollover failed: {e}", flush=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _loop, _adapters
    _loop = asyncio.get_running_loop()

    for device_type, config in DEVICES_CONFIG.items():
        adapter_type = config.get("type", device_type)
        if adapter_type not in ("litime", "govee") and not config.get("key"):
            print(f"[Rover] Skipping {device_type}: missing required config", flush=True)
            continue
        try:
            adapter_cls = get_adapter(adapter_type)
            adapter = adapter_cls(config)
            adapter.set_update_callback(on_device_update)
            _adapters.append(adapter)
            print(f"[Rover] Registered {device_type} adapter for {config['name']}", flush=True)
        except Exception as e:
            print(f"[Rover] Failed to register {device_type}: {e}", flush=True)

    # Start shared BLE scanner for passive devices (BMV, SmartSolar, Govee)
    # Note: Scanner is paused during LiTime GATT connections via coordinator
    scanner = None
    passive_adapters = [a for a in _adapters if a.device_type != "litime"]
    has_gatt_adapters = bool([a for a in _adapters if a.device_type == "litime"])
    if passive_adapters or has_gatt_adapters:
        scanner = BleakScanner(detection_callback=_on_ble_advertisement)
        await scanner.start()
        print(f"[Rover] BLE scanner started", flush=True)

    # Start GATT coordinator for LiTime polling (Govee uses passive listening)
    litime_adapters = [a for a in _adapters if a.device_type == "litime"]
    if litime_adapters:
        from devices.litime import LiTimeAdapter
        from devices.gatt_coordinator import coordinator
        coordinator.set_scanner(scanner)
        await coordinator.start()
        await LiTimeAdapter.start_polling()
        print(f"[Rover] LiTime polling started for {len(litime_adapters)} battery(ies)", flush=True)

    # Start periodic rollover task (gzip yesterday's file)
    rollover_task = asyncio.create_task(_periodic_rollover())

    yield

    # Shutdown
    rollover_task.cancel()
    try:
        await rollover_task
    except asyncio.CancelledError:
        pass
    if litime_adapters:
        from devices.litime import LiTimeAdapter
        await LiTimeAdapter.stop_polling()
    # Stop GATT coordinator (LiTime only)
    if litime_adapters:
        from devices.gatt_coordinator import coordinator
        await coordinator.stop()
    if scanner:
        await scanner.stop()


app = FastAPI(title="Rover", lifespan=lifespan)

STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


SOLAR_MAX_WATTS = int(os.environ.get("SSC_MAX_WATTS", "1200"))


@app.get("/")
async def index():
    html_path = STATIC_DIR / "index.html"
    html = html_path.read_text()
    # Inject solar config before closing </head>
    config_script = f'<script>window.SOLAR_MAX_WATTS = {SOLAR_MAX_WATTS}; window.API_KEY = {repr(API_KEY)};</script>'
    html = html.replace("</head>", config_script + "\n</head>")
    return HTMLResponse(html)


@app.get("/api/history", dependencies=[Depends(require_api_key)])
async def api_history(days: int = Query(default=7, ge=1, le=365)):
    """Return aggregated daily summaries for the last N days."""
    return history_store.get_daily_summaries(days)


@app.get("/api/history/today", dependencies=[Depends(require_api_key)])
async def api_history_today(max_points: int = Query(default=500, ge=50, le=2000)):
    """Return samples for today, downsampled to max_points.

    Preserves all per-device samples (LiTime, Govee, etc.) during downsampling.
    """
    samples = history_store.get_today_samples()
    if len(samples) <= max_points:
        return samples

    # Separate per-device samples (non-BMV/non-Solar) from main stream
    main_srcs = {"SmartShunt 2000A", "SmartSolar MPPT"}
    device_indices = {i for i, s in enumerate(samples) if s.get("src") not in main_srcs}
    device_samples = [samples[i] for i in device_indices]
    main_samples = [s for i, s in enumerate(samples) if i not in device_indices]

    # Downsample main stream to make room for device samples
    main_budget = max_points - len(device_samples)
    if main_budget > 0 and len(main_samples) > main_budget:
        step = len(main_samples) / main_budget
        main_downsampled = [main_samples[int(i * step)] for i in range(main_budget)]
    else:
        main_downsampled = main_samples[:main_budget] if main_budget > 0 else []
    
    result = main_downsampled + device_samples
    result.sort(key=lambda s: s.get("ts", 0))
    return result


@app.get("/api/metrics", dependencies=[Depends(require_api_key)])
async def api_metrics():
    """Return computed Tier 1 metrics from current device states."""
    smartshunt = None
    smartsolar = None
    litime_batteries = []

    for name, state in device_states.items():
        dtype = state.get("device_type", "")
        if dtype == "smartshunt":
            smartshunt = state
        elif dtype == "smartsolar":
            smartsolar = state
        elif dtype == "litime":
            litime_batteries.append(state)

    metrics = metrics_engine.compute(smartshunt, smartsolar, litime_batteries)
    return metrics


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    # Authenticate: accept API key via query param (?key=xxx) or X-API-Key header
    if API_KEY:
        key = ws.query_params.get("key") or ws.headers.get("x-api-key")
        if key != API_KEY:
            await ws.close(code=4001)
            return
    await ws.accept()
    clients.add(ws)

    # Send current state immediately
    for name, state in device_states.items():
        await ws.send_json({"type": "update", "device": name, "state": state})

    try:
        while True:
            msg = await ws.receive_text()
            # Ignore client messages — WebSocket is server-push only
            # Log unexpected messages for debugging
            if msg and msg.strip():
                print(f"[Rover] Ignored WebSocket message: {msg[:100]}", flush=True)
    except WebSocketDisconnect:
        clients.discard(ws)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)
