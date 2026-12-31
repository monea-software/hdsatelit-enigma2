# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Flux TS sintetic, fara continut sau date de acces receptionate."""
from pathlib import Path
import sys

data = bytearray()
for i in range(4096):
    packet = bytearray([0x47, 0x41, 0x00, 0x10 | (i % 16)])
    packet.extend(bytes([0, 0, 1, 0xe0, 0, 0, 0x80, 0, 0]))
    packet.extend(bytes((j + i) % 256 for j in range(175)))
    assert len(packet) == 188
    data.extend(packet)
Path(sys.argv[1]).write_bytes(data)
