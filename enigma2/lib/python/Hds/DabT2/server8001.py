# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Local image stream server, on 127.0.0.1:8001, for DAB+ and DVB-T2 relays. Made by hdsatelit.com.

Relays (t2/motor/releu_t2.py with t2mi_decap binary, dab/motor/releu_dab.py via sources.CititorHttp) request the
carrier service stream at http://127.0.0.1:8001/<reference>, like the streamserver of other images. The image base has
no streamserver; this module replaces it, only on 127.0.0.1 (nothing open on the network), only in the image (started
from image.porneste; the plugin for other images does not use it):
  - GET /1:0:<type>:<sid>:<tsid>:<onid>:<ns>:0:0:0: -> "HTTP/1.0 200 OK", then the service TS, as long as the client stays;
  - the tuner is taken by an enigma2 recording made directly with eServiceCenter.record (usual channel allocation,
    with antenna rotation; same demux reading as for regular recordings, lib/dvb/demux.cpp eDVBTSRecorder), not through
    Navigation: it does not appear in the recording list, does not call recording extensions;
  - the recording writes to an enigma2 process pipe (path /proc/self/fd/N of the write end), not to a file: nothing
    in /tmp. doRecord first deletes the path (on /proc it is not possible, so nothing happens) and opens
    it for writing (the pipe is opened). Files next to the recording (.meta, .sc, .ap, .cuts) cannot be made
    next to a /proc path: enigma2 skips them (prepare returns -255 only for .meta, the recording works);
  - a thread per session moves data from the pipe to the socket; the main thread starts and stops the recording (enigma2
    is touched only from the main loop; wake-up comes through a wake-up pipe with eSocketNotifier, not through twisted);
  - service does not start (tuner busy, tuning failed): "HTTP/1.0 503 Service Unavailable" as response, without
    200 header (from 0.8.x, SCB0212A; before 200 and then 400 in body), then close; sources.CititorHttp and t2mi_decap
    take it as tuner busy (TunerOcupat, retry). After 200 header, an error closes the stream without another HTTP
    response in body. Reference that enigma2 cannot record: 404. A foreign request (not a service reference):
400. At most SESIUNI_MAX client sessions from the network at once and SESIUNI_LOCALE_MAX of receiver relays
(0.7.8: until then a single ceiling for all); only DVB service references (no file paths, no other requests).

0.7.7, TV PRIORITY: a session requested from the network (VLC, phone, another receiver using this receiver as a backup
tuner, Components/HdsTunerRezerva.py) holds the tuner like a recording; on zap, enigma2 does not stop it (setYieldsToZap
flag helps only the channel list). The zap extension la_zap (set by porneste) makes the TV win: when the channel
requested by the TV has no free tuner, network sessions from another transponder, of the same tuner type
(satellite / cable and terrestrial), stop one by one, the newest first, until the TV has a tuner; a line in the
log for each. The client receives the usual end of stream (socket closed after last bytes), not an error
response. Receiver sessions (DAB+ / DVB-T2 relays, access module relay) are not touched here: they are stopped by
the relay extension, and browser transmission has its own path (Components/HdsTransmisie.py).

