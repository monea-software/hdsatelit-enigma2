# -*- coding: utf-8 -*-
"""Tunerul imprumutat unui PC: operatiile pe frontend, datele din demux, oprirea motorului.

Facut de Monea Software pentru HD Satelit. Contractul: CONTRACT-TUNER.md, sectiunile 7-10.

Fire, pentru fiecare tuner imprumutat:
  - firul de operatii: cererile PC-ului, strict in ordinea sosirii (ioctl pe frontend);
  - firul de date: filtrele demux, proba caii TS, citirea; doar el deschide si inchide fd-urile demux;
  - firul de trimitere al conexiunii de date: coada cu margine, cele mai vechi cadre se arunca.
Oprirea motorului poate veni din orice fir (paznicul serverului, eliberarea): orice ioctl pe frontend trece
prin acelasi zavor, iar pasii unei secvente SEC iau zavorul pe rand, deci STOP intra intre ei.
Nimic de aici nu cheama enigma2. Nucleul (open/ioctl/read) vine din afara: real pe receptor, fals la probe.
"""
from __future__ import absolute_import, division

import collections
import errno
import socket
import threading
import time

from . import diseqc
from . import dvb
from . import flux8001
from . import jurnal
from . import protocol
from .protocol import EroareProtocol
from .unelte import monoton

try:
    import queue as _queue
except ImportError:                      # Python 2
    import Queue as _queue

ET = 'tuner'
CITIRE_TS = 188 * protocol.PACHETE_PE_CADRU_TS
CITIRE_SECTIUNE = 8192
PROBA_CALE_S = 2.0
PACHETE_BUNE_MINIM = 3
FLUX_PORNIRE_S = 10.0                    # cat asteptam primii octeti din 8001 (enigma2 acordeaza tunerul)
CANAL_REDOBANDIT_S = 6.0
PAUZA_DUPA_INCHIDERE_S = 0.5             # enigma2 sa vada inchiderea sesiunii vechi inainte de cererea noua
HARTA_MAX_S = 3.0                        # cat asteapta o sesiune PMT-ul serviciului cerut (ca setul sa-l aiba intreg)
VERIFICARE_LIPSA_S = 0.5
# plugin 0.1.3: sectiunile raman pe demux si cat curge 8001. Demuxul trebuie sa fie cel legat de tunerul nostru:
# PAT-ul lui trebuie sa fie cel din TS-ul 8001 (PID 0 vine gratis); altfel se cauta pe celelalte demuxuri.
PAT_PROASPAT_S = 2.0                     # un PAT mai vechi de atat nu dovedeste nimic (se trimite de cateva ori/s)
DEMUX_VERIFICARE_S = 3.0                 # cat se asteapta PAT-ul potrivit inainte de cautare
CAUTARE_DEMUX_S = 1.5                    # cat asculta cautarea pe celelalte demuxuri
CAUTARE_DEMUX_PAUZA_S = 30.0             # intre doua cautari fara rezultat
MAX_DEMUX = 8
IESIRE_TERMEN_S = 30.0                   # iesirea din 8001 ceruta de firul de operatii (pornire 10 s + canal 6 s)
OP_IGNORATE_IN_FLUX = ('FE_SET_TONE', 'FE_SET_VOLTAGE', 'FE_ENABLE_HIGH_LNB_VOLTAGE', 'FE_SET_FRONTEND_TUNE_MODE')
FARA_MOTOR = '/etc/enigma2/hdstunerretea/fara_motor'
INTREG = (int, type(2 ** 64))              # pe Python 2 pe 32 de biti numerele mari sunt long

OP_FE_CITIRE = {
    'FE_READ_STATUS': 'status', 'FE_READ_BER': 'ber', 'FE_READ_SNR': 'snr',
    'FE_READ_SIGNAL_STRENGTH': 'signal', 'FE_READ_UNCORRECTED_BLOCKS': 'ucb',
}
OP_FE_INT = {
    'FE_SET_TONE': ('tone', (0, 1)),
    'FE_SET_VOLTAGE': ('voltage', (0, 1, 2)),
    'FE_ENABLE_HIGH_LNB_VOLTAGE': ('high', (0, 1)),
    'FE_DISEQC_SEND_BURST': ('burst', (0, 1)),
    'FE_SET_FRONTEND_TUNE_MODE': ('mode', None),
}


def _int(cerere, cheie, permise=None, minim=None, maxim=None):
    v = cerere.get(cheie)
    if isinstance(v, bool) or not isinstance(v, INTREG):
        raise EroareProtocol('PARAMETRI_INVALIZI', '%s lipseste sau nu e intreg' % cheie)
    if permise is not None and v not in permise:
        raise EroareProtocol('PARAMETRI_INVALIZI', '%s = %r' % (cheie, v))
    if (minim is not None and v < minim) or (maxim is not None and v > maxim):
        raise EroareProtocol('PARAMETRI_INVALIZI', '%s = %r in afara limitelor' % (cheie, v))
    return v


def eroare_ioctl(e, op):
    return EroareProtocol('IOCTL_ESUAT', op, {'errno': e.errno, 'text': str(e.text or '')})


# ---------------------------------------------------------------- citiri comune (cu sau fara imprumut)
def executa_citire(nucleu, fd, op, cerere, cale_lnb_sense=None):
    """Operatiile din 8.1. Intoarce dict-ul de adaugat la raspuns."""
    try:
        if op == 'FE_GET_INFO':
            return nucleu.fe_info(fd)
        if op in OP_FE_CITIRE:
            return {OP_FE_CITIRE[op]: nucleu.fe_citeste(fd, op)}
        if op == 'FE_READ_TOATE':
            rez, erori = {}, {}
            for nume, cheie in sorted(OP_FE_CITIRE.items()):
                try:
                    rez[cheie] = nucleu.fe_citeste(fd, nume)
                except dvb.EroareNucleu as e:
                    rez[cheie] = None
                    erori[nume] = e.errno
            try:
                rez['stats'] = nucleu.fe_get_property(fd, sorted(protocol.PROP_STATISTICI),
                                                      protocol.PROP_STATISTICI, protocol.PROP_BUFFER)
            except dvb.EroareNucleu as e:
                rez['stats'] = None
                erori['FE_GET_PROPERTY'] = e.errno
            rez['erori'] = erori
            return rez
        if op == 'FE_GET_PROPERTY':
            props = cerere.get('props')
            if not isinstance(props, list) or not 1 <= len(props) <= protocol.MAX_PROPRIETATI:
                raise EroareProtocol('PARAMETRI_INVALIZI', 'props: 1-16 numere')
            for c in props:
                if isinstance(c, bool) or not isinstance(c, INTREG) or c not in protocol.PROP_CITIRE:
                    raise EroareProtocol('PROPRIETATE_INTERZISA', 'cmd %r' % (c,))
            return {'props': nucleu.fe_get_property(fd, props, protocol.PROP_STATISTICI, protocol.PROP_BUFFER)}
        if op == 'LNB_SENSE':
            brut = nucleu.citeste_fisier(cale_lnb_sense) if cale_lnb_sense else None
            if brut is None:
                raise EroareProtocol('NU_SUPORTAT', 'lnb_sense lipseste')
            return {'valoare': brut.decode('ascii', 'replace').strip()}
    except dvb.EroareNucleu as e:
        raise eroare_ioctl(e, op)
    raise EroareProtocol('OP_NECUNOSCUTA', op)


# ---------------------------------------------------------------- coada cu margine
class CoadaDate(object):
    """Doua cozi (TS si sectiuni), fiecare cu marginea ei in octeti. Cand se umple, se arunca cadrele cele mai
    vechi, intregi. Cadrele ies in ordinea intrarii."""

    def __init__(self, max_ts=protocol.COADA_TS_OCTETI, max_sectiuni=protocol.COADA_SECTIUNI_OCTETI):
        self._c = threading.Condition(threading.Lock())
        self._cozi = {'ts': collections.deque(), 'sectiuni': collections.deque()}
        self._octeti = {'ts': 0, 'sectiuni': 0}
        self._maxim = {'ts': max_ts, 'sectiuni': max_sectiuni}
        self._nr = 0
        self.inchisa = False
        self.aruncat_ts_octeti = 0
        self.aruncat_ts_cadre = 0
        self.aruncat_sectiuni = 0

    def pune(self, fel, tip, canal, sarcina):
        with self._c:
            if self.inchisa:
                return
            q = self._cozi[fel]
            marime = len(sarcina)
            while q and self._octeti[fel] + marime > self._maxim[fel]:
                _nr, _t, _c, vechi = q.popleft()
                self._octeti[fel] -= len(vechi)
                if fel == 'ts':
                    self.aruncat_ts_octeti += len(vechi)
                    self.aruncat_ts_cadre += 1
                else:
                    self.aruncat_sectiuni += 1
            self._nr += 1
            q.append((self._nr, tip, canal, sarcina))
            self._octeti[fel] += marime
            self._c.notify()

    def ia(self, timeout):
        """(tip, canal, sarcina) sau None dupa timeout sau la inchidere."""
        sfarsit = monoton() + timeout
        with self._c:
            while True:
                if self.inchisa:
                    return None
                ts, sc = self._cozi['ts'], self._cozi['sectiuni']
                if ts or sc:
                    fel = 'ts' if (ts and (not sc or ts[0][0] < sc[0][0])) else 'sectiuni'
                    _nr, tip, canal, sarcina = self._cozi[fel].popleft()
                    self._octeti[fel] -= len(sarcina)
                    return tip, canal, sarcina
                ramas = sfarsit - monoton()
                if ramas <= 0:
                    return None
                self._c.wait(ramas)

    def inchide(self):
        with self._c:
            self.inchisa = True
            self._c.notify_all()

    def octeti(self):
        with self._c:
            return self._octeti['ts'] + self._octeti['sectiuni']


