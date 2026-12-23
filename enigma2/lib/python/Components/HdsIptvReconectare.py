# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsIptvReconectare (0.7.5): the internet channel that was working and stopped (internet dropped for a few seconds, router rebooted,
# server closed the stream) starts again by itself, without the user changing the channel twice.
#
# Two layers, without stepping on each other's toes:
# - the relay (Components/HdsIptvAdrese.py) attempts to reconnect to the server at most 6 times in a row (0.5..4 s, ~16 s); the player only sees a
#   pause. When the relay gives up, it closes the stream and the player (servicemp3) triggers evEOF; a GStreamer error triggers evUser+10/11/12/16.
# - here: at evEOF or an error on a channel that WAS WORKING, the channel is started again (same channel, only if the user hasn't changed
#   the channel and the receiver is not in standby), after 2, 5, 10, 20, 30, 60, 60, 60 s (~4 minutes: how long a router reboot takes),
#   and after 60 s of good playback, the counter resets. An image that stays frozen for 30 s (longer than the relay, so they don't
#   fight) without a pause requested by the user is counted as a
# drop. It does not restart: a movie (key "v..." or a known length: at the end of a movie, EOF is natural), satellite channels.
#
# PATIENT STARTUP (IPT8, 0.7.8; LinuxSat 164215 #145): a channel that hasn't shown an image yet and drops (servicemp3 gives up at
# 15 s without headers, at 25 s without PLAYING, or the provider responds empty while their channel is still starting) starts
# again by itself, silently, after PASI_PORNIRE_S, up to PORNIRE_S from channel selection. Only transient drops (evEOF, stream
# error without other reason, TRANSIENT types from sUser+15); a refused format or decoder (evUser+10/11/12, other types) reports
# immediately, as before. While a startup is scheduled, failure messages (Components/HdsJurnalZapFlux, InfoBarFilmRefuz) and
# the "did not start" sign (Components/HdsIptvRedare.py) wait; after the deadline, they remain as before. The counter does not
# resume on our startup, but only on a startup that is not ours (another channel, wake up, return from
# player). The HdsIptvRedare loading window appears automatically on restart ("Connecting to server..."): nothing to confirm (1f rule).
#
# Archive shows (Screens/HdsIptvArhiva.py, key a<id>-...) do not restart: when one ends (evEOF after it has played), the receiver switches
# automatically, after INAPOI_LA_DIRECT_S, to its live channel (only if the user hasn't changed in the meantime; with archive disabled in settings,
# no). Without this, the screen would stay on the last frame.
#
# Internet channels not from our sources (IRC, 15.11.2026): .m3u lists placed in bouquets, bouquets made by XStreamity or
# Bouquet Maker, any 4097/5001/5002 reference with a stream address. Previously reconnection bypassed them (eCanalViu requires our
# relay path), and a stream that worked then stopped froze on the last frame. Now they restart the same way, under the same
# conditions: they worked, are not a movie (known length, file extension, /movie/ or /series/ from Xtream), do not originate from the
# receiver (127.0.0.1: Online radio and local relays have their own reconnection). Without our relay there is no byte counting: the
# still image is judged only by the player-given position. With ServiceApp (exteplayer3, gstplayer) startup is visible from
# evUpdatedInfo (ServiceApp does not send evUser+17), only when ServiceApp actually plays (5001/5002, or 4097 with "replace
# servicemp3"). Navigation also watches silent HTTP opens on 5002 in plugin players without a channel InfoBar.
#
# TWO-STEP STARTUP (IRC0512A, AS468: Stalker channels in AJPanel start in 4-6 s): some plugins start the channel first with a
# pass-through address (drops in ~1 s), then, during its drop, with the real address. The end event of the old address then reaches us
# after the new one starts (Navigation.hdsGeneratieEveniment) and restarts it at 2 s, cutting it while it was opening. Now an event
# from the previous service no longer affects the tracking of the new one (Link._oldEvent); the new address keeps its guard, and if
# it stops by itself in the first PE_LOC_FEREASTRA_S, it is started again immediately (PE_LOC_S), once per channel selection, without
# consuming the steps below. Without two-step startup, the behavior is the previous one.
#
# Optional: config.usage.hds_iptv_reconectare (Yes by default; setup.xml hds_iptv_functii, web /settings?id=hds_iptv_functii). Off: no
# clock started, nothing tracked. The top part (Decision) does not require enigma2: it is tested on
# PC (tools repository, tests/test_iptv_ipi_075.py).

import re
import time

from Components import HdsIptvSurse as I

_ARHIVA = re.compile(r"^a\d{1,12}-\d{12}-\d{1,4}$")   # same form as HdsIptvClient.cheieArhiva (without client import here)

PASI_S = (2, 5, 10, 20, 30, 60, 60, 60)   # wait before each restart
SANATOS_S = 60.0                           # such good playback clears the counter
OPRIT_S = 30.0                             # frozen image only (relay gives up after ~16 s): crash
VERIFICA_MS = 2000                         # how often it checks the image, only while a tracked internet channel is running
INAPOI_LA_DIRECT_S = 3                     # after the end of an archive show, its live channel
PASI_PORNIRE_S = (2, 3, 5, 5, 8, 10)       # channel that hasn't displayed an image yet: wait before each restart
PORNIRE_S = 45.0                           # how long from channel selection it keeps trying (other images: 30 s of souphttpsrc)
PE_LOC_S = 0.1                             # IRC0512A: new address of a two-step startup that stops by itself restarts immediately
PE_LOC_FEREASTRA_S = 10.0                  # ... only if it stops within these seconds from replacing the old address
# types in sUser+15 (lib/service/servicemp3.cpp, rejects) after which a channel that hasn't started yet is retried: stream error
# without other reason (souphttpsrc without response), source (link), undiscovered format (typefind without bytes: empty response)
TRECATOARE = ("", "eroare", "fisier", "format")


def trecator(cod=None, fel=""):
	"""Is a crash before the first image retried? code None = evEOF, 16 = other error: after type in sUser+15 (an evEOF coming after
	a rejection of the same startup, e.g., sourceTimeout at 25 s after "negotiation", remains rejection); 10, 11, 12 = sound
	or image rejected, missing element: no."""
	if cod in (10, 11, 12):
		return False
	return (fel or "") in TRECATOARE


def eCanalViu(cale):
	"""(sid, key) for a user's live internet channel, otherwise None. Movies from the list ("v<id>.<ext>") and archive shows
	("a<id>-<YYYYMMDDHHMM>-<minutes>", Screens/HdsIptvArhiva.py) no: they have an end."""
	sid, cheie = I.desparteCale(cale)
	if sid is None or not cheie or cheie.startswith("v") or _ARHIVA.match(cheie):
		return None
	return sid, cheie


