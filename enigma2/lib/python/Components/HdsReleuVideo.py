# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsReleuVideo.py (0.8.0, YTL0): video page addresses placed in the channel list (YouTube, Twitch, Dailymotion) start
# directly. A 4097/5001/5002 channel whose address is a page (https://www.youtube.com/watch?v=..., youtu.be/...,
# youtube.com/live/..., twitch.tv/<channel>, dailymotion.com/video/..., dai.ly/...) or the relay form used by other images
# (http://127.0.0.1:8088/<page address>, same on :88, and YT-DLP://<address>) no longer gives a black screen: before
# playback, on the zap resolver thread (Navigation._pluginuriChannelZap, without a permanently running service), yt-dlp extracts
# the stream address and the player receives it.
#
# yt-dlp is not in the image (it is large): the python3-yt-dlp package comes from the external feed, with yt-dlp-ejs and quickjs
# for YouTube. When missing, the first channel of this type installs it once on its own thread, and the zap immediately says to try
# again in a minute. yt-dlp runs as a separate process (python3 -m yt_dlp -j), not in enigma2: its memory (~60 MB measured on
# SF8008) is freed afterwards, and upon a zap to another channel the process stops immediately. If the address cannot be extracted
# (page has no stream, broadcast is not started), a short message with the reason appears on the screen instead of a black screen.
#
# Format: a stream with audio and video that the receiver can play (H.264 first, then HLS, then 18 = 360p MP4); only if none
# exist, the H.264 image without audio. YTDLPWrapper requests "b/bv*+ba/bv*", which for YouTube movies without a format with
# audio and video gives only the image (AV1 2160p on SF8008: player does not start).

import re
import subprocess
import threading
import time

try:
	from urllib.parse import unquote
except ImportError:  # pragma: no cover
	from urllib import unquote

FORMAT = "b[vcodec^=avc1]/b[protocol^=m3u8]/18/b/bv*[vcodec^=avc1][height<=1080]"
PYTHON = "python3"      # yt-dlp process interpreter (PC tests show another)
TERMEN_S = 180          # how long address extraction can take (YouTube JS challenge on receiver processors)
PACHET_YTDLP = "python3-yt-dlp"

# recognized page addresses (without schema, after www./m.)
_SITURI = re.compile(
	r"^(?:www\.|m\.|music\.)?(?:"
	r"youtube\.com/(?:watch\?|live/|shorts/|embed/|channel/[^/]+/live|@[^/]+/live|c/[^/]+/live)"
	r"|youtu\.be/"
	r"|(?:www\.)?twitch\.tv/[A-Za-z0-9_]"
	r"|(?:www\.)?dailymotion\.com/(?:video|embed/video|live)/"
	r"|dai\.ly/"
	r")", re.I)
# local relays of other images: http://127.0.0.1:8088/<address>, :88, localhost; and YTDLPWrapper plugin prefix
_RELEU = re.compile(r"^https?://(?:127\.0\.0\.1|localhost)(?::(?:8088|88))/+(?:\?url=)?", re.I)
_PREFIXE = ("yt-dlp://", "ytdlp://")

# yt-dlp installation: only once, on its own thread (opkg can take minutes); while running, zap responds immediately with
# T_SE_INSTALEAZA; a failure is remembered for REINCERCARE_S, then it can be tried again (internet returned, opkg freed)
REINCERCARE_S = 60
_instalare = {"fir": None, "esuat_la": None}
_lacat = threading.Lock()


def N_(text):
	return text


T_LIPSA = N_("Canalul are nevoie de yt-dlp, care nu s-a putut instala din feed. Verifică internetul și încearcă din nou.")
T_SE_INSTALEAZA = N_("Pentru acest canal se instalează yt-dlp din feed, o singură dată. Încearcă din nou peste un minut.")
T_FARA_FLUX = N_("Pagina nu are un flux pe care să-l pot porni acum (transmisiunea poate fi oprită).")
T_EROARE = N_("Nu am putut porni linkul: %s")


