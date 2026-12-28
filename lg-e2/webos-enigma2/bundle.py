# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-only
"""start.bin and start.lst from start-list.py: see sitecustomize.py, which reads the first one, and bridge.c, which asks the television to read ahead the files of the second.

bundle.py ROOT SYSTEM.TAR.GZ PYTHON_ROOT   ROOT has the changed files, which come before those of the archive; PYTHON_ROOT (RAM) holds the archive unpacked, for its Python: it runs
here with qemu-arm. On Linux (WSL)."""
import marshal
import os
import subprocess
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLACES = ("usr/lib/enigma2/python/", "usr/lib/python3.14/", "usr/lib/python3.14/site-packages/")
OUT = "usr/lib/hds/start.bin"


def main():
    root, archive, unpacked = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    if not os.path.exists(unpacked + "/usr/bin/python3"):
        os.makedirs(unpacked, exist_ok=True)
        with tarfile.open(archive) as t:
            t.extractall(unpacked, filter="tar")
    known = {}
    exec((HERE / "start-list.py").read_text(encoding="utf-8"), known)
    index, body, missing = {}, [], []
    at = 0

    def add(name, data, *more):
        nonlocal at
        index[name] = (at, len(data)) + more
        body.append(data)
        at += len(data)
    patterns = unpacked + ".patterns"
    subprocess.run(["qemu-arm", "-E", "PYTHONHOME=%s/usr" % unpacked, "-E", "PYTHONDONTWRITEBYTECODE=1", unpacked + "/lib/ld-linux-armhf.so.3", "--library-path",
        "%s/usr/lib:%s/lib" % (unpacked, unpacked), unpacked + "/usr/bin/python3", "-S", str(HERE / "patterns.py"), str(HERE / "start-list.py"), patterns], check=True)
    magic = None
    for name in known["MODULES"]:
        for path in (p + name.replace(".", "/") + tail for p in PLACES for tail in ("/__init__.pyc", ".pyc")):
            f = next((f for f in (root / path, Path(unpacked, path)) if f.exists()), None)
            if f:
                data = f.read_bytes()
                magic = magic or data[:4]
                assert data[:4] == magic, path
                add(name, data[16:], "/" + path)
                break
        else:
            missing.append(name)
    add("", Path(patterns).read_bytes())
    head = marshal.dumps(index)
    (root / OUT).parent.mkdir(parents=True, exist_ok=True)
    (root / OUT).write_bytes(b"HDSTART1" + magic + len(head).to_bytes(4, "little") + head + b"".join(body))
    print("start.bin: %d modules, %.1f MB; not found: %s" % (len(index) - 1, at / 1e6, missing))


main()
