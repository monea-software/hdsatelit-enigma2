# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Verdictul ECM al canalului curent. Niciun rand brut nu iese din cititor.

Citirea fisierelor si a API-ului local se face pe fir. Identitatea si momentul
zapului se verifica din nou inaintea publicarii. Rezultatul are numai numere,
un verdict inchis si referinta canalului, fara nume de conturi sau adrese.
"""
import datetime
import os
import re
import threading
import time

_ECM = re.compile(r'\(([0-9a-f]{4})@[0-9a-f]+/[0-9a-f]+/([0-9a-f]{4})/[^)]*\)'
                  r'\s*:\s*(timeout|not\s*found|found|cache[0-9]*)\s*\((\d+)\s*ms\)', re.I)
_ORA = re.compile(r'(?:(\d{4})/(\d\d)/(\d\d)\s+)?(\d\d):(\d\d):(\d\d)(?:\.(\d+))?')
_lacat = threading.RLock()
_date = {}
_controler = None
_api_asteapta = {}


def desface(text, sid, caids, dupa, acum=None):
    """Ultimul raspuns pentru SID si CAID, dat dupa zap. Restul se arunca."""
    acum = time.time() if acum is None else acum
    rez = {}
    ultime = {}
    for rand in str(text).splitlines()[-500:]:
        m, ora = _ECM.search(rand), _ORA.search(rand)
        if not m or not ora or int(m[2], 16) != sid or int(m[1], 16) not in caids:
            continue
        try:
            d = datetime.datetime.fromtimestamp(acum)
            y, mo, day = [int(v) for v in ora.group(1, 2, 3)] if ora[1] else (d.year, d.month, d.day)
            moment = datetime.datetime(y, mo, day, int(ora[4]), int(ora[5]), int(ora[6])).timestamp()
            if ora[7]:
                moment += float('0.' + ora[7])
            if not ora[1] and moment > acum + 1:
                moment -= 86400
        except (ValueError, OverflowError, OSError):
            continue
        # Nu acceptam un rand din aceeasi secunda, scris inainte de zap.
        if moment < dupa or moment > acum + 1 or acum - moment > 30:
            continue
        rezultat = m[3].lower().replace(' ', '')
        rezultat = 'found' if rezultat.startswith('cache') else rezultat
        d = {'caid': int(m[1], 16), 'ms': min(int(m[4]), 3600000),
               'rezultat': rezultat, 't': moment}
        if moment >= ultime.get(d['caid'], {}).get('t', 0):
            ultime[d['caid']] = d
        if moment >= rez.get('t', 0):
            rez = d
    # Cu cereri paralele un CAID poate refuza, iar altul poate da cheia.
    # Un raspuns bun proaspat pe alt CAID evita o repornire fara rost.
    if rez.get('rezultat') in ('timeout', 'notfound'):
        bune = [d for c,d in ultime.items() if c != rez['caid'] and d['rezultat'] == 'found']
        if bune:
            return max(bune,key=lambda d:d['t'])
    return rez


def stare(ref, acum=None):
    acum = time.time() if acum is None else acum
    with _lacat:
        if _date.get('ref') != ref or not 0 <= acum - _date.get('t', 0) <= 30:
            return {}
        return dict(_date)


def text(ref, traduce=lambda s: s):
    d = stare(ref)
    if d.get('rezultat') not in ('timeout', 'notfound'):
        return ''
    motiv = traduce('răspuns expirat') if d['rezultat'] == 'timeout' else traduce('cheie refuzată')
    return traduce('Sursa accesului nu a dat cheia pentru acest canal: CAID %04X, %s, %d ms.') % (
        d['caid'], motiv, d['ms'])


def _coada(cale):
    try:
        if time.time() - os.stat(cale).st_mtime > 30:
            return ''
        with open(cale, 'rb') as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 65536))
            return f.read(65536).decode('utf-8', 'replace')
    except OSError:
        return ''


def citeste_modul(sistem, modul):
    """Pe fir: configurarea procesului ales, apoi jurnal local sau API local."""
    from Components import HdsModuleAcces as H, HdsAccesLocal as L
    loc = H._loc_acces_local(sistem, modul.cale, modul.pids)
    if loc is None:
        return '', None
    dosar, familie = loc
    cale = sistem.cale(os.path.join(dosar, familie + '.conf'))
    continut = L._citeste(cale)
    loguri = []
    for s in L._sectiuni(continut)[1]:
        if s['nume'] == b'global':
            loguri.extend(os.fsdecode(p.strip()) for p in s['valori'].get(b'logfile', b'').split(b';'))
    loguri.append('/tmp/' + modul.sufix + '.log')
    texte = [_coada(sistem.cale(p)) for p in loguri if p.startswith('/')]
    text_log = '\n'.join(t for t in texte if t)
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
    from Components import HdsAccesLocal as L
    dvb = [s for s in L._sectiuni(configurare)[1] if s['nume'] == b'dvbapi']
    if not dvb:
        return ''
    user = dvb[-1]['valori'].get(b'user', b'dvbapi').decode('utf-8', 'replace')
    if not user:
        return ''
    tipar = re.compile(r'\(ecm\)\s+' + re.escape(user) + r'\s+\(')
    return '\n'.join(line for line in text_log.splitlines() if tipar.search(line))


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
        self.ceas = eTimer()
        self.ceas.callback.append(self.pas)
        self.ceas.start(2000, False)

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
            self.curent = (ref, time.time())
            with _lacat:
                _date = {}
        self.reia_dupa_refuz(x)
        if self.repornire:
            from Components import HdsModuleAcces as H
            fel, sufix = self.repornire
            nav = self.session.nav
            if (not H.in_curs() and not H._import_ocupat() and not self.pachete_in_lucru and not nav.getRecordings()
                    and not getattr(self.session, 'pipshown', False) and not self.ordine._fluxuri()):
                def gata(_rez):
                    self.reia_semne.add((fel, sufix))
                op = H.Operatie('reporneste', fel=fel, sufix=sufix, la_final=gata)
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
        global _date
        try:
            from Components import HdsModuleAcces as H, HdsAccesLocal as L
            sistem = H.SistemAcces()
            try:
                from Components import HdsPazaScripturi as P
                self.pachete_in_lucru = P.opkg_lucreaza(sistem)
            except ImportError:
                self.pachete_in_lucru = False
            acum = time.time()
            # Descoperirea /proc este costisitoare. Se reface rar sau dupa schimbarea legaturii.
            semn = self.ordine._semnModule()
            if not self.ales or acum - self.ales_la > 60 or semn != self.ales[0]:
                module = []
                for s in H.feluri_de_aratat(sistem, pregateste=False):
                    e = s.ales_emulator()
                    if e is not None and e.pids and ('oscam' in e.sufix.lower() or 'ncam' in e.sufix.lower()):
                        module.append(e)
                self.ales, self.ales_la = (semn, module), acum
            for e in self.ales[1]:
                log, loc = citeste_modul(sistem, e)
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
                    self.fisiere[key] = (sig, anterior[1] if anterior else sig)
                    if H.in_curs():
                        self.fisiere[key] = (sig, sig)
                if x:
                    d = desface(log, x[1], x[4], captura[1], acum)
                    # Randul ECM nu contine TSID/ONID. Nu il atribuim unui SID ambiguu.
                    if len(self.ordine.serviciiPeSid().get(x[1], ())) > 1:
                        d = {}
                    if d and captura == self.curent:
                        d['ref'] = x[0]
                        with _lacat:
                            _date = d
        except Exception:
            # Erorile de citire nu publica niciodata configurarea in jurnal.
            pass
        finally:
            self.in_lucru = False


def porneste(session, ordine):
    global _controler
    if _controler is None:
        _controler = Controler(session, ordine)