def adresaPagina(cale):
	"""Video page address from a service path (encoded as in lamedb/bouquets: %3a for :), or None. Recognizes
	direct page address, other images' relay form (127.0.0.1:8088/<address>, :88) and YT-DLP:// prefix."""
	if not cale or not isinstance(cale, str):
		return None
	a = cale.strip()
	if "%3a" in a.lower():
		a = unquote(a)
	for _ in range(2):
		m = _RELEU.match(a)
		if m:
			a = unquote(a[m.end():])
		low = a.lower()
		for p in _PREFIXE:
			if low.startswith(p):
				a = a[len(p):]
				low = a.lower()
	if not re.match(r"^https?://", a, re.I):
		if _SITURI.match(a):
			a = "https://" + a
		else:
			return None
	rest = re.sub(r"^https?://", "", a, flags=re.I)
	return a if _SITURI.match(rest) else None


def esteLink(cale):
	return adresaPagina(cale) is not None or adresaStreamlink(cale) is not None


def adresaStreamlink(cale):
	"""Prefix in bouquets designates a page, not a player protocol."""
	if not isinstance(cale, str):
		return None
	a = unquote(cale.strip()) if "%3a" in cale.lower() else cale.strip()
	if not a.lower().startswith("streamlink://"):
		return None
	a = a[len("streamlink://"):]
	if not a.lower().startswith(("http://", "https://")):
		a = "https://" + a
	from urllib.parse import urlsplit
	try:
		return a if urlsplit(a).hostname and not any(ord(c) < 32 for c in a) else None
	except ValueError:
		return None


T_STREAMLINK = N_("Nu am găsit un flux pentru acest canal. Verifică sursa și pachetul Streamlink din Extensii, apoi încearcă din nou.")
T_REGIUNE = N_("Sursa nu oferă acest canal în țara în care te afli.")
T_ACCES = N_("Sursa a refuzat accesul la acest canal (HTTP %s).")
T_RETEA = N_("Legătura cu sursa canalului a eșuat sau a expirat.")


def motivResolver(text):
	"""Only known reasons for TV/web, no addresses or account data."""
	t = str(text or "").lower()[:4096]
	trad = globals().get("_", None)
	if trad is None:
		import builtins
		trad = getattr(builtins, "_", lambda x: x)
	for mesaj in (T_REGIUNE, T_RETEA, T_STREAMLINK):
		if text in (mesaj, trad(mesaj)):
			return trad(mesaj)
	if any(x in t for x in ("geographic", "geo-block", "geoblock", "not available in your country", "not available in your region", "not accessible from your location")):
		return trad(T_REGIUNE)
	m = re.search(r"\b(401|403|451)\b", t)
	if m:
		return trad(T_ACCES) % m[1]
	if any(x in t for x in ("connectionerror", "connection error", "timed out", "name resolution", "urlerror")):
		return trad(T_RETEA)
	return trad(T_STREAMLINK)