SCHEME_FLUX = ("http", "https", "rtsp", "rtmp", "rtmps", "rtp", "udp", "mms", "hls")
# file extensions (movie, series, music): there the end is natural, not a crash
_EXT_FISIER = re.compile(r"\.(mkv|mp4|m4v|avi|mov|wmv|webm|mpg|mpeg|vob|iso|divx|xvid|3gp|ogv|flv|mp3|flac|ogg|m4a|wav|wma|aac)$", re.I)
# movies and series from Xtream (http://host/movie/u/p/1.mkv, /series/...): movie, even without extension
_VOD_XTREAM = re.compile(r"/(movie|series)/", re.I)
MOD_PLAYER_HDS = (0x48445355, 0x48445359)   # data[7]: receiver player (HBB0612A) and processor playback, at servicemp3
SERVICEAPP_TIPURI = (5001, 5002)            # references played only by ServiceApp (gstplayer, exteplayer3)
SERVICEAPP_SO = "/usr/lib/enigma2/python/Plugins/SystemPlugins/ServiceApp/serviceapp.so"
SERVICEAPP_INLOCUIESTE = "/etc/enigma2/serviceapp_replaceservicemp3"   # ServiceApp also plays 4097 (read at interface startup)


def eFluxDinAfara(cale):
	"""True for the address of a live internet stream that is not from our sources (.m3u list from bouquets, XStreamity,
	Bouquet Maker). No: our relay paths (eCanalViu), addresses on the receiver (127.0.0.1, localhost: Online radio and
	local relays have their own reconnection), files (extension of a movie or song, /movie/ and /series/ from Xtream)."""
	cale = (cale or "").replace("%3a", ":").replace("%3A", ":").strip()
	if cale.lower().startswith("streamlink://"):
		from Components import HdsReleuVideo
		cale = HdsReleuVideo.adresaStreamlink(cale) or ""
	if "://" not in cale:
		return False
	schema, rest = cale.split("://", 1)
	if schema.lower() not in SCHEME_FLUX:
		return False
	if I.desparteCale(cale)[0] is not None:
		return False
	# headers after # (servicemp3, ServiceApp: address#User-Agent=...) and after | (address|User-Agent=...) are not part of the address
	adresa = rest.split("#", 1)[0].split("|", 1)[0]
	gazda = adresa.split("/", 1)[0].rsplit("@", 1)[-1]
	if gazda.startswith("["):
		gazda = gazda[1:].split("]", 1)[0]
	else:
		gazda = gazda.split(":", 1)[0]
	gazda = gazda.lower()
	if not gazda or gazda == "localhost" or gazda.startswith("127.") or gazda == "::1":
		return False
	drum = "/" + adresa.split("/", 1)[1] if "/" in adresa else "/"
	drum = drum.split("?", 1)[0]
	if _EXT_FISIER.search(drum) or _VOD_XTREAM.search(drum):
		return False
	return True


def referintaUrmarita(nav, ref):
	"""The temporary manifest belongs to the original page; resuming restores the resolution."""
	try:
		pereche = getattr(nav, "_hdsChannelZapRedirectionat", None)
		if ref is not None and pereche and ref.toString() == pereche[1].toString():
			if pereche[0] is getattr(nav, "_hdsDvbIOriginal", None):
				return pereche[0]
			from Components import HdsReleuVideo
			pagina = pereche[0].getPath()
			if HdsReleuVideo.adresaStreamlink(pagina) or (ref.getPath().startswith("/tmp/hds-online-tv/")
					and HdsReleuVideo.adresaPagina(pagina)):
				return pereche[0]
	except (AttributeError, TypeError, ValueError):
		pass
	return ref


def felCanal(ref):
	"""What we reconnect for a reference: ("channel", (sid, key)) for our source channels, ("outside", None) for a live stream
	outside them, None for the rest (satellite, cable, movies, archive, receiver addresses)."""
	if ref is None:
		return None
	tip = getattr(ref, "type", 1)
	canal = eCanalViu(ref.getPath()) if tip != 1 else None
	if canal is None:
		canal = eCanalViu(ref.toString())
	if canal is not None:
		return "canal", canal
	if tip != 1 and eFluxDinAfara(ref.getPath()):
		return "afara", None
	return None


def _manifestTV(ref):
	"""Identify direct HTTP live TV manifests without inspecting headers or query fields."""
	if getattr(ref, "type", None) != 4097 or not hasattr(ref, "getData") or ref.getData(0) == 2:
		return None
	cale = re.split(r"[?#|]", ref.getPath(), 1)[0].lower().replace("%3a", ":")
	if cale.startswith(("http://", "https://")) and "/timeshift/" not in cale:
		if cale.endswith(".mpd"):
			return "DASH"
		if cale.endswith(".m3u8"):
			return "HLS"
	return None


def seReconecteaza(ref):
	"""The channel we restart automatically when it stops (with the option enabled). Components/HdsJurnalZapFlux no longer
	puts the "Channel stopped by itself." message over the loading window."""
	try:
		return _activ() and felCanal(ref) is not None
	except Exception:
		return False


def redaServiceApp(tip, exista=None, mod=0):
	"""True when a reference of type `tip` is played by ServiceApp (external player). For 4097 only when ServiceApp is installed and
	"replace servicemp3" is set; otherwise servicemp3 (GStreamer) sends evUpdatedInfo even when it is not playing anything
	yet. `mod` = data[7] of the reference: with an HDS marker (receiver player, HBB0612A, or playback via processor), the reference
	goes to servicemp3 regardless of the type (lib/service/hdssoftwarevideomode.h)."""
	if MOD_PLAYER_HDS[0] <= (mod or 0) <= MOD_PLAYER_HDS[1]:
		return False
	if tip in SERVICEAPP_TIPURI:
		return True
	if tip != 4097:
		return False
	import os
	exista = exista or os.path.exists
	return bool(exista(SERVICEAPP_SO) and exista(SERVICEAPP_INLOCUIESTE))


def referintaHlsNativa(ref):
	"""Select the built-in handler even when ServiceApp owns type 4097."""
	# A resolver can finish later or a zap extension can rewrite the same object.
	legatura = _legaturaActiva()
	if legatura is None or legatura.serviciu is not ref or not legatura.decizie.repornim or not _activ() or _standby():
		return ref
	text = ref.toString()
	if text != legatura.decizie.ref:
		return ref
	from enigma import eServiceReference
	copie = eServiceReference(text)
	copie.setData(7, MOD_PLAYER_HDS[0])
	_jurnal("HLS 4097: reluare cu playerul nativ")
	return copie


def refInDirect(ref_text):
	"""Reference of the live channel of an archive show (same player, channel numbers and path from the list, its name), or
	None when ref_text is not an archive show."""
	sid, cheie = I.desparteCale(ref_text or "")
	if sid is None or not cheie or not _ARHIVA.match(cheie):
		return None
	tip = ref_text.split(":", 1)[0]
	ref = I.refCanal(sid, "l" + cheie[1:cheie.index("-")])
	parti = ref_text.split(":", 10)
	nume = parti[10].split(":", 1)[1].split(" · ", 1)[0].strip() if len(parti) > 10 and ":" in parti[10] else ""
	return (tip if tip.isdigit() else "4097") + ref[ref.index(":"):] + nume


