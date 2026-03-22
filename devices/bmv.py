"""Victron SmartShunt / BMV device adapter."""

from typing import Any, Dict

from victron_ble.devices.battery_monitor import BatteryMonitor
from victron_ble.exceptions import AdvertisementKeyMismatchError

from .base import DeviceAdapter
from . import register


@register("smartshunt")
class SmartShuntAdapter(DeviceAdapter):
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.key: str = config["key"]
        self.device_type = "smartshunt"
        self._parser = BatteryMonitor(self.key)
        self._smoothed_mins = None

    def on_advertisement(self, ble_device, advertisement_data):
        if ble_device.address.upper() != self.address.upper():
            return

        mfr = advertisement_data.manufacturer_data.get(0x02E1)
        if not mfr or len(mfr) < 8:
            return

        try:
            parsed = self._parser.parse(mfr)
        except (ValueError, KeyError, AdvertisementKeyMismatchError):
            return

        voltage = parsed.get_voltage()
        current = parsed.get_current()
        soc = parsed.get_soc()
        consumed_ah = parsed.get_consumed_ah()
        remaining_mins = parsed.get_remaining_mins()
        temperature = parsed.get_temperature()

        # Smooth remaining minutes
        if remaining_mins is not None:
            if self._smoothed_mins is None:
                self._smoothed_mins = float(remaining_mins)
            else:
                self._smoothed_mins = 0.7 * self._smoothed_mins + 0.3 * remaining_mins
            remaining_mins = round(self._smoothed_mins)

        # Calculate power
        power = None
        if voltage is not None and current is not None:
            power = round(voltage * current, 1)

        self.data = {
            "voltage": voltage,
            "current": current,
            "soc": soc,
            "power": power,
            "remaining_mins": remaining_mins,
            "consumed_ah": consumed_ah,
        }
        if temperature is not None:
            self.data["temperature_c"] = temperature

        self.connected = True
        self._push_update()
