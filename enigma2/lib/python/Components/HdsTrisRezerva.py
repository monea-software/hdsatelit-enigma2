# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Rezerva publica TRIS, opt-in pe identitatea DVB-T; ceasul si toate zap-urile raman pe UI."""
import time
from urllib.request import Request, urlopen

DVB = '1:0:16:66:A000:217C:EEEE0000:0:0:0:'
HLS = 'https://teletris.it/?teletris_hls_proxy=1&source=0&path=%2Fhls%2Femissione%2Flive%2Findex.m3u8'
PALINSESTO = 'https://www.teletris.it/palinsesto/'
EPG = 'https://teletris.it/?teletris_epg=1'
IP = '4097' + DVB[1:] + HLS.replace(':', '%3a') + ':TRIS'


def potrivit(ref):
    p = str(ref or '').split(':')
    try:
        return len(p) >= 10 and tuple(int(x, 16) for x in p[:10]) == tuple(int(x, 16) for x in DVB.split(':')[:10]) and not (p[10] if len(p) > 10 else '')
    except ValueError:
        return False


def acelasi(a, b):
    from urllib.parse import unquote
    def key(ref):
        p = str(ref or '').split(':')
        try:
            return tuple(int(x, 16) for x in p[:10]) + (unquote(p[10] if len(p) > 10 else ''),)
        except ValueError:
            return ()
    return bool(a and b) and key(a) == key(b)


def pentruSetare(ref):
    return potrivit(ref) or acelasi(ref, IP)


def optiune():
    from Components.config import config, ConfigYesNo
    if 'hds_tris_rezerva' not in config.usage.content.items:
        config.usage.hds_tris_rezerva = ConfigYesNo(default=False)
    return config.usage.hds_tris_rezerva


def seteaza(value):
    from Components.config import configfile
    el = optiune()
    el.value = bool(value)
    el.save()
    configfile.save()
    if _paznic is not None:
        if value:
            _paznic.manual, _paznic.attempts = False, 0
        _paznic.tick()
    return bool(el.value)


def descarca(url):
    # Termen si volum finite inclusiv cand gazda nu mai livreaza fluxul.
    deadline = time.monotonic() + 8
    with urlopen(Request(url, headers={'User-Agent': 'Mozilla/5.0 HD-Satelit'}), timeout=3) as response:
        chunks, size = [], 0
        while time.monotonic() < deadline:
            data = response.read1(16384)
            if not data:
                return b''.join(chunks).decode('utf-8-sig', 'replace')
            size += len(data)
            if size > 1024 * 1024:
                raise ValueError('size')
            chunks.append(data)
    raise ValueError('timeout')


def verifica_hls(fetch=descarca):
    """Cel mult doua manifeste; nu descarca filmul si nu porneste bucle de reincercare."""
    from urllib.parse import urljoin
    text = fetch(HLS)
    if '#EXT-X-STREAM-INF:' in text:
        rows = [r.strip() for r in text.splitlines() if r.strip() and not r.startswith('#')]
        if not rows:
            return False
        text = fetch(urljoin(HLS, rows[0]))
    return text.lstrip().startswith('#EXTM3U') and '#EXTINF:' in text


