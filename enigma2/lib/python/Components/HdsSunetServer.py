# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""The sound tracks of a film that comes from a home server, Emby or Jellyfin (JFA2112A; dorinelu, forum, Vu+ Solo4K, 21.12.2026:
films with two AC3 tracks showed one of them, named Romanian, while the English one was heard, and the other could not be chosen).

What the player says is not enough:
 - a stream made by the server has ONE sound track, the one the server chose; the others exist only on the server;
 - the file itself, read directly, has them all, but a track whose format is not known yet at the start is missing from the list of
   the player, while its numbers stay those of the file: the names shift by one, the wrong one is marked.
The server knows every track with its language, format and channels. So everything that shows or chooses a sound track asks
piste(service): for a film of a home server it answers with the list of the server, in the shape of iAudioTrackSelection; for
anything else, with service.audioTracks(), untouched.

Choosing: a track of the file is changed in the player, at once. A track the player does not have is asked from the server, which
makes the stream again (HdsVodServere.alegeSunet), and the film goes on from the same place (HdsVodPlayer.hdsReiaSunetul).

The module imports nothing from enigma2 on load (tests on PC)."""
import re

_MEDIA = re.compile(r"/media/([0-9a-f]{8})/([A-Za-z0-9_.\-]{1,64})$")
CANALE = {1: "1.0", 2: "2.0", 6: "5.1", 7: "6.1", 8: "7.1"}
# codec of the server -> what the player calls it (Converter/HdsCommon.audio_codec knows these names)
NUME_CODEC = {"ac3": "AC-3", "eac3": "E-AC-3", "ac4": "AC-4", "mp2": "MPEG", "mp1": "MPEG", "mp3": "MP3", "aac": "AAC", "dts": "DTS",
	"dca": "DTS", "truehd": "TrueHD", "flac": "FLAC", "opus": "Opus", "vorbis": "Vorbis"}
_reia = {"f": None}          # the open player: f(key) starts its film again from the place reached
_spus = {"s": None}          # the last difference written in the log


def numeCodec(codec):
	c = str(codec or "").strip().lower()
	return NUME_CODEC.get(c) or ("PCM" if c.startswith("pcm") else c.upper()[:12])


def _familie(text):
	"""the kind of a format, however the player or the server write it; "" = not known"""
	t = re.sub(r"[^A-Z0-9+]", "", str(text or "").upper())
	for semn, fel in (("EAC3", "eac3"), ("AC3+", "eac3"), ("AC4", "ac4"), ("AC3", "ac3"), ("ATSCA/52", "ac3"), ("TRUEHD", "truehd"), ("DTS", "dts"), ("AAC", "aac"),
			("MPEG4", "aac"), ("MP3", "mpeg"), ("MPEG", "mpeg"), ("MP2", "mpeg"), ("OPUS", "opus"), ("VORBIS", "vorbis"), ("FLAC", "flac"),
			("PCM", "pcm"), ("XRAW", "pcm")):
		if semn in t:
			return fel
	return ""


def dinSursa(ms):
	"""The sound tracks inside a MediaSource of the server, in the order of the file: [{"index" (number on the server), "limba",
	"codec", "canale"}]. A sound kept in another file next to the film is not one of them."""
	rez = []
	for x in (ms.get("MediaStreams") if isinstance(ms, dict) else None) or []:
		if isinstance(x, dict) and x.get("Type") == "Audio" and isinstance(x.get("Index"), int) and not x.get("IsExternal"):
			try:
				canale = int(x.get("Channels") or 0)
			except (TypeError, ValueError):
				canale = 0
			rez.append({"index": x["Index"], "limba": str(x.get("Language") or "").strip()[:16], "codec": str(x.get("Codec") or "").strip().lower()[:16],
				"canale": canale, "titlu": str(x.get("DisplayTitle") or x.get("Title") or "").strip()[:60]})
	return rez


class Pista(object):
	"""A sound track, as iAudioTrackInfo gives it."""
	__slots__ = ("_limba", "_nume", "canale", "semn")

	def __init__(self, d):
		self._limba = d["limba"]
		self.canale = CANALE.get(d["canale"], "")
		self._nume = " ".join(x for x in (numeCodec(d["codec"]), self.canale) if x)
		self.semn = d["index"]           # tells two tracks with the same language and format apart, in the memory of the choices

	def getLanguage(self):
		return self._limba

	def getDescription(self):
		return self._nume

	def getPID(self):
		return -1


class Piste(object):
	"""iAudioTrackSelection over the list of the server."""

	def __init__(self, nativ, src, cheie, stare):
		self.nativ, self.src, self.cheie = nativ, src, cheie
		self.sunete, self.ales, self.laServer = stare["sunete"], stare["sunet"], stare["server"]
		self._h = None

	def _numarNativ(self):
		try:
			return int(self.nativ.getNumberOfTracks() or 0) if self.nativ else 0
		except Exception:
			return 0

	def harta(self):
		"""for every track of the server its number in the player, or None when the player cannot play it"""
		if self._h is not None:
			return self._h
		n = self._numarNativ()
		feluri = []
		for i in range(min(n, 32)):
			t = self.nativ.getTrackInfo(i)
			feluri.append(_familie(t.getDescription()) if t else "")
		ale_mele = [_familie(numeCodec(s["codec"])) for s in self.sunete]
		se_potrivesc = lambda care: all(not f or not ale_mele[k] or f == ale_mele[k] for f, k in zip(feluri, care))
		toate = list(range(len(self.sunete)))
		from Components.HdsVodServere import AUDIO_DIRECT
		redate = [k for k in toate if self.sunete[k]["codec"] in AUDIO_DIRECT.split(",")]
		if n == len(toate) and se_potrivesc(toate):
			care = toate
		elif n == len(redate) and se_potrivesc(redate):
			care = redate                # the player leaves out what it cannot decode
		elif n < len(toate):
			care = redate or toate       # a row is missing from its list; its numbers stay those of the file
		else:
			care = toate
		self._h = [care.index(k) if k in care else None for k in toate]
		if n != len(toate) or not se_potrivesc(care):
			semn = (self.cheie, n, len(toate))
			if _spus["s"] != semn:
				_spus["s"] = semn
				print("[HdsSunetServer] the player lists %d sound tracks (%s), the server %d (%s)" % (n, ", ".join(f or "?" for f in feluri) or "-",
					len(toate), ", ".join("%s %s" % (s["codec"], s["limba"] or "?") for s in self.sunete)))
		return self._h

	def getNumberOfTracks(self):
		return len(self.sunete) if self._numarNativ() > 0 else 0       # nothing to show or to choose before the film runs

	def getTrackInfo(self, i):
		return Pista(self.sunete[i]) if 0 <= i < len(self.sunete) else None

	def getCurrentTrack(self):
		if self.laServer:
			return self.ales
		try:
			acum = int(self.nativ.getCurrentTrack())
		except Exception:
			return -1
		h = self.harta()
		return h.index(acum) if acum in h else -1

	def selectTrack(self, i):
		if not 0 <= i < len(self.sunete):
			return -1
		if not self.laServer:
			k = self.harta()[i]
			if k is not None:
				r = self.nativ.selectTrack(k)
				if not r:
					self.src.sunetPornit(self.cheie, i)
				return r
		elif i == self.ales:
			return 0
		return cereServerului(self.src, self.cheie, i)


def cereServerului(src, cheie, i):
	"""The server makes the stream again, with the track `i`; the film goes on from the same place."""
	if not src.alegeSunet(cheie, i):
		return -1
	f = _reia["f"]
	try:
		if f is not None and f(cheie):
			return 0
		import NavigationInstance
		nav = NavigationInstance.instance
		nav.playService(nav.getCurrentlyPlayingServiceReference(), forceRestart=True)
		return 0
	except Exception as e:
		print("[HdsSunetServer] the film does not start again: %s" % type(e).__name__)
		return -1


def player(f, vechi=None):
	"""The player of films says how its film is started again (None on closing, only by the one that is registered)."""
	if f is not None or _reia["f"] == vechi:
		_reia["f"] = f


def _film(service):
	"""(source, key, state) of the film that plays now, when a home server gives it"""
	from Components.HdsIptvAdrese import ALTE_SURSE
	if not ALTE_SURSE:
		return None
	import NavigationInstance
	nav = NavigationInstance.instance
	ref = nav.getCurrentlyPlayingServiceReference() if nav is not None else None
	m = _MEDIA.search((ref.getPath() or "").replace("%3a", ":").replace("%3A", ":")) if ref is not None else None
	src = ALTE_SURSE.get(m.group(1)) if m else None
	f = getattr(src, "sunetePlayer", None)
	stare = f(m.group(2)) if f is not None else None
	if not stare or not stare["sunete"]:
		return None
	if service is not None:
		acum = nav.getCurrentService()
		if acum is not service and acum is not None and acum.getPtrString() != service.getPtrString():
			return None                  # another picture (PiP), not the film
	return src, m.group(2), stare


def piste(service):
	"""The sound tracks of the running service: service.audioTracks(), or the list of the home server for its film."""
	nativ = service and service.audioTracks()
	try:
		f = _film(service)
	except Exception:
		f = None
	return Piste(nativ, *f) if f else nativ


def pisteStiute():
	"""The list of the server for the film that plays, even while the player starts again; None for anything else."""
	try:
		f = _film(None)
	except Exception:
		f = None
	return Piste(None, *f) if f else None
