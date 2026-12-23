# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTransmisie.py: channel streaming to browser (TV in browser, web page /tv). TV screen: Menu > Settings >
# Network & Connections > Network streaming (Screens/HdsTransmisie.py); web pair: HdsWebControl/tv_web.py.
#
# STREAM: service TS, without recoding. Video H.264 (and HEVC, where the browser decodes it) and channel audio
# pass through as is; mpegts.js repacks them in the browser. MPEG-2 / MPEG-1 image (and MP2 / MP3 / AC-3 audio
# of those channels) is decoded by the wasm player in the page (HdsWebControl/hds-player.js, FFmpeg decoder in
# WebAssembly), when the browser has it (wasm=1 from page): receiver sends the same stream, nothing extra on its processor. Tuner takes a enigma2 recording made
# directly with eServiceCenter.record (usual channel allocation), written to a process pipe (/proc/self/fd/N), not
# to disk: same path as local server 8001 (Hds/DabT2/server8001.py). A thread per session moves data from the
# pipe to the browser socket, on full TS packets, and rewrites PAT and PMT for mpegts.js (RescrierePsi: single
# program, image, and single audio track that the browser can play). As long as no browser is connected, the
# thread reads the pipe in void (recording write does not block on a full pipe), and the session stops itself after
# config.hds_transmisie.wait seconds; a page reload during this time finds the session alive and does not open
# another recording.
#
# DRIVER MEMORY (measured on Amiko Viper 4K V20, HiSilicon): all those recording on the same demux share a single
# driver recording channel; when destroyed, its buffer (DMX_RecBuf, 4 MB of vmalloc addresses) remains
# unreleased until receiver reboot. Demux guard (lib/dvb/hdspazademux.h, PID 0x000F) keeps it between sessions
# on demuxes 0 and 1: it makes the first recording after enigma2 boot and is destroyed once, at its exit (measured
# on receiver: single instance, DMX_RecBuf unchanged between recordings). When free vmalloc
# drops too low, video decoder (requests ~17 MB in one chunk) no longer starts. Therefore, and as a reserve
# without guard: when changing channel on the same transponder, the new recording
# starts before the old one stops (recording channel remains open, nothing is lost), and a session without a
# browser still lives `asteptare` seconds (page reload reuses it). Stopping releases nothing, so memory
# guard is at boot: a new session is refused when less than sesiuni8001.PRAG_LIBER_KB free would
# remain after it or a gap smaller than PRAG_GOL_KB (these two only on HiSilicon, sesiuni8001.hisilicon), or when
# sesiuni8001.state() requests reboot. Each
# new recording is counted in the common counter with DAB+ / DVB-T2 relays (sesiuni8001.note).
#
# MOTORIZED ANTENNA: a transmission does
# not start anything that requires another transponder or antenna position. On a receiver with motor (USALS /
# DiSEqC 1.2) or with a single satellite tuner, a satellite channel works ONLY from the TV's transponder (in
# standby, of the previous channel): recording then shares the TV channel (eDVBResourceManager reuses it), so
# the tuner is not retuned and no command goes to the motor (motor commands only go from a tuning, sec.cpp). IN
# STANDBY, WITHOUT MOTOR: TV does not hold the tuner, and without motor no tuning moves the antenna (a DiSEqC switch
# moves nothing), so any channel works, from any satellite and any frequency, if the tuner is free (like on classic
# images). With motor, the above rule remains (satellite and frequency of the previous channel). Upon exiting
# standby, the TV wins, like any zap (_laZap, yields).
# Two new starts (new recordings) have at least PAUZA_COMUTARE_S between them: very fast switches no longer reach
# the driver and access module as a burst.
#
# ENCRYPTED CHANNELS: recording an encrypted channel creates
# new channels for its PIDs on the TV demux, and the decryption program binds the key to them too; a stop followed
# quickly by a start (record_stop, record_start after 11 s, key bound after another 6 s) blocked the card (12.10,
# without guard: last stop destroyed the recording channel, next start made it again). With demux guard (DRIVER
# MEMORY) the recording channel remains, but new channels on image and audio PIDs and key binding on them come
# with every session; fast encrypted switches were tested on receiver (pause and age 0 s, 22 of sessions at 1-2
# s, clean driver), so the serialization below remains, but with small defaults (age and pause: hidden
# settings, VARSTA_CRIPTAT_S and PAUZA_CRIPTAT_S). Encrypted ones are transmitted
# only with the hidden setting config.hds_transmisie.encrypted (default Yes, after test on receiver; not on TV and not in page) and only
# serialized:
# - an encrypted session does not stop earlier than the age (config.hds_transmisie.criptate_varsta, default
#   VARSTA_CRIPTAT_S) from the first data: the requested stop is deferred
#   (for the page the session is stopped, the recording continues, the thread reads the pipe in vain; the clock performs the
#   actual stop). Not deferred: yields (TV or a recording requests the tuner), recording error, thread finished, channel
#   change to another transponder;
# - no encrypted start while a stop is deferred and not earlier than the pause (config.hds_transmisie.criptate_pauza,
#   default PAUZA_CRIPTAT_S) from the last actual stop of an encrypted stream;
# - a switch to an encrypted channel does not overlap with an encrypted session (first its stop, then pause); an
#   unencrypted session on the same transponder stops after starting, as before;
# - the request that must wait receives CRIPTAT_ASTEAPTA and starts nothing (secundeCriptat() = how much is left):
#   page asks again only for the last chosen channel, external players wait in request (asteaptaCriptat; a new one
#   of the same key replaces it). Last request wins: an encrypted session with stop still pending resumes if the same
#   browser requests the same channel again. Unencrypted
# ones work as before; stopping them does not start the pause of encrypted starts (only stopping an encrypted
# session, or one found encrypted after start, starts it: _stopRecording).
#
# FOLLOW TV: live box in panel (and "Watch live" on TV channel) follows what is running on TV. Page keeps a long
# request open (tv_web /api/tv-upcoming, urmaresteTv): zap extension (_laZap, called at the start of every
# zap, from anywhere it comes) notifies the main thread, after zap; clock notifies it at standby and at deadline
# (URMEAZA_S). Page then starts the NOW channel of the TV (tv_web: follows=1). Nothing stops from the page before
# a zap: on the same frequency, the new recording starts first (demux recording channel remains open, and an
# encrypted start does not wait for pause), on another frequency the zap releases the tuner itself (yields).
# Stops have a code for the page (stopped: "zap", "standby", "fara_date", "undecrypted" ...).
# "Watch live" on a channel that the transmission cannot take without TV (motor, single satellite tuner):
# mutareTv says if TV can switch to it; zap is done by the channel page (/api/channels-start).
#
# DECRYPTION: session of an encrypted channel (or whose stream exits encrypted) has `decriptare`: "wait" while cam
# is still trying, "running" when image exits clear from recording (transport_scrambling_control bits of image,
# from RescrierePsi; session thread reads them even without browser connected while not decided), "no" when cam
# answered definitely that it cannot (JurnalCam: "not found", "rejected", "no matching reader" on channel SID, at two
# requests at least REFUZ_CICLURI_S apart or after REFUZ_TARZIU_S) or does not answer at all (DECRIPTARE_FARA_RASPUNS_S;
# with undecided answers, at most DECRIPTARE_MAX_S; both counted after DECRYPTION DEADLINES, from TV zap on
# channel, with DECRIPTARE_MIN_S from first data; an encrypted session without any byte no longer stops as "fara_date").
# At "no" the session stops (code "undecrypted", textNedecriptat: TEXT_NEDECRIPTAT; when cam answered "found"
# and image remained encrypted anyway, TEXT_GASIT_RELEU or TEXT_GASIT, the real reason). External
# players received the stream only at "running" (asteaptaDecriptarea); from 02.12.2026 they receive it on the spot,
# like on 8001 (EXTERNAL PLAYERS LIKE ON 8001, below), and at "no" the session stops
# and connection closes. Image is not "clear" even when encryption bits are 0, but image PES starts do not have
# 00 00 01 (packets undecrypted or decrypted with another key; Chrome writes then "packet_start_code_prefix"):
# RescrierePsi, ENCRYPTED. SAME CHECK ON BOTH PATHS: "Watch live" usually starts a channel that TV has already read
# (canalCriptat = Yes, "wait" from start); page following TV starts channel at 0,5-2 s after zap, when TV
# PMT hasn't arrived (sIsCrypted -1), access is not remembered, and lamedb can give it FTA. Clock then re-reads
# canalCriptat() for the young session without decryption (_encryptedLate, up to DECRIPTARE_FARA_RASPUNS_S from first data)
# and switches it to "wait" as at start; canal_criptat (stop postponement, serialization) remains the one from start.
# Night test 13-14.10: FRANCE 2, DAZN 2, 13th Street, HISTORY, Cartoon Network were without image and without message.
#
# CHANNEL LIST AND SIGN: each session recording is marked as yielding on zap (setYieldsToZap, lib/dvb/hdscedare.h):
# the TV channel list queries the tuner manager as if for a zap and no longer grays out channels from other
# frequencies solely due to transmission (on zap the transmission yields, see below). A true recording is
# not marked: what cannot be started because of it remains gray. The same recordings show the "in network" sign
# (transmise(), urmaresteTransmise): in the channel list, in the info bars, and on the web channel page.
#
# PRIORITY: the TV and recordings win. Navigation.playServiceExtensions and recordServiceExtensions (set
# only while sessions exist): before a zap or a true recording (not a timer check) that cannot take
# a tuner, sessions on another transponder stop immediately (the tuner is free when the function returns), and
# the page receives the reason. On the same transponder, nothing stops (the tuner is shared). At an alternative
# group with no free alternative, Navigation.grupFaraTuner (cedeazaGrup): sessions that are not on the transponder
# of any alternative, only as much as needed.
#
# EXTERNAL PLAYERS GONE (home devices: Kodi, Emby, VLC): a player that closes the connection usually does not return (stopped,
# another channel requested via another request). Its session does not take the place of others: from EXTERN_PREDA_S
# without a connection it no longer enters the session limit (poateIncepe), and a start that needs space stops it (_faLoc); with
# no one, it stops itself after EXTERN_FARA_CLIENT_S (at most the browser wait setting). A short reconnection (probe and
# then playback of a media server, a pause) finds the session alive and does not start anything new on the demux.
# EXTERNAL PLAYER WAITS: a request waiting for the pause between starts (PREA_REPEDE) is retried when the pause passes;
# only the one waiting for the turn of an encrypted channel (CRIPTAT_ASTEAPTA) also waits for the encrypted pause.
# The session thread that ended no longer receives connections (attach, under the session lock), and its session is no
# longer reused (sesiunePentru): a new connection starts a new session, it does not remain hung.
#
# EXTERNAL PLAYERS AS ON 8001 (STM0212A, support AS351, 02.12.2026: DVBViewer with the /tv-external playlist gave
# "Tuning Error" and ~30 s when changing the channel; on 8001 the same thing started in 0,06-0,48 s). An external player
# that changes the channel (same key) is a single viewer, like a 8001 client:
# - the new request on another transponder stops FIRST, immediately, its old session (and encrypted, without age deferral), then
#   checks the tuner; until now the tuner was checked before, with the old session still running, and isPlayable with its channel
#   ignored did not give it free when the channel had other uses: 503 "tuner in use" until the clock stopped it (15 s);
# - ITS stops and starts no longer make it wait (encrypted pause, PAUZA_COMUTARE_S): like on 8001, where there is
#   no pause; those of other clients (browser, other player) remain for it as before;
# - the stream leaves as soon as the recording starts (tv_web.fluxExtern), like on 8001: the first packets can be encrypted
#   (under a second, while the access module binds the key); if it doesn't decrypt, the session stops and the connection closes;
# - the session of a departed player (without a connection and without one on the way) no longer holds the tuner when someone else needs it:
#   a start on another transponder without a free tuner (another player, the browser, a 8001 request: lasaTunerulPlecatilor) stops it
#   immediately; otherwise it remains, so that a short reconnection on the same channel (probe and playback of a media server) can find it.
#
# THREADS: everything that touches enigma2 runs on the main thread; session threads request work through a queue and
# a wake-up pipe (eSocketNotifier). The file imports nothing from enigma2 on load: PC probes provide their objects.

import binascii
import collections
import errno
import math
import os
import re
import select
import threading
import time

ET = "[HdsTransmisie]"

SESIUNI_PERMISE = ("1", "2")
SESIUNI_IMPLICIT = "1"
ASTEPTARI_PERMISE_S = (10, 20, 60)
ASTEPTARE_IMPLICITA_S = 60      # a reload or short pause reuses the session (no longer costs 4 MB)

ZONA_KB = 4096                 # a new recording channel leaves that much in the driver (DMX_RecBuf); with demux
                               # guard only the first one after enigma2 boot, so the calculation per boot is prudent
PRAG_GOL_KB = 20 * 1024        # video decoder requests ~17 MB vmalloc contiguously
CEAS_MS = 1000
MEMORIE_S = 10                 # how often memory is re-read while sessions exist (only for the page)
FARA_DATE_S = 15               # a recording without any bytes for this long stops (lost lock, tuner taken)
PREGATIRE_DAB_S = 45           # DAB controller waits for the relay at most 40 s; no waiting in the main thread
TRIMITERE_S = 1.5              # how long a slow browser can wait before being dropped (pipe would fill)
TEAVA_OCTETI = 1024 * 1024
F_SETPIPE_SZ = 1031
BLOC = 188 * 1024               # reading from the pipe, full TS packets
TS = 188
JURNAL_MAX = 20
PREIA_S = 8                    # a session with a viewer now or in the last PREIA_S seconds is "used" by its window
ALTA_FEREASTRA = "alta_fereastra"
PAUZA_COMUTARE_S = 2.0         # at least this much between two new recordings (fast switches wait)
EXTERN_PREDA_S = 3.0           # an external player gone for this long no longer holds the spot (EXTERNAL PLAYERS GONE, above)
EXTERN_FARA_CLIENT_S = 15      # the session of a departed external player stops after this long (browser: wait setting)
DOAR_FRECVENTA_S = 5.0         # how long it is remembered if the receiver has a motor / single satellite tuner
PREA_REPEDE = "prea_repede"
# the stream of an encrypted channel (access module key bound to recording on dmx 0) blocked the board
# driver, and the receiver rebooted itself; same at 18:29 (no signal until reboot). With hidden setting config.hds_transmisie.criptate
# set to No (default Yes from) only unencrypted channels are streamed (browser, playlists, external players); with
# Yes, encrypted ones run serialized (ENCRYPTED CHANNELS, above).
CRIPTAT_OPRIT = "criptat_oprit"
CRIPTAT_ASTEAPTA = "criptat_asteapta"   # Encrypted startup waits (delayed stop or pause after last stop); an encrypted
# session does not stop earlier than this from the first data: the first key binding on new recording channels
# comes at the next control word (12 and 13.10: at 2, 3, 6 and 7 s after startup; at most ~10 s) measured on
# the receiver (pause 15, 10 and 0 s, age 0 s, 22 encrypted sessions at 1-2 s): PID 0x000F guard keeps the
# recording instance, driver remains clean; that is why defaults are small
VARSTA_CRIPTAT_S = 2.0
VARSTE_CRIPTAT_S = (0, 30)      # Hidden setting limits config.hds_transmisie.criptate_varsta
PAUZA_CRIPTAT_S = 2             # Default: at least this much between last encrypted stop and an encrypted
# startup; limits of hidden setting config.hds_transmisie.criptate_pauza; 0 (and age 0) only for quick
# switch tests; defaults came from quick switch tests (previously 15 s and 12 s)
PAUZE_CRIPTAT_S = (0, 120)
LAMEDB = "/etc/enigma2/lamedb"
URMEAZA_S = 25                 # How long the long request of a page following the TV remains open
URMARIRE_PAUZA_S = 10          # ZAP1: a page without an open request (between two requests) still follows the TV that much
URMARITORI_MAX = 16            # How many long requests at once (over: immediate response, page asks again after a second)
DECRIPTARE_ASTEAPTA = "asteapta"
DECRIPTARE_MERGE = "merge"
DECRIPTARE_NU = "nu"
# DECRYPTION TIMEOUTS (test from 14.10: message came only at 60 s, and a channel without any byte entered a loop):
# encrypted channel message in at most ~30 s from zap, although encrypted pause (PAUZA_CRIPTAT_S) may take the first
# seconds. Timeouts are counted from the first session data or, when the TV is on the same channel, from its
# zap (CAM works for the TV from the moment of zap), but the session has DECRIPTARE_MIN_S anyway: the key
# also binds to recording PIDs at ~6 s after its startup (ProSieben HD: image at ~7.6 s after startup).
DECRIPTARE_FARA_RASPUNS_S = 25  # No CAM response on channel (off, blocked, a CAM without log)
DECRIPTARE_MAX_S = 25           # Indecisive responses (timeout, "found" without clear image): that much, at most
DECRIPTARE_MIN_S = 12           # At least this much from the first session data (no data: from startup) before "no"; external
# players (VLC, Kodi) do not have the page message: previous timeouts remain, from the first data, with 503 and
# Retry-After while still trying (tv_web, DECRIPTAREA)
DECRIPTARE_EXTERN_FARA_RASPUNS_S = 30
DECRIPTARE_EXTERN_MAX_S = 60
REFUZ_CICLURI_S = 6             # A refusal is definitive when it repeats at a subsequent CAM request...
REFUZ_TARZIU_S = 20             # ...or when it remains the only response for
# that long; CAM log: no specific filename, the newest .log file with "cam" in the name from these folders is taken
DOSARE_JURNALE_CAM = ("/tmp", "/var/log")
TIPAR_JURNAL_CAM = re.compile(r"^[^/]*cam[^/]*\.log$", re.I)
JURNAL_CAM_CITIRE = 256 * 1024  # At most this much at a read (only what was written since the last read)


def N_(text):
	"""Marks text for xgettext (po/Makefile.am --keyword=N_); translation is done at usage, with _"""
	return text


TEXT_NEDECRIPTAT = N_("Canalul e criptat și receptorul nu-l poate decripta acum (fără card sau fără drepturi pentru el).")
# CAM responded "found", but the session image remained encrypted (WCR, 13.11.2026): it is not "no card or no rights".
# As long as the Stream Relay gives the same channel to someone else (TV started via relay, another device), the module sends
# channel words only to the relay, not to the receiver: TEXT_GASIT_RELEU. Otherwise (e.g., the first key came only after
# session startup): TEXT_GASIT, with the page button "Start again".
TEXT_GASIT_RELEU = N_("Canalul e transmis acum prin Stream Relay (pe televizor sau pe alt aparat), iar modulul de acces dă cheile lui numai acolo, așa că aici imaginea rămâne criptată. Încearcă din nou după ce televizorul trece pe alt canal sau după ce se oprește celălalt aparat.")
TEXT_GASIT = N_("Modulul de acces a găsit cheia canalului, dar imaginea a rămas criptată în browser. Apasă \"Pornește din nou\".")


def releulDaCanalul(ref):
	"""How many image stream server sessions (Hds/DabT2/server8001.py) requested from the receiver (127.0.0.1 or its network
	address: CAM relay gets its channels from there) currently hold the `ref` channel. 0 when it cannot be determined."""
	try:
		from Hds.DabT2 import server8001
		return int(server8001.sesiuni_locale(ref) or 0)
	except Exception as e:
		_jurnal("sesiunile releului: %r" % (e,))
		return 0


def textNedecriptat(ref, raspuns=None):
	"""The text for stopping a channel that does not decrypt: TEXT_NEDECRIPTAT, or, for an ICAM channel (Sky Deutschland) when
	SoftCSA is not ready yet (the started module cannot decrypt it), the same text as on the TV
	(HdsSoftCsa.TEXT_ICAM_CANAL: which module the user should choose). The channel is ICAM based on the kernel memory or the
	CAIDs in lamedb (HdsStreamRelay.citesteLamedb, only here, at stop). The CAM replied `raspuns` == "found" (JurnalCam), but
	the image remained encrypted: TEXT_GASIT_RELEU when the relay provides this very channel (releulDaCanalul), otherwise TEXT_GASIT.
	Any error: TEXT_NEDECRIPTAT."""
	try:
		from Components import HdsSoftCsa as S
		from Components import HdsStreamRelay as SR
		_SR, alese = S._caidIcam()
		caids = sorted(alese) if SR.cheieScurta(ref) in SR.citesteLamedb(SR.LAMEDB, alese) else []
		if S.canalIcamFaraSoftCsa(ref, caids, alese=alese):
			return _(S.TEXT_ICAM_CANAL)
	except Exception as e:
		_jurnal("textul ICAM: %r" % (e,))
	if raspuns == "gasit":
		return _(TEXT_GASIT_RELEU) if releulDaCanalul(ref) else _(TEXT_GASIT)
	return _(TEXT_NEDECRIPTAT)

# Video type from iServiceInformation.sVideoType (lib/dvb/decoder.h)
VIDEO_DIN_TIP = {0: "mpeg2", 1: "h264", 3: "vc1", 4: "mpeg4", 5: "vc1", 6: "mpeg1", 7: "h265"}


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def monoton():
	return time.monotonic()


_LAMEDB_CRIPTATE = {"semn": None, "chei": frozenset()}


def _cheieServiciu(ref):
	"""(sid, namespace, tsid, onid) from reference, or None."""
	p = str(ref or "").split(":")
	try:
		return int(p[3], 16), int(p[6], 16), int(p[4], 16), int(p[5], 16)
	except (IndexError, ValueError):
		return None


def criptateDinLamedb(cale=LAMEDB):
	"""Keys (sid, namespace, tsid, onid) of services with CAIDs in lamedb (format 4: three lines per service,
	the third with ,C:xxxx), read again only when the file has changed."""
	try:
		st = os.stat(cale)
	except OSError:
		return frozenset()
	semn = (cale, st.st_mtime, st.st_size)
	if _LAMEDB_CRIPTATE["semn"] == semn:
		return _LAMEDB_CRIPTATE["chei"]
	chei = set()
	try:
		with open(cale, encoding="utf-8", errors="replace") as f:
			linii = f.read().splitlines()
		i = linii.index("services") + 1
		while i + 2 < len(linii) and linii[i] != "end":
			p = linii[i].split(":")
			if len(p) >= 4 and ",C:" in "," + linii[i + 2]:
				try:
					chei.add((int(p[0], 16), int(p[1], 16), int(p[2], 16), int(p[3], 16)))
				except ValueError:
					pass
			i += 3
	except (OSError, ValueError):
		return frozenset()
	_LAMEDB_CRIPTATE["semn"], _LAMEDB_CRIPTATE["chei"] = semn, frozenset(chei)
	return _LAMEDB_CRIPTATE["chei"]


def canalCriptat(ref):
	"""True when the `ref` channel is encrypted according to any of: running service (sIsCrypted), remembered
	access (HdsAccesCanale) or CAIDs in lamedb. A channel about which nothing is known passes (most are FTA)."""
	curata = refCurata(ref) or ref
	try:
		import NavigationInstance
		from enigma import iServiceInformation
		nav = NavigationInstance.instance
		cur = nav.getCurrentlyPlayingServiceReference() if nav else None
		if cur is not None and _aceeasiRef(cur.toString(), curata):
			serv = nav.getCurrentService()
			info = serv and serv.info()
			if info is not None and info.getInfo(iServiceInformation.sIsCrypted) == 1:
				return True
	except Exception:
		pass
	try:
		from Components import HdsAccesCanale
		if HdsAccesCanale.acces(curata, None) == "criptat":
			return True
	except Exception:
		pass
	cheie = _cheieServiciu(curata)
	return cheie is not None and cheie in criptateDinLamedb()


def _jurnal(text):
	print("%s %s" % (ET, text))


# ---------------------------------------------------------------- settings

def initConfig():
	"""config.hds_transmisie: enabled (Yes), standby (Yes, from 0.7.0), sesiuni_max (1), wait (60 s). Hidden (not on the TV
	and not on the page; they change in /etc/enigma2/settings with enigma2 off): encrypted (Yes), criptate_pauza
	(PAUZA_CRIPTAT_S seconds) and criptate_varsta (VARSTA_CRIPTAT_S seconds)."""
	from Components.config import config
	if "hds_transmisie" in config.content.items:
		return
	from Components.config import ConfigSubsection, ConfigYesNo, ConfigSelection, ConfigInteger
	config.hds_transmisie = ConfigSubsection()
	config.hds_transmisie.permis = ConfigYesNo(default=True)
	config.hds_transmisie.standby = ConfigYesNo(default=True)
	config.hds_transmisie.sesiuni_max = ConfigSelection(default=SESIUNI_IMPLICIT,
		choices=[(s, s) for s in SESIUNI_PERMISE])
	config.hds_transmisie.asteptare = ConfigSelection(default=str(ASTEPTARE_IMPLICITA_S), choices=alegeriAsteptare())
	config.hds_transmisie.criptate = ConfigYesNo(default=True)
	config.hds_transmisie.criptate_pauza = ConfigInteger(default=PAUZA_CRIPTAT_S, limits=PAUZE_CRIPTAT_S)
	config.hds_transmisie.criptate_varsta = ConfigInteger(default=int(VARSTA_CRIPTAT_S), limits=VARSTE_CRIPTAT_S)


