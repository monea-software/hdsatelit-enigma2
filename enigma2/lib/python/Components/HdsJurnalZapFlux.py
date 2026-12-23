# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsJurnalZapFlux.py: internet streams in the zap log (hds-zap.log, Components/HdsJurnal, "zap" component, "stream"
# module). DVB channel rows are written by the kernel (lib/service/hdsjurnalzap, only in eDVBServicePlay); a service
# played by servicemp3 (4097, 5001, 5002: online Radio stations on 127.0.0.1:8895, IPTV channels, any http, https,
# rtsp address...) did not reach there, so support could not see when a station started and stopped, and the stop time
# was lost with the rotation of hds-interfata.log (TODO 12.11 20:36, AS4).
#
# WHAT IS WRITTEN (two lines per stream, at most MAX_RANDURI_ORA per
#   hour): INFO "stream started: <name> | <type> | local:<port>" for a relay on the receiver (Online Radio
#         8895) or "internet (<schema>)" for an external server: never the host, path, account, password or address
#         parameters (that is where the IPTV line data stays; the log goes to testers
#   and to the forum); INFO "stream stopped after <duration>: stopped (...) | <name> | playback started after N
#         ms" on requested stop (other channel, stand-by, exiting player). For TV, "no picture" if decoder denies
#   video start at two reads; WARNING same line when stream stops on its own: end of stream (server closed) or
#         player error (code evUser+N: 10 audio refused, 11 video refused, 12 element missing, 16 other error; in
#         line "code N", not "evUser", which the forum filter takes as a username), or playback didn't
# start. Called from Navigation.dispatchEvent, after listeners. Don't change anything in playback. Nothing from enigma2
# at load: PC probes give a false nav and event constants (EVENTS).
#
# PLAYBACK LOG (0.7.5, IJR, TODO 15.11 00:02; assist 011723, Vu+ Solo SE: freezes and macroblocks on internet channels, via
# exteplayer3 and 4097, and the user notes the hours himself). While an internet stream runs, once per second (a eTimer, only
# then), we read /proc/net/dev (bytes received: the largest increase among interfaces, excluding loopback, so cable,
# Wi-Fi, or VPN, not their sum) and /proc/net/tcp, tcp6 (the largest receive queue of an established TCP connection to an
# address outside the receiver; only the size, never the address). In hds-zap.log, the "playback"
#   module: WARNING "stop: no data for N s, at +T from start | last seconds (Mb/s): ... | queue X: <cause>" when, after data
#         arrived, nothing more comes for more than PRAG_OPRIRE_S (under PRAG_ZERO_BPS). Advanced player position cancels
#         the alarm: a stream can play from buffer without new data. Traffic and TCP queue are global, they don't
#         identify the source or the channel's socket, so they don't alone prove a network drop or a
#   player stall; INFO "stop finished after D" when data arrives
#   again; INFO "bitrate 1 min: 4,1-17,0 Mb/s (avg 9,2) | queue up to 2,6 MB | stops 0", at the minute with something to watch
#         (a stop, bitrate fallen below half the average) and anyway from MINUTE_RAND to MINUTE_RAND minutes (hds-zap.log is shared
#         with DVB zaps and rotates at 256 KB: one line per minute would have halved the history of someone who keeps IPTV
#   all day); and the "stream stopped" line gets the whole stream summary (bitrate, stops, longest) and the external
# ServiceApp r22 exposes FF_ERROR through sUser+12, even before the first frame. The message can arrive
# with evUser+16 or evEOF. Older versions only report EOF, without an exit code. Look for a new player
# process for up to CAUTA_PLAYER_S. Playback starts at evUser+17 (servicemp3), evVideoSizeChanged or
# evUpdatedInfo with a known external player (ServiceApp sends it one second after PLAYBACK_PLAY).
# Radio played by servicedvb (type 1: DAB+ stations and DVB-T2 via receiver relay, TS radio streams) has no picture,
# so no evVideoSizeChanged: there start is seen after audio, at evUpdatedInfo with PMT read, with audio and no picture
# (doarSunet). At IPTV
# start, two decoder reads around the 8 s threshold. Lack of confirmation in log is checked before stop: when
# summary is written it may already be another channel. Audio alone can start the player clock. ON-SCREEN MESSAGE:
# when stream stops on its own (evEOF or player error), once per stream, a message that dismisses itself after MESAJ_S:
# "Channel could not be opened." if playback didn't start, "Channel stopped on its own." if it did; at next stream
# start the remaining message is cleared (like HdsFilm at InfoBarFilmRefuz). A delayed evEOF of the previous channel
# doesn't reach the new one: eNavigation::stopService cuts the event connection (m_service_event_conn = 0) before the
# main loop delivers ServiceApp's stop message. Doesn't
# appear: in stand-by; when servicemp3 gave the reason (InfoBarFilmRefuz has its message, HdsFilmRedare.verdictDinInfo);
# at end of a movie (known length); on a user's channel that worked and which HdsIptvReconectare starts itself; on
# a channel that hasn't given picture yet and which HdsIptvReconectare starts itself again (patient start, IPT8):
# T_NEDESCHIS comes only at the final crash, after HdsIptvReconectare.PORNIRE_S.

import os
import time
import math
from collections import deque
from urllib.parse import parse_qsl, unquote, urlsplit

MAX_RANDURI_ORA = 240
SCHEME = ("http", "https", "rtsp", "rtmp", "rtmps", "rtp", "udp", "mms", "hls")
ERORI = {10: "sunetul refuzat", 11: "imaginea refuzata", 12: "element lipsa", 16: "alta eroare"}
PORNIT_REDARE = 17            # evUser+17: PLAYING can also come only from audio

PAS_MS = 1000                 # how often the rate is read, only while an internet stream is running
PRAG_ZERO_BPS = 32000         # below this per second = nothing (DNS, network clock, support always pass a few KB)
PRAG_DATE_BPS = 96000         # from this = the stream is coming: only then does stop measurement begin and a stop end; between
                              # the two thresholds (a few KB of background) a stop neither begins nor ends (on the test receiver, with the
                              # stream served by the receiver itself, background traffic gave 9 false stops per minute)
PRAG_OPRIRE_S = 2.0           # no data more than that (after they arrived) = an HLS stop:
# the player fetches one segment (2-10 s of picture) in a burst and then nothing until the next one, so a gap
# shorter than a segment is normal (AS211, Lanus: 93 false stops a day on live HLS that played fine)
PRAG_OPRIRE_HLS_S = 12.0
SERIE = 10                    # seconds from the end written in the stop line
MINUT_S = 60.0
MINUTE_RAND = 5               # line per minute and nothing to see, once every so many minutes
MAX_OPRIRI_ORA = 40           # stop lines per hour; above, only the count from the summary
COADA_PLINA = 64 * 1024       # global TCP queue occupied, without attributing it to the channel
CAUTA_PLAYER_S = 20.0
PLAYERE = ("exteplayer3", "gstplayer")    # beginning of /proc/<pid>/comm (gstplayer_gst-1.0 appears truncated to 15 characters)
MESAJ_S = 8
PRAG_IMAGINE_S = 8.0


def N_(text):
	return text


def _(text):
	# Active translation can be changed without reloading the monitor.
	import builtins
	traducere = getattr(builtins, "_", None)
	return traducere(text) if traducere is not None else text


T_NEDESCHIS = N_("Canalul nu a putut fi deschis.")
T_OPRIT = N_("Canalul s-a oprit singur.")
T_FARA_IMAGINE = N_("Sursa acestui canal nu trimite imagine. Încearcă alt canal.")
T_DEBIT_MIC = N_("Înainte de prima imagine au ajuns doar %s Mb/s de la serverul canalului.")
T_REFUZ_LISTA = N_("Serverul listei a refuzat accesul (%s).")
T_HTTP_FLUX = N_("Serverul a răspuns cu eroarea HTTP %s.")

# iPlayableService constants; None = taken from enigma at the first event (tests set them themselves; "video" and "info" may be
# missing from the old test dictionary)
EVENIMENTE = None
_FARA_OBSERVATIE = object()


def _evenimente():
	global EVENIMENTE
	if EVENIMENTE is None:
		from enigma import iPlayableService as I
		EVENIMENTE = {"start": I.evStart, "end": I.evEnd, "eof": I.evEOF, "user": I.evUser,
			"video": I.evVideoSizeChanged, "info": I.evUpdatedInfo}
	return EVENIMENTE


def gazdaPort(cale):
	"""Stream address -> "local:<port>" or "internet (<scheme>)", "" when it is not a stream address."""
	try:
		cale = unquote(cale or "").strip()
		if cale.lower().startswith("streamlink://"):
			from Components import HdsReleuVideo
			cale = HdsReleuVideo.adresaStreamlink(cale) or ""
		if "://" not in cale or cale.split("://", 1)[0].lower() not in SCHEME:
			return ""
		p = urlsplit(cale)
		gazda = p.hostname or "?"
		if gazda != "localhost" and not gazda.startswith("127."):
			# an internet server: the log goes into the testers' package and to the forum, and an IPTV provider's host
			# tells the user's line; only the address type remains
			return "internet (%s)" % p.scheme.lower()
		try:
			port = p.port
		except ValueError:
			port = None
		# a relay on the receiver (online Radio 8895, IPTV relay): the port says which one
		return "local:%s" % port if port else "local"
	except Exception:
		return "?"


def pragOprire(cale):
	"""Seconds without data that make a stop for this address: PRAG_OPRIRE_HLS_S for HLS/DASH segments, else PRAG_OPRIRE_S."""
	try:
		cale = unquote(cale or "").strip().lower().split("|", 1)[0]
		baza = cale.split("?", 1)[0].split("#", 1)[0]
		if baza.endswith((".m3u8", ".mpd")) or cale.startswith(("hls://", "hls+")):
			return PRAG_OPRIRE_HLS_S
		p = urlsplit(cale)
		# The local PCM relay preserves DASH timing inside MKV.
		if p.hostname in ("127.0.0.1", "localhost", "::1"):
			if p.port == 8899 and p.path in ("/01.mkv", "/02.mkv"):
				return PRAG_OPRIRE_HLS_S
			return PRAG_OPRIRE_S
		if not p.hostname or p.hostname.startswith("127.") or p.scheme not in ("http", "https"):
			return PRAG_OPRIRE_S
		# A playlist endpoint can redirect to a manifest without exposing its suffix.
		if "hls" in p.path.split("/") or any(k in ("format", "output", "type") and v in ("hls", "m3u8")
				for k, v in parse_qsl(p.query)):
			return PRAG_OPRIRE_HLS_S
		if p.scheme == "https" and "." not in p.path.rstrip("/").rsplit("/", 1)[-1]:
			return PRAG_OPRIRE_HLS_S
	except Exception:
		pass
	return PRAG_OPRIRE_S


