# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Compilate reproductibile pentru import fara recitirea sursei pe receptor."""
import os
from pathlib import Path, PurePosixPath
import py_compile
import sys


def pregateste(radacina, instalare, epoca, versiune):
    """Numai in staging: surse cu data fixa si .pyc legacy cu aceeasi data."""
    actuala = '%d.%d' % sys.version_info[:2]
    if actuala != versiune:
        raise ValueError('Python nativ %s, imaginea cere %s' % (actuala, versiune))
    epoca = int(epoca)
    if not 0 <= epoca <= 0xffffffff:
        raise ValueError('SOURCE_DATE_EPOCH in afara intervalului .pyc')
    cale = PurePosixPath(instalare)
    if not cale.is_absolute() or '..' in cale.parts:
        raise ValueError('cale de instalare invalida')
    baza = Path(radacina).resolve()
    dosar = baza.joinpath(*cale.parts[1:])
    if not dosar.resolve().is_relative_to(baza) or not dosar.is_dir():
        raise ValueError('dosarul Python lipseste din staging')
    surse = sorted(dosar.rglob('*.py'))
    if not surse:
        raise ValueError('staging fara surse Python')
    for sursa in surse:
        if sursa.is_symlink() or not sursa.resolve().is_relative_to(dosar.resolve()):
            raise ValueError('sursa Python legata in afara compilarii: %s' % sursa)
        # Impachetarea normalizeaza la aceeasi epoca. Pe receptor o editare a
        # sursei schimba data/marimea si importul standard reface compilatul.
        os.utime(sursa, (epoca, epoca))
        tinta = str(cale / sursa.relative_to(dosar).as_posix())
        py_compile.compile(str(sursa), cfile=str(sursa) + 'c', dfile=tinta,
            doraise=True, optimize=1, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
        os.utime(str(sursa) + 'c', (epoca, epoca))
    return len(surse)


if __name__ == '__main__':
    numar = pregateste(*sys.argv[1:])
    print('[pyc-pornire] %d surse si compilate cu data comuna, Python %s' % (numar, sys.argv[4]))
