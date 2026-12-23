# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsStreamRelay.py: Stream Relay (0.7.0). FROM 12.11.2026 ONLY ON REQUEST AND ONLY ON TV: the receiver decrypts all
# channels itself (the CSA-ALT / ICAM ones with SoftCSA, Components/HdsSoftCsa.py), on TV and in the stream to the
# browser and external players; auto-switching is off by default, and the browser and stream server no longer send any
# channel to the relay. The user's list (below) remains and is respected on TV (ICAM ones still direct, with SoftCSA ready).
#
# Channels chosen by the user are played through the stream relay: a
# service on the receiver that requests the channel from the image's stream server (Hds/DabT2/server8001.py, 127.0.0.1:8001),
# decodes it and passes it on to its port (17999 by default). The TV then plays the relay stream, as a channel (source
# eHdsFluxHttp of the DVB service, lib/service/hdsfluxhttp.h), with its teletext, subtitles and tracks.
#
# LIST: FILE (/etc/enigma2/whitelist_streamrelay, the usual name, which is also read by plugins and web interfaces
# written for other images), one channel at a time, reference without name and without path (1:0:19:283D:3FB:1:C00000:0:0:0:).
# Only DVB channels enter (type 1, no path, no folder and no marker). The file is read at the first request and again
# when it changes (size, mtime, inode), written in one go (temporary + fsync + rename). A file that cannot be read
# (error other than its absence) is never overwritten: the list remains the one in memory, read-only. It is added
# and removed from the channel list menu (Add to Stream Relay / Remove from Stream Relay,
# Screens/ChannelSelection.py) and from the channel list in web (canale_web.py, button next to the star).
#
# SETTINGS (config.misc.acces_streamrelay_*, Components/UsageConfig.py; Menu > Conditional Access > Stream Relay, in web
# /settings?id=hds_stream_relay): relay address (only the host is taken from it), port (17999) and delay when switching from
# one channel via relay to another (ms). The image stream server listens only on 127.0.0.1, so the relay must run on the
# receiver: an external address (another device on the network) is not used, the channel starts directly (a row in the
# log). Exception (0.7.0): with the setting "Streams for other devices on the home network"
# (config.misc.hds_fluxuri_retea_acasa) turned on, the stream server also receives private addresses, so a relay from
# another device on the home network (private address, releuInRetea) is also used.
#
# IN BROWSER (TV in browser, "Watch live", external players VLC / Kodi): from 12.11.2026 the stream always comes from the tuner,
# decrypted by the receiver (Components/HdsTransmisie.adresaReleu gives None); until then, channels in the list came from the relay.
#
# ZAP (zero cost without list and without auto-switching): link to Navigation.playServiceExtensions is set only while the
# list has channels or auto-switching (below) is on (at boot: mytest.py, only if the file exists or the setting is on;
# when changing the setting: notifier from Components/UsageConfig.py). NVC0812A: also when the binary knows SoftCSA
# (mytest.py, legaZap), for switching without SoftCSA below; with SoftCSA ready, the zap then costs two state reads
# from the kernel and a stat of the list, nothing else (lamedb no). For a channel in the list:
#  - if nothing is listening at the relay address (relay off), the channel starts directly, as without Stream Relay, and the
#    reason appears on the TV (motivReleu, below);
#  - otherwise the player receives the relay reference (the same, with namespace + 1, as the stream server, to which the relay requests
#    the actual channel, so it doesn't treat the playback as the same service; path http://<host>:<port>/<reference>), while
#    the reference in navigation remains that of the channel: the bar, guide, logo, and channel list see the regular channel;
#  - from one channel via relay to another, the player starts after the delay in settings (the relay releases the old channel).
# ALTERNATIVE GROUPS (0.7.7): along with laZap, laGrup is set in Navigation.grupFaraTuner; when none of the alternatives
# has a tuner, the TV relay's 8001 session stops immediately, as when leaving for another transponder (Releu._peGrup). The
# stream server
# (Hds/DabT2/server8001.py) gives anyone, including the relay, the stream registered to the access module as any stream, decrypted
# by the receiver where it can (12.11.2026; until then a relay on the network received the encrypted stream, with ECM PIDs).
#
# AUTO-SWITCHING (0.7.4, request from the forum, subject 1025: Sky Deutschland channels with ICAM, CAID 098C / 098D, are
# decoded only via relay, and the user put them in the list one by one). Setting config.misc.hds_streamrelay_icam (Not factory
# default from 12.11.2026; Menu > Conditional Access > Stream Relay, in web /settings?id=hds_stream_relay) and its systems,
# config.misc.hds_streamrelay_icam_caid ("098C,098D"; empty or wrong = factory defaults). A channel outside the list switches
# automatically through the relay when:
#  - lamedb knows its CAIDs (C:xxxx, from scan) and all are from the chosen system family (high byte, 0x09 =
#    Videoguard): via relay from the first zap. lamedb is read once, into a memory set, and again when it changes
#    (checked at most once every VERIFICARE_AUTOMAT_S); at zap, a search in the set;
#  - otherwise at playback: the channel starts directly, and when the PMT shows (sCAIDs, at evUpdatedInfo, at
#    most FEREASTRA_ZAP_S after zap) a chosen CAID and all CAIDs are from the chosen family, the channel is remembered and
#    starts again via relay (from clock, with the relay listening). A "no" response does not end listening: with PIDs
#    remembered, the first evUpdatedInfo comes before the PMT, with CAIDs only from lamedb. (Factory lists and package
#    lists do not have CAIDs for Sky channels; that is why learning at playback is the primary path.)
#  - channels with other systems alongside (simulcrypt: HD+, ORF, Viaccess) do not auto-switch: they can be seen directly
#    (their card, CI), and a channel that can be seen directly is not moved. Their switch after ASTEAPTA_IMAGINE_MS without
#    image is written and tested on PC, but DISABLED (SIMULCRYPT_FARA_IMAGINE) until image signal test on a Vu+ 4K.
# Remembered channels and those removed by the user stay in FISIER_AUTOMAT ("+key" / "-key", short key
# SID:TSID:ONID:NS, without service type); whitelist_streamrelay remains only the user's list (others' plugins read it too).
# Relay not responding: the automatic channel starts directly WITHOUT message (098C / 098D are also on simulcrypt
# channels, where the user without relay should not be bothered). List menu and SR button in web: same two texts; "Remove
# from Stream Relay" on an automatic channel puts it in exceptions, "Add to Stream Relay" removes it from there. Setting
# disabled: everything as before 0.7.4 (list only; automatic file and lamedb are not read). SOFTCSA DENIED
# (NVC0812A, 08.12.2026, AS586 / AS645, Eduard's request from 08.12 07:49): with the setting disabled, auto-switch still works
# as long as SoftCSA is in the binary, but it is not ready yet (kernel state: "receiver" 1, "ready" 0), meaning the started
# module does not give CSA-ALT keys to the receiver (it is not linked on /tmp/.listen.camd.socket with protocol 3 and extended
# words: modules listening on /tmp/camd.socket, like the program brought by activating a subscription plugin). Then an ICAM
# channel placed directly would remain black, and the module's relay (if it responds on the port in settings) decrypts
# it: the channel auto-switches via relay, without any step for the user. With SoftCSA ready (image access modules)
# nothing changes: auto-switch remains disabled as the user chose. Relay not responding: the channel starts directly,
# as before, without message. Only by state, without any module name in the code. The link to zap is therefore set at
# boot and when the binary knows SoftCSA (mytest.py), and the PMT listener only on zap, while switching is on. Relay
# entries made by others (bouquets with http://127.0.0.1:17999/...) are not DVB channels: they remain untouched. In
# negation (setting off): only channels learned during playback pass (PMT with chosen systems), lamedb is not read; after
# starting via relay, if a module links with CSA-ALT keys in TRECERE_TARZIE_S (restarting the image module with its relay
# on), the channel starts once directly. A channel only with 098C/098D that would be seen directly (CI plus module with
# relay, without CSA-ALT keys) is moved as if the setting were on: the image signal is not tested on the receiver (like
# SIMULCRYPT_FARA_IMAGINE), and the user removes it with "Remove from Stream Relay". The settings screen and web show auto-switching only after the setting; channels learned in negation
# appear with their row. User exceptions (Remove from Stream Relay) remain here too.
#
# SOFTCSA (0.7.4, Components/HdsSoftCsa.py): when the kernel can decrypt CSA-ALT itself (libdvbcsa and the access module
# linked with protocol 3, "pmt_mode = 6" and "extended_cw_api = 1"), CSA-ALT channels start directly, not via relay: those
# switched automatically (ICAM) and those in the list that are ICAM (remembered, from lamedb with chosen systems, or seen as
# CSA-ALT by the kernel from boot). A module that responds with protocol 3 does not necessarily give CSA-ALT words, so the
# relay is left aside for good only after words have arrived through the socket (on the channel, or from the module on the
# current link). Until then, the channel starts directly once on the link, as a test: without any word in INCERCARE_SOFTCSA_S
# (and with the ECM that does not say "not CSA-ALT"), the channel starts again via relay, and subsequent zaps go via relay
# until the module links again. Learning during playback no longer moves the channel to the relay when the module has provided
# words. A row in the log at each decision. Without SoftCSA ready (old module, module without protocol 3), the
# relay works as before. FIRST ZAP AFTER BOOT (WCR, 13.11.2026, Octagon SF8008): the already started access module links to the new
# enigma2 socket at 0-1 s AFTER startupService has started the channel; an ICAM channel from the list left then via relay (SoftCSA
# still negated) and remained on the relay until the next zap. While the relay provides a channel, the module sends the words only
# to it, not to the receiver (no service type mask in CA PMT: set_dvbapi_cw = !stream_write_cw), so the web page /tv saw the
# channel as encrypted. Therefore, at the first zap after boot (no module linked yet, connection 0, SoftCSA in binary, local
# relay listens, so the module runs), an ICAM channel waits for the module link at most ASTEPTARE_MODUL_S, once per boot,
# then goes on the SoftCSA path above. Module not linked during this time: via relay, as before; if it links in TRECERE_TARZIE_S,
# the channel switches once directly (a short restart). A row in the log at each step.
#
# For plugins written for other images, Screens/InfoBarGenerics.streamrelay gives the same object (relay()):
# checkService(ref) (from list or switched automatically), streamrelayChecker(ref) -> (ref, prin_releu), reload(),
# toggle(nav, ref), data (only user's list).
#
# WHY THE RELAY DOES NOT RESPOND (motivReleu, 0.7.1): on the receiver, the relay is provided by the access module; when it does not respond,
# the text states the cause as seen by the user, following the modules read as in the "Conditional Access Modules" screen
# (Components/HdsModuleAcces.py, all types, without any module name in the code): no module selected; selected module is not running; module is
# running but does not provide the relay on the port; otherwise (relay on another device, reading failed) address and port. On zap, a channel
# from the list with the non-responding relay starts directly, as before, and the reason appears once on the TV (short message, which
# closes itself; the same reason again only after REPETARE_MESAJ_S). STATUS (stare(), liniiStare()): how many channels the list has, where
# it is added from, if the relay responds and why not; it is shown by the Stream Relay settings screen (hdsStare attribute of settings,
# Screens/Setup.py), the same page in the web interface (setari_web.py) and the Conditional Access page in the web interface
# (acces_conditionat_web.py).
#
# The top of the file imports nothing from enigma2 (PC tests); links with enigma2 have late imports.

import errno
import os
import re
import socket
import sys
from functools import lru_cache
import threading
import time