class Decizie(object):
	"""Decisions, without anything from enigma2. `ceas` is provided for testing."""

	def __init__(self, ceas=None):
		self.ceas = ceas or time.monotonic
		self.ref = None             # text of the watched channel reference
		self.a_mers = False         # has had an image at least once since it was selected
		self.pornit = False         # has an image in the current startup
		self.pornit_la = 0.0
		self.incercari = 0
		self.asteapta = False       # a restart is scheduled
		self.pozitie = None
		self.octeti = 0
		self.ultima_miscare = 0.0
		self.pornire_t0 = self.ceas()   # channel selection (startup that is not ours), for PORNIRE_S
		self.pornire_incercari = 0
		self.repornim = False       # the following startup is ours (laCeas returned True)
		self.refuzat = False
		self.pe_loc = None          # IRC0512A: time when the new address of a two-step startup received an immediate restart
		self.pe_loc_folosit = False # immediate restart was used in this channel selection
		self.pe_loc_acum = None     # the last laEsec returned immediate restart: the time it was armed, otherwise None

	def laStart(self, ref, viu):
		"""A new service. Same reference = our restart: we remember that it worked and how many attempts there were."""
		acum = self.ceas()
		if not viu:
			self.__init__(self.ceas)
			return
		if ref != self.ref:
			self.__init__(self.ceas)
			self.ref = ref
		if not self.repornim:
			# other channel, wake-up, return from player: the channel that hasn't started yet has PORNIRE_S again
			self.pornire_t0 = acum
			self.pornire_incercari = 0
			self.pe_loc_folosit = False
		self.pe_loc = None
		self.repornim = False
		self.refuzat = False
		self.asteapta = False
		self.pornit = False
		self.pornit_la = acum
		self.pozitie = None
		self.octeti = 0
		self.ultima_miscare = acum

	def laPornit(self):
		if self.ref is None or self.refuzat:
			return
		acum = self.ceas()
		self.asteapta = False
		self.repornim = False
		self.a_mers = True
		self.pornit = True
		self.pornit_la = acum
		self.ultima_miscare = acum

	def _pasPornire(self, ref_acum, activ, standby, film, trec):
		"""The channel hasn't provided an image yet: restart step, or None (after PORNIRE_S, after PASI_PORNIRE_S, the failure is not transient)."""
		if self.refuzat or not activ or standby or film or not trec or self.ref is None or ref_acum != self.ref or self.a_mers or self.asteapta:
			return None
		if self.pornire_incercari >= len(PASI_PORNIRE_S):
			return None
		pas = PASI_PORNIRE_S[self.pornire_incercari]
		if self.ceas() + pas - self.pornire_t0 > PORNIRE_S:
			return None
		return pas

	def pornireInCurs(self):
		"""A restart of a channel that hasn't displayed an image yet is scheduled."""
		return self.asteapta and not self.a_mers and self.ref is not None

	def poateReporni(self, ref_acum, activ=True, standby=False, film=False, trec=True):
		"""Without changing anything: the channel that hasn't displayed an image yet restarts automatically after the current crash
		(or is already scheduled). For on-screen messages, regardless of listener order."""
		return (self.pornireInCurs() or (not self.a_mers and self._peLocPosibil(ref_acum, activ, standby, film, trec)) or
			self._pasPornire(ref_acum, activ, standby, film, trec) is not None)

	def laAdresaNoua(self):
		"""IRC0512A: the plugin replaced the pass-through address with the real address even during the old one's failure (the old event
		was ignored). The first failure of the new address, in PE_LOC_FEREASTRA_S, restarts immediately, once per channel selection.
		-> True when immediate restart is armed."""
		if self.ref is None or self.refuzat or self.pe_loc_folosit:
			return False
		if self.pe_loc is None:
			self.pe_loc = self.ceas()
		return True

	def _peLocPosibil(self, ref_acum, activ, standby, film, trec):
		armat = self.pe_loc
		return not (armat is None or self.asteapta or self.refuzat or not activ or standby or film or self.ref is None or
			ref_acum != self.ref or not (trec or self.a_mers) or self.ceas() - armat > PE_LOC_FEREASTRA_S)

	def _pasPeLoc(self, ref_acum, activ, standby, film, trec):
		"""Failure of the new address of a two-step startup: PE_LOC_S (once, without consuming PASI_PORNIRE_S or PASI_S), or None
		(unarmed, used, after PE_LOC_FEREASTRA_S, other channel, failure is not transient: then the usual steps)."""
		armat = self.pe_loc
		if armat is None:
			return None
		posibil = self._peLocPosibil(ref_acum, activ, standby, film, trec)
		self.pe_loc = None
		if not posibil:
			return None
		self.pe_loc_folosit = True
		self.pe_loc_acum = armat
		self.asteapta = True
		self.pornit = False
		return PE_LOC_S

	def laEsec(self, ref_acum, activ=True, standby=False, film=False, trec=True, refuz=False):
		"""Player reported EOF or an error. -> seconds of waiting until restart, or None (nothing to do). pass: the crash is
		transient (transient()); only matters as long as the channel hasn't displayed an image yet."""
		self.pe_loc_acum = None
		if refuz:
			self.asteapta = self.repornim = self.pornit = False
			self.refuzat = True
			self.pe_loc = None
			return None
		if self.refuzat:
			return None
		pas = self._pasPeLoc(ref_acum, activ, standby, film, trec)
		if pas is not None:
			return pas
		if not self.a_mers:
			pas = self._pasPornire(ref_acum, activ, standby, film, trec)
			if pas is not None:
				self.pornire_incercari += 1
				self.asteapta = True
			return pas
		if not activ or standby or film or self.ref is None or ref_acum != self.ref or self.asteapta:
			return None
		if self.pornit and self.ceas() - self.pornit_la >= SANATOS_S:
			self.incercari = 0
		if self.incercari >= len(PASI_S):
			return None
		pas = PASI_S[self.incercari]
		self.incercari += 1
		self.asteapta = True
		self.pornit = False
		return pas

	def laCeas(self, ref_acum, activ=True, standby=False):
		"""Restart time has arrived. -> True if it restarts (same channel, option enabled, receiver awake)."""
		if not self.asteapta:
			return False
		self.asteapta = False
		self.repornim = bool(activ and not standby and self.ref is not None and ref_acum == self.ref)
		return self.repornim

	def pas(self, pozitie, octeti, pauza=False):
		"""At VERIFICA_MS while the channel has an image. -> True when the image is stuck for OPRIT_S (without a pause requested by the user). It
		looks at the image position; when the player doesn't report it, at the bytes received by the relay."""
		if self.ref is None or self.asteapta:
			return False
		acum = self.ceas()
		if pauza:
			self.ultima_miscare = acum
			return False
		if not self.pornit:
			# A retry can play without a PLAYING event. Require two positions
			# from this attempt before treating it as recovered.
			if self.a_mers and pozitie is not None and self.pozitie is not None and pozitie > self.pozitie:
				self.laPornit()
			self.pozitie = pozitie
			return self.a_mers and acum - self.ultima_miscare >= OPRIT_S
		if pozitie is not None:
			if pozitie != self.pozitie:
				self.pozitie = pozitie
				self.ultima_miscare = acum
		elif not octeti or octeti != self.octeti:
			# without position and without relay counter (HLS brought directly) it cannot be judged: not counted as a crash
			self.octeti = octeti
			self.ultima_miscare = acum
		return acum - self.ultima_miscare >= OPRIT_S


# ------------------------------------------------------------------ on receiver

def _activ():
	try:
		from Components.config import config
		return bool(config.usage.hds_iptv_reconectare.value)
	except (AttributeError, KeyError, ImportError):
		return True