def alegeriAsteptare():
	return [(str(s), textDurata(s)) for s in ASTEPTARI_PERMISE_S]


def textDurata(secunde):
	secunde = int(secunde)
	if secunde == 60:
		return _("un minut")
	return _("%d secunde") % secunde


class Setari(object):
	"""Settings read from config (on receiver) or test data (on PC)."""

	def __init__(self, config=None):
		self._config = config

	def _c(self):
		if self._config is not None:
			return self._config
		initConfig()
		from Components.config import config
		return config.hds_transmisie

	def permis(self):
		return bool(self._c().permis.value)

	def standby(self):
		return bool(self._c().standby.value)

	def sesiuniMax(self):
		try:
			return max(1, int(self._c().sesiuni_max.value))
		except (TypeError, ValueError):
			return 1

	def asteptare(self):
		try:
			return int(self._c().asteptare.value)
		except (TypeError, ValueError):
			return ASTEPTARE_IMPLICITA_S

	def _ascunsa(self, nume):
		# A configuration without a key (old tests; ConfigSubsection gives KeyError) means the default value
		try:
			return getattr(self._c(), nume).value
		except (AttributeError, KeyError):
			return None

	def criptate(self):
		"""Hidden setting config.hds_transmisie.criptate: encrypted channels are transmitted (default Yes since)."""
		return bool(self._ascunsa("criptate"))

	def pauzaCriptat(self):
		"""Hidden setting config.hds_transmisie.criptate_pauza: seconds between last stop and an encrypted startup."""
		try:
			v = int(self._ascunsa("criptate_pauza"))
		except (TypeError, ValueError):
			v = PAUZA_CRIPTAT_S
		return max(PAUZE_CRIPTAT_S[0], min(PAUZE_CRIPTAT_S[1], v))

	def varstaCriptat(self):
		"""Hidden setting config.hds_transmisie.criptate_varsta: how long at least one encrypted session lives (seconds)."""
		try:
			v = float(int(self._ascunsa("criptate_varsta")))
		except (TypeError, ValueError):
			v = VARSTA_CRIPTAT_S
		return max(float(VARSTE_CRIPTAT_S[0]), min(float(VARSTE_CRIPTAT_S[1]), v))


# ---------------------------------------------------------------- references

def campuriRef(ref):
	"""'1:0:19:283D:3FB:1:C00000:0:0:0:' -> (type, sid, tsid, onid, ns) as integers, or None for anything other than
	a DVB service (file paths, groups, markers)."""
	p = str(ref or "").split(":")
	if len(p) < 10 or p[0] != "1" or p[1] != "0":
		return None
	try:
		return tuple(int(x, 16) for x in p[2:7])
	except ValueError:
		return None


_CALE_DAB = re.compile(r'^http%3a//127\.0\.0\.1%3a(?:8898|8888)/dab/([A-Za-z0-9_.-]{1,64})/([0-9]{1,5})(?:\.ts)?$', re.I)


def referintaDab(ref):
	"""Only our relay addresses, with valid SID. -> TS reference without name, or None."""
	p = str(ref or "").split(":")
	if len(p) < 11 or p[0] not in ("1", "4097") or p[1:3] != ["0", "2"]:
		return None
	m = _CALE_DAB.fullmatch(p[10])
	try:
		if m is None or not 0 < int(m.group(2)) <= 65535 or int(p[3], 16) != int(m.group(2)):
			return None
		if any(int(x, 16) != 0 for x in p[4:10]):
			return None
	except ValueError:
		return None
	return "1:0:2:%X:0:0:0:0:0:0:http%%3a//127.0.0.1%%3a8898/dab/%s/%d.ts" % (
		int(m.group(2)), m.group(1), int(m.group(2)))


def contextDab(ref):
	"""Installed controller and physical carrier. No startup or HTTP requests."""
	curata = referintaDab(ref)
	if curata is None:
		return None
	from Hds.DabT2 import coordonator, profil
	c = coordonator.obtine().controlori.get(profil.DAB.nume)
	if c is None:
		return {"ref": curata, "eroare": _("Serviciul DAB+ nu este pregătit. Încearcă din nou după pornirea receptorului.")}
	feed_id = curata.split("/dab/", 1)[1].split("/", 1)[0]
	feed, tp = c.cauta_feed(feed_id)
	if feed is None or tp is None:
		return {"ref": curata, "eroare": _("Fluxul DAB+ nu mai este în listă. Refă buchetele DAB+.")}
	try:
		parinte = "1:0:%X:%X:%X:%X:%X:0:0:0:" % (int(feed.get("tip_serviciu_parinte") or 1),
			int(feed.get("sid_parinte") or 1), int(tp["tsid"]), int(tp["onid"]), int(tp["namespace"]))
	except (KeyError, TypeError, ValueError):
		parinte = None
	eti = str(feed.get("fel")) in profil.FELURI_ETI
	if eti:
		# Exactly the service the controller writes and the relay requests at 8001. DVB identity differs from
		# the scanned parent even when the frequency is the same; the manager cannot share the tuner.
		from Hds.DabT2 import lamedb
		x = lamedb.purtator_pentru({}, tp, feed)
		purtator = x["ref"] if x else None
	else:
		purtator = parinte
	if purtator is None:
		return {"ref": curata, "eroare": _("Datele purtătorului DAB+ lipsesc. Refă lista de fluxuri DAB+.")}
	return {"ref": curata, "controlor": c, "feed": feed, "tp": tp, "purtator": purtator,
		"parinte": parinte, "eti": eti}


def referintaTuner(ref):
	context = contextDab(ref)
	return context.get("purtator") if context else ref


def tunerDabLiber(context):
	"""A free frontend for raw EDI or ETI not written in lamedb, without allocation or tuning."""
	try:
		from enigma import eDVBFrontendParameters, eDVBFrontendParametersSatellite, eDVBResourceManager
		from Hds.DabT2 import tuner
		s = eDVBFrontendParametersSatellite()
		for cheie, valoare in tuner.parametri(context["tp"]).items():
			setattr(s, cheie, valoare)
		fp = eDVBFrontendParameters()
		fp.setDVBS(s, False)
		return eDVBResourceManager.getInstance().canAllocateFrontend(fp) > 0
	except Exception:
		return False


def refCurata(ref):
	"""DVB service reference with the first 10 fields, uppercase, ':' at the end; None for anything else (file
	paths, added names, foreign characters)."""
	dab = referintaDab(ref)
	if dab:
		return dab
	c = campuriRef(ref)
	if c is None:
		return None
	p = str(ref).split(":")
	if len(p) > 10 and p[10]:
		return None
	if any(len(x) > 8 for x in p[2:10]) or any(x.strip("0123456789abcdefABCDEF") for x in p[2:10]):
		return None
	return ":".join(x.upper() for x in p[:10]) + ":"


def transponder(ref):
	"""(ns, tsid, onid) or None."""
	c = campuriRef(referintaTuner(ref))
	return (c[4], c[2], c[3]) if c else None


def familie(ref):
	"""'sat', 'terrestrial' (0xEEEE), 'cable' (0xFFFF) or None: one tuner per family on receivers with A satellite and
	B combo."""
	c = campuriRef(ref)
	if not c:
		return None
	poz = (c[4] >> 16) & 0xFFFF
	if poz == 0xEEEE:
		return "teren"
	if poz == 0xFFFF:
		return "cablu"
	return "sat"


def pozitieSatelit(ref):
	"""Orbital position from namespace (in tenths of a degree, over 1800 = west) or None for terrestrial / cable."""
	if familie(ref) != "sat":
		return None
	c = campuriRef(referintaTuner(ref))
	return ((c[4] >> 16) & 0xFFFF) if c else None


# ---------------------------------------------------------------- ce merge in browser

# PAGE WASM DECODER (HdsWebControl/tv-wasm/hdsdec.wasm): which decoders it has, from decodoare.txt (written by
# construieste-decodor-wasm.sh next to hdsdec.wasm; one name per line, # = comment). Without file: basic ones (MPEG-2 /
# MPEG-1, MP2 / MP3, AC-3). With h264 in the list, H.264 image also works in browsers without H.264 in MediaSource (Opera or
# Chromium on Linux without system codecs): page sends h264=0, and the channel switches to the wasm player (peWasm); with aac
# in the list, AAC ADTS sound is also heard on the wasm player.
DECODOARE_WASM = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Plugins", "Extensions",
	"HdsWebControl", "tv-wasm", "decodoare.txt")
DECODOARE_WASM_BAZA = frozenset(("mpeg1video", "mpeg2video", "mp2float", "mp3float", "ac3"))
_decodoare_wasm = None           # Read once (tests set it back to None)


def decodoareWasm():
	"""Names of decoders in hdsdec.wasm (frozenset)."""
	global _decodoare_wasm
	if _decodoare_wasm is None:
		try:
			with open(DECODOARE_WASM) as f:
				nume = frozenset(r.strip() for r in f if r.strip() and not r.lstrip().startswith("#"))
		except (IOError, OSError):
			nume = DECODOARE_WASM_BAZA
		_decodoare_wasm = nume or DECODOARE_WASM_BAZA
	return _decodoare_wasm


def wasmAre(nume):
	return nume in decodoareWasm()


def peWasm(video, wasm, h264=True):
	"""True when the channel image is decoded by the page's wasm player: MPEG-2 / MPEG-1 (page has wasm player), or H.264
	when the browser does not decode it via MediaSource (h264 False) and the wasm decoder has it."""
	video = (video or "").lower()
	if not wasm:
		return False
	if video in ("mpeg2", "mpeg1"):
		return True
	return video == "h264" and not h264 and wasmAre("h264")


def _seAudePeWasm(felurile):
	"""On the wasm player, MP2 / MP3 and AC-3 are heard, and AAC ADTS only when the decoder has it."""
	return any(f in ("MPEG", "MP2", "MP3", "AC3", "AC-3", "DD") or (f == "AAC" and wasmAre("aac")) or
		((f.startswith("AAC-HE") or f in ("HE-AAC", "LATM")) and wasmAre("aac_latm")) or
		(f in ("AC3+", "E-AC3", "E-AC-3", "EAC3", "DD+") and wasmAre("eac3")) for f in felurile)


def potrivire(video, audio, hevc=False, ac3=False, wasm=False, h264=True, codor=False):
	"""What can be played in the browser without transcoding. `video` = 'h264' | 'h265' | 'mpeg2' | ... | ''
	(unknown), `audio` = track types ('MPEG', 'AAC', 'AAC-HE', 'AC3', 'AC3+', ...), `hevc` / `ac3` = browser decodes them
	(MediaSource.isTypeSupported in page; ac3 also when the page decodes AC-3 itself with the wasm decoder, hds-sunet.js),
	`wasm` = page has wasm player (MPEG-2 / MPEG-1 image and MP2 / MP3 / AC-3 sound are decoded in browser; E-AC-3,
	AAC and HE-AAC are not in its decoder). With ac3 and wasm, AC-3 sound works for sure. `h264`
	= browser decodes H.264 via MediaSource (page sends h264=0 when not: Opera or Chromium on Linux without system codecs,
	missile, LinuxSat 163972 #969322; without parameter, as before, it is assumed it does). Then, when the page's wasm
	decoder has H.264 (decodoare.txt) and the page has the wasm player, the channel runs on it (peWasm), like MPEG-2.
	`codor` = receiver transcodes HEVC image to H.264 for this browser (TRANSCODING FOR BROWSER, transcodareBrowser;
	tv_web sets it only for HEVC without hevc and with h264): then the channel runs, transcoded. -> (runs,
	text): runs False = refusal, with reason; True with text = runs, with warning to display."""
	video = (video or "").lower()
	felurile = [str(a or "").upper() for a in (audio or [])]
	if video in ("mpeg2", "mpeg1"):
		if not wasm:
			return False, _("Acest canal trimite imaginea în MPEG-2, iar acest browser nu o poate reda (îi lipsește WebAssembly sau WebGL). Încearcă Chrome, Edge, Firefox sau Safari nou.")
		# Same choices as RescrierePsi with wasm: MP2 / MP3, (AAC when decoder has it), then AC-3
		if felurile and not _seAudePeWasm(felurile):
			return True, _cuImagine(textSunet(felurile, ac3, wasm, video))
		return True, _("Imaginea acestui canal (MPEG-2) se decodează în browser, pe procesorul calculatorului.")
	if video == "h265" and not hevc and codor and h264:
		return True, _(TEXT_TRANSCODARE)
	if video == "h265" and not hevc:
		return False, _("Acest canal trimite imaginea în HEVC, iar acest browser nu o poate reda. Încearcă Chrome sau Edge pe un calculator cu placă video nouă, sau Safari.")
	if video == "h264" and not h264 and peWasm(video, wasm, h264):
		# Browser without H.264 in MediaSource, wasm decoder has it: wasm player, with the sound it has
		if felurile and not _seAudePeWasm(felurile):
			return True, _cuImagine(textSunet(felurile, ac3, wasm, video, h264))
		return True, _("Imaginea acestui canal (H.264) se decodează în browser, pe procesorul calculatorului.")
	if video == "h264" and not h264:
		return False, _("Acest canal trimite imaginea în H.264, iar acest browser nu o poate decoda (de pildă Opera sau Chromium pe Linux, fără codecurile video ale sistemului). Încearcă Chrome, Edge sau Firefox, sau un player din casă.")
	if video in ("vc1", "mpeg4"):
		return False, _("Acest canal trimite imaginea într-un format pe care browserele nu îl redau.")
	# Same choices as RescrierePsi: MP2 / MP3, AAC ADTS ("AAC"), AC-3 only if browser plays it; HE-AAC LATM
	# ("AAC-HE") and E-AC-3 ("AC3+") come from PMT
	are_mp2 = any(f in ("MPEG", "MP2", "MP3") for f in felurile)
	are_adts = any(f == "AAC" for f in felurile)
	are_ac3 = any(f in ("AC3", "AC-3", "DD") for f in felurile)
	if felurile and not (are_mp2 or are_adts):
		if are_ac3 and ac3:
			if wasm:
				return True, ""   # Page also has the page's wasm decoder: AC-3 is heard (natively or decoded there)
			return True, _("Sunetul acestui canal e AC-3. Unele browsere îl redau, altele nu.")
		return True, _cuImagine(textSunet(felurile, ac3, wasm, video))
	if not video:
		if wasm:
			return True, ""   # Player finds format from stream and switches itself to wasm player for MPEG-2
		return True, _("Formatul imaginii nu se știe încă. Dacă nu apare imaginea, canalul e probabil MPEG-2.")
	return True, ""


# Track types from RescrierePsi (PMT) in the names from potrivire()
_FEL_POTRIVIRE = {"MP2": "MPEG", "AAC": "AAC", "AC3": "AC3", "HE-AAC": "AAC-HE", "E-AC3": "AC3+"}


def _sunet(felurile, ac3=False, wasm=False, video="", h264=True):
	"""(sound text, sound not heard): same choices as potrivire() and RescrierePsi. On the wasm player (MPEG-2 /
	MPEG-1 image, or H.264 with h264 False and decoder with H.264: peWasm) MP2 / MP3 and AC-3 are heard, plus AAC ADTS
	when the decoder has it; otherwise MP2 / MP3, AAC ADTS and AC-3 only if browser plays it (ac3;
	with wasm and ac3 the page decodes it, so it is heard without warning).
	Format is stated when known: AC-3, E-AC-3, HE-AAC LATM."""
	felurile = [str(a or "").upper() for a in (felurile or [])]
	if not felurile:
		return "", False
	are_ac3 = any(f in ("AC3", "AC-3", "DD") for f in felurile)
	are_eac3 = any(f in ("AC3+", "E-AC3", "E-AC-3", "EAC3", "DD+") for f in felurile)
	are_latm = any(f.startswith("AAC-HE") or f in ("HE-AAC", "LATM") for f in felurile)
	if peWasm(video, wasm, h264):
		if _seAudePeWasm(felurile):
			return "", False
	else:
		if any(f in ("MPEG", "MP2", "MP3", "AAC") for f in felurile):
			return "", False
		if are_ac3 and ac3:
			if wasm:
				return "", False
			return _("Sunetul acestui canal e AC-3. Unele browsere îl redau, altele nu."), False
	if are_ac3:
		return _("Sunetul acestui canal e AC-3 și nu se aude în acest browser."), True
	if are_eac3:
		return _("Sunetul acestui canal (E-AC-3) nu se aude în browser."), True
	if are_latm:
		return _("Sunetul acestui canal (HE-AAC LATM) nu se aude în browser."), True
	return _("Sunetul acestui canal nu se aude în browser."), True


def textSunet(felurile, ac3=False, wasm=False, video="", h264=True):
	"""Only what is said about sound ("" when a track is heard), nothing about image."""
	return _sunet(felurile, ac3, wasm, video, h264)[0]


def _cuImagine(text):
	"""Channel list and verification: sound is not heard, but image is (stated beforehand, by format)."""
	return text + " " + _("Imaginea merge.")


def _felurileDinPiste(piste):
	return [_FEL_POTRIVIRE.get(p.get("fel"), p.get("fel") or "") for p in piste or []]


def avertizarePmt(video, piste, ac3=False, wasm=False, h264=True):
	"""Page warning after stream PMT (RescrierePsi: image and audio tracks that actually arrive). At startup, only what the
	channel database says is known, which may have different tracks than the channel currently has (Das Erste HD: only AC-3 in
	database, three MP2 tracks and one AC-3 in PMT). Only sound (textSunet, with format) and, for MPEG-2 on wasm player,
	decoding in browser: "Image is running." is added by the page only when real frames arrive and removed when they stop
	(player.js, sunet_lipsa); for a radio station (PMT without image) it does not appear at all (night test 13-14.10)."""
	video = (video or "").lower()
	text = textSunet(_felurileDinPiste(piste), ac3, wasm, video, h264)
	if text:
		return text
	if wasm and video in ("mpeg2", "mpeg1"):
		return _("Imaginea acestui canal (MPEG-2) se decodează în browser, pe procesorul calculatorului.")
	if peWasm(video, wasm, h264):
		return _("Imaginea acestui canal (H.264) se decodează în browser, pe procesorul calculatorului.")
	return ""


def sunetLipsa(video, piste, ac3=False, wasm=False, h264=True):
	"""True when no track from PMT is heard in browser (page then adds "Image is running." to real frames)."""
	return _sunet(_felurileDinPiste(piste), ac3, wasm, video, h264)[1]


def infoCanal(ref, serviciu_tv=None, ref_tv=None, baza=None):
	"""{'video': codec, 'audio': [track types]} for `ref` channel. Channel from TV from running service (sVideoType,
	audio tracks); others from image channel database (Components/HdsBazaCanale: vd[6], a[*][1]). What is unknown
	remains empty. Row given by
	HdsBazaCanale.cauta() is unpacked and FLAT: track group ("pi") stays in top keys "a", "d", "x", "tt" (_ORDINE_CANAL,
	valoare_grupa(row, "pi")); previously row["pi"]["a"] was read, which does not exist, so channels
	not on TV came out without sound (e.g., REGIO TV, Baden TV). Type from database may
	have channel layout after a space ("MPEG 2.0", "AC3 MC", Components/HdsPisteCanale.py): only the first word
	is taken, like for the TV channel; otherwise potrivire() did not recognize any track (arte HD: "This
	channel's sound is not heard in browser" in page list, with four MP2 tracks)."""
	rez = {"video": "", "audio": []}
	if serviciu_tv is not None and ref_tv and _aceeasiRef(ref, ref_tv):
		try:
			from enigma import iServiceInformation
			info = serviciu_tv.info()
			rez["video"] = VIDEO_DIN_TIP.get(info.getInfo(iServiceInformation.sVideoType), "")
		except Exception:
			pass
		try:
			piste = serviciu_tv.audioTracks()
			for i in range(piste.getNumberOfTracks() if piste else 0):
				d = piste.getTrackInfo(i).getDescription()
				if d:
					rez["audio"].append(str(d).split(" ")[0])
		except Exception:
			pass
		if rez["video"] or rez["audio"]:
			return rez
	try:
		if baza is None:
			from Components import HdsBazaCanale
			baza = HdsBazaCanale.baza()
		rand = baza.cauta(ref)
	except Exception:
		rand = None
	if isinstance(rand, dict):
		vd = rand.get("vd")
		if isinstance(vd, (list, tuple)) and len(vd) > 6 and isinstance(vd[6], str):
			rez["video"] = vd[6] if vd[6] in ("mpeg2", "h264", "h265") else ""
		piste = rand.get("a")
		if isinstance(piste, list):
			rez["audio"] = [str(a[1]).split(" ")[0] for a in piste if isinstance(a, (list, tuple)) and len(a) > 1 and a[1]]
	return rez


def _aceeasiRef(a, b):
	return refCurata(a) is not None and refCurata(a) == refCurata(b)


def _acelasiTv(a, b):
	"""Same thing on TV: DVB channels by refCurata, rest (files, addresses) as text."""
	return (refCurata(a) or (a or "")) == (refCurata(b) or (b or ""))


class _Urmaritor(object):
	"""A page following the TV (Manager.urmaresteTv)."""
	__slots__ = ("functie", "ref", "standby", "termen", "cheie")

	def __init__(self, functie, ref, standby, termen, cheie):
		self.functie, self.ref, self.standby, self.termen, self.cheie = functie, ref or "", bool(standby), termen, cheie


class JurnalCam(object):
	"""CAM responses from its log (read-only; access modules write for each request "(CAID@PROVID/CHID/SID/LEN:SUM):
	found|not found|rejected ... (N ms)"), on SID. The log is found by pattern, not by name: the newest .log file with
	"cam" in the name from `dosare` (DOSARE_JURNALE_CAM) that has request rows, otherwise the newest; `cai` (probes)
	provides specific paths, taken in order. Only what has been written since marcheaza() (start of an encrypted session) is read, at most JURNAL_CAM_CITIRE
	at a time, only while a session is waiting for decryption. Without a log (different CAM, log disabled): no
	response, so DECRIPTARE_FARA_RASPUNS_S decides."""

	RAND = re.compile(r"\(([0-9A-Fa-f]{4})[@&]([0-9A-Fa-f]{1,8})/(?:[0-9A-Fa-f]{4}/)?([0-9A-Fa-f]{4})/[0-9A-Fa-f]{1,4}:"
		r"[0-9A-Fa-f]+\):\s*([A-Za-z][A-Za-z0-9 ]*)")
	TINUT_S = 300

	def __init__(self, cai=None, dosare=DOSARE_JURNALE_CAM):
		self.cai = tuple(cai) if cai is not None else None
		self.dosare = tuple(dosare)
		self._cale = None
		self._poz = None
		self._rest = b""
		self._evenimente = collections.deque(maxlen=2000)   # (when, sid, type)

	def _gaseste(self):
		if self.cai is not None:
			for c in self.cai:
				try:
					if os.path.isfile(c):
						return c
				except OSError:
					pass
			return None
		candidati = []
		for dosar in self.dosare:
			try:
				nume = os.listdir(dosar)
			except OSError:
				continue
			for n in nume:
				if not TIPAR_JURNAL_CAM.match(n):
					continue
				cale = os.path.join(dosar, n)
				try:
					if not os.path.isfile(cale):
						continue
					candidati.append((os.path.getmtime(cale), cale))
				except OSError:
					continue
		candidati.sort(reverse=True)
		# First the newest one that actually has decryption request lines (another log with "cam" in name does not take its place),
		# otherwise the newest: log of a module that has not received any request yet is empty
		for _timp, cale in candidati[:5]:
			if self._are_cereri(cale):
				return cale
		return candidati[0][1] if candidati else None

	def _are_cereri(self, cale):
		try:
			with open(cale, "rb") as f:
				f.seek(0, os.SEEK_END)
				f.seek(max(0, f.tell() - 32768))
				return bool(self.RAND.search(f.read().decode("latin-1")))
		except OSError:
			return False

	def marcheaza(self):
		"""From here on (an encrypted session started): if the log is not read now, reading starts from its current end
		(what was written before does not concern the session)."""
		if self._poz is not None:
			return
		self._cale = self._gaseste()
		if self._cale is None:
			return
		try:
			self._poz = os.path.getsize(self._cale)
		except OSError:
			self._poz = None
		self._rest = b""

	@staticmethod
	def fel(text):
		"""'found' (found, cache), 'refused' (not found, rejected, no matching reader) or 'trying' (rest: timeout,
		sleeping ...)."""
		t = text.strip().lower()
		if t.startswith("not found") or t.startswith("rejected") or t.startswith("no matching reader"):
			return "refuzat"
		if t.startswith("found") or t.startswith("cache"):
			return "gasit"
		return "incearca"

	def citeste(self, acum):
		"""New log lines (main thread, from clock)."""
		if self._poz is None:
			self.marcheaza()
			if self._poz is None:
				return
		try:
			marime = os.path.getsize(self._cale)
		except OSError:
			self._poz, self._cale = None, None
			return
		if marime < self._poz:
			self._poz, self._rest = 0, b""      # Log was cleared or rotated
		if marime == self._poz:
			return
		try:
			with open(self._cale, "rb") as f:
				f.seek(max(self._poz, marime - JURNAL_CAM_CITIRE))
				date = f.read(JURNAL_CAM_CITIRE)
		except (IOError, OSError):
			return
		self._poz = marime
		date = self._rest + date
		randuri = date.split(b"\n")
		self._rest = randuri.pop()[-4096:]
		for r in randuri:
			m = self.RAND.search(r.decode("latin-1", "replace"))
			if m:
				self._evenimente.append((acum, int(m.group(3), 16), self.fel(m.group(4))))
		while self._evenimente and self._evenimente[0][0] < acum - self.TINUT_S:
			self._evenimente.popleft()

	def opreste(self):
		"""No session is waiting anymore: next marcheaza() starts from the end at that time."""
		self._poz, self._rest = None, b""

	def raspuns(self, sid, de_la, acum, baza):
		"""What the CAM replied for `sid` from `de_la` (the monotonic clock of session startup): 'found', 'rejected'
		(definitively: at two requests at least REFUZ_CICLURI_S apart, or the only response from `baza` of at least
		REFUZ_TARZIU_S), 'try' or None (nothing)."""
		if sid is None:
			return None
		ev = [(t, f) for t, s, f in self._evenimente if s == sid and t >= de_la - 1.0]
		if not ev:
			return None
		if any(f == "gasit" for _t, f in ev):
			return "gasit"
		refuzuri = [t for t, f in ev if f == "refuzat"]
		if refuzuri and (refuzuri[-1] - refuzuri[0] >= REFUZ_CICLURI_S or acum - baza >= REFUZ_TARZIU_S):
			return "refuzat"
		return "incearca"


