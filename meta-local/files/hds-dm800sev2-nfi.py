#!/usr/bin/env python3
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Contractul public NFI2 si bugetul livrarii web DM800SE V2, numai pe PC."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import zipfile

MIB = 1048576
# Buget de livrare sub ambele interpretari ale plafonului documentat de 128 MB.
WEB_MAX = 120 * MIB
HEADER = b'NFI2dm800sev2'.ljust(31, b'\0') + b'\x01'
LOADER_SHA256 = 'd4d683022cfb405fe63820ae2e159408a6b01b6a037928e3d9e39bdfc27efad5'


def project_size(loader, boot, root_ubi):
    # 32 antet + 4 lungime + 4 lungime tabela + 12 tabela + 3*4 lungimi.
    return 64 + sum((n + 2047) // 2048 * 2112 for n in (loader, boot, root_ubi))


def check_inputs(loader, boot, root_ubi):
    if not 0 < loader <= MIB or not 0 < boot <= 7 * MIB or root_ubi <= 0:
        raise ValueError('intrari NFI goale sau prea mari')
    size = project_size(loader, boot, root_ubi)
    if size > WEB_MAX:
        raise ValueError('NFI estimat %d depaseste bugetul web %d octeti' % (size, WEB_MAX))
    return dict(nfi_bytes=size, web_max_bytes=WEB_MAX)


def check_stream(stream, size):
    if size > WEB_MAX:
        raise ValueError('NFI %d depaseste bugetul web %d octeti' % (size, WEB_MAX))

    def read(n):
        data = stream.read(n)
        if len(data) != n:
            raise ValueError('NFI trunchiat')
        return data

    def integer():
        return struct.unpack('!I', read(4))[0]

    if read(32) != HEADER:
        raise ValueError('antet NFI2/model/rezerve/geometrie V2 gresit')
    if integer() != size - 36:
        raise ValueError('lungime globala NFI gresita')
    if integer() != 12 or read(12) != struct.pack('!III', MIB, 8 * MIB, 1024 * MIB):
        raise ValueError('tabela NFI nu este 1/7/1016 MiB')
    consumed, lengths = 52, []
    clean = bytearray(b'\xff' * 64)
    clean[2:6], clean[9:13] = b'\x85\x19\x03\x20', b'\x08\x00\x00\x00'
    for part, maximum in enumerate((MIB, 7 * MIB, 1016 * MIB)):
        n = integer()
        consumed += 4
        if not n or n % 2112 or n // 2112 * 2048 > maximum or consumed + n > size:
            raise ValueError('lungime partitie/pagini NFI gresita')
        lengths.append(n)
        digest = hashlib.sha256()
        for page in range(n // 2112):
            data, oob = read(2048), read(64)
            if part == 0:
                expected = b'\xff\xff' + struct.pack('!H', page) + b'\xff' * 60
                # Ultima pagina loader: buildimage completeaza cu FF la 2048.
                # Lungimea originalului este fixa pentru secondstage 89 verificat.
                if page * 2048 < 140784:
                    digest.update(data[:min(2048, 140784 - page * 2048)])
                if page == n // 2112 - 1 and any(x != 255 for x in data[140784 % 2048:]):
                    raise ValueError('completarea ultimei pagini loader gresita')
            else:
                expected = bytes(clean) if page % 64 == 0 else b'\xff' * 64
                if page == 0 and not data.startswith(b'\x85\x19' if part == 1 else b'UBI#'):
                    raise ValueError('boot JFFS2 / root UBI lipseste')
            if oob != expected:
                raise ValueError('OOB/numar pagina/cleanmarker NFI gresit')
        if part == 0 and (n != 145728 or digest.hexdigest() != LOADER_SHA256):
            raise ValueError('secondstage 89 nu este originalul verificat')
        consumed += n
    if consumed != size or stream.read(1):
        raise ValueError('date dupa ultima partitie NFI')
    return dict(format=1, model='dm800sev2', nfi_bytes=size, web_max_bytes=WEB_MAX,
                partition_bytes=lengths, secondstage=89, header_hex=HEADER.hex())


def check_file(path):
    with path.open('rb') as stream:
        return check_stream(stream, path.stat().st_size)


def check_zip(path):
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        nfis = [x for x in z.infolist() if x.filename.endswith('.nfi') and '/' not in x.filename]
        if len(names) != len(set(names)) or len(nfis) != 1:
            raise ValueError('NFI unic lipseste sau exista intrari duplicate')
        with z.open(nfis[0]) as stream:
            return check_stream(stream, nfis[0].file_size)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='command', required=True)
    inputs = sub.add_parser('intrari')
    for name in ('loader', 'boot', 'root-ubi'):
        inputs.add_argument('--' + name, type=Path, required=True)
    for name in ('nfi', 'zip'):
        sub.add_parser(name).add_argument('path', type=Path)
    args = ap.parse_args()
    try:
        if args.command == 'intrari':
            result = check_inputs(args.loader.stat().st_size, args.boot.stat().st_size,
                                  args.root_ubi.stat().st_size)
        else:
            result = (check_file if args.command == 'nfi' else check_zip)(args.path)
        print(json.dumps(result, sort_keys=True))
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        raise SystemExit('RESPINS NFI DM800SE V2: ' + str(exc))


if __name__ == '__main__':
    main()
