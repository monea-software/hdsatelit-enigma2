# -*- coding: utf-8 -*-
"""Serverul HDS-TR de pe receptor: descoperirea (UDP), conexiunile de control si de date (TCP), imperecherea,
autentificarea, cererile si paznicul motorului. Contractul: CONTRACT-TUNER.md.

Facut de Monea Software pentru HD Satelit.

Serverul nu atinge enigma2 direct: tot ce tine de enigma2 trece prin obiectul `e2` (legatura_e2.py pe receptor,
unul fals la probe), care muta chemarile in firul principal. Dispozitivele DVB trec prin `nucleu` (dvb.py).
"""
from __future__ import absolute_import, division

import os
import socket
import threading
import time

from . import contor8001
from . import flux8001
from . import jurnal
from . import protocol
from .protocol import EroareProtocol
from .tuner import INTREG, TunerImprumutat, eroare_raspuns, executa_citire
from .unelte import monoton

ET = 'server'
CALE_OPRESTE = '/tmp/hdstunerretea.opreste'
CALE_OPRIT = '/tmp/hdstunerretea.oprit'
CALE_FARA_MOTOR = '/etc/enigma2/hdstunerretea/fara_motor'
ID_POPUP_PIN = 'hdstunerretea_pin'
MAX_IN_ASTEPTARE = 8
PAZNIC_S = 0.25


def _hex_sau_eroare(obiect, cheie, lungime):
    v = obiect.get(cheie)
    if not isinstance(v, (type(u''), str)):
        raise EroareProtocol('PARAMETRI_INVALIZI', '%s lipseste' % cheie)
    return protocol.octeti_din_hex(v, lungime)