0.7.8, LEAVING A RECEIVER RELAY: a channel from the bouquet with the relay address written directly
(http://127.0.0.1:<port>/<reference>, not from the image's Stream Relay list) does not pass through the relay extension, so
no one stopped the session through which the relay took the channel from here: it kept the tuner ~3 s after zap, and with a
single tuner the next channel, from another transponder, remained black (allocate Channel: res -6). On zap, la_zap (with the
previous service, nav.hdsRefDinainteDeZap) and la_grup stop first, on the spot, the receiver sessions of the old channel, when the
requested channel is on another transponder and has no tuner (Server.lasa_releul_vechi); only then comes priority over
network clients. The same release applies to local readers of the old TV service when it is direct DVB.
LOT2212E: a relay session can also outlive the zap that left its channel (next channel on the same transponder, so the
tuner was shared and nothing was stopped; or the module asked again 100 ms after its session was stopped, while the player
connection was still open). No later zap looked for it, so with one tuner every other transponder got "no resources" for
minutes. The server now remembers the channels the TV played through a relay on the receiver
(tv_prin_releu) and the ones it left (tv_cere); a zap or a recording without a free tuner stops their sessions
(opreste_ramasele), and for RELEU_PLECAT_S a new local request for a channel just left is refused.

0.7.7, RECORDING PRIORITY: same for a real recording (timer, instant recording), through the recording extension
la_inregistrare (set by porneste at the QUEUE of recording extensions, so after DAB+ / DVB-T2 relays, which give
their tuner to any recording, and after browser transmission and transcoding, set at the beginning). The extension
runs in Navigation.recordService, before pnav.recordService; the tuner is allocated only at prepare, immediately
after, when the stopped sessions have already left it. Difference from zap: the TV is still running, so a
session from its transponder shares the tuner with it, and stopping it releases nothing: it remains.
Checks (simulated: TimerSanityCheck, guide import, timer window) stop nothing. Zap timers pass through la_zap.

0.7.7, ALTERNATIVE GROUPS: for a group, Navigation (and the timer) first selects the alternative that has a tuner;
when none have one (all held by network sessions), zap and recording stopped prematurely in la_zap / la_inregistrare.
The la_grup extension (Navigation.grupFaraTuner, set at boot) forces the same release on all DVB alternatives of
the group (tuner type of any, not from the transponder of one), newest first, until an alternative has a tuner;
for a recording, sessions on the TV's transponder remain, as above.

0.7.8, CLIENTS FOR THEMES AND PLUGINS: clienti_din_retea and opreste_clientul provide data to OE-Alliance
eStreamServer.getConnectedClients / stopStreamClient / stopStream; enigma.eStreamServer (HdsEnigmaCompat.py) reads them
on call. Requests also receive subservices (fields 8-9 of the non-null reference), as in OE-Alliance.
"""
import collections
import errno
import gc
import os
import re
import select
import socket
import sys
import threading
import time

from . import compat, jurnal

# session durations and deadlines on the monotonic clock; wall clock time only at the start of the enigma2 recording.
_monoton = compat.monoton

ET = '8001'
GAZDA = '127.0.0.1'
# 0.7.0: with the "Streams for other devices on the home network" setting enabled, the server listens on all interfaces
# but only accepts private addresses (adresa_permisa); if disabled, only 127.0.0.1, as before.
GAZDA_RETEA = os.environ.get('HDS_ASCULTA_ADRESA') or '0.0.0.0'  # WIN1112E: the tests on the computer listen only locally
PORT = 8001
SESIUNI_MAX = 2              # network clients (VLC, Kodi, phone, other receiver) suddenly
# 0.7.8: receiver relays (Stream Relay for TV, DAB+, DVB-T2), requested from 127.0.0.1 or from the receiver's address
# (_de_pe_receptor), have their own limit: two network clients no longer leave the TV without a relay.
SESIUNI_LOCALE_MAX = 6
TERMEN_CERERE_S = 5.0        # how long the session thread waits for the GET row
TERMEN_PORNIRE_S = 15.0      # how long the session thread waits for the main thread to start the recording.
TERMEN_GOLIRE_S = 5.0        # after the client leaves, the pipe is drained until the recording stops.
TERMEN_TRIMITERE_S = 5      # a socket send waits at most this long (SO_SNDTIMEO), so the thread does not hang.
TERMEN_FARA_CITIRE_S = 30.0  # a client that does not read for this long is dropped: recording stops, tuner is free.
CEAS_MS = 1000               # recording error verification, only while sessions exist.
SECUNDE_FARA_DATE = 10       # a session without any bytes for this long logs the tuning state (once) 0.7.5:
# channel without signal. The Stream Relay requests the channel again ~4s after each session without data, and each
# recording start writes ~40 lines to the interface log (start recording, HdsPazaDemux): 2 MB in ~50 minutes,
# so the start of the outage was lost from the log. After GOALE_LIBERE sessions started well and ended without data
# (below PRAG_DATE_OCTETI), on the same channel, the next recording starts only after an increasing pause (PAUZE_GOL_S);
# a request arriving during the pause receives an immediate refusal response, without recording and without a log line
# (a single line at the start of each pause). A session with data, uita_refuzurile (new zap) or fara_pauza
# (antenna return, which wants tuning immediately) start again without waiting.
GOALE_LIBERE = 2
# STM0212A (02.12.2026, measured on test receiver .129 after AS351 support): a request on another frequency arriving ~1s after
# stopping another session sometimes found the tuner still held ("allocate Channel: res -6", "available channel" of the old
# channel; "stop recording!" was not followed by "start release channel timer", so the stopped recording object was not yet
# destroyed). Then Python garbage collection runs once and the start resumes at RELUARE_PAS_MS, at most RELUARE_MAX_S, instead
# of 400 immediately (the client waits for the response anyway, TERMEN_PORNIRE_S); only at RELUARE_DUPA_OPRIRE_S after a
# stop of this server, so a tuner occupied by something else (TV, a recording) receives the refusal as before. And only as
# long as the stopped session's channel still appears in the tuner manager (getChannelUseCounts, measured sign) and is not
# the TV channel: a client leaving the TV channel and requesting an occupied one receives the refusal immediately.
RELUARE_DUPA_OPRIRE_S = 5.0
RELUARE_PAS_MS = 250
RELUARE_MAX_S = 4.0
PAUZE_GOL_S = (5, 10, 20, 30, 60)
PRAG_DATE_OCTETI = 188 * 1000
# LOT2212E (support AS612, AS1432): the access module asks the channel again 100 ms after its source closed and gives up
# after 3 failures in a row, so a refusal for this long after the TV left ends its thread before it takes the tuner again.
RELEU_PLECAT_S = 3.0
RELEU_CANALE_MAX = 64        # channels played through a relay that are remembered (the oldest one is dropped)
CERERE_RECENTA_S = 90        # the channel client without data "still requests" if it requested in the last so many seconds.
EROARE_PAUZA = 'pauza dupa sesiuni fara date'
# the end of a network session stopped so the receiver can take its tuner (in the log, as the reason for the ended session).
MOTIV_TV = 'televizorul receptorului a luat tunerul'
MOTIV_INREGISTRARE = 'o inregistrare a receptorului a luat tunerul'
MOTIV_OPRIT = 'oprit de pe receptor (eStreamServer.stopStreamClient / stopStream)'
F_SETPIPE_SZ = 1031          # fcntl: marimea tevii (Linux)
TEAVA_OCTETI = 1024 * 1024   # requested; if the kernel refuses, the default size remains.
BLOC = 256 * 1024
_SPLICE = getattr(os, 'splice', None)

# 0.7.7: and without a trailing colon ("...:0:0:0"), as required by OE-Alliance receivers using this receiver as a
# backup tuner (Components/HdsTunerRezerva.py); ref_din_cerere puts them back, so the rest sees the same reference.
# 0.7.8: fields 8-9 (parent service of a subservice) can be non-null, as in the OE-Alliance streamserver.
REF_BUNA = re.compile(r'^1:0:[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]{1,4}:'
                      r'[0-9A-Fa-f]{1,8}:[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]{1,4}:0:?$')
ANTET_200 = b'HTTP/1.0 200 OK\r\nConnection: Close\r\nContent-Type: video/mpeg\r\nServer: HDSatelit\r\n\r\n'
RASPUNS_400 = b'HTTP/1.0 400 Bad Request\r\nConnection: Close\r\n\r\n'
# SCB0212A (0.8.x): the requested service does not start now (tuner occupied, channel pause without data, session
# limit): 503, not 400, so a receiver using this receiver as a backup tuner (lib/service/hdsfluxhttp.cpp) retries
# (a 4xx stops it until zap); without Retry-After, so no client is called back in the middle of a pause.
RASPUNS_503 = b'HTTP/1.0 503 Service Unavailable\r\nConnection: Close\r\n\r\n'
# ... and a reference that enigma2 cannot record at all (unknown here): 404, so the backup does not retry.
RASPUNS_404 = b'HTTP/1.0 404 Not Found\r\nConnection: Close\r\n\r\n'
RASPUNS_403 = b'HTTP/1.0 403 Forbidden\r\nConnection: Close\r\n\r\n'


def paza_browser_pornita():
    try:
        from Components.config import config
        return bool(config.misc.hds_fluxuri_paza_browser.value)
    except Exception:
        return False


def cerere_browser_straina(date):
    """Fetch Metadata identifies the browser; IPTV clients without these headers remain accepted."""
    from urllib.parse import urlsplit
    raw = bytes(date).replace(b'\r\n', b'\n')
    if b'\n\n' not in raw:
        raise ValueError('antete incomplete')
    headers = {}
    for line in raw.split(b'\n\n', 1)[0].split(b'\n')[1:]:
        name, sep, value = line.partition(b':')
        if not sep or name.strip() != name or not name:
            raise ValueError('antet invalid')
        key = name.lower()
        if key in headers and key in (b'host', b'origin', b'referer', b'sec-fetch-site'):
            raise ValueError('antet repetat')
        headers[key] = value.strip().decode('ascii')
    site = headers.get(b'sec-fetch-site')
    if site is None:
        return False
    if site == 'cross-site':
        return True
    origin = headers.get(b'origin') or headers.get(b'referer')
    if not origin:
        return False
    if origin == 'null':
        return True
    try:
        source = urlsplit(origin)
        target = urlsplit('http://' + headers.get(b'host', ''))
        return source.scheme not in ('http', 'https') or not source.hostname or source.hostname != target.hostname
    except ValueError:
        return True


def ref_din_cerere(date):
    """Return only the DVB fields, even when a player appends a display name."""
    # Split off the version from the right: some players send literal spaces.
    rand = bytes(date).partition(b'\n')[0].rstrip(b'\r')
    cerere, _, versiune = rand.rpartition(b' ')
    if not cerere.startswith(b'GET /') or not re.fullmatch(rb'HTTP/1\.[0-9]', versiune):
        return None
    cale = cerere[5:]
    if b'%' in cale:
        from urllib.parse import unquote_to_bytes
        cale = unquote_to_bytes(cale)
    if re.search(rb'[\x00-\x1f\x7f]', cale):
        return None
    # Both :name and ::name occur. Never pass a path or a name to the recorder.
    campuri = cale.split(b':', 10)
    if len(campuri) == 11 and campuri[10]:
        coada = campuri[10]
        # A slash inside an explicit ::name is unambiguous (e.g. TV/Radio).
        if not coada.startswith(b':') and (b'/' in coada or coada.lstrip().startswith((b'?', b'#'))):
            return None
        nume = coada.removeprefix(b':').strip()
        if not nume or nume.startswith(b'/') or b'://' in nume:
            return None
    ref = b':'.join(campuri[:10]).decode('ascii', 'replace')
    if not REF_BUNA.fullmatch(ref):
        return None
    return ref + ':'


def adresa_privata(ip):
    """0.7.0: True for an IPv4 address on the home network (10.x.x.x, 172.16-31.x.x, 192.168.x.x; including
    169.254.x.x, direct link without DHCP)."""
    try:
        a = [int(x) for x in str(ip).split('.')]
    except ValueError:
        return False
    if len(a) != 4 or not all(0 <= x <= 255 for x in a):
        return False
    return (a[0] == 10 or (a[0] == 172 and 16 <= a[1] <= 31) or (a[0] == 192 and a[1] == 168)
            or (a[0] == 169 and a[1] == 254))


def adresa_permisa(ip, retea):
    """Who can request a stream: 127.0.0.1 always; with the "Streams for other devices on the home network" setting
    enabled and private addresses; from the internet never."""
    return ip == GAZDA or (bool(retea) and adresa_privata(ip))


def retea_pornita():
    """The config.misc.hds_fluxuri_retea_acasa setting (Components/UsageConfig.py, enabled by default from 0.7.4);
    without it (PC tests, other code) or on any error: disabled."""
    try:
        import sys
        return bool(sys.modules['Components.config'].config.misc.hds_fluxuri_retea_acasa.value)
    except Exception:
        return False


def cale_teava(fd):
    """The path through which the recording opens the write end of the pipe (in the same process)."""
    return '/proc/self/fd/%d' % fd


class Sesiune(object):
    """A client. Session thread: request, header, data movement, draining at the end. Main thread: rec, w."""

    def __init__(self, server, conn, adresa=None):
        self.server = server
        self.conn = conn
        self.adresa = adresa
        self.ref = None
        self.refuz_browser = False
        self.audio_tv = False
        self.rec = None                      # main thread only.
        self.r = None                        # read end: closed by the session thread.
        self.w = None                        # write end: closed by the main thread, after rec.stop().
        self.pornita = threading.Event()     # main thread responded to start (success or error).
        self.oprita = threading.Event()      # main thread stopped the recording and closed w.
        self.eroare = None                   # text: why it doesn't work (set by the main thread).
        self.cod_refuz = 503                 # SCB0212A: response to failed start (404 for unknown reference).
        self.octeti = 0
        self.inceput = _monoton()
        self.notat_fara_date = False
        self.pornita_bine = False            # main thread only: recording started (for pause of channels without data).
        self.in_pauza = False                # main thread only: request arrived during pause, no recording.
        self.reluare_pana = None             # STM0212A: start resumes until then (tuner is still being released).
        self.tuner = None                    # (tuner_number, orbital_position) read at start, or None.
        self.cedata = False                  # main thread: stopped so the TV can take the tuner (cedeaza_televizorului).
        self.motiv_cedare = MOTIV_TV         # or MOTIV_INREGISTRARE (cedeaza_inregistrarii): end of the yielded session.
        self.locala = None                   # 0.7.8: requested from the receiver (_de_pe_receptor, remembered at first read).
        self.plecata = False                 # STM0212A: client left (session thread exited _muta), draining.
        self.fir = threading.Thread(target=self._lucreaza, name='hds8001')
        self.fir.daemon = True

    # ------------------------------------------------------------ session thread
    def _citeste_cererea(self):
        self.conn.settimeout(TERMEN_CERERE_S)
        date = bytearray()
        while b'\r\n\r\n' not in date and b'\n\n' not in date and len(date) < 4096:
            b = self.conn.recv(4096 - len(date))
            if not b:
                break
            date += b
        if paza_browser_pornita():
            try:
                self.refuz_browser = cerere_browser_straina(date)
            except (ValueError, UnicodeError):
                return None
            if self.refuz_browser:
                return None
        # Only the loopback DVB audio reader follows the TV. Other local
        # relays and remote clients have independent tuner lifetimes.
        if self.adresa and self.adresa[0] == '127.0.0.1':
            for line in bytes(date).splitlines()[1:]:
                if not line:
                    break
                name, _, value = line.partition(b':')
                if name.lower() == b'user-agent':
                    self.audio_tv = value.strip() in (b'HdsNucleuDream', b'HDS-AS857')
                    break
        return ref_din_cerere(date)

    def _trimite(self, date):
        try:
            self.conn.sendall(date)
            return True
        except (OSError, socket.error):
            return False

    def _muta(self):
        """From pipe to socket, how long the client waits and how long the recording runs. -> reason for stopping (text)."""
        conn, r = self.conn, self.r
        conn.setblocking(True)
        conn.settimeout(None)
        _termen_trimitere(conn, TERMEN_TRIMITERE_S)
        fd_conn = conn.fileno()
        blocat_din = None            # since nothing is leaving to the client (socket full).
        while True:
            if self.server.oprit:
                return 'serverul se opreste'
            # 200 header already sent: including without TS, error ends the body, no other HTTP response.
            if self.eroare:
                return self.eroare
            try:
                gata, _, _ = select.select([r, fd_conn], [], [], 1.0)
            except (OSError, select.error) as e:
                if getattr(e, 'errno', None) == errno.EINTR:
                    continue
                return self.eroare or 'select: %s' % e
            # Main thread can find the error while select waits for data or pipe closure.
            if self.eroare:
                return self.eroare
            if fd_conn in gata:
                try:
                    b = conn.recv(4096)
                except (OSError, socket.error):
                    b = b''
                if not b:
                    return self.eroare or 'clientul a inchis'
            if r in gata:
                try:
                    if _SPLICE is not None:
                        n = _SPLICE(r, fd_conn, BLOC)
                    else:
                        b = os.read(r, BLOC)
                        n = len(b)
                        if n:
                            conn.sendall(b)
                except (OSError, socket.error) as e:
                    if getattr(e, 'errno', None) == errno.EINTR:
                        continue
                    if getattr(e, 'errno', None) in (errno.EAGAIN, errno.EWOULDBLOCK) or isinstance(e, socket.timeout):
                        # socket was full for TERMEN_TRIMITERE_S: client is not reading; after TERMEN_FARA_CITIRE_S it is dropped.
                        blocat_din = blocat_din or _monoton()
                        if _monoton() - blocat_din >= TERMEN_FARA_CITIRE_S:
                            return self.eroare or 'clientul nu mai citeste de %d s' % TERMEN_FARA_CITIRE_S
                        continue
                    return self.eroare or 'clientul nu mai primeste (%s)' % (getattr(e, 'strerror', None) or e)
                if not n:
                    return self.eroare or (self.motiv_cedare if self.cedata else 'inregistrarea a inchis teava')
                blocat_din = None
                self.octeti += n

    def _goleste(self):
        """Client left: pipe is read until empty until the main thread stops the recording (its writing does not
        remain blocked on a full pipe)."""
        termen = _monoton() + TERMEN_GOLIRE_S
        while not self.oprita.is_set() and _monoton() < termen:
            try:
                gata, _, _ = select.select([self.r], [], [], 0.2)
                if gata and not os.read(self.r, BLOC):
                    break
            except (OSError, select.error):
                break

    def _lucreaza(self):
        motiv = 'cerere straina'
        try:
            try:
                self.ref = self._citeste_cererea()
            except (OSError, socket.error):
                self.ref = None
            if not self.ref:
                if self.refuz_browser:
                    motiv = 'pagina straina din browser, refuzata de paza fluxului'
                self._trimite(RASPUNS_403 if self.refuz_browser else RASPUNS_400)
                return
            self.server.cere('porneste', self)
            if not self.pornita.wait(TERMEN_PORNIRE_S):
                self.eroare = self.eroare or 'pornirea nu a raspuns in termen'
            if self.eroare:
                # SCB0212A (02.12.2026, AS356 support): only 503, without 200 header before. With 200 and then 400 in body
                # (like OE-Alliance streamserver) the receiver player (4097) saw 200 and waited for the stream until
                # its timeout (~15 s) on a channel that could not start (different satellite than the TV, FBC tuners on
                # the same cable). Readers on the receiver (surse.CititorHttp, t2mi_decap) take 503 from the header as tuner
                # occupied. After 200, _muta closes the stream and keeps the reason in the log.
                motiv = self.eroare
                self._trimite(RASPUNS_404 if self.cod_refuz == 404 else RASPUNS_503)
                return
            if not self._trimite(ANTET_200):
                motiv = 'clientul a plecat inainte de antet'
                return
            motiv = self._muta()
        except Exception as e:
            motiv = 'eroare: %s' % e
        finally:
            # STM0212A: from here the session has no client: it no longer counts towards the limit (_accepta) and a new start
            # stops it immediately if 'opreste' has not yet reached the main thread (_porneste_inregistrarea).
            self.plecata = True
            if self.pornita.is_set() and not self.oprita.is_set():
                self.server.cere('opreste', self)
                if self.r is not None:
                    self._goleste()
            for f in (self.conn.close, self._inchide_r):
                try:
                    f()
                except Exception:
                    pass
            self.server.cere('gata', self, motiv)

    def _inchide_r(self):
        r, self.r = self.r, None
        if r is not None:
            os.close(r)


class Server(object):
    """Listening socket and sessions. Everything touching enigma2 runs in the main thread (starts, _trezit, _ceas)."""

    def __init__(self, gazda=GAZDA, port=PORT, sesiuni_max=SESIUNI_MAX):
        self.gazda, self.port, self.sesiuni_max = gazda, port, sesiuni_max
        self.retea = gazda == GAZDA_RETEA    # 0.7.0: private addresses are also received (adresa_permisa).
        self._ascultare = None               # (notifier, handler) of the listening socket: schimba_reteaua
        self.sock = None
        self.sesiuni = []
        self.oprit = False
        self._coada = collections.deque()
        self._lacat = threading.Lock()
        self._trezire = None                 # (r, w)
        self._notificatori = []
        self._maniere = []
        self._ceas = None
        self.pornite = 0
        self.refuzate = 0
        # on the carrier key: sessions refused in line since the last good start (tuner occupied, tuning failed). DVB-T2
        # / DAB+ controllers read them while waiting for the first data (refusals), to say immediately why it doesn't work.
        self._refuzuri = {}
        # on the channel key: sessions started well and ended without data, in line ({'n', 'la', 'cerere', 'tuner'}).
        self._goale = {}
        # STM0212A: time of the last stop of a recording of this server and sessions whose start is resuming.
        self._ultima_oprire = None
        self._ultima_oprire_ref = None
        self._de_reluat = []
        self._ceas_reluare = None
        # LOT2212E: key of a channel the TV played through a relay on the receiver -> None while the TV is on it, or the
        # time the TV left it.
        self._releu_tv = {}

    # ------------------------------------------------------------ main thread
    def porneste(self):
        """Bind 127.0.0.1:8001 and set notifiers. -> True if listening. Do not throw."""
        try:
            from enigma import eSocketNotifier, eTimer
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((self.gazda, self.port))
            s.listen(4)
            s.setblocking(False)
            r, w = os.pipe()
            for fd in (r, w):
                _neblocant(fd)
            self.sock, self._trezire = s, (r, w)
            for fd, fn in ((s.fileno(), self._accepta), (r, self._trezit)):
                n = eSocketNotifier(fd, 1)
                self._maniere.append(compat.conecteaza(n.callback, fn))
                self._notificatori.append(n)
            self._ascultare = (self._notificatori[0], self._maniere[0])
            self._ceas = eTimer()
            self._maniere.append(compat.conecteaza_timer(self._ceas, self._verifica))
            self._ceas_reluare = eTimer()
            self._maniere.append(compat.conecteaza_timer(self._ceas_reluare, self._reluari))
            jurnal.noteaza(ET, 'serverul local de flux asculta pe %s:%d' % (self.gazda, self.port))
            return True
        except Exception as e:
            jurnal.noteaza(ET, 'serverul local de flux nu porneste: %s' % e)
            self.opreste()
            return False

    def opreste(self):
        """On enigma2 exit: sessions stop, socket closes. Do not throw."""
        self.oprit = True
        for ses in list(self.sesiuni):
            self._opreste_inregistrarea(ses)
        compat.deconecteaza_toate(self._maniere)
        self._notificatori = []
        if self._ceas is not None:
            try:
                self._ceas.stop()
            except Exception:
                pass
            self._ceas = None
        if self._ceas_reluare is not None:
            try:
                self._ceas_reluare.stop()
            except Exception:
                pass
            self._ceas_reluare = None
        for obiect in (self.sock,):
            try:
                if obiect is not None:
                    obiect.close()
            except Exception:
                pass
        self.sock = None
        if self._trezire:
            for fd in self._trezire:
                try:
                    os.close(fd)
                except OSError:
                    pass
            self._trezire = None

    def schimba_reteaua(self, pornita):
        """0.7.0, main thread, on home network setting change: listening socket binds again (GAZDA_RETEA
        enabled, GAZDA disabled); disabled, sessions requested from the network stop. Sessions on 127.0.0.1 remain.
        If the new bind fails, it reverts to the previous one. -> True if server is listening. Do not throw."""
        pornita = bool(pornita)
        self.retea = pornita
        if not pornita:
            for ses in list(self.sesiuni):
                if ses.adresa and ses.adresa[0] != GAZDA:
                    self._opreste_inregistrarea(ses)
        gazda = GAZDA_RETEA if pornita else GAZDA
        if self.sock is None or gazda == self.gazda:
            return self.sock is not None
        vechea = self.gazda
        self._inchide_ascultarea()
        if self._asculta(gazda):
            jurnal.noteaza(ET, 'serverul local de flux asculta acum pe %s:%d' % (gazda, self.port))
            return True
        jurnal.noteaza(ET, 'serverul local de flux nu poate asculta pe %s:%d; ramane pe %s' % (gazda, self.port, vechea))
        self.retea = vechea == GAZDA_RETEA
        return self._asculta(vechea)

    def _inchide_ascultarea(self):
        if self._ascultare is not None:
            n, manier = self._ascultare
            self._ascultare = None
            compat.deconecteaza(manier)
            if manier in self._maniere:
                self._maniere.remove(manier)
            if n in self._notificatori:
                self._notificatori.remove(n)
        if self.sock is not None:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None

    def _asculta(self, gazda):
        s = None
        try:
            from enigma import eSocketNotifier
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((gazda, self.port))
            s.listen(4)
            s.setblocking(False)
            n = eSocketNotifier(s.fileno(), 1)
            manier = compat.conecteaza(n.callback, self._accepta)
        except Exception as e:
            jurnal.noteaza(ET, 'legarea pe %s:%d: %s' % (gazda, self.port, e))
            if s is not None:
                try:
                    s.close()
                except Exception:
                    pass
            return False
        self.sock, self.gazda = s, gazda
        self._maniere.append(manier)
        self._notificatori.append(n)
        self._ascultare = (n, manier)
        return True

    def _accepta(self, _ce=None):
        while self.sock is not None:
            try:
                conn, adresa = self.sock.accept()
            except (OSError, socket.error):
                return
            if adresa and not adresa_permisa(adresa[0], self.retea):
                conn.close()
                continue
            ses = Sesiune(self, conn, adresa)
            # 0.7.8: network client limit is not filled with receiver relays and vice versa.
            locala = _de_pe_receptor(ses)
            # STM0212A (AS351 support, 02.12.2026): a session whose client left (draining) no longer occupies a
            # new client slot; until then a network player changing channels quickly (limit 2) was refused.
            la_fel = sum(1 for s in self.sesiuni if _de_pe_receptor(s) == locala and not s.plecata)
            if la_fel >= (SESIUNI_LOCALE_MAX if locala else self.sesiuni_max):
                ses.eroare = 'prea multe sesiuni (%d)' % la_fel
                ses.pornita.set()
                self.refuzate += 1
            self.sesiuni.append(ses)
            ses.fir.start()

    def cere(self, ce, ses, *rest):
        """From any thread: work for the main thread ('porneste', 'opreste', 'gata'), with loop wakeup."""
        with self._lacat:
            self._coada.append((ce, ses, rest))
        try:
            if self._trezire:
                os.write(self._trezire[1], b'.')
        except OSError:
            pass

    def _trezit(self, _ce=None):
        try:
            while os.read(self._trezire[0], 512):
                pass
        except (OSError, TypeError):
            pass
        while True:
            with self._lacat:
                if not self._coada:
                    break
                ce, ses, rest = self._coada.popleft()
            try:
                if ce == 'porneste':
                    self._porneste_inregistrarea(ses)
                elif ce == 'opreste':
                    self._opreste_inregistrarea(ses)
                elif ce == 'gata':
                    self._opreste_inregistrarea(ses)
                    if ses in self.sesiuni:
                        self.sesiuni.remove(ses)
                    if ses.in_pauza:
                        continue                 # request during pause: nothing in the log (the line was written by the start of the pause).
                    jurnal.noteaza(ET, 'sesiune incheiata %s: %s, %d octeti in %d s' % (
                        ses.ref or '-', rest[0] if rest else '-', ses.octeti, int(_monoton() - ses.inceput)))
                    if not ses.cedata:           # stopped for TV: not a channel without data.
                        self._noteaza_capatul(ses)
            except Exception:
                jurnal.eroare(ET, ce)
        self._porneste_ceasul()

    def _porneste_ceasul(self):
        if self._ceas is None:
            return
        if any(s.rec is not None for s in self.sesiuni):
            self._ceas.start(CEAS_MS, True)
        else:
            self._ceas.stop()

    def _porneste_inregistrarea(self, ses):
        if ses.pornita.is_set():             # refused at accept (too many sessions)
            return
        # A zap can overtake a queued HTTP request or a deferred retry.
        if ses.audio_tv:
            nav = getattr(sys.modules.get('NavigationInstance'), 'instance', None)
            if not _audio_curent(ses.ref, _ref_tv(nav)):
                self._opreste_inregistrarea(ses)
                return
        if self._releu_parasit_acum(ses):
            ses.eroare = 'televizorul tocmai a plecat de pe canalul redat prin releu'
            ses.oprita.set()
            ses.pornita.set()
            return
        if self.pauza_ramasa(ses.ref) > 0:
            # channel only gave sessions without data: no recording until the end of the pause, no log line and no counting
            # towards refusals (DAB+ / DVB-T2 controllers count tuner occupied there).
            self._goale[_cheie_ref(ses.ref)]['cerere'] = _monoton()
            ses.in_pauza = True
            ses.eroare = EROARE_PAUZA
            ses.oprita.set()
            ses.pornita.set()
            return
        # STM0212A: sessions of this server whose client left, with 'opreste' still in the queue, stop now, before the new
        # request asks for the tuner (otherwise their tuner remained occupied until their turn in the queue).
        for vechi in list(self.sesiuni):
            if vechi is not ses and vechi.plecata and not vechi.oprita.is_set() and vechi.pornita.is_set():
                self._opreste_inregistrarea(vechi)
        # STM0212A (AS351 support, 02.12.2026): session of an external player that left the TV page of the panel
        # (/tv-external, Components/HdsTransmisie.py) held the tuner for another 15 s, and 8001 requests on another frequency received
        # 400; now the request that needs the tuner stops it immediately (only when not free).
        amanata = False
        transmisie = sys.modules.get('Components.HdsTransmisie')
        if transmisie is not None and hasattr(transmisie, 'lasaTunerulPlecatilor'):
            try:
                transmisie.lasaTunerulPlecatilor(ses.ref, lambda: _tuner_liber_text(ses.ref))
            except Exception:
                jurnal.eroare(ET, 'tunerul playerelor plecate')
        try:
            from enigma import eServiceCenter, eServiceReference
            r, w = os.pipe()
            ses.r, ses.w = r, w
            try:
                import fcntl
                fcntl.fcntl(w, F_SETPIPE_SZ, TEAVA_OCTETI)
            except Exception:
                pass
            rec = eServiceCenter.getInstance().record(eServiceReference(ses.ref))
            if rec is None:
                ses.eroare = 'serviciul nu se poate inregistra (referinta necunoscuta)'
                ses.cod_refuz = 404
                return
            ses.rec = rec
            # Any request (VLC, Kodi, phone, browser via HdsTransmisie, a user-placed Stream Relay) receives the stream decrypted
            # by the receiver: the recording registers with the access module like any stream, and CSA-ALT (ICAM) channels
            # are decrypted by the kernel in software (SoftCSA, lib/service/servicedvbrecord.cpp softCsaRecord).
            # Until 0.7.4 a channel from the Stream Relay list requested from the network came encrypted (for a relay
            # on another device), so VLC on 8001 did not see Sky channels in the list; that path is removed.
            # Relays yield the tuner on zap (zap extension in pornire.py stops 8001 sessions before allocation):
            # marked as such (lib/dvb/hdscedare.h), the recording no longer greys out channels in the channel
            # list that the TV can start; with an enigma2 without the function, nothing.
            cedeaza = getattr(rec, 'setYieldsToZap', None)
            if cedeaza is not None:
                try:
                    cedeaza(True)
                except Exception:
                    jurnal.eroare(ET, 'cedarea la zap')
            # -255: only the .meta file cannot be created next to /proc/self/fd/N; recording is prepared.
            rez = rec.prepare(cale_teava(w), int(time.time()), -1, -1, 'HDSatelit 8001', '', '')
            if rez not in (0, -255):
                if self._amana_pornirea(ses, rez):
                    amanata = True
                    return
                ses.eroare = 'acordul nu porneste (%d)' % rez
                if rez == -6:
                    ses.eroare += ': %s' % _starea_tunerelor(ses.ref)
                return
            rez = rec.start()
            if rez:
                ses.eroare = 'inregistrarea nu porneste (%d)' % rez
                return
            eroare = _eroare_rec(rec)
            if eroare:
                ses.eroare = 'tunerul nu se poate folosi (%d)' % eroare
                return
            self.pornite += 1
            self._refuzuri.pop(_cheie_ref(ses.ref), None)
            ses.pornita_bine = True
            ses.tuner = _tuner_rec(rec)
            jurnal.noteaza(ET, 'sesiune pornita %s' % ses.ref)
        except Exception as e:
            ses.eroare = 'eroare la pornire: %s' % e
        finally:
            if ses.eroare:
                cheie = _cheie_ref(ses.ref)
                self._refuzuri[cheie] = self._refuzuri.get(cheie, 0) + 1
                jurnal.noteaza(ET, 'sesiune refuzata %s: %s' % (ses.ref, ses.eroare))
                self._opreste_inregistrarea(ses)
            if not amanata or ses.eroare:
                ses.pornita.set()

    def _amana_pornirea(self, ses, rez):
        """STM0212A (RELUARE_*, above): tuner occupied (-6, errAllSourcesBusy) at most RELUARE_DUPA_OPRIRE_S after a stop
        of this server: the attempt is cleaned (recording not started, pipe), garbage is collected at the first, and the
        start resumes from the _ceas_reluare clock, at most RELUARE_MAX_S. -> True when postponed."""
        if rez != -6 or self._ceas_reluare is None:
            return False
        acum = _monoton()
        vechi = self._ultima_oprire_ref
        # the stopped session's channel must still be allocated (otherwise the tuner is held by something else) and not be the TV's.
        if not vechi or not _canal_inca_tinut(vechi) or _al_televizorului(vechi):
            return False
        if ses.reluare_pana is None:
            if self._ultima_oprire is None or acum - self._ultima_oprire > RELUARE_DUPA_OPRIRE_S:
                return False
            ses.reluare_pana = acum + RELUARE_MAX_S
            t = _monoton()
            n = gc.collect()
            jurnal.noteaza(ET, 'tunerul inca ocupat la %.1f s dupa oprirea sesiunii de dinainte, pentru %s: gunoiul strans '
                '(%d obiecte, %d ms), pornirea se reia cel mult %d s' % (acum - self._ultima_oprire, ses.ref, n,
                int((_monoton() - t) * 1000), RELUARE_MAX_S))
            pas = 0
        elif acum >= ses.reluare_pana:
            return False
        else:
            pas = RELUARE_PAS_MS
        ses.rec = None
        for capat in ('w', 'r'):
            fd = getattr(ses, capat)
            setattr(ses, capat, None)
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
        if ses not in self._de_reluat:
            self._de_reluat.append(ses)
        self._ceas_reluare.start(pas, True)
        return True

    def _reluari(self):
        """Resume clock (main thread): starting sessions postponed by _amana_pornirea, once more."""
        lista, self._de_reluat = self._de_reluat, []
        for ses in lista:
            if self.oprit or ses.pornita.is_set() or ses not in self.sesiuni:
                continue
            try:
                self._porneste_inregistrarea(ses)
            except Exception:
                jurnal.eroare(ET, 'reluarea pornirii')
        if not self._de_reluat:
            self._porneste_ceasul()

    def _opreste_inregistrarea(self, ses):
        rec, ses.rec = ses.rec, None
        if rec is not None:
            if ses.pornita_bine:
                self._ultima_oprire = _monoton()     # only a started recording (RELUARE_*), not a refusal.
                self._ultima_oprire_ref = ses.ref
            try:
                rec.stop()
            except Exception:
                jurnal.eroare(ET, 'oprirea inregistrarii')
        w, ses.w = ses.w, None
        if w is not None:
            try:
                os.close(w)
            except OSError:
                pass
        if not ses.pornita.is_set():
            ses.eroare = ses.eroare or 'oprit'
            ses.pornita.set()
        ses.oprita.set()
        if ses.r is not None and not ses.fir.is_alive():
            ses._inchide_r()

    def _verifica(self):
        """Clock (main thread): a failed recording (tuning lost, tuner taken) closes its session."""
        for ses in list(self.sesiuni):
            if ses.rec is not None and not ses.eroare:
                eroare = _eroare_rec(ses.rec)
                if ses.tuner is None:
                    ses.tuner = _tuner_rec(ses.rec)
                if eroare:
                    ses.eroare = 'inregistrarea a cazut (%d)' % eroare
                elif not ses.octeti and not ses.notat_fara_date and _monoton() - ses.inceput > SECUNDE_FARA_DATE:
                    ses.notat_fara_date = True
                    jurnal.noteaza(ET, 'sesiune fara date dupa %d s %s: tuner %s' % (
                        SECUNDE_FARA_DATE, ses.ref, _stare_tuner(ses.rec)))
        self._porneste_ceasul()

    def deschise(self, ref=None):
        """Main thread. How many sessions still hold or can take the tuner (recording not stopped, including those
        just starting). With `ref` (carrier reference) only sessions of that service, compared by key: no name, no
        ':' at the end, case-insensitive. After the client leaves, the recording stops only when the main loop processes
        the wakeup; until then the session is counted here."""
        cheie = _cheie_ref(ref) if ref else None
        return sum(1 for s in self.sesiuni if not s.oprita.is_set() and (cheie is None or _cheie_ref(s.ref) == cheie))

    def opreste_sesiunile(self, ref):
        """Main thread. Stops recordings of sessions on the `ref` carrier immediately (same key as open ones):
        tuner is free when the function returns, without waiting for loop wakeup. Session thread sees the pipe
        closed and ends the session itself. -> how many sessions stopped."""
        cheie = _cheie_ref(ref)
        if not cheie:
            return 0
        n = 0
        for ses in list(self.sesiuni):
            if not ses.oprita.is_set() and _cheie_ref(ses.ref) == cheie:
                self._opreste_inregistrarea(ses)
                n += 1
        if n:
            self._porneste_ceasul()
        return n

    def lasa_releul_vechi(self, vechi, cerut, liber):
        """Main thread, on zap (la_zap, la_grup), when the TV leaves `vechi` (text of the previous service). `vechi` can be
        direct DVB or a channel played through a relay on the receiver (ref_releu: path http://127.0.0.1:<any
        port>/<reference>, including address written directly in the bouquet). Local readers of the old service
        might still hold the tuner until they find out the TV has left; new tuning would find it occupied (allocate
        Channel: res -6). `cerut`: text of the requested service (DVB channel or other channel via relay, whose reference the relay
        then requests) or the list of alternatives of a group; `liber()`: True when the TV has a tuner for it. When
        none of the requested ones are on the old channel's transponder and the TV has no tuner, the receiver sessions
        of the old channel stop immediately; if the tuner is still not free (recording object held by a reference
        cycle), garbage is collected once. Network ones remain for cedeaza_televizorului. -> how many sessions
        stopped."""
        tinta = ref_releu(vechi)
        prin_releu = tinta is not None
        if not tinta and _ref_dvb_fara_cale(vechi):
            tinta = vechi
        if not tinta:
            return 0
        cerute = [ref_releu(r) or r for r in (cerut if isinstance(cerut, (list, tuple)) else [cerut])]
        cerute = [r for r in cerute if _ref_dvb_fara_cale(r)]
        if not cerute or any(_acelasi_transponder(tinta, r) for r in cerute):
            return 0
        cheie = _cheie_ref(tinta)
        locale = [ses for ses in self.sesiuni if not ses.oprita.is_set() and _cheie_ref(ses.ref) == cheie
            and _de_pe_receptor(ses)]
        if not locale or liber():
            return 0
        jurnal.noteaza(ET, 'televizorul pleaca de pe %s (%s) spre %s si n-are tuner liber: opresc pe '
            'loc %d sesiuni %s' % (cheie, 'prin releul de pe receptor' if prin_releu else 'DVB direct',
            ', '.join(_cheie_ref(r) for r in cerute), len(locale),
            'ale releului' if prin_releu else 'locale ale serviciului vechi'))
        for ses in locale:
            self._opreste_inregistrarea(ses)
        self._porneste_ceasul()
        if not liber():
            # The tuner is released only when the recording object is destroyed, not at rec.stop(); when a Python reference
            # cycle holds it, this happens at garbage collection, sometimes after minutes (ZAP8 test on SF8008 test
            # receiver: 33 s and 112 s with black screen): garbage is now collected once.
            t = _monoton()
            n = gc.collect()
            jurnal.noteaza(ET, 'dupa oprirea %s tunerul era tot ocupat: gunoiul strans (%d obiecte, %d ms), tuner '
                'liber: %s' % ('releului' if prin_releu else 'cititorilor locali ai serviciului DVB direct',
                n, int((_monoton() - t) * 1000), 'da' if liber() else 'nu'))
        return len(locale)

    # ------------------------------------------------------------ channels left by the TV (LOT2212E)
    def tv_prin_releu(self, ref):
        """Main thread. The TV plays channel `ref` (DVB reference) through a relay on the receiver, which takes it from
        here; from now on its sessions are known to belong to the TV."""
        cheie = _cheie_ref(ref)
        if not cheie:
            return
        self._releu_tv.pop(cheie, None)      # the newest one last
        self._releu_tv[cheie] = None
        while len(self._releu_tv) > RELEU_CANALE_MAX:
            self._releu_tv.pop(next(iter(self._releu_tv)))

    def tv_cere(self, cerut):
        """Main thread. `cerut`: text of the service the TV is on from now on (DVB or through a relay), or None (standby):
        every other channel it played through a relay is left behind."""
        cheie = _cheie_ref(ref_releu(cerut) or cerut)
        acum = _monoton()
        for k, plecat in list(self._releu_tv.items()):
            if k == cheie:
                self._releu_tv[k] = None
            elif plecat is None:
                self._releu_tv[k] = acum

    def _releu_parasit_acum(self, ses):
        """The request of the relay itself (loopback) for a channel the TV left at most RELEU_PLECAT_S ago."""
        if not ses.adresa or ses.adresa[0] not in ADRESE_LOCALE:
            return False
        plecat = self._releu_tv.get(_cheie_ref(ses.ref))
        return plecat is not None and _monoton() - plecat < RELEU_PLECAT_S

    def opreste_ramasele(self, cine, cerut, liber, motiv=MOTIV_TV, ramane=None):
        """Main thread, after tv_cere: `cine` (for the log) needs a tuner for `cerut` (a DVB reference, a channel through a
        relay, or the alternatives of a group). When there is none (`liber()`), the receiver sessions of the channels the TV
        played through a relay and left are stopped one by one, newest first, until there is one. As in _cedeaza, only those
        which can free it: same tuner type, not on the transponder of a requested channel or of `ramane` (the channel of
        the TV, during a recording). Relays of DAB+ / DVB-T2 and the network clients are not among them.
        -> how many sessions stopped."""
        cerute = [ref_releu(r) or r for r in (cerut if isinstance(cerut, (list, tuple)) else [cerut])]
        cerute = [r for r in cerute if _ref_dvb_fara_cale(r)]
        ramane = ref_releu(ramane) or ramane
        pastrate = cerute + ([ramane] if _ref_dvb_fara_cale(ramane) else [])
        feluri = set(_fel_tuner(r) for r in cerute)
        ramase = [ses for ses in self.sesiuni if not ses.oprita.is_set()
            and self._releu_tv.get(_cheie_ref(ses.ref)) is not None and _de_pe_receptor(ses)
            and _fel_tuner(ses.ref) in feluri and not any(_acelasi_transponder(ses.ref, r) for r in pastrate)]
        if not ramase or liber():
            return 0
        n = 0
        for ses in sorted(ramase, key=lambda x: x.inceput, reverse=True):
            jurnal.noteaza(ET, '%s cere %s si n-are tuner liber: opresc sesiunea %s, ramasa de la un canal redat mai devreme '
                'prin releu (%d octeti in %d s)' % (cine, ', '.join(_cheie_ref(r) for r in cerute), ses.ref, ses.octeti,
                int(_monoton() - ses.inceput)))
            ses.cedata = True
            ses.motiv_cedare = motiv
            self._opreste_inregistrarea(ses)
            n += 1
            if liber():
                break
        self._porneste_ceasul()
        return n

    def cedeaza_televizorului(self, ref, liber):
        """Main thread, at zap (la_zap), after stopping the old service. `ref`: the reference text requested by the
        TV; `liber()`: True when the TV has a tuner for it (isPlayable). If not, sessions requested from the network (not
        from the receiver) on another transponder, of the same tuner type, are stopped one by one, newest first, until
        liber() returns true; the stopped recording closes the pipe, and the session thread ends the usual stream
        (socket closed after the last bytes). `ref` can also be the list of alternatives for a group (la_grup). ->
        number of sessions stopped."""
        return self._cedeaza(ref, liber, 'televizorul', MOTIV_TV)

    def cedeaza_inregistrarii(self, ref, liber, tv=None):
        """Main thread, at a real recording (la_inregistrare, la_grup), before it requests the tuner. Like the TV
        (`liber()`: isPlayable for `ref`), but the TV is still running: sessions on its transponder (`tv`, the text of
        the played reference, or None) share the tuner with it, so they remain. `ref` can also be the list of
        alternatives for a group. -> number of sessions stopped."""
        # The socket close notification may still be queued after standby.
        # Release only obsolete TV audio before considering network viewers.
        released = 0
        for ses in self.sesiuni:
            if ses.audio_tv and ses.rec is not None and not _audio_curent(ses.ref, tv):
                ses.cedata = True
                ses.motiv_cedare = MOTIV_INREGISTRARE
                self._opreste_inregistrarea(ses)
                released += 1
        self.tv_cere(tv)
        released += self.opreste_ramasele('o inregistrare', ref, liber, MOTIV_INREGISTRARE, tv)
        return released + self._cedeaza(ref, liber, 'o inregistrare', MOTIV_INREGISTRARE, tv)

    def _cedeaza(self, ref, liber, cine, motiv, ramane=None):
        # `ref`: a reference, or the list of alternatives for a group (la_grup): the tuner type of any of them, not from
        # the transponder of any (there the tuner is shared, so stopping would release nothing).
        grup = isinstance(ref, (list, tuple))
        cerute = [r for r in (ref if grup else [ref]) if _ref_dvb_fara_cale(r)]
        if not cerute:
            return 0
        if not _ref_dvb_fara_cale(ramane):
            ramane = None
        feluri = set(_fel_tuner(r) for r in cerute)
        candidati = [ses for ses in self.sesiuni if ses.rec is not None and not ses.oprita.is_set()
            and not _de_pe_receptor(ses) and _fel_tuner(ses.ref) in feluri
            and not any(_acelasi_transponder(ses.ref, r) for r in cerute)
            and not (ramane and _acelasi_transponder(ses.ref, ramane))]
        if not candidati or liber():
            return 0
        if grup:
            text = 'grupul de alternative (%s)' % ', '.join(_cheie_ref(r) for r in cerute)
        else:
            text = _cheie_ref(cerute[0])
        n = 0
        for ses in sorted(candidati, key=lambda x: x.inceput, reverse=True):
            ip = ses.adresa[0] if ses.adresa else '?'
            jurnal.noteaza(ET, '%s cere %s si n-are tuner liber: opresc fluxul %s cerut de %s (%d octeti in %d s)' % (
                cine, text, ses.ref, ip, ses.octeti, int(_monoton() - ses.inceput)))
            ses.cedata = True
            ses.motiv_cedare = motiv
            self._opreste_inregistrarea(ses)
            n += 1
            if liber():
                break
        self._porneste_ceasul()
        return n

    def refuzuri(self, ref):
        """Main thread. How many sessions of the `ref` carrier were refused in a row (recording did not start: tuner
        busy, tuning failed) since the last successful start. 0 after a successful start or for an unrequested carrier."""
        return self._refuzuri.get(_cheie_ref(ref), 0) if ref else 0

    def uita_refuzurile(self, ref):
        """Main thread. A new zap on the carrier starts the counter from zero (and the pause for channels without data)."""
        if ref:
            self._refuzuri.pop(_cheie_ref(ref), None)
            self._goale.pop(_cheie_ref(ref), None)

    # ------------------------------------------------------------ pause channels without data (0.7.5)
    def pauza_ramasa(self, ref, acum=None):
        """Main thread. How many seconds the `ref` channel pause lasts (0 = recording starts immediately)."""
        g = self._goale.get(_cheie_ref(ref)) if ref else None
        if not g or g['n'] <= GOALE_LIBERE:
            return 0.0
        pauza = PAUZE_GOL_S[min(g['n'] - GOALE_LIBERE, len(PAUZE_GOL_S)) - 1]
        return max(0.0, g['la'] + pauza - (_monoton() if acum is None else acum))

    def _noteaza_capatul(self, ses):
        """Main thread, at the end of a session: with data, the channel pause is forgotten; started successfully and without data, it
        is counted (with its tuner and satellite, for antenna repositioning). Refusals are not included here."""
        cheie = _cheie_ref(ses.ref)
        if not cheie or not ses.pornita_bine:
            return
        if ses.octeti >= PRAG_DATE_OCTETI:
            if self._goale.pop(cheie, None) is not None:
                jurnal.noteaza(ET, 'canalul %s da iar date: fara pauza' % ses.ref)
            return
        acum = _monoton()
        g = self._goale.setdefault(cheie, {'n': 0, 'la': acum, 'cerere': acum, 'tuner': None})
        g['n'] += 1
        g['la'] = g['cerere'] = acum
        if ses.tuner is not None:
            g['tuner'] = ses.tuner
        if g['n'] > GOALE_LIBERE:
            jurnal.noteaza(ET, 'canalul %s fara date in %d sesiuni la rand: urmatoarea pornire peste %d s' % (
                ses.ref, g['n'], int(round(self.pauza_ramasa(ses.ref, acum)))))

    def fara_pauza(self, ref):
        """Main thread. The next channel request starts the recording immediately (the counter remains: if data does not arrive
        then either, the next pause is the long one). -> True if it was a pause to be cleared."""
        g = self._goale.get(_cheie_ref(ref)) if ref else None
        if not g:
            return False
        g['la'] = -1e9
        return True

    def tunere(self, acum=None):
        """Main thread. Tuners held (or re-requested) by server sessions: [{'slot', 'orbital', 'locked', 'ref', 'in_pauza'}].
        Started sessions: recording tuner, currently reading. Channels without data that the client still requests
        (for at most CERERE_RECENTA_S): tuner of their last session, no signal, even if there is no recording
        currently (pause or the moment between two requests)."""
        acum = _monoton() if acum is None else acum
        lista, vazute = [], set()
        for ses in list(self.sesiuni):
            if ses.rec is None or ses.oprita.is_set():
                continue
            t = _tuner_rec(ses.rec, cu_semnal=True)
            if t is None:
                continue
            vazute.add(_cheie_ref(ses.ref))
            lista.append({'slot': t[0], 'orbital': t[1], 'blocat': t[2], 'ref': ses.ref, 'in_pauza': False})
        for cheie, g in list(self._goale.items()):
            if cheie in vazute or g.get('tuner') is None or acum - g['cerere'] > CERERE_RECENTA_S:
                continue
            lista.append({'slot': g['tuner'][0], 'orbital': g['tuner'][1], 'blocat': False, 'ref': cheie,
                'in_pauza': True})
        return lista

    def stare(self):
        return {'asculta': self.sock is not None, 'sesiuni': len(self.sesiuni), 'pornite': self.pornite,
                'refuzate': self.refuzate,
                'detalii': [{'ref': s.ref, 'octeti': s.octeti, 'secunde': int(_monoton() - s.inceput),
                             'eroare': s.eroare} for s in self.sesiuni]}


def _cheie_ref(ref):
    """DVB reference as comparison key: first 10 fields, lowercase, no ':' at the end."""
    return ':'.join(str(ref or '').split(':')[:10]).rstrip(':').lower()


def _ref_dvb_fara_cale(ref):
    """Text of a DVB channel reference (type 1, with service number, no path): what a tuner can request."""
    p = str(ref or '').split(':')
    if len(p) < 10 or p[0] != '1' or (len(p) > 10 and p[10].strip()):
        return False
    try:
        return int(p[1] or '0') & (1 | 2 | 64) == 0 and int(p[3] or '0', 16) != 0
    except ValueError:
        return False


def _audio_curent(ref, tv):
    return _ref_dvb_fara_cale(tv) and _cheie_ref(ref) == _cheie_ref(tv)


def _acelasi_transponder(a, b):
    """Two DVB references on the same transponder (TSID, ONID, namespace): the tuner is shared."""
    pa, pb = str(a or '').split(':'), str(b or '').split(':')
    try:
        return len(pa) > 6 and len(pb) > 6 and all(int(pa[i] or '0', 16) == int(pb[i] or '0', 16) for i in (4, 5, 6))
    except ValueError:
        return False


def _fel_tuner(ref):
    """Tuner type of a reference, by namespace: 'ct' cable and terrestrial (FFFF..., EEEE...; combined tuners take
    both), otherwise 's' (satellite, orbital position at the top). ATSC channels (0.8.0, lib/dvb/hdsatsc.h) have
    the OE-Alliance list namespace, EEEE... or FFFF..., so they also come out as 'ct'; the 'atsc' branch (DDDD...) does
    not catch any channel: DDDD is only the kernel's deletion flag, not a channel namespace."""
    try:
        sus = int(str(ref or '').split(':')[6], 16) >> 16
    except (IndexError, ValueError):
        return None
    return 'ct' if sus in (0xFFFF, 0xEEEE) else 'atsc' if sus == 0xDDDD else 's'


def _canal_inca_tinut(ref):
    """STM0212A (REPLAY_*): the channel (TSID, ONID, namespace) of the `ref` reference is still allocated in the tuner manager
    (eDVBResourceManager.getChannelUseCounts, lib/dvb/hdscedare.h). False when it cannot be determined (other enigma2)."""
    p = str(ref or '').split(':')
    try:
        tsid, onid, ns = int(p[4], 16), int(p[5], 16), int(p[6], 16)
        from enigma import eDVBResourceManager
        citire = getattr(eDVBResourceManager.getInstance(), 'getChannelUseCounts', None)
        if citire is None:
            return False
        # uses above the cache one (c[5]): only the cache does not hold the tuner (allocateChannel releases it).
        return any(int(c[0]) == tsid and int(c[1]) == onid and (int(c[2]) & 0xFFFFFFFF) == ns
                   and int(c[3]) > (1 if c[5] else 0) for c in citire())
    except Exception:
        return False


def _al_televizorului(ref):
    """STM0212A: `ref` is on the transponder of the channel on the TV (in standby there is none)."""
    try:
        import NavigationInstance
        nav = NavigationInstance.instance
        acum = nav.getCurrentlyPlayingServiceReference() if nav is not None else None
        return acum is not None and _acelasi_transponder(acum.toString(), ref)
    except Exception:
        return False


def _eroare_rec(rec):
    try:
        e = rec.getError()
    except Exception:
        return 0
    if isinstance(e, (tuple, list)):
        e = e[-1] if e else 0
    try:
        return int(e or 0)
    except (TypeError, ValueError):
        return 0


def _tuner_rec(rec, cu_semnal=False):
    """Return the recording slot and orbit, optionally with confirmed RF for motor recovery."""
    try:
        fi = rec.frontendInfo()
        if fi is None:
            return None
        slot = int((fi.getFrontendData() or {}).get('tuner_number', -1))
        orbital = int((fi.getTransponderData(True) or {}).get('orbital_position', -1))
        if slot < 0 or orbital < 0:
            return None
        if not cu_semnal:
            return slot, orbital
        from Components import HdsMotorTuner
        return slot, orbital, HdsMotorTuner.semnalConfirmat(HdsMotorTuner._stareServiciu(fi))
    except Exception:
        return None


def _stare_tuner(rec):
    """Tuning state of the recording, for the log: tuner_state from enigma2 (LOCKED, TUNING, FAILED...)."""
    try:
        fi = rec.frontendInfo()
        d = fi.getFrontendStatus() if fi is not None else None
        text = '%s, blocat %s' % (d.get('tuner_state'), d.get('tuner_locked')) if isinstance(d, dict) else '?'
    except Exception as e:
        text = 'necunoscut (%s)' % e
    try:
        # Program from PMT and recording demux (eDVBServiceRecord::getStreamingData). PIDs remembered in lamedb (c:18,
        # data PID of carriers on 30W) do not appear here, although the recording puts them in the filter (RECORD:
        # PID remembered, in hds-interfata.log): without that line, the filter has only what is here.
        s = rec.stream()
        date = s.getStreamingData() if s is not None else None
        if isinstance(date, dict):
            text += '; program din PMT (fara PID-urile din lamedb) %s' % str(sorted(date.items()))[:300]
        else:
            text += '; program %r (neacordat sau fara PID-uri)' % (date,)
    except Exception as e:
        text += '; pid-uri necunoscute (%s)' % e
    return text


def _termen_trimitere(conn, secunde):
    """SO_SNDTIMEO on socket: a send (and splice to socket) that cannot put anything for so long returns with EAGAIN
    instead of waiting indefinitely; the socket remains blocking for the rest."""
    import struct
    eroare = None
    # struct timeval: two 64-bit numbers (Linux on 64-bit and armv7 receiver, where SO_SNDTIMEO is the
    # 64-bit time variant), or two longs (32-bit systems with the old variant).
    for forma in ('qq', 'll'):
        try:
            conn.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, struct.pack(forma, int(secunde), 0))
            return True
        except (OSError, socket.error, AttributeError, ValueError, struct.error) as e:
            eroare = e
    jurnal.noteaza(ET, 'SO_SNDTIMEO: %s' % eroare)
    return False


