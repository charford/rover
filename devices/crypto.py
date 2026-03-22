"""Shared BLE utilities for Victron device decryption."""

import struct

from Crypto.Cipher import AES
from Crypto.Util import Counter
from Crypto.Util.Padding import pad


def _read_bits(data: bytes, bit_offset: int, num_bits: int) -> int:
    value = 0
    for i in range(num_bits):
        byte_idx = (bit_offset + i) // 8
        bit_idx = (bit_offset + i) % 8
        if byte_idx >= len(data):
            break
        if (data[byte_idx] >> bit_idx) & 1:
            value |= (1 << i)
    return value


def _to_signed(value: int, bits: int) -> int:
    if value & (1 << (bits - 1)):
        return value - (1 << bits)
    return value


def decrypt(data: bytes, key_hex: str) -> bytes:
    key = bytes.fromhex(key_hex)
    iv = struct.unpack("<H", data[5:7])[0]
    encrypted = data[7:]
    if encrypted[0] != key[0]:
        raise ValueError("Key mismatch")
    ctr = Counter.new(128, initial_value=iv, little_endian=True, allow_wraparound=True)
    cipher = AES.new(key, AES.MODE_CTR, counter=ctr)
    return cipher.decrypt(pad(encrypted[1:], 16))