# ---------------------------------------------------------------- conexiunea de date
class ConexiuneDate(object):
    def __init__(self, sock, tuner, termen_trimitere=protocol.DATE_FARA_CITIRE_S):
        self.sock = sock
        self.tuner = tuner
        self.leg = protocol.Legatura('receptor', date=True)
        self.coada = CoadaDate()
        self.inchisa = False
        self._zavor = threading.Lock()
        self.termen = termen_trimitere
        try:
            sock.settimeout(termen_trimitere)
        except Exception:
            pass
        self.fir = threading.Thread(target=self._trimite, name='hdstr-date-%d' % tuner.slot)
        self.fir.daemon = True

    def porneste(self):
        self.fir.start()

    def trimite_direct(self, tip, obiect):
        self.sock.sendall(self.leg.codeaza_json(tip, obiect))

    def _trimite(self):
        ultima = monoton()
        try:
            while not self.inchisa:
                el = self.coada.ia(0.5)
                if el is None:
                    if self.inchisa:
                        break
                    if monoton() - ultima >= protocol.VIATA_DATE_S:
                        self.sock.sendall(self.leg.codeaza_json(protocol.VIATA, {'t': int(monoton() * 1000)}))
                        ultima = monoton()
                    continue
                tip, canal, sarcina = el
                self.sock.sendall(self.leg.codeaza(tip, sarcina, canal))
                ultima = monoton()
        except (socket.timeout, socket.error, OSError, IOError) as e:
            jurnal.noteaza(ET, 'conexiunea de date %d s-a inchis: %s' % (self.tuner.slot, e))
        except Exception:
            jurnal.eroare(ET, 'firul de trimitere')
        self.inchide()

    def inchide(self):
        with self._zavor:
            if self.inchisa:
                return
            self.inchisa = True
        self.coada.inchide()
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass
        self.tuner.conexiune_date_inchisa(self)