def _neblocant(fd):
    import fcntl
    fl = fcntl.fcntl(fd, fcntl.F_GETFL)
    fcntl.fcntl(fd, fcntl.F_SETFL, fl | os.O_NONBLOCK)


_server = []


def porneste():
    """From image.start (main thread). Once per process. -> the server or None."""
    if _server:
        return _server[0]
    s = Server(gazda=GAZDA_RETEA if retea_pornita() else GAZDA)
    if s.porneste():
        _server.append(s)
        _urmareste_reteaua(s)
        _leaga_zap()
        _leaga_inregistrarea()
        _leaga_grupul()
        return s
    return None


def _tuner_liber(sref):
    """A tuner can take `sref` now (isPlayable, nothing ignored): at zap the old service is already stopped when extensions
    are called; at a recording the TV keeps its tuner (on the same transponder it shares it)."""
    try:
        from enigma import eServiceCenter, eServiceReference
        info = eServiceCenter.getInstance().info(sref)
        return bool(info and info.isPlayable(sref, eServiceReference()))
    except Exception:
        return True                          # cannot be determined: nothing stopped.


def _tuner_liber_text(text):
    """_tuner_free for the text of a DVB reference (the channel requested by a relay on the receiver)."""
    try:
        from enigma import eServiceReference
        return _tuner_liber(eServiceReference(text))
    except Exception:
        return True


