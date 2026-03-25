# 🛰️ Rover — Off-Grid Solar Dashboard

A real-time dashboard for monitoring Victron Energy and LiTime battery systems over BLE. Built for off-grid setups running on a Raspberry Pi.

![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.135-green)
![BLE](https://img.shields.io/badge/BLE-5.0-orange)

## Features

- **Real-time monitoring** via WebSocket — battery voltage, current, SOC, solar yield
- **Victron SmartShunt** (2000A) and **SmartSolar MPPT** support via `victron-ble`
- **LiTime LiFePO4 BMS** support via direct BLE GATT polling
- **Govee H5103** temperature/humidity sensor via passive BLE advertisements
- **Historical trends** with configurable retention and gzip rollover
- **Derived metrics**: solar efficiency %, C-rate, autonomy estimate, pack imbalance
- **Responsive dashboard** — works on phone/tablet/desktop with dark sci-fi theme
- **Installable as a home screen app** — Add to Home Screen on iOS/Android for a full-screen, app-like experience (no browser chrome)

## Hardware Requirements

- Raspberry Pi (tested on Pi 4) with Bluetooth
- Victron SmartShunt 2000A with BLE encryption key
- Victron SmartSolar MPPT 100/50 (or similar) with BLE encryption key
- (Optional) LiTime 24V 100Ah LiFePO4 batteries with BLE BMS
- (Optional) Govee H5103 (or H5100/H5177/H5174) BLE temperature/humidity sensor

## Metrics & Readings

### Battery

| Metric | Description |
|---|---|
| **Voltage** | Pack voltage (nominal ~26–28V for 24V LiFePO4) |
| **Current** | Charge (+) or discharge (−) rate in amps |
| **SOC** | State of charge — percentage of remaining capacity |
| **Power** | Instantaneous power in watts (voltage × current) |
| **Remaining** | Estimated time until empty at current draw (minutes) |
| **C-rate** | Charge/discharge rate relative to total capacity. 1C = full charge or discharge in 1 hour. e.g. 0.5C discharge = 105A from a 210Ah pack |
| **Autonomy** | Estimated hours remaining at the rolling average consumption rate — more stable than the raw "remaining minutes" from the SmartShunt |
| **Cell Balance** | Average/min/max voltage difference between cells. <20mV = excellent |

### Solar

| Metric | Description |
|---|---|
| **Solar Watts** | Current panel output in watts |
| **Solar Efficiency** | Current output as a percentage of your array's max capacity (configurable via `SSC_MAX_WATTS`) |
| **Daily Yield** | Total energy produced today (watt-hours) |

### Environment (Govee sensor, optional)

| Metric | Description |
|---|---|
| **Temperature** | Indoor temperature in °C/°F |
| **Humidity** | Indoor relative humidity (%) |

## Quick Start

```bash
# Clone the repo
git clone https://github.com/charford/rover.git
cd rover

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure — copy the example and fill in your BLE keys
cp .env.example .env
vim .env  # edit with your device addresses and encryption keys

# Run
./start.sh
```

The dashboard will be available at `http://<pi-ip>:8080`.

## Configuration

Copy `.env.example` to `.env` and fill in your values:

| Variable | Description |
|---|---|
| `BMV_ADDRESS` | SmartShunt BLE MAC address |
| `BMV_KEY` | SmartShunt encryption key (from VictronConnect app) |
| `SSC_ADDRESS` | SmartSolar BLE MAC address |
| `SSC_KEY` | SmartSolar encryption key |
| `SSC_MAX_WATTS` | Max solar panel wattage (default: 1200) |
| `LITIME_ADDRESSES` | Comma-separated LiTime battery MAC addresses |
| `BATTERY_CAPACITY_AH` | Total battery capacity in Ah (default: 210) |
| `NUM_BATTERIES` | Number of batteries in parallel (default: 2) |
| `GOVEE_ADDRESS` | (Optional) Govee sensor BLE MAC address |
| `HISTORY_RETENTION_DAYS` | Days to keep history files (default: 30) |
| `MAX_BATTERY_V` | Upper voltage sanity limit (default: 35) |
| `MIN_BATTERY_V` | Lower voltage sanity limit (default: 20) |
| `MAX_BATTERY_A` | Max current sanity limit (default: 500) |

### Getting BLE Encryption Keys

1. Install [VictronConnect](https://www.victronenergy.com/victronconnect) on your phone
2. Connect to your device via Bluetooth
3. Go to Settings → Product Info → copy the encryption key
4. Find the MAC address in the BLE scan or VictronConnect device list

### LiTime Batteries

LiTime batteries use a BEKEN BLE chip (not standard JBD protocol). No encryption key needed — just the BLE MAC address. Find it with:

```bash
bluetoothctl scan on  # look for "L-24100..." devices
```

## CLI Terminal Dashboard

The `cli/` directory contains a terminal-based dashboard built with [Ink](https://github.com/vadimdemedes/ink) (React for the terminal). It connects to the same WebSocket backend as the web dashboard and renders in your terminal.

### Features

- **Live page** — real-time gauges for battery voltage, current, SOC, solar watts, and environment
- **Trends page** — sparkline charts for historical data
- Keyboard navigation: `l` for Live, `t` for Trends, `q` to quit

### Usage

```bash
cd cli
npm install
npm run build
npm start          # connects to ws://localhost:8080/ws by default
```

Or link it as a global command:

```bash
cd cli
npm link
rover              # run from anywhere
```

## Architecture

```
rover/
├── cli/                   # Terminal dashboard (Ink/React/TypeScript)
│   ├── src/
│   │   ├── index.tsx      # Entry point, WebSocket connection, page router
│   │   ├── components/    # Gauge, MetricPanel, Panel, StatRow, StatusHeader
│   │   ├── pages/         # LivePage, TrendsPage
│   │   └── utils/         # charts.ts, table.ts
│   ├── package.json
│   └── tsconfig.json
├── server.py              # FastAPI app with WebSocket, lifespan management
├── devices/
│   ├── __init__.py        # Adapter registry (decorator-based)
│   ├── base.py            # Abstract DeviceAdapter base class
│   ├── bmv.py             # Victron SmartShunt adapter
│   ├── solar.py           # Victron SmartSolar adapter
│   ├── litime.py          # LiTime BMS adapter (active GATT polling)
│   ├── crypto.py          # Shared BLE decryption (AES-CTR)
│   ├── gatt_coordinator.py # Shared BLE GATT access coordinator
│   ├── metrics.py         # Derived metrics engine (Tier 1)
│   └── storage.py         # Historical data storage (JSONL + gzip)
├── static/
│   ├── index.html         # Dashboard UI (vanilla JS, no frameworks)
│   ├── manifest.json      # Web app manifest (installable home screen app)
│   ├── icon-192.png       # App icon (192×192)
│   ├── icon-512.png       # App icon (512×512)
│   └── favicon.png        # Browser tab icon (32×32)
├── tests/                 # Pytest test suite
├── pair_device.py         # BLE pairing helper (bluetoothctl)
├── start.sh               # Startup script
├── requirements.txt       # Pinned dependencies (pip freeze)
└── .env.example           # Config template (copy to .env)
```

## Security Notes

⚠️ **This dashboard has no authentication.** It's designed for use on a trusted local network (home Wi-Fi / Starlink). Do **not** expose port 8080 to the public internet without adding authentication (e.g., reverse proxy with basic auth, VPN, or Tailscale).

BLE encryption keys are stored in `.env` which is gitignored. Keep them secret — they allow full read/write access to your Victron devices.

## Installing as a Home Screen App

The dashboard is configured to work as a standalone app when added to your home screen (iOS and Android). It launches full-screen without browser chrome.

- **iOS:** Open the dashboard in Safari → tap Share → "Add to Home Screen"
- **Android:** Open in Chrome → tap Menu → "Add to Home Screen" or "Install App"

## API Endpoints

| Endpoint | Description |
|---|---|
| `GET /` | Dashboard UI |
| `GET /api/history?days=7` | Daily summaries (min/max/avg voltage, SOC, etc.) |
| `GET /api/history/today?max_points=500` | Today's raw samples (downsampled) |
| `GET /api/metrics` | Derived metrics (solar efficiency, C-rate, autonomy) |
| `WS /ws` | Real-time WebSocket updates |

## Running as a Service

```bash
# systemd unit (optional)
sudo cp rover.service /etc/systemd/system/
sudo systemctl enable --now rover
```

## License

MIT