# The CLI cannot expose a MuxedHLSStream as one URL. Its public API retains the
# original master, which the receiver plays with both the audio and video tracks.
# STR0112A (AS344, LCI on SF8008 0.8.0): LCI CDN responds 403 to the player agent (master, lists, and segments) and 200 to
# the streamlink session agent. When the master responds without cookies, only with that agent, the player receives it with
# the agent after # (servicemp3 puts it on all HLS requests, like yt-dlp); otherwise, it remains the local master below
# (a local path cannot carry HTTP headers). The session agent also accompanies regular addresses.
STREAMLINK_MASTER = '''import sys,json,logging
from streamlink import Streamlink
class Motive(logging.Handler):
    message = ""
    def emit(self, record):
        if record.name.startswith("streamlink.plugins."):
            self.message = record.getMessage()[:4096]
h = Motive(logging.ERROR)
logger = logging.getLogger("streamlink")
logger.addHandler(h)
def agent(s):
    try: a = s.http.headers.get("User-Agent")
    except Exception: return None
    return a if isinstance(a, str) and 0 < len(a) <= 512 and all(32 <= ord(c) < 127 and c not in "#&%" for c in a) else None
def direct(uri, a):
    # the player sends only the agent, no cookies: the master must answer like that
    if not (uri and a): return False
    try:
        import requests
        r = requests.get(uri, headers={"User-Agent": a}, timeout=8)
        try: return r.status_code == 200 and r.text.lstrip("\\ufeff").startswith("#EXTM3U")
        finally: r.close()
    except Exception: return False
def resolve():
    s = Streamlink()
    s.set_option("http-timeout", 12)
    v = s.streams(sys.argv[1]).get("best")
    if v is None: return {"error":h.message or "no-stream"}
    a = agent(s)
    parti = [x.to_url() for x in getattr(v, "substreams", ())]
    if not parti:
        direct_url = v.to_url()
        master = getattr(v, "multivariant", None)
        ales = next((x for x in getattr(master, "playlists", ()) if x.uri == direct_url), None)
        audio = [x for x in getattr(ales, "media", ()) if str(x.type).upper() == "AUDIO" and x.uri]
        if audio:
            pista = next((x for x in audio if x.default), audio[0])
            parti = [direct_url, pista.uri]
    master = getattr(getattr(v, "multivariant", None), "uri", None)
    if parti and direct(master, a):
        return {"url":master,"agent":a}
    u = v.to_url() if not parti else master
    return {"url":u,"substreams":parti,"agent":a}
try:
    try: result = resolve()
    except Exception as e: result = {"error":h.message or str(e)[:4096]}
finally:
    logger.removeHandler(h)
print(json.dumps(result))
'''



# The CLI cannot expose a MuxedHLSStream as one URL. Its public API retains the
# original master, which the receiver plays with both the audio and video tracks.


def _masterLocal(pagina, parti, variante=None):
	"""A local HLS master with direct broadcaster URLs, no relay and no fixed token in the bouquet."""
	import hashlib
	import os
	import tempfile
	from urllib.parse import urlsplit
	if (not variante and len(parti) != 2) or not all(isinstance(u, str) and u.startswith(("http://", "https://"))
		and urlsplit(u).hostname and not any(c in u for c in ('"', '\r', '\n')) for u in parti):
		return None
	dosar = os.path.join(tempfile.gettempdir(), "hds-online-tv")
	os.makedirs(dosar, exist_ok=True)
	cale = os.path.join(dosar, hashlib.sha256(pagina.encode()).hexdigest()[:20] + ".m3u8")
	if variante:
		text = "#EXTM3U\n" + "".join("%s\n%s\n" % pair for pair in variante)
	else:
		text = '#EXTM3U\n#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="audio",NAME="Audio",DEFAULT=YES,AUTOSELECT=YES,URI="%s"\n#EXT-X-STREAM-INF:BANDWIDTH=6000000,AUDIO="audio"\n%s\n' % (parti[1], parti[0])
	with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=dosar, delete=False) as f:
		f.write(text)
		tmp = f.name
	os.replace(tmp, cale)
	return cale


def cuAgent(url, agent):
	"""Address for player with streamlink session agent after # (servicemp3 sends it to master, lists, and segments). Without
	agent, with # already in the address or with an agent that would break the format (# & % or control signs): address as is."""
	if (isinstance(agent, str) and 0 < len(agent) <= 512 and "#" not in url
			and all(32 <= ord(c) < 127 and c not in "#&%" for c in agent)):
		return "%s#User-Agent=%s" % (url, agent)
	return url


