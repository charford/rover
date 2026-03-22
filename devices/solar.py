"""Victron SmartSolar MPPT charge controller adapter."""

from typing import Any, Dict

from victron_ble.devices.solar_charger import SolarCharger
from victron_ble.exceptions import AdvertisementKeyMismatchError

from .base import DeviceAdapter
from . import register


VICTRON_MFR_ID = 0x02E1

CHARGE_STATE_LABELS = {
    0: "Off",
    1: "Low Power",
    2: "Fault",
    3: "Bulk",
    4: "Absorption",
    5: "Float",
    6: "Storage",
    7: "Equalize",
    9: "Inverting",
    11: "Power Supply",
    245: "Starting Up",
    246: "Repeated Absorption",
    247: "Recondition",
    248: "Battery Safe",
    249: "Active",
    252: "External Control",
    255: "Not Available",
}


@register("smartsolar")
class SmartSolarAdapter(DeviceAdapter):
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.key: str = config["key"]
        self.device_type = "smartsolar"
        self._parser = SolarCharger(self.key)

    def on_advertisement(self, ble_device, advertisement_data):
        if ble_device.address.upper() != self.address.upper():
            return

        mfr = advertisement_data.manufacturer_data.get(VICTRON_MFR_ID)
        if not mfr or len(mfr) < 8:
            return

        try:
            parsed = self._parser.parse(mfr)
        except (ValueError, KeyError, AdvertisementKeyMismatchError):
            return

        charge_state = parsed.get_charge_state()
        charger_error = parsed.get_charger_error()

        self.data = {
            "voltage": parsed.get_battery_voltage(),
            "current": parsed.get_battery_charging_current(),
            "solar_w": parsed.get_solar_power(),
            "yield_wh": parsed.get_yield_today(),
            "charge_state": CHARGE_STATE_LABELS.get(
                charge_state.value if charge_state else None,
                "Unknown",
            ),
            "error": charger_error.name.replace("_", " ").title() if charger_error and charger_error.value != 0 else None,
            "external_load": parsed.get_external_device_load(),
        }
        self.connected = True
        self._push_update()