# ---------------------------------------------------------------- firul de date
class FirDate(object):
    """Filtrele demux ale unui tuner. Toate fd-urile demux se deschid si se inchid doar aici."""

    def __init__(self, tuner):
        self.t = tuner
        self.n = tuner.nucleu
        self.comenzi = _queue.Queue()
        self.sectiuni = {}                # pid -> [fd, rest bytearray, numarul demuxului]
        self.ts_cerute = []               # PID-urile cerute in TS, in ordine
        self.ts_active = set()
        self.ts_fd = None                 # tsdemux_tap: un fd pentru toate PID-urile
        self.tap_fds = {}                 # ts_tap_dvr: pid -> fd
        self.dvr_fd = None
        self.ts_rest = bytearray()
        self.cale_ts = 'neprobata'
        self.sectiuni_cerute = []
        self._spre_pc = set()             # PID-urile de sectiuni cerute de PC (PAT-ul intern nu pleaca spre PC)
        # calea 'streamserver' (portul 8001, flux8001.py): canalul brut e lasat enigma2-ului cat curge.
        # Plugin 0.1.2: o sesiune lunga pe imprumut; PID-urile PC-ului schimba doar filtrul (flux_ts).
        # Plugin 0.1.3: sesiunea duce doar fluxurile elementare; sectiunile raman pe demux (demux_sect).
        self.mod_flux = False
        self.flux = None                  # flux8001.ClientFlux
        self.flux_set = ()                # PID-urile puse in serviciul temporar (setul sesiunii)
        self.flux_param = None            # transponderul sesiunii (flux8001.parametri)
        self.flux_ts = set()
        self.flux_pat = flux8001.SectiuniDinTS()   # PAT-ul din TS-ul 8001, pentru verificarea demuxului
        self.pat_ts = None                # (cheie, moment) ultimul PAT din 8001
        self.pat_demux = None             # (cheie, moment) ultimul PAT din demuxul sectiunilor
        self.demux_sect = None            # demuxul sectiunilor gasit prin cautare (None = al imprumutului)
        self.demux_verificat = False
        self.demux_bun_la = 0.0
        self.flux_pornit_la = 0.0
        self.cautare = None               # {'fds': {demux: [fd, rest]}, 'pana': moment}
        self.cautare_la = -1e9
        self.flux_intrare = None          # intrarea din lamedb
        self.flux_eroare = None
        self.flux_asteapta = False        # PC-ul vrea TS; sesiunea o deschide bucla cand poarta da voie
        self.flux_asteapta_de_la = 0.0
        self.harta = flux8001.HartaTransponder()
        self.harta_versiune = -1
        self.sesiuni = 0                  # sesiuni 8001 deschise in acest imprumut
        self._lipsa_verificat = 0.0
        self.oprit = False
        self.octeti_ts = 0
        self.nr_sectiuni = 0
        self.depasiri = 0
        self._ultima_stare = None
        self._stare_la = 0.0
        self.fir = threading.Thread(target=self._bucla, name='hdstr-demux-%d' % tuner.slot)
        self.fir.daemon = True

    # -- cai
    def cale_demux(self):
        return '/dev/dvb/adapter%d/demux%d' % (self.t.adaptor, self.t.demux)

    def demux_sectiuni(self):
        """Demuxul pe care stau filtrele de sectiuni: al imprumutului, sau cel gasit cat curge 8001."""
        return self.demux_sect if self.demux_sect is not None else self.t.demux

    def cale_dvr(self):
        return '/dev/dvb/adapter%d/dvr%d' % (self.t.adaptor, self.t.demux)

    # -- comenzi din alte fire
    def cere(self, fel, *argumente, **k):
        """Trimite o comanda firului si asteapta rezultatul (cel mult `termen` secunde)."""
        termen = k.get('termen', 10.0)
        if self.oprit or not self.fir.is_alive():
            raise EroareProtocol('TUNER_PIERDUT', 'demuxul e oprit')
        ev = threading.Event()
        cutie = {}
        self.comenzi.put((fel, argumente, ev, cutie))
        if not ev.wait(termen):
            raise EroareProtocol('TIMP_DEPASIT', 'demuxul nu a raspuns')
        if 'eroare' in cutie:
            raise cutie['eroare']
        return cutie.get('rez')

    def porneste(self):
        self.fir.start()

    def opreste(self, asteapta=True):
        self.oprit = True
        self.comenzi.put(('opreste', (), threading.Event(), {}))
        if asteapta and threading.current_thread() is not self.fir and self.fir.is_alive():
            self.fir.join(5.0)

    # -- bucla
    def _bucla(self):
        try:
            while not self.oprit:
                self._comenzi()
                if self.oprit:
                    break
                if self.cale_ts == 'asteapta_semnal' and self.ts_cerute and self.t.are_lock():
                    self._alege_cale()
                    self._piduri(self.ts_cerute, self.sectiuni_cerute)
                if self.mod_flux:
                    self._pas_flux()
                else:
                    fds = self._fds()
                    gata = self.n.asteapta(fds, 0.1)
                    for fd in gata:
                        self._citeste(fd)
                    if self.flux_asteapta and not self.oprit:
                        self._incearca_pornirea()
                self._trimite_stare()
                self.t.urmarire_pas()
        except Exception:
            jurnal.eroare(ET, 'firul de date %d' % self.t.slot)
        self.oprit = True
        try:
            self._inchide_tot()
        except Exception:
            jurnal.eroare(ET, 'inchiderea demuxului %d' % self.t.slot)
        while True:
            try:
                _fel, _a, ev, cutie = self.comenzi.get_nowait()
            except _queue.Empty:
                break
            cutie['eroare'] = EroareProtocol('TUNER_PIERDUT', 'demuxul s-a oprit')
            ev.set()

    def _comenzi(self):
        while True:
            try:
                fel, argumente, ev, cutie = self.comenzi.get_nowait()
            except _queue.Empty:
                return
            try:
                if fel == 'piduri':
                    cutie['rez'] = self._piduri(*argumente)
                elif fel == 'proba':
                    cutie['rez'] = self._proba_directa(*argumente)
                elif fel == 'iesi':
                    cutie['rez'] = self._cmd_iesi(*argumente)
                elif fel == 'opreste':
                    self.oprit = True
            except EroareProtocol as e:
                cutie['eroare'] = e
            except Exception as e:
                jurnal.eroare(ET, 'comanda demux %s' % fel)
                cutie['eroare'] = EroareProtocol('DEMUX_EROARE', str(e))
            ev.set()

    def _fds(self):
        fds = [v[0] for v in self.sectiuni.values()]
        if self.ts_fd is not None:
            fds.append(self.ts_fd)
        if self.dvr_fd is not None:
            fds.append(self.dvr_fd)
        return fds

    # -- setul de PID-uri (10.2)
    def _piduri(self, ts, sectiuni):
        cerute = _unice(ts)
        dorite = _unice(sectiuni)
        self.sectiuni_cerute = list(dorite)
        self._spre_pc = set(dorite)
        if cerute and self.cale_ts in ('neprobata', 'asteapta_semnal') and not self.t.cale_prin_ci():
            if self.t.hisilicon() and self.t.adresa_8001():
                # masurat pe HiSilicon: demuxul nu da TS altui cititor; nu mai pierdem 4 s cu probele
                self._alege('streamserver')
            elif self.t.are_lock():
                self._alege_cale()
            else:
                self.cale_ts = 'asteapta_semnal'
        if self.cale_ts == 'streamserver' and (cerute or self.mod_flux or self.flux_asteapta):
            return self._piduri_flux(cerute, dorite)
        return self._piduri_demux(cerute, dorite)

    def _piduri_demux(self, cerute, dorite):
        respinse = []
        # sectiuni (cat curge 8001 ramane si PAT-ul intern, pentru verificarea demuxului)
        pastrate = set(dorite) | (set([0]) if self.mod_flux else set())
        for pid in list(self.sectiuni):
            if pid not in pastrate:
                self._inchide_sectiune(pid)
        for pid in dorite:
            if pid in self.sectiuni:
                continue
            if len(self.sectiuni) >= self.t.limita_sectiuni:
                respinse.append({'pid': pid, 'cod': protocol.COD['DEMUX_LIMITA'], 'eroare': 'DEMUX_LIMITA'})
                continue
            if pid == 8192:
                respinse.append({'pid': pid, 'cod': protocol.COD['NU_SUPORTAT'], 'eroare': 'NU_SUPORTAT'})
                continue
            try:
                self._deschide_sectiune(pid)
            except dvb.EroareNucleu as e:
                respinse.append({'pid': pid, 'cod': protocol.COD['DEMUX_EROARE'], 'eroare': 'DEMUX_EROARE',
                                 'errno': e.errno})
        # TS
        if len(cerute) > self.t.limita_ts:
            for pid in cerute[self.t.limita_ts:]:
                respinse.append({'pid': pid, 'cod': protocol.COD['DEMUX_LIMITA'], 'eroare': 'DEMUX_LIMITA'})
            cerute = cerute[:self.t.limita_ts]
        self.ts_cerute = cerute
        if not cerute:
            self._inchide_ts()
            if self.cale_ts in ('asteapta_semnal',):
                self.cale_ts = 'neprobata'
        else:
            if self.t.cale_prin_ci():
                self._inchide_ts()
                for pid in cerute:
                    respinse.append({'pid': pid, 'cod': protocol.COD['CALE_PRIN_CI'], 'eroare': 'CALE_PRIN_CI'})
                self.ts_cerute = []
            else:
                if self.cale_ts in ('nimic', 'streamserver'):
                    for pid in cerute:
                        respinse.append({'pid': pid, 'cod': protocol.COD['CALE_TS_INDISPONIBILA'],
                                         'eroare': 'CALE_TS_INDISPONIBILA'})
                elif self.cale_ts in ('tsdemux_tap', 'ts_tap_dvr'):
                    respinse.extend(self._aplica_ts())
        respinse_pid = set(r['pid'] for r in respinse)
        return {'ts': [p for p in self.ts_cerute if p not in respinse_pid],
                'sectiuni': [p for p in dorite if p in self.sectiuni],
                'respinse': respinse, 'cale_ts': self.cale_ts}

    def _deschide_sectiune(self, pid):
        demux = self.demux_sectiuni()
        fd = self.n.deschide('/dev/dvb/adapter%d/demux%d' % (self.t.adaptor, demux))
        try:
            self.n.dmx_buffer(fd, protocol.BUFFER_DEMUX_SECTIUNI)
            self.n.dmx_sectiuni(fd, pid)
        except dvb.EroareNucleu:
            self.n.inchide(fd)
            raise
        self.sectiuni[pid] = [fd, bytearray(), demux]

    def _inchide_sectiune(self, pid):
        fd = self.sectiuni.pop(pid)[0]
        try:
            self.n.dmx_stop(fd)
        except dvb.EroareNucleu:
            pass
        self.n.inchide(fd)

    def _muta_sectiuni(self):
        """Filtrele deschise pe alt demux decat demux_sectiuni() se redeschid pe el (acelasi PID, aceeasi cerere)."""
        tinta = self.demux_sectiuni()
        for pid in sorted(p for p, el in self.sectiuni.items() if el[2] != tinta):
            self._inchide_sectiune(pid)
            try:
                self._deschide_sectiune(pid)
            except dvb.EroareNucleu as e:
                jurnal.noteaza(ET, 'tuner %d: sectiunile PID %d nu se redeschid pe demux %d: errno %s'
                               % (self.t.slot, pid, tinta, e.errno))

    def _asigura_pat_intern(self):
        if 0 not in self.sectiuni and len(self.sectiuni) < self.t.limita_sectiuni:
            try:
                self._deschide_sectiune(0)
            except dvb.EroareNucleu as e:
                jurnal.noteaza(ET, 'tuner %d: PAT-ul de verificare nu se deschide: errno %s' % (self.t.slot, e.errno))

    # -- TS (10.4)
    def _deschide_tsdemux(self, pid):
        fd = self.n.deschide(self.cale_demux())
        try:
            self.n.dmx_buffer(fd, protocol.BUFFER_DEMUX_TS)
            self.n.dmx_pes(fd, pid, dvb.DMX_OUT_TSDEMUX_TAP)
            self.n.dmx_start(fd)
        except dvb.EroareNucleu:
            self.n.inchide(fd)
            raise
        return fd

    def _deschide_tap(self, pid):
        fd = self.n.deschide(self.cale_demux())
        try:
            self.n.dmx_buffer(fd, protocol.BUFFER_DEMUX_TS)
            self.n.dmx_pes(fd, pid, dvb.DMX_OUT_TS_TAP)
            self.n.dmx_start(fd)
        except dvb.EroareNucleu:
            self.n.inchide(fd)
            raise
        return fd

    def _proba_cale(self, cale, pid, secunde):
        rez = {'cale': cale, 'octeti': 0, 'pachete_bune': 0, 'errno': None}
        fds = []
        try:
            if cale == 'tsdemux_tap':
                fd = self._deschide_tsdemux(pid)
                fds.append(fd)
                citit = fd
            else:
                fds.append(self._deschide_tap(pid))
                citit = self.n.deschide(self.cale_dvr())
                fds.append(citit)
            date = bytearray()
            sfarsit = monoton() + secunde
            while monoton() < sfarsit and len(date) < 188 * 64:
                if self.n.asteapta([citit], 0.1):
                    try:
                        bucata = self.n.citeste(citit, 188 * 64)
                    except dvb.EroareNucleu as e:
                        if e.errno == errno.EOVERFLOW:
                            continue
                        raise
                    if bucata:
                        date.extend(bucata)
            rez['octeti'] = len(date)
            rez['pachete_bune'] = pachete_bune(date, pid)
        except dvb.EroareNucleu as e:
            rez['errno'] = e.errno
        finally:
            for fd in fds:
                try:
                    self.n.dmx_stop(fd)
                except dvb.EroareNucleu:
                    pass
                self.n.inchide(fd)
        return rez

    def _alege_cale(self):
        """Proba cailor directe din demux; daca niciuna nu da TS, portul 8001 (daca enigma2 il are)."""
        self._inchide_ts()
        alese = None
        for cale in ('tsdemux_tap', 'ts_tap_dvr'):
            rez = self._proba_cale(cale, 0, PROBA_CALE_S)
            jurnal.noteaza(ET, 'tuner %d proba %s: %d octeti, %d pachete bune, errno %s'
                           % (self.t.slot, cale, rez['octeti'], rez['pachete_bune'], rez['errno']))
            if rez['pachete_bune'] >= PACHETE_BUNE_MINIM:
                alese = cale
                break
        if alese is None and self.t.adresa_8001():
            alese = 'streamserver'
        self._alege(alese or 'nimic')

    def _alege(self, cale):
        self.cale_ts = cale
        anunt = {'anunt': 'DATE_CALE', 'tuner': self.t.slot, 'cale_ts': cale}
        if cale == 'streamserver':
            anunt['limite'] = {'piduri': flux8001.MAX_PIDURI, 'gratuite': sorted(flux8001.PIDURI_GRATUITE)}
        jurnal.noteaza(ET, 'tuner %d: calea TS %s' % (self.t.slot, cale))
        self.t.anunta(anunt)

    # -- calea 'streamserver' (portul 8001). Plugin 0.1.2: o sesiune lunga pe imprumut (scurgerea de pe HiSilicon)
    def _piduri_flux(self, cerute, dorite):
        """Setul de PID-uri al PC-ului cand calea e 'streamserver'. Nu atinge sesiunea 8001, schimba doar filtrul TS.
        Sectiunile merg mereu din demux (10.3), si cat curge 8001 (plugin 0.1.3); sesiunea o deschide bucla cand
        poarta da voie."""
        respinse = []
        ts = []
        for pid in cerute:
            if pid == 8192:
                respinse.append({'pid': pid, 'cod': protocol.COD['NU_SUPORTAT'], 'eroare': 'NU_SUPORTAT'})
            else:
                ts.append(pid)
        sect = []
        for pid in dorite:
            if pid == 8192:
                respinse.append({'pid': pid, 'cod': protocol.COD['NU_SUPORTAT'], 'eroare': 'NU_SUPORTAT'})
            else:
                sect.append(pid)
        self._verifica_harta()
        r = self._piduri_demux([], sect)
        self._seteaza_filtru(ts)
        if self.mod_flux:
            rez = {'ts': ts, 'sectiuni': r['sectiuni'], 'respinse': respinse + r['respinse'], 'cale_ts': self.cale_ts}
            lipsa = self._lipsa()
            if lipsa:
                rez['neacoperite'] = lipsa
            return rez
        rez = {'ts': ts, 'sectiuni': r['sectiuni'], 'respinse': respinse + r['respinse'], 'cale_ts': self.cale_ts}
        if not ts_utile(ts):
            self.flux_asteapta = False
            return rez
        motiv, eroare, detalii = None, 'CALE_TS_INDISPONIBILA', {}
        try:
            flux8001.parametri(self.t.acord_copie())
        except flux8001.Refuz as e:
            motiv = str(e)
        if motiv is None and self.t.poarta_renuntat():
            motiv = 'renuntat_pana_la_alt_acord'
        if motiv is None:
            contor = self.t.contor()
            if contor is not None and not contor.poate_deschide():
                stare = contor.stare()
                motiv, eroare = 'repornire_necesara', 'REPORNIRE_NECESARA'
                detalii = {'sesiuni': stare['sesiuni'], 'refuz': stare['refuz'], 'mesaj': stare['mesaj']}
                self.t.anunta_sesiuni(stare)
        if motiv is not None:
            self.flux_asteapta = False
            self._seteaza_filtru([])
            d = dict(detalii, motiv=motiv)
            rez['ts'] = []
            rez['respinse'] = ([{'pid': p, 'cod': protocol.COD[eroare], 'eroare': eroare, 'detalii': d} for p in ts]
                               + rez['respinse'])
            return rez
        if not self.flux_asteapta:
            self.flux_asteapta = True
            self.flux_asteapta_de_la = monoton()
        return rez

    def _seteaza_filtru(self, ts):
        self.ts_cerute = list(ts)
        self.flux_ts = set(ts)

    def _lipsa(self):
        """PID-urile TS cerute acum de PC care nu sunt in sesiunea care curge (sectiunile nu conteaza: demux)."""
        if not self.flux_set:
            return []
        in_sesiune = set(self.flux_set)
        return sorted(p for p in set(ts_utile(self.ts_cerute)) if p not in in_sesiune)

    def _verifica_harta(self):
        v = self.t.acord_versiune
        if v != self.harta_versiune:
            self.harta_versiune = v
            self.harta = flux8001.HartaTransponder()

    def _harta_sectiune(self, pid, sectiune):
        self._verifica_harta()
        self.harta.sectiune(pid, sectiune)

    def _incearca_pornirea(self):
        """Bucla, cat nu curge si PC-ul vrea TS: deschide sesiunea cand poarta da voie."""
        if not ts_utile(self.ts_cerute):
            self.flux_asteapta = False
            return
        acum = monoton()
        self._verifica_harta()
        ok, motiv = self.t.poarta_poate(acum)
        if not ok:
            if motiv == 'renuntat_pana_la_alt_acord':
                self.flux_asteapta = False
            return
        if not self.harta.servicii_cu(set(self.ts_cerute)) and acum - self.flux_asteapta_de_la < HARTA_MAX_S:
            return                       # PMT-ul serviciului vine prin sectiuni: setul sa aiba serviciul intreg
        try:
            param = flux8001.parametri(self.t.acord_copie())
        except flux8001.Refuz as r:
            self.flux_asteapta = False
            self.t.anunta({'anunt': 'DATE_FLUX', 'tuner': self.t.slot, 'curge': False, 'motiv': str(r)})
            return
        self._deschide_sesiune(param)

    def _deschide_sesiune(self, param):
        """Scrie serviciul (doar daca s-a schimbat), lasa canalul brut, trimite O cerere 8001 si asteapta primii
        octeti. Orice cerere trimisa se numara in contorul receptorului. -> True daca fluxul curge."""
        contor = self.t.contor()
        if contor is not None and not contor.poate_deschide():
            self._refuz_repornire(contor.stare())
            return False
        self._verifica_harta()
        piduri = flux8001.alege_piduri(self.ts_cerute, self.harta)
        vechi = self.flux_intrare
        try:
            x = flux8001.intrare(self.t.slot, param, piduri, vechi.get('serie', 0) if vechi else 0)
            if vechi is None or vechi['fe'] != x['fe'] or vechi['piduri'] != x['piduri']:
                # alt set de PID-uri sau alt transponder: serviciu cu SID nou (enigma2 nu inlocuieste cache-ul unui serviciu existent)
                x = flux8001.intrare(self.t.slot, param, piduri, flux8001.serie_noua())
        except ValueError as e:
            return self._esec_pornire('setul de PID-uri: %s' % e)
        if self.flux is not None:
            self._inchide_flux()
            time.sleep(PAUZA_DUPA_INCHIDERE_S)
        if vechi is None or vechi['fe'] != x['fe'] or vechi['piduri'] != x['piduri']:
            cai = self.t.cai_lamedb()
            rez = flux8001.actualizeaza([x], [vechi['sid']] if vechi is not None else [], cai[0], cai[1])
            if rez['eroare']:
                return self._esec_pornire('lamedb: %s' % rez['eroare'])
            self.flux_intrare = x
            if rez['schimbat']:
                try:
                    self.t.reincarca_servicii(True)
                except Exception as e:
                    return self._esec_pornire('reincarcarea listei: %s' % e)
        if not self.mod_flux:
            # sectiunile raman pe demux (plugin 0.1.3); doar robinetele TS directe se inchid
            self._inchide_ts()
            self.t.lasa_canalul()
            self.mod_flux = True
            self.demux_verificat = False
            self._asigura_pat_intern()
        self.t.poarta_deschis(monoton())
        self.ts_rest = bytearray()
        self.flux_pat = flux8001.SectiuniDinTS()
        self.pat_ts = None
        self.flux_pornit_la = monoton()
        try:
            c = flux8001.ClientFlux(self.t.adresa_8001(), x['ref'])
        except flux8001.EroareFlux as e:
            return self._esec_pornire(str(e))
        self.sesiuni += 1
        stare = contor.numara() if contor is not None else None
        jurnal.noteaza(ET, 'tuner %d: sesiunea 8001 nr. %d a imprumutului (%s de la pornirea receptorului), %s, '
                           '%d PID-uri: %s' % (self.t.slot, self.sesiuni, stare['sesiuni'] if stare else '?', x['ref'],
                                               len(x['piduri']), ','.join('%d' % p for p in x['piduri'])))
        if stare is not None and stare['nivel'] != 'bine':
            self.t.anunta_sesiuni(stare)
        motiv = 'enigma2 nu a dat date'
        sfarsit = monoton() + FLUX_PORNIRE_S
        try:
            while monoton() < sfarsit and not self.oprit:
                self._citeste_sectiuni(0.0)
                d = c.citeste(0.1)
                if d:
                    self.flux = c
                    self.flux_set = tuple(x['piduri'])
                    self.flux_param = param
                    self.flux_asteapta = False
                    self.flux_eroare = None
                    self.ts_rest.extend(d)
                    self.t.poarta_reusit()
                    anunt = {'anunt': 'DATE_FLUX', 'tuner': self.t.slot, 'curge': True, 'piduri': list(x['piduri']),
                             'sesiuni_imprumut': self.sesiuni}
                    if stare is not None:
                        anunt['sesiuni_8001'] = stare['sesiuni']
                        anunt['contor_8001'] = stare
                    self.t.anunta(anunt)
                    return True
        except flux8001.EroareFlux as e:
            motiv = str(e)
        c.inchide()
        return self._esec_pornire(motiv)

    def _esec_pornire(self, motiv):
        """Sesiunea n-a pornit: poarta programeaza reincercarea (sau renunta), canalul brut vine inapoi."""
        self._inchide_flux()
        self.t.poarta_esec(monoton())
        renuntat = self.t.poarta_renuntat()
        jurnal.noteaza(ET, 'tuner %d: portul 8001 nu da TS: %s%s'
                       % (self.t.slot, motiv, ' (renunt pana la alt acord)' if renuntat else ''))
        self.flux_eroare = motiv
        self.t.anunta({'anunt': 'DATE_FLUX', 'tuner': self.t.slot, 'curge': False, 'motiv': motiv,
                       'renuntat': renuntat})
        self.flux_asteapta = bool(self.ts_cerute) and not renuntat
        if self.mod_flux:
            self._iesi_din_flux('esec')
        return False

    def _refuz_repornire(self, stare):
        jurnal.noteaza(ET, 'tuner %d: sesiune 8001 refuzata: %d sesiuni de la pornirea receptorului, trebuie repornit '
                           'complet' % (self.t.slot, stare['sesiuni']))
        self.t.anunta_sesiuni(stare)
        self.t.anunta({'anunt': 'DATE_FLUX', 'tuner': self.t.slot, 'curge': False, 'motiv': 'repornire_necesara',
                       'cod': protocol.COD['REPORNIRE_NECESARA'], 'eroare': 'REPORNIRE_NECESARA'})
        self.flux_asteapta = False
        self._inchide_flux()
        if self.mod_flux:
            self._iesi_din_flux('repornire_necesara')

    def _inchide_flux(self):
        if self.flux is not None:
            self.flux.inchide()
            self.flux = None

    def _curata_lamedb(self, asteapta=False):
        x, self.flux_intrare = self.flux_intrare, None
        if x is None:
            return
        cai = self.t.cai_lamedb()
        rez = flux8001.actualizeaza([], [x['sid']], cai[0], cai[1])
        if rez['schimbat']:
            try:
                self.t.reincarca_servicii(asteapta)
            except Exception:
                jurnal.eroare(ET, 'reincarcarea listei dupa curatenie')

    def _iesi_din_flux(self, motiv):
        """Opreste 8001 si ia inapoi canalul brut. Cererile PC-ului raman (sectiunile au stat pe demux tot timpul; daca
        demuxul imprumutului e acum altul, filtrele se muta). Serviciul din lamedb ramane pana la eliberare, ca o
        sesiune noua pe acelasi set sa nu-l rescrie. -> False daca tunerul nu vine inapoi."""
        self._inchide_flux()
        self.flux_set = ()
        self.flux_param = None
        self.ts_rest = bytearray()
        self.pat_ts = None
        if not self.mod_flux:
            return True
        jurnal.noteaza(ET, 'tuner %d: iese din 8001 (%s)' % (self.t.slot, motiv))
        if not self.t.ia_canalul(CANAL_REDOBANDIT_S):
            return False
        self.mod_flux = False
        self._opreste_cautarea()
        self.demux_sect = None
        self.pat_demux = None
        ts = list(self.ts_cerute)
        try:
            self._muta_sectiuni()
            self._piduri_demux([], [p for p in self.sectiuni_cerute if p != 8192])
        except Exception:
            jurnal.eroare(ET, 'sectiunile pe demux dupa 8001')
        self.ts_cerute = ts
        return True

    def _cmd_iesi(self, motiv):
        """Din firul de operatii: frontend-ul trebuie scris (acord pe alt transponder, DiSEqC)."""
        if self.mod_flux and not self._iesi_din_flux(motiv):
            raise EroareProtocol('TUNER_PIERDUT', 'enigma2 nu a dat tunerul inapoi')
        if self.ts_cerute and self.cale_ts == 'streamserver':
            self.flux_asteapta = True
            self.flux_asteapta_de_la = monoton()
        return {}

    def _pas_flux(self):
        acum = monoton()
        self._citeste_sectiuni(0.0)
        self._pas_cautare(acum)
        if self.flux is None:
            if not ts_utile(self.ts_cerute):
                # nu curge nimic si PC-ul nu mai vrea TS: canalul brut inapoi, sectiunile pe demuxul imprumutului
                if not self._iesi_din_flux('fara_ts'):
                    time.sleep(1.0)
                return
            ok, motiv = self.t.poarta_poate(acum)
            if ok:
                try:
                    param = self.flux_param or flux8001.parametri(self.t.acord_copie())
                except flux8001.Refuz as r:
                    self._esec_pornire(str(r))
                    return
                self._deschide_sesiune(param)
            elif motiv == 'renuntat_pana_la_alt_acord':
                if not self._iesi_din_flux('renuntat'):
                    time.sleep(1.0)
            else:
                self._citeste_sectiuni(0.1)
            return
        try:
            d = self.flux.citeste(0.02 if (self.sectiuni or self.cautare) else 0.1)
        except flux8001.EroareFlux as e:
            jurnal.noteaza(ET, 'tuner %d: fluxul 8001 s-a oprit: %s' % (self.t.slot, e))
            self._inchide_flux()
            self.t.poarta_esec(acum)
            self.flux_eroare = str(e)
            self.t.anunta({'anunt': 'DATE_FLUX', 'tuner': self.t.slot, 'curge': False, 'motiv': str(e),
                           'renuntat': self.t.poarta_renuntat()})
            return
        if d:
            self.ts_rest.extend(d)
            for bucata in taie_ts(self.ts_rest, protocol.PACHETE_PE_CADRU_TS):
                self._bucata_flux(bucata)
        if acum - self._lipsa_verificat >= VERIFICARE_LIPSA_S:
            self._lipsa_verificat = acum
            lipsa = self._lipsa()
            if self.t.poarta_lipsesc(lipsa, acum):
                jurnal.noteaza(ET, 'tuner %d: PC-ul decodeaza alt serviciu, PID-uri TS in afara sesiunii (%s): '
                                   'sesiune noua' % (self.t.slot, ','.join('%d' % p for p in lipsa)))
                self._deschide_sesiune(self.flux_param)
            elif self.flux is not None:
                self._verifica_demux(acum)

    # -- sectiunile cat curge 8001 (plugin 0.1.3): pe demux, verificate cu PAT-ul din 8001
    def _citeste_sectiuni(self, timeout):
        fds = [el[0] for el in self.sectiuni.values()]
        if not fds:
            if timeout:
                time.sleep(timeout)
            return
        for fd in self.n.asteapta(fds, timeout):
            self._citeste(fd)

    def _verifica_demux(self, acum):
        if self.cautare is not None or self.pat_ts is None or acum - self.pat_ts[1] > PAT_PROASPAT_S:
            return
        if self.pat_demux is not None and acum - self.pat_demux[1] <= PAT_PROASPAT_S \
                and self.pat_demux[0] == self.pat_ts[0]:
            if not self.demux_verificat:
                self.demux_verificat = True
                jurnal.noteaza(ET, 'tuner %d: demuxul %d da acelasi PAT ca fluxul 8001: sectiunile vin de acolo'
                               % (self.t.slot, self.demux_sectiuni()))
            self.demux_bun_la = acum
            return
        if acum - max(self.demux_bun_la, self.flux_pornit_la) < DEMUX_VERIFICARE_S:
            return
        if acum - self.cautare_la < CAUTARE_DEMUX_PAUZA_S:
            return
        self._porneste_cautarea(acum)

    def _porneste_cautarea(self, acum):
        """Filtre PID 0 (doar citire) pe celelalte demuxuri; nu opreste citirea fluxului."""
        self.cautare_la = acum
        self.demux_verificat = False
        tinta = self.demux_sectiuni()
        fds = {}
        for d in range(MAX_DEMUX):
            cale = '/dev/dvb/adapter%d/demux%d' % (self.t.adaptor, d)
            if d == tinta or not self.n.exista(cale):
                continue
            fd = None
            try:
                fd = self.n.deschide(cale)
                self.n.dmx_buffer(fd, protocol.BUFFER_DEMUX_SECTIUNI)
                self.n.dmx_sectiuni(fd, 0)
                fds[d] = [fd, bytearray()]
            except dvb.EroareNucleu:
                if fd is not None:
                    self.n.inchide(fd)
        jurnal.noteaza(ET, 'tuner %d: PAT-ul din demuxul %d nu e cel din fluxul 8001; caut pe demuxurile %s'
                       % (self.t.slot, tinta, sorted(fds) or 'niciunul'))
        if fds:
            self.cautare = {'fds': fds, 'pana': acum + CAUTARE_DEMUX_S}

    def _pas_cautare(self, acum):
        if self.cautare is None:
            return
        fds = self.cautare['fds']
        gata = self.n.asteapta([el[0] for el in fds.values()], 0.0)
        gasit = None
        for d in sorted(fds):
            el = fds[d]
            if el[0] not in gata:
                continue
            try:
                bucata = self.n.citeste(el[0], CITIRE_SECTIUNE)
            except dvb.EroareNucleu:
                continue
            if not bucata:
                continue
            el[1].extend(bucata)
            for s in taie_sectiuni(el[1]):
                cheie = cheie_pat(s)
                if gasit is None and cheie is not None and self.pat_ts is not None and cheie == self.pat_ts[0]:
                    gasit = d
        if gasit is not None:
            self._opreste_cautarea()
            vechi = self.demux_sectiuni()
            self.demux_sect = gasit
            self.pat_demux = None
            self.demux_bun_la = acum
            self._muta_sectiuni()
            jurnal.noteaza(ET, 'tuner %d: sectiunile mutate de pe demuxul %d pe %d (acolo e PAT-ul fluxului 8001)'
                           % (self.t.slot, vechi, gasit))
        elif acum >= self.cautare['pana']:
            self._opreste_cautarea()
            jurnal.noteaza(ET, 'tuner %d: niciun alt demux nu da PAT-ul fluxului 8001; raman pe demuxul %d'
                           % (self.t.slot, self.demux_sectiuni()))

    def _opreste_cautarea(self):
        c, self.cautare = self.cautare, None
        if c is None:
            return
        for el in c['fds'].values():
            try:
                self.n.dmx_stop(el[0])
            except dvb.EroareNucleu:
                pass
            self.n.inchide(el[0])

    def _bucata_flux(self, bucata):
        piduri = flux8001.piduri_din(bucata)
        if 0 in piduri:
            # doar PAT-ul (vine gratis): verificarea demuxului sectiunilor. Nicio sectiune din 8001 spre PC.
            d = bytearray(bucata)
            for i in range(0, len(d) - 187, 188):
                if d[i + 2] or d[i + 1] & 0x1F:
                    continue
                for sectiune in self.flux_pat.pachet(d[i:i + 188]):
                    cheie = cheie_pat(sectiune)
                    if cheie is not None:
                        self.pat_ts = (cheie, monoton())
                        self._harta_sectiune(0, sectiune)
        if piduri.isdisjoint(self.flux_ts):
            return
        if not piduri <= self.flux_ts:
            bucata = flux8001.pastreaza(bucata, self.flux_ts)
        self.octeti_ts += len(bucata)
        self.t.date(protocol.TS, 'ts', bucata)

    def _proba_directa(self, pid, secunde):
        if self.mod_flux:
            raise EroareProtocol('CALE_8001_ACTIVA', 'demuxul e al enigma2 cat curge portul 8001')
        cai = [self._proba_cale(c, pid, secunde) for c in ('tsdemux_tap', 'ts_tap_dvr')]
        aleasa = None
        for c in cai:
            if c['pachete_bune'] >= PACHETE_BUNE_MINIM:
                aleasa = c['cale']
                break
        if self.ts_cerute and self.cale_ts in ('tsdemux_tap', 'ts_tap_dvr'):
            self._inchide_ts()
            self._aplica_ts()
        return {'cai': cai, 'aleasa': aleasa}

    def _aplica_ts(self):
        """Pune pe demux exact PID-urile din ts_cerute, pe calea aleasa. Intoarce respinsele."""
        respinse = []
        dorite = list(self.ts_cerute)
        if self.cale_ts == 'tsdemux_tap':
            for pid in list(self.ts_active):
                if pid not in dorite and self.ts_fd is not None:
                    try:
                        self.n.dmx_scoate_pid(self.ts_fd, pid)
                    except dvb.EroareNucleu:
                        pass
                    self.ts_active.discard(pid)
            if not dorite:
                self._inchide_ts()
                return respinse
            for pid in dorite:
                if pid in self.ts_active:
                    continue
                try:
                    if self.ts_fd is None:
                        self.ts_fd = self._deschide_tsdemux(pid)
                        self.ts_rest = bytearray()
                    else:
                        self.n.dmx_adauga_pid(self.ts_fd, pid)
                    self.ts_active.add(pid)
                except dvb.EroareNucleu as e:
                    respinse.append({'pid': pid, 'cod': protocol.COD['DEMUX_EROARE'], 'eroare': 'DEMUX_EROARE',
                                     'errno': e.errno})
        elif self.cale_ts == 'ts_tap_dvr':
            for pid in list(self.tap_fds):
                if pid not in dorite:
                    fd = self.tap_fds.pop(pid)
                    try:
                        self.n.dmx_stop(fd)
                    except dvb.EroareNucleu:
                        pass
                    self.n.inchide(fd)
                    self.ts_active.discard(pid)
            for pid in dorite:
                if pid in self.tap_fds:
                    continue
                try:
                    self.tap_fds[pid] = self._deschide_tap(pid)
                    self.ts_active.add(pid)
                except dvb.EroareNucleu as e:
                    respinse.append({'pid': pid, 'cod': protocol.COD['DEMUX_EROARE'], 'eroare': 'DEMUX_EROARE',
                                     'errno': e.errno})
            if self.tap_fds and self.dvr_fd is None:
                try:
                    self.dvr_fd = self.n.deschide(self.cale_dvr())
                    self.ts_rest = bytearray()
                except dvb.EroareNucleu as e:
                    jurnal.noteaza(ET, 'dvr nu se deschide: %s' % e.errno)
            if not self.tap_fds and self.dvr_fd is not None:
                self.n.inchide(self.dvr_fd)
                self.dvr_fd = None
        return respinse

    def _inchide_ts(self):
        if self.ts_fd is not None:
            try:
                self.n.dmx_stop(self.ts_fd)
            except dvb.EroareNucleu:
                pass
            self.n.inchide(self.ts_fd)
            self.ts_fd = None
        for pid in list(self.tap_fds):
            fd = self.tap_fds.pop(pid)
            try:
                self.n.dmx_stop(fd)
            except dvb.EroareNucleu:
                pass
            self.n.inchide(fd)
        if self.dvr_fd is not None:
            self.n.inchide(self.dvr_fd)
            self.dvr_fd = None
        self.ts_active = set()
        self.ts_rest = bytearray()

    def _inchide_tot(self):
        for pid in list(self.sectiuni):
            self._inchide_sectiune(pid)
        self._opreste_cautarea()
        self._inchide_ts()
        # la eliberare: fara canal brut inapoi; reincarcarea listei nu se asteapta (firul principal poate fi cel
        # care elibereaza si asteapta dupa noi)
        self._inchide_flux()
        self._curata_lamedb(asteapta=False)
        self.flux_asteapta = False
        self.mod_flux = False

    # -- citirea
    def _citeste(self, fd):
        if fd == self.ts_fd or fd == self.dvr_fd:
            try:
                bucata = self.n.citeste(fd, CITIRE_TS)
            except dvb.EroareNucleu as e:
                if e.errno == errno.EOVERFLOW:
                    self.depasiri += 1
                    return
                jurnal.noteaza(ET, 'citire TS: errno %s' % e.errno)
                return
            if bucata:
                self._ts(bucata)
            return
        for pid, el in list(self.sectiuni.items()):
            if el[0] != fd:
                continue
            try:
                bucata = self.n.citeste(fd, CITIRE_SECTIUNE)
            except dvb.EroareNucleu as e:
                if e.errno == errno.EOVERFLOW:
                    self.depasiri += 1
                return
            if bucata:
                el[1].extend(bucata)
                for sectiune in taie_sectiuni(el[1]):
                    if self.cale_ts == 'streamserver':
                        self._harta_sectiune(pid, sectiune)
                        if pid == 0 and self.mod_flux:
                            cheie = cheie_pat(sectiune)
                            if cheie is not None:
                                self.pat_demux = (cheie, monoton())
                    if pid in self._spre_pc:
                        self.nr_sectiuni += 1
                        self.t.date(protocol.SECTIUNE, 'sectiuni', protocol.sarcina_sectiune(pid, sectiune))
            return

    def _ts(self, bucata):
        self.ts_rest.extend(bucata)
        for pachete in taie_ts(self.ts_rest, protocol.PACHETE_PE_CADRU_TS):
            self.octeti_ts += len(pachete)
            self.t.date(protocol.TS, 'ts', pachete)

    def _trimite_stare(self):
        acum = monoton()
        if acum - self._stare_la < 1.0:
            return
        stare = self.t.stare_date(self)
        if stare != self._ultima_stare:
            self._ultima_stare = stare
            self._stare_la = acum
            self.t.date_json(protocol.DATE_STARE, stare)


