# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""ECM verdict for the current channel. No raw lines output from the reader.

Reading files and the local API is done in a separate process. Identity and zap timing
are re-verified before publishing. The result contains only numbers, a closed
verdict, and the channel reference, without account names or addresses.
"""
import datetime
import os
import re
import stat
import sys
import threading
import time

_RESULT = r'(timeout|not\s*found|found|cache[0-9]*|rejected\b[^\r\n]{0,96}?)\s*\((\d+)\s*ms\)'
_ECM = re.compile(r'\(([0-9a-f]{4})@[0-9a-f]+/[0-9a-f]+/([0-9a-f]{4})/[^)]*\)\s*:\s*' + _RESULT, re.I)
_ECM_NCAM = re.compile(r'\(P:\s*([0-9a-f]{4}):[0-9a-f]*:([0-9a-f]{4}):[^\n]{0,512}?\b' + _RESULT, re.I)
_ORA = re.compile(r'(?:(\d{4})/(\d\d)/(\d\d)\s+)?(\d\d):(\d\d):(\d\d)(?:\.(\d+))?')
_PROVID = re.compile(r'\((?:P:\s*)?[0-9a-f]{4}[@:]([0-9a-f]{1,6})[/:]', re.I)
CERERI_PRIORITATE = 5
_lacat = threading.RLock()
_date = {}
_controler = None
_api_asteapta = {}
# The "Key cycle check" setting has changed (Components/UsageConfig.py): at the next check, the
# running OSCam/NCam module is restarted when idle, only if its startup would change the file.
_ciclu_cerut = [0]


def ciclu_schimbat():
    _ciclu_cerut[0] += 1


def _randuri_ecm(text):
    """Groups (ECM, time) of the last 500 lines that have both; for the same text as the previous step,
    cached values are used (regex searching 500 lines was the most intensive part of the step)."""
    t = _tinut.get('ecm')
    if t is not None and t[0] == text:
        return t[1]
    rez = []
    seen = set()
    for rand in text.splitlines()[-500:]:
        m, ora = _ECM.search(rand) or _ECM_NCAM.search(rand), _ORA.search(rand)
        if m and ora:
            provider = _PROVID.match(rand, m.start())
            # Keep order for the live verdict, but count identical mirrored lines once.
            rez.append((m.groups() + (int(provider[1], 16) if provider else None,), ora.groups(), rand not in seen))
            seen.add(rand)
    _tinut['ecm'] = (text, rez)
    return rez


def desface(text, sid, caids, dupa, acum=None, ultim=False, istoric=None, primele=None, zap=None):
    """Keep the live verdict strictly post-zap. Collect optional history in the same pass.

    primele keeps the first cache and direct successes since dupa, in ms. zap is (sample time, {}) and
    receives the last reply of each kind up to that PTS sample.
    """
    acum = time.time() if acum is None else acum
    rez = {}
    ultime = {}
    peaks = {} if ultim else None
    observate = {} if ultim else None
    for g, o, unique in _randuri_ecm(str(text)):
        # g = (CAID, SID, result, ms, provider), o = timestamp fields.
        if int(g[1], 16) != sid or int(g[0], 16) not in caids:
            continue
        # A rejected request supersedes a previous success in the display only.
        # Never pass its reason to the UI or change the recovery policy.
        if g[2].lower().startswith('rejected'):
            if not ultim:
                continue
            g = g[:2] + ('notfound',) + g[3:]
        try:
            d = datetime.datetime.fromtimestamp(acum)
            y, mo, day = [int(v) for v in o[0:3]] if o[0] else (d.year, d.month, d.day)
            moment = datetime.datetime(y, mo, day, int(o[3]), int(o[4]), int(o[5])).timestamp()
            if o[6]:
                moment += float('0.' + o[6])
            if not o[0] and moment > acum + 1:
                moment -= 86400
        except (ValueError, OverflowError, OSError):
            continue
        if istoric is not None and 0 <= acum - moment <= 300:
            # Mirrored logs and parallel attempts must not inflate the streak.
            # A success at the same timestamp wins over any negative result.
            evenimente = istoric.setdefault(int(g[0], 16), {})
            ok = g[2].lower().startswith(('found', 'cache'))
            if ok or moment not in evenimente:
                evenimente[moment] = (ok, g[4])
        # Never use pre-zap history as a live verdict.
        if moment < dupa or moment > acum + 1 or acum - moment > (120 if ultim else 30):
            continue
        rezultat = g[2].lower().replace(' ', '')
        try:
            ms = min(int(g[3]), 3600000)
        except ValueError:
            continue
        d = {'caid': int(g[0], 16), 'ms': ms, 'rezultat': rezultat, 't': moment}
        if rezultat.startswith('cache'):
            # Keep the access decision unchanged. Only the latest ECM feeds the video diagnostic.
            d['rezultat'] = 'found'
            if ultim:
                d['sursa'] = rezultat if rezultat in ('cache1', 'cache2', 'cache3') else 'cache'
        if primele is not None and moment <= acum and d['rezultat'] == 'found':
            key = 'primul_cache_ms' if rezultat.startswith('cache') else 'primul_direct_ms'
            la = round((moment - dupa) * 1000)
            primele[key] = min(la, primele.get(key, la))
        # A later success between two polls must not erase a refusal.
        if zap is not None and d['rezultat'] in ('notfound', 'timeout', 'found'):
            limita, raspunsuri = zap
            if raspunsuri.get(d['rezultat'], (0,))[0] <= moment <= limita:
                raspunsuri[d['rezultat']] = (moment, d['caid'], d['ms'])
        if ultim:
            if unique and moment <= acum:
                # Each system has separate success and failure counts and latency peaks.
                counts = observate.get(d['caid'])
                if counts is None:
                    counts = observate[d['caid']] = [0, 0, 0, 0]
                index = 0 if d['rezultat'] == 'found' else 2
                counts[index] += 1
                counts[index + 1] = max(counts[index + 1], d['ms'])
            if acum - moment > 30:
                continue
        # A fast retry can hide a long timeout. Keep display data out of the live decision.
        if ultim and moment <= acum and rezultat in ('timeout', 'notfound'):
            key = (d['caid'], rezultat)
            peaks[key] = max(peaks.get(key, (-1, 0)), (d['ms'], moment))
        if moment >= ultime.get(d['caid'], {}).get('t', 0):
            ultime[d['caid']] = d
        if moment >= rez.get('t', 0):
            rez = d
    # With parallel requests, one CAID may refuse while another provides the key.
    # A fresh good response on another CAID avoids an unnecessary restart.
    if not ultim and rez.get('rezultat') in ('timeout', 'notfound'):
        bune = [d for c,d in ultime.items() if c != rez['caid'] and d['rezultat'] == 'found']
        if bune:
            return max(bune,key=lambda d:d['t'])
    if peaks and rez and rez['t'] <= acum and rez['rezultat'] in ('timeout', 'notfound'):
        timeout = peaks.get((rez['caid'], 'timeout'))
        refused = peaks.get((rez['caid'], 'notfound'))
        if timeout and refused:
            # Valid from the latest reply until the older peak leaves the window.
            rez['maxime_negative'] = (timeout[0], refused[0], rez['t'], min(timeout[1], refused[1]) + 30)
    if ultim and rez and rez['t'] <= acum:
        # Parallel systems can disagree. Only summarize the one shown in the diagnostic.
        counts = observate[rez['caid']]
        if counts[0] and counts[2]:
            rez['mix_ecm'] = tuple(counts)
    return rez


def stare(ref, acum=None):
    acum = time.time() if acum is None else acum
    with _lacat:
        if _date.get('ref') != ref:
            return {}
        legacy_proaspat = 0 <= acum - _date.get('t', 0) <= 30
        mono = time.monotonic()
        if not legacy_proaspat and ('corelare_video' not in _date or
                not 0 <= mono - _date.get('_observat_mono', -1e12) <= 30):
            return {}
        d = dict(_date)
        d.pop('prioritati', None)
        if not legacy_proaspat:
            for key in ('rezultat', 'caid', 'ms'):
                d.pop(key, None)
        if 'corelare_video' in d:
            d['corelare_video'] = dict(d['corelare_video'])
            observed = d.pop('_observat_mono', -1e12)
            age = mono - observed
            video_age = mono - d.pop('_pts_mono', observed)
            c = d['corelare_video']
            peaks = c.pop('_maxime_negative', None)
            if peaks and 0 <= age <= VIDEO_MAX_PAS_S and peaks[2] <= acum <= peaks[3]:
                c['maxime_negative'] = (peaks[0], peaks[1])
            if not 0 <= age <= VIDEO_MAX_PAS_S:
                c.pop('mix_ecm', None)
            elif 'mix_ecm' in c:
                c['mix_ecm'] = tuple(c['mix_ecm'])
            age_ecm = c['ecm_varsta_ms'] / 1000. + age if c['ecm_varsta_ms'] >= 0 else -1
            c['ecm_varsta_ms'] = int(age_ecm * 1000) if 0 <= age_ecm <= 30 else -1
            if not 0 <= age_ecm <= CORELARE_S:
                c.pop('sursa', None)
                c['verdict'] = 'pts_indisponibil' if c['video'] == 'indisponibil' else 'necorelat'
                c['progres_fata_ecm'] = 'necorelat'
            if not 0 <= video_age <= VIDEO_MAX_PAS_S:
                negativ = c['ecm'] in ('notfound', 'timeout') and 0 <= age_ecm <= CORELARE_S
                c.update(video='indisponibil', progres_fata_ecm='necorelat', verdict=(
                    'ecm_refuzat' if c['ecm'] == 'notfound' else 'ecm_expirat') if negativ else 'pts_indisponibil')
        return d


def text(ref, traduce=lambda s: s):
    d = stare(ref)
    c = d.get('corelare_video')
    if c:
        return text_corelare(c, traduce)
    if d.get('rezultat') not in ('timeout', 'notfound'):
        return ''
    motiv = traduce('răspuns expirat') if d['rezultat'] == 'timeout' else traduce('cheie refuzată')
    return traduce('Sursa accesului nu a dat cheia pentru acest canal: CAID %04X, %s, %d ms.') % (
        d['caid'], motiv, d['ms'])


VIDEO_MAX_PAS_S = 4.0
VIDEO_BLOCAT_S = 6.0
CORELARE_S = 6.0
PTS_MODUL = 1 << 33


class ProgresVideo:
    """A single bounded series, monotonic clock. Does not prove HDMI frames."""
    def __init__(self):
        self.ultim = None
        self.fix_de = None
        self.miscari = 0
        self.progres_la = None
        self.miscare_de = self.progres_de = None
        self.pornire = {}
        self.ecm_fix = {}
        self.raportat = None
        self.durata_fix = 0

    def jurnal(self, pts, mono, wall, raspunsuri):
        """Track the parent's actual sample times, independently of reader latency."""
        video = self.pas(pts, mono)['video']
        if video in ('indisponibil', 'discontinuitate') or (self.fix_de == mono and not self.miscari):
            self.ecm_fix.clear()
            self.raportat = None
            return
        if self.miscari:
            self.ecm_fix.clear()
            if video == 'progres' and self.raportat is not None:
                self.raportat = None
                return 'PTS progres fix_ms=%d' % self.durata_fix
            return
        if self.raportat is not None and self.raportat[0] != self.fix_de:
            self.raportat = None
            self.ecm_fix.clear()
        durata = mono - self.fix_de
        for tip, (moment, caid, ms) in raspunsuri.items():
            if tip in ('notfound', 'timeout', 'found') and 0 <= wall - moment <= durata:
                offset = round((durata - (wall - moment)) * 1000)
                if offset >= self.ecm_fix.get(tip, (-1,))[0]:
                    self.ecm_fix[tip] = (offset, caid, ms)
        if video != 'blocat':
            return
        self.durata_fix = int(durata * 1000)
        # At most one initial line and one update per new outcome per stationary interval.
        semn = self.fix_de, len(self.ecm_fix)
        if self.raportat == semn:
            return
        self.raportat = semn
        ordine = sorted(self.ecm_fix.items(), key=lambda item: item[1][0])
        rez = ','.join('%s/%04X/%dms@+%dms' % (tip, caid, ms, offset)
                       for tip, (offset, caid, ms) in ordine)
        return 'PTS fix fix_ms=%d ecm=%s' % (self.durata_fix, rez or '-')

    def pas(self, pts, mono):
        vechi = self.ultim
        self.ultim = None
        if not isinstance(pts, int) or not 0 < pts < PTS_MODUL:
            self.fix_de = self.progres_la = None
            self.miscare_de = self.progres_de = None
            self.miscari = 0
            return self.date('indisponibil')
        self.ultim = (pts, mono)
        if vechi is None or not 0 < mono - vechi[1] <= VIDEO_MAX_PAS_S:
            self.fix_de, self.miscari, self.progres_la = mono, 0, None
            self.miscare_de = self.progres_de = None
            return self.date('asteptare')
        delta = (pts - vechi[0]) % PTS_MODUL
        if delta > int((mono - vechi[1]) * 90000 * 2 + 9000):
            self.fix_de, self.miscari, self.progres_la = mono, 0, None
            self.miscare_de = self.progres_de = None
            return self.date('discontinuitate')
        if delta:
            self.fix_de = mono
            self.miscari = min(2, self.miscari + 1)
            if self.miscari == 2:
                self.progres_la = mono
                self.progres_de = self.miscare_de
            self.miscare_de = vechi[1]
            return self.date('progres' if self.miscari == 2 else 'asteptare')
        self.miscari = 0
        self.miscare_de = None
        return self.date('blocat' if mono - self.fix_de >= VIDEO_BLOCAT_S else 'asteptare')

    def date(self, video):
        return {'video': video, 'progres_mono': self.progres_la,
                'progres_de_mono': self.progres_de,
                'fix_de_mono': self.fix_de}