FISIER = "/etc/enigma2/whitelist_streamrelay"
# auto-switch (0.7.4): remembered channels ("+key") and those removed by the user ("-key"); channel list
FISIER_AUTOMAT = "/etc/enigma2/hds_streamrelay_automat"
LAMEDB = "/etc/enigma2/lamedb"
CAID_FABRICA = "098C,098D"          # Sky Deutschland (Videoguard V14 / V15), ICAM
VERIFICARE_AUTOMAT_S = 30.0         # how often to check at zap if lamedb or the automatic file has changed
ASTEAPTA_IMAGINE_MS = 6000          # simulcrypt: how long to wait for direct image before Simulcrypt
# relay (a chosen CAID and other systems alongside: HD+, ORF, Viaccess) auto-switched after ASTEAPTA_IMAGINE_MS without
# image. DISABLED: image signal on receivers without frame counter (evVideoSizeChanged, sVideoHeight) is considered unreliable
# on some drivers (Components/HdsEcranNegru.py), and a channel that can be seen directly should not be moved. It
# is enabled (True) only after testing on a Vu+ 4K; then the setting description in data/setup.xml also changes.
SIMULCRYPT_FARA_IMAGINE = False
FEREASTRA_ZAP_S = 20.0              # how long after zap to keep listening to the PMT of the channel started directly
INCERCARE_SOFTCSA_S = 10            # SoftCSA ready, module without any word yet: how long to try a channel directly
ASTEPTARE_MODUL_S = 4.0             # first zap after startup: how long the ICAM channel waits for the module link (measured 0-1 s)
TRECERE_TARZIE_S = 60.0             # ... then, started via relay, how long to wait for the module to switch directly once
PAS_MODUL_MS = 200                  # how often to query SoftCSA state while the channel waits for the module
PAS_TRECERE_MS = 1000               # ... and how long the channel runs via
# relay SOFTCSA LOOP GUARD (SCB0112A, 01.12.2026, Vu+ Duo 4K Lite, AS345 support): keys were coming in fine, but the TV's
# SoftCSA loop was writing nothing to the playback demux dvr (/tmp/hds-inregistrare-<thread>.stat: writes=0, loop_full equal to
# reads), and the decoder remained on the last frame of the previous channel; the 8001 stream of the same channel came out
# decrypted and could be played with 4097. After every zap on a DVB channel, the guard reads the loop's .stat: if the dvr took
# nothing in the first PAZA_REFUZ_S of the loop (its age from .stat, not from zap: the loop can start late, after the first
# ECM, after wake-up or after late module linking), with at least PAZA_REFUZURI whole seconds refused, the channel auto-switches
# to the local stream (4097 to 127.0.0.1:8001/<reference>), like the manual bypass added for AS345; on the receiver where
# it happened once, subsequent channels switch on the first .stat read (~2 s). Setting config.misc.hds_softcsa_flux_local,
# Yes by default.
PAZA_PAS_MS = 1000                  # how often to read the loop's .stat in the first PAZA_PAS_RAR_DUPA_S from zap
PAZA_PAS_RAR_DUPA_S = 15.0          # ... then less often, as long as the loop can still start late
PAZA_PAS_RAR_MS = 3000
PAZA_REFUZ_S = 7.0                  # how long to wait for writes (new kernel loop tries the dvr source again)
PAZA_REFUZURI = 4                   # ... and how many whole refused seconds (loop_full) must be in .stat
PAZA_MAX_S = 120.0                  # without a loop until then, or with a loop that hasn't decided, the zap guard stops
DOSAR_STAT = "/tmp"                 # /tmp/hds-inregistrare-<thread>.stat (lib/base/filepush.cpp); tests give another
FLUX_LOCAL_PORT = 8001              # image stream server (Hds/DabT2/server8001.py, PORT)
MAX_LAMEDB_OCTETI = 32 * 1024 * 1024
_CHEIE_SCURTA = re.compile(r"^[0-9A-F]{1,8}:[0-9A-F]{1,8}:[0-9A-F]{1,8}:[0-9A-F]{1,8}$")
PORT_IMPLICIT = 17999
GAZDE_LOCALE = ("127.0.0.1", "localhost")
TERMEN_VERIFICARE_S = 0.3        # how long to wait for verification that the relay is listening (on 127.0.0.1 the response is immediate)
MAX_CANALE = 2000
MAX_OCTETI = 256 * 1024
# reference flags that are not channels: folder, parent, marker (eServiceReference)
_FARA_CANAL = 1 | 2 | 64
# message on TV when relay does not respond at zap: how long it stays (s) and after how long the same reason is shown again (s)
TIMP_MESAJ_S = 8
REPETARE_MESAJ_S = 600


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon use."""
	return text


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself on PC."""
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def ngettext(unu, multe, n):
	"""Translated plural (Components/HdsPlural.ngettext: a Form, whose % works even when the form for 1 has no number, in
	Romanian "un canal", "2 canale"); on PC, the Romanian form without translation."""
	try:
		from Components.HdsPlural import ngettext as plural
		return plural(unu, multe, n)
	except Exception:
		return unu if n == 1 else multe


# same text as HdsTransmisie.TEXT_RELEU_OPRIT (TV in browser): address and port
TEXT_RELEU_OPRIT = N_("Stream Relay nu răspunde la %s:%d. Verifică adresa și portul din setările Stream Relay.")
TEXT_RELEU_FARA_MODUL = N_("Modulul de acces %s nu rulează, de aceea Stream Relay nu răspunde. Pornește-l din Meniu > Acces condiționat sau din pagina Module de acces condiționat.")
TEXT_RELEU_NICIUN_MODUL = N_("Niciun modul de acces nu e pornit, de aceea Stream Relay nu răspunde. Alege unul în Meniu > Acces condiționat.")
TEXT_RELEU_MODUL_FARA_RELEU = N_("Modulul de acces %s rulează, dar nu dă Stream Relay pe portul %d. Pornește Stream Relay în setările modulului sau pune portul lui în setările Stream Relay.")
TEXT_PORNESTE_DIRECT = N_("Canalul pornește fără Stream Relay.")
TEXT_RELEU_MERGE = N_("Stream Relay răspunde la %s:%d.")
TEXT_LISTA = N_("Lista Stream Relay: %s.")
TEXT_LISTA_GOALA = N_("Lista Stream Relay e goală, deci niciun canal nu trece prin releu.")
TEXT_DE_UNDE = N_("Canalele se adaugă din lista de canale (MENU pe canal > Adaugă la Stream Relay) sau din pagina Canale a interfeței web (butonul SR).")
TEXT_NUMAI_CITIRE = N_("Lista Stream Relay nu se poate citi; rămâne cea de dinainte.")
# auto-switch (0.7.4): %s = systems ("098C, 098D"), then number of channels (ngettext "%d channel" / "%d channels")
TEXT_AUTOMAT = N_("Canalele cu ICAM (%s) trec singure prin releu.")
TEXT_AUTOMAT_CANALE = N_("Trec singure prin releu: %s.")


def _jurnal(text):
	print("[HdsStreamRelay] %s" % text)


# ------------------------------------------------------------------ references (without enigma2)

def cheie(ref):
	"""DVB channel list key: "1:<flags>:<8 hex fields>:" (uppercase hex, no leading zeros), or None for items
	incompatible with Stream Relay (different type, path, folder, marker, broken reference). `ref` is an eServiceReference
	or its string representation."""
	if ref is None:
		return None
	text = ref if isinstance(ref, str) else ref.toString()
	parti = text.split(":")
	if len(parti) < 10:
		return None
	try:
		tip = int(parti[0])
		steaguri = int(parti[1])
		date = [int(x or "0", 16) for x in parti[2:10]]
	except ValueError:
		return None
	if tip != 1 or steaguri & _FARA_CANAL:
		return None
	if len(parti) > 10 and parti[10].strip():
		return None
	if not date[1]:  # Without a service ID (SID), it is not a channel.
		return None
	return "1:%d:%s:" % (steaguri, ":".join("%X" % x for x in date))


def gazdaDinAdresa(adresa):
	"""Host from the address in settings ("http://127.0.0.1:17999", "127.0.0.1", "localhost:17999"); "" if none."""
	a = (adresa or "").strip()
	if "://" in a:
		a = a.split("://", 1)[1]
	a = a.split("/", 1)[0]
	if a.startswith("["):
		return ""
	return a.rsplit(":", 1)[0] if ":" in a else a


def releuInRetea(gazda):
	"""A relay from another device on the home network (private IPv4 address), only with the "Streams for other devices on
	home network" setting enabled (Hds/DabT2/server8001.py: then the stream server receives it)."""
	try:
		from Hds.DabT2 import server8001
		return server8001.retea_pornita() and server8001.adresa_privata(gazda)
	except Exception:
		return False


def releuPermis(gazda):
	"""The relay host can be used: on the receiver (127.0.0.1, localhost) or on the permitted home network."""
	return gazda in GAZDE_LOCALE or releuInRetea(gazda)


def textReleu(cheie_canal, gazda, port, nume=""):
	"""The reference text relayed for a channel in the list: namespace + 1 (field 7), http://host:port/<key>
	path (with ':' written as %3a, as in any reference), then the name."""
	parti = cheie_canal.split(":")
	parti[6] = "%X" % ((int(parti[6], 16) + 1) & 0xFFFFFFFF)
	cale = "http://%s:%d/%s" % (gazda, port, cheie_canal)
	nume = (nume or "").replace(":", " ").replace("\n", " ")
	return "%s%s:%s" % (":".join(parti[:10]) + ":", cale.replace(":", "%3a"), nume)


# ------------------------------------------------------------------ automatic switching (0.7.4, without enigma2)

_CAID_MEMORIE = {}


def _caidBucati(text):
	caids = set()
	for bucata in re.split(r"[\s,;]+", (text or "").strip()):
		b = bucata.lower()
		if b.startswith("0x"):
			b = b[2:]
		if not 1 <= len(b) <= 4:
			continue
		try:
			v = int(b, 16)
		except ValueError:
			continue
		if v:
			caids.add(v)
	return caids


def caidDinText(text):
	"""The set of CAIDs from the setting text ("098C,098D", "98c 98d", "0x098C;0x098D"). An empty text or one without
	valid codes yields the factory set: a typo does not stop auto-pass (there is a Yes/No setting for that)."""
	text = text if isinstance(text, str) else ""
	m = _CAID_MEMORIE.get(text)
	if m is None:
		m = frozenset(_caidBucati(text) or _caidBucati(CAID_FABRICA))
		if len(_CAID_MEMORIE) > 16:
			_CAID_MEMORIE.clear()
		_CAID_MEMORIE[text] = m
	return m


def textCaid(caids):
	"""Human-readable systems: "098C, 098D"."""
	return ", ".join("%04X" % c for c in sorted(caids))


def cheieScurta(ref):
	"""Auto-pass key, "SID:TSID:ONID:NS" (uppercase hex, no leading zeros), from the reference or list key; None
	for items incompatible with Stream Relay. Without service type and flags: the channel in lamedb, from another
	bouquet, or with a different type in the reference has the same key."""
	k = cheie(ref)
	if not k:
		return None
	p = k.split(":")
	return "%s:%s:%s:%s" % (p[3], p[4], p[5], p[6])


@lru_cache(maxsize=128)
def _familiiCaid(alese):
	return frozenset(c >> 8 for c in alese)


def potrivireCaid(caids, alese):
	"""0: no CAID from `alese`; 1: has one and all channel CAIDs are from their families (top byte: 098C, 098D, 09F0
	= 0x09, Videoguard), so the channel cannot be seen otherwise; 2: has one, but also systems from another family
	(simulcrypt: HD+ 18xx, ORF 06xx / 0Dxx, Viaccess 0500), so it can also be seen directly."""
	cs = set(int(c) & 0xFFFF for c in caids if c)
	if not cs or not (cs & alese):
		return 0
	familii = _familiiCaid(frozenset(alese))
	return 1 if all((c >> 8) in familii for c in cs) else 2


def citesteLamedb(cale, alese, maxim=MAX_LAMEDB_OCTETI):
	"""Short keys of channels from lamedb (format 3 / 4 written by eDVBDB::saveServicelist) whose written CAIDs ("C:xxxx",
	from scan) match automatically (potrivireCaid == 1). Read-only; a missing, too large, or corrupted file
	yields an empty set. Lists without CAIDs (factory ones, package ones) yield an empty set: their channels are
	learned upon playback."""
	try:
		if os.path.getsize(cale) > maxim:
			_jurnal("lamedb e prea mare, nu se citeste pentru trecerea singura")
			return frozenset()
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			text = f.read()
	except (IOError, OSError):
		return frozenset()
	if "\r" in text:
		text = text.replace("\r", "")
	i = text.find("\nservices\n")
	if i < 0:
		return frozenset()
	randuri = text[i + 10:].split("\n")
	rez = set()
	j, n = 0, len(randuri)
	while j + 2 < n:
		r, date = randuri[j], randuri[j + 2]
		if r.startswith("end"):
			break
		j += 3
		if "C:" not in date:
			continue
		caids = []
		for b in date.split(","):
			if b.startswith("C:"):
				try:
					caids.append(int(b[2:6], 16))
				except ValueError:
					pass
		if potrivireCaid(caids, alese) != 1:
			continue
		p = r.split(":")
		if len(p) < 4:
			continue
		try:
			sid, ns, tsid, onid = [int(x, 16) for x in p[:4]]
		except ValueError:
			continue
		if sid:
			rez.add("%X:%X:%X:%X" % (sid, tsid, onid, ns))
	return frozenset(rez)


# ------------------------------------------------------------------ why the relay does not respond (0.7.1)

_IPV4_ORICARE = socket.inet_ntoa(b"\x00\x00\x00\x00")


def canalDiagnostic(ref, port=None):
	"""Return only the local relay port and embedded DVB identity, never the URL."""
	from urllib.parse import unquote
	parti = (ref or "").split(":", 10)
	if len(parti) != 11:
		return None
	url = unquote(parti[10].split(":", 1)[0])
	m = re.fullmatch(r"http://(?:127\.0\.0\.1|localhost):([0-9]{1,5})/(1:0:(?:[0-9a-f]{1,8}:){7}[0-9a-f]{1,8}:?)", url, re.I)
	if not m:
		return None
	if int(m[1]) != PORT_IMPLICIT:
		if port is None:
			from Components.config import config
			port = int(config.misc.acces_streamrelay_port.value)
		if not 0 < port < 65536 or int(m[1]) != port:
			return None
	sid, tsid, onid = (int(x, 16) for x in m[2].split(":")[3:6])
	if 0 < sid <= 65535 and max(tsid, onid) <= 65535:
		return int(m[1]), sid, tsid, onid


def rezultatReleu(canal, inceput, sfarsit):
	"""Worker only. A listener or a connected client is not a service reply."""
	from Components import HdsDiagnosticAcces as D, HdsModuleAcces as H, HdsOrdineAcces as O
	port, sid, tsid, onid = canal
	sistem = H.SistemCuMemorie(H.SistemAcces())
	module = [e for st in H.feluri_de_aratat(sistem, pregateste=False)
		for e in st.emulatoare if e.ales and e.pids]
	if len(module) != 1:
		return {"result": "unknown", "reason": "no_unique_module"}
	locale = {i: (a, p) for i, (a, p) in H.porturi_in_ascultare(sistem).items()
		if p == port and a in ("127.0.0.1", "::", "::ffff:127.0.0.1", _IPV4_ORICARE)}
	if not locale or port not in H.porturi_procese(sistem, module[0].pids, ascultare=locale):
		return {"result": "unknown", "reason": "owner_unverified"}
	# The local log has a SID but no transport identity. Reject collisions
	# and unlisted channels, even when the displayed channel names match.
	if O.serviciiPeSid().get(sid) != {O.cheie(sid, tsid, onid)}:
		return {"result": "unknown", "reason": "service_unverified"}
	log, _ = D.citeste_modul(sistem, module[0], brut=True)
	# Pass only relay events to the existing parser. No web API lookup.
	# Discard the account and reader details before the parser caches its input.
	randuri = []
	for rand in log.splitlines():
		client = re.search(r"\(ecm\)\s+streamrelay\s+(\(.{1,512}?\(\d+\s*ms\))", rand, re.I)
		if client:
			ora = D._ORA.search(rand, 0, client.start())
			if ora:
				randuri.append(ora[0] + " " + client[1])
	d = D.desface("\n".join(randuri), sid, range(1, 65536), inceput, sfarsit, ultim=True)
	if d.get("rezultat") in ("found", "timeout", "notfound") and d["t"] <= sfarsit:
		return {"result": d["rezultat"], "ms": d["ms"]}
	return {"result": "unknown", "reason": "no_matching_reply"}