def adresaFluxStreamlink(pagina, anulat=None, termen=30):
	"""Separate process, with timeout and cancellation on zap. Private output does not enter the log."""
	inceput = time.monotonic()
	comenzi = ([PYTHON, "-c", STREAMLINK_MASTER, pagina],
		[PYTHON, "-m", "streamlink", "--stream-url", "--loglevel", "none", pagina, "best"])
	for cmd in comenzi:
		p = None
		try:
			p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
			while True:
				if (anulat is not None and anulat()) or time.monotonic() - inceput >= termen:
					return None, T_STREAMLINK
				try:
					iesire, _erori = p.communicate(timeout=0.25)
					break
				except subprocess.TimeoutExpired:
					pass
			if p.returncode == 0 and len(iesire) <= 65536:
				url = iesire.decode("utf-8", "replace").strip()
				agent = None
				if url.startswith("{"):
					import json
					info = json.loads(url)
					if info.get("error"):
						return None, motivResolver(info["error"])
					agent = info.get("agent")
					parti = info.get("substreams", [])
					if len(parti) == 2:
						local = _masterLocal(pagina, parti)
						if local: return local, None
						continue
					url = info.get("url") or ""
				from urllib.parse import urlsplit
				if url.startswith(("http://", "https://")) and urlsplit(url).hostname and not any(ord(c) < 32 for c in url):
					return cuAgent(url, agent), None
		except (OSError, ValueError):
			pass
		finally:
			if p is not None and p.poll() is None:
				p.kill()
				p.communicate()
	return None, T_STREAMLINK


