# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Bounded checks of saved fixed-dish ports, without changing configuration."""
import time

_stari = {}
_lucru = None


def pornita():
    try:
        from Components.config import config
        return bool(config.usage.hds_proba_porturi.value)
    except (AttributeError, KeyError, ImportError):
        return False


def setareSchimbata(element):
    if not element.value:
        if _lucru:
            _lucru.opreste()
        _stari.clear()


def plan(cfg, transpondere):
    if cfg.configMode.value != 'simple':
        return []
    count = {'diseqc_a_b': 2, 'diseqc_a_b_c_d': 4, 'toneburst_a_b': 2}.get(cfg.diseqcMode.value, 0)
    result = []
    for port in 'ABCD'[:count]:
        poz = int(getattr(cfg, 'diseqc' + port).value)
        tps = transpondere(poz) if 0 <= poz < 3600 else []
        # Different bands/polarities provide a second witness, never an empty-port verdict.
        selected = []
        for tp in tps:
            if not selected or (tp['polarisation'], tp['frequency'] > 11700000) != (selected[0]['polarisation'], selected[0]['frequency'] > 11700000):
                selected.append(dict(tp))
            if len(selected) == 2:
                break
        result.append({'port': port, 'pozitie': poz, 'tp': selected,
            'stare': 'nimic_ales' if poz == 3601 else 'neprobat'})
    return result


def stare(slot):
    return [dict((k, v) for k, v in p.items() if k != 'tp') for p in _stari.get(slot, [])]


def text(slot):
    names = {'nimic_ales': _('Nimic ales'), 'neprobat': _('Neprobat'),
        'prins': _('Semnal prins'), 'neconfirmat': _('Fără semnal confirmat'),
        'ocupat': _('Tuner ocupat; proba amânată'), 'cedat': _('Proba oprită pentru redare sau înregistrare')}
    return '; '.join('%s: %s' % (p['port'], names[p['stare']]) for p in stare(slot))


class Proba:
    def __init__(self, ports, acord, blocat, liber, termina, ocupat=lambda: False, acum=time.monotonic):
        self.ports, self.acord, self.blocat = ports, acord, blocat
        self.liber, self.termina, self.ocupat, self.acum = liber, termina, ocupat, acum
        self.candidati = [(p, tp) for p in ports if p['stare'] != 'nimic_ales' for tp in p['tp']]
        self.curent = None
        self.prinderi = 0
        self.sfarsit = False

    def pas(self):
        if self.sfarsit:
            return
        try:
            if self.ocupat():
                for p in self.ports:
                    if p['stare'] == 'neprobat': p['stare'] = 'cedat'
                return self.opreste()
            if self.curent is not None:
                self.prinderi = self.prinderi + 1 if self.blocat() else 0
                if self.prinderi >= 2:
                    self.curent['stare'] = 'prins'
                    self.curent = None
                elif self.acum() < self.termen:
                    return
                else:
                    self.curent = None
            while self.candidati:
                p, tp = self.candidati.pop(0)
                if p['stare'] == 'prins': continue
                self.curent, self.prinderi = p, 0
                self.termen = self.acum() + 8
                if self.acord(tp) == 0:
                    return
                self.curent = None
            for p in self.ports:
                if p['stare'] == 'neprobat': p['stare'] = 'neconfirmat'
            self.opreste()
        except Exception as e:
            print('[HdsProbaPorturi] check failed: %s' % type(e).__name__)
            for p in self.ports:
                if p['stare'] == 'neprobat': p['stare'] = 'cedat'
            self.opreste()

    def opreste(self):
        if not self.sfarsit:
            self.sfarsit = True
            try:
                self.liber()
            finally:
                self.termina()


class Fundal:
    def __init__(self, session, slot, ports):
        from enigma import eTimer
        self.session, self.slot, self.ports = session, slot, ports
        self.raw = self.fe = self.proba = None
        self.termen = time.monotonic() + 60
        self.ceas = eTimer()
        self.ceas.callback.append(self.pas)
        self.ceas.start(2000, True)

    def ocupat(self):
        from Components import HdsTunerB
        from Components.HdsGasireSemnal import _inregistrare_pe_tuner
        return bool(HdsTunerB._motiv_acum() or self.session.nav.getRecordings()
            or _inregistrare_pe_tuner(self.slot) or getattr(self.session, 'hds_quadpip', None))

    def pas(self):
        if not pornita():
            return self.opreste()
        from enigma import eDVBResourceManager
        from Components import HdsGasireSemnal as G
        try:
            if self.proba:
                self.proba.pas()
                return
            if not self.ocupat():
                self.raw = eDVBResourceManager.getInstance().allocateRawChannel(self.slot)
                self.fe = self.raw.getFrontend() if self.raw else None
            if self.fe is None:
                if time.monotonic() < self.termen:
                    self.ceas.start(5000, True)
                    return
                for p in self.ports:
                    if p['stare'] == 'neprobat': p['stare'] = 'ocupat'
                return self.opreste()
            self.proba = Proba(self.ports, lambda tp: G.acordeaza(self.fe, tp),
                self.blocat, self.elibereaza, self.opreste, self.ocupat)
            self.ceas.start(250, False)
            self.proba.pas()
        except Exception as e:
            print('[HdsProbaPorturi] start failed: %s' % type(e).__name__)
            for p in self.ports:
                if p['stare'] == 'neprobat': p['stare'] = 'cedat'
            self.opreste()

    def blocat(self):
        d = {}
        self.fe.getFrontendStatus(d)
        return d.get('tuner_state') == 'LOCKED'

    def elibereaza(self):
        self.fe = self.raw = None

    def opreste(self):
        global _lucru
        if self.proba and not self.proba.sfarsit:
            self.proba.opreste()
            return
        self.ceas.stop()
        self.elibereaza()
        if _lucru is self: _lucru = None
        print('[HdsProbaPorturi] tuner=%d ports=%s' % (self.slot,
            ','.join(p['port'] + ':' + p['stare'] for p in self.ports)))


def dupaSalvare(session, slot):
    global _lucru
    if not pornita():
        return
    from Components.NimManager import nimmanager
    from Components import HdsGasireSemnal as G
    n = nimmanager.nim_slots[slot]
    if n.isFBCLink() or not n.isCompatible('DVB-S'):
        return
    ports = plan(n.config, lambda poz: [p['tp'] for p in G.transpondere(poz, n.isCompatible('DVB-S2'))[0]])
    if _lucru: _lucru.opreste()
    _stari[slot] = ports
    if ports:
        _lucru = Fundal(session, slot, ports)
