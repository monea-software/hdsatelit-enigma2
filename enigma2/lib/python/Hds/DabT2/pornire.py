# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Zap startup: tuner and relay work only as long as one of our services is listened to / watched.
Made by hdsatelit.com.

Link with enigma2 (Navigation.py, zap and recording extension points): playService:
  pnav.stopService() -> streamrelay -> serviceHook -> Navigation.playServiceExtensions -> pnav.playService The extension
  receives (nav, playref, event, infobar) and returns (playref, asynchronous).
  - our service, unprepared: we start the tuning and relay and return (playref, True); enigma2 does NOT start the
    player anymore. When the relay has data, we call nav.playService(ref, forceRestart=True); the second time
    the extension sees "prepared" and returns (playref, False), and the player starts on a relay that responds.
    Without this, the service's http source (eHdsFluxHttp in the image, base source on other images, souphttpsrc at 4097)
    would connect to a closed port and the service would crash.
  - foreign service: we stop the relay and release the tuner SYNCHRONOUSLY, before enigma2 allocates the tuner for it.
  recordService: Navigation.recordServiceExtensions runs before pnav.recordService. For a real recording (simulate=False)
  we yield the tuner there, otherwise the allocation would fail. grupFaraTuner
  (0.7.7, only in image): for a group of alternatives without any free alternative, Navigation does not reach the extensions
  above; extensie_grup performs the same yielding on the group's alternatives (placed at the beginning of the list).

Images without Navigation.playServiceExtensions (many older images): it works on service events. At evEnd of one of our services, everything is released, synchronously (evEnd
comes from stopService, before the new service requests the tuner); at evStart on one of our references,
the tuning and relay are prepared, then the player restarts when the relay has data. Safety net for stops
without zap (stop, standby, another plugin that exits the extension loop first): an eTimer at 2 s, active only while
we hold something, checks the running reference; 10 s on something else = we stop everything.

THREAD (repair after a crash with zap requested from another thread): the extensions above can be called by enigma2 from any thread
that called Navigation.playService (bridge 1.12 did it from the twisted thread). From a thread other than the main one,
NOTHING from enigma2 is touched, nor the controller state: the zap extension returns (playref, True) if the service is
ours or if we hold something, and all work moves to the main thread via thread.schedule; there the zap is redone with
nav.playService(forceRestart=True), which calls the extension again, this time in the correct thread. A foreign
service started from another thread while we held the tuner can wait a moment (the tuner is released only in the
main thread). Disk writes (lamedb, bouquets, services) and frontend reads are done in background threads; in the main
thread remain enigma2 calls (reloadServicelist, reloadBouquets, windows), which cannot leave there.

PORT 8001 (T2-MI and ETI, repair from 0.1.3): on Viper 4K V20 each 8001 session loses ~4 MB vmalloc in the driver
and after ~45 sessions the video decoder does not start until a full reboot. Therefore:
  - zap between channels of the same feed: the relay (and its 8001 session) remains on, the player moves to another SID;
  - a NEW session starts only after the user stays INTARZIERE_8001_MS on the channel (CH+ held down does not open
    sessions for every channel passed); until then the old relay remains "held";
  - when leaving our channels for something that does not require the tuner (stop, standby, file, network stream, another channel on
    the same transponder) the relay is still held TINERE_8001_S; a return during this time does not open a new session. Towards a
    channel that requires the tuner (different transponder) everything is released synchronously, as before;
  - no data: the relay reconnects itself to 8001 (with session limit); the plugin no longer restarts the relay, just
    gives up after FARA_DATE_8001_S. A hung relay (does not respond to /status) is restarted as before.

LEAVING 8001 FOR A CHANNEL THAT REQUIRES A TUNER (repair from 0.1.4: a satellite channel started after T2 remained
without tuner for 200 s, the second zap worked): the relay and t2mi_decap stop synchronously in the zap extension, but the
8001 end of the streamserver closes only when the enigma2 main loop processes the socket closure, i.e., after playService
has already allocated (unsuccessfully) the tuner for the new service. Therefore:
  - if the streamserver still has a client on our carrier (eStreamServer.getConnectedClients, otherwise port 8001 connections
    from /proc/net/tcp), the extension returns (playref, True) and a eTimer at ELIBERARE_PAS_MS checks, without waiting
    in the main thread, when the client has left (two consecutive reads), at most ELIBERARE_MAX_S; then
    nav.playService(forceRestart=True) starts the channel (the second pass through the extension holds nothing);
  - net, on all images (and on those without zap extensions): at VERIFICARE_TUNER_S after leaving, if the current service
    is still the chosen one, it looks at the tuner and the image. While the antenna is still rotating (isRotorMoving), the
    check is postponed by VERIFICARE_PAS_S, at most until VERIFICARE_MAX_S from leaving: image and lock are naturally missing
    during rotation. Without tuner (frontendInfo without tuner_number), or with tuner but without image on a TV channel
    (video PID known, decoder without image size), stopService + playService is given ONCE, with log. If even after that
    the channel has no tuner, the service stops (Navigation forgets it, so OK on the same channel in the list or a zap from
    web starts it) and the message appears, with the channel name above. With tuner but still without image nothing else is
    done: the black screen (Components/HdsEcranNegru) says why (encrypted, no signal). Nothing when leaving towards
    another of our feeds, towards a network stream, or towards another channel on the same transponder.
  - after "Search for channels from stream", the status of the previous channel restoration (restoration: waiting, started, fara_imagine,
    not started) is read by the web page /dabt2, with the same text as on the TV.
