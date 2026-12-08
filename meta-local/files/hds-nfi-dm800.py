#!/usr/bin/env python3
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""DHD0412A (04.12.2026): nucleul Dreambox DM800 (Linux 2.6.18-7.4-dm800) si modulele lui, scoase din imaginea oficiala
Dream (dreambox-image-dm800-20170216.nfi, fixata cu SHA256), fara sa ruleze nimic din ea.

De ce: nucleul 2.6.18 nu se mai poate compila cu GCC-ul de azi, iar driverele DVB inchise (dreambox-dvb-modules-dm800
20131228a) merg numai pe el (vermagic 2.6.18-7.4-dm800). Reteta nucleului binar (recipes-dm800/linux) il ia de aici.
Sursa GPL a acestui nucleu: linux-2.6.18.tar.bz2 de pe kernel.org plus peticul Dream ac6cc951... de pe
sources.dreamboxupdate.com (reteta OE-Alliance 4.1 linux-dreambox_2.6.18.bb), pastrate in arhiva surselor.

Cum (ca uneltele DMC0312A desface-nfi.py si listeaza-rootfs.py, rescrise intr-un singur fisier):
  - NFI2: antetul 'NFI2dm800', numarul partitiilor, apoi fiecare partitie: lungime (big endian) si date in sectoare de
    512+16 octeti (se pastreaza numai cei 512 de date);
  - JFFS2 little endian: nodurile 0x1985 cu CRC-ul antetului bun; dirent (0xe001) si inode (0xe002); datele
    zlib (6), rtime (2), zero (1) sau necomprimate (0); ultima versiune castiga;
  - scrie in DEST: boot/<fisierele partitiei boot> si radacina/<caile cerute> (dosarele de module intregi).

