"""LiTime BLE BMS device adapter — active GATT polling.

Uses the shared GATT coordinator for serial query access.
"""

import asyncio
import struct
import time
from typing import Any, Dict, Optional

from bleak import BleakClient

from . import register
from .base import DeviceAdapter
from .gatt_coordinator import coordinator

# ── LiTime BLE GATT UUIDs ─────────────────────────────────────────────
FFE_SERVICE = "0000ffe0-0000-1000-8000-00805f9b34fb"
FFE1_NOTIFY = "0000ffe1-0000-1000-8000-00805f9b34fb"
FFE2_WRITE  = "0000ffe2-0000-1000-8000-00805f9b34fb"

# ── Command codes ──────────────────────────────────────────────────────
CMD_CHARGE_ON     = 0x0A
CMD_CHARGE_OFF    = 0x0B
CMD_DISCHARGE_ON  = 0x0C
CMD_DISCHARGE_OFF = 0x0D
CMD_QUERY_STATUS  = 0x13

# ── Protection flag bits ───────────────────────────────────────────────
PROTECTION_FLAGS = {
    0x00000004: "Overcharge",
    0x00000020: "Over-discharge",
    0x00000040: "Charge Overcurrent",
    0x00000080: "Discharge Overcurrent",
    0x00000100: "High Temp 1",
    0x00000200: "High Temp 2",
    0x00000400: "Low Temp 1",
    0x00000800: "Low Temp 2",
    0x00004000: "Short Circuit",
}

BATTERY_STATE = {
    0x0000: "Idle",
    0x0001: "Charging",
    0x0002: "Balancing",
    0x0004: "Charge Disabled",
}


def build_command(cmd: int) -> bytes:
    """Build an 8-byte LiTime BMS command frame."""
    checksum = (0x04 + cmd) & 0xFF
    return bytes([0x00, 0x00, 0x04, 0x01, cmd, 0x55, 0xAA, checksum])


def parse_status(data: bytes) -> Optional[dict]:
    """Parse the 104-byte status response from the BMS.

    Returns None if the response is invalid.
    """
    if len(data) < 104:
        return None

    if data[2] != 0x65:
        return None

    voltage_mv = struct.unpack_from('<I', data, 12)[0]
    current_ma = struct.unpack_from('<i', data, 48)[0]
    cell_temp = struct.unpack_from('<h', data, 52)[0]
    mosfet_temp = struct.unpack_from('<h', data, 54)[0]
    remaining_cap = struct.unpack_from('<H', data, 62)[0] * 0.01
    full_cap = struct.unpack_from('<H', data, 64)[0] * 0.01
    protection = struct.unpack_from('<I', data, 76)[0]
    battery_state_raw = struct.unpack_from('<H', data, 88)[0]
    soc = struct.unpack_from('<H', data, 90)[0]
    soh = struct.unpack_from('<H', data, 92)[0]
    cycles = struct.unpack_from('<I', data, 96)[0]

    # Cell voltages (mV each) at offset 16-47, 16x uint16 LE
    cell_voltages = []
    for i in range(16):
        mv = struct.unpack_from('<H', data, 16 + i * 2)[0]
        if mv > 0:
            cell_voltages.append(round(mv / 1000.0, 3))

    voltage = round(voltage_mv / 1000.0, 3)
    current = round(current_ma / 1000.0, 3)
    power = round(voltage * current, 1)

    # Derive display state from actual current (more reliable than BMS state byte)
    if current > 0.01:
        state_str = "Charging"
    elif current < -0.01:
        state_str = "Discharging"
    else:
        state_str = BATTERY_STATE.get(battery_state_raw, f"0x{battery_state_raw:04x}")
    prot_flags = [name for bit, name in PROTECTION_FLAGS.items() if protection & bit]

    return {
        "voltage": voltage,
        "current": current,
        "power": power,
        "soc": soc,
        "soh": soh,
        "remaining_ah": remaining_cap,
        "full_ah": full_cap,
        "cell_temp_c": cell_temp,
        "mosfet_temp_c": mosfet_temp,
        "cell_voltages": cell_voltages,
        "cell_count": len(cell_voltages),
        "cell_min": min(cell_voltages) if cell_voltages else None,
        "cell_max": max(cell_voltages) if cell_voltages else None,
        "cell_delta_mv": round((max(cell_voltages) - min(cell_voltages)) * 1000, 1) if cell_voltages else 0,
        "cycles": cycles,
        "battery_state": state_str,
        "bms_state_raw": f"0x{battery_state_raw:04x}",
        "protection_flags": prot_flags,
        "protection_raw": f"0x{protection:08x}",
        "charging": current > 0.01,
        "discharging": current < -0.01,
        "balancing": battery_state_raw == 0x0002 if len(cell_voltages) > 0 else False,
    }