def ts_utile(piduri):
    """PID-urile TS pentru care merita o sesiune 8001: fara PAT si TDT (vin gratis) si fara 0x1FFF (umplutura; enigma2
    il cere la un serviciu fara imagine si sunet, gasit la proba din emulator 15.09: ar fi deschis o sesiune degeaba)."""
    return [p for p in piduri if 0 <= p < 0x1FFF and p not in flux8001.PIDURI_GRATUITE]


def cheie_pat(sectiune):
    """Ce se compara intre doua PAT-uri: corpul primei sectiuni (TSID, versiune, programele), fara CRC.
    None daca nu e PAT sau nu e prima sectiune (PAT-urile cu mai multe sectiuni s-ar alterna altfel)."""
    d = bytearray(sectiune or b'')
    if len(d) < 12 or d[0] != 0x00 or d[6] != 0:
        return None
    lungime = 3 + (((d[1] & 0x0F) << 8) | d[2])
    if lungime > len(d) or lungime < 12:
        return None
    return bytes(d[3:lungime - 4])


def _unice(piduri):
    rez = []
    for pid in piduri:
        if pid not in rez:
            rez.append(pid)
    return rez


def pachete_bune(date, pid):
    """Cate pachete aliniate la 188 de octeti incep cu 0x47 si au PID-ul cerut."""
    d = bytearray(date)
    start = gaseste_sincron(d)
    if start < 0:
        return 0
    n = 0
    for i in range(start, len(d) - 187, 188):
        if d[i] != 0x47:
            break
        if ((d[i + 1] & 0x1F) << 8 | d[i + 2]) == pid:
            n += 1
    return n