def _instaleaza(porneste):
	"""On installation thread: opkg install python3-yt-dlp (with opkg update and a second attempt if the first fails)."""
	print("[HdsReleuVideo] yt-dlp lipseste: il instalez din feed (%s)" % PACHET_YTDLP)
	try:
		from Components.HdsPachete import cu_lista

		def instaleaza():         # COR2412A
			return cu_lista(["opkg", "install", PACHET_YTDLP], lambda a: porneste(a, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)).returncode == 0
		ok = instaleaza()
		if not ok:
			porneste(["opkg"] + _argumenteUpdate(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
			ok = instaleaza()
	except Exception as e:
		print("[HdsReleuVideo] instalarea yt-dlp: %s" % e)
		ok = False
	with _lacat:
		_instalare["fir"] = None
		_instalare["esuat_la"] = None if ok else time.time()
	print("[HdsReleuVideo] instalarea yt-dlp: %s" % ("gata" if ok else "nu a mers"))


def _areYtDlp():
	try:
		from importlib.util import find_spec
		import importlib
		importlib.invalidate_caches()
		return find_spec("yt_dlp") is not None
	except (ImportError, ValueError):
		return False


def _yt_dlp(instaleaza=True, porneste=subprocess.run, asteapta=False):
	"""(True, None) when yt-dlp is installed, otherwise (None, text for user). If missing, starts installation once on its thread
	and responds immediately (T_SE_INSTALEAZA); asteapta=True waits for the thread (tests)."""
	if _areYtDlp():
		return True, None
	if not instaleaza:
		return None, T_LIPSA
	with _lacat:
		fir = _instalare["fir"]
		esuat = _instalare["esuat_la"]
		if fir is None:
			if esuat is not None and time.time() - esuat < REINCERCARE_S:
				return None, T_LIPSA
			fir = threading.Thread(target=_instaleaza, args=(porneste,), name="HdsReleuVideoOpkg", daemon=True)
			_instalare["fir"] = fir
			fir.start()
	if not asteapta:
		return None, T_SE_INSTALEAZA
	fir.join()
	return (True, None) if _areYtDlp() else (None, T_LIPSA)


def extrageProces(pagina, anulat=None, termen=TERMEN_S):
	"""yt-dlp information (dict) from a separate process: python3 -m yt_dlp -j. anulat(): True stops the process (another channel
	selected). Throws RuntimeError with the last error line of yt-dlp."""
	import json
	import shutil
	js = []
	for executabil, runtime in (("qjs", "quickjs"), ("quickjs", "quickjs"), ("node", "node"), ("deno", "deno")):
		if shutil.which(executabil):
			js = ["--js-runtimes", runtime]
			break
	p = subprocess.Popen([PYTHON, "-m", "yt_dlp", "-j", "--ignore-config", "--no-warnings", "--no-playlist", "--no-color"] + js + ["-f", FORMAT,
		pagina], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
	inceput = time.time()
	try:
		while True:
			try:
				iesire, erori = p.communicate(timeout=1)
				break
			except subprocess.TimeoutExpired:
				if (anulat is not None and anulat()) or time.time() - inceput > termen:
					p.kill()
					p.communicate()
					raise RuntimeError("oprit" if anulat is not None and anulat() else "timp depasit")
	finally:
		if p.poll() is None:
			p.kill()
	if p.returncode != 0:
		linii = [l for l in erori.decode("utf-8", "replace").splitlines() if l.strip()]
		raise RuntimeError(linii[-1] if linii else "cod %d" % p.returncode)
	linii = [l for l in iesire.decode("utf-8", "replace").splitlines() if l.startswith("{")]
	return json.loads(linii[-1]) if linii else None


def adresaFlux(pagina, extrage=None, anulat=None):
	"""(stream address, None) or (None, text for user). extrage(page) -> dict can be provided (PC tests); otherwise
	yt-dlp process (extrageProces)."""
	if extrage is None:
		gata, eroare = _yt_dlp()
		if not gata:
			return None, eroare
		extrage = lambda pg: extrageProces(pg, anulat)
	try:
		info = extrage(pagina)
	except Exception as e:
		text = str(e).replace("\n", " ").strip()
		text = re.sub(r"\x1b\[[0-9;]*m", "", text)
		return None, (T_EROARE, text[:200] or e.__class__.__name__)
	if not isinstance(info, dict):
		return None, T_FARA_FLUX
	if info.get("_type") == "playlist" and info.get("entries"):
		info = next((x for x in info["entries"] if isinstance(x, dict)), info)
	url = info.get("url")
	antete = info.get("http_headers") or {}
	if not url:
		cerute = info.get("requested_formats") or []
		if cerute and isinstance(cerute[0], dict):
			url = cerute[0].get("url")
			antete = cerute[0].get("http_headers") or antete
	if info.get("acodec") == "none" or not url:
		# without audio+video stream (today's YouTube movies): main HLS list of the page, which also has the audio (player
		# chooses the variant itself); otherwise, video without audio remains
		for f in info.get("formats") or []:
			if isinstance(f, dict) and str(f.get("protocol", "")).startswith("m3u8") and f.get("manifest_url"):
				url = f["manifest_url"]
				antete = f.get("http_headers") or antete
				break
	if not url or not isinstance(url, str):
		return None, T_FARA_FLUX
	agent = antete.get("User-Agent") if isinstance(antete, dict) else None
	if agent and "#" not in url:
		# GStreamer (servicemp3) takes the User-Agent header after # from the address, like other IPTV channels
		url = "%s#User-Agent=%s" % (url, agent)
	return url, None


# Only one speculative worker. The actual zap takes ownership of an
# extraction already in progress, including its cancellation callback.
_cache = {}
_lucru = {}
_lacat_live = threading.Lock()
_selectie = None
_fir_selectie = None


def _youtubeLive(pagina, anulat):
	"""Resolve the current live ID, including after a broadcast rotates."""
	if not re.fullmatch(r"https?://(?:www\.|m\.)?youtube\.com/(?:channel/[\w-]+|@[\w.-]+)/live/?(?:\?[^#]*)?", pagina, re.I):
		return None
	from Components import HdsYouTube as Y
	def cere(url, date=None, antete=None):
		if anulat():
			raise OSError("oprit")
		return Y.http_implicit(url, date, antete, termen=4)
	yt = Y.YouTube(http=cere)
	endpoint = yt._cere("navigation/resolve_url", yt.tabel["date"], {"url": pagina}).get("endpoint") or {}
	vid = (endpoint.get("watchEndpoint") or {}).get("videoId")
	if not vid or not re.fullmatch(r"[\w-]{11}", vid):
		return None
	client = next(c for c in Y.clienti_redare(yt.tabel) if c.get("live") and not c.get("vizitator"))
	j = yt._player(client, vid)
	detalii = j.get("videoDetails") or {}
	master = (j.get("streamingData") or {}).get("hlsManifestUrl")
	if not master or not detalii.get("isLive") or detalii.get("videoId") != vid:
		return None
	cod, corp = cere(master, None, {"User-Agent": client.get("ua", "")})
	if cod == 200:
		return _variante(corp.decode("utf-8", "replace"))


def _variante(text):
	"""Start with a small muxed AVC/AAC stream. Keep higher rates available to the adaptive demuxer."""
	linii = text.splitlines()
	optiuni = []
	for tag, url in zip(linii, linii[1:]):
		if not tag.startswith("#EXT-X-STREAM-INF:") or "AUDIO=" in tag or not url.startswith("https://"):
			continue
		if not ("avc1" in tag and "mp4a" in tag):
			continue
		m = re.search(r"RESOLUTION=\d+x(\d+)", tag)
		if not m or int(m[1]) > 1080:
			continue
		# The local master does not contain the remote WebVTT group.
		tag = re.sub(r',SUBTITLES="[^"]*"', "", tag)
		optiuni.append((int(m[1]), tag, url))
	optiuni.sort(key=lambda x: (x[0] > 480, abs(x[0]-480)))
	return tuple((tag, url) for h, tag, url in optiuni)


def _pentruPlayer(pagina, rezultat):
	if isinstance(rezultat, tuple):
		return _masterLocal(pagina, [u for tag, u in rezultat], rezultat)
	return rezultat


def _termen(url):
	rest = 120
	for val in re.findall(r"(?:[?&/])(?:expire|expires|exp)[=/](\d{10})(?=[/&#?]|$)", url, re.I):
		rest = min(rest, int(val) - time.time() - 20)
	return time.monotonic() + rest


def _rezolva(cheie, anulat, anticipat=False):
	streamlink, pagina = cheie
	with _lacat_live:
		gata = _cache.get(cheie)
		if gata and gata[0] > time.monotonic():
			import os
			if not isinstance(gata[1], str) or not gata[1].startswith("/") or os.path.isfile(gata[1]):
				return gata[1], None
		eveniment = _lucru.get(cheie)
		if not eveniment:
			_lucru[cheie] = eveniment = threading.Event()
			primul = True
		else:
			primul = False
			if not anticipat:
				eveniment.preluat = anulat
	if not primul:
		if anticipat:
			return None, None
		while not eveniment.wait(.1):
			if anulat():
				return None, None
		if eveniment.rezultat[0] or anulat():
			return eveniment.rezultat
		# Selection was cancelled just before OK. Retry with the foreground request.
		if not eveniment.anticipat:
			return eveniment.rezultat
		return _rezolva(cheie, anulat)

	def oprit():
		return getattr(eveniment, "preluat", anulat)()

	url = eroare = None
	try:
		if not streamlink:
			try:
				url = _youtubeLive(pagina, oprit)
			except Exception:
				pass  # fall back to the normal extractor
		if not url and not oprit():
			if streamlink:
				url, eroare = adresaFluxStreamlink(pagina, anulat=oprit)
			elif not anticipat or _areYtDlp():
				url, eroare = adresaFlux(pagina, anulat=oprit)
		if url:
			termen = min(_termen(u) for tag, u in url) if isinstance(url, tuple) else _termen(url)
			with _lacat_live:
				_cache.pop(cheie, None)
				if len(_cache) >= 16:
					del _cache[next(iter(_cache))]
				_cache[cheie] = termen, url
		return url, eroare
	finally:
		with _lacat_live:
			eveniment.rezultat = (url, eroare)
			eveniment.anticipat = anticipat
			_lucru.pop(cheie, None)
			eveniment.set()


def _pregateste():
	global _fir_selectie
	while True:
		with _lacat_live:
			cheie = _selectie
			if not cheie:
				_fir_selectie = None
				return
		try:
			_rezolva(cheie, lambda: _selectie != cheie, True)
		except Exception:
			pass
		with _lacat_live:
			if cheie == _selectie:
				_fir_selectie = None
				return


def invalideaza(cale):
	streamlink = adresaStreamlink(cale)
	pagina = streamlink or adresaPagina(cale)
	if pagina:
		with _lacat_live:
			_cache.pop((bool(streamlink), pagina), None)


def selecteaza(cale):
	global _selectie, _fir_selectie
	streamlink = adresaStreamlink(cale)
	pagina = streamlink or adresaPagina(cale)
	with _lacat_live:
		_selectie = (bool(streamlink), pagina) if pagina else None
		if _selectie and not _fir_selectie and _selectie not in _lucru:
			_fir_selectie = threading.Thread(target=_pregateste, name="HdsLive", daemon=True)
			_fir_selectie.start()


def _mesaj(text):
	"""Message for the user on the receiver, from the main thread."""
	try:
		from twisted.internet import reactor

		def arata():
			try:
				from Tools import Notifications
				from Screens.MessageBox import MessageBox
				Notifications.AddPopup(text, MessageBox.TYPE_ERROR, 8, "HdsReleuVideo")
			except Exception as e:
				print("[HdsReleuVideo] mesaj: %s" % e)
		reactor.callFromThread(arata)
	except Exception as e:
		print("[HdsReleuVideo] mesaj: %s" % e)


def zap(session=None, service=None, **kwargs):
	"""Image zap resolver (same form as WHERE_CHANNEL_ZAP): (stream address, error) or (None, None) when the
	service is not a video page. Runs on the resolver thread."""
	try:
		cale = service.getPath() if service is not None else ""
	except Exception:
		return None, None
	streamlink = adresaStreamlink(cale)
	pagina = streamlink or adresaPagina(cale)
	if pagina is None:
		return None, None
	print("[HdsReleuVideo] pagina video in lista de canale: scot fluxul")

	def anulat():
		try:
			service.getPath()      # request cancelled (another channel selected in the meantime) throws here
			return False
		except Exception:
			return True
	inceput = time.time()
	try:
		if session is None:
			# Headless probes request a fresh result and keep the original diagnostics.
			rezultat, eroare = (adresaFluxStreamlink(pagina, anulat=anulat) if streamlink
				else adresaFlux(pagina, anulat=anulat))
		else:
			rezultat, eroare = _rezolva((bool(streamlink), pagina), anulat)
		url = _pentruPlayer(pagina, rezultat) if rezultat and not anulat() else None
	except Exception:
		url, eroare = None, T_FARA_FLUX
	print("[HdsReleuVideo] %s dupa %.1f s" % ("flux gasit" if url else "fara flux", time.time() - inceput))
	if url:
		return url, None
	try:
		_t = _          # enigma2 translation (builtins)
	except NameError:
		_t = lambda s: s
	if isinstance(eroare, tuple):
		text = _t(eroare[0]) % eroare[1]
	else:
		text = _t(eroare or T_FARA_FLUX)
	if anulat():
		return None, text      # another channel selected in the meantime: no message for the old channel
	_mesaj(text if session is None else _t(N_("Redarea nu a pornit.")))
	return None, text


def _argumenteUpdate(rad="/"):
	"""OPK1 (0.8.0): ['update'], or ['-f', <conf>, 'update'] when a dead foreign source is skipped (HdsSurseOpkg)"""
	try:
		try:
			from Components import HdsSurseOpkg
		except ImportError:
			import HdsSurseOpkg
		return HdsSurseOpkg.argumente_update(rad)
	except Exception as e:
		print("[HdsSurseOpkg] %r" % (e,))
		return ["update"]
