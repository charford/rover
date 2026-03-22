#!/usr/bin/env python3
"""BLE pairing script for Victron devices using bluetoothctl."""

import re
import subprocess
import sys
import time

_MAC_RE = re.compile(r"^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")


def pair_device(mac_address: str, pin: str) -> bool:
    """Pair with a BLE device using bluetoothctl.

    Args:
        mac_address: MAC address in XX:XX:XX:XX:XX:XX format
        pin: Numeric PIN for pairing

    Returns:
        True if pairing succeeded, False otherwise.
    """
    commands = [
        f"pair {mac_address}",
        pin,
        f"trust {mac_address}",
        f"connect {mac_address}",
        "quit",
    ]

    try:
        proc = subprocess.Popen(
            ["/usr/bin/bluetoothctl"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

        input_str = "\n".join(commands) + "\n"
        stdout, _ = proc.communicate(input=input_str, timeout=30)

        success = "Pairing successful" in stdout or proc.returncode == 0
        if not success:
            print(f"[pair] Output:\n{stdout}", file=sys.stderr)
        return success

    except subprocess.TimeoutExpired:
        proc.kill()
        print("[pair] Timed out waiting for bluetoothctl", file=sys.stderr)
        return False
    except FileNotFoundError:
        print("[pair] bluetoothctl not found. Install bluez.", file=sys.stderr)
        return False


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <MAC_ADDRESS> <PIN>", file=sys.stderr)
        sys.exit(1)

    mac = sys.argv[1]
    pin = sys.argv[2]

    if not _MAC_RE.match(mac):
        print(f"[pair] Invalid MAC address format: {mac}", file=sys.stderr)
        sys.exit(1)
    if not pin.isdigit():
        print(f"[pair] PIN must be numeric: {pin}", file=sys.stderr)
        sys.exit(1)

    print(f"[pair] Pairing with {mac}...")
    if pair_device(mac, pin):
        print("[pair] Success.")
        sys.exit(0)
    else:
        print("[pair] Failed.", file=sys.stderr)
        sys.exit(1)