def gaseste_sincron(d):
    for i in range(0, min(len(d), 188)):
        if d[i] == 0x47 and (i + 188 >= len(d) or d[i + 188] == 0x47):
            return i
    return -1


def taie_ts(rest, maxim_pachete):
    """Scoate din `rest` (bytearray, modificat pe loc) bucati de pachete intregi, aliniate."""
    iesire = []
    while len(rest) >= 188:
        if rest[0] != 0x47:
            i = gaseste_sincron(rest)
            if i < 0:
                del rest[:max(len(rest) - 187, 1)]
                continue
            del rest[:i]
            continue
        n = min(len(rest) // 188, maxim_pachete)
        # se opreste la primul pachet nealiniat
        for k in range(1, n):
            if rest[k * 188] != 0x47:
                n = k
                break
        iesire.append(bytes(rest[:n * 188]))
        del rest[:n * 188]
    return iesire


def taie_sectiuni(rest):
    """Sectiuni intregi din tampon (o citire poate da una sau mai multe, pe unele drivere si bucati)."""
    iesire = []
    while len(rest) >= 3:
        if rest[0] == 0xFF:
            del rest[:]
            break
        lungime = 3 + (((rest[1] & 0x0F) << 8) | rest[2])
        if len(rest) < lungime:
            break
        iesire.append(bytes(rest[:lungime]))
        del rest[:lungime]
    return iesire


# ---------------------------------------------------------------- tunerul imprumutat
class TunerImprumutat(object):
    def __init__(self, slot, lease, nucleu, proprietar, setari):
        """lease: dict de la enigma2 (adaptor, frontend, demux, maner). proprietar: conexiunea de control
        (are anunta(obiect), nume_client, ip). setari: obiect cu motor_din_retea() si fara_motor()."""
        self.slot = slot
        self.adaptor = lease.get('adaptor', 0)
        self.frontend = lease.get('frontend', slot)
        self.demux = lease.get('demux', 0)
        self.maner = lease.get('maner')
        self.nucleu = nucleu
        self.proprietar = proprietar
        self.setari = setari
        self.limita_ts = protocol.LIMITA_TS_PIDURI
        self.limita_sectiuni = protocol.LIMITA_SECTIUNI
        self.fe_fd = None
        self.fe_doar_citire = False        # cat curge 8001: frontend-ul e al enigma2, noi doar citim
        self.acord = {}                    # ultimele DTV_* puse de PC (pentru serviciul temporar 8001)
        self._zavor_acord = threading.Lock()
        # 8001 (plugin 0.1.2): regulile de timp ale sesiunilor si acordul tinut cat frontend-ul e al enigma2
        self.poarta = flux8001.Poarta8001()
        self.acord_versiune = 0            # creste cand se schimba transponderul (harta se ia de la capat)
        self._ultim_param = None
        self.acord_amanat = None           # cat curge 8001: perechile de la ultimul DTV_CLEAR, pana la DTV_TUNE
        self.sec_amanat = []               # cat curge 8001: tensiunea si tonul cerute de PC (se aplica cand frontend-ul vine inapoi)
        self.zavor_fe = threading.RLock()
        self.motor = diseqc.StareMotor()
        self.tensiune_oprita = True        # enigma2 a oprit-o la closeFrontend
        self.operatii = _queue.Queue()
        self.inchis = False
        self.motiv_inchidere = None
        self._zavor = threading.Lock()
        self.conexiune_date = None
        self._abandon = threading.Event()
        self.date_fir = FirDate(self)
        self.fir = threading.Thread(target=self._bucla, name='hdstr-op-%d' % slot)
        self.fir.daemon = True
        self._aruncat_fara_conexiune = 0
        self.la_cerere_eliberare = None
        self.urmarire_ms = 0
        self._ultim_status = None
        self._urmatoarea_stat = 0.0

    # -- pornire
    def cale_frontend(self):
        return '/dev/dvb/adapter%d/frontend%d' % (self.adaptor, self.frontend)

    def deschide_frontend(self):
        self.fe_fd = self.nucleu.deschide(self.cale_frontend(), scriere=True)

    def porneste(self):
        self.fir.start()
        self.date_fir.porneste()

    # -- calea 8001: enigma2 prin obiectul e2 al serverului
    def _e2(self):
        return getattr(self.setari, 'e2', None)

    def hisilicon(self):
        try:
            return bool(self._e2().hisilicon())
        except Exception:
            return False

    def adresa_8001(self):
        try:
            return self._e2().adresa_8001()
        except Exception:
            return None

    def cai_lamedb(self):
        return self._e2().cai_lamedb()

    def reincarca_servicii(self, asteapta=True):
        self._e2().reincarca_servicii(asteapta)

    def acord_copie(self):
        with self._zavor_acord:
            return dict(self.acord)

    # -- poarta sesiunilor 8001 (flux8001.Poarta8001), prin zavorul acordului
    def poarta_poate(self, acum):
        with self._zavor_acord:
            return self.poarta.poate_deschide(acum)

    def poarta_deschis(self, acum):
        with self._zavor_acord:
            self.poarta.deschis(acum)

    def poarta_reusit(self):
        with self._zavor_acord:
            self.poarta.reusit()

    def poarta_esec(self, acum):
        with self._zavor_acord:
            self.poarta.esec(acum)

    def poarta_renuntat(self):
        with self._zavor_acord:
            return self.poarta.renuntat

    def poarta_lipsesc(self, piduri, acum):
        with self._zavor_acord:
            return self.poarta.lipsesc(piduri, acum)

    def _acord_aplicat(self):
        """Chemat sub _zavor_acord dupa un DTV_TUNE: daca transponderul e altul, poarta si harta afla."""
        try:
            p = flux8001.parametri(self.acord)
        except flux8001.Refuz:
            p = None
        if p is None or p != self._ultim_param:
            self._ultim_param = p
            self.acord_versiune += 1
            self.poarta.acord_schimbat(monoton())

    def contor(self):
        return getattr(self.setari, 'contor8001', None)

    def anunta_sesiuni(self, stare):
        obiect = dict(stare)
        obiect.update({'anunt': 'SESIUNI_8001', 'tuner': self.slot})
        self.anunta(obiect)
        try:
            self.setari.semnaleaza_sesiuni(stare)
        except Exception:
            pass

    def lasa_canalul(self):
        """Da canalul brut inapoi enigma2-ului (ca 8001 sa poata acorda) si pastreaza frontend-ul doar pentru
        citiri. Imprumutul ramane al PC-ului."""
        with self.zavor_fe:
            if self.fe_fd is not None:
                self.nucleu.inchide(self.fe_fd)
                self.fe_fd = None
            maner, self.maner = self.maner, None
            self.fe_doar_citire = True
            self.tensiune_oprita = True
        try:
            self._e2().elibereaza_canal(maner, False)
        except Exception:
            jurnal.eroare(ET, 'lasarea canalului %d pentru 8001' % self.slot)
        try:
            fd = self.nucleu.deschide(self.cale_frontend(), scriere=False)
        except dvb.EroareNucleu:
            fd = None
        with self.zavor_fe:
            self.fe_fd = fd
        jurnal.noteaza(ET, 'tunerul %d: canalul brut lasat enigma2-ului pentru portul 8001' % self.slot)

    def ia_canalul(self, termen):
        """Ia inapoi canalul brut dupa 8001 (enigma2 il elibereaza cu o mica intarziere). -> True daca merge."""
        sfarsit = monoton() + termen
        while True:
            try:
                lease = self._e2().cere_canal(self.slot)
            except Exception as e:
                lease = {'ok': False, 'eroare': str(e)}
            if lease.get('ok') or self.inchis or monoton() >= sfarsit:
                break
            time.sleep(0.3)
        if not lease.get('ok'):
            jurnal.noteaza(ET, 'tunerul %d: canalul brut nu mai vine inapoi: %s' % (self.slot, lease.get('eroare')))
            return False
        if self.inchis:
            try:
                self._e2().elibereaza_canal(lease.get('maner'), False)
            except Exception:
                pass
            return False
        with self.zavor_fe:
            if self.fe_fd is not None:
                self.nucleu.inchide(self.fe_fd)
                self.fe_fd = None
            self.maner = lease.get('maner')
            self.adaptor = lease.get('adaptor', self.adaptor)
            self.frontend = lease.get('frontend', self.frontend)
            self.demux = lease.get('demux', self.demux)
            try:
                self.fe_fd = self.nucleu.deschide(self.cale_frontend(), scriere=True)
            except dvb.EroareNucleu as e:
                jurnal.noteaza(ET, 'tunerul %d: frontend-ul nu se redeschide: errno %s' % (self.slot, e.errno))
                return False
            self.fe_doar_citire = False
            self.tensiune_oprita = True
        jurnal.noteaza(ET, 'tunerul %d: canalul brut luat inapoi, demux %d' % (self.slot, self.demux))
        return True

    # -- intrebari
    def are_lock(self):
        try:
            with self.zavor_fe:
                if self.fe_fd is None:
                    return False
                return bool(self.nucleu.fe_citeste(self.fe_fd, 'FE_READ_STATUS') & protocol.FE_HAS_LOCK)
        except dvb.EroareNucleu:
            return False

    def cale_prin_ci(self):
        brut = self.nucleu.citeste_fisier('/proc/stb/tsmux/input%d' % self.demux)
        if not brut:
            return False
        return brut.strip().upper().startswith(b'CI')

    def fara_motor(self):
        try:
            return bool(self.setari.fara_motor())
        except Exception:
            return True

    def stare_scurta(self):
        return {'slot': self.slot, 'stare': 'retea', 'cale_ts': self.date_fir.cale_ts,
                'client': getattr(self.proprietar, 'nume_client', ''), 'ip': getattr(self.proprietar, 'ip', '')}

    # -- anunturi si date spre PC
    def anunta(self, obiect):
        p = self.proprietar
        if p is not None:
            try:
                p.anunta(obiect)
            except Exception:
                pass

    def date(self, tip, fel, sarcina):
        c = self.conexiune_date
        if c is None or c.inchisa:
            self._aruncat_fara_conexiune += 1
            return
        c.coada.pune(fel, tip, self.slot, sarcina)

    def date_json(self, tip, obiect):
        self.date(tip, 'sectiuni', protocol.json_octeti(obiect))

    def stare_date(self, fir):
        c = self.conexiune_date
        coada = c.coada if c is not None else None
        return {'aruncat_ts_octeti': coada.aruncat_ts_octeti if coada else 0,
                'aruncat_ts_cadre': coada.aruncat_ts_cadre if coada else 0,
                'aruncat_sectiuni': coada.aruncat_sectiuni if coada else 0,
                'depasiri_demux': fir.depasiri, 'cale_ts': fir.cale_ts, 'flux_8001': fir.flux is not None,
                'octeti_ts': fir.octeti_ts, 'sectiuni': fir.nr_sectiuni, 'sesiuni_8001': fir.sesiuni,
                'demux_sectiuni': fir.demux_sectiuni()}

    def ataseaza_date(self, sock):
        noua = ConexiuneDate(sock, self)
        with self._zavor:
            if self.inchis:
                raise EroareProtocol('TUNER_PIERDUT', 'tunerul s-a eliberat')
            veche, self.conexiune_date = self.conexiune_date, noua
        if veche is not None:
            veche.inchide()
        return noua

    def conexiune_date_inchisa(self, c):
        with self._zavor:
            if self.conexiune_date is c:
                self.conexiune_date = None

    def octeti_in_coada(self):
        c = self.conexiune_date
        return c.coada.octeti() if c is not None else 0

    # -- cereri
    def pune_cerere(self, cerere, raspunde):
        """raspunde(dict) se cheama din firul de operatii."""
        if self.inchis:
            raspunde(eroare_raspuns(cerere, EroareProtocol('TUNER_PIERDUT', self.motiv_inchidere or '')))
            return
        self.operatii.put((cerere, raspunde))

    def _bucla(self):
        while True:
            el = self.operatii.get()
            if el is None:
                break
            cerere, raspunde = el
            if self.inchis:
                raspunde(eroare_raspuns(cerere, EroareProtocol('TUNER_PIERDUT', self.motiv_inchidere or '')))
                continue
            try:
                rez = self.executa(cerere)
                r = {'id': cerere.get('id'), 'ok': True}
                r.update(rez or {})
            except EroareProtocol as e:
                r = eroare_raspuns(cerere, e)
            except Exception as e:
                jurnal.eroare(ET, 'operatia %s' % cerere.get('op'))
                r = eroare_raspuns(cerere, EroareProtocol('EROARE_INTERNA', str(e)))
            try:
                raspunde(r)
            except Exception:
                pass
        # dupa inchidere: raspunsuri pentru ce a ramas
        while True:
            try:
                el = self.operatii.get_nowait()
            except _queue.Empty:
                break
            if el:
                try:
                    el[1](eroare_raspuns(el[0], EroareProtocol('TUNER_PIERDUT', self.motiv_inchidere or '')))
                except Exception:
                    pass

    def executa(self, cerere):
        op = cerere.get('op')
        if op == 'TUNER_ELIBEREAZA':
            if self.la_cerere_eliberare is not None:
                self.la_cerere_eliberare()
            else:
                self.inchide('cerere')
            return {}
        if self.fe_doar_citire and op in protocol.OP_SCRIERE and op != 'MOTOR_STOP':
            rez = self._scriere_in_flux(op, cerere)
            if rez is not None:
                return rez
        if op in protocol.OP_CITIRE:
            with self.zavor_fe:
                return executa_citire(self.nucleu, self.fe_fd, op, cerere,
                                      '/proc/stb/frontend/%d/lnb_sense' % self.frontend)
        if op == 'SEC_SECVENTA':
            return self._secventa(cerere)
        if op == 'MOTOR_STOP':
            self.opreste_motor('cerere')
            return {}
        if op in protocol.OP_SCRIERE:
            return self._scriere(op, cerere)
        if op == 'FE_URMARESTE':
            ms = _int(cerere, 'interval_ms', minim=0, maxim=protocol.URMARIRE_MAX_MS)
            if ms and ms < protocol.URMARIRE_MIN_MS:
                raise EroareProtocol('PARAMETRI_INVALIZI', 'interval_ms 0 sau 100-5000')
            self._ultim_status = None
            self._urmatoarea_stat = 0.0
            self.urmarire_ms = ms
            return {'interval_ms': ms}
        if op == 'DMX_PIDURI':
            ts = lista_piduri(cerere.get('ts', []))
            sectiuni = lista_piduri(cerere.get('sectiuni', []))
            return self.date_fir.cere('piduri', ts, sectiuni, termen=40.0)
        if op == 'DMX_TS_PROBA':
            pid = _int(cerere, 'pid', minim=0, maxim=8191)
            secunde = cerere.get('secunde', 2)
            if isinstance(secunde, bool) or not isinstance(secunde, INTREG) or not 1 <= secunde <= 5:
                raise EroareProtocol('PARAMETRI_INVALIZI', 'secunde 1-5')
            return self.date_fir.cere('proba', pid, float(secunde), termen=4.0 * secunde + 5.0)
        raise EroareProtocol('OP_NECUNOSCUTA', str(op))

    def _scriere(self, op, cerere, in_secventa=False):
        try:
            if op in OP_FE_INT:
                cheie, permise = OP_FE_INT[op]
                v = _int(cerere, cheie, permise, 0, 0xFFFFFFFF)
                with self.zavor_fe:
                    self.nucleu.fe_int(self.fe_fd, op, v)
                    if op == 'FE_SET_VOLTAGE':
                        self.tensiune_oprita = v == protocol.SEC_VOLTAGE_OFF
                return {}
            if op == 'FE_DISEQC_SEND_MASTER_CMD':
                msg = diseqc.verifica(cerere.get('msg'), self._bifa(), self.fara_motor())
                with self.zavor_fe:
                    self.nucleu.fe_diseqc(self.fe_fd, msg)
                    self.motor.dupa_trimitere(msg, monoton())
                return {}
            if op == 'FE_DISEQC_RECV_SLAVE_REPLY':
                t = _int(cerere, 'timeout', minim=0, maxim=1000)
                with self.zavor_fe:
                    return {'msg': self.nucleu.fe_diseqc_raspuns(self.fe_fd, t)}
            if op == 'FE_DISEQC_RESET_OVERLOAD':
                with self.zavor_fe:
                    self.nucleu.fe_int(self.fe_fd, op, 0)
                return {}
            if op == 'FE_SET_PROPERTY':
                return self._set_property(cerere)
        except diseqc.Refuz as r:
            raise EroareProtocol(r.nume, r.text)
        except dvb.EroareNucleu as e:
            raise eroare_ioctl(e, op)
        raise EroareProtocol('OP_NECUNOSCUTA', op)

    def _bifa(self):
        try:
            return bool(self.setari.motor_din_retea())
        except Exception:
            return False

    def _perechi(self, cerere):
        props = cerere.get('props')
        if not isinstance(props, list) or not 1 <= len(props) <= protocol.MAX_PROPRIETATI:
            raise EroareProtocol('PARAMETRI_INVALIZI', 'props: 1-16 perechi')
        perechi = []
        for p in props:
            if not isinstance(p, list) or len(p) != 2 or any(isinstance(x, bool) or not isinstance(x, INTREG)
                                                                for x in p):
                raise EroareProtocol('PARAMETRI_INVALIZI', 'pereche %r' % (p,))
            cmd, data = p
            if cmd not in protocol.PROP_SCRIERE:
                raise EroareProtocol('PROPRIETATE_INTERZISA', 'cmd %d' % cmd)
            if not 0 <= data <= 0xFFFFFFFF:
                raise EroareProtocol('PARAMETRI_INVALIZI', 'data %d' % data)
            perechi.append((cmd, data))
        return perechi

    def _set_property(self, cerere):
        perechi = self._perechi(cerere)
        if self.fe_doar_citire:
            return self._proprietati_in_flux(perechi)
        with self.zavor_fe:
            rezultate = self.nucleu.fe_set_property(self.fe_fd, perechi)
            for cmd, data in perechi:
                if cmd == protocol.DTV_VOLTAGE:
                    self.tensiune_oprita = data == protocol.SEC_VOLTAGE_OFF
        with self._zavor_acord:
            for cmd, data in perechi:
                if cmd == protocol.DTV_CLEAR:
                    self.acord = {}
                elif cmd != protocol.DTV_TUNE:
                    self.acord[cmd] = data
            if any(cmd == protocol.DTV_TUNE for cmd, _d in perechi):
                self._acord_aplicat()
        return {'rezultate': rezultate}

    def _scriere_in_flux(self, op, cerere):
        """O scriere cat curge 8001 (frontend-ul e al enigma2). -> raspunsul, sau None daca frontend-ul a fost luat
        inapoi si scrierea se face normal. Plugin 0.1.2: nu mai raspunde CALE_8001_ACTIVA."""
        if op == 'FE_SET_PROPERTY':
            return self._scriere(op, cerere)
        if op in OP_IGNORATE_IN_FLUX:
            # cablu si terestru: tonul si tensiunea le tine enigma2 pentru sesiunea lui
            cheie, permise = OP_FE_INT[op]
            _int(cerere, cheie, permise, 0, 0xFFFFFFFF)
            # satelit: tensiunea (13/18 V) si tonul (22 kHz) decid banda si polarizarea transponderului urmator; cat curge 8001 nu se pot
            # scrie, dar nici pierde (fara ele, acordul pe alt transponder de alta banda sau polarizare ramanea fara semnal): se tin
            # minte si se aplica, in ordine, cand frontend-ul vine inapoi pentru acordul nou (_proprietati_in_flux) sau pentru DiSEqC
            self.sec_amanat = (self.sec_amanat + [(op, dict(cerere))])[-8:]
            return {}
        jurnal.noteaza(ET, 'tunerul %d: %s cat curge 8001: frontend-ul se ia inapoi' % (self.slot, op))
        self.date_fir.cere('iesi', op, termen=IESIRE_TERMEN_S)
        if self.fe_doar_citire:
            raise EroareProtocol('TUNER_PIERDUT', 'frontend-ul nu a venit inapoi de la enigma2')
        self._aplica_sec_amanat()
        return None

    def _aplica_sec_amanat(self):
        """Tensiunea si tonul tinute minte cat frontend-ul era al enigma2, scrise acum, in ordinea in care au venit. Nu arunca."""
        amanate, self.sec_amanat = self.sec_amanat, []
        for op, cer in amanate:
            try:
                self._scriere(op, cer)
            except Exception as e:
                jurnal.noteaza(ET, 'tunerul %d: %s amanat nu s-a putut aplica: %s' % (self.slot, op, e))
        if amanate:
            jurnal.noteaza(ET, 'tunerul %d: aplicate %d comenzi de tensiune/ton tinute minte cat curgea 8001'
                           % (self.slot, len(amanate)))

    def _proprietati_in_flux(self, perechi):
        """Acordul cat curge 8001. Pe acelasi transponder: nimic (sesiunea ramane, raspuns 0). Pe altul: acordul
        nou intra intai in poarta (ca bucla sa nu deschida o sesiune pe cel vechi), sesiunea se inchide, canalul brut
        vine inapoi si acordul se aplica intreg, de la DTV_CLEAR."""
        n = len(perechi)
        with self._zavor_acord:
            amanat = list(self.acord_amanat or [])
            for cmd, data in perechi:
                if cmd == protocol.DTV_CLEAR:
                    amanat = []
                amanat.append((cmd, data))
            if not any(cmd == protocol.DTV_TUNE for cmd, _d in perechi):
                self.acord_amanat = amanat
                return {'rezultate': [0] * n}
            self.acord_amanat = None
            nou = dict(self.acord)
            for cmd, data in amanat:
                if cmd == protocol.DTV_CLEAR:
                    nou = {}
                elif cmd != protocol.DTV_TUNE:
                    nou[cmd] = data
            try:
                p_nou = flux8001.parametri(nou)
            except flux8001.Refuz:
                p_nou = None
            p_sesiune = self.date_fir.flux_param or self._ultim_param
            self.acord = nou
            if p_nou is not None and p_nou == p_sesiune:
                self.sec_amanat = []   # acelasi transponder: tensiunea si tonul sunt cele ale sesiunii
                return {'rezultate': [0] * n}
            self._acord_aplicat()
        jurnal.noteaza(ET, 'tunerul %d: acord pe alt transponder cat curgea 8001: sesiunea se inchide' % self.slot)
        self.date_fir.cere('iesi', 'acord_nou', termen=IESIRE_TERMEN_S)
        if self.fe_doar_citire:
            raise EroareProtocol('TUNER_PIERDUT', 'frontend-ul nu a venit inapoi de la enigma2')
        self._aplica_sec_amanat()
        aplicat = ([(protocol.DTV_CLEAR, 0)] + sorted(nou.items()) + [(protocol.DTV_TUNE, 0)])
        with self.zavor_fe:
            rezultate = list(self.nucleu.fe_set_property(self.fe_fd, aplicat))
            if protocol.DTV_VOLTAGE in nou:
                self.tensiune_oprita = nou[protocol.DTV_VOLTAGE] == protocol.SEC_VOLTAGE_OFF
        return {'rezultate': rezultate[-n:] if len(rezultate) >= n else rezultate + [0] * (n - len(rezultate))}

    def _secventa(self, cerere):
        pasi = cerere.get('pasi')
        if not isinstance(pasi, list) or not 1 <= len(pasi) <= protocol.MAX_PASI_SEC:
            raise EroareProtocol('PARAMETRI_INVALIZI', 'pasi: 1-32')
        total = 0
        for p in pasi:
            if not isinstance(p, dict) or p.get('op') not in protocol.OP_IN_SECVENTA:
                raise EroareProtocol('PARAMETRI_INVALIZI', 'pas %r' % (p,))
            if p['op'] == 'ASTEAPTA':
                ms = _int(p, 'ms', minim=0, maxim=protocol.MAX_ASTEPTARE_PAS_MS)
                total += ms
        if total > protocol.MAX_ASTEPTARE_SEC_MS:
            raise EroareProtocol('PARAMETRI_INVALIZI', 'asteptare totala %d ms' % total)
        rezultate = []
        for p in pasi:
            if self.inchis or self._abandon.is_set():
                rezultate.append({'ok': False, 'cod': protocol.COD['TUNER_PIERDUT'], 'eroare': 'TUNER_PIERDUT'})
                break
            try:
                if p['op'] == 'ASTEAPTA':
                    time.sleep(p['ms'] / 1000.0)
                    rezultate.append({'ok': True})
                    continue
                rez = self._scriere(p['op'], p, in_secventa=True)
                el = {'ok': True}
                el.update(rez or {})
                rezultate.append(el)
            except EroareProtocol as e:
                el = {'ok': False, 'cod': e.cod, 'eroare': e.nume}
                if e.detalii:
                    el['detalii'] = e.detalii
                rezultate.append(el)
                break
        return {'rezultate': rezultate}

    # -- statisticile trimise singure (FE_URMARESTE)
    def urmarire_pas(self):
        """Chemat de firul de date la cel mult 100 ms. Trimite ANUNT FE_STATISTICI la interval si imediat la
        orice schimbare a bitilor de stare."""
        ms = self.urmarire_ms
        if not ms or self.inchis:
            return
        acum = monoton()
        try:
            with self.zavor_fe:
                if self.fe_fd is None:
                    return
                status = self.nucleu.fe_citeste(self.fe_fd, 'FE_READ_STATUS')
        except dvb.EroareNucleu:
            return
        schimbare = self._ultim_status is not None and status != self._ultim_status
        if not schimbare and self._ultim_status is not None and acum < self._urmatoarea_stat:
            return
        self._ultim_status = status
        self._urmatoarea_stat = acum + ms / 1000.0
        try:
            with self.zavor_fe:
                if self.fe_fd is None:
                    return
                rez = executa_citire(self.nucleu, self.fe_fd, 'FE_READ_TOATE', {})
        except EroareProtocol:
            return
        rez.update({'anunt': 'FE_STATISTICI', 'tuner': self.slot, 'schimbare': schimbare})
        self.anunta(rez)

    # -- siguranta motorului
    def opreste_motor(self, motiv, anunta=True):
        """Secventa din 9.3. Merge din orice fir."""
        with self.zavor_fe:
            if self.fe_fd is None:
                self.motor.dupa_stop()
                return
            if not self.tensiune_oprita:
                try:
                    self.nucleu.fe_int(self.fe_fd, 'FE_SET_TONE', protocol.SEC_TONE_OFF)
                except dvb.EroareNucleu:
                    pass
                time.sleep(0.015)
                for msg in self.motor.mesaje_stop():
                    for repetare in range(2):
                        try:
                            self.nucleu.fe_diseqc(self.fe_fd, msg)
                        except dvb.EroareNucleu as e:
                            jurnal.noteaza(ET, 'STOP motor tuner %d: errno %s' % (self.slot, e.errno))
                        if repetare == 0:
                            time.sleep(0.05)
            self.motor.dupa_stop()
        jurnal.noteaza(ET, 'motor oprit pe tunerul %d: %s' % (self.slot, motiv))
        if anunta:
            self.anunta({'anunt': 'MOTOR_OPRIT', 'tuner': self.slot, 'motiv': motiv})

    def paznic(self, acum, tacere_s):
        """Chemat de paznicul serverului la 250 ms."""
        if self.inchis:
            return
        motiv = self.motor.la_termen(acum)
        if motiv:
            self.opreste_motor(motiv)
        elif self.motor.poate_misca and tacere_s >= protocol.TACERE_MOTOR_S:
            self.opreste_motor('legatura_tacuta')

    # -- eliberarea (7.3, pasii 1-4; pasii 5-7 ii face serverul cu enigma2)
    def inchide(self, motiv):
        """Idempotent. Intoarce True daca acum s-a inchis (prima chemare)."""
        with self._zavor:
            if self.inchis:
                return False
            self.inchis = True
            self.motiv_inchidere = motiv
        self._abandon.set()
        try:
            if self.motor.poate_misca:
                self.opreste_motor('eliberare')
            with self.zavor_fe:
                if self.motor.limite_oprite and self.fe_fd is not None and not self.tensiune_oprita:
                    try:
                        self.nucleu.fe_int(self.fe_fd, 'FE_SET_TONE', protocol.SEC_TONE_OFF)
                        time.sleep(0.015)
                        self.nucleu.fe_diseqc(self.fe_fd, diseqc.MESAJ_LIMITE_PORNITE)
                        self.motor.limite_oprite = False
                    except dvb.EroareNucleu as e:
                        jurnal.noteaza(ET, 'limite pornite la eliberare: errno %s' % e.errno)
        except Exception:
            jurnal.eroare(ET, 'oprirea motorului la eliberare')
        self.date_fir.opreste(asteapta=True)
        c = self.conexiune_date
        if c is not None:
            c.inchide()
        with self.zavor_fe:
            if self.fe_fd is not None:
                for nume, v in (() if self.fe_doar_citire else
                                (('FE_SET_TONE', protocol.SEC_TONE_OFF), ('FE_SET_VOLTAGE', protocol.SEC_VOLTAGE_OFF))):
                    try:
                        self.nucleu.fe_int(self.fe_fd, nume, v)
                    except dvb.EroareNucleu:
                        pass
                self.nucleu.inchide(self.fe_fd)
                self.fe_fd = None
                self.tensiune_oprita = True
        self.operatii.put(None)
        if threading.current_thread() is not self.fir and self.fir.is_alive():
            self.fir.join(5.0)
        jurnal.noteaza(ET, 'tunerul %d inchis: %s' % (self.slot, motiv))
        return True


def lista_piduri(valoare):
    if not isinstance(valoare, list) or len(valoare) > 256:
        raise EroareProtocol('PARAMETRI_INVALIZI', 'lista de PID-uri')
    rez = []
    for p in valoare:
        if isinstance(p, bool) or not isinstance(p, INTREG) or not 0 <= p <= 8192:
            raise EroareProtocol('PARAMETRI_INVALIZI', 'PID %r' % (p,))
        rez.append(p)
    return rez


def eroare_raspuns(cerere, e):
    r = {'id': cerere.get('id') if isinstance(cerere, dict) else None, 'ok': False}
    r.update(e.ca_obiect())
    return r
