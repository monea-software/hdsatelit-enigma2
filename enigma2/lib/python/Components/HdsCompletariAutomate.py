# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Pachetele scoase pentru loc vin singure pe stocarea externa, din feedul semnat."""
import json
import os
import re

CONFIG = 'etc/hds-completari-automate'
ANUNT = 'etc/enigma2/hds-completari-stick-anunt.json'
_PACHET = re.compile(r'^[a-z0-9][a-z0-9+.-]*$')
_CEAS = []
_VERIFICAT = None


def _(text):
    from Components import HdsLimbaRestaurare as R
    return R._t(text)


def pachete(rad='/'):
    try:
        with open(os.path.join(rad, CONFIG), encoding='utf-8') as stream:
            text = stream.read(16385)
        if len(text) > 16384:
            return []
        names = text.split()
        if len(names) > 256 or any(not _PACHET.fullmatch(n) for n in names):
            return []
        return sorted(set(names))
    except (OSError, UnicodeError):
        return []


def _cheie(rad, names, R):
    # Starea radacinii se schimba si dupa actualizarile fara repornire GUI.
    pc = R._actualizari().P.citeste_configurarea(rad)
    paths = (CONFIG, pc.status_file.lstrip('/'), 'etc/hds-stick/radacina/var/lib/opkg/status')
    stamps = []
    for path in paths:
        try:
            stat = os.stat(os.path.join(rad, path))
            stamps.append((stat.st_mtime_ns, stat.st_size))
        except OSError:
            stamps.append(None)
    return (os.path.abspath(rad), tuple(names), tuple(stamps), R._stick().gasesteStick(rad))


def lucreaza(rad='/'):
    global _VERIFICAT
    from Components import HdsLimbaRestaurare as R
    names = pachete(rad)
    if not names:
        return {'gata': True}
    A = R._actualizari()
    if A.opkg_ocupat(rad) or R._actualizare_in_lucru(A):
        return {'gata': False}
    key = _cheie(rad, names, R)
    if key == _VERIFICAT:
        return {'gata': True}
    # Pachetele ajunse intre timp in imagine sunt actualizate de actualizatorul radacinii.
    root = A.instalate(rad)
    wanted = [n for n in names if n not in root]
    if not wanted:
        _VERIFICAT = key
        return {'gata': True}
    S = R._stick()
    if S.planLoc(0, rad, liber_intern=0)['unde'] != S.STICK:
        return {'gata': False, 'stick_lipsa': True, 'pachete': names}
    if A.fara_retea(rad):
        return {'gata': False}
    result = R._instaleaza(rad, wanted, destinatie_stick=True)
    ready = not result.get('amanat') and not result.get('finale')
    if ready:
        _VERIFICAT = _cheie(rad, names, R)
    return {'gata': ready, 'stick_lipsa': result.get('asteapta_stick', False),
            'puse': result.get('puse', []), 'pachete': names}


def anuntaOData(names, rad='/'):
    """Un singur anunt pentru lista acestui model, pastrat si peste reporniri."""
    from Components import HdsLimbaRestaurare as R
    path = os.path.join(rad, ANUNT)
    try:
        with open(path, encoding='utf-8') as stream:
            if json.load(stream) == names:
                return False
    except (OSError, ValueError):
        pass
    R._r()._scrie_json(path, names)
    return True


class _Ceas:
    def __init__(self):
        from enigma import eTimer
        self.lucrare = None
        self.ceas = eTimer()
        try:
            self.legatura = self.ceas.timeout.connect(self.verifica)
        except AttributeError:
            self.ceas.callback.append(self.verifica)
        self.ceas.start(60000, True)

    def verifica(self):
        if self.lucrare is None:
            from Components.HdsImportSurse import Lucrare
            self.lucrare = Lucrare(lucreaza, self.gata)

    def gata(self, result, error):
        self.lucrare = None
        if not error and result and result.get('stick_lipsa'):
            from Components import HdsLimbaRestaurare as R
            try:
                if R._SESIUNE[0] is not None and anuntaOData(result['pachete']):
                    R._mesaj(_('Completările imaginii se instalează automat pe stick, disc sau card. '
                                 'Când conectezi un suport cu sistem de fișiere ext4 și loc liber, instalarea pornește singură.'))
            except OSError as exc:
                print('[HdsCompletariAutomate] anuntul asteapta: %s' % exc)
        # Fara trafic de retea dupa reusita; cheia verifica numai fisiere locale.
        self.ceas.start(300000, True)


def porneste():
    if not _CEAS and pachete():
        _CEAS.append(_Ceas())


def stickMontat():
    if _CEAS:
        _CEAS[0].ceas.start(1000, True)
    else:
        porneste()