def reiaHlsHevc(nav):
	"""Retry a timed-out native HLS/HEVC startup once, outside the EOF callback."""
	from enigma import eServiceReference, eTimer, iPlayableService, iServiceInformation
	import os
	if getattr(nav, "_hdsRezervaHevc", None) is False:
		return False
	ref = nav.getCurrentlyPlayingServiceReference()
	if ref.type != 4097 or ref.getData(0) == 2 or not redaServiceApp(5002, mod=ref.getData(7)):
		return False
	service = nav.getCurrentService()
	info = service and service.info()
	if not info or info.getInfo(iServiceInformation.sUser + 20) != 1:
		return False
	cale = ref.getPath()
	if not cale.lower().startswith(("http://", "https://")) or not _activ() or _standby():
		return False
	if not I.serviceAppPornit() or not os.access("/usr/bin/exteplayer3", os.X_OK):
		return False
	from Components import HdsDvbIDate as D
	if D.protejatDrm(cale) or D.stareUrl(cale)[1] in (401, 403, 451):
		return False
	text = ref.toString()
	generatie = nav.hdsGeneratieZap
	if getattr(nav, "_hdsRezervaHevc", None) is not None:
		return True
	rezerva = eServiceReference("5002" + text[text.index(":"):])
	ceas = eTimer()

	def porneste():
		ceas.callback.remove(porneste)
		nav._hdsRezervaHevc = None
		try:
			curent = nav.getCurrentlyPlayingServiceReference()
			if (nav.hdsGeneratieZap != generatie or curent is None or curent.toString() != text or
					getattr(nav, "_hdsShuttingDown", False) or _standby() or not _activ()):
				return
			serviciu = nav.getCurrentService()
			if not serviciu or serviciu.info().getInfo(iServiceInformation.sUser + 20) != 1:
				return
			if nav.hdsGeneratieZap != generatie:
				return
			_jurnal("HLS HEVC: termenul de pornire 4097 a expirat, incerc 5002")
			if not nav.playService(rezerva, forceRestart=True, adjust=False):
				return
		except Exception as e:
			_jurnal("HLS HEVC: %s" % type(e).__name__)
		# A synchronous rejection must still reach the original EOF listeners.
		# Never deliver it to a replacement service opened by a plugin.
		if nav.getCurrentlyPlayingServiceReference() is ref:
			nav._hdsRezervaHevc = False
			try:
				nav.dispatchEvent(iPlayableService.evEOF)
			finally:
				nav._hdsRezervaHevc = None

	ceas.callback.append(porneste)
	nav._hdsRezervaHevc = ceas
	ceas.start(1, True)
	return True


def _arhivaActiva():
	try:
		from Components.config import config
		return bool(config.usage.hds_iptv_arhiva.value)
	except (AttributeError, KeyError, ImportError):
		return True


def _standby():
	try:
		from Screens import Standby
		return Standby.inStandby is not None
	except ImportError:
		return False


_legaturi = []   # links of open bars (channel bar, movie player), for pornireaContinua


def _jurnal(mesaj):
	"""Row in hds-zap.log ("reconnection" module), so support can see the restarts; and in the interface log."""
	print("[HdsIptvReconectare] %s" % mesaj)
	try:
		from Components import HdsJurnal
		HdsJurnal.info("zap", "reconectare", mesaj)
	except Exception:
		pass


def pornire5002(nav, eveniment):
	"""Watch only silent opens. EOF and explicit errors belong to the normal handlers."""
	from enigma import iPlayableService as P
	veghe = getattr(nav, "_hdsPornire5002", None)
	if veghe is not None and eveniment in (P.evStart, P.evEnd, P.evEOF, P.evTuneFailed,
			P.evUpdatedInfo, P.evVideoSizeChanged, P.evUser + 17, P.evUser + 10,
			P.evUser + 11, P.evUser + 12, P.evUser + 16):
		veghe.opreste()
	if eveniment != P.evStart:
		return
	# evStart can be synchronous, before Navigation stores the new current reference.
	ref = nav.originalPlayingServiceReference
	if getattr(ref, "type", None) != 5002 or not _activ() or _standby():
		return
	cale = ref.getPath().replace("%3a", ":").replace("%3A", ":")
	if not cale.lower().startswith(("http://", "https://")) or not eFluxDinAfara(cale):
		return
	mod = ref.getData(7) if hasattr(ref, "getData") else 0
	if "/timeshift/" in cale.lower() or not redaServiceApp(5002, mod=mod):
		return
	# A resolver can finish asynchronously. Only our next zap inherits the budget.
	generatie, incercari = getattr(nav, "_hdsReluare5002", (None, 0))
	if generatie != nav.hdsGeneratieZap:
		incercari = 0
	if incercari < 2:
		nav._hdsPornire5002 = _Pornire5002(nav, ref, incercari)


class _Pornire5002:
	"""Give the original connection six seconds, then three more before replay."""

	def __init__(self, nav, ref, incercari):
		from enigma import eTimer
		self.nav = nav
		# A plugin may edit its reference in place without issuing a new zap.
		self.text = ref.toString()
		self.generatie = nav.hdsGeneratieZap
		self.incercari = incercari
		self.asteapta = False
		self.ceas = eTimer()
		self.ceas.callback.append(self.pas)
		self.ceas.start(6000, True)

	def opreste(self):
		self.nav._hdsPornire5002 = None
		self.ceas.stop()
		self.ceas.callback.remove(self.pas)

	def _tace(self, curent):
		nav = self.nav
		if nav.hdsGeneratieZap != self.generatie or not _activ() or _standby():
			return False
		if curent is None or curent.toString() != self.text:
			return False
		service = nav.getCurrentService()
		if service is None:
			return False
		seek = service.seek()
		if seek:
			for valoare in (seek.getLength(), seek.getPlayPosition()):
				if valoare and not valoare[0] and valoare[1] > 0:
					return False
		from Components import HdsDvbIDate as D
		cale = curent.getPath()
		return not (D.codHttpRefuz(service.info()) or D.protejatDrm(cale) or D.stareUrl(cale)[1] in (401, 403, 451))

	def pas(self):
		nav = self.nav
		if nav._hdsPornire5002 is not self:
			return
		try:
			curent = nav.getCurrentlyPlayingServiceReference()
			tace = self._tace(curent)
			# Querying the player can itself deliver an event.
			if nav._hdsPornire5002 is not self:
				return
			if not tace or nav.hdsGeneratieZap != self.generatie:
				self.opreste()
				return
			if not self.asteapta:
				self.asteapta = True
				self.ceas.start(3000, True)
				return
			self.opreste()
			nav._hdsReluare5002 = (self.generatie + 1, self.incercari + 1)
			_jurnal("5002: pornire fara raspuns, reincercare %d/2" % (self.incercari + 1))
			nav.playService(curent, forceRestart=True, adjust=False)
		except Exception as e:
			if nav._hdsPornire5002 is self:
				self.opreste()
			_jurnal("5002: %s" % type(e).__name__)