"""
import json
import hashlib
import os
import signal
import errno
import sys
import threading
import time

from . import buchete, compat, coordonator, fir, fundal, jurnal, marcaj, proces, receptie, sesiuni8001, tuner
from . import profil as profil_mod
from .limba import _, text_lamedb

STAT_T2 = '/tmp/hdst2mi-stat.json'      # T2 binary statistics (t2/motor/releu_t2.py STAT_BINAR, t2mi_decap -j)


def text_flux_criptat(feed):
    nume = (feed or {}).get('nume') or (feed or {}).get('id') or ''
    if str((feed or {}).get('acces') or '').upper() == 'BISS':
        try:
            from Components.HdsModuleAcces import nota_varianta_oscam
        except ImportError:  # The standalone plugin has no receiver module manager.
            pass
        else:
            nota = nota_varianta_oscam(_)
            if nota:
                return _('Fluxul %s ajunge încă criptat.') % nume + ' ' + nota
        return _('Fluxul %s ajunge încă criptat. Verifică modulul de acces și datele BISS locale.') % nume
    return _('Fluxul %s ajunge încă criptat. Verifică modulul de acces și datele lui locale.') % nume


def flux_criptat(cale=STAT_T2, prag=1):
    """Check for scrambled payload since the last clear one, before first output."""
    try:
        with open(cale) as f:
            st = json.load(f)
    except (IOError, OSError, ValueError):
        return False
    try:
        # Older binaries only report the total. A current count of zero is meaningful.
        curent = st.get('criptate_curent', st.get('criptate'))
        return int(curent or 0) >= max(1, prag) and int(st.get('iesite') or 0) == 0
    except (TypeError, ValueError, AttributeError):
        return False


# At learning, an encrypted stream is left after so many encrypted packets without any packet output and after at least
# so many seconds from relay start, not after the 40 seconds of the deadline. Measured on 30W: when the access
# module decodes the stream, encrypted remain 300-800 and the decrypted packets come out after 3-10 s; a stream that no one
# decodes comes through 8001 with about 135 packets per second (1 MB in 40 s), so 1500 encrypted packets = about 11 s.
CRIPTATE_SIGUR = 1500
CRIPTAT_DUPA_S = 12

# Durations and deadlines run on the monotonic clock (compat.monotonic): it does not jump when the system time is set from
# the network after boot. time.time() remains only for the true time (disk marker, receptie.json, restoration from /dabt2).
_monoton = compat.monoton

PAS_ASTEPTARE_MS = 100
# OPT1412A: the first PAS_RAPID_S from relay start are queried at PAS_RAPID_MS (relay usually responds in the first
# second), then at PAS_ASTEPTARE_MS. NEU1212A (merging 0.8.1): BTS1212G has already lowered the usual step to 100 ms
# (binary relay kept between feeds), so the fast step remains 100 ms, not 150 (it wouldn't be faster than the usual one).
PAS_RAPID_MS = 100
PAS_RAPID_S = 3.0
TERMEN_RELEU_S = 40
PAZA_MS = 2000
ABATERI_MAX = 5              # 10 s on another service = we stop
REINCERCARI_DATE = 3
LINISTE_RESETARE_S = 60
PRIMELE_DATE_S = 90         # T2: how long we wait for the first bytes (tuning and rotation are done by the streamserver)
ID_POPUP = 'hdsdabt2'
TINERE_8001_S = 20          # the relay and 8001 session are held this long after leaving our channels
INTARZIERE_8001_MS = 1500   # a new 8001 session starts only after this much time on channel
# OPT1412A (forum 531 #8859, DM920: "on another frequency the T2-MI channel opens late"): the 1500 ms protects the
# HiSilicon driver, where each 8001 session loses 4 MB vmalloc (sesiuni8001, Viper 4K V20); on other boards (Broadcom,
# Dreambox) the loss does not exist, so the delay lasts only as long as the CH+ key presses (key repetition comes
# at 100-300 ms) and no longer delays every switch to another frequency by a whole second
INTARZIERE_8001_FARA_HISI_MS = 500
_intarziere_8001 = []


def intarziere_8001_ms():
    """INTARZIERE_8001_MS on HiSilicon (sesiuni8001.hisilicon), INTARZIERE_8001_FARA_HISI_MS on the others; read once."""
    if not _intarziere_8001:
        _intarziere_8001.append(INTARZIERE_8001_MS if sesiuni8001.hisilicon() else INTARZIERE_8001_FARA_HISI_MS)
    return _intarziere_8001[0]


FARA_DATE_8001_S = 45       # 8001: no bytes for this long (relay alive, reconnecting itself) -> give up
PAZA_STARE_S = 5            # /status at most once every 5 s
INACTIV_RELEU_S = 30        # the relay holds the source for this long without clients (covers the holding)
ELIBERARE_PAS_MS = 100      # leaving 8001: how often it is queried if the streamserver has released the carrier
ELIBERARE_MAX_S = 3.0       # ... and at most for how long, then the channel starts anyway (the net below resumes it)
ELIBERARE_FARA_API_S = 0.5  # neither eStreamServer, nor /proc/net/tcp: a fixed pause, just enough to run the main loop
VERIFICARE_TUNER_S = 9      # after leaving 8001: does the new service have a tuner and image? if not, a zap again
VERIFICARE_PAS_S = 3        # The antenna is still rotating, verification is delayed by this amount...
VERIFICARE_MAX_S = 60       # ... but at most that much from leaving
# T2: the player starts when the relay responds, before data (antenna might be rotating). enigma2 searches the
# stream's PAT table at most PAT_TERMEN_S (eDVBPATSpec, lib/dvb/specs.h), then gives up. At RELUARE_DUPA_S from
# player start, with data flowing, the service without the program table (sPMTPID) is started once again
PAT_TERMEN_S = 20
RELUARE_DUPA_S = PAT_TERMEN_S + 2
REFUZURI_8001_MAX = 2       # 8001 sessions refused in a row (tuner busy) while no byte has arrived = immediate message T2
# on board: the relay drops the player when its queue exceeds 2 MB (t2mi_decap.c COADA_CLIENT, ~0.6 s at 27 Mbit/s), i.e., when
# the player is no longer reading (AS546: playback blocked in driver after a sound track change in the first second). The
# player then starts again immediately on the same reference (the relay and 8001 session remain: the binary holds them for 30
# s without clients), not after FARA_DATE_8001_S and minute-long retries. At most REPORNIRI_ARUNCARE_MAX in
# REPORNIRI_ARUNCARE_S, so that a player that crashes repeatedly is not started indefinitely (then the previous path remains).
REPORNIRI_ARUNCARE_MAX = 3
REPORNIRI_ARUNCARE_S = 180
# Resuming after a true failure on 8001 (antenna stopped and data still not arriving): the relay stops and the tuner is
# released as before, but the channel left on the screen starts again by itself after an increasing pause, as long as the
# user does not change the channel (previously the channel remained black for hours, without any attempt). The pauses are in
# minutes: each new 8001 session costs 4 MB in the HiSilicon driver (sesiuni8001); when the watchdog of that memory requests a receiver
# reboot (sesiuni8001.stare), nothing is resumed anymore.
RELUARE_PAUZE_S = (60, 120, 300, 600, 1800)


def _sub_zavor(functie, *argumente):
    """Background writes (servicii.json, bouquet, lamedb) one by one. The lock resides in the common coordinator: lamedb
    is written by both plugins, and each has its own copy of modules."""
    coord = coordonator.obtine()
    zavor = getattr(coord, 'zavor_disc', None)
    if zavor is None:
        zavor = coord.zavor_disc = threading.Lock()
    with zavor:
        return functie(*argumente)


_purtatori_pregatiti = {}


def _semn_lamedb(lamedb):
    rez = []
    for cale in (lamedb.CALE4, lamedb.CALE5):
        try:
            s = os.stat(cale)
            rez.append((cale, s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns))
        except OSError as e:
            if e.errno == errno.ENOENT and cale == lamedb.CALE5:
                rez.append((cale, None))
                continue
            return None
    return tuple(rez)


def _amprenta_purtator(date):
    return hashlib.sha256(json.dumps(date, sort_keys=True).encode('utf-8')).digest()


def _purtator_si_lamedb(lista, tp, feed, active, tip):
    """Prepare carriers under the disk lock. Native reload stays on the main thread."""
    from . import lamedb
    # Hash the shared catalog once, regardless of how many feeds it prepares.
    context = _amprenta_purtator((lista, sorted(active) if active is not None else None, tip))
    cheie = (context, _amprenta_purtator((tp, feed)))
    semn = _semn_lamedb(lamedb)
    memorat = _purtatori_pregatiti.get(cheie)
    if semn is not None and memorat is not None and memorat[0] == semn:
        # A cancelled callback can leave a native reload pending.
        # A repair belongs to the original write, never to the cached carrier.
        rezultat = dict(memorat[2], schimbat=bool(lamedb._de_scos))
        rezultat.pop('reparat', None)
        return dict(memorat[1]), rezultat
    purtator = lamedb.purtator_pentru(lista, tp, feed)
    if purtator is None:
        return None, None
    pregatiti = []
    rez = lamedb.actualizeaza(lista, None, None, False, active, tip, pregatiti=pregatiti)
    if isinstance(rez, dict) and not rez.get('eroare'):
        dupa = _semn_lamedb(lamedb)
        if dupa is not None and (semn == dupa or rez.get('schimbat')):
            # One update already resolved all active carriers. Store only their
            # small records, never the parsed service database or the catalog.
            if len(_purtatori_pregatiti) + len(pregatiti) + 1 > 64:
                _purtatori_pregatiti.clear()
            rezultat = dict(rez)
            for tp_activ, f, x in pregatiti[:63]:
                k = (context, _amprenta_purtator((tp_activ, f)))
                _purtatori_pregatiti[k] = (dupa, dict(x), rezultat)
            _purtatori_pregatiti[cheie] = (dupa, dict(purtator), rezultat)
    return purtator, rez


def _purtator_in_jurnal(x):
    """For the log row when no data arrives on 8001: what carrier the relay requested and what data PID it remembers in
    lamedb (our c:18, another automaton's, or the T2-MI PID as video). The program in the 8001 server log is the one from the
    PMT (getStreamingData) and does not show the PIDs from lamedb; the recording puts them in the filter (RECORD: PID
    remembered, hds-interfata.log)."""
    try:
        fel = ('al altui automat, tipul %X' % x['tip'] if x.get('strain') else
               'al nostru, c:18' if x.get('real') else 'al nostru, HDSatelit T2-MI')
        return ' | purtator %s (%s), PID de date %d (0x%x)' % (x['ref'], fel, x['pid'], x['pid'])
    except Exception:
        return ''


def _ref_text(ref):
    try:
        return ref.toString()
    except Exception:
        return str(ref) if ref is not None else ''


def _ref_dupa_text(vechi, text):
    """New reference from text, of the same type as the one received: eServiceReference in enigma2 (name comes from
    text, like toString), the text itself when a text was received or enigma is missing (tests on PC)."""
    if compat.e_text(vechi):
        return text
    try:
        from enigma import eServiceReference
    except ImportError:
        return text
    return eServiceReference(text)


def aceeasi_ref(a, b):
    """Two references (string or eServiceReference) of the same service? By key, not by text: no name, no ':' at the end,
    %3A = %3a, uppercase = lowercase (otherwise a zap in the same feed was treated as departure). None or empty
    is equal only to None or empty."""
    ta, tb = _ref_text(a) if a is not None else '', _ref_text(b) if b is not None else ''
    if not ta.strip() or not tb.strip():
        return not ta.strip() and not tb.strip()
    return buchete.cheie_ref(ta).rstrip(':').lower() == buchete.cheie_ref(tb).rstrip(':').lower()


def _hex(v):
    try:
        return int(v, 16)
    except (TypeError, ValueError):
        return None


def cere_tunerul(text, ref_purtator):
    """Does the `text` service need the satellite tuner (other than our carrier's transponder)? No: nothing
    (stop), file or network stream (path in reference / URL), type other than 1 (4097, 5001, 5002), or the same
    transponder as the carrier (TSID, ONID, namespace equal: streamserver shares the channel). Yes, otherwise
    (including when the reference cannot be read): in case of doubt, the tuner is given. Pure function."""
    t = str(text or '')
    if not t.strip():
        return False
    if '%3a//' in t.lower() or '://' in t:
        from . import straine
        # A local decapsulator can request another carrier via 8001. We yield the tuner.
        return straine.adresa_decapsulator(t) is not None
    parti = t.split(':')
    if len(parti) < 10:
        return True
    tip = _hex(parti[0]) if parti[0].isdigit() else None
    if tip is None:
        return True
    if int(parti[0]) != 1:
        return False
    if len(parti) > 10 and parti[10].strip().startswith('/'):
        return False                           # recording from disk
    p = str(ref_purtator or '').split(':')
    if len(p) < 7:
        return True
    acelasi = all(_hex(parti[i]) is not None and _hex(parti[i]) == _hex(p[i]) for i in (4, 5, 6))
    return not acelasi


def _fel_tuner(text):
    """Tuner type for a DVB reference, by namespace: 'terrestrial' (EEEE....), 'cable' (FFFF....), otherwise 'sat'; None
    if the reference cannot be read (like familie() from Components/HdsTransmisie.py). Pure function."""
    p = str(text or '').split(':')
    ns = _hex(p[6]) if len(p) > 6 else None
    if ns is None:
        return None
    poz = (ns >> 16) & 0xFFFF
    return 'teren' if poz == 0xEEEE else 'cablu' if poz == 0xFFFF else 'sat'


def _sesiuni_server_local(ref):
    """HDSatelit image: local 8001 server sessions (server8001.py, same process) that still hold or can take the
    tuner for the `ref` carrier. None outside the image (module missing) or with the server stopped."""
    try:
        from . import server8001
    except ImportError:
        return None
    try:
        return server8001.sesiuni_deschise(ref)
    except Exception:
        return None


def _nume_serviciu(ref):
    """Display name of a service (enigma2 list, then the name from the reference), without DVB name highlighting
    characters. '' if not found."""
    nume = ''
    try:
        from enigma import eServiceCenter
        info = eServiceCenter.getInstance().info(ref)
        nume = info.getName(ref) if info is not None else ''
    except Exception:
        nume = ''
    if not nume:
        text = _ref_text(ref)
        nume = text.split(':', 10)[10].split(':', 1)[-1] if text.count(':') > 10 else ''
    if isinstance(nume, bytes):
        nume = nume.decode('utf-8', 'replace')
    return compat.text_nativ(u''.join(c for c in nume if c not in u'\x86\x87').strip())


def _inchide_popup_acord():
    """Channel startup error window (Screens/InfoBarGenerics.py, id ZapError)."""
    try:
        from Tools.Notifications import RemovePopup
        RemovePopup('ZapError')
    except Exception:
        pass


class Controlor(object):

    def __init__(self, profil, cale_plugin):
        self.profil = profil
        self.nume = profil.nume
        self.et = profil.eticheta
        self.cale_plugin = cale_plugin
        self.sesiune = None
        self.coord = coordonator.obtine()
        self.tuner = tuner.Tuner(self.et)
        self.releu = proces.Supraveghetor(self.et, self._releu_repornit, self._releu_renunta)
        self.fundal = fundal.Fundal(self.et)
        self.fundal_disc = fundal.Fundal(self.et + '-disc')   # disk writes; does not stop on zap
        self.fundal_rece = fundal.Fundal(self.et + '-rece')   # inventory can be cancelled without losing writes
        self.zapuri_din_alt_fir = 0
        self.stare = 'oprit'          # stopped / preparing / playing
        self.mod = None               # zap / learn
        self.feed = None
        self.tp = None
        self.ref_asteptat = None
        self._playref = None
        self._releu_gata = False
        self._termen = 0
        self._timer_asteptare = None
        self._timer_paza = None
        self._paza_abateri = 0
        self._la_invatat = None
        self._scriere_invatare = None
        self._ref_inainte = None
        self._invata_prin_8001 = False   # current learning goes through 8001 (resumption waits for release)
        self._lista = None
        self._lista_semn = None
        self.ultima_stare_releu = {}
        self.mesaj = None
        self.eroare_lamedb = ''
        self.reparatie_invatare = ''
        self.zapuri = 0
        self._extensii = False
        self._servicii_cerute = False
        self._asteapta_prime_date_pana = 0.0
        self.rotire = False
        self._in_repornire = False
        self._ultimii_octeti = None
        self._date_la = 0.0
        self._ultimele_utile = None   # counter of data actually exiting the relay (T2 bytes out, DAB frames)
        self._utile_de_la = 0.0
        self._utile_la = 0.0
        self._reincercari_date = 0
        self._flux_de_la = 0.0
        self._protectie = None
        self._ultimul_strain = None
        self._marcaj_la = None
        self._timer_protectie = None
        self._boot = None
        self._marcaj_verificat = True
        self._prima_alegere = False
        self._zap_rece = None
        self._inventar = None
        self._releu_dupa_inventar = None
        self._epoca_rece = 0
        self._receptie_la = 0.0
        self._receptie_scrisa = False
        self._servicii_cache = {}
        self._ref_purtator = None
        self._cerere_purtator = None
        self._purtator_jurnal = ''    # carrier type and data PID remembered, for the "give up" row in the log
        self._amanat = None           # (feed, tp, playref, text): zap on a new 8001 feed, started after delay
        self._timer_amanat = None
        self._timer_tinere = None
        self._tinut_pana = 0.0
        self._stare_la = 0.0
        self.amanari = 0              # how many zaps on a new 8001 feed went through delay (probes, log)
        self.tineri = 0
        self._eliberare = None        # foreign zap postponed until streamserver releases the carrier (dict)
        self._timer_eliberare = None
        self._verificare = None       # after leaving 8001: does the new service have a tuner? (dict)
        self._timer_verificare = None
        self.zapuri_dupa_eliberare = 0
        self.rezapuri = 0             # zaps re-issued on a service left without a tuner (probes, log)
        self._player_la = 0.0         # when the player started on one of our services (T2: resumption after late data)
        self._reluat_dupa_date = False
        self.reluari_dupa_date = 0    # probes, log
        self._aruncati_vazuti = None  # clienti_aruncati from /status at the last guard, counted from the current player start
        self._aruncati_player_la = None
        self._reporniri_aruncare = []  # when the player was started again after a drop (at most REPORNIRI_ARUNCARE_MAX)
        self.reporniri_dupa_aruncare = 0  # probes, log
        self._fara_imagine_notat = False  # the "no image" row of the current player startup is written
        self._a_curs = False          # at least one byte has arrived from the relay since the station started
        self._nota_pornire = False    # the "Starting ..." note stays on screen until the first data (T2)
        self.repunere = None          # after "Searching for stations in stream": the previous channel (for /dabt2), see _noteaza_repunerea
        self._semnal_purtator = None  # 8001: carrier frontend signal, read in background (receptie.json)
        self._semnal_la = 0.0
        self._frontend_purtator = None  # (transponder key, slot, frontend path)
        self._fundal_semnal = None
        self._reluare = None          # after a true failure on 8001: {feed, tp, playref, text, pauza_s} (resumed channel)
        self._timer_reluare = None
        self._reluari = 0             # consecutive retries without data (next pause); 0 after true data
        self.reluari_facute = 0       # probes, log
        # timer link handlers, by name (compat.conecteaza_timer). With object-signals, the link lives only as long
        # as the handler is held; timers remain simple eTimer in _timer_* attributes.
        self._legaturi = {}
        self._abonamente_web = []     # hold the relay for browsers; do not start the TV player

    def _leaga(self, nume, timer, functie):
        """Binds the function to the timer and keeps the handle under `nume` (a new timer with the same name replaces it)."""
        vechi = self._legaturi.pop(nume, None)
        compat.deconecteaza(vechi)
        self._legaturi[nume] = compat.conecteaza_timer(timer, functie)

    # ------------------------------------------------------------ installation in enigma2
    def instaleaza(self, sesiune):
        fir.marcheaza_principal()
        fir.porneste_plasa()
        controlori = getattr(self.coord, 'controlori', {})
        vechi = controlori.get(self.nume)
        protectie = getattr(vechi, '_protectie', None) or self._protectie
        if protectie is not None and protectie.get('pana', 0) <= marcaj.compat.monoton():
            protectie = None
        if vechi is not None and vechi is not self:
            vechi.dezinstaleaza()
        self._epoca_rece += 1
        self.fundal_rece.opreste()
        self.sesiune = sesiune
        self.coord.inregistreaza_controlor(self.nume, self)
        self._prima_alegere = True
        self._protectie = protectie
        self._zap_rece = None
        self._releu_dupa_inventar = None
        try:
            self._pregateste_marcajul()
        except Exception:
            jurnal.eroare(self.et, 'marcajul de pornire la sesiune')
        self._inventar = self.fundal_rece.lanseaza_pasi(self._curata_orfani(self._epoca_rece), self._inventar_gata)
        zap = self._eticheta(lambda nav, playref, *rest: self.extensie_zap(nav, playref, *rest))
        inreg = self._eticheta(lambda nav, ref, *rest: self.extensie_inregistrare(nav, ref, *rest))
        ev = self._eticheta(lambda e: self._eveniment(e))
        try:
            from Navigation import Navigation
            self._pune_in_lista(Navigation.playServiceExtensions, zap)
            self._pune_in_lista(Navigation.recordServiceExtensions, inreg)
            self._extensii = True
            jurnal.noteaza(self.et, 'extensiile de zap si inregistrare puse')
        except Exception:
            jurnal.noteaza(self.et, 'imaginea nu are extensii de zap; merge doar paza la 5 s')
        try:
            self._pune_in_lista(sesiune.nav.event, ev)
        except Exception:
            jurnal.eroare(self.et, 'nav.event')
        # 0.7.7, alternative groups (Navigation.grupFaraTuner, only in image): at the beginning of the list, because the
        # relay gives its tuner to the chosen channel anyway and to any recording (extensie_zap, extensie_inregistrare)
        try:
            from Navigation import Navigation
            lista = getattr(Navigation, 'grupFaraTuner', None)
            if isinstance(lista, list):
                grupul = self._eticheta(lambda nav, grup, liber, inregistrare=False, *rest:
                                        self.extensie_grup(nav, grup, liber, inregistrare))
                self._pune_in_lista(lista, grupul, la_inceput=True)
        except Exception:
            jurnal.eroare(self.et, 'extensia grupului de alternative')

    def _eticheta(self, functie):
        """Functions placed in enigma2 lists carry the plugin name, so a reload removes the old one."""
        functie._hds_nume = self.nume
        return functie

    def _pune_in_lista(self, lista, functie, la_inceput=False):
        for f in list(lista):
            if getattr(f, '_hds_nume', None) == self.nume:
                lista.remove(f)
        if la_inceput:
            lista.insert(0, functie)
        else:
            lista.append(functie)

    def dezinstaleaza(self):
        self._epoca_rece += 1
        self.fundal_rece.opreste()
        oprire_disc = getattr(self.fundal_disc, 'opreste', None)
        if oprire_disc is not None:
            oprire_disc()
        self._inventar = None
        self._zap_rece = None
        self._releu_dupa_inventar = None
        self.opreste('dezinstalare')
        self._anuleaza_reluarea()
        self._anuleaza_eliberarea()
        self._anuleaza_verificarea()
        try:
            from Navigation import Navigation
            liste_ = [Navigation.playServiceExtensions, Navigation.recordServiceExtensions]
            if isinstance(getattr(Navigation, 'grupFaraTuner', None), list):
                liste_.append(Navigation.grupFaraTuner)
            if self.sesiune is not None:
                liste_.append(self.sesiune.nav.event)
            for lista in liste_:
                for f in list(lista):
                    if getattr(f, '_hds_nume', None) == self.nume:
                        lista.remove(f)
        except Exception:
            pass
        controlori = getattr(self.coord, 'controlori', {})
        if controlori.get(self.nume) is self:
            controlori.pop(self.nume, None)
        self.sesiune = None

    def _curata_orfani(self, epoca=None):
        """Inventory per worker, one PID per step; only own processes adopted by init."""
        intrari = None
        epoca = self._epoca_rece if epoca is None else epoca
        copii, parinti = [], []
        try:
            # scandir does not materialize a large /proc in a single call.
            scaneaza = getattr(os, 'scandir', None)
            intrari = scaneaza('/proc') if scaneaza is not None else iter(os.listdir('/proc'))
            for intrare in intrari:
                if epoca != self._epoca_rece:
                    return
                pid = getattr(intrare, 'name', intrare)
                try:
                    if pid.isdigit() and int(pid) != os.getpid():
                        identitate = self._identitate_orfan(pid)
                        if identitate is not None:
                            (parinti if identitate[2] == 1 else copii).append((pid, identitate))
                except (IOError, OSError, ValueError, IndexError):
                    pass                       # process disappeared or changed between reads
                yield None
            # The binary can still be the child of the orphan relay. Checked
            # children are stopped first, independent of the PID order in proc.
            for grup in (copii, parinti):
                for pid, identitate in grup:
                    if epoca != self._epoca_rece:
                        return
                    try:
                        self._opreste_orfan(pid, identitate, epoca)
                    except (IOError, OSError, ValueError, IndexError):
                        pass
                    yield None
        except OSError:
            pass
        finally:
            if hasattr(intrari, 'close'):
                intrari.close()

    def _identitate_orfan(self, pid, verifica_parinte=True):
        with open('/proc/%s/cmdline' % pid, 'rb') as f:
            argv = f.read(4096).split(b'\0')
        args = [compat.text_nativ(a.decode('utf-8', 'replace')) for a in argv if a]
        if not args:
            return None
        executabil = os.path.basename(args[0])
        propriu, copil = False, False
        if len(args) > 1 and executabil.startswith('python'):
            script = os.path.realpath(os.path.join(self.cale_plugin, 'motor', self.profil.releu))
            propriu = os.path.realpath(args[1]) == script
        if self.profil.tip == 't2' and (executabil == 't2mi_decap' or executabil.startswith('t2mi_decap.')):
            binar = os.path.realpath(os.path.join(self.cale_plugin, 'bin'))
            copil = os.path.dirname(os.path.realpath(args[0])) == binar
            propriu = propriu or copil
        if not propriu:
            return None
        with open('/proc/%s/stat' % pid, 'rb') as f:
            campuri = f.read(4096).rsplit(b')', 1)[1].split()
        # After comm: state, ppid, ..., starttime (campul22 from proc/stat).
        ppid = int(campuri[1])
        if ppid != 1:
            if not (copil and verifica_parinte and ppid != int(pid) and
                    self._identitate_orfan(str(ppid), False) is not None):
                return None
        return tuple(args), int(campuri[19]), ppid

    def _opreste_orfan(self, pid, identitate, epoca):
        fd = None
        try:
            deschide = getattr(os, 'pidfd_open', None)
            trimite = getattr(signal, 'pidfd_send_signal', None)
            if deschide is not None and trimite is not None:
                try:
                    fd = deschide(int(pid), 0)
                except OSError as e:
                    if e.errno not in (errno.ENOSYS, errno.EINVAL):
                        raise
            noua = self._identitate_orfan(pid)
            if noua is None or noua[:2] != identitate[:2] or epoca != self._epoca_rece:
                return
            if fd is not None:
                trimite(fd, 15, None, 0)
            else:
                # Old kernels do not have pidfd: revalidation immediately before kill.
                os.kill(int(pid), 15)
            jurnal.noteaza(self.et, 'releu orfan oprit, pid %s' % pid)
        finally:
            if fd is not None:
                os.close(fd)

    def _inventar_gata(self, ok, rez):
        self._inventar = None
        if not ok:
            jurnal.noteaza(self.et, 'inventarul proceselor: %s' % rez)
        asteptat, self._releu_dupa_inventar = self._releu_dupa_inventar, None
        if (asteptat is not None and self.sesiune is not None and self.stare == 'pregatire'
                and self.feed is not None and self.feed.get('id') == asteptat[0]):
            self._lanseaza_releul(asteptat[1])

    # ------------------------------------------------------------ list of feeds, kept in memory
    def _semn_lista(self):
        semn = []
        for c in (os.path.join(self.profil.director, n) for n in ('manual.json', 'scanate.json', 'frecvente.json')):
            try:
                semn.append(os.stat(c).st_mtime)
            except OSError:
                semn.append(None)
        return tuple(semn)

    @staticmethod
    def _arata_nedecodabile():
        """Setting "Show feeds that do not decode" (default no)."""
        try:
            from . import captura
            return bool(captura.configureaza().nedecodabile.value)
        except Exception:
            return False

    def lista(self, forteaza=False):
        arata = self._arata_nedecodabile()
        semn = self._semn_lista() + (arata,)
        if forteaza or self._lista is None or semn != self._lista_semn:
            try:
                from . import liste
                incorporat = os.path.join(self.cale_plugin, 'date', 'frecvente.json')
                self._lista = liste.incarca(self.profil.tip, self.profil.director, incorporat)
                if not arata:
                    self._lista = liste.fara_nedecodabile(self._lista)
            except Exception:
                jurnal.eroare(self.et, 'incarcarea listei')
                self._lista = {'transpondere': []}
            self._lista_semn = semn
        return self._lista

    def cauta_feed(self, feed_id):
        for tp in self.lista().get('transpondere', []):
            for f in tp.get('feeduri', []):
                if buchete._curata_id(f.get('id')) == feed_id:
                    return f, tp
        return None, None

    def _inregistreaza_feed(self):
        return any(item.get('record') for item in getattr(self, '_abonamente_web', ()))

    def inregistreaza_t2(self, nav, ref):
        """Share the relay with playback or start it without zapping for a timer."""
        text = _ref_text(ref)
        mapped = self._ref_din_adresa_straina(text) or self._ref_din_lista_altei_imagini(text)
        if mapped:
            ref, text = _ref_dupa_text(ref, mapped), mapped
        parts = buchete.desparte_ref(self.profil, text)
        if parts is None:
            # A local decapsulator already serving its own URL needs no lease.
            return nav.pnav.recordService(ref, False)
        feed, tp = self.cauta_feed(parts[0])
        if feed is None or tp is None:
            return None
        # Match the priority of a timer over preview or live TV. A second
        # recording on the same multiplex shares the first subscription.
        if self.feed and self.feed.get('id') != feed.get('id'):
            if self._inregistreaza_feed():
                return None
            self.cedeaza('inregistrare', opreste_serviciul=True)
        other = self.coord.detinator
        if other is not None and other is not self:
            other.cedeaza('inregistrare', opreste_serviciul=True)
        subscription, _error = self.pregateste_web(feed, tp, ref)
        if subscription is None:
            return None
        subscription['record'] = True
        try:
            service = nav.pnav.recordService(ref, False)
            if service is not None:
                if not hasattr(nav, '_hdsT2Records'):
                    nav._hdsT2Records = []
                nav._hdsT2Records.append((service, self, subscription))
                subscription = None
            return service
        finally:
            if subscription is not None:
                self.elibereaza_web(subscription)

    def pregateste_web(self, feed, tp, ref):
        """From the main thread: feed subscription, no zap. Data comes asynchronously via
        relay. A TV feed can be shared; another active feed is not interrupted by the browser."""
        if self.stare != 'oprit' and (self.mod == 'invata' or self.feed is None
                                     or self.feed.get('id') != feed.get('id')):
            return None, _('Releul DAB+ este folosit acum pentru alt flux. Oprește mai întâi acea redare.')
        altul = self.coord.detinator
        if altul is not None and altul is not self:
            return None, _('Tunerul este folosit acum pentru alt flux din satelit.')
        abonament = {'gata': threading.Event(), 'oprit': threading.Event(), 'mesaj': None}
        self._abonamente_web.append(abonament)
        if self.stare == 'oprit':
            try:
                self._pregateste(feed, tp, ref, 'web')
            except Exception:
                self.elibereaza_web(abonament)
                jurnal.eroare(self.et, 'pregatirea transmisiei web')
                return None, _('Postul DAB+ nu se poate porni.')
        elif self.stare == 'tinut' and self._releu_gata:
            self._opreste_tinerea()
            self.stare, self.mod, self.ref_asteptat = 'canta', 'web', ref
            abonament['gata'].set()
            self._porneste_paza()
        elif self.stare == 'canta' and self._releu_gata:
            abonament['gata'].set()
        return abonament, None

    def elibereaza_web(self, abonament):
        """The last browser releases only the preparation held by the web."""
        if abonament in self._abonamente_web:
            self._abonamente_web.remove(abonament)
        abonament['oprit'].set()
        if not self._abonamente_web and self.mod == 'web':
            self.opreste('ultima transmisie web s-a oprit')

    def _web_gata(self):
        for abonament in self._abonamente_web:
            abonament['gata'].set()

    def feeduri_active(self, plus=None):
        """T2: feeds that need a carrier in lamedb: those learned (servicii.json), the one currently running,
        and `plus` (the one starting). The rest of the list does not enter the user's lamedb."""
        active = set(k for k in buchete.citeste_servicii(self.profil) if k)
        if self.feed is not None and self.stare != 'oprit':
            active.add(buchete._curata_id(self.feed.get('id')))
        if plus is not None:
            active.add(buchete._curata_id(plus.get('id')))
        return active

    def reface_buchete(self):
        # under the same lock as background writes (_scrie_servicii, carrier): otherwise two writers on the same
        # lamedb.hds-tmp can leave lamedb truncated
        return _sub_zavor(self._reface_buchete)

    def reface_in_fundal(self, la_gata=None, readuce=False):
        """After a new list (daily download): list read again, bouquet and carriers written in the background, under
        the write lock; enigma2 reloads come in the main thread (_servicii_scrise), only if something changed.
        readuce=True (BLUE "Redo bouquets" from screen): a bouquet removed by the user from the list is put back (RPA0612A)."""
        lista = self.lista(forteaza=True)
        active = self.feeduri_active()

        def scrie():
            rez = buchete.reface(self.profil, lista, reincarca=False, readuce=readuce)
            from . import lamedb
            rez['lamedb'] = lamedb.actualizeaza(lista, reincarca=False, active=active, tip=self.profil.tip)
            return rez

        def gata(ok, rez):
            if ok:
                baza = rez.get('lamedb') or {}
                self.eroare_lamedb = text_lamedb(baza) if baza.get('eroare') else ''
                self._servicii_scrise(True, {'buchete': bool(rez.get('schimbat')),
                                            'lamedb': baza})
            else:
                self._servicii_scrise(False, rez)
            if la_gata is not None:
                la_gata(ok, rez)
        return self.fundal_disc.lanseaza(_sub_zavor, gata, scrie)

    def _reface_buchete(self):
        rez = buchete.reface(self.profil, self.lista())
        # carriers in lamedb: T2-MI (HdsT2mi) or ETI in TS (HdsDab: ts2na, ts2na12, tsniv2ni)
        from . import lamedb
        rez['lamedb'] = lamedb.actualizeaza(self.lista(), active=self.feeduri_active(), tip=self.profil.tip)
        return rez

    def _prin_8001(self, feed=None):
        """Data comes through enigma2 port 8001 (carrier service in lamedb, streamserver takes the tuner): T2-MI
        always; DAB only for ETI in TS. EDI (MPE sections) holds the tuner itself (raw channel)."""
        if not self.profil.tine_tuner:
            return True
        feed = self.feed if feed is None else feed
        return bool(feed) and str(feed.get('fel') or '') in profil_mod.FELURI_ETI

    def _tine_tuner(self, feed=None):
        return not self._prin_8001(feed)

    # ------------------------------------------------------------ questions
    def activ(self):
        return self.stare == 'canta'

    def ocupat(self):
        return self.stare != 'oprit'

    def context(self):
        """For capture: what is playing, on what transponder, with what signal."""
        rez = {'plugin': self.nume, 'tip': self.profil.tip, 'stare': self.stare}
        if self.feed:
            rez['feed'] = dict((k, v) for k, v in self.feed.items() if k != 'sursa')
        if self.tp:
            rez['transponder'] = dict((k, v) for k, v in self.tp.items() if k not in ('feeduri', 'sursa'))
        if self._tine_tuner():
            rez['semnal'] = self.tuner.semnal()
        elif self.tp:
            # T2: the tuner belongs to the streamserver; the satellite frontend for the feed position is read in the
            # background by capture (ioctl, not in the main thread)
            rez['frontend_slot'] = tuner.alege_slot(tuner.parametri(self.tp)['orbital_position'])[0]
        rez['releu'] = self.ultima_stare_releu
        rez['latime_video'] = self.latime_video()
        return rez

    # ------------------------------------------------------------ enigma2 extensions
    def extensie_zap(self, nav, playref, *rest):
        try:
            if not fir.in_principal():
                return self._zap_din_alt_fir(nav, playref)
            return self._extensie_zap(nav, playref)
        except Exception:
            jurnal.eroare(self.et, 'extensia de zap')
            return playref, False

    def _ref_din_adresa_straina(self, text):
        """Our reference (T2 relay, same program) for a channel from another automaton's list of streams on 30W
        (abertis.pid_din_adresa_straina), if the PID is an Abertis feed from the list; otherwise None."""
        # The address parser cannot recognize a service without this
        # path. The usual DVB route does not need its import from disk.
        parti = str(text or '').split(':')
        if len(parti) < 11 or '/abertis/' not in parti[10].lower():
            return None
        from . import abertis
        x = abertis.pid_din_adresa_straina(text)
        if x is None:
            return None
        for tp in self.lista().get('transpondere', []):
            for f in tp.get('feeduri', []):
                if f.get('tip') == 't2' and str(f.get('fel') or '') == 'abertis' and abertis.adresa_e_a_fluxului(f, x):
                    ref = buchete.ref_t2(self.profil, f, x)
                    return '%s:%s' % (ref, x['nume']) if x['nume'] else ref
        return None

    def _ref_din_t2mi_strain(self, text, doar_din_memorie=False, nav=None):
        """DVB-T2 channel via satellite from a list made in another image (T2-MI in kernel: a regular DVB reference
        1:0:<type>:<SID>:<TSID>:<ONID>:<NS>:0:0:0:, and its transponder from lamedb has t2mi_plp_id:t2mi_pid) -> our reference
        (T2 relay, same program), if the feed (position, frequency +-2 MHz, polarization, PID, PLP) is in the list; otherwise
        None. On boards whose driver does not decapsulate T2-MI (straine.driver_decapsuleaza_t2mi), a feed missing from
        the list is created by itself from lamedb (straine.feed_din_t2mi, put in scanate.json); where the driver decapsulates,
        the channel works directly even if the feed exists in the catalog (frontend.cpp sends the PID and PLP). Mixed tuners
        (straine.tunere_amestecate: one with T2-MI in driver, another without): direct only when enigma2 can start it now
        (_t2mi_direct_acum: frontend.cpp gives it only to the tuner with T2-MI, so that one is free and catches the
        satellite), otherwise via relay, on any tuner. nav: Navigation (current channel is considered free, zap replaces
        it). From another thread, the choice for mixed tuners is postponed to the main thread."""
        x = self._t2mi_strain(text, doar_din_memorie, si_purtatori=True)
        if x is None:
            return None
        parti, (tip, sid, tsid, onid, _ns), t = x
        if 'plp' not in t:
            if doar_din_memorie:
                # Defer candidates to the main thread before reading learned services.
                return text
            return self._ref_invatata(parti, t['feeduri'], sid, tsid, onid)
        from . import straine
        pol = 'HVLR'[t['pol'] & 3]
        desc = '%d %d %s, PID %d, PLP %d' % (t['poz'], t['khz'] // 1000, pol, t['pid'], t['plp'])
        if straine.driver_decapsuleaza_t2mi():
            amestecate = straine.tunere_amestecate()
            if not amestecate or (not doar_din_memorie and self._t2mi_direct_acum(text, nav)):
                if not doar_din_memorie:
                    jurnal.noteaza(self.et, 'canal T2-MI (%s): %smerge direct, PID si PLP din lista de canale' %
                                   (desc, 'tunerul cu T2-MI e liber, ' if amestecate else ''))
                return None
        ref = self._ref_t2mi_in_lista(parti, t, tip, sid, tsid, onid)
        if ref is not None:
            return ref
        if doar_din_memorie:
            return None
        if straine.driver_decapsuleaza_t2mi():
            jurnal.noteaza(self.et, 'canal T2-MI din alta lista (%s): tunere amestecate, cel cu T2-MI in driver e ocupat '
                           'sau nu prinde satelitul, prin releul nostru' % desc)
        facut = straine.feed_din_t2mi(t)
        if facut is not None:
            try:
                from . import liste
                liste.adauga_scanat(self.profil.tip, facut[0], [facut[1]], self.profil.director)
                self.lista(forteaza=True)
                ref = self._ref_t2mi_in_lista(parti, t, tip, sid, tsid, onid)
            except Exception:
                jurnal.eroare(self.et, 'feed-ul facut din lamedb')
                ref = None
            if ref is not None:
                jurnal.noteaza(self.et, 'canal T2-MI din alta lista: feed %s facut din lamedb (driverul nu decapsuleaza '
                               'T2-MI), redat prin releul nostru' % facut[1]['id'])
                return ref
        jurnal.noteaza(self.et, 'canal T2-MI din alta lista (%s) fara feed in lista noastra' % desc)
        return None

    def _t2mi_direct_acum(self, text, nav=None):
        """Mixed tuners: enigma2 can start the T2-MI `text` channel directly, now (isPlayable, tuner manager; with
        frontend.cpp only the tuner with T2-MI in driver receives the transponder). The TV channel is considered
        free (zap replaces it). If enigma2 does not respond: True (direct, as before)."""
        try:
            from enigma import eServiceCenter, eServiceReference
        except ImportError:
            return True
        try:
            sref = eServiceReference(text)
            ignora = nav.getCurrentlyPlayingServiceReference() if nav is not None else None
            if ignora is None:
                ignora = eServiceReference()
            info = eServiceCenter.getInstance().info(sref)
            return bool(info and info.isPlayable(sref, ignora))
        except Exception:
            jurnal.eroare(self.et, 'tunerul cu T2-MI (isPlayable)')
            return True

    def _t2mi_strain(self, text, doar_din_memorie=False, si_purtatori=False):
        """Resolve plain DVB references. Explicit PLP always takes precedence over carrier aliases."""
        parti = str(text or '').split(':')
        if len(parti) < 10 or parti[0] != '1' or parti[1] != '0' or (len(parti) > 10 and parti[10]):
            return None
        from . import lamedb
        t2mi = lamedb.transpondere_t2mi(doar_din_memorie=doar_din_memorie)
        if not t2mi and not si_purtatori:
            return None
        try:
            chei = tuple(int(parti[k], 16) for k in range(2, 7))
        except ValueError:
            return None
        cheie = (chei[4], chei[2], chei[3])
        t = t2mi.get(cheie)
        if t is None and si_purtatori:
            acord = lamedb.acord_satelit(cheie)
            if acord is not None:
                feeduri = self._feeduri_purtator(acord, doar_din_memorie)
                if feeduri:
                    return parti, chei, {'feeduri': feeduri}
        if t is None:
            return None
        return parti, chei, t

    def _feeduri_purtator(self, acord, doar_din_memorie):
        """Match the actual satellite tuning, never just the orbital namespace."""
        poz, khz, pol, isi = acord
        lista = getattr(self, '_lista', None) if doar_din_memorie else self.lista()
        gasite = []
        for tp in (lista or {}).get('transpondere', []):
            if tp.get('pozitie') != poz or abs(tp['frecventa'] - khz) > 2000:
                continue
            p = tuner.parametri(tp)
            if p['polarisation'] != pol or p['is_id'] != isi:
                continue
            for f in tp.get('feeduri', []):
                if (f.get('tip') == 't2' and f.get('fel') == 't2mi' and f.get('pid_sigur') is True
                        and 0 < (f.get('pid') or 0) < 0x1fff):
                    gasite.append((tp, f))
        return gasite

    def _ref_invatata(self, parti, feeduri, sid, tsid, onid):
        """A service from the carrier must identify exactly one learned programme."""
        memorate = None
        stb = None
        gasit = None
        for tp, f in feeduri:
            fid = buchete._curata_id(f['id'])
            servicii = getattr(self, '_servicii_cache', {}).get(fid)
            if not servicii:
                if memorate is None:
                    memorate = buchete.citeste_servicii(self.profil)
                date = memorate.get(fid)
                servicii = date.get('servicii') if isinstance(date, dict) else None
            if not servicii:
                if stb is None:
                    stb = buchete.citeste_servicii_stb(self.profil)
                servicii = buchete.servicii_stb_pentru(self.profil, f, tp, stb)
            for s in servicii:
                if not isinstance(s, dict) or (s.get('sid'), s.get('tsid'), s.get('onid')) != (sid, tsid, onid):
                    continue
                if gasit is not None:
                    return None
                ref = buchete.ref_t2(self.profil, f, s)
                nume = ':'.join(parti[11:]) or s.get('nume')
                gasit = '%s:%s' % (ref, nume) if nume else ref
        return gasit

    def canal_din_buchet_t2(self, text, piduri):
        """Only offer an actual bouquet entry on a carrier confirmed by the current PMT."""
        x = self._t2mi_strain(text, si_purtatori=True)
        if not x or 'feeduri' not in x[2]:
            return None
        _, sid, tsid, onid, _ = x[1]
        fluxuri = {(buchete._curata_id(f['id']), int(f.get('plp') or 0)): f
                   for tp, f in x[2]['feeduri'] if f['pid'] in piduri}
        if not fluxuri:
            return None
        cale = os.path.join(buchete.DIRECTOR_ENIGMA2, self.profil.buchet)
        gasite = set()
        for linie in (buchete._citeste_text(cale) or '').splitlines():
            if not linie.startswith('#SERVICE'):
                continue
            ref = buchete._ref_din_linie(linie)
            f = fluxuri.get(buchete.desparte_ref(self.profil, ref))
            if not f:
                continue
            try:
                tip, s, t, o = (int(k, 16) for k in ref.split(':')[2:6])
            except ValueError:
                continue
            # Built-in programme lists may lack both network identifiers. Only offer
            # those entries for explicit selection, never for automatic routing.
            if s == sid and (t, o) in ((tsid, onid), (0, 0)):
                baza = buchete.ref_t2(self.profil, f, dict(tip=tip, sid=s, tsid=t, onid=o))
                nume = buchete._nume_din(linie)
                gasite.add('%s:%s' % (baza, nume) if nume else baza)
        return gasite.pop() if len(gasite) == 1 else None

    def _ref_t2mi_in_lista(self, parti, t, tip, sid, tsid, onid):
        """Relay reference for T2-MI transponder t, if the feed (position, frequency +-2 MHz, polarization, stream,
        PID, PLP) is in our list; otherwise None."""
        f = self._feed_t2mi_in_lista(t)
        if not f:
            return None
        ref = buchete.ref_t2(self.profil, f, {'sid': sid, 'tsid': tsid, 'onid': onid, 'tip': tip})
        nume = ':'.join(parti[11:]) if len(parti) > 11 else ''
        return '%s:%s' % (ref, nume) if nume else ref

    def _feed_t2mi_in_lista(self, t):
        """The feed from our list for T2-MI transponder t (position, frequency +-2 MHz, polarization, stream, PID, PLP);
        otherwise {}."""
        pol = 'HVLR'[t['pol'] & 3]
        gasite = []
        for tp in self.lista().get('transpondere', []):
            try:
                if (int(tp.get('pozitie')) != t['poz'] or tp.get('pol') != pol
                        or abs(int(tp.get('frecventa')) - t['khz']) > 2000):
                    continue
                p = tuner.parametri(tp)
                if p['is_id'] != t['is_id']:
                    continue
            except (TypeError, ValueError):
                continue
            for f in tp.get('feeduri', []):
                if (f.get('tip') == 't2' and str(f.get('fel') or '') == 't2mi' and f.get('pid') == t['pid']
                        and int(f.get('plp') or 0) == t['plp']):
                    gasite.append(f)
        return gasite[0] if len(gasite) == 1 else {}

    def _ref_din_lista_altei_imagini(self, text):
        """DAB+ station (4115 dab://, dabstreamer on 5237) or DVB-T2 (decapsulator on 9999) from another image's list
        -> our reference for the same station (straine.py), if the feed is in our list; otherwise None."""
        # A regular DVB service does not have an address at field 10. Does
        # not load external list recognition at every first DVB tuning.
        parti = str(text or '').split(':')
        if len(parti) < 11 or not parti[10]:
            return None
        from . import straine
        if self.profil.tip == 't2' and straine.decapsulator_local(text):
            return None
        if not straine.pare_strain(text, self.profil.tip):
            return None
        if self.profil.tip == 'dab':
            x = straine.dab_din_ref(text, self.lista())
            if x is None:
                jurnal.noteaza(self.et, 'pare din lista altei imagini, fara potrivire: %s' % str(text)[:100])
                return None
            parti = str(text).split(':')
            nume = parti[-1] if len(parti) > 11 and not parti[-1].isdigit() else ''
            ref = buchete.ref_dab(self.profil, x[0].get('id'), x[1])
            return '%s:%s' % (ref, nume) if nume else ref
        servicii = {}
        servicii.update(buchete.citeste_servicii_stb(self.profil))
        servicii.update(buchete.citeste_servicii(self.profil))          # learned on this receiver: before
        x = straine.t2_din_ref(text, self.lista(), servicii)
        if x is None:
            jurnal.noteaza(self.et, 'pare din lista altei imagini, fara potrivire: %s' % str(text)[:100])
            return None
        ref = buchete.ref_t2(self.profil, x[0], x[1])
        return '%s:%s' % (ref, x[1]['nume']) if x[1]['nume'] else ref

    def _zap_din_alt_fir(self, nav, playref):
        """Extension called from another thread: only Python attribute reads, nothing from enigma2, no waiting."""
        text = _ref_text(playref)
        al_nostru = buchete.desparte_ref(self.profil, text) is not None
        if not al_nostru and self.profil.tip == 't2':
            from . import abertis
            al_nostru = abertis.pid_din_adresa_straina(text) is not None or                 self._ref_din_t2mi_strain(text, doar_din_memorie=True) is not None
            if not al_nostru and self._t2mi_strain(text, doar_din_memorie=True) is not None:
                # T2-MI on transponder without feed in list: on boards without T2-MI in driver, the feed is created in
                # the main thread (disk write), so the zap moves there; for mixed tuners, the choice (direct or relay)
                # asks enigma2, so it is also there. driver_decapsuleaza_t2mi and tunere_amestecate are remembered
                # (first call searches once in /proc: procfs, without waiting and without anything from enigma2)
                from . import straine
                al_nostru = not straine.driver_decapsuleaza_t2mi() or straine.tunere_amestecate()
        if not al_nostru:
            from . import straine
            al_nostru = straine.pare_strain(text, self.profil.tip)
        tine_ceva = self.stare != 'oprit' or self.tuner.canal is not None or self.releu._container is not None
        if not al_nostru and not tine_ceva:
            return playref, False
        self.zapuri_din_alt_fir += 1
        jurnal.noteaza(self.et, 'zap cerut din alt fir (%s): il mut in firul principal' % text[:80])
        fir.programeaza(self._zap_amanat, nav, playref, text)
        return playref, True

    def _zap_amanat(self, nav, playref, text):
        """In the main thread: zap requested from another thread, redone through enigma2 to pass through the extension again."""
        curent = _ref_text(nav.getCurrentlyPlayingServiceReference())
        if not aceeasi_ref(curent, text):
            jurnal.noteaza(self.et, 'zap-ul din alt fir e depasit (acum ruleaza %s)' % curent[:80])
            return
        if buchete.desparte_ref(self.profil, text) is None and self.stare != 'oprit':
            if self.mod == 'invata':
                self._ref_inainte = None
                tinea_8001 = self._tine_8001()
                self._esec(self._text_cautare_oprita())
                if self._dupa_plecarea_de_pe_8001(nav, playref, text, tinea_8001):
                    return
            else:
                tinea_8001 = self._tine_8001()
                self.opreste('zap pe alt serviciu (cerut din alt fir)')
                if self._dupa_plecarea_de_pe_8001(nav, playref, text, tinea_8001):
                    return                # channel starts from timer, after carrier release
        nav.playService(playref, checkParentalControl=False, forceRestart=True)

    def _extensie_zap(self, nav, playref):
        self._anuleaza_reluarea()     # user chose a channel (and the same one): resumption after a failure is pointless
        text = _ref_text(playref)
        reparat = buchete.repara_cale_decodata(text)
        if reparat is not None and buchete.al_nostru(self.profil, reparat):
            # zap with reference decoded once more (e.g., an sRef with "%3a" put in a web address without being written "%253a"):
            # enigma2 would take the "http" path and the player would have no stream. It is played in the correct form.
            jurnal.noteaza(self.et, 'referinta cu adresa decodata (%s), redata in forma buna' % text[:100])
            playref, text = _ref_dupa_text(playref, reparat), reparat
        nou = buchete.ref_curenta(self.profil, text)
        if nou is not None:
            # our station written with an old port or, for DAB, in another sound format (favorites, last service,
            # an unrewritten bouquet): it is played in the current form. Replaced here, before any comparison, so that
            # the marking, watch, and delayed start see the same reference; Navigation starts the returned reference and
            # holds it as the current service.
            jurnal.noteaza(self.et, 'referinta veche, redata pe %d (tipul %s)' % (self.profil.port, nou.split(':', 1)[0]))
            playref, text = _ref_dupa_text(playref, nou), nou
        strain = self._ref_din_adresa_straina(text) if self.profil.tip == 't2' else None
        if strain is not None:
            # channel from another automaton's list for streams on 30W: played through our unpacking, same program
            jurnal.noteaza(self.et, 'adresa altui automat, redata prin releul nostru: %s' % strain[:100])
            playref, text = _ref_dupa_text(playref, strain), strain
        elif self.profil.tip == 't2':
            strain = self._ref_din_t2mi_strain(text, nav=nav)
            if strain is not None:
                # T2-MI channel from another image's list (T2-MI fields of the transponder): also through our relay
                jurnal.noteaza(self.et, 'canal T2-MI din alta lista, redat prin releul nostru: %s' % strain[:100])
                playref, text = _ref_dupa_text(playref, strain), strain
        if strain is None:
            strain = self._ref_din_lista_altei_imagini(text)
            if strain is not None:
                # DAB+ or DVB-T2 station from a list made in another image: same station, through our relay
                jurnal.noteaza(self.et, 'post din lista altei imagini, redat prin releul nostru: %s' % strain[:100])
                playref, text = _ref_dupa_text(playref, strain), strain
        parti = buchete.desparte_ref(self.profil, text)
        if not getattr(self, '_marcaj_verificat', True):
            if parti is not None:
                self._zap_rece = (nav, playref, text)
                if self.stare == 'oprit':
                    self.stare, self.mod = 'pregatire', 'zap'
                return playref, True
            self._zap_rece = None
            self._prima_alegere = False
        protectie, self._protectie = self._protectie, None      # only the first zap after session startup
        if (protectie is not None and parti is not None and buchete.cheie_ref(text) == protectie['cheie']
                and marcaj.compat.monoton() < protectie['pana']):
            return self._refuza_pornirea_automata(nav, playref, text, protectie)
        if self._verificare is not None and not aceeasi_ref(self._verificare.get('text'), text):
            self._anuleaza_verificarea()          # user chose something else: tuner verification is pointless
        if self._inregistreaza_feed():
            if parti is None:
                # The recorder now owns the relay until the last subscriber leaves.
                self.mod = 'web'
                return playref, False
            if self.feed and parti[0] != self.feed.get('id'):
                self._popup(_('Tunerul e ocupat (inregistrare sau alt canal). Alege mai tarziu.'))
                return playref, True
        if parti is None:
            if not buchete.al_hds(text):
                self._ultimul_strain = text
            self._anuleaza_amanat()
            if self._eliberare is not None:
                if cere_tunerul(text, self._ref_purtator):
                    # another satellite channel while still waiting for carrier release: we start this one, after it (and
                    # instead of the channel from before learning, if that one was waiting)
                    self._eliberare.update(nav=nav, playref=playref, text=text, repunere=False)
                    if self._verificare is None:
                        self._arma_verificarea(text)
                    return playref, True
                self._anuleaza_eliberarea()
            if self.stare != 'oprit':
                if self.mod == 'invata':
                    self._ref_inainte = None      # user chose another service: we do not resume it
                    tinea_8001 = self._tine_8001()
                    self._esec(self._text_cautare_oprita())
                    if self._dupa_plecarea_de_pe_8001(nav, playref, text, tinea_8001):
                        return playref, True
                elif self._poate_tine(text):
                    self._tine('zap pe un serviciu care nu cere tunerul', TINERE_8001_S)
                else:
                    tinea_8001 = self._tine_8001()
                    self.opreste('zap pe alt serviciu')
                    if self._dupa_plecarea_de_pe_8001(nav, playref, text, tinea_8001):
                        return playref, True
            return playref, False
        self._anuleaza_eliberarea()
        if self.mod == 'invata':
            self._ref_inainte = None
            self._esec(self._text_cautare_oprita())
        self._anuleaza_amanat()
        self.zapuri += 1
        feed_id = parti[0]
        feed, tp = self.cauta_feed(feed_id)
        if feed is None:
            self._popup(_('Feed-ul %s nu mai e in lista. Refa buchetele.') % feed_id)
            return playref, False
        if tuner.multistream_neprins(tp):
            # without is_id / pls in kernel, tuning would give another stream: limit message instead of general failure
            jurnal.noteaza(self.et, 'zap refuzat: %s cere multistream' % feed_id)
            self._popup(tuner.text_multistream())
            return playref, True
        if self.feed is None or self.feed.get('id') != feed.get('id'):
            self._reincercari_date = 0
        self._scrie_marcaj(text)
        if self._pregatit_pentru(feed, tp):
            # same feed (and from "held" state): relay and 8001 session remain, player switches to another SID
            self._opreste_tinerea()
            self.stare = 'canta'
            self.mod = 'zap'
            jurnal.noteaza(self.et, 'zap in acelasi feed, playerul pe %s' % text[:100])
            self.ref_asteptat = text
            self._playref = playref
            self._paza_abateri = 0
            self._player_la = _monoton()
            self._fara_imagine_notat = False
            # bar reads receptie.json at most once every 2 s: written before the player, finds it at the first event
            # of the new service (otherwise it would remain on "IP Stream" with the previous program data)
            self._scrie_receptie(fortat=True)
            self._porneste_paza()
            return playref, False
        if self._prin_8001(feed) and self._sesiune_noua(feed):
            self._amana(feed, tp, playref, text)
            return playref, True
        self._opreste_tinerea()
        self._pregateste(feed, tp, playref, 'zap')
        return playref, True

    # ------------------------------------------------------------ 8001: start delay and session holding
    def _sesiune_noua(self, feed):
        """Start a new 8001 session? No, if the relay of the same feed is running (in any state)."""
        return not (self.feed is not None and self.feed.get('id') == feed.get('id') and self.releu.ruleaza())

    def _amana(self, feed, tp, playref, text):
        """Zap on an 8001 feed without relay started: relay starts only after INTARZIERE_8001_MS on the channel. The current
        relay (other feed) is held in the meantime, so a quick return does not open a new session."""
        if self.stare in ('canta', 'pregatire') and self.mod == 'zap':
            if self.releu.ruleaza() and self._prin_8001():
                self._tine('trecere pe alt feed', TINERE_8001_S)
            else:
                self.opreste('trecere pe alt feed')
        self._amanat = (feed, tp, playref, text)
        self.amanari += 1
        if self._timer_amanat is None:
            from enigma import eTimer
            self._timer_amanat = eTimer()
            self._leaga('amanat', self._timer_amanat, self._amanat_expirat)
        self._timer_amanat.start(intarziere_8001_ms(), True)

    def _anuleaza_amanat(self):
        if self._amanat is not None:
            self._amanat = None
            self._opreste_timer(self._timer_amanat)

    def _amanat_expirat(self):
        try:
            a, self._amanat = self._amanat, None
            if a is None or self.sesiune is None:
                return
            feed, tp, playref, text = a
            curent = _ref_text(self.sesiune.nav.getCurrentlyPlayingServiceReference())
            if not aceeasi_ref(curent, text):
                # user left without zap via extension (stop, standby): held relay expires by itself
                jurnal.noteaza(self.et, 'zap-ul amanat e depasit (acum %s)' % curent[:80])
                return
            self._opreste_tinerea()
            self._pregateste(feed, tp, playref, 'zap')
        except Exception:
            jurnal.eroare(self.et, 'pornirea amanata')

    def _poate_tine(self, text_nou):
        """Relay 8001 can be kept after departure if the new service does not require our tuner."""
        if self.mod != 'zap' or self.stare not in ('canta', 'tinut') or not self._prin_8001():
            return False
        if not self.releu.ruleaza():
            return False
        return not cere_tunerul(text_nou, self._ref_purtator)

    def _tine(self, motiv, secunde):
        if self.stare == 'tinut':
            return                       # The timeout is not extended on every zap.
        jurnal.noteaza(self.et, 'tin releul si sesiunea 8001 inca %d s (%s)' % (secunde, motiv))
        self.tineri += 1
        self._nota_pornire = False
        self.stare = 'tinut'
        self.ref_asteptat = None
        self._paza_abateri = 0
        self._sterge_marcaj('plecare de pe canal')
        if self._receptie_scrisa:
            self._receptie_scrisa = False
            receptie.sterge()
        self._opreste_timer(self._timer_asteptare)
        self._opreste_timer(self._timer_paza)
        self.fundal.opreste()
        fundal.inchide_conexiunile(self.profil.port_control)   # The watchdog no longer requests /status: no socket left open.
        self._ascunde()
        self._tinut_pana = _monoton() + secunde
        if self._timer_tinere is None:
            from enigma import eTimer
            self._timer_tinere = eTimer()
            self._leaga('tinere', self._timer_tinere, self._tinere_expirata)
        self._timer_tinere.start(int(secunde * 1000), True)

    def _opreste_tinerea(self):
        self._opreste_timer(self._timer_tinere)
        self._tinut_pana = 0.0

    def _tinere_expirata(self):
        try:
            if self.stare == 'tinut':
                self.opreste('tinerea sesiunii 8001 a expirat')
        except Exception:
            jurnal.eroare(self.et, 'tinerea sesiunii')

    # ------------------------------------------------------------ 8001: leaving towards a channel that requires the tuner
    def _tine_8001(self):
        """Are we currently holding a session (or a relay that can open one) on port 8001?"""
        return self._prin_8001() and self.releu.ruleaza()

    def _dupa_plecarea_de_pe_8001(self, nav, playref, text, tinea_8001):
        """Called immediately after stop(), in the main thread. -> True if channel startup is deferred until the
        streamserver releases the carrier (then the extension returns asynchronously)."""
        if not tinea_8001 or not cere_tunerul(text, self._ref_purtator):
            return False
        self._arma_verificarea(text)
        clienti = self._clienti_purtator()
        if clienti == 0:
            return False                  # The streamserver has already released the carrier.
        acum = _monoton()
        self._eliberare = {'nav': nav, 'playref': playref, 'text': text, 'de_la': acum,
                           'pana': acum + ELIBERARE_MAX_S, 'libere': 0, 'fara_api': clienti is None}
        jurnal.noteaza(self.et, 'astept ca streamserverul sa elibereze purtatorul (%s) inainte de %s'
                       % ('fara lista de clienti' if clienti is None else '%d clienti' % clienti, text[:80]))
        if self._timer_eliberare is None:
            from enigma import eTimer
            self._timer_eliberare = eTimer()
            self._leaga('eliberare', self._timer_eliberare, self._pas_eliberare)
        self._timer_eliberare.start(ELIBERARE_PAS_MS, False)
        return True

    def _clienti_purtator(self):
        """How many enigma2 streamserver clients are still on our carrier. None = cannot be determined.
        Only non-blocking reads: in the HDSatelit image, server sessions (server8001.py, same process), otherwise
        the list from enigma2 or, on images without it, /proc/net/tcp (small file)."""
        n = _sesiuni_server_local(self._ref_purtator)
        if n is not None:
            return n
        try:
            from enigma import eStreamServer
            lista = eStreamServer.getInstance().getConnectedClients()
        except Exception:
            lista = None
        if isinstance(lista, (list, tuple)):
            cheie = buchete.cheie_ref(self._ref_purtator).upper().rstrip(':') if self._ref_purtator else ''
            n = 0
            for client in lista:
                try:
                    ref = str(client[1])
                except Exception:
                    ref = ''
                if not cheie or buchete.cheie_ref(ref).upper().rstrip(':').startswith(cheie):
                    n += 1
            return n
        return sesiuni8001.conexiuni_8001()

    def _pas_eliberare(self):
        try:
            e = self._eliberare
            if e is None:
                self._opreste_timer(self._timer_eliberare)
                return
            curent = _ref_text(e['nav'].getCurrentlyPlayingServiceReference())
            # Restoring the channel from before learning: nothing runs during the wait (learning stopped the service);
            # any other service started in the meantime (from web, without extension) makes it obsolete.
            liber = e.get('repunere') and not curent.strip()
            if not liber and not aceeasi_ref(curent, e['text']):
                jurnal.noteaza(self.et, 'pornirea amanata pana la eliberarea purtatorului e depasita (acum %s)'
                               % curent[:80])
                self._anuleaza_eliberarea()
                return
            acum = _monoton()
            if e['fara_api']:
                gata = acum - e['de_la'] >= ELIBERARE_FARA_API_S
            else:
                clienti = self._clienti_purtator()
                e['libere'] = e['libere'] + 1 if not clienti else 0
                gata = e['libere'] >= 2
            if not gata and acum < e['pana']:
                return
            self._anuleaza_eliberarea()
            self.zapuri_dupa_eliberare += 1
            jurnal.noteaza(self.et, '%s dupa %.1f s: pornesc %s' % (
                'purtatorul eliberat' if gata else 'purtatorul tot tinut la termen', acum - e['de_la'], e['text'][:80]))
            e['nav'].playService(e['playref'], checkParentalControl=False, forceRestart=True)
        except Exception:
            self._eliberare = None
            self._opreste_timer(self._timer_eliberare)
            jurnal.eroare(self.et, 'pornirea dupa eliberarea purtatorului')

    def _anuleaza_eliberarea(self):
        if self._eliberare is not None:
            self._eliberare = None
            self._opreste_timer(self._timer_eliberare)

    def _arma_verificarea(self, text, repunere=False):
        """text None: image without zap extensions; new service is being verified. restore: channel from before
        "Search for channels in stream" (result also ends up in /dabt2)."""
        from . import straine
        if straine.adresa_decapsulator(text):
            return                       # The HTTP player does not expose the tuner to the decapsulator.
        if not repunere:
            self._noteaza_repunerea(self._verificare, 'depasit')   # Channel other than the restored one: no longer tracked.
        try:
            self._verificare = {'text': text, 'purtator': self._ref_purtator, 'rezap': False, 'la': _monoton(),
                                'repunere': repunere}
            if self._timer_verificare is None:
                from enigma import eTimer
                self._timer_verificare = eTimer()
                self._leaga('verificare', self._timer_verificare, self._verifica_tunerul)
            self._timer_verificare.start(int(VERIFICARE_TUNER_S * 1000), True)
        except Exception:
            self._verificare = None
            jurnal.eroare(self.et, 'verificarea tunerului dupa 8001')

    def _anuleaza_verificarea(self):
        if self._verificare is not None:
            self._noteaza_repunerea(self._verificare, 'depasit')
            self._verificare = None
            self._opreste_timer(self._timer_verificare)

    def _tunerul_serviciului(self):
        """Tuner number used by the current service: >= 0, -1 if no tuner, None if the image does not report it.
        Frontend data held by enigma2 (getFrontendData), without reading from the board."""
        try:
            s = self.sesiune.nav.getCurrentService()
        except Exception:
            return None
        if s is None:
            return -1
        try:
            fe = s.frontendInfo()
        except Exception:
            return None
        if not fe:
            return -1
        citit, date = False, None
        for nume in ('getFrontendData', 'getAll'):
            f = getattr(fe, nume, None)
            if f is None:
                continue
            try:
                date = f() if nume == 'getFrontendData' else f(True)
                citit = True
                break
            except Exception:
                continue
        if not citit:
            return None
        if not date:
            return -1
        try:
            nr = date.get('tuner_number')
            if nr is None:
                return 0 if date.get('tuner_type') else -1
            return int(nr)
        except Exception:
            return None

    def _imaginea_serviciului(self):
        """Does the current service provide an image? True: decoder has image size; False: TV channel (video PID from
        PMT or lamedb) without image; None: no video PID (radio, PMT not yet read on an unknown channel) or cannot
        be determined. Only reads of info held by enigma2, no files."""
        try:
            from enigma import iServiceInformation
            s = self.sesiune.nav.getCurrentService()
            info = s and s.info()
            if not info:
                return None
            if int(info.getInfo(iServiceInformation.sVideoPID)) <= 0:
                return None
            return int(info.getInfo(iServiceInformation.sVideoWidth)) > 0
        except Exception:
            return None

    def _noteaza_repunerea(self, v, stare):
        """Result of the restoration of the channel before "Search for channels from stream", for /dabt2 (dabt2_web), with the text from the
        TV. status: waiting, started, fara_imagine, not started, exceeded (another channel was chosen)."""
        if not v or not v.get('repunere') or self.repunere is None:
            return
        nume = self.repunere.get('nume') or ''
        texte = {
            'asteapta': _('Pornesc din nou canalul de dinainte (%s)...'),
            'pornit': _('Canalul de dinainte (%s) a pornit din nou.'),
            'fara_imagine': _('Canalul de dinainte (%s) a pornit, dar nu da imagine.'),
            'nepornit': _('Canalul de dinainte (%s) nu a pornit: tunerul e inca ocupat. Alege-l din nou.'),
        }
        if stare == 'depasit':
            self.repunere = None
            return
        self.repunere.update(stare=stare, mesaj=texte[stare] % nume, la=time.time())
        self.repunere['la_mono'] = _monoton()     # Age of the result in /dabt2; `la` remains the wall-clock time.

    def _verifica_tunerul(self):
        try:
            v = self._verificare
            if v is None or self.sesiune is None:
                return
            nav = self.sesiune.nav
            ref = nav.getCurrentlyPlayingServiceReference()
            curent = _ref_text(ref)
            if v['text'] is None:
                if not cere_tunerul(curent, v['purtator']):
                    self._verificare = None
                    return
                v['text'] = curent
            elif not aceeasi_ref(curent, v['text']):
                self._verificare = None
                self._noteaza_repunerea(v, 'depasit')
                return
            nr = self._tunerul_serviciului()
            if nr is None:
                jurnal.noteaza(self.et, 'dupa plecarea de pe 8001: imaginea nu spune tunerul serviciului, nu fac nimic')
                self._verificare = None
                self._noteaza_repunerea(v, 'pornit')
                return
            if nr >= 0 and self._rotorul_se_misca() and _monoton() - v['la'] < VERIFICARE_MAX_S:
                # Antenna is still rotating toward the channel's satellite: image cannot arrive yet.
                self._timer_verificare.start(int(VERIFICARE_PAS_S * 1000), True)
                return
            imagine = self._imaginea_serviciului() if nr >= 0 else None
            if nr >= 0 and imagine is not False:
                if v['rezap']:
                    jurnal.noteaza(self.et, 'dupa zap-ul dat din nou, %s are tunerul %d' % (curent[:80], nr))
                    _inchide_popup_acord()        # The occupied tuner window of the first startup is no longer true.
                self._verificare = None
                self._noteaza_repunerea(v, 'pornit')
                return
            if v['rezap'] and nr < 0:
                jurnal.noteaza(self.et, 'tot fara tuner si dupa zap-ul dat din nou (%s); opresc serviciul, ca alegerea '
                               'lui din nou sa-l porneasca' % curent[:80])
                self._verificare = None
                nav.stopService()             # Navigation forgets the service: OK on the same channel (list, web) starts it.
                self._mesaj_canal(ref, _('Canalul nu a pornit: tunerul e inca ocupat. Alege-l din nou.'))
                self._noteaza_repunerea(v, 'nepornit')
                return
            if v['rezap']:
                jurnal.noteaza(self.et, '%s are tunerul %d, dar tot fara imagine dupa zap-ul dat din nou; ecranul negru '
                               'spune de ce' % (curent[:80], nr))
                self._verificare = None
                self._noteaza_repunerea(v, 'fara_imagine')
                return
            v['rezap'] = True
            self.rezapuri += 1
            jurnal.noteaza(self.et, '%s la %.0f s dupa plecarea de pe 8001: %s; dau zap din nou, o singura data'
                           % ('FARA TUNER' if nr < 0 else 'FARA IMAGINE cu tunerul %d' % nr, _monoton() - v['la'],
                              curent[:80]))
            nav.stopService()
            nav.playService(ref)
            if self._verificare is v:
                self._timer_verificare.start(int(VERIFICARE_TUNER_S * 1000), True)
        except Exception:
            v, self._verificare = self._verificare, None
            try:
                self._noteaza_repunerea(v, 'depasit')   # No result: /dabt2 is no longer waiting.
            except Exception:
                self.repunere = None
            jurnal.eroare(self.et, 'verificarea tunerului dupa 8001')

    # ------------------------------------------------------------ startup protection (marker on disk)
    def _scrie_marcaj(self, text):
        # In the background (FRD, package 2186: open on flash held the main thread for 4.8 s at startup); order relative to
        # deletions is kept by marcaj.py.
        try:
            marcaj.scrie_in_fundal(self.profil.director, text, self._ultimul_strain, time.time(),
                                   marcaj.compat.monoton(), self._boot)
            self._marcaj_la = _monoton()          # Playback age (_redare_buna); wall-clock time and monotonic clock remain on disk.
        except Exception:
            self._marcaj_la = None
            jurnal.eroare(self.et, 'marcajul de pornire')

    def _sterge_marcaj(self, motiv):
        if self._marcaj_la is None:
            return
        self._marcaj_la = None
        et = self.et

        def sters(da):
            if da:
                jurnal.noteaza(et, 'marcaj de pornire sters (%s)' % motiv)
        try:
            marcaj.sterge_in_fundal(self.profil.director, sters)
        except Exception:
            jurnal.eroare(self.et, 'stergerea marcajului de pornire')

    def _pregateste_marcajul(self):
        """Starts reading the marker immediately; the interface thread does not touch the disk."""
        self._marcaj_verificat = False
        n = marcaj._urmatorul(self.profil.director)
        if not self.fundal_rece.lanseaza(self._citeste_marcajul, self._marcaj_citit, n):
            self._marcaj_citit(False, None)

    def _citeste_marcajul(self, n):
        # Order reservation is done in the main thread, before any zap
        # write. Slow reading does not hold the FRD number lock.
        boot = marcaj.boot_id()
        if not marcaj._ultimul(self.profil.director, n):
            return None, boot, n
        m = marcaj.citeste(self.profil.director)
        if not marcaj._ultimul(self.profil.director, n):
            m = None
        return m, boot, n

    def _sterge_marcajul_citit(self, n):
        # Only after accepting the result in the interface. A reinstallation
        # before the callback must still be able to read the marker from the disk.
        with marcaj._zavor_disc:
            if marcaj._ultimul(self.profil.director, n):
                try:
                    os.remove(marcaj.cale(self.profil.director))
                except OSError:
                    pass

    def _marcaj_citit(self, ok, rez):
        self._marcaj_verificat = True
        m, self._boot, n = rez if ok else (None, None, None)
        if not ok:
            jurnal.noteaza(self.et, 'marcajul de pornire nu a putut fi citit')
        self._verifica_marcajul(m)
        if m is not None:
            self.fundal_rece.lanseaza(self._sterge_marcajul_citit, None, n)
        asteptat, self._zap_rece = self._zap_rece, None
        if asteptat is not None and self.feed is None and self.stare == 'pregatire' and self.mod == 'zap':
            self.stare, self.mod = 'oprit', None
        if asteptat is not None and self.sesiune is not None:
            nav, playref, text = asteptat
            if aceeasi_ref(nav.getCurrentlyPlayingServiceReference(), text):
                nav.playService(playref, checkParentalControl=False, forceRestart=True)

    def _verifica_marcajul(self, m):
        """Only application in the interface. Recent marker = crash during startup."""
        if m is None:
            return
        if not marcaj.recent(m, time.time(), marcaj.compat.monoton(), self._boot):
            jurnal.noteaza(self.et, 'marcaj de pornire vechi, sters: %s' % m.get('ref'))
            return
        self._protectie = {'cheie': buchete.cheie_ref(m['ref']), 'inainte': m.get('inainte'),
                           'pana': marcaj.compat.monoton() + 300, 'ref': m['ref']}
        if not self._prima_alegere:
            self._protectie = None
        text_ref = compat.text_nativ(m['ref']) if compat.e_text(m['ref']) else str(m['ref'])   # 2.7: non-ASCII name.
        nume = text_ref.split(':', 10)[-1].split(':', 1)[-1] if text_ref.count(':') > 10 else text_ref
        jurnal.noteaza(self.et, 'PROTECTIE: enigma2 a murit cat pornea %s (marcaj de acum %d s); nu il pornesc automat'
                       % (m['ref'], max(0, time.time() - (m.get('t') or 0))))
        self._anunta(_('Pornirea postului %s a oprit interfata data trecuta. Nu l-am mai pornit automat.') % nume,
                     m.get('t'))

    def _refuza_pornirea_automata(self, nav, playref, text, protectie):
        jurnal.noteaza(self.et, 'PROTECTIE: nu pornesc automat %s; zap pe %s' % (text, protectie.get('inainte') or
                                                                                'nimic (stop)'))
        try:
            from enigma import eTimer
            t = eTimer()
            self._leaga('protectie', t, lambda: self._zap_inapoi(protectie.get('inainte'), text))
            t.start(0, True)
            self._timer_protectie = t
        except Exception:
            jurnal.eroare(self.et, 'protectia la pornire')
        return playref, True

    def _zap_inapoi(self, inainte, refuzat):
        self._timer_protectie = None
        try:
            nav = self.sesiune.nav
            if not aceeasi_ref(nav.getCurrentlyPlayingServiceReference(), refuzat):
                return          # The user has already chosen something else.
            if inainte:
                from enigma import eServiceReference
                nav.playService(eServiceReference(inainte))
            else:
                nav.stopService()
        except Exception:
            jurnal.eroare(self.et, 'zap-ul inapoi al protectiei')

    def _anunta(self, mesaj, t=None):
        from . import intrare
        intrare.arata_notita(mesaj, t)

    def extensie_inregistrare(self, nav, ref, *rest):
        try:
            # One of our channels written with an old port or in another audio format (e.g., in a timer created earlier)
            # is registered in the current format; another program is now listening on the old port.
            nou = buchete.ref_curenta(self.profil, _ref_text(ref))
            if nou is not None:
                return _ref_dupa_text(ref, nou)
        except Exception:
            jurnal.eroare(self.et, 'extensia de inregistrare (portul vechi)')
        try:
            tine = (self.tuner.tinut() or (self._prin_8001() and self.releu.ruleaza())
                    or self._pregatire_rece_pendenta())
            if tine and not self._inregistreaza_feed() and not self._simulare():
                text = _ref_text(ref)
                if '%3a//' not in text and '://' not in text:
                    if not fir.in_principal():
                        # The tuner cannot be yielded synchronously from another thread: it is yielded in the main thread, as soon as possible.
                        jurnal.noteaza(self.et, 'o inregistrare din alt fir cere tunerul: cedez in firul principal')
                        fir.programeaza(self.cedeaza, 'inregistrare', True)
                        return ref
                    jurnal.noteaza(self.et, 'o inregistrare cere tunerul: cedez')
                    self.cedeaza('inregistrare', opreste_serviciul=True)
        except Exception:
            jurnal.eroare(self.et, 'extensia de inregistrare')
        return ref

    def _pregatire_rece_pendenta(self):
        return (getattr(self, '_zap_rece', None) is not None or
                getattr(self, '_releu_dupa_inventar', None) is not None)

    def extensie_grup(self, nav, grup, liber, inregistrare=False):
        """Navigation.grupFaraTuner (0.7.7): none of the group's alternatives have a tuner, so zap and recording
        stopped before extensie_zap / extensie_inregistrare (TV on a channel via relay, zap on a group from another
        transponder: black screen, relay stopped only by the net, after ~10 s). Same rule as there, on the group's DVB
        alternatives (_yield_to_group). `liber` is not needed: in the image the carrier's 8001 sessions stop on the spot
        (_inchide_sesiunile_8001), and Navigation asks again for the extension. From another thread nothing is touched here:
        yielding is done in the main thread (_group_from_other_thread). Do not throw."""
        try:
            if grup is None:
                return
            if not fir.in_principal():
                # Attribute reads only, as in _zap_din_alt_fir.
                if self.stare != 'oprit' or self.tuner.canal is not None or self.releu._container is not None:
                    jurnal.noteaza(self.et, '%s din alt fir cere un grup de alternative: cedez in firul principal'
                                   % ('o inregistrare' if inregistrare else 'zap-ul'))
                    fir.programeaza(self._grup_din_alt_fir, nav, grup, inregistrare)
                return
            self._cedeaza_grupului(nav, grup, inregistrare)
        except Exception:
            jurnal.eroare(self.et, 'extensia grupului de alternative')

    def _cedeaza_grupului(self, nav, grup, inregistrare):
        """Main thread. On zap: relay stops when an alternative requests the tuner (cere_tunerul, like a foreign channel in
        _extensie_zap; in channel search, its failure). On a real recording: relay yields as in any recording (cedeaza,
        with stopping the channel on the TV if it was ours), but only when an alternative is of the carrier's tuner type:
        otherwise the relay's tuner would not be useful to it, and the channel on the TV would stop for nothing. Without a
        running relay, alternatives are not even read. -> True if the relay has stopped."""
        if self._inregistreaza_feed():
            return False
        if inregistrare:
            if not (self.tuner.tinut() or (self._prin_8001() and self.releu.ruleaza())
                    or self._pregatire_rece_pendenta()):
                return False
        elif self.stare == 'oprit':
            return False
        alternative = nav.alternativeDvb(grup)
        desc = ', '.join(buchete.cheie_ref(a) for a in alternative)[:300]
        if inregistrare:
            fel = _fel_tuner(self._ref_purtator) or 'sat'
            if not any(_fel_tuner(a) == fel for a in alternative):
                return False
            jurnal.noteaza(self.et, 'o inregistrare cere grupul de alternative (%s): cedez' % desc)
            self.cedeaza('inregistrare', opreste_serviciul=True)
            return True
        if not any(cere_tunerul(a, self._ref_purtator) for a in alternative):
            return False
        jurnal.noteaza(self.et, 'televizorul cere grupul de alternative (%s), care cere tunerul: opresc' % desc)
        self._anuleaza_reluarea()
        if self.mod == 'invata':
            self._ref_inainte = None
            self._esec(self._text_cautare_oprita())
        else:
            self.opreste('zap pe alt serviciu')
        return True

    def _grup_din_alt_fir(self, nav, grup, inregistrare):
        """In the main thread: group requested from another thread. Recording finds the tuner at the next timer
        attempt (after pause); on zap, if the TV remained off (Navigation did not find an alternative), the zap on the group
        is redone to pass through the extension again."""
        try:
            if not self._cedeaza_grupului(nav, grup, inregistrare) or inregistrare:
                return
            curent = _ref_text(nav.getCurrentlyPlayingServiceReference())
            if curent.strip():
                jurnal.noteaza(self.et, 'zap-ul pe grup din alt fir e depasit (acum ruleaza %s)' % curent[:80])
                return
            nav.playService(grup, forceRestart=True)
        except Exception:
            jurnal.eroare(self.et, 'grupul de alternative cerut din alt fir')

    @staticmethod
    def _rotorul_se_misca():
        try:
            from enigma import eDVBSatelliteEquipmentControl
            return bool(eDVBSatelliteEquipmentControl.getInstance().isRotorMoving())
        except Exception:
            return False

    @staticmethod
    def _simulare():
        """In Navigation.recordService, the local variable `simulate` says if it is just a check.
        If we cannot read it, we treat the request as a real recording (recording has priority)."""
        try:
            cadru = sys._getframe(2)
            for _pas in range(3):
                if cadru is None:
                    break
                if 'simulate' in cadru.f_locals:
                    return bool(cadru.f_locals['simulate'])
                cadru = cadru.f_back
        except Exception:
            pass
        return False

    def _eveniment(self, ev):
        """Only on images without zap extensions. Events come frequently: nothing heavy is done here."""
        if self._extensii or self._in_repornire:
            return
        if not fir.in_principal():
            fir.programeaza(self._eveniment, ev)
            return
        try:
            from enigma import iPlayableService
            if ev == iPlayableService.evEnd:
                if self.stare != 'oprit' and self.mod == 'zap':
                    tinea_8001 = self._tine_8001()
                    self.opreste('serviciul s-a oprit (imagine fara extensii de zap)')
                    if tinea_8001:
                        self._arma_verificarea(None)   # New service starts right now: just net at 9 s.
            elif ev == iPlayableService.evStart and self.stare == 'oprit' and self.sesiune is not None:
                ref = self.sesiune.nav.getCurrentlyPlayingServiceReference()
                parti = buchete.desparte_ref(self.profil, _ref_text(ref))
                if parti is None:
                    return
                feed, tp = self.cauta_feed(parti[0])
                if feed is not None:
                    self._scrie_marcaj(_ref_text(ref))
                    self._pregateste(feed, tp, ref, 'zap')
        except Exception:
            jurnal.eroare(self.et, 'evenimentul serviciului')

    # ------------------------------------------------------------ preparation
    def _pregatit_pentru(self, feed, tp):
        return (self.feed is not None and self.feed.get('id') == feed.get('id') and self._releu_gata
                and self.releu.ruleaza() and (self.tuner.prins_pe(tp) or self._prin_8001(feed)))

    def _pregateste(self, feed, tp, playref, mod):
        self._releu_pastrat = (mod == 'zap' and self.profil.tip == 't2' and self.releu.ruleaza()
                               and self.ultima_stare_releu.get('mod') == 'binar'
                               and self._prin_8001() and self._prin_8001(feed))
        self._cerere_purtator = None
        self._anuleaza_reluarea()
        if self.feed is not None and self.feed.get('id') != feed.get('id'):
            for abonament in self._abonamente_web:
                abonament['oprit'].set()
            self._abonamente_web = []
        self._ultimii_octeti = None
        self._date_la = 0.0
        self._ultimele_utile = None
        self._utile_de_la = self._utile_la = 0.0
        self._a_curs = False
        self._nota_pornire = False
        self._semnal_purtator = None
        if self._tine_tuner(feed):
            acelasi_tp = self.tuner.prins_pe(tp)
        else:
            acelasi_tp = self.tp is not None and tuner.cheie_transponder(self.tp) == tuner.cheie_transponder(tp)
        acelasi_feed = acelasi_tp and self.feed is not None and self.feed.get('id') == feed.get('id') \
            and self.releu.ruleaza()
        self.mod = mod
        self.eroare_lamedb = ''
        self.reparatie_invatare = ''
        self.stare = 'pregatire'
        self.feed, self.tp = feed, tp
        self._playref = playref
        self.ref_asteptat = _ref_text(playref) if playref is not None else None
        self._paza_abateri = 0
        self.fundal.opreste()
        if acelasi_feed:
            self._asteapta_releul()
        elif acelasi_tp:
            if self._prin_8001(feed):
                self.tuner.elibereaza()       # From EDI (raw channel) to ETI on the same transponder: 8001 requests the tuner.
            if not self._releu_pastrat:
                self.releu.opreste()
            self._releu_gata = False
            self._porneste_releul()
        elif self._prin_8001(feed):
            # 8001 (T2-MI, ETI): the tuner is taken by the enigma2 streamserver for the carrier; the other plugin and
            # one of our raw channels (previous EDI feed) must give it back.
            self.tuner.elibereaza()
            if not self._releu_pastrat:
                self.releu.opreste()
            # Image: the session of the previous feed (different transponder) stops on the spot, so the new relay finds the tuner
            # free at the first request (otherwise its request falls on an occupied tuner and resumes after a pause).
            if not self._releu_pastrat:
                self._inchide_sesiunile_8001('trecere pe alt feed')
            self._releu_gata = False
            self.coord.cere_tuner(self)
            self._porneste_releul()
        else:
            self.releu.opreste()
            self._releu_gata = False
            self.coord.cere_tuner(self)
            self._arata(_('Acord pe %s') % tuner.text_transponder(tp))
            if mod == 'web':
                self.tuner.acordeaza(tp, self._acord_gata, self._arata, fara_motor=True)
            else:
                self.tuner.acordeaza(tp, self._acord_gata, self._arata)
        if mod == 'zap':
            self._porneste_paza()

    def _acord_gata(self, ok, mesaj):
        if self.stare != 'pregatire':
            return
        if not ok:
            self._esec(_('Nu pot receptiona transponderul: %s') % mesaj)
            return
        self._porneste_releul()

    def _porneste_releul(self):
        date = dict((k, v) for k, v in self.tp.items() if k not in ('feeduri', 'sursa'))
        date.update(dict((k, v) for k, v in self.feed.items() if k != 'sursa'))
        date.update({'http_port': self.profil.port, 'port_control': self.profil.port_control, 'adapter': 0, 'demux': 0,
                     'frontend': self.tuner.slot, 'plugin': self.nume})
        if self._prin_8001():
            # New feed: its carrier is found and written now, before the relay (the streamserver must know it). Both run
            # in the background (FRD, package 2186: for the abertis type, finding reads the entire lamedb, 8-11 s on
            # the main thread with a large list); relay starts from callback, in the main thread.
            feed_id = self.feed.get('id')
            self._cerere_purtator = date
            if self.profil.tip == 't2':
                self._arata(_('Se pregătește canalul DVB-T2...'))
            def pregateste(lista, tp, feed, active, tip):
                # Verification runs after taking the lock, including when
                # the same feed was requested again between two zaps.
                if (self._cerere_purtator is not date or self.stare != 'pregatire'
                        or self.feed is None or self.feed.get('id') != feed_id):
                    return None, None
                return _purtator_si_lamedb(lista, tp, feed, active, tip)
            if not self.fundal_disc.lanseaza(_sub_zavor, lambda ok, r: self._purtator_scris(ok, r, feed_id, date),
                                             pregateste, self.lista(), self.tp, self.feed,
                                             self.feeduri_active(plus=self.feed), self.profil.tip):
                self._esec(_('Eroare interna.'))
            return
        self._lanseaza_releul(date)

    def _purtator_scris(self, ok, rez, feed_id, date):
        if (date is not getattr(self, '_cerere_purtator', None) or self.stare != 'pregatire'
                or self.feed is None or self.feed.get('id') != feed_id):
            return
        self._cerere_purtator = None
        purtator, r = rez if ok and isinstance(rez, tuple) and len(rez) == 2 else (False, None)
        if purtator is None:
            self._esec(_('Eroare interna.'))
            return
        if not ok or not isinstance(r, dict) or r.get('eroare'):
            self.eroare_lamedb = text_lamedb(r if isinstance(r, dict) else {'eroare': True})
            self._esec(self.eroare_lamedb)
            return
        self.eroare_lamedb = ''
        if r.get('schimbat'):
            from . import lamedb
            lamedb.reincarca_servicii()          # Native reload must run on the main thread.
        if r.get('reparat'):
            if self.mod == 'zap':
                self._popup(text_lamedb(r))
            elif self.mod == 'invata':
                self.reparatie_invatare = text_lamedb(r)
        date['purtator_ref'] = purtator['ref']
        date['ref_8001'] = purtator['ref']      # This reads the relay (surse.ref_purtator).
        self._ref_purtator = purtator['ref']
        self._purtator_jurnal = _purtator_in_jurnal(purtator)
        self._uita_refuzurile()                 # 8001 refusals are counted from the start of this relay.
        date['url_8001'] = 'http://127.0.0.1:8001/%s' % purtator['ref']
        # Motorized antenna: the relay (t2mi_decap -w, surse.CititorHttp) holds the 8001 session as long as sec.cpp can rotate the
        # antenna (tuner.termen_8001); otherwise it would close it at 90 s and the motor would stop halfway, every time.
        termen = tuner.termen_8001(self.tp, date.get('termen_8001'))
        if termen:
            date['termen_8001'] = termen
            jurnal.noteaza(self.et, 'satelitul se primeste prin motor: releul asteapta primele date cel mult %d s'
                           % termen)
        self._lanseaza_releul(date)

    def _setare_sunet(self):
        """DAB+ audio decoding chosen in the DAB screen (automatic / board / software), for the relay."""
        try:
            from . import captura
            return str(captura.configureaza().sunet.value)
        except Exception:
            return 'automat'

    def sunet_schimbat(self, valoare):
        """Setting "DAB+ audio decoding" changed (TV or web): the running DAB relay takes it immediately (GET
        /sunet/<value>, in the background); one started later reads it from the feed."""
        if self.profil.tip != 'dab' or not self.releu.ruleaza():
            return

        def gata(ok, raspuns):
            jurnal.noteaza(self.et, 'decodarea sunetului: %s -> %s' % (valoare, raspuns if ok else 'releul nu raspunde'))
        self.fundal.lanseaza(fundal.cere_json, gata, self.profil.url_releu('/sunet/%s' % valoare))

    def _lanseaza_releul(self, date):
        inventar = getattr(self, '_inventar', None)
        if inventar is not None:
            self._releu_dupa_inventar = (self.feed.get('id'), date)
            inventar.cere_prioritate()
            return
        if self.profil.tip == 'dab':
            date['sunet'] = self._setare_sunet()
        try:
            buchete.scrie_atomic(self.profil.fisier_feed(), json.dumps(date, ensure_ascii=False).encode('utf-8'))
        except Exception:
            jurnal.eroare(self.et, 'fisierul feed-ului')
            self._esec(_('Nu pot scrie in /tmp.'))
            return
        script = os.path.join(self.cale_plugin, 'motor', self.profil.releu)
        if getattr(self, '_releu_pastrat', False) and self.releu.reincarca():
            self._asteapta_releul()
            return
        self._releu_pastrat = False
        # NO redirects (>/dev/null, 2>file): a closed pipe makes enigma2 wait blockingly for the process in the
        # main thread (see releu_http.muta_erorile). The error file is opened by the relay, from HDS_ERORI. interpreter:
        # python3 when it exists on the receiver, otherwise python (images only with 2.7); found once, without
        # subprocess (compat.interpretor_python), so nothing blocking in the main thread.
        prioritate = '' if self.profil.tip == 't2' else 'nice -n 10 '
        comanda = 'exec env HDS_ERORI=%s %s%s %s %s --inactiv %d' % (
            self.profil.fisier_erori_releu(), prioritate, compat.interpretor_python(), script, self.profil.fisier_feed(),
            INACTIV_RELEU_S)
        self._arata(_('Pornesc %s') % (self.feed.get('nume') or self.feed.get('id')))
        if self.profil.tip == 't2':
            try:
                os.remove(STAT_T2)              # Previous relay statistics: flux_criptat reads only its own.
            except OSError:
                pass
        if not self.releu.porneste(comanda):
            self._esec(_('Releul nu a pornit.'))
            return
        self._asteapta_releul()

    def _asteapta_releul(self):
        self._releu_gata = False
        self._termen = _monoton() + TERMEN_RELEU_S
        self._releu_pornit_la = _monoton()
        if self._timer_asteptare is None:
            from enigma import eTimer
            self._timer_asteptare = eTimer()
            self._leaga('asteptare', self._timer_asteptare, self._pas_asteptare)
        self._pas_rapid = True
        self._timer_asteptare.start(PAS_RAPID_MS, False)

    def _cale_gata(self):
        fid = buchete._curata_id(self.feed.get('id'))
        if self.profil.tip == 't2' and self.mod == 'zap':
            # T2: order proven on the receiver: the player starts as soon as the relay listens; the
            # relay requests 8001, the streamserver rotates the antenna and tunes, enigma2 waits for data without giving
            # up. So "ready" = relay responds, not "has services". Services are learned afterwards, in the background.
            return '/stare'
        if self.profil.tip == 'dab':
            return '/dab/%s/lista' % fid
        return '/t2/%s/%d/servicii' % (fid, buchete._int(self.feed.get('plp'), 0))

    def _pas_asteptare(self):
        try:
            if self.stare != 'pregatire' or self.feed is None:
                self._opreste_timer(self._timer_asteptare)
                return
            if getattr(self, '_pas_rapid', False) and _monoton() - self._releu_pornit_la >= PAS_RAPID_S:
                self._pas_rapid = False
                self._timer_asteptare.start(PAS_ASTEPTARE_MS, False)   # After the first few seconds, the previous step.
            if self._prin_8001() and self._rotorul_se_misca():
                # The streamserver rotates the antenna: the timeout only runs after it has stopped.
                self._termen = max(self._termen, _monoton() + 20)
                self.rotire = True
                self._arata(_('Se roteste antena'))
            else:
                self.rotire = False
            pornit_la = getattr(self, '_releu_pornit_la', None)
            if (self.profil.tip == 't2' and self.mod == 'invata' and pornit_la is not None
                    and _monoton() - pornit_la >= CRIPTAT_DUPA_S and flux_criptat(prag=CRIPTATE_SIGUR)):
                self._esec(text_flux_criptat(self.feed))
                return
            if _monoton() > self._termen:
                nume = self.feed.get('nume') or self.feed.get('id')
                if self.profil.tip == 't2' and flux_criptat():
                    # Data is coming, but all PID packets have encryption bits: it is not a signal loss.
                    self._esec(text_flux_criptat(self.feed))
                    return
                # Zap via 8001 (DAB+ waits here for the channel list, so the data): the antenna is no longer rotating (rotation
                # moves the timeout higher), so the channel resumes by itself after a pause.
                self._esec_cu_reluare(_('Releul nu a primit date de la %s.') % nume,
                                      _('Releul nu a primit date de la %s. Incerc din nou singur peste %d min.'))
                return
            if self._tuner_8001_refuzat():
                return
            if self.fundal.in_curs() == 0:
                self.fundal.lanseaza(fundal.cere_json, self._raspuns_releu, self.profil.url_releu(self._cale_gata()))
        except Exception:
            jurnal.eroare(self.et, 'asteptarea releului')
            self._esec(_('Eroare interna.'))

    @staticmethod
    def _servicii_din(raspuns):
        if isinstance(raspuns, list):
            return raspuns
        if isinstance(raspuns, dict):
            for k in ('posturi', 'servicii', 'lista'):
                if isinstance(raspuns.get(k), list):
                    return raspuns[k]
        return []

    def _raspuns_releu(self, ok, raspuns):
        if self.stare != 'pregatire' or self.feed is None:
            return
        if not ok:
            return   # The relay is still starting; we keep trying until the timeout.
        if self.profil.tip == 't2' and self.mod == 'zap':
            if not isinstance(raspuns, dict):
                return
            if (getattr(self, '_releu_pastrat', False)
                    and raspuns.get('feed') != buchete._curata_id(self.feed.get('id'))):
                return
            self._releu_pastrat = False
            self.ultima_stare_releu = raspuns
            self._opreste_timer(self._timer_asteptare)
            self._releu_gata = True
            self._servicii_cerute = False
            self._asteapta_prime_date_pana = _monoton() + PRIMELE_DATE_S
            # The player starts before the data (tuning and rotation are done by the 8001 session): the note "Starting..."
            # remains on the screen until the first data arrives or the image appears, so the black screen does not remain empty.
            self._arata_pornesc()
            self._porneste_playerul()
            return
        servicii = self._servicii_din(raspuns)
        if not servicii:
            return
        self._opreste_timer(self._timer_asteptare)
        self._releu_gata = True
        if self.mod == 'invata':
            if self._scriere_invatare is not None:
                return
            token = self._scriere_invatare = object()
            def salvate(ok, numar, baza=None):
                if self._scriere_invatare is not token or self.mod != 'invata':
                    return
                self._scriere_invatare = None
                if baza and baza.get('eroare'):
                    self.eroare_lamedb = text_lamedb(baza)
                    self._invatare_gata(False, self.eroare_lamedb)
                    return
                if baza and baza.get('reparat'):
                    self.reparatie_invatare = text_lamedb(baza)
                self._invatare_gata(ok, numar if ok else _('Programele au fost citite, dar nu au putut fi salvate. Incearca din nou.'))
            self._memoreaza_servicii(servicii, salvate)
            return
        self._memoreaza_servicii(servicii)
        self._ascunde()
        self._web_gata()
        if self.mod == 'web':
            self.stare = 'canta'
            self._scrie_receptie(fortat=True)
            self._porneste_paza()
            return
        self._porneste_playerul()

    def _porneste_playerul(self):
        nav = self.sesiune and self.sesiune.nav
        if nav is None:
            self.opreste('fara sesiune')
            return
        curent = _ref_text(nav.getCurrentlyPlayingServiceReference())
        if not aceeasi_ref(curent, self.ref_asteptat):
            self.opreste('utilizatorul a plecat in timpul pregatirii')
            return
        self.stare = 'canta'
        jurnal.noteaza(self.et, 'gata, pornesc playerul pe %s' % self.ref_asteptat)
        self._player_la = _monoton()
        self._reluat_dupa_date = False
        self._fara_imagine_notat = False
        self._criptat_spus = False
        # Before the player: the bar reads receptie.json at most once every 2 s, and the PMT can arrive during this time.
        self._scrie_receptie(fortat=True)
        self._in_repornire = True
        try:
            nav.playService(self._playref, checkParentalControl=False, forceRestart=True)
        finally:
            self._in_repornire = False

    def _scrie_receptie(self, fortat=False):
        """/tmp/hdsatelit/receptie.json for skin: at channel startup and then at most every 2 s (from watchdog)."""
        if self.stare != 'canta' or self.feed is None or self.mod not in ('zap', 'web'):
            return
        acum = _monoton()
        if not fortat and acum - self._receptie_la < receptie.PAS_S:
            return
        self._receptie_la = acum
        try:
            receptie.scrie(self.receptie_web(self.ref_asteptat))
            self._receptie_scrisa = True
        except Exception:
            jurnal.eroare(self.et, 'receptie.json')

    def receptie_web(self, ref):
        """Data from memory for the channel requested by the browser. No HTTP, files, or board reads."""
        if self.feed is None or self.tp is None:
            return None
        fid = buchete._curata_id(self.feed.get('id'))
        parti = buchete.desparte_ref(self.profil, ref or '')
        if parti is None or parti[0] != fid:
            return None
        sid = parti[1] if self.profil.tip == 'dab' else None
        post = next((s for s in self._servicii_cache.get(fid) or []
                     if isinstance(s, dict) and buchete._int(s.get('sid'), -1) == sid), None)
        if self._tine_tuner():
            semnal, slot = self.tuner.semnal(), self.tuner.slot
        else:
            fe = self._frontend_purtator
            semnal, slot = self._semnal_purtator, (fe[1] if fe is not None else None)
        return receptie.compune(self.profil.tip, ref, self.feed, self.tp, sid, post,
                               self.ultima_stare_releu, semnal,
                               self._ref_purtator if self._prin_8001() else None, time.time(), slot)

    def _text_cautare_oprita(self):
        """Message when channel/program search ("learn" mode) stops before the end."""
        if self.profil.tip == 'dab':
            return _('Cautarea posturilor s-a oprit.')
        return _('Cautarea programelor s-a oprit.')

    def _esec(self, mesaj):
        jurnal.noteaza(self.et, mesaj)
        mod = self.mod
        self.opreste(mesaj)
        if mod == 'invata':
            self._invatare_gata(False, mesaj)
        elif mod != 'web':
            self._popup(mesaj)

    # ------------------------------------------------------------ resumption after a real failure on 8001
    def _esec_cu_reluare(self, mesaj, mesaj_reluare):
        """Failure of a channel started by a human via 8001 (antenna stopped, data still not coming): like _esec (relay stopped,
        tuner released), but the channel left on the screen starts again by itself after RELUARE_PAUZE_S. mesaj_reluare:
        same message with minutes until resumption (%s name, %d minutes). Outside of zap via 8001: simple _esec."""
        if self.mod != 'zap' or not self._prin_8001() or self.feed is None or self.tp is None or self._playref is None:
            self._esec(mesaj)
            return
        pauza = RELUARE_PAUZE_S[min(self._reluari, len(RELUARE_PAUZE_S) - 1)]
        reluare = {'feed': self.feed, 'tp': self.tp, 'playref': self._playref, 'text': self.ref_asteptat,
                   'pauza_s': pauza}
        nume = self.feed.get('nume') or self.feed.get('id')
        self._esec(mesaj_reluare % (nume, max(1, int(round(pauza / 60.0)))))
        self._reluari += 1
        try:
            if self._timer_reluare is None:
                from enigma import eTimer
                self._timer_reluare = eTimer()
                self._leaga('reluare', self._timer_reluare, self._pas_reluare)
            self._reluare = reluare
            self._timer_reluare.start(int(pauza * 1000), True)
            jurnal.noteaza(self.et, 'reiau canalul peste %d s (reluarea %d)' % (pauza, self._reluari))
        except Exception:
            self._reluare = None
            jurnal.eroare(self.et, 'reluarea dupa esec')

    def _anuleaza_reluarea(self):
        """A resumption that was waiting no longer starts (human chose a channel, different start): pauses start again from the first one."""
        if self._reluare is not None:
            self._reluare = None
            self._reluari = 0
            self._opreste_timer(self._timer_reluare)

    def _reluarea_inca_are_rost(self, r):
        """The resumed channel is still the current service, and the controller does nothing else (human did not change the channel, receiver
        is not in standby: there the service is stopped)."""
        if r is None or self._reluare is not r or self.stare != 'oprit' or self.sesiune is None:
            return False
        try:
            curent = _ref_text(self.sesiune.nav.getCurrentlyPlayingServiceReference())
        except Exception:
            return False
        return aceeasi_ref(curent, r['text'])

    def _pas_reluare(self):
        """Resumption timer: first driver memory (in the background), then channel startup."""
        try:
            r = self._reluare
            if not self._reluarea_inca_are_rost(r):
                if r is not None:
                    jurnal.noteaza(self.et, 'reluarea nu mai are rost (alt canal sau receptorul in asteptare)')
                self._reluare = None
                self._reluari = 0
                return
            self.fundal.lanseaza(sesiuni8001.stare, lambda ok, st: self._reluare_dupa_memorie(r, ok, st))
        except Exception:
            self._reluare = None
            jurnal.eroare(self.et, 'reluarea dupa esec')

    def _reluare_dupa_memorie(self, r, ok, st):
        try:
            if not self._reluarea_inca_are_rost(r):
                if self._reluare is r:
                    self._reluare = None
                return
            self._reluare = None
            if ok and isinstance(st, dict) and st.get('trebuie_repornit'):
                jurnal.noteaza(self.et, 'nu reiau canalul: %s' % st.get('motiv'))
                self._reluari = 0
                return
            self.reluari_facute += 1
            jurnal.noteaza(self.et, 'reiau canalul dupa %d s: %s' % (r['pauza_s'], (r['text'] or '')[:100]))
            reluari = self._reluari
            self._pregateste(r['feed'], r['tp'], r['playref'], 'zap')
            self._reluari = reluari
        except Exception:
            jurnal.eroare(self.et, 'reluarea dupa esec')

    # ------------------------------------------------------------ guard
    def _porneste_paza(self):
        if self._timer_paza is None:
            from enigma import eTimer
            self._timer_paza = eTimer()
            self._leaga('paza', self._timer_paza, self._pas_paza)
        self._timer_paza.start(PAZA_MS, False)

    def _pas_paza(self):
        try:
            if self.mod == 'web':
                self._pas_paza_web()
                return
            if self.stare in ('oprit', 'tinut') or self.mod != 'zap':
                self._opreste_timer(self._timer_paza)
                return
            if self._amanat is not None:
                return                   # Deferred zap on another feed: current reference is its own, not the current relay's.
            nav = self.sesiune and self.sesiune.nav
            curent = _ref_text(nav.getCurrentlyPlayingServiceReference()) if nav else ''
            if not aceeasi_ref(curent, self.ref_asteptat):
                self._paza_abateri += 1
                if self._paza_abateri == 1:
                    # Proof on the receiver for defect 9: what form the current reference has compared to the expected one.
                    asteptat = self.ref_asteptat
                    asteptat = compat.text_nativ(asteptat) if compat.e_text(asteptat) else _ref_text(asteptat)
                    jurnal.noteaza(self.et, 'paza: alta referinta, curent=%s asteptat=%s'
                                   % (compat.text_nativ(curent or '')[:80], (asteptat or '')[:80]))
                if self._paza_abateri >= ABATERI_MAX:
                    if self._inregistreaza_feed():
                        self.mod = 'web'
                    elif self._poate_tine(curent):
                        # Stop without zap (stop, standby): ABATERI_MAX steps have already passed.
                        self._tine('serviciul nostru nu mai ruleaza',
                                   max(PAZA_MS / 1000.0, TINERE_8001_S - ABATERI_MAX * PAZA_MS / 1000.0))
                    else:
                        self.opreste('serviciul nostru nu mai ruleaza')
                return
            self._paza_abateri = 0
            acum = _monoton()
            if (self.stare == 'canta' and self.profil.tip == 't2' and not getattr(self, '_criptat_spus', True)
                    and acum - getattr(self, '_player_la', acum) >= CRIPTAT_DUPA_S and self.latime_video() <= 0
                    and flux_criptat(prag=CRIPTATE_SIGUR)):
                # B46 (Silviu, forum 683, Abertis 30W on SF8008): a BISS stream without its key in the access module
                # leaves the screen black, without a word (measured on the SF8008 test receiver: 178935 encrypted packets, 0 output). Once
                # per startup, same phrase as at search; channel remains on (key can come from the access module).
                self._criptat_spus = True
                nume = self.feed.get('nume') or self.feed.get('id') if self.feed else ''
                jurnal.noteaza_criptat(self.et, nume)
                self._popup(text_flux_criptat(self.feed))
            if self.stare == 'canta' and self.fundal.in_curs() == 0 and acum - self._stare_la >= PAZA_STARE_S:
                self._stare_la = acum
                self.fundal.lanseaza(fundal.cere_json, self._stare_paza, self.profil.url_releu('/stare'))
            if self.stare == 'canta' and self._tine_tuner():
                self.tuner.reimprospateaza()     # Signal for receptie.json and capture, read in the background.
            elif self.stare == 'canta' and self._prin_8001():
                self._citeste_semnalul_purtatorului(acum)
            if self._nota_pornire and self.latime_video() > 0:
                self._nota_pornire = False       # Image arrived before the first /status read with data.
                self._ascunde()
            if self.stare == 'canta' and self.ultima_stare_releu:
                self._scrie_receptie()           # At 2 s with fresh signal; relay status is the one from the last /status.
        except Exception:
            jurnal.eroare(self.et, 'paza')

    def _pas_paza_web(self):
        """Only feed status and signal. Does not read the TV player and does not resume tuning."""
        if self.stare != 'canta' or not self._abonamente_web:
            return
        acum = _monoton()
        if self.fundal.in_curs() == 0 and acum - self._stare_la >= PAZA_STARE_S:
            self._stare_la = acum
            self.fundal.lanseaza(fundal.cere_json, self._stare_paza_web, self.profil.url_releu('/stare'))
        if self._tine_tuner():
            self.tuner.reimprospateaza()
        else:
            self._citeste_semnalul_purtatorului(acum)
        self._scrie_receptie()

    def _stare_paza_web(self, ok, raspuns):
        if self.mod == 'web' and self.stare == 'canta' and ok and isinstance(raspuns, dict):
            self.ultima_stare_releu = raspuns
            self._scrie_receptie()

    def _prag_fara_date(self):
        return 8.0 if self.profil.tip == 'dab' else 5.0

    def _numara_utile(self, r, acum):
        """T2 without signal (seen on 53E): bytes entered from 8001 can increase without any useful data,
        and the startup marker was deleted as after a good playback. Here we count what comes out of the relay: T2 bytes
        out of decapsulators, DAB frames. If /status does not have these fields (old relay), nothing is counted."""
        utile = None
        try:
            if self.profil.tip == 't2':
                dec = r.get('decapsulatoare')
                if isinstance(dec, dict) and dec:
                    utile = sum(int(d.get('iesit') or 0) for d in dec.values() if isinstance(d, dict))
            else:
                cadre = r.get('cadre')
                if isinstance(cadre, int) and not isinstance(cadre, bool):
                    utile = cadre
        except (TypeError, ValueError, AttributeError):
            utile = None
        if utile is None:
            return
        if self._ultimele_utile is not None and utile > self._ultimele_utile:
            if not self._utile_de_la:
                self._utile_de_la = acum
            self._utile_la = acum
        self._ultimele_utile = utile

    def _pe_placa(self):
        """Current channel is played through the board (type 1 with http source, eHdsFluxHttp): T2, and DAB in TS form. Then the
        program (PAT/PMT) can be read from the service; at 4097 (servicemp3) it cannot."""
        if self.profil.tip == 't2':
            return True
        return _ref_text(self.ref_asteptat or '').split(':', 1)[0] == '1'

    def _are_program(self):
        """Does the current service have the program table (PMT found after PAT)? True / False; None if it cannot be determined."""
        try:
            from enigma import iServiceInformation
            s = self.sesiune.nav.getCurrentService()
            info = s and s.info()
            if not info:
                return None
            return int(info.getInfo(iServiceInformation.sPMTPID)) > 0
        except Exception:
            return None

    def _reia_dupa_date_tarzii(self, acum):
        """T2 and DAB on board (_pe_placa): player starts when the relay responds, sometimes before data; enigma2 searches
        for PAT only PAT_TERMEN_S. A single decision on player startup, taken after service status, not after clock:
        at RELUARE_DUPA_S from startup, with useful data flowing, service without program table (sPMTPID) lost the
        PAT, so the player starts once again on the same reference (relay and 8001 session remain). With the program
        found, image or sound works and nothing is touched; without response from info, nothing is
        restarted."""
        if (not self._pe_placa() or self.mod != 'zap' or self._reluat_dupa_date or not self._player_la
                or not self._utile_de_la or acum - self._player_la < RELUARE_DUPA_S):
            return
        self._reluat_dupa_date = True
        nav = self.sesiune and self.sesiune.nav
        if nav is None or not aceeasi_ref(nav.getCurrentlyPlayingServiceReference(), self.ref_asteptat):
            return
        are = self._are_program()
        if are is not False:
            if are is None:
                jurnal.noteaza(self.et, 'starea programului nu se poate citi; playerul ramane cum e')
            return
        self.reluari_dupa_date += 1
        jurnal.noteaza(self.et, 'la %.0f s dupa pornirea playerului serviciul n-are inca programul (PAT pierdut, date '
                       'de la %.0f s): il pornesc din nou pe %s'
                       % (acum - self._player_la, self._utile_de_la - self._player_la, (self.ref_asteptat or '')[:80]))
        self._in_repornire = True
        try:
            nav.playService(self._playref, checkParentalControl=False, forceRestart=True)
        finally:
            self._in_repornire = False

    def _reporneste_dupa_aruncare(self, r, acum):
        """T2 on board: clienti_aruncati from /status increased since the current player startup and the relay has no
        more clients => player was not reading and was thrown; I start it again on the spot on the same reference (see
        REPORNIRI_ARUNCARE_MAX). True if it started it (current watchdog stops here)."""
        if self.profil.tip != 't2' or self.mod != 'zap' or not self._pe_placa() or not self._player_la:
            return False
        n = r.get('clienti_aruncati') if isinstance(r, dict) else None
        if not isinstance(n, int) or isinstance(n, bool):
            return False
        if self._aruncati_player_la != self._player_la:
            # A new player startup: previous throws (old player, at zap) are not counted.
            self._aruncati_player_la = self._player_la
            self._aruncati_vazuti = n
            return False
        vechi, self._aruncati_vazuti = self._aruncati_vazuti, n
        if vechi is None or n <= vechi or r.get('clienti'):
            return False
        self._reporniri_aruncare = [t for t in self._reporniri_aruncare if acum - t < REPORNIRI_ARUNCARE_S]
        if len(self._reporniri_aruncare) >= REPORNIRI_ARUNCARE_MAX:
            jurnal.noteaza(self.et, 'releul a aruncat iar playerul (clienti_aruncati %d -> %d), dupa %d porniri in %d s: '
                           'nu-l mai pornesc din nou' % (vechi, n, len(self._reporniri_aruncare), REPORNIRI_ARUNCARE_S))
            return False
        nav = self.sesiune and self.sesiune.nav
        if nav is None or not aceeasi_ref(nav.getCurrentlyPlayingServiceReference(), self.ref_asteptat):
            return False
        self._reporniri_aruncare.append(acum)
        self.reporniri_dupa_aruncare += 1
        jurnal.noteaza(self.et, 'releul a aruncat playerul (nu mai citea; clienti_aruncati %d -> %d, la %.0f s dupa '
                       'pornirea lui): il pornesc din nou pe %s' % (vechi, n, acum - self._player_la,
                                                                   (self.ref_asteptat or '')[:80]))
        self._player_la = _monoton()
        self._reluat_dupa_date = False
        self._fara_imagine_notat = False
        self._in_repornire = True
        try:
            nav.playService(self._playref, checkParentalControl=False, forceRestart=True)
        finally:
            self._in_repornire = False
        return True

    def _noteaza_fara_imagine(self, acum):
        """T2 on board: at RELUARE_DUPA_S from player startup, with useful data flowing, program found and a video PID, but
        no image: a single line in the log at player startup. This is what a video decoder that didn't start looks like
        (in kernel: "VDEC_Chan_Create ... no memory" in /home/root/logs/messages), distinct from a stream that
        doesn't arrive. Nothing is restarted: a restart doesn't help when the decoder doesn't find its memory."""
        if (self._fara_imagine_notat or self.profil.tip != 't2' or self.mod != 'zap' or not self._player_la
                or not self._utile_de_la or acum - self._player_la < RELUARE_DUPA_S):
            return
        if self._are_program() is not True or self._imaginea_serviciului() is not False:
            return
        self._fara_imagine_notat = True
        jurnal.noteaza(self.et, 'fara imagine la %.0f s dupa pornirea playerului, cu programul gasit si datele '
                       'curgand: decodorul video nu da imagine (%s)' % (acum - self._player_la,
                                                                        (self.ref_asteptat or '')[:80]))

    def _redare_buna(self, acum):
        """Does playback run for REDARE_BUNA_S with real data? With the useful data counter: it has increased for that long
        and is still increasing. Without it (old relay): after bytes from /status, as before. On board (_pe_placa) and service
        must also have the program (PMT found): relay data alone does not say the decoder receives them."""
        if self._pe_placa() and self._are_program() is False:
            return False
        if self._ultimele_utile is not None:
            return (bool(self._utile_de_la) and acum - self._utile_la <= 2 * PAZA_STARE_S
                    and acum - max(self._marcaj_la, self._utile_de_la) >= marcaj.REDARE_BUNA_S)
        return acum - max(self._marcaj_la, self._flux_de_la) >= marcaj.REDARE_BUNA_S

    def _stare_paza(self, ok, r):
        """Relay watchdog: no new bytes for N seconds (DAB 8, T2 5) while playing = retune and new relay."""
        if self.stare != 'canta':
            return
        agatat = False
        if not ok or not isinstance(r, dict):
            if not self.releu.ruleaza():
                return   # the fallen relay is caught by the process supervisor
            r = {}       # Process is alive but /status does not respond (relay hung): counted as no bytes.
            agatat = True
        else:
            self.ultima_stare_releu = r
            self._scrie_receptie()
        acum = _monoton()
        if self._prin_8001():
            if self._rotorul_se_misca():
                # Antenna rotates for streamserver: not a lack of data, just waiting (no other zap).
                self.rotire = True
                self._asteapta_prime_date_pana = max(self._asteapta_prime_date_pana, acum + 30)
                self._arata(_('Se roteste antena'))
                return
            if self.rotire:
                self.rotire = False
                if self._nota_pornire:
                    self._arata_pornesc()
                else:
                    self._ascunde()
            if not self._a_curs and self._tuner_8001_refuzat():
                return
        self._numara_utile(r, acum)
        if self._reporneste_dupa_aruncare(r, acum):
            return
        self._reia_dupa_date_tarzii(acum)
        self._noteaza_fara_imagine(acum)
        octeti = r.get('octeti', r.get('octeti_intrare'))
        if isinstance(octeti, (int, float)) and not isinstance(octeti, bool):
            curg = self._ultimii_octeti is not None and octeti != self._ultimii_octeti
            self._ultimii_octeti = octeti
        else:
            debit = r.get('debit_kbit', r.get('debit'))
            curg = isinstance(debit, (int, float)) and debit > 0
        if curg:
            self._a_curs = True
            if self._nota_pornire:
                self._nota_pornire = False
                self._ascunde()
            if self.profil.tip == 't2' and not self._servicii_cerute and self.feed is not None:
                self._servicii_cerute = True
                fid = buchete._curata_id(self.feed.get('id'))
                cale = '/t2/%s/%d/servicii' % (fid, buchete._int(self.feed.get('plp'), 0))
                self.fundal.lanseaza(fundal.cere_json, self._servicii_venite, self.profil.url_releu(cale))
            self._asteapta_prime_date_pana = 0.0
            if not self._date_la:
                self._flux_de_la = acum
            self._date_la = acum
            if self._reincercari_date and acum - self._flux_de_la >= LINISTE_RESETARE_S:
                self._reincercari_date = 0
            if self._reluari and acum - self._flux_de_la >= LINISTE_RESETARE_S:
                self._reluari = 0         # Data has been running for a minute: a future resumption starts again with the short pause.
            if self._marcaj_la is not None and self._redare_buna(acum):
                self._sterge_marcaj('redarea merge de %d s' % marcaj.REDARE_BUNA_S)
            return
        if not self._date_la:
            if self._asteapta_prime_date_pana and acum < self._asteapta_prime_date_pana:
                return   # T2: first bytes may be delayed while the streamserver tunes
            self._date_la = acum
        if self._prin_8001() and not agatat:
            # Relay responds and reconnects by itself to 8001 (with session limit): a new relay would mean another
            # session (4 MB lost in driver). Gives up after FARA_DATE_8001_S, without restarts.
            if acum - self._date_la < FARA_DATE_8001_S:
                return
            nume = self.feed.get('nume') or self.feed.get('id')
            jurnal.noteaza(self.et, 'fara date de %.0f s pe 8001 (releul raspunde, %s): renunt%s'
                           % (acum - self._date_la, 'au venit date' if self._a_curs else 'niciun octet',
                              self._purtator_jurnal))
            self._reincercari_date = 0
            # Antenna no longer rotates (otherwise it would wait above), so the failure is real: channel resumes after a pause.
            if self._a_curs:
                self._esec_cu_reluare(_('Nu mai vin date de la %s. Tunerul a fost eliberat.') % nume,
                                      _('Nu mai vin date de la %s. Incerc din nou singur peste %d min.'))
            else:
                self._esec_cu_reluare(_('Nu au venit date de la %s. Tunerul a fost eliberat.') % nume,
                                      _('Nu au venit date de la %s. Incerc din nou singur peste %d min.'))
            return
        if acum - self._date_la < self._prag_fara_date():
            return
        self._reincercari_date += 1
        jurnal.noteaza(self.et, 'fara date de %.0f s, incercarea %d' % (acum - self._date_la,
                                                                        self._reincercari_date))
        if self._reincercari_date > REINCERCARI_DATE:
            nume = self.feed.get('nume') or self.feed.get('id')
            self._reincercari_date = 0
            self._esec(_('Nu mai vin date de la %s. Tunerul a fost eliberat.') % nume)
            return
        feed, tp, playref, incercari = self.feed, self.tp, self._playref, self._reincercari_date
        self.releu.opreste()
        self.tuner.elibereaza()
        self.coord.elibereaza_tuner(self)
        self._pregateste(feed, tp, playref, 'zap')
        self._reincercari_date = incercari
        self._arata(_('Nu mai vin date. Reiau acordul.'))

    def _servicii_venite(self, ok, raspuns):
        if not ok or self.feed is None:
            self._servicii_cerute = False
            return
        servicii = self._servicii_din(raspuns)
        if not servicii:
            self._servicii_cerute = False
            return
        self._memoreaza_servicii(servicii)

    def _memoreaza_servicii(self, servicii, dupa_salvare=None):
        """Learned services, bouquet, and carriers are written in the background; enigma2 reloads come in the
        main thread, only if something changed."""
        try:
            fid = buchete._curata_id(self.feed.get('id'))
            def scrise(ok, rez):
                self._servicii_scrise(ok, rez)
                if ok:
                    self._servicii_cache[fid] = buchete._servicii_curate(self.profil, servicii)[:500]
                if dupa_salvare:
                    numar = rez.get('servicii', 0) if ok else 0
                    dupa_salvare(bool(numar), numar, rez.get('lamedb') if ok else None)
            if not self.fundal_disc.lanseaza(_sub_zavor, scrise, self._scrie_servicii, fid, servicii,
                                            self.lista(), self.feeduri_active() | set([fid])):
                if dupa_salvare:
                    dupa_salvare(False, 0)
        except Exception:
            jurnal.eroare(self.et, 'memorarea serviciilor')
            if dupa_salvare:
                dupa_salvare(False, 0)

    def _scrie_servicii(self, fid, servicii, lista, active):
        """In the background thread: files only, nothing from enigma2."""
        rez = {}
        buchete.salveaza_servicii(self.profil, fid, servicii)
        memorate = (buchete.citeste_servicii(self.profil).get(fid) or {}).get('servicii') or []
        curate = buchete._servicii_curate(self.profil, servicii)
        if not curate or memorate != curate:
            raise IOError('serviciile citite nu sunt confirmate pe disc')
        rez['servicii'] = len(memorate)
        rez['buchete'] = bool(buchete.reface(self.profil, lista, reincarca=False).get('schimbat'))
        from . import lamedb
        rez['lamedb'] = lamedb.actualizeaza(lista, reincarca=False, active=active, tip=self.profil.tip)
        return rez

    def _servicii_scrise(self, ok, rez):
        if not ok:
            jurnal.noteaza(self.et, 'memorarea serviciilor: %s' % rez)
            return
        if rez.get('buchete'):
            buchete.reincarca_buchete()
        if (rez.get('lamedb') or {}).get('schimbat'):
            from . import lamedb
            lamedb.reincarca_servicii()

    def latime_video(self):
        """Image witness (proven on receiver): width from service info. -1 if unknown."""
        try:
            from enigma import iServiceInformation
            s = self.sesiune.nav.getCurrentService()
            info = s and s.info()
            return int(info.getInfo(iServiceInformation.sVideoWidth)) if info else -1
        except Exception:
            return -1

    # ------------------------------------------------------------ relay falls
    def _releu_repornit(self, numar):
        jurnal.noteaza(self.et, 'releul repornit (%d)' % numar)
        fundal.inchide_conexiunile(self.profil.port_control)     # Connection to the dead relay is no longer reused.
        if self.stare == 'canta' and self.mod in ('zap', 'web'):
            self.stare = 'pregatire'
            self._asteapta_releul()
        elif self.stare == 'pregatire':
            self._asteapta_releul()

    def _releu_renunta(self, mesaj):
        self._esec(mesaj)

    # ------------------------------------------------------------ stopping and yielding
    def cedeaza(self, motiv, opreste_serviciul=False):
        if self._inregistreaza_feed():
            return
        canta = self.stare in ('canta', 'pregatire') and self.mod == 'zap'
        if self.mod == 'invata':
            self._ref_inainte = None
            self._esec(self._text_cautare_oprita())
            return
        self.opreste(motiv)
        if opreste_serviciul and canta:
            self._popup(_('Tunerul a fost dat inregistrarii. Postul s-a oprit.'))
            self._opreste_serviciul_dupa()

    def _opreste_serviciul_dupa(self):
        """Our running service stops at the next pass through the main loop (not from the middle of a
        Navigation or watchdog call): Navigation forgets it, so choosing it again (list, web) starts it."""
        try:
            from enigma import eTimer
            t = eTimer()
            self._leaga('oprire', t, lambda: self._opreste_serviciul(t))
            t.start(0, True)
            self._timer_oprire = t
        except Exception:
            pass

    def _opreste_serviciul(self, t):
        try:
            nav = self.sesiune.nav
            if buchete.al_nostru(self.profil, _ref_text(nav.getCurrentlyPlayingServiceReference())):
                nav.stopService()
        except Exception:
            jurnal.eroare(self.et, 'oprirea serviciului')
        self._timer_oprire = None

    def opreste(self, motiv=''):
        self._releu_pastrat = False
        self._zap_rece = None
        self._releu_dupa_inventar = None
        self._cerere_purtator = None
        for abonament in self._abonamente_web:
            abonament['mesaj'] = motiv
            abonament['oprit'].set()
        self._abonamente_web = []
        if self.stare != 'oprit' or self.tuner.tinut() or self.releu.ruleaza():
            jurnal.noteaza(self.et, 'opresc: %s' % motiv)
        self._sterge_marcaj('oprire normala')
        if self._receptie_scrisa:
            self._receptie_scrisa = False
            receptie.sterge()
        self._anuleaza_amanat()
        self._opreste_tinerea()
        prin_8001 = self._prin_8001()
        self.releu.opreste()
        if prin_8001:
            self._inchide_sesiunile_8001(motiv)
        self.tuner.elibereaza()
        self.coord.elibereaza_tuner(self)
        self.fundal.opreste()
        # 0.1.4: no CLOSE_WAIT left in enigma2 toward the stopped relay (connection held by watchdog).
        fundal.inchide_conexiunile(self.profil.port_control)
        self._opreste_timer(self._timer_asteptare)
        self._opreste_timer(self._timer_paza)
        self._ascunde()
        self._releu_gata = False
        self._ultimii_octeti = None
        self._date_la = 0.0
        self._ultimele_utile = None
        self._utile_de_la = self._utile_la = 0.0
        self._nota_pornire = False
        self._semnal_purtator = None
        self.rotire = False           # Status line (TV, /dabt2, beat) no longer says the antenna is rotating.
        self.stare = 'oprit'
        self.mod = None
        self._scriere_invatare = None
        self.feed = None
        self.tp = None
        self._playref = None
        self.ref_asteptat = None

    @staticmethod
    def _opreste_timer(t):
        if t is not None:
            try:
                t.stop()
            except Exception:
                pass

    # ------------------------------------------------------------ learning channels without zap
    def servicii_invatate(self, feed_id):
        """Learned channels/services for a feed: those kept from the last learning, otherwise servicii.json
        (small read). [] if nothing is known."""
        fid = buchete._curata_id(feed_id)
        if self._servicii_cache.get(fid):
            return list(self._servicii_cache[fid])
        return list((buchete.citeste_servicii(self.profil).get(fid) or {}).get('servicii') or [])

    def invata(self, feed, tp, la_gata):
        """Tuning + relay only as long as to find channels / services. la_gata(ok, numar_sau_mesaj).
        The running service stops (the tuner is one) and is restored at the end."""
        self.repunere = None
        try:
            nav = self.sesiune.nav
            self._ref_inainte = nav.getCurrentlyPlayingServiceReference()
            if self._ref_inainte is not None and not buchete.al_nostru(self.profil, _ref_text(self._ref_inainte)):
                nav.stopService()
            else:
                self._ref_inainte = None
        except Exception:
            self._ref_inainte = None
        self._la_invatat = la_gata
        self._invata_prin_8001 = self._prin_8001(feed)
        self._pregateste(feed, tp, None, 'invata')

    def _invatare_gata(self, ok, rezultat):
        cb, self._la_invatat = self._la_invatat, None
        self.opreste('invatare terminata')
        inainte, self._ref_inainte = self._ref_inainte, None
        if inainte is not None:
            try:
                self._repune(inainte, self._invata_prin_8001)
            except Exception:
                jurnal.eroare(self.et, 'repunerea serviciului')
        self._invata_prin_8001 = False
        if cb is not None:
            try:
                cb(ok, rezultat)
            except Exception:
                jurnal.eroare(self.et, 'la_invatat')

    def _repune(self, inainte, prin_8001):
        """After learning: the previous channel starts again, with forced start (a simple playService on the same
        reference does nothing in Navigation, and a start failed on a busy tuner leaves the last frame on screen).
        If learning went through 8001 and the session on the carrier still holds the tuner (other images' streamserver
        closes it only in the main loop), the start waits for release, like when leaving an 8001 channel.
        The check from VERIFICARE_TUNER_S does a zap again, only once, if the service remained without a tuner."""
        nav = self.sesiune.nav
        text = _ref_text(inainte)
        curent = _ref_text(nav.getCurrentlyPlayingServiceReference())
        if curent.strip():
            jurnal.noteaza(self.et, 'dupa invatare ruleaza deja %s: nu repun %s' % (curent[:80], text[:80]))
            return
        try:
            from Screens import Standby
            standby = Standby.inStandby
        except Exception:
            standby = None
        if standby is not None:
            # in standby nothing starts now: standby remembers the channel (learning had stopped it, so it remembered
            # none) and starts it on exit
            if getattr(standby, 'prev_running_service', None) is None:
                standby.prev_running_service = inainte
            jurnal.noteaza(self.et, 'dupa invatare receptorul e in standby: %s porneste la iesirea din standby'
                           % text[:80])
            return
        self.repunere = {'text': text, 'nume': _nume_serviciu(inainte) or text[:40], 'stare': 'asteapta',
                         'mesaj': '', 'la': time.time(), 'la_mono': _monoton()}
        if cere_tunerul(text, self._ref_purtator):
            self._arma_verificarea(text, repunere=True)
            self._noteaza_repunerea(self._verificare, 'asteapta')
            clienti = self._clienti_purtator() if prin_8001 else 0
            if clienti != 0:
                acum = _monoton()
                self._eliberare = {'nav': nav, 'playref': inainte, 'text': text, 'de_la': acum,
                                   'pana': acum + ELIBERARE_MAX_S, 'libere': 0, 'fara_api': clienti is None,
                                   'repunere': True}
                jurnal.noteaza(self.et, 'dupa invatare astept eliberarea purtatorului (%s) inainte de %s'
                               % ('fara lista de clienti' if clienti is None else '%d clienti' % clienti, text[:80]))
                if self._timer_eliberare is None:
                    from enigma import eTimer
                    self._timer_eliberare = eTimer()
                    self._leaga('eliberare', self._timer_eliberare, self._pas_eliberare)
                self._timer_eliberare.start(ELIBERARE_PAS_MS, False)
                return
        jurnal.noteaza(self.et, 'dupa invatare repornesc %s' % text[:80])
        nav.playService(inainte, checkParentalControl=False, forceRestart=True)
        if self._verificare is None or not self._verificare.get('repunere'):
            self.repunere = None              # no check (stream, other transponder of the carrier): nothing to track

    def _inchide_sesiunile_8001(self, motiv):
        """HDSatelit image: local 8001 server sessions on our carrier stop now, in the main thread, so the tuner
        is free when the function returns (otherwise it would be released only after the main loop processes the relay
        departure, and a channel started immediately after would be left without a tuner). On other images the local
        server does not exist: the enigma2 streamserver releases it itself, and the start waits (_eliberare)."""
        if not self._ref_purtator or not fir.in_principal():
            return 0
        try:
            from . import server8001
        except ImportError:
            return 0
        try:
            n = server8001.opreste_sesiunile(self._ref_purtator)
        except Exception:
            jurnal.eroare(self.et, 'oprirea sesiunilor 8001')
            return 0
        if n:
            jurnal.noteaza(self.et, 'sesiuni 8001 oprite pe loc (%s): %d' % (motiv, n))
        return n

    def _uita_refuzurile(self):
        try:
            from . import server8001
            server8001.uita_refuzurile(self._ref_purtator)
        except Exception:
            pass

    def _tuner_8001_refuzat(self):
        """Image: the carrier's 8001 session was refused REFUZURI_8001_MAX times in a row (recording does not start:
        satellite tuner is taken by a recording or another channel). Then data waiting stops, the message appears
        immediately, not after PRIMELE_DATE_S + FARA_DATE_8001_S of black screen, and the service stops (without it
        Navigation would keep it as the current service, and choosing it again would do nothing). -> True if it stopped."""
        if not self._prin_8001() or not self._ref_purtator or not fir.in_principal():
            return False
        try:
            from . import server8001
            n = server8001.refuzuri(self._ref_purtator)
        except Exception:
            return False
        if not n or n < REFUZURI_8001_MAX:
            return False
        jurnal.noteaza(self.et, 'sesiunea 8001 refuzata de %d ori la rand (tunerul nu se poate lua): renunt' % n)
        self._uita_refuzurile()
        mod = self.mod
        self._esec(_('Tunerul e ocupat (inregistrare sau alt canal). Alege mai tarziu.'))
        if mod == 'zap':
            self._opreste_serviciul_dupa()
        return True

    def _citeste_semnalul_purtatorului(self, acum):
        """8001: the tuner is held by the server session (or streamserver), not the controller; the carrier's
        satellite frontend signal is read in the background (ioctl, like for capture), at most once per PAS_S, for
        receptie.json (bar)."""
        if self.tp is None or acum - self._semnal_la < receptie.PAS_S:
            return
        if self._fundal_semnal is None:
            self._fundal_semnal = fundal.Fundal(self.et + '-semnal')
        if self._fundal_semnal.in_curs():
            return
        self._semnal_la = acum
        cheie = tuner.cheie_transponder(self.tp)
        fe = self._frontend_purtator
        if fe is None or fe[0] != cheie:
            fe = self._frontend_purtator = (cheie, tuner.alege_slot(tuner.parametri(self.tp)['orbital_position'])[0],
                                            None)
        tp = self.tp

        def venit(ok, rez):
            if not ok or not isinstance(rez, tuple) or self.tp is not tp or self.stare != 'canta':
                return
            cale, semnal = rez
            if self._frontend_purtator is not None and self._frontend_purtator[0] == cheie:
                self._frontend_purtator = (cheie, self._frontend_purtator[1], cale)
            self._semnal_purtator = semnal or None
        self._fundal_semnal.lanseaza(tuner.citire_frontend, venit, fe[1], fe[2])

    def _arata_pornesc(self):
        self._nota_pornire = True
        self._arata(_('Pornesc %s') % (self.feed.get('nume') or self.feed.get('id')) if self.feed else '')

    def _mesaj_canal(self, ref, text):
        """Short window about a channel that is not ours (e.g., the one before learning): its name above,
        not the profile's DVB-T2 / DAB+ title."""
        try:
            from Tools.Notifications import AddPopup
            from Screens.MessageBox import MessageBox
            nume = _nume_serviciu(ref)
            AddPopup('%s\n\n%s' % (nume, text) if nume else text, MessageBox.TYPE_INFO, 8, ID_POPUP)
        except Exception:
            jurnal.eroare(self.et, 'mesajul canalului')

    # ------------------------------------------------------------ messages
    def _arata(self, text):
        if self.mod == 'web':
            return
        try:
            if self.sesiune is None:
                return
            if self.mesaj is None:
                from .ecrane import EcranMesaj
                self.mesaj = self.sesiune.instantiateDialog(EcranMesaj)
            self.mesaj.seteaza(_(self.profil.titlu), text)
            self.mesaj.show()
        except Exception:
            jurnal.eroare(self.et, 'mesajul de stare')

    def _ascunde(self):
        try:
            if self.mesaj is not None:
                self.mesaj.hide()
        except Exception:
            pass

    def _popup(self, text):
        try:
            from Tools.Notifications import AddPopup
            from Screens.MessageBox import MessageBox
            AddPopup('%s\n\n%s' % (_(self.profil.titlu), text), MessageBox.TYPE_INFO, 8, ID_POPUP)
        except Exception:
            jurnal.eroare(self.et, 'popup')