def _starea_tunerelor(text):
    """SCB0212A (02.12.2026, AS356 support): for the log line of a -6 refusal (errAllSourcesBusy), if a tuner can
    take the channel now and what channel the TV holds (FBC tuners on the same cable cannot take a satellite other
    than the one on the TV). Reads only."""
    tv = None
    try:
        import NavigationInstance
        nav = NavigationInstance.instance
        acum = nav.getCurrentlyPlayingServiceReference() if nav is not None else None
        # first 10 fields only: after them comes the address of an internet channel (may have username and password).
        tv = ':'.join(acum.toString().split(':')[:10]) if acum is not None else None
    except Exception:
        tv = None
    return 'un tuner poate lua canalul: %s; televizorul pe %s' % ('da' if _tuner_liber_text(text) else 'nu',
                                                                   tv or 'nimic')


def _text_serviciu(ref):
    """Text of a reference (eServiceReference or text), or None."""
    if ref is None:
        return None
    try:
        return ref.toString()
    except Exception:
        return str(ref)


def la_zap(nav, playref, *rest):
    """Navigation.playServiceExtensions: first the local sessions of the channel the TV is leaving
    (Server.lasa_releul_vechi, with nav.hdsRefDinainteDeZap; they no longer have anyone to stream to), then the
    TV's priority over sessions requested from the network (Server.cedeaza_televizorului). Reference remains unchanged;
    no error stops the zap."""
    s = obtine()
    if s is None or playref is None:
        return playref
    text = playref.toString()
    tinta = ref_releu(text)
    s.tv_cere(text)
    if tinta is not None:                    # a relay address written directly in the bouquet
        s.tv_prin_releu(tinta)
    if not s.sesiuni:
        return playref
    liber = (lambda: _tuner_liber(playref)) if tinta is None else (lambda: _tuner_liber_text(tinta))
    try:
        s.lasa_releul_vechi(_text_serviciu(getattr(nav, 'hdsRefDinainteDeZap', None)), text, liber)
    except Exception:
        jurnal.eroare(ET, 'plecarea de pe serviciul TV vechi')
    try:
        s.opreste_ramasele('televizorul', text, liber)
    except Exception:
        jurnal.eroare(ET, 'sesiunile ramase ale releului')
    try:
        s.cedeaza_televizorului(text, lambda: _tuner_liber(playref))
    except Exception:
        jurnal.eroare(ET, 'intaietatea televizorului')
    return playref


