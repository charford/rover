#!/bin/bash
cd "$(dirname "$0")"
source ./venv/bin/activate
# Load .env vars (exec replaces this process, so all vars go to server.py only)
set -a
source .env
set +a

# Pair SmartSolar if PIN is present (one-time setup)
if [ -n "$SSC_PIN" ] && [ -n "$SSC_ADDRESS" ]; then
    echo "[start] Pairing SmartSolar at $SSC_ADDRESS..."
    if python pair_device.py "$SSC_ADDRESS" "$SSC_PIN"; then
        echo "[start] Pairing successful. Removing PIN from .env."
        sed -i '/^SSC_PIN=/d' .env
        unset SSC_PIN
    else
        echo "[start] Pairing failed. Will retry on next start." >&2
    fi
fi

exec python server.py