def _diagnosticNecunoscut():
	return {"cauza": "necunoscut", "asculta": None, "pornire": None,
		"text": _t("Nu s-a putut verifica modulul de acces sau portul Stream Relay.")}


def _raspunsDiagnostic(gazda, port):
	"""Probe TCP acceptance only; never send a channel request."""
	s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
	s.settimeout(TERMEN_VERIFICARE_S)
	try:
		s.connect((gazda, port))
		return True
	except OSError:
		return False
	finally:
		s.close()


def citesteDiagnostic(gazda, port, H, sonda=None):
	"""Read-only worker: modules and socket ownership, no account files."""
	rez = {"cauza": "necunoscut", "text": _t(TEXT_RELEU_OPRIT) % (gazda, port),
		"pornire": None, "asculta": None}
	if gazda not in ("127.0.0.1", "localhost", "::1"):
		# A remote relay has no local module or socket owner to inspect.
		asculta = (sonda or _raspunsDiagnostic)(gazda, port)
		rez.update(cauza="asculta" if asculta else "fara_raspuns", asculta=asculta)
		if asculta:
			rez["text"] = _t("Stream Relay la %s:%d acceptă conexiuni. Răspunsul fluxului se verifică la redarea canalului.") % (gazda, port)
		return rez
	sistem = H.SistemAcces()
	if hasattr(H, "SistemCuMemorie"):
		sistem = H.SistemCuMemorie(sistem)
	stari = H.feluri_de_aratat(sistem, pregateste=False)
	alese = [(st.fel, e) for st in stari for e in st.emulatoare if e.ales]
	if not alese:
		rez.update(cauza="niciun_modul", asculta=False,
			text=_t("Niciun modul de acces nu este ales. Alege unul din Meniu > Acces condiționat."))
		return rez
	if len(alese) != 1:
		rez.update(cauza="mai_multe", text=_t("Sunt alese mai multe module de acces. Nu se poate stabili care oferă Stream Relay."))
		return rez
	fel, e = alese[0]
	if not e.pids:
		if not getattr(e, "verificabil", True):
			return _diagnosticNecunoscut()
		rez.update(cauza="modul_oprit", text=_t(TEXT_RELEU_FARA_MODUL) % e.sufix, asculta=False,
			pornire={"fel": fel, "sufix": e.sufix, "text": _t("Pornește %s") % e.sufix})
		return rez
	if hasattr(sistem, "citeste"):
		try:
			sistem.citeste("/proc/net/tcp")
		except OSError:
			return _diagnosticNecunoscut()
		try:
			sistem.citeste("/proc/net/tcp6")
		except OSError as err:
			if err.errno != errno.ENOENT:
				return _diagnosticNecunoscut()
	ascultare = H.porturi_in_ascultare(sistem)
	locale = {i: (a, p) for i, (a, p) in ascultare.items()
		if p == port and a in (gazda, "::", "::ffff:" + gazda, _IPV4_ORICARE)}
	port_ocupat = bool(locale)
	proprii = H.porturi_procese(sistem, e.pids, ascultare=locale)
	if port_ocupat and port not in proprii:
		# Absence from a partial fd scan is not proof of another owner.
		if hasattr(sistem, "listeaza"):
			try:
				for pid in e.pids:
					baza = "/proc/%d/fd" % pid
					for fd in sistem.listeaza(baza):
						tinta = sistem.legatura(baza + "/" + fd)
						if tinta.startswith("socket:[") and int(tinta[8:-1]) in locale:
							return _diagnosticNecunoscut()
			except (OSError, ValueError):
				return _diagnosticNecunoscut()
		rez.update(cauza="alt_proces", asculta=False,
			text=_t("Portul Stream Relay %d este ocupat de alt proces, nu de modulul ales %s.") % (port, e.sufix))
	elif not port_ocupat:
		rez.update(cauza="port_neascultat", asculta=False,
			text=_t("Modulul de acces %s rulează, dar nu ascultă pe portul Stream Relay %d. Verifică portul din setările Stream Relay și ale modulului.") % (e.sufix, port))
	elif (sonda or _raspunsDiagnostic)(gazda, port):
		rez.update(cauza="asculta", asculta=True,
			text=_t("Modulul de acces %s ascultă pe portul %d și acceptă conexiuni. Răspunsul fluxului Stream Relay se verifică la redarea canalului.") % (e.sufix, port))
	else:
		rez.update(cauza="fara_raspuns", asculta=False,
			text=_t("Modulul de acces %s are un ascultător pe portul %d, dar acesta nu acceptă conexiunea de verificare. Răspunsul fluxului Stream Relay se verifică la redarea canalului.") % (e.sufix, port))
	return rez


class DiagnosticReleu(object):
	"""Demand-driven cache; worker results are published on the UI thread."""
	def __init__(self, H=None, cititor=None, ceas=time.monotonic):
		if H is None:
			from Components import HdsModuleAcces as H
		self.H, self.cititor, self.ceas = H, cititor, ceas
		self.cheie, self.rezultat, self.cand = None, None, 0
		self.generatie = 0

	def opreste(self):
		self.generatie += 1
		self.cheie, self.rezultat = None, None
		if self.cititor is not None:
			self.cititor.opreste()
			self.cititor = None

	def stare(self, gazda, port):
		H = self.H
		local = gazda in ("127.0.0.1", "localhost", "::1")
		o = H.in_curs() if local and hasattr(H, "in_curs") else None
		g = H.generatie() if local and hasattr(H, "generatie") else 0
		cheie = (gazda, port, g, id(o) if o is not None else None)
		if o is not None:
			self.opreste()
			pornire = getattr(o, "cerere", "") in ("porneste", "reporneste")
			return {"cauza": "pornire" if pornire else "comanda", "asculta": None, "pornire": None,
				"text": _t("Modulul de acces este în curs de pornire. Așteaptă terminarea operației.") if pornire
				else _t("Așteaptă să se termine comanda de acum.")}
		if cheie != self.cheie:
			if self.cheie is not None:
				self.opreste()
			self.cheie = cheie
		acum = self.ceas()
		if self.rezultat is not None and acum - self.cand < STARE_RECENTA_S:
			return dict(self.rezultat)
		if self.cititor is None:
			try:
				self.cititor = H.CitirePeFir()
			except Exception:
				self.rezultat, self.cand = _diagnosticNecunoscut(), acum
				return dict(self.rezultat)
		if not self.cititor.in_curs():
			semn = self.generatie

			def gata(rez, eroare):
				if semn != self.generatie or cheie != self.cheie:
					return
				if local and (H.generatie() != g or H.in_curs() is not None):
					return
				self.rezultat = rez if eroare is None else _diagnosticNecunoscut()
				self.cand = self.ceas()

			try:
				pornita = self.cititor.porneste(lambda: citesteDiagnostic(gazda, port, H), gata)
			except Exception:
				pornita = False
			if not pornita:
				self.rezultat, self.cand = _diagnosticNecunoscut(), acum
		return dict(self.rezultat) if self.rezultat is not None else {
			"cauza": "verificare", "text": _t("Se verifică modulul de acces și portul Stream Relay..."),
			"asculta": None, "pornire": None}


_DIAGNOSTIC = None
_IMPORT_DIAGNOSTIC = {"pornit": False, "H": None, "eroare": False}


def diagnosticReleu(gazda, port, H=None):
	"""Shared receiver status, independent of a browser request or a screen."""
	global _DIAGNOSTIC
	# Injected read-only models on PC have no worker. ModuleCitite is a UI
	# snapshot; its diagnostic still uses the shared receiver worker.
	if H is not None and not hasattr(H, "CitirePeFir") and not hasattr(H, "stari"):
		return citesteDiagnostic(gazda, port, H)
	if _DIAGNOSTIC is None:
		Hm = H if H is not None and hasattr(H, "CitirePeFir") else (
			sys.modules.get("Components.HdsModuleAcces") or sys.modules.get("HdsModuleAcces") or _IMPORT_DIAGNOSTIC["H"])
		if Hm is None or not hasattr(Hm, "CitirePeFir"):
			if not _IMPORT_DIAGNOSTIC["pornit"]:
				_IMPORT_DIAGNOSTIC["pornit"] = True

				def incarca():
					try:
						from Components import HdsModuleAcces
						_IMPORT_DIAGNOSTIC["H"] = HdsModuleAcces
					except Exception:
						_IMPORT_DIAGNOSTIC["eroare"] = True

				t = threading.Thread(target=incarca, name="HdsRelayImport")
				t.daemon = True
				try:
					t.start()
				except Exception:
					_IMPORT_DIAGNOSTIC["eroare"] = True
			return {"cauza": "necunoscut" if _IMPORT_DIAGNOSTIC["eroare"] else "verificare",
				"text": _t("Nu s-a putut verifica modulul de acces sau portul Stream Relay.") if _IMPORT_DIAGNOSTIC["eroare"]
				else _t("Se verifică modulul de acces și portul Stream Relay..."), "asculta": None, "pornire": None}
		_DIAGNOSTIC = DiagnosticReleu(Hm)
	return _DIAGNOSTIC.stare(gazda, port)


def _moduleAcces(H=None):
	"""CAMs on the receiver, as in the "Common Interface" screen (all types): {"running": [suffixes
	of those running], "chosen": [suffixes of those chosen but not running]}, or None when they cannot be
	read or the receiver has no modules (nothing is known about them). `H` is Components.HdsModuleAcces (probes
	return a false one)."""
	try:
		if H is None:
			from Components import HdsModuleAcces as H
		ruleaza, alese = [], []
		stari = H.feluri_de_aratat(H.SistemAcces())
		if not stari:
			return None
		for st in stari:
			for e in st.emulatoare:
				if e.pids:
					ruleaza.append(e.sufix)
				elif e.ales:
					alese.append(e.sufix)
		return {"ruleaza": ruleaza, "alese": alese}
	except Exception as e:
		_jurnal("modulele de acces nu se pot citi: %r" % (e,))
		return None


def motivReleu(gazda, port, H=None):
	"""Text for the unresponsive relay, with the human-readable cause. On the receiver (127.0.0.1), the relay is provided by
	the CAM module: no module chosen, chosen module off, module running without relay on port; otherwise (other device, read
	failure), address and port."""
	if gazda in ("127.0.0.1", "localhost", "::1"):
		m = _moduleAcces(H)
		if m is not None:
			if m["ruleaza"]:
				return _t(TEXT_RELEU_MODUL_FARA_RELEU) % (m["ruleaza"][0], port)
			if m["alese"]:
				return _t(TEXT_RELEU_FARA_MODUL) % m["alese"][0]
			return _t(TEXT_RELEU_NICIUN_MODUL)
	return _t(TEXT_RELEU_OPRIT) % (gazda, port)


def stare(r=None, H=None, cu_diagnostic=True):
	"""Stream Relay state for settings and web screen: {"channels": number of channels in list, "numai_citire", "automatic"
	(automatic switching on), "automatic" (how many channels switch automatically now: remembered or known from lamedb, without
	those removed by user), "host", "port", "allowed" (address is used), "listen" (relay responds; None when there is no
	channel to switch: not verified), "reason" (why it does not respond, "" otherwise), "lines": rows for the user}."""
	r = r or releu()
	H = H or getattr(r, "_module", None)
	chei = r.chei()
	# NVC0812A: "automatic" and its row only from settings (user choice); in SoftCSA negation, learned channels appear only
	# with their row (TEXT_AUTOMAT_CANALE) (a
	# model without _setareaAutomat, like in old probes, only returns automat()).
	pornit, alese = getattr(r, "_setareaAutomat", r.automat)()
	automate = r.numarAutomate() if r.automat()[0] else 0
	gazda, port, _intarziere = r.configurare()
	gazda = "127.0.0.1" if gazda == "localhost" else gazda
	rez = {"canale": len(chei), "numai_citire": r.numaiCitire, "automat": pornit, "automate": automate, "gazda": gazda,
		"port": port, "permis": gazda in GAZDE_LOCALE or releuInRetea(gazda), "asculta": None, "motiv": ""}
	linii = []
	if r.numaiCitire:
		linii.append(_t(TEXT_NUMAI_CITIRE))
	if chei:
		linii.append(_t(TEXT_LISTA) % (ngettext("%d canal", "%d canale", len(chei)) % len(chei)))
	if pornit:
		linii.append(_t(TEXT_AUTOMAT) % textCaid(alese))
	if automate:
		linii.append(_t(TEXT_AUTOMAT_CANALE) % (ngettext("%d canal", "%d canale", automate) % automate))
	if not chei and not automate and not pornit:
		linii.append(_t(TEXT_LISTA_GOALA))
	# One-shot settings consumers keep the existing complete status. The new
	# asynchronous diagnostic is delivered only to the polling access page.
	# Also preserve the original dependency interface for read-only models.
	if not cu_diagnostic or (H is not None and not any(hasattr(H, x) for x in ("CitirePeFir", "porturi_in_ascultare", "stari"))):
		if chei or automate:
			rez["asculta"] = r.asculta(gazda, port)
			rez["motiv"] = "" if rez["asculta"] else motivReleu(gazda, port, H)
			linii.append(_t(TEXT_RELEU_MERGE) % (gazda, port) if rez["asculta"] else rez["motiv"])
		linii.append(_t(TEXT_DE_UNDE))
		rez["linii"] = linii
		return rez
	diagnostic = diagnosticReleu(gazda, port, H)
	# CAM0612A (AS543, Vu+ Solo2): with an empty list and no auto-pass, the relay is not used, so its port status is no longer
	# shown (the "running but not listening on Stream Relay port" row was unnecessarily alarming); the empty list row remains.
	folosit = bool(chei or automate or pornit)
	rez.update(cauza=diagnostic["cauza"], pornire=diagnostic["pornire"] if folosit else None)
	if chei or automate:
		rez["asculta"] = diagnostic["asculta"]
	rez["motiv"] = "" if diagnostic["asculta"] or not folosit else diagnostic["text"]
	if folosit:
		linii.append(diagnostic["text"])
	linii.append(_t(TEXT_DE_UNDE))
	rez["linii"] = linii
	return rez


