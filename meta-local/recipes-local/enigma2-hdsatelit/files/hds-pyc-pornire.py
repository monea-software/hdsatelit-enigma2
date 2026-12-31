# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Compilate reproductibile pentru import fara recitirea sursei pe receptor.

PYC1512A (15.12.2026): sursele si antetele .pyc primesc EPOCA_PYC (01.01.2011), o data FIXA mai veche decat
orice SOURCE_DATE_EPOCH, nu SOURCE_DATE_EPOCH-ul de la do_install. opkg-build scrie data.tar cu
`tar --mtime=@SDE --clamp-mtime`, cu SDE citit LA AMBALARE; cand do_package vine din sstate si fisierul SDE
lipseste (rm_work), SDE-ul de la ambalare e SOURCE_DATE_EPOCH_FALLBACK (06.04.2011), iar .py mai noi erau
taiate la el in pachet, cu antetul .pyc ramas pe data veche => compilare pe receptor dupa actualizare
(hdsatelit-skin 0.8.1-r3, PRZ1512A). O data <= orice SDE posibil nu e atinsa de clamp.
Al treilea argument e LIMITA (SOURCE_DATE_EPOCH_FALLBACK; merge si SOURCE_DATE_EPOCH): EPOCA_PYC trebuie sa fie <= ea.
"""
import os
from pathlib import Path, PurePosixPath
import py_compile
import sys

# 2011-01-01 00:00:00 UTC; deosebita de SOURCE_DATE_EPOCH_FALLBACK (1302044400), ca sa se vada in pachet cine a pus-o.
EPOCA_PYC = 1293840000


def pregateste(radacina, instalare, limita, versiune):
    """Numai in staging: surse cu data fixa si .pyc legacy cu aceeasi data."""
    actuala = '%d.%d' % sys.version_info[:2]
    if actuala != versiune:
        raise ValueError('Python nativ %s, imaginea cere %s' % (actuala, versiune))
    limita = int(limita)
    epoca = EPOCA_PYC
    if epoca > limita:
        raise ValueError('EPOCA_PYC %d e mai noua decat limita %d (SOURCE_DATE_EPOCH_FALLBACK): '
            'tar --clamp-mtime ar schimba data surselor in pachet' % (epoca, limita))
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
        # Data fixa nu e atinsa de --clamp-mtime la ambalare. Pe receptor o editare a
        # sursei schimba data/marimea si importul standard reface compilatul.
        os.utime(sursa, (epoca, epoca))
        tinta = str(cale / sursa.relative_to(dosar).as_posix())
        py_compile.compile(str(sursa), cfile=str(sursa) + 'c', dfile=tinta,
            doraise=True, optimize=1, invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
        os.utime(str(sursa) + 'c', (epoca, epoca))
    return len(surse)


if __name__ == '__main__':
    numar = pregateste(*sys.argv[1:])
    print('[pyc-pornire] %d surse si compilate cu data fixa %d, Python %s' % (numar, EPOCA_PYC, sys.argv[4]))
