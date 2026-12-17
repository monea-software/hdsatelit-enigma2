# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Bounded checks of saved fixed-dish ports, without changing configuration."""
import os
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


def ocupat(session, slot):
    from Components import HdsTunerB, HdsGasireSemnal
    return bool(HdsTunerB._motiv_acum() or session.nav.getRecordings()
        or HdsGasireSemnal._inregistrare_pe_tuner(slot) or getattr(session, 'hds_quadpip', None))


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
        return ocupat(self.session, self.slot)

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

# Transport identities from local scans. The installed XML often lacks both IDs.
# MHz, polarisation, ksym/s, TSID, ONID. Use the actual tuning parameters from XML.
_REPERE = {
    192: ((11494, 0, 22000, 1019, 1), (11362, 0, 22000, 1011, 1)),
    130: ((10719, 1, 27500, 11000, 318), (10992, 1, 27500, 12400, 318)),
}


def repere(poz, randuri):
    for mhz, pol, sr, tsid, onid in _REPERE[poz]:
        for row in randuri:
            tp = row['tp']
            if (tp['orbital_position'] == poz and tp['polarisation'] == pol
                    and abs(tp['frequency'] - mhz * 1000) <= 1000 and tp['symbol_rate'] == sr * 1000):
                yield tp, (tsid, onid)
                break


def setari_antena(saved):
    # Location is synchronised independently of the physical inputs.
    return any(key not in ('longitude', 'latitude', 'longitudeOrientation', 'latitudeOrientation')
        for key in saved)


def neconfigurat(cfg):
    # A partial restore, disabled input or an edit in progress also takes priority.
    fields = (cfg.configMode, cfg.diseqcMode, cfg.diseqcA, cfg.diseqcB, cfg.diseqcC, cfg.diseqcD)
    return (not cfg.hdsAlesDeOm.value and not setari_antena(cfg.content.stored_values)
        and all(f.saved_value is None and not f.isChanged() for f in fields)
        and cfg.configMode.value == 'simple' and cfg.diseqcMode.value == 'diseqc_a_b'
        and cfg.diseqcA.value == cfg.diseqcB.value == '3601')


class Detectie:
    """One raw tuner during first setup. Only a complete, verified pair can be saved."""
    def __init__(self, session, slot, manager, probes):
        from enigma import eTimer
        self.session, self.slot, self.manager = session, slot, manager
        self.cfg = manager.nim_slots[slot].config
        self.probes = probes
        self.orders = iter(((192, 130), (130, 192)))
        self.order = self.raw = self.fe = self.attempt = None
        self.done = False
        self.timer = eTimer()
        self.timer.callback.append(self.pas)
        self.timer.start(250, False)

    def permis(self):
        from Components.config import config
        return (config.misc.firstrun.value and self.manager.nim_slots[self.slot].config is self.cfg
            and not getattr(self.manager, 'hdsContractTunerActiv', False)
            and neconfigurat(self.cfg) and not ocupat(self.session, self.slot)
            and not self.session.nav.getCurrentlyPlayingServiceReference())

    def incearca(self):
        from Components import HdsGasireSemnal as G
        while True:
            if self.order is None or not self.remaining:
                order = next(self.orders, None)
                if not order:
                    return self.opreste()
                self.order, self.port = order, 0
                if self.manager.sec.update(probe=(self.slot, order)) is False:
                    return self.opreste()
                self.remaining = list(self.probes[order[0]])
            tp, self.expected = self.remaining.pop(0)
            self.attempt = object()
            self.reply = None
            self.locks = 0
            self.deadline = time.monotonic() + 5
            if G.acordeaza(self.fe, tp) == 0:
                return

    def raspuns(self, attempt, tsid, onid):
        if not self.done and attempt is self.attempt:
            self.reply = (tsid, onid)

    def pas(self):
        if self.done:
            return
        try:
            if not self.permis():
                return self.opreste()
            if self.raw is None:
                from enigma import eDVBResourceManager
                self.raw = eDVBResourceManager.getInstance().allocateRawChannel(self.slot)
                self.fe = self.raw.getFrontend() if self.raw else None
                if self.fe is None:
                    return self.opreste()
                return self.incearca()
            if time.monotonic() >= self.deadline:
                # The native channel holds only one outstanding SDT callback.
                if self.locks >= 2 and self.reply is None:
                    return self.opreste()
                return self.incearca()
            status = {}
            self.fe.getFrontendStatus(status)
            if status.get('tuner_state') != 'LOCKED':
                if self.locks >= 2:
                    return self.opreste()
                self.locks = 0
                return
            self.locks += 1
            if self.locks == 2:
                token = self.attempt
                rc = self.raw.requestTsidOnid(lambda ts, on: self.raspuns(token, ts, on))
                if rc not in (0, None):
                    return self.opreste()
            if self.reply is None:
                return
            if self.reply != self.expected:
                return self.incearca()
            if self.port == 0:
                self.port = 1
                self.remaining = list(self.probes[self.order[1]])
                return self.incearca()
            # A restore or editor may have supplied settings while the tuner was busy.
            from Components.HdsSatelitiImagine import setari_tunere
            if (self.permis() and not os.path.exists('/etc/enigma2/hds-antena-pastrata')
                    and not setari_antena(setari_tunere().get(self.slot, {}))):
                from Components.config import configfile
                self.cfg.diseqcA.value, self.cfg.diseqcB.value = map(str, self.order)
                for field in (self.cfg.configMode, self.cfg.diseqcMode, self.cfg.diseqcA, self.cfg.diseqcB):
                    field.save()
                configfile.save()
                print('[HdsProbaPorturi] tuner=%d verified A=%d B=%d' % ((self.slot,) + self.order))
            self.opreste()
        except Exception as e:
            print('[HdsProbaPorturi] detection stopped: %s' % type(e).__name__)
            self.opreste()

    def opreste(self):
        if self.done:
            return
        self.done = True
        self.timer.stop()
        self.timer.callback.remove(self.pas)
        self.fe = self.raw = None
        if self.order is not None:
            try:
                self.manager.sec.update()
            except Exception as e:
                print('[HdsProbaPorturi] SEC restore failed: %s' % type(e).__name__)


def laPrimaPornire(session, slot):
    from Components.NimManager import nimmanager
    from Components import HdsGasireSemnal as G
    n = nimmanager.nim_slots[slot]
    if (n.isFBCLink() or not n.isCompatible('DVB-S') or not neconfigurat(n.config)
            or os.path.exists('/etc/enigma2/hds-antena-pastrata')):
        return
    probes = {p: list(repere(p, G.transpondere(p, n.isCompatible('DVB-S2'), False)[0])) for p in _REPERE}
    if all(probes.values()):
        return Detectie(session, slot, nimmanager, probes)