# Last status requested by the settings screen: (time, rows); the screen requests it at every chosen row and every 3s, and an unresponsive
# relay on another device would hold the enigma2 thread for TERMEN_VERIFICARE_S at every request.
_STARE_RECENTA = [None, []]
STARE_RECENTA_S = 2.5


def liniiStare(ceas=time.time):
	"""Status rows for the Stream Relay settings screen (hdsStare setting attribute, Screens/Setup.py)
	and its web page; same rows at most STARE_RECENTA_S."""
	acum = ceas()
	cand, linii = _STARE_RECENTA
	if cand is not None and 0 <= acum - cand < STARE_RECENTA_S:
		return list(linii)
	try:
		linii = stare(cu_diagnostic=False)["linii"]
	except Exception as e:
		_jurnal("starea: %r" % (e,))
		linii = []
	_STARE_RECENTA[0], _STARE_RECENTA[1] = acum, list(linii)
	return linii


def _anuntaPeTelevizor(text):
	try:
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddPopup(text, MessageBox.TYPE_INFO, TIMP_MESAJ_S, "HdsStreamRelay")
	except Exception as e:
		_jurnal("mesajul de pe televizor: %r" % (e,))


# ------------------------------------------------------------------ list

class Releu(object):
	"""Channel list, auto-pass, and zap link. A single object per process (relay())."""

	def __init__(self, fisier=FISIER, extensii=None, configurare=None, anunta=None, module=None, ceas=None,
			automat=None, fisier_automat=FISIER_AUTOMAT, lamedb=LAMEDB, monoton=None, softcsa=None, extensii_grup=None):
		# Auto-pass (0.7.4): `automatic` = (enabled, CAID set) for probes, otherwise from config.
		self._automatConf = automat
		# SoftCSA (0.7.4): (status(), canalCsaAlt(ref)) for probes, otherwise Components.HdsSoftCsa.
		self._softcsa = softcsa
		self._incercareSoft = None      # (nav, key, link): channel started directly on trial.
		self._softEsuate = set()
		self._trecereSoft = None
		self._softImagine = False
		self._softFaraCuvinte = None    # Link of the module on which the trial did not bring words.
		self._softNecunoscuteEsuate = {}  # channel -> connection, bounded; never disables known CSA-ALT channels
		self._ceasSoft = None
		# First zap after boot (WCR): [nav, playref, key, type, wait time, pass time, on relay].
		self._asteptareModul = None
		self._modulAsteptat = False     # Waiting was done once since boot (no longer performed).
		self._ceasModul = None
		self.fisierAutomat = fisier_automat
		self.lamedb = lamedb
		self._monoton = monoton or time.monotonic
		self._invatate = set()          # short keys remembered during playback
		self._exceptii = set()          # Short keys removed by the user from auto-pass.
		self._amprentaAutomat = None
		self._cititAutomat = False
		self.automatNumaiCitire = False
		self._dinLamedb = frozenset()   # Short keys matched automatically from lamedb.
		self._lamedbPentru = None       # (lamedb fingerprint, CAID set) for which _dinLamedb is made.
		self._lamedbLucrare = None
		self._zapLamedb = None
		self._ceasLamedb = None
		self._verificatAutomat = None   # Time (monotonic) of the last check of the two files.
		self._urmarit = None            # [nav, key, short key, zap time, type]: channel started directly, listened.
		self._areImagine = False        # Video image arrived from the tracked zap (evVideoSizeChanged and others).
		self._ceasIcam = None
		self._navEv = None              # nav.event list where the listener resides.
		self.fisier = fisier
		self._extensii = extensii      # Navigation.playServiceExtensions list (tests give their own)
		# Navigation.grupFaraTuner list; when tests give `extensii`, only the one given here (None = no group linking)
		self._extensiiGrup = extensii_grup
		self._configurare = configurare  # (host, port, intarziere_ms) for tests; otherwise from config
		self._anunta = anunta or _anuntaPeTelevizor   # Message on the TV (probes provide their own function).
		self._module = module          # Components.HdsModuleAcces (tests return a false one)
		self._ceasMesaj = ceas or time.time
		self._ultimulMesaj = (None, 0.0)  # (text, time) of the last message about the unresponsive relay.
		self._chei = []
		self._amprenta = None
		self._citit = False
		self.numaiCitire = False
		self._lacat = threading.Lock()
		self._prinReleu = False         # Service started by the last zap went through the relay.
		self._refReleu = None           # ... and its channel key (relay's 8001 session is on its transponder).
		self._ceas = None
		self._asteapta = None           # (nav, playref, relay text, old relay key, type): start after delay.
		self._eliberare = None          # (nav, playref, old relay key, deadline): postponed direct start.
		self._ceasEliberare = None

	# ---- file
	def _amprentaFisier(self):
		try:
			s = os.stat(self.fisier)
		except OSError as e:
			if e.errno in (errno.ENOENT, errno.ENOTDIR):
				return "lipseste"
			return None
		return (s.st_size, s.st_mtime_ns, s.st_ino)

	def _citeste(self, fortat=False):
		amprenta = self._amprentaFisier()
		if self._citit and not fortat and amprenta == self._amprenta:
			return
		if amprenta == "lipseste":
			self._chei, self._amprenta, self._citit, self.numaiCitire = [], amprenta, True, False
			return
		try:
			if amprenta is None or amprenta[0] > MAX_OCTETI:
				raise IOError("fisierul nu se poate citi sau e prea mare")
			with open(self.fisier, "r", encoding="utf-8", errors="replace") as f:
				randuri = f.read().splitlines()
		except (IOError, OSError) as e:
			# Read-only: do not overwrite an unread file (the list in memory remains).
			_jurnal("lista nu se poate citi (%s): ramane cea de dinainte, fara scriere" % e)
			self.numaiCitire, self._citit = True, True
			self._amprenta = amprenta
			return
		chei = []
		vazute = set()
		for r in randuri:
			k = cheie(r.strip())
			if k and k not in vazute and len(chei) < MAX_CANALE:
				vazute.add(k)
				chei.append(k)
		self._chei, self._amprenta, self._citit, self.numaiCitire = chei, amprenta, True, False

	def _scrie(self, chei):
		if self.numaiCitire:
			return False
		nou = self.fisier + ".nou"
		try:
			if not chei:
				try:
					os.remove(self.fisier)
				except OSError as e:
					if e.errno != errno.ENOENT:
						raise
			else:
				with open(nou, "w", encoding="utf-8") as f:
					f.write("".join(k + "\n" for k in chei))
					f.flush()
					os.fsync(f.fileno())
				os.replace(nou, self.fisier)
		except (IOError, OSError) as e:
			_jurnal("lista nu s-a scris: %s" % e)
			try:
				os.remove(nou)
			except OSError:
				pass
			return False
		self._chei = list(chei)
		self._amprenta = self._amprentaFisier()
		return True

	# ---- reading the list
	def chei(self):
		with self._lacat:
			self._citeste()
			return list(self._chei)

	@property
	def data(self):
		return self.chei()

	def getData(self):
		return self.chei()

	def checkService(self, ref):
		"""True if the channel passes through the relay: from the user list or automatically (auto-pass, 0.7.4)."""
		k = cheie(ref)
		return bool(k) and self.fel(k) is not None

	def fel(self, k):
		"""How the channel with list key `k` passes through the relay: "list", "automatic", or None."""
		with self._lacat:
			self._citeste()
			if k in self._chei:
				return "lista"
			pornit, alese = self.automat()
			if pornit and self._automatFaraLacat(k, alese):
				return "automat"
		return None

	def reload(self):
		with self._lacat:
			self._citeste(fortat=True)
			self._verificatAutomat = None
			gol = not self._chei
		self.actualizeazaLegatura(gol)

	# ---- automatic switching (0.7.4)
	def _setareaAutomat(self):
		"""(enabled, CAID set) only from settings (user choice); (False, empty set) without settings (PC
		probes, boot)."""
		if self._automatConf is not None:
			return self._automatConf
		try:
			from Components.config import config
			m = config.misc
			return bool(m.hds_streamrelay_icam.value), caidDinText(m.hds_streamrelay_icam_caid.value)
		except Exception:
			return False, frozenset()

	def automat(self):
		"""(enabled, CAID set): from settings; enabled even with the setting off while SoftCSA is negated (_faraSoftCsa,
		NVC0812A), with systems from settings (empty = factory ones). In negation, only channels learned at playback
		pass (_cuLamedb: lamedb is not read in the zap path)."""
		pornit, alese = self._setareaAutomat()
		if not pornit and self._faraSoftCsa():
			return True, alese or caidDinText(CAID_FABRICA)
		return pornit, alese

	def _numaiNegare(self):
		"""Auto-pass comes only from SoftCSA negation (setting off): without lamedb, with return to direct when SoftCSA
		becomes ready."""
		return not self._setareaAutomat()[0] and self._faraSoftCsa()

	def _softCsaInBinar(self):
		"""Kernel knows SoftCSA on this receiver (status has "receiver" 1). Without status (old binary, PC probes without given
		status): False, so everything as before."""
		return bool(self._softCsaStare().get("receptor"))

	def _faraSoftCsa(self):
		"""NVC0812A: SoftCSA is in the binary, but not ready yet (no module provides CSA-ALT keys via socket): ICAM channels pass
		automatically through the module relay, so they don't remain black."""
		s = self._softCsaStare()
		return bool(s.get("receptor")) and not s.get("gata")

	def _amprentaDe(self, cale):
		try:
			s = os.stat(cale)
		except OSError as e:
			return "lipseste" if e.errno in (errno.ENOENT, errno.ENOTDIR) else None
		return (s.st_size, s.st_mtime_ns, s.st_ino)

	def _improspateazaAutomat(self, alese, fortat=False):
		"""Automatic file and lamedb read again only when changed, checked at most once every
		VERIFICARE_AUTOMAT_S (and immediately when chosen systems changed). Under lock."""
		acum = self._monoton()
		lucrare = self._lamedbLucrare
		if lucrare is not None:
			if not lucrare['gata'].is_set():
				return
			self._lamedbLucrare = None
			if lucrare['cheie'][1] == alese and lucrare.get('valid'):
				self._dinLamedb = lucrare['date']
				self._lamedbPentru = lucrare['cheie']
			else:
				fortat = True
		if self._lamedbPentru is None or self._lamedbPentru[1] != alese:
			fortat = True
		if not fortat and self._verificatAutomat is not None and 0 <= acum - self._verificatAutomat < VERIFICARE_AUTOMAT_S:
			return
		self._verificatAutomat = acum
		self._citesteAutomat()
		amprenta = self._amprentaDe(self.lamedb)
		if self._lamedbPentru != (amprenta, alese):
			if self._lamedbPentru is not None and self._lamedbPentru[1] != alese:
				self._dinLamedb = frozenset()
			if amprenta in ('lipseste', None):
				self._dinLamedb = frozenset()
				self._lamedbPentru = (amprenta, alese)
				return
			lucrare = {'cheie': (amprenta, alese), 'gata': threading.Event(),
				'date': self._dinLamedb, 'valid': True}
			self._lamedbLucrare = lucrare
			cale = self.lamedb

			def citeste():
				t = time.monotonic()
				try:
					lucrare['date'] = citesteLamedb(cale, alese)
					lucrare['valid'] = self._amprentaDe(cale) == amprenta
					_jurnal('lamedb: %d canale cu %s citite pe lucrator (%.0f ms)' % (
						len(lucrare['date']), textCaid(alese), (time.monotonic() - t) * 1000))
				except Exception as e:
					_jurnal('citirea lamedb: %s' % type(e).__name__)
				finally:
					lucrare['gata'].set()
			try:
				threading.Thread(target=citeste, name='hds-releu-lamedb', daemon=True).start()
			except Exception:
				self._lamedbLucrare = None
				self._verificatAutomat = None
				raise
			# On small lists, the snapshot arrives immediately; on slow flash, UI waits at most 5 ms.
			if lucrare['gata'].wait(0.005) and lucrare.get('valid'):
				self._dinLamedb = lucrare['date']
				self._lamedbPentru = lucrare['cheie']
				self._lamedbLucrare = None

	def _citesteAutomat(self):
		amprenta = self._amprentaDe(self.fisierAutomat)
		if self._cititAutomat and amprenta == self._amprentaAutomat:
			return
		if amprenta == "lipseste":
			self._invatate, self._exceptii, self._amprentaAutomat = set(), set(), amprenta
			self._cititAutomat, self.automatNumaiCitire = True, False
			return
		try:
			if amprenta is None or amprenta[0] > MAX_OCTETI:
				raise IOError("fisierul nu se poate citi sau e prea mare")
			with open(self.fisierAutomat, "r", encoding="utf-8", errors="replace") as f:
				randuri = f.read().splitlines()
		except (IOError, OSError) as e:
			# Like the list: an unread file is never overwritten.
			_jurnal("canalele trecute singur nu se pot citi (%s): raman cele de dinainte, fara scriere" % e)
			self._cititAutomat, self.automatNumaiCitire, self._amprentaAutomat = True, True, amprenta
			return
		invatate, exceptii = set(), set()
		for r in randuri:
			r = r.strip().upper()
			if len(r) > 1 and r[0] in "+-" and _CHEIE_SCURTA.match(r[1:]):
				tinta = invatate if r[0] == "+" else exceptii
				if len(tinta) < MAX_CANALE:
					tinta.add(r[1:])
		self._invatate, self._exceptii, self._amprentaAutomat = invatate, exceptii, amprenta
		self._cititAutomat, self.automatNumaiCitire = True, False

	def _scrieAutomat(self, invatate, exceptii):
		"""Automatic file in one go (temporary + fsync + rename); empty = deleted. Under lock."""
		if self.automatNumaiCitire:
			return False
		nou = self.fisierAutomat + ".nou"
		try:
			if not invatate and not exceptii:
				try:
					os.remove(self.fisierAutomat)
				except OSError as e:
					if e.errno != errno.ENOENT:
						raise
			else:
				with open(nou, "w", encoding="utf-8") as f:
					f.write("# Stream Relay, trecerea singura: + canal tinut minte, - canal scos de om (SID:TSID:ONID:NS)\n")
					f.write("".join("+%s\n" % k for k in sorted(invatate)))
					f.write("".join("-%s\n" % k for k in sorted(exceptii)))
					f.flush()
					os.fsync(f.fileno())
				os.replace(nou, self.fisierAutomat)
		except (IOError, OSError) as e:
			_jurnal("canalele trecute singur nu s-au scris: %s" % e)
			try:
				os.remove(nou)
			except OSError:
				pass
			return False
		self._invatate, self._exceptii = set(invatate), set(exceptii)
		self._amprentaAutomat = self._amprentaDe(self.fisierAutomat)
		return True

	def _trecSingure(self, alese):
		"""Short keys that auto-pass now, excluding those removed by the user. Under lock. NVC0812A: when pass comes only
		from SoftCSA negation (setting off), only channels learned at playback: lamedb is not read in the zap path (boot
		zap, when the module hasn't linked yet, and receivers without a module)."""
		if self._numaiNegare():
			self._citesteAutomat()
			return self._invatate - self._exceptii
		self._improspateazaAutomat(alese)
		return (self._invatate | self._dinLamedb) - self._exceptii

	def _automatFaraLacat(self, k, alese):
		"""The channel (list key) auto-passes: remembered or known from lamedb (in negation only remembered), and not removed
		by the user. Under lock."""
		ks = cheieScurta(k)
		if not ks:
			return False
		return ks in self._trecSingure(alese)

	def numarAutomate(self):
		"""How many channels auto-pass now (remembered or from lamedb, excluding those removed by the user)."""
		pornit, alese = self.automat()
		if not pornit:
			return 0
		with self._lacat:
			return len(self._trecSingure(alese))

	def instantaneu(self):
		"""Set of channels passing through the relay now (list + auto-pass), for many consecutive queries (web:
		`key in instantaneu()`), without checking files for every channel."""
		with self._lacat:
			self._citeste()
			pornit, alese = self.automat()
			if pornit:
				return _Instantaneu(self._chei, self._trecSingure(alese))
			return _Instantaneu(self._chei, ())

	def _invata(self, ks):
		"""The channel is remembered (before reboot, so another evUpdatedInfo doesn't pick it up again). -> True if it passes."""
		with self._lacat:
			pornit, alese = self.automat()
			if not pornit:
				return False
			self._trecSingure(alese)     # Automatic file up to date (and lamedb, only with setting enabled).
			if ks in self._exceptii:
				return False
			if ks in self._invatate:
				return True
			if len(self._invatate) >= MAX_CANALE:
				return False
			if not self._scrieAutomat(self._invatate | set([ks]), self._exceptii):
				self._invatate.add(ks)      # Not written: remembered as long as enigma2 runs.
			return True

	# ---- list change
	def pune(self, ref, vrea):
		"""Channel switches via relay (want=True) or no longer switches. -> (success, trece_acum). Does not touch playback.
		Without automatic switching: put in list or removed from there, as until 0.7.4. With it: want=False removes the channel from the
		list and, if it were to switch all by itself, puts it in exceptions; want=True removes it from exceptions and, if it still does not
		switch, puts it in the list. The list file remains only the user's."""
		k = cheie(ref)
		if not k:
			return False, False
		with self._lacat:
			self._citeste()
			pornit, alese = self.automat()
			ks = cheieScurta(k)
			automat = pornit and self._automatFaraLacat(k, alese)
			in_lista = k in self._chei
			if vrea == (in_lista or automat):
				return True, vrea
			chei = list(self._chei)
			if vrea:
				if pornit and ks in self._exceptii:
					if not self._scrieAutomat(self._invatate, self._exceptii - set([ks])):
						return False, False
					automat = self._automatFaraLacat(k, alese)
				if not automat and not in_lista:
					if len(chei) >= MAX_CANALE:
						return False, False
					chei.append(k)
					if not self._scrie(chei):
						return False, False
			else:
				if in_lista:
					chei.remove(k)
					if not self._scrie(chei):
						return False, True
				if automat:
					if not self._scrieAutomat(self._invatate, self._exceptii | set([ks])):
						return False, True
			trece = k in self._chei or (pornit and self._automatFaraLacat(k, alese))
			gol = not self._chei
		self.actualizeazaLegatura(gol)
		return True, trece

	def toggle(self, nav, service):
		"""Add or remove the channel; if it is currently running on the TV, restart it so the change is visible."""
		ok, in_lista = self.pune(service, not self.checkService(service))
		if ok and nav is not None:
			try:
				acum = nav.getCurrentlyPlayingServiceReference()
				if acum is not None and cheie(acum) == cheie(service):
					nav.playService(acum, forceRestart=True)
			except Exception as e:
				_jurnal("canalul nu s-a pornit din nou: %s" % e)
		return ok, in_lista

	# ---- settings
	def configurare(self):
		"""(host, port, intarziere_ms) from settings."""
		if self._configurare is not None:
			return self._configurare
		try:
			from Components.config import config
			m = config.misc
			gazda = gazdaDinAdresa(m.acces_streamrelay_url.value) or "127.0.0.1"
			port = int(m.acces_streamrelay_port.value or PORT_IMPLICIT)
			intarziere = max(0, int(m.acces_streamrelay_delay.value or 0))
		except Exception as e:
			_jurnal("setarile: %s" % e)
			return "127.0.0.1", PORT_IMPLICIT, 0
		if not 0 < port < 65536:
			port = PORT_IMPLICIT
		return gazda, port, min(intarziere, 5000)

	def asculta(self, gazda, port):
		"""True if a program is listening at host:port (relay started)."""
		s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
		s.settimeout(TERMEN_VERIFICARE_S)
		try:
			s.connect((gazda, port))
			return True
		except (OSError, socket.timeout):
			return False
		finally:
			s.close()

	def textRedare(self, ref, nume=None):
		"""Relay reference text for a channel passing through the relay (from list or auto), or None (does not pass, relay
		is not on the receiver)."""
		k = cheie(ref)
		if not k or self.fel(k) is None:
			return None
		return self._textPentru(k, ref, nume)

	def _textPentru(self, k, ref, nume=None):
		gazda, port, _intarziere = self.configurare()
		if gazda not in GAZDE_LOCALE and not releuInRetea(gazda):
			_jurnal("adresa releului %s nu e pe receptor (nici in reteaua de acasa permisa): canalul porneste direct" % gazda)
			return None
		if nume is None:
			nume = _numeCanal(ref)
		return textReleu(k, "127.0.0.1" if gazda == "localhost" else gazda, port, nume)

	def streamrelayChecker(self, playref):
		"""For plugins: (relay reference, True) for a channel passing through the relay (from list or auto), otherwise
		(playref, False)."""
		text = self.textRedare(playref)
		if text is None:
			return playref, False
		from enigma import eServiceReference
		return eServiceReference(text), True

	# ---- link at zap
	def _lista(self):
		if self._extensii is not None:
			return self._extensii
		try:
			from Navigation import Navigation
		except Exception:
			return None
		return Navigation.playServiceExtensions

	def _listaGrup(self):
		if self._extensii is not None:
			return self._extensiiGrup
		try:
			from Navigation import Navigation
		except Exception:
			return None
		return getattr(Navigation, "grupFaraTuner", None)

	def actualizeazaLegatura(self, gol=None):
		"""Zap link only while the list has channels, auto-pass is enabled, or the binary knows SoftCSA (NVC0812A: while
		SoftCSA is negated, auto-pass starts without setting, and status changes without any call from here, when the
		module links or leaves); PMT listener only with auto-pass enabled. Also called by the setting notifier
		(Components/UsageConfig.py). Along with laZap, laGrup is set and removed (Navigation.grupFaraTuner, at the beginning
		of the list)."""
		lista = self._lista()
		if not isinstance(lista, list):
			return
		grup = self._listaGrup()
		if gol is None:
			gol = not self.chei()
		pornit = self.automat()[0]
		if gol and not pornit and not self._softCsaInBinar():
			while laZap in lista:
				lista.remove(laZap)
			while isinstance(grup, list) and laGrup in grup:
				grup.remove(laGrup)
			self._prinReleu = False
		else:
			if laZap not in lista:
				lista.append(laZap)
			if isinstance(grup, list) and laGrup not in grup:
				grup.insert(0, laGrup)
		if not pornit:
			self._opresteUrmarirea()
			self._dezleagaAscultator()

	def _peZap(self, nav, playref):
		"""Zap extension: (playref, asynchronous) or playref unchanged."""
		vechi, self._prinReleu = self._prinReleu, False
		vechiRef, self._refReleu = self._refReleu, None
		self._asteapta = None
		self._eliberare = None
		self._asteptareModul = None     # A new zap: waiting for the module for the old channel no longer matters.
		self._zapLamedb = None
		self._opresteUrmarirea()
		k = cheie(playref)
		# Navigation stops the service before calling this hook. The old
		# connection is no longer available to match against _softEsuate.
		# Consume the original decision only for this synchronous restart.
		trecere, self._trecereSoft = self._trecereSoft, None
		prinReleu = trecere is not None and trecere["nav"] is nav and trecere["k"] == k
		fel = trecere["fel"] if prinReleu else (self.fel(k) if k else None)
		if not prinReleu and k and self._lamedbLucrare is not None:
			# Same relay decision after reading, without holding keys in place.
			self._zapLamedb = (nav, playref, getattr(nav, 'hdsGeneratieZap', None), vechi, vechiRef, self._monoton())
			if self._ceasLamedb is None:
				from enigma import eTimer
				self._ceasLamedb = eTimer()
				self._ceasLamedb.callback.append(self._pasLamedb)
			self._ceasLamedb.start(20, True)
			return playref, True
		if fel is None:
			if k:
				self._urmaresteZap(nav, k)
			return self._direct(nav, playref, vechi, vechiRef)
		if not prinReleu:
			if self._directPrinSoftCsa(nav, k, fel, playref):
				return self._direct(nav, playref, vechi, vechiRef)
			if not vechi and self._asteaptaModulul(nav, playref, k, fel):
				return playref, True
		text = self._textPentru(k, playref)
		if text is None:
			return self._direct(nav, playref, vechi, vechiRef)
		gazda, port, intarziere = self.configurare()
		if not self.asculta("127.0.0.1" if gazda == "localhost" else gazda, port):
			_jurnal("releul nu raspunde la %s:%d: canalul porneste direct" % (gazda, port))
			# Auto-passed channels start directly without a message (098C / 098D are also on simulcrypt channels).
			if fel == "lista":
				self._mesajReleuOprit("127.0.0.1" if gazda == "localhost" else gazda, port)
			return self._direct(nav, playref, vechi, vechiRef)
		if vechi and intarziere > 0:
			self._asteapta = (nav, playref, text, vechiRef, fel)
			self._pornesteCeas(intarziere)
			return playref, True
		if self._reda(nav, text):
			self._prinReleu, self._refReleu = True, k
			self._urmaresteIntoarcerea(nav, playref, k, fel)
			return playref, True
		return self._direct(nav, playref, vechi, vechiRef)

	def _pasLamedb(self):
		asteptare = self._zapLamedb
		if asteptare is None:
			return
		nav, ref, generatie, vechi, vechiRef, inceput = asteptare
		if (getattr(nav, 'hdsGeneratieZap', None) != generatie or
				cheie(nav.getCurrentlyPlayingServiceReference()) != cheie(ref)):
			self._zapLamedb = None
			return
		with self._lacat:
			self._improspateazaAutomat(self.automat()[1])
		if self._lamedbLucrare is not None:
			if self._monoton() - inceput >= 10:
				self._zapLamedb = None
				_jurnal('lamedb inca se citeste: canalul porneste direct, urmarirea PMT ramane activa')
				self._urmaresteZap(nav, cheie(ref))
				continuare = self._direct(nav, ref, vechi, vechiRef)
				if not isinstance(continuare, tuple):
					_pornesteDirect(nav, continuare)
				return
			self._ceasLamedb.start(20, True)
			return
		self._zapLamedb = None
		self._prinReleu, self._refReleu = vechi, vechiRef
		nav.playService(ref, checkParentalControl=False, forceRestart=True)

	def _direct(self, nav, playref, vechi, vechiRef):
		"""Channel starts directly (on tuner). If the zap comes from a channel played via relay, the relay's 8001 session still
		holds the tuner for a few moments: the relay only now finds out the player has left and closes its request afterwards,
		and the new service would find the tuner busy ("Tuner is busy", SF8008 probe receiver with a single satellite tuner, 11.11.2026). On another
		transponder, the start is postponed until the session releases it (checked at ELIBERARE_PAS_MS, at most ELIBERARE_MAX_S),
		like when leaving DAB/T2 channels (Hds/DabT2/pornire.py). -> playref or (playref, True) when postponed."""
		if not vechi or not vechiRef or _acelasiTransponder(cheie(playref) or "", vechiRef):
			return playref
		if not _sesiuni8001(vechiRef):
			return playref
		# Player has already left the relay (stopService before extensions): the old session has no one to give the stream to,
		# so it stops immediately; if the server still holds it (another client on the same channel), it waits.
		_opreste8001(vechiRef)
		if not _sesiuni8001(vechiRef):
			return playref
		_jurnal("astept ca releul sa lase tunerul (%s) inainte de %s" % (vechiRef, cheie(playref)))
		self._eliberare = (nav, playref, vechiRef, time.time() + ELIBERARE_MAX_S)
		if self._ceasEliberare is None:
			from enigma import eTimer
			self._ceasEliberare = eTimer()
			self._ceasEliberare.callback.append(self._pasEliberare)
		self._ceasEliberare.start(ELIBERARE_PAS_MS, True)
		return playref, True

	def _pasEliberare(self):
		e = self._eliberare
		if e is None:
			return
		nav, playref, vechiRef, pana = e
		try:
			acum = nav.getCurrentlyPlayingServiceReference()
		except Exception:
			acum = None
		if acum is None or cheie(acum) != cheie(playref):
			self._eliberare = None      # Another zap in the meantime: it takes care of the tuner.
			return
		if _sesiuni8001(vechiRef) and time.time() < pana:
			self._ceasEliberare.start(ELIBERARE_PAS_MS, True)
			return
		self._eliberare = None
		_pornesteDirect(nav, playref)

	def _releuTelevizorului(self):
		"""Key of the channel whose relay 8001 session is still the TV's: the channel currently played via relay, or, in
		the window after leaving it (postponed start: _eliberare, _asteapta), the old channel. None otherwise."""
		if self._prinReleu and self._refReleu:
			return self._refReleu
		for a, i in ((self._eliberare, 2), (self._asteapta, 3)):
			if a is not None and len(a) > i and a[i]:
				return a[i]
		return None

	def _peGrup(self, nav, grup, inregistrare):
		"""Alternative group extension without a free alternative (Navigation.grupFaraTuner). Usually, the zap on the group
		passes even without it: the channel on the TV is the one ignored during selection, and the tuner held only by the relay
		session counts as free (lib/dvb/dvb.cpp, hdscedare::liveOnly); then _peZap / _direct stop the session. It does not
		pass when the same channel requests it via relay and a device in the house (multiple sessions on the
		receiver, which server8001.la_grup does not touch) or in the window after leaving a channel via relay (navigation is
		already on the new channel). Same rule as in _direct: at zap, when a DVB alternative is on another transponder, the relay
		channel's 8001 sessions stop immediately. On a recording, nothing: the channel via relay is the TV, which holds its
		tuner, like on any channel. -> True if something stopped."""
		if inregistrare:
			return False
		vechiRef = self._releuTelevizorului()
		if not vechiRef or not _sesiuni8001(vechiRef):
			return False
		alternative = [k for k in (cheie(t) for t in nav.alternativeDvb(grup)) if k]
		if not any(not _acelasiTransponder(k, vechiRef) for k in alternative):
			return False
		_jurnal("televizorul cere grupul de alternative (%s): opresc sesiunea 8001 a releului (%s)" % (
			", ".join(alternative)[:300], vechiRef))
		_opreste8001(vechiRef)
		return True

	def _mesajReleuOprit(self, gazda, port):
		"""On the TV, why the channel from the list starts without relay (motivReleu); the same reason is shown again only
		after REPETARE_MESAJ_S, so that zaps through the list don't bring it up for every channel. No error stops the zap."""
		try:
			motiv = motivReleu(gazda, port, self._module)
			acum = self._ceasMesaj()
			vechi, cand = self._ultimulMesaj
			if motiv == vechi and 0 <= acum - cand < REPETARE_MESAJ_S:
				return
			self._ultimulMesaj = (motiv, acum)
			self._anunta(motiv + " " + _t(TEXT_PORNESTE_DIRECT))
		except Exception as e:
			_jurnal("mesajul releului: %r" % (e,))

	def _reda(self, nav, text):
		from enigma import eServiceReference
		pnav = getattr(nav, "pnav", None)
		if pnav is None:
			return False
		_tvPrinReleu(text)
		rez = pnav.playService(eServiceReference(text))
		if rez:
			_jurnal("playerul nu porneste prin releu (%s): canalul porneste direct" % rez)
			return False
		return True

	def _pornesteCeas(self, ms):
		if self._ceas is None:
			from enigma import eTimer
			self._ceas = eTimer()
			self._ceas.callback.append(self._dupaIntarziere)
		self._ceas.start(ms, True)

	def _dupaIntarziere(self):
		a, self._asteapta = self._asteapta, None
		if a is None:
			return
		nav, playref, text = a[:3]
		# Another zap in the meantime: nothing.
		acum = nav.getCurrentlyPlayingServiceReference()
		if acum is None or cheie(acum) != cheie(playref):
			return
		if self._reda(nav, text):
			self._prinReleu, self._refReleu = True, cheie(playref)
			self._urmaresteIntoarcerea(nav, playref, cheie(playref), a[4] if len(a) > 4 else None)
		else:
			_pornesteDirect(nav, playref)

	# ---- SoftCSA (0.7.4): CSA-ALT channels directly, without relay
	def _softCsaStare(self):
		"""Status from the kernel (Components/HdsSoftCsa.stare); {} when reading fails. No error stops the zap."""
		try:
			if self._softcsa is not None:
				return dict(self._softcsa[0]() or {})
			from Components import HdsSoftCsa
			return HdsSoftCsa.stare()
		except Exception as e:
			_jurnal("starea SoftCSA: %r" % (e,))
			return {}

	def _stareServiciu(self, ref):
		try:
			if self._softcsa is not None and len(self._softcsa) > 2:
				return dict(self._softcsa[2](ref) or {})
			from Components import HdsSoftCsa
			return HdsSoftCsa.serviciu(ref)
		except Exception:
			return {}

	def _peServiciu(self):
		if self._softcsa is not None:
			return len(self._softcsa) > 2
		try:
			from Components.HdsSoftCsa import optimizare
			from enigma import hdsAccesServiciu
			return optimizare("hds_acces_releu_serviciu") and callable(hdsAccesServiciu)
		except ImportError:
			return False

	def _softCsaDovedit(self, ref=None):
		"""Proof for the requested channel; old module remains chosen via settings."""
		s = self._softCsaStare()
		if s.get("dmxcsa"):
			return True
		if self._peServiciu():
			d = self._stareServiciu(ref)
			return bool(s.get("gata") and d.get("pes_bune", 0) and d.get("pachete", 0)
				and 0 <= d.get("cw_varsta_ms", -1) < 20000)
		return bool(s.get("gata") and s.get("dovedit"))

	def _csaAltNucleu(self, ref):
		"""What the kernel knows about the channel: 2 words arrived, 1 CSA-ALT, 0 no, -1 unknown."""
		try:
			if self._softcsa is not None:
				return int(self._softcsa[1](ref))
			from Components import HdsSoftCsa
			return HdsSoftCsa.canalCsaAlt(ref)
		except Exception:
			return -1

	def _esteIcam(self, k):
		"""Channel from the list is ICAM: remembered by auto-pass or from lamedb with chosen systems (factory 098C,
		098D when setting is off). Does not look at user exceptions: they only say "not automatically"."""
		ks = cheieScurta(k)
		if not ks:
			return False
		pornit, alese = self.automat()
		if not alese:
			alese = caidDinText(CAID_FABRICA)
		with self._lacat:
			self._improspateazaAutomat(alese)
			return ks in self._invatate or ks in self._dinLamedb

	def _incearcaNecunoscut(self, canal):
		if canal != -1:
			return False
		try:
			from Components.config import config
			return bool(config.misc.hds_streamrelay_necunoscute.value)
		except (ImportError, AttributeError, KeyError):
			return False

	def _directPrinSoftCsa(self, nav, k, fel, playref):
		"""SoftCSA decision below; when the channel starts directly, loop guard (PazaBuclei) monitors if the loop writes to the
		decoder and, if not, switches it to the local 8001 stream."""
		direct = self._directPrinSoftCsaFaraPaza(nav, k, fel, playref)
		if direct == "dmxcsa":
			return True  # no SoftCSA loop to monitor
		if direct:
			try:
				pazaBuclei().armeaza(nav, playref, self)
			except Exception as e:
				_jurnal("paza buclei SoftCSA: %r" % (e,))
		return direct

	def _directPrinSoftCsaFaraPaza(self, nav, k, fel, playref):
		"""Zap bypasses the relay: SoftCSA ready and channel CSA-ALT (auto-passed, so ICAM; from list, only if
		ICAM or kernel saw it as CSA-ALT), and words arrived (on channel or from module) or direct trial from
		current link hasn't been done yet. A row in the log."""
		s = self._softCsaStare()
		if s.get("dmxcsa"):
			if fel == "lista" and not self._esteIcam(k) and self._csaAltNucleu(playref) < 1:
				return False
			return "dmxcsa"
		if self._peServiciu():
			return self._directDupaProgres(nav, k, fel, playref, s)
		if not s.get("gata"):
			return False
		canal = self._csaAltNucleu(playref)
		necunoscut = fel == "lista" and self._incearcaNecunoscut(canal) and not self._esteIcam(k)
		if fel == "lista" and canal < 1 and not self._esteIcam(k) and not necunoscut:
			return False
		ks = cheieScurta(k) or k
		if canal == 2 or (s.get("dovedit") and not necunoscut):
			_jurnal("SoftCSA: canalul %s (%s) porneste direct, fara releu (%s)" % (ks, fel,
				"au venit cuvinte pentru el" if canal == 2 else "modulul da cuvintele CSA-ALT"))
			return True
		legatura = s.get("conexiune")
		if necunoscut and k in self._softNecunoscuteEsuate and self._softNecunoscuteEsuate[k] == legatura:
			return False
		if legatura == self._softFaraCuvinte:
			return False                # Trial from current link didn't bring words: relay, as before.
		self._incercareSoft = (nav, k, legatura)
		if self._ceasSoft is None:
			from enigma import eTimer
			self._ceasSoft = eTimer()
			self._ceasSoft.callback.append(self._verificaIncercareSoft)
		self._ceasSoft.start(INCERCARE_SOFTCSA_S * 1000, True)
		_jurnal("SoftCSA: canalul %s (%s) porneste direct, incercare de %d s: modulul n-a dat inca niciun cuvant" % (ks,
			fel, INCERCARE_SOFTCSA_S))
		return True

	def _directDupaProgres(self, nav, k, fel, ref, s):
		if not s.get("gata"):
			return False
		if fel == "lista" and self._csaAltNucleu(ref) < 1 and not self._esteIcam(k):
			return False
		d = self._stareServiciu(ref)
		legatura = d.get("conexiune")
		if (k, legatura) in self._softEsuate:
			return False
		self._softImagine = False
		self._incercareSoft = {"nav": nav, "k": k, "fel": fel, "legatura": legatura, "t": self._monoton(),
			"inceput": d, "primul_cw": None}
		self._leagaAscultator(nav)
		if self._ceasSoft is None:
			from enigma import eTimer
			self._ceasSoft = eTimer()
			self._ceasSoft.callback.append(self._verificaIncercareSoft)
		self._ceasSoft.start(500, True)
		return True

	def _verificaProgresSoft(self, i):
		nav, k = i["nav"], i["k"]
		ref = nav.getCurrentlyPlayingServiceReference()
		if ref is None or cheie(ref) != k or self._prinReleu or _timeshiftActiv(nav):
			return
		try:
			if nav.getRecordings():
				return
		except AttributeError:
			pass
		except Exception:
			return
		try:
			from Screens.InfoBar import InfoBar
			if getattr(getattr(InfoBar.instance, "session", None), "pipshown", False):
				return
		except (ImportError, AttributeError):
			pass
		try:
			from enigma import eStreamServer
			if eStreamServer.getInstance().getConnectedClients():
				return
		except (ImportError, AttributeError):
			pass
		except Exception:
			return
		s = self._softCsaStare()
		d = self._stareServiciu(ref)
		if d.get("conexiune"):
			if i["legatura"] is None:
				i["legatura"] = d["conexiune"]
			elif d["conexiune"] != i["legatura"]:
				return
		first = i["inceput"]
		if self._softImagine or (d.get("pes_bune", 0) > first.get("pes_bune", 0)
				and d.get("pachete", 0) > first.get("pachete", 0)):
			return
		acum = self._monoton()
		if 0 <= d.get("cw_varsta_ms", -1) < 20000 and d.get("cuvinte", 0) > first.get("cuvinte", 0):
			if i["primul_cw"] is None:
				i["primul_cw"] = acum
		# A relay cannot supply a control word that the module has not supplied.
		# With fresh words, give local decoding a budget derived from this service's ECM time.
		buget = max(3.0, min(12.0, d.get("ecm_ms", 0) / 1000.0 * 3 + 2.0))
		fara_progres = i["primul_cw"] is not None and acum - i["primul_cw"] >= buget
		if not fara_progres:
			if acum - i["t"] < 20 and s.get("gata"):
				self._incercareSoft = i
				self._ceasSoft.start(500, True)
			return
		# Every attempted route change concerns one service and one connection only.
		if self._csaAltNucleu(ref) == 0:
			return
		gazda, port, _ = self.configurare()
		gazda = "127.0.0.1" if gazda == "localhost" else gazda
		if not releuPermis(gazda) or not self.asculta(gazda, port):
			return
		if len(self._softEsuate) >= 64:
			self._softEsuate.clear()
		self._softEsuate.add((k, i["legatura"]))
		_jurnal("SoftCSA: fara progres dupa %.1f s, o singura incercare prin releu pe %s" % (
			acum - i["t"], cheieScurta(k) or k))
		self._trecereSoft = i
		try:
			nav.playService(ref, checkParentalControl=False, forceRestart=True)
		except Exception as e:
			_jurnal("trecerea dupa progres: %s" % e)
		finally:
			self._trecereSoft = None

	def _verificaIncercareSoft(self):
		"""After INCERCARE_SOFTCSA_S from direct start on trial: without any word (neither on channel nor from
		module) and with ECM not saying "not CSA-ALT", the channel starts again via relay, and the link is remembered."""
		i, self._incercareSoft = self._incercareSoft, None
		if isinstance(i, dict):
			return self._verificaProgresSoft(i)
		if i is None:
			return
		nav, k, legatura = i
		acum = nav.getCurrentlyPlayingServiceReference()
		if acum is None or cheie(acum) != k or self._prinReleu or _timeshiftActiv(nav):
			return
		s = self._softCsaStare()
		canal = self._csaAltNucleu(acum)
		necunoscut = self._incearcaNecunoscut(canal) and not self._esteIcam(k)
		if (s.get("dovedit") and not necunoscut) or canal in (0, 2) or s.get("conexiune") != legatura:
			return                      # Words arrived, channel is not CSA-ALT (works on board) or another module linked.
		if necunoscut:
			if len(self._softNecunoscuteEsuate) >= 256:
				self._softNecunoscuteEsuate.pop(next(iter(self._softNecunoscuteEsuate)))
			self._softNecunoscuteEsuate[k] = legatura
		else:
			self._softFaraCuvinte = legatura
		ks = cheieScurta(k) or k
		gazda, port, _intarziere = self.configurare()
		gazda = "127.0.0.1" if gazda == "localhost" else gazda
		if not releuPermis(gazda) or not self.asculta(gazda, port):
			_jurnal("SoftCSA: niciun cuvant CSA-ALT in %d s pe %s, iar releul nu raspunde: canalul ramane direct" % (
				INCERCARE_SOFTCSA_S, ks))
			return
		_jurnal("SoftCSA: niciun cuvant CSA-ALT in %d s pe %s: canalul trece prin releu" % (INCERCARE_SOFTCSA_S, ks))
		try:
			nav.playService(acum, checkParentalControl=False, forceRestart=True)
		except Exception as e:
			_jurnal("canalul nu s-a pornit din nou prin releu: %s" % e)

	# ---- first zap after boot: module not yet linked (WCR, FIRST ZAP AFTER BOOT, above)
	def _asteaptaModulul(self, nav, playref, k, fel):
		"""SoftCSA is in the binary, but no module has linked since boot (connection 0), and the local relay is listening, so
		the module is running and will link in the next moment: ICAM channel does not start now via relay, but waits for linking
		at most ASTEPTARE_MODUL_S (once per boot). -> True when waiting (zap is asynchronous)."""
		if self._modulAsteptat:
			return False
		s = self._softCsaStare()
		if s.get("gata") or not s.get("receptor") or not s.get("biblioteca") or s.get("client"):
			return False
		try:
			if int(s.get("conexiune") or 0):
				return False            # A module has linked since boot: it is not the boot.
		except (TypeError, ValueError):
			return False
		canal = self._csaAltNucleu(playref)
		if fel == "lista" and canal < 1 and not self._esteIcam(k) and not self._incearcaNecunoscut(canal):
			return False
		gazda, port, _intarziere = self.configurare()
		gazda = "127.0.0.1" if gazda == "localhost" else gazda
		if not releuPermis(gazda) or not self.asculta(gazda, port):
			return False                # No relay listening: nothing to expect.
		self._modulAsteptat = True
		acum = self._monoton()
		self._asteptareModul = [nav, playref, k, fel, acum + ASTEPTARE_MODUL_S, acum + TRECERE_TARZIE_S, False]
		self._pornesteCeasModul(PAS_MODUL_MS)
		_jurnal("SoftCSA: canalul %s (%s) asteapta legarea modulului de acces, cel mult %d s, inainte de releu" % (
			cheieScurta(k) or k, fel, ASTEPTARE_MODUL_S))
		return True

	def _urmaresteIntoarcerea(self, nav, playref, k, fel):
		"""NVC0812A: channel started via relay only from SoftCSA denial (setting off, not from list). If a module links
		with CSA-ALT keys in TRECERE_TARZIE_S (image module restart, with its relay already started), the channel
		starts once directly, as at late switch from boot (_moduleStep, on relay)."""
		if fel != "automat" or self._asteptareModul is not None or not self._numaiNegare():
			return
		acum = self._monoton()
		self._asteptareModul = [nav, playref, k, fel, acum, acum + TRECERE_TARZIE_S, True]
		self._pornesteCeasModul(PAS_TRECERE_MS)

	def _pornesteCeasModul(self, ms):
		if self._ceasModul is None:
			from enigma import eTimer
			self._ceasModul = eTimer()
			self._ceasModul.callback.append(self._pasModul)
		self._ceasModul.start(ms, True)

	def _pasModul(self):
		"""Wait clock: module linked -> SoftCSA path (direct); deadline passed -> via relay, as before, then, if the module
		links until TRECERE_TARZIE_S, the channel starts once again (switches directly via _onZap). Another zap,
		timeshift or channel left the relay: nothing."""
		a = self._asteptareModul
		if a is None:
			return
		nav, playref, k, fel, termen, termen_trecere, pe_releu = a
		try:
			acum_ref = nav.getCurrentlyPlayingServiceReference()
		except Exception:
			acum_ref = None
		if acum_ref is None or cheie(acum_ref) != k:
			self._asteptareModul = None
			return
		ks = cheieScurta(k) or k
		s = self._softCsaStare()
		gata = bool(s.get("gata"))
		if not pe_releu:
			if gata:
				self._asteptareModul = None
				_jurnal("SoftCSA: modulul s-a legat, canalul %s nu mai trece prin releu" % ks)
				if self._directPrinSoftCsa(nav, k, fel, playref):
					_pornesteDirect(nav, playref)
				else:
					self._pornestePrinReleu(nav, playref, k, fel)
				return
			if s.get("client"):
				# Bound, but without protocol 3 and extended words: SoftCSA will not be ready, relay in place, no late pass.
				self._asteptareModul = None
				_jurnal("SoftCSA: modulul s-a legat fara protocolul 3 si cuvintele extinse: canalul %s porneste prin releu" % ks)
				self._pornestePrinReleu(nav, playref, k, fel)
				return
			if self._monoton() < termen:
				self._pornesteCeasModul(PAS_MODUL_MS)
				return
			_jurnal("SoftCSA: modulul nu s-a legat in %d s: canalul %s porneste prin releu" % (ASTEPTARE_MODUL_S, ks))
			if self._pornestePrinReleu(nav, playref, k, fel):
				a[6] = True
				self._pornesteCeasModul(PAS_TRECERE_MS)
			else:
				self._asteptareModul = None
			return
		if not self._prinReleu or self._refReleu != k or _timeshiftActiv(nav):
			self._asteptareModul = None
			return
		if gata:
			self._asteptareModul = None
			_jurnal("SoftCSA: modulul s-a legat tarziu: canalul %s trece direct, fara releu" % ks)
			try:
				nav.playService(acum_ref, checkParentalControl=False, forceRestart=True)
			except Exception as e:
				_jurnal("canalul nu s-a pornit din nou direct: %s" % e)
			return
		if self._monoton() >= termen_trecere:
			self._asteptareModul = None
			return
		self._pornesteCeasModul(PAS_TRECERE_MS)

	def _pornestePrinReleu(self, nav, playref, k, fel):
		"""Relay part of _peZap, for a delayed start: via relay if possible, otherwise direct (base player). -> True when
		the channel is currently running via relay."""
		text = self._textPentru(k, playref)
		if text is None:
			_pornesteDirect(nav, playref)
			return False
		gazda, port, _intarziere = self.configurare()
		gazda = "127.0.0.1" if gazda == "localhost" else gazda
		if not self.asculta(gazda, port):
			_jurnal("releul nu raspunde la %s:%d: canalul porneste direct" % (gazda, port))
			if fel == "lista":
				self._mesajReleuOprit(gazda, port)
			_pornesteDirect(nav, playref)
			return False
		if self._reda(nav, text):
			self._prinReleu, self._refReleu = True, k
			return True
		_pornesteDirect(nav, playref)
		return False

	# ---- automatic switching: learning during playback (0.7.4)
	def _urmaresteZap(self, nav, k):
		"""After a direct zap, with automatic switching on: listener finds out from PMT the channel CAIDs (once per
		zap, at most FEREASTRA_ZAP_S). Without socket and without files here: normal zaps cost nothing."""
		if not self.automat()[0]:
			return
		ks = cheieScurta(k)
		if not ks or ks in self._exceptii:
			return
		if self._softCsaDovedit(k):
			return                      # SoftCSA: ICAM channel remains direct, does not move to relay.
		if not self._leagaAscultator(nav):
			return
		self._areImagine = False
		self._urmarit = [nav, k, ks, self._monoton(), 0]

	def _opresteUrmarirea(self):
		self._urmarit = None
		if self._ceasIcam is not None:
			self._ceasIcam.stop()

	def _leagaAscultator(self, nav):
		ev = getattr(nav, "event", None)
		if not isinstance(ev, list):
			return False
		if self._navEv is not None and self._navEv is not ev:
			self._dezleagaAscultator()
		if self._laEveniment not in ev:
			ev.append(self._laEveniment)
		self._navEv = ev
		return True

	def _dezleagaAscultator(self):
		ev, self._navEv = self._navEv, None
		if ev is not None:
			while self._laEveniment in ev:
				ev.remove(self._laEveniment)

	def _laEveniment(self, ev):
		"""nav.event: image arrived and PMT read for the channel started directly. Restart is not done here (event
		list is now being traversed), but from the _decide clock."""
		if isinstance(self._incercareSoft, dict):
			try:
				from enigma import iPlayableService as P
				i = self._incercareSoft
				if (ev in _evenimenteImagine(P)
						and cheie(i["nav"].getCurrentlyPlayingServiceReference()) == i["k"]):
					self._softImagine = True
			except (ImportError, AttributeError):
				pass
		u = self._urmarit
		if u is None:
			return
		try:
			from enigma import iPlayableService as P
		except ImportError:
			return
		if ev in _evenimenteImagine(P):
			self._areImagine = True
			return
		if ev != P.evUpdatedInfo or u[4]:
			return
		nav, k, ks = u[0], u[1], u[2]
		if not 0 <= self._monoton() - u[3] < FEREASTRA_ZAP_S or cheie(nav.getCurrentlyPlayingServiceReference()) != k:
			self._urmarit = None
			return
		# A "no" response does not end tracking (only a decision or end of window): with PIDs remembered, the first
		# evUpdatedInfo comes before the PMT, with CAIDs only from lamedb (lib/dvb/pmt.cpp, getProgramInfo: program
		# from memory), so a Sky channel without C: seems free until the real PMT arrives.
		_criptat, caids, video = _caidServiciu(nav)
		if not caids:
			return
		pornit, alese = self.automat()
		potrivire = potrivireCaid(caids, alese) if pornit else 0
		if not potrivire or video <= 0:
			return                      # Other system or radio (for now): keep listening until the end of the window.
		if potrivire == 2 and (not SIMULCRYPT_FARA_IMAGINE or self._areImagine):
			self._urmarit = None        # simulcrypt: remains direct (or is already seen as direct).
			return
		u[4] = potrivire
		self._pornesteCeasIcam(0 if potrivire == 1 else ASTEAPTA_IMAGINE_MS)

	def _pornesteCeasIcam(self, ms):
		if self._ceasIcam is None:
			from enigma import eTimer
			self._ceasIcam = eTimer()
			self._ceasIcam.callback.append(self._hotaraste)
		self._ceasIcam.start(ms, True)

	def _hotaraste(self):
		"""Tracked channel passes through relay: remembered, then started again (Navigation.playService -> _peZap now sees it
		as automatic). Nothing if image arrived in the meantime (simulcrypt), other zap, timeshift, or relay is not listening."""
		u = self._urmarit
		if u is None or not u[4]:
			return                      # Clock left over from another zap: current tracking decided nothing.
		self._urmarit = None
		nav, k, ks, _ora, potrivire = u
		if potrivire == 2 and (self._areImagine or _inaltimeVideo(nav) > 0):
			return
		acum = nav.getCurrentlyPlayingServiceReference()
		if acum is None or cheie(acum) != k or self._prinReleu or _timeshiftActiv(nav):
			return
		if isinstance(self._incercareSoft, dict) and self._incercareSoft.get("k") == k:
			return
		if self._softCsaDovedit(acum):
			_jurnal("SoftCSA: canalul %s ramane direct, nu trece prin releu" % ks)
			return
		gazda, port, _intarziere = self.configurare()
		gazda = "127.0.0.1" if gazda == "localhost" else gazda
		if not releuPermis(gazda) or not self.asculta(gazda, port):
			return
		if not self._invata(ks):
			return
		_jurnal("canalul %s (%s) trece singur prin releu de acum" % (ks, "ICAM" if potrivire == 1 else "fara imagine directa"))
		try:
			# Channel already running: no second parental code prompt.
			nav.playService(acum, checkParentalControl=False, forceRestart=True)
		except Exception as e:
			_jurnal("canalul nu s-a pornit din nou prin releu: %s" % e)


