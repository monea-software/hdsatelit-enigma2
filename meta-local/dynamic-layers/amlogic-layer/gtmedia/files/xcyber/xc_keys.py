# SPDX-License-Identifier: GPL-2.0-only
"""Retain local key assignments, including the five divergent 0x6e keys."""
import os
from pathlib import Path
import re
import sys
import tempfile

KEY = re.compile(r'(?im)^(\s*(0x[0-9a-f]+)\s*=\s*")([A-Z_0-9]+)(")')

def values(text):
    return {int(code,16):name for _,code,name,_ in KEY.findall(text)}

def merge(old, new):
    known=values(old)
    if not known or not known.keys() <= values(new).keys():
        raise ValueError('Unrecognized keymap. Preserve it for manual integration.')
    def keep(match):
        first,code,name,last=match.groups()
        return first+known.get(int(code,16),name)+last
    result=KEY.sub(keep,new)
    if not known.items() <= values(result).items():
        raise ValueError('Key assignment changed')
    return result

def restore(path, previous):
    path,previous=Path(path),Path(previous)
    if not previous.is_file(): return
    original=previous.read_text()
    current=path.read_text()
    try:
        combined=merge(original,current)
    except ValueError:
        # Keep a custom layout for unsupported codes rather than erase any key.
        combined=original
    if current!=combined:
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as t:
            t.write(combined.encode())
            os.fchmod(t.fileno(),0o644)
        os.replace(t.name,path)
    previous.unlink()

if __name__=='__main__':
    restore(*sys.argv[1:])
