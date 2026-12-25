#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""The two Rockchip containers that let an SD card start a box which still has its Android loader in the eMMC (RBX2212A, 23.12.2026).

The Boot1 (miniloader) of the Android in the eMMC looks at the SD card first: it takes the card when sector 0x40 has the Rockchip mark
(3b 8c dc fc) and the word at sector 0x41 + 0x68 is 0 or 1, then it loads from the same card
  sector 0x4000: "LOADER  " container = U-Boot proper (this file, uboot),
  sector 0x6000: "BL3X" container     = TF-A BL31 (this file, trust),
and goes back to the eMMC (Android) when one of them is missing or its sum is wrong. Nothing is written to the eMMC; without the card the
box starts Android. Read from the disassembled Boot1 2.50 of the HK1 RBOX R1 (RK3318); the layout of the containers is checked against
the ones of the box (--verifica).

  uboot <u-boot-dtb.bin> <out> [load address, 0x200000]
  trust <bl31.elf> <out>
  card <u-boot-rockchip.bin> <u-boot-dtb.bin> <bl31.elf> <out> [load address, 0x800000]
      sectors 0x40..0x7FFF of the card or of the eMMC, whole: our own loader (BootROM; its FIT at 0x2000) and the two containers
  --verifica <first 32 MiB of the eMMC of a box>     the sums of its own containers, computed here
