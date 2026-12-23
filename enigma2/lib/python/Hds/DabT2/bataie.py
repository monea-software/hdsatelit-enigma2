# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Plugin link with the anti-freeze watchdog (common/paznic/paznic.py). Made by hdsatelit.com.

  - an eTimer at 10s writes /tmp/hds-bataie (small JSON, on tmpfs): timestamp, enigma2 pid, and if the motor
    is currently rotating (with remaining time). If enigma2 hangs, the heartbeat stops and the watchdog notices.
  - the /etc/enigma2/hds-paznic.oprit flag tells the watchdog to stand down ("Anti-freeze watchdog" setting to no).
  - after a restart performed by the watchdog, a message is shown at session start (/tmp/hds-paznic.eveniment file). A single
timer per process, held by the coordinator, regardless of how many plugins are installed.

In the HD Satelit (IN_IMAGINE) image nothing from here shows any window on the TV (image rule: no messages about internal
defects): the plugin watchdog does not start in the image (image.starts does not request the heartbeat), the image has its
own watchdog (Components/HdsPaznic.py, hds-watchdog), and the decoder memory is rebuilt by itself
Components/HdsMemorieDriver.py (reboot in standby, with its guards; and during a film). If the heartbeat were started
anyway in the image, the messages "Receiver must be restarted from the menu." and those after restart are not
shown: the event remains only in the watchdog log. In the plugin for other images the messages remain as before.
"""
import json
import os
import time

from . import compat, jurnal
from .limba import IN_IMAGINE, _

# durations (missing image for N s) on the monotonic clock; `t` from the heartbeat file remains wall-clock time (the watchdog compares
# it with its own time)
_monoton = compat.monoton

CALE_BATAIE = '/tmp/hds-bataie'
STEAG_OPRIT = '/etc/enigma2/hds-paznic.oprit'
EVENIMENT = '/tmp/hds-paznic.eveniment'
# decoder/driver events are also written to disk: receiver restart clears /tmp (see paznic.EVENIMENT_DISC)
EVENIMENT_DISC = '/etc/enigma2/hds-paznic.eveniment'
JURNAL_DISC = '/etc/enigma2/hds-paznic.log'
PAS_MS = 10000
# driver memory lost from port 8001 (watchdog, point 6): message shown once, flag stays in /tmp
MEMORIE_ARATAT = '/tmp/hds-memorie-8001.aratat'


def _text_memorie():
    return _('Receptorul trebuie repornit din meniu pentru ca imaginea sa ramana stabila.')



def _scrie_semn(cale):
    try:
        with open(cale, 'w') as f:
            f.write('%d\n' % int(time.time()))
    except (IOError, OSError):
        pass


class Bataie(object):

    def __init__(self, coord):
        self.coord = coord
        self._timer = None
        self._legatura = None         # timer link handler (with object-signals the link lives only as long as it is held)
        self.scrieri = 0
        self.sesiune = None
        self._zero_de_la = None
        self._decodor_aratat = None

    def porneste(self):
        if self._timer is None:
            from enigma import eTimer
            self._timer = eTimer()
            self._legatura = compat.conecteaza_timer(self._timer, self.bate)
        self._timer.start(PAS_MS, False)
        self.bate()

    def stare_rotire(self):
        """(se_roteste, secunde_ramase) from the controllers that are tuning now."""
        for c in list(self.coord.controlori.values()):
            try:
                if getattr(c, 'rotire', False):
                    return True, 60
                t = c.tuner
                if t.stare in ('acord', 'rotire') and t.tinut():
                    ramas = t.ramas_s()
                    return t.stare == 'rotire' or bool(t._asezare), ramas
            except Exception:
                pass
        return False, 0

    def bate(self):
        try:
            rotire, ramas = self.stare_rotire()
            date = {'t': int(time.time()), 'pid': os.getpid(), 'rotire': rotire, 'rotire_ramas_s': ramas,
                    'activ': bool(self.coord.controlor_activ())}
            date.update(self.stare_video())
            tmp = CALE_BATAIE + '.tmp'
            with open(tmp, 'w') as f:
                f.write(json.dumps(date))
            compat.inlocuieste(tmp, CALE_BATAIE)
            self.scrieri += 1
            self.mesaj_decodor()
        except Exception:
            jurnal.eroare('bataie', 'scriere')


    def stare_video(self):
        """For the watchdog: the service should have an image, but is the width 0 for N seconds?"""
        if self.sesiune is None:
            return {}
        from . import captura
        asteptat = captura.video_asteptat(self.sesiune)
        latime = captura.latime_serviciu(self.sesiune) if asteptat else -1
        acum = _monoton()
        if asteptat and latime == 0:
            if self._zero_de_la is None:
                self._zero_de_la = acum
        else:
            self._zero_de_la = None
        return {'video_asteptat': asteptat, 'latime_video': latime,
                'latime_zero_s': int(acum - self._zero_de_la) if self._zero_de_la is not None else 0}

    def mesaj_decodor(self):
        """The watchdog found the decoder without memory: message once per event. We do not restart anything ourselves. In the
        image, no message (see above): remains only in the watchdog log."""
        if IN_IMAGINE:
            return
        try:
            if not os.path.exists(EVENIMENT):
                return
            with open(EVENIMENT) as f:
                date = json.loads(f.read(4096) or '{}')
            fel = date.get('fel')
            if fel not in ('decodor', 'driver', 'memorie') or date.get('t') == self._decodor_aratat:
                return
            self._decodor_aratat = date.get('t')
            if fel == 'memorie':
                # only once per receiver boot, and across interface restarts (flag in /tmp)
                if os.path.exists(MEMORIE_ARATAT):
                    return
                _scrie_semn(MEMORIE_ARATAT)
                text = _text_memorie()
            else:
                text = _('Receptorul trebuie repornit din meniu.')
            from Tools.Notifications import AddPopup
            from Screens.MessageBox import MessageBox
            AddPopup(text, MessageBox.TYPE_WARNING
                     if hasattr(MessageBox, 'TYPE_WARNING') else MessageBox.TYPE_INFO, 0, 'hdsdecodor')
        except Exception:
            jurnal.eroare('bataie', 'mesajul decodorului')


def obtine(coord):
    b = getattr(coord, 'bataie', None)
    if b is None:
        b = Bataie(coord)
        coord.bataie = b
        b.porneste()
    return b


def aplica_setarea(pornit):
    """Setting from the window: sets or removes the watchdog stop flag."""
    try:
        if pornit and os.path.exists(STEAG_OPRIT):
            os.remove(STEAG_OPRIT)
        elif not pornit and not os.path.exists(STEAG_OPRIT):
            with open(STEAG_OPRIT, 'w') as f:
                f.write('oprit din setari\n')
    except Exception:
        jurnal.eroare('bataie', 'steagul paznicului')


def mesaj_dupa_repornire():
    """Text to show if the watchdog restarted enigma2 (once only), otherwise None."""
    return eveniment_dupa_repornire()[0]


def eveniment_dupa_repornire():
    """(text, event timestamp) if the watchdog left an event (once only), otherwise (None, None).

    First /tmp (enigma2 restarted, receiver not). If nothing is in /tmp, but a decoder/driver event remained
    on disk, the receiver was restarted in the meantime: the message says so. Both files are deleted.
    """
    text, t = None, None
    if IN_IMAGINE:
        # in the image without a TV message (see above); files are deleted as in the plugin, event remains in the log
        for cale in (EVENIMENT, EVENIMENT_DISC):
            try:
                if os.path.exists(cale):
                    os.remove(cale)
            except Exception:
                jurnal.eroare('bataie', 'evenimentul paznicului')
        return None, None
    try:
        if os.path.exists(EVENIMENT):
            with open(EVENIMENT) as f:
                date = json.loads(f.read(4096) or '{}')
            os.remove(EVENIMENT)
            text, t = _text_eveniment(date), date.get('t')
    except Exception:
        jurnal.eroare('bataie', 'evenimentul paznicului')
    try:
        if os.path.exists(EVENIMENT_DISC):
            with open(EVENIMENT_DISC) as f:
                date = json.loads(f.read(4096) or '{}')
            os.remove(EVENIMENT_DISC)
            if text is None:
                text, t = _text_eveniment(date, dupa_repornire=True), date.get('t')
    except Exception:
        jurnal.eroare('bataie', 'evenimentul paznicului de pe disc')
    return text, t


def _text_eveniment(date, dupa_repornire=False):
    fel = date.get('fel') if isinstance(date, dict) else None
    if fel == 'memorie':
        if dupa_repornire or os.path.exists(MEMORIE_ARATAT):
            return None
        _scrie_semn(MEMORIE_ARATAT)
        return _text_memorie()
    if dupa_repornire and fel == 'decodor':
        return None     # message appeared during operation (mesaj_decodor); restart solved it
    if dupa_repornire and fel == 'driver':
        return _('Paznicul a gasit data trecuta enigma2 blocat in driver. Receptorul a fost repornit.')
    if fel in ('decodor', 'driver'):
        # driver: watchdog found enigma2 locked in driver (did not exit even at SIGKILL)
        return _('Receptorul trebuie repornit din meniu.')
    if fel == 'repornire':
        return _('Paznicul a repornit interfata: enigma2 nu mai raspundea.')
    if fel == 'limita':
        return _('Paznicul a gasit enigma2 blocat de prea multe ori. Vezi jurnalul paznicului.')
    return None


def citeste_jurnal_disc(linii=200):
    try:
        with open(JURNAL_DISC, 'rb') as f:
            text = f.read(64 * 1024).decode('utf-8', 'replace')
        return '\n'.join(text.splitlines()[-linii:]) or _('Jurnalul e gol.')
    except (IOError, OSError):
        return _('Jurnalul e gol.')
