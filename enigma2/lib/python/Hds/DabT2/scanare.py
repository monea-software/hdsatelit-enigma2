# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
""""Scan current transponder": detector runs in a separate process (nice 10) on the transponder where the
running service is tuned, and the plugin only reads the resulting JSON. Made by hdsatelit.com.

eComponentScan is not used: it writes DVB services to lamedb, and we do not need lamedb (our services are
references with URL). The detector only reads section filters and packets on the demux, so it works with the service
running, without taking the tuner.

What the detector finds remains on the receiver via salveaza_rezultatul (background thread): feeds in scanate.json, channels
read from FIC in servicii.json, and the bouquet is rebuilt with them. Without channels a feed does not enter the bouquet
(bouquets.intrari_noi), so a scan that wouldn't read the channels would leave the bouquet empty.
"""
import json
import os

from . import compat, jurnal, tuner
from .limba import _

# the detector reads a PID with EDI until it has the station list of each ensemble (at most 9 s per PID, see
# detector.TIMP_PID_MPE_S); the timeout also covers the interpreter startup on the receiver
TIMP_DETECTOR_S = 25
TERMEN_S = 60
IESIRE_MAX = 1024 * 1024
PROGRES = b'HDS-GASIT '
ERORI_MAX = 4096
ERORI_RANDURI = 12           # last lines from stderr (without progress), for raw text and log
RAND_MAX = 300               # ... each truncated to this many characters
NECITIT_MAX = 2000           # beginning of the output that could not be read, for raw text


def mesaj_esec():
    """Phrase on screen when the detector gives no response (unread output, timeout, error): what happened and
    what to do. Technical detail (exit code, timeout) stays separate, in Scanare.detaliu."""
    return _('Scanarea s-a oprit inainte de sfarsit si nu a salvat nimic. Incearca din nou.')

POL = {0: 'H', 1: 'V', 2: 'L', 3: 'R'}
SISTEM = {0: 'DVB-S', 1: 'DVB-S2'}
MODULATIE = {0: 'auto', 1: 'QPSK', 2: '8PSK', 3: 'QAM16', 4: '16APSK', 5: '32APSK'}
PLS = {0: 'root', 1: 'gold', 2: 'combo'}
FEC = {0: 'auto', 1: '1/2', 2: '2/3', 3: '3/4', 4: '5/6', 5: '7/8', 6: '8/9', 7: '3/5', 8: '4/5', 9: '9/10'}


def transponder_curent(sesiune):
    """Transponder of the running service, in list format. None if it is not a satellite service."""
    try:
        s = sesiune.nav.getCurrentService()
        fi = s and s.frontendInfo()
        if not fi:
            return None
        d = fi.getTransponderData(True) or {}
    except Exception:
        jurnal.eroare('scanare', 'transponder_curent')
        return None
    return transponder_din_enigma(d)