def _legaturaActiva():
	"""Link of the bar currently receiving service events (top of the stack from ServiceEventTracker), otherwise the last one."""
	vii = [l for l in _legaturi if not l.inchisa]
	if not vii:
		return None
	try:
		from Components.ServiceEventTracker import ServiceEventTracker
		varf = ServiceEventTracker.InfoBarStack[-1] if ServiceEventTracker.InfoBarStack else None
		for l in vii:
			if l.infobar is varf:
				return l
	except Exception:
		pass
	return vii[-1]


def pornireaContinua(cod=None, fel=None):
	"""For on-screen failure messages (Components/HdsJurnalZapFlux, Screens/InfoBarGenerics.InfoBarFilmRefuz): current channel hasn't displayed
	an image yet and we are restarting it automatically after this crash (code None = evEOF, otherwise N from evUser+N; type from sUser+15,
	read from player when not provided). True = message is waiting. Never throws."""
	try:
		l = _legaturaActiva()
		return l is not None and l.pornireaContinua(cod, fel)
	except Exception as e:
		print("[HdsIptvReconectare] pornireaContinua: %s" % type(e).__name__)
		return False


def pornireInCurs(infobar=None):
	"""A restart of the channel that hasn't provided an image yet is already scheduled (laEsec decided). For Components/HdsIptvRedare,
	whose listener comes after ours (Screens/InfoBarGenerics._hdsLeagaIptvPe). Never discard."""
	try:
		l = None
		if infobar is not None:
			for x in _legaturi:
				if x.infobar is infobar and not x.inchisa:
					l = x
		if l is None:
			l = _legaturaActiva()
		return l is not None and l.decizie.pornireInCurs()
	except Exception:
		return False


