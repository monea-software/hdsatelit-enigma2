# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Compactare Python in staging, cu sursa-lansator si bytecode original intact."""
import importlib.util
import os
from pathlib import Path
import py_compile
import sys

MARKER = '# HD Satelit: lansator pentru codul compilat al imaginii mici.\n'
LAUNCHER = MARKER + '''import marshal as _hds_marshal
with open(__file__ + "c", "rb") as _hds_stream:
    _hds_code = _hds_marshal.loads(_hds_stream.read()[16:])
del _hds_marshal, _hds_stream
exec(_hds_code, globals())
del _hds_code
'''


def compact(root):
    if 'no_debug_ranges' not in sys._xoptions:
        raise ValueError('Este necesar Python -X no_debug_ranges al imaginii')
    root = Path(root).resolve()
    pairs = []
    for source in sorted(root.rglob('*.py')):
        # Poarta smoke compara intrarile pluginurilor cu sursa exacta Git.
        # Ele raman integral nemodificate, inclusiv bytecode-ul lor.
        if source.name == 'plugin.py':
            continue
        bytecode = Path(str(source) + 'c')
        if source.is_symlink() or bytecode.is_symlink() or not bytecode.is_file():
            continue
        if not source.resolve().is_relative_to(root):
            raise ValueError('Sursa iese din staging')
        if source.read_bytes().startswith(MARKER.encode()):
            continue
        if bytecode.read_bytes()[:4] != importlib.util.MAGIC_NUMBER:
            raise ValueError('Versiune Python nepotrivita: ' + str(bytecode))
        pairs.append((source, bytecode))
    before = sum(a.stat().st_size + b.stat().st_size for a, b in pairs)
    for source, bytecode in pairs:
        stamp = source.stat()
        py_compile.compile(str(source), cfile=str(bytecode),
            dfile='/' + source.relative_to(root).as_posix(), doraise=True, optimize=1,
            invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
        source.write_text(LAUNCHER, encoding='utf-8', newline='\n')
        os.utime(source, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        os.utime(bytecode, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        # Unele versiuni OE au cache_from_source(p) == p+'c'. Nu compilam
        # lansatorul peste program. Bytecode-ul UNCHECKED_HASH ramane original.
    after = sum(a.stat().st_size + b.stat().st_size for a, b in pairs)
    return {'fisiere': len(pairs), 'octeti_inainte': before, 'octeti_dupa': after}


if __name__ == '__main__':
    import json
    print(json.dumps(compact(sys.argv[1]), sort_keys=True))