def transponder_din_enigma(d):
    d = dict((str(k), v) for k, v in (d or {}).items())
    tip = str(d.get('tuner_type', 'DVB-S'))
    if 'DVB-S' not in tip or not d.get('frequency') or d.get('orbital_position') is None:
        return None
    poz = int(d.get('orbital_position'))
    is_id = d.get('is_id', -1)
    return {
        'id': 'scanat_%d_%d%s' % (poz, int(d['frequency']) // 1000, POL.get(d.get('polarization'), 'H').lower()),
        'pozitie': poz,
        'frecventa': int(d['frequency']),
        'pol': POL.get(d.get('polarization'), 'H'),
        'sr': int(d.get('symbol_rate') or 0),
        'sistem': SISTEM.get(d.get('system'), 'DVB-S'),
        'modulatie': MODULATIE.get(d.get('modulation'), 'QPSK'),
        'fec': FEC.get(d.get('fec_inner'), 'auto'),
        'is_id': is_id if isinstance(is_id, int) and is_id >= 0 else None,
        'pls_cod': d.get('pls_code') if isinstance(is_id, int) and is_id >= 0 else None,
        'pls_mod': PLS.get(d.get('pls_mode'), 'root') if isinstance(is_id, int) and is_id >= 0 else None,
        'feeduri': [],
    }


def citeste_raspuns(text):
    """Detector's JSON object from everything that came on output. -> dict or None.

    Only JSON comes on stdoutAvail. On dataAvail (reserve) come also stderr chunks: progress lines ("HDS-GASIT
    {...}") and, rarely, interpreter warnings. A progress line is extracted wherever it is, not just at the beginning
    of a line: enigma2 reads stdout in 2048-byte chunks, so an stderr chunk can fall between two chunks of
    the same JSON. The object is read from the first line starting with "{"; what comes after it is ignored."""
    if not text:
        return None
    marcaj = PROGRES.decode('ascii')
    parti = []
    i = 0
    while True:
        j = text.find(marcaj, i)
        if j < 0:
            parti.append(text[i:])
            break
        parti.append(text[i:j])
        k = text.find('\n', j)
        if k < 0:
            break
        i = k + 1
    curat = ''.join(parti)
    if curat.startswith('{'):
        inceput = 0
    else:
        inceput = curat.find('\n{') + 1
        if inceput == 0:
            return None
    try:
        rez, _sfarsit = json.JSONDecoder().raw_decode(curat, inceput)
    except ValueError:
        return None
    return rez if isinstance(rez, dict) else None


class Scanare(object):
    """Starts the detector and returns the plugin-type feeds. la_gata(ok, feeduri_sau_mesaj).
    la_progres(dict), optional: each assembly found, while the detector is still working (HDS-FOUND rows from
    stderr). After finish `raspuns` holds the entire detector response (candidates, programs), for raw text. Without
    response: `cod` (exit code), `detaliu` (short technical text, to show under the simple phrase), `erori_detector`
    (last rows from stderr, without progress) and `necitit` (beginning of output that could not be read)."""

    def __init__(self, profil, cale_plugin):
        self.profil = profil
        self.cale_plugin = cale_plugin
        self._container = None
        self._iesire = []
        self._marime = 0
        self._la_gata = None
        self._la_progres = None
        self._erori = b''
        self._timer = None
        self._conexiuni = []          # container and timer link manners (object-signals: kept here)
        self.raspuns = None
        self.cod = None
        self.detaliu = ''
        self.erori_detector = []
        self.necitit = ''

    def ruleaza(self):
        return self._container is not None

    def cale_detector(self):
        """detector.py stays next to this module (common code, in the image or in the package for other images). Reserve:
        old layouts, with common code copied into the plugin (<plugin>/common, <plugin>/motor)."""
        candidati = [os.path.join(os.path.dirname(os.path.abspath(__file__)), 'detector.py')]
        if self.cale_plugin:
            candidati += [os.path.join(self.cale_plugin, 'comun', 'detector.py'),
                          os.path.join(self.cale_plugin, 'motor', 'detector.py')]
        for c in candidati:
            if os.path.exists(c):
                return c
        return candidati[0]

    def porneste(self, la_gata, la_progres=None):
        if self._container is not None:
            return False
        script = self.cale_detector()
        self._la_gata = la_gata
        self._la_progres = la_progres
        self._iesire, self._marime, self._erori = [], 0, b''
        self.raspuns = None
        self.cod, self.detaliu, self.erori_detector, self.necitit = None, '', [], ''
        try:
            from enigma import eConsoleAppContainer, eTimer
            c = eConsoleAppContainer()
            # JSON comes only on stdout. dataAvail receives in Enigma2 and every piece of stderr
            # (eConsoleAppContainer::readyErrRead), so progress from stderr would mix into JSON; stdoutAvail
            # has only stdout. Where missing (old images), dataAvail, and citeste_raspuns removes progress.
            iesire = getattr(c, 'stdoutAvail', None)
            self._conexiuni.append(compat.conecteaza(c.dataAvail if iesire is None else iesire, self._date))
            self._conexiuni.append(compat.conecteaza(c.appClosed, self._inchis))
            try:
                # error pipe always emptied (otherwise the detector stops when full); progress lines
                # are passed on
                self._conexiuni.append(compat.conecteaza(c.stderrAvail, self._erori_venite))
            except Exception:
                pass
            self._container = c
            # without `2>/dev/null`: a closed pipe can make enigma2 blockingly wait for the process (releu_http.muta_erorile)
            comanda = 'exec nice -n 10 %s %s %d %s' % (compat.interpretor_python(), script, TIMP_DETECTOR_S,
                                                       self.profil.tip)
            if c.execute(comanda):
                self._curata()
                return False
            self._timer = eTimer()
            self._conexiuni.append(compat.conecteaza_timer(self._timer, self._termen))
            self._timer.start(TERMEN_S * 1000, True)
            jurnal.noteaza(self.profil.eticheta, 'detector pornit')
            return True
        except Exception:
            jurnal.eroare(self.profil.eticheta, 'pornirea detectorului')
            self._curata()
            return False

    def _date(self, date):
        try:
            if self._marime < IESIRE_MAX:
                self._iesire.append(date)
                self._marime += len(date)
        except Exception:
            pass

    def _erori_venite(self, date):
        """detector stderr: "HDS-FOUND {json}" rows go to la_progres; the others (warnings, a
        Traceback) remain, last ERORI_RANDURI, for raw text and log when response is missing."""
        try:
            if not isinstance(date, bytes):
                date = str(date).encode('utf-8', 'replace')
            linii = (self._erori + date).split(b'\n')
            self._erori = linii.pop()[-ERORI_MAX:]
            for linie in linii:
                self._rand_eroare(linie)
        except Exception:
            jurnal.eroare(self.profil.eticheta, 'progresul detectorului')

    def _rand_eroare(self, linie):
        if linie.startswith(PROGRES):
            if self._la_progres is None:
                return
            try:
                x = json.loads(linie[len(PROGRES):].decode('utf-8', 'replace'))
            except ValueError:
                return
            if isinstance(x, dict) and self._la_progres is not None:
                self._la_progres(x)
            return
        text = linie.decode('utf-8', 'replace').rstrip()
        if text.strip():
            # native form (UTF-8 bytes on 2.7): the line also reaches the log, next to native texts
            self.erori_detector.append(compat.text_nativ(text[:RAND_MAX]))
            del self.erori_detector[:-ERORI_RANDURI]

    def _ultimul_rand_eroare(self):
        """Stderr line left without newline when the process stopped."""
        rest, self._erori = self._erori, b''
        if rest:
            try:
                self._rand_eroare(rest)
            except Exception:
                pass

    def _jurnal_erori(self):
        return '; stderr: %s' % ' | '.join(self.erori_detector[-3:]) if self.erori_detector else ''

    def _curata(self):
        c, self._container = self._container, None
        compat.deconecteaza_toate(self._conexiuni)
        if self._timer is not None:
            try:
                self._timer.stop()
            except Exception:
                pass
            self._timer = None
        return c

    def opreste(self):
        c = self._curata()
        if c is not None:
            try:
                if c.running():
                    c.kill()
            except Exception:
                pass
        self._la_gata = None
        self._la_progres = None

    def _termen(self):
        cb = self._la_gata
        self.opreste()
        self.detaliu = _('Detectorul nu s-a oprit la timp (%d s).') % TERMEN_S
        jurnal.noteaza(self.profil.eticheta, 'detectorul oprit la termen (%d s)%s' % (TERMEN_S, self._jurnal_erori()))
        if cb:
            cb(False, mesaj_esec())

    def _inchis(self, cod=None):
        cb = self._la_gata
        chemat = [False]

        def raspunde(ok, rez):
            chemat[0] = True
            if cb:
                cb(ok, rez)
        try:
            self._curata()
            self._la_gata = None
            self._la_progres = None
            self.cod = cod
            self._ultimul_rand_eroare()
            bucati = [b if isinstance(b, bytes) else (b if compat.e_text(b) else str(b)).encode('utf-8', 'replace')
                      for b in self._iesire]
            self._iesire = []
            text = b''.join(bucati).decode('utf-8', 'replace')
            rez = citeste_raspuns(text)
            if rez is None:
                self.necitit = text[:NECITIT_MAX]
                self.detaliu = _('Detectorul s-a oprit cu codul %s, fara un raspuns care sa se poata citi.') % cod
                jurnal.noteaza(self.profil.eticheta, 'raspunsul detectorului nu se poate citi (cod %s, %d caractere): '
                               '%r%s' % (cod, len(text), text[:160], self._jurnal_erori()))
                raspunde(False, mesaj_esec())
                return
            self.raspuns = rez
            feeduri = [f for f in rez.get('feeduri') or [] if isinstance(f, dict) and f.get('tip') == self.profil.tip]
            jurnal.noteaza(self.profil.eticheta, 'detector gata: %d feed-uri, %d posturi'
                           % (len(feeduri), sum(len(f.get('posturi') or []) for f in feeduri)))
            raspunde(True, feeduri)
        except Exception:
            jurnal.eroare(self.profil.eticheta, 'rezultatul detectorului')
            # without response the scan screen would remain on "Searching..."
            if not chemat[0]:
                try:
                    self.detaliu = self.detaliu or _('Raspunsul detectorului nu s-a putut prelucra (detalii in jurnal).')
                    raspunde(False, mesaj_esec())
                except Exception:
                    jurnal.eroare(self.profil.eticheta, 'raspunsul catre ecran')


def text_transponder(tp):
    return tuner.text_transponder(tp)


# ---------------------------------------------------------------- what remains after scanning
FELURI_PRIN_8001 = ('t2mi', 'abertis', 'ts2na', 'ts2na12', 'tsniv2ni')     # T2-MI, TS in PID and ETI: on HiSilicon only via port 8001


def cauta_in_lista(lista, tp, feed):
    """Detector feed in the unified list (liste.incarca): transponder by position, frequency (+-2 MHz),
    polarization and stream, feed by key (PID + IP/port for EDI, PID + PLP for T2). -> (feed, transponder)
    or (None, None). ID may differ from detector's: manual.json has priority over scanate.json."""
    from . import liste
    try:
        cheie = liste._cheie_feed(feed)
    except (KeyError, TypeError):
        return None, None
    for t in (lista or {}).get('transpondere', []):
        if not liste._acelasi_transponder(t, tp):
            continue
        for f in t.get('feeduri', []):
            try:
                if liste._cheie_feed(f) == cheie:
                    return f, t
            except (KeyError, TypeError):
                continue
    return None, None


def feed_candidat_t2(candidat, tp):
    """A PID with T2MI_descriptor that the detector could not confirm (on receiver T2-MI comes only via 8001):
    feed to try via relay, with PLP 0 (the one used by all multiplexes in the list). A TS PID in PID (abertis
    type, stream_type 0x90 in a program without video and audio): abertis feed, with its carrier
    (program SID, tsid from PAT)."""
    pid = candidat.get('pid')
    if not isinstance(pid, int) or not 0 < pid < 8191:
        return None
    if candidat.get('fel') == 'abertis':
        f = {'id': 'det_ab_%d_%d_%04x' % (int(tp.get('pozitie') or 0), int(tp.get('frecventa') or 0) // 1000, pid),
             'tip': 't2', 'fel': 'abertis', 'pid': pid, 'plp': None,
             'nume': candidat.get('serviciu') or 'Abertis %d' % pid, 'confirmat': True}
        if isinstance(candidat.get('purtator'), dict):
            f['purtator'] = dict(candidat['purtator'])
        return f
    f = {'id': 'det_t2_%d_%d_%04x' % (int(tp.get('pozitie') or 0), int(tp.get('frecventa') or 0) // 1000, pid),
            'tip': 't2', 'fel': 't2mi', 'pid': pid, 'plp': 0,
            'nume': candidat.get('serviciu') or 'DVB-T2 PID %d' % pid, 'confirmat': True}
    if isinstance(candidat.get('purtator'), dict):
        f['purtator'] = dict(candidat['purtator'])
        if candidat.get('acces') == 'BISS':
            f['acces'] = 'BISS'
    return f


def stergeri_plp0_vechi(profil, lista, tp):
    """T2P9 (0.8.0): a previous search put in scanate.json, for each PID from tables, a feed with PLP 0 (det_t2_...),
    and when the list already had the PID with its true PLP (53E 10909: 5 duplicates, which took all spots during learning,
    ahead of Krasnodar and Sochi). On the searched transponder, the PLP 0 duplicate of a PID that the list also has with
    another PLP, from a feed that is not det_, is removed from scanate.json. -> how many were removed"""
    from . import liste
    scoase = 0
    for t in (lista or {}).get('transpondere', []):
        if not liste._acelasi_transponder(t, tp):
            continue
        feeds = [f for f in t.get('feeduri', []) if isinstance(f, dict) and f.get('tip') == 't2']
        adevarate = set(f.get('pid') for f in feeds
                        if not str(f.get('id') or '').startswith('det_') and f.get('plp') not in (None, 0))
        for f in feeds:
            if (str(f.get('id') or '').startswith('det_t2_') and f.get('fel') == 't2mi' and f.get('plp') == 0
                    and f.get('pid') in adevarate):
                if liste.scoate_scanat(profil.tip, f['id'], profil.director):
                    scoase += 1
    return scoase


def salveaza_rezultatul(profil, tp, feeduri, candidati=None, director_enigma2=None, incorporat=None,
                        cu_nedecodabile=False, invatari_max=4):
    """Blocking: called from background thread, under the write lock (pornire._sub_zavor). What the detector found
    remains on the receiver even after reboot: feeds in scanate.json, stations read from FIC in servicii.json (under the
    ID from the unified list), then the bouquet ("DAB+ from satellite" / "DVB-T2 from satellite") and its index. Reloading
    bouquets in enigma2 remains for the main thread.

    Feeds listened to only via port 8001 (T2-MI, ETI) and those found without channels do not yet have a channel
    list: enter `de_invatat`, which the caller relays one by one (Controller.learn), except for those already
    known by servicii.json (learned during a previous scan or when they were active): those go directly to
    `gasite`, without another relay pass. New PIDs with T2MI_descriptor are also tried on already known transponders
    (`adaugat`: removed if learning fails). BISS carrier is learned from tables, without access data. -> {'found':
    [(feed, tp, channels)], 'de_invatat': [(feed, tp, added)], 'new': new feeds in scanate.json, 'bouquet':
        bouquets.rebuild(...)}"""
    from . import buchete, liste
    feeduri = [f for f in feeduri or [] if isinstance(f, dict) and f.get('tip') == profil.tip]
    lista = liste.incarca(profil.tip, profil.director, incorporat)
    # Confirmed probes must retain the catalogue identity as well.
    for i, f in enumerate(feeduri):
        cunoscut, _t = cauta_in_lista(lista, tp, f)
        if (cunoscut is not None and 'BISS' in (f.get('acces'), cunoscut.get('acces'))
                and isinstance(f.get('purtator'), dict)):
            feeduri[i] = dict(cunoscut, purtator=dict(f['purtator']), acces='BISS', confirmat=True)
            if f.get('posturi'):
                feeduri[i]['posturi'] = f['posturi']
    noi, din_lista = [], set()
    if profil.tip == 't2':
        # Each signalled PID is independent of the other feeds on this carrier.
        for t in lista.get('transpondere', []):
            if liste._acelasi_transponder(t, tp):
                din_lista.update(f.get('pid') for f in t.get('feeduri', []) if f.get('tip') == 't2')
        vazute = set(f.get('pid') for f in feeduri)
        for c in candidati or []:
            if not (isinstance(c, dict) and c.get('tip') == 't2' and c.get('pid') not in vazute):
                continue
            if c.get('fel') == 'abertis' and c.get('pid') in din_lista:
                continue
            if din_lista and c.get('fel') != 'abertis' and c.get('pid') not in din_lista and 't2mi_stream_id' not in c:
                continue
            f = feed_candidat_t2(c, tp)
            if f is not None:
                cunoscut, _t = cauta_in_lista(lista, tp, f)
                if cunoscut is not None:
                    if 'purtator' not in f or 'BISS' not in (f.get('acces'), cunoscut.get('acces')):
                        continue
                    # Keep the stable id, names and previously learned programmes.
                    f = dict(cunoscut, purtator=f['purtator'], acces='BISS', confirmat=True)
                elif f.get('fel') == 't2mi' and f['pid'] in din_lista:
                    # T2P9 (0.8.0): the PID is already in the list with its PLPs (53E 10909: Krasnodar PLP 1 and Sochi PLP
                    # 2 on PID 4105); a new feed with PLP 0 would be a duplicate and would take the place of a learning.
                    # List feeds come below, each with its PLP.
                    continue
                vazute.add(f['pid'])
                noi.append(f)
    if profil.tip == 't2' and stergeri_plp0_vechi(profil, lista, tp):
        lista = liste.incarca(profil.tip, profil.director, incorporat)
    n_noi = 0
    if feeduri or noi:
        n_noi = liste.adauga_scanat(profil.tip, tp, feeduri + noi, profil.director)
        lista = liste.incarca(profil.tip, profil.director, incorporat)
    memorate = buchete.citeste_servicii(profil)

    def stiute(feed):
        # programs written in the list (abertis type) are taken as learned: the transponder has just been caught, and an
        # encrypted stream cannot be read through the relay without the user's access module; a copy of them from a
        # previous scan (buchete.copie_din_lista) is written again, from the current list
        # only abertis type: for T2-MI, programs from the list enter the bouquet after a regular scan
        # (buchete.servicii_feed), and here the stream is learned again through the relay, so that its list is the current one
        x = (memorate.get(buchete._curata_id(feed.get('id'))) or {}).get('servicii') or []
        if feed.get('programe') and buchete.e_abertis(feed) and (not x or buchete.copie_din_lista(feed, x)):
            fid = buchete._curata_id(feed.get('id'))
            if buchete.salveaza_servicii(profil, fid, feed.get('programe')):
                memorate[fid] = {'servicii': buchete._servicii_curate(profil, feed.get('programe'))}
            x = (memorate.get(fid) or {}).get('servicii') or []
        return x

    gasite, de_invatat, chei = [], [], set()
    for f in feeduri + noi:
        feed_u, tp_u = cauta_in_lista(lista, tp, f)
        if feed_u is None:
            continue
        chei.add(liste._cheie_feed(feed_u))
        posturi = [p for p in f.get('posturi') or [] if isinstance(p, dict)]
        if posturi and f not in noi:
            buchete.salveaza_servicii(profil, buchete._curata_id(feed_u.get('id')), posturi)
            gasite.append((feed_u, tp_u, posturi))
        elif stiute(feed_u):
            gasite.append((feed_u, tp_u, stiute(feed_u)))
        else:
            de_invatat.append((feed_u, tp_u, f in noi and f.get('pid') not in din_lista))
    # list feeds on this transponder that come only via 8001: the detector cannot see them on the receiver
    for t in lista.get('transpondere', []):
        if not liste._acelasi_transponder(t, tp):
            continue
        for f in sorted(t.get('feeduri', []), key=lambda x: x.get('stare_verificare') != 'merge'):
            if f.get('tip') != profil.tip or str(f.get('fel')) not in FELURI_PRIN_8001:
                continue
            if f.get('stare_verificare') == liste.STARE_NEDECODABIL or liste._cheie_feed(f) in chei:
                continue
            chei.add(liste._cheie_feed(f))
            if stiute(f):
                gasite.append((f, t, stiute(f)))
            else:
                de_invatat.append((f, t, False))
    # T2P9 (0.8.0): list feeds of the searched transponder are all learned (53E 10909 has 6: the limit of
    # 4 cut the last two, Krasnodar and Sochi); the limit remains for new PIDs and sister multiplexes below
    proprii = len(de_invatat)
    # sister multiplexes (a tester's request, Cyprus 39E): the same operator also has other transponders on the same
    # position (Hellas Sat DTT mux 1 on 11760 H, mux 2 on 11778.5 H). The search started from one learns the other as well:
    # same position, same country, verified on the receiver ("works"), listened via 8001. Until now the second mux was
    # found only from "Streams and settings", feed by feed. The learning relay tunes its transponder by itself.
    # (feed key, liste._cheie_feed, does not depend on transponder: here IDs are compared)
    tari, pozitii, ids = set(), set(), set(f.get('id') for f, _t, _x in gasite + de_invatat)
    for f, t, _x in gasite + de_invatat:
        if f.get('tara'):
            tari.add(f.get('tara'))
            pozitii.add(t.get('pozitie'))
    for t in lista.get('transpondere', []) if tari and profil.tip == 't2' else []:   # DVB-T2 only (tested on receiver)
        if t.get('pozitie') not in pozitii or liste._acelasi_transponder(t, tp):
            continue
        for f in t.get('feeduri', []):
            if f.get('tip') != profil.tip or str(f.get('fel')) not in FELURI_PRIN_8001:
                continue
            if f.get('tara') not in tari or f.get('stare_verificare') != 'merge' or f.get('id') in ids:
                continue
            ids.add(f.get('id'))
            if stiute(f):
                gasite.append((f, t, stiute(f)))
            else:
                de_invatat.append((f, t, False))
    # an empty bouquet is not created at a scan without result (it would appear in the channel list as an empty folder);
    # one that exists is rebuilt anyway (missing feed entries exit)
    rez_b = {'schimbat': False, 'intrari': 0, 'feeduri': 0}
    if gasite or os.path.exists(os.path.join(director_enigma2 or buchete.DIRECTOR_ENIGMA2, profil.buchet)):
        pentru_buchet = lista if cu_nedecodabile else liste.fara_nedecodabile(lista)
        rez_b = buchete.reface(profil, pentru_buchet, director_enigma2, reincarca=False)
    din_lista_aici = [x for x in de_invatat[:proprii] if not x[2]]
    de_invatat = din_lista_aici + ([x for x in de_invatat[:proprii] if x[2]] + de_invatat[proprii:])[:invatari_max]
    return {'gasite': gasite, 'de_invatat': de_invatat, 'noi': n_noi, 'buchet': rez_b}
