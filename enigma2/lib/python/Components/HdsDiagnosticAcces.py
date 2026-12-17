# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Verdictul ECM al canalului curent. Niciun rand brut nu iese din cititor.

Citirea fisierelor si a API-ului local se face in proces separat. Identitatea si momentul
zapului se verifica din nou inaintea publicarii. Rezultatul are numai numere,
un verdict inchis si referinta canalului, fara nume de conturi sau adrese.
"""
import datetime
import os
import re
import stat
import threading
import time

_ECM = re.compile(r'\(([0-9a-f]{4})@[0-9a-f]+/[0-9a-f]+/([0-9a-f]{4})/[^)]*\)'
                  r'\s*:\s*(timeout|not\s*found|found|cache[0-9]*)\s*\((\d+)\s*ms\)', re.I)
_ECM_NCAM = re.compile(r'\(P:\s*([0-9a-f]{4}):[0-9a-f]*:([0-9a-f]{4}):[^\n]{0,512}?'
                       r'\b(timeout|not\s*found|found|cache[0-9]*)\s*\((\d+)\s*ms\)', re.I)
_ORA = re.compile(r'(?:(\d{4})/(\d\d)/(\d\d)\s+)?(\d\d):(\d\d):(\d\d)(?:\.(\d+))?')
_lacat = threading.RLock()
_date = {}
_controler = None
_api_asteapta = {}
# Setarea „Verificarea ciclului cheii” s-a schimbat (Components/UsageConfig.py): la urmatoarea verificare,
# modulul OSCam/NCam pornit se reporneste, cand e liber, numai daca pornirea lui ar schimba fisierul.
_ciclu_cerut = [0]


def ciclu_schimbat():
    _ciclu_cerut[0] += 1


def _randuri_ecm(text):
    """Grupurile (ECM, ora) ale ultimelor 500 de randuri care au amandoua; pentru acelasi text ca la pasul de dinainte
    se iau cele tinute minte (cautarea cu expresii pe 500 de randuri era cea mai mare parte a pasului)."""
    t = _tinut.get('ecm')
    if t is not None and t[0] == text:
        return t[1]
    rez = []
    for rand in text.splitlines()[-500:]:
        m, ora = _ECM.search(rand) or _ECM_NCAM.search(rand), _ORA.search(rand)
        if m and ora:
            rez.append((m.groups(), ora.groups()))
    _tinut['ecm'] = (text, rez)
    return rez


def desface(text, sid, caids, dupa, acum=None, ultim=False):
    """Ultimul raspuns pentru SID si CAID, dat dupa zap. Restul se arunca."""
    acum = time.time() if acum is None else acum
    rez = {}
    ultime = {}
    for g, o in _randuri_ecm(str(text)):
        # g = (caid, sid, rezultat, ms); o = (an, luna, zi, ora, minut, secunda, fractiune), ca m[1..4] si ora[1..7]
        if int(g[1], 16) != sid or int(g[0], 16) not in caids:
            continue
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
        # Nu acceptam un rand din aceeasi secunda, scris inainte de zap.
        if moment < dupa or moment > acum + 1 or acum - moment > 30:
            continue
        rezultat = g[2].lower().replace(' ', '')
        rezultat = 'found' if rezultat.startswith('cache') else rezultat
        d = {'caid': int(g[0], 16), 'ms': min(int(g[3]), 3600000),
               'rezultat': rezultat, 't': moment}
        if moment >= ultime.get(d['caid'], {}).get('t', 0):
            ultime[d['caid']] = d
        if moment >= rez.get('t', 0):
            rez = d
    # Cu cereri paralele un CAID poate refuza, iar altul poate da cheia.
    # Un raspuns bun proaspat pe alt CAID evita o repornire fara rost.
    if not ultim and rez.get('rezultat') in ('timeout', 'notfound'):
        bune = [d for c,d in ultime.items() if c != rez['caid'] and d['rezultat'] == 'found']
        if bune:
            return max(bune,key=lambda d:d['t'])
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
        if not legacy_proaspat:
            for key in ('rezultat', 'caid', 'ms'):
                d.pop(key, None)
        if 'corelare_video' in d:
            d['corelare_video'] = dict(d['corelare_video'])
            age = mono - d.pop('_observat_mono', -1e12)
            c = d['corelare_video']
            age_ecm = c['ecm_varsta_ms'] / 1000. + age if c['ecm_varsta_ms'] >= 0 else -1
            c['ecm_varsta_ms'] = int(age_ecm * 1000) if 0 <= age_ecm <= 30 else -1
            if not 0 <= age_ecm <= CORELARE_S:
                c['verdict'] = 'pts_indisponibil' if c['video'] == 'indisponibil' else 'necorelat'
                c['progres_fata_ecm'] = 'necorelat'
            if not 0 <= age <= VIDEO_MAX_PAS_S:
                negativ = c['ecm'] in ('notfound', 'timeout') and 0 <= age_ecm <= CORELARE_S
                c.update(video='indisponibil', verdict=(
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
    """O singura serie marginita, ceas monoton. Nu dovedeste cadrele HDMI."""
    def __init__(self):
        self.ultim = None
        self.fix_de = None
        self.miscari = 0
        self.progres_la = None
        self.miscare_de = self.progres_de = None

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
    """Cele doua axe raman distincte, inclusiv refuzul dupa progres anterior."""
    v = video['video']
    r = ecm.get('rezultat', 'necunoscut')
    varsta = wall - ecm.get('t', -1e12)
    proaspat = 0 <= varsta <= CORELARE_S
    progres = video.get('progres_mono')
    relatie = 'necorelat'
    if proaspat and progres is not None and 0 <= mono - progres <= CORELARE_S:
        inceput = video.get('progres_de_mono')
        moment_ecm = mono - varsta
        relatie = ('anterior' if progres < moment_ecm else
                   'dupa' if inceput is not None and inceput >= moment_ecm else 'suprapus')
    if r in ('notfound', 'timeout') and proaspat:
        verdict = 'ecm_refuzat' if r == 'notfound' else 'ecm_expirat'
    elif v == 'indisponibil':
        verdict = 'pts_indisponibil'
    elif r == 'found' and proaspat and v == 'blocat':
        verdict = 'ecm_reusit_video_blocat'
    elif r == 'found' and proaspat and v == 'progres' and relatie == 'dupa':
        verdict = 'progres_confirmat'
    else:
        verdict = 'necorelat'
    return {'ecm': r, 'video': v, 'verdict': verdict, 'progres_fata_ecm': relatie,
            'ecm_varsta_ms': int(varsta * 1000) if 0 <= varsta <= 30 else -1,
            'caid': ecm.get('caid'), 'ms': ecm.get('ms')}


def text_corelare(c, traduce=lambda s: s):
    # Traducerea este injectata de aceeasi stare TV/web, ca la textul ECM existent.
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
    elif c['ecm'] == 'found':
        parti.append(_('Acces: cheia primită nu confirmă singură continuitatea imaginii.'))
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
    return ' '.join(parti)


def citeste_pts_video():
    """Numai pe fir: dup al unui FD existent, niciodata open/control pe decodor.

    ARM HiSilicon, decoderul principal video0. Ambiguitatea sau lipsa ABI dau
    None. Limita /proc este 512 intrari; nicio cautare de noduri alternative.
    Un ioctl lent este respins dupa revenire, nu poate fi anulat din Python.
    """
    import platform
    if platform.machine().lower() not in ('armv7l', 'armv8l', 'aarch64'):
        return None
    fd = None
    try:
        import fcntl
        import struct
        with open('/proc/device-tree/compatible', 'rb') as f:
            compat = f.read(4096).lower()
        if b'hisilicon' not in compat and b'hi3798' not in compat:
            return None
        candidati = []
        with os.scandir('/proc/self/fd') as fisiere:
            for n, entry in enumerate(fisiere):
                if n >= 512:
                    return None
                try:
                    cale = os.readlink(entry.path)
                    if re.fullmatch(r'/dev/dvb/adapter[0-9]+/video0', cale):
                        candidati.append((int(entry.name), cale))
                except (OSError, ValueError):
                    continue
        if len(candidati) != 1:
            return None
        sursa, cale = candidati[0]
        fd = os.dup(sursa)
        st = os.fstat(fd)
        if not stat.S_ISCHR(st.st_mode) or os.readlink('/proc/self/fd/%d' % fd) != cale:
            return None
        date = bytearray(8)
        inceput = time.monotonic()
        # Linux ARM _IOR('o',57,__u64), identic ABI-ului din decoder.cpp.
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


_cozi = {}
COADA_MIN_S = 2.0


def _coada(cale):
    """Coada neschimbata nu se reciteste; actualizarea e cel mult o data la doua secunde."""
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
        # Refoloseste ascultatorul existent, fara importarea subsistemului de actualizare.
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


# PRF0112B: firul verificarii porneste la 2 s; pe receptor un pas costa ~0,14 s de procesor (configurarea despartita de
# doua ori, filtrul pe tot jurnalul, cautarea ECM pe 500 de randuri), iar in interfata ~0,43 s (19% dintr-un nucleu
# si pe canalele FTA). Rezultatele de mai jos sunt functii numai de text: se tin minte pentru ACELASI text (egalitate
# exacta, un singur rand tinut), deci verdictul ramane identic, numai munca repetata pe acelasi continut dispare.
_tinut = {}


def _sectiuni_tinute(continut):
    """L._sectiuni(continut)[1] pentru acelasi continut ca la pasul de dinainte, fara o noua despartire."""
    from Components import HdsAccesLocal as L
    t = _tinut.get('sectiuni')
    if t is not None and t[0] == continut:
        return t[1]
    rez = L._sectiuni(continut)[1]
    _tinut['sectiuni'] = (continut, rez)
    return rez


def citeste_modul(sistem, modul, jurnal=True, brut=False):
    """Pe fir: configurarea procesului ales, apoi jurnal local sau API local. Cu jurnal=False numai locul
    configurarii ('', loc): ce trebuie pentru semnul fisierelor, cand canalul nu are ce verificare ECM."""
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
        # Diagnostic la cerere: cel mult patru cozi locale, fara API sau randuri ECM filtrate.
        loguri = list(dict.fromkeys(loguri))[:4]
    coada = _coada_carduri if brut else _coada
    texte = [coada(sistem.cale(p)) for p in loguri if p.startswith('/')]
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
    return numai_local(text_log, continut), (dosar, familie)


def numai_local(text_log, configurare):
    """Jurnalul poate contine si clientii de retea. Pastram doar contul DVB API."""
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


DESCOPERIRE_S = 300
DESCOPERIRE_GOL_S = 60
DESCOPERIRE_MIN_S = 10     # un modul care cade in bucla (PID nou la cateva secunde) nu cere descoperirea la fiecare pas


def _module_vii(module, exista=None):
    """Toate procesele modulelor stiute inca exista (un stat pe /proc/<pid>, fara citire)."""
    exista = exista or os.path.exists
    for e in module:
        for pid in (e.pids or ()):
            if not exista('/proc/%s' % pid):
                return False
    return True


def semn_fisiere(sistem, loc):
    from Components import HdsModuleAcces as H
    return H.semn_acces_local(sistem, loc)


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
        self.vazut_refuz = None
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

    def schimba(self, ref):
        global _date
        with _lacat:
            self.generatie = getattr(self, 'generatie', 0) + 1
            self.curent = (ref, time.time(), self.generatie, time.monotonic())
            self.progres = ProgresVideo()
            _date = {}

    def publica_video(self, x, captura, d, ecm, pts, wall, mono):
        global _date
        with _lacat:
            if captura != self.curent or not x or not x[4]:
                return
            if not getattr(self, 'video_permis', False) or getattr(self.session, 'pipshown', False):
                pts = None
            if not hasattr(self, 'progres'):
                self.progres = ProgresVideo()
            video = self.progres.pas(pts, mono)
            if len(captura) > 3 and abs((wall - captura[1]) - (mono - captura[3])) > 1:
                ecm = {}  # ceasul civil a sarit; nu ii inventam o legatura cu PTS monoton
            rezultat = dict(d or {'t': wall})
            rezultat.update(ref=x[0], generatie=captura[2] if len(captura) > 2 else 0,
                            corelare_video=coreleaza(ecm, video, wall, mono), _observat_mono=mono)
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

    def _pas(self):
        global _date
        x = self.ordine._info()
        ref = x[0] if x else None
        if not self.curent or self.curent[0] != ref:
            self.schimba(ref)
        # Numai identitate si atribute Python; nicio citire PTS pe GUI.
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
                    if _rez.get('ok') and _rez.get('motiv') == 'repornit':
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
        """Un refuz dupa o cheie rara redeschide verificarea aceluiasi canal."""
        if not x or len(set(x[4])) < 2 or not self.ordine._pornita():
            return
        d = stare(x[0])
        semn = (x[0], d.get('t'), d.get('caid'))
        if (d.get('rezultat') not in ('timeout', 'notfound') or d.get('caid') not in x[4]
                or semn == self.vazut_refuz):
            return
        z = self.ordine._S.zap
        if z is not None and not z.get('gata'):
            return
        self.vazut_refuz = semn
        self.ordine._S.zap = {'ref': x[0], 'srvid': x[1],
            'k': self.ordine.cheie(x[1], x[2], x[3]), 'caids': x[4],
            't': d['t'], 'mono': time.monotonic() - max(0, time.time() - d['t']), 'gata': False}
        if self.ordine._S.ceas is not None:
            self.ordine._S.ceas.start(self.ordine.VERIFICARE_MS, False)

    def lucru(self, x, captura):
        """Firul parinte asteapta numai pipe-ul; parsarea nu concureaza cu GUI pentru GIL."""
        global _date
        if not getattr(self, '_separat', False):
            # Controlerul fara constructor este folosit de probele cu sisteme fabricate.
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
            # PTS-ul video se citeste aici: dup-ul FD-ului decodorului exista numai in procesul enigma2, nu in cititorul separat.
            pts_video = None
            pipshown = bool(getattr(getattr(self, 'session', None), 'pipshown', False))
            if getattr(self, 'video_permis', False) and x and x[4] and captura == getattr(self, 'curent', None) and not pipshown:
                pts_video = citeste_pts_video()
            cerere = dict(x=x, captura=captura,
                ocupat=bool(H is not None and H.in_curs()),
                import_ocupat=bool(H is not None and H._import_ocupat()),
                ciclu=_ciclu_cerut[0], semne=semne)
            # Campurile video (DCM1012A) pleaca numai cand sunt in uz: cererea obisnuita ramane cea de dinaintea lor.
            if getattr(self, 'video_permis', False):
                cerere['video_permis'] = True
            if pipshown:
                cerere['pipshown'] = True
            if pts_video is not None:
                cerere['pts_video'] = pts_video
            rez = self._proces.cere(cerere)
            self.reia_semne.difference_update(semne)
            self.pachete_in_lucru = rez['pachete']
            if rez['repornire']:
                self.repornire = tuple(rez['repornire'])
                self.repornire_profil = bool(rez.get('profil'))
            if captura == self.curent:
                with _lacat:
                    _date = rez['date']
        except Exception as error:
            # Fara revenire la parsarea in firul Python al interfetei.
            print('[HdsDiagnosticAcces] proces: ' + type(error).__name__)
        finally:
            self.in_lucru = False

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
            # Descoperirea /proc este costisitoare. Se reface rar sau dupa schimbarea legaturii.
            # PRF0112C: pe .129 descoperirea costa 0,42 s de procesor (proces separat) la fiecare 60 s, si in repaus.
            # Acum se reface la schimbarea legaturii, cand un proces al modulelor stiute nu mai exista (modulul
            # repornit), la DESCOPERIRE_S, iar cat nu e stiut niciun modul tot la DESCOPERIRE_GOL_S, ca inainte.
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
            # Cererea se considera vazuta numai dupa verificarea tuturor modulelor, fara operatie in curs.
            ciclu = _ciclu_cerut[0]
            ciclu_nou = ciclu != getattr(self, 'ciclu_vazut', 0) and not H.in_curs()
            # PRF0112B: fara canal DVB sau fara CAID (FTA, ori PMT necitit inca) desface() nu poate da nimic
            # (nu se cheama sau nu potriveste niciun rand), deci jurnalul nu se mai citeste; ramane numai semnul
            # fisierelor, pentru repornirea dupa o configurare noua. Pe FTA asta mai cerea si API-ul modulului la 2 s.
            fara_ecm = not x or not x[4]
            diagnostic, ultim_ecm = {}, {}
            for e in self.ales[1]:
                log, loc = citeste_modul(sistem, e, jurnal=not fara_ecm)
                ciclu_necesar = bool(loc and ciclu_nou and
                        (L.ciclu_de_schimbat(sistem.cale(loc[0]), loc[1], sistem.radacina.rstrip('/\\')) or
                         L.softcsa_de_schimbat(sistem.cale(loc[0]), loc[1], sistem.radacina.rstrip('/\\'))))
                if ciclu_necesar:
                    # Aceeasi asteptare ca la un import: fara inregistrari, PiP si fluxuri spre alt aparat.
                    self.repornire = (e.fel, e.sufix)
                    self.repornire_profil = False
                if loc:
                    key = (e.fel, e.sufix, loc)
                    sig = semn_fisiere(sistem, loc)
                    anterior = self.fisiere.get(key)
                    if (e.fel, e.sufix) in self.reia_semne:
                        anterior = (sig, sig)
                        self.reia_semne.discard((e.fel, e.sufix))
                    # Doua citiri stabile dupa schimbare, ca un upload in curs sa nu fie taiat.
                    if (anterior and sig == anterior[0] and sig != anterior[1]
                            and not H._import_ocupat() and not self.pachete_in_lucru):
                        if L.activata() and not H.in_curs():
                            self.repornire = (e.fel, e.sufix)
                            self.repornire_profil = not ciclu_necesar
                    self.fisiere[key] = (sig, anterior[1] if anterior else sig)
                    if H.in_curs():
                        self.fisiere[key] = (sig, sig)
                if x:
                    d = desface(log, x[1], x[4], captura[1], acum)
                    ultim = desface(log, x[1], x[4], captura[1], acum, ultim=True)
                    # Randul ECM nu contine TSID/ONID. Nu il atribuim unui SID ambiguu.
                    if len(self.ordine.serviciiPeSid().get(x[1], ())) > 1:
                        d, ultim = {}, {}
                    if d.get('t', 0) >= diagnostic.get('t', 0):
                        diagnostic = d
                    if ultim.get('t', 0) >= ultim_ecm.get('t', 0):
                        ultim_ecm = ultim
            if x and x[4] and captura == self.curent:
                pts = None
                if getattr(self, 'video_permis', False) and not getattr(self.session, 'pipshown', False):
                    pts = self.pts_video if hasattr(self, 'pts_video') else citeste_pts_video()
                self.publica_video(x, captura, diagnostic, ultim_ecm, pts, time.time(), time.monotonic())
            if ciclu_nou:
                self.ciclu_vazut = ciclu
        except Exception:
            # Erorile de citire nu publica niciodata configurarea in jurnal.
            pass
        finally:
            self.in_lucru = False


def porneste(session, ordine):
    global _controler
    if _controler is None:
        _controler = Controler(session, ordine)


# Starea cititoarelor este independenta de ECM si de canalul redat. Niciun nume
# de cititor, cont sau rand de jurnal nu intra in rezultatul comun TV/web.
CARDURI_CACHE_S = 5
CARDURI_VALABIL_S = 30
CARDURI_PORNIRE_S = 15
_CITITOR = re.compile(r'(?:cccam\(r\)\s+([^:\r\n]{1,128}):\s*|'
                      r'\(reader\)\s+([^\r\n]{1,128}?)\s+\[cccam\]\s+)(.*)$', re.I)


def _coada_carduri(cale):
    """Nu asteapta un FIFO/device; verifica fisierul DESCHIS, inclusiv dupa rotire."""
    try:
        fd = os.open(cale, os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0))
        with os.fdopen(fd, 'rb') as f:
            s = os.fstat(f.fileno())
            if not stat.S_ISREG(s.st_mode) or not 0 <= time.time() - s.st_mtime <= CARDURI_VALABIL_S:
                return ''
            f.seek(max(0, s.st_size - 65536))
            text = f.read(65536).decode('utf-8', 'replace')
            # Prima linie poate fi taiata. Nu o luam drept un eveniment intreg.
            return text.partition('\n')[2] if s.st_size > 65536 else text
    except (OSError, ValueError):
        return ''


def _prioritate_carduri(eveniment):
    mesaj = eveniment[2]
    # Doua cozi ale aceluiasi jurnal pot avea copii incomplete ale aceleiasi
    # secunde. La egalitate, o invalidare invinge dovada mai optimista.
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


def desface_carduri(text, pornit_la, acum=None):
    """Dovada explicita a protocolului, numai din procesul curent si ultimele 30 s.

    NO CARDS! este emis dupa verificarea conexiunii initializate si a listei
    goale. Waiting for CARDS si orice lipsa/refuz ECM nu dovedesc lista goala.
    Reconectarea sterge dovada precedenta a ACELUIASI cititor.
    """
    acum = time.time() if acum is None else acum
    rez = {'stare': 'necunoscut', 'conectat': None, 'carduri': None}
    if pornit_la is None:
        return rez
    cititoare, evenimente = {}, []
    for rand in text.splitlines()[-2000:]:
        t = _moment_carduri(rand, acum)
        if t is None or t < pornit_la or not 0 <= acum - t <= CARDURI_VALABIL_S:
            continue
        m = _CITITOR.search(rand)
        if m:
            evenimente.append((t, m.group(1) or m.group(2), m.group(3).strip().lower()))
    for t, nume, mesaj in sorted(evenimente, key=_prioritate_carduri):
        d = cititoare.setdefault(nume, {'stare': 'necunoscut', 'conectat': None, 'carduri': None})
        if re.match(r'(?:disconnected\b|login failed\b|connect failed\b|connection closed\b)', mesaj):
            d.update(stare='deconectat', conectat=False, carduri=None)
        elif re.match(r'(?:connecting\b|reconnecting\b|waiting for cards\b|login succeeded\b)', mesaj):
            d.update(stare='pornire', conectat=True if mesaj.startswith('login succeeded') else None,
                     carduri=None, inceput=t)
        elif mesaj == 'no cards!':
            d.update(stare='zero', conectat=True, carduri=0)
        elif mesaj.startswith('card added:'):
            d.update(stare='carduri', conectat=True, carduri=None)
        elif re.match(r'(?:card removed:|current card\b.*removed)', mesaj):
            d.update(stare='necunoscut', carduri=None)
        if d['stare'] == 'zero' and acum - d.get('inceput', pornit_la) < CARDURI_PORNIRE_S:
            d.update(stare='pornire', carduri=None)
    valori = list(cititoare.values())
    for d in valori:
        if d['stare'] == 'pornire' and acum - d.get('inceput', pornit_la) >= CARDURI_PORNIRE_S:
            d['stare'] = 'necunoscut'
    for stare_ceruta in ('carduri', 'zero', 'pornire'):
        gasite = [d for d in valori if d['stare'] == stare_ceruta]
        if gasite:
            rez.update({k: gasite[-1][k] for k in rez})
            return rez
    if valori and all(d['stare'] == 'deconectat' for d in valori):
        rez.update(stare='deconectat', conectat=False)
    elif any(d['conectat'] for d in valori):
        rez['conectat'] = True
    if not valori and 0 <= acum - pornit_la < CARDURI_PORNIRE_S:
        rez['stare'] = 'pornire'
    return rez


def text_carduri(date, traduce=lambda s: s):
    # Aliasul local _ pastreaza textele vizibile traducatorului si pe PC.
    _ = traduce
    stare_c = date.get('stare')
    if stare_c == 'zero':
        return _('Un cititor este conectat, dar are 0 carduri. Verifică abonamentul sau serverul de acces.')
    if stare_c == 'carduri':
        return _('Conectat, cu carduri prezente. Accesul la acest canal nu este garantat.')
    if stare_c == 'deconectat':
        return _('Cititor deconectat.')
    if stare_c == 'pornire':
        return _('Pornire sau reconectare recentă; aștept informațiile despre carduri.')
    if date.get('conectat'):
        return _('Conectat; numărul de carduri nu este cunoscut.')
    return _('Starea conexiunii și numărul de carduri nu sunt cunoscute.')


def _semn_carduri():
    """Numai generatia operatiei si doua legaturi, fara jurnal sau descoperire /proc."""
    from Components import HdsModuleAcces as H
    semn = [H.generatie(), bool(H.in_curs())]
    for cale in ('/etc/init.d/softcam', '/etc/init.d/cardserver'):
        try:
            semn.append(os.readlink(cale))
        except OSError:
            semn.append('')
    return tuple(semn)


def _identitate_carduri(sistem, pid):
    # Inode-ul /proc se schimba si cand un PID este refolosit.
    st = os.stat(sistem.cale('/proc/%d' % pid))
    return st.st_dev, st.st_ino


def _pornit_carduri(sistem, pids, acum):
    """Momentul procesului, nu data jurnalului ramas de la modulul anterior."""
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


def _citeste_carduri():
    """Numai pe fir; modulul ales, cel mult patru cozi de 64 KiB, fara retea."""
    from Components import HdsModuleAcces as H
    sistem = H.SistemAcces()
    for s in H.feluri_de_aratat(sistem, pregateste=False):
        e = s.ales_emulator()
        if e is None or e.fel != 'softcam' or not e.pids:
            continue
        if not any(n in e.sufix.lower() for n in ('oscam', 'ncam')):
            continue
        identitati = [(pid, _identitate_carduri(sistem, pid)) for pid in e.pids[:8]]
        acum = time.time()
        pornit = _pornit_carduri(sistem, e.pids, acum)
        jurnal, _loc = citeste_modul(sistem, e, brut=True)
        if any(_identitate_carduri(sistem, pid) != ident for pid, ident in identitati):
            return {}, []
        return desface_carduri(jurnal, pornit, acum), identitati
    return {}, []


class CacheCarduri:
    """O singura citire la cerere, partajata TV/web; rezultatele tarzii se arunca."""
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
                d = dict(self.date) if 0 <= acum - self.citit_la <= CARDURI_CACHE_S else {}
            return dict({'stare': 'necunoscut', 'conectat': None, 'carduri': None}, **d)
        except Exception:
            return {'stare': 'necunoscut', 'conectat': None, 'carduri': None}

    def _vii(self):
        try:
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
    """Un cititor persistent nice19; niciun text de configurare nu traverseaza pipe-ul."""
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
                # CPU1412A: fara pornire noua cat se raceste dupa un copil cazut.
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
            if not isinstance(rez, dict) or not {'date', 'repornire', 'pachete'} <= set(rez) <= {'date', 'repornire', 'pachete', 'profil'}:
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
        c.pts_video = q.get('pts_video')
        c.session = types.SimpleNamespace(pipshown=bool(q.get('pipshown')))
        c.curent = curent
        c.repornire = None
        c.repornire_profil = False
        c.reia_semne.update(tuple(s) for s in q['semne'])
        c._citeste_local(q['x'], c.curent)
        return dict(date=_date, repornire=c.repornire, pachete=c.pachete_in_lucru,
                    profil=bool(getattr(c, 'repornire_profil', False)))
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
