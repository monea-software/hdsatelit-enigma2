#!/usr/bin/env python3
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Limitele NAND DM500HD v1 si legarea arhivei NFI de probele de marime."""
import hashlib
import json
from pathlib import Path
import sys
import struct
import zipfile

ROOTFS_LIMIT = 52 * 1024 * 1024
LIMITS = {'rootfs': ROOTFS_LIMIT, 'boot': 0x3c0000 - 0x4000, 'secondstage': 0x40000}
MAX_NFI = 64 * 1024 * 1024 * 528 // 512 + 4096


def check(path, kind):
    path = Path(path)
    if kind not in LIMITS or not path.is_file():
        raise ValueError('DM500HD: fisier sau tip de masura lipsa: %s' % path)
    size = path.stat().st_size
    if not 0 < size <= LIMITS[kind]:
        raise ValueError('DM500HD: %s are %d octeti, limita este %d' % (kind, size, LIMITS[kind]))
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(data)
    return {'kind': kind, 'bytes': size, 'limit': LIMITS[kind], 'sha256': digest.hexdigest()}


def nfi_info(archive, proofs=None):
    names = archive.namelist()
    if len(set(names)) != len(names):
        raise ValueError('DM500HD: intrari duplicate in arhiva')
    nfi = [n for n in names if '/' not in n and n.endswith('.nfi')]
    if len(nfi) != 1 or not 32 < archive.getinfo(nfi[0]).file_size <= MAX_NFI:
        raise ValueError('DM500HD: trebuie exact un NFI real, in limita NAND')
    with archive.open(nfi[0]) as stream:
        digest = hashlib.sha256()

        def read_exact(count):
            data = stream.read(count)
            if len(data) != count:
                raise ValueError('DM500HD: NFI trunchiat')
            digest.update(data)
            return data

        header = read_exact(32)
        if header != b'NFI2' + b'dm500hd'.ljust(28, b'\0'):
            raise ValueError('DM500HD: antetul NFI nu este pentru placa v1')
        # Formatul public buildimage: antet de 32, lungime BE32, tabel cu trei
        # capete fizice cumulative, apoi trei lungimi si sectoare de 512+16.
        total, table, first, second, third = struct.unpack('>5I', read_exact(20))
        if total != archive.getinfo(nfi[0]).file_size - 36 or table != 12:
            raise ValueError('DM500HD: lungimea globala sau tabela NFI este gresita')
        if (first, second, third) != (0x40000, 0x400000, 0x4000000):
            raise ValueError('DM500HD: partitiile NFI nu sunt ale placii v1')
        for kind in ('secondstage', 'boot', 'rootfs'):
            length = struct.unpack('>I', read_exact(4))[0]
            padded = length // 528 * 512
            if not length or length % 528 or padded > LIMITS[kind] + 511:
                raise ValueError('DM500HD: lungime NFI gresita pentru ' + kind)
            expected = (proofs or {}).get(kind)
            if expected and (not 0 < expected['bytes'] <= LIMITS[kind] or padded != (expected['bytes'] + 511) // 512 * 512):
                raise ValueError('DM500HD: NFI si proba de marime difera pentru ' + kind)
            content_hash, consumed = hashlib.sha256(), 0
            remaining = length
            while remaining:
                raw = read_exact(min(remaining, 528 * 2048))
                remaining -= len(raw)
                if expected:
                    decoded = b''.join(raw[i:i + 512] for i in range(0, len(raw), 528))
                    take = min(len(decoded), max(0, expected['bytes'] - consumed))
                    content_hash.update(decoded[:take])
                    consumed += take
                    if decoded[take:] != b'\xff' * (len(decoded) - take):
                        raise ValueError('DM500HD: aliniere NFI gresita pentru ' + kind)
            if expected and content_hash.hexdigest() != expected['sha256']:
                raise ValueError('DM500HD: continutul NFI difera de proba ' + kind)
        if stream.read(1):
            raise ValueError('DM500HD: date suplimentare dupa partitiile NFI')
    return {'name': nfi[0], 'bytes': archive.getinfo(nfi[0]).file_size, 'sha256': digest.hexdigest()}


def seal(archive, rootfs, boot_proof, marker):
    root = check(rootfs, 'rootfs')
    boot = json.loads(Path(boot_proof).read_text())
    if boot.get('kind') != 'boot' or boot.get('limit') != LIMITS['boot'] or not 0 < boot['bytes'] <= LIMITS['boot']:
        raise ValueError('DM500HD: proba partitiei boot nu este buna')
    text = Path(marker).read_text()
    values = dict(line.split('=', 1) for line in text.splitlines() if '=' in line and not line.startswith('#'))
    if any(values.get(k) != v for k, v in {'machine': 'dm500hd', 'machinebuild': 'dm500hd',
            'stocare': 'nand', 'kernel_part': 'mtd2', 'rootfs_part': 'mtd3', 'confirmat': 'nu'}.items()):
        raise ValueError('DM500HD: marcajul nu corespunde placii v1')
    with zipfile.ZipFile(archive) as z:
        nfi = nfi_info(z, {'rootfs': root, 'boot': boot})
        if set(z.namelist()) != {nfi['name'], 'imageversion'}:
            raise ValueError('DM500HD: arhiva initiala trebuie sa contina numai NFI si imageversion')
        version = z.read('imageversion').decode().splitlines()[0]
        if not version.startswith('hdsatelit-0.8.0.'):
            raise ValueError('DM500HD: versiunea arhivei nu este 0.8.0')
    proof = {'format': 1, 'model': 'dm500hd', 'nfi': nfi, 'rootfs': root, 'boot': boot,
             'root_partition_bytes': 0x3c00000, 'reserved_root_bytes': 8 * 1024 * 1024}
    with zipfile.ZipFile(archive, 'a', compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('hdsatelit-model', text + 'nfi_sha256=' + nfi['sha256'] + '\n')
        z.writestr('hds-flash-size.json', json.dumps(proof, indent=1) + '\n')
    return proof


if __name__ == '__main__':
    try:
        if len(sys.argv) == 4 and sys.argv[1] == 'check':
            result = check(sys.argv[3], sys.argv[2])
        elif len(sys.argv) == 6 and sys.argv[1] == 'seal':
            result = seal(*sys.argv[2:])
        else:
            raise ValueError('folosire: check <boot|rootfs|secondstage> <fisier> sau seal <zip> <rootfs.jffs2> <boot.json> <marcaj>')
        print(json.dumps(result, indent=1))
    except (ValueError, OSError, KeyError, zipfile.BadZipFile) as error:
        sys.exit(str(error))