class _Instantaneu(object):
	"""Channels that pass through relay at some point (list + single pass), for `key in ...` without files."""

	def __init__(self, chei, automate):
		self._chei = frozenset(chei)
		self._automate = frozenset(automate)

	def __contains__(self, k):
		if k in self._chei:
			return True
		return bool(self._automate) and cheieScurta(k) in self._automate

	def __len__(self):
		return len(self._chei) + len(self._automate)


def _evenimenteImagine(P):
	"""Events indicating the decoder is outputting an image (as in Components/HdsCulegereCanale.py)."""
	return tuple(x for x in (getattr(P, n, None) for n in ("evVideoSizeChanged", "evVideoProgressiveChanged",
		"evVideoFramerateChanged", "evVideoGammaChanged")) if x is not None)


def _caidServiciu(nav):
	"""(sIsCrypted, CAIDs, video PID) of the currently played service, from PMT; (-1, [], -1) while unknown."""
	try:
		from enigma import iServiceInformation as I
		s = nav.getCurrentService()
		info = s and s.info()
		if info is None:
			return -1, [], -1
		obiect = info.getInfoObject(I.sCAIDs)
		caids = [int(v) & 0xFFFF for v in obiect] if isinstance(obiect, (list, tuple)) else []
		return info.getInfo(I.sIsCrypted), [c for c in caids if c], info.getInfo(I.sVideoPID)
	except Exception as e:
		_jurnal("CAID-urile canalului: %r" % (e,))
		return -1, [], -1


