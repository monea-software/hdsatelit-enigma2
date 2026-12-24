# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Tarball Rescue DM7080 din exact acelasi flux tar ca radacina atestata in ZIP.

Nu extrage fisiere si nu executa continutul imaginii. Verificarea preceda exportul.
"""
import argparse
import bz2
import hashlib
import lzma
from pathlib import Path
import shutil
import tempfile
import zipfile

BZ2 = 'dm7080/rootfs.tar.bz2'
XZ = 'dm7080/rootfs.tar.xz'


def digest(stream):
    h = hashlib.sha256()
    for data in iter(lambda: stream.read(1024 * 1024), b''):
        h.update(data)
    return h.hexdigest()


def verify(archive):
    with zipfile.ZipFile(archive) as z:
        for name in (BZ2, XZ, 'dm7080/hdsatelit-model'):
            if z.namelist().count(name) != 1:
                raise ValueError('membru lipsa sau duplicat: ' + name)
        rules = dict(line.split('=', 1) for line in z.read('dm7080/hdsatelit-model').decode().splitlines()
                     if '=' in line and not line.startswith('#'))
        if rules.get('machine') != 'dm7080' or rules.get('machinebuild') != 'dm7080':
            raise ValueError('arhiva nu este pentru dm7080')
        with z.open(BZ2) as compressed:
            if digest(compressed) != rules.get('rootfs_sha256'):
                raise ValueError('radacina bz2 nu este cea atestata de marcaj')
        with z.open(BZ2) as a, z.open(XZ) as b, bz2.BZ2File(a) as ta, lzma.LZMAFile(b) as tb:
            if digest(ta) != digest(tb):
                raise ValueError('tarball-ul Rescue difera de radacina atestata')


def make(archive):
    # Staging-ul este unic, langa arhiva. O cadere lasa arhiva originala intreaga.
    archive = Path(archive)
    with tempfile.TemporaryDirectory(prefix='dm7080-rescue-', dir=archive.parent) as tmp:
        target = Path(tmp) / archive.name
        shutil.copyfile(archive, target)
        with zipfile.ZipFile(target) as z:
            if XZ in z.namelist():
                raise ValueError('tarball Rescue deja prezent')
            with z.open(BZ2) as source, bz2.BZ2File(source) as tar, lzma.open(Path(tmp) / 'rootfs.tar.xz', 'wb') as out:
                shutil.copyfileobj(tar, out, length=1024 * 1024)
        with zipfile.ZipFile(target, 'a', compression=zipfile.ZIP_STORED) as z:
            z.write(Path(tmp) / 'rootfs.tar.xz', XZ)
        verify(target)
        target.replace(archive)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--make', type=Path)
    mode.add_argument('--verify', type=Path)
    p.add_argument('--export', type=Path)
    a = p.parse_args()
    archive = a.make or a.verify
    if a.make:
        make(archive)
    verify(archive)
    if a.export:
        with zipfile.ZipFile(archive) as z, z.open(XZ) as source, a.export.open('wb') as out:
            shutil.copyfileobj(source, out, length=1024 * 1024)
    print('BUN: DM7080 Rescue tar.xz identic cu radacina atestata din ZIP')


if __name__ == '__main__':
    main()