def inregistrariPornite():
	"""References (text) of enigma2 recordings prepared or started now (timers, including
	instant recording); our streams are not here (recordings made directly, without timer)."""
	try:
		import NavigationInstance
		rez = []
		for t in getattr(getattr(NavigationInstance.instance, "RecordTimer", None), "timer_list", None) or []:
			if getattr(t, "justplay", False) or getattr(t, "state", None) not in (1, 2):   # prepared, started
				continue
			r = getattr(getattr(t, "service_ref", None), "ref", None)
			if r is not None:
				rez.append(_refText(r))
		return rez
	except Exception as e:
		_jurnal("inregistrarile pornite: %r" % (e,))
		return []


def _sincron(date):
	"""First byte where three TS packets start in a row (0x47 at 0, 188, 376), or -1."""
	n = len(date)
	i = date.find(b"\x47")
	while 0 <= i and i + 2 * TS < n:
		if date[i + TS] == 0x47 and date[i + 2 * TS] == 0x47:
			return i
		i = date.find(b"\x47", i + 1)
	return -1


# ---------------------------------------------------------------- session

class Sesiune(object):
	"""A channel streamed to a browser. Main thread: rec, w, state. Session thread: r, bound client."""

	def __init__(self, sid, ref, nume, cine, browser, adresa, perete, mon):
		self.id = sid
		self.ref = ref
		self.nume = nume
		self.cine = cine                 # Browser key (association or address)
		self.browser = browser           # Name to display
		self.adresa = adresa
		self.inceput = perete
		self.inceput_mon = mon
		self.rec = None
		self.r = None
		self.w = None
		self.octeti = 0
		self.ultim_octet_mon = None
		self.cu_client = False
		self.fara_spectator_din = mon
		self.motiv = None                # Why it stopped (text for user)
		self.oprita = threading.Event()
		self.fir = None
		self.lacat = threading.Lock()
		self.client_nou = None           # (fd, la_plecare), set by the main thread, taken by the session thread
		self.releu = None                # 0.7.0: (host, port, key) for a channel from the Stream Relay list
		self.dab_controlor = None
		self.dab_abonament = None
		self.ac3 = False                 # Browser plays AC-3 (AC-3 track remains in PMT, see RescrierePsi)
		self.pista = None                # PID of audio track chosen from page (None = usual choice)
		self.piste = []                  # Audio tracks from PMT (set by session thread, from RescrierePsi.piste)
		self.pmt_citit = False           # Session thread read stream PMT (tracks and video are its own)
		self.extern = False              # player extern (VLC, Kodi): PMT-ul trece intreg
		self.fereastra = ""              # Browser window (tab) that started the session; "" = old page, without id
		self.urmeaza_tv = None           # ZAP1: True / False = started with / without follows=1 (tv_web); None = unknown
		self.criptat = None              # image is encrypted (RescrierePsi.criptat), None = unknown
		self.wasm = False                # page has wasm player: for MPEG-2 image, MP2 / MP3 and AC-3 remain in PMT
		self.h264 = True                 # browser decodes H.264 via MediaSource (h264=0: H.264 on wasm player, peWasm)
		self.video = ""                  # image format from PMT (RescrierePsi.video): mpeg2, mpeg1, h264, h265
		self.canal_criptat = False       # channel is encrypted (at startup): stop is delayed, startups are serialized
		self.prim_octet_mon = None       # monotonic clock of the first data from the pipe (used to calculate age)
		self.reluabila = False           # delayed stop is canceled if the same browser requests the same channel again
		self.fir_gata = False            # session thread ended: no one is reading the pipe anymore
		self.decriptare = None           # encrypted channels: DECRIPTARE_ASTEAPTA, _MERGE or _NU (DECRIPTAREA); None = FTA
		self.video_pachete = 0           # image packets seen by the session thread (0 = no image yet)
		self.decriptare_din = None       # time since waiting for decryption again (key lost after it was working)
		self.transcodare = None          # HTC0812A: {"port": n} = stream comes recoded in H.264 by the board encoder

	def descriere(self, acum_mon):
		return {
			"id": self.id, "ref": self.ref, "nume": self.nume, "browser": self.browser, "adresa": self.adresa,
			"inceput": int(self.inceput), "secunde": int(max(0, acum_mon - self.inceput_mon)),
			"octeti": int(self.octeti), "cu_spectator": bool(self.cu_client),
			"oprita": self.oprita.is_set(), "motiv": self.motiv or "",
			"piste": list(self.piste or []), "pista": self.pista, "extern": bool(self.extern),
			"fereastra": self.fereastra, "criptat": self.criptat, "video": self.video,
			"decriptare": self.decriptare,
			# image is decoded by the page's wasm player (MPEG-2 / MPEG-1, or H.264 with h264=0 and H.264 decoder): a channel started
			# with unknown format switches to wasm automatically when PMT shows H.264 (player.js, MI8)
			"pe_wasm": bool(self.video and peWasm(self.video, self.wasm, self.h264)),
			# page warning after stream PMT (None = PMT not read yet; "" = nothing to say)
			"avertizare": avertizarePmt(self.video, self.piste, self.ac3, self.wasm, self.h264) if self.pmt_citit else None,
			# sound not audible: page adds "Imaginea merge." only while frames arrive (player.js, frame watchdog)
			"sunet_lipsa": bool(self.pmt_citit and sunetLipsa(self.video, self.piste, self.ac3, self.wasm, self.h264)),
			# image packets seen by receiver: page distinguishes "channel sends no image" from "browser cannot render
			# it" when no frames arrive
			"video_pachete": int(self.video_pachete),
			# stream PMT (read or created from streams, RescrierePsi, PMT-UL LIPSA): without it the page does not know what to render
			"pmt_citit": bool(self.pmt_citit),
			# HTC0812A: HEVC image transcoded to H.264 by the receiver's encoder (TRANSCODING FOR BROWSER)
			"transcodat": bool(self.transcodare),
		}

	def folositaDeAlta(self, fereastra, acum_mon):
		"""True when another window of the same browser is watching now (or watched in the last PREIA_S seconds)."""
		if not fereastra or not self.fereastra or fereastra == self.fereastra:
			return False
		return bool(self.cu_client) or (acum_mon - self.fara_spectator_din) < PREIA_S