"""
import hashlib
import struct
import sys

SECT = 512
# Boot1 starts BL31 with x0 = the old parameter structure (version 1, which TF-A still reads) and x1 = 0x0f1e2d3c4b5a6978, a mark that the
# TF-A of Rockchip boards would take for the address of a device tree and stop. The first component is this stub: x1 = 0, jump to BL31.
PRAG_BL31 = 0x3f800


def prag(intrare):
    if intrare & 0xffff or intrare >> 32:
        raise SystemExit('BL31 nu incepe la o adresa rotunda: 0x%x' % intrare)
    return struct.pack('<III', 0xd2800001, 0xd2a00000 | (intrare >> 16) << 5 | 2, 0xd61f0040).ljust(2048, b'\0')   # mov x1, #0; mov x2, #intrare; br x2


def crc_rk(data):
    """CRC32, most significant bit first, polynomial 0x04c10db7, start 0 (the Rockchip one)"""
    tab = []
    for i in range(256):
        c = i << 24
        for _ in range(8):
            c = ((c << 1) ^ 0x04c10db7) & 0xffffffff if c & 0x80000000 else (c << 1) & 0xffffffff
        tab.append(c)
    r = 0
    for x in data:
        r = ((r << 8) & 0xffffffff) ^ tab[(r >> 24) ^ x]
    return r


def fa_uboot(date, adresa=0x200000):
    date += b'\0' * (-len(date) % 4)
    h = hashlib.sha256(date + struct.pack('<III', adresa, len(date), 32)).digest()
    antet = struct.pack('<8sIIIIII', b'LOADER  ', 0, 0, adresa, len(date), crc_rk(date), 32) + h
    return antet.ljust(2048, b'\0') + date


def segmente(elf):
    if elf[:4] != b'\x7fELF' or elf[4] != 2:
        raise SystemExit('nu e ELF pe 64 de biti')
    phoff, = struct.unpack_from('<Q', elf, 0x20); marime, numar = struct.unpack_from('<HH', elf, 0x36); r = []
    for i in range(numar):
        tip, _fl, off, _va, pa, fis, _mem, _al = struct.unpack_from('<IIQQQQQQ', elf, phoff + i * marime)
        if tip == 1 and fis:
            d = elf[off:off + fis]
            r.append((pa, d + b'\0' * (-len(d) % 2048)))
    return r


def fa_trust(elf):
    seg = [(PRAG_BL31, prag(struct.unpack_from('<Q', elf, 0x18)[0]))] + segmente(elf); n = len(seg); semn = 0x320 + n * 48
    antet = struct.pack('<4sIII', b'BL3X', 0x102, 0x23, n << 16 | semn >> 2).ljust(0x320, b'\0')
    comp, lista, corp, poz = b'', b'', b'', 4
    for adresa, d in seg:
        comp += hashlib.sha256(d).digest() + struct.pack('<IIII', adresa, 0, 0, 0)
        lista += struct.pack('<4sIII', b'BL31', poz, len(d) // SECT, 0)
        corp += d; poz += len(d) // SECT
    return (antet + comp + b'\0' * 256 + lista).ljust(2048, b'\0') + corp


def citeste_trust(t):
    n = struct.unpack_from('<I', t, 0xc)[0]; semn, n = (n & 0xffff) << 2, n >> 16; r = []
    for i in range(n):
        h, adresa = t[0x320 + i * 48:0x340 + i * 48], struct.unpack_from('<I', t, 0x340 + i * 48)[0]
        ident, poz, sect, _ = struct.unpack_from('<4sIII', t, semn + 256 + i * 16)
        d = t[poz * SECT:(poz + sect) * SECT]
        r.append((ident, adresa, poz, sect, hashlib.sha256(d).digest() == h))
    return r


def fa_card(nostru, uboot, elf, adresa):
    z = bytearray((0x8000 - 0x40) * SECT)

    def pune(sector, d, limita, ce):
        if sector * SECT + len(d) > limita * SECT:
            raise SystemExit('%s: %d octeti, nu incape la 0x%x' % (ce, len(d), sector))
        z[(sector - 0x40) * SECT:(sector - 0x40) * SECT + len(d)] = d
    if nostru[:4] != b'\x3b\x8c\xdc\xfc' or struct.unpack_from('<I', nostru, SECT + 0x68)[0] > 1:
        raise SystemExit('incarcatorul nostru nu trece de prima verificare a Boot1 (semnul de la 0x40, cuvantul de la 0x41 + 0x68)')
    if nostru[(0x2000 - 0x40) * SECT:][:4] != b'\xd0\x0d\xfe\xed':
        raise SystemExit('FIT-ul nostru nu e la sectorul 0x2000 (CONFIG_SPL_PAD_TO=0x3f8000)')
    pune(0x40, nostru, 0x4000, 'incarcatorul nostru')
    pune(0x4000, fa_uboot(uboot, adresa), 0x6000, 'U-Boot')
    pune(0x6000, fa_trust(elf), 0x8000, 'BL31')
    return bytes(z)


def verifica(b):
    u, t = b[0x4000 * SECT:0x6000 * SECT], b[0x6000 * SECT:0x8000 * SECT]
    adresa, marime, crc = struct.unpack_from('<III', u, 0x10)
    d = u[2048:2048 + marime]; al_nostru = fa_uboot(d, adresa)
    print('uboot: %s, adresa 0x%x, %d octeti, crc %s, antetul facut aici %s cu al cutiei' % (u[:6].decode(), adresa, marime,
        'bun' if crc_rk(d) == crc else 'RAU', 'identic' if al_nostru[:64] == u[:64] else 'DIFERIT'))
    for ident, adresa, poz, sect, bun in citeste_trust(t):
        print('trust: %s la 0x%x, sectorul %d, %d sectoare, sha256 %s' % (ident.decode(), adresa, poz, sect, 'bun' if bun else 'RAU'))


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == '--verifica':
        verifica(open(a[1], 'rb').read(0x2000000))
    elif len(a) in (3, 4) and a[0] == 'uboot':
        d = fa_uboot(open(a[1], 'rb').read(), int(a[3], 0) if len(a) == 4 else 0x200000)
        if len(d) > 0x100000:
            raise SystemExit('U-Boot: %d octeti, peste copia de 1 MiB' % len(d))
        open(a[2], 'wb').write(d)
    elif len(a) in (5, 6) and a[0] == 'card':
        d = fa_card(*(open(x, 'rb').read() for x in a[1:4]), int(a[5], 0) if len(a) == 6 else 0x800000)
        open(a[4], 'wb').write(d); verifica(b'\0' * (0x40 * SECT) + d)
    elif len(a) == 3 and a[0] == 'trust':
        d = fa_trust(open(a[1], 'rb').read()); open(a[2], 'wb').write(d); print(citeste_trust(d))
    else:
        raise SystemExit(__doc__)