def porturiDinTuner():
	"""DAB+ and DVB-T2 relay ports from satellite (Hds/DabT2: 8898, 8889 and their legacy ports), receiver server 8001, and access
	module Stream Relay (factory 17999, or user-defined). Data comes from the tuner via server 8001 and lo, not the
	network: /proc/net/dev (excluding lo) shows 0 Mb/s while the stream runs, so throughput and network drops
	are not measured there (support 213800: "stop: no data ... nothing coming from network" and "bitrate 0.0" with
	12.5 Mb/s and picture on T2 relay; support 664167: same on a channel with 127.0.0.1:17999 hardcoded in the
	list, with ~8 Mb/s). Online radio (8895) and IPTV relay take data from the network: they remain."""
	porturi = set()
	try:
		from Hds.DabT2 import profil
		porturi |= set(profil.DAB.porturi_ref()) | set(profil.T2.porturi_ref())
	except Exception:
		porturi |= set((8889, 8898, 8888))
	porturi.add(8001)
	port_releu = 17999
	try:
		from Components.config import config
		port_releu = int(config.misc.acces_streamrelay_port.value)
	except Exception:
		pass
	porturi.add(port_releu)
	return porturi


def doarSunet(nav):
	"""Service started with PMT read, audio present but no video: radio played by servicedvb. For a type 1 stream, the
	service has no cached PIDs (eServiceFactoryDVB.lookupService creates a new eDVBService for every path), so tracks come
	from the PMT; the DAB+ relay writes PAT/PMT only with audio frames (Hds/DabT2/dab/motor/dab_edi.TsAudio.packets), so
	the read PMT indicates audio has arrived. -> bool; False on any error (even without enigma, in PC tests)."""
	try:
		service = nav.getCurrentService()
		if service is None:
			return False
		piste = service.audioTracks()
		if piste is None or piste.getNumberOfTracks() <= 0:
			return False
		info = service.info()
		if not info:
			return False
		from enigma import iServiceInformation
		vpid = info.getInfo(iServiceInformation.sVideoPID)
		# image = a valid video PID, as in the radio row in lib/service/hdsjurnalzap.cpp
		return not (0 < vpid < 0x2000)
	except Exception:
		return False