def coreleaza(ecm, video, wall, mono):
    """The two axes remain distinct, including refusal after previous progress."""
    v = video['video']
    r = ecm.get('rezultat', 'necunoscut')
    varsta = wall - ecm.get('t', -1e12)
    proaspat = 0 <= varsta <= CORELARE_S
    progres = video.get('progres_mono')
    relatie = 'necorelat'
    moment_ecm = mono - varsta
    if proaspat and progres is not None and 0 <= mono - progres <= CORELARE_S:
        inceput = video.get('progres_de_mono')
        relatie = ('anterior' if progres < moment_ecm else
                   'dupa' if inceput is not None and inceput >= moment_ecm else 'suprapus')
    if r in ('notfound', 'timeout') and proaspat:
        verdict = 'ecm_refuzat' if r == 'notfound' else 'ecm_expirat'
    elif v == 'indisponibil':
        verdict = 'pts_indisponibil'
    elif r == 'found' and proaspat and v == 'blocat' and video.get('pts_mono', mono) >= moment_ecm:
        verdict = 'ecm_reusit_video_blocat'
    elif r == 'found' and proaspat and v == 'progres' and relatie == 'dupa':
        verdict = 'progres_confirmat'
    else:
        verdict = 'necorelat'
    date = {'ecm': r, 'video': v, 'verdict': verdict, 'progres_fata_ecm': relatie,
            'ecm_varsta_ms': int(varsta * 1000) if 0 <= varsta <= 30 else -1,
            'caid': ecm.get('caid'), 'ms': ecm.get('ms')}
    if proaspat and r == 'found' and 'sursa' in ecm:
        date['sursa'] = ecm['sursa']
    return date