class Legatura(object):
	"""On the channel bar (Screens/InfoBarGenerics._hdsLeagaIptvPe), next to the loading window. Disabled: does nothing."""

	def __init__(self, infobar):
		self.inchisa = False
		# patient startup only on the channel bar: in the movie player the rejection has its own window, which waits for OK
		self.pe_canal = getattr(infobar, "leavePlayerConfirmed", None) is None
		_legaturi.append(self)
		if hasattr(infobar, "onClose"):
			infobar.onClose.append(self._inchide)
		self.session = infobar.session
		self.infobar = infobar
		self.decizie = Decizie()
		self.serviciu = None        # eServiceReference to restart
		self.cheie = None
		self.serviceapp = False     # Only the external player confirms playback via evUpdatedInfo.
		self._hlsNativ = self._eofPornire = False
		self.ceas_repornire = None
		self.ceas_veghe = None
		self._manifest = None
		self.arhiva = None          # (archive show reference, worked) while one is playing
		self.ceas_direct = None
		self._citire_pts = self._ultimul_pts = self.avans_video = None
		self._generatie_repornire = 0
		self._callback_repornire = None
		self._pozitie_cadere = None
		self._cadere_video = False
		self._incercat_video = False
		self.identitate = None
		self._in_repornire = False
		self._generatie_zap = None
		self._gen_start = None      # IRC0512A: the generation of the transmission in which laStart started tracking the current service
		self._vechi_scris = None    # instance for which the old event row was written (once per instance) Stopping
		# the service cancels the wait even if evStart does not follow.
		self._evenimente = getattr(self.session.nav, "event", None)
		if self._evenimente is not None:
			self._evenimente.append(self._eveniment)

	def _eveniment(self, eveniment):
		from enigma import iPlayableService
		if eveniment == iPlayableService.evEnd and not self._evenimentVechi():
			self.laEnd()

	def _generatieEveniment(self):
		"""Navigation.hdsGeneratieEveniment: zap generation from the beginning of the current transmission, None outside it."""
		try:
			f = getattr(self.session.nav, "hdsGeneratieEveniment", None)
			g = f() if f is not None else None
		except Exception:
			return None
		return g if isinstance(g, int) else None

	def _evenimentVechi(self):
		"""IRC0512A: current event started being sent before the tracked service started. A listener before us started another
		service right during the transmission (two-step startup of a plugin), so the event belongs to the previous
		service. Only "smaller": a playService without effect (same channel, parental, resolver) increases the generation without
		changing the service, and the current service's event remains its own."""
		pornire = getattr(self, "_gen_start", None)
		if pornire is None:
			return False
		g = self._generatieEveniment()
		return g is not None and g < pornire

	def _vechiIgnorat(self, de_ce):
		"""Failure of the previous address, arriving after the new address started: it does not restart the new one, which keeps its guard;
		its first failure restarts immediately (Decision.laAdresaNoua). Row in log, once per instance, with the two generations."""
		d = self.decizie
		if d.ref is None or not _activ():
			return
		armat = d.laAdresaNoua()
		if getattr(self, "_vechi_scris", None) is not None and self._vechi_scris == self.identitate:
			return
		self._vechi_scris = self.identitate
		_jurnal("%s al adresei de dinainte, venit la %d ms dupa pornirea adresei noi (generatia trimiterii %s, a pornirii %s): nu se "
			"socoteste; %s" % (de_ce, int((d.ceas() - d.pornit_la) * 1000), self._generatieEveniment(), self._gen_start,
			"daca adresa noua se opreste singura, porneste din nou pe loc" if armat else "adresa noua isi pastreaza paza"))

	def _anuleazaRepornire(self):
		self._generatie_repornire = getattr(self, "_generatie_repornire", 0) + 1
		ceas = getattr(self, "ceas_repornire", None)
		if ceas is not None:
			ceas.stop()
			callback = getattr(self, "_callback_repornire", None)
			if callback is not None and callback in ceas.callback:
				ceas.callback.remove(callback)
		self._callback_repornire = None

	def _identitateServiciu(self):
		try:
			service = self.session.nav.getCurrentService()
			return service.getPtrString() if service is not None and hasattr(service, "getPtrString") else id(service)
		except AttributeError:
			return None

	def _curent(self):
		return self._refText() == self.decizie.ref and self._identitateServiciu() == self.identitate

	def _pozitieRedare(self):
		try:
			service = self.session.nav.getCurrentService()
			seek = service and service.seek()
			rez = seek.getPlayPosition() if seek else None
			return rez[1] if rez and not rez[0] else None
		except Exception:
			return None

	def _redareReluata(self):
		"""Size or delayed PLAYING by themselves do not cancel an EOF: we require progress in the same instance."""
		if not self.decizie.asteapta or self.decizie.refuzat or not self._curent():
			return False
		if self._cadere_video:
			# Audio position alone cannot cancel a video retry. A pause, recovered
			# picture or stale sample cancels it, including at the timer boundary.
			from Components.HdsJurnalZapFlux import videoBlocat
			return getattr(self.infobar, "seekstate", (0,))[0] == 1 or not videoBlocat(self.session.nav)
		if getattr(self.infobar, "seekstate", (0,))[0] == 1 or not self._trecator(None):
			return False
		pozitie = self._pozitieRedare()
		baza = self._pozitie_cadere
		if pozitie is None:
			return False
		if baza is None or pozitie < baza:
			self._pozitie_cadere = pozitie
			return False
		return pozitie > baza

	def laEnd(self):
		# Navigation can resolve the page in the background; own evEnd comes even after
		# returning from playService. A new request/standby changes the generation.
		generatie = getattr(self.session.nav, "hdsGeneratieZap", None)
		proprie = self.decizie.repornim and (self._in_repornire or
			(self._generatie_zap is not None and generatie == self._generatie_zap))
		self._anuleazaRepornire()
		self._veghe(False)
		if self.ceas_direct is not None:
			self.ceas_direct.stop()
		if proprie and not _standby():
			return
		self.decizie.laStart(None, False)
		self.serviciu = self.identitate = self.arhiva = None
		self._generatie_zap = self._gen_start = None

	def _ref(self):
		ref = self.session.nav.getCurrentlyPlayingServiceReference()
		ref = referintaUrmarita(self.session.nav, ref)
		return ref if ref is not None and ref.valid() else None

	def _refText(self):
		ref = self._ref()
		return ref.toString() if ref is not None else None

	def _film(self):
		"""A known length means file (a movie from the M3U list): there EOF is the natural end."""
		try:
			service = self.session.nav.getCurrentService()
			seek = service and service.seek()
			lungime = seek.getLength() if seek else None
			return bool(lungime and not lungime[0] and lungime[1] > 0)
		except Exception:
			return False

	def _manifestTacut(self, generatie):
		"""Recheck ownership and playback after querying the external player."""
		if getattr(self.infobar, "seekstate", (0,))[0] == 1 or (self._pozitieRedare() or 0) > 0:
			return False
		return (self._manifest is not None and not self.decizie.a_mers and not self.decizie.refuzat
			and self.session.nav.getCurrentService() is not None and generatie == self._gen_start
			and generatie == getattr(self.session.nav, "hdsGeneratieZap", None) and self._curent())

	def _veghe(self, porneste, manifest=None):
		self._manifest = manifest
		if not porneste:
			self._citire_pts = self._ultimul_pts = self.avans_video = None
		if porneste:
			if self.ceas_veghe is None:
				from enigma import eTimer
				self.ceas_veghe = eTimer()
				self.ceas_veghe.callback.append(self._pas)
			self.ceas_veghe.start(int(OPRIT_S * 1000) if manifest else VERIFICA_MS, bool(manifest))
		elif self.ceas_veghe is not None:
			self.ceas_veghe.stop()

	def laStart(self):
		if self._evenimentVechi():
			return  # IRC0512A: evStart of a service replaced right during its transmission; we are already tracking the new service
		self._anuleazaRepornire()
		self._veghe(False)
		if getattr(self, "ceas_direct", None) is not None:
			self.ceas_direct.stop()
		self._generatie_zap = None
		self.identitate = self._identitateServiciu()
		self._cadere_video = False
		if not self.decizie.repornim:
			self._incercat_video = False
		g = self._generatieEveniment()
		if g is None:
			try:
				g = getattr(self.session.nav, "hdsGeneratieZap", None)
			except AttributeError:
				g = None
		self._gen_start = g if isinstance(g, int) else None
		ref = self._ref()
		# Without zap extensions, evStart precedes the public reference update.
		if ref is None:
			ref = referintaUrmarita(self.session.nav, getattr(self.session.nav, "_hdsInPornire", None))
		text = ref.toString() if ref is not None else ""
		self.arhiva = [text, False] if refInDirect(text) else None
		if not _activ():
			self.decizie.laStart(None, False)
			self._veghe(False)
			return
		# Synchronous evStart can precede publication of the playing reference.
		if ref is None and self.pe_canal:
			cerut = getattr(self.session.nav, "originalPlayingServiceReference", None)
			if _manifestTV(cerut) and redaServiceApp(cerut.type, mod=cerut.getData(7)):
				ref = cerut
		fel = felCanal(ref)
		if fel is None:
			self.decizie.laStart(None, False)
			self.serviciu = None
			self._veghe(False)
			return
		from enigma import eServiceReference
		self.serviciu = eServiceReference(ref.toString())
		# a stream outside our sources does not pass through the relay: no byte counting (stareFlux)
		self.cheie = fel[1]
		self._eofPornire = False
		self._hlsNativ = self._gen_start is not None and self._gen_start == getattr(self.session.nav, "_hdsHlsNativ", None)
		self.serviceapp = not self._hlsNativ and redaServiceApp(getattr(ref, "type", 0), mod=ref.getData(7) if hasattr(ref, "getData") else 0)
		self.decizie.laStart(ref.toString(), True)
		if self.decizie.a_mers:
			self._veghe(True)
		elif self.pe_canal and self.serviceapp and not self.cheie and not self.decizie.pornire_incercari:
			# A silent open may outlive the entire startup budget before the first EOF.
			manifest = _manifestTV(ref)
			if manifest:
				self._veghe(True, manifest)

	def laInfo(self):
		"""evUpdatedInfo. ServiceApp does not send evUser+17 nor evVideoSizeChanged for every stream: evUpdatedInfo comes ~1 s after
		the external player started playback, so it means "started". With servicemp3 no (there it also comes from stream tags,
		before the first image)."""
		if self.decizie.ref is None or self.decizie.pornit or not self.serviceapp or self._evenimentVechi():
			return
		self.laPornit()

	def laPornit(self):
		if self._evenimentVechi():
			return  # IRC0512A: image of the previous service does not mean the new one has started
		if self.arhiva is not None:
			self.arhiva[1] = True
		if self.decizie.ref is None or self.decizie.refuzat:
			return
		if self.decizie.asteapta and not self._manifest and not self._redareReluata():
			return
		self._anuleazaRepornire()
		self.decizie.laPornit()
		self._veghe(True)

	def _inchide(self):
		self.inchisa = True
		self._anuleazaRepornire()
		if getattr(self, "_evenimente", None) is not None and self._eveniment in self._evenimente:
			self._evenimente.remove(self._eveniment)
		# Screen no longer receives events, but eTimer can keep the method alive. Neither
		# the watch, nor an already scheduled restart belong to this player anymore.
		for ceas in (self.ceas_veghe, self.ceas_repornire, self.ceas_direct):
			if ceas is not None:
				ceas.stop()
		self.decizie.laStart(None, False)
		self.serviciu = None
		self.arhiva = None
		if self in _legaturi:
			_legaturi.remove(self)

	def _felRefuz(self):
		"""Type of refusal reported by servicemp3 in sUser+15 ("error", "format", "video"...), or "" (ServiceApp, no reason)."""
		try:
			from enigma import iServiceInformation
			service = self.session.nav.getCurrentService()
			info = service and service.info()
			motiv = info.getInfoString(iServiceInformation.sUser + 15) if info else ""
			from Components import HdsDvbIDate
			if HdsDvbIDate.codHttpRefuz(info):
				return "acces"
			# The external player can report a rejected segment just before or after EOF.
			if self.serviceapp and info and (info.getInfoString(iServiceInformation.sUser + 12) or "").startswith(
					("Server returned 401 ", "Server returned 403 ", "Server returned 451 ")):
				return "acces"
			if motiv.startswith("lipsa|audio/") and motiv.split("|", 3)[2:3] == ["1"]:
				return ""  # A missing audio track does not refuse the image, which continues.
			return (motiv or "").split("|", 1)[0]
		except Exception:
			return ""

	def _refuzHttp(self):
		"""Explicit access refusal remains a refusal even after the channel has been running."""
		try:
			from enigma import iServiceInformation
			service = self.session.nav.getCurrentService()
			info = service and service.info()
			motiv = info.getInfoString(iServiceInformation.sUser + 15) if info else ""
			if re.search(r"\|stream-error http-(401|403|407|451)\Z", motiv or ""):
				return True
			# ServiceApp announces FF_ERROR before EOF, including before the first frame.
			# Listeners receive the event before the log, so we read directly from the service.
			from Components.HdsJurnalZapFlux import codHttpPlayer, refuzPlayer
			return bool(info and refuzPlayer(codHttpPlayer(info), self._ref()))
		except Exception:
			return False

	def _numaiSunetLipsa(self):
		try:
			from enigma import iServiceInformation
			service = self.session.nav.getCurrentService()
			info = service and service.info()
			motiv = (info.getInfoString(iServiceInformation.sUser + 15) or "") if info else ""
			return motiv.startswith("lipsa|audio/") and motiv.split("|", 3)[2:3] == ["1"]
		except Exception:
			return False

	def _trecator(self, cod, fel=None):
		"""passing() for the current start, plus: only on the channel bar, and for our sources, the relay has not already stated the
		reason (server refusal, busy connections, account: has its own window, HdsIptvLucru.eroareRedare, and a restart would again
		request the account that just refused)."""
		masurat = self._felRefuz()
		if not self.pe_canal or masurat == "acces" or not trecator(cod, masurat if fel is None else fel):
			return False
		if self._refuzHttp():
			return False
		try:
			from Components import HdsDvbIDate as D
			ref = self._ref()
			url = D.urlDinRef(ref.toString()) if ref is not None else ""
			if url and D.stareUrl(url)[1] in (401, 403, 451):
				return False
		except Exception:
			pass
		if self._protejatDrm():
			# DRM1: DVB-I stream is DRM-encrypted (in-house test): a restart does not make it work.
			return False
		if self.cheie:
			try:
				from Components import HdsIptvAdrese as A
				f = A.stareFlux(*self.cheie) or {}
				# A DNS failure is reported against the source, but the local 503
				# is not a refusal. Keep the existing bounded player retries.
				if f.get("dns") and f.get("motiv") == "server":
					return True
				if f.get("motiv") or f.get("eroare_sursa"):
					return False
			except Exception:
				pass
		return True

	def _protejatDrm(self):
		"""The current channel is a DVB-I channel found to be DRM-encrypted (Components/HdsDvbIDate.protejatDrm)."""
		try:
			ref = self._ref()
			if ref is None:
				return False
			from Components import HdsDvbIDate as D
			# Address from reference, like a bouquet (HdsDvbIDate.urlDinRef); otherwise the path provided by the kernel.
			url = D.urlDinRef(ref.toString()) if hasattr(ref, "toString") else ""
			return D.protejatDrm(url) or D.protejatDrm(ref.getPath())
		except Exception:
			return False

	def pornireaContinua(self, cod=None, fel=None):
		"""See pornireaContinua() above: same judgment as laEsec, without changing anything."""
		if self.decizie.ref is None or not _activ():
			return False
		if self._evenimentVechi():
			return True  # IRC0512A: drop of the previous address; the new address works, the failure message is not its own.
		if self.decizie.pornireInCurs():
			return True
		return self.decizie.poateReporni(self._refText(), True, _standby(), self._film(), self._trecator(cod, fel))

	def laEsec(self, cod=None):
		"""evEOF (None code) or evUser+code (10, 11, 12, 16)."""
		if self._evenimentVechi():
			self._vechiIgnorat("evEOF" if cod is None else "eroarea %d" % cod)
			return
		if cod in (10, 11, 12) and self._numaiSunetLipsa():
			return  # Image continues; a subsequent EOF is handled separately.
		# A real failure supersedes a silent timeout. Late metadata alone no longer cancels it.
		if self._manifest:
			self._veghe(False)
		if self.arhiva is not None and self.arhiva[1]:
			self._spreDirect()
			return
		if self.decizie.ref is None:
			return
		if cod is None and self.serviceapp and not self.decizie.a_mers:
			self._eofPornire = True
		self._caderea("evEOF" if cod is None else "eroarea %d" % cod, self._trecator(cod))

	def _spreDirect(self):
		"""The archive broadcast has ended (or failed after it worked): over INAPOI_LA_DIRECT_S, its live channel."""
		if self.ceas_direct is None:
			from enigma import eTimer
			self.ceas_direct = eTimer()
			self.ceas_direct.callback.append(self._direct)
		self.ceas_direct.start(INAPOI_LA_DIRECT_S * 1000, True)

	def _direct(self):
		if self.inchisa:
			return
		a = self.arhiva
		if a is None or self._refText() != a[0] or _standby() or not _arhivaActiva():
			return
		direct = refInDirect(a[0])
		if not direct:
			return
		print("[HdsIptvReconectare] emisiunea din arhiva s-a terminat: canalul in direct")
		from enigma import eServiceReference
		self.session.nav.playService(eServiceReference(direct))

	def _caderea(self, de_ce, trec=True, video=False):
		if self._film():
			self.laEnd()
			return
		d = self.decizie
		a_mers = d.a_mers
		definitiv = self._refuzHttp() or (not trec and (a_mers or bool(self._felRefuz())))
		pas = d.laEsec(self._refText(), _activ(), _standby(), self._film(), trec, definitiv)
		if d.refuzat:
			self._anuleazaRepornire()
			self._veghe(False)
		if pas is None:
			# A final EOF may arrive inside native event dispatch. Leave the live
			# watchdog running to confirm a stall outside that call stack.
			if self._film() or d.refuzat:
				self._veghe(False)
			if d.ref is not None and a_mers and not d.asteapta:
				print("[HdsIptvReconectare] %s: nu se mai porneste din nou (incercari %d)" % (de_ce, d.incercari))
			elif d.ref is not None and not a_mers and not d.asteapta and _activ():
				_jurnal("%s inainte de prima imagine, dupa %d s de la alegere: %s" % (de_ce, int(d.ceas() - d.pornire_t0),
					"nu se mai incearca (mesajul ramane)" if trec else "refuzul ramane (nu se mai incearca)"))
			return
		if d.pe_loc_acum is not None:
			_jurnal("%s al adresei noi (pornire in doi pasi), la %d ms dupa ce a inlocuit adresa veche: canalul porneste din nou pe loc" % (
				de_ce, int((d.ceas() - d.pe_loc_acum) * 1000)))
		elif not a_mers:
			_jurnal("%s inainte de prima imagine, dupa %d s de la alegere: canalul porneste din nou peste %d s (incercarea %d)" % (
				de_ce, int(d.ceas() - d.pornire_t0), pas, d.pornire_incercari))
		else:
			_jurnal("%s: canalul porneste din nou peste %d s (incercarea %d)" % (de_ce, pas, d.incercari))
		self._pozitie_cadere = self._pozitieRedare()
		self._cadere_video = video
		self._generatie_zap = None
		self._anuleazaRepornire()
		if self.ceas_repornire is None:
			from enigma import eTimer
			self.ceas_repornire = eTimer()
		generatie = self._generatie_repornire
		self._callback_repornire = lambda: self._reporneste() if generatie == self._generatie_repornire else None
		self.ceas_repornire.callback.append(self._callback_repornire)
		self.ceas_repornire.start(int(pas * 1000), True)

	def _reiaHlsNativ(self):
		"""Use one scheduled startup retry, then keep the native player only if it worked."""
		d = self.decizie
		if d.a_mers:
			return self._hlsNativ
		if not self._eofPornire or d.pornire_incercari != 1 or self.cheie or d.pe_loc_acum is not None:
			return False
		ref = self.serviciu
		if getattr(ref, "type", None) != 4097 or not hasattr(ref, "getData") or ref.getData(7) or ref.getData(0) == 2:
			return False
		url = re.split(r"[?#|]", ref.getPath(), 1)[0].lower()
		return url.startswith(("http://", "https://")) and url.endswith(".m3u8")

	def _reporneste(self):
		if self.inchisa:
			return
		# The old stream stays current until the resolver hands off the new
		# channel. A forced restart here would cancel that pending request.
		if getattr(self.session.nav, "_hdsChannelZapCerere", None) is not None:
			self.laEnd()
			return
		if not self._curent() or _standby() or not _activ() or _legaturaActiva() is not self:
			self.laEnd()
			return
		pornire = self._gen_start
		incercare = self._generatie_repornire
		if self._film():
			self.laEnd()
			return
		if not self._trecator(None):
			self._caderea(_("Refuz înainte de reluare"), False)
			return
		if self._manifest:
			tace = self._manifestTacut(pornire)
			if incercare != self._generatie_repornire:
				return
			if not tace:
				self._anuleazaRepornire()
				self.decizie.asteapta = False
				self._veghe(False)
				return
		elif self._redareReluata():
			self.laPornit()
			return
		if not self.decizie.laCeas(self._refText(), _activ(), _standby()) or self.serviciu is None:
			self.decizie.repornim = False
			return
		self._anuleazaRepornire()
		if self._cadere_video:
			self._incercat_video = True
		generatie = getattr(self.session.nav, "hdsGeneratieZap", None)
		self._generatie_zap = generatie + 1 if generatie is not None else None
		if self._generatie_zap is not None and self._reiaHlsNativ():
			self.session.nav._hdsHlsNativ = self._generatie_zap
		self._in_repornire = True
		try:
			_jurnal("reluare automata | generatie %s -> %s" % (self._gen_start, self._generatie_zap))
			try:
				self.session.nav.playService(self.serviciu, checkParentalControl=False, forceRestart=True, adjust=False)
			except TypeError:
				self.session.nav.playService(self.serviciu, forceRestart=True)
		finally:
			self._in_repornire = False
			# A rejected request (e.g. Kodi owns the decoder) may not advance the generation.
			if generatie is not None and self.session.nav.hdsGeneratieZap == generatie:
				self.session.nav._hdsHlsNativ = None

	def _blocaj(self, motiv, trec=True):
		"""Only the UI watchdog may release a stalled player after the last retry."""
		nav = self.session.nav
		if getattr(nav, "_hdsChannelZapCerere", None) is not None:
			return
		self._caderea(motiv, trec)
		d = self.decizie
		if d.asteapta or d.refuzat or d.incercari < len(PASI_S):
			return
		generatie = getattr(nav, "_hdsGeneratiePornita", getattr(nav, "hdsGeneratieZap", None))
		if (not self.pe_canal or not self._curent() or _legaturaActiva() is not self or
				_standby() or generatie != self._gen_start):
			self._veghe(False)
			return
		_jurnal("%s: flux inchis dupa %d incercari" % (motiv, d.incercari))
		# Disarm before stopService, which can dispatch evEnd synchronously or omit it.
		self.laEnd()
		nav.stopService()

	def _videoExternAvanseaza(self, pozitie, pauza):
		"""Check a stalled external player's cached clock against video0 without blocking the UI."""
		if (pauza or pozitie is None or pozitie != self.decizie.pozitie or
				not self._curent() or _legaturaActiva() is not self):
			self._citire_pts = self._ultimul_pts = self.avans_video = None
			return False
		acum = self.decizie.ceas()
		avans = False
		try:
			from enigma import iServiceInformation
			from Components import HdsIptvRedare as V
			citire = self._citire_pts
			if citire is not None:
				ceruta, rezultat = citire
				if not rezultat.done():
					return False
				self._citire_pts = None
				pts, _ = rezultat.result()
				vechi = self._ultimul_pts
				self._ultimul_pts = None
				if pts is not None and pts > 0 and 0 <= acum - ceruta <= V.INTERVAL_PROBE_MAX_S:
					self._ultimul_pts = (ceruta, pts)
					if vechi and 0 < ceruta - vechi[0] <= V.INTERVAL_PROBE_MAX_S:
						# Forward progress including PTS rollover, excluding jumps and reordering.
						delta = (pts - vechi[1]) % (1 << 33)
						avans = 9000 <= delta <= 5 * 90000
						if delta > 5 * 90000:
							# A backward jump followed by the same frame is not progress.
							self._ultimul_pts = None
			info = self.session.nav.getCurrentService().info()
			if info and info.getInfo(iServiceInformation.sVideoWidth) > 0:
				self._citire_pts = (acum, V._inFundal(V._citesteVideo, self.serviciu.type, 1, True))
		except Exception:
			self._ultimul_pts = None
		return avans

	def _pas(self):
		if self.inchisa or self.decizie.ref is None or not _activ():
			self._veghe(False)
			return
		if self._manifest:
			pornire = self._gen_start
			if (not self.decizie.asteapta and not _standby() and _legaturaActiva() is self
					and not self._film() and self._trecator(None) and self._manifestTacut(pornire)):
				self._caderea("ServiceApp 4097 %s fara semnal de redare la %d s" % (self._manifest, OPRIT_S))
			return
		if self.decizie.asteapta:
			if _standby() or self._film() or not self._curent() or _legaturaActiva() is not self:
				self.laEnd()
			elif not self._trecator(None):
				self._caderea(_("Refuz înainte de reluare"), False)
			elif self._redareReluata():
				self.laPornit()
			return
		pauza = getattr(self.infobar, "seekstate", (0,))[0] == 1
		pozitie = self._pozitieRedare()
		if not self.decizie.pornit:
			if self.decizie.pas(pozitie, 0, pauza):
				self._blocaj("reluarea n-a pornit in %d s" % OPRIT_S, self._trecator(None))
			return
		octeti = 0
		if self.serviceapp and self.cheie is None and self._videoExternAvanseaza(pozitie, pauza):
			self.avans_video = self.decizie.ultima_miscare = self.decizie.ceas()
		if pozitie is None and self.cheie:
			try:
				from Components import HdsIptvAdrese as A
				octeti = (A.stareFlux(*self.cheie) or {}).get("octeti") or 0
			except Exception:
				octeti = 0
		if self.decizie.pas(pozitie, octeti, pauza):
			self._blocaj("imaginea sta pe loc de %d s" % OPRIT_S)
		elif not pauza and not self._incercat_video and self._curent() and _legaturaActiva() is self:
			from Components.HdsJurnalZapFlux import videoBlocat
			if videoBlocat(self.session.nav):
				self._caderea("PTS video cu avans insuficient timp de %d s" % OPRIT_S, video=True)
