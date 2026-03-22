"""Tests for SmartSolar adapter."""

import struct
import unittest
from unittest.mock import MagicMock, patch

from devices.solar import SmartSolarAdapter, VICTRON_MFR_ID, CHARGE_STATE_LABELS


class TestSmartSolarAdapter(unittest.TestCase):
    def setUp(self):
        self.config = {
            "address": "F1:CF:CB:98:0E:AD",
            "key": "00000000000000000000000000000000",  # placeholder key for testing
            "name": "SmartSolar MPPT",
        }
        self.adapter = SmartSolarAdapter(self.config)

    def test_init_sets_device_type(self):
        self.assertEqual(self.adapter.device_type, "smartsolar")

    def test_init_sets_key(self):
        self.assertEqual(self.adapter.key, self.config["key"])

    def test_init_creates_parser(self):
        from victron_ble.devices.solar_charger import SolarCharger
        self.assertIsInstance(self.adapter._parser, SolarCharger)

    def test_on_advertisement_ignores_wrong_address(self):
        ble_device = MagicMock()
        ble_device.address = "AA:BB:CC:DD:EE:FF"
        adv_data = MagicMock()
        adv_data.manufacturer_data = {}

        self.adapter.on_advertisement(ble_device, adv_data)
        self.assertEqual(self.adapter.data, {})

    def test_on_advertisement_handles_any_record_type(self):
        ble_device = MagicMock()
        ble_device.address = "F1:CF:CB:98:0E:AD"
        adv_data = MagicMock()
        # SmartSolar may send record type 0x10, 0x02, or others
        # We try to parse any record from our address
        adv_data.manufacturer_data = {
            VICTRON_MFR_ID: bytes([0x10, 0, 0, 0, 0, 0, 0, 0])
        }

        # Will fail to parse but shouldn't crash
        self.adapter.on_advertisement(ble_device, adv_data)
        self.assertFalse(self.adapter.connected)

    def test_on_advertisement_ignores_short_data(self):
        ble_device = MagicMock()
        ble_device.address = "F1:CF:CB:98:0E:AD"
        adv_data = MagicMock()
        adv_data.manufacturer_data = {
            VICTRON_MFR_ID: bytes([0x11, 0, 0])  # too short
        }

        self.adapter.on_advertisement(ble_device, adv_data)
        self.assertEqual(self.adapter.data, {})

    def test_on_advertisement_ignores_no_mfr_data(self):
        ble_device = MagicMock()
        ble_device.address = "F1:CF:CB:98:0E:AD"
        adv_data = MagicMock()
        adv_data.manufacturer_data = {}

        self.adapter.on_advertisement(ble_device, adv_data)
        self.assertEqual(self.adapter.data, {})

    def test_on_advertisement_handles_parse_error(self):
        ble_device = MagicMock()
        ble_device.address = "F1:CF:CB:98:0E:AD"
        adv_data = MagicMock()
        adv_data.manufacturer_data = {
            VICTRON_MFR_ID: bytes([0x11, 0, 0, 0, 0, 0, 0, 0])
        }

        # Parser will fail on invalid data, adapter should handle gracefully
        self.adapter.on_advertisement(ble_device, adv_data)
        self.assertFalse(self.adapter.connected)

    @patch.object(SmartSolarAdapter, '_push_update')
    def test_on_advertisement_updates_data(self, mock_push):
        ble_device = MagicMock()
        ble_device.address = "F1:CF:CB:98:0E:AD"
        adv_data = MagicMock()

        # Build valid encrypted advertisement for the parser
        key = bytes.fromhex(self.config["key"])

        # Solar data format: device_state(8) + charger_error(8) + battery_voltage(16) +
        # battery_charging_current(16) + yield_today(16) + solar_power(16) + external_load(8)
        decrypted = bytearray(11)
        decrypted[0] = 3  # Bulk charge state
        decrypted[1] = 0  # No error
        struct.pack_into("<h", decrypted, 2, 2750)  # voltage: 27.50V
        struct.pack_into("<h", decrypted, 4, 150)   # current: 15.0A
        struct.pack_into("<H", decrypted, 6, 500)   # yield: 5.00 kWh = 5000 Wh
        struct.pack_into("<H", decrypted, 8, 350)   # power: 350W
        decrypted[10] = 5  # external load: 0.5A

        # Build full advertisement with encryption
        from Crypto.Cipher import AES
        from Crypto.Util import Counter
        from Crypto.Util.Padding import pad

        iv = 12345
        ctr = Counter.new(128, initial_value=iv, little_endian=True, allow_wraparound=True)
        cipher = AES.new(key, AES.MODE_CTR, counter=ctr)
        encrypted = cipher.encrypt(pad(bytes(decrypted), 16))

        # Build manufacturer data: record_type + 4 reserved + iv(2) + key_check(1) + encrypted
        mfr = bytes([0x11, 0, 0, 0, 0])
        mfr += struct.pack("<H", iv)
        mfr += bytes([key[0]])
        mfr += encrypted

        adv_data.manufacturer_data = {VICTRON_MFR_ID: mfr}

        self.adapter.on_advertisement(ble_device, adv_data)

        self.assertTrue(self.adapter.connected)
        self.assertEqual(self.adapter.data["charge_state"], "Bulk")
        self.assertEqual(self.adapter.data["error"], None)
        self.assertAlmostEqual(self.adapter.data["voltage"], 27.50, places=1)
        mock_push.assert_called_once()


class TestChargeStateLabels(unittest.TestCase):
    def test_known_states(self):
        self.assertEqual(CHARGE_STATE_LABELS[0], "Off")
        self.assertEqual(CHARGE_STATE_LABELS[3], "Bulk")
        self.assertEqual(CHARGE_STATE_LABELS[4], "Absorption")
        self.assertEqual(CHARGE_STATE_LABELS[5], "Float")

    def test_fault_state(self):
        self.assertEqual(CHARGE_STATE_LABELS[2], "Fault")


if __name__ == "__main__":
    unittest.main()
