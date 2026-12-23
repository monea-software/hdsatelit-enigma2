# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Movies and series (VOD): home media servers, Emby and Jellyfin, in the same screen as IPTV provider movies.

Jellyfin split from Emby (2018) and kept the API, so one class serves both; where new Jellyfin routes (10.9+)
differ, it tries the new route first, then the old one.
- Server finds itself on network: both respond on UDP 7359 to 'who is EmbyServer?' / 'who is JellyfinServer?' with their
  address and name; user writes only username and password (once, here or on web page).
- Server data stays in /etc/enigma2/hds_iptv (folder 0700, file 0600, like IPTV accounts). Password and token do not leave
  module: not in web page, not in log, not in movie reference (playback goes through local relay, HdsIptvAdrese /media/,
  which puts token in header).
- Rows: 'Continue where you left off' (position kept on server: continues on phone or other TV), 'Recently added'
  (Latest), then server libraries; movie page with server audio tracks and subtitles; series by seasons.
- Position is sent back to server (Sessions/Playing, Progress at 30 s, Stopped), on a separate thread.
- External server subtitles (.srt files next to the movie on the server) are downloaded to /tmp when a movie or an episode starts, on a
  thread, next to a virtual path given to HdsSubtitrariFilm (inregistreazaRetea): the preferred language is then selected
  automatically, as with any movie.
- Transcoding (0.7.5, EMT): receiver tells server what its board decodes (DeviceProfile, by family: HiSilicon, Broadcom 4K
  like Vu+ 4K, Broadcom 1080p on MIPS like Solo SE) via PlaybackInfo. File that the board decodes goes direct (/stream
  static, as before); otherwise server transforms it (HLS, master.m3u8, H.264 + AC-3/AAC), and relay passes lists and segments
  with token in header. On exit transcoding stops on server (Stopped + DELETE /Videos/ActiveEncodings), so server doesn't
  remain loaded. Old server without PlaybackInfo: same decision made here, from movie tracks.
"""
import hashlib
import json
import os
import re
import socket
import threading
import time
import uuid
import zlib

from Components import HdsSunetServer
from Components import HdsVod as V
from Components import HdsVodBiblioteca as B
from Components import HdsIptvSurse as I

FELURI = ("emby", "jellyfin")
NUME_FEL = {"emby": "Emby", "jellyfin": "Jellyfin"}
PORT_DESCOPERIRE = 7359
INTREBARE = {"emby": b"who is EmbyServer?", "jellyfin": b"who is JellyfinServer?"}
FISIER = "servere-media.json"
TERMEN_S = 10
MAX_RAND = 1000
MAX_SERVERE = 8
MAX_SUBTITRARI = 12
MAX_FILME_SUB = 4                # subtitles kept in /tmp for the last titles
DOSAR_SUB = "/tmp/hds-vod-sub"
TERMEN_EXTRAGERE_S = 300         # a subtitle inside a movie: the server reads the whole file for it (over 40 s on a small one)
CODECURI_TEXT = ("srt", "subrip", "ass", "ssa", "vtt", "webvtt", "mov_text", "text")
TICK = 10000000                  # 1 s = 10.000.000 tick-uri (100 ns)
VERSIUNE = "0.7.5"
_ID = re.compile(r"^[0-9A-Za-z]{1,40}$")
# the id of a media source is not that of a title: Emby gives "mediasource_29745", Jellyfin the title's own id. Read with the rule of
# the titles, it brought no subtitle at all (EMD2112A, Eduard 21.12.2026 11:28)
_ID_SURSA = re.compile(r"^[0-9A-Za-z_\-]{1,80}$")
_SID = re.compile(r"^[0-9a-f]{8}$")


def N_(text):
	return text


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself on PC."""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


E_LOGARE = N_("Serverul nu a primit utilizatorul sau parola. Scrie-le din nou în Filme și seriale > MENU > Schimbă utilizatorul sau parola.")
E_SERVER = N_("Serverul nu răspunde. Verifică dacă este pornit și în aceeași rețea.")
E_ADRESA = N_("Adresa serverului nu este bună (de exemplu http://192.168.1.10:8096).")
T_DE_PE_SERVER = N_("de pe server")
T_DIN_FILM = N_("din film")
T_CONTINUA = N_("Continuă de unde ai rămas")
# movie does not play direct on board, and server is not allowed to transform it for this user (PlaybackInfo with ErrorCode
# NotAllowed): player window and web page say what checkbox to set on server, instead of usual refusal (EMT, TODO 15.11 07:06)
T_TRANSCODARE_OPRITA = N_("Serverul %s nu are voie să transforme filmul.")
T_TRANSCODARE_BIFA = N_("Pe server: Utilizatori > %s, bifează transcodarea video, apoi pornește filmul din nou.")
# checkbox label in server dashboard, in English (same for Emby and Jellyfin); only in technical row
BIFA_SERVER = "Users > %s > Allow video playback that requires transcoding"
REFUZ_TRANSCODARE = "NotAllowed"
_MEDIA = re.compile(r"/media/([0-9a-f]{8})/([ve][0-9A-Za-z]{1,40})(?:[/?#]|$)")


class EroareServer(V.C.EroareIptv):
	"""message = one of the E_* texts; screen shows it (HdsVod.working catches EroareIptv)."""

	def __init__(self, mesaj, cod=0):
		V.C.EroareIptv.__init__(self, mesaj, cod=cod)
		self.trecator = mesaj == E_SERVER         # the server did not answer now: worth asking again (HdsVod.lucreaza)


# ------------------------------------------------------------------ server file

def _cale():
	return os.path.join(I.DOSAR, FISIER)


def citeste():
	"""List of servers (with password and token: only for this module)."""
	try:
		with open(_cale(), encoding="utf-8") as f:
			d = json.load(f)
	except (IOError, OSError, ValueError):
		return []
	return [s for s in d if isinstance(s, dict) and s.get("fel") in FELURI and _SID.match(s.get("id") or "")][:MAX_SERVERE] \
		if isinstance(d, list) else []


def _scrieToate(lista):
	I._asiguraDosar()
	I._scrie(_cale(), json.dumps(lista, ensure_ascii=False, indent=1).encode("utf-8"), 0o600)


def publice():
	"""Saved values for screen and web page."""
	return [{"id": s["id"], "fel": s["fel"], "nume": s.get("nume") or NUME_FEL[s["fel"]], "adresa": s.get("adresa", ""),
		"utilizator": s.get("utilizator", ""), "are_parola": bool(s.get("parola")), "parola": s.get("parola", ""), "jeton": s.get("jeton", "")} for s in citeste()]


def idServer(fel, adresa, utilizator):
	return hashlib.sha1(("%s|%s|%s" % (fel, adresa.rstrip("/").lower(), utilizator)).encode("utf-8")).hexdigest()[:8]


def adresaBuna(adresa):
	"""'192.168.1.10' -> 'http://192.168.1.10:8096'; None if unusable."""
	a = (adresa or "").strip().rstrip("/")
	if not a:
		return None
	if not re.match(r"(?i)^https?://", a):
		a = "http://" + a
	m = re.match(r"(?i)^(https?)://([A-Za-z0-9.\-]{1,253}|\[[0-9A-Fa-f:]{2,45}\])(:\d{1,5})?(/[A-Za-z0-9._~\-/]{0,100})?$", a)
	if not m:
		return None
	if not m.group(3):
		a = "%s://%s:%s%s" % (m.group(1).lower(), m.group(2), "8920" if m.group(1).lower() == "https" else "8096", m.group(4) or "")
	return a


def despre(adresa, cerere=None):
	"""What the server says before login, on a worker thread: {"nume": its own name, "utilizatori": [(name, has password)] when it
	publishes them}. EroareServer when nothing answers at that address."""
	a = adresaBuna(adresa)
	if not a:
		raise EroareServer(E_ADRESA)
	cerere = cerere or _cerereRetea

	def citit(cale):
		cod, date = cerere("GET", a + cale, {"Accept": "application/json"}, None)
		try:
			return json.loads(date.decode("utf-8")) if cod == 200 and date else None
		except ValueError:
			return None
	d = citit("/System/Info/Public")
	rez = {"nume": V._text(d.get("ServerName"), 40) if isinstance(d, dict) else "", "utilizatori": []}
	try:
		lista = citit("/Users/Public")
	except EroareServer:
		lista = None
	for u in lista if isinstance(lista, list) else []:
		nume = V._text(u.get("Name"), 100) if isinstance(u, dict) else ""
		if nume:
			rez["utilizatori"].append((nume, bool(u.get("HasPassword", True))))
	return rez


def numeAfisat(nume, adresa):
	"""The server's own name, or its address when it has none."""
	return nume or re.sub(r"(?i)^https?://", "", adresa or "")


def adauga(fel, adresa, utilizator, parola, cerere=None):
	"""Logging into server; if it works, server is remembered. -> (ok, message, id)."""
	if fel not in FELURI:
		return False, E_ADRESA, ""
	a = adresaBuna(adresa)
	if not a:
		return False, E_ADRESA, ""
	s = {"fel": fel, "adresa": a, "utilizator": (utilizator or "").strip()[:100], "parola": (parola or "")[:200]}
	s["id"] = idServer(fel, a, s["utilizator"])
	srv = SursaServer(s, cerere=cerere)
	try:
		srv.logare()
	except EroareServer as e:
		return False, e.mesaj, ""
	srv.aflaNumele(False)
	lista = [x for x in citeste() if x["id"] != s["id"]]
	lista.insert(0, srv.s)
	_scrieToate(lista[:MAX_SERVERE])
	return True, "", s["id"]


def scoate(sid):
	lista = citeste()
	ramase = [x for x in lista if x["id"] != sid]
	if len(ramase) == len(lista):
		return False
	_scrieToate(ramase)
	try:
		from Components import HdsIptvAdrese as A
		A.ALTE_SURSE.pop(sid, None)
	except ImportError:
		pass
	return True