def _lista_zap():
    try:
        from Navigation import Navigation
        return Navigation.playServiceExtensions
    except Exception:
        return None


def _leaga_zap(lista=None):
    """At server start: la_zap at the beginning of zap extensions (before relays and the backup tuner)."""
    lista = _lista_zap() if lista is None else lista
    if isinstance(lista, list) and la_zap not in lista:
        lista.insert(0, la_zap)


def _dezleaga_zap(lista=None):
    lista = _lista_zap() if lista is None else lista
    while isinstance(lista, list) and la_zap in lista:
        lista.remove(la_zap)


def _simulata():
    """The recording request is only a check: local variable `simulate` of Navigation._recordingExtensions (the
    frame calling the extension), searched in at most three frames above the extension. Unread: real recording
    (the recording wins), like DAB+ / DVB-T2 relays (start._simulation)."""
    try:
        cadru = sys._getframe(2)             # 0 this function, 1 la_inregistrare, 2 who called the extension.
        for _pas in range(3):
            if cadru is None:
                break
            if 'simulate' in cadru.f_locals:
                return bool(cadru.f_locals['simulate'])
            cadru = cadru.f_back
    except Exception:
        pass
    return False


def _ref_tv(nav):
    """Text of the reference currently played by the TV, or None (stopped, standby, cannot be determined)."""
    try:
        r = nav.getCurrentlyPlayingServiceReference()
        return r.toString() if r is not None else None
    except Exception:
        return None