class LiTimeBattery:
    """Manages a single LiTime battery BLE connection."""

    def __init__(self, address: str, name: str = ""):
        self.address = address
        self.name = name or address
        self.client: Optional[BleakClient] = None
        self.data: dict = {}
        self.connected: bool = False
        self._lock = asyncio.Lock()

    async def connect(self) -> bool:
        """Connect to the battery."""
        if self.client and self.client.is_connected:
            return True

        try:
            self.client = BleakClient(self.address, timeout=15.0)
            await self.client.connect()
            self.connected = self.client.is_connected
            return self.connected
        except Exception as e:
            print(f"[LiTime {self.name}] Connection error: {e}")
            self.connected = False
            return False

    async def disconnect(self):
        """Disconnect from the battery."""
        if self.client:
            try:
                await self.client.disconnect()
            except Exception as e:
                print(f"[LiTime] Disconnect warning: {e}", flush=True)
        self.connected = False

    async def query_status(self) -> Optional[dict]:
        """Query battery status via GATT. Disconnects after query to free BLE adapter."""
        async with self._lock:
            # Always connect fresh to avoid stale connections
            await self.disconnect()

            if not await self.connect():
                return None

            response = []

            def notify_handler(sender, data):
                response.append(data)

            try:
                await self.client.start_notify(FFE1_NOTIFY, notify_handler)
                await self.client.write_gatt_char(FFE2_WRITE, build_command(CMD_QUERY_STATUS))

                # Wait up to 5s for response
                for _ in range(10):
                    await asyncio.sleep(0.5)
                    if response:
                        break

                await self.client.stop_notify(FFE1_NOTIFY)

                if response:
                    parsed = parse_status(response[0])
                    if parsed:
                        self.data = parsed
                        self.connected = True
                        return parsed

                self.connected = False
                return None

            except Exception as e:
                print(f"[LiTime {self.name}] Query error: {e}")
                self.connected = False
                return None
            finally:
                await self.disconnect()


@register("litime")
class LiTimeAdapter(DeviceAdapter):
    """Rover dashboard adapter for LiTime batteries.

    Uses active GATT polling since LiTime batteries don't broadcast
    useful data in BLE advertisements.
    """

    # Class-level state shared across adapter instances
    _batteries: dict[str, "LiTimeBattery"] = {}
    _poll_task: Optional[asyncio.Task] = None
    _all_adapters: list["LiTimeAdapter"] = []
    _poll_interval: int = 30
    _scanner = None  # set by server.py lifespan

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.device_type = "litime"
        self.battery = LiTimeBattery(self.address, self.name)
        LiTimeAdapter._batteries[self.address] = self.battery
        LiTimeAdapter._all_adapters.append(self)

    @classmethod
    async def start_polling(cls):
        """Start the background polling loop for all LiTime batteries."""
        if cls._poll_task is None or cls._poll_task.done():
            cls._poll_task = asyncio.create_task(cls._poll_loop())

    @classmethod
    async def stop_polling(cls):
        """Stop the background polling loop."""
        if cls._poll_task:
            cls._poll_task.cancel()
            try:
                await cls._poll_task
            except asyncio.CancelledError:
                pass
            cls._poll_task = None

        for battery in cls._batteries.values():
            await battery.disconnect()

    @classmethod
    async def _poll_loop(cls):
        """Background task that polls all LiTime batteries via coordinator."""
        print(f"[LiTime] Poll loop starting, {len(cls._batteries)} batteries", flush=True)
        await asyncio.sleep(5)  # wait for startup to settle

        while True:
            try:
                # Query each battery via the GATT coordinator
                for address, battery in cls._batteries.items():
                    async def query_battery(b=battery, addr=address):
                        return await b.query_status()

                    data = await coordinator.query(f"LiTime {address}", query_battery)

                    if data:
                        for adapter in cls._all_adapters:
                            if adapter.address == address:
                                adapter.data = data
                                adapter.connected = True
                                adapter._push_update()
                                break
                    else:
                        for adapter in cls._all_adapters:
                            if adapter.address == address:
                                adapter.connected = False
                                adapter._push_update()
                                break

                    await asyncio.sleep(2)  # stagger between batteries

                await asyncio.sleep(cls._poll_interval)

            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"[LiTime] Poll loop error: {e}", flush=True)
                await asyncio.sleep(10)

    def on_advertisement(self, ble_device, advertisement_data):
        """Handle BLE advertisements — not used for LiTime (active polling instead).

        We keep this to satisfy the abstract base class, but we rely on
        the active GATT polling loop for data.
        """
        pass
