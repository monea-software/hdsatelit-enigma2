# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Panoul Dags: contractul KEYLED al SDK-ului HiSilicon, fara driver de text.

Afisajul primeste patru masti de segmente intr-un HI_U32. Tipul cipului este
ales de initializarea placii; aici nu schimbam tipul sau citirea tastelor.
"""
import os
import struct

DISPOZITIV = '/dev/hi_keyled'
REGISTRU = '/proc/msp/keyled'
MASINI = ('dual', 'dagsmv200')
# Linux ARM: _IO(0x5d, 11/12), _IOW(0x5d, 13, HI_U32).
DESCHIDE_LED = 0x5d0b
INCHIDE_LED = 0x5d0c
DESENEAZA = 0x40045d0d


def disponibil(masina, exista=os.path.exists):
    return masina in MASINI and exista(DISPOZITIV) and exista(REGISTRU)


def pachet(masti):
    """Pozitia din stanga ocupa octetul inferior al cuvantului de 32 de biti."""
    if len(masti) != 4 or any(type(m) is not int or not 0 <= m <= 255 for m in masti):
        raise ValueError('patru masti de segmente')
    return struct.pack('<I', sum(m << (8 * i) for i, m in enumerate(masti)))


class Panou:
    def __init__(self, cale=DISPOZITIV, deschide=os.open, inchide=os.close, ioctl=None):
        self.cale, self.deschide, self.inchide = cale, deschide, inchide
        self.ioctl = ioctl
        self.fd = None

    def scrie(self, masti):
        date = pachet(masti)
        if self.ioctl is None:
            from fcntl import ioctl
            self.ioctl = ioctl
        if self.fd is None:
            fd = self.deschide(self.cale, os.O_RDWR | getattr(os, 'O_CLOEXEC', 0))
            try:
                self.ioctl(fd, DESCHIDE_LED)
            except BaseException:
                self.inchide(fd)
                raise
            self.fd = fd
        self.ioctl(self.fd, DESENEAZA, date)

    def opreste(self):
        if self.fd is not None:
            fd, self.fd = self.fd, None
            try:
                self.ioctl(fd, INCHIDE_LED)
            finally:
                self.inchide(fd)
