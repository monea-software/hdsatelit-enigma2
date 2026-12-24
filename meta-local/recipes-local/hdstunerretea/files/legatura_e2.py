# -*- coding: utf-8 -*-
"""Tot ce atinge enigma2 pentru pluginul HdsTunerRetea. Facut de Monea Software pentru HD Satelit.

Regula: API-ul enigma2 se cheama DOAR din firul principal. Serverul si tunerele ruleaza in fire proprii, deci
fiecare metoda de aici muta lucrul in firul principal (twisted `reactor.callFromThread`, sau un eTimer creat in
firul principal daca twisted lipseste) si asteapta rezultatul cu termen. Daca un rezultat vine dupa termen
(firul principal a fost ocupat), canalul luat se da inapoi imediat, ca sa nu ramana tunerul blocat.

Verificat in sursa enigma2 OpenATV 7.6 (contractul, sectiunea 7):
  - allocateRawChannel si getFrontend pot intoarce tuple: se ia ultimul element;
  - reserveDemux() leaga demuxul de frontend si intoarce numarul lui;
  - closeFrontend() opreste tonul si tensiunea si inchide dispozitivul; la urmatoarea alocare enigma2 il
    redeschide singur;
  - setData nu e accesibil din Python: memoria de motor se sterge cu un acord no_rotor_command_on_tune.
"""
from __future__ import absolute_import

import os
import platform
import threading
import time

from . import jurnal
from . import texte
from .protocol import EroareProtocol
from .unelte import citeste, monoton, pentru_enigma2, text_utf8

try:
    import queue as _queue
except ImportError:
    import Queue as _queue

ET = 'e2'
TERMEN_S = 10.0
# 20.09.2026: acelasi tipar ca CALE_FARA_MOTOR (server.py) / FARA_MOTOR (tuner.py, sectiunea 9.4 din
# CONTRACT-TUNER.md) -- fisier de proba, verificat live (nu in cache), NU in meniu. Motivul pentru care
# nu se foloseste doar bifa din config.plugins.hdstunerretea.permite_intreruperea: pe acest receptor de
# testare, o valoare scrisa manual in /etc/enigma2/settings (fara sa treaca prin salvarea reala a
# pluginului) dispare la urmatoarea pornire -- enigma2 rescrie fisierul de setari foarte devreme la
# pornire si pastreaza doar liniile pe care le cunoaste deja. Fisierul de mai jos ocoleste asta complet.
CALE_PERMITE_INTRERUPEREA = '/etc/enigma2/hdstunerretea/permite_intreruperea'


class FirPrincipal(object):
    """Muta chemari in firul principal enigma2. Se creeaza in firul principal."""

    def __init__(self):
        self.fir = threading.current_thread()
        self.reactor = None
        self._coada = _queue.Queue()
        self._timer = None
        self.oprit = False
        try:
            from twisted.internet import reactor
            self.reactor = reactor
        except Exception:
            self.reactor = None
        if self.reactor is None:
            from enigma import eTimer
            self._timer = eTimer()
            try:
                self._timer.callback.append(self._pompa)
            except AttributeError:
                self._legatura = self._timer.timeout.connect(self._pompa)
            self._timer.start(50, False)

    def in_principal(self):
        return threading.current_thread() is self.fir

    def _pompa(self):
        while True:
            try:
                f = self._coada.get_nowait()
            except _queue.Empty:
                return
            f()

    def cheama(self, functie, termen=TERMEN_S, la_abandon=None):
        if self.in_principal():
            return functie()
        if self.oprit:
            raise EroareProtocol('TIMP_DEPASIT', 'enigma2 se opreste')
        ev = threading.Event()
        cutie = {'abandonat': False}
        zavor = threading.Lock()

        def ruleaza():
            try:
                rez = functie()
                cutie['rez'] = rez
            except BaseException as e:
                cutie['exc'] = e
                rez = None
            with zavor:
                abandonat = cutie['abandonat']
                ev.set()
            if abandonat and la_abandon is not None and 'rez' in cutie:
                try:
                    la_abandon(cutie['rez'])
                except Exception:
                    jurnal.eroare(ET, 'dupa abandon')

        if self.reactor is not None:
            self.reactor.callFromThread(ruleaza)
        else:
            self._coada.put(ruleaza)
        if not ev.wait(termen):
            with zavor:
                if not ev.is_set():
                    cutie['abandonat'] = True
            if cutie['abandonat']:
                raise EroareProtocol('TIMP_DEPASIT', 'firul principal enigma2 nu a raspuns')
        if 'exc' in cutie:
            raise cutie['exc']
        return cutie.get('rez')

    def trimite(self, functie):
        """Pune functia in firul principal fara sa astepte (pentru curatenii care nu au voie sa blocheze)."""
        def ruleaza():
            try:
                functie()
            except Exception:
                jurnal.eroare(ET, 'chemare trimisa in firul principal')
        if self.in_principal():
            ruleaza()
        elif self.reactor is not None:
            self.reactor.callFromThread(ruleaza)
        else:
            self._coada.put(ruleaza)

    def opreste(self):
        self.oprit = True
        if self._timer is not None:
            try:
                self._timer.stop()
            except Exception:
                pass