class Server(object):
    def __init__(self, e2, nucleu, clienti, port=protocol.PORT, gazda='', adresa_permisa=None,
                 cale_opreste=CALE_OPRESTE, cale_oprit=CALE_OPRIT, cale_fara_motor=CALE_FARA_MOTOR, contor=None):
        self.e2 = e2
        # sesiunile 8001 de la pornirea receptorului (scurgerea de pe HiSilicon, contract 10.4.2)
        self.contor8001 = contor if contor is not None else contor8001.Contor()
        self._sesiuni_semnalate = set()
        self.nucleu = nucleu
        self.clienti = clienti
        self.port = port
        self.gazda = gazda
        self.adresa_permisa = adresa_permisa or protocol.adresa_privata
        self.cale_opreste = cale_opreste
        self.cale_oprit = cale_oprit
        self.cale_fara_motor = cale_fara_motor
        self.zavor = threading.RLock()
        self.tunere = {}                   # slot -> TunerImprumutat sau 'in_curs'
        self.conexiuni = []                # ConexiuneControl
        self.in_asteptare = 0
        self.imp = None                    # imperecherea in curs
        self.imp_pauza_pana = 0.0
        self.imp_istoric = []
        self.udp = None
        self.tcp = None
        self.oprit = False
        self._fir = None
        self._paznic = None
        self._desc_secunda = 0
        self._desc_total = 0
        self._desc_adrese = {}
        self._inreg_verificat = -1000.0
        self._inreg_anuntat = -1000.0
        self.interval_inregistrari = (10.0, 30.0)

    # ---------------------------------------------------------------- setari (le citeste si tunerul)
    def motor_din_retea(self):
        try:
            return bool(self.e2.motor_din_retea())
        except Exception:
            return False

    def fara_motor(self):
        return os.path.exists(self.cale_fara_motor)

    # ---------------------------------------------------------------- pornire si oprire
    def porneste(self):
        for cale in (self.cale_opreste, self.cale_oprit):
            try:
                os.remove(cale)
            except OSError:
                pass
        self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.udp.bind((self.gazda, self.port))
        if self.e2.server_pornit():
            self._deschide_tcp()
        self._fir = threading.Thread(target=self._bucla, name='hdstr-server')
        self._fir.daemon = True
        self._fir.start()
        self._paznic = threading.Thread(target=self._bucla_paznic, name='hdstr-paznic')
        self._paznic.daemon = True
        self._paznic.start()
        self._curata_lamedb()
        jurnal.noteaza(ET, 'server pornit, plugin %s, poarta %d, tcp %s'
                       % (protocol.VERSIUNE_PLUGIN, self.port_efectiv(), self.tcp is not None))

    def _curata_lamedb(self):
        """Serviciile temporare pentru 8001 ramase de la o oprire a enigma2 (enigma2 le rescrie din memorie)."""
        try:
            cai = self.e2.cai_lamedb()
            rez = flux8001.actualizeaza([], None, cai[0], cai[1])
            if rez['schimbat']:
                jurnal.noteaza(ET, 'lamedb: servicii temporare ramase, scoase')
                self.e2.reincarca_servicii(False)
        except Exception:
            jurnal.eroare(ET, 'curatenia lamedb la pornire')

    def port_efectiv(self):
        s = self.tcp or self.udp
        try:
            return s.getsockname()[1]
        except Exception:
            return self.port

    def port_udp(self):
        return self.udp.getsockname()[1]

    def _deschide_tcp(self):
        if self.tcp is not None:
            return
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        port = self.port
        if port == 0 and self.udp is not None:
            port = self.udp.getsockname()[1]
        s.bind((self.gazda, port))
        s.listen(8)
        self.tcp = s

    def seteaza_tcp(self, activ):
        """Din setari: serverul pornit sau oprit. Descoperirea raspunde oricum."""
        with self.zavor:
            if activ:
                self._deschide_tcp()
                return
            tcp, self.tcp = self.tcp, None
        if not activ:
            self.elibereaza_toate('oprit_de_pe_receptor', inchide_conexiuni=True)
            if tcp is not None:
                try:
                    tcp.close()
                except Exception:
                    pass

    def opreste(self, motiv='server_oprit'):
        if self.oprit:
            return
        self.oprit = True
        jurnal.noteaza(ET, 'oprire: %s' % motiv)
        self.elibereaza_toate(motiv, inchide_conexiuni=True)
        self._anuleaza_imperecherea()
        for s in (self.tcp, self.udp):
            if s is not None:
                try:
                    s.close()
                except Exception:
                    pass
        self.tcp = None

    def elibereaza_toate(self, motiv, inchide_conexiuni=False):
        with self.zavor:
            sloturi = [s for s, t in self.tunere.items() if not isinstance(t, str)]
            conexiuni = list(self.conexiuni)
        for slot in sloturi:
            self.elibereaza_tuner(slot, motiv, anunta=True)
        if inchide_conexiuni:
            for c in conexiuni:
                c.la_revedere(motiv)

    # ---------------------------------------------------------------- bucle
    def _bucla(self):
        import select
        while not self.oprit:
            socluri = [s for s in (self.udp, self.tcp) if s is not None]
            try:
                gata = select.select(socluri, [], [], 0.25)[0]
            except Exception:
                if self.oprit:
                    break
                time.sleep(0.1)
                continue
            for s in gata:
                try:
                    if s is self.udp:
                        self._descoperire()
                    elif s is self.tcp:
                        self._accepta()
                except Exception:
                    if not self.oprit:
                        jurnal.eroare(ET, 'bucla serverului')
            try:
                self._verifica_inregistrari()
            except Exception:
                jurnal.eroare(ET, 'verificarea inregistrarilor')

    def _bucla_paznic(self):
        ultima_fisier = 0.0
        while not self.oprit:
            acum = monoton()
            try:
                with self.zavor:
                    tunere = [t for t in self.tunere.values() if not isinstance(t, str)]
                for t in tunere:
                    p = t.proprietar
                    tacere = acum - p.ultim_primit if p is not None else 999.0
                    t.paznic(acum, tacere)
                if self.imp is not None and acum > self.imp['expira']:
                    self._anuleaza_imperecherea(pauza=True)
                if acum - ultima_fisier >= 1.0:
                    ultima_fisier = acum
                    if os.path.exists(self.cale_opreste):
                        self.opreste('server_oprit')
                        try:
                            with open(self.cale_oprit, 'w') as f:
                                f.write('oprit\n')
                            os.remove(self.cale_opreste)
                        except Exception:
                            pass
                        break
            except Exception:
                jurnal.eroare(ET, 'paznic')
            time.sleep(PAZNIC_S)

    def _verifica_inregistrari(self):
        acum = monoton()
        with self.zavor:
            are_tunere = any(not isinstance(t, str) for t in self.tunere.values())
        if not are_tunere:
            return
        interval = self.interval_inregistrari[0] if acum - self._inreg_anuntat < 700 else \
            self.interval_inregistrari[1]
        if acum - self._inreg_verificat < interval:
            return
        self._inreg_verificat = acum
        s = self.e2.secunde_pana_la_inregistrare()
        if s is None or s > protocol.INREGISTRARE_AVERTISMENT_S:
            return
        if s <= protocol.INREGISTRARE_ELIBERARE_S:
            jurnal.noteaza(ET, 'inregistrare programata in %d s: se elibereaza tunerele' % s)
            self.elibereaza_toate('inregistrare_programata')
            return
        if acum - self._inreg_anuntat >= 59.0:
            self._inreg_anuntat = acum
            with self.zavor:
                tunere = [t for t in self.tunere.values() if not isinstance(t, str)]
            for t in tunere:
                t.anunta({'anunt': 'INREGISTRARE_APROPIATA', 'tuner': t.slot, 'secunde': int(s)})

    # ---------------------------------------------------------------- descoperirea (2.1)
    def _descoperire(self):
        try:
            date, (ip, port) = self.udp.recvfrom(2048)
        except Exception:
            return
        if not self.adresa_permisa(ip):
            return
        fel, cerere = protocol.descoperire_citeste(date)
        if fel != 'cerere':
            return
        secunda = int(monoton())
        if secunda != self._desc_secunda:
            self._desc_secunda, self._desc_total, self._desc_adrese = secunda, 0, {}
        if self._desc_total >= 20 or self._desc_adrese.get(ip, 0) >= 4:
            return
        self._desc_total += 1
        self._desc_adrese[ip] = self._desc_adrese.get(ip, 0) + 1
        raspuns = self.raspuns_descoperire(cerere, ip)
        try:
            self.udp.sendto(protocol.descoperire_raspuns(raspuns), (ip, port))
        except Exception:
            pass

    def ip_spre(self, ip):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.connect((ip, 9))
                return s.getsockname()[0]
            finally:
                s.close()
        except Exception:
            return None

    def raspuns_descoperire(self, cerere, ip):
        info = self.e2.info_receptor()
        cid = cerere.get('client_id')
        imperecheat = None
        if isinstance(cid, (type(u''), str)) and len(cid) == 32:
            imperecheat = self.clienti.exista(cid)
        tunere = []
        for t in self.e2.tunere():
            stare, _ocupat = self.stare_tuner(t['slot'])
            tunere.append({'slot': t['slot'], 'litera': protocol.litera_tuner(t['slot']), 'tip': t.get('tip'),
                           'nume': t.get('nume'), 'motor': bool(t.get('motor')), 'stare': stare,
                           'sateliti': list(t.get('sateliti') or []), 'moduri': list(t.get('moduri') or [])})
        return {'v': 1, 'cerere': cerere.get('cerere'), 'server_id': protocol.hex_din(self.clienti.server_id()),
                'nume': info.get('nume'), 'marca': info.get('marca'), 'model': info.get('model'),
                'imagine': info.get('imagine'), 'versiune_imagine': info.get('versiune_imagine'),
                'python': info.get('python'), 'ip': self.ip_spre(ip), 'port_tcp': self.port_efectiv(),
                'plugin': protocol.VERSIUNE_PLUGIN, 'proto': [protocol.PROTO_MIN, protocol.PROTO_MAX],
                'server_pornit': self.tcp is not None, 'imperecheat': imperecheat,
                'motor_din_retea': self.motor_din_retea(), 'tunere': tunere}

    # ---------------------------------------------------------------- conexiuni noi
    def _accepta(self):
        try:
            sock, (ip, _port) = self.tcp.accept()
        except Exception:
            return
        if not self.adresa_permisa(ip):
            try:
                sock.close()
            except Exception:
                pass
            return
        with self.zavor:
            if self.in_asteptare >= MAX_IN_ASTEPTARE:
                try:
                    sock.close()
                except Exception:
                    pass
                return
            self.in_asteptare += 1
        c = ConexiuneControl(self, sock, ip)
        fir = threading.Thread(target=c.ruleaza, name='hdstr-conexiune')
        fir.daemon = True
        fir.start()

    def numara_conexiuni(self, fara=None):
        with self.zavor:
            toate = [c for c in self.conexiuni if c is not fara and not c.inchisa]
            return len(toate), len([c for c in toate if not c.autentificat])

    def adauga_conexiune(self, c):
        with self.zavor:
            total, neaut = self.numara_conexiuni(fara=c)
            if total >= protocol.MAX_CONEXIUNI or neaut >= protocol.MAX_NEAUTENTIFICATE:
                raise EroareProtocol('SERVER_OCUPAT', 'prea multe conexiuni', inchide=True)
            self.conexiuni.append(c)

    def autentificata(self, c):
        """O conexiune noua a aceluiasi client o inlocuieste pe cea veche."""
        with self.zavor:
            vechi = [x for x in self.conexiuni if x is not c and x.autentificat and x.client_id == c.client_id]
        for v in vechi:
            for slot in list(v.tunere):
                self.elibereaza_tuner(slot, 'inlocuit', anunta=True)
            v.la_revedere('inlocuit')

    def conexiune_inchisa(self, c):
        with self.zavor:
            if c in self.conexiuni:
                self.conexiuni.remove(c)
            sloturi = list(c.tunere)
        for slot in sloturi:
            self.elibereaza_tuner(slot, 'legatura_cazuta', anunta=False)
        if self.imp is not None and self.imp['conn'] is c:
            self._anuleaza_imperecherea(pauza=False)

    def conexiune_date(self, sock, ip, cadru):
        """Primul cadru a fost DATE_SALUT (10.1)."""
        o = cadru.json()
        sesiune = _hex_sau_eroare(o, 'sesiune', 8)
        dovada = _hex_sau_eroare(o, 'dovada', 32)
        slot = o.get('tuner')
        if isinstance(slot, bool) or not isinstance(slot, INTREG):
            raise EroareProtocol('PARAMETRI_INVALIZI', 'tuner', inchide=True)
        with self.zavor:
            conn = None
            for c in self.conexiuni:
                if c.autentificat and c.sesiune is not None and protocol.egal(c.sesiune, sesiune):
                    conn = c
                    break
            t = self.tunere.get(slot)
        if conn is None or conn.ip != ip:
            raise EroareProtocol('AUTENTIFICARE_ESUATA', 'sesiune necunoscuta', inchide=True)
        if not protocol.egal(dovada, protocol.dovada_date(conn.k_sesiune, sesiune, slot)):
            raise EroareProtocol('AUTENTIFICARE_ESUATA', 'dovada gresita', inchide=True)
        if t is None or isinstance(t, str) or t.proprietar is not conn:
            raise EroareProtocol('TUNER_NEIMPRUMUTAT', 'tunerul %s' % slot, inchide=True)
        date = t.ataseaza_date(sock)
        date.trimite_direct(protocol.DATE_SALUT_OK, {'ok': True})
        date.porneste()
        jurnal.noteaza(ET, 'conexiune de date pentru tunerul %d de la %s' % (slot, ip))

    # ---------------------------------------------------------------- tunere
    def gaseste_tuner(self, slot):
        for t in self.e2.tunere():
            if t['slot'] == slot:
                return t
        return None

    def stare_tuner(self, slot):
        with self.zavor:
            t = self.tunere.get(slot)
        if t is not None and not isinstance(t, str):
            return 'retea', {'client': t.proprietar.nume_client, 'ip': t.proprietar.ip}
        try:
            stari = self.e2.stare_tunere()
            return stari.get(slot, ('necunoscut', None))
        except Exception:
            return 'necunoscut', None

    def cere_tuner(self, conn, slot):
        info = self.gaseste_tuner(slot)
        if info is None:
            raise EroareProtocol('TUNER_INEXISTENT', 'tunerul %r' % (slot,))
        with self.zavor:
            t = self.tunere.get(slot)
            if t is not None:
                if not isinstance(t, str) and t.proprietar is conn:
                    return self._raspuns_imprumut(t)
                if isinstance(t, str):
                    raise EroareProtocol('TUNER_OCUPAT', 'alt imprumut e in curs', {'ocupat_de': 'retea'})
                raise EroareProtocol('TUNER_TINUT_DE_ALT_CLIENT', '', {'client': t.proprietar.nume_client,
                                                                      'ip': t.proprietar.ip})
            self.tunere[slot] = 'in_curs'
        lease = None
        try:
            s = self.e2.secunde_pana_la_inregistrare()
            if s is not None and s <= protocol.INREGISTRARE_AVERTISMENT_S:
                raise EroareProtocol('INREGISTRARE_CURAND', '', {'secunde': int(s)})
            lease = self.e2.cere_canal(slot)
            if not lease.get('ok'):
                raise EroareProtocol(lease.get('eroare', 'TUNER_OCUPAT'), '', lease.get('detalii') or {})
            t = TunerImprumutat(slot, lease, self.nucleu, conn, self)
            t.la_cerere_eliberare = lambda: self.elibereaza_tuner(slot, 'cerere', anunta=False)
            try:
                t.deschide_frontend()
            except Exception as e:
                raise EroareProtocol('EROARE_FRONTEND', 'deschiderea frontend-ului',
                                     {'pas': 'open_frontend', 'errno': getattr(e, 'errno', None)})
            t.porneste()
        except Exception:
            with self.zavor:
                if self.tunere.get(slot) == 'in_curs':
                    del self.tunere[slot]
            if lease is not None and lease.get('ok'):
                try:
                    self.e2.elibereaza_canal(lease.get('maner'), False)
                except Exception:
                    jurnal.eroare(ET, 'eliberarea canalului dupa esec')
            raise
        with self.zavor:
            self.tunere[slot] = t
            conn.tunere.add(slot)
        jurnal.noteaza(ET, 'tunerul %d imprumutat lui %s (%s), demux %d'
                       % (slot, conn.nume_client, conn.ip, t.demux))
        self.e2.popup('tuner_folosit', {'litera': protocol.litera_tuner(slot), 'nume': conn.nume_client,
                                        'ip': conn.ip}, 10)
        return self._raspuns_imprumut(t)

    def _raspuns_imprumut(self, t):
        return {'tuner': t.slot, 'adaptor': t.adaptor, 'frontend': t.frontend, 'demux': t.demux,
                'cale_ts': t.date_fir.cale_ts,
                'limite': {'ts_piduri': t.limita_ts, 'sectiuni': t.limita_sectiuni,
                           'coada_ts_octeti': protocol.COADA_TS_OCTETI},
                'sesiuni_8001': self.contor8001.stare()}

    def semnaleaza_sesiuni(self, stare):
        """Popup pe receptor o singura data pe nivel (avertisment, repornire), cat ruleaza pluginul."""
        nivel = stare.get('nivel')
        if nivel not in ('avertisment', 'repornire'):
            return
        with self.zavor:
            if nivel in self._sesiuni_semnalate:
                return
            self._sesiuni_semnalate.add(nivel)
        self.e2.popup(stare.get('mesaj') or 'sesiuni_8001_multe', stare, 20, 'hdstunerretea_sesiuni8001')

    def elibereaza_tuner(self, slot, motiv, anunta=True):
        with self.zavor:
            t = self.tunere.get(slot)
            if t is None or isinstance(t, str):
                return False
            del self.tunere[slot]
            t.proprietar.tunere.discard(slot)
        if anunta:
            t.anunta({'anunt': 'TUNER_PIERDUT', 'tuner': slot, 'motiv': motiv})
        curatare = False
        try:
            t.inchide(motiv)
            curatare = t.motor.comenzi_motor
        except Exception:
            jurnal.eroare(ET, 'inchiderea tunerului %d' % slot)
            curatare = True
        try:
            self.e2.elibereaza_canal(t.maner, curatare)
        except Exception:
            jurnal.eroare(ET, 'eliberarea canalului %d' % slot)
        self.e2.popup('tuner_eliberat', {'litera': protocol.litera_tuner(slot)}, 5)
        return True

    # ---------------------------------------------------------------- imperecherea (5.2)
    def incepe_imperechere(self, conn):
        acum = monoton()
        with self.zavor:
            if self.imp is not None and self.imp['conn'] is not conn and acum <= self.imp['expira']:
                raise EroareProtocol('IMPERECHERE_OCUPATA', '')
            if acum < self.imp_pauza_pana:
                raise EroareProtocol('PREA_MULTE_INCERCARI', 'pauza dupa un cod epuizat',
                                     {'secunde': int(self.imp_pauza_pana - acum) + 1})
            self.imp_istoric = [x for x in self.imp_istoric if acum - x < 3600]
            if len(self.imp_istoric) >= protocol.IMPERECHERI_PE_ORA:
                raise EroareProtocol('PREA_MULTE_INCERCARI', 'prea multe imperecheri intr-o ora')
            self.imp_istoric.append(acum)
            b = protocol.dh_secret()
            S = protocol.dh_public(b)
            pin = protocol.pin_nou()
            self.imp = {'conn': conn, 'pin': pin, 'b': b, 'S': S, 'expira': acum + protocol.PIN_VALABIL_S,
                        'incercari': protocol.PIN_INCERCARI}
        jurnal.noteaza(ET, 'imperechere inceputa de %s (%s)' % (conn.nume_client, conn.ip))
        self.e2.popup('cod_pin', {'nume': conn.nume_client, 'pin': pin}, protocol.PIN_VALABIL_S, ID_POPUP_PIN)
        return {'S': protocol.hex_din(protocol.octeti_din_int(S, protocol.LUNGIME_DH)),
                'expira_s': protocol.PIN_VALABIL_S, 'incercari': protocol.PIN_INCERCARI}

    def dovada_imperechere(self, conn, obiect):
        acum = monoton()
        c_oct = _hex_sau_eroare(obiect, 'C', protocol.LUNGIME_DH)
        conf = _hex_sau_eroare(obiect, 'confirmare', 32)
        C = protocol.int_din_octeti(c_oct)
        with self.zavor:
            imp = self.imp
            if imp is None or imp['conn'] is not conn:
                raise EroareProtocol('PIN_EXPIRAT', 'nicio imperechere in curs')
            if acum > imp['expira']:
                self._anuleaza_imperecherea(pauza=True)
                raise EroareProtocol('PIN_EXPIRAT', '')
            if not protocol.dh_valid(C):
                raise EroareProtocol('PARAMETRI_INVALIZI', 'C nu e in grup')
            z = pow(C, imp['b'], protocol.P)
            t = protocol.transcript(conn.client_id_oct, self.clienti.server_id(), conn.nonce_c, conn.nonce_s,
                                    C, imp['S'])
            chei = protocol.chei_imperechere(z, t, imp['pin'])
            if not protocol.egal(conf, chei['conf_c']):
                imp['incercari'] -= 1
                if imp['incercari'] <= 0:
                    self._anuleaza_imperecherea(pauza=True)
                    jurnal.noteaza(ET, 'imperechere: prea multe coduri gresite de la %s' % conn.ip)
                    raise EroareProtocol('PREA_MULTE_INCERCARI', 'cod gresit de 3 ori', inchide=True)
                jurnal.noteaza(ET, 'imperechere: cod gresit de la %s' % conn.ip)
                raise EroareProtocol('PIN_GRESIT', '', {'incercari_ramase': imp['incercari']})
            self.imp = None
        self.clienti.adauga(conn.client_id, conn.nume_client, chei['k_pereche'], conn.ip)
        self.e2.sterge_popup(ID_POPUP_PIN)
        self.e2.popup('imperecheat', {'nume': conn.nume_client}, 5)
        jurnal.noteaza(ET, 'PC imperecheat: %s (%s)' % (conn.nume_client, conn.ip))
        return {'confirmare': protocol.hex_din(chei['conf_s'])}

    def _anuleaza_imperecherea(self, pauza=False):
        with self.zavor:
            imp, self.imp = self.imp, None
            if imp is not None and pauza:
                self.imp_pauza_pana = monoton() + protocol.PIN_PAUZA_S
        if imp is not None:
            try:
                self.e2.sterge_popup(ID_POPUP_PIN)
            except Exception:
                pass

    # ---------------------------------------------------------------- setari schimbate
    def setare_schimbata(self, motor_din_retea):
        with self.zavor:
            conexiuni = [c for c in self.conexiuni if c.autentificat]
        for c in conexiuni:
            c.anunta({'anunt': 'SETARE_SCHIMBATA', 'motor_din_retea': bool(motor_din_retea)})

    def pc_sters(self, client_id):
        """Din ecranul de setari: PC-ul sters pierde conexiunea si tunerele."""
        with self.zavor:
            conexiuni = [c for c in self.conexiuni if c.client_id == client_id]
        for c in conexiuni:
            for slot in list(c.tunere):
                self.elibereaza_tuner(slot, 'oprit_de_pe_receptor', anunta=True)
            c.la_revedere('sters_de_pe_receptor')

    # ---------------------------------------------------------------- cereri de sesiune
    def info(self):
        r = {'receptor': dict(self.e2.info_receptor(), server_id=protocol.hex_din(self.clienti.server_id()),
                              plugin=protocol.VERSIUNE_PLUGIN),
             'motor_din_retea': self.motor_din_retea(), 'nim_sockets': self.e2.nim_sockets(), 'tunere': [],
             'sesiuni_8001': self.contor8001.stare()}
        for t in self.e2.tunere():
            el = dict(t)
            el['litera'] = protocol.litera_tuner(t['slot'])
            el['stare'], el['ocupat_de'] = self.stare_tuner(t['slot'])
            el['fe_info'], el['delsys'], el['api'] = self._citeste_fe(t)
            r['tunere'].append(el)
        return r

    def _citeste_fe(self, t):
        cale = '/dev/dvb/adapter%d/frontend%d' % (t.get('adaptor', 0), t.get('frontend', t['slot']))
        fe_info = delsys = api = None
        try:
            fd = self.nucleu.deschide(cale)
        except Exception:
            return None, None, None
        try:
            try:
                fe_info = self.nucleu.fe_info(fd)
            except Exception:
                pass
            try:
                p = self.nucleu.fe_get_property(fd, [protocol.DTV_ENUM_DELSYS, protocol.DTV_API_VERSION],
                                                protocol.PROP_STATISTICI, protocol.PROP_BUFFER)
                if p[0].get('result', -1) == 0:
                    delsys = p[0].get('buffer')
                if p[1].get('result', -1) == 0:
                    api = [(p[1]['data'] >> 8) & 0xFF, p[1]['data'] & 0xFF]
            except Exception:
                pass
        finally:
            self.nucleu.inchide(fd)
        return fe_info, delsys, api

    def stare(self, conn):
        with self.zavor:
            tunere = [t for t in self.tunere.values() if not isinstance(t, str)]
        lista = []
        poate, limite = False, False
        for t in tunere:
            el = t.stare_scurta()
            el['al_meu'] = t.proprietar is conn
            del el['client']
            del el['ip']
            lista.append(el)
            if t.proprietar is conn:
                poate = poate or t.motor.poate_misca
                limite = limite or t.motor.limite_oprite
        return {'tunere': lista, 'motor': {'poate_misca': poate, 'limite_oprite': limite},
                'coada_date_octeti': sum(t.octeti_in_coada() for t in tunere if t.proprietar is conn),
                'sesiuni_8001': self.contor8001.stare()}

    def citire_fara_imprumut(self, cerere, slot):
        info = self.gaseste_tuner(slot)
        if info is None:
            raise EroareProtocol('TUNER_INEXISTENT', 'tunerul %r' % (slot,))
        fe = info.get('frontend', slot)
        cale = '/dev/dvb/adapter%d/frontend%d' % (info.get('adaptor', 0), fe)
        try:
            fd = self.nucleu.deschide(cale)
        except Exception as e:
            raise EroareProtocol('EROARE_FRONTEND', 'deschiderea pentru citire',
                                 {'pas': 'open_citire', 'errno': getattr(e, 'errno', None)})
        try:
            return executa_citire(self.nucleu, fd, cerere['op'], cerere, '/proc/stb/frontend/%d/lnb_sense' % fe)
        finally:
            self.nucleu.inchide(fd)


