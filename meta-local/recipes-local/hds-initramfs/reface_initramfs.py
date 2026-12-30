#!/usr/bin/env python3
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""LAN2512A (25.12.2026): the initramfs of the HiSilicon kernels with our /init in place of the one of OE-Alliance; everything else byte by byte the same.

  python3 reface_initramfs.py BASE.cpio.gz files/init OUT.cpio.gz      BASE: the archive of OE-A 6.0 (md5 below) or one made by this script
  python3 reface_initramfs.py --verifica OUT.cpio.gz files/init        the archive holds exactly this /init

The same input gives the same bytes: the times inside are those of BASE, the gzip header has no name and no time (tried with Python 3.12 on Windows and
in WSL). --verifica compares the contents, not the bytes, so another zlib cannot make it fail."""
import gzip
import hashlib
import io
import sys
import zlib

BAZA_MD5 = 'd5d83a5003d0fdd83461d63f4f9b32c5'


def fisiere(d):
    '''[(start, header fields, name, data)] of a newc archive'''
    i, rez = 0, []
    while d[i:i + 6] == b'070701':
        h = [int(d[i + 6 + 8 * k:i + 14 + 8 * k], 16) for k in range(13)]
        nume = d[i + 110:i + 109 + h[11]]
        s = (i + 113 + h[11]) & ~3
        rez.append((i, h, nume, d[s:s + h[6]]))
        if nume == b'TRAILER!!!':
            return rez
        i = (s + h[6] + 3) & ~3
    raise ValueError('not a newc archive')


def init_din(d):
    gasit = [x for x in fisiere(d) if x[2].strip(b'./') == b'init']
    if len(gasit) != 1:
        raise ValueError('%d /init in the archive' % len(gasit))
    return gasit[0]


def cu_init(d, nou):
    start, h, nume, vechi = init_din(d)
    cap = (start + 113 + h[11]) & ~3
    h = list(h)
    h[6] = len(nou)
    forma = b'%08X' if set(d[start + 6:start + 110]) & set(b'ABCDEF') else b'%08x'
    antet = b'070701' + b''.join(forma % v for v in h)
    return d[:start] + antet + d[start + 110:cap] + nou + b'\0' * (-len(nou) % 4) + d[(cap + len(vechi) + 3) & ~3:]


def impacheteaza(d):
    '''gzip without name and time (mtime 0, XFL 2, OS 3)'''
    c = zlib.compressobj(9, zlib.DEFLATED, -15, 9)
    return b'\x1f\x8b\x08\0\0\0\0\0\x02\x03' + c.compress(d) + c.flush() + zlib.crc32(d).to_bytes(4, 'little') + (len(d) & 0xffffffff).to_bytes(4, 'little')


def main(a):
    if a[:1] == ['--verifica']:
        d, nou = gzip.decompress(open(a[1], 'rb').read()), open(a[2], 'rb').read()
        ok = init_din(d)[3] == nou
        print('BUN' if ok else 'RAU: the /init of the archive is not files/init')
        return 0 if ok else 1
    baza, nou = open(a[0], 'rb').read(), open(a[1], 'rb').read()
    d = gzip.decompress(baza)
    vechi = init_din(d)[3]
    if hashlib.md5(baza).hexdigest() != BAZA_MD5 and b'LAN2512A' not in vechi:
        print('another base archive (md5 %s, init %s): look at its /init first' % (hashlib.md5(baza).hexdigest(), hashlib.md5(vechi).hexdigest()))
        return 2
    if b'\r' in nou or not nou.startswith(b'#!/bin/sh\n'):
        print('files/init: not a shell script with Unix line ends')
        return 2
    n = cu_init(d, nou)
    # everything else as it was: the same names, fields and contents
    va, vb = fisiere(d), fisiere(n)
    assert [(x[2], x[1][:6] + x[1][7:], x[3]) for x in va if x[2].strip(b'./') != b'init'] == [(x[2], x[1][:6] + x[1][7:], x[3]) for x in vb if x[2].strip(b'./') != b'init']
    assert init_din(n)[3] == nou and init_din(n)[1][:6] == init_din(d)[1][:6]
    z = impacheteaza(n)
    assert gzip.GzipFile(fileobj=io.BytesIO(z)).read() == n
    open(a[2], 'wb').write(z)
    print('%s  %d bytes  md5 %s' % (a[2], len(z), hashlib.md5(z).hexdigest()))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