class Manager(object):
	"""Process sessions. All public methods are called on the main thread."""

	def __init__(self, setari=None, memorie=None, tuner=None, inregistrare=None, programator=None, ceas=None,
			perete=None, contor=None, tv=None, in_standby=None, navigatie=None, doar_frecventa_tv=None, criptat=None,
			inregistrari=None, jurnal_cam=None, cu_motor=None):
		self.setari = setari or Setari()
		self.sesiuni = []
		self.jurnal = collections.deque(maxlen=JURNAL_MAX)
		self.oprite = {}                 # who -> (reason, when): what the page is told after a stop
		self._memorie = memorie or memorieDriver
		self._tuner = tuner or tunerLiber
		self._inregistrare = inregistrare or InregistrareSauReleu()
		self._programator = programator  # f(function): puts function on the main thread (probes call it immediately)
		self._ceas = ceas                # object with start(ms) / stop(), or None (an eTimer is created)
		self._monoton = monoton
		self._perete = perete or time.time
		self._contor = contor or contorSesiuni
		self._tv = tv or refTv
		self._in_standby = in_standby or inStandby
		self._navigatie = navigatie
		self._doar_frecventa_tv = doar_frecventa_tv or doarFrecventaTv
		self._criptat = criptat or canalCriptat
		self._doar_frecventa_citit = (None, True)   # (when, value): /api/tv-channels requests it for every channel
		self._cu_motor = cu_motor or cuMotor
		self._cu_motor_citit = (None, True)
		self._ultima_pornire = None      # monotonic clock of the last new recording
		# EXTERNAL PLAYERS LIKE ON 8001 (above): who performed the last startup and last encrypted stop (and the gate
		# before it), so that stops and startups of an external player do not make it wait
		self._pornire_de = None
		self._oprire_de = None
		self._oprire_inainte = None
		self.pauza_comutare_s = PAUZA_COMUTARE_S
		self._lacat = threading.Lock()
		self._coada = collections.deque()
		self._trezire = None
		self._notificator = None
		self._extensii = False
		self._ultima_memorie = (None, None)
		self._amanate = []               # encrypted sessions stopped for the page, with recording still running
		self._ultima_oprire = None       # monotonic clock of the last true stop of a recording (rec.stop)
		self._asteptari = collections.OrderedDict()   # external players waiting: who -> (function, deadline)
		self._fel_asteptare = {}         # who -> what it waits for (PREA_REPEDE / CRIPTAT_ASTEAPTA): last startup refusal
		self._varsta_criptat_s = None    # None = from hidden setting criptate_varsta (varsta_criptat_s, below)
		self.pauza_criptat_s = None      # None = from hidden setting criptate_pauza (probes set it directly)
		self._inregistrari = inregistrari or inregistrariPornite
		self._urmaritori = []            # pages following the TV (long requests, _Urmaritor)
		self._jurnal_cam = jurnal_cam if jurnal_cam is not None else JurnalCam()
		self._asteptari_decriptare = {}  # external players waiting for decryption: session id -> (function, deadline)
		self._observatori = []           # who wants to know when transmise() changes (list, bars, page)
		self._transmise = ()             # transmise() at the last announcement
		self._zap_tv = None              # (refCurata, monotonic clock) of the last zap seen (_atZap): DECRYPTION TIMEOUTS
		self._urmaritori_vazuti = {}     # ZAP1: page key (browser, window) -> clock of the last tracking request

	# ------------------------------------------------------------ main thread: wake-up and clock
	def _pornesteTrezirea(self):
		if self._programator is not None or self._trezire is not None:
			return
		from enigma import eSocketNotifier
		r, w = os.pipe()
		for fd in (r, w):
			_neblocant(fd)
		self._trezire = (r, w)
		self._notificator = eSocketNotifier(r, 1)
		try:
			self._notificator.callback.append(self._trezit)
		except AttributeError:
			self._conexiune_trezire = self._notificator.activated.connect(self._trezit)

	def cere(self, functie, *argumente):
		"""From any thread: `function(*arguments)` runs on the main thread."""
		if self._programator is not None:
			self._programator(lambda: functie(*argumente))
			return
		with self._lacat:
			self._coada.append((functie, argumente))
		try:
			if self._trezire:
				os.write(self._trezire[1], b".")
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
				functie, argumente = self._coada.popleft()
			try:
				functie(*argumente)
			except Exception as e:
				_jurnal("munca pe firul principal a cazut: %r" % (e,))

	def _ceasul(self):
		if self._ceas is None:
			from enigma import eTimer
			self._ceas = eTimer()
			try:
				self._ceas.callback.append(self.verifica)
			except AttributeError:
				self._conexiune_ceas = self._ceas.timeout.connect(self.verifica)
		return self._ceas

	def _dupaSchimbare(self):
		# a session with delayed stop still holds the tuner (TV priority remains set) and needs the clock so
		# the true stop can occur; external players waiting for an encrypted startup only need the clock
		vii = [s for s in self.sesiuni if not s.oprita.is_set()]
		# zap extension also notifies pages following the TV (followers)
		if vii or self._amanate or self._urmaritori:
			self._puneExtensiile()
		else:
			self._scoateExtensiile()
		if vii or self._amanate or self._asteptari or self._urmaritori or self._asteptari_decriptare:
			self._ceasul().start(CEAS_MS, False)
		elif self._ceas is not None:
			self._ceas.stop()

	# ------------------------------------------------------------ state
	def memorie(self, din_nou=False):
		"""{'liber_kb', 'gol_max_kb', 'ramase', 'trebuie_repornit', 'motiv'} or None; read at most once every
		MEMORIE_S seconds (file /proc/vmallocinfo has hundreds of lines)."""
		cand, valoare = self._ultima_memorie
		acum = self._monoton()
		if din_nou or cand is None or acum - cand >= MEMORIE_S:
			try:
				valoare = self._memorie()
			except Exception as e:
				_jurnal("memoria driverului nu se citeste: %r" % (e,))
				valoare = None
			self._ultima_memorie = (acum, valoare)
		return valoare

	def vii(self):
		return [s for s in self.sesiuni if not s.oprita.is_set()]

	def sesiunePentru(self, cine):
		# without the session whose thread ended (not yet known on the main thread): it can no longer send anything
		for s in self.vii():
			if s.cine == cine and not s.fir_gata:
				return s
		return None

	def stare(self):
		acum = self._monoton()
		return {
			"permis": self.setari.permis(),
			"standby": self.setari.standby(),
			"sesiuni_max": self.setari.sesiuniMax(),
			"asteptare": self.setari.asteptare(),
			"sesiuni": [s.descriere(acum) for s in self.vii()],
			"memorie": self.memorie(),
			"jurnal": list(self.jurnal)[::-1],
			"canale": folosiriCanalelor(),
		}

	# ------------------------------------------------------------ "in network" sign (CHANNEL LIST AND SIGN, top)
	def transmise(self):
		"""Channels currently transmitted (refCurata, sorted): sessions with recording running, alive or with delayed stop. These
		are exactly the recordings that yield to zap (InregistrareInTeava.porneste, setYieldsToZap), so the sign and white
		channels in the list cannot be separated."""
		return tuple(sorted(set(s.ref for s in list(self.sesiuni) + list(self._amanate) if s.rec is not None)))

	def urmaresteTransmise(self, functie):
		"""function() runs on the main thread when transmise() changes; the same function is held only once."""
		if functie not in self._observatori:
			self._observatori.append(functie)

	def renuntaTransmise(self, functie):
		while functie in self._observatori:
			self._observatori.remove(functie)

	def _anuntaTransmise(self):
		"""Called where a session's recording starts and stops: observers only learn about a change."""
		acum = self.transmise()
		if acum == self._transmise:
			return
		self._transmise = acum
		for f in list(self._observatori):
			try:
				f()
			except Exception as e:
				_jurnal("semnul transmisiei: %r" % (e,))

	# ------------------------------------------------------------ encrypted channels: serialization
	def ceas(self):
		"""Manager's monotonic clock (expectations deadlines in tv_web)."""
		return self._monoton()

	def _pauzaCriptat(self):
		return self.pauza_criptat_s if self.pauza_criptat_s is not None else self.setari.pauzaCriptat()

	@property
	def varsta_criptat_s(self):
		"""Minimum age of an encrypted session: from hidden setting criptate_varsta; probes set it directly."""
		return self._varsta_criptat_s if self._varsta_criptat_s is not None else self.setari.varstaCriptat()

	@varsta_criptat_s.setter
	def varsta_criptat_s(self, secunde):
		self._varsta_criptat_s = secunde

	def _capatVarsta(self, ses):
		"""Monotonic clock from which the encrypted session can stop: VARSTA_CRIPTAT_S from the first data (from startup
		while nothing arrived)."""
		baza = ses.prim_octet_mon if ses.prim_octet_mon is not None else ses.inceput_mon
		return baza + self.varsta_criptat_s

	def secundeCriptat(self, extern=None):
		"""How many seconds to wait for an encrypted startup (0 = can start now): how long a stop is delayed, then pause
		after the last true stop of a transmission. `extern` = key of an external player (EXTERNAL PLAYERS LIKE ON
		8001, above): his session stops do not make him wait."""
		acum = self._monoton()
		pauza = self._pauzaCriptat()
		amanate = [s for s in self._amanate if extern is None or s.cine != extern]
		capete = [self._capatVarsta(s) + pauza for s in amanate]
		ultima = self._ultima_oprire
		if extern is not None and self._oprire_de == extern:
			ultima = self._oprire_inainte
		if ultima is not None:
			capete.append(ultima + pauza)
		rest = (max(capete) - acum) if capete else 0
		if amanate:
			rest = max(rest, 1)          # how long a stop is delayed, nothing encrypted starts
		return int(math.ceil(rest)) if rest > 0 else 0

	def _opririAmanate(self):
		"""Delayed stops that reached their age are performed now (clock; and before a startup)."""
		acum = self._monoton()
		for s in list(self._amanate):
			if acum >= self._capatVarsta(s):
				self._opresteInregistrarea(s)

	def _reiaAmanata(self, cine, ref, fereastra="", wasm=False, ac3=None, h264=True, transcodare=None):
		"""Last request wins: this browser's encrypted session on `ref`, with stop still delayed, resumes
		(nothing starts or stops on demux). -> session or None."""
		for s in list(self._amanate):
			if (not cine or s.cine != cine or not s.reluabila or s.fir_gata or not _aceeasiRef(s.ref, ref)
					or bool(s.transcodare) != bool(transcodare) or self._inregistrare.eroare(s)):
				continue
			self._amanate.remove(s)
			s.motiv, s.reluabila = None, False
			s.oprita.clear()
			s.fara_spectator_din = self._monoton()
			if fereastra:
				s.fereastra = fereastra
			s.wasm = bool(wasm)
			s.h264 = bool(h264)
			if ac3 is not None:
				s.ac3 = bool(ac3)
			self.oprite.pop(cine, None)
			_jurnal("sesiune criptata reluata %s %s (oprirea amanata s-a anulat)" % (s.id, s.ref))
			self._dupaSchimbare()
			return s
		return None

	def asteaptaCriptat(self, cine, functie, termen_s):
		"""External players: function(None) runs on the main thread when an encrypted startup can begin or after
		`termen_s` seconds (manager clock). A new request from the same client replaces the old one (last one wins):
		the old function receives the reason."""
		vechi = self._asteptari.pop(cine, None)
		self._asteptari[cine] = (functie, self._monoton() + max(0, termen_s))
		self._dupaSchimbare()
		if vechi is not None:
			try:
				vechi[0](_("Ai ales alt canal."))
			except Exception as e:
				_jurnal("asteptarea inlocuita: %r" % (e,))

	def renuntaAsteptarea(self, cine, functie):
		"""Client left before startup."""
		a = self._asteptari.get(cine)
		if a is not None and a[0] is functie:
			del self._asteptari[cine]
			self._fel_asteptare.pop(cine, None)
			self._dupaSchimbare()

	def _asteptariGata(self):
		"""Clock: expectations whose turn (or deadline) has come are called; each tries the startup again. The one waiting for
		the pause between startups (PREA_REPEDE) has its turn when the pause passes, the encrypted one when the encrypted pause
		also passes (EXTERNAL PLAYER EXPECTATIONS, above)."""
		for cine, (functie, termen) in list(self._asteptari.items()):
			if self._fel_asteptare.get(cine) == PREA_REPEDE:
				are_randul = self.msPanaLaPornire() == 0
			else:
				are_randul = self.secundeCriptat() == 0
			if not are_randul and self._monoton() < termen:
				continue
			if self._asteptari.get(cine, (None,))[0] is functie:
				del self._asteptari[cine]
				self._fel_asteptare.pop(cine, None)
			try:
				functie(None)
			except Exception as e:
				_jurnal("asteptarea unui player extern: %r" % (e,))

	# ------------------------------------------------------------ follows the TV (FOLLOWS THE TV, top)
	def starePentruUrmarire(self):
		"""(what is running on TV, as text or "", in standby) now."""
		return (self._tv() or "", bool(self._in_standby()))

	def urmaresteTv(self, functie, ref_stiut, standby_stiut, termen_s, cheie=None):
		"""A page that follows the TV: function(ref, standby) runs once, on the main thread, when the TV is no longer on
		`ref_stiut` or `standby_stiut` (zap: _atZap, after zap; standby: clock) or at the deadline. The caller checks
		beforehand if it is already different. `cheie` = page (browser and window): a new request from the same page replaces
		the old one, which receives the current state. -> entry (for renuntaUrmarirea) or None when they are already
		URMARITORI_MAX (the function is not called)."""
		ref, standby = self.starePentruUrmarire()
		if cheie is not None:
			acum = self._monoton()
			self._urmaritori_vazuti = dict((k, t) for k, t in self._urmaritori_vazuti.items()
				if acum - t <= URMEAZA_S + URMARIRE_PAUZA_S)
			self._urmaritori_vazuti[cheie] = acum
		for vechi in [u for u in self._urmaritori if cheie is not None and u.cheie == cheie]:
			self._urmaritori.remove(vechi)
			self._cheamaUrmaritor(vechi, ref, standby)
		if len(self._urmaritori) >= URMARITORI_MAX:
			return None
		u = _Urmaritor(functie, ref_stiut, standby_stiut, self._monoton() + max(0, termen_s), cheie)
		self._urmaritori.append(u)
		self._pornesteTrezirea()
		self._dupaSchimbare()
		return u

	def renuntaUrmarirea(self, u):
		"""Page left (long request closed)."""
		if any(x is u for x in self._urmaritori):
			self._urmaritori = [x for x in self._urmaritori if x is not u]
			self._dupaSchimbare()

	def _anuntaUrmaritorii(self):
		"""Followers whose TV has changed (different channel, standby) or whose deadline has arrived receive the current
		state (main thread: after a zap, clock)."""
		if not self._urmaritori:
			return
		ref, standby = self.starePentruUrmarire()
		acum = self._monoton()
		gata = [u for u in self._urmaritori if not _acelasiTv(ref, u.ref) or standby != u.standby or acum >= u.termen]
		if not gata:
			return
		self._urmaritori = [u for u in self._urmaritori if all(u is not g for g in gata)]
		for u in gata:
			self._cheamaUrmaritor(u, ref, standby)
		self._dupaSchimbare()

	@staticmethod
	def _cheamaUrmaritor(u, ref, standby):
		try:
			u.functie(ref, standby)
		except Exception as e:
			_jurnal("o pagina care urmeaza televizorul: %r" % (e,))

	def msPanaLaPornire(self):
		"""How many milliseconds until a new startup is no longer PREA_REPEDE (page retries then)."""
		if self._ultima_pornire is None:
			return 0
		rest = self.pauza_comutare_s - (self._monoton() - self._ultima_pornire)
		return int(math.ceil(rest * 1000)) if rest > 0 else 0

	def mutareTv(self, ref, cine=None):
		""""Watch live" on a satellite channel that the transmission cannot take without the TV (receiver with motor or
		single satellite tuner, channel on different frequency or satellite than the TV): maybe the TV switches to it
		(zap like from remote control; antenna can rotate, as with any zap)? -> None when not the case (channel works
		like that, standby or other refusal: settings, limit, memory), (True, None), or (False, reason) when a recording
		holds the tuner on another frequency. External players never move the TV."""
		if referintaDab(ref):
			return None
		curata = refCurata(ref)
		if curata is None or pozitieSatelit(curata) is None or self._in_standby():
			return None
		ok, _motiv = self.poateIncepe(curata, cine, doar_general=True)
		if not ok or not self.doarFrecventaTv():
			return None
		ref_tv = self._tv()
		if ref_tv and transponder(ref_tv) == transponder(curata):
			return None
		tp = transponder(curata)
		alte = [r for r in (self._inregistrari() or []) if transponder(r) is not None and transponder(r) != tp]
		if alte and not self._tuner(curata, ref_tv):
			return False, _("Tunerul e ocupat de o înregistrare pe altă frecvență.")
		return True, None

	# ------------------------------------------------------------ boot
	def poateIncepe(self, ref, cine=None, doar_general=False):
		"""(True, None) or (False, reason) before any recording: settings, standby, limit, memory, tuner, satellite.
		An alive session of the same browser on the same channel passes (is reused). `doar_general`: without tuner and
		antenna (mutareTv)."""
		curata = refCurata(ref)
		if curata is None:
			return False, _("Alege un canal din listă.")
		if not self.setari.permis():
			return False, _("Transmisia în browser e oprită din setări (pe televizor sau în această pagină).")
		if self._in_standby() and not self.setari.standby():
			return False, _("Receptorul e în standby. Transmisia în standby e oprită din setări.")
		a_mea = self.sesiunePentru(cine) if cine is not None else None
		if a_mea is not None and _aceeasiRef(a_mea.ref, curata):
			return True, None
		# session of a departed external player does not hold the spot (DEPARTED EXTERNAL PLAYERS, above): startup stops
		# it (_faLoc) (nor one whose thread ended: it exits the list at the next main thread step)
		alte = [s for s in self.vii() if s is not a_mea and not s.fir_gata and not self._cedeazaLocul(s, cine)]
		if len(alte) >= self.setari.sesiuniMax():
			nume = ", ".join(s.browser or s.adresa or "?" for s in alte)
			return False, _("Receptorul transmite deja spre %s. Oprește acea transmisie din pagina TV în browser sau de pe televizor.") % nume
		m = self.memorie(din_nou=True)
		if m is not None:
			if m.get("trebuie_repornit"):
				return False, _("Memoria driverului video e pe sfârșite. Repornește receptorul ca să poți transmite din nou.")
			if m.get("ramase") is not None and m["ramase"] < 1:
				return False, _("Memoria driverului video ar ajunge prea jos. Repornește receptorul ca să poți transmite din nou.")
		if doar_general:
			return True, None
		return self.verificaCanal(curata, a_mea)

	def verificaCanal(self, ref, ignora=None):
		"""Only tuner and antenna (without settings, limit and memory): for the page's channel list. `ignora` = the
		session that the startup would replace (its tuner is considered free). -> (True, None) / (False, reason)."""
		curata = refCurata(ref)
		if curata is None:
			return False, _("Alege un canal din listă.")
		dab = contextDab(curata)
		if dab:
			if dab.get("eroare"):
				return False, dab["eroare"]
			c = dab["controlor"]
			if c.stare != "oprit":
				if c.mod == "invata" or not c.feed or c.feed.get("id") != dab["feed"].get("id"):
					return False, _("Releul DAB+ este folosit acum pentru alt flux. Oprește mai întâi acea redare.")
				return True, None       # tuner of the already active feed is shared
			curata = dab["purtator"]
		# antenna never rotates from browser: a satellite channel works only on the TV channel position
		# (or, in standby, the previous channel's)
		ref_tv = self._tv()
		poz = pozitieSatelit(curata)
		if poz is not None and self._in_standby() and not self.cuMotor():
			poz = None   # IN STANDBY, WITHOUT MOTOR (above): any satellite and any frequency, if the tuner is free
		if poz is not None:
			poz_tv = pozitieSatelit(ref_tv) if ref_tv else None
			if poz_tv is None:
				return False, _("Pentru un canal de satelit, pornește întâi pe televizor un canal de pe același satelit. Antena nu se rotește din browser.")
			if poz != poz_tv:
				return False, _("Canalul e pe alt satelit decât televizorul. Antena ar trebui să se rotească.")
			antena_ref = (dab.get("parinte") or curata) if dab else curata
			if transponder(antena_ref) != transponder(ref_tv) and self.doarFrecventaTv():
				return False, _("Pe acest receptor (antenă cu motor sau un singur tuner de satelit) transmisia merge numai cu canalele de pe frecvența televizorului: altfel tunerul s-ar reacorda și antena s-ar putea mișca. Schimbă întâi canalul pe televizor.")
		if dab and not dab["eti"]:
			# EDI allocates a raw channel: allocateRawChannel requests unused frontend even on the same frequency.
			if not tunerDabLiber(dab):
				return False, self._mesajTunerDab()
			return True, None
		if not self._acelasiTransponderCuOVie(curata, ignora):
			liber = self._tuner(curata, referintaTuner(ignora.ref) if ignora else None)
			if not liber and dab and dab["eti"]:
				liber = tunerDabLiber(dab)
			if not liber:
				if dab:
					return False, self._mesajTunerDab()
				return False, mesajTunerOcupat(curata)
		return True, None

	def _mesajTunerDab(self):
		# canAllocateFrontend also counts the channel kept in cache after TV stop (C++: at most 3000 ms). We do
		# not release the cache from the page check and do not allocate a raw channel as a probe.
		if self._in_standby() and not self._inregistrari() and not self.vii():
			return _("Tunerul de satelit nu este liber încă. Încearcă din nou peste câteva secunde.")
		return _("Tunerul de satelit este ocupat. Acest flux DAB+ are nevoie de un tuner liber.")

	def doarFrecventaTv(self):
		"""Motor antenna / single satellite tuner rule, read at most once every DOAR_FRECVENTA_S."""
		cand, valoare = self._doar_frecventa_citit
		acum = self._monoton()
		if cand is None or acum - cand >= DOAR_FRECVENTA_S or acum < cand:
			valoare = bool(self._doar_frecventa_tv())
			self._doar_frecventa_citit = (acum, valoare)
		return valoare

	def cuMotor(self):
		"""Does the receiver have a motor antenna? Read at most once every DOAR_FRECVENTA_S (like doarFrecventaTv)."""
		cand, valoare = self._cu_motor_citit
		acum = self._monoton()
		if cand is None or acum - cand >= DOAR_FRECVENTA_S or acum < cand:
			valoare = bool(self._cu_motor())
			self._cu_motor_citit = (acum, valoare)
		return valoare

	def _acelasiTransponderCuOVie(self, ref, ignora=None):
		tp = transponder(ref)
		ref_tv = self._tv()
		if ref_tv and transponder(ref_tv) == tp:
			return True
		return any(transponder(s.ref) == tp for s in self.vii() if s is not ignora)

	def porneste(self, ref, nume, cine, browser="", adresa="", ac3=False, extern=False, fereastra="", preia=False,
			wasm=False, h264=True, urmeaza=None, transcodare=None):
		"""_starts, plus ZAP1: `follows` True / False = page started the channel following the TV (follows=1) or
		chose it manually; kept in session (urmeaza_tv), and a manual choice clears the window's tracked following,
		so a zap after it does not stop the chosen channel. None (external players, old calls): as before."""
		if urmeaza is not None and not urmeaza and cine:
			self._urmaritori_vazuti.pop((cine, fereastra or ""), None)
		ses, motiv = self._porneste(ref, nume, cine, browser, adresa, ac3=ac3, extern=extern, fereastra=fereastra,
			preia=preia, wasm=wasm, h264=h264, transcodare=transcodare)
		if ses is not None and urmeaza is not None:
			ses.urmeaza_tv = bool(urmeaza)
		return ses, motiv

	def _porneste(self, ref, nume, cine, browser="", adresa="", ac3=False, extern=False, fereastra="", preia=False,
			wasm=False, h264=True, transcodare=None):
		"""-> (session, None) or (None, reason). Same session if the browser already has it on the same channel; otherwise
		its old session stops and a new one starts. WINDOWS: if the browser session is currently used by another window (another
		`fereastra`), without `preia` the response is (None, ALTA_FEREASTRA): the page asks the user, it doesn't steal the
		transmission silently. With `preia`, the session moves to the new window, and the old one learns the reason. `wasm` =
		page has the wasm player (RescrierePsi then keeps the audio it decodes, for MPEG-2 image); `h264` False = browser does not
		decode H.264 via MediaSource (h264=0): H.264 then runs on the wasm player, if the decoder has it. ENCRYPTED CHANNELS:
		(None, CRIPTAT_OPRIT) with the hidden encrypted setting on No; otherwise (None, CRIPTAT_ASTEAPTA) while the startup
		must wait (secundeCriptat()), without starting anything. `transcodare` = {"port": n}: the stream comes transcoded
		to H.264 by the board's encoder (TRANSCODING FOR BROWSER); a session of the same browser on the same channel, but with
		a different type of stream (transcoded / non-transcoded), is not reused."""
		a_mea = self.sesiunePentru(cine) if cine else None
		if a_mea is not None and a_mea.folositaDeAlta(fereastra, self._monoton()) and not preia:
			return None, ALTA_FEREASTRA
		tinta = refCurata(ref)
		if extern and cine and a_mea is not None and tinta is not None and transponder(a_mea.ref) != transponder(tinta):
			# EXTERNAL PLAYERS LIKE ON 8001 (above): player switched to another transponder; its old session
			# stops before tuner check, immediately (and encrypted, without delay), like an 8001 client leaving
			_jurnal("sesiune %s %s: playerul extern a trecut pe %s, oprita inainte de pornire" % (a_mea.id, a_mea.ref,
				tinta))
			self._opresteAcum(a_mea, _("Ai ales alt canal."), fortat=True)
			self.oprite.pop(cine, None)
			a_mea = None
		if tinta is not None:
			# sessions of departed external players no longer hold the tuner this request needs
			self.lasaTunerulPlecatilor(tinta, cine)
		ok, motiv = self.poateIncepe(ref, cine)
		if not ok:
			return None, motiv
		criptat = False if referintaDab(ref) else bool(self._criptat(ref))
		# adresaReleu always gives None (12.11.2026): any encrypted channel comes from the tuner, decrypted by the receiver
		releu = None if referintaDab(ref) else adresaReleu(refCurata(ref) or ref)
		if criptat and not self.setari.criptate() and releu is None:
			return None, CRIPTAT_OPRIT
		curata = refCurata(ref)
		preluata = a_mea is not None and bool(fereastra) and bool(a_mea.fereastra) and a_mea.fereastra != fereastra
		motiv_vechi = _("Transmisia a fost preluată de altă fereastră.") if preluata else _("Ai ales alt canal.")
		if a_mea is not None and _aceeasiRef(a_mea.ref, curata) and bool(a_mea.transcodare) == bool(transcodare):
			if fereastra:
				a_mea.fereastra = fereastra
			a_mea.wasm = bool(wasm)          # applies to the next browser binding (PMT is rewritten then)
			a_mea.ac3 = bool(ac3)            # same (page without sound decoder requests again with ac3=0)
			a_mea.h264 = bool(h264)          # same
			self._anuleazaAsteptarea(cine)
			return a_mea, None
		# last request wins: this browser's encrypted session on this channel, with stop still delayed, resumes
		# (nothing starts or stops on demux)
		reluata = self._reiaAmanata(cine, curata, fereastra, wasm, ac3, h264, transcodare)
		if reluata is not None:
			if a_mea is not None:
				self._opresteAcum(a_mea, motiv_vechi, reluabila=True)
				self.oprite.pop(cine, None)
			return reluata, None
		self._opririAmanate()
		# spot held by a departed external player is released BEFORE encrypted serialization: its stop enters the
		# encrypted startup pause (secundeCriptat), it is not skipped
		self._faLoc(cine)
		if criptat:
			# serialization (ENCRYPTED CHANNELS): no overlap with an encrypted session or from another transponder
			# (first its stop, delayed if too new, then pause); a non-encrypted one from the same transponder
			# stops after startup, as before (demux recording channel remains open)
			if a_mea is not None and (a_mea.canal_criptat or transponder(a_mea.ref) != transponder(curata)):
				# external player: immediately, without age delay (EXTERNAL PLAYERS LIKE ON 8001, above)
				self._opresteAcum(a_mea, motiv_vechi, reluabila=not extern, fortat=bool(extern))
				self.oprite.pop(cine, None)
				a_mea = None
			secunde = self.secundeCriptat(cine if extern and cine else None)
			if secunde > 0:
				_jurnal("pornire criptata in asteptare %s (%s): %d s" % (curata, browser or adresa or "-", secunde))
				if cine and extern:
					self._fel_asteptare[cine] = CRIPTAT_ASTEAPTA   # only external players wait in request
				return None, CRIPTAT_ASTEAPTA
		# on the same transponder the old one stops only after the new one starts (demux recording channel
		# remains open); on another transponder the old one first (its tuner) very
		# fast switches wait (before anything stops, so a refusal does not leave the browser without a session)
		acum = self._monoton()
		# an external player does not wait for its own previous startup (EXTERNAL PLAYERS LIKE ON 8001, above)
		a_lui = bool(extern and cine and self._pornire_de == cine)
		if self._ultima_pornire is not None and acum - self._ultima_pornire < self.pauza_comutare_s and not a_lui:
			if cine and extern:
				self._fel_asteptare[cine] = PREA_REPEDE
			return None, PREA_REPEDE
		self._ultima_pornire = acum
		self._pornire_de = cine
		inainte = a_mea is not None and transponder(a_mea.ref) == transponder(curata)
		if a_mea is not None and not inainte:
			# its tuner must be free immediately (an encrypted session there is on a different demux than the TV)
			self._opresteAcum(a_mea, motiv_vechi, fortat=True)
		self.oprite.pop(cine, None)
		ses = Sesiune(binascii.hexlify(os.urandom(6)).decode("ascii"), curata, nume or curata, cine, browser, adresa,
			self._perete(), self._monoton())
		ses.ac3 = bool(ac3)
		ses.extern = bool(extern)
		ses.wasm = bool(wasm)
		ses.h264 = bool(h264)
		ses.fereastra = fereastra or ""
		ses.canal_criptat = criptat
		ses.transcodare = dict(transcodare) if transcodare else None
		if criptat:
			# DECRYPTION: from here CAM responses are read (what it writes from now on in the log)
			ses.decriptare = DECRIPTARE_ASTEAPTA
			self._jurnal_cam.marcheaza()
		self._pornesteTrezirea()
		ses.releu = releu
		eroare = self._inregistrare.porneste(ses)
		if eroare:
			self._opresteInregistrarea(ses)
			self._inchideR(ses)
			_jurnal("sesiune refuzata %s (%s): %s" % (curata, browser or adresa, eroare))
			return None, eroare
		# new session enters the list before the old one stops: "in network" sign (transmise()) switches directly to the new
		# channel, without a moment without anything
		self.sesiuni.append(ses)
		if inainte:
			self._opresteAcum(a_mea, motiv_vechi, reluabila=True)
			self.oprite.pop(cine, None)
		if (a_mea is None or not inainte) and not referintaDab(ses.ref):
			self._contor()
		self._anuntaTransmise()
		ses.fir = threading.Thread(target=self._firSesiune, args=(ses,), name="hdstv")
		ses.fir.daemon = True
		ses.fir.start()
		_jurnal("sesiune pornita %s %s spre %s (%s)%s" % (ses.id, curata, browser or "-", adresa or "-",
			", criptata" if criptat else ""))
		self._anuleazaAsteptarea(cine)
		self._dupaSchimbare()
		return ses, None

	def _anuleazaAsteptarea(self, cine):
		"""After a successful startup of client `cine`: an older request of his that is still waiting (different channel)
		receives the reason, so it does not start later over the new one (last request wins)."""
		a = self._asteptari.pop(cine, None) if cine else None
		self._fel_asteptare.pop(cine, None)
		if a is None:
			return
		try:
			a[0](_("Ai ales alt canal."))
		except Exception as e:
			_jurnal("asteptarea inlocuita: %r" % (e,))

	def _asteptareFara(self, ses):
		"""How long a session lives without anyone bound: wait setting; for an external player at most EXTERN_FARA_CLIENT_S."""
		asteptare = self.setari.asteptare()
		return min(asteptare, EXTERN_FARA_CLIENT_S) if ses.extern else asteptare

	def _cedeazaLocul(self, ses, cine=None):
		"""Session of an external player of another client, without connection for at least EXTERN_PREDA_S and without one on the way: does not
		hold the spot for others (DEPARTED EXTERNAL PLAYERS, above)."""
		return (ses.extern and ses.cine != cine and not ses.cu_client and ses.client_nou is None
			and self._monoton() - ses.fara_spectator_din >= EXTERN_PREDA_S)

	def _faLoc(self, cine):
		"""Before a new startup: while session limit is reached by others, sessions of departed external players
		stop (oldest departure first)."""
		alte = [s for s in self.vii() if s.cine != cine and not s.fir_gata]
		plecate = sorted((s for s in alte if self._cedeazaLocul(s, cine)), key=lambda s: s.fara_spectator_din)
		while plecate and len(alte) >= self.setari.sesiuniMax():
			s = plecate.pop(0)
			alte.remove(s)
			_jurnal("sesiune %s %s: playerul extern a plecat, locul trece la alta transmisie" % (s.id, s.ref))
			self._opresteAcum(s, _("Nimeni nu se mai uita."), cod="fara_spectator")

	def _plecat(self, s):
		"""Session of an external player whose client closed the connection and has none on the way."""
		return bool(s.extern and not s.cu_client and s.client_nou is None)

	def lasaTunerulPlecatilor(self, ref, cine=None, liber=None):
		"""EXTERNAL PLAYERS LIKE ON 8001 (above): before a startup on `ref` (other player, browser, 8001 request), when `ref`
		has no free tuner, sessions of departed external players (other than `cine`'s) from another transponder stop immediately,
		oldest departure first, until it has one; and those with delayed stop. `liber()` (implicit isPlayable for
		`ref`): True when it has a tuner. Without need nothing stops (short reconnection remains). -> how many."""
		tp = transponder(ref)
		if tp is None:
			return 0
		amanate = [s for s in self._amanate if s.extern and s.cine != cine and transponder(s.ref) not in (None, tp)]
		plecate = sorted((s for s in self.vii() if s.cine != cine and self._plecat(s)
			and transponder(s.ref) not in (None, tp)), key=lambda s: s.fara_spectator_din)
		if not amanate and not plecate:
			return 0
		liber = liber or (lambda: self._tuner(ref, None))
		if liber():
			return 0
		n = 0
		for s in amanate + plecate:
			_jurnal("sesiune %s %s: playerul extern a plecat, tunerul trece la %s" % (s.id, s.ref, ref))
			if s.oprita.is_set():
				self._opresteInregistrarea(s)
			else:
				self._opresteAcum(s, _("Nimeni nu se mai uita."), fortat=True, cod="fara_spectator")
			n += 1
			if liber():
				break
		self._dupaSchimbare()
		return n

	def alegePista(self, cine, pid):
		"""Audio track of this browser's stream (PID from `piste`). Applies to the next browser binding (page reconnects
		the stream). -> (True, None) or (False, reason)."""
		ses = self.sesiunePentru(cine) if cine else None
		if ses is None:
			return False, _("Nu transmite nimic spre acest browser.")
		try:
			pid = int(pid)
		except (TypeError, ValueError):
			return False, _("Pista audio nu e un număr.")
		for p in ses.piste or []:
			if p.get("pid") == pid:
				if not p.get("merge"):
					return False, _("Această pistă audio nu se aude în browser.")
				ses.pista = pid
				return True, None
		return False, _("Pista audio nu există (poate s-a schimbat emisiunea).")

	# ------------------------------------------------------------ browser
	def ataseaza(self, ses, fd, la_plecare):
		"""Binds socket `fd` (ours, with HTTP header already sent) to session; a browser bound before is left
		(`la_plecare` of it runs on the main thread). -> False if session stopped in the meantime."""
		if ses.oprita.is_set() or ses not in self.sesiuni:
			return False
		with ses.lacat:
			if ses.fir_gata:
				# thread ended (not yet known here): no one would take the connection anymore
				return False
			vechi, ses.client_nou = ses.client_nou, (fd, la_plecare)
		if vechi is not None:
			_inchideFd(vechi[0])
			self._cheamaPlecarea(vechi[1])
		ses.cu_client = True
		return True

	def _cheamaPlecarea(self, la_plecare):
		if la_plecare is None:
			return
		try:
			la_plecare()
		except Exception as e:
			_jurnal("inchiderea legaturii: %r" % (e,))

	# ------------------------------------------------------------ stop
	def opreste(self, sid, motiv=None):
		for s in self.vii():
			if s.id == sid:
				self._opresteAcum(s, motiv or _("Transmisia a fost oprită."), reluabila=True, cod="oprita")
				return True
		return False

	def opresteToate(self, motiv):
		n = 0
		for s in self.vii():
			self._opresteAcum(s, motiv)
			n += 1
		return n

	def _opresteAcum(self, ses, motiv, fortat=False, reluabila=False, cod=None):
		"""Main thread: recording stops instantly (tuner is free when the function returns); the session thread sees the
		closed pipe, leaves the browser and finishes. An encrypted session newer than VARSTA_CRIPTAT_S (without `fortat`):
		for the page it is stopped now (the browser is left), but the recording stops only at its age (clock,
		_delayedStops); until then the thread reads the pipe in vain. `reluabila` = delayed stop is canceled if the same
		browser requests the same channel again. `cod` = why, for the page (stopped[who][2]: "zap", "recording",
		"standby", "settings", "tuner", "fara_date", "fara_spectator", "stopped", "undecrypted"; None = other)."""
		if ses.motiv is None:
			ses.motiv = motiv
		if ses.cine:
			self.oprite[ses.cine] = (motiv, self._perete(), cod)
		self._decriptareGata(ses, motiv or _("Transmisia s-a oprit."))
		if not fortat and ses.canal_criptat and ses.rec is not None and self._monoton() < self._capatVarsta(ses):
			ses.reluabila = bool(reluabila)
			if ses not in self._amanate:
				self._amanate.append(ses)
				_jurnal("oprire amanata %s %s: %.1f s pana la varsta minima" % (ses.id, ses.ref,
					self._capatVarsta(ses) - self._monoton()))
		else:
			self._opresteInregistrarea(ses)
		ses.oprita.set()
		self._dupaSchimbare()

	def _opresteInregistrarea(self, ses):
		"""True stop (rec.stop and pipe write end); its time starts the encrypted startups pause."""
		if ses in self._amanate:
			self._amanate.remove(ses)
		avea = ses.rec is not None
		self._inregistrare.opreste(ses)
		self._anuntaTransmise()
		# Only stopping an encrypted session (or one found encrypted after startup: decryption known) starts the encrypted
		# startups pause; an unencrypted stop does not link keys.
		if avea and (ses.canal_criptat or ses.decriptare is not None):
			if self._oprire_de != ses.cine:
				self._oprire_inainte = self._ultima_oprire
			self._oprire_de = ses.cine
			self._ultima_oprire = self._monoton()
			_jurnal("inregistrare criptata oprita %s %s" % (ses.id, ses.ref))

	def _sesiuneTerminata(self, ses):
		"""Main thread, called by the session thread at the end."""
		if not ses.oprita.is_set():
			self._opresteAcum(ses, ses.motiv or _("Transmisia s-a oprit."), fortat=True)
		# A delayed stop no longer waits: no one is reading the pipe anymore.
		self._opresteInregistrarea(ses)
		if ses in self.sesiuni:
			self.sesiuni.remove(ses)
			durata = int(max(0, self._monoton() - ses.inceput_mon))
			self.jurnal.append({"ora": int(self._perete()), "browser": ses.browser, "adresa": ses.adresa,
				"canal": ses.nume, "secunde": durata, "octeti": int(ses.octeti), "motiv": ses.motiv or ""})
			_jurnal("sesiune incheiata %s %s: %s, %d octeti in %d s" % (ses.id, ses.ref, ses.motiv or "-", ses.octeti,
				durata))
		self._dupaSchimbare()

	def verifica(self):
		"""Clock (main thread, as long as sessions, delayed stops, or waits exist): delayed stops reached their age,
		standby, setting stopped, failed recordings (immediate stop), sessions without data, sessions without viewer,
		then external players whose turn has come."""
		acum = self._monoton()
		standby = self._in_standby()
		self._opririAmanate()
		for s in self.vii():
			if s.id in self._asteptari_decriptare:
				s.fara_spectator_din = acum      # An external player waits for decryption: someone is watching.
			if not self.setari.permis():
				self._opresteAcum(s, _("Transmisia în browser a fost oprită din setări."), cod="setari")
			elif standby and not self.setari.standby():
				self._opresteAcum(s, _("Receptorul a intrat în standby."), cod="standby")
			elif self._inregistrare.eroare(s):
				text = getattr(self._inregistrare, "textEroare", lambda s_: None)(s)
				self._opresteAcum(s, text or _("Canalul nu mai poate fi primit (tunerul s-a pierdut sau a fost luat)."),
					fortat=True, cod="transcodare" if s.transcodare else "tuner")
			elif (s.ultim_octet_mon or s.inceput_mon) + (PREGATIRE_DAB_S if s.dab_abonament and not s.prim_octet_mon else FARA_DATE_S) < acum and not self._faraDateCriptat(s):
				v = None if s.releu or s.dab_abonament or s.transcodare else diagnosticReceptie(s.rec, s.ref,
					acum - s.inceput_mon, inregistrari=numeInregistrarilor())
				if s.transcodare:
					self._opresteAcum(s, _(TEXT_TRANSCODARE_OPRITA), fortat=True, cod="transcodare")
				else:
					self._opresteAcum(s, v["text"] if v else _("Canalul nu mai trimite date."),
						fortat=v is not None, cod=v["cod"] if v else "fara_date")
			elif not s.cu_client and s.fara_spectator_din + self._asteptareFara(s) < acum:
				self._opresteAcum(s, _("Nimeni nu se mai uita."), cod="fara_spectator")
		self._decriptarea()
		self._asteptariDecriptariiLaTermen()
		self._asteptariGata()
		self._anuntaUrmaritorii()
		self._dupaSchimbare()

	# ------------------------------------------------------------ decryption (DECRYPTION, top)
	def _decriptarea(self):
		"""Clock: sessions waiting for decryption. Clear image = "works"; a definitive CAM refusal or no response
		(DECRIPTARE_FARA_RASPUNS_S; with inconclusive responses DECRIPTARE_MAX_S; both after DECRYPTION TIMEOUTS,
		top, at the earliest at DECRIPTARE_MIN_S from the first data) = "no" and stop. A known unencrypted channel
		whose stream comes out encrypted also enters here."""
		acum = self._monoton()
		asteapta = []
		for s in self.vii():
			if s.decriptare is None and s.criptat is not True and self._criptatTarziu(s, acum):
				# SAME CHECK ON BOTH PATHS (above): channel started as unencrypted now shows as encrypted.
				s.decriptare = DECRIPTARE_ASTEAPTA
				self._jurnal_cam.marcheaza()
				_jurnal("sesiune %s %s: canal criptat, aflat dupa pornire" % (s.id, s.ref))
			if s.decriptare is None and s.criptat is True:
				s.decriptare = DECRIPTARE_ASTEAPTA
				self._jurnal_cam.marcheaza()
			if s.decriptare == DECRIPTARE_MERGE and s.criptat is True:
				s.decriptare = DECRIPTARE_ASTEAPTA      # key lost (other control word, card removed)
				s.decriptare_din = acum
			if s.decriptare == DECRIPTARE_ASTEAPTA:
				asteapta.append(s)
		if not asteapta:
			self._jurnal_cam.opreste()
			return
		self._jurnal_cam.citeste(acum)
		for s in asteapta:
			if s.criptat is False or (s.criptat is None and s.piste and not s.video):
				# Image comes out clear (or channel has no image: a radio station is not judged by it).
				s.decriptare = DECRIPTARE_MERGE
				_jurnal("sesiune %s %s: decriptata" % (s.id, s.ref))
				self._decriptareGata(s, None)
				continue
			c = campuriRef(s.ref)
			baza = s.decriptare_din or (s.prim_octet_mon if s.prim_octet_mon is not None else s.inceput_mon)
			trecut = acum - baza
			raspuns = self._jurnal_cam.raspuns(c[1] if c else None, s.inceput_mon, acum, baza)
			# DECRYPTION TIMEOUTS (top): from the TV zap on this channel, when it is earlier; not when the
			# key was lost after it worked (decriptare_din), then only from there
			if s.extern:
				tot, minim = trecut, 0
				termen = DECRIPTARE_EXTERN_FARA_RASPUNS_S if raspuns is None else DECRIPTARE_EXTERN_MAX_S
			else:
				tot, minim = acum - (baza if s.decriptare_din else self._bazaDecriptare(s, baza)), DECRIPTARE_MIN_S
				termen = DECRIPTARE_FARA_RASPUNS_S if raspuns is None else DECRIPTARE_MAX_S
			if raspuns == "refuzat" or (trecut >= minim and tot >= termen):
				if not self._receptieInainteDeCriptare(s, acum):
					continue
				s.decriptare = DECRIPTARE_NU
				_jurnal("sesiune %s %s: nedecriptata (%s, %.0f s, %.0f s de la zap)" % (s.id, s.ref,
					raspuns or "fara raspuns", trecut, tot))
				self._opresteAcum(s, textNedecriptat(s.ref, raspuns), cod="nedecriptat")

	def _bazaDecriptare(self, s, baza):
		"""Monotonic clock from which decryption timeouts are calculated: `baza` (first session data) or the
		TV zap on the same channel, if it was earlier and the TV is still there."""
		zap = self._zap_tv
		if zap is None or zap[1] >= baza or not _aceeasiRef(zap[0], s.ref):
			return baza
		try:
			if not _acelasiTv(self._tv(), s.ref):
				return baza
		except Exception as e:
			_jurnal("canalul televizorului: %r" % (e,))
			return baza
		return zap[1]

	def _faraDateCriptat(self, s):
		"""Session of an encrypted channel where the recording has not yet yielded any bytes (test from 14.10: Sky
		Sport UHD, 0 bytes): it is not "Channel no longer sends data." (stop, page would restart, and encrypted
		pause would loop), but a channel the receiver cannot decrypt; _decryption stops it at its deadlines."""
		return (s.decriptare == DECRIPTARE_ASTEAPTA and s.prim_octet_mon is None and not s.decriptare_din
			and not s.extern)

	def _criptatTarziu(self, s, acum):
		"""Session started as unencrypted: canalCriptat() now says Yes (TV PMT arrived, access was remembered)? Only
		while the session is young: up to DECRIPTARE_FARA_RASPUNS_S from the first data (without data: from startup)."""
		baza = s.prim_octet_mon if s.prim_octet_mon is not None else s.inceput_mon
		if acum - baza > DECRIPTARE_FARA_RASPUNS_S:
			return False
		try:
			return bool(self._criptat(s.ref))
		except Exception as e:
			_jurnal("criptat dupa pornire: %r" % (e,))
			return False

	def asteaptaDecriptarea(self, ses, functie, termen_s):
		"""External players: function(None) when session image comes out clear (stream can start), function(reason)
		when CAM does not decrypt it, session stops or deadline passes (reason = None also at deadline: then whoever
		waits decides). A new request on the same session replaces the old one."""
		vechi = self._asteptari_decriptare.pop(ses.id, None)
		self._asteptari_decriptare[ses.id] = (functie, self._monoton() + max(0, termen_s))
		self._dupaSchimbare()
		if vechi is not None:
			try:
				vechi[0](_("Ai ales alt canal."))
			except Exception as e:
				_jurnal("asteptarea decriptarii inlocuita: %r" % (e,))

	def renuntaDecriptarea(self, ses, functie):
		a = self._asteptari_decriptare.get(ses.id)
		if a is not None and a[0] is functie:
			del self._asteptari_decriptare[ses.id]
			self._dupaSchimbare()

	def _decriptareGata(self, ses, motiv):
		"""Session decryption wait ends: reason None = image is clear, otherwise why the stream doesn't start."""
		a = self._asteptari_decriptare.pop(ses.id, None)
		if a is None:
			return
		try:
			a[0](motiv)
		except Exception as e:
			_jurnal("asteptarea decriptarii: %r" % (e,))

	def _asteptariDecriptariiLaTermen(self):
		acum = self._monoton()
		for sid, (functie, termen) in list(self._asteptari_decriptare.items()):
			if acum < termen:
				continue
			del self._asteptari_decriptare[sid]
			try:
				functie(None)
			except Exception as e:
				_jurnal("asteptarea decriptarii la termen: %r" % (e,))

	# ------------------------------------------------------------ TV and recording priority
	def cedeaza(self, ref, motiv, cod=None):
		"""Before enigma2 starts `ref` (zap or recording): if it has no free tuner, sessions on another
		transponder stop immediately. -> how many stopped."""
		tp = transponder(ref)
		if tp is None:
			return 0
		# And sessions with delayed stop: their recording still holds the tuner; nothing is delayed here.
		alte = [s for s in self.vii() + self._amanate if transponder(s.ref) != tp]
		if not alte or self._tuner(refCurata(ref) or ref, None):
			return 0
		for s in alte:
			if s.oprita.is_set():
				self._opresteInregistrarea(s)
			else:
				self._opresteAcum(s, motiv, fortat=True, cod=cod)
		self._dupaSchimbare()
		_jurnal("%d sesiuni oprite pentru %s: %s" % (len(alte), ref, motiv))
		return len(alte)

	def _receptieInainteDeCriptare(self, s, acum):
		"""Lack of data does not prove encryption. We read the session tuner, not the TV tuner."""
		if s.releu or s.dab_abonament:
			return True
		stare = _stareReceptie(s.rec)
		v = diagnosticReceptie(s.rec, s.ref, acum - s.inceput_mon, stare=stare,
			inregistrari=numeInregistrarilor())
		if v is not None:
			self._opresteAcum(s, v["text"], fortat=True, cod=v["cod"])
			return False
		if s.criptat is True or s.prim_octet_mon is not None:
			return True
		# Unknown signal is not proof of a card refusal.
		from Components.HdsEcranNegru import semnal_prins
		if semnal_prins(stare.get("tuner_locked", -1), stare.get("tuner_state")) is not True:
			self._opresteAcum(s, _("Canalul nu trimite date. Starea semnalului nu se poate verifica acum."),
				fortat=True, cod="fara_date")
			return False
		return True

	def cedeazaGrup(self, alternative, liber, motiv, cod=None, tv=None):
		"""Navigation.grupFaraTuner (0.7.7): none of `alternative` (texts of a group's DVB alternatives) have a
		tuner, so zap and recording do not reach _atZap / _atRecording. As with yield, on all alternatives:
		sessions that are not on anyone's transponder stop instantly, first those with delayed stop, then the newest,
		until free() (Navigation question) says an alternative has a tuner. For a `tv` recording (TV reference):
		those on its transponder remain (they share the tuner with it, stopping them frees nothing). Without
		DVB alternatives, nothing stops. -> how many stopped."""
		tinte = set(t for t in (transponder(a) for a in alternative or ()) if t is not None)
		if not tinte:
			return 0
		raman = set(tinte)
		tp_tv = transponder(tv) if tv else None
		if tp_tv is not None:
			raman.add(tp_tv)
		vii = sorted((s for s in self.vii() if transponder(s.ref) not in raman),
			key=lambda s: getattr(s, "inceput_mon", 0) or 0, reverse=True)
		alte = [s for s in self._amanate if transponder(s.ref) not in raman] + vii
		n = 0
		for s in alte:
			if s.oprita.is_set():
				self._opresteInregistrarea(s)
			else:
				self._opresteAcum(s, motiv, fortat=True, cod=cod)
			n += 1
			if liber():
				break
		if n:
			self._dupaSchimbare()
			_jurnal("%d sesiuni oprite pentru grupul de alternative (%s): %s" % (n, ", ".join(alternative), motiv))
		return n

	def _laGrup(self, nav, grup, liber, inregistrare=False, *rest):
		"""Navigation.grupFaraTuner: cedeazaGrup on the group's DVB alternatives, with the reasons from zap
		and recording. Without sessions, alternatives are not even read. No error stops the zap or recording."""
		if not (self.vii() or self._amanate):
			return
		try:
			alternative = nav.alternativeDvb(grup)
			if inregistrare:
				self.cedeazaGrup(alternative, liber, _("Transmisia s-a oprit: a pornit o înregistrare pe altă frecvență."),
					cod="inregistrare", tv=self._tv())
			else:
				self.cedeazaGrup(alternative, liber,
					_("Transmisia s-a oprit: televizorul a trecut pe un canal de pe altă frecvență."), cod="zap")
		except Exception as e:
			_jurnal("grupul de alternative: %r" % (e,))

	def urmeazaTv(self, s):
		"""ZAP1: session `s` belongs to a page that follows the TV: marked at startup (urmeaza_tv True) or its page
		(browser and window) has the long tracking request open now or had it recently (between two requests); for one
		started manually (urmeaza_tv False) only the tracking requested after startup counts."""
		marcat = getattr(s, "urmeaza_tv", None)
		if marcat:
			return True
		cheie = (s.cine, s.fereastra)
		vazut = self._urmaritori_vazuti.get(cheie)
		proaspat = vazut is not None and self._monoton() - vazut <= URMEAZA_S + URMARIRE_PAUZA_S
		if marcat is None:
			return proaspat or any(u.cheie == cheie for u in self._urmaritori)
		# Started without follows=1, but page requested tracking AFTER startup ("Watch live" on the TV channel starts
		# the channel first, then follows the TV); manual choice cleared previous tracking.
		return proaspat and vazut >= (getattr(s, "inceput_mon", 0) or 0)

	def lasaTunerulUrmaritorilor(self, ref, motiv, cod=None):
		"""ZAP1 (AS69, marci70): before tuner allocation for `ref` (zap), sessions of pages that follow the TV and
		are on another transponder stop instantly, even if another tuner is free. The page moves to the new channel after
		zap anyway, so nothing is lost, and their tuner (usually the TV's, A) is free for the new channel; otherwise it
		would end up on another tuner (B), which might not catch the frequency (Vu+ FBC, B linked to A). Transmissions
		on a separately chosen channel remain (yield stops them only without a free tuner). -> how many stopped."""
		tp = transponder(ref)
		if tp is None:
			return 0
		alte = [s for s in self.vii() + self._amanate if transponder(s.ref) not in (None, tp) and self.urmeazaTv(s)]
		for s in alte:
			if s.oprita.is_set():
				self._opresteInregistrarea(s)
			else:
				self._opresteAcum(s, motiv, fortat=True, cod=cod)
		if alte:
			self._dupaSchimbare()
			_jurnal("%d sesiuni care urmeaza televizorul oprite inainte de zap pe %s" % (len(alte), ref))
		return len(alte)

	def _laZap(self, nav, playref, *rest):
		try:
			# DECRYPTION_DEADLINES: since the TV has been on the channel.
			self._zap_tv = (refCurata(_refText(playref)), self._monoton())
		except Exception as e:
			_jurnal("zap, ora: %r" % (e,))
		try:
			self.lasaTunerulUrmaritorilor(_refText(playref),
				_("Transmisia s-a oprit: televizorul a trecut pe un canal de pe altă frecvență."), cod="zap")
		except Exception as e:
			_jurnal("zap, paginile care urmeaza televizorul: %r" % (e,))
		try:
			self.cedeaza(_refText(playref), _("Transmisia s-a oprit: televizorul a trecut pe un canal de pe altă frecvență."),
				cod="zap")
		except Exception as e:
			_jurnal("zap: %r" % (e,))
		if self._urmaritori:
			# Pages following the TV find out after zap (on main thread, when playService returned).
			self.cere(self._anuntaUrmaritorii)
		return playref

	def _laInregistrare(self, nav, ref, *rest):
		simulare = False
		try:
			import sys
			simulare = bool(sys._getframe(1).f_locals.get("simulate", False))
		except Exception:
			simulare = False
		if not simulare:
			try:
				self.cedeaza(_refText(ref), _("Transmisia s-a oprit: a pornit o înregistrare pe altă frecvență."),
					cod="inregistrare")
			except Exception as e:
				_jurnal("inregistrare: %r" % (e,))
		return ref

	def _listeNavigatie(self):
		nav = self._navigatie
		if nav is None:
			try:
				from Navigation import Navigation as nav
			except Exception:
				return ()
		# (list, function, at the beginning): at zap and at recording at the beginning; for alternative groups at the end,
		# after DAB+ / DVB-T2 relays and 8001 streams (order from Navigation.grupFaraTuner)
		return ((getattr(nav, "playServiceExtensions", None), self._laZap, True),
			(getattr(nav, "recordServiceExtensions", None), self._laInregistrare, True),
			(getattr(nav, "grupFaraTuner", None), self._laGrup, False))

	def _puneExtensiile(self):
		if self._extensii:
			return
		for lista, f, la_inceput in self._listeNavigatie():
			if isinstance(lista, list) and f not in lista:
				if la_inceput:
					lista.insert(0, f)
				else:
					lista.append(f)
		self._extensii = True

	def _scoateExtensiile(self):
		if not self._extensii:
			return
		self._extensii = False
		for lista, f, _la_inceput in self._listeNavigatie():
			while isinstance(lista, list) and f in lista:
				lista.remove(f)

	# ------------------------------------------------------------ session thread
	def _firSesiune(self, ses):
		r = ses.r
		client, la_plecare, sincron, rest = None, None, False, b""
		c = campuriRef(ses.ref)
		sid = c[1] if c else None
		if ses.transcodare:
			# encoder makes a new program (different number than the service): RescrierePsi takes the first one from PAT
			sid = RescrierePsi.ORICE_PROGRAM
		pat = RescrierePsi(sid, ses.ac3, ses.pista, ses.extern, ses.wasm, getattr(ses, "h264", True))
		try:
			while True:
				# New browser is taken both before and after wait: data arriving immediately after binding reaches it.
				with ses.lacat:
					nou, ses.client_nou = ses.client_nou, None
				if nou is not None:
					if client is not None:
						self._lasaClientul(ses, client, la_plecare, legat_altul=True)
					client, la_plecare = nou
					sincron, rest = False, b""
					ses.cu_client = True
					# Each bound browser receives PAT and PMT from the start, with the currently chosen track.
					pat = RescrierePsi(sid, ses.ac3, ses.pista, ses.extern, ses.wasm, getattr(ses, "h264", True))
				citite = [r] if client is None else [r, client]
				try:
					gata = select.select(citite, [], [], 0.5)[0]
				except (OSError, ValueError, select.error) as e:
					if getattr(e, "errno", None) == errno.EINTR:
						continue
					break
				with ses.lacat:
					nou, ses.client_nou = ses.client_nou, None
				if nou is not None:
					if client is not None:
						self._lasaClientul(ses, client, la_plecare, legat_altul=True)
					client, la_plecare = nou
					sincron, rest = False, b""
					ses.cu_client = True
					# Each bound browser receives PAT and PMT from the start, with the currently chosen track.
					pat = RescrierePsi(sid, ses.ac3, ses.pista, ses.extern, ses.wasm, getattr(ses, "h264", True))
					gata = [x for x in gata if x == r]
				if client is not None and ses.oprita.is_set():
					# Stopped for page (delayed encrypted stop): browser is kept, pipe is read in void.
					self._lasaClientul(ses, client, la_plecare)
					client, la_plecare = None, None
				if client is not None and client in gata:
					# Socket is non-blocking (Twisted's copied descriptor): EAGAIN does not mean departure.
					try:
						b = os.read(client, 4096)
					except OSError as e:
						b = None if e.errno in (errno.EAGAIN, errno.EINTR) else b""
					if b is None:
						pass
					elif not b:
						self._lasaClientul(ses, client, la_plecare)
						client, la_plecare = None, None
						continue
				if r not in gata:
					continue
				try:
					b = os.read(r, BLOC)
				except OSError as e:
					if e.errno in (errno.EAGAIN, errno.EINTR):
						continue
					break
				if not b:
					break
				ses.ultim_octet_mon = monoton()
				if ses.prim_octet_mon is None:
					ses.prim_octet_mon = ses.ultim_octet_mon
				# Without a bound browser the stream is read in void; as long as decryption (DECRYPTION) is not decided, it is
				# still investigated (PMT and image encryption bits), like an external player waiting to find out when it starts.
				if client is None and ses.decriptare != DECRIPTARE_ASTEAPTA:
					continue
				rest += b
				if not sincron:
					i = _sincron(rest)
					if i < 0:
						rest = rest[-3 * TS:]
						continue
					rest, sincron = rest[i:], True
				k = len(rest) - len(rest) % TS
				if not k:
					continue
				date, rest = rest[:k], rest[k:]
				if date[0] != 0x47:
					rest, sincron = date + rest, False
					continue
				date = pat.filtreaza(date)
				if pat.video and ses.video != pat.video:
					ses.video = pat.video
				if pat.pmt_citit:
					# A new PMT: true stream tracks, for the page (track list and warning from
					# Session.description; image is set before).
					pat.pmt_citit = False
					ses.piste = pat.piste
					ses.pmt_citit = True
				if pat.criptat is not None:
					ses.criptat = pat.criptat
				ses.video_pachete = pat.video_pachete
				if client is None:
					continue
				if not _trimiteTot(client, date):
					self._lasaClientul(ses, client, la_plecare)
					client, la_plecare = None, None
					continue
				ses.octeti += len(date)
		except Exception as e:
			ses.motiv = ses.motiv or (_("Eroare la transmisie: %s") % e)
		finally:
			if client is not None:
				self._lasaClientul(ses, client, la_plecare)
			# under the same lock as attach: after it no connection enters client_nou
			with ses.lacat:
				nou, ses.client_nou = ses.client_nou, None
				ses.fir_gata = True
			if nou is not None:
				_inchideFd(nou[0])
				self.cere(self._cheamaPlecarea, nou[1])
			self._inchideR(ses)
			self.cere(self._sesiuneTerminata, ses)

	def _lasaClientul(self, ses, fd, la_plecare, legat_altul=False):
		"""Session thread: our socket closes; Twisted connection closes on main thread."""
		_inchideFd(fd)
		with ses.lacat:
			asteapta_altul = ses.client_nou is not None
		if not legat_altul and not asteapta_altul:
			ses.cu_client = False
			ses.fara_spectator_din = monoton()
		self.cere(self._cheamaPlecarea, la_plecare)

	@staticmethod
	def _inchideR(ses):
		r, ses.r = ses.r, None
		if r is not None:
			_inchideFd(r)