class Paznic:
    def __init__(self, mediu):
        self.m = mediu
        self.ref = ''
        self.gen = None
        self.phase = 'dvb'
        self.lost = None
        self.samples = 0
        self.attempts = 0
        self.next = 0
        self.ticket = None
        self.work = None
        self.probe = None
        self.tp = None
        self.slot = -1
        self.manual = False
        self.switching = False
        self.guide_next = 0
        self.guide_busy = False
        self.guide = []

    def cancel(self):
        if self.phase == 'opening':
            self.phase = 'dvb'
        self.ticket = None
        if self.work is not None:
            self.work.cancel()
            self.work = None
        if self.probe is not None:
            self.probe.anuleaza()
            self.probe = None
        self.lost, self.samples = None, 0

    def owned(self):
        return self.m.generation() == self.gen and self.m.current() == self.ref and not self.m.standby()

    def play(self, ref):
        # evEnd este sincron in playService: evenimentul intern nu anuleaza noua incercare.
        self.switching = True
        try:
            self.m.play(ref)
        except Exception:
            return False
        finally:
            self.switching = False
        self.ref, self.gen = self.m.current(), self.m.generation()
        return acelasi(self.ref, ref)

    def service_ended(self):
        if not self.switching:
            self.cancel()

    def back(self, manual=False):
        self.cancel()
        self.manual = manual
        self.next = self.m.now() + 60
        self.phase = 'dvb'
        if self.owned() and acelasi(self.ref, IP):
            self.play(DVB)

    def failed(self):
        if self.phase != 'ip' or not self.owned():
            return
        self.back()
        self.next = self.m.now() + (60, 120, 300)[min(max(self.attempts - 1, 0), 2)]

    def tick(self):
        current, gen, now = self.m.current(), self.m.generation(), self.m.now()
        if (current, gen) != (self.ref, self.gen):
            self.cancel()
            self.ref, self.gen = current, gen
            self.phase, self.manual, self.attempts, self.next = 'dvb', False, 0, 0
        if self.m.standby():
            self.cancel()
            self.manual = True
            return
        if not self.m.enabled():
            self.back(True)
            return
        if self.manual or not (potrivit(current) or self.phase == 'ip' and acelasi(current, IP)):
            return
        if not self.m.permitted():
            self.cancel()
            return
        if now >= self.guide_next and not self.guide_busy:
            self.guide_next, self.guide_busy = now + 6 * 3600, True
            def guide_done(events):
                self.guide_busy = False
                if events:
                    self.guide = events
                    self.m.import_guide(events)
            self.m.load_guide(guide_done)
        if self.phase == 'ip':
            if now >= self.next and self.probe is None and self.tp:
                self.next = now + 60
                ticket = self.ticket = object()
                def recovered(ok):
                    if self.ticket is not ticket:
                        return
                    self.probe = None
                    if ok and self.owned() and self.m.enabled() and self.m.permitted():
                        self.back()
                probe = self.m.probe(self.slot, self.tp, recovered)
                self.probe = None if getattr(probe, 'finished', False) else probe
            return
        if self.phase == 'opening':
            # Un LOCK revenit inainte de raspunsul HTTP anuleaza trecerea.
            _slot, locked, _tp = self.m.signal()
            if locked is not False:
                self.cancel()
                self.phase = 'dvb'
            return
        slot, locked, tp = self.m.signal()
        if locked is not False or slot < 0 or not tp:
            self.lost, self.samples = None, 0
            return
        self.samples += 1
        if self.lost is None:
            self.lost = now
        if self.samples < 3 or now - self.lost < 6 or now < self.next or self.attempts >= 3:
            return
        self.slot, self.tp, self.phase = slot, tp, 'opening'
        self.attempts += 1
        ticket = self.ticket = object()
        def ready(ok):
            if self.ticket is not ticket:
                return
            self.work, self.ticket = None, None
            self.phase = 'dvb'
            if not self.owned() or not self.m.enabled() or not self.m.permitted():
                return
            _slot, locked, _tp = self.m.signal()
            if ok and locked is False:
                self.next = self.m.now() + (60, 120, 300)[self.attempts - 1]
                if self.play(IP):
                    self.phase, self.next = 'ip', self.m.now() + 60
                    if self.guide:
                        self.m.import_guide(self.guide)
            else:
                self.next = self.m.now() + (60, 120, 300)[self.attempts - 1]
                self.lost, self.samples = None, 0
        self.work = self.m.check(ready)