def _salveazaJeton(s):
	lista = citeste()
	for x in lista:
		if x["id"] == s["id"]:
			x.update(jeton=s.get("jeton", ""), uid=s.get("uid", ""), nume=s.get("nume", ""))
	_scrieToate(lista)


# ------------------------------------------------------------------ network search

def descopera(termen=2.0, felurile=FELURI, adrese=("255.255.255.255",)):
	"""Servers on network that respond to UDP query -> [{"type", "name", "address", "server_id"}]. On working thread."""
	gasite, socluri = {}, []
	try:
		for fel in felurile:
			so = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
			so.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
			so.settimeout(0.2)
			for a in adrese:
				try:
					so.sendto(INTREBARE[fel], (a, PORT_DESCOPERIRE))
				except OSError:
					pass
			socluri.append((fel, so))
		sfarsit = time.monotonic() + termen
		while time.monotonic() < sfarsit:
			for fel, so in socluri:
				try:
					date, _de_la = so.recvfrom(4096)
				except (socket.timeout, OSError):
					continue
				r = raspunsDescoperire(date, fel)
				if r:
					gasite.setdefault((r["server_id"] or r["adresa"]), r)
	finally:
		for _f, so in socluri:
			so.close()
	return list(gasite.values())


def raspunsDescoperire(date, fel):
	"""{"Address": "http://192.168.1.10:8096", "Id": "...", "Name": "..."} -> clean dict or None."""
	try:
		d = json.loads(date.decode("utf-8", "replace"))
	except ValueError:
		return None
	if not isinstance(d, dict):
		return None
	a = adresaBuna(d.get("Address") or "")
	if not a:
		return None
	return {"fel": fel, "nume": V._text(d.get("Name"), 60) or NUME_FEL[fel], "adresa": a, "server_id": V._text(d.get("Id"), 64)}


# ------------------------------------------------------------------ HTTP requests

def _cerereRetea(metoda, adresa, antete, corp, termen=TERMEN_S):
	"""-> (code, bytes). No exceptions with address in text (may have access data): only error type."""
	from urllib.request import Request, urlopen
	from urllib.error import HTTPError
	r = Request(adresa, data=corp, headers=antete, method=metoda)
	try:
		with urlopen(r, timeout=termen) as f:
			return f.status, f.read(16 * 1024 * 1024)
	except HTTPError as e:
		return e.code, b""
	except Exception as e:
		raise EroareServer(E_SERVER, type(e).__name__)


def _dispozitiv():
	"""Receiver ID for server (same at every boot)."""
	for c in ("/sys/class/net/eth0/address", "/etc/machine-id"):
		try:
			with open(c) as f:
				t = f.read().strip()
			if t:
				return hashlib.sha1(("hds-vod|" + t).encode("utf-8")).hexdigest()[:24]
		except (IOError, OSError):
			pass
	return "hdsatelit-" + uuid.uuid5(uuid.NAMESPACE_DNS, socket.gethostname()).hex[:16]


def _model():
	try:
		with open("/proc/stb/info/boxtype") as f:
			return "HD Satelit " + f.read().strip()[:30]
	except (IOError, OSError):
		return "HD Satelit"


def _ticks(v):
	try:
		return int(v) // TICK
	except (TypeError, ValueError):
		return 0


def _data(v):
	m = re.match(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})", str(v or ""))
	if not m:
		return 0
	import calendar
	return calendar.timegm(tuple(int(x) for x in m.groups()) + (0, 0, 0))


def _limba(cod):
	return V._text(cod, 8).upper()


# ------------------------------------------------------------------ what the tuner decodes (profile sent to the server)

# Board families. Only what we know for sure: HEVC (and 10-bit) and 4K on HiSilicon and Broadcom 4K; on MIPS receivers
# (Broadcom 1080p, like Vu+ Solo SE) no HEVC and at most 1920x1080. H.264 10-bit (Hi10P) is not decoded by any board.
# What is not in lists (AV1, VP9, VC-1, TrueHD, DTS, FLAC, Opus, Vorbis) is transformed by server: better a transcoded
# movie than one without image or sound.
HISILICON, BCM_4K, BCM_1080 = "hisilicon", "bcm4k", "bcm1080"
FAMILIE = None                   # None = at first playback; tests set it manually
VIDEO_DIRECT = {HISILICON: "h264,hevc,mpeg2video,mpeg4", BCM_4K: "h264,hevc,mpeg2video,mpeg4", BCM_1080: "h264,mpeg2video,mpeg4"}
AUDIO_DIRECT = "aac,mp3,mp2,ac3,eac3"
CONTAINERE_DIRECT = "mkv,mp4,m4v,mov,ts,mpegts,m2ts,avi"
MARGINI = {HISILICON: (4096, 2304), BCM_4K: (4096, 2304), BCM_1080: (1920, 1080)}
BITI = {"h264": 8, "hevc": 10}
DEBIT = {HISILICON: 120000000, BCM_4K: 120000000, BCM_1080: 40000000}   # home network
VIDEO_TRANSCODARE = "h264"
AUDIO_TRANSCODARE = "ac3,aac,mp3"   # AC-3 first: 5.1 remains 5.1
CANALE_TRANSCODARE = 6
DEBIT_SUNET = 640000
SUNET_DIN_FISIER = 12000000	# AVA2112A: up to this many bits a second a film is read a second time for its sound
DEBIT_NESTIUT = 8000000		# of a file whose size the server does not tell
_familie = {"v": None}


def familie():
	if FAMILIE:
		return FAMILIE
	if _familie["v"] is None:
		f = BCM_4K
		try:
			from Components.HdsEcranNegru import hisilicon
			hisi = hisilicon()
		except Exception:
			hisi = os.path.isdir("/proc/hisi/msp")
		if hisi:
			f = HISILICON
		else:
			try:
				arh = os.uname().machine.lower()
			except (AttributeError, OSError):
				arh = ""
			if arh.startswith(("mips", "sh4")):
				f = BCM_1080
		_familie["v"] = f
	return _familie["v"]


def _conditie(proprietate, valoare):
	return {"Condition": "LessThanEqual", "Property": proprietate, "Value": str(valoare), "IsRequired": False}


def profilDispozitiv(fam=None):
	"""DeviceProfile (same form for Emby and Jellyfin): what board plays direct, how it wants transcoding, subtitles without burning."""
	fam = fam or familie()
	lat, ina = MARGINI[fam]
	video = VIDEO_DIRECT[fam]
	marime = [_conditie("Width", lat), _conditie("Height", ina)]
	codec = [{"Type": "Video", "Codec": c, "Conditions": marime + ([_conditie("VideoBitDepth", BITI[c])] if c in BITI else [])}
		for c in video.split(",")]
	return {
		"Name": "HD Satelit (%s)" % fam,
		"MaxStreamingBitrate": DEBIT[fam], "MaxStaticBitrate": DEBIT[fam], "MusicStreamingTranscodingBitrate": 192000,
		"DirectPlayProfiles": [{"Type": "Video", "Container": CONTAINERE_DIRECT, "VideoCodec": video, "AudioCodec": AUDIO_DIRECT}],
		"TranscodingProfiles": [{"Type": "Video", "Container": "ts", "Protocol": "hls", "Context": "Streaming",
			"VideoCodec": VIDEO_TRANSCODARE, "AudioCodec": AUDIO_TRANSCODARE, "MaxAudioChannels": str(CANALE_TRANSCODARE),
			"MinSegments": 1, "BreakOnNonKeyFrames": True, "CopyTimestamps": False}],
		"ContainerProfiles": [],
		"CodecProfiles": codec,
		"SubtitleProfiles": [{"Format": f, "Method": "Embed"} for f in ("srt", "subrip", "ass", "ssa", "pgssub", "dvbsub")] +
			[{"Format": f, "Method": "External"} for f in ("srt", "subrip", "ass", "ssa", "vtt")],
		"ResponseProfiles": [],
	}


def _numar(v):
	try:
		return int(v or 0)
	except (TypeError, ValueError):
		return 0


def potrivire(sursa_media, fam=None):
	"""(image plays direct, sound plays direct, container plays direct) for a server MediaSource."""
	fam = fam or familie()
	sursa_media = sursa_media if isinstance(sursa_media, dict) else {}
	piste = [p for p in (sursa_media.get("MediaStreams") or []) if isinstance(p, dict)]
	containere = [c.strip() for c in str(sursa_media.get("Container") or "").lower().split(",") if c.strip()]
	cont = any(c in CONTAINERE_DIRECT.split(",") for c in containere)
	lat, ina = MARGINI[fam]
	video = next((p for p in piste if p.get("Type") == "Video"), None)
	img = True
	if video is not None:
		c = str(video.get("Codec") or "").lower()
		img = c in VIDEO_DIRECT[fam].split(",") and _numar(video.get("Width")) <= lat and _numar(video.get("Height")) <= ina \
			and _numar(video.get("BitDepth")) <= BITI.get(c, 8)
	sunete = [p for p in piste if p.get("Type") == "Audio"]
	audio = next((p for p in sunete if p.get("IsDefault")), sunete[0] if sunete else None)
	sun = audio is None or str(audio.get("Codec") or "").lower() in AUDIO_DIRECT.split(",")
	return img, sun, cont


# ------------------------------------------------------------------ source