def _refText(ref):
	if ref is None:
		return ""
	try:
		return ref.toString()
	except AttributeError:
		return str(ref)


def _inchideFd(fd):
	try:
		os.close(fd)
	except (OSError, TypeError):
		pass


def _neblocant(fd):
	import fcntl
	fl = fcntl.fcntl(fd, fcntl.F_GETFL)
	fcntl.fcntl(fd, fcntl.F_SETFL, fl | os.O_NONBLOCK)


def _asteaptaScriere(fd, secunde):
	try:
		return bool(select.select([], [fd], [], secunde)[1])
	except (OSError, ValueError, select.error):
		return False


def _trimiteTot(fd, date):
	"""The socket is non-blocking (Twisted's): writes everything, waiting at most TRIMITERE_S each time."""
	vedere = memoryview(date)
	while len(vedere):
		try:
			n = os.write(fd, vedere)
		except OSError as e:
			if e.errno in (errno.EAGAIN, errno.EINTR):
				if not _asteaptaScriere(fd, TRIMITERE_S):
					return False
				continue
			return False
		vedere = vedere[n:]
	return True


trimiteTot = _trimiteTot


class SectiuniPsi(object):
	"""PSI sections of a PID, collected from TS packets. A section can span multiple packets (PMT with many streams:
	Das Erste HD, 19,2E, has 12 streams, 191 bytes, on two packets), and a packet can have the end of one and
	the beginning of another (pointer field says where the first new section starts; what is before it concludes the
	previous section). put(packet) -> sections finished in this packet, each (bytes, good): good = its CRC32 is good
	(a section identical to the last good one is no longer counted; PSI repeats a few times per second).
	The started section is set aside (`rupte` increments) at broken continuity counter, at a packet with transport
	error, at discontinuity indicator and at a length over SECTIUNE_MAX. A repeated packet (same counter, same
	bytes) is not added a second time; packets without data (only adaptation field) change nothing."""

	SECTIUNE_MAX = 1024          # PSI: section_length at most 1021 (ISO/IEC 13818-1)

	def __init__(self):
		self._buf = None             # section started (bytearray), None = none
		self._cc = None
		self._ultimul = None         # Last packet received (for repeated packets).
		self._buna = None            # Last section with good CRC.
		self.rupte = 0

	def _lasa(self):
		if self._buf is not None:
			self.rupte += 1
			self._buf = None

	def pune(self, pachet):
		rez = []
		if pachet[1] & 0x80:                         # transport_error_indicator
			self._lasa()
			self._cc = self._ultimul = None
			return rez
		afc = (pachet[3] >> 4) & 0x03
		if not afc & 0x01:                           # No data: counter does not increase.
			return rez
		cc = pachet[3] & 0x0F
		inceput = 4
		if afc & 0x02:
			if pachet[4] and pachet[5] & 0x80:       # discontinuity_indicator
				self._lasa()
				self._cc = None
			inceput += 1 + pachet[4]
		if self._cc is not None and cc == self._cc:
			if pachet == self._ultimul:
				return rez                           # repeated packet
			self._lasa()
		elif self._cc is not None and cc != ((self._cc + 1) & 0x0F):
			self._lasa()
		self._cc, self._ultimul = cc, pachet
		if inceput >= TS:
			self._lasa()
			return rez
		corp = pachet[inceput:]
		if not pachet[1] & 0x40:
			if self._buf is not None:
				self._adauga(corp, rez)
			return rez
		pointer = corp[0]
		if 1 + pointer > len(corp):
			self._lasa()
			return rez
		if self._buf is not None:
			self._adauga(corp[1:1 + pointer], rez)
			self._lasa()                             # Unfinished when another starts: broken.
		rest = corp[1 + pointer:]
		while rest and rest[0] != 0xFF:
			self._buf = bytearray()
			rest = self._adauga(rest, rez)
		return rez

	def _adauga(self, octeti, rez):
		"""Add to the started section; when it finishes, it puts it in `rez` and returns what follows it in `octeti`."""
		self._buf += octeti
		if len(self._buf) < 3:
			return b""
		lungime = 3 + (((self._buf[1] & 0x0F) << 8) | self._buf[2])
		if lungime > self.SECTIUNE_MAX:
			self._lasa()
			return b""
		if len(self._buf) < lungime:
			return b""
		s, rest = bytes(self._buf[:lungime]), bytes(self._buf[lungime:])
		self._buf = None
		bun = s == self._buna or crc32Mpeg(s) == 0
		if bun:
			self._buna = s
		rez.append((s, bun))
		return rest


