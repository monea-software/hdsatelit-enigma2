# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-only
"""The way back to an older version: the same package under a higher number, since the television takes only a newer one. Everything else stays byte for byte, and is checked.
  renumber.py OLD.ipk NEW_VERSION OUT.ipk"""
import hashlib
import io
import re
import sys
import tarfile
import tempfile
from pathlib import Path

NUMBERED = ("appinfo.json", "package.json", "packageinfo.json")


def parts(f):
    assert f.read(8) == b"!<arch>\n"
    while True:
        h = f.read(60)
        if len(h) < 60:
            return
        size = int(h[48:58])
        yield h[:16].decode().strip().rstrip("/"), f.tell(), size
        f.seek(size + size % 2, 1)


class Part(io.RawIOBase):
    """a piece of the package as a file"""
    def __init__(self, f, start, size):
        self.f, self.left = f, size
        f.seek(start)

    def readable(self):
        return True

    def readinto(self, b):
        d = self.f.read(min(len(b), self.left))
        b[:len(d)] = d
        self.left -= len(d)
        return len(d)


def entries(path):
    with open(path, "rb") as f:
        for name, start, size in list(parts(f)):
            if name.startswith("data.tar"):
                with tarfile.open(fileobj=io.BufferedReader(Part(f, start, size), 1 << 20), mode="r|gz") as t:
                    for m in t:
                        yield (m.name, m.type, m.mode, m.linkname), hashlib.sha256(t.extractfile(m).read()).hexdigest() if m.isfile() else ""


def renumber(old, new, out):
    count = 0
    with open(old, "rb") as f, open(out, "wb") as o:
        o.write(b"!<arch>\n")
        for name, start, size in list(parts(f)):
            with tempfile.TemporaryFile() as made:
                if name.startswith(("control.tar", "data.tar")):
                    with tarfile.open(fileobj=io.BufferedReader(Part(f, start, size), 1 << 20), mode="r|gz") as t, tarfile.open(fileobj=made, mode="w:gz", compresslevel=5, format=tarfile.GNU_FORMAT) as w:
                        for m in t:
                            d = t.extractfile(m).read() if m.isfile() else None
                            top = m.name.count("/") <= 4 and m.name.split("/")[-1] in NUMBERED and "/root/" not in m.name
                            if d is not None and (top or name.startswith("control")):
                                d, n = re.subn(rb'(?m)^(Version: |\s*"version": ")[0-9.]+', lambda x: x.group(1) + new.encode(), d)
                                assert n == 1, m.name
                                count += 1
                                m.size = len(d)
                            w.addfile(m, io.BytesIO(d) if d is not None else None)
                else:
                    f.seek(start)
                    made.write(f.read(size))
                n = made.seek(0, 2)
                made.seek(0)
                o.write(("%-16s%-12d%-6d%-6d%-8s%-10d`\n" % (name, 0, 0, 0, "100644", n)).encode())
                while d := made.read(1 << 22):
                    o.write(d)
                if n % 2:
                    o.write(b"\n")
    a, b = dict(entries(old)), dict(entries(out))
    assert a.keys() == b.keys(), "entries"
    changed = sorted(k[0] for k in a if a[k] != b[k])
    assert count == 4 and len(changed) == 3 and all(c.split("/")[-1] in NUMBERED for c in changed), (count, changed)
    with open(out, "rb") as f:
        print(hashlib.file_digest(f, "sha256").hexdigest(), Path(out).name, len(a), "entries, only the number differs in", changed)


if __name__ == "__main__":
    renumber(*sys.argv[1:4])