def _in_principal():
    try:
        from . import fir
        return fir.in_principal()
    except Exception:
        return True


def la_inregistrare(nav, ref, *rest):
    """Navigation.recordServiceExtensions: priority of actual recordings over sessions requested from the network
    (Server.cedeaza_inregistrarii). Without sessions (and at every simulated guide import check) it returns immediately.
    From a thread other than the main one enigma2 is not touched: handover is done in the main thread, as soon as
    possible, and the timer finds it at the next attempt. Reference remains unchanged; no error stops the recording."""
    s = obtine()
    if s is None or not s.sesiuni or ref is None or _simulata():
        return ref
    try:
        text = ref.toString()
        # A queued recording must use the service current at dispatch time.
        def release():
            s.cedeaza_inregistrarii(text, lambda: _tuner_liber(ref), _ref_tv(nav))

        if not _in_principal():
            from . import fir
            jurnal.noteaza(ET, 'o inregistrare din alt fir cere %s: cedez in firul principal' % _cheie_ref(text))
            fir.programeaza(release)
            return ref
        release()
    except Exception:
        jurnal.eroare(ET, 'intaietatea inregistrarii')
    return ref


def _lista_inregistrare():
    try:
        from Navigation import Navigation
        return Navigation.recordServiceExtensions
    except Exception:
        return None


