#!/usr/bin/env python3
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Encode an owned baseline JPEG in the H8/H8SE boot-logo table format."""
import struct
from pathlib import Path

SIZE = 245760
OFFSET = 8192
MAGIC = 0x232323


def jpeg_size(data):
    if not data.startswith(b'\xff\xd8') or not data.endswith(b'\xff\xd9'):
        raise ValueError('complete JPEG required')
    p = 2
    while p + 4 <= len(data):
        if data[p] != 255:
            raise ValueError('invalid JPEG marker')
        while p < len(data) and data[p] == 255:
            p += 1
        if p + 3 > len(data):
            raise ValueError("truncated JPEG marker")
        marker = data[p]
        p += 1
        length = struct.unpack_from('>H', data, p)[0]
        if length < 2 or p + length > len(data):
            raise ValueError('invalid JPEG segment')
        if marker == 0xc0:
            if length < 17:
                raise ValueError("truncated JPEG frame")
            precision, height, width, components = struct.unpack_from('>BHHB', data, p + 2)
            if precision != 8 or components != 3:
                raise ValueError('8-bit RGB JPEG required')
            return width, height
        if marker in (0xc2, 0xda):
            raise ValueError('baseline JPEG required')
        p += length
    raise ValueError('JPEG dimensions missing')


def encode(jpeg):
    if jpeg_size(jpeg) != (1920, 1080) or len(jpeg) > SIZE - OFFSET:
        raise ValueError('1920x1080 JPEG must fit the boot-logo area')
    records = b''.join(struct.pack('<32sII', name, 4, value) for name, value in
        ((b'LOGO_KEY_FLAG', 1), (b'LOGO_KEY_LEN', len(jpeg))))
    header = struct.pack('<II32sI', MAGIC, 44 + len(records), b'LOGO_TABLE', len(records)) + records
    return header.ljust(OFFSET, b'\0') + jpeg + bytes(SIZE - OFFSET - len(jpeg))


def decode(data):
    if len(data) != SIZE:
        raise ValueError('wrong boot-logo area size')
    magic, length, name, payload = struct.unpack_from('<II32sI', data)
    if (magic, length, name.rstrip(b'\0'), payload) != (MAGIC, 124, b'LOGO_TABLE', 80):
        raise ValueError('unknown logo table')
    keys = {}
    for p in (44, 84):
        name, size, value = struct.unpack_from('<32sII', data, p)
        if size != 4:
            raise ValueError('invalid logo key size')
        keys[name.rstrip(b'\0')] = value
    if keys.get(b'LOGO_KEY_FLAG') != 1 or not 0 < keys.get(b'LOGO_KEY_LEN', 0) <= SIZE - OFFSET:
        raise ValueError('invalid logo keys')
    jpeg = data[OFFSET:OFFSET + keys[b'LOGO_KEY_LEN']]
    if any(data[length:OFFSET]) or any(data[OFFSET + len(jpeg):]) or jpeg_size(jpeg) != (1920, 1080):
        raise ValueError('invalid padding or JPEG')
    return jpeg


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('jpeg', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    data = encode(args.jpeg.read_bytes())
    assert decode(data) == args.jpeg.read_bytes()
    args.output.write_bytes(data)
