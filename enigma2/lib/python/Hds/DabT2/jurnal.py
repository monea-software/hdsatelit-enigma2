# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""HdsDab and HdsT2mi plugin log. Made by hdsatelit.com.

A single file, /tmp/hdsdabt2.log, for both plugins (each line has the plugin label). Rotates
at 200 KB: current file becomes .1 (one generation), so no more than 400 KB ever stays on /tmp.
Writing is protected by a lock, as worker threads (downloads, HTTP reads) also write.

Errors (exceptions written by `eroare`) also go to CALE_ERORI, in the log folder on internal memory: they remain
after reboot (testers send them from there) and are shown by System Logs; at most MARIME_ERORI, then .1. The folder is not
created here (the watchdog creates it on the receiver), so PC tests do not write there.

`pazit` wraps a callback: any exception is caught, written to the log, and the fallback value is returned.
A plugin error must not reach enigma2 (it would cause a green screen there).
"""
import os
import threading
import time
import traceback

CALE = '/tmp/hdsdabt2.log'
MARIME_MAX = 200 * 1024
CALE_ERORI = '/home/root/logs/hds-dabt2-erori.log'
MARIME_ERORI = 64 * 1024
_zavor = threading.Lock()
_zavorErori = threading.Lock()
_stare = {'cale': CALE, 'erori': CALE_ERORI, 'scrieri': 0}


def seteaza_cale(cale, erori=None):
    """For PC testing only."""
    _stare['cale'] = cale
    if erori is not None:
        _stare['erori'] = erori


def _pastreaza_eroare(linie):
    """Error line, added to the error log on internal memory (rotated at MARIME_ERORI, one .1 copy); only
    when the folder exists, without symbolic links; full stream addresses (RULE 0, ASI7). Do not discard."""
    c = _stare['erori']
    try:
        if not c or not os.path.isdir(os.path.dirname(c)) or os.path.islink(c):
            return
        date = linie.encode('utf-8', 'replace')[:MARIME_ERORI]
        if os.path.isfile(c) and os.path.getsize(c) + len(date) > MARIME_ERORI:
            os.replace(c, c + '.1')
        fd = os.open(c, os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        try:
            os.write(fd, date)
            # Errors are rare: fsync, so they persist after a hard receiver reboot.
            os.fsync(fd)
        finally:
            os.close(fd)
    except Exception:
        pass


def cale():
    return _stare['cale']


def _roteste(c):
    try:
        if os.path.getsize(c) >= MARIME_MAX:
            vechi = c + '.1'
            try:
                os.remove(vechi)
            except OSError:
                pass
            os.rename(c, vechi)
    except OSError:
        pass


def noteaza_criptat(eticheta, nume):
    """Keep carrier diagnostics in the log tracked during playback."""
    noteaza(eticheta, 'fluxul pornit e criptat si nu iese nimic: %s' % nume)
    try:
        from Components import HdsJurnal
        HdsJurnal.info('zap', 't2mi', 'carrier payload is still scrambled; no decoded packets; waiting for access')
    except Exception:
        pass


def noteaza(eticheta, mesaj):
    """Write a line. Never discard."""
    try:
        linie = '%s [%s] %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), eticheta, mesaj)
        with _zavor:
            c = _stare['cale']
            # Size check costs a stat; we do it every 20th write and on the first.
            _stare['scrieri'] += 1
            if _stare['scrieri'] % 20 == 1:
                _roteste(c)
            with open(c, 'a') as f:
                f.write(linie)
    except Exception:
        pass


def eroare(eticheta, unde):
    """Write the current exception, briefly (last 12 lines of traceback), to the log and the error log on
    internal memory."""
    try:
        linii = traceback.format_exc().rstrip().splitlines()[-12:]
        mesaj = 'EROARE in %s: %s' % (unde, ' | '.join(l.strip() for l in linii))
        noteaza(eticheta, mesaj)
        with _zavorErori:
            _pastreaza_eroare('%s [%s] %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), eticheta, mesaj))
    except Exception:
        pass


def pazit(eticheta, rezerva=None):
    """Decorator: the function never throws. On error writes to log and returns `rezerva`.

    If `rezerva` is a function, it is called with the same arguments (so the zap extension can return the
    received reference, untouched)."""
    def decor(functie):
        nume = getattr(functie, '__name__', 'callback')

        def invelis(*a, **k):
            try:
                return functie(*a, **k)
            except Exception:
                eroare(eticheta, nume)
                if callable(rezerva):
                    try:
                        return rezerva(*a, **k)
                    except Exception:
                        return None
                return rezerva
        invelis.__name__ = nume
        invelis.__doc__ = functie.__doc__
        return invelis
    return decor