class RescrierePsi(object):
	"""PAT and PMT of the stream to the browser, rewritten for mpegts.js.

	PAT: recording enigma2 copies the entire transponder PAT (all programs), but only the recorded service's PMT; mpegts.js
	chooses the first program from PAT and would wait for a PMT that doesn't come. Each good PAT section is replaced with
	a PAT with a single program, our service, with its PMT PID (a PAT on multiple sections: PMT PID is taken from the
	section that has the service). PMT: mpegts.js takes
	the first audio track from PMT and, as long as it doesn't understand its frames, it doesn't start the image either
	(measured: HE-AAC LATM audio, type 0x11, from 19,2E). Image (H.264, HEVC, MPEG-2) and a single audio track remain,
	in order MP2 / MP3, AAC ADTS, then AC-3 only if the browser plays it (`ac3`; AC-3 DVB, 0x06 with descriptor 0x6A, is
	written as 0x81, the only one mpegts.js recognizes). LATM, E-AC-3, subtitles, teletext and data exit from PMT (their packets
	pass through, mpegts.js does not read them). Without any good track, only the image remains. Only our program's PMT
	(program_number = service): other PMTs on the same PID no longer leave. LONG SECTIONS:
	PAT and PMT are collected on multiple packets (SectiuniPsi: continuity counter, pointer field, section_length,
	CRC32 verified); the rewritten PMT is written on as many packets as needed (usually one) in place of the packet that
	ends the original section, and its other packets no longer leave. As long as there is nothing of ours yet (before
	the first good section, service missing from PAT, external players), packets pass as they come: a broken section does
	not leave the browser without PMT (mpegts.js collects sections itself and leaves the unfinished one when the
	beginning of another comes). Packets of a broken section after we have our PAT / PMT do not leave.
	SELECTED TRACK (tv-osd-overlay): `pista` = PID of the requested audio track from the page; if it is a track
	the browser can play, it remains in the PMT instead of the one above. `piste` = service audio tracks from the last read PMT
	([{"pid", "type", "language", "role", "merge", "selected"}], `rol`: "description" = audio description, "clear" = clear
	speech, "" = normal; see _languageAndRole), for the page; `pmt_citit` = a new PMT was read (the session thread clears it).
	Rewriting is done again for each connected browser (session thread), so a new track means a page reconnection, not a
	PMT change in the middle of the stream. FULL PMT (`intreg`,
	external players like VLC and Kodi): only the PAT is rewritten; the PMT passes unchanged, with all audio tracks, subtitles,
	and teletext (the player chooses by itself and also decodes MPEG-2); tracks are read nonetheless. WASM PLAYER (`wasm`):
	the page decodes the MPEG-2 / MPEG-1 video and MP2 / MP3 and AC-3 audio by itself (FFmpeg decoder
	in WebAssembly, without E-AC-3, AAC and HE-AAC). When the PMT has MPEG-2 / MPEG-1 video, the MP2 / MP3 tracks remain,
	then AC-3 (without `ac3`: the page decodes it); for H.264 / HEVC, the choice is the one above. `video` = video format
	from the PMT ("mpeg2", "mpeg1", "h264", "h265" or ""), for the page (it switches to the wasm player by itself when
	the format was unknown at startup).
	ENCRYPTED: `criptat` = True when from the last video packets (at most CRIPTAT_ESANTION per piece) most
	have the transport_scrambling_control bits set: the channel exits the recording still encrypted (the CAM does not
	decrypt it for transmission), and the browser could not show anything. None = not yet known.
	And with the 0 bits, the image is clear only if its PES starts (packets with payload_unit_start, all from the piece)
	have 00 00 01: from the last PES_FEREASTRA (full window) most are corrupted = True; PES_CLAR_MINIM good in a row and
	none corrupted = False earlier; otherwise None (not yet known). Night test 13-14.10: FRANCE 2, DAZN 2, 13th Street
	exited the recording with 0 bits and corrupted image. Packets with transport_error_indicator are not counted (a
	weak signal does not make an FTA channel encrypted). A decision remains until the next one.
	Until the first PAT, or if the service is not in the PAT, the data passes unchanged. Received data are whole, aligned
	TS packets.
	MISSING PMT (test from 14.10, EBS+HD on 9,0E: PAT says PMT on 0x1B1, but no 0x1B1 packet in the recording; the
	page never knew what to play): as long as we have our PAT and no service PMT, clear PES starts (without encryption
	bits, with 00 00 01) tell what stream is on each PID (_streamType: MPEG-2, H.264, HEVC video by start codes; MPEG, AAC
	ADTS, LATM, AC-3, E-AC-3 audio by frame sync, twice in a row). After PMT_LIPSA_S seconds of stream (by PTS) without
	a PMT, the PMT is created from them (`pmt_facut`) and goes through the same choice as a real one; it starts
	immediately, then after each of our PATs. A real PMT arriving later replaces it. An encrypted stream gives
	nothing (the page then says it did not receive the channel description)."""

	VIDEO = (0x01, 0x02, 0x1B, 0x24)
	VIDEO_FEL = {0x01: "mpeg1", 0x02: "mpeg2", 0x1B: "h264", 0x24: "h265"}
	# HTC0812A: the stream recoded by the board encoder has a different program number than the service: `sid` = ORICE_PROGRAM takes the
	# first program from the first PAT (then it remains that one)
	ORICE_PROGRAM = -1
	MP2 = (0x03, 0x04)
	ADTS = 0x0F
	AC3 = 0x81

	LATM = 0x11
	EAC3 = 0x87
	CRIPTAT_FEREASTRA = 300       # How many image packets are counted (the newest).
	CRIPTAT_MINIM = 100           # Below this many counted packets nothing is said.
	CRIPTAT_ESANTION = 64         # At most this many image packets are scanned in a chunk (encryption bits) for image
	# PES headers (one PES per image: 25-50 per second): full window = 1-2 s; after an encrypted channel, the first 8-20
	# PES packets may still arrive corrupted (night test 13-14.10, section 4), so I do not process the majority.
	PES_FEREASTRA = 50
	# "clear" earlier: this many headers with 00 00 01 and none corrupted (in a corrupted stream, 00 00 01 occurs
	# by chance once every 2^24 headers).
	PES_CLAR_MINIM = 8
	# MISSING PMT (above): how much stream (by PTS) the real PMT is awaited; a PID with video PES (0xE0-0xEF) still
	# unrecognized is awaited until PMT_LIPSA_IMAGINE_S; after PMT_CAUTARI_MAX packets searched without a PMT (an encrypted stream
	# gives no clear PES, so no PTS: ~1 minute of stream at 5 Mbit/s) the search is abandoned, so the session thread does not go
	# through every packet for the life of the session
	PMT_LIPSA_S = 3
	PMT_LIPSA_IMAGINE_S = 6
	PMT_CAUTARI_MAX = 200000

	def __init__(self, sid, ac3=False, pista=None, intreg=False, wasm=False, h264=True):
		self.sid = sid
		self.ac3 = bool(ac3)
		self.pista = pista
		self.intreg = bool(intreg)
		self.wasm = bool(wasm)
		self.h264 = bool(h264)           # False: browser without H.264 in MediaSource (H.264 on wasm player, peWasm)
		self.piste = []
		self.pmt_citit = False
		self.video = ""
		self.pid_video = None
		self.criptat = None
		self.video_pachete = 0           # how many image packets have been scanned (0 = no image yet).
		self._ultimele = collections.deque(maxlen=self.CRIPTAT_FEREASTRA)
		self._pes = collections.deque(maxlen=self.PES_FEREASTRA)   # 1 = corrupted PES header, 0 = with 00 00 01.
		self.pmt_pid = None
		self.pat_original = {}           # section_number -> last PAT section read
		self.pat_sectiune = None         # section_number of the PAT section with our service.
		self.pat_nou = None              # Our PAT (one packet), excluding the continuity counter.
		self.pmt_original = None
		self.pmt_nou = None              # Our PMT: its packets, excluding the continuity counter.
		self.sectiuni = {0: SectiuniPsi()}
		self.cc = {0: 0}
		self.pmt_facut = False           # MISSING PMT: the current PMT is built from streams, not read.
		self._fluxuri = {}               # MISSING PMT: PID -> {"sid", "type", "votes"}.
		self._pts = None                 # MISSING PMT: (first PTS, last PTS) from our PAT onwards.
		self._pcr = None                 # MISSING PMT: first PID seen with PCR.
		self._cautari = 0

	def filtreaza(self, date):
		if self.sid is None:
			return date
		pid_jos = date[2::TS]
		if self.pid_video is not None:
			self._numaraCriptate(date, pid_jos)
		# MISSING PMT: the PMT built now starts before the chunk (its counters before the PATs within it).
		inainte = b""
		if self.pat_nou is not None and self.pmt_original is None and self._cautari < self.PMT_CAUTARI_MAX:
			self._cautaFluxuri(date)
			if self.pmt_facut and self.pmt_nou is not None:
				inainte = self._cuCc(self.pat_nou, 0) + b"".join(self._cuCc(p, self.pmt_pid) for p in self.pmt_nou)
		pozitii = self._pozitii(date, pid_jos)
		if not pozitii:
			return inainte + date
		# first the chunk's PATs: the PMT PID found from them also catches PMT packets preceding them (at the start of a
		# binding, the PMT may arrive before the first PAT); the addition is by PID, so the order between PIDs does not matter.
		inlocuiri = {}
		pmt_inainte = self.pmt_pid
		for i, pid in pozitii:
			if pid == 0:
				inlocuiri[i] = self._pachet(date[i * TS:i * TS + TS], 0)
		if self.pmt_pid != pmt_inainte:
			pozitii = self._pozitii(date, pid_jos)
		for i, pid in pozitii:
			if pid != 0:
				inlocuiri[i] = self._pachet(date[i * TS:i * TS + TS], pid)
		bucati, ultim = [], 0
		for i in sorted(inlocuiri):
			a = i * TS
			bucati.append(date[ultim:a])
			bucati.append(inlocuiri[i])
			ultim = a + TS
		bucati.append(date[ultim:])
		return inainte + b"".join(bucati)

	# ------------------------------------------------------------ MISSING PMT (above)
	@staticmethod
	def _felFlux(sid, date, a, p):
		"""Stream type after the PES header at `p` (packet at `a`): stream type from PMT (0x02, 0x1B, 0x24,
		0x03/0x04, 0x0F, 0x11, 0x81, 0x87), "" for a stream not in the PMT (teletext, subtitles) or None (not
		yet known from this packet). Image: first decisive start code (00 00 01 does not appear inside data
		for MPEG-2 or H.264 / HEVC); audio: first valid frame header in payload."""
		capat = a + TS
		if p + 9 > capat:
			return None
		inceput = p + 9 + date[p + 8]
		if inceput >= capat:
			return None
		if 0xE0 <= sid <= 0xEF:
			i = date.find(b"\x00\x00\x01", inceput, capat - 4)
			while i >= 0:
				c, c2 = date[i + 3], date[i + 4]
				if c in (0xB3, 0xB5, 0xB8):
					return 0x02
				if c in (0x09, 0x27, 0x47, 0x67, 0x28, 0x48, 0x68):
					return 0x1B
				if c in (0x40, 0x42, 0x44, 0x46) and c2 == 0x01:
					return 0x24
				i = date.find(b"\x00\x00\x01", i + 3, capat - 4)
			return None
		if 0xC0 <= sid <= 0xDF:
			i = date.find(b"\xff", inceput, capat - 3)
			while i >= 0:
				b1, b2 = date[i + 1], date[i + 2]
				if b1 & 0xF6 == 0xF0 and (b2 >> 2) & 0x0F < 13:
					return 0x0F                                  # AAC ADTS
				if (b1 & 0xE0 == 0xE0 and (b1 >> 3) & 3 != 1 and (b1 >> 1) & 3 and (b2 >> 4) not in (0, 15)
						and (b2 >> 2) & 3 != 3):
					return 0x03 if (b1 >> 3) & 3 == 3 else 0x04  # MPEG audio (MPEG-1 / MPEG-2)
				i = date.find(b"\xff", i + 1, capat - 3)
			i = date.find(b"\x56", inceput, capat - 2)
			while i >= 0:
				if date[i + 1] & 0xE0 == 0xE0:
					return 0x11                                  # LATM
				i = date.find(b"\x56", i + 1, capat - 2)
			return None
		if sid == 0xBD:
			if 0x10 <= date[inceput] <= 0x1F or date[inceput:inceput + 2] == b"\x20\x00":
				return ""                                        # teletext, DVB subtitles
			i = date.find(b"\x0b\x77", inceput, capat - 6)
			while i >= 0:
				bsid = date[i + 5] >> 3
				if bsid <= 8:
					return 0x81
				if 11 <= bsid <= 16:
					return 0x87
				i = date.find(b"\x0b\x77", i + 1, capat - 6)
			return None
		return ""

	def _cautaFluxuri(self, date):
		"""MISSING PMT: clear PES headers of the chunk (and PCR), then, in time, the PMT built from them."""
		octet1 = date[1::TS]
		self._cautari += len(octet1)            # PMT_CAUTARI_MAX: all searched packets, including the encrypted ones
		for k in range(len(octet1)):
			b1 = octet1[k]
			if b1 & 0x80:
				continue
			a = k * TS
			b3 = date[a + 3]
			if b3 & 0x20 and date[a + 4] and date[a + 5] & 0x10 and self._pcr is None:
				self._pcr = ((b1 & 0x1F) << 8) | date[a + 2]
			if not b1 & 0x40 or b3 & 0xC0 or not b3 & 0x10:
				continue
			pid = ((b1 & 0x1F) << 8) | date[a + 2]
			if pid == 0 or pid == self.pmt_pid or pid == 0x1FFF:
				continue
			p = a + 4 + (1 + date[a + 4] if b3 & 0x20 else 0)
			if p + 14 > a + TS or date[p:p + 3] != b"\x00\x00\x01":
				continue
			sid = date[p + 3]
			if date[p + 7] & 0x80:
				self._notaPts((((date[p + 9] >> 1) & 7) << 30) | (date[p + 10] << 22) | ((date[p + 11] >> 1) << 15) | (
					date[p + 12] << 7) | (date[p + 13] >> 1))
			f = self._fluxuri.get(pid)
			if f is None:
				f = self._fluxuri[pid] = {"sid": sid, "tip": None, "voturi": {}}
			if f["tip"] is not None:
				continue
			tip = self._felFlux(sid, date, a, p)
			if tip is None:
				continue
			f["voturi"][tip] = f["voturi"].get(tip, 0) + 1
			# image: one start code is enough; audio: same type for two PES packets.
			if tip == "" or tip in self.VIDEO or f["voturi"][tip] >= 2:
				f["tip"] = tip
		self._poateFacePmt()

	def _notaPts(self, pts):
		"""How much stream has passed, after PTS: (reference, furthest); a PTS before the reference (B frames, audio behind image) does
		not move anything, a jump of over an hour creates another reference."""
		if self._pts is None:
			self._pts = (pts, pts)
			return
		reper, departe = self._pts
		d = (pts - reper) % (1 << 33)
		if d >= (1 << 32):
			return
		if d > 3600 * 90000:
			self._pts = (pts, pts)
		elif d > (departe - reper) % (1 << 33):
			self._pts = (reper, pts)

	def _poateFacePmt(self):
		if self._pts is None:
			return
		trecut = ((self._pts[1] - self._pts[0]) % (1 << 33)) / 90000.0
		if trecut < self.PMT_LIPSA_S:
			return
		imagine = [p for p, f in self._fluxuri.items() if 0xE0 <= f["sid"] <= 0xEF]
		if any(self._fluxuri[p]["tip"] is None for p in imagine) and trecut < self.PMT_LIPSA_IMAGINE_S:
			return
		alese = sorted((p, f["tip"]) for p, f in self._fluxuri.items() if f["tip"])
		video = [(p, t) for p, t in alese if t in self.VIDEO][:1]
		sunet = [(p, t) for p, t in alese if t not in self.VIDEO]
		if not video and not sunet:
			return
		pcr = self._pcr if self._pcr is not None else (video or sunet)[0][0]
		intrari = b"".join(bytes([t, 0xE0 | (p >> 8), p & 0xFF, 0xF0, 0x00]) for p, t in video + sunet)
		lungime = 9 + len(intrari) + 4
		corp = bytes([0x02, 0xB0 | (lungime >> 8), lungime & 0xFF, (self.sid >> 8) & 0xFF, self.sid & 0xFF, 0xC1, 0x00, 0x00,
			0xE0 | (pcr >> 8), pcr & 0xFF, 0xF0, 0x00]) + intrari
		crc = crc32Mpeg(corp)
		s = corp + bytes([(crc >> 24) & 0xFF, (crc >> 16) & 0xFF, (crc >> 8) & 0xFF, crc & 0xFF])
		self._citestePmt(s)
		if self.intreg:
			self.pmt_nou = self._pacheteDin(self.pmt_pid, corp)
		self.pmt_facut = True
		_jurnal("serviciul %d: PMT-ul lipseste din flux dupa %.1f s, facut din fluxuri: %s" % (self.sid, trecut,
			", ".join("0x%X/0x%02X" % (p, t) for p, t in video + sunet)))

	def _numaraCriptate(self, date, pid_jos):
		jos = self.pid_video & 0xFF
		sus = (self.pid_video >> 8) & 0x1F
		n = 0
		i = pid_jos.find(jos)
		while i >= 0 and n < self.CRIPTAT_ESANTION:
			a = i * TS
			b1 = date[a + 1]
			if (b1 & 0x1F) == sus and not b1 & 0x80:
				self._ultimele.append(1 if (date[a + 3] & 0xC0) else 0)
				n += 1
			i = pid_jos.find(jos, i + 1)
		self.video_pachete += n
		# image PES headers from the whole chunk: second byte = payload_unit_start, no error, PID from above
		# (transport_priority 0 or 1); there are few (one per image), so the search is cheap.
		octet1 = date[1::TS]
		for cap in (0x40 | sus, 0x60 | sus):
			i = octet1.find(cap)
			while i >= 0:
				if pid_jos[i] == jos:
					self._inceputPes(date, i * TS)
				i = octet1.find(cap, i + 1)
		self._hotaraste()

	def _inceputPes(self, date, a):
		"""The packet at `a` starts an image PES: 1 (corrupted: encryption bits set or missing 00 00 01) or 0."""
		b3 = date[a + 3]
		if not b3 & 0x10:
			return                                   # adaptation field only, no payload.
		inceput = 4 + (1 + date[a + 4] if b3 & 0x20 else 0)
		if inceput + 3 > TS:
			return
		self._pes.append(1 if (b3 & 0xC0) or date[a + inceput:a + inceput + 3] != b"\x00\x00\x01" else 0)

	def _hotaraste(self):
		"""ENCRYPTED (above): bits set = True; bits 0 = False only when PES headers also clearly state so."""
		if len(self._ultimele) < self.CRIPTAT_MINIM:
			return
		if sum(self._ultimele) * 2 > len(self._ultimele):
			self.criptat = True
			return
		rele, n = sum(self._pes), len(self._pes)
		if n >= self.PES_FEREASTRA:
			self.criptat = rele * 2 > n
		elif n >= self.PES_CLAR_MINIM and not rele:
			self.criptat = False
		elif not n and len(self._ultimele) >= self.CRIPTAT_FEREASTRA:
			# no PES header in a full bit window (a stream without payload_unit_start per image): bit judgment
			# remains, as before.
			self.criptat = False

	def _pozitii(self, date, pid_jos):
		"""(index, PID) for PAT and PMT packets; first the low byte of the PID, in slices (fast)."""
		pmt = self.pmt_pid
		jos_pmt = pmt & 0xFF if pmt is not None else -1
		rez = []
		for i, v in enumerate(pid_jos):
			if v == 0 or v == jos_pmt:
				pid = ((date[i * TS + 1] & 0x1F) << 8) | v
				if pid == 0 or pid == pmt:
					rez.append((i, pid))
		return rez

	def _pachet(self, pachet, pid):
		"""-> what leaves in place of the packet: our PAT / PMT when the packet finishes a good section, nothing when we
		already have ours (chunks of original sections no longer leave), the packet itself when we have nothing of our own."""
		adunare = self.sectiuni.get(pid)
		if adunare is None:
			adunare = self.sectiuni[pid] = SectiuniPsi()
		iesire = []
		for s, bun in adunare.pune(pachet):
			if not bun or len(s) < 8:
				continue
			if pid == 0:
				if s[0] == 0x00:
					self._citestePat(s)
					if self.pat_nou is not None:
						iesire.append(self._cuCc(self.pat_nou, 0))
						if self.pmt_facut and self.pmt_nou is not None:
							# MISSING PMT: the built PMT leaves after each of our PATs (no other one arrives).
							iesire.extend(self._cuCc(p, self.pmt_pid) for p in self.pmt_nou)
			elif s[0] == 0x02 and ((s[3] << 8) | s[4]) == self.sid:
				self._citestePmt(s)
				if self.pmt_nou is not None:
					iesire.extend(self._cuCc(p, pid) for p in self.pmt_nou)
		if (self.pat_nou if pid == 0 else self.pmt_nou) is None:
			# passes as it comes; our packets after it continue its counter (no break at output).
			self.cc[pid] = ((pachet[3] & 0x0F) + 1) & 0x0F
			return pachet
		return b"".join(iesire)

	def _cuCc(self, pachet, pid):
		cc = self.cc.get(pid, 0)
		self.cc[pid] = (cc + 1) & 0x0F
		return pachet[:3] + bytes([(pachet[3] & 0xF0) | cc]) + pachet[4:]

	@staticmethod
	def _sectiune(pachet, partial=False):
		"""PSI section starting in the packet (after the pointer field), or None if it does not fit entirely (tests
		use it to read the rewritten PAT and PMT). With partial=True: (its start in this packet, True if it is
		complete)."""
		inceput = 4
		if (pachet[3] >> 4) & 0x02:              # adaptation field
			inceput += 1 + pachet[4]
		if inceput >= TS:
			return (None, False) if partial else None
		inceput += 1 + pachet[inceput]           # pointer field
		if inceput + 3 > TS:
			return (None, False) if partial else None
		lungime = ((pachet[inceput + 1] & 0x0F) << 8) | pachet[inceput + 2]
		sectiune = pachet[inceput:inceput + 3 + lungime]
		intreaga = len(sectiune) == 3 + lungime
		if partial:
			return sectiune, intreaga
		return sectiune if intreaga else None

	@staticmethod
	def _pacheteDin(pid, corp):
		"""Section `corp` (without CRC) with its CRC, on how many TS packets it needs: the first with the section start and pointer
		field 0, the rest continuations; the continuity counter is set by _withCc at sending."""
		crc = crc32Mpeg(corp)
		date = bytes(corp) + bytes([(crc >> 24) & 0xFF, (crc >> 16) & 0xFF, (crc >> 8) & 0xFF, crc & 0xFF])
		pachete = []
		while date or not pachete:
			antet = bytes([0x47, (0x00 if pachete else 0x40) | ((pid >> 8) & 0x1F), pid & 0xFF, 0x10])
			if not pachete:
				antet += b"\x00"
			loc = TS - len(antet)
			bucata, date = date[:loc], date[loc:]
			pachete.append(antet + bucata + b"\xff" * (loc - len(bucata)))
		return pachete

	@staticmethod
	def _pachetDin(pid, corp):
		return b"".join(RescrierePsi._pacheteDin(pid, corp))

	def _citestePat(self, s):
		# one PAT over multiple sections (very many programs): the PMT PID comes from the section that has the service; another
		# section without it does not delete our PAT.
		numar = s[6]
		if len(s) < 12 or s == self.pat_original.get(numar):
			return
		self.pat_original[numar] = s
		if self.sid == self.ORICE_PROGRAM:
			for j in range(8, len(s) - 4, 4):
				if (s[j] << 8) | s[j + 1]:
					self.sid = (s[j] << 8) | s[j + 1]
					break
		pmt = None
		for j in range(8, len(s) - 4, 4):
			if ((s[j] << 8) | s[j + 1]) == self.sid:
				pmt = ((s[j + 2] & 0x1F) << 8) | s[j + 3]
				break
		if pmt is None:
			if self.pat_sectiune is None or self.pat_sectiune == numar:
				self.pat_nou, self.pat_sectiune = None, None
			return
		self.pat_sectiune = numar
		if pmt != self.pmt_pid:
			if self.pmt_pid is not None:
				self.sectiuni.pop(self.pmt_pid, None)
			self.pmt_pid, self.pmt_original, self.pmt_nou = pmt, None, None
			# MISSING PMT: different PMT PID = different search.
			self.pmt_facut, self._fluxuri, self._pts, self._pcr, self._cautari = False, {}, None, None, 0
		corp = bytes([0x00, 0xB0, 0x0D]) + s[3:5] + bytes([0xC1 | (s[5] & 0x3E), 0x00, 0x00,
			(self.sid >> 8) & 0xFF, self.sid & 0xFF, 0xE0 | ((pmt >> 8) & 0x1F), pmt & 0xFF])
		self.pat_nou = self._pacheteDin(0, corp)[0]

	def _videoDin(self, s, sfarsit):
		"""Format of the first video stream from the PMT section `s` (entries up to `sfarsit`), or ''."""
		if len(s) < 12:
			return ""
		k = 12 + (((s[10] & 0x0F) << 8) | s[11])
		while k + 5 <= sfarsit:
			if s[k] in self.VIDEO:
				return self.VIDEO_FEL[s[k]]
			k += 5 + (((s[k + 3] & 0x0F) << 8) | s[k + 4])
		return ""

	def _citestePmt(self, s):
		if len(s) < 16 or s == self.pmt_original:
			return
		self.pmt_original = s
		self.pmt_facut = False           # a real PMT replaces the built one (_canMakePmt puts it back).
		info = ((s[10] & 0x0F) << 8) | s[11]
		j, sfarsit = 12 + info, len(s) - 4
		video, audio, piste = [], [], []
		# video (first video stream): for MPEG-2 / MPEG-1 with the wasm player (and for H.264 when the browser does not have it, and
		# the wasm decoder gives: peWasm), the page decodes the audio
		self.video = self._videoDin(s, sfarsit)
		cu_wasm = peWasm(self.video, self.wasm, self.h264)
		aac_wasm = cu_wasm and wasmAre("aac")
		while j + 5 <= sfarsit:
			tip = s[j]
			pid = ((s[j + 1] & 0x1F) << 8) | s[j + 2]
			lung_d = ((s[j + 3] & 0x0F) << 8) | s[j + 4]
			intrare = s[j:j + 5 + lung_d]
			descriptori = s[j + 5:j + 5 + lung_d]
			fel = None
			if tip in self.VIDEO:
				video.append(intrare)
				if self.pid_video is None or len(video) == 1:
					self.pid_video = pid
			elif tip in self.MP2:
				fel = "MP2"
			elif tip == self.ADTS:
				fel = "AAC"
			elif tip == self.AC3 or (tip == 0x06 and _areDescriptor(descriptori, 0x6A)):
				fel, intrare = "AC3", bytes([self.AC3]) + intrare[1:]
			elif tip == self.LATM:
				fel = "HE-AAC"
			elif tip == self.EAC3 or (tip == 0x06 and _areDescriptor(descriptori, 0x7A)):
				fel = "E-AC3"
			if fel is not None:
				if cu_wasm:
					merge = fel in ("MP2", "AC3") or (fel == "AAC" and aac_wasm) or \
						(fel == "HE-AAC" and wasmAre("aac_latm")) or (fel == "E-AC3" and wasmAre("eac3"))
				else:
					merge = fel in ("MP2", "AAC") or (fel == "AC3" and self.ac3)
				limba, rol = _limbaSiRol(descriptori)
				piste.append({"pid": pid, "fel": fel, "limba": limba, "rol": rol, "merge": merge, "aleasa": False})
				if merge:
					audio.append((fel, pid, intrare))
			j += 5 + lung_d
		ales = None
		for fel, pid, intrare in audio:
			if self.pista is not None and pid == self.pista:
				ales = (pid, intrare)
		for dorit in ("MP2", "AAC", "AC3", "HE-AAC", "E-AC3"):
			for fel, pid, intrare in audio:
				if ales is None and fel == dorit:
					ales = (pid, intrare)
		for p in piste:
			p["aleasa"] = ales is not None and p["pid"] == ales[0] and not self.intreg
		self.piste = piste
		self.pmt_citit = True
		if self.intreg:
			return   # external players receive the PMT unchanged (pmt_nou remains None)
		intrari = b"".join(video[:1]) + (ales[1] if ales else b"")
		corp = bytearray(s[:12 + info]) + intrari
		lungime = len(corp) - 3 + 4
		corp[1] = (corp[1] & 0xF0) | ((lungime >> 8) & 0x0F)
		corp[2] = lungime & 0xFF
		self.pmt_nou = self._pacheteDin(self.pmt_pid, bytes(corp))


