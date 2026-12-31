#!/usr/bin/env python3
# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Read PE imports without loading DLLs or running their initialization code.

Emit the ldd-shaped dependency closure used by impacheteaza.sh. Only the private
UCRT64 prefix and native Windows system directory can satisfy dependencies.
"""
import os
import mmap
import struct
import sys
from pathlib import Path


def imports(path):
    with Path(path).open('rb') as source:
        with mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as data:
            return _imports(data)


def _imports(data):
    def u16(p): return struct.unpack_from('<H', data, p)[0]
    def u32(p): return struct.unpack_from('<I', data, p)[0]
    pe = u32(0x3c)
    if data[pe:pe + 4] != b'PE\0\0':
        raise ValueError('not a PE file')
    optional = pe + 24
    magic = u16(optional)
    if magic not in (0x10b, 0x20b):
        raise ValueError('unknown PE format')
    directories = optional + (112 if magic == 0x20b else 96)
    count = u32(directories - 4)
    section_table = optional + u16(pe + 20)
    sections = []
    for i in range(u16(pe + 6)):
        p = section_table + 40 * i
        sections.append((u32(p + 12), max(u32(p + 8), u32(p + 16)), u32(p + 20), u32(p + 16)))
    def offset(rva):
        for start, size, raw, raw_size in sections:
            if start <= rva < start + size:
                if rva - start >= raw_size or raw + rva - start >= len(data):
                    raise ValueError('import RVA has no file data')
                return raw + rva - start
        if rva < u32(optional + 60): return rva
        raise ValueError('unmapped import RVA')
    def name(rva):
        p = offset(rva)
        end = data.find(b'\0', p)
        if end < 0: raise ValueError('unterminated import name')
        return data[p:end].decode('ascii')
    result = set()
    for index, stride, name_offset in ((1, 20, 12), (13, 32, 4)):
        if count <= index: continue
        rva = u32(directories + index * 8)
        if not rva: continue
        p = offset(rva)
        while any(data[p:p + stride]):
            target = u32(p + name_offset)
            # Modern delay-import descriptors store RVAs (attribute bit 0).
            if index == 13 and not (u32(p) & 1):
                image_base = (struct.unpack_from('<Q', data, optional + 24)[0]
                              if magic == 0x20b else u32(optional + 28))
                target -= image_base
            result.add(name(target))
            p += stride
    return result


def closure(path, prefix):
    prefix = Path(prefix).resolve()
    system = Path(os.environ.get('SystemRoot', 'C:/Windows')) / 'System32'
    # DirEntry carries Windows file attributes from directory enumeration.
    # Path.is_file() here would issue thousands of extra metadata requests.
    with os.scandir(prefix / 'bin') as entries:
        sdk = {p.name.lower(): Path(p.path) for p in entries if p.is_file()}
    with os.scandir(system) as entries:
        native = {p.name.lower() for p in entries if p.is_file()}
    todo, seen = [Path(path)], set()
    while todo:
        current = todo.pop()
        for item in sorted(imports(current)):
            key = item.lower()
            if key in seen: continue
            seen.add(key)
            if key.startswith(('api-ms-win-', 'ext-ms-win-')):
                continue
            found = sdk.get(key)
            if found is None:
                if key not in native: yield item, None
            else:
                yield item, '/ucrt64/' + found.relative_to(prefix).as_posix()
                todo.append(found)


if __name__ == '__main__':
    try:
        for item, path in closure(sys.argv[1], sys.argv[2]):
            print('%s => %s' % (item, path if path else 'not found'))
    except (OSError, ValueError, struct.error, IndexError) as error:
        print('%s => not found (%s)' % (Path(sys.argv[1]).name, error))
        sys.exit(1)