# ==================================================================== conexiunea de control
class ConexiuneControl(object):
    def __init__(self, server, sock, ip):
        self.server = server
        self.sock = sock
        self.ip = ip
        self.leg = protocol.Legatura('receptor')
        self.autentificat = False
        self.salutat = False
        self.client_id = None
        self.client_id_oct = None
        self.nume_client = '?'
        self.nonce_c = None
        self.nonce_s = None
        self.k_sesiune = None
        self.sesiune = None
        self.tunere = set()
        self.inchisa = False
        self.imperechere_inceputa = False
        self.inceput = monoton()
        self.salut_la = None
        self.ultim_primit = monoton()
        self.ultim_trimis = monoton()
        self._zavor = threading.Lock()
        self._numarat = True               # e in server.in_asteptare

    # -- trimitere
    def trimite(self, tip, obiect):
        with self._zavor:
            if self.inchisa:
                return False
            try:
                self.sock.sendall(self.leg.codeaza_json(tip, obiect))
                self.ultim_trimis = monoton()
                return True
            except Exception as e:
                jurnal.noteaza(ET, 'trimiterea spre %s a cazut: %s' % (self.ip, e))
        self.inchide()
        return False

    def anunta(self, obiect):
        if self.autentificat:
            self.trimite(protocol.ANUNT, obiect)

    def raspunde(self, r):
        self.trimite(protocol.RASPUNS, r)

    def eroare(self, e):
        self.trimite(protocol.EROARE, e.ca_obiect())

    def la_revedere(self, motiv):
        self.trimite(protocol.LA_REVEDERE, {'motiv': motiv})
        self.inchide()

    def inchide(self):
        with self._zavor:
            if self.inchisa:
                return
            self.inchisa = True
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass

    # -- bucla
    def ruleaza(self):
        import select
        try:
            self.sock.settimeout(5.0)
            while not self.inchisa:
                acum = monoton()
                if self._termen_depasit(acum):
                    break
                if self.salutat and acum - self.ultim_trimis >= protocol.VIATA_S:
                    self.trimite(protocol.VIATA, {'t': int(acum * 1000)})
                try:
                    gata = select.select([self.sock], [], [], 0.25)[0]
                except Exception:
                    break
                if not gata:
                    continue
                try:
                    bucata = self.sock.recv(65536)
                except socket.timeout:
                    continue
                except Exception:
                    break
                if not bucata:
                    break
                self.ultim_primit = monoton()
                self.leg.adauga(bucata)
                while not self.inchisa:
                    cadru = self.leg.urmatorul()
                    if cadru is None:
                        break
                    if self._cadru(cadru) == 'date':
                        return
        except EroareProtocol as e:
            if e.nume != 'CADRU_INVALID' or self.salutat:
                self.eroare(e)
            jurnal.noteaza(ET, 'conexiune %s inchisa: %s %s' % (self.ip, e.nume, e.text))
        except Exception:
            jurnal.eroare(ET, 'conexiunea de control %s' % self.ip)
        finally:
            self._scoate_din_asteptare()
            if not getattr(self, '_e_date', False):
                self.inchide()
                self.server.conexiune_inchisa(self)

    def _scoate_din_asteptare(self):
        if self._numarat:
            self._numarat = False
            with self.server.zavor:
                self.server.in_asteptare -= 1

    def _termen_depasit(self, acum):
        if not self.salutat:
            if acum - self.inceput > protocol.SALUT_TERMEN_S:
                return True
            return False
        if not self.autentificat:
            termen = protocol.IMPERECHERE_TERMEN_S if self.imperechere_inceputa else protocol.AUTENTIFICARE_TERMEN_S
            if acum - self.salut_la > termen:
                self.eroare(EroareProtocol('TIMP_DEPASIT', 'autentificarea nu a venit la timp'))
                return True
        if acum - self.ultim_primit > protocol.TACERE_INCHIDE_S:
            jurnal.noteaza(ET, 'conexiune %s tacuta %d s: se inchide' % (self.ip, protocol.TACERE_INCHIDE_S))
            return True
        return False

    def _cadru(self, cadru):
        tip = cadru.tip
        if not self.salutat:
            if tip == protocol.DATE_SALUT:
                self._scoate_din_asteptare()
                self._e_date = True
                try:
                    self.server.conexiune_date(self.sock, self.ip, cadru)
                except EroareProtocol as e:
                    try:
                        self.sock.sendall(protocol.Legatura('receptor', date=True).codeaza_json(
                            protocol.EROARE, e.ca_obiect()))
                    except Exception:
                        pass
                    try:
                        self.sock.close()
                    except Exception:
                        pass
                    jurnal.noteaza(ET, 'conexiune de date refuzata de la %s: %s' % (self.ip, e.nume))
                return 'date'
            if tip != protocol.SALUT:
                raise EroareProtocol('CADRU_INVALID', 'primul cadru nu e SALUT', inchide=True)
            self._salut(cadru.json())
            return None
        if not self.autentificat:
            if tip == protocol.IMPERECHERE_START:
                o = cadru.json()
                if o.get('metoda') != protocol.METODA_IMPERECHERE:
                    self.eroare(EroareProtocol('PARAMETRI_INVALIZI', 'metoda necunoscuta'))
                    return None
                try:
                    r = self.server.incepe_imperechere(self)
                    self.imperechere_inceputa = True
                    self.trimite(protocol.IMPERECHERE_PIN, r)
                except EroareProtocol as e:
                    self.eroare(e)
            elif tip == protocol.IMPERECHERE_DOVADA:
                try:
                    r = self.server.dovada_imperechere(self, cadru.json())
                    self.trimite(protocol.IMPERECHERE_OK, r)
                except EroareProtocol as e:
                    if e.inchide:
                        raise
                    self.eroare(e)
            elif tip == protocol.AUTENTIFICARE:
                self._autentificare(cadru.json())
            elif tip == protocol.LA_REVEDERE:
                self.inchide()
            elif tip == protocol.VIATA:
                pass
            elif tip == protocol.CERERE:
                raise EroareProtocol('NEAUTENTIFICAT', 'cerere inainte de autentificare', inchide=True)
            else:
                raise EroareProtocol('CADRU_INVALID', 'cadru %d inainte de autentificare' % tip, inchide=True)
            return None
        if tip == protocol.CERERE:
            self._cerere(cadru.json())
        elif tip == protocol.LA_REVEDERE:
            self.inchide()
        return None

    def _salut(self, o):
        proto = o.get('proto')
        if (not isinstance(proto, list) or len(proto) != 2 or
                not all(isinstance(x, INTREG) and not isinstance(x, bool) for x in proto) or
                not proto[0] <= protocol.PROTO_MAX or not proto[1] >= protocol.PROTO_MIN):
            raise EroareProtocol('PROTOCOL_NECUNOSCUT', '', {'proto_server': [protocol.PROTO_MIN,
                                                                               protocol.PROTO_MAX]}, inchide=True)
        try:
            self.client_id_oct = _hex_sau_eroare(o, 'client_id', 16)
            self.nonce_c = _hex_sau_eroare(o, 'nonce', 32)
        except EroareProtocol as e:
            e.inchide = True
            raise
        self.client_id = protocol.hex_din(self.client_id_oct)
        nume = o.get('nume_client')
        self.nume_client = (nume if isinstance(nume, (type(u''), str)) else '?')[:64]
        if self.server.clienti.refuzat(self.client_id, monoton()):
            raise EroareProtocol('CLIENT_NEPERMIS', 'refuzat temporar', inchide=True)
        self.server.adauga_conexiune(self)
        self._scoate_din_asteptare()
        self.nonce_s = protocol.aleator(32)
        self.salutat = True
        self.salut_la = monoton()
        info = self.server.e2.info_receptor()
        self.trimite(protocol.SALUT_RASPUNS, {
            'proto': protocol.PROTO_MAX, 'server': 'HdsTunerRetea', 'versiune': protocol.VERSIUNE_PLUGIN,
            'server_id': protocol.hex_din(self.server.clienti.server_id()), 'nonce': protocol.hex_din(self.nonce_s),
            'imperecheat': self.server.clienti.exista(self.client_id),
            'metode_imperechere': [protocol.METODA_IMPERECHERE], 'nume': info.get('nume'),
            'model': info.get('model')})

    def _autentificare(self, o):
        acum = monoton()
        if self.server.clienti.refuzat(self.client_id, acum):
            raise EroareProtocol('CLIENT_NEPERMIS', 'refuzat temporar', inchide=True)
        cheie = self.server.clienti.cheie(self.client_id)
        if cheie is None:
            self.eroare(EroareProtocol('IMPERECHERE_NECESARA', ''))
            return
        dovada = _hex_sau_eroare(o, 'dovada', 32)
        chei = protocol.chei_autentificare(cheie, self.client_id_oct, self.server.clienti.server_id(),
                                           self.nonce_c, self.nonce_s)
        if not protocol.egal(dovada, chei['dovada_c']):
            self.server.clienti.greseala(self.client_id, acum)
            jurnal.noteaza(ET, 'autentificare esuata de la %s' % self.ip)
            raise EroareProtocol('AUTENTIFICARE_ESUATA', '', inchide=True)
        self.sesiune = protocol.aleator(8)
        self.k_sesiune = chei['k_sesiune']
        motor = self.server.motor_din_retea()
        self.trimite(protocol.AUTENTIFICARE_OK, {'dovada': protocol.hex_din(chei['dovada_s']),
                                                 'sesiune': protocol.hex_din(self.sesiune),
                                                 'motor_din_retea': motor})
        with self._zavor:
            self.leg.seteaza_cheie(self.k_sesiune)
        self.autentificat = True
        self.server.clienti.atinge(self.client_id, self.ip)
        jurnal.noteaza(ET, 'autentificat: %s (%s)' % (self.nume_client, self.ip))
        self.server.autentificata(self)

    def _cerere(self, c):
        cid = c.get('id')
        op = c.get('op')
        if isinstance(cid, bool) or not isinstance(cid, INTREG) or not isinstance(op, (type(u''), str)):
            self.raspunde(eroare_raspuns(c, EroareProtocol('PARAMETRI_INVALIZI', 'id si op')))
            return
        op = str(op)
        c['op'] = op
        try:
            if op == 'INFO':
                r = self.server.info()
            elif op == 'STARE':
                r = self.server.stare(self)
            elif op == 'SETARI_TUNER':
                slot = self._slot(c)
                if self.server.gaseste_tuner(slot) is None:
                    raise EroareProtocol('TUNER_INEXISTENT', '')
                linii, ultima = self.server.e2.setari_tuner(slot)
                r = {'linii': linii, 'lastrotorposition': ultima}
            elif op == 'TUNER_CERE':
                r = self.server.cere_tuner(self, self._slot(c))
            elif op == 'TUNER_ELIBEREAZA':
                t = self._tunerul_meu(self._slot(c))
                t.pune_cerere(c, self.raspunde)
                return
            elif op in protocol.OP_CITIRE:
                slot = self._slot(c)
                t = self._tunerul_meu(slot, obligatoriu=False)
                if t is not None:
                    t.pune_cerere(c, self.raspunde)
                    return
                r = self.server.citire_fara_imprumut(c, slot)
            elif op in protocol.OP_SCRIERE or op in protocol.OP_DEMUX or op in protocol.OP_URMARIRE:
                t = self._tunerul_meu(self._slot(c))
                t.pune_cerere(c, self.raspunde)
                return
            else:
                raise EroareProtocol('OP_NECUNOSCUTA', op)
            rez = {'id': cid, 'ok': True}
            rez.update(r or {})
            self.raspunde(rez)
        except EroareProtocol as e:
            self.raspunde(eroare_raspuns(c, e))
        except Exception as e:
            jurnal.eroare(ET, 'cererea %s' % op)
            self.raspunde(eroare_raspuns(c, EroareProtocol('EROARE_INTERNA', str(e))))

    def _slot(self, c):
        slot = c.get('tuner')
        if isinstance(slot, bool) or not isinstance(slot, INTREG) or not 0 <= slot <= 15:
            raise EroareProtocol('PARAMETRI_INVALIZI', 'tuner')
        return slot

    def _tunerul_meu(self, slot, obligatoriu=True):
        with self.server.zavor:
            t = self.server.tunere.get(slot)
        if t is None or isinstance(t, str) or t.proprietar is not self:
            if obligatoriu:
                if self.server.gaseste_tuner(slot) is None:
                    raise EroareProtocol('TUNER_INEXISTENT', '')
                raise EroareProtocol('TUNER_NEIMPRUMUTAT', '')
            return None
        return t
