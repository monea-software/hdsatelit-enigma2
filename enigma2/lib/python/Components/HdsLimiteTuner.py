# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""SR limits reported by drivers, in symbols/s, without waiting in the interface.

FE_GET_INFO is read once per frontend, only in the background thread.
None means unknown margin or zero reported by driver, so no refusal. Readers
receive a snapshot of the results; neither the thread nor ioctl waits.
"""
import glob
import os
import struct
import sys
import threading

FE_GET_INFO = 0x80A86F3D
MARIME_INFO = 168
_stare = {}
_fir = None
_pornire = threading.Lock()
_proba = False


def _margine(valoare):
    return valoare if valoare and valoare > 0 else None


def _jurnal(cale, limite):
    try:
        from Components.HdsJurnal import info
        minim, maxim = limite
        info('tuner', 'HdsLimiteTuner', '%s: SR min=%s max=%s simboluri/s; sursa=%s' % (
            cale, minim if minim is not None else 'necunoscut',
            maxim if maxim is not None else 'necunoscut',
            'tuner' if minim is not None or maxim is not None else 'necunoscut'))
    except Exception:
        pass


def _citeste():
    global _stare
    try:
        import fcntl
        cai = sorted(glob.glob('/dev/dvb/adapter*/frontend*'))
    except (ImportError, OSError):
        return
    # Until the type is read, any device can be an unread satellite tuner.
    rezultate = dict((cale, (None, None)) for cale in cai)
    if not _proba:
        _stare = rezultate.copy()
    for cale in cai:
        fd = None
        satelit = True
        try:
            fd = os.open(cale, os.O_RDONLY | os.O_NONBLOCK)
            tampon = bytearray(MARIME_INFO)
            fcntl.ioctl(fd, FE_GET_INFO, tampon, True)
            satelit = struct.unpack_from('<I', tampon, 128)[0] == 0
            if satelit:
                minim, maxim = struct.unpack_from('<II', tampon, 148)
                rezultate[cale] = (_margine(minim), _margine(maxim))
            else:
                rezultate[cale] = None
        except (OSError, ValueError, struct.error):
            pass
        finally:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
        if not _proba:
            _stare = rezultate.copy()
        if satelit:
            _jurnal(cale, rezultate[cale])


def porneste():
    """Starts a single read; device discovery remains in the background."""
    global _fir
    with _pornire:
        if _fir is None:
            _fir = threading.Thread(target=_citeste, name='HdsLimiteTuner', daemon=True)
            _fir.start()


def _cale(nim):
    frontend = nim.frontend_id
    return '/dev/dvb/adapter0/frontend%d' % int(frontend) if frontend is not None else None


def _toate(stare):
    """All satellite frontends read (those of other types have None in state)."""
    return [c for c, limite in stare.items() if limite is not None]


def _frontends(slot, pozitie, stare):
    # NimManager is used only if already loaded. Importing it could discover hardware
    # on the calling thread; here we only read the configuration from memory. When
    # the slot cannot be linked to a frontend (NimManager missing, slot without frontend_id), all read satellite tuners
    # are taken: on a receiver with a single satellite tuner it is the same thing, and a known limit is not lost.
    modul = sys.modules.get('Components.NimManager')
    nim = getattr(modul, 'nimmanager', None)
    if nim is None:
        return _toate(stare)
    try:
        satelit = [n for n in nim.nim_slots if n.isCompatible('DVB-S')]
        if slot is not None:
            ale_slotului = [_cale(n) for n in satelit if n.slot == int(slot)]
            if ale_slotului and all(c is not None and c in stare for c in ale_slotului):
                return [c for c in ale_slotului if stare.get(c) is not None]
            return _toate(stare)
        alese = satelit
        if pozitie is not None:
            try:
                alese = [n for n in satelit if any(int(s[0]) == int(pozitie)
                    for s in nim.getSatListForNim(n.slot))]
            except Exception:
                alese = satelit
        # Devices of other adapters, without a known slot, remain eligible: their
        # antenna configuration does not allow us to exclude them.
        mapate = {_cale(n) for n in nim.nim_slots}
        cai = {_cale(n) for n in alese}
        cai.update(c for c in stare if c not in mapate)
        return [c for c in cai if stare.get(c, (None, None)) is not None]
    except (AttributeError, TypeError, ValueError):
        return _toate(stare)


def limite_sr(slot=None, pozitie=None):
    """(min, max) known, each int or None; position restricts the union.

    With slot we use frontend_id, never the slot number as device. An
    unknown part at any eligible tuner leaves the union free there.
    """
    stare = _stare
    limite = [stare.get(cale, (None, None)) for cale in _frontends(slot, pozitie, stare)]
    if not limite:
        return None, None
    minime, maxime = zip(*limite)
    return (min(minime) if all(x is not None for x in minime) else None,
            max(maxime) if all(x is not None for x in maxime) else None)


def sursa_limitelor(slot=None, pozitie=None):
    """Source of margins used now, for the log."""
    return 'tuner' if any(x is not None for x in limite_sr(slot, pozitie)) else 'necunoscut'


def pune_limite_pentru_test(limite):
    """Replaces reading with {cale_frontend: (min, max)}, only in PC probes."""
    global _stare, _proba
    _proba = True
    _stare = dict((cale, tuple(_margine(x) for x in valori)) for cale, valori in limite.items())


def limite_camp_sr():
    """Margins of the five-digit field, in kSymb/s; do not assume capabilities."""
    minim, maxim = limite_sr()
    jos = min(99999, max(1, minim // 1000)) if minim is not None else 1
    sus = min(99999, max(1, maxim // 1000)) if maxim is not None else 99999
    return jos, sus


porneste()