class Mediu:
    def __init__(self, session):
        self.session = session

    def now(self):
        return time.monotonic()

    def current(self):
        ref = self.session.nav.getCurrentlyPlayingServiceReference()
        return ref.toString() if ref is not None else ''

    def generation(self):
        return getattr(self.session.nav, 'hdsGeneratieZap', 0)

    def standby(self):
        from Screens import Standby
        return Standby.inStandby is not None

    def enabled(self):
        return optiune().value

    def permitted(self):
        from Components.HdsDvbIRezerva import Mediu as Base
        return Base(self.session).schimbarePermisa()

    def signal(self):
        try:
            fe = self.session.nav.getCurrentService().frontendInfo()
            status = fe.getFrontendStatus() or {}
            state = status.get('tuner_state')
            locked = True if state == 'LOCKED' else False if state in ('LOSTLOCK', 'FAILED') else None
            if not state and 'tuner_locked' in status:
                locked = bool(status['tuner_locked'])
            return (fe.getFrontendData() or {}).get('tuner_number', -1), locked, fe.getTransponderData(True)
        except Exception:
            return -1, None, None

    def play(self, ref):
        from enigma import eServiceReference
        self.session.nav.playService(eServiceReference(ref))

    def check(self, done):
        from twisted.internet.threads import deferToThread
        d = deferToThread(verifica_hls)
        d.addCallbacks(lambda ok: done(bool(ok)), lambda failure: done(False))
        return d

    def load_guide(self, done):
        from twisted.internet.threads import deferToThread
        def load():
            from Components.HdsGhidRegional import parse
            return parse(descarca(EPG))
        d = deferToThread(load)
        d.addCallbacks(done, lambda failure: done([]))

    def import_guide(self, events):
        from enigma import eEPGCache
        cache = eEPGCache.getInstance()
        for ref in (DVB, IP):
            cache.importEvents(ref, events)

    def probe(self, slot, tp, done):
        p = ProbaTerestra(slot, tp, done)
        p.porneste()
        return p


class ProbaTerestra:
    """Tuner brut numai liber: niciun zap si nicio oprire de inregistrare."""
    def __init__(self, slot, tp, done):
        self.slot, self.tp, self.done = slot, tp, done
        self.timer = self.channel = self.fe = None
        self.reads = self.locks = 0
        self.finished = False

    def porneste(self):
        try:
            from enigma import eDVBResourceManager, eTimer
            from Components.HdsGasireSemnal import acordeaza_tc
            self.channel = eDVBResourceManager.getInstance().allocateRawChannel(self.slot)
            self.fe = self.channel.getFrontend() if self.channel is not None else None
            if self.fe is None or acordeaza_tc(self.fe, self.tp):
                self.finish(False)
                return
            self.timer = eTimer()
            self.timer.callback.append(self.tick)
            self.timer.start(500, False)
        except Exception:
            self.finish(False)

    def tick(self):
        if self.finished:
            return
        self.reads += 1
        try:
            status = {}
            self.fe.getFrontendStatus(status)
            locked = status.get('tuner_state') == 'LOCKED' or not status.get('tuner_state') and bool(status.get('tuner_locked'))
        except Exception:
            locked = False
        self.locks = self.locks + 1 if locked else 0
        if self.locks >= 2 or self.reads >= 16:
            self.finish(self.locks >= 2)

    def anuleaza(self):
        self.finished = True
        if self.timer is not None:
            self.timer.stop()
        self.channel = self.fe = None

    def finish(self, ok):
        if not self.finished:
            self.anuleaza()
            self.done(ok)


_paznic = _timer = None


def porneste(session):
    global _paznic, _timer
    if _paznic is not None:
        return
    from enigma import eTimer, iPlayableService
    optiune()
    _paznic = Paznic(Mediu(session))
    def tick():
        try:
            _paznic.tick()
        except Exception as error:
            print('[HdsTrisRezerva] %s' % type(error).__name__)
    def event(ev):
        if ev == iPlayableService.evEnd:
            _paznic.service_ended()
        if ev in (iPlayableService.evTuneFailed, iPlayableService.evEOF):
            _paznic.failed()
    session.nav.event.append(event)
    _timer = eTimer()
    _timer.callback.append(tick)
    _timer.start(2000, False)


def inapoi():
    if _paznic is not None:
        _paznic.back(True)


def stare():
    return {'result': True, 'activ': bool(optiune().value), 'faza': _paznic.phase if _paznic else 'dvb', 'ghid': PALINSESTO}
