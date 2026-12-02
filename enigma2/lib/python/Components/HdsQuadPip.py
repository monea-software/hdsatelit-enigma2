# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""QuadPiP preparation. No model is enabled before a real driver test."""
import os
import re

# OE-Alliance machine features are a candidate list, not hardware evidence.
CANDIDATE = frozenset(('vusolo4k', 'vuuno4k', 'vuuno4kse', 'vuultimo4k',
    'vuduo4k', 'vuduo4kse', 'vuduo4klite'))
CONFIRMATE = frozenset()
NOD_MOD = '/proc/stb/video/decodermode'
# Filled only after the driver's accepted values and restoration are measured.
MODURI = {}


class ModDriver:
    """Restore the exact previous mode on refusal, exception and screen close."""
    def __init__(self, valori=None, citeste=None, scrie=None):
        self.valori = valori
        self.citeste = citeste or self._citeste
        self.scrie = scrie or self._scrie
        self.vechi = None

    @staticmethod
    def _citeste():
        with open(NOD_MOD, 'r', encoding='ascii') as f:
            return f.read(64).strip()

    @staticmethod
    def _scrie(value):
        with open(NOD_MOD, 'w', encoding='ascii') as f:
            f.write(value)

    def intra(self):
        if not self.valori:
            return True
        try:
            old = self.citeste()
            if old not in self.valori:
                return False
            self.vechi = old
            self.scrie(self.valori[1])
            if self.citeste() != self.valori[1]:
                raise IOError('mode refused')
            return True
        except Exception:
            self.iese()
            return False

    def iese(self):
        old, self.vechi = self.vechi, None
        if old is not None:
            try:
                self.scrie(old)
                if self.citeste() != old:
                    raise IOError('mode restore refused')
            except Exception as e:
                print('[HdsQuadPip] driver mode restore failed: %s' % type(e).__name__)
                self.vechi = old
                return False
        return True


def modelCurent():
    from Tools.HardwareInfo import getModelName
    return getModelName()


def noduriNecesare():
    nodes = []
    for i in range(4):
        nodes.append('/dev/dvb/adapter0/video%d' % i)
        nodes.extend('/proc/stb/vmpeg/%d/dst_%s' % (i, name)
            for name in ('left', 'top', 'width', 'height'))
    return nodes


def capabilitati(model=None, exista=None):
    """Only stat fixed hardware nodes. Do not open a decoder or read settings."""
    model = modelCurent() if model is None else model
    exista = os.path.exists if exista is None else exista
    found = {p: bool(exista(p)) for p in noduriNecesare()}
    mode = bool(exista(NOD_MOD))
    confirmed = model in CONFIRMATE and model in CANDIDATE
    return {'model': model, 'candidat': model in CANDIDATE,
        'confirmat': confirmed, 'disponibil': confirmed and all(found.values()),
        'video': [found['/dev/dvb/adapter0/video%d' % i] for i in range(4)],
        'ferestre': [all(found['/proc/stb/vmpeg/%d/dst_%s' % (i, n)]
            for n in ('left', 'top', 'width', 'height')) for i in range(4)],
        'nod_mod': mode}


def mesaj(cap):
    if not cap['candidat']:
        return _('Quad PiP nu este încă pregătit pentru acest model.')
    if not cap['confirmat']:
        return _('Quad PiP așteaptă verificarea pe acest model. Imaginea în imagine rămâne disponibilă ca înainte.')
    if not cap['disponibil']:
        return _('Driverul nu oferă acum patru ferestre video independente.')
    return _('Patru canale simultan, cu sunetul canalului din prima fereastră.')


def referintaDvb(ref):
    """Only literal DVB TV services. No groups, paths, streams or markers."""
    if not isinstance(ref, str) or len(ref) > 180:
        return False
    fields = ref.split(':')
    if len(fields) != 11 or fields[-1] or fields[0] != '1' or fields[1] != '0':
        return False
    if not all(re.fullmatch(r'[0-9a-fA-F]{1,8}', v) for v in fields[:10]):
        return False
    return int(fields[2], 16) in (1, 17, 22, 25, 31, 32, 134, 195)