def _leaga_inregistrarea(lista=None):
    """At server start: la_inregistrare at the QUEUE of recording extensions, after DAB+ / DVB-T2 relays
    (placed before, at session start), which give their tuner to any real recording."""
    lista = _lista_inregistrare() if lista is None else lista
    if isinstance(lista, list) and la_inregistrare not in lista:
        lista.append(la_inregistrare)


def _dezleaga_inregistrarea(lista=None):
    lista = _lista_inregistrare() if lista is None else lista
    while isinstance(lista, list) and la_inregistrare in lista:
        lista.remove(la_inregistrare)


def _alternative(grup):
    """Texts of DVB alternatives for group `grup` (channels requiring a tuner), in group order; [] if they cannot
    be found."""
    try:
        from enigma import eServiceCenter
        lista = eServiceCenter.getInstance().list(grup)
        texte = (lista and lista.getContent('S', True)) or []
    except Exception:
        return []
    return [t for t in texte if _ref_dvb_fara_cale(t)]


def la_grup(nav, grup, liber, inregistrare=False, *rest):
    """Navigation.grupFaraTuner: none of a group's alternatives has a tuner (Navigation.celMaiBunDinGrup), so
    zap and recording do not reach la_zap / la_inregistrare. Same priority, on all DVB alternatives of the
    group: for zap like TV, for an actual recording like recordings (sessions on the TV's transponder
    remain); `liber()` (given by Navigation, same question as for alternative selection) says when an
    alternative has a tuner. Simulated checks do not reach here. No error stops the zap or recording."""
    s = obtine()
    if s is None or not s.sesiuni or grup is None:
        return
    try:
        alternative = _alternative(grup)
        if not alternative:
            return
        if not inregistrare:
            # Navigation chooses the alternative before stopping the old service: the TV is still playing that channel.
            s.lasa_releul_vechi(_ref_tv(nav), alternative, liber)
            s.opreste_ramasele('televizorul', alternative, liber)
            s.cedeaza_televizorului(alternative, liber)
            return
        def release():
            s.cedeaza_inregistrarii(alternative, liber, _ref_tv(nav))

        if not _in_principal():
            from . import fir
            jurnal.noteaza(ET, 'o inregistrare din alt fir cere grupul de alternative (%s): cedez in firul principal' % (
                ', '.join(_cheie_ref(r) for r in alternative)))
            fir.programeaza(release)
            return
        release()
    except Exception:
        jurnal.eroare(ET, 'intaietatea pe grupul de alternative')


