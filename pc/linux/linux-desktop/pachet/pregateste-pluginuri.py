#!/usr/bin/env python3
# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Stratul persistent al extensiilor Linux, comun pentru .deb si AppImage.

Actualizeaza numai fisierele incluse care nu au fost schimbate de utilizator
sau de manager. Nu modifica directorul instalat/montat al aplicatiei.
"""
import hashlib
import json
import os
import shutil
from pathlib import Path
from Components.HdsOpkgWindows import Manager, atomic, bundled


def seed(app, root):
    manifest = root / 'var/lib/opkg/linux-seed.json'
    old = json.loads(manifest.read_text(encoding='utf-8')) if manifest.exists() else {}
    current = {}
    owned = set()
    for path in (root / 'var/lib/opkg/info').glob('*.list'):
        owned.update(n.lstrip('/') for n in path.read_text(encoding='utf-8').splitlines())
    directories = ['usr/lib/enigma2', 'usr/share/enigma2']
    for python in (app / 'usr/lib').glob('python3.*'):
        for kind in ('site-packages', 'dist-packages'):
            if (python / kind).is_dir():
                directories.append(str((python / kind).relative_to(app)))
    for directory in directories:
        for source in (app / directory).rglob('*'):
            if not source.is_file():
                continue
            name = source.relative_to(app).as_posix()
            target = root / name
            signature = [source.stat().st_size, source.stat().st_mtime_ns]
            previous = old.get(name)
            checksum = hashlib.sha256(source.read_bytes()).hexdigest()
            current[name] = {'stat': signature, 'sha256': checksum}
            if previous and previous['sha256'] == checksum:
                continue
            if name in owned:
                continue
            if not target.exists() and not previous or (previous and target.is_file() and
                    hashlib.sha256(target.read_bytes()).hexdigest() == previous['sha256']):
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
    for name in old.keys() - current.keys() - owned:
        target = root / name
        if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == old[name]['sha256']:
            target.unlink()
    atomic(manifest, json.dumps(current))


def refresh_bundled(manager, packages):
    current = {p['package']: p for p in packages}
    for name, old in list(manager.installed.items()):
        if old.get('hds-bundled') == 'yes' and name not in current:
            del manager.installed[name]
    for name, package in current.items():
        old = manager.installed.get(name)
        if old is None or old.get('hds-bundled') == 'yes':
            manager.installed[name] = package
    manager.save()


if __name__ == '__main__':
    manager = Manager(emit=lambda text: None)
    with manager.locked():
        refresh_bundled(manager, bundled())
        seed(Path(os.environ['HDS_APP']), manager.root)
