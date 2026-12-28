# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Writes a developer IPK for webOS from folders, with the rights and the links that a package made on Windows loses. Used by package.py and by the small probes.

add(tar, path, bytes, mode) and folder(tar, path) put entries; build(out, app, svc, extra) makes the whole package:
app = folder of the application (appinfo.json in it), svc = folder of its service or None (package.json, services.json in it),
extra(tar, base_of_service) puts more in it, for example the system of Enigma2."""
import hashlib
import io
import json
import shutil
import sys
import tarfile
import tempfile
import time
from pathlib import Path

PROGRAMS = (".sh", ".bin")


def add(tar, path, data, mode=0o644):
    info = tarfile.TarInfo(path)
    info.mode, info.size, info.mtime = mode, len(data), int(time.time())
    tar.addfile(info, io.BytesIO(data))
    return len(data)


def folder(tar, path, mode=0o755):
    info = tarfile.TarInfo(path)
    info.type, info.mode, info.mtime = tarfile.DIRTYPE, mode, int(time.time())
    tar.addfile(info)


def tree(tar, source, base, replace=None):
    """files of a folder; a program is known by its first bytes (ELF, #!) and gets the right to be started"""
    size = 0
    for p in sorted(source.rglob("*")):
        name = base + "/" + p.relative_to(source).as_posix()
        if p.is_dir():
            folder(tar, name)
            continue
        b = (replace or {}).get(p.name) or p.read_bytes()
        size += add(tar, name, b, 0o755 if b[:4] == b"\x7fELF" or b[:2] == b"#!" else 0o644)
    return size


def build(out, app, svc=None, extra=None, version=None):
    meta = json.loads((app / "appinfo.json").read_text(encoding="utf-8"))
    name, service, over_app, over_svc = meta["id"], None, {}, {}
    if version:
        meta["version"] = version
        over_app = {"appinfo.json": json.dumps(meta, indent=2).encode()}
    version = meta["version"]
    if svc:
        pack = json.loads((svc / "package.json").read_text(encoding="utf-8"))
        service = json.loads((svc / "services.json").read_text(encoding="utf-8"))["id"]
        assert pack["name"] == service and service.startswith(name + ".")
        pack["version"] = version
        over_svc = {"package.json": json.dumps(pack, indent=2).encode()}
    root = "usr/palm/"
    with tempfile.TemporaryFile() as data, tempfile.TemporaryFile() as control:
        with tarfile.open(fileobj=data, mode="w:gz", compresslevel=5, format=tarfile.GNU_FORMAT) as t:
            for d in ("usr", "usr/palm", "usr/palm/applications", "usr/palm/packages") + (("usr/palm/services",) if svc else ()):
                folder(t, d)
            folder(t, root + "applications/" + name)
            folder(t, root + "packages/" + name)
            size = tree(t, app, root + "applications/" + name, over_app)
            size += add(t, root + "packages/%s/packageinfo.json" % name, json.dumps(dict({"id": name, "version": version, "app": name}, **({"services": [service]} if svc else {})), indent=2).encode())
            if svc:
                base = root + "services/" + service
                folder(t, base)
                size += tree(t, svc, base, over_svc)
                folder(t, base + "/state", 0o777)        # what the service keeps: the installer leaves it there at an update
                if extra:
                    size += extra(t, base) or 0
        with tarfile.open(fileobj=control, mode="w:gz", format=tarfile.GNU_FORMAT) as t:
            add(t, "control", ("Package: %s\nVersion: %s\nSection: misc\nPriority: optional\nArchitecture: %s\nInstalled-Size: %d\nMaintainer: HD Satelit\n"
                "Description: %s\nwebOS-Package-Format-Version: 2\nwebOS-Packager-Version: x.y.x\n" % (name, version, "all", size, meta["title"])).encode())
        with open(out, "wb", buffering=1 << 22) as f:
            f.write(b"!<arch>\n")
            for item, part in (("debian-binary", io.BytesIO(b"2.0\n")), ("control.tar.gz", control), ("data.tar.gz", data)):
                n = part.seek(0, 2)
                part.seek(0)
                f.write(("%-16s%-12d%-6d%-6d%-8s%-10d`\n" % (item, time.time(), 0, 0, "100644", n)).encode())
                shutil.copyfileobj(part, f, 1 << 22)
                if n % 2:
                    f.write(b"\n")
    with open(out, "rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    Path(str(out) + ".sha256").write_text("%s  %s\n" % (digest, Path(out).name))
    print(out, Path(out).stat().st_size, size, digest)
    return digest


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]) if len(sys.argv) > 3 else None)