def _ultimul(x):
    if isinstance(x, (tuple, list)):
        return x[-1] if x else None
    return x


class LegaturaE2(object):
    """Obiectul `e2` al serverului, pe receptorul adevarat."""

    def __init__(self, session, la_setare_schimbata=None):
        self.session = session
        self.fp = FirPrincipal()
        self._manere = {}
        self._cache = {}
        self._la_setare = la_setare_schimbata
        self._timere = []
        self._info = self._citeste_info()
        cfg = self.config()
        self._motor = bool(cfg.motor_din_retea.value)
        self._server = bool(cfg.server.value)
        try:
            cfg.motor_din_retea.addNotifier(self._motor_schimbat, initial_call=False)
            cfg.server.addNotifier(self._server_schimbat, initial_call=False)
        except Exception:
            jurnal.eroare(ET, 'addNotifier')

    # ---------------------------------------------------------------- setari
    @staticmethod
    def config():
        from Components.config import config, ConfigSubsection, ConfigYesNo
        if not hasattr(config.plugins, 'hdstunerretea'):
            config.plugins.hdstunerretea = ConfigSubsection()
            config.plugins.hdstunerretea.server = ConfigYesNo(default=True)
            config.plugins.hdstunerretea.motor_din_retea = ConfigYesNo(default=True)
            # 20.09.2026: bifa noua, acelasi tipar ca motor_din_retea (sectiunea 9 din CONTRACT-TUNER.md).
            # IMPLICIT DEZACTIVATA -- protejeaza vizionarea curenta a utilizatorului, ca pana acum (un
            # tuner ocupat cu "tv" ramane refuzat cu TUNER_OCUPAT). Se activeaza DOAR pe receptoare de
            # proba, prin configurarea receptorului insusi (nu prin schimbarea acestei valori implicite,
            # care ar afecta pe toata lumea). Vezi _cere_canal_principal() mai jos.
            config.plugins.hdstunerretea.permite_intreruperea = ConfigYesNo(default=False)
        return config.plugins.hdstunerretea

    def _motor_schimbat(self, element):
        self._motor = bool(element.value)
        if self._la_setare is not None:
            self._la_setare('motor_din_retea', self._motor)

    def _server_schimbat(self, element):
        self._server = bool(element.value)
        if self._la_setare is not None:
            self._la_setare('server', self._server)

    def motor_din_retea(self):
        return self._motor

    def server_pornit(self):
        return self._server

    # ---------------------------------------------------------------- informatii
    def _citeste_info(self):
        info = {'nume': text_utf8((citeste('/etc/hostname', 256) or b'').strip()) or 'enigma2',
                'marca': None, 'model': None, 'imagine': None, 'versiune_imagine': None,
                'python': platform.python_version()}
        try:
            from Components.SystemInfo import BoxInfo
            info['marca'] = BoxInfo.getItem('displaybrand') or BoxInfo.getItem('brand')
            info['model'] = BoxInfo.getItem('displaymodel') or BoxInfo.getItem('model')
            info['imagine'] = BoxInfo.getItem('distro')
            info['versiune_imagine'] = BoxInfo.getItem('imageversion')
        except Exception:
            try:
                import boxbranding
                info['marca'] = boxbranding.getMachineBrand()
                info['model'] = boxbranding.getMachineName()
                info['imagine'] = boxbranding.getImageDistro()
                info['versiune_imagine'] = boxbranding.getImageVersion()
            except Exception:
                pass
        for k in ('marca', 'model', 'imagine', 'versiune_imagine'):
            if info[k] is not None:
                info[k] = str(info[k])
        self._soc = ''
        try:
            from Components.SystemInfo import BoxInfo
            self._soc = str(BoxInfo.getItem('socfamily') or '')
        except Exception:
            pass
        if not self._soc:
            for linie in text_utf8(citeste('/usr/lib/enigma.info', 262144) or b'').splitlines():
                if linie.startswith('socfamily='):
                    self._soc = linie.split('=', 1)[1].strip().strip('\'"')
        return info

    # ---------------------------------------------------------------- calea TS prin portul 8001
    def hisilicon(self):
        """HiSilicon (ex. Viper 4K V20, socfamily hisi3798mv200): demuxul nu da TS altui cititor, se merge pe 8001."""
        return self._soc.lower().startswith('hisi')

    def adresa_8001(self):
        return ('127.0.0.1', 8001)

    def cai_lamedb(self):
        return ('/etc/enigma2/lamedb', '/etc/enigma2/lamedb5')

    def reincarca_servicii(self, asteapta=True):
        """eDVBDB.reloadServicelist() in firul principal (enigma2 nu e sigur pe mai multe fire)."""
        def reincarca():
            from enigma import eDVBDB
            eDVBDB.getInstance().reloadServicelist()
        if asteapta:
            self.fp.cheama(reincarca, termen=15.0)
        else:
            self.fp.trimite(reincarca)

    def info_receptor(self):
        return dict(self._info)

    def nim_sockets(self):
        return text_utf8(citeste('/proc/bus/nim_sockets', 262144) or b'')

    def _din_cache(self, cheie, secunde, functie):
        acum = monoton()
        el = self._cache.get(cheie)
        if el is not None and acum - el[0] < secunde:
            return el[1]
        rez = self.fp.cheama(functie)
        self._cache[cheie] = (acum, rez)
        return rez

    def tunere(self):
        return self._din_cache('tunere', 30.0, self._tunere_principal)

    def _tunere_principal(self):
        from Components.NimManager import nimmanager
        rez = []
        for nim in nimmanager.nim_slots:
            try:
                if getattr(nim, 'frontend_id', None) is None or nim.isEmpty():
                    continue
            except Exception:
                continue
            tip = None
            try:
                tip = nim.getType()
            except Exception:
                pass
            moduri = []
            multi = False
            try:
                multi = bool(nim.isMultiType())
                if multi:
                    lista = nim.getMultiTypeList()
                    moduri = [str(lista[k]) for k in sorted(lista)]
            except Exception:
                pass
            motor = False
            try:
                if nim.isCompatible('DVB-S'):
                    motor = len(nimmanager.getRotorSatListForNim(nim.slot)) > 0
            except Exception:
                pass
            # TRD1212A: pozitiile orbitale setate pe tuner (zecimi de grad, cum le are enigma2: 192 = 19,2E, 3245 = 35,5W (3600 minus gradele)),
            # ca un alt receptor sa stie daca tunerul poate primi un satelit (cautarea tunerelor din retea)
            sateliti = []
            try:
                if nim.isCompatible('DVB-S'):
                    for poz in nimmanager.getSatListForNim(nim.slot):
                        sateliti.append(int(poz[0]))
            except Exception:
                pass
            rez.append({'slot': nim.slot, 'tip': str(tip) if tip else None,
                        'nume': str(getattr(nim, 'description', '') or ''), 'adaptor': 0,
                        'frontend': int(nim.frontend_id), 'multi_tip': multi, 'moduri': moduri, 'motor': motor,
                        'sateliti': sateliti})
        return rez

    def stare_tunere(self):
        return self._din_cache('stare', 2.0, self._stare_principal)

    def _tuner_serviciu(self, serviciu):
        try:
            fi = serviciu.frontendInfo()
            date = fi and fi.getFrontendData()
            if date:
                return date.get('tuner_number')
        except Exception:
            pass
        return None

    def _stare_principal(self):
        ocupate = {}
        try:
            nav = self.session.nav
            for rec in nav.getRecordings():
                n = self._tuner_serviciu(rec)
                if n is not None:
                    ocupate[n] = 'inregistrare'
            n = self._tuner_serviciu(nav.getCurrentService())
            if n is not None and n not in ocupate:
                ocupate[n] = 'tv'
        except Exception:
            jurnal.eroare(ET, 'starea tunerelor')
        rez = {}
        for t in self._tunere_principal():
            s = t['slot']
            rez[s] = ('ocupat', ocupate[s]) if s in ocupate else ('liber', None)
        return rez

    def setari_tuner(self, slot):
        prefix = 'config.Nims.%d.' % slot
        brut = text_utf8(citeste('/etc/enigma2/settings', 4 * 1048576) or b'')
        linii = [l for l in brut.splitlines() if l.startswith(prefix)]

        def ultima():
            try:
                from Components.config import config
                return int(config.misc.lastrotorposition.value)
            except Exception:
                return None
        return linii, self.fp.cheama(ultima)

    def secunde_pana_la_inregistrare(self):
        def calcul():
            try:
                timere = self.session.nav.RecordTimer.timer_list
            except Exception:
                return None
            acum = time.time()
            cel_mai_aproape = None
            for t in timere:
                try:
                    if t.disabled or getattr(t, 'justplay', False) or t.state not in (0, 1):
                        continue
                    s = t.begin - acum
                    if cel_mai_aproape is None or s < cel_mai_aproape:
                        cel_mai_aproape = s
                except Exception:
                    continue
            return None if cel_mai_aproape is None else max(0, int(cel_mai_aproape))
        return self.fp.cheama(calcul)

    # ---------------------------------------------------------------- canalul brut
    def cere_canal(self, slot):
        return self.fp.cheama(lambda: self._cere_canal_principal(slot),
                              la_abandon=lambda rez: self._elibereaza_principal(rez.get('maner'), False)
                              if rez and rez.get('ok') else None)

    def _cere_canal_principal(self, slot):
        from enigma import eDVBResourceManager
        try:
            from enigma import eDVBSatelliteEquipmentControl
            if eDVBSatelliteEquipmentControl.getInstance().isRotorMoving():
                return {'ok': False, 'eroare': 'TUNER_OCUPAT', 'detalii': {'ocupat_de': 'motor_in_miscare'}}
        except Exception:
            pass
        self._cache.pop('stare', None)
        canal = _ultimul(eDVBResourceManager.getInstance().allocateRawChannel(slot))
        if not canal:
            stare = self._stare_principal().get(slot, ('necunoscut', None))
            ocupat_de = stare[1] or 'necunoscut'
            # 20.09.2026: doar cand tunerul e ocupat cu vizionare LIVE (nu 'inregistrare', niciodata
            # atinsa) SI (bifa "permite_intreruperea" din setari SAU fisierul de proba de mai sus)
            # -- oprim vizionarea curenta (echivalent cu schimbarea canalului de la telecomanda pe
            # acest receptor) si reincercam o singura data. Pentru utilizatori normali, cu bifa
            # neatinsa si fara fisierul de proba, comportamentul ramane EXACT ca inainte (refuz curat
            # TUNER_OCUPAT).
            permis = bool(self.config().permite_intreruperea.value) or os.path.exists(CALE_PERMITE_INTRERUPEREA)
            if ocupat_de == 'tv' and permis:
                try:
                    self.session.nav.stopService()
                except Exception:
                    jurnal.eroare(ET, 'oprire vizionare pentru "permite_intreruperea"')
                else:
                    self._cache.pop('stare', None)
                    canal = _ultimul(eDVBResourceManager.getInstance().allocateRawChannel(slot))
            if not canal:
                return {'ok': False, 'eroare': 'TUNER_OCUPAT', 'detalii': {'ocupat_de': ocupat_de}}
        fe = _ultimul(canal.getFrontend())
        if not fe:
            canal = None
            return {'ok': False, 'eroare': 'TUNER_OCUPAT', 'detalii': {'ocupat_de': 'necunoscut'}}
        try:
            demux = _ultimul(canal.reserveDemux())
            demux = int(demux)
        except Exception:
            demux = -1
        if demux < 0:
            fe = canal = None
            return {'ok': False, 'eroare': 'EROARE_FRONTEND', 'detalii': {'pas': 'reserveDemux', 'errno': None}}
        try:
            rez = fe.closeFrontend()
        except Exception:
            rez = -1
        if rez is not None and rez < 0:
            fe = canal = None
            return {'ok': False, 'eroare': 'EROARE_FRONTEND', 'detalii': {'pas': 'closeFrontend', 'errno': None}}
        from Components.NimManager import nimmanager
        try:
            frontend = int(nimmanager.nim_slots[slot].frontend_id)
        except Exception:
            frontend = slot
        maner = {'slot': slot, 'canal': canal, 'fe': fe}
        self._manere[id(maner)] = maner
        jurnal.noteaza(ET, 'canal brut pe tunerul %d: frontend %d, demux %d' % (slot, frontend, demux))
        return {'ok': True, 'adaptor': 0, 'frontend': frontend, 'demux': demux, 'maner': maner}

    def elibereaza_canal(self, maner, curatare_motor):
        self.fp.cheama(lambda: self._elibereaza_principal(maner, curatare_motor))

    def _elibereaza_principal(self, maner, curatare_motor):
        if not maner:
            return
        self._manere.pop(id(maner), None)
        slot = maner.get('slot')
        maner['fe'] = None
        maner['canal'] = None
        self._cache.pop('stare', None)
        jurnal.noteaza(ET, 'canal brut lasat pe tunerul %s' % slot)
        if curatare_motor and not self.fp.oprit:
            self._programeaza(500, lambda: self._acord_curatare(slot))

    def _programeaza(self, ms, functie):
        from enigma import eTimer
        t = eTimer()

        def gata():
            try:
                self._timere.remove(el)
            except ValueError:
                pass
            try:
                functie()
            except Exception:
                jurnal.eroare(ET, 'temporizator')
        el = [t, None]
        try:
            t.callback.append(gata)
        except AttributeError:
            el[1] = t.timeout.connect(gata)
        self._timere.append(el)
        t.start(ms, True)

    def _acord_curatare(self, slot):
        """9.5: acord fara comanda de motor, ca enigma2 sa-si stearga memoria pozitiei."""
        from enigma import eDVBFrontendParameters, eDVBFrontendParametersSatellite, eDVBResourceManager
        from Components.NimManager import nimmanager
        try:
            sateliti = nimmanager.getSatListForNim(slot)
            if not sateliti:
                return
            poz = sateliti[0][0]
            tp = nimmanager.getTransponders(poz)[0]
        except Exception:
            jurnal.noteaza(ET, 'acordul de curatare: niciun transponder pentru tunerul %d' % slot)
            return
        canal = _ultimul(eDVBResourceManager.getInstance().allocateRawChannel(slot))
        if not canal:
            jurnal.noteaza(ET, 'acordul de curatare: tunerul %d e ocupat, enigma2 il foloseste deja' % slot)
            return
        fe = _ultimul(canal.getFrontend())
        if not fe:
            return
        s = eDVBFrontendParametersSatellite()
        campuri = (('frequency', 1), ('symbol_rate', 2), ('polarisation', 3), ('fec', 4), ('system', 5),
                   ('modulation', 6), ('inversion', 7), ('rolloff', 8), ('pilot', 9), ('is_id', 10),
                   ('pls_mode', 11), ('pls_code', 12))
        for nume, i in campuri:
            try:
                setattr(s, nume, tp[i])
            except Exception:
                pass
        s.orbital_position = poz
        try:
            s.no_rotor_command_on_tune = True
        except Exception:
            pass
        fp = eDVBFrontendParameters()
        # In OpenATV 7.6 (lib/dvb/frontend.cpp:346) al doilea argument E no_rotor_command_on_tune si suprascrie
        # campul; il punem si pe structura, pentru imaginile care l-ar citi de acolo.
        fp.setDVBS(s, True)
        fe.tune(fp)
        maner = {'canal': canal, 'fe': fe}
        self._manere[id(maner)] = maner
        jurnal.noteaza(ET, 'acord de curatare pe tunerul %d, pozitia %d' % (slot, poz))

        def lasa():
            self._manere.pop(id(maner), None)
            maner['fe'] = maner['canal'] = None
        self._programeaza(1500, lasa)

    # ---------------------------------------------------------------- ecran
    def popup(self, cheie, argumente, secunde, id_popup=None):
        def arata():
            from Tools.Notifications import AddPopup
            from Screens.MessageBox import MessageBox
            text = pentru_enigma2(texte.text(cheie, argumente))
            if id_popup:
                AddPopup(text, MessageBox.TYPE_INFO, int(secunde), id_popup)
            else:
                AddPopup(text, MessageBox.TYPE_INFO, int(secunde), 'hdstunerretea_%s' % cheie)
        try:
            self.fp.cheama(arata, termen=3.0)
        except Exception:
            jurnal.eroare(ET, 'popup %s' % cheie)

    def sterge_popup(self, id_popup):
        def sterge():
            from Tools.Notifications import RemovePopup
            RemovePopup(id_popup)
        try:
            self.fp.cheama(sterge, termen=3.0)
        except Exception:
            pass

    def opreste(self):
        self.fp.opreste()


def exista_dosarul_datelor(dosar='/etc/enigma2/hdstunerretea'):
    try:
        if not os.path.isdir(dosar):
            os.makedirs(dosar, 0o700)
        return True
    except OSError:
        return False