def _codLimba(octeti):
	try:
		text = bytes(octeti).decode("ascii").strip().lower()
	except UnicodeDecodeError:
		return ""
	return text if len(text) == 3 and text.isalpha() else ""


def _limba(descriptori):
	"""Track language from ISO 639 descriptor (0x0A): three letters ('deu', 'ron'), or ''."""
	k = 0
	while k + 2 <= len(descriptori):
		if descriptori[k] == 0x0A and descriptori[k + 1] >= 3 and k + 5 <= len(descriptori):
			return _codLimba(descriptori[k + 2:k + 5])
		k += 2 + descriptori[k + 1]
	return ""


def _limbaSiRol(descriptori):
	"""(language, role) of an audio track, from its descriptors. Language: from ISO 639 descriptor (0x0A) or, when present,
	from supplementary_audio_descriptor (0x7F with extension 0x06, EN 300 468), which replaces it (Das Erste HD: "mis" and
	"qks" in ISO 639, "deu" in it). Role: "description" = audio description for the visually impaired (editorial_classification
	1, or audio_type 3 in ISO 639), "clear" = clear speech for the hearing impaired (editorial_classification 2, or
	audio_type 2), "" = regular track. supplementary_audio_descriptor, when present, determines the role."""
	limba, rol_iso, rol_sup = _limba(descriptori), "", None
	k = 0
	while k + 2 <= len(descriptori):
		eticheta, lung = descriptori[k], descriptori[k + 1]
		d = descriptori[k + 2:k + 2 + lung]
		if eticheta == 0x0A and len(d) >= 4 and not rol_iso:
			rol_iso = {0x02: "clar", 0x03: "descriere"}.get(d[3], "")
		elif eticheta == 0x7F and len(d) >= 2 and d[0] == 0x06:
			rol_sup = {1: "descriere", 2: "clar"}.get((d[1] >> 2) & 0x1F, "")
			if d[1] & 0x01 and len(d) >= 5:
				limba = _codLimba(d[2:5]) or limba
		k += 2 + lung
	return limba, rol_sup if rol_sup is not None else rol_iso


def _areDescriptor(descriptori, eticheta):
	k = 0
	while k + 2 <= len(descriptori):
		if descriptori[k] == eticheta:
			return True
		k += 2 + descriptori[k + 1]
	return False