def _inaltimeVideo(nav):
	"""Image height from decoder (sVideoHeight), 0 when unknown; second proof of image, as in
	Components/HdsEcranNegru.py on receivers without frame counter."""
	try:
		from enigma import iServiceInformation as I
		s = nav.getCurrentService()
		info = s and s.info()
		return int(info.getInfo(I.sVideoHeight)) if info is not None else 0
	except Exception:
		return 0


def _timeshiftActiv(nav):
	try:
		s = nav.getCurrentService()
		ts = s and s.timeshift()
		return bool(ts and ts.isTimeshiftActive())
	except Exception:
		return False


ELIBERARE_PAS_MS = 100          # Leaving a channel via relay: how often to check if the 8001 session has left.
ELIBERARE_MAX_S = 3.0           # ... at most this much; then the channel starts anyway.


def _sesiuni8001(ref):
	"""How many image stream server sessions (Hds/DabT2/server8001.py) still hold the `ref` channel; 0 when it cannot
	be determined (no server: nothing to expect)."""
	try:
		from Hds.DabT2 import server8001
		return int(server8001.sesiuni_deschise(ref) or 0)
	except Exception:
		return 0


def _opreste8001(ref):
	"""Stream server sessions on channel `ref` stopped on the spot (server8001.opreste_sesiunile). Does not throw."""
	try:
		from Hds.DabT2 import server8001
		return server8001.opreste_sesiunile(ref)
	except Exception as e:
		_jurnal("oprirea sesiunii 8001 a releului: %r" % (e,))
		return 0