def permis(ref):
    """No PIN dialog and no bypass, including whitelist and bouquet protection."""
    if not referintaDvb(ref):
        return False
    from Components.config import config
    from Components.ParentalControl import parentalControl
    if not config.ParentalControl.configured.value or not config.ParentalControl.servicepinactive.value:
        return True
    if not parentalControl.configInitialized:
        parentalControl.getConfigValues()
    from enigma import eServiceReference
    return parentalControl.getProtectionLevel(eServiceReference(ref).toCompareString()) == -1


class Redare:
    """Own only the three silent services; never stop the main service or PiP."""
    def __init__(self, play, accepta, eroare=None):
        self.play = play
        self.accepta = accepta
        self.servicii = []
        self.eroare = eroare
        self.generatie = 0
        self.gata = set()

    def porneste(self, refs):
        # Validate everything before disturbing the currently owned services.
        try:
            valid = len(refs) == 3 and all(referintaDvb(r) and self.accepta(r) for r in refs)
        except Exception:
            valid = False
        if not valid:
            return False
        self.opreste()
        generatie = self.generatie
        try:
            for target, ref in enumerate(refs, 1):
                service = self.play(ref)
                if service is None:
                    raise RuntimeError('no service')
                self.servicii.append(service)
                if hasattr(service, 'urmareste'):
                    service.urmareste(lambda reusit, t=target: self.eveniment(generatie, t, reusit))
                if service.setTarget(target) not in (None, 0) or service.start() not in (None, 0):
                    raise RuntimeError('decoder refused')
                if generatie != self.generatie:
                    return False
            return True
        except Exception:
            self.opreste()
            return False

    def opreste(self):
        self.generatie += 1
        self.gata.clear()
        owned, self.servicii = self.servicii, []
        for service in reversed(owned):
            try:
                service.stop()
            except Exception:
                pass

    def eveniment(self, generatie, target, reusit):
        if generatie != self.generatie:
            return
        if reusit:
            self.gata.add(target)
        else:
            self.opreste()
            print('[HdsQuadPip] auxiliary decoder failed: target=%d' % target)
            if self.eroare:
                self.eroare()

    def expirat(self):
        if self.servicii and len(self.gata) != 3:
            self.eveniment(self.generatie, 0, False)


class Serviciu:
    """Independent native navigation keeps asynchronous failures observable."""
    def __init__(self, ref):
        self.ref = ref
        self.nav = None
        self.callback = None

    def urmareste(self, callback):
        self.callback = callback

    def setTarget(self, target):
        from enigma import pNavigation
        self.nav = pNavigation(target)
        self.nav.m_event.get().append(self.eveniment)
        return 0

    def start(self):
        from enigma import eServiceReference
        return self.nav.playService(eServiceReference(self.ref))

    def eveniment(self, event):
        from enigma import iPlayableService
        if self.callback:
            if event == iPlayableService.evTunedIn:
                self.callback(True)
            elif event in (iPlayableService.evTuneFailed, iPlayableService.evEOF, iPlayableService.evEnd, iPlayableService.evStopped):
                self.callback(False)

    def stop(self):
        self.callback = None
        nav, self.nav = self.nav, None
        if nav:
            nav.m_event.get().remove(self.eveniment)
            nav.stopService()


def poateDeschide(session):
    """Shared TV/web guard. Keep existing PiP and timeshift untouched."""
    if not capabilitati()['disponibil']:
        return False
    if getattr(session, 'pipshown', False) or getattr(session, 'hds_quadpip', None):
        return False
    if getattr(session.nav, 'getRecordings', lambda: [])():
        return False
    service = session.nav.getCurrentService()
    timeshift = service and service.timeshift()
    if timeshift and timeshift.isTimeshiftActive():
        return False
    ref = session.nav.getCurrentlyPlayingServiceReference()
    return bool(ref and permis(ref.toString()))