def _lista_grup():
    try:
        from Navigation import Navigation
        return Navigation.grupFaraTuner
    except Exception:
        return None


def _leaga_grupul(lista=None):
    """At server startup: la_grup in Navigation.grupFaraTuner (once)."""
    lista = _lista_grup() if lista is None else lista
    if isinstance(lista, list) and la_grup not in lista:
        lista.append(la_grup)


def _dezleaga_grupul(lista=None):
    lista = _lista_grup() if lista is None else lista
    while isinstance(lista, list) and la_grup in lista:
        lista.remove(la_grup)


def _urmareste_reteaua(s):
    """0.7.0: upon changing the home network setting (TV or web) the server reconnects, immediately."""
    try:
        import sys
        element = sys.modules['Components.config'].config.misc.hds_fluxuri_retea_acasa
    except Exception:
        return
    element.addNotifier(lambda el: s.schimba_reteaua(el.value), initial_call=False)


def opreste():
    _dezleaga_zap()
    _dezleaga_inregistrarea()
    _dezleaga_grupul()
    while _server:
        _server.pop().opreste()


def obtine():
    return _server[0] if _server else None


def sesiuni_deschise(ref=None):
    """Main thread. Local server sessions that still hold or can take the tuner (Server.open), or None if the server is
    not running. This is how DAB+ / DVB-T2 controllers find out when the tuner was released after the relay left."""
    s = obtine()
    return s.deschise(ref) if s is not None else None


ADRESE_LOCALE = ('127.0.0.1', '::1', '::ffff:127.0.0.1')


def _de_pe_receptor(ses):
    """The session client is the receiver itself: 127.0.0.1, or its network address (then the client address is the same
    as the local link address). The module relay requests the channel from 127.0.0.1 for the TV, but from the receiver's
    network address for a device in the house (it takes it from the device's request; WCR test on SF8008 test receiver, 14.11.2026)."""
    ip = ses.adresa[0] if ses.adresa else None
    if not ip:
        return False
    if ip in ADRESE_LOCALE:
        return True
    stiut = getattr(ses, 'locala', None)     # 0.7.8: remembered, so that after closing the socket it remains the same.
    if stiut is not None:
        return stiut
    try:
        ses.locala = ses.conn.getsockname()[0] == ip
    except Exception:
        return False
    return ses.locala


def sesiuni_locale(ref):
    """Main thread. How many open sessions of service `ref` (same key as open ones) were requested from the receiver
    (_from_the_receiver): this is how the channel gets the access module relay (Stream Relay). As long as the relay provides a
    channel, the module sends its words only to the relay (Components/HdsTransmisie.py, TEXT_GASIT_RELEU). 0 without server."""
    s = obtine()
    cheie = _cheie_ref(ref)
    if s is None or not cheie:
        return 0
    return sum(1 for x in list(s.sesiuni) if not x.oprita.is_set() and _cheie_ref(x.ref) == cheie
        and _de_pe_receptor(x))


def _client_din_retea(ses):
    """The session of a network client receiving (or just starting) a stream: reference read, not refused, not
    stopped, not a receiver relay."""
    return bool(ses.ref) and not ses.eroare and not ses.in_pauza and not ses.oprita.is_set() and not _de_pe_receptor(ses)


def clienti_din_retea():
    """0.7.8, main thread. Network clients, in order of arrival, like eStreamServer.getConnectedClients from OE-Alliance:
    [(address, reference, 0)] (0 = no transcoding). Receiver relays (Stream Relay for TV, DAB+, DVB-T2) are not
    clients: this is how the TV plays those channels. [] without server. Read by enigma.eStreamServer (HdsEnigmaCompat),
    skins (ClientsStreaming converter, ServiceInfoBar addon) and plugins."""
    s = obtine()
    if s is None:
        return []
    return [(str(x.adresa[0]), x.ref, 0) for x in list(s.sesiuni) if _client_din_retea(x)]


def opreste_clientul(ip=None, ref=None):
    """0.7.8, main thread. Stops the first network client with address `ip` and reference `ref` (same key as in open;
    without them, the first client), like eStreamServer.stopStreamClient / stopStream. The client receives the usual
    end of stream, the tuner is free when the function returns. -> True if it stopped one."""
    s = obtine()
    if s is None:
        return False
    cheie = _cheie_ref(ref) if ref else None
    for ses in list(s.sesiuni):
        if not _client_din_retea(ses):
            continue
        if ip is not None and str(ses.adresa[0]) != str(ip):
            continue
        if cheie is not None and _cheie_ref(ses.ref) != cheie:
            continue
        jurnal.noteaza(ET, 'fluxul %s cerut de %s oprit de pe receptor (%d octeti in %d s)' % (
            ses.ref, ses.adresa[0], ses.octeti, int(_monoton() - ses.inceput)))
        ses.cedata = True
        ses.motiv_cedare = MOTIV_OPRIT
        s._opreste_inregistrarea(ses)
        s._porneste_ceasul()
        return True
    return False


def opreste_sesiunile(ref):
    """Main thread. Sessions on carrier `ref` stop immediately (Server.opreste_sesiunile). -> their number, 0 if
    the server is not running."""
    s = obtine()
    return s.opreste_sesiunile(ref) if s is not None else 0


def frontend_sesiune(ref):
    """Main thread. frontendInfo() of the recording of a session opened on the `ref` carrier: the tuner holding the channel
    that Stream Relay (OSCam/NCam) takes from here. None if there is no session or the server is not running."""
    s = obtine()
    cheie = _cheie_ref(ref)
    if s is None or not cheie:
        return None
    for ses in list(s.sesiuni):
        rec = ses.rec
        if rec is None or ses.oprita.is_set() or _cheie_ref(ses.ref) != cheie:
            continue
        try:
            fe = rec.frontendInfo()
        except Exception:
            fe = None
        if fe is not None:
            return fe
    return None


def ref_releu(sref):
    """DVB reference played via Stream Relay from the receiver (path http://127.0.0.1:<port>/<reference>, like
    HdsStreamRelay.textReleu), or None for any other reference."""
    campuri = str(sref or '').split(':')
    if len(campuri) < 11:
        return None
    cale = campuri[10].replace('%3a', ':').replace('%3A', ':')
    for inceput in ('http://127.0.0.1:', 'http://localhost:'):
        if cale.lower().startswith(inceput):
            rest = cale[len(inceput):].split('/', 1)
            if len(rest) == 2 and rest[0].isdigit() and re.match(r'^1:0:[0-9a-fA-F]+:', rest[1]):
                return rest[1]
    return None


def aceeasi_sursa_releu(cerut, sursa):
    """Navigation can expose either the original service or the local relay URL."""
    return _cheie_ref(ref_releu(cerut) or cerut) == _cheie_ref(sursa)


def inregistrare_releu(ref):
    """Return the active local recording for this exact DVB service, on the main thread."""
    server = obtine()
    if server is None or not REF_BUNA.fullmatch(ref):
        return None
    cheie = _cheie_ref(ref)
    for ses in server.sesiuni:
        if (ses.rec is not None and not ses.oprita.is_set() and not ses.plecata and not ses.eroare
                and _cheie_ref(ses.ref) == cheie and _de_pe_receptor(ses)):
            return ses.rec
    return None


def frontend_releu(sref):
    """Main thread. For a channel played via Stream Relay: frontendInfo() of the tuner holding it (of the 8001 session from
    which the relay takes the stream). The played channel is a stream, without its own tuner: enigma2 gives 0 for signal and
    quality. None for any other service."""
    tinta = ref_releu(sref)
    return frontend_sesiune(tinta) if tinta else None


def frontend_serviciu(service):
    """Main thread. frontendInfo() to read for a played service (Sources.FrontendStatus / FrontendInfo, external
    skins): for Stream Relay the tuner holding the channel, otherwise the service's."""
    if service is None:
        return None
    try:
        from enigma import iServiceInformation
        info = service.info()
        fe = frontend_releu(info.getInfoString(iServiceInformation.sServiceref)) if info is not None else None
        if fe is not None:
            return fe
    except Exception:
        pass
    return service.frontendInfo()


def tv_prin_releu(sref):
    """Main thread. The TV starts `sref`, a channel through a relay on the receiver (Server.tv_prin_releu); anything else:
    nothing."""
    s = obtine()
    tinta = ref_releu(sref)
    if s is not None and tinta:
        s.tv_prin_releu(tinta)


def refuzuri(ref):
    """Main thread. Sessions of the `ref` carrier refused in a row (Server.refusals), or None if the server is not running
    (other images: there the streamserver does not say such a thing)."""
    s = obtine()
    return s.refuzuri(ref) if s is not None else None


def uita_refuzurile(ref):
    s = obtine()
    if s is not None:
        s.uita_refuzurile(ref)


def tunere():
    """Main thread. Tuners of server sessions (Server.tuners): antenna repositioning (Components/HdsMotorPozitie)
    sees the motor tuner held by the access module relay when the TV program has no tuner. [] without
    server."""
    s = obtine()
    return s.tunere() if s is not None else []


def fara_pauza(ref):
    """Main thread. Channel `ref` pause is cleared (Server.fara_pauza): antenna reset forgets position, and the next
    session's tuning sends the motor command. False without server or without pause."""
    s = obtine()
    return s.fara_pauza(ref) if s is not None else False