class SursaServer(V.Sursa):
	continuaPeServer = True
	cu_recente_locale = True

	def __init__(self, s, cerere=None):
		V.Sursa.__init__(self, s)
		self.fel = s["fel"]
		self.grupa = s["fel"]
		self.nume = V._text(s.get("nume"), 60) or NUME_FEL[self.fel]
		self.adresa = s["adresa"].rstrip("/")
		self._cerere = cerere or _cerereRetea
		self._lacat = threading.Lock()
		self._pozitii = {}            # key -> seconds (from server)
		self._sesiuni = {}            # key -> PlaySessionId
		self._redari = {}             # key -> playback decision (method, address, session, media source), once per playback
		self._lacatRedare = threading.Lock()
		self._numeAflat = False
		self._sunete = {}             # key -> the sound tracks of the title and the one heard (JFA2112A): {"sunete", "sunet", "server"}
		self._sunetAles = {}          # key -> number of the sound track asked by the user while the title plays
		self._subt = {}               # key -> subtitles brought for the title: {"cale", "gata", "nume"}
		self._nume = {}               # title id -> name, for the files of its subtitles
		self._coada = []
		self._fir = None

	# -------------------------------------------------- legatura

	def aflaNumele(self, pastreaza=True):
		"""The server's own name instead of the kind of server ("Emby"), asked once; also for servers added before."""
		if self._numeAflat or (self.s.get("nume") or NUME_FEL[self.fel]) != NUME_FEL[self.fel]:
			return
		self._numeAflat = True
		try:
			nume = despre(self.adresa, self._cerere)["nume"]
		except Exception as e:
			print("[HdsVodServere] numele serverului: %s" % type(e).__name__)
			return
		if nume:
			self.s["nume"] = self.nume = nume
			if pastreaza:
				_salveazaJeton(self.s)

	def _autorizare(self, cu_jeton=True):
		t = 'MediaBrowser Client="HD Satelit", Device="%s", DeviceId="%s", Version="%s"' % (_model(), _dispozitiv(), VERSIUNE)
		if cu_jeton and self.s.get("jeton"):
			t += ', Token="%s"' % self.s["jeton"]
		return t

	def antete(self, cu_jeton=True):
		a = {"Accept": "application/json", "Authorization": self._autorizare(cu_jeton),
			"X-Emby-Authorization": self._autorizare(cu_jeton)}
		if cu_jeton and self.s.get("jeton"):
			a["X-Emby-Token"] = self.s["jeton"]
			a["X-MediaBrowser-Token"] = self.s["jeton"]
		return a

	def logare(self):
		corp = json.dumps({"Username": self.s.get("utilizator", ""), "Pw": self.s.get("parola", "")}).encode("utf-8")
		a = dict(self.antete(False), **{"Content-Type": "application/json"})
		cod, date = self._cerere("POST", self.adresa + "/Users/AuthenticateByName", a, corp)
		if cod in (401, 403):
			raise EroareServer(E_LOGARE, cod)
		if cod != 200:
			raise EroareServer(E_SERVER, cod)
		try:
			d = json.loads(date.decode("utf-8"))
			self.s["jeton"] = str(d["AccessToken"])
			self.s["uid"] = str(d["User"]["Id"])
		except (ValueError, KeyError, TypeError):
			raise EroareServer(E_SERVER, "raspuns")
		self.s["nume"] = self.s.get("nume") or NUME_FEL[self.fel]
		return True

	def _json(self, metoda, cale, corp=None, reincearca=True):
		if not self.s.get("jeton"):
			self.logare()
			_salveazaJeton(self.s)
		a = self.antete()
		if corp is not None:
			a["Content-Type"] = "application/json"
		cod, date = self._cerere(metoda, self.adresa + cale, a, None if corp is None else json.dumps(corp).encode("utf-8"))
		if cod == 401 and reincearca and self.s.get("parola"):
			self.s["jeton"] = ""
			return self._json(metoda, cale, corp, False)
		if cod in (401, 403):
			raise EroareServer(E_LOGARE, cod)
		if cod == 404:
			raise EroareServer(V.E_LIPSA, 404)
		if cod not in (200, 204):
			raise EroareServer(E_SERVER, cod)
		if not date:
			return {}
		try:
			return json.loads(date.decode("utf-8"))
		except ValueError:
			raise EroareServer(E_SERVER, "raspuns")

	def _get(self, *cai):
		"""First route that exists (Jellyfin 10.9+ has new routes; old ones remain for Emby)."""
		ultima = None
		for c in cai:
			try:
				return self._json("GET", c)
			except EroareServer as e:
				if e.cod != 404:
					raise
				ultima = e
		raise ultima

	def _q(self, **p):
		from urllib.parse import urlencode
		return urlencode(dict((k, v) for k, v in p.items() if v not in (None, "")))

	def _items(self, **p):
		u = self.s.get("uid", "")
		if self.fel == "jellyfin":
			return self._get("/Items?" + self._q(userId=u, **p), "/Users/%s/Items?%s" % (u, self._q(**p)))
		return self._get("/Users/%s/Items?%s" % (u, self._q(**p)))

	# -------------------------------------------------- common format (V.Source)

	def idBun(self, x):
		return bool(_ID.match(x or ""))

	def idSursa(self, ms, iid):
		"""The id of a MediaSource, or the title's id when it has none that can go in an address."""
		x = str((ms or {}).get("Id") or "")
		return x if _ID_SURSA.match(x) else iid

	CAMPURI = "Overview,Genres,People,ProductionYear,DateCreated,CommunityRating,OfficialRating,RunTimeTicks,MediaSources,MediaStreams"

	def _poza(self, iid, fel="Primary", latime=342):
		if not iid:
			return ""
		cale = "/Items/%s/Images/%s%s" % (iid, fel, "/0" if fel == "Backdrop" else "")
		return "%s%s?maxWidth=%d&quality=85" % (self.adresa, cale, latime)

	def _titlu(self, it, tip):
		if not isinstance(it, dict) or not self.idBun(str(it.get("Id") or "")):
			return None
		fel = it.get("Type")
		iid = str(it["Id"])
		ud = it.get("UserData") if isinstance(it.get("UserData"), dict) else {}
		if fel == "Episode":
			# an episode in 'Continue' is shown as its series, with chosen episode
			sid = str(it.get("SeriesId") or "")
			if not self.idBun(sid):
				return None
			poz = _ticks(ud.get("PlaybackPositionTicks"))
			if poz:
				self._pozitii["e" + iid] = poz
			return {"id": sid, "cheie": "", "tip": V.SERIALE, "nume": V._text(it.get("SeriesName"), 200) or V._text(it.get("Name"), 200),
				"poza": self._poza(sid), "nota": "", "an": "", "adaugat": _data(it.get("DateCreated")), "episod": "e" + iid,
				"sub": "S%s E%s" % (it.get("ParentIndexNumber") or "?", it.get("IndexNumber") or "?")}
		t = {"id": iid, "cheie": "v" + iid if fel != "Series" else "", "nume": V._text(it.get("Name"), 200),
			"poza": self._poza(iid), "nota": V._nota(it.get("CommunityRating")), "an": str(it.get("ProductionYear") or ""),
			"adaugat": _data(it.get("DateCreated"))}
		t["vazut"] = bool(ud.get("Played"))
		poz = _ticks(ud.get("PlaybackPositionTicks"))
		if poz and fel != "Series":
			self._pozitii["v" + iid] = poz
			lung = _ticks(it.get("RunTimeTicks"))
			if lung:
				t["parte"] = min(1.0, float(poz) / lung)
				t["sub"] = V._tradus(N_("mai sunt %s")) % V.textDurata(max(0, lung - poz))
		return t if t["nume"] else None

	def _lista(self, d, tip):
		items = d.get("Items") if isinstance(d, dict) else d
		rez = []
		for it in items if isinstance(items, list) else []:
			t = self._titlu(it, tip)
			if t:
				rez.append(t)
				if len(rez) >= MAX_RAND:
					break
		return rez

	def _tipuri(self, tip):
		return "Movie,Video" if tip == V.FILME else "Series"          # Video: a library of home movies has only these

	def categorii(self, tip):
		if not self.s.get("jeton") or not self.s.get("uid"):
			self.logare()
			_salveazaJeton(self.s)
		self.aflaNumele()
		u = self.s["uid"]
		if self.fel == "jellyfin":
			d = self._get("/UserViews?" + self._q(userId=u), "/Users/%s/Views" % u)
		else:
			d = self._get("/Users/%s/Views" % u)
		dorite = ("movies", "homevideos", "mixed", "") if tip == V.FILME else ("tvshows", "mixed", "")
		rez = [("continua", V._tradus(T_CONTINUA))]
		for v in (d.get("Items") if isinstance(d, dict) else None) or []:
			if isinstance(v, dict) and self.idBun(str(v.get("Id") or "")) and (v.get("CollectionType") or "") in dorite:
				rez.append((str(v["Id"]), V._text(v.get("Name"), 80) or "?"))
		return rez

	def rand(self, tip, categorie):
		if categorie == "continua":
			if tip == V.FILME:
				d = self._items(Filters="IsResumable", IncludeItemTypes="Movie", Recursive="true", SortBy="DatePlayed",
					SortOrder="Descending", Limit=50, Fields=self.CAMPURI, EnableTotalRecordCount="false")
			else:
				d = self._get("/Shows/NextUp?" + self._q(UserId=self.s.get("uid", ""), Limit=50, Fields="DateCreated"))
			return self._lista(d, tip)
		d = self._items(ParentId=categorie, IncludeItemTypes=self._tipuri(tip), Recursive="true", SortBy="SortName",
			SortOrder="Ascending", Limit=MAX_RAND, Fields="ProductionYear,DateCreated,CommunityRating,RunTimeTicks",
			ImageTypeLimit=1, EnableTotalRecordCount="false")
		return self._lista(d, tip)

	def cate(self, tip):
		return self._total(IncludeItemTypes="Movie" if tip == V.FILME else "Series", Recursive="true")

	def recente(self, tip):
		u = self.s.get("uid", "")
		p = self._q(IncludeItemTypes=self._tipuri(tip), Limit=V.MAX_RECENTE, Fields="ProductionYear,DateCreated,CommunityRating")
		if self.fel == "jellyfin":
			d = self._get("/Items/Latest?" + p + "&" + self._q(userId=u), "/Users/%s/Items/Latest?%s" % (u, p))
		else:
			d = self._get("/Users/%s/Items/Latest?%s" % (u, p))
		return self._lista(d, tip)

	def toate(self, tip):
		start = 0
		while start < 20000:
			d = self._items(IncludeItemTypes=self._tipuri(tip), Recursive="true", SortBy="SortName", StartIndex=start, Limit=500,
				Fields="ProductionYear,DateCreated,CommunityRating", EnableTotalRecordCount="false")
			lista = self._lista(d, tip)
			for t in lista:
				yield t
			if len(lista) < 500:
				return
			start += 500

	# ---- the whole library in the grid, sorted and cut by the server

	CAMPURI_GRILA = "ProductionYear,DateCreated,CommunityRating,RunTimeTicks"
	SORTARE = {"nume": "SortName", "adaugate": "DateCreated,SortName", "an": "ProductionYear,SortName", "nota": "CommunityRating,SortName"}

	FARA_FILME = ("music", "books", "photos", "playlists", "livetv")

	def file(self):
		"""The tabs that this server has: movies, series, collections, genres, and the folders of its libraries."""
		feluri = [(v.get("CollectionType") or "") for v in self._biblioteci()]
		rez = []
		if any(f not in self.FARA_FILME + ("tvshows", "musicvideos", "boxsets") for f in feluri):
			rez.append((V.FILME, B.cerere(fel="titluri", tip=V.FILME)))
		if any(f in ("tvshows", "mixed", "") for f in feluri):
			rez.append((V.SERIALE, B.cerere(fel="titluri", tip=V.SERIALE)))
		if self._total(IncludeItemTypes="BoxSet", Recursive="true"):
			rez.append(("colectii", B.cerere(fel="colectii")))
		return rez + [("genuri", B.cerere(fel="genuri")), ("foldere", B.cerere(fel="foldere"))]

	def _biblioteci(self):
		if not self.s.get("jeton") or not self.s.get("uid"):
			self.logare()
			_salveazaJeton(self.s)
		u = self.s["uid"]
		d = self._get("/UserViews?" + self._q(userId=u), "/Users/%s/Views" % u) if self.fel == "jellyfin" else self._get("/Users/%s/Views" % u)
		return [v for v in (d.get("Items") if isinstance(d, dict) else None) or [] if isinstance(v, dict) and self.idBun(str(v.get("Id") or ""))]

	def _total(self, **p):
		"""How many titles, without the titles."""
		d = self._items(Limit=0, **p)
		return int(d.get("TotalRecordCount") or 0) if isinstance(d, dict) else 0

	def _parametri(self, c):
		"""The request as parameters of /Items."""
		fel, tip = c.get("fel"), c.get("tip")
		p = {"SortBy": self.SORTARE.get(c.get("sort") or "nume", "SortName"), "SortOrder": "Descending" if B.descrescator(c) else "Ascending"}
		if fel == "colectii" and not c.get("in"):
			p.update(IncludeItemTypes="BoxSet", Recursive="true")
		elif fel in ("foldere", "colectii"):
			p.update(ParentId=c.get("in"))
			if fel == "foldere" and (c.get("sort") or "nume") == "nume" and not c.get("invers"):
				p["SortBy"] = "IsFolder,SortName"
		else:
			p.update(IncludeItemTypes="Movie,Series" if not tip else "Series" if tip == V.SERIALE else "Movie,Video" if c.get("in") else "Movie",
				Recursive="true", ParentId=c.get("in"))
		if c.get("gen"):
			p["GenreIds"] = c["gen"]
		if c.get("an"):
			p["Years"] = c["an"]
		if c.get("nevazute"):
			p["Filters"] = "IsUnplayed"
		if c.get("favorite"):
			p.update(Ids=",".join(self._idFavorite(c)), Recursive="true")          # in this library, folder or genre, wherever they are in it
		return p

	def _idFavorite(self, c):
		return [t["id"] for t in self.listaGrila(c)]

	def _favoriteLocal(self, c):
		"""The favorites are kept on the receiver; the server is asked only for these titles. Not when there is none (an empty list means
		everything to the server) or when they do not fit in an address: then the list on the receiver is shown."""
		if not c.get("favorite"):
			return False
		ids = self._idFavorite(c)
		return not ids or len(",".join(ids)) > 6000

	def _titluGrila(self, it):
		"""A tile of the grid. Never None: the places in the list are those of the server."""
		it = it if isinstance(it, dict) else {}
		iid, fel, nume = str(it.get("Id") or ""), it.get("Type") or "", V._text(it.get("Name"), 200) or "?"
		if not self.idBun(iid):
			return {"nume": nume}
		poza = self._poza(iid) if "Primary" in (it.get("ImageTags") or {"Primary": 1}) else ""
		ud = it.get("UserData") if isinstance(it.get("UserData"), dict) else {}
		t = {"id": iid, "nume": nume, "poza": poza, "nota": V._nota(it.get("CommunityRating")), "an": str(it.get("ProductionYear") or "")}
		if fel == "Series":
			t.update(tip=V.SERIALE, cheie="", vazut=bool(ud.get("Played")))
		elif it.get("IsFolder") or fel in ("Folder", "BoxSet", "CollectionFolder", "UserView", "Season"):
			t.update(dosar=B.cerere(fel="colectii" if fel == "BoxSet" else "foldere", **{"in": iid}), numar=int(it.get("ChildCount") or 0))
		elif fel in ("Movie", "Video", "Episode", "MusicVideo", "Trailer"):
			lung, poz = _ticks(it.get("RunTimeTicks")), _ticks(ud.get("PlaybackPositionTicks"))
			t.update(tip=V.FILME, cheie="v" + iid, vazut=bool(ud.get("Played")), parte=float(poz) / lung if poz and lung else 0.0)
			if poz:
				self._pozitii["v" + iid] = poz
		else:
			return {"nume": nume}
		return t

	def pagina(self, c, de_la, cate):
		fel = c.get("fel")
		if fel == "foldere" and not c.get("in"):
			lista = [self._titluGrila(dict(v, IsFolder=True)) for v in self._biblioteci() if (v.get("CollectionType") or "") not in self.FARA_FILME]
			return len(lista), lista[de_la:de_la + cate]
		if fel == "genuri":
			lista = [{"id": g, "nume": n, "dosar": B.cerere(fel="titluri", gen=g)} for g, n in self._genuri(c)]
			return len(lista), lista[de_la:de_la + cate]
		if self._favoriteLocal(c):
			return V.Sursa.pagina(self, c, de_la, cate)
		d = self._items(StartIndex=de_la, Limit=cate, Fields=self.CAMPURI_GRILA, ImageTypeLimit=1, EnableImageTypes="Primary", **self._parametri(c))
		lista = [self._titluGrila(it) for it in (d.get("Items") if isinstance(d, dict) else None) or []]
		return max(int(d.get("TotalRecordCount") or 0) if isinstance(d, dict) else 0, de_la + len(lista) if lista else 0), lista

	def listaGrila(self, c):
		"""Only for "favorite": the blue button keeps them on the receiver."""
		from Components import HdsVodPozitii as Z
		rez = []
		for k, r in Z.favorite(self.id):
			cheie, tip = k.split("/", 1)[1], r.get("tip") or V.FILME
			if not c.get("tip") or tip == c["tip"]:
				rez.append({"id": cheie[1:], "cheie": "" if tip == V.SERIALE else cheie, "tip": tip, "nume": r.get("nume") or cheie, "poza": r.get("poza") or "",
					"nota": "", "an": ""})
		return rez

	def litera(self, c, litera):
		"""The server keeps its own order (SortName), so it says how many titles stand before the letter."""
		if self._favoriteLocal(c) or c.get("fel") == "genuri" or c.get("fel") == "foldere" and not c.get("in"):
			return B.loculLiterei([t for t in self.pagina(c, 0, 5000)[1]], litera, bool(c.get("invers")))
		p, mic = self._parametri(c), "" if litera == "#" else litera
		total, inainte = self._total(**p), self._total(NameLessThan=mic, **p) if mic else 0
		pd = dict(p, Filters=",".join(x for x in ("IsFolder", p.get("Filters")) if x))          # known by both Emby and Jellyfin
		dosare = self._total(**pd) if "IsFolder" in p["SortBy"] else 0
		in_dosare = self._total(NameLessThan=mic, **pd) if dosare and mic else 0
		if c.get("invers") and mic:
			return {"dosare": 0, "loc_dosare": 0, "loc": max(0, total - inainte - 1)}
		return {"dosare": dosare, "loc_dosare": min(in_dosare, max(0, dosare - 1)), "loc": min(dosare + inainte - in_dosare, max(0, total - 1))}

	def _genuri(self, c):
		tipuri = {V.FILME: "Movie", V.SERIALE: "Series"}.get(c.get("tip"), "Movie,Series")
		d = self._get("/Genres?" + self._q(UserId=self.s.get("uid", ""), Recursive="true", IncludeItemTypes=tipuri, ParentId=c.get("in"),
			SortBy="SortName", EnableImages="false"))
		return [(str(g["Id"]), V._text(g.get("Name"), 60)) for g in (d.get("Items") if isinstance(d, dict) else None) or []
			if isinstance(g, dict) and self.idBun(str(g.get("Id") or "")) and g.get("Name")]

	def optiuni(self, c):
		u = self._q(UserId=self.s.get("uid", ""), Recursive="true", ParentId=c.get("in") if c.get("fel") != "genuri" else "",
			IncludeItemTypes={V.FILME: "Movie", V.SERIALE: "Series"}.get(c.get("tip"), "Movie,Series"), SortBy="SortName", SortOrder="Descending", Limit=200)
		try:
			d = self._get("/Years?" + u)
		except EroareServer:
			d = {}
		ani = [str(a.get("Name")) for a in (d.get("Items") if isinstance(d, dict) else None) or [] if isinstance(a, dict) and str(a.get("Name") or "").isdigit()]
		return {"sortari": list(B.SORTARI), "genuri": [] if c.get("gen") and c.get("fel") != "titluri" else self._genuri(c), "ani": sorted(ani, reverse=True)}

	def randAcasa(self, tip, categorie):
		if categorie == "continua":
			lista = self.rand(tip, categorie)
			return lista, len(lista)
		return self._cuTotal(tip, self._items(ParentId=categorie, IncludeItemTypes="Series" if tip == V.SERIALE else "Movie,Video", Recursive="true",
			SortBy="SortName", SortOrder="Ascending", Limit=V.RAND_ACASA, Fields=self.CAMPURI_GRILA, ImageTypeLimit=1))

	def _cuTotal(self, tip, d):
		lista = self._lista(d, tip)
		return lista, max(len(lista), int(d.get("TotalRecordCount") or 0) if isinstance(d, dict) else 0)

	def cautaServer(self, tip, text):
		text = (text or "").strip()
		if not text:
			return []
		d = self._items(SearchTerm=text[:80], IncludeItemTypes=self._tipuri(tip), Recursive="true", Limit=V.MAX_CAUTARE,
			Fields="ProductionYear,DateCreated,CommunityRating")
		return self._lista(d, tip)

	def _item(self, iid):
		u = self.s.get("uid", "")
		p = self._q(Fields=self.CAMPURI)
		if self.fel == "jellyfin":
			return self._get("/Items/%s?%s&%s" % (iid, self._q(userId=u), p), "/Users/%s/Items/%s?%s" % (u, iid, p))
		return self._get("/Users/%s/Items/%s?%s" % (u, iid, p))

	def detalii(self, tip, titlu_id):
		it = self._item(titlu_id)
		if not isinstance(it, dict) or not it.get("Id"):
			raise V.C.EroareIptv(V.E_LIPSA)
		oameni = it.get("People") if isinstance(it.get("People"), list) else []
		regia = [V._text(p.get("Name"), 60) for p in oameni if isinstance(p, dict) and p.get("Type") == "Director"][:3]
		actori = [V._text(p.get("Name"), 60) for p in oameni if isinstance(p, dict) and p.get("Type") == "Actor"][:8]
		iid = str(it["Id"])
		rez = {"id": iid, "tip": tip, "nume": V._text(it.get("Name"), 200), "descriere": V._text(it.get("Overview"), 1500),
			"gen": ", ".join(V._text(g, 30) for g in (it.get("Genres") or [])[:4] if g), "tara": "", "regia": ", ".join(regia),
			"actori": ", ".join(actori), "nota": V._nota(it.get("CommunityRating")), "an": str(it.get("ProductionYear") or ""),
			"poster": self._poza(iid), "fundal": self._poza(iid, "Backdrop", 1280) if it.get("BackdropImageTags") else "",
			"trailer": "", "varsta": V._text(it.get("OfficialRating"), 10), "durata": _ticks(it.get("RunTimeTicks"))}
		if tip == V.FILME:
			rez["cheie"] = "v" + iid
			ud = it.get("UserData") if isinstance(it.get("UserData"), dict) else {}
			if _ticks(ud.get("PlaybackPositionTicks")):
				self._pozitii["v" + iid] = _ticks(ud.get("PlaybackPositionTicks"))
			rez.update(self._piste(it))
			self._nume[iid] = rez["nume"]
			return rez
		u = self.s.get("uid", "")
		d = self._get("/Shows/%s/Episodes?%s" % (iid, self._q(UserId=u, Fields="Overview,RunTimeTicks")))
		sezoane = {}
		for e in (d.get("Items") if isinstance(d, dict) else None) or []:
			if not isinstance(e, dict) or not self.idBun(str(e.get("Id") or "")):
				continue
			eid = str(e["Id"])
			ud = e.get("UserData") if isinstance(e.get("UserData"), dict) else {}
			if _ticks(ud.get("PlaybackPositionTicks")):
				self._pozitii["e" + eid] = _ticks(ud.get("PlaybackPositionTicks"))
			self._nume[eid] = V._text(e.get("Name"), 200)
			nr = e.get("ParentIndexNumber") if e.get("ParentIndexNumber") is not None else 0
			sezoane.setdefault(int(nr), []).append({"id": eid, "cheie": "e" + eid, "numar": str(e.get("IndexNumber") or ""),
				"nume": V._text(e.get("Name"), 200) or eid, "descriere": V._text(e.get("Overview"), 600),
				"durata": _ticks(e.get("RunTimeTicks")), "poza": self._poza(eid, "Primary", 400), "vazut": bool(ud.get("Played"))})
		rez["sezoane"] = [{"numar": str(n), "episoade": sezoane[n][:V.MAX_EPISOADE]} for n in sorted(sezoane)][:V.MAX_SEZOANE]
		return rez

	def _piste(self, it):
		surse = it.get("MediaSources") if isinstance(it.get("MediaSources"), list) else []
		piste = (surse[0].get("MediaStreams") if surse and isinstance(surse[0], dict) else None) or it.get("MediaStreams") or []
		video, audio, sub = "", [], []
		for p in piste if isinstance(piste, list) else []:
			if not isinstance(p, dict):
				continue
			if p.get("Type") == "Video" and not video:
				h = p.get("Height") or 0
				parti = ["4K" if h >= 2000 else "1080p" if h >= 1000 else "720p" if h >= 700 else ("%dp" % h if h else "")]
				parti.append(V._text(p.get("Codec"), 10).upper())
				if p.get("VideoRange") == "HDR" or "HDR" in str(p.get("VideoRangeType") or ""):
					parti.append(V._text(p.get("VideoRangeType"), 12) or "HDR")
				video = " ".join(x for x in parti if x)
			elif p.get("Type") == "Audio":
				canale = {6: "5.1", 8: "7.1", 2: "2.0", 1: "1.0"}.get(p.get("Channels") or 0, "")
				t = " ".join(x for x in (_limba(p.get("Language")), canale, V._text(p.get("Codec"), 10).upper()) if x)
				if t:
					audio.append(t)
			elif p.get("Type") == "Subtitle":
				l = _limba(p.get("Language")) or V._text(p.get("DisplayTitle"), 20)
				if l and l not in sub:
					sub.append(l)
		return {"video": video, "audio": ", ".join(t + (" ×%d" % audio.count(t) if audio.count(t) > 1 else "") for t in list(dict.fromkeys(audio))[:4]), "subtitrari_server": sub}

	# -------------------------------------------------- playback

	def _cheieBuna(self, cheie):
		return bool(cheie) and cheie[0] in "ve" and self.idBun(cheie[1:])

	def _cale(self, cheie):
		"""The address the player gets for a title, always the same (the relay on this receiver)."""
		return "http://127.0.0.1:%d/media/%s/%s" % (I.PORT, self.id, cheie)

	def referinta(self, cheie):
		if not self._cheieBuna(cheie):
			return None
		from Components import HdsIptvAdrese as A
		A.ALTE_SURSE[self.id] = self
		A.porneste()
		cale = self._cale(cheie)
		self._legaSubtitrari(cheie, cale)
		sid, tsid, onid, ns = I.numereCanal(self.id, cheie)
		return "4097:0:1:%X:%X:%X:%X:0:0:0:%s:" % (sid, tsid, onid, ns, cale.replace(":", "%3a"))

	def adresaFlux(self, cheie):
		"""Relay (HdsIptvAdrese), on its thread: stream address, without token (token goes in header). Direct when board decodes
		file, otherwise HLS list of server transcoding (relay rewrites lists and passes segments)."""
		if not self._cheieBuna(cheie):
			return None
		return self.redare(cheie)["adresa"]

	def anteteFlux(self, cheie):
		a = self.antete()
		a.pop("Accept", None)
		return a

	def filmAvans(self, cheie):
		"""AVA2112A: the file of a title that the player reads directly, for the subtitle inside it (HdsSunetAvans.Text). A title transformed by
		the server has its inner subtitles in the list of files, brought from the server when chosen."""
		r = self._redareStiuta(cheie) if self._cheieBuna(cheie) else None
		if not r or r.get("metoda") == "Transcode":
			return None
		from Components.HdsSunetAvans import Sursa
		antete = self.antete()
		antete.pop("Accept", None)
		s = Sursa(self._static(cheie[1:], r["sursa"], uuid.uuid4().hex), "srv|%s|%s" % (self.id, cheie), 0, antete)
		s.octeti = DEBIT_NESTIUT // 8

		def pregateste():
			it = self._item(cheie[1:])
			for m in (it.get("MediaSources") or []) if isinstance(it, dict) else []:
				if isinstance(m, dict) and self.idSursa(m, cheie[1:]) == r["sursa"]:
					s.octeti = self._octeti(m)
		s.pregateste = pregateste
		return s

	@staticmethod
	def _octeti(ms):
		"""bytes a second of a file of the server"""
		b = ms.get("Bitrate")
		return int(b) // 8 if isinstance(b, (int, float)) and b > 0 else DEBIT_NESTIUT // 8

	def sunetAvans(self, cheie, pista=0):
		"""AVA2112A: the sound of a title, from any second (Components/HdsSunetAvans.py). A film that the player reads as it is, is read as a
		file here too, slowly (OCTETI_CASA): no work for the server. When the server transforms it, or it is too big to be read
		twice, the server gives the sound by itself (a few KB a second). Each is the reserve of the other. The addresses are made
		on the thread that reads (they ask the server for the tracks of the title)."""
		if not self._cheieBuna(cheie):
			return None
		from Components.HdsSunetAvans import Sursa
		iid = cheie[1:]
		antete = self.antete()
		antete.pop("Accept", None)
		s = Sursa("", "srv|%s|%s|a%d" % (self.id, cheie, pista), 0, antete)
		dispozitiv = _dispozitiv() + "-sunet"		# another device than the film's: ending one does not end the other
		stare = {"sesiuni": []}

		def sursaTitlului():
			if "ms" not in stare:
				it = self._item(iid)
				surse = [m for m in (it.get("MediaSources") or []) if isinstance(m, dict)] if isinstance(it, dict) else []
				r = self._redareStiuta(cheie) or {}
				ms = next((m for m in surse if self.idSursa(m, iid) == r.get("sursa")), surse[0] if surse else {})
				sunete, numar = HdsSunetServer.dinSursa(ms), pista
				if r.get("metoda") == "Transcode":
					# the player has only the track the server sends
					numar = (self.sunetePlayer(cheie) or {}).get("sunet", self._sunetImplicit(ms))
				ales = sunete[numar] if 0 <= numar < len(sunete) else (sunete[0] if sunete else {})
				stare.update(ms=self.idSursa(ms, iid), index=ales.get("index"), numar=sunete.index(ales) if ales in sunete else 0, octeti=self._octeti(ms))
				din_fisier = r.get("metoda") != "Transcode" and stare["octeti"] <= SUNET_DIN_FISIER // 8
				stare["cai"] = ["fisier", "server"] if din_fisier else ["server", "fisier"]
			return stare

		def adresaDeLa(secunda):
			st = sursaTitlului()
			s.salt = st["cai"][0] == "fisier"
			if s.salt:
				s.octeti, s.pista = st["octeti"], st["numar"]
				return self._static(iid, st["ms"], uuid.uuid4().hex)
			s.octeti, s.pista = 0, 0
			sesiune = uuid.uuid4().hex
			stare["sesiuni"].append(sesiune)
			return "%s/Audio/%s/stream.aac?%s" % (self.adresa, iid, self._q(StartTimeTicks=int(secunda * TICK), AudioCodec="aac", AudioBitRate=64000,
				MaxAudioChannels=2, AudioSampleRate=24000, AudioStreamIndex=st["index"], MediaSourceId=st["ms"], DeviceId=dispozitiv, PlaySessionId=sesiune))

		def alta():
			st = sursaTitlului()
			if len(st["cai"]) < 2:
				return False
			print("[HdsVodServere] the sound for the lines ahead does not come from the %s; the other way" % ("film" if st["cai"].pop(0) == "fisier" else "server"))
			return True

		def inchis():
			while stare["sesiuni"]:
				self._json("DELETE", "/Videos/ActiveEncodings?" + self._q(DeviceId=dispozitiv, PlaySessionId=stare["sesiuni"].pop()))
		s.adresaDeLa, s.alta, s.inchis = adresaDeLa, alta, inchis
		return s

	def _sesiune(self, cheie):
		with self._lacat:
			r = self._redari.get(cheie)
			if r is not None:
				return r["sesiune"]
			if cheie not in self._sesiuni:
				self._sesiuni[cheie] = uuid.uuid4().hex
			return self._sesiuni[cheie]

	# -------------------------------------------------- directly or via server transcoding

	def redare(self, cheie):
		"""Playback decision, once per playback (kept until stop): {"method": DirectPlay/DirectStream/Transcode,
		"address", "session": PlaySessionId, "source": MediaSourceId}. On relay thread; requests to server do not hold position lock."""
		with self._lacatRedare:
			r = self._redari.get(cheie)
			if r is None:
				r = self._hotaraste(cheie)
				with self._lacat:
					self._redari[cheie] = r
			return r

	def _redareStiuta(self, cheie):
		"""Decision, if relay took it (waits for one in progress), without taking it: position does not start a transcoding."""
		with self._lacatRedare:
			return self._redari.get(cheie)

	def sursaRedata(self, cheie):
		"""The MediaSource that plays for this title (a title can have several files)."""
		r = self._redareStiuta(cheie)
		return r["sursa"] if r else cheie[1:]

	def pozeDerulare(self, cheie):
		"""The small pictures of the movie for the winding bar, when the server made them (Components/HdsDerularePoze.py)."""
		if not self._cheieBuna(cheie):
			return None
		from Components import HdsDerularePoze
		return HdsDerularePoze.pentruServer(self, cheie)

	def _static(self, iid, msid, sesiune):
		return "%s/Videos/%s/stream?%s" % (self.adresa, iid, self._q(static="true", MediaSourceId=msid, DeviceId=_dispozitiv(),
			PlaySessionId=sesiune))

	def _faraCheie(self, cale):
		"""TranscodingUrl of server (relative, with api_key) -> address on our server, without token (token goes in header). An
		address to another server is not followed: token has no business there."""
		from urllib.parse import urlsplit, parse_qsl, urlencode
		u = urlsplit(str(cale or "").strip())
		origine = "/".join(self.adresa.split("/")[:3])
		if u.scheme or u.netloc:
			if ("%s://%s" % (u.scheme, u.netloc)).lower() != origine.lower():
				return None
			baza = origine
		elif u.path.startswith("/"):
			baza = self.adresa
		else:
			return None
		q = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True) if k.lower() not in ("api_key", "apikey")]
		a = baza + u.path + ("?" + urlencode(q) if q else "")
		return I.fluxBun(a)

	def _playbackInfo(self, iid, fam, msid=None, sunet=None):
		"""`sunet`: the server number of the sound track wanted, for the file `msid` of the title."""
		u = self.s.get("uid", "")
		corp = {"DeviceProfile": profilDispozitiv(fam), "UserId": u, "MaxStreamingBitrate": DEBIT[fam], "IsPlayback": True,
			"AutoOpenLiveStream": False, "EnableDirectPlay": True, "EnableDirectStream": True, "EnableTranscoding": True,
			"AllowVideoStreamCopy": True, "AllowAudioStreamCopy": True, "DeviceId": _dispozitiv()}
		in_plus = {}
		if sunet is not None:
			in_plus = {"MediaSourceId": msid, "AudioStreamIndex": sunet}
			corp.update(in_plus)
		return self._json("POST", "/Items/%s/PlaybackInfo?%s" % (iid, self._q(UserId=u, MaxStreamingBitrate=DEBIT[fam],
			IsPlayback="true", AutoOpenLiveStream="false", **in_plus)), corp)

	# -------------------------------------------------- the sound tracks (JFA2112A, Components/HdsSunetServer.py)

	def sunetePlayer(self, cheie):
		"""{"sunete": the tracks of the title, "sunet": number of the one the server sends, "server": the server makes the stream}, or
		None before the decision. Quick: read on the main loop every second."""
		with self._lacat:
			s = self._sunete.get(cheie)
			return dict(s) if s else None

	def sunetPornit(self, cheie, numar):
		"""The player changed the track by itself, in the file."""
		with self._lacat:
			if cheie in self._sunete:
				self._sunete[cheie]["sunet"] = numar

	def alegeSunet(self, cheie, numar):
		"""The next time the player asks for this title the server gives it with the track `numar`; the work of before stops."""
		with self._lacat:
			s = self._sunete.get(cheie)
			if not s or not 0 <= numar < len(s["sunete"]):
				return False
			self._sunetAles[cheie] = numar
			s.update(sunet=numar, server=True)
			vechi = self._redari.pop(cheie, None)
			self._sesiuni.pop(cheie, None)
		if vechi is not None and vechi.get("metoda") == "Transcode":
			self._puneInCoada(cheie, None, "alt sunet", vechi)
		return True

	def _sunetDorit(self, cheie, sunete, implicit):
		"""Number of the track to start with: the one just asked by the user, the one chosen before for this title, the language
		preferred on this receiver, then the one the server would choose."""
		numar = self._sunetAles.get(cheie)
		if numar is not None and 0 <= numar < len(sunete):
			return numar
		if len(sunete) < 2:
			return implicit
		try:
			from Components import HdsPisteLimbi as P
			numar = P.alegeDinLista([HdsSunetServer.Pista(x) for x in sunete], implicit, self._cale(cheie))
		except Exception as e:
			print("[HdsVodServere] sunetul dupa limba: %s" % type(e).__name__)
			numar = None
		return numar if numar is not None else implicit

	@staticmethod
	def _sunetImplicit(ms):
		"""Number of the sound track the server chooses by itself."""
		sunete = HdsSunetServer.dinSursa(ms)
		index = ms.get("DefaultAudioStreamIndex")
		if not any(x["index"] == index for x in sunete):
			index = next((x.get("Index") for x in ms.get("MediaStreams") or [] if isinstance(x, dict) and x.get("Type") == "Audio" and
				x.get("IsDefault")), None)
		return next((i for i, x in enumerate(sunete) if x["index"] == index), 0)

	@staticmethod
	def _sunetulAdresei(adresa):
		from urllib.parse import urlsplit, parse_qsl
		v = next((v for k, v in parse_qsl(urlsplit(adresa).query) if k.lower() == "audiostreamindex"), "")
		return int(v) if v.isdigit() else None

	@staticmethod
	def _cuSunet(adresa, index):
		"""The address of a stream made by the server, for the sound track `index`."""
		from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
		u = urlsplit(adresa)
		q = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True) if k.lower() != "audiostreamindex"]
		return urlunsplit(u._replace(query=urlencode(q + [("AudioStreamIndex", str(index))])))

	def _tineSunetele(self, cheie, r, sunete, numar):
		with self._lacat:
			self._sunete[cheie] = {"sunete": sunete, "sunet": numar, "server": r["metoda"] == "Transcode"}
			for k in list(self._sunete)[:-MAX_FILME_SUB]:
				del self._sunete[k]
		return r

	def _master(self, iid, msid, sesiune, fam, img, sun, sunet=None):
		"""HLS address of transcoding made by us (server without PlaybackInfo): compatible image or sound is copied."""
		lat, ina = MARGINI[fam]
		in_plus = {"AudioStreamIndex": sunet} if sunet is not None else {}
		return "%s/Videos/%s/master.m3u8?%s" % (self.adresa, iid, self._q(MediaSourceId=msid, DeviceId=_dispozitiv(),
			PlaySessionId=sesiune, VideoCodec=VIDEO_TRANSCODARE, AudioCodec=AUDIO_TRANSCODARE, MaxStreamingBitrate=DEBIT[fam],
			VideoBitrate=DEBIT[fam] - DEBIT_SUNET, AudioBitrate=DEBIT_SUNET, TranscodingMaxAudioChannels=CANALE_TRANSCODARE,
			MaxWidth=lat, MaxHeight=ina, SegmentContainer="ts", MinSegments=1, BreakOnNonKeyFrames="True",
			AllowVideoStreamCopy="true" if img else "false", AllowAudioStreamCopy="true" if sun else "false", **in_plus))

	def _hotaraste(self, cheie):
		iid = cheie[1:]
		fam = familie()
		try:
			d = self._playbackInfo(iid, fam)
		except EroareServer as e:
			print("[HdsVodServere] PlaybackInfo: %s" % (e.cod,))
			d = None
		if isinstance(d, dict) and isinstance(d.get("MediaSources"), list) and d["MediaSources"]:
			surse = [m for m in d["MediaSources"] if isinstance(m, dict)]
			ms = next((m for m in surse if str(m.get("Id") or "") == iid), surse[0] if surse else {})
			msid = self.idSursa(ms, iid)
			sesiune = V._text(d.get("PlaySessionId"), 80)
			sesiune = sesiune if _ID_SURSA.match(sesiune) else uuid.uuid4().hex
			refuz = V._text(d.get("ErrorCode"), 40)
			sunete, implicit = HdsSunetServer.dinSursa(ms), self._sunetImplicit(ms)
			sunet = self._sunetDorit(cheie, sunete, implicit)
			tine = lambda r, n=sunet: self._tineSunetele(cheie, r, sunete, n)
			index = sunete[sunet]["index"] if len(sunete) > 1 else None
			direct = sunet == implicit or sunete[sunet]["codec"] in AUDIO_DIRECT.split(",")
			if sunet != implicit and not (ms.get("SupportsDirectPlay") and direct):
				# the server judged the track it would choose itself: asked once more, for the wanted one
				try:
					d2 = self._playbackInfo(iid, fam, msid, index)
				except EroareServer as e:
					print("[HdsVodServere] PlaybackInfo, alt sunet: %s" % (e.cod,))
					d2 = None
				ms2 = next((m for m in (d2.get("MediaSources") or []) if isinstance(m, dict) and self.idSursa(m, iid) == msid), None) if isinstance(d2, dict) else None
				if ms2 is not None:
					ms, refuz = ms2, V._text(d2.get("ErrorCode"), 40)
					s2 = V._text(d2.get("PlaySessionId"), 80)
					sesiune = s2 if _ID_SURSA.match(s2) else sesiune
			if ms.get("SupportsDirectPlay") and direct:
				return tine(self._cuRefuz({"metoda": "DirectPlay", "sursa": msid, "sesiune": sesiune,
					"adresa": self._static(iid, msid, sesiune)}, refuz))
			# otherwise server HLS list (it copies what it can: only container or only sound changed); DirectStream
			# at Emby means container changed by server, so static file only when no transcoding exists
			a = self._faraCheie(ms.get("TranscodingUrl")) if ms.get("TranscodingUrl") else None
			if a:
				if sunet != implicit:
					a = self._cuSunet(a, index)
				else:
					# the one the server really sends, when it is not the one announced as its choice
					trimis = self._sunetulAdresei(a)
					sunet = next((i for i, x in enumerate(sunete) if x["index"] == trimis), sunet)
				return tine({"metoda": "Transcode", "sursa": msid, "sesiune": sesiune, "adresa": a}, sunet)
			if ms.get("SupportsDirectStream") or ms.get("SupportsDirectPlay"):
				if not (potrivire(ms, fam)[2] and direct) and ms.get("SupportsTranscoding", True):
					# container without demuxer in image (MPG, VOB, WMV): tracks copied into an HLS list, without transformation; or a
					# wanted sound that this receiver cannot decode
					return tine({"metoda": "Transcode", "sursa": msid, "sesiune": sesiune, "adresa": self._master(iid, msid, sesiune, fam, True, direct, index)})
				return tine(self._cuRefuz({"metoda": "DirectStream", "sursa": msid, "sesiune": sesiune,
					"adresa": self._static(iid, msid, sesiune)}, refuz))
		if isinstance(d, dict) and d.get("ErrorCode"):
			# server refused (transcoding disabled for this user, bitrate): an address created by us would be refused the same way. The
			# movie is tried directly; if the tuner cannot play it, the remembered refusal changes the window (textRefuz)
			refuz = V._text(d.get("ErrorCode"), 40)
			print("[HdsVodServere] PlaybackInfo refuzat: %s" % refuz)
			s = uuid.uuid4().hex
			return {"metoda": "DirectPlay", "sursa": iid, "sesiune": s, "adresa": self._static(iid, iid, s), "refuz": refuz}
		# server without PlaybackInfo (or response without sources): same decision from movie tracks
		s = uuid.uuid4().hex
		try:
			it = self._item(iid)
			surse = [m for m in (it.get("MediaSources") or []) if isinstance(m, dict)] if isinstance(it, dict) else []
		except EroareServer:
			surse = []
		if surse:
			ms = next((m for m in surse if str(m.get("Id") or "") == iid), surse[0])
			msid = self.idSursa(ms, iid)
			img, sun, cont = potrivire(ms, fam)
			sunete = HdsSunetServer.dinSursa(ms)
			implicit = self._sunetImplicit(ms)
			sunet = self._sunetDorit(cheie, sunete, implicit)
			sun = sunete[sunet]["codec"] in AUDIO_DIRECT.split(",") if sunet != implicit else sun
			if not (img and sun and cont):
				return self._tineSunetele(cheie, {"metoda": "Transcode", "sursa": msid, "sesiune": s, "adresa": self._master(iid, msid, s, fam, img, sun,
					sunete[sunet]["index"] if len(sunete) > 1 else None)}, sunete, sunet)
			return self._tineSunetele(cheie, {"metoda": "DirectPlay", "sursa": msid, "sesiune": s, "adresa": self._static(iid, msid, s)}, sunete, sunet)
		return {"metoda": "DirectPlay", "sursa": iid, "sesiune": s, "adresa": self._static(iid, iid, s)}

	def _cuRefuz(self, r, refuz):
		"""Decision, with server refusal code (ErrorCode) when PlaybackInfo gave it next to its sources."""
		if refuz:
			print("[HdsVodServere] PlaybackInfo: %s, %s" % (refuz, r["metoda"]))
			r["refuz"] = refuz
		return r

	def textRefuz(self, cheie):
		"""(title, detail, technical) for movie window that doesn't work, when server is not allowed to transform it for this
		user (ErrorCode NotAllowed), otherwise None. Only decision already taken by relay; no request to server."""
		r = self._redareStiuta(cheie) if self._cheieBuna(cheie) else None
		if not r or r.get("refuz") != REFUZ_TRANSCODARE:
			return None
		# message box has three rows (HdsFilmRedare.Verdict.text): shortened username
		utilizator = V._text(self.s.get("utilizator"), 20) or "-"
		return (_t(T_TRANSCODARE_OPRITA) % NUME_FEL.get(self.fel, self.nume), _t(T_TRANSCODARE_BIFA) % utilizator,
			"ErrorCode %s (%s)" % (REFUZ_TRANSCODARE, BIFA_SERVER % utilizator))

	def redareInchisa(self, cheie):
		"""Player closed before announcing start (exit in first seconds): transcoding stops on server, without Stopped (a
		Stopped with position 0 would delete from server the place where movie continues)."""
		if not self._cheieBuna(cheie):
			return
		self._puneInCoada(cheie, None, "inchis")

	def _opresteTranscodarea(self, r):
		"""Server stops ffmpeg of this playback (DeviceId + PlaySessionId), so it doesn't remain loaded."""
		self._json("DELETE", "/Videos/ActiveEncodings?" + self._q(DeviceId=_dispozitiv(), PlaySessionId=r.get("sesiune", "")))

	def pozitieServer(self, cheie):
		return self._pozitii.get(cheie)

	def progres(self, cheie, pozitie, durata, fel):
		"""Position sent to server, on thread of this source (player does not wait for network)."""
		if not self._cheieBuna(cheie) or fel not in ("start", "progres", "oprit"):
			return
		if pozitie is not None:
			self._pozitii[cheie] = int(pozitie)
		self._puneInCoada(cheie, pozitie, fel)

	def _puneInCoada(self, cheie, pozitie, fel, redare=None):
		with self._lacat:
			self._coada.append((cheie, int(pozitie or 0), fel, redare))
			del self._coada[:-20]
			if self._fir is None:
				self._fir = threading.Thread(target=self._trimite, name="HdsVodServere")
				self._fir.daemon = True
				self._fir.start()

	def corpProgres(self, cheie, pozitie, fel, r=None):
		iid = cheie[1:]
		corp = {"ItemId": iid, "MediaSourceId": (r or {}).get("sursa") or iid, "PlaySessionId": self._sesiune(cheie),
			"PositionTicks": int(pozitie) * TICK, "CanSeek": True, "IsPaused": False, "IsMuted": False,
			"PlayMethod": (r or {}).get("metoda") or "DirectStream"}
		s = self.sunetePlayer(cheie)
		if s and s["sunete"]:
			corp["AudioStreamIndex"] = s["sunete"][s["sunet"]]["index"]
		if fel == "progres":
			corp["EventName"] = "TimeUpdate"
		return corp

	CAI_PROGRES = {"start": "/Sessions/Playing", "progres": "/Sessions/Playing/Progress", "oprit": "/Sessions/Playing/Stopped"}

	def _trimite(self):
		while True:
			with self._lacat:
				if not self._coada:
					self._fir = None
					return
				cheie, pozitie, fel, vechi = self._coada.pop(0)
			if vechi is not None:
				# the same title goes on with another sound track: only the work of before stops
				try:
					self._opresteTranscodarea(vechi)
				except Exception as e:
					print("[HdsVodServere] oprirea transcodarii: %s" % type(e).__name__)
				continue
			r = self._redareStiuta(cheie)
			if fel in self.CAI_PROGRES:
				try:
					self._json("POST", self.CAI_PROGRES[fel], self.corpProgres(cheie, pozitie, fel, r))
				except Exception as e:
					print("[HdsVodServere] pozitia (%s): %s" % (fel, type(e).__name__))
			if fel in ("oprit", "inchis"):
				if r is not None and r.get("metoda") == "Transcode":
					try:
						self._opresteTranscodarea(r)
					except Exception as e:
						print("[HdsVodServere] oprirea transcodarii: %s" % type(e).__name__)
				with self._lacatRedare:
					with self._lacat:
						self._sesiuni.pop(cheie, None)
						self._sunetAles.pop(cheie, None)
						if self._redari.get(cheie) is r:
							self._redari.pop(cheie, None)

	# -------------------------------------------------- server subtitles

	def _aduceSubtitrari(self, cheie):
		"""At the start of a title: the text subtitles kept next to it on the server, brought on their own thread. The movie does not
		wait for them, only the search next to the movie does (HdsSubtitrariFilm). -> {"cale": virtual movie path, "gata": Event,
		"nume": file -> name in lists, "interne": the text subtitles inside the movie}."""
		iid = cheie[1:]
		with self._lacat:
			p = self._subt.get(cheie)
			if p is not None and time.monotonic() - p.get("la", -9999) < 900 and (p["nume"] or not p["gata"].is_set()):
				return p		# brought a moment ago, for the page of the film (HdsFilmAvans.dePePagina)
			baza = re.sub(r"[^\w .\-]", "", self._nume.get(iid, ""), flags=re.U).strip()[:80] or iid
			p = {"cale": os.path.join(DOSAR_SUB, iid, baza + ".mkv"), "gata": threading.Event(), "nume": {}, "interne": [],
				"la": time.monotonic()}
			self._subt.pop(cheie, None)
			self._subt[cheie] = p
			vechi = list(self._subt)[:-MAX_FILME_SUB]
			for k in vechi:
				del self._subt[k]

		def lucru():
			import shutil
			try:
				for k in vechi:
					shutil.rmtree(os.path.join(DOSAR_SUB, k[1:]), ignore_errors=True)
				self._subtitrari(iid, p, self._item(iid))
			except Exception as e:
				print("[HdsVodServere] subtitrarile: %s" % type(e).__name__)
			finally:
				p["gata"].set()
		fir = threading.Thread(target=lucru, name="HdsVodSubtitrari")
		fir.daemon = True
		fir.start()
		return p

	def _subtitrari(self, iid, p, it):
		"""On its thread: external server subtitles, in preferred languages first, in /tmp."""
		surse = it.get("MediaSources") if isinstance(it.get("MediaSources"), list) else []
		sursa = surse[0] if surse and isinstance(surse[0], dict) else {}
		text = [x for x in sursa.get("MediaStreams") or [] if isinstance(x, dict) and x.get("Type") == "Subtitle"
			and str(x.get("Codec") or "srt").lower() in CODECURI_TEXT]
		if not text:
			return []
		msid = self.idSursa(sursa, iid)
		pref = [x.upper() for x in _limbiPreferate()]
		text.sort(key=lambda x: pref.index(_limba(x.get("Language"))[:3]) if _limba(x.get("Language"))[:3] in pref else 99)
		p["interne"] = [(x, msid) for x in text if not x.get("IsExternal")]
		externe = [x for x in text if x.get("IsExternal")]
		dosar, baza = os.path.split(os.path.splitext(p["cale"])[0])
		scrise = []
		for x in externe[:MAX_SUBTITRARI]:
			try:
				index = int(x.get("Index"))
			except (TypeError, ValueError):
				continue
			try:
				cod, date = self._cerere("GET", "%s/Videos/%s/%s/Subtitles/%d/Stream.srt" % (self.adresa, iid, msid, index),
					self.antete(), None)
			except EroareServer:
				continue
			if cod != 200 or not date or len(date) > 4 * 1024 * 1024:
				print("[HdsVodServere] subtitrarea %d: raspuns %s, %d octeti" % (index, cod, len(date or b"")))
				continue
			# the language and the marks go in the file name, where the search next to the movie reads them
			semne = [str(index)] + re.findall(r"^[a-z]{2,3}", V._text(x.get("Language"), 8).lower()) + (["forced"] if x.get("IsForced") else []) + \
				(["sdh"] if x.get("IsHearingImpaired") else [])
			try:
				os.makedirs(dosar, exist_ok=True)
				cale = os.path.join(dosar, "%s.%s.srt" % (baza, ".".join(semne)))
				with open(cale, "wb") as f:
					f.write(date)
				scrise.append(cale)
				p["nume"][cale] = _t(T_DE_PE_SERVER) + (" %d" % len(scrise) if len(scrise) > 1 else "")
			except (IOError, OSError):
				pass
		print("[HdsVodServere] %d subtitrari de pe server" % len(scrise))
		return scrise

	def _interne(self, cheie, p):
		"""The text subtitles inside the movie, for the list (HdsSubtitrariFilm.inregistreazaRetea, la_cerere). Only when the server
		transforms the movie: played directly, they are in the file and the player lists them itself. The server takes them out
		by reading the whole file, so only the chosen one is asked for."""
		r = self._redareStiuta(cheie)
		if not r or r.get("metoda") != "Transcode":
			return []
		dosar, baza = os.path.split(os.path.splitext(p["cale"])[0])
		rez = []
		for x, msid in p["interne"]:
			index = _numar(x.get("Index"))
			cale = os.path.join(dosar, "din-film", "%s.%d.srt" % (baza, index))

			def aduce(index=index, msid=msid, cale=cale):
				if os.path.isfile(cale):
					return True
				t = time.monotonic()
				cod, date = self._cerere("GET", "%s/Videos/%s/%s/Subtitles/%d/Stream.srt" % (self.adresa, cheie[1:], msid, index),
					self.antete(), None, TERMEN_EXTRAGERE_S)
				print("[HdsVodServere] subtitrarea din film %d: raspuns %s, %d octeti, %.0f s" % (index, cod, len(date or b""),
					time.monotonic() - t))
				if cod != 200 or not date:
					return False
				os.makedirs(os.path.dirname(cale), exist_ok=True)
				with open(cale, "wb") as f:
					f.write(date)
				return True
			rez.append({"cale": cale, "nume": _t(T_DIN_FILM) + (" %d" % (len(rez) + 1) if rez else ""), "limba": V._text(x.get("Language"), 8),
				"forced": x.get("IsForced"), "surzi": x.get("IsHearingImpaired"), "aduce": aduce})
		return rez

	def _legaSubtitrari(self, cheie, cale):
		p = self._aduceSubtitrari(cheie)
		try:
			from Components import HdsSubtitrariFilm
			# the number stands for the size of the file in the memory of choices: two episodes can have the same name
			HdsSubtitrariFilm.inregistreazaRetea(cale, p["cale"], zlib.crc32((self.id + cheie).encode("utf-8")), p["gata"], p["nume"],
				lambda: self._interne(cheie, p))
		except ImportError:
			pass


