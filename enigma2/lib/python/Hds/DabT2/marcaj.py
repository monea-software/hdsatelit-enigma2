# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Boot protection: one of our services that stopped enigma2 does not restart itself. Made by hdsatelit.com.

On zap to one of our services, the marker "starting <ref> <t>" is written to disk (plugin directory
in /etc/enigma2). It is deleted when playback has run for 20 s or when the service stops normally (zap, stop,
standby, exiting enigma2). If at the start of a new session the marker exists and is newer than 10 minutes, enigma2
died (crash, watchdog, manual reboot) during service startup: that service will no longer start automatically.

On disk, not in /tmp: after a driver crash, the receiver is manually rebooted, /tmp is cleared, and enigma2 automatically
starts the last service; exactly the loop that must be stopped. Writing is small and without fsync (does not hold
the main thread). Age: in the same receiver boot (boot_id) by monotonic clock; after a reboot by wall clock.

The controller writes and deletes the marker in the background (scrie_in_fundal, sterge_in_fundal): on flash, at receiver boot,
a single open held the main thread 4,8 s (package 2186, FRD). Each write or delete takes an order number on the directory; it
is done in the background only if it is still the last one requested, so a delayed write does not bring back a marker deleted
after it. delete() (enigma2 exit, session start) remains in place and also moves to a new number.
"""
import json
import os
import threading

from . import compat

NUME = 'pornire.marcaj'
VALABIL_S = 600
REDARE_BUNA_S = 20


def cale(director):
    return os.path.join(director, NUME)


def boot_id():
    try:
        with open('/proc/sys/kernel/random/boot_id') as f:
            return f.read(64).strip() or None
    except (IOError, OSError):
        return None


_zavor = threading.Lock()       # only for numbers: never held during a disk write
_zavor_disc = threading.Lock()  # number verification and the subsequent write or delete, one by one
_ordine = {}                    # directory -> number of the last requested write or delete


def _urmatorul(director):
    """Sequence number of a new request on the directory (the main thread does not wait for any disk here)."""
    with _zavor:
        n = _ordine.get(director, 0) + 1
        _ordine[director] = n
        return n


def _ultimul(director, n):
    with _zavor:
        return _ordine.get(director) == n


def _scrie_tmp(director, tmp, ref, inainte, acum, mono, boot):
    if not os.path.isdir(director):
        os.makedirs(director)
    with open(tmp, 'w') as f:
        f.write(json.dumps({'ref': ref, 'inainte': inainte, 't': acum, 'mono': mono, 'boot': boot}))


def scrie(director, ref, inainte, acum, mono, boot):
    """No fsync: the page reaches the flash in a few seconds and survives enigma2 death."""
    c = cale(director)
    tmp = c + '.tmp'
    _scrie_tmp(director, tmp, ref, inainte, acum, mono, boot)
    with _zavor_disc:
        _urmatorul(director)
        compat.inlocuieste(tmp, c)


def _porneste_fir(tinta):
    """Background thread, like background.Background (without waiting for its start). Probes can replace it."""
    from . import fundal
    fundal._porneste_fir(tinta)


def scrie_in_fundal(director, ref, inainte, acum, mono, boot):
    """Like write(), in a thread: the main thread does not touch the disk. The temporary file has the request number (two
    writes from different threads do not share the same file). Errors are lost: protection is a safety net, not a function."""
    n = _urmatorul(director)

    def lucru():
        c = cale(director)
        tmp = '%s.tmp%d' % (c, n)
        try:
            _scrie_tmp(director, tmp, ref, inainte, acum, mono, boot)
            with _zavor_disc:
                if _ultimul(director, n):
                    compat.inlocuieste(tmp, c)
                    return
            os.remove(tmp)      # another write or delete was requested after it: its own remains
        except Exception:
            try:
                os.remove(tmp)
            except OSError:
                pass
    _porneste_fir(lucru)


def citeste(director):
    try:
        with open(cale(director)) as f:
            m = json.loads(f.read(8192))
        return m if isinstance(m, dict) and m.get('ref') else None
    except (IOError, OSError, ValueError):
        return None


def sterge(director):
    with _zavor_disc:
        _urmatorul(director)
        try:
            os.remove(cale(director))
            return True
        except OSError:
            return False


def sterge_in_fundal(director, la_gata=None):
    """Like delete(), in a thread; only if a new write was not requested after it. la_gata(deleted) is called from the thread."""
    n = _urmatorul(director)

    def lucru():
        sters = False
        with _zavor_disc:
            if _ultimul(director, n):
                try:
                    os.remove(cale(director))
                    sters = True
                except OSError:
                    pass
        if la_gata is not None:
            try:
                la_gata(sters)
            except Exception:
                pass
    _porneste_fir(lucru)


def recent(m, acum, mono, boot):
    """Is the marker newer than 10 minutes? With the wrong wall clock (behind), it is considered recent: better
    a service not started once than a loop of crashes."""
    if not m:
        return False
    if boot and m.get('boot') == boot and isinstance(m.get('mono'), (int, float)):
        return -1 <= mono - m['mono'] < VALABIL_S
    t = m.get('t')
    if not isinstance(t, (int, float)):
        return False
    return acum - t < VALABIL_S