def _durata(s):
	s = max(0, int(round(s)))
	if s < 60:
		return "%d s" % s
	if s < 3600:
		return "%d min %d s" % (s // 60, s % 60)
	return "%d h %d min" % (s // 3600, (s % 3600) // 60)


def _refAcum(nav):
	"""Reference of the currently started service: first the one provided by the player (not yet set at evStart Navigation),
	then Navigation's. -> (reference text, name) or (None, None)."""
	text = None
	nume = ""
	try:
		service = nav.getCurrentService()
		info = service and service.info()
		if info:
			from enigma import iServiceInformation
			text = info.getInfoString(iServiceInformation.sServiceref) or None
			nume = info.getName() or ""
	except Exception:
		pass
	if not text:
		for f in ("getCurrentlyPlayingServiceReference", "getCurrentServiceReferenceOriginal"):
			try:
				ref = getattr(nav, f)()
				if ref is not None:
					text = ref.toString()
					break
			except Exception:
				pass
	try:
		from Components.HdsIptvReconectare import referintaUrmarita
		pereche = getattr(nav, "_hdsChannelZapRedirectionat", None)
		if pereche and text == pereche[1].toString():
			text = referintaUrmarita(nav, pereche[1]).toString()
	except (ImportError, AttributeError, TypeError):
		pass
	return text, nume


def _observatieExterna(nav, activ, extern):
	date = observatieRedare(nav, activ)
	if not extern or not activ:
		return date
	try:
		from Components import HdsIptvReconectare as R
		leg = R._legaturaActiva()
		avans = getattr(leg, "avans_video", None)
		if (avans is not None and leg.session.nav is nav and leg.decizie.pornit and
				0 <= leg.decizie.ceas() - avans <= R.VERIFICA_MS / 1000.0 and leg._curent()):
			date["avans_video"] = True
	except Exception:
		pass
	return date


def _serviceApp(nav):
	"""Check the service mode even if the process predates evStart."""
	try:
		from Components.HdsIptvReconectare import redaServiceApp
		ref = nav.getCurrentlyPlayingServiceReference()
		return redaServiceApp(ref.type, mod=ref.getData(7))
	except (ImportError, AttributeError, TypeError):
		return None


def _generatieServiciu(nav):
	# A no-op playService also increments the request number.
	return getattr(nav, "_hdsGeneratiePornita", getattr(nav, "hdsGeneratieZap", None))


def _desparte(text):
	"""Reference 4097:0:...:address:name -> (type, address, name from reference)."""
	parti = (text or "").split(":")
	if len(parti) < 11:
		return "", "", ""
	tip = parti[0]
	adresa = parti[10]
	nume = ":".join(parti[11:]) if len(parti) > 11 else ""
	if "@" in nume and "@" not in adresa:
		# Unencoded ":" in the address account (user:password@host): the rest is all address; the name can no longer be separated.
		adresa, nume = ":".join(parti[10:]), ""
	return tip, adresa, nume


# ------------------------------------------------------------------ playback log (bitrate, stops, queue)

def _mb(bps):
	"""Bits per second -> "6.1" (Mb/s), with a comma: four numbers with a dot would look like an IP address to log filters."""
	return ("%.1f" % (bps / 1000000.0)).replace(".", ",")


def _octeti(n):
	if n >= 1024 * 1024:
		return ("%.1f MB" % (n / 1048576.0)).replace(".", ",")
	return "%d KB" % (n // 1024)


def octetiInterfete(text):
	"""/proc/net/dev -> {interface: received bytes}, excluding lo."""
	rez = {}
	for rand in (text or "").splitlines()[2:]:
		if ":" not in rand:
			continue
		nume, rest = rand.split(":", 1)
		nume = nume.strip()
		if not nume or nume == "lo":
			continue
		campuri = rest.split()
		try:
			rez[nume] = int(campuri[0])
		except (IndexError, ValueError):
			pass
	return rez


def _eLocal(hexip):
	"""Address from /proc/net/tcp (hex, processor byte order: our receivers are little-endian) is 127.x.x.x or
	::1 (and ::ffff:127.x.x.x)."""
	h = hexip.upper()
	if len(h) == 8:
		return h.endswith("7F")
	if len(h) == 32:
		return h == "00000000000000000000000001000000" or (h.startswith("0000000000000000FFFF0000") and h.endswith("7F"))
	return False


def coadaMaxima(text):
	"""/proc/net/tcp or tcp6 -> the largest receive queue (bytes) of a connection established outside the receiver.
	Addresses are read only to skip local connections (relay on 127.0.0.1); they do not exit the function."""
	maxim = 0
	for rand in (text or "").splitlines()[1:]:
		c = rand.split()
		if len(c) < 5 or c[3] != "01":           # 01 = ESTABLISHED
			continue
		if _eLocal(c[2].split(":", 1)[0]):
			continue
		try:
			maxim = max(maxim, int(c[4].split(":", 1)[1], 16))
		except (IndexError, ValueError):
			pass
	return maxim


class Continuitate(object):
	"""Player measurements only. TCP queue and live process are not playback probes."""

	def __init__(self):
		self.ultima = None
		self.revizie = None
		self.pozitie = None
		self.ferestre = {}
		self.total = {"subalimentare": 0.0, "fara avans": 0.0}
		self.numar = {"subalimentare": 0, "fara avans": 0}
		self.cadre = None
		self.cadre_ultime = None
		self.cadre_lipsa = False
		self.opriri_scurte = 0
		self.goliri = 0
		self.goliri_ultime = None
		self.goliri_valide = False
		self.intervale_suspecte = 0

	def _interval(self, fel, acum, prezent, rez, avans=False, detaliu=None):
		nume = _("subalimentare") if fel == "subalimentare" else _("fără avans")
		f = self.ferestre.get(fel)
		if not prezent:
			if f and f["confirmat"]:
				d = f["ultim"] - f["inceput"]
				self.total[fel] += d
				rez.append(("INFO", _("%s: interval încheiat, %.1f s observate") % (nume, d)))
			self.ferestre.pop(fel, None)
			return
		if f is None:
			f = self.ferestre[fel] = {"inceput": acum, "ultim": acum, "confirmat": False, "scurta": False,
				"nemiscat": None}
		f["ultim"] = acum
		d = acum - f["inceput"]
		if d >= PRAG_OPRIRE_S and not f["confirmat"]:
			f["confirmat"] = True
			self.numar[fel] += 1
			detaliu = detaliu or _("intrare sub consum și tampon redus, conform playerului")
			rez.append(("AVERT", _("%s: %.1f s observate; %s") % (nume, d, detaliu)))
		f["nemiscat"] = None if avans else (acum if f["nemiscat"] is None else f["nemiscat"])
		if (fel == "subalimentare" and f["confirmat"] and f["nemiscat"] is not None
				and acum - f["nemiscat"] >= PRAG_OPRIRE_S and not f["scurta"]):
			f["scurta"] = True
			self.opriri_scurte += 1
			rez.append(("AVERT", _("oprire scurtă: subalimentare și poziție fără avans confirmate pe mai multe probe")))

	def pas(self, acum, date):
		rez = []
		poz, pauza = date.get("pozitie") or (None, False)
		pauza = pauza or not date.get("activ", True)
		dt = None if self.ultima is None else acum - self.ultima
		continuu = dt is not None and 0 < dt <= 2.5 and not pauza
		stationar = continuu and poz is not None and self.pozitie is not None and poz <= self.pozitie
		if not continuu:
			for fel in tuple(self.ferestre):
				self._interval(fel, acum, False, rez)
		if date.get("avans_video"):
			stationar = False
		valori = date.get("tampon")
		revizie = date.get("revizie", -1)
		proaspat = type(revizie) is int and revizie >= 0 and revizie != self.revizie
		self.revizie = revizie
		valid = (proaspat and not pauza and isinstance(valori, (list, tuple)) and len(valori) == 5
			and all(type(v) is int for v in valori) and 0 <= valori[0] <= 100
			and valori[1] >= 0 and valori[2] > 0 and valori[4] > 0)
		slab = valid and valori[0] <= 10 and valori[1] < valori[2] * 0.8
		self._interval("subalimentare", acum, slab, rez, avans=not stationar)
		alimentat = valid and valori[0] >= 50 and valori[1] >= valori[2] * 0.8
		detaliu = (_("tampon alimentat; blocaj al playerului posibil, cauza neconfirmată") if alimentat else
			_("tampon redus, conform playerului") if slab else
			_("tampon necunoscut sau fără actualizare; cauza neconfirmată"))
		self._interval("fara avans", acum, stationar, rez, detaliu=detaliu)
		cadre_sarite_acum = False
		cadre = date.get("cadre", -1)
		if type(cadre) is int and cadre >= 0:
			vechi = self.cadre_ultime
			self.cadre_ultime = cadre
			if not pauza:
				cadre_sarite = cadre if vechi is None or cadre < vechi else cadre - vechi
				self.cadre = (self.cadre or 0) + cadre_sarite
				cadre_sarite_acum = cadre_sarite > 0 and not self.cadre_lipsa
			self.cadre_lipsa = False
		else:
			# Before the first QoS report, an unknown count is normal.
			self.cadre_lipsa = self.cadre_ultime is not None
		goliri = date.get("goliri", -1)
		disponibil = type(goliri) is int and goliri >= 0
		if disponibil:
			vechi = self.goliri_ultime
			self.goliri_ultime = goliri
			if not pauza:
				noi = goliri if vechi is None or goliri < vechi else goliri - vechi
				self.goliri += noi
				# A drain alone does not prove a visible freeze. Correlate
				# evidence within one sample, never one stop per dropped frame.
				if noi and continuu and self.goliri_valide:
					# Playback position uses 90 kHz ticks. Less than half
					# of real time is a hint, not a confirmed stall.
					lent = (poz is not None and self.pozitie is not None
						and 0 <= poz - self.pozitie < dt * 90000 / 2)
					if lent or cadre_sarite_acum:
						self.intervale_suspecte += 1
		self.goliri_valide = disponibil and not pauza
		self.ultima, self.pozitie = acum, poz
		return rez

	def rezumat(self):
		parti = []
		for fel in ("subalimentare", "fara avans"):
			nume = _("subalimentare") if fel == "subalimentare" else _("fără avans")
			f = self.ferestre.get(fel)
			d = self.total[fel] + (f["ultim"] - f["inceput"] if f and f["confirmat"] else 0)
			parti.append(_("%s %d (%.1f s observate)") % (nume, self.numar[fel], d))
		parti.append(_("opriri scurte %d") % self.opriri_scurte)
		if self.goliri:
			parti.append(_("goliri scurte %d") % self.goliri)
		if self.intervale_suspecte:
			parti.append(_("oprire scurtă posibilă (intervale %d)") % self.intervale_suspecte)
		parti.append(_("cadre sărite necunoscute") if self.cadre is None else _("cadre sărite %d") % self.cadre)
		return " | ".join(parti)


class Esantionare(object):
	"""Stream rate and stops, from /proc readings given by `citeste` (path -> text) and processes given by `procese` (-> pid
	list). note: position memorized by player or None. Nothing from enigma2: probes provide the readings and the clock."""

	def __init__(self, ceas, citeste, procese=None, prag_oprire=PRAG_OPRIRE_S, observa=None, rafale_http=False):
		self.ceas = ceas
		self.citeste = citeste
		self.procese = procese
		self.prag_oprire = prag_oprire
		self.rafale_http = rafale_http
		self.rafala = False
		self.observa = observa
		self.pozitie = None
		self.continuitate = Continuitate()
		self.video = None
		self._goliri_raportate = 0
		self._cadre_raportate = None
		self.a_avansat = False
		self.sfat_debit = False
		self.t0 = ceas()
		self.prev = None
		self.serie = deque(maxlen=SERIE)
		self.au_venit = False
		self.zero_s = 0.0
		self.extern = False
		self.pauze_trafic = 0
		self.oprire = None
		self.opriri = 0
		self.cea_mai_lunga = 0.0
		self.minim = self.maxim = None
		self.suma = 0.0
		self.n = 0
		self.coada_max = 0
		self.minut = self._minutNou(self.t0)
		self.minute = 0
		self._ore_opriri = []
		self.player = None
		self.player_pid = None
		self.prag_pid = self._pidMaxim()

	@staticmethod
	def _minutNou(t):
		return {"t": t, "min": None, "max": None, "suma": 0.0, "n": 0, "coada": 0, "opriri": 0}

	def _pidMaxim(self):
		if self.procese is None:
			return 0
		try:
			return max([0] + list(self.procese()))
		except Exception:
			return 0

	def _cautaPlayer(self, acum):
		"""External player started by ServiceApp after evStart: only among new processes (pid higher than at startup), so
		the previous channel's player, which is still closing, is not mistaken for this stream's."""
		if self.player is not None or self.procese is None or acum - self.t0 > CAUTA_PLAYER_S:
			return
		try:
			pids = sorted(p for p in self.procese() if p > self.prag_pid)
		except Exception:
			return
		for pid in pids:
			try:
				nume = (self.citeste("/proc/%d/comm" % pid) or "").strip()
			except Exception:
				continue
			for p in PLAYERE:
				if nume.startswith(p):
					self.player_pid = pid
					self.player = p
					return
		if pids:
			# a new process that is not a player is no longer read once per second
			self.prag_pid = pids[-1]

	def _poateOprire(self, acum):
		self._ore_opriri = [t for t in self._ore_opriri if acum - t < 3600]
		if len(self._ore_opriri) >= MAX_OPRIRI_ORA:
			return False
		self._ore_opriri.append(acum)
		return True

	def pas(self, observatie=_FARA_OBSERVATIE):
		"""A reading. -> list of (level, message) to write."""
		acum = self.ceas()
		rez = []
		self._cautaPlayer(acum)
		avans = avans_video = False
		pauza = False
		blocaj = None
		if self.observa is not None or observatie is not _FARA_OBSERVATIE:
			try:
				pozitie = self.observa() if observatie is _FARA_OBSERVATIE else observatie
				avans_video = isinstance(pozitie, dict) and pozitie.get("avans_video", False)
				if isinstance(pozitie, dict):
					la = pozitie.get("la", acum)
					if self.video is None and "decodor" in pozitie:
						from Components.HdsIptvRedare import ProgresVideo
						self.video = ProgresVideo()
					if self.video and self.video.pas(la, pozitie):
						rez.append(("AVERT", self.video.raport))
					rez.extend(self.continuitate.pas(la, pozitie))
					blocaj = self.continuitate.ferestre.get("fara avans")
					pozitie = pozitie.get("pozitie")
				if isinstance(pozitie, tuple):
					pozitie, pauza = pozitie
				avans = pozitie is not None and self.pozitie is not None and pozitie > self.pozitie
				self.pozitie = pozitie
			except Exception:
				self.pozitie = None
		avans = avans or avans_video
		self.a_avansat = self.a_avansat or avans
		try:
			dev = octetiInterfete(self.citeste("/proc/net/dev"))
		except Exception:
			return rez
		coada = 0
		for cale in ("/proc/net/tcp", "/proc/net/tcp6"):
			try:
				coada = max(coada, coadaMaxima(self.citeste(cale)))
			except Exception:
				pass
		prev, self.prev = self.prev, (acum, dev)
		if prev is None:
			return rez
		dt = acum - prev[0]
		if dt <= 0.2:
			return rez
		delta = 0
		for nume, octeti in dev.items():
			inainte = prev[1].get(nume)
			if inainte is not None and octeti >= inainte:
				delta = max(delta, octeti - inainte)
		bps = delta * 8.0 / dt
		if self.rafale_http and bps >= PRAG_DATE_BPS:
			# Even a TS endpoint can deliver a whole segment in one or two samples.
			# Three consecutive data samples restore the normal address threshold.
			self.rafala = len(self.serie) < 2 or min(self.serie[-1], self.serie[-2]) < PRAG_DATE_BPS
		self.serie.append(bps)
		# Interface traffic is only context. Require a confirmed playback stall after progress.
		if (blocaj and blocaj["confirmat"] and self.a_avansat and not self.sfat_debit
				and self.player == "exteplayer3" and len(self.serie) == SERIE
				and 0 < max(self.serie) <= 1_200_000 and coada <= 1024):
			self.sfat_debit = True
			rez.append(("AVERT", _("Poziția redării nu mai avansează. Dacă redarea se întrerupe des, încearcă o variantă SD sau 720p și oprește temporar alte descărcări.")))
		self.coada_max = max(self.coada_max, coada)
		self.minim = bps if self.minim is None else min(self.minim, bps)
		self.maxim = bps if self.maxim is None else max(self.maxim, bps)
		self.suma += bps
		self.n += 1
		m = self.minut
		m["min"] = bps if m["min"] is None else min(m["min"], bps)
		m["max"] = bps if m["max"] is None else max(m["max"], bps)
		m["suma"] += bps
		m["n"] += 1
		m["coada"] = max(m["coada"], coada)
		if self.extern:
			# Global traffic gaps do not establish that the external player stopped.
			# Its stationary intervals are measured independently by Continuitate.
			if avans or pauza or bps >= PRAG_ZERO_BPS:
				self.au_venit = self.au_venit or avans or bps >= PRAG_DATE_BPS
				self.zero_s = 0.0
			elif self.au_venit:
				anterior = self.zero_s
				self.zero_s += dt
				if anterior <= self.prag_oprire < self.zero_s:
					self.pauze_trafic += 1
					m["trafic"] = m.get("trafic", 0) + 1
					if self._poateOprire(acum):
						rez.append(("INFO", "trafic global redus de %s, la +%s | coada globala %s | "
							"ultimele secunde (Mb/s): %s | cauza redarii neconfirmata" % (_durata(self.zero_s),
							_durata(acum - self.zero_s - self.t0), _octeti(coada), " ".join(_mb(b) for b in self.serie))))
		elif avans or pauza or bps >= PRAG_DATE_BPS:
			if self.oprire is not None:
				durata = self.zero_s          # seconds without data (the current one brought data)
				self.cea_mai_lunga = max(self.cea_mai_lunga, durata)
				if self.oprire["scris"]:
					rez.append(("INFO", "oprirea s-a terminat dupa %s (coada pana la %s)" % (_durata(durata),
						_octeti(self.oprire["coada"]))))
				self.oprire = None
			self.au_venit = True
			self.zero_s = 0.0
		elif self.oprire is not None:
			# a stop ends only when the stream returns, not at a few KB of background traffic
			self.zero_s += dt
			self.oprire["coada"] = max(self.oprire["coada"], coada)
		elif self.au_venit and bps >= PRAG_ZERO_BPS:
			self.zero_s = 0.0
		elif self.au_venit:
			# before the first data (connection to server) it is not a stop: the "playback has not started" row responds there
			self.zero_s += dt
			prag = PRAG_OPRIRE_HLS_S if self.rafala else self.prag_oprire
			if self.zero_s > prag:
				inceput = acum - self.zero_s
				self.opriri += 1
				m["opriri"] += 1
				self.oprire = {"t": inceput, "coada": coada, "scris": self._poateOprire(acum)}
				if self.oprire["scris"]:
					# Counters include other processes, VPN, and downloads. A global
					# queue does not identify the channel socket nor the cause.
					cauza = ("coada TCP globala ocupata; cauza redarii neconfirmata" if coada >= COADA_PLINA else
						"trafic global redus; cauza redarii neconfirmata")
					rez.append(("AVERT", "oprire: fara date de %s, la +%s de la pornire | ultimele secunde (Mb/s): %s | "
						"coada %s: %s" % (_durata(self.zero_s), _durata(inceput - self.t0),
						" ".join(_mb(b) for b in self.serie), _octeti(coada), cauza)))
		if acum - m["t"] >= MINUT_S and m["n"]:
			self.minute += 1
			medie = m["suma"] / m["n"]
			interval_activ = any(f["confirmat"] for f in self.continuitate.ferestre.values())
			cadre_noi = self.continuitate.cadre != self._cadre_raportate
			goliri_noi = self.continuitate.goliri != self._goliri_raportate
			if m["opriri"] or m.get("trafic") or interval_activ or cadre_noi or goliri_noi or m["min"] < medie / 2 or self.minute % MINUTE_RAND == 0:
				if self.extern:
					contor = "intervale de trafic global redus %d" % m.get("trafic", 0)
				else:
					contor = "%s %d" % ("opriri de trafic global" if self.continuitate.goliri_ultime is not None else "opriri", m["opriri"])
				rez.append(("INFO", "debit 1 min: %s-%s Mb/s (medie %s) | coada pana la %s | %s" % (_mb(m["min"]),
					_mb(m["max"]), _mb(medie), _octeti(m["coada"]), contor) +
					(" | " + self.continuitate.rezumat() if self.continuitate.ultima is not None else "")))
			self._cadre_raportate = self.continuitate.cadre
			self._goliri_raportate = self.continuitate.goliri
			self.minut = self._minutNou(acum)
		return rez

	def rezumat(self):
		"""Part added to the "stream stopped" row (empty when nothing was measured)."""
		parti = []
		if self.continuitate.ultima is not None:
			parti.append(self.continuitate.rezumat())
		if self.video and self.video.raport:
			parti.append(self.video.raport)
		if self.player:
			parti.append("player %s" % self.player)
		if self.n:
			parti.append("debit %s-%s Mb/s (medie %s)" % (_mb(self.minim), _mb(self.maxim), _mb(self.suma / self.n)))
			if self.extern:
				parti.append("intervale de trafic global redus %d" % self.pauze_trafic)
				parti.append("coada globala pana la %s" % _octeti(self.coada_max))
				return " | ".join(parti)
			lunga = self.cea_mai_lunga
			if self.oprire is not None:
				lunga = max(lunga, self.zero_s)
			parti.append("opriri %d (cea mai lunga %s)" % (self.opriri, _durata(lunga)) if self.opriri else "trafic global: 0 opriri")
			parti.append("coada pana la %s" % _octeti(self.coada_max))
			if self.oprire is not None:
				parti.append("inchis in timpul unei opriri")
		return " | ".join(parti)


def deAnuntat(pornit, standby=False, refuz=False, film=False, reconectare=False, pornire=False):
	"""Text of the message on screen when the stream stopped by itself, or None (see above: when it does not appear). start: the channel has not
	provided an image yet and HdsIptvReconectare starts it again by itself (IPT8): "could not be opened" waits for the final drop."""
	if standby or refuz:
		return None
	if not pornit:
		return None if pornire else T_NEDESCHIS
	if film or reconectare:
		return None
	return T_OPRIT


def debitMicLaPornire(flux, pornit, cod, inceput, acum):
	"""Only the relay bytes of this startup, after response, on a continuous stream."""
	if pornit or cod != 16 or not flux or flux.get("hls") or flux.get("eroare_sursa"):
		return None
	try:
		t0, raspuns, octeti = (float(flux[k]) for k in ("inceput", "raspuns_ms", "octeti"))
		if not all(math.isfinite(v) for v in (t0, raspuns, octeti, inceput, acum)):
			return None
		durata = acum - t0 - raspuns / 1000.
		if t0 < inceput or raspuns < 0 or octeti < 0 or durata < 2.:
			return None
		bps = octeti * 8. / durata
		return bps if bps < 1000000 else None
	except (KeyError, TypeError, ValueError, OverflowError):
		return None


def _mesajDebit(nav, curent, cod, acum):
	if cod != 16 or curent.get("redare_ms") is not None:
		return ""
	if hasattr(nav, "hdsGeneratieEveniment") and nav.hdsGeneratieEveniment() != nav.hdsGeneratieZap:
		return ""
	# A precise player refusal remains more useful than a small measurement.
	motiv = motivPlayer(nav, cod)
	if any(x in motiv for x in ("HTTP ", "DNS ", "motiv=negociere", "motiv=componenta", "motiv=lipsa", "motiv=video", "motiv=sunet")):
		return ""
	from Components import HdsIptvSurse as I, HdsIptvAdrese as A
	ref = nav.getCurrentlyPlayingServiceReference()
	if ref is None or ref.toString() != curent.get("referinta"):
		return ""
	sid, cheie = I.desparteCale(ref.getPath())
	if sid is None:
		return ""
	bps = debitMicLaPornire(A.stareFlux(sid, cheie), False, cod, curent["t0"], acum)
	return (_(T_DEBIT_MIC) % _mb(bps)) if bps is not None else ""


def _acelasiFlux(nav, curent):
	if nav is None or curent.get("generatie") != getattr(nav, "hdsGeneratieZap", None):
		return False
	ref = nav.getCurrentlyPlayingServiceReference()
	if getattr(nav, "_hdsChannelZapRedirectionat", None):
		from Components.HdsIptvReconectare import referintaUrmarita
		ref = referintaUrmarita(nav, ref)
	return ref is not None and ref.toString() == curent["referinta"]


def _httpReleu(nav, curent):
	"""Only the current local channel request knows the original server response."""
	if curent.get("redare_ms") is not None:
		return ""
	path = getattr(nav.getCurrentlyPlayingServiceReference(), "getPath", lambda: "")()
	if not path or not path.startswith("http://127.0.0.1:"):
		return ""
	from Components import HdsIptvSurse as I
	if not path.startswith("http://" + I.MARCAJ_CALE):
		return ""
	sid, key = I.desparteCale(path)
	if sid is None:
		return ""
	from Components import HdsIptvAdrese as A
	flow = A.stareFlux(sid, key)
	if flow and flow.get("inceput", -1) >= curent["t0"] and not flow.get("trimis"):
		status = flow.get("http_sursa")
		if type(status) is int and 400 <= status <= 599:
			return str(status)
	return ""


def _diagnosticFF(error):
	"""Reconstruct the r22 non-HTTP diagnostic without logging arbitrary player text."""
	if not isinstance(error, str) or len(error) > 256 or not error.endswith(")"):
		return ""
	reason, sep, digits = error[:-1].rpartition(" (-")
	if not sep or not (1 <= len(digits) <= 10 and digits.isascii() and digits.isdigit()):
		return ""
	number = int(digits)
	if not 1 <= number <= 2147483648 or digits != str(number):
		return ""
	# r22 uses the receiver's own libc for errno, including localized messages.
	expected = os.strerror(number) if number < 4096 else {
		1094995529: "Invalid data found when processing input",
		1330794744: "Protocol not found",
		541478725: "End of file",
		1414092869: "Immediate exit requested",
		1128613112: "Decoder not found",
	}.get(number, "FF_ERROR")
	if not expected or reason != expected:
		return ""
	label = "FF_ERROR" if expected == "FF_ERROR" else "FF_ERROR " + expected
	return "%s (-%d)" % (label, number)


def _citesteEroarePlayer(nav, curent):
	"""Keep FFmpeg details for the log and return only HTTP failures for the UI."""
	try:
		if curent.get("tip") not in ("4097", "5001", "5002") or not _acelasiFlux(nav, curent):
			return None
		upstream = _httpReleu(nav, curent)
		service = nav.getCurrentService()
		info = service and service.info()
		from enigma import iServiceInformation
		error = info.getInfoString(iServiceInformation.sUser + 12) if info else ""
		status = _FF_HTTP.get(error)
		if status:
			# exteplayer3 emits FF_ERROR on avformat_open_input failure. The validated
			# numeric code is safe to keep even when FFmpeg groups the response as 4xx.
			label = "FF_ERROR " + error.rsplit(" ", 1)[1]
			if curent.get("redare_ms") is None:
				label = "PLAYBACK_OPEN failed | " + label
			if upstream:
				label += " | relay HTTP %s | source" % status
			return upstream or status, label, bool(upstream)
		if error and not curent.get("diagnostic_ff"):
			label = _diagnosticFF(error)
			if label:
				# FF_ERROR originates in avformat_open_input. EOF alone is inconclusive.
				curent["diagnostic_ff"] = ("PLAYBACK_OPEN failed | " if curent.get("redare_ms") is None else "") + label
		if upstream:
			return upstream, "source", True
		detail = info.getInfoString(iServiceInformation.sUser + 15) if info else ""
		if (detail or "").split("|", 3)[3:] == ["stream-error http-407"]:
			return "407", "stream-error", _refuzServicemp3(nav, nav.getCurrentlyPlayingServiceReference())
	except (ImportError, AttributeError, RuntimeError, TypeError, ValueError):
		return None


def codHttpPlayer(info):
	from enigma import iServiceInformation
	return _FF_HTTP.get(info.getInfoString(iServiceInformation.sUser + 12), "")


def refuzPlayer(status, ref):
	# FFmpeg groups 456 with other 4xx. We stop category repetition only for direct Xtream channels.
	if status == "4xx" and ref is not None:
		from Components.HdsIptvClient import contFluxXtream
		return contFluxXtream(ref.getPath()) is not None
	return status in ("401", "403", "407")


_FF_HTTP = {
	"Server returned 400 Bad Request (-808465656)": "400",
	"Server returned 401 Unauthorized (-825242872)": "401",
	"Server returned 403 Forbidden (-858797304)": "403",
	"Server returned 404 Not Found (-875574520)": "404",
	"Server returned 4XX Client Error, but not one of 40{0,1,3,4} (-1482175736)": "4xx",
	"Server returned 5XX Server Error reply (-1482175992)": "5xx",
}


def _mesajHttp(status):
	if status in ("401", "403"):
		text = _(T_REFUZ_LISTA)
		# Older catalogs: the same refusal is already translated for the video relay.
		if text == T_REFUZ_LISTA:
			vechi = N_("Sursa a refuzat accesul la acest canal (HTTP %s).")
			tradus = _(vechi)
			if tradus != vechi:
				text = tradus
		return text % status
	text = _(T_HTTP_FLUX)
	if text == T_HTTP_FLUX and _(T_NEDESCHIS) != T_NEDESCHIS:
		return "%s (HTTP %s)" % (_(T_NEDESCHIS), status)
	return text % status


def diagnosticDash(nav, referinta, dimensiuni, pts, pozitie, mesaj):
	"""Report direct DASH startup evidence without logging the manifest URL."""
	c = _urmaritor.curent
	if (c is None or c.get("nav") is not nav or not referinta or c.get("referinta") != referinta
			or c.get("generatie") != getattr(nav, "hdsGeneratieZap", None)):
		return
	if mesaj:
		c["drm_dash"] = (_urmaritor.ceas() + 8, mesaj)
	_urmaritor._rand("INFO", "DASH | tip=%s | dimensiuni=%s | PTS=%s | pozitie=%s | avans video neobservat | DRM=%s" % (
		c.get("tip"), int(dimensiuni), pts if pts is not None else "?", pozitie if pozitie is not None else "?",
		"confirmat" if mesaj else "neconfirmat"))


def _mesajDash(nav):
	c = _urmaritor.curent
	if c and c.get("drm_dash") and nav is not None and c.get("nav") is nav:
		termen, mesaj = c["drm_dash"]
		if _urmaritor.ceas() < termen and c.get("generatie") == getattr(nav, "hdsGeneratieZap", None):
			ref = nav.getCurrentlyPlayingServiceReference()
			if ref is not None and ref.toString() == c.get("referinta"):
				return mesaj
	return ""


def _acelasiTS(nav, c):
	if (nav is not c.get("nav") or c.get("motiv") or
			getattr(nav, "hdsGeneratieZap", None) != c["generatie"] or
			getattr(nav, "_hdsXtream", None) is not c["extern_ts"]):
		return False
	# The external relay owns the native URL, Navigation keeps the bouquet URL.
	ref = nav.getCurrentlyPlayingServiceReference()
	return ref is not None and (c["extern_ts"] is not None or ref.toString() == c["referinta"])


def mesajCurent(nav):
	"""Share the current channel diagnostic with the web panel."""
	if _urmaritor.curent and _urmaritor.curent.get("drm_dash"):
		mesaj = _mesajDash(nav)
		if mesaj:
			return mesaj
	if _urmaritor.curent and _urmaritor.curent.get("mesaj_http"):
		return _urmaritor.curent["mesaj_http"] if _acelasiFlux(nav, _urmaritor.curent) else ""
	c = _urmaritor.curent
	if c is not None and c.get("lent") and nav is c.get("nav") and getattr(nav, "_hdsXtream", None) is c.get("xtream"):
		return c["lent"]
	if c and c.get("ritm_ts") and _acelasiTS(nav, c):
		return c["ritm_ts"]
	if c is None or nav is None:
		return ""
	ref = nav.getCurrentlyPlayingServiceReference()
	if c.get("fara_imagine"):
		from Components.HdsIptvReconectare import referintaUrmarita
		if c.get("generatie") != getattr(nav, "hdsGeneratieZap", None):
			return ""
		ref = referintaUrmarita(nav, ref)
	if ref is None or ref.toString() != c.get("referinta"):
		return ""
	if c.get("fara_imagine"):
		return _(T_FARA_IMAGINE)
	return c.get("mesaj_debit", "") if c.get("redare_ms") is None else ""


def _imagineDecodor(citeste):
	"""Only on the /proc worker. When frames are missing, the driver may return -1 as ffffffff."""
	try:
		stare = citeste("/proc/hisi/msp/vdec00")
		if stare:
			from Components.HdsEcranNegru import cadre_din_text
			cadre = cadre_din_text(stare)
			if cadre and cadre[0]:
				return "cadre" if cadre[1] > 0 else "zero"
	except (OSError, ValueError, ImportError):
		pass
	try:
		x = int(citeste("/proc/stb/vmpeg/0/xres").strip(), 16)
		if not 0 < x < 65535:
			return "fara_marime"
		y = int(citeste("/proc/stb/vmpeg/0/yres").strip(), 16)
		return "imagine" if 0 < y < 65535 else "fara_marime"
	except (OSError, ValueError, AttributeError, TypeError):
		return None


def _canalFaraImagine(nav, c, decodor, jurnal=False):
	"""Only live TV streams. An external player may declare no track, even when playing video."""
	from Components import HdsIptvReconectare as R
	from Components.Converter import HdsCommon as C
	from enigma import iServiceInformation as I
	ref = R.referintaUrmarita(nav, nav.getCurrentlyPlayingServiceReference())
	if ref is None or ref.toString() != c["referinta"]:
		return False
	legatura = R._legaturaActiva()
	if legatura and getattr(legatura.session, "pipshown", False):
		return False
	pr = C.parse_ref(c["referinta"])
	cale = pr["path"]
	if pr["stype"] in C.RADIO_STYPES or C.is_audio_url(cale.split("|", 1)[0]) or _film(nav):
		return False
	if not (R.eFluxDinAfara(cale) or R.eCanalViu(cale)):
		return False
	service = nav.getCurrentService()
	info = service and service.info()
	# The resolution from metadata does not contradict an active counter that has not output any frame.
	if not info or (not jurnal and decodor != "zero" and 0 < info.getInfo(I.sVideoHeight) < 65535):
		return False
	if c["tip"] == "1":
		return not (info.getInfo(I.sAudioPID) > 0 and info.getInfo(I.sVideoPID) <= 0)
	return c["tip"] != "4097" or info.getInfo(I.sUser + 17) != 0


def _ascundeLipsaImagine(c):
	if not c.pop("fara_imagine", False):
		return
	toast = c.pop("toast", None)
	if toast is not None:
		toast._ascunde()
	else:
		from Tools import Notifications
		Notifications.RemovePopup(id="HdsFluxVideo")


class CoadaDecodor:
	"""Source socket data, without attributing global traffic to the channel."""
	def __init__(self):
		self.ultima = None
		self.de_la = None
		self.anuntat = False

	def pas(self, date, acum, pauza=False):
		if not isinstance(date, (tuple, list)) or len(date) != 4:
			self.ultima, self.de_la, self.anuntat = None, None, False
			return None
		epoch, primiti, cititi, coada = date
		semn = (epoch, cititi)
		if pauza or coada < COADA_PLINA or cititi <= 0:
			self.de_la, self.anuntat = None, False
		elif semn != self.ultima or self.de_la is None or acum < self.de_la:
			self.de_la, self.anuntat = acum, False
		elif not self.anuntat and acum - self.de_la >= 10.0:
			self.anuntat = True
			return "oprit de decodor: playerul nu mai citeste | primiti %d octeti | cititi %d octeti | coada %s" % (
				primiti, cititi, _octeti(coada))
		self.ultima = semn
		return None


def _faraCadreHevc(citeste):
	"""Worker only. Missing nodes or a different VFMW selection are not evidence of failure."""
	import re
	try:
		if (citeste("/proc/stb/vmpeg/0/xres").strip().lower() != "ffffffff"
				or citeste("/proc/stb/vmpeg/0/framerate").strip() != "-1"):
			return False
		status = citeste("/proc/vfmw/info")
		table = re.search(r"chan status:\n(.*?)^-{3,}", status, re.S | re.M)
		if "VFMW INFO" not in status or not table:
			return False
		active = []
		for row in table[1].splitlines():
			if not row.strip():
				continue
			channel = re.fullmatch(r"chan: (\d{1,2}), is open: ([01]), is run: ([01]), priority: \d+", row.strip())
			if not channel:
				return False
			if channel[2] != channel[3]:
				return False
			if channel[3] == "1":
				active.append(channel[1])
		if not active:
			return True
		# The selected channel is global. Never write the selector or guess during PiP.
		if len(active) != 1:
			return False
		text = citeste("/proc/vfmw/channel")
		if re.findall(r"CHAN\s*\[(\d+)\]\s*INFO", text) != active:
			return False
		for key, value in (("IsOpen", "1"), ("IsRun", "1"), ("eVidStd", "HEVC"),
				("DecodeFrameNum", "0"), ("OutputFrameNum", "0")):
			if re.findall(r"^\s*" + key + r"\s*:\s*(\S+)\s*$", text, re.M) != [value]:
				return False
		return True
	except (OSError, ValueError, TypeError, AttributeError):
		return False


def _cadreAudio(citeste):
	"""ServiceApp may have no live position even while ADEC is playing."""
	import re
	try:
		m = re.search(r"FrameNum\(Total/Error\)\s*:\s*(\d+)\s*/\s*(\d+)", citeste("/proc/msp/adec00"))
		if m and int(m[1]) >= int(m[2]):
			return int(m[1]) - int(m[2])
	except (OSError, ValueError, TypeError):
		pass
	return None


def _avansHevc(c, key, when, value, minimum, limit):
	"""Track each clock separately. Seek, counter reset or a delayed read starts a new window."""
	if value is None:
		c.pop(key, None)
		return False
	start, first, last, previous = c.get(key, (when, value, when, value))
	if when - last > 3 or not 0 <= value - previous <= limit:
		start, first = when, value
	c[key] = start, first, when, value
	return when - start >= 12 and value - first >= minimum and value > previous


def _candidatHevc(c):
	"""Only a live, unmodified 5002 reference, including a plugin's loopback relay."""
	from Components import HdsIptvReconectare as R
	from enigma import iServiceInformation as I
	nav = c["nav"]
	ref = nav.getCurrentlyPlayingServiceReference()
	if (ref is None or ref.type != 5002 or ref.getData(7) or ref.toString() != c["referinta"]
			or getattr(nav, "hdsGeneratieZap", None) != c["generatie"]
			or not R._activ() or _film(nav)):
		return None
	leg = R._legaturaActiva()
	if leg and (getattr(leg.session, "pipshown", False) or getattr(leg.infobar, "seekstate", (0,))[0] == 1):
		return None
	path = ref.getPath()
	url = urlsplit(path.split("#", 1)[0].split("|", 1)[0])
	if url.scheme not in ("http", "https") or not url.hostname:
		return None
	if not (R.eCanalViu(path) or R.eFluxDinAfara(path)):
		if url.hostname not in ("127.0.0.1", "localhost", "::1") or not url.path.lower().endswith((".m3u8", ".ts")):
			return None
	info = nav.getCurrentService().info()
	# ServiceApp may report resNA for the short V_HEVC description.
	if (info.getInfo(I.sVideoType) in (7, -1) and 0 < info.getInfo(I.sVideoWidth) < 65535
			and 0 < info.getInfo(I.sVideoHeight) < 65535):
		return ref


class Urmaritor(object):
	"""write(level, message) and clock: the probes. read/processes (Sampling), timer (start/stop, called pas() at PAS_MS),
	announce(nav, started, code) and clear() (deletes message when a service starts): on receiver; without them (old probes) nothing
	measured and nothing on screen."""

	def __init__(self, scrie=None, ceas=None, citeste=None, procese=None, temporizator=None, anunta=None, curata=None, fundal=False):
		self._scrie = scrie
		self.ceas = ceas or time.monotonic
		self.curent = None
		self._ora = []
		self._citeste = citeste
		self._procese = procese
		self.temporizator = temporizator
		self._anunta = anunta
		self._curata = curata
		self.fundal = fundal
		self._lectura = None
		self._generatie = None

	def _rand(self, nivel, mesaj, modul="flux"):
		acum = self.ceas()
		self._ora = [t for t in self._ora if acum - t < 3600]
		if len(self._ora) >= MAX_RANDURI_ORA:
			return
		self._ora.append(acum)
		if self._scrie is not None:
			self._scrie(nivel, mesaj)
			return
		from Components import HdsJurnal
		(HdsJurnal.avert if nivel == "AVERT" else HdsJurnal.info)("zap", modul, mesaj)

	def _esantionare(self):
		return self.curent.get("es") if self.curent is not None else None

	def _pornitRedarea(self):
		if self.curent.get("redare_ms") is None:
			self.curent["redare_ms"] = int(round((self.ceas() - self.curent["t0"]) * 1000))
			es = self._esantionare()
			if es is not None:
				# Frame/audio has already started, even if initial traffic was
				# before the first sampling. Subsequent lack of data is measured.
				es.au_venit = True

	def eveniment(self, nav, ev):
		generatie = getattr(nav, "hdsGeneratieEveniment", None)
		generatie = generatie() if generatie is not None else None
		# BTS1212P: old event does not close new service; a channel request without effect does not hide the service's
		# own events. IPM1212A: without evStart seen, the reference is the zap generation from tracking startup.
		reper = self._generatie
		if reper is None and self.curent is not None:
			reper = self.curent.get("generatie")
		if generatie is not None and reper is not None and generatie < reper:
			return
		E = _evenimente()
		if ev == E["start"]:
			self._generatie = generatie
			if self.curent is not None:
				self._inchide("oprit (alt canal)")
			if self._curata is not None:
				try:
					self._curata()
				except Exception as e:
					print("[HdsJurnalZapFlux] mesajul vechi: %r" % (e,))
			self._porneste(nav)
		elif self.curent is None:
			return
		elif ev == E["end"]:
			self._inchide("evEnd (stand-by sau oprire)" if _standby() else "evEnd")
		elif (ev in (E["user"] + 16, E["eof"]) and not self.curent.get("mesaj_http")
				and (not self.curent.get("motiv") or self.curent.get("motiv_provizoriu"))
				and (failure := _citesteEroarePlayer(nav, self.curent))):
			# Capture the cause before EOF clears the service. Only one owner displays the error.
			status, label, announced = failure
			mesaj = _mesajHttp(status)
			self.curent["mesaj_http"] = mesaj
			self.curent["refuz_http"] = refuzPlayer(status, nav.getCurrentlyPlayingServiceReference())
			self.curent["motiv"] = "%s HTTP %s | %s" % (label, status, mesaj)
			if announced:
				self.curent["anuntat"] = True
			self._oprireSingura(nav, 16 if ev != E["eof"] else None)
		elif ev == E["eof"]:
			if not self.curent.get("motiv"):
				self.curent["motiv_provizoriu"] = True
				es = self._esantionare()
				if es is not None and es.player and self.curent.get("extern") is not False:
					# ServiceApp can signal EOF even before the first frame.
					self.curent["motiv"] = "playerul extern (%s) s-a oprit singur" % es.player
				elif self.curent.get("extern"):
					self.curent["motiv"] = "ServiceApp a semnalat evEOF"
				else:
					self.curent["motiv"] = "playerul a semnalat sfarsitul fluxului (EOS sau termen de conectare)"
			self.curent["eof"] = True
			self._oprireSingura(nav, None)
		elif ev == E["user"] + PORNIT_REDARE or ev == E.get("video"):
			if ev == E.get("video"):
				self.curent["marime_video"] = True
				if self.curent.get("fara_imagine"):
					self.curent["verificat_video"] = True
				_ascundeLipsaImagine(self.curent)
			self._pornitRedarea()
		elif ev == E.get("info"):
			es = self._esantionare()
			extern = self.curent.get("extern")
			if extern or (extern is None and es is not None and es.player):
				self._pornitRedarea()
			elif self.curent.get("tip") == "1" and self.curent.get("redare_ms") is None and doarSunet(nav):
				# servicemp3 trimite evUpdatedInfo inainte sa cante (are evUser+17), ServiceApp are regula de sus
				self._pornitRedarea()
		elif ev - E["user"] in ERORI:
			if not self.curent.get("motiv"):
				# A generic failure can precede the detailed getter. Keep codec errors final.
				self.curent["motiv_provizoriu"] = ev == E["user"] + 16
				self.curent["motiv"] = motivPlayer(nav, ev - E["user"])
				try:
					self.curent["mesaj_debit"] = _mesajDebit(nav, self.curent, ev - E["user"], self.ceas())
				except (ImportError, AttributeError, TypeError, ValueError):
					self.curent["mesaj_debit"] = ""
				if self.curent["mesaj_debit"]:
					self.curent["motiv"] += "; " + self.curent["mesaj_debit"]
			self._oprireSingura(nav, ev - E["user"])

	def _oprireSingura(self, nav, cod):
		"""On-screen message, only once per stream (announce decides if and what)."""
		c = self.curent
		if c is None or c.get("anuntat") or self._anunta is None:
			return
		c["anuntat"] = True
		_ascundeLipsaImagine(c)
		try:
			if self._anunta(nav, c.get("redare_ms") is not None, cod) is False:
				# EOF without details scheduled a retry. FF_ERROR may arrive after it and cancel it.
				c["anuntat"] = False
		except Exception as e:
			print("[HdsJurnalZapFlux] mesajul: %r" % (e,))

	def _recuperaHevc(self, c):
		"""AS1070: playback progress can come entirely from audio. Retry once via the native hardware path."""
		now = self.ceas()
		if now - c["t0"] > 45:
			c["hevc_gata"] = True
			return False
		sample = c.pop("hevc_proba", None)
		if not sample:
			return False
		when, missing, pos, audio = sample
		if not missing:
			c["hevc_gata"] = True
			return False
		if (pos and pos[1]) or now - when > 3:
			c.pop("hevc_pts", None)
			c.pop("hevc_audio", None)
			return False
		if not (_avansHevc(c, "hevc_pts", when, pos[0] if pos else None, 8 * 90000, 4 * 90000)
				or _avansHevc(c, "hevc_audio", when, audio, 80, 500)):
			return False
		c["hevc_gata"] = True
		nav = c["nav"]
		try:
			ref = _candidatHevc(c)
			if ref is None:
				return False
			from enigma import eServiceReference
			from Components.HdsSoftwareVideo import MARKER_NATIVE
			retry = eServiceReference(ref.toString())
			retry.setData(7, MARKER_NATIVE)
			self._rand("AVERT", "5002 HiSilicon: vmpeg ffffffff/-1, VFMW fara cadre, reiau prin playerul integrat")
			if nav.playService(retry, forceRestart=True, adjust=False):
				self._rand("AVERT", "5002 HiSilicon: playerul integrat nu a pornit")
			return True
		except Exception as e:
			self._rand("AVERT", "5002 HiSilicon: reluare indisponibila (%s)" % type(e).__name__)
			return False

	def _ritmTS(self, c):
		nav = c["nav"]
		lent = False
		if _acelasiTS(nav, c):
			flux = c["extern_ts"]
			if flux is not None:
				m = flux.masura
				lent = m and m.tsLent(self.ceas())
			else:
				from Components import HdsIptvAdrese as A
				f = A.stareCale(c["referinta"]) or {}
				lent = f.get("ts_lent") and f["inceput"] >= c["t0"]
		if lent:
			poz = pozitieRedare(nav)
			lent = not (poz and poz[1]) and not _film(nav)
		if not lent:
			if c.pop("ritm_ts", None) and not c.get("motiv") and self._curata:
				self._curata()
		elif not c.get("ritm_ts"):
			c["ritm_ts"] = _("Flux IPTV prea lent pentru redare.")
			self._rand("AVERT", c["ritm_ts"])
			if not c.get("avertizat_ts") and self._anunta:
				c["avertizat_ts"] = True
				self._anunta(nav, c.get("redare_ms") is not None, "ts")

	def pas(self):
		"""Sample throughput and interruptions while a stream is active."""
		c = self.curent
		if c is not None and c.get("nav") is not None:
			nav = c["nav"]
			if _generatieServiciu(nav) != c.get("generatie"):
				self._inchide(_("oprit (altă cerere de canal)"))
				return
			if _standby():
				# stopService also cancels a resolver that might never return.
				# Release ownership before a synchronous evEnd or late reply.
				self._inchide("oprit (stand-by sau oprire)")
				nav.stopService()
				return
		if c is not None and c.get("xtream") is not None:
			self._verificaXtream(c)
		if c is not None and c.get("coada") is not None:
			try:
				from enigma import iServiceInformation
				service = c["nav"].getCurrentService()
				info = service.info() if service is not None else None
				date = info.getInfoObject(iServiceInformation.sHdsHttpReception) if info is not None else None
				poz = pozitieRedare(c["nav"])
				mesaj = c["coada"].pas(date, self.ceas(), pauza=bool(poz and poz[1]))
				if mesaj:
					self._rand("AVERT", mesaj)
			except Exception:
				c["coada"].pas(None, self.ceas())
		if c and "extern_ts" in c:
			self._ritmTS(c)
		if self.fundal:
			self._culegeLecture()
			if c and c.get("tip") == "5002" and not c.get("hevc_gata") and not c.get("motiv"):
				if self._recuperaHevc(c):
					return
		es = self._esantionare()
		if es is None:
			if self.temporizator is not None and not (c is not None and c.get("coada") is not None):
				self.temporizator.stop()
			return
		if self.fundal:
			self._cereLecture(es)
			return
		for nivel, mesaj in es.pas():
			self._rand(nivel, mesaj, "redare")

	def _verificaImagine(self, c, decodor):
		# AS1164: PLAY and audio advance do not confirm picture. Conversely, 5001/5002 can play
		# without evVideoSizeChanged. We do not interpret missing nodes as failure of a confirmed playback.
		if c.get("verificat_video") or c.get("motiv"):
			return
		nav = c["nav"]
		if (decodor in ("cadre", "imagine") or (decodor is None and c["redare_ms"] is not None)
				or (decodor != "zero" and c.get("marime_video")) or not _canalFaraImagine(nav, c, decodor)):
			c["verificat_video"] = True
			_ascundeLipsaImagine(c)
			return
		# We do not announce after a single missed read or when picture arrives right at the threshold.
		if "proba_video" not in c or c["proba_video"] != decodor:
			c["proba_video"] = decodor
			return
		poz = pozitieRedare(nav)
		if poz and poz[1]:
			_ascundeLipsaImagine(c)
			return
		if c.get("video_anuntat"):
			return
		# AddPopup alone can wait for return to TV bar. Own message over plugin, without
		# taking its keys and without closing the other screen's message on zap.
		from Screens.Toast import Toast
		from Screens.MessageBox import MessageBox
		toast = Toast()
		c["fara_imagine"] = c["video_anuntat"] = True
		self._rand("AVERT", "fara imagine dupa %s | %s" % (_durata(self.ceas() - c["t0"]), c["nume"]))
		try:
			if toast._arataPeLoc(_(T_FARA_IMAGINE), MessageBox.TYPE_INFO, MESAJ_S):
				c["toast"] = toast
				return
		except Exception as e:
			print("[HdsJurnalZapFlux] mesaj video: %s" % type(e).__name__)
		from Tools import Notifications
		Notifications.AddPopup(text=_(T_FARA_IMAGINE), type=MessageBox.TYPE_INFO, timeout=MESAJ_S, id="HdsFluxVideo")

	def _verificaXtream(self, c):
		# Use this request only. Network totals also include downloads and recordings.
		nav, flux = c["nav"], c["xtream"]
		m = flux.masura
		acum = self.ceas()
		poz = pozitieRedare(nav)
		if poz and (poz[1] or poz[0] != c.get("poz_xtream")):
			c["poz_xtream"], c["miscare"] = poz[0], acum
		lent = False
		if (flux is getattr(nav, "_hdsXtream", None) and m and m.tampon is not None and
				not m.tampon.octeti and not m.eroare_sursa and m.raspuns_ms is not None):
			start = m.inceput + m.raspuns_ms / 1000.
			if acum - max(start, c.get("miscare", start)) >= 6:
				lent = acum - m.ultim >= 6 or (c.get("redare_ms") is None and m.octeti * 8 < (acum - start) * 1000000)
		if not lent:
			if c.pop("lent", None) and self._curata:
				self._curata()
		elif not c.get("lent"):
			c["lent"] = _("Flux IPTV prea lent. Se așteaptă date de la server.")
			self._rand("AVERT", c["lent"])
			if not c.get("avertizat") and self._anunta:
				c["avertizat"] = True
				self._anunta(nav, c.get("redare_ms") is not None, None)

	def _culegeLecture(self, curent=None, publica=True):
		lectura = self._lectura
		if lectura is None or not lectura.get("gata"):
			return
		self._lectura = None
		c = self.curent if curent is None else curent
		if c is None or c.get("es") is not lectura["es"]:
			return
		if publica and "hevc" in lectura:
			c["hevc_proba"] = lectura["hevc"]
		c["rezumat_proc"] = lectura.get("rezumat", "")
		c["avans_proc"] = lectura.get("avans", False)
		# AS1158: and the last read completed before stop belongs to this stream. At stop
		# we no longer ask the service or decoder: they may belong to another channel.
		if "video_jurnal" in lectura:
			video = lectura["video_jurnal"]
			repetat = c.get("proba_jurnal", _FARA_OBSERVATIE) == video
			c["fara_cadre"] = repetat and video in ("zero", "fara_marime")
			c["proba_jurnal"] = video
			# The first size may still be from the previous channel. On boards
			# without nodes we do not insist after the usual check at start.
			if (video in ("cadre", "imagine") and repetat) or (video is None and c.get("verificat_video")):
				c["jurnal_video_incheiat"] = True
		c["blocaj_video"] = lectura.get("blocaj_video")
		if publica:
			for nivel, mesaj in lectura.get("randuri", ()):
				self._rand(nivel, mesaj, "redare")
			if "imagine" in lectura:
				self._verificaImagine(c, lectura["imagine"])

	def _cereLecture(self, es):
		# A single worker, including when an old read is still waiting in the kernel.
		if self._lectura is not None:
			return
		try:
			observatie = es.observa() if es.observa is not None else None
			if isinstance(observatie, dict):
				observatie["la"] = self.ceas()
		except Exception:
			observatie = None
		canal = self.curent
		hevc = (canal and canal.get("tip") == "5002" and not canal.get("hevc_gata") and not canal.get("motiv")
			and canal.get("redare_ms") is not None and isinstance(observatie, dict)
			and observatie["la"] - canal["t0"] >= 3 + canal["redare_ms"] / 1000.)
		lectura = self._lectura = {"es": es}
		c = self.curent
		verifica = (not c.get("verificat_video") and not c.get("motiv")
			and self.ceas() - c["t0"] >= PRAG_IMAGINE_S - PAS_MS / 1000.)
		# For the log we also track zaps shorter than the message threshold. The
		# size from the manifest is not proof that the decoder gave picture.
		jurnal = self._urmaresteVideo(c, observatie)

		def citeste():
			try:
				# Read the hardware clock off the UI thread, close to the sink sample.
				if isinstance(observatie, dict) and "intrare" in observatie:
					from Components.HdsIptvRedare import _ptsVideo
					pts = _ptsVideo()
					if self.ceas() - observatie["la"] <= .25:
						observatie["decodor"] = pts
				lectura["randuri"] = es.pas(observatie)
				if hevc:
					missing = _faraCadreHevc(es.citeste)
					lectura["hevc"] = (observatie["la"], missing, observatie.get("pozitie"),
						_cadreAudio(es.citeste) if missing else None)
				lectura["rezumat"] = es.rezumat()
				if isinstance(observatie, dict) and "decodor" in observatie and es.video and es.video.blocat:
					lectura["blocaj_video"] = observatie["la"]
				lectura["avans"] = es.a_avansat
				if verifica or jurnal:
					video = _imagineDecodor(es.citeste)
					if verifica:
						lectura["imagine"] = video
					if jurnal:
						lectura["video_jurnal"] = video
			except Exception:
				lectura["randuri"] = ()
			finally:
				lectura["gata"] = True
		try:
			import _thread
			_thread.start_new_thread(citeste, ())
		except Exception:
			self._lectura = None

	@staticmethod
	def _urmaresteVideo(c, observatie):
		if c["redare_ms"] is None or c.get("jurnal_video_incheiat") or c.get("motiv"):
			return False
		poz = observatie.get("pozitie") if isinstance(observatie, dict) else None
		if poz and poz[1]:
			c.pop("proba_jurnal", None)
			c.pop("fara_cadre", None)
			return False
		# At PLAY the radio tracks may still be missing. We check the type
		# only before confirming a negative probe, while the service is active.
		if c.get("proba_jurnal") in ("zero", "fara_marime") and not c.get("fara_cadre"):
			try:
				if not _canalFaraImagine(c["nav"], c, None, jurnal=True):
					c["jurnal_video_incheiat"] = True
					return False
			except Exception:
				return False
		return True

	def _porneste(self, nav):
		text, nume_info = _refAcum(nav)
		tip, adresa, nume_ref = _desparte(text)
		gp = gazdaPort(adresa)
		if not gp:
			if self.temporizator is not None:
				self.temporizator.stop()
			return
		nume = (nume_ref or nume_info or "?").strip()
		if "//" in nume or "@" in nume or "%3a" in nume.lower():
			# a reference with unencoded ":" in the address: the piece after would be the whole address (with account), not the name
			nume = "?"
		generatie = _generatieServiciu(nav)
		extern = _serviceApp(nav)
		self.curent = {"t0": self.ceas(), "nume": nume, "redare_ms": None, "motiv": "", "tip": tip, "referinta": text,
			"nav": nav, "generatie": generatie, "extern": extern}
		self.curent["xtream"] = getattr(nav, "_hdsXtream", None)
		if tip == "1":
			self.curent.update(coada=CoadaDecodor(), nav=nav)
			if self.temporizator is not None:
				self.temporizator.start()
		detaliu = " | evStart generatie %s" % generatie if generatie is not None else ""
		self._rand("INFO", "flux pornit: %s | %s | %s" % (nume, tip, gp) + detaliu + (" | ServiceApp" if extern else ""))
		din_tuner = gp.startswith("local:") and gp[6:].isdigit() and int(gp[6:]) in porturiDinTuner()
		if (gp.startswith("local:") and "/tv/" in adresa) or getattr(nav, "_hdsXtream", None):
			self.curent["extern_ts"] = getattr(nav, "_hdsXtream", None)
		if self._citeste is not None and not din_tuner:
			self.curent["es"] = Esantionare(self.ceas, self._citeste, self._procese, pragOprire(adresa),
				lambda: _observatieExterna(nav, self.curent is not None and self.curent.get("redare_ms") is not None, extern),
				rafale_http=gp in ("internet (http)", "internet (https)"))
			self.curent["es"].extern = bool(extern)
			if self.temporizator is not None:
				self.temporizator.start()

	def _inchide(self, motiv=None):
		c, self.curent = self.curent, None
		if c is None:
			return
		_ascundeLipsaImagine(c)
		if c.get("ritm_ts") and not c.get("motiv") and self._curata:
			self._curata()
		if self.fundal:
			self._culegeLecture(c, publica=False)
		if self.temporizator is not None:
			self.temporizator.stop()
		if c.get("lent") and self._curata:
			self._curata()
		motiv_singur = c.get("motiv")
		if not motiv_singur and not motiv:
			motiv = "oprit (alt canal, stand-by sau iesire)"
			try:
				import Screens.Standby
				if Screens.Standby.inStandby is not None or Screens.Standby.inTryQuitMainloop:
					motiv = "oprit (stand-by sau oprire)"
			except Exception:
				pass
		redare = c.get("redare_ms")
		if c.get("fara_cadre"):
			stare = "fara imagine (pornire semnalata de player dupa %d ms)" % redare
		else:
			stare = "redarea pornita dupa %d ms" % redare if redare is not None else "redarea n-a pornit"
		parti = ["flux oprit dupa %s: %s" % (_durata(self.ceas() - c["t0"]), motiv_singur or motiv), c["nume"], stare]
		if c.get("diagnostic_ff"):
			parti.append(c["diagnostic_ff"])
		if c.get("eof") and "evEOF" not in motiv_singur:
			parti.append("evEOF")
		if c.get("generatie") is not None:
			parti.append("generatie %s" % c["generatie"])
		es = c.get("es")
		if es is not None:
			rezumat = c.get("rezumat_proc", "") if self.fundal else es.rezumat()
			if rezumat:
				parti.append(rezumat)
			avans = c.get("avans_proc", False) if self.fundal else es.a_avansat
			if redare is not None and not c.get("fara_cadre") and not avans:
				parti.append("pornirea semnalata de player; avansul nu a fost observat")
		# evEnd can cancel an ongoing startup. Lack of confirmation remains
		# written, but only player EOF/error proves an unrequested stop.
		self._rand("AVERT" if motiv_singur else "INFO", " | ".join(parti))


# ------------------------------------------------------------------ on receiver

def motivPlayer(nav, cod):
	"""Structured player cause, known fields only, without source text."""
	motiv = "eroarea playerului: %s (cod %d)" % (ERORI[cod], cod)
	try:
		from enigma import iServiceInformation
		service = nav.getCurrentService()
		info = service and service.info()
		campuri = (info.getInfoString(iServiceInformation.sUser + 15) if info else "").split("|", 3)
		fel = campuri[0]
		if fel in ("eroare", "fisier", "format", "negociere", "componenta", "lipsa", "nimic", "pornire", "video", "sunet"):
			motiv += "; motiv=" + fel
		if len(campuri) > 1:
			format_media = campuri[1].split(",", 1)[0].strip()
			if format_media in ("video/x-h264", "video/x-h265", "video/mpeg", "video/x-vp8", "video/x-vp9",
					"video/x-av1", "video/x-divx", "video/x-xvid", "audio/mpeg", "audio/x-ac3", "audio/x-eac3",
					"audio/x-dts", "audio/x-raw"):
				motiv += "; format=" + format_media
		if len(campuri) == 4:
			detaliu = campuri[3]
			if detaliu == "stream-error dns":
				motiv += "; DNS negasit"
			elif detaliu.startswith("stream-error http-"):
				status = detaliu[len("stream-error http-"):]
				if len(status) == 3 and status.isascii() and status.isdigit() and 300 <= int(status) <= 599:
					motiv += "; HTTP " + status
	except Exception:
		pass
	return motiv


def pozitieRedare(nav):
	"""Reuses IPTV watch; even streams not tracked by it can report their position.
	Called on the UI thread before background /proc reads."""
	try:
		from Components import HdsIptvReconectare as R
		leg = R._legaturaActiva()
		aceeasi = leg is not None and leg.session.nav is nav
		pauza = aceeasi and getattr(leg.infobar, "seekstate", (0,))[0] == 1
		if pauza:
			return None, True
		if aceeasi and leg.decizie.pornit:
			d = leg.decizie
			if not getattr(leg, "serviceapp", False) and d.ceas() - d.ultima_miscare <= 3 * R.VERIFICA_MS / 1000.0:
				return d.pozitie, pauza
		ref = nav.getCurrentlyPlayingServiceReference()
		cale = ref.getPath() if ref is not None else ""
		p = urlsplit(unquote(cale))
		if p.scheme not in SCHEME:
			return None
		service = nav.getCurrentService()
		seek = service and service.seek()
		pozitie = seek.getPlayPosition() if seek else None
		if pozitie and not pozitie[0] and isinstance(pozitie[1], int) and pozitie[1] >= 0:
			return pozitie[1], pauza
	except Exception:
		pass
	return None


def observatieRedare(nav, activ=True):
	"""Numeric snapshot on the UI thread; the /proc worker does not touch enigma2 objects."""
	date = {"pozitie": pozitieRedare(nav), "activ": activ}
	info = I = None
	try:
		service = nav.getCurrentService()
		info = service and service.info()
		from enigma import iServiceInformation as I
		if info:
			date["cadre"] = info.getInfo(I.sUser + 18)
			date["revizie"] = info.getInfo(I.sUser + 19)
			try:
				date["goliri"] = info.getInfo(I.sUser + 22)
			except Exception:
				pass  # Older backends may not implement the extra counter.
		streamed = service and service.streamed()
		if streamed:
			date["tampon"] = streamed.getBufferCharge()
	except Exception:
		pass
	if activ and info and I and not (date["pozitie"] and date["pozitie"][1]):
		try:
			tip = nav.getCurrentlyPlayingServiceReference().type
			if tip in (4097, 5001, 5002):
				raw = info.getInfoString(I.sUser + 21) if tip == 4097 else ""
				if raw:
					segment, pts = map(int, raw.split("|"))
					date["intrare"] = segment, pts
				elif info.getInfo(I.sVideoWidth) > 0 and info.getInfo(I.sVideoHeight) > 0:
					date["intrare"] = None
		except (AttributeError, TypeError, ValueError, RuntimeError):
			pass
	return date


def videoBlocat(nav):
	"""Only the latest completed observation of this zap may request recovery."""
	c = _urmaritor.curent
	if not c or c.get("nav") is not nav or c.get("generatie") != getattr(nav, "hdsGeneratieZap", None):
		return False
	la = c.get("blocaj_video")
	lectura = _urmaritor._lectura
	if lectura and lectura.get("gata") and lectura["es"] is c.get("es"):
		la = lectura.get("blocaj_video")
	return la is not None and 0 <= _urmaritor.ceas() - la <= 2.5


def _citesteFisier(cale):
	with open(cale) as f:
		return f.read()


def _procese():
	return [int(x) for x in os.listdir("/proc") if x.isdigit()]


class _Temporizator(object):
	"""Playback log eTimer, created at the first stream (nothing from enigma at loading)."""

	def __init__(self, functie):
		self.functie = functie
		self.ceas = None

	def start(self):
		if self.ceas is None:
			from enigma import eTimer
			self.ceas = eTimer()
			self.ceas.callback.append(self.functie)
		self.ceas.start(PAS_MS, False)

	def stop(self):
		if self.ceas is not None:
			self.ceas.stop()


def _standby():
	try:
		import Screens.Standby
		return Screens.Standby.inStandby is not None or bool(Screens.Standby.inTryQuitMainloop)
	except Exception:
		return False


def _refuzServicemp3(nav, ref):
	"""servicemp3 gave the reason (sUser+15): Screens/InfoBarGenerics.InfoBarFilmRefuz shows its message (only type 4097)."""
	try:
		if ref is None or ref.type != 4097:
			return False
		from Components import HdsFilmRedare
		service = nav.getCurrentService()
		info = service and service.info()
		return HdsFilmRedare.verdictDinInfo(info, ref.getPath(), canal=True) is not None
	except Exception:
		return False


def _film(nav):
	"""A known length = a file (a movie): there EOF is the natural end."""
	try:
		service = nav.getCurrentService()
		seek = service and service.seek()
		lungime = seek.getLength() if seek else None
		return bool(lungime and not lungime[0] and lungime[1] > 0)
	except Exception:
		return False


def _reconectare(ref):
	"""A channel that Components/HdsIptvReconectare starts again by itself (with the option enabled)."""
	try:
		from Components import HdsIptvReconectare as R
		# and streams outside our sources (.m3u lists in bouquets, XStreamity, Bouquet Maker): IRC, 15.11.2026
		return R.seReconecteaza(ref)
	except Exception:
		return False


def _pornire(cod):
	"""The channel has not provided an image yet and Components/HdsIptvReconectare starts it again by itself after this drop (IPT8)."""
	try:
		from Components import HdsIptvReconectare as R
		return R.pornireaContinua(cod)
	except Exception:
		return False


def _anuntaPeEcran(nav, pornit, cod):
	if _mesajDash(nav):
		return  # The DASH observer already owns the popup.
	ref = nav.getCurrentlyPlayingServiceReference()
	diagnostic = mesajCurent(nav)
	if cod == "ts":
		if diagnostic and not _standby():
			from Screens.MessageBox import MessageBox
			from Tools import Notifications
			Notifications.AddPopup(text=diagnostic, type=MessageBox.TYPE_INFO, timeout=MESAJ_S, id="HdsFlux")
		return
	c = _urmaritor.curent
	refuz = diagnostic and c.get("refuz_http")
	text = deAnuntat(pornit, standby=_standby(), refuz=not diagnostic and _refuzServicemp3(nav, ref), film=pornit and _film(nav),
		reconectare=pornit and not refuz and _reconectare(ref), pornire=not pornit and _pornire(cod))
	if text is None and not (diagnostic and getattr(nav, "_hdsXtream", None) and not _standby() and not _film(nav)):
		return False
	if refuz and _asteaptaCont(nav, c, ref, pornit):
		return
	_afiseaza(diagnostic or text, pornit, bool(diagnostic and c.get("mesaj_http")))


def _asteaptaCont(nav, c, ref, pornit):
	"""The refusal is already in the web panel. We complete the single message on the receiver in at most two seconds."""
	try:
		from Components.config import config
		if not config.usage.hds_iptv_cont.value:
			return False
		from Components.HdsIptvClient import contFluxXtream, stareContFlux
		cont = contFluxXtream(ref.getPath())
		if not cont:
			return False
		from twisted.internet import reactor
		from twisted.internet.threads import deferToThread
		cerere = deferToThread(stareContFlux, cont)
		cerere.addTimeout(2, reactor)
	except Exception:
		return False

	def gata(stare):
		if c is not _urmaritor.curent or not _acelasiFlux(nav, c) or _standby():
			return
		texte = {"activ": _("Activ"), "oprit": _("Oprit"), "expirat": _("Expirat"), "refuzat": _("acces refuzat")}
		c["mesaj_http"] += " %s: %s." % (_("Cont"), texte.get(stare, _("Indisponibil")))
		_afiseaza(c["mesaj_http"], pornit, True)

	cerere.addCallbacks(gata, lambda eroare: gata(None))
	return True


def _afiseaza(text, pornit, http):
	from Screens.MessageBox import MessageBox
	from Tools import Notifications
	Notifications.RemovePopup(id="HdsFlux")
	if http:
		# Over a plugin's player, the usual queue can wait for return to TV bar.
		try:
			from Screens.Toast import Toast
			toast = Toast()
			if toast._arataPeLoc(text, MessageBox.TYPE_ERROR, MESAJ_S):
				_urmaritor.toast_http = toast
				return
		except Exception as e:
			print("[HdsJurnalZapFlux] mesaj HTTP: %s" % type(e).__name__)
	Notifications.AddPopup(text=_(text), type=MessageBox.TYPE_INFO if pornit else MessageBox.TYPE_ERROR, timeout=MESAJ_S,
		id="HdsFlux")


def _curataEcranul():
	toast = getattr(_urmaritor, "toast_http", None)
	if toast is not None:
		_urmaritor.toast_http = None
		toast._ascunde()
	from Tools import Notifications
	Notifications.RemovePopup(id="HdsFlux")


def _pas():
	try:
		_urmaritor.pas()
	except Exception as e:
		try:
			print("[HdsJurnalZapFlux] pas: %r" % (e,))
		except Exception:
			pass


_urmaritor = Urmaritor(citeste=_citesteFisier, procese=_procese, temporizator=_Temporizator(_pas), anunta=_anuntaPeEcran,
	curata=_curataEcranul, fundal=True)


def opreste(nav):
	"""Navigation.stopService cancels tracking even without backend evEnd."""
	try:
		if _urmaritor.curent is not None and _urmaritor.curent.get("nav") is nav:
			_urmaritor._inchide(_("oprit (cerere explicită)"))
	except Exception as e:
		print("[HdsJurnalZapFlux] oprirea: %s" % type(e).__name__)


def eveniment(nav, ev):
	"""From Navigation.dispatchEvent: a main service event. Never throws."""
	try:
		_urmaritor.eveniment(nav, ev)
	except Exception as e:
		try:
			print("[HdsJurnalZapFlux] %r" % (e,))
		except Exception:
			pass