def text_corelare(c, traduce=lambda s: s):
    # Translation is injected by the same TV/web state as the existing ECM text.
    _ = traduce
    acces = {
        'ecm_refuzat': _('Acces: cheia a fost refuzată în intervalul măsurat.'),
        'ecm_expirat': _('Acces: răspunsul a expirat în intervalul măsurat.'),
        'ecm_reusit_video_blocat': _('Acces: cheie primită, dar PTS video stă pe loc de cel puțin 6 secunde.'),
        'progres_confirmat': _('Acces: cheie primită și progres PTS video măsurat după răspuns.'),
    }
    parti = []
    if c['verdict'] in acces:
        parti.append(acces[c['verdict']])
        if c.get('caid') is not None and c.get('ms') is not None:
            parti.append(_('Răspuns de acces: CAID %04X, %d ms.') % (c['caid'], c['ms']))
    elif (c['ecm'] == 'timeout' and 0 <= c.get('ecm_varsta_ms', -1) <= 30000
          and c.get('caid') is not None and c.get('ms') is not None):
        # A stationary PTS may only be confirmed after the live correlation window.
        # Show the last logged timeout as history without extending the verdict.
        parti.append(_('Ultima cerere de acces înregistrată a expirat acum %d s (CAID %04X, %d ms).')
                     % (c['ecm_varsta_ms'] // 1000, c['caid'], c['ms']))
    elif c['ecm'] == 'found':
        parti.append(_('Acces: cheia primită nu confirmă singură continuitatea imaginii.'))
    if c.get('sursa'):
        parti.append(_('Sursa răspunsului: %s.') % c['sursa'])
    if c['video'] == 'indisponibil':
        parti.append(_('PTS video indisponibil; continuitatea imaginii nu poate fi măsurată.'))
    elif c['verdict'] not in ('ecm_reusit_video_blocat', 'progres_confirmat'):
        parti.append({
            'progres': _('PTS video avansează în intervalul măsurat.'),
            'blocat': _('PTS video stă pe loc de cel puțin 6 secunde.'),
            'discontinuitate': _('PTS video a fost resetat; măsurarea reîncepe.'),
            'asteptare': _('Progresul PTS video nu este încă confirmat.'),
        }[c['video']])
    if c['progres_fata_ecm'] == 'anterior':
        parti.append(_('Ultimul progres confirmat este anterior răspunsului de acces.'))
    if 'maxime_negative' in c:
        parti.append(_('CAID %04X, maxime în ultimele 30 s. Expirare %d ms, refuz %d ms.')
                     % (c['caid'], *c['maxime_negative']))
    if c.get('mix_ecm'):
        parti.append(_('Jurnal ECM (CAID %04X, cel mult 2 min) | Reușite %d (max. %d ms) | Eșecuri %d (max. %d ms).')
                     % (c['caid'], *c['mix_ecm']))
    cache = c.get('primul_cache_ms')
    direct = c.get('primul_direct_ms')
    progres = c.get('primul_progres_ms')
    if (cache is not None and direct is not None and progres is not None
            and direct <= progres and direct - cache >= VIDEO_BLOCAT_S * 1000):
        parti.append(_('De la pornirea canalului am observat primul răspuns din cache la %d ms, primul răspuns direct la %d ms și primul progres PTS la %d ms.') % (cache, direct, progres))
    return ' '.join(parti)


def citeste_pts_video():
    """Sample the main ARM decoder from a worker using an existing FD only.

    Reject ambiguous devices and slow samples. The ioctl cannot be cancelled.
    """
    import platform
    if platform.machine().lower() not in ('armv7l', 'armv8l', 'aarch64'):
        return None
    fd = None
    try:
        import fcntl
        import struct
        try:
            with open('/proc/device-tree/compatible', 'rb') as f:
                compat = f.read(4096).lower()
        except OSError:
            compat = b''
        hisi = b'hisilicon' in compat or b'hi3798' in compat
        if not hisi and not re.search(rb'(?:^|\x00)brcm,bcm7[0-9]{3,4}s?(?:\x00|$)', compat):
            with open('/proc/stb/info/chipset', 'rb') as f:
                if not re.fullmatch(rb'bcm7[0-9]{3,4}s?', f.read(64).strip().lower()):
                    return None

        def decoder_fd(number):
            # Broadcom read-only observers can reject VIDEO_GET_PTS with EPERM.
            return hisi or (fcntl.fcntl(number, fcntl.F_GETFL) & os.O_ACCMODE) == os.O_RDWR

        candidati = []
        with os.scandir('/proc/self/fd') as fisiere:
            for n, entry in enumerate(fisiere):
                if n >= 512:
                    return None
                try:
                    cale = os.readlink(entry.path)
                    if re.fullmatch(r'/dev/dvb/adapter[0-9]+/video0', cale) and decoder_fd(int(entry.name)):
                        candidati.append((int(entry.name), cale))
                except (OSError, ValueError):
                    continue
        if len(candidati) != 1:
            return None
        sursa, cale = candidati[0]
        fd = os.dup(sursa)
        st = os.fstat(fd)
        if not stat.S_ISCHR(st.st_mode) or os.readlink('/proc/self/fd/%d' % fd) != cale or not decoder_fd(fd):
            return None
        date = bytearray(8)
        inceput = time.monotonic()
        # Linux ARM _IOR('o',57,__u64), as in decoder.cpp.
        fcntl.ioctl(fd, 0x80086f39, date, True)
        if time.monotonic() - inceput > 0.25:
            return None
        pts = struct.unpack('=Q', date)[0]
        return pts if 0 < pts < PTS_MODUL else None
    except (ImportError, OSError, ValueError):
        return None
    finally:
        if fd is not None:
            os.close(fd)


class CronologieAcces:
    """Latest native observations, on the same monotonic clock as the PTS samples."""
    def __init__(self, citeste):
        self.citeste = citeste
        self.selectie = None
        self.ultime = {}
        self.asteapta = []
        self.date = dict(events=[], truncated=False)

    def pas(self, inceput, acum, anterior, vechi, pts):
        instant = self.citeste()
        # A late subscription may first appear during this probe.
        if instant is None:
            return self.selectie is None
        if not isinstance(instant, tuple) or len(instant) != 7 or any(type(v) is not int or v < 0 for v in instant):
            return False
        generatie, selectie, ecm, mesaj, soft, intrare, iesire = instant
        identitate = (generatie, selectie, soft)
        if not generatie or not selectie or soft not in (0, 1) or self.selectie not in (None, identitate):
            return False
        self.selectie = identitate
        self.date['path'] = 'software' if soft else 'direct'
        # Only a pair sampled after the observation can establish a change.
        # A gap, missing PTS or discontinuity ends that comparison.
        valid = type(pts) is int and 0 <= pts <= 0x7fffffff
        if self.asteapta:
            if not valid or vechi is None or anterior is None or not 0 < acum - anterior <= .100:
                self.asteapta.clear()
            elif pts != vechi:
                if (pts - vechi) % (1 << 31) <= (acum - anterior) * 180000 + 9000:
                    for eveniment in self.asteapta:
                        eveniment['pts_change_ms'] = round((acum - inceput) * 1000)
                self.asteapta.clear()
        for tip, t in (('ecm_info', ecm), ('cw_notice', mesaj), ('software_return', iesire)):
            if t <= max(self.ultime.get(tip, 0), inceput * 1000) or t < selectie or t > acum * 1000:
                continue
            if tip == 'software_return' and not (soft and selectie <= intrare <= t):
                continue
            self.ultime[tip] = t
            if len(self.date['events']) >= 12:
                self.date['truncated'] = True
                continue
            eveniment = dict(stage=tip, at_ms=round(t - inceput * 1000))
            if tip == 'software_return':
                eveniment['dispatch_ms'] = t - intrare
            self.date['events'].append(eveniment)
            if valid and 0 <= acum * 1000 - t <= 100:
                self.asteapta.append(eveniment)
        return True


_cozi = {}
COADA_MIN_S = 2.0


def _coada(cale):
    """Unchanged queue is not re-read; update is at most once every two seconds."""
    acum = time.monotonic()
    vechi = _cozi.get(cale)
    try:
        st = os.stat(cale)
        if time.time() - st.st_mtime > 30:
            _cozi.pop(cale, None)
            return ''
        semn = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
        if vechi is not None and (semn == vechi[1] or 0 <= acum - vechi[0] < COADA_MIN_S):
            return vechi[2]
        # Reuse existing listener without importing the update subsystem.
        import sys
        activitate = sys.modules.get('Components.HdsActualizari')
        if activitate is not None and activitate.fara_taste_de() < 3:
            return vechi[2] if vechi is not None else ''
        with open(cale, 'rb') as f:
            f.seek(max(0, st.st_size - 65536))
            text = f.read(65536).decode('utf-8', 'replace')
        if len(_cozi) >= 16:
            _cozi.pop(next(iter(_cozi)))
        _cozi[cale] = (acum, semn, text)
        return text
    except OSError:
        _cozi.pop(cale, None)
        return ''


# PRF0112B: check thread starts at 2 s; on the receiver, one step costs ~0.14 s of CPU (configuration split twice,
# filter on the entire log, ECM search on 500 lines), and in the interface ~0.43 s (19% of a core, even on FTA
# channels). The results below are functions of text only: they are cached for the SAME text (exact equality, one
# line cached), so the verdict remains identical, only repetitive work on the same content is eliminated.
_tinut = {}


def _sectiuni_tinute(continut):
    """L._sections(content)[1] for the same content as the previous step, without a new split."""
    from Components import HdsAccesLocal as L
    t = _tinut.get('sectiuni')
    if t is not None and t[0] == continut:
        return t[1]
    rez = L._sectiuni(continut)[1]
    _tinut['sectiuni'] = (continut, rez)
    return rez


def citeste_modul(sistem, modul, jurnal=True, brut=False, cronologie=None):
    """On wire: configuration of the chosen process, then local log or local API. With log=False, only the
    configuration location ('', loc): what is needed for file signatures when the channel has no ECM check."""
    from Components import HdsModuleAcces as H, HdsAccesLocal as L
    loc = H._loc_acces_local(sistem, modul.cale, modul.pids)
    if loc is None:
        return '', None
    if not jurnal:
        return '', loc
    dosar, familie = loc
    cale = sistem.cale(os.path.join(dosar, familie + '.conf'))
    continut = L._citeste(cale)
    loguri = []
    for s in _sectiuni_tinute(continut):
        if s['nume'] == b'global':
            loguri.extend(os.fsdecode(p.strip()) for p in s['valori'].get(b'logfile', b'').split(b';'))
    loguri.append('/tmp/' + modul.sufix + '.log')
    if brut:
        # On-demand diagnostic: at most four local queues, without API or filtered ECM lines.
        loguri = list(dict.fromkeys(loguri))[:4]
    coada = _coada_carduri if brut else _coada
    cai = [sistem.cale(p) for p in loguri if p.startswith('/')]
    texte = [coada(p) for p in cai]
    text_log = '\n'.join(t for t in texte if t)
    if brut:
        return text_log, (dosar, familie)
    key = (modul.sufix, tuple(modul.pids))
    if not text_log and not sistem.radacina.rstrip('/\\') and time.time() >= _api_asteapta.get(key, 0):
        from Components import HdsJurnalModul as J
        i = J.interfata_pentru(modul.sufix, modul.pids[0], H, sistem)
        if i:
            r = J.citeste(i['port'], i.get('protocol') or 'http', modul.sufix, randuri=100)
            text_log = '\n'.join(r.get('jurnal') or [])
            if r.get('eroare') == J.PAROLA:
                _api_asteapta[key] = time.time() + 600
            if len(_api_asteapta) > 16:
                _api_asteapta.pop(next(iter(_api_asteapta)))
    local = numai_local(text_log, continut)
    if cronologie is not None:
        cronologie.observa(key, cai, text_log, local, continut, sistem)
    return local, (dosar, familie)


def numai_local(text_log, configurare):
    """The log may contain network clients. We keep only the DVB API account."""
    t = _tinut.get('local')
    if t is not None and t[0] == text_log and t[1] == configurare:
        return t[2]
    dvb = [s for s in _sectiuni_tinute(configurare) if s['nume'] == b'dvbapi']
    if not dvb:
        rez = ''
    else:
        user = dvb[-1]['valori'].get(b'user', b'dvbapi').decode('utf-8', 'replace')
        if not user:
            rez = ''
        else:
            tipar = re.compile(r'\(ecm\)\s+' + re.escape(user) + r'\s+\(')
            rez = '\n'.join(line for line in text_log.splitlines() if tipar.search(line))
    _tinut['local'] = (text_log, configurare, rez)
    return rez


_proba_activa = threading.Lock()


def _config_proba(continut, jurnal):
    """Keep original lines, including spaces, comments, and multiple destinations."""
    from Components import HdsAccesLocal as L
    randuri, sectiuni = L._sectiuni(continut)
    globale = [s for s in sectiuni if s['nume'] == b'global']
    if len(globale) > 1:
        raise ValueError('global ambiguu')
    nl = b'\r\n' if b'\r\n' in continut else b'\n'
    prefix = b'# ' + os.fsencode(os.path.basename(os.path.dirname(jurnal))) + b' '
    bloc = b'logfile = ' + os.fsencode(jurnal) + nl + b'disablelog = 0' + nl
    if globale:
        s = globale[0]
        i = s['inceput'] + 1
        if not randuri[i-1].endswith(b'\n'):
            bloc = nl + bloc
        for k in range(i, s['sfarsit']):
            if re.match(rb'\s*(logfile|disablelog)\s*=', randuri[k], re.I):
                randuri[k] = prefix + randuri[k]
    else:
        i = 0
        bloc = b'[global]' + nl + bloc
    randuri.insert(i, bloc)
    return b''.join(randuri), bloc, prefix


def _verdict_proba(canal, jurnal, configurare, inceput):
    # New private file, only from this boot. Log time may be without fractions.
    _, sid, tsid, onid, caids = canal[:5]
    identitate = 'SID=%04X TSID=%04X ONID=%04X' % (sid, tsid, onid)
    text = _coada_carduri(jurnal)
    if not text:
        return 1, identitate + ' jurnal gol sau indisponibil'
    local = numai_local(text, configurare)
    rezultate = []
    for caid in sorted(set(caids)):
        d = desface(local, sid, (caid,), int(inceput))
        if d:
            rezultate.append('CAID=%04X %s %d ms' % (caid, d['rezultat'], d['ms']))
    return 0, identitate + ' ' + (', '.join(rezultate) or 'fara ECM local observat')


def proba_jurnal(canal, reporneste, stop):
    """A single 15 s window. Restoration does not depend on the next team request."""
    import tempfile
    from Components import HdsModuleAcces as H, HdsAccesLocal as L
    if not _proba_activa.acquire(False):
        return 1, 'proba deja in curs'
    try:
        x = canal()
        if not x or not x[4] or stop.is_set():
            return 1, 'canal DVB codat indisponibil sau receptor ocupat'
        sistem = H.SistemAcces()
        e = H.citeste(sistem, 'softcam').ales_emulator()
        if not e or not e.pids or H.in_curs() or H._import_ocupat():
            return 1, 'modul oprit sau ocupat'
        loc = H._loc_acces_local(sistem, e.cale, e.pids)
        if not loc:
            return 1, 'configurare nerecunoscuta'
        conf = sistem.cale(os.path.join(loc[0], loc[1] + '.conf'))
        dosar = os.path.dirname(conf)
        def ales():
            return H._ales_pentru_profil(sistem, 'softcam', e.sufix) and not H.in_curs()
        with tempfile.TemporaryDirectory(prefix='hds-ecm-') as tmp:
            jurnal = os.path.join(tmp, 'proba.log')
            with L._lacat(dosar):
                original = L._citeste(conf)
                nou, bloc, prefix = _config_proba(original, jurnal)
                L._scrie(conf, original, nou, valideaza=lambda: ales() and not stop.is_set(), temporar=True)
            pornire = False
            try:
                rez = 1, 'proba anulata'
                if not stop.is_set() and ales():
                    pornire = True
                    inceput = time.time()
                    if not reporneste(e.sufix, False):
                        rez = 1, 'repornirea pentru proba a esuat'
                    elif not stop.wait(15):
                        if canal() != x or not ales():
                            rez = 1, 'canalul sau modulul s-a schimbat'
                        else:
                            rez = _verdict_proba(x, jurnal, original, inceput)
            except Exception:
                rez = 1, 'proba intrerupta'
            finally:
                with L._lacat(dosar):
                    actual = L._citeste(conf)
                    # Do not cancel other edits (e.g. in another section) during the probe.
                    citit = actual
                    if bloc not in actual and os.fsencode(jurnal) in actual:
                        # An editor realigned the keys. Delete only this probe's pair.
                        tipar = rb'(?im)^[ \t]*logfile[ \t]*=[ \t]*' + re.escape(os.fsencode(jurnal)) + \
                            rb'[ \t]*\r?\n[ \t]*disablelog[ \t]*=[ \t]*0[ \t]*\r?\n'
                        actual = re.sub(tipar, lambda _: bloc, actual, count=1)
                    restaurat = actual.replace(bloc, b'', 1).replace(prefix, b'')
                    if os.fsencode(jurnal) in restaurat:
                        raise ValueError('jurnal schimbat in timpul probei')
                    L._scrie(conf, citit, restaurat, temporar=True)
                if pornire:
                    for _ in range(10):
                        if not H.in_curs():
                            break
                        time.sleep(0.2)
                    if not ales() or not reporneste(e.sufix, True):
                        rez = 1, 'configurare restaurata, repornirea de revenire neconfirmata'
            return rez
    except (OSError, ValueError):
        return 1, 'verifica restaurarea configurarii modulului'
    finally:
        _proba_activa.release()


DESCOPERIRE_S = 300
DESCOPERIRE_GOL_S = 60
DESCOPERIRE_MIN_S = 10     # A module that loops (new PID every few seconds) does not request discovery at every step.


def _module_vii(module, exista=None):
    """All known module processes still exist (a stat on /proc/<pid>, no reading)."""
    exista = exista or os.path.exists
    for e in module:
        for pid in (e.pids or ()):
            if not exista('/proc/%s' % pid):
                return False
    return True


def _tcp_stabilite(sistem, pids):
    """Return only established socket identities owned by the selected processes."""
    proprii = set()
    for pid in pids:
        baza = '/proc/%d/fd' % pid
        fisiere = sistem.listeaza(baza)
        if len(fisiere) > 256:
            return None
        for fd in fisiere:
            tinta = sistem.legatura(baza + '/' + fd)
            if tinta.startswith('socket:[') and tinta.endswith(']'):
                proprii.add(int(tinta[8:-1]))
    stabilite = set()
    if proprii:
        for cale in ('/proc/net/tcp', '/proc/net/tcp6'):
            try:
                text = sistem.citeste(cale, 131072)
            except FileNotFoundError:
                if cale.endswith('6'):
                    continue
                raise
            if len(text) >= 131072 or not text.endswith('\n'):
                return None
            randuri = text.splitlines()
            if 'local_address' not in randuri[0]:
                return None
            for rand in randuri[1:]:
                campuri = rand.split()
                if len(campuri) < 10:
                    return None
                if campuri[3] == '01':
                    inode = int(campuri[9])
                    if inode in proprii:
                        stabilite.add(inode)
    return sorted(stabilite) if len(stabilite) <= 128 else None


def _procese_tcp(sistem, pids):
    # Discovery is cached. Check field 22 for PID reuse and ignore exited processes.
    procese = []
    for pid in pids:
        try:
            rand = sistem.citeste('/proc/%d/stat' % pid, 4096)
        except (FileNotFoundError, ProcessLookupError):
            continue
        procese.append((pid, int(rand.rsplit(')', 1)[1].split()[19])))
    return procese


def _mostra_tcp(sistem, module):
    """A missing process or a partial read must not look like a lost connection."""
    pids = sorted({pid for e in module for pid in e.pids})
    if len(pids) > 8:
        return None, None
    try:
        initial = _procese_tcp(sistem, pids)
        if not initial:
            return [], None
        try:
            tcp = _tcp_stabilite(sistem, (pid for pid, _ in initial))
        except (OSError, ValueError):
            tcp = None
        final = _procese_tcp(sistem, pids)
        return final, tcp if initial == final else None
    except (OSError, ValueError, IndexError):
        return None, None


def _jurnal_tcp(controler, captura, mostra, date):
    """Log changes and a sparse heartbeat, never a transport or playback diagnosis."""
    procese, tcp = mostra
    anterior = getattr(controler, '_ultim_tcp', None)
    if not anterior or anterior[0] != captura:
        anterior = None
        if not procese:
            return
    c = date['corelare_video']
    mono = date['_observat_mono']
    stare = (procese, tcp, c['ecm'], c['video'])
    if anterior:
        vechi, cand = anterior[1:]
        if stare == vechi and (not procese or 0 <= mono - cand < 60):
            return
    else:
        vechi = stare
    controler._ultim_tcp = (captura, stare, mono)
    pid = '?' if procese is None else ','.join(str(p) for p, _ in procese) or '-'
    schimbat = '?' if procese is None or vechi[0] is None else int(procese != vechi[0])
    inlocuit = '?' if tcp is None or vechi[1] is None else int(tcp != vechi[1])
    from Components import HdsJurnal
    HdsJurnal.info('zap', 'acces-tcp',
        'generatie=%d mono_ms=%d pid=%s proces_schimbat=%s tcp_established=%s tcp_schimbat=%s '
        'ecm=%s ecm_varsta_ms=%d pts=%s' %
        (date['generatie'], int(mono * 1000), pid, schimbat, '?' if tcp is None else len(tcp),
         inlocuit, c['ecm'], c['ecm_varsta_ms'], c['video']))


def semn_fisiere(sistem, loc):
    from Components import HdsModuleAcces as H
    return H.semn_acces_local(sistem, loc)


def prioritati_ecm(sistem, modul, loc, istoric, sid, acum):
    """Use final DVB API replies across all readers, never per-reader diagnostics."""
    if not istoric or not loc or not modul.pids or modul.fel != 'softcam':
        return
    ultime, esecuri = {}, {}
    for c, evenimente in istoric.items():
        ore = sorted(evenimente, reverse=True)[:CERERI_PRIORITATE]
        ultime[c] = (ore[0],) + evenimente[ore[0]]
        if len(ore) == CERERI_PRIORITATE and not any(evenimente[t][0] for t in ore):
            esecuri[c] = ore[-1]
    if not esecuri:
        return
    from Components import HdsOrdineAcces as O
    cale = sistem.cale(os.path.join(loc[0], loc[1] + '.dvbapi'))
    try:
        st = os.stat(cale)
        if not stat.S_ISREG(st.st_mode) or st.st_size > O.DVBAPI_MAXIM:
            return
        inceput = max(st.st_mtime, _pornit_carduri(sistem, modul.pids, acum) or 0)
        esecuri = {c for c, t in esecuri.items() if t >= inceput}
        if not esecuri:
            return
        ultime = {c: v for c, v in ultime.items() if v[0] >= inceput}
        semn = (cale, st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
        t = _tinut.get('prioritati')
        if not t or t[0] != semn:
            t = (semn, O.reguliOm(O._citeste(cale), detalii=True))
            _tinut['prioritati'] = t
        rele, bun = O.prioritatiEsuate(t[1], sid, ultime, esecuri)
        if rele:
            return [modul.pids[0], sid, rele, bun]
    except (OSError, ValueError):
        return


def text_prioritati(pids, traduce=lambda s: s):
    """Only numeric evidence for the current process reaches the shared TV/web row."""
    with _lacat:
        date = _date.get('prioritati')
        if not date or not 0 <= time.monotonic() - _date.get('_observat_mono', -1e12) <= 30:
            return ''
    pid, sid, rele, bun = date
    if pids is not None and pid not in pids:
        return ''
    _ = traduce
    lista = ', '.join('P: %04X' % c for c in rele)
    text = _('Pe canalul cu SID %04X, ultimele %d cereri pentru %s au eșuat.') % (sid, CERERI_PRIORITATE, lista)
    if bun:
        return text + ' ' + _('În fișierul .dvbapi, încearcă să pui P: %04X înainte de %s.') % (bun, lista)
    return text + ' ' + _('În fișierul .dvbapi, încearcă să muți aceste priorități după sistemele care răspund.')


class Controler:
    def __init__(self, session, ordine):
        from enigma import eTimer
        self.session, self.ordine = session, ordine
        self.curent = None
        self.in_lucru = False
        self.ales = None
        self.ales_la = 0
        self.fisiere = {}
        self.repornire = None
        self.reia_semne = set()
        self.ultim_ecm_la = None
        self.pachete_in_lucru = False
        self.generatie = 0
        self.progres = ProgresVideo()
        self.video_permis = False
        self.evenimente = hasattr(session.nav, 'event')
        if self.evenimente:
            session.nav.event.append(self.eveniment)
        self._separat = True
        self._proces = None
        self.ceas = eTimer()
        self.ceas.callback.append(self.pas)
        self.ceas.start(2000, False)

    def eveniment(self, ev):
        from enigma import iPlayableService as I
        if ev in (I.evStart, I.evEnd, I.evStopped):
            self.schimba(None)
            if ev == I.evStart:
                self._start = self.curent

    def schimba(self, ref):
        global _date
        with _lacat:
            self.generatie = getattr(self, 'generatie', 0) + 1
            start = getattr(self, '_start', None)
            self._start = None
            wall, mono = time.time(), time.monotonic()
            if ref and start and abs((wall - start[1]) - (mono - start[3])) <= 1:
                # The first poll with a SID can be seconds after evStart. Only
                # the video diagnostic may look back, never the retry policy.
                self.curent = (ref, start[1], self.generatie, start[3], wall)
            else:
                self.curent = (ref, wall, self.generatie, mono)
            self.ultim_ecm_la = None
            self.progres = ProgresVideo()
            _date = {}

    def publica_video(self, x, captura, d, ecm, pts, wall, mono, primele=None):
        global _date
        with _lacat:
            if captura != self.curent or not x or not x[4]:
                return
            if not getattr(self, 'video_permis', False) or getattr(self.session, 'pipshown', False):
                pts = None
            if not hasattr(self, 'progres'):
                self.progres = ProgresVideo()
            # The decoder was sampled before IPC, module discovery and log I/O.
            # Keep the sample clock separate from the age of the latest reply.
            pts_mono = getattr(self, 'pts_mono', mono) if pts is not None else mono
            if not 0 <= mono - pts_mono <= VIDEO_MAX_PAS_S:
                pts, pts_mono = None, mono
            video = self.progres.pas(pts, pts_mono)
            video['pts_mono'] = pts_mono
            if len(captura) > 3 and abs((wall - captura[1]) - (mono - captura[3])) > 1:
                ecm = {}  # System clock jumped; we do not invent a link to the monotonic PTS.
                self.progres.pornire.clear()
                primele = None
            rezultat = dict(d or {'t': wall})
            rezultat.update(ref=x[0], generatie=captura[2] if len(captura) > 2 else 0,
                            corelare_video=coreleaza(ecm, video, wall, mono),
                            _observat_mono=mono, _pts_mono=pts_mono)
            if 'maxime_negative' in ecm:
                rezultat['corelare_video']['_maxime_negative'] = ecm['maxime_negative']
            if 'mix_ecm' in ecm:
                rezultat['corelare_video']['mix_ecm'] = ecm['mix_ecm']
            if primele is not None:
                pornire = self.progres.pornire
                if 'primul_progres_ms' not in pornire:
                    for key, ms in primele.items():
                        pornire[key] = min(ms, pornire.get(key, ms))
                    if video['video'] == 'progres':
                        pornire['primul_progres_ms'] = round((video['progres_mono'] - captura[3]) * 1000)
                rezultat['corelare_video'].update(pornire)
            _date = rezultat

    def pas(self):
        try:
            self._pas()
            self.ultima_eroare = None
        except Exception as error:
            nume = type(error).__name__
            if getattr(self, 'ultima_eroare', None) != nume:
                print('[HdsDiagnosticAcces] verificarea: ' + nume)
            self.ultima_eroare = nume

    def anunta_prioritati(self):
        """One advisory per GUI session, once the startup monitor has enough evidence."""
        if getattr(self, 'prioritati_anuntate', False):
            return
        text = text_prioritati(None, _)
        if text:
            from Tools.Notifications import AddPopup
            from Screens.MessageBox import MessageBox
            AddPopup(text, MessageBox.TYPE_INFO, 15, 'HdsPrioritatiAcces')
            self.prioritati_anuntate = True

    def _pas(self):
        global _date
        x = self.ordine._info()
        ref = x[0] if x else None
        if not self.curent or self.curent[0] != ref:
            self.schimba(ref)
        if _date.get('prioritati'):
            try:
                self.anunta_prioritati()
            except Exception:
                # Notification failures must not stop the existing diagnostic timer.
                self.prioritati_anuntate = True
        # Identity and Python attributes only; no PTS reading on GUI.
        self.video_permis = bool(x and x[4] and getattr(self, 'evenimente', False)
                                 and not getattr(self.session, 'pipshown', False))
        self.reia_dupa_refuz(x)
        if self.repornire:
            from Components import HdsModuleAcces as H
            fel, sufix = self.repornire
            if not H._ales_pentru_profil(H.SistemAcces(), fel, sufix):
                self.repornire = None
                return
            nav = self.session.nav
            if (not H.in_curs() and not H._import_ocupat() and not self.pachete_in_lucru and not nav.getRecordings()
                    and not getattr(self.session, 'pipshown', False) and not self.ordine._fluxuri()):
                def gata(_rez):
                    # One request for a change, also when the restart failed: repeated, it would hold the module
                    # commands at every reading.
                    if _rez.get('motiv') != 'ocupat':
                        self.reia_semne.add((fel, sufix))
                op = H.Operatie('reporneste', fel=fel, sufix=sufix, la_final=gata,
                                dupa_configurare=getattr(self, 'repornire_profil', False))
                if op.porneste():
                    self.repornire = None
        if self.in_lucru:
            return
        self.in_lucru = True
        captura = self.curent
        try:
            threading.Thread(target=self.lucru, args=(x, captura), daemon=True,
                             name='hds-diagnostic-acces').start()
        except Exception:
            self.in_lucru = False
            raise

    def reia_dupa_refuz(self, x):
        """Only a new refusal can reopen observation for the current service."""
        if not x or len(set(x[4])) < 2 or not self.ordine._pornita():
            return
        d = stare(x[0])
        if (d.get('rezultat') not in ('found', 'timeout', 'notfound') or d.get('caid') not in x[4]
                or d.get('generatie') != getattr(self, 'generatie', None)):
            return
        # A single poll covers parallel replies. Remember the newest observation
        # even while the order timer is running, or a cached failure can replace
        # the pending successful observation on the next poll.
        # Ignore timestamps left in the future by a wall clock correction.
        acum = time.time()
        anterior = getattr(self, 'ultim_ecm_la', None)
        if anterior is not None and d['t'] <= anterior <= acum:
            return
        self.ultim_ecm_la = d['t']
        z = self.ordine._S.zap
        if d['rezultat'] == 'found' or (z is not None and not z.get('gata')):
            return
        if z and z.get('ref') == x[0] and d['t'] <= z.get('raspuns_la', 0) <= acum:
            return
        self.ordine._S.zap = {'ref': x[0], 'srvid': x[1],
            'k': self.ordine.cheie(x[1], x[2], x[3]), 'caids': x[4],
            't': d['t'], 'mono': time.monotonic() - max(0, acum - d['t']), 'gata': False}
        if self.ordine._S.ceas is not None:
            self.ordine._S.ceas.start(self.ordine.VERIFICARE_MS, False)

    def lucru(self, x, captura):
        """Parent thread waits only for the pipe; parsing does not compete with GUI for GIL."""
        global _date
        if not getattr(self, '_separat', False) or (os.name == 'nt' and os.environ.get('HDS_PROGRAM')):
            # Controller without constructor is used by tests with fabricated systems. The HD Satelit Windows program
            # (HDS_PROGRAM, set by its launcher) has neither nice nor select() on pipes, so no separate reader (like
            # _separa_citirea in HdsModuleAcces): it reads in this worker thread, as before LNT1012D; without this the
            # reader failed every 2 s and the diagnostic stayed empty.
            return self._citeste_local(x, captura)
        try:
            import sys
            activitate = sys.modules.get('Components.HdsActualizari')
            if activitate is not None and activitate.fara_taste_de() < 3:
                return
            H = getattr(sys.modules.get('Components'), 'HdsModuleAcces', None)
            if self._proces is None:
                self._proces = ProcesDiagnostic()
            semne = tuple(self.reia_semne)
            # Video PTS is read here: the decoder FD dup exists only in the enigma2 process, not in the separate reader.
            pts_video = pts_mono = wall = None
            pipshown = bool(getattr(getattr(self, 'session', None), 'pipshown', False))
            if getattr(self, 'video_permis', False) and x and x[4] and captura == getattr(self, 'curent', None) and not pipshown:
                pts_video = citeste_pts_video()
                pts_mono, wall = time.monotonic(), time.time()
            cerere = dict(x=x, captura=captura,
                ocupat=bool(H is not None and H.in_curs()),
                import_ocupat=bool(H is not None and H._import_ocupat()),
                ciclu=_ciclu_cerut[0], semne=semne)
            # Video fields (DCM1012A) leave only when in use: the usual request remains the one before them.
            if getattr(self, 'video_permis', False):
                cerere['video_permis'] = True
            if pipshown:
                cerere['pipshown'] = True
            if pts_video is not None:
                cerere['pts_video'] = pts_video
                cerere['pts_mono'] = pts_mono
                cerere['pts_wall'] = wall
            rez = self._proces.cere(cerere)
            self.reia_semne.difference_update(semne)
            self.pachete_in_lucru = rez['pachete']
            if rez['repornire']:
                self.repornire = tuple(rez['repornire'])
                self.repornire_profil = bool(rez.get('profil'))
            mostra = rez['date'].pop('_tcp', None)
            raspunsuri = rez['date'].pop('_ecm_zap', {})
            with _lacat:
                if captura == self.curent:
                    _date = rez['date']
                progres = getattr(self, 'progres', None)
        except Exception as error:
            # No return to parsing in the interface's Python thread.
            print('[HdsDiagnosticAcces] proces: ' + type(error).__name__)
        else:
            if rez.get('login'):
                video = rez['date'].get('corelare_video', {}).get('video', 'indisponibil')
                _jurnal_login(rez['login'], video if captura == self.curent else 'indisponibil')
            if mostra is not None and captura == self.curent:
                _jurnal_tcp(self, captura, mostra, rez['date'])
            if progres is not None and captura == self.curent:
                self._jurnal_pts(captura, progres, pts_video, pts_mono, wall, raspunsuri)
        finally:
            self.in_lucru = False

    def _jurnal_pts(self, captura, progres, pts, mono, wall, raspunsuri):
        """Log one line per stationary PTS interval, with the replies seen during it."""
        if pts is None or getattr(self.session, 'pipshown', False):
            if progres.ultim is not None:
                progres.jurnal(None, 0, 0, {})
            return
        if len(captura) < 4 or abs((wall - captura[1]) - (mono - captura[3])) > 1:
            raspunsuri = {}
        mesaj = progres.jurnal(pts, mono, wall, raspunsuri)
        if mesaj and captura == self.curent:
            from Components import HdsJurnal
            HdsJurnal.info('zap', 'ecm-pts', 'gen=%d %s' % (captura[2], mesaj))

    def _citeste_local(self, x, captura):
        global _date
        try:
            import sys
            activitate = sys.modules.get('Components.HdsActualizari')
            if activitate is not None and activitate.fara_taste_de() < 3:
                return
            from Components import HdsModuleAcces as H, HdsAccesLocal as L
            sistem = H.SistemAcces()
            try:
                from Components import HdsPazaScripturi as P
                self.pachete_in_lucru = P.opkg_lucreaza(sistem)
            except ImportError:
                self.pachete_in_lucru = False
            acum = time.time()
            # /proc discovery is expensive. It is redone rarely or after link change. PRF0112C:
            # on .129 discovery costs 0,42 s of processor (separate process) every 60 s, and at rest. Now it is
            # redone at link change, when a process of the known modules no longer exists (module restarted),
            # at DESCOPERIRE_S, and while no module is known still at DESCOPERIRE_GOL_S, as before.
            semn = self.ordine._semnModule()
            if (not self.ales or semn != self.ales[0] or acum - self.ales_la > DESCOPERIRE_S or
                    (not self.ales[1] and acum - self.ales_la > DESCOPERIRE_GOL_S) or
                    (acum - self.ales_la >= DESCOPERIRE_MIN_S and not _module_vii(self.ales[1]))):
                module = []
                for s in H.feluri_de_aratat(sistem, pregateste=False):
                    e = s.ales_emulator()
                    if e is not None and e.pids and ('oscam' in e.sufix.lower() or 'ncam' in e.sufix.lower() or e.sufix.lower() == 'novacampro'):
                        module.append(e)
                self.ales, self.ales_la = (semn, module), acum
            # Request is considered seen only after checking all modules, with no operation in progress.
            ciclu = _ciclu_cerut[0]
            ciclu_nou = ciclu != getattr(self, 'ciclu_vazut', 0) and not H.in_curs()
            # PRF0112B: without DVB channel or CAID (FTA, or PMT not yet read), unpack() cannot yield
            # anything (not called or no line matches), so the log is no longer read; only file signatures
            # remain for restart after a new configuration. On FTA, this also requested the module API every 2 s.
            fara_ecm = not x or not x[4]
            diagnostic, ultim_ecm = {}, {}
            prioritati = None
            # An ECM line has no TSID/ONID. Never attach it to a SID shared by several transports.
            sid_unic = bool(not fara_ecm and self.ales[1] and len(self.ordine.serviciiPeSid().get(x[1], ())) <= 1)
            # Keep the first times across log rotation, per zap, until PTS progress is confirmed.
            primele = {} if sid_unic and len(captura) == 5 else None
            strange = None if 'primul_progres_ms' in getattr(getattr(self, 'progres', None), 'pornire', ()) else primele
            cronologie = getattr(self, 'cronologie', None)
            optiuni = {} if cronologie is None else {'cronologie': cronologie}
            for e in self.ales[1]:
                log, loc = citeste_modul(sistem, e, jurnal=not fara_ecm, **optiuni)
                ciclu_necesar = bool(loc and ciclu_nou and
                        (L.ciclu_de_schimbat(sistem.cale(loc[0]), loc[1], sistem.radacina.rstrip('/\\')) or
                         L.softcsa_de_schimbat(sistem.cale(loc[0]), loc[1], sistem.radacina.rstrip('/\\'))))
                if ciclu_necesar:
                    # Same wait as an import: no recordings, PiP, or streams to another device.
                    self.repornire = (e.fel, e.sufix)
                    self.repornire_profil = False
                if loc:
                    key = (e.fel, e.sufix, loc)
                    sig = semn_fisiere(sistem, loc)
                    vazut, aplicat = self.fisiere.get(key, (None, None))
                    modul = (e.fel, e.sufix)
                    reluare = modul in self.reia_semne
                    # The store may have replaced the profile before discovery or
                    # while the restart was completing. None means unverified.
                    if vazut is None or reluare or H.in_curs():
                        corectat = getattr(self, '_profil_recerut', None) == key
                        # An external OSCam may start from init before the interface: unverified too, checked once,
                        # without a restart if it is already good.
                        extern = aplicat is None and not reluare and H.oscam_extern(e.sufix)
                        aplicat = None if not corectat and (extern or e.sufix.lower() == 'novacampro') else sig
                        if reluare:
                            self.reia_semne.discard(modul)
                            if corectat:
                                self._profil_recerut = None
                    elif sig != vazut and aplicat is None:
                        # A real import between samples still needs the normal reload.
                        aplicat = vazut
                    elif (sig == vazut and sig != aplicat and not H._import_ocupat()
                            and not self.pachete_in_lucru):
                        if aplicat is None:
                            aplicat = sig
                            if not ciclu_necesar and L.softcsa_de_schimbat(
                                    sistem.cale(loc[0]), loc[1], sistem.radacina.rstrip('/\\')):
                                self.repornire = modul
                                self.repornire_profil = True
                                # Do not loop if the launcher rewrites the file on every restart.
                                self._profil_recerut = key
                        elif L.activata():
                            self.repornire = modul
                            self.repornire_profil = not ciclu_necesar
                    self.fisiere[key] = (sig, aplicat)
                if sid_unic:
                    istoric = {} if loc and log else None
                    # The live verdict starts at the first poll of the channel, the video diagnostic at evStart.
                    d = desface(log, x[1], x[4], captura[4] if len(captura) == 5 else captura[1], acum, istoric=istoric)
                    ultim = desface(log, x[1], x[4], captura[1], acum, ultim=True, primele=strange,
                                    zap=getattr(self, 'zap', None))
                    if istoric:
                        try:
                            if not H.in_curs() and not H._import_ocupat():
                                prioritati = prioritati_ecm(sistem, e, loc, istoric, x[1], acum) or prioritati
                        except Exception:
                            # An optional hint must never interrupt the current ECM verdict.
                            pass
                    if d.get('t', 0) >= diagnostic.get('t', 0):
                        diagnostic = d
                    if ultim.get('t', 0) >= ultim_ecm.get('t', 0):
                        ultim_ecm = ultim
            if x and x[4] and captura == self.curent:
                pts = None
                if getattr(self, 'video_permis', False) and not getattr(self.session, 'pipshown', False):
                    pts = self.pts_video if hasattr(self, 'pts_video') else citeste_pts_video()
                if prioritati:
                    diagnostic = dict(diagnostic or {'t': acum}, prioritati=prioritati)
                self.publica_video(x, captura, diagnostic, ultim_ecm, pts, time.time(), time.monotonic(), primele)
            if ciclu_nou:
                self.ciclu_vazut = ciclu
            if not fara_ecm and captura == self.curent and hasattr(self, 'pts_video'):
                _date['_tcp'] = _mostra_tcp(sistem, self.ales[1])
        except Exception:
            # Read errors never publish configuration to the log.
            pass
        finally:
            self.in_lucru = False


def porneste(session, ordine):
    global _controler
    if _controler is None:
        _controler = Controler(session, ordine)


# Reader status is independent of ECM and played channel. No reader
# name, account, or log line enters the common TV/web result.
CARDURI_CACHE_S = 5
CARDURI_VALABIL_S = 30
CARDURI_PORNIRE_S = 15
_CITITOR = re.compile(r'(?:cccam\(r\)\s+([^:\r\n]{1,128}):\s*|'
                      r'\(reader\)\s+([^\r\n]{1,128}?)\s+\[cccam\]\s+)(.*)$', re.I)
_FARA_CITITOR = re.compile(_ORA.pattern + r'\s+(?:[0-9a-f]{1,16}\s+)?(?:[a-z]\s+)?\(dvbapi\)\s+'
                           r'.*?\bno suitable readers\b', re.I)


def _coada_carduri(cale, varsta=CARDURI_VALABIL_S):
    """Does not wait for a FIFO/device; checks the OPEN file, including after rotation."""
    try:
        fd = os.open(cale, os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0))
        with os.fdopen(fd, 'rb') as f:
            s = os.fstat(f.fileno())
            if not stat.S_ISREG(s.st_mode) or not 0 <= time.time() - s.st_mtime <= varsta:
                return ''
            f.seek(max(0, s.st_size - 65536))
            text = f.read(65536).decode('utf-8', 'replace')
            # First line may be truncated. We do not take it as a complete event.
            return text.partition('\n')[2] if s.st_size > 65536 else text
    except (OSError, ValueError):
        return ''


def _prioritate_carduri(eveniment):
    mesaj = eveniment[2]
    # Two queues of the same log may have incomplete copies of the same second.
    # On equality, an invalidation beats the more optimistic proof.
    if re.match(r'(?:disconnected\b|login failed\b|connect failed\b|connection closed\b|'
                r'connecting\b|reconnecting\b|waiting for cards\b|login succeeded\b|'
                r'card removed:|current card\b.*removed)', mesaj):
        return eveniment[0], 2
    return eveniment[0], 1 if mesaj.startswith('card added:') else 0


def _moment_carduri(rand, acum):
    m = _ORA.match(rand)
    if not m:
        return None
    o = m.groups()
    try:
        d = datetime.datetime.fromtimestamp(acum)
        y, mo, zi = [int(v) for v in o[:3]] if o[0] else (d.year, d.month, d.day)
        t = datetime.datetime(y, mo, zi, int(o[3]), int(o[4]), int(o[5])).timestamp()
        if o[6]:
            t += float('0.' + o[6])
        if not o[0] and t > acum + 1:
            t -= 86400
        return t
    except (ValueError, OverflowError, OSError):
        return None


class CronologieLogin:
    """Worker-only history. Reader names and raw lines never cross the pipe."""

    INTERVAL = 3600
    # With equal timestamps, do not claim a success preceded a refusal.
    REFUZ, DECONECTAT, CONECTAT, GASIT = range(4)

    def __init__(self):
        self.module = {}
        self.randuri = []

    def _evenimente(self, text, local, acum):
        for rand in local.splitlines():
            if ' by ' not in rand:
                continue
            m = _ECM.search(rand) or _ECM_NCAM.search(rand)
            if not m or m[3].lower() != 'found':
                continue
            nume = re.match(r'\s+by\s+(.{1,128}?)(?=\s+-\s|\s+[\[(]|,|$)', rand[m.end():])
            if nume:
                yield _moment_carduri(rand, acum), nume[1].strip(), self.GASIT
        for rand in text.splitlines():
            if 'cccam' not in rand.lower():
                continue
            m = _CITITOR.search(rand)
            if m:
                mesaj = re.match(r'(login failed|login succeeded|disconnected)\b', m[3].strip().lower())
                if mesaj:
                    fel = {'login failed': self.REFUZ, 'login succeeded': self.CONECTAT,
                           'disconnected': self.DECONECTAT}[mesaj[1]]
                    yield _moment_carduri(rand, acum), (m[1] or m[2]).strip(), fel

    def _precedente(self, stare, cai):
        for cale in list(dict.fromkeys(cai))[:4]:
            precedent = os.fspath(cale) + '-prev'
            try:
                st = os.stat(precedent)
            except (OSError, ValueError):
                continue
            semn = (st.st_ino, st.st_size, st.st_mtime_ns)
            if stare.get(precedent) != semn:
                vechi = _coada_carduri(precedent, varsta=self.INTERVAL)
                if vechi:
                    stare[precedent] = semn
                    yield vechi

    def observa(self, key, cai, text, local, configurare, sistem=None):
        if not text:
            return
        if key not in self.module and len(self.module) >= 4:
            self.module.pop(next(iter(self.module)))
        stare = self.module.setdefault(key, {})
        acum = time.time()
        if acum < stare.get('acum', 0):
            stare.clear()
        # Do not keep raw logs of old processes alive.
        semn = (len(text), hash(text), hash(local))
        if stare.get('semn') == semn:
            return
        stare.update(semn=semn, acum=acum)
        cititori = stare.setdefault('cititori', {})
        for nume in list(cititori):
            if acum - cititori[nume]['t'] > self.INTERVAL:
                del cititori[nume]
        # Include the previous file only as historical evidence, never as live ECM.
        mic = text.lower()
        if 'login failed' in mic or 'disconnected' in mic:
            for vechi in self._precedente(stare, cai):
                local = numai_local(vechi, configurare) + '\n' + local
                text = vechi + '\n' + text
        evenimente = self._evenimente(text, local, acum)
        inceput = len(self.randuri)
        for t, nume, fel in sorted((t, n, f) for t, n, f in evenimente
                                    if t is not None and 0 <= acum - t <= self.INTERVAL):
            if nume not in cititori:
                if len(cititori) >= 128:
                    continue
                stare['nr'] = stare.get('nr', 0) + 1
                cititori[nume] = {'nr': stare['nr']}
            d = cititori[nume]
            if t < d.get('t', 0) or (t == d.get('t') and fel != self.REFUZ):
                continue
            d['t'] = t
            if fel == self.GASIT:
                d.update(found=t, refuz=False, deconectat=None)
            elif fel == self.DECONECTAT:
                d['deconectat'] = t
            elif fel == self.CONECTAT:
                d.update(refuz=False, deconectat=None)
            elif not d.get('refuz'):
                d['refuz'] = True
                found = d.get('found')
                if found is not None and (found >= t or acum - found > self.INTERVAL):
                    found = None
                if len(self.randuri) < 128:
                    if len(self.randuri) == inceput:
                        pornit = _pornit_carduri(sistem, key[1], acum)
                    self.randuri.append((key[1][0], d['nr'], found, d.get('deconectat'), t, pornit))


def _jurnal_login(randuri, video):
    from Components import HdsJurnal

    def ora(t):
        return datetime.datetime.fromtimestamp(t).isoformat() if t is not None else '?'

    for pid, nr, found, deconectat, refuz, pornit in randuri:
        HdsJurnal.info('zap', 'acces',
                       'istoric_partial ora_modul pid_observat=%d pornire_modul=%s cititor=%d ecm_found=%s '
                       'deconectat=%s primul_login_refuzat=%s pts_la_citire=%s' %
                       (pid, ora(pornit), nr, ora(found), ora(deconectat), ora(refuz), video))


def _stari_cititoare(text, pornit_la, acum, rez=None):
    """Keep the last known state per reader, without returning labels or log lines."""
    cititoare, evenimente = {}, []
    for rand in text.splitlines()[-2000:]:
        t = _moment_carduri(rand, acum)
        if t is None or t < pornit_la or not 0 <= acum - t <= CARDURI_VALABIL_S:
            continue
        m = _CITITOR.search(rand)
        if m:
            evenimente.append((t, m.group(1) or m.group(2), m.group(3).strip().lower()))
        elif rez is not None and 'fara_cititor_potrivit' not in rez and _FARA_CITITOR.match(rand):
            # One request says nothing about card counts or the current service.
            rez['fara_cititor_potrivit'] = True
    for t, nume, mesaj in sorted(evenimente, key=_prioritate_carduri):
        d = cititoare.setdefault(nume, {'stare': 'necunoscut', 'conectat': None, 'carduri': None})
        # A disconnect or retry can follow a failed login immediately. Only
        # newer positive evidence from this reader clears the recent failure.
        if re.match(r'(?:disconnected\b|login failed\b|connect failed\b|connection closed\b)', mesaj):
            d.update(stare='deconectat', conectat=False, carduri=None)
            if mesaj.startswith('login failed'):
                d['esec'] = t
        elif re.match(r'(?:connecting\b|reconnecting\b|waiting for cards\b|login succeeded\b)', mesaj):
            d.update(stare='pornire', conectat=True if mesaj.startswith('login succeeded') else None,
                     carduri=None, inceput=t)
        elif mesaj == 'no cards!':
            d.update(stare='zero', conectat=True, carduri=0)
        elif mesaj.startswith('card added:'):
            d.update(stare='carduri', conectat=True, carduri=None)
        elif re.match(r'(?:card removed:|current card\b.*removed)', mesaj):
            d.update(stare='necunoscut', carduri=None)
        if ('esec' in d and t > d['esec'] and
                (re.match(r'login succeeded\b', mesaj) or mesaj == 'no cards!' or mesaj.startswith('card added:'))):
            del d['esec']
        if d['stare'] == 'zero' and acum - d.get('inceput', pornit_la) < CARDURI_PORNIRE_S:
            d.update(stare='pornire', carduri=None)
    valori = list(cititoare.values())
    for d in valori:
        if d['stare'] == 'pornire' and acum - d.get('inceput', pornit_la) >= CARDURI_PORNIRE_S:
            d['stare'] = 'necunoscut'
    return valori


def desface_carduri(text, pornit_la, acum=None):
    """Summarize recent protocol evidence for the current process.

    NO CARDS! confirms an empty list after initialization. Waiting for cards
    and ECM errors do not. Reconnection clears only that reader's evidence.
    """
    acum = time.time() if acum is None else acum
    rez = {'stare': 'necunoscut', 'conectat': None, 'carduri': None}
    if pornit_la is None:
        return rez
    valori = _stari_cititoare(text, pornit_la, acum, rez)
    if any('esec' in d for d in valori):
        rez['autentificare_esuata'] = True
    for stare_ceruta in ('carduri', 'zero', 'pornire'):
        gasite = [d for d in valori if d['stare'] == stare_ceruta]
        if gasite and stare_ceruta == 'carduri' and any(d['stare'] == 'zero' for d in valori):
            return dict(rez, stare='carduri', conectat=True, cititor_fara_carduri=True)
        if gasite:
            rez.update({k: gasite[-1][k] for k in ('stare', 'conectat', 'carduri')})
            return rez
    if valori and all(d['stare'] == 'deconectat' for d in valori):
        rez.update(stare='deconectat', conectat=False)
    elif any(d['conectat'] for d in valori):
        rez['conectat'] = True
    if not valori and 0 <= acum - pornit_la < CARDURI_PORNIRE_S:
        rez['stare'] = 'pornire'
    return rez


def text_carduri(date, traduce=lambda s: s):
    text = _text_stare_carduri(date, traduce)
    _ = traduce
    if date.get('autentificare_esuata'):
        text += ' ' + _('Autentificare eșuată recent la cel puțin un cititor.')
    if date.get('fara_cititor_potrivit'):
        text += ' ' + _('Pentru o cerere recentă, modulul nu a găsit un cititor potrivit.')
    return text


def _text_stare_carduri(date, traduce):
    # Keep messages visible to the translation extractor.
    _ = traduce
    stare_c = date.get('stare')
    if stare_c == 'citire':
        return _('se citește')
    if stare_c == 'oprit':
        return _('Modulul de acces este oprit.')
    if stare_c == 'neinstalat':
        return _('Niciun modul de acces instalat.')
    if stare_c == 'zero':
        return _('Un cititor este conectat, dar are 0 carduri. Verifică abonamentul sau serverul de acces.')
    if stare_c == 'carduri':
        if date.get('cititor_fara_carduri'):
            return _('Un cititor este conectat, dar are 0 carduri. Alt cititor are carduri.')
        return _('Conectat, cu carduri prezente. Accesul la acest canal nu este garantat.')
    if stare_c == 'deconectat':
        return _('Cititor deconectat.')
    if stare_c == 'pornire':
        return _('Pornire sau reconectare recentă; aștept informațiile despre carduri.')
    if date.get('conectat'):
        return _('Conectat; numărul de carduri nu este cunoscut.')
    return _('Starea conexiunii și numărul de carduri nu sunt cunoscute.')


def cititoare_locale(nume, pid):
    """On the status worker only. Never fall back to the HTTP API during its cooldown."""
    from Components import HdsModuleAcces as H
    sistem = H.SistemAcces()
    ident = _identitate_carduri(sistem, pid)
    for grup in H.feluri_de_aratat(sistem, pregateste=False):
        for modul in grup.pornite():
            if modul.sufix != nume or pid not in modul.pids:
                continue
            pornit = _pornit_carduri(sistem, [pid], time.time())
            if pornit is None:
                return None
            text, _loc = citeste_modul(sistem, modul, brut=True)
            if _identitate_carduri(sistem, pid) != ident:
                return None
            stari = _stari_cititoare(text, pornit, time.time())
            active = sum(d['conectat'] is True for d in stari)
            oprite = sum(d['conectat'] is False for d in stari)
            pornire = sum(d['conectat'] is None and d['stare'] == 'pornire' for d in stari)
            if active or oprite or pornire:
                return active, oprite, pornire
            return None
    return None


def _semn_carduri():
    """Only operation generation and two links, without log or /proc discovery."""
    from Components import HdsModuleAcces as H
    semn = [H.generatie(), bool(H.in_curs())]
    for cale in ('/etc/init.d/softcam', '/etc/init.d/cardserver'):
        try:
            semn.append(os.readlink(cale))
        except OSError:
            semn.append('')
    return tuple(semn)


def _identitate_carduri(sistem, pid):
    if sys.platform == 'win32' and sistem.radacina == '/':
        from Components.HdsWindowsInfo import proces
        return proces(pid)['identitate']
    # /proc inode changes even when a PID is reused.
    st = os.stat(sistem.cale('/proc/%d' % pid))
    return st.st_dev, st.st_ino


def _pornit_carduri(sistem, pids, acum):
    """Process time, not the log date left from the previous module."""
    if sys.platform == 'win32' and sistem.radacina == '/':
        from Components.HdsWindowsInfo import proces
        return max((proces(pid)['pornit'] for pid in pids[:8]), default=None)
    try:
        uptime = float(sistem.citeste('/proc/uptime', 128).split()[0])
        hz = os.sysconf('SC_CLK_TCK')
        inceputuri = []
        for pid in pids[:8]:
            rand = sistem.citeste('/proc/%d/stat' % pid, 4096)
            campuri = rand.rsplit(')', 1)[1].split()
            inceputuri.append(acum - uptime + float(campuri[19]) / hz)
        return max(inceputuri) if inceputuri else None
    except (OSError, ValueError, IndexError, AttributeError):
        return None


_refuz_carduri = None


def _completeaza_carduri(date, sistem, modul, familie, identitati):
    """Fill a missing count from the selected process's local status only."""
    global _refuz_carduri
    from Components import HdsModuleAcces as H
    import http.client

    interfata = H.interfata_modul(sistem, modul.pids, modul.cale)
    if not interfata:
        return
    port = interfata['port']
    cheie = (identitati, port, familie, interfata.get('protocol'))
    if _refuz_carduri and _refuz_carduri[0] == cheie and time.monotonic() < _refuz_carduri[1]:
        return
    if port not in H.porturi_procese(sistem, modul.pids):
        return
    if any(_identitate_carduri(sistem, pid) != ident for pid, ident in identitati):
        return
    from Components import HdsJurnalModul as J
    # Direct loopback, no proxy, redirect, credentials or second log request.
    client = http.client.HTTPSConnection if interfata.get('protocol') == 'https' else http.client.HTTPConnection
    conexiune = client(J.GAZDA, port, timeout=1)
    try:
        conexiune.request('GET', '/%sapi.json?part=status' % familie)
        raspuns = conexiune.getresponse()
        if raspuns.status in (401, 403):
            _refuz_carduri = cheie, time.monotonic() + 600
        if raspuns.status != 200:
            return
        corp = raspuns.read(J.OCTETI_MAXIM + 1)
        if len(corp) > J.OCTETI_MAXIM:
            return
        _, cititoare, _ = J.stare_din_json(corp)
    except (OSError, http.client.HTTPException, ValueError, TypeError, AttributeError):
        return
    finally:
        conexiune.close()
    # A missing list, an ECM timeout or a different reader cannot prove zero.
    conectati = [r for r in cititoare if r['protocol'].lower().startswith('cccam')
                 and r['stare'].strip().upper() in ('CONNECTED', 'CARDOK', 'OK')]
    if conectati:
        date['conectat'] = True
        numere = [r['carduri'] for r in conectati if 'carduri' in r]
        if any(n > 0 for n in numere):
            # Per-reader counts may overlap. Do not invent a module total.
            date.update(stare='carduri', carduri=None)
            if 0 in numere:
                date['cititor_fara_carduri'] = True
        elif 0 in numere:
            date.update(stare='zero', carduri=0)


def _citeste_carduri():
    """Worker only. Prefer recent log evidence, then a local status snapshot."""
    from Components import HdsModuleAcces as H
    sistem = H.SistemAcces()
    stari = H.feluri_de_aratat(sistem, pregateste=False)
    for s in stari:
        e = s.ales_emulator()
        if e is None or e.fel != 'softcam' or not e.pids:
            continue
        if not any(n in e.sufix.lower() for n in ('oscam', 'ncam')):
            continue
        identitati = [(pid, _identitate_carduri(sistem, pid)) for pid in e.pids[:8]]
        acum = time.time()
        pornit = _pornit_carduri(sistem, e.pids, acum)
        jurnal, loc = citeste_modul(sistem, e, brut=True)
        date = desface_carduri(jurnal, pornit, acum)
        if (date['stare'] == 'necunoscut' and pornit is not None and acum - pornit >= CARDURI_PORNIRE_S
                and loc and loc[1] in ('oscam', 'ncam') and not sistem.radacina.rstrip('/\\')):
            _completeaza_carduri(date, sistem, e, loc[1], identitati)
        if any(_identitate_carduri(sistem, pid) != ident for pid, ident in identitati):
            return {}, []
        return date, identitati
    if sys.platform == 'win32':
        instalat = any(s.emulatoare or s.fara_script for s in stari)
        return {'stare': 'oprit' if instalat else 'neinstalat'}, []
    return {}, []


class CacheCarduri:
    """Single read on demand, shared TV/web; late results are discarded."""
    def __init__(self):
        self.lacat = threading.RLock()
        self.semn = None
        self.date = {}
        self.identitati = []
        self.citit_la = 0
        self.in_lucru = False

    def stare(self):
        try:
            semn, acum = _semn_carduri(), time.monotonic()
            with self.lacat:
                if semn != self.semn or not self._vii():
                    self.semn, self.date, self.identitati = semn, {}, []
                    self.citit_la = 0
                if semn[1]:
                    self.date, self.citit_la = {}, 0
                    return {'stare': 'pornire', 'conectat': None, 'carduri': None}
                if not self.in_lucru and (not self.citit_la or acum - self.citit_la >= CARDURI_CACHE_S):
                    self.in_lucru = True
                    try:
                        threading.Thread(target=self._lucru, args=(semn,), daemon=True,
                                         name='hds-carduri-acces').start()
                    except Exception:
                        self.in_lucru = False
                # Windows keeps the last identified state while the next worker reads.
                # A changed generation or a dead/reused PID still clears it above.
                valabil = CARDURI_VALABIL_S if sys.platform == 'win32' else CARDURI_CACHE_S
                d = dict(self.date) if 0 <= acum - self.citit_la <= valabil else {}
                if sys.platform == 'win32' and not d and self.in_lucru:
                    return {'stare': 'citire', 'conectat': None, 'carduri': None}
            return dict({'stare': 'necunoscut', 'conectat': None, 'carduri': None}, **d)
        except Exception:
            return {'stare': 'necunoscut', 'conectat': None, 'carduri': None}

    def _vii(self):
        try:
            if sys.platform == 'win32':
                from Components.HdsWindowsInfo import proces
                return all(proces(pid)['identitate'] == ident for pid, ident in self.identitati)
            return all((os.stat('/proc/%d' % pid).st_dev, os.stat('/proc/%d' % pid).st_ino) == ident
                       for pid, ident in self.identitati)
        except OSError:
            return False

    def _lucru(self, semn):
        try:
            date, identitati = _citeste_carduri()
            with self.lacat:
                if semn == self.semn == _semn_carduri():
                    self.date, self.identitati = date, identitati
                    self.citit_la = time.monotonic()
        except Exception:
            with self.lacat:
                self.date, self.identitati, self.citit_la = {}, [], time.monotonic()
        finally:
            with self.lacat:
                self.in_lucru = False


_carduri = CacheCarduri()


def stare_carduri():
    return _carduri.stare()
class ProcesDiagnostic:
    """A persistent nice19 reader; no configuration text crosses the pipe."""
    def __init__(self):
        self.proces = None
        from Tools.HdsRacireProces import racire
        self._racire = racire('HdsDiagnosticAcces')

    def inchide(self, motiv=None):
        p, self.proces = self.proces, None
        if p is not None:
            if motiv is not None:
                self._racire.esec(p, motiv)
            if p.poll() is None:
                p.kill()
            p.wait()
            p.stdin.close()
            p.stdout.close()

    def cere(self, cerere):
        import json
        import selectors
        import shutil
        import subprocess
        if threading.current_thread() is threading.main_thread():
            raise RuntimeError('Cititorul nu asteapta pe GUI')
        from Tools.HdsRam import mic
        if mic():
            from Tools import HdsModuleProces as M
            if len(json.dumps(cerere, ensure_ascii=True)) >= 32768:
                raise ValueError('Cerere prea mare')
            request = dict(citire='diagnostic', radacina='/', pid=os.getpid(), generatie=0,
                           argumente=M.impacheteaza(((cerere,), {})))
            return M.despacheteaza(M._proces.cere(request, timeout=30)['date'])
        try:
            if self.proces is None or self.proces.poll() is not None:
                self.inchide('mort' if self.proces is not None else None)
                # CPU1412A: no new start while cooling down after a crashed child.
                self._racire.inainte_de_pornire()
                env = dict(os.environ)
                env['PYTHONPATH'] = os.path.dirname(os.path.dirname(__file__)) + os.pathsep + env.get('PYTHONPATH', '')
                env['PYTHONDONTWRITEBYTECODE'] = '1'
                python, nice = shutil.which('python3'), shutil.which('nice')
                if not python or not nice:
                    raise RuntimeError('Cititorul separat lipseste')
                self.proces = subprocess.Popen([nice, '-n', '19',
                    python, '-m', 'Components.HdsDiagnosticAcces', '--hds-proces'],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, bufsize=0)
            p = self.proces
            data = json.dumps(cerere, ensure_ascii=True).encode('ascii') + b'\n'
            if len(data) > 32768:
                raise ValueError('Cerere prea mare')
            p.stdin.write(data)
            p.stdin.flush()
            termen, data = time.monotonic() + 30, b''
            with selectors.DefaultSelector() as selector:
                selector.register(p.stdout, selectors.EVENT_READ)
                while not data.endswith(b'\n'):
                    ramas = termen - time.monotonic()
                    if ramas <= 0 or not selector.select(ramas):
                        raise TimeoutError('Cititorul nu a raspuns')
                    bloc = os.read(p.stdout.fileno(), min(4096, 32769-len(data)))
                    if not bloc:
                        raise EOFError('Cititorul s-a inchis')
                    data += bloc
                    if len(data) > 32768:
                        raise ValueError('Fotografie prea mare')
            if not data.endswith(b'\n') or len(data) > 32768:
                raise ValueError('Fotografie incompleta')
            rez = json.loads(data)
            if not isinstance(rez, dict) or not {'date', 'repornire', 'pachete'} <= set(rez) <= {'date', 'repornire', 'pachete', 'profil', 'login'}:
                raise ValueError('Fotografie invalida')
            self._racire.raspuns()
            return rez
        except BaseException as e:
            from Tools.HdsRacireProces import Racita
            if not isinstance(e, Racita):
                self.inchide(type(e).__name__)
            raise


_cititor = None


def _diagnostic(q):
    global _date, _cititor
    import types
    from Components import HdsModuleAcces as H, HdsOrdineAcces as O
    if _cititor is None:
        c = object.__new__(Controler)
        c.ordine, c.ales, c.ales_la = O, None, 0
        c.fisiere, c.reia_semne = {}, set()
        c.pachete_in_lucru = False
        c.progres = ProgresVideo()
        c.cronologie = CronologieLogin()
        _cititor = c
    c = _cititor
    # The single-threaded reader also handles ordinary module queries.
    previous = H.in_curs, H._import_ocupat
    try:
        H.in_curs = lambda: q['ocupat']
        H._import_ocupat = lambda: q['import_ocupat']
        _ciclu_cerut[0] = q['ciclu']
        curent = tuple(q['captura'])
        if curent != getattr(c, 'curent', None):
            _date = {}
            # Reset video progress on each channel change.
            c.progres = ProgresVideo()
        c.video_permis = bool(q.get('video_permis'))
        c.pts_mono = q.get('pts_mono')
        c.pts_video = q.get('pts_video') if c.pts_mono is not None else None
        c.zap = (q['pts_wall'], {}) if c.pts_video is not None and 'pts_wall' in q else None
        c.session = types.SimpleNamespace(pipshown=bool(q.get('pipshown')))
        c.curent = curent
        c.repornire = None
        c.repornire_profil = False
        c.reia_semne.update(tuple(s) for s in q['semne'])
        c._citeste_local(q['x'], c.curent)
        # The replies belong to this sample only, so they never stay in the persistent _date.
        date = dict(_date, _ecm_zap=c.zap[1]) if c.zap and c.zap[1] else _date
        result = dict(date=date, repornire=c.repornire, pachete=c.pachete_in_lucru,
                      profil=bool(getattr(c, 'repornire_profil', False)))
        if c.cronologie.randuri:
            result['login'] = c.cronologie.randuri[:]
            c.cronologie.randuri.clear()
        return result
    finally:
        H.in_curs, H._import_ocupat = previous


def _serveste():
    import contextlib
    import json
    import sys
    for data in iter(lambda: sys.stdin.buffer.readline(32769), b''):
        if len(data) > 32768 or not data.endswith(b'\n'):
            raise ValueError('Cerere incompleta')
        with contextlib.redirect_stdout(sys.stderr):
            result = _diagnostic(json.loads(data))
        json.dump(result, sys.stdout, ensure_ascii=True)
        sys.stdout.write('\n')
        sys.stdout.flush()


if __name__ == '__main__':
    import sys
    if sys.argv[1:] != ['--hds-proces']:
        raise SystemExit(2)
    _serveste()