def textRefuz(cale):
	"""(title, detail, technical) when the movie from the relay path (/media/<source>/<key>) belongs to a server that is not allowed
	to transform it for the user (SursaServer.textRefuz), otherwise None. The path may have ":" written as %3a (service reference)."""
	m = _MEDIA.search(str(cale or "").replace("%3a", ":").replace("%3A", ":"))
	if not m:
		return None
	from Components import HdsIptvAdrese as A
	src = A.ALTE_SURSE.get(m.group(1))
	f = getattr(src, "textRefuz", None)
	return f(m.group(2)) if f is not None else None


def _limbiPreferate():
	"""Subtitle languages (receiver preferences, then menu language), 3-letter or 2-letter codes."""
	rez = []
	try:
		from Components.config import config
		for n in ("subtitle_autoselect1", "subtitle_autoselect2", "subtitle_autoselect3"):
			v = getattr(config.autolanguage, n, None)
			if v is not None and v.value and v.value != "---":
				rez.extend(x for x in str(v.value).split() if x)
		rez.append(config.osd.language.value.split("_")[0])
	except Exception:
		rez.append("ro")
	return rez


_obiecte = {}


def surse():
	"""Servers remembered, as sources (same object while data does not change: positions and sessions remain)."""
	rez = []
	for s in citeste():
		o = _obiecte.get(s["id"])
		if o is None or o.s.get("adresa") != s.get("adresa") or o.s.get("parola") != s.get("parola"):
			o = _obiecte[s["id"]] = SursaServer(s)
		rez.append(o)
		try:
			from Components import HdsIptvAdrese as A
			A.ALTE_SURSE[o.id] = o
		except ImportError:
			pass
	return rez
