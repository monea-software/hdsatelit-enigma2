#!/usr/bin/env python3
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Limitele NAND DM500HD v1 si legarea arhivei NFI de probele de marime.

DSE0512A (05.12.2026): si Dreambox DM800SE v1 (dm800se), acelasi NAND de 64 MB si aceleasi partitii (dreambox-nand-64mb,
dreambox-part-64mb din OE-Alliance). Modelul vine din marcaj (machine=); antetul NFI e NFI2 + numele masinii
(buildimage --arch ${MACHINE}). Pe dm500hd mesajele si rezultatele raman exact cele de pana acum."""
import hashlib
import json
from pathlib import Path
import re
import sys
import struct
import zipfile

ROOTFS_LIMIT = 52 * 1024 * 1024
LIMITS = {'rootfs': ROOTFS_LIMIT, 'boot': 0x3c0000 - 0x4000, 'secondstage': 0x40000}
MAX_NFI = 64 * 1024 * 1024 * 528 // 512 + 4096
# placile v1 cu NAND de 64 MB (aceleasi limite); DM500HDv2 / DM800SEv2 au alt incarcator si alt NAND
MODELE_V1 = ('dm500hd', 'dm800se')
# NFV1112A (11.12.2026): incarcatorul (secondstage) al placilor V1 e 84 (V2: 88/89, files/hds-dm800sev2-nfi.py). Un .nfi V1 cu
# incarcatorul 89 al DM800SE V2 (140784 octeti, aceasta suma) ar rescrie incarcatorul V1 cu unul al altei placi: refuzat. Suma e a
# originalului verificat de NFI1012A (LOADER_SHA256 din hds-dm800sev2-nfi.py); aici se compara primii 140784 octeti decodati.
LOADER89_OCTETI = 140784
LOADER89_SHA256 = 'd4d683022cfb405fe63820ae2e159408a6b01b6a037928e3d9e39bdfc27efad5'


def check(path, kind):
    path = Path(path)
    if kind not in LIMITS or not path.is_file():
        raise ValueError('Dreambox 64 MB: fisier sau tip de masura lipsa: %s' % path)
    size = path.stat().st_size
    if not 0 < size <= LIMITS[kind]:
        raise ValueError('Dreambox 64 MB: %s are %d octeti, limita este %d' % (kind, size, LIMITS[kind]))
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(data)
    return {'kind': kind, 'bytes': size, 'limit': LIMITS[kind], 'sha256': digest.hexdigest()}


def nfi_info(archive, proofs=None, model='dm500hd'):
    if model not in MODELE_V1:
        raise ValueError('%s: nu e o placa v1 cu NAND de 64 MB' % model)
    m = model.upper()
    names = archive.namelist()
    if len(set(names)) != len(names):
        raise ValueError(m + ': intrari duplicate in arhiva')
    nfi = [n for n in names if '/' not in n and n.endswith('.nfi')]
    if len(nfi) != 1 or not 32 < archive.getinfo(nfi[0]).file_size <= MAX_NFI:
        raise ValueError(m + ': trebuie exact un NFI real, in limita NAND')
    with archive.open(nfi[0]) as stream:
        digest = hashlib.sha256()

        def read_exact(count):
            data = stream.read(count)
            if len(data) != count:
                raise ValueError(m + ': NFI trunchiat')
            digest.update(data)
            return data

        header = read_exact(32)
        if header != b'NFI2' + model.encode().ljust(28, b'\0'):
            raise ValueError(m + ': antetul NFI nu este pentru placa v1')
        # Formatul public buildimage: antet de 32, lungime BE32, tabel cu trei
        # capete fizice cumulative, apoi trei lungimi si sectoare de 512+16.
        total, table, first, second, third = struct.unpack('>5I', read_exact(20))
        if total != archive.getinfo(nfi[0]).file_size - 36 or table != 12:
            raise ValueError(m + ': lungimea globala sau tabela NFI este gresita')
        if (first, second, third) != (0x40000, 0x400000, 0x4000000):
            raise ValueError(m + ': partitiile NFI nu sunt ale placii v1')
        for kind in ('secondstage', 'boot', 'rootfs'):
            length = struct.unpack('>I', read_exact(4))[0]
            padded = length // 528 * 512
            if not length or length % 528 or padded > LIMITS[kind] + 511:
                raise ValueError(m + ': lungime NFI gresita pentru ' + kind)
            expected = (proofs or {}).get(kind)
            if expected and (not 0 < expected['bytes'] <= LIMITS[kind] or padded != (expected['bytes'] + 511) // 512 * 512):
                raise ValueError(m + ': NFI si proba de marime difera pentru ' + kind)
            content_hash, consumed = hashlib.sha256(), 0
            loader = bytearray()
            remaining = length
            while remaining:
                raw = read_exact(min(remaining, 528 * 2048))
                remaining -= len(raw)
                if kind == 'secondstage':
                    loader += b''.join(raw[i:i + 512] for i in range(0, len(raw), 528))
                if expected:
                    decoded = b''.join(raw[i:i + 512] for i in range(0, len(raw), 528))
                    take = min(len(decoded), max(0, expected['bytes'] - consumed))
                    content_hash.update(decoded[:take])
                    consumed += take
                    if decoded[take:] != b'\xff' * (len(decoded) - take):
                        raise ValueError(m + ': aliniere NFI gresita pentru ' + kind)
            if expected and content_hash.hexdigest() != expected['sha256']:
                raise ValueError(m + ': continutul NFI difera de proba ' + kind)
            if kind == 'secondstage':
                if hashlib.sha256(bytes(loader[:LOADER89_OCTETI])).hexdigest() == LOADER89_SHA256:
                    raise ValueError(m + ': incarcatorul din NFI este 89, al placii v2, nu 84 al placii v1')
                useful = bytes(loader).rstrip(b'\xff')
                loader_info = {'bytes': len(useful), 'sha256': hashlib.sha256(useful).hexdigest()}
        if stream.read(1):
            raise ValueError(m + ': date suplimentare dupa partitiile NFI')
    return {'name': nfi[0], 'bytes': archive.getinfo(nfi[0]).file_size, 'sha256': digest.hexdigest(), 'loader': loader_info}


def seal(archive, rootfs, boot_proof, marker, distro_version):
    # SER1212A (12.12.2026): versiunea arhivei se compara cu DISTRO_VERSION al constructiei (dat de reteta), nu cu un numar scris
    # de mana (era „0.8.0”, iar 0.8.1 a cazut aici pe pornirea mica DM500HD/DM800SE si pe nand-mica).
    if not re.fullmatch(r'\d+\.\d+\.\d+', distro_version or ''):
        raise ValueError('Dreambox 64 MB: versiunea constructiei lipseste sau nu e x.y.z: %r' % distro_version)
    root = check(rootfs, 'rootfs')
    boot = json.loads(Path(boot_proof).read_text())
    if boot.get('kind') != 'boot' or boot.get('limit') != LIMITS['boot'] or not 0 < boot['bytes'] <= LIMITS['boot']:
        raise ValueError('Dreambox 64 MB: proba partitiei boot nu este buna')
    text = Path(marker).read_text()
    values = dict(line.split('=', 1) for line in text.splitlines() if '=' in line and not line.startswith('#'))
    # DSE0512A: modelul din marcaj, numai placile v1 cu NAND de 64 MB (dm500hd, dm800se)
    model = values.get('machine') if values.get('machine') in MODELE_V1 else 'dm500hd'
    m = model.upper()
    if any(values.get(k) != v for k, v in {'machine': model, 'machinebuild': model,
            'stocare': 'nand', 'kernel_part': 'mtd2', 'rootfs_part': 'mtd3', 'confirmat': 'nu'}.items()):
        raise ValueError(m + ': marcajul nu corespunde placii v1')
    with zipfile.ZipFile(archive) as z:
        nfi = nfi_info(z, {'rootfs': root, 'boot': boot}, model)
        if set(z.namelist()) != {nfi['name'], 'imageversion'}:
            raise ValueError(m + ': arhiva initiala trebuie sa contina numai NFI si imageversion')
        version = z.read('imageversion').decode().splitlines()[0]
        if not version.startswith('hdsatelit-' + distro_version + '.'):
            raise ValueError(m + ': versiunea arhivei (%s) nu este %s' % (version, distro_version))
    proof = {'format': 1, 'model': model, 'nfi': nfi, 'rootfs': root, 'boot': boot,
             'root_partition_bytes': 0x3c00000, 'reserved_root_bytes': 8 * 1024 * 1024}
    with zipfile.ZipFile(archive, 'a', compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('hdsatelit-model', text + 'nfi_sha256=' + nfi['sha256'] + '\n')
        z.writestr('hds-flash-size.json', json.dumps(proof, indent=1) + '\n')
    return proof


if __name__ == '__main__':
    try:
        if len(sys.argv) == 4 and sys.argv[1] == 'check':
            result = check(sys.argv[3], sys.argv[2])
        elif len(sys.argv) == 7 and sys.argv[1] == 'seal':
            result = seal(*sys.argv[2:])
        else:
            raise ValueError('folosire: check <boot|rootfs|secondstage> <fisier> sau seal <zip> <rootfs.jffs2> <boot.json> <marcaj> '
                             '<DISTRO_VERSION>')
        print(json.dumps(result, indent=1))
    except (ValueError, OSError, KeyError, zipfile.BadZipFile) as error:
        sys.exit(str(error))