def _tvPrinReleu(text):
	"""LOT2212E: the image stream server learns which channel the TV plays through a relay, so the sessions it leaves behind
	can be stopped later, when a tuner is needed (server8001.tv_prin_releu). Does not throw."""
	try:
		from Hds.DabT2 import server8001
		server8001.tv_prin_releu(text)
	except Exception as e:
		_jurnal("canalul prin releu, la serverul 8001: %r" % (e,))


def _acelasiTransponder(a, b):
	"""Two DVB channel keys on the same transponder (TSID, ONID, namespace): tuner is shared, nothing to expect."""
	pa, pb = str(a or "").split(":"), str(b or "").split(":")
	if len(pa) < 7 or len(pb) < 7:
		return False
	try:
		return all(int(pa[i] or "0", 16) == int(pb[i] or "0", 16) for i in (4, 5, 6))
	except ValueError:
		return False


def _pornesteDirect(nav, playref):
	"""After a failed relay start: direct channel, no extensions (base player)."""
	try:
		nav.pnav.playService(playref)
	except Exception as e:
		_jurnal("canalul nu a pornit: %s" % e)


def _numeCanal(ref):
	try:
		from ServiceReference import ServiceReference
		return ServiceReference(ref).getServiceName() or ""
	except Exception:
		return ""