Folosire: hds-nfi-dm800.py NFI DEST [--sha256 SUMA] [--cale /lib/modules/2.6.18-7.4-dm800] ...
Iesire: cod 0 si raportul JSON pe ecran; cod 1 la orice nepotrivire (suma, antet, CRC, fisier lipsa).
"""
import hashlib
import json
import os
import struct
import sys
import zlib

NFI_SHA256 = '2ae0e488d7095c38d4e0196699fdb836d0fbcdf10c4c355fae014ba13b58505a'
KERNEL = 'vmlinux-2.6.18-7.4-dm800.gz'
KERNEL_SHA256 = '70762113dd365fe2bfb7b7514c25da8930f4dc555f1b951fcb3f70a0442fe553'


def parti_nfi(b):
    if b[:10] != b'NFI2dm800\0':
        raise ValueError('nu e un NFI2 pentru dm800')
    be = lambda p: struct.unpack_from('>I', b, p)[0]
    n = be(36) // 4
    p = 40 + 4 * n
    parti = []
    for _ in range(n):
        m = be(p)
        p += 4
        raw = b[p:p + m]
        p += m
        if len(raw) != m or m % 528:
            raise ValueError('partitie trunchiata sau cu sectoare nealiniate')
        parti.append(b''.join(raw[i:i + 512] for i in range(0, m, 528)))
    if p != len(b):
        raise ValueError('date in plus dupa ultima partitie')
    return parti


def crc_jffs2(date):
    # JFFS2 foloseste crc32(0, ...) din nucleu, fara inversarile lui zlib.crc32
    return zlib.crc32(date, 0xffffffff) ^ 0xffffffff


def rtime(src, n):
    poz = [0] * 256
    o = bytearray()
    i = 0
    while len(o) < n:
        v = src[i]
        i += 1
        o.append(v)
        rep = src[i]
        i += 1
        bo = poz[v]
        poz[v] = len(o)
        for k in range(rep):
            o.append(o[bo + k])
    return bytes(o)


def jffs2(img):
    """{cale: (mod, date)} pentru fisiere, {cale: 'dir'} pentru dosare, {cale: ('link', tinta)}."""
    dirente = {}
    inode = {}
    pos = 0
    while True:
        pos = img.find(b'\x85\x19', pos)
        if pos < 0 or pos + 12 > len(img):
            break
        _, tip, lung, crc = struct.unpack_from('<HHII', img, pos)
        if not (12 <= lung < 1 << 20) or crc != crc_jffs2(img[pos:pos + 8]):
            pos += 1
            continue
        if tip == 0xe001:
            parinte, ver, ino = struct.unpack_from('<III', img, pos + 12)
            nlen = img[pos + 28]
            dtype = img[pos + 29]
            nume = img[pos + 40:pos + 40 + nlen].decode('utf-8', 'replace')
            vechi = dirente.get((parinte, nume))
            if vechi is None or vechi[0] < ver:
                dirente[(parinte, nume)] = (ver, ino, dtype)
        elif tip == 0xe002:
            ino, ver, mod = struct.unpack_from('<III', img, pos + 12)
            inode.setdefault(ino, []).append(pos)
        pos = (pos + lung + 3) & ~3 if tip in (0xe001, 0xe002) else pos + 1
    cai = {1: '/'}
    for _ in range(40):
        for (parinte, nume), (ver, ino, dt) in dirente.items():
            if parinte in cai and ino and ino not in cai:
                cai[ino] = cai[parinte].rstrip('/') + '/' + nume
    rez = {}
    for ino, cale in cai.items():
        noduri = inode.get(ino, [])
        if not noduri:
            continue
        # ultima versiune a fiecarui interval; marimea si modul din nodul cu versiunea cea mai mare
        noduri.sort(key=lambda p: struct.unpack_from('<I', img, p + 16)[0])
        ultim = noduri[-1]
        mod = struct.unpack_from('<I', img, ultim + 20)[0]
        marime = struct.unpack_from('<I', img, ultim + 28)[0]
        date = bytearray(marime)
        for p in noduri:
            off, cs, ds = struct.unpack_from('<III', img, p + 44)
            comp = img[p + 56]
            raw = img[p + 68:p + 68 + cs]
            if crc_jffs2(raw) != struct.unpack_from('<I', img, p + 60)[0]:
                raise ValueError('CRC date gresit la %s' % cale)
            if comp == 6:
                raw = zlib.decompress(raw)
            elif comp == 2:
                raw = rtime(raw, ds)
            elif comp == 1:
                raw = bytes(ds)
            elif comp != 0:
                raise ValueError('compresie necunoscuta %d la %s' % (comp, cale))
            if off + len(raw) > len(date):
                date.extend(bytes(off + len(raw) - len(date)))
            date[off:off + len(raw)] = raw
        date = bytes(date[:marime])
        tip_f = mod & 0o170000
        if tip_f == 0o120000:
            rez[cale] = ('link', date.decode('utf-8', 'replace'))
        elif tip_f == 0o040000:
            rez[cale] = 'dir'
        elif tip_f == 0o100000:
            rez[cale] = (mod & 0o7777, date)
    return rez


def scrie(dest, cale, intrare):
    t = os.path.join(dest, cale.lstrip('/'))
    if intrare == 'dir':
        os.makedirs(t, exist_ok=True)
        return
    os.makedirs(os.path.dirname(t), exist_ok=True)
    if intrare[0] == 'link':
        if os.path.lexists(t):
            os.unlink(t)
        os.symlink(intrare[1], t)
    else:
        with open(t, 'wb') as f:
            f.write(intrare[1])
        os.chmod(t, intrare[0] or 0o644)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    nfi, dest = argv[0], argv[1]
    suma = NFI_SHA256
    cai = []
    i = 2
    while i < len(argv):
        if argv[i] == '--sha256':
            suma = argv[i + 1]
            i += 2
        elif argv[i] == '--cale':
            cai.append(argv[i + 1].rstrip('/'))
            i += 2
        else:
            print('argument necunoscut: %s' % argv[i])
            return 2
    b = open(nfi, 'rb').read()
    if hashlib.sha256(b).hexdigest() != suma:
        print('RAU: SHA256 NFI diferit')
        return 1
    parti = parti_nfi(b)
    if len(parti) != 3:
        print('RAU: astept 3 partitii (incarcator, boot, root), am %d' % len(parti))
        return 1
    boot = jffs2(parti[1])
    root = jffs2(parti[2])
    raport = {'nfi_sha256': suma, 'boot': {}, 'radacina': {}}
    for cale, intr in sorted(boot.items()):
        if intr != 'dir':
            scrie(os.path.join(dest, 'boot'), cale, intr)
            if intr[0] != 'link':
                raport['boot'][cale] = hashlib.sha256(intr[1]).hexdigest()
    k = raport['boot'].get('/' + KERNEL)
    if k != KERNEL_SHA256:
        print('RAU: nucleul %s lipseste sau are alta suma (%s)' % (KERNEL, k))
        return 1
    for cerut in cai:
        gasit = [c for c in root if c == cerut or c.startswith(cerut + '/')]
        if not gasit:
            print('RAU: %s lipseste din radacina oficiala' % cerut)
            return 1
        for c in sorted(gasit):
            scrie(os.path.join(dest, 'radacina'), c, root[c])
            if root[c] != 'dir' and root[c][0] != 'link':
                raport['radacina'][c] = hashlib.sha256(root[c][1]).hexdigest()
    print(json.dumps(raport, indent=1, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
