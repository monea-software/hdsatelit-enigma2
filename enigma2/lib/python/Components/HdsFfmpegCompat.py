# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""ABI62 privat, numai pentru modulul care il cere prin legaturile sale ELF."""
import os
import re

DOSAR = '/usr/lib/hds-ffmpeg8'
SONAME = frozenset(('libavutil.so.60', 'libswresample.so.6', 'libswscale.so.9',
    'libavcodec.so.62', 'libavformat.so.62', 'libavfilter.so.11', 'libavdevice.so.62'))
_incarcate = {}


def _elf(cale):
    from Components.HdsBibliotecaLipsa import _citesteElf
    return _citesteElf(cale)


def _media(nume):
    return re.fullmatch(r'lib(?:av[a-z]+|swresample|swscale)\.so\.[0-9]+', nume) is not None


def plan(cale, eroare):
    """Ordinea dependintelor private, fara incarcarea lor sau a pluginului."""
    if not isinstance(eroare, ImportError) or not isinstance(cale, str) or not os.path.isabs(cale):
        return None
    if not re.search(r'/Plugins/(?:Extensions|SystemPlugins)/[^/]+/(?:[^/]+/)*[^/]+\.so\Z', os.path.normpath(cale).replace('\\', '/')):
        return None
    lipsa = re.fullmatch(r'(lib(?:av[a-z]+|swresample|swscale)\.so\.[0-9]+): cannot open shared object file: No such file or directory', str(eroare))
    if lipsa is None or lipsa[1] not in SONAME:
        return None
    from Components.HdsBibliotecaLipsa import masinaNoastra
    original = _elf(cale)
    if not original or original[0] != masinaNoastra() or 'libavcodec.so.62' not in original[2]:
        return None
    necesare = [n for n in original[2] if _media(n)]
    if not necesare or set(necesare) - SONAME:
        return None
    # Toate legaturile media sunt verificate inainte de prima incarcare.
    ordine, vazute, active = [], set(), set()
    root = os.path.realpath(DOSAR)

    def adauga(nume):
        if nume in vazute:
            return True
        if nume in active or nume not in SONAME:
            return False
        fisier = os.path.join(DOSAR, nume)
        if not os.path.realpath(fisier).startswith(root + os.sep):
            return False
        date = _elf(fisier)
        if not date or date[0] != original[0] or date[3] != nume:
            return False
        active.add(nume)
        for dep in date[2]:
            if _media(dep) and not adauga(dep):
                return False
        active.remove(nume)
        vazute.add(nume)
        ordine.append(fisier)
        return True

    if not all(adauga(nume) for nume in necesare) or lipsa[1] not in vazute:
        return None
    return ordine


def completeaza(cale, eroare):
    """O singura reluare a importului, cu SONAME reale, dupa verificarea intregului set."""
    try:
        ordine = plan(cale, eroare)
        if not ordine:
            return False
        import ctypes
        for fisier in ordine:
            if fisier not in _incarcate:
                _incarcate[fisier] = ctypes.CDLL(fisier, mode=os.RTLD_NOW | ctypes.RTLD_GLOBAL)
        return True
    except Exception as eroare:
        print('[HdsFfmpegCompat] ABI privat indisponibil: %s' % type(eroare).__name__)
        return False