# ------------------------------------------------------------------ SoftCSA loop guard (SCB0112A)

def _numar(text):
	try:
		return float(text)
	except (TypeError, ValueError):
		return None


def citesteStatBucle(dosar=None):
	"""SoftCSA loops currently running: files <folder>/hds-inregistrare-<fir>.stat (lib/base/filepush.cpp) with target=dvr
	and running=1, as dictionaries with numerical values. Without last.stat (loop stopped) and without .tmp."""
	dosar = dosar or DOSAR_STAT
	rez = []
	try:
		nume = os.listdir(dosar)
	except OSError:
		return rez
	for n in nume:
		if not n.startswith("hds-inregistrare-") or not n.endswith(".stat") or n == "hds-inregistrare-ultima.stat":
			continue
		try:
			with open(os.path.join(dosar, n), "r") as f:
				text = f.read(4096)
		except (IOError, OSError, UnicodeDecodeError):
			continue
		d = {}
		for rand in text.split("\n"):
			if "=" in rand:
				c, v = rand.split("=", 1)
				d[c.strip()] = v.strip()
		if d.get("target") != "dvr" or d.get("running") != "1":
			continue
		s = {"fisier": n, "generic": d.get("path") == "generic"}
		for c in ("seconds", "reads", "writes", "loop_full", "bytes"):
			s[c] = _numar(d.get(c))
		rez.append(s)
	return rez


def progresBucla(stari, varsta_max_s):
	"""Current zap loop (newest, started at most varsta_max_s ago): (reads, writes taken by dvr, whole seconds
	refused, loop age in seconds) or None. On the usual path, writes are the actual writes taken; on HiSilicon, writes also count refused
	attempts (EAGAIN = loop_full), so they are subtracted."""
	alese = [s for s in stari if s.get("seconds") is not None and s["seconds"] <= varsta_max_s
		and s.get("reads") is not None and s.get("writes") is not None]
	if not alese:
		return None
	s = min(alese, key=lambda x: x["seconds"])
	refuzate = int(s.get("loop_full") or 0)
	scrieri = int(s["writes"]) if s["generic"] else max(0, int(s["writes"]) - refuzate)
	return int(s["reads"]), scrieri, refuzate, float(s["seconds"])


def hotarareBucla(progres, scurs_s, stiuta):
	"""What the guard does on a read: "flux" (channel switches to local stream), "merge" (dvr takes it), "gata" (not a loop or
	time has passed), "asteapta". `stiuta`: on this receiver, the loop didn't write last time either. The decision time is the
	loop age, not the time since zap: the loop can start anytime in PAZA_MAX_S."""
	if progres is None:
		return "gata" if scurs_s >= PAZA_MAX_S else "asteapta"
	citiri, scrieri, refuzate, varsta = progres
	if scrieri > 0:
		return "merge"
	if citiri > 0 and ((stiuta and refuzate >= 1) or (varsta >= PAZA_REFUZ_S and refuzate >= PAZA_REFUZURI)):
		return "flux"
	return "gata" if scurs_s >= PAZA_MAX_S else "asteapta"


def referintaFluxLocal(ref, nume="", port=None):
	"""4097 reference playing DVB channel `ref` from the image stream server (127.0.0.1:8001/<reference>), in the
	format manually set at AS345; None for non-DVB channels."""
	text = ref if isinstance(ref, str) else ref.toString()
	p = text.split(":")
	if cheie(text) is None:
		return None
	baza = ":".join(p[:10]) + ":"
	url = "http%%3a//127.0.0.1%%3a%d/%s" % (port or FLUX_LOCAL_PORT, baza.replace(":", "%3a"))
	nume = (nume or "").replace(":", " ").replace("\n", " ").strip()
	return "4097:0:%s:%s:%s:%s:%s:0:0:0:%s:%s" % (p[2], p[3], p[4], p[5], p[6], url, nume)


def optiuneFluxLocal():
	"""config.misc.hds_softcsa_flux_local (Components/UsageConfig.py); Yes when the setting is missing (file copied alone
	to an older receiver)."""
	try:
		from Components.config import config
		return bool(config.misc.hds_softcsa_flux_local.value)
	except (ImportError, AttributeError, KeyError):
		return True


_BUCLA_NU_SCRIE = [False]           # On this receiver, the loop did not write to the decoder (until interface restart).


class PazaBuclei(object):
	"""After zap, at most PAZA_MAX_S (at 1 s, then at 3 s): if the channel's SoftCSA loop writes nothing to the decoder, the channel switches to local
	stream 8001. A single object per process (pazaBuclei()); the listener stays in nav.event."""

	def __init__(self, monoton=None, dosar=None, reda=None):
		self._monoton = monoton or time.monotonic
		self._dosar = dosar
		self._redaFunc = reda           # Probes return their own function.
		self._nav = None
		self._ev = None
		self._ceas = None
		self._armat = None              # [nav, reference, key, zap time, relay]
		self._dupaFlux = None           # Key switched to local stream (evStart of its playback is not watched).

	def leaga(self, nav):
		ev = getattr(nav, "event", None)
		if not isinstance(ev, list):
			return False
		if self._ev is not None and self._ev is not ev:
			while self.laEveniment in self._ev:
				self._ev.remove(self.laEveniment)
		if self.laEveniment not in ev:
			ev.append(self.laEveniment)
		self._ev, self._nav = ev, nav
		return True

	def armeaza(self, nav, ref, releu_=None):
		"""Zap on a DVB channel: watchdog starts (same channel already watched: zap time remains)."""
		self.leaga(nav)
		k = cheie(ref)
		if k is None or not optiuneFluxLocal():
			self._armat = None
			return False
		if k == self._dupaFlux:
			return False
		a = self._armat
		if a is not None and a[2] == k and 0 <= self._monoton() - a[3] < PAZA_PAS_RAR_DUPA_S:
			if releu_ is not None:
				a[4] = releu_
			return True
		self._dupaFlux = None
		self._armat = [nav, ref, k, self._monoton(), releu_]
		self._pornesteCeas(PAZA_PAS_MS)
		return True

	def laEveniment(self, ev):
		try:
			from enigma import iPlayableService as P
		except ImportError:
			return
		if ev != getattr(P, "evStart", None):
			return
		nav = self._nav
		try:
			ref = nav.getCurrentlyPlayingServiceReference() if nav is not None else None
		except Exception:
			ref = None
		k = cheie(ref) if ref is not None else None
		if k is None:
			self._armat = None
			return
		if k == self._dupaFlux:
			return                      # Starting local stream for the same channel.
		self.armeaza(nav, ref)

	def _pornesteCeas(self, ms):
		if self._ceas is None:
			from enigma import eTimer
			self._ceas = eTimer()
			self._ceas.callback.append(self.pas)
		self._ceas.start(ms, True)

	def pas(self):
		a = self._armat
		if a is None:
			return
		nav, ref, k, ora, releu_ = a
		try:
			acum = nav.getCurrentlyPlayingServiceReference()
		except Exception:
			acum = None
		if acum is None or cheie(acum) != k or _timeshiftActiv(nav):
			self._armat = None
			return
		scurs = self._monoton() - ora
		progres = progresBucla(citesteStatBucle(self._dosar), scurs + 2.0)
		h = hotarareBucla(progres, scurs, _BUCLA_NU_SCRIE[0])
		if h == "asteapta":
			self._pornesteCeas(PAZA_PAS_MS if scurs < PAZA_PAS_RAR_DUPA_S else PAZA_PAS_RAR_MS)
			return
		self._armat = None
		if h == "merge":
			if _BUCLA_NU_SCRIE[0]:
				_BUCLA_NU_SCRIE[0] = False
				_jurnal("SoftCSA: bucla scrie iar in decodor pe %s" % (cheieScurta(k) or k))
			return
		if h != "flux" or not optiuneFluxLocal():
			return
		citiri, _scrieri, refuzate, _varsta = progres
		text = referintaFluxLocal(acum, _numeCanal(acum))
		if text is None:
			return
		_jurnal("SoftCSA: bucla nu scrie in decodor pe %s dupa %.1f s (citiri %d, scrieri 0, secunde refuzate %d): "
			"canalul trece pe fluxul local %d" % (cheieScurta(k) or k, scurs, citiri, refuzate, FLUX_LOCAL_PORT))
		_BUCLA_NU_SCRIE[0] = True
		self._dupaFlux = k
		if not self._reda(nav, text):
			self._dupaFlux = None
			_jurnal("SoftCSA: fluxul local nu porneste, canalul ramane direct")
			return
		if releu_ is not None:
			releu_._prinReleu, releu_._refReleu = True, k   # on the next zap _directly releases the 8001 session

	def _reda(self, nav, text):
		if self._redaFunc is not None:
			return self._redaFunc(nav, text)
		try:
			from enigma import eServiceReference
			pnav = getattr(nav, "pnav", None)
			if pnav is None:
				return False
			_tvPrinReleu(text)
			return not pnav.playService(eServiceReference(text))
		except Exception as e:
			_jurnal("fluxul local: %r" % (e,))
			return False


_PAZA = []


def pazaBuclei():
	if not _PAZA:
		_PAZA.append(PazaBuclei())
	return _PAZA[0]


_RELEU = []


def releu():
	"""Unique list object (created on first request)."""
	if not _RELEU:
		_RELEU.append(Releu())
	return _RELEU[0]


def laZap(nav, playref, event, infobar):
	"""Navigation.playServiceExtensions: set only while list has channels or single pass is enabled."""
	return releu()._peZap(nav, playref)


def laGrup(nav, grup, liber, inregistrare=False, *rest):
	"""Navigation.grupFaraTuner: added and removed along with laZap (Releu._peGrup). No error stops the zap."""
	try:
		releu()._peGrup(nav, grup, inregistrare)
	except Exception as e:
		_jurnal("grupul de alternative: %r" % (e,))


def porneste():
	"""From mytest.py, only when list file exists or single pass is enabled: link to zap, and SoftCSA loop
	watchdog (its listener on nav.event, for zaps from anywhere)."""
	releu().actualizeazaLegatura()
	pornestePaza()


def legaZap():
	"""NVC0812A, from mytest.py when binary knows SoftCSA, without list and with setting off: only link to zap (for
	pass without SoftCSA, Relay._withoutSoftCsa), without loop watchdog (which remains as decided by mytest.py). No
	error stops startup."""
	try:
		releu().actualizeazaLegatura()
	except Exception as e:
		_jurnal("legatura la zap: %r" % (e,))


def pornestePaza(nav=None):
	"""SoftCSA loop watchdog alone (mytest.py, on receivers without HiSilicon when relay is not on), or after
	start(). No error stops startup."""
	try:
		if nav is None:
			import NavigationInstance
			nav = NavigationInstance.instance
		if nav is not None:
			pazaBuclei().leaga(nav)
	except Exception as e:
		_jurnal("paza buclei SoftCSA: %r" % (e,))


def setareSchimbata(_el=None):
	"""Single pass setting notifier (Components/UsageConfig.py): zap link and listener are added or removed on
	the fly; state from settings screen is restored."""
	try:
		_STARE_RECENTA[0] = None
		releu().actualizeazaLegatura()
	except Exception as e:
		_jurnal("setarea trecerii singure: %r" % (e,))


def potrivit(ref):
	"""True if `ref` is a channel that can enter Stream Relay (list menu, web)."""
	return cheie(ref) is not None
