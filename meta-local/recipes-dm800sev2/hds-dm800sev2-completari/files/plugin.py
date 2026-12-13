# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Completeaza singur baza NFI mica, prin instalatorul semnat al imaginii."""
PACHETE = ('hds-dm800sev2-completari-continut', 'hds-navigator')
_CEAS = []


def lucreaza(rad='/'):
    from Components import HdsLimbaRestaurare as R
    installed = R._instalate(rad)
    if set(PACHETE).issubset(installed):
        return {'gata': True}
    A = R._actualizari()
    if A.fara_retea(rad) or A.opkg_ocupat(rad) or R._actualizare_in_lucru(A):
        return {'gata': False}
    # Navigatorul in cerere activeaza alegerea NAND/stick pentru tranzactie.
    # Feedul, ABI-ul si sumele sunt verificate de instalatorul existent.
    result = R._instaleaza(rad, list(PACHETE))
    return {'gata': set(PACHETE).issubset(R._instalate(rad)),
            'amanat': bool(result.get('amanat'))}


class Ceas:
    def __init__(self):
        from enigma import eTimer
        self.worker = None
        self.timer = eTimer()
        try:
            self.connection = self.timer.timeout.connect(self.verifica)
        except AttributeError:
            self.timer.callback.append(self.verifica)
        self.timer.start(90000, True)

    def verifica(self):
        if self.worker is None:
            from Components.HdsImportSurse import Lucrare
            self.worker = Lucrare(lucreaza, self.gata)

    def gata(self, result, error):
        self.worker = None
        if error or not result or not result.get('gata'):
            self.timer.start(300000, True)
        else:
            print('[HdsDm800sev2Completari] Completarile sunt instalate.')


def porneste(reason, session=None, **kwargs):
    if reason == 0 and session is not None and not _CEAS:
        try:
            with open('/etc/hdsatelit-model', encoding='utf-8') as stream:
                lines = stream.read().splitlines()
        except OSError:
            return
        if 'machinebuild=dm800sev2' in lines:
            _CEAS.append(Ceas())


def Plugins(**kwargs):
    from Plugins.Plugin import PluginDescriptor
    return [PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, fnc=porneste)]
