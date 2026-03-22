"""Govee H5103 BLE temperature/humidity sensor adapter.

Uses passive BLE advertisement listening (not GATT polling) to read
temperature, humidity, and battery from manufacturer data.

Protocol (company ID 0x0001, 6 bytes — used by H5100/H5103/H5177/H5174):
  Bytes 0-1: Protocol header (0x01, 0x01)
  Byte 2:    Bytes per field (typically 0x03 = 3 bytes)
  Bytes 2-4: Temperature + humidity encoded as 24-bit BE signed int
             temp_c = iTemp / 10000.0
             humidity = (iTemp % 1000) / 10.0
  Byte 5:    Battery percentage

See: https://github.com/wcbonner/GoveeBTTempLogger
"""

from typing import Any, Dict

from . import register
from .base import DeviceAdapter

GOVEE_MANUFACTURER_ID = 0x0001  # Nordic Semiconductor / Govee


def decode_govee_advertisement(manufacturer_data: dict) -> dict:
    """Decode Govee temperature/humidity from BLE advertisement manufacturer data.
    
    Looks for company ID 0x0001 with 6 bytes of data (H5100/H5103/H5177/H5174 format).
    """
    raw = manufacturer_data.get(GOVEE_MANUFACTURER_ID)
    if not raw or len(raw) != 6:
        return None

    # 24-bit big-endian signed temperature+humidity value
    # Data[2..4] = 3 bytes encoding temp and humidity together
    iTemp = raw[2] << 16 | raw[3] << 8 | raw[4]

    # Sign bit at bit 23
    negative = bool(iTemp & 0x800000)
    iTemp &= 0x7FFFFF

    temp_c = iTemp / 10000.0
    if negative:
        temp_c = -temp_c
    temp_f = round(temp_c * 9 / 5 + 32, 2)

    # Humidity from remainder
    humidity = (iTemp % 1000) / 10.0

    # Battery percentage
    battery = raw[5]

    return {
        "temp_c": round(temp_c, 2),
        "temp_f": temp_f,
        "humidity": round(humidity, 1),
        "battery_pct": battery,
    }


@register("govee")
class GoveeAdapter(DeviceAdapter):
    """Rover dashboard adapter for Govee H5103 BLE thermometer/hygrometer.

    Uses passive BLE advertisement listening — no GATT connection needed.
    Data updates in real-time as the device broadcasts.
    """

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.device_type = "govee"
        self.name = config.get("name", "Govee H5103")
        self.address = config["address"].upper()
        self.data: Dict[str, Any] = {}
        self.connected = False

    def on_advertisement(self, ble_device, advertisement_data):
        """Handle incoming BLE advertisement — decode temp/humidity/battery."""
        if ble_device.address.upper() != self.address:
            return

        mfr = advertisement_data.manufacturer_data
        decoded = decode_govee_advertisement(mfr)
        if decoded:
            self.data = decoded
            self.connected = True
            self._push_update()
