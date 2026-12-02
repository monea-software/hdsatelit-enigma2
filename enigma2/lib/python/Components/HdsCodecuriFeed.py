# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Completeaza FFmpeg-ul NAND mic prin instalatorul semnat existent.

Bibliotecile sunt cerute explicit, chiar daca dependintele ABI sunt deja
satisfacute. Tranzactia ramane pana la incarcarea bibliotecilor noi de catre
alta sesiune a interfetei; o instalare partiala se reia.
"""
import json
import os

# Numele opkg reale ale ABI FFmpeg9, verificate in controalele pachetelor OE6.
# Numele retetelor (libavcodec etc.) sunt numai Provides, nu chei in feed.
PACHETE = ('ffmpeg', 'libavcodec63', 'libavdevice63', 'libavfilter12', 'libavformat63',
           'libavutil61', 'libswresample7', 'libswscale10')
MARCAJ = 'usr/share/hdsatelit/ffmpeg-varianta'
TRANZACTIE = 'etc/enigma2/hds-ffmpeg-feed.json'
SESIUNE = os.urandom(16).hex()
_CEAS = []


def _cale(rad, nume):
    return os.path.join(rad, nume)


def _citeste(rad, nume):
    try:
        with open(_cale(rad, nume), 'r', encoding='utf-8') as stream:
            return stream.read(16385)
    except (OSError, UnicodeError):
        return ''


def _tranzactie(rad):
    try:
        data = json.loads(_citeste(rad, TRANZACTIE))
        versions = data['versiuni']
        if not isinstance(versions, dict) or set(versions) != set(PACHETE):
            return None
        if not isinstance(data.get('sesiune'), str):
            return None
        if not all(isinstance(v, str) and 0 < len(v) < 256 for v in versions.values()):
            return None
        return data
    except (ValueError, KeyError, TypeError):
        return None


def cerut(rad='/'):
    return (_citeste(rad, MARCAJ).strip() == 'mic'
            or os.path.isfile(_cale(rad, TRANZACTIE)))


def _complet(rad, transaction, installed, A):
    return (_citeste(rad, MARCAJ).strip() == 'complet' and transaction is not None
            and all(name in installed and A.P.compara_versiuni(installed[name], version) >= 0
                    for name, version in transaction['versiuni'].items()))


def lucreaza(rad='/'):
    from Components import HdsLimbaRestaurare as R
    A = R._actualizari()
    pc = A.P.citeste_configurarea(rad)
    installed = dict(A.instalate(rad, pc))
    transaction = _tranzactie(rad)
    if _complet(rad, transaction, installed, A):
        restart = transaction['sesiune'] == SESIUNE
        if not restart:
            os.unlink(_cale(rad, TRANZACTIE))
        return {'gata': True, 'repornire': restart}
    if not transaction and _citeste(rad, MARCAJ).strip() != 'mic':
        if os.path.isfile(_cale(rad, TRANZACTIE)):
            os.unlink(_cale(rad, TRANZACTIE))
        return {'gata': True, 'repornire': False}
    if A.fara_retea(rad) or A.opkg_ocupat(rad) or R._actualizare_in_lucru(A):
        return {'gata': False}

    def verifica_feed(feed, current, updater):
        if not all(name in feed and isinstance(feed[name].get('version'), str)
                   and '.mic' not in feed[name]['version'] for name in PACHETE):
            return False
        versions = {name: feed[name]['version'] for name in PACHETE}
        if any(name in current and updater.P.compara_versiuni(versions[name], current[name]) < 0
               for name in PACHETE):
            return False
        if not any(name not in current or updater.P.compara_versiuni(versions[name], current[name]) > 0
                   for name in PACHETE):
            return False
        R._r()._scrie_json(_cale(rad, TRANZACTIE), {'sesiune': SESIUNE, 'versiuni': versions})
        return True

    result = R._instaleaza(rad, list(PACHETE), verifica_feed=verifica_feed)
    transaction = _tranzactie(rad)
    installed = dict(A.instalate(rad, pc))
    ready = _complet(rad, transaction, installed, A)
    return {'gata': ready, 'repornire': ready, 'amanat': bool(result.get('amanat'))}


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
        if self.lucrare is not None:
            return
        from Components.HdsImportSurse import Lucrare
        self.lucrare = Lucrare(lucreaza, self.gata)

    def gata(self, result, error):
        self.lucrare = None
        if not error and result and result.get('gata'):
            if result.get('repornire'):
                from Components import HdsActualizari
                HdsActualizari.cere_repornirea_imaginii('FFmpeg complet din feed')
            return
        self.ceas.start(300000, True)


def porneste():
    if not _CEAS and cerut():
        _CEAS.append(_Ceas())