def _tabelCrc():
	tabel = []
	for i in range(256):
		crc = i << 24
		for _j in range(8):
			crc = ((crc << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if crc & 0x80000000 else (crc << 1) & 0xFFFFFFFF
		tabel.append(crc)
	return tabel


# Table calculated from the polynomial above; import no longer traverses 2048 Python steps.
_TABEL_CRC = (
	0x00000000, 0x04C11DB7, 0x09823B6E, 0x0D4326D9, 0x130476DC, 0x17C56B6B, 0x1A864DB2, 0x1E475005,
	0x2608EDB8, 0x22C9F00F, 0x2F8AD6D6, 0x2B4BCB61, 0x350C9B64, 0x31CD86D3, 0x3C8EA00A, 0x384FBDBD,
	0x4C11DB70, 0x48D0C6C7, 0x4593E01E, 0x4152FDA9, 0x5F15ADAC, 0x5BD4B01B, 0x569796C2, 0x52568B75,
	0x6A1936C8, 0x6ED82B7F, 0x639B0DA6, 0x675A1011, 0x791D4014, 0x7DDC5DA3, 0x709F7B7A, 0x745E66CD,
	0x9823B6E0, 0x9CE2AB57, 0x91A18D8E, 0x95609039, 0x8B27C03C, 0x8FE6DD8B, 0x82A5FB52, 0x8664E6E5,
	0xBE2B5B58, 0xBAEA46EF, 0xB7A96036, 0xB3687D81, 0xAD2F2D84, 0xA9EE3033, 0xA4AD16EA, 0xA06C0B5D,
	0xD4326D90, 0xD0F37027, 0xDDB056FE, 0xD9714B49, 0xC7361B4C, 0xC3F706FB, 0xCEB42022, 0xCA753D95,
	0xF23A8028, 0xF6FB9D9F, 0xFBB8BB46, 0xFF79A6F1, 0xE13EF6F4, 0xE5FFEB43, 0xE8BCCD9A, 0xEC7DD02D,
	0x34867077, 0x30476DC0, 0x3D044B19, 0x39C556AE, 0x278206AB, 0x23431B1C, 0x2E003DC5, 0x2AC12072,
	0x128E9DCF, 0x164F8078, 0x1B0CA6A1, 0x1FCDBB16, 0x018AEB13, 0x054BF6A4, 0x0808D07D, 0x0CC9CDCA,
	0x7897AB07, 0x7C56B6B0, 0x71159069, 0x75D48DDE, 0x6B93DDDB, 0x6F52C06C, 0x6211E6B5, 0x66D0FB02,
	0x5E9F46BF, 0x5A5E5B08, 0x571D7DD1, 0x53DC6066, 0x4D9B3063, 0x495A2DD4, 0x44190B0D, 0x40D816BA,
	0xACA5C697, 0xA864DB20, 0xA527FDF9, 0xA1E6E04E, 0xBFA1B04B, 0xBB60ADFC, 0xB6238B25, 0xB2E29692,
	0x8AAD2B2F, 0x8E6C3698, 0x832F1041, 0x87EE0DF6, 0x99A95DF3, 0x9D684044, 0x902B669D, 0x94EA7B2A,
	0xE0B41DE7, 0xE4750050, 0xE9362689, 0xEDF73B3E, 0xF3B06B3B, 0xF771768C, 0xFA325055, 0xFEF34DE2,
	0xC6BCF05F, 0xC27DEDE8, 0xCF3ECB31, 0xCBFFD686, 0xD5B88683, 0xD1799B34, 0xDC3ABDED, 0xD8FBA05A,
	0x690CE0EE, 0x6DCDFD59, 0x608EDB80, 0x644FC637, 0x7A089632, 0x7EC98B85, 0x738AAD5C, 0x774BB0EB,
	0x4F040D56, 0x4BC510E1, 0x46863638, 0x42472B8F, 0x5C007B8A, 0x58C1663D, 0x558240E4, 0x51435D53,
	0x251D3B9E, 0x21DC2629, 0x2C9F00F0, 0x285E1D47, 0x36194D42, 0x32D850F5, 0x3F9B762C, 0x3B5A6B9B,
	0x0315D626, 0x07D4CB91, 0x0A97ED48, 0x0E56F0FF, 0x1011A0FA, 0x14D0BD4D, 0x19939B94, 0x1D528623,
	0xF12F560E, 0xF5EE4BB9, 0xF8AD6D60, 0xFC6C70D7, 0xE22B20D2, 0xE6EA3D65, 0xEBA91BBC, 0xEF68060B,
	0xD727BBB6, 0xD3E6A601, 0xDEA580D8, 0xDA649D6F, 0xC423CD6A, 0xC0E2D0DD, 0xCDA1F604, 0xC960EBB3,
	0xBD3E8D7E, 0xB9FF90C9, 0xB4BCB610, 0xB07DABA7, 0xAE3AFBA2, 0xAAFBE615, 0xA7B8C0CC, 0xA379DD7B,
	0x9B3660C6, 0x9FF77D71, 0x92B45BA8, 0x9675461F, 0x8832161A, 0x8CF30BAD, 0x81B02D74, 0x857130C3,
	0x5D8A9099, 0x594B8D2E, 0x5408ABF7, 0x50C9B640, 0x4E8EE645, 0x4A4FFBF2, 0x470CDD2B, 0x43CDC09C,
	0x7B827D21, 0x7F436096, 0x7200464F, 0x76C15BF8, 0x68860BFD, 0x6C47164A, 0x61043093, 0x65C52D24,
	0x119B4BE9, 0x155A565E, 0x18197087, 0x1CD86D30, 0x029F3D35, 0x065E2082, 0x0B1D065B, 0x0FDC1BEC,
	0x3793A651, 0x3352BBE6, 0x3E119D3F, 0x3AD08088, 0x2497D08D, 0x2056CD3A, 0x2D15EBE3, 0x29D4F654,
	0xC5A92679, 0xC1683BCE, 0xCC2B1D17, 0xC8EA00A0, 0xD6AD50A5, 0xD26C4D12, 0xDF2F6BCB, 0xDBEE767C,
	0xE3A1CBC1, 0xE760D676, 0xEA23F0AF, 0xEEE2ED18, 0xF0A5BD1D, 0xF464A0AA, 0xF9278673, 0xFDE69BC4,
	0x89B8FD09, 0x8D79E0BE, 0x803AC667, 0x84FBDBD0, 0x9ABC8BD5, 0x9E7D9662, 0x933EB0BB, 0x97FFAD0C,
	0xAFB010B1, 0xAB710D06, 0xA6322BDF, 0xA2F33668, 0xBCB4666D, 0xB8757BDA, 0xB5365D03, 0xB1F740B4,
)


def crc32Mpeg(date):
	"""CRC-32/MPEG-2 of PSI sections (polynomial 0x04C11DB7, no reflection, initial 0xFFFFFFFF), on table (one step per byte).
	Over an entire section, with its CRC at the tail, it yields 0 when the section is good."""
	crc = 0xFFFFFFFF
	for b in bytearray(date):
		crc = ((crc << 8) & 0xFFFFFFFF) ^ _TABEL_CRC[(crc >> 24) ^ b]
	return crc


# ---------------------------------------------------------------- connections with enigma2 (main thread)

def _stareReceptie(rec):
	"""Frontend data for this session; no shared memo with the TV or other sessions."""
	try:
		fe = rec.frontendInfo() if rec is not None else None
		if fe is None:
			return {}
		d = dict(fe.getFrontendStatus() or {})
		if "tuner_number" not in d:
			try:
				d.update(fe.getFrontendData() or {})
			except Exception:
				pass
		return d
	except Exception:
		return {}



def numeInregistrarilor():
	"""Same program names as in the TV explanation, without reading any file."""
	try:
		import NavigationInstance
		from Components.HdsEcranNegru import _inregistrari
		return _inregistrari(NavigationInstance.instance)
	except Exception:
		return []


def mesajTunerOcupat(ref):
	"""Common analysis and known usages now, without assuming which cable is connected."""
	from Components import HdsEcranNegru as E
	v = diagnosticReceptie(None, ref, 0, eroare=E.E_FARA_TUNER, inregistrari=numeInregistrarilor())
	text = v["text"] if v is not None else _("Tunerul este ocupat.")
	try:
		service = serviciuTv()
		info = service.info() if service else None
		nume = info.getName() if info else None
		if nume:
			text += "\n" + _("Televizorul redă: %s.") % nume
	except Exception:
		pass
	return text


def diagnosticReceptie(rec, ref, secunde, eroare=None, inregistrari=(), stare=None):
	"""Reception verdict, from the same analysis as the TV. No assumption about the card."""
	from Components import HdsEcranNegru as E
	d = _stareReceptie(rec) if stare is None else stare
	if eroare is None:
		try:
			err = rec.getError() if rec is not None else 0
			if isinstance(err, (tuple, list)):
				err = err[-1] if err else 0
			eroare = {-255: E.E_ACORDARE, -256: E.E_CONFIGURARE, -257: E.E_FARA_TUNER}.get(err)
		except Exception:
			pass
	prins = E.semnal_prins(d.get("tuner_locked", -1), d.get("tuner_state"))
	if eroare is None and prins is not False:
		return None
	fel = {"sat": "s", "cablu": "c", "teren": "t"}.get(familie(ref))
	v = E.analizeaza({"fel": fel, "secunde": secunde, "eroare": eroare,
		"lock": d.get("tuner_locked", -1), "stare_tuner": d.get("tuner_state"),
		"inregistrari": list(inregistrari)})
	if v is not None and v["cod"] == E.FARA_SEMNAL:
		n = d.get("tuner_number", -1)
		if isinstance(n, int) and 0 <= n < 26:
			v["text"] = _("Fără semnal pe tunerul %s.") % chr(65 + n) + " " + v["text"]
	return v


class InregistrareInTeava(object):
	"""Recording enigma2 written into a pipe (like Hds/DabT2/server8001.py)."""

	def porneste(self, ses):
		"""-> None if it works, otherwise the reason (human-readable text)."""
		try:
			from enigma import eServiceCenter, eServiceReference
		except ImportError:
			return _("Transmisia merge numai pe receptor.")
		r, w = os.pipe()
		ses.r, ses.w = r, w
		try:
			import fcntl
			fcntl.fcntl(w, F_SETPIPE_SZ, TEAVA_OCTETI)
		except Exception:
			pass
		try:
			rec = eServiceCenter.getInstance().record(eServiceReference(ses.ref))
		except Exception as e:
			return _("Canalul nu se poate porni: %s") % e
		if rec is None:
			return _("Canalul nu se poate porni (nu e în lista receptorului).")
		ses.rec = rec
		cedeazaLaZap(rec)
		# -255: only the .meta file cannot be created next to /proc/self/fd/N; recording is prepared.
		rez = rec.prepare("/proc/self/fd/%d" % w, int(time.time()), -1, -1, "HDSatelit TV", "", "")
		if rez not in (0, -255):
			if rez == -5:            # lib/dvb/dvb.h: errChannelNotInList
				return _("Canalul nu este în lista de servicii a receptorului. Refă lista de canale și încearcă din nou.")
			if rez == -6:            # errAllSourcesBusy
				return mesajTunerOcupat(ses.ref)
			_jurnal("pregatirea inregistrarii refuzata: %d" % rez)
			return _("Canalul nu se poate primi acum. Verifică lista de canale și dacă tunerul este liber.")
		rez = rec.start()
		if rez:
			_jurnal("pornirea inregistrarii refuzata: %d" % rez)
			return _("Canalul nu poate porni acum. Încearcă din nou după eliberarea tunerului.")
		if self.eroare(ses):
			return _("Tunerul nu se poate folosi acum.")
		return None

	def opreste(self, ses):
		rec, ses.rec = ses.rec, None
		if rec is not None:
			try:
				rec.stop()
			except Exception as e:
				_jurnal("oprirea inregistrarii: %r" % (e,))
		w, ses.w = ses.w, None
		if w is not None:
			_inchideFd(w)

	@staticmethod
	def eroare(ses):
		rec = ses.rec
		if rec is None:
			return 0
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


# ------------------------------------------------------------------ Stream Relay (0.7.0, taken from browser 12.11.2026) 0.7.0
# - 0.7.4: TV in browser, "Watch live" and external players took channels from the Stream Relay list
# (Components/HdsStreamRelay.py) from the relay, not from the tuner. From 12.11.2026 they no longer do: adresaReleu always gives None,
# the stream of any channel comes from the tuner through the video stream server, decrypted by the receiver (CSA-ALT / ICAM channels of
# SoftCSA, in the kernel). The relay stopped the Sky channel stream in the browser, even though the TV decrypted them by itself.
# _StreamRelay and FluxReleuInTeava remain: the DAB+ source (FluxDabInTeava) is made from them.

FISIER_RELEU = "/etc/enigma2/whitelist_streamrelay"
TERMEN_RELEU_S = 0.5              # link with the relay (on receiver or home network: response comes instantly).
CITIRE_RELEU_S = 1.0              # thread recv: at most this much, so that stopping is visible quickly.
ANTET_RELEU_MAX = 16384
TEXT_RELEU_OPRIT = N_("Stream Relay nu răspunde la %s:%d. Verifică adresa și portul din setările Stream Relay.")


def motivReleuOprit(gazda, port, H=None):
	"""Text for the relay that does not respond, the same as on the TV (HdsStreamRelay.motivReleu: no module selected, selected
	module off, module without relay on port, otherwise address and port). It is called only for a channel from the list, so
	when the list module is already loaded; if it cannot be loaded, the text with the address and port."""
	try:
		from Components import HdsStreamRelay as SR
		return SR.motivReleu(gazda, port, H)
	except Exception as e:
		_jurnal("Stream Relay: %r" % (e,))
		return _(TEXT_RELEU_OPRIT) % (gazda, port)


def adresaReleu(ref, fisier=FISIER_RELEU):
	"""Always None (12.11.2026): the browser no longer takes any channel from Stream Relay, neither from the user's list, nor added
	by itself. The stream comes from the tuner through the video stream server, decrypted by the receiver (CSA-ALT / ICAM channels
	of SoftCSA, in the kernel, lib/service/servicedvbrecord.cpp softCsaRecord). The relay stopped the Sky channel stream in the
	browser (relay stop message), even though the TV decrypted them by itself. The function remains for old calls;
	the relay source (FluxReleuInTeava) remains the base of the DAB+ source (FluxDabInTeava)."""
	return None


def releuAsculta(adresa, termen=TERMEN_RELEU_S):
	"""True if the relay (host, port, ...) is receiving links now."""
	s = None
	try:
		import socket
		s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
		s.settimeout(termen)
		s.connect((adresa[0], adresa[1]))
		return True
	except Exception:
		return False
	finally:
		if s is not None:
			s.close()


class _FluxReleu(object):
	"""Recording location for a session via relay (ses.rec): thread that requests the relay channel and moves the response to
	the write end of the pipe. stop() and getError() as for an enigma2 recording. The write end is closed by whoever finishes
	last: the thread (if it was still writing at stop) or the main thread (after the thread has ended)."""

	def __init__(self, sock, w, gazda, cale, port=None, abonament=None, termen_antet=None, antete=""):
		self.sock, self.w, self.gazda, self.cale = sock, w, gazda, cale
		self.port, self.abonament = port, abonament
		self.antete = antete             # extra header lines ("Name: value\r\n"), for example Authorization while
		# waiting for the response header (transtreamproxy sends it only after the agreement and encoder: TERMEN_ANTET_TRANSCODARE_S)
		self.termen_antet = termen_antet or CITIRE_RELEU_S * 3
		self.eroare = 0
		self.oprit = False
		self.octeti = 0
		self._lacat = threading.Lock()
		self._iesit = False
		self._inchide_w = False
		self.fir = threading.Thread(target=self._muta, name="hdstv-releu")
		self.fir.daemon = True

	def start(self):
		self.fir.start()
		return 0

	def stop(self):
		with self._lacat:
			self.oprit = True
		import socket
		try:
			self.sock.shutdown(socket.SHUT_RDWR)
		except Exception:
			pass
		try:
			self.sock.close()
		except Exception:
			pass

	def getError(self):
		if self.abonament is not None and self.abonament['oprit'].is_set() and not self.oprit:
			return -1
		return self.eroare

	def predaScrierea(self, asteapta_s=0):
		"""After stop(), from the main thread: True if the thread has ended and the write end can be closed now; otherwise
		the thread closes it upon exit."""
		if self.fir.ident is None:
			return True
		self.fir.join(asteapta_s)
		with self._lacat:
			if self._iesit:
				return True
			self._inchide_w = True
			return False

	def _scrie(self, date):
		vedere = memoryview(date)
		while len(vedere):
			if self.oprit:
				return False
			try:
				n = os.write(self.w, vedere)
			except OSError as e:
				if e.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
					select.select([], [self.w], [], 0.2)
					continue
				raise
			vedere = vedere[n:]
			if n == 0:
				raise IOError("teava releului nu mai primeste date")
		self.octeti += len(date)
		return True

	def _copiaFlux(self):
		"""Local socket to pipe, without Python copying when the kernel allows."""
		import socket
		splice = getattr(os, "splice", None)
		vedere = None
		while not self.oprit:
			if splice is not None:
				try:
					if not select.select([self.sock], [], [], 0.2)[0]:
						continue
					if not select.select([], [self.w], [], 0.2)[1]:
						continue
					n = splice(self.sock.fileno(), self.w, BLOC,
						flags=getattr(os, "SPLICE_F_NONBLOCK", 2))
					if n == 0:
						raise IOError("releul a inchis fluxul")
					self.octeti += n
					continue
				except OSError as e:
					if self.oprit:
						return
					if e.errno in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EINTR):
						continue
					if e.errno not in (errno.EINVAL, errno.ENOSYS, errno.EOPNOTSUPP, errno.EXDEV):
						raise
					# A refusal consumes no bytes. Reverts to normal reading only once.
					splice = None
			if vedere is None:
				vedere = memoryview(bytearray(BLOC))
			try:
				n = self.sock.recv_into(vedere)
			except socket.timeout:
				continue
			if not n:
				raise IOError("releul a inchis fluxul")
			if not self._scrie(vedere[:n]):
				return

	def _muta(self):
		try:
			if self.abonament is not None:
				termen = monoton() + PREGATIRE_DAB_S
				while not self.abonament['gata'].wait(0.1):
					if self.oprit or self.abonament['oprit'].is_set():
						return
					if monoton() >= termen:
						raise IOError("releul DAB nu a primit date in termen")
			if self.oprit:
				return
			if self.sock is None:
				import socket
				s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
				with self._lacat:
					if self.oprit:
						s.close()
						return
					self.sock = s
				s.settimeout(TERMEN_RELEU_S)
				s.connect((self.gazda, self.port))
			self.sock.settimeout(self.termen_antet)
			cerere = "GET /%s HTTP/1.0\r\nHost: %s\r\nUser-Agent: HDSatelit\r\n%sConnection: close\r\n\r\n" % (
				self.cale, self.gazda, self.antete)
			self.sock.sendall(cerere.encode("ascii"))
			antet = b""
			while b"\r\n\r\n" not in antet:
				date = self.sock.recv(4096)
				if not date:
					raise IOError("releul a inchis legatura inainte de antet")
				antet += date
				if len(antet) > ANTET_RELEU_MAX:
					raise IOError("antetul releului e prea lung")
			cap, rest = antet.split(b"\r\n\r\n", 1)
			stare = cap.split(b"\r\n", 1)[0].split()
			if len(stare) < 2 or stare[1] != b"200":
				raise IOError("releul a raspuns %r" % (cap.split(b"\r\n", 1)[0][:80],))
			self.sock.settimeout(CITIRE_RELEU_S)
			if rest and not self._scrie(rest):
				return
			self._copiaFlux()
		except Exception as e:
			if not self.oprit:
				self.eroare = -1
				_jurnal("Stream Relay %s: %s" % (self.cale, e))
		finally:
			if self.sock is not None:
				try:
					self.sock.close()
				except Exception:
					pass
			with self._lacat:
				self._iesit = True
				inchide = self._inchide_w
			if inchide:
				_inchideFd(self.w)


class FluxReleuInTeava(object):
	"""Source of sessions for a channel in the Stream Relay list (ses.relay = (host, port, key)): relay stream, not tuner."""

	def porneste(self, ses):
		"""-> None if it works, otherwise the reason (human-readable text)."""
		import socket
		gazda, port, cale = ses.releu
		s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
		s.settimeout(TERMEN_RELEU_S)
		try:
			s.connect((gazda, port))
		except Exception as e:
			s.close()
			_jurnal("Stream Relay %s:%d nu raspunde: %r" % (gazda, port, e))
			return motivReleuOprit(gazda, port)
		r, w = os.pipe()
		ses.r, ses.w = r, w
		try:
			import fcntl
			fcntl.fcntl(w, F_SETPIPE_SZ, TEAVA_OCTETI)
		except Exception:
			pass
		ses.rec = _FluxReleu(s, w, gazda, cale)
		ses.rec.start()
		return None

	def opreste(self, ses):
		rec, ses.rec = ses.rec, None
		w, ses.w = ses.w, None
		if rec is not None:
			rec.stop()
			if not rec.predaScrierea():
				return               # write end is closed by the relay thread, upon exit.
		if w is not None:
			_inchideFd(w)

	@staticmethod
	def eroare(ses):
		rec = ses.rec
		return rec.getError() if isinstance(rec, _FluxReleu) else 0


class FluxDabInTeava(FluxReleuInTeava):
	"""Prepares feed in enigma2 loop; HTTP link and copying run only in the source thread."""

	def porneste(self, ses):
		context = contextDab(ses.ref)
		if not context or context.get("eroare"):
			return (context or {}).get("eroare") or _("Postul DAB+ nu se poate porni.")
		c = context["controlor"]
		try:
			abonament, eroare = c.pregateste_web(context["feed"], context["tp"], ses.ref)
			if eroare:
				return eroare
			ses.dab_controlor, ses.dab_abonament = c, abonament
			r, w = os.pipe()
			ses.r, ses.w = r, w
			_neblocant(w)
			cale = ses.ref.split(":", 10)[10].split("/dab/", 1)[1]
			ses.rec = _FluxReleu(None, w, "127.0.0.1", "dab/" + cale, port=8898, abonament=abonament)
			ses.rec.start()
			return None
		except Exception:
			self.opreste(ses)
			return _("Postul DAB+ nu se poate porni.")

	def opreste(self, ses):
		super(FluxDabInTeava, self).opreste(ses)
		c, ses.dab_controlor = ses.dab_controlor, None
		abonament, ses.dab_abonament = ses.dab_abonament, None
		if c is not None and abonament is not None:
			c.elibereaza_web(abonament)


# ------------------------------------------------------------------ TRANSCODING FOR BROWSER (HTC0812A, 08.12.2026) An HEVC
# channel (4K) in a browser without an HEVC decoder (Chrome without a video card that decodes it, Edge without HEVC Video
# Extensions): on Broadcom receivers with an encoder, the session stream comes recoded in H.264 + AAC by the board, as the
# other Enigma2 images give it to phones: transtreamproxy (vuplus-transtreamproxy / gb-transtreamproxy, GPL-3, in the image
# on Vu+ ARM with encoder from TRC, 15.11.2026) on the hds-transcodare service port (8002, /etc/hds-transcodare.conf). transtreamproxy
# requests the channel from /web/stream (flux_transcodare_web.py, which also holds the tuner tuning), writes it to /dev/bcm_enc0
# and returns the recoded TS; encoder settings are the /proc/stb/encoder/0 nodes (like TransCodingSetup): 2,5 Mbit/s, 720p, H.264
# + AAC. Any failure (service stopped, encoder busy) leads the page to the panel with the VLC button. Dreambox DM900 / DM920
# (DMS0812A, 08.12.2026): the /dev/venc0 + /dev/aenc0 encoder does not receive TS, it encodes what comes out of a decoder; there
# the 8002 port is held by hds-recodor-dm (our program, GPLv2, from the image layer, instead of transtreamproxy), with
# the same GET /<ref> request and the same response (TS H.264 + AAC, 720p, 2,5 Mbit/s, one slot on the board, same address takes
# the place), so the source below does not know the difference; /proc/stb/encoder settings do not exist there (reglajeTranscodare
# writes nothing), the program sets the encoder ones. HiSilicon (SF8008, Amiko,
# Uclan, GigaBlue Trio, Zgemma H9) also have an encoder (/dev/encoder0, "xtrend" interface), but with us nothing comes
# out of it: it requests audio on the encoder decoder (C++, servicedvb.cpp / decoder.cpp) and memory (test HTC0812A
# on SF8008: without audio not a single byte; with audio turned on by hand, enigma2 stopped by the kernel through lack of
# memory). That is why transcodareBrowser() does not give them as receivers with an encoder.
CODOR_BCM = "/dev/bcm_enc0"
TRANSTREAMPROXY = "/usr/bin/transtreamproxy"
CODOR_DM = "/dev/venc0"                    # DMS0812A: Dreambox DM900 / DM920 encoder
RECODOR_DM = "/usr/bin/hds-recodor-dm"
CONF_TRANSCODARE = "/etc/hds-transcodare.conf"
PROC_CODOR_0 = "/proc/stb/encoder/0"
TRANSCODARE_REGLAJE = (("bitrate", "2500000"), ("display_format", "720p"), ("video_codec", "h264"), ("audio_codec", "aac"))
TEXT_TRANSCODARE = N_("Acest browser nu poate reda imaginea HEVC a canalului, așa că receptorul o recodează pentru el în H.264 (720p).")
TEXT_TRANSCODARE_OPRITA = N_("Recodarea canalului pe receptor s-a oprit (codorul e ocupat sau nu răspunde).")
# transtreamproxy responds only after the tuner tuning (/web/stream, up to ~3 s) and the encoder (two attempts at 3 s) are
# ready; FARA_DATE_S of the manager remains the stream guard after that
TERMEN_ANTET_TRANSCODARE_S = 12
TEXT_TRANSCODARE_NU = N_("Recodarea canalului nu pornește acum pe receptor.")


def portTranscodare(conf=CONF_TRANSCODARE):
	"""Port of the hds-transcodare service: first field of the first non-comment line from conf; None without it."""
	try:
		with open(conf) as f:
			for rand in f:
				rand = rand.strip()
				if rand and not rand.startswith("#"):
					port = rand.split()[0]
					return int(port) if port.isdigit() and 0 < int(port) < 65536 else None
	except (IOError, OSError):
		pass
	return None


def transcodareBrowser(dev=CODOR_BCM, proxy=TRANSTREAMPROXY, conf=CONF_TRANSCODARE, dev_dm=CODOR_DM, recodor_dm=RECODOR_DM):
	"""Port on which the receiver re-encodes a channel to H.264 for the browser (transtreamproxy on a Broadcom with
	encoder, or hds-recodor-dm on Dreambox DM900 / DM920), or None (no encoder, no program using it, or no hds-transcodare
	service)."""
	bcm = os.path.exists(dev) and os.access(proxy, os.X_OK)
	dream = os.path.exists(dev_dm) and os.access(recodor_dm, os.X_OK)
	if not (bcm or dream):
		return None
	return portTranscodare(conf)


def codoareBcm(dev=os.path.dirname(CODOR_BCM)):
	"""How many Broadcom encoders the board has (/dev/bcm_enc0, /dev/bcm_enc1, ...), at least 1 when /dev/bcm_enc0 exists."""
	try:
		n = len([x for x in os.listdir(dev) if x.startswith("bcm_enc") and x[7:].isdigit()])
	except OSError:
		n = 0
	return max(1, n)


def antetAutorizare():
	"""Authorization for /web/stream, passed on by transtreamproxy: with the interface password set at home, the gate
	(aplicatii_web._gate) requests the password; we send the one for the receiver's applications (aplicatii_web.password), which
	the gate receives. Without the password set, the header changes nothing. '' when it cannot be found."""
	try:
		from Plugins.Extensions.HdsWebControl import aplicatii_web
		p = aplicatii_web.parola(creeaza=True)
	except Exception as e:
		_jurnal("transcodarea: parola pentru aplicatii: %r" % (e,))
		return ""
	if not p:
		return ""
	import base64
	return "Authorization: Basic %s\r\n" % base64.b64encode(("root:%s" % p).encode("utf-8")).decode("ascii")


def citesteReglaje(proc=PROC_CODOR_0, reglaje=TRANSCODARE_REGLAJE):
	"""{node: current value} for settings nodes (and enable), to be restored after the session."""
	vechi = {}
	for nod, _v in (("enable", ""),) + tuple(reglaje):
		cale = os.path.join(proc, nod) if nod != "enable" else os.path.join(os.path.dirname(proc), "enable")
		try:
			with open(cale) as f:
				vechi[nod] = f.read().strip()
		except (IOError, OSError):
			pass
	return vechi


def reglajeTranscodare(proc=PROC_CODOR_0, reglaje=TRANSCODARE_REGLAJE):
	"""Encoder settings for the browser (like the TransCodingSetup plugin): only the nodes that exist and only the values
	that their list of choices has (<node>_choices, when it exists); `enable`, when it exists, on enable. -> {node: value}
	written. `reglaje` can also be {node: value} (putting back, citesteReglaje)."""
	scrise = {}
	reglaje = tuple(reglaje.items()) if isinstance(reglaje, dict) else tuple(reglaje)
	if not any(n == "enable" for n, _v in reglaje):
		reglaje = (("enable", "enable"),) + reglaje
	for nod, valoare in reglaje:
		cale = os.path.join(proc, nod) if nod != "enable" else os.path.join(os.path.dirname(proc), "enable")
		if not os.path.exists(cale):
			continue
		alegeri = os.path.join(proc, nod.replace("video_codec", "vcodec").replace("audio_codec", "acodec") + "_choices")
		try:
			if os.path.exists(alegeri):
				with open(alegeri) as f:
					if valoare not in f.read().split():
						continue
			with open(cale, "w") as f:
				f.write(valoare)
			scrise[nod] = valoare
		except (IOError, OSError) as e:
			_jurnal("reglajul codorului %s: %r" % (nod, e))
	return scrise


class TranscodareInTeava(FluxReleuInTeava):
	"""Source of recoded sessions (ses.transcoding = {"port": n}): transtreamproxy stream from the receiver (GET /<ref>), with the
	same thread as the relay (_StreamRelay). The connection is made immediately, so that a stopped service leads the page to the
	VLC panel. SLOTS: transtreamproxy chooses its encoder by client address and stops the old session of the same address (likewise
	hds-recodor-dm on Dreambox, with a single encoder: /dev/bcm_enc* does not exist there, so codoareBcm() gives 1), so
	each recoded session connects from a different local address (127.0.0.11, .12, ...), one per encoder (codoareBcm); without
	a free slot, the startup responds immediately (VLC panel). The slot's encoder settings are put back on stop. CHANNEL
	CHANGE: on the same transponder, the manager starts the new session before stopping the old one; the new session of the same
	browser (or player) takes the place of the old one (transtreamproxy stops the old stream of the address by itself), with the
	settings from before the first, so that stopping the old one does not put them back over the new one."""

	_locuri = {}                         # local address -> session holding it (main thread).

	@classmethod
	def _alegeLoc(cls, ses):
		for i in range(codoareBcm()):
			adresa = "127.0.0.%d" % (11 + i)
			if adresa not in cls._locuri:
				cls._locuri[adresa] = ses
				return i, adresa, None
		for i in range(codoareBcm()):
			adresa = "127.0.0.%d" % (11 + i)
			vechi = cls._locuri.get(adresa)
			if vechi is not None and vechi is not ses and ses.cine and vechi.cine == ses.cine:
				cls._locuri[adresa] = ses
				reglaje = (vechi.transcodare or {}).pop("reglaje_vechi", None)
				if reglaje is not None:
					ses.transcodare["reglaje_vechi"] = reglaje
				_jurnal("transcodarea: sesiunea %s preia locul %s al sesiunii %s" % (ses.id, adresa, vechi.id))
				return i, adresa, vechi
		return None, None, None

	@classmethod
	def _lasaLoc(cls, ses):
		for adresa, cine in list(cls._locuri.items()):
			if cine is ses:
				del cls._locuri[adresa]

	def porneste(self, ses):
		"""-> None if it works, otherwise the reason (human-readable text)."""
		import socket
		port = int(ses.transcodare["port"])
		i, adresa, preluat = self._alegeLoc(ses)
		if adresa is None:
			_jurnal("transcodarea: toate codoarele sunt folosite de alte transmisii din browser")
			return _(TEXT_TRANSCODARE_NU)
		proc = os.path.join(os.path.dirname(PROC_CODOR_0), str(i))
		if "reglaje_vechi" not in ses.transcodare:
			ses.transcodare["reglaje_vechi"] = (proc, citesteReglaje(proc))
		reglajeTranscodare(proc)
		s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
		s.settimeout(TERMEN_RELEU_S)
		try:
			s.bind((adresa, 0))
			s.connect(("127.0.0.1", port))
		except Exception as e:
			s.close()
			_jurnal("transcodarea: portul %d nu raspunde (de pe %s): %r" % (port, adresa, e))
			if preluat is not None:
				# slot (and previous settings) return to the old session, which continues.
				self._locuri[adresa] = preluat
				reglaje = ses.transcodare.pop("reglaje_vechi", None)
				if reglaje is not None and preluat.transcodare is not None:
					preluat.transcodare["reglaje_vechi"] = reglaje
			else:
				self._puneLaLoc(ses)
			return _(TEXT_TRANSCODARE_NU)
		r, w = os.pipe()
		ses.r, ses.w = r, w
		try:
			import fcntl
			fcntl.fcntl(w, F_SETPIPE_SZ, TEAVA_OCTETI)
		except Exception:
			pass
		ses.rec = _FluxReleu(s, w, "127.0.0.1", refCurata(ses.ref) or ses.ref, port,
			termen_antet=TERMEN_ANTET_TRANSCODARE_S, antete=antetAutorizare())
		ses.rec.start()
		return None

	def _puneLaLoc(self, ses):
		proc, vechi = (ses.transcodare or {}).pop("reglaje_vechi", (None, None))
		if proc and vechi:
			reglajeTranscodare(proc, vechi)
		self._lasaLoc(ses)

	def opreste(self, ses):
		super(TranscodareInTeava, self).opreste(ses)
		self._puneLaLoc(ses)


class InregistrareSauReleu(object):
	"""Default manager source: relay for Stream Relay channel sessions (ses.relay), re-encoded stream for
	sessions with ses.transcoding (HTC0812A), otherwise recording in pipe, as before."""

	def __init__(self, inregistrare=None, releu=None, dab=None, transcodare=None):
		self.inregistrare = inregistrare or InregistrareInTeava()
		self.releu = releu or FluxReleuInTeava()
		self.dab = dab or FluxDabInTeava()
		self.transcodare = transcodare or TranscodareInTeava()

	def _pentru(self, ses):
		if getattr(ses, "transcodare", None):
			return self.transcodare
		if referintaDab(ses.ref):
			return self.dab
		return self.releu if getattr(ses, "releu", None) else self.inregistrare

	def porneste(self, ses):
		return self._pentru(ses).porneste(ses)

	def opreste(self, ses):
		return self._pentru(ses).opreste(ses)

	def eroare(self, ses):
		return self._pentru(ses).eroare(ses)

	def textEroare(self, ses):
		"""Stop text on source error: DAB+ source for DAB+ stations, re-encoding for re-encoded sessions,
		otherwise None (tuner text)."""
		if getattr(ses, "transcodare", None):
			return _(TEXT_TRANSCODARE_OPRITA)
		if referintaDab(ses.ref):
			abonament = getattr(ses, "dab_abonament", None) or {}
			if abonament.get("mesaj"):
				return _(abonament["mesaj"])
			return _("Redarea DAB+ s-a oprit. Verifică semnalul purtătorului și dacă tunerul este liber.")
		v = diagnosticReceptie(ses.rec, ses.ref, max(0, monoton() - ses.inceput_mon),
			inregistrari=numeInregistrarilor())
		return v["text"] if v is not None else None


def folosiriCanalelor():
	"""Tuner channels currently occupied, with their usages (eDVBResourceManager.getChannelUseCounts, lib/dvb/hdscedare.h):
	[{"tsid", "onid", "ns" (hex), "usages", "yieldable" (of recordings that yield on zap), "cache"}]. A
	PMT handler holds 2 usages (its own and SDT scan), manager cache another 1. None without kernel providing
	them (other enigma2, PC tests)."""
	try:
		from enigma import eDVBResourceManager
		citire = getattr(eDVBResourceManager.getInstance(), "getChannelUseCounts", None)
		if citire is None:
			return None
		return [{"tsid": "%X" % c[0], "onid": "%X" % c[1], "ns": "%X" % c[2], "folosiri": int(c[3]),
			"cedabile": int(c[4]), "cache": bool(c[5])} for c in citire()]
	except Exception:
		return None


def cedeazaLaZap(rec):
	"""Marks recording `rec` as one that yields to zap (iRecordableService.setYieldsToZap, lib/dvb/hdscedare.h),
	before prepare: channel list then counts its tuner as free for the TV. Only for those that actually stop
	before a zap needing a tuner (here: yields / _onZap; server8001: relay zap extension). With an enigma2
	lacking the function, it does nothing (list remains as before). -> True if set."""
	pune = getattr(rec, "setYieldsToZap", None)
	if pune is None:
		return False
	try:
		return pune(True) == 0
	except Exception as e:
		_jurnal("cedarea la zap: %r" % (e,))
		return False


def doarFrecventaTv():
	"""True when the receiver has a motorized antenna on a satellite tuner or a single satellite tuner: then transmission
	takes only channels from the TV transponder. If it cannot be determined, True (safest guard)."""
	try:
		from Components import HdsMotorTuner, HdsLnb
		if HdsMotorTuner.tunereCuMotor():
			return True
		return len(HdsLnb.tunereSatelit()) <= 1
	except Exception as e:
		_jurnal("motorul si tunerele nu se pot citi (%r): numai frecventa televizorului" % (e,))
		return True


def cuMotor():
	"""True when a satellite tuner has a motorized antenna (USALS / DiSEqC 1.2). If it cannot be determined, True
	(safest guard: in standby, the previous channel frequency rule remains)."""
	try:
		from Components import HdsMotorTuner
		return bool(HdsMotorTuner.tunereCuMotor())
	except Exception as e:
		_jurnal("motorul nu se poate citi (%r): in standby numai frecventa canalului de dinainte" % (e,))
		return True


def tunerLiber(ref, ignora=None):
	"""enigma2 can start `ref` now without stopping anything (tuner manager, canAllocateChannel); the `ignora`
	channel (the session it replaces) is counted as free."""
	try:
		from enigma import eServiceCenter, eServiceReference
		sref = eServiceReference(ref)
		info = eServiceCenter.getInstance().info(sref)
		return bool(info and info.isPlayable(sref, eServiceReference(ignora) if ignora else eServiceReference()))
	except Exception as e:
		_jurnal("verificarea tunerului: %r" % (e,))
		return False


def refTv():
	"""Channel on TV (text) or, in standby, the previous channel; None if unknown."""
	try:
		import NavigationInstance
		nav = NavigationInstance.instance
		ref = nav.getCurrentlyPlayingServiceReference() if nav is not None else None
		if ref is None:
			from Screens import Standby
			if Standby.inStandby is not None:
				ref = getattr(Standby.inStandby, "prev_running_service", None)
		text = _refText(ref)
		return text or None
	except Exception:
		return None


def serviciuTv():
	try:
		import NavigationInstance
		return NavigationInstance.instance.getCurrentService()
	except Exception:
		return None


def inStandby():
	try:
		from Screens import Standby
		return Standby.inStandby is not None
	except Exception:
		return False


def memorieDriver():
	"""Driver vmalloc memory, from Hds/DabT2/sesiuni8001.py (same thresholds as DAB+ / DVB-T2 relays)."""
	from Hds.DabT2 import sesiuni8001 as S
	st = S.stare()
	v = st.get("vmalloc") or {}
	liber, gol = v.get("liber_kb"), v.get("gol_max_kb")
	ramase = None
	# free vmalloc and the large gap only where the video decoder takes memory from vmalloc (HiSilicon, sesiuni8001.hisilicon)
	if liber is not None and st.get("paza_liber", True):
		ramase = max(0, (liber - S.PRAG_LIBER_KB) // ZONA_KB)
		# gap 0 = hidden addresses (kptr_restrict, some kernels): unknown, not "full".
		if gol and gol < PRAG_GOL_KB + ZONA_KB:
			ramase = 0
	if st.get("scurse") is not None:
		pana_la_prag = max(0, S.PRAG_SESIUNI - int(st["scurse"]))
		ramase = pana_la_prag if ramase is None else min(ramase, pana_la_prag)
	return {"liber_kb": liber, "gol_max_kb": gol, "zone": v.get("zone"), "scurse": st.get("scurse"),
		"ramase": ramase, "trebuie_repornit": bool(st.get("trebuie_repornit")), "motiv": st.get("motiv", "")}


def contorSesiuni():
	try:
		from Hds.DabT2 import sesiuni8001 as S
		S.noteaza("tv-browser")
	except Exception as e:
		_jurnal("contorul sesiunilor: %r" % (e,))


_MANAGER = []


def manager():
	if not _MANAGER:
		_MANAGER.append(Manager())
	return _MANAGER[0]


def lasaTunerulPlecatilor(ref, liber=None):
	"""For Hds/DabT2/server8001.py (main thread), before a 8001 recording: the sessions of the departed external players
	no longer hold the tuner that `ref` needs (Manager.lasaTunerulPlecatilor). Without a manager (transmission unused
	from startup) it does nothing. -> how many stopped. Do not discard."""
	if not _MANAGER:
		return 0
	try:
		return _MANAGER[0].lasaTunerulPlecatilor(refCurata(ref) or ref, None, liber)
	except Exception as e:
		_jurnal("tunerul playerelor plecate: %r" % (e,))
		return 0
