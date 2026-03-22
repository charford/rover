"""Tests for shared BLE crypto utilities."""

import struct
import unittest

from devices.crypto import _read_bits, _to_signed, decrypt


class TestReadBits(unittest.TestCase):
    def test_read_single_bit_set(self):
        data = bytes([0b00000001])
        self.assertEqual(_read_bits(data, 0, 1), 1)

    def test_read_single_bit_clear(self):
        data = bytes([0b00000000])
        self.assertEqual(_read_bits(data, 0, 1), 0)

    def test_read_multiple_bits(self):
        data = bytes([0b10110000])  # bit pattern: bit0=0, bit1=0, bit2=0, bit3=0, bit4=1, bit5=1, bit6=0, bit7=1
        # Reading 4 bits starting at bit 4: bits 4,5,6,7 = 1,1,0,1
        # Result built LSB-first: value = 1 + 2 + 0 + 8 = 0b1011 = 11
        self.assertEqual(_read_bits(data, 4, 4), 0b1011)

    def test_read_across_byte_boundary(self):
        # 0b11110000 0b00001111 = bytes [0xF0, 0x0F]
        data = bytes([0xF0, 0x0F])
        # Reading 8 bits starting at bit 4 should give 0xFF
        self.assertEqual(_read_bits(data, 4, 8), 0xFF)

    def test_read_past_end_returns_partial(self):
        data = bytes([0xFF])
        # Reading 16 bits from 1-byte data at offset 0
        result = _read_bits(data, 0, 16)
        self.assertEqual(result, 0xFF)  # Only first byte available


class TestToSigned(unittest.TestCase):
    def test_positive_8bit(self):
        self.assertEqual(_to_signed(5, 8), 5)

    def test_negative_8bit(self):
        # 0x80 = 128, which is -128 in signed 8-bit
        self.assertEqual(_to_signed(0x80, 8), -128)

    def test_negative_16bit(self):
        # 0x8000 = 32768, which is -32768 in signed 16-bit
        self.assertEqual(_to_signed(0x8000, 16), -32768)

    def test_max_positive_16bit(self):
        self.assertEqual(_to_signed(0x7FFF, 16), 32767)

    def test_zero(self):
        self.assertEqual(_to_signed(0, 16), 0)

    def test_22bit_negative(self):
        # 0x200000 in 22-bit = -2097152
        self.assertEqual(_to_signed(0x200000, 22), -2097152)


class TestDecrypt(unittest.TestCase):
    def test_key_mismatch_raises(self):
        # Build a fake advertisement with wrong first encrypted byte
        key_hex = "aabb" + "cc" * 14  # key[0] = 0xAA
        # data format: [0-4: header, 5-6: iv, 7: key check, 8+: encrypted]
        data = bytes([0x10, 0, 0, 0, 0])  # header
        data += struct.pack("<H", 12345)  # iv
        data += bytes([0xBB])  # wrong key[0]
        data += bytes([0x00] * 16)  # encrypted payload

        with self.assertRaises(ValueError) as ctx:
            decrypt(data, key_hex)
        self.assertIn("Key mismatch", str(ctx.exception))

    def test_decrypt_produces_output(self):
        # Use a known key and build valid input
        key_hex = "aa" + "bb" * 15  # 16 bytes
        key = bytes.fromhex(key_hex)

        data = bytes([0x10, 0, 0, 0, 0])  # header
        data += struct.pack("<H", 42)  # iv
        data += bytes([0xAA])  # key[0] match
        data += bytes([0x00] * 16)  # encrypted payload (16 bytes)

        result = decrypt(data, key_hex)
        self.assertIsInstance(result, bytes)
        # Output length depends on padding: encrypted[1:] is 15 bytes, padded to 16
        # But CTR mode doesn't need padding in practice, the pad() call adds padding
        # which results in extra output. The result should be >= 15 bytes.
        self.assertGreaterEqual(len(result), 15)


if __name__ == "__main__":
    unittest.main()
