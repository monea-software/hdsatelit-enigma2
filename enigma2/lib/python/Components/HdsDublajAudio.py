# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Sinteza și decodarea se execută numai pe fire de lucru."""
import base64
import http.client
import json
import re
import shutil
import socket
import struct
import subprocess
import threading
import time

PIPER = ("ro_RO-mihai-medium", "en_US-lessac-medium", "de_DE-thorsten-medium",
	"fr_FR-siwis-medium", "it_IT-paola-medium", "es_ES-davefx-medium")
PERECHI = ("ro-RO-AlinaNeural ro-RO-EmilNeural", "en-US-JennyNeural en-US-GuyNeural",
	"de-DE-KatjaNeural de-DE-ConradNeural", "fr-FR-DeniseNeural fr-FR-HenriNeural",
	"it-IT-ElsaNeural it-IT-DiegoNeural", "es-ES-ElviraNeural es-ES-AlvaroNeural",
	"hu-HU-NoemiNeural hu-HU-TamasNeural", "pl-PL-ZofiaNeural pl-PL-MarekNeural",
	"pt-PT-RaquelNeural pt-PT-DuarteNeural", "ru-RU-SvetlanaNeural ru-RU-DmitryNeural",
	"tr-TR-EmelNeural tr-TR-AhmetNeural", "nl-NL-ColetteNeural nl-NL-MaartenNeural",
	"cs-CZ-VlastaNeural cs-CZ-AntoninNeural", "uk-UA-PolinaNeural uk-UA-OstapNeural")
EDGE = tuple(" ".join(PERECHI).split())
# PRP2112A (21.12, .129 and the PC in the same minute: ro-RO-AlinaNeural 7 failures in 10 or 9-33 s, ro-RO-EmilNeural 1 in
# 9; Google without a key 0.2-0.35 s a sentence, its Romanian checked word by word): a Microsoft voice that has not
# answered after EDGE_ASTEAPTA_S gets help and the first answer is heard: Google in the same language, lower for a man's
# voice (tonAjutor).
# After EDGE_CADERI in a row a woman's voice rests EDGE_PAUZA_S (Google reads at once), then it is tried again by itself.
EDGE_ASTEAPTA_S = 1.2
EDGE_TOTAL_S = 9.0
EDGE_CADERI = 2
EDGE_PAUZA_S = 300.0
_edge_caderi = {}		# voice -> failures in a row
_edge_odihna = {}		# voice -> until when it is not asked
# languages for which Google answers with sound (checked 21.12.2026; not sl, mk, fa)
GOOGLE_GRATUIT = tuple("%s-%s-Google" % (c, c.upper()) for c in ("ro en de fr it es pt hu cs pl nl ru tr bg sr hr sk uk el sq sv "
	"no da fi et lv lt is ca ar he hi zh ja ko vi id th").split())
_google_zavor = threading.Lock()
VOCI = {"edge": EDGE, "azure": EDGE, "google_gratuit": GOOGLE_GRATUIT, "auto": ("auto",), "paul": ("ro-RO-Paul",), "piper": PIPER, "casa": PIPER,
	"gemini": ("Sulafat", "Charon", "Kore", "Puck", "Aoede", "Fenrir"),
	"openai": ("nova", "onyx", "shimmer", "echo", "marin", "cedar"),
	"elevenlabs": ("21m00Tcm4TlvDq8ikWAM", "pNInz6obpgDQGcFmaJgB"),
	"google": ("ro-RO-Standard-A", "en-US-Standard-C", "en-US-Standard-D",
		"de-DE-Standard-A", "de-DE-Standard-B", "fr-FR-Standard-A", "fr-FR-Standard-B")}
MAX = 4 * 1024 * 1024
_server = None
_piper_lock = threading.Lock()


_legaturi = threading.local()


def cere(host, metoda, cale, corp=None, antete=None, termen=8):
	"""PRP2112A: one request on the connection this thread keeps to `host` (a new TLS handshake costs 0.1-0.5 s on a
	receiver, before each cue) -> (response, data)"""
	pastrate = _legaturi.__dict__.setdefault("d", {})
	for _incercare in range(2):
		conn = pastrate.pop(host, None)
		noua = conn is None
		if noua:
			conn = http.client.HTTPSConnection(host, timeout=termen)
		elif conn.sock is not None:
			conn.sock.settimeout(termen)
		try:
			conn.request(metoda, cale, corp, antete or {})
			r = conn.getresponse()
			data = r.read(MAX + 1)
		except TimeoutError:
			conn.close()
			raise
		except (http.client.HTTPException, OSError):
			conn.close()
			if noua:
				raise
			continue		# the server had closed the kept one meanwhile
		if len(data) > MAX or r.will_close:
			conn.close()
		else:
			pastrate[host] = conn
		return r, data


def post(host, path, body, headers, port=None):
	if not isinstance(body, bytes):
		body = json.dumps(body).encode()
		headers["Content-Type"] = "application/json"
	if port:
		conn = http.client.HTTPConnection(host, port, timeout=8)
		try:
			conn.request("POST", path, body, headers)
			r = conn.getresponse()
			data = r.read(MAX + 1) if r.status == 200 else b""
		finally:
			conn.close()
	else:
		r, data = cere(host, "POST", path, body, headers)
	if r.status != 200:
		raise ValueError(r.status)
	if not 0 < len(data) <= MAX:
		raise ValueError("audio")
	return data


# PRP2112A (measured 21.12 13:09): the fast models at /stream answer in 0.27-0.35 s; the first one speaks Romanian at half
# the price of eleven_multilingual_v2. An account without it (HTTP 400, 404, 422) goes on with the next.
MODELE_ELEVEN = ("eleven_v4_turbo", "eleven_flash_v2_5", "eleven_multilingual_v2")
_eleven = [0]


def limbaCitita():
	try:
		from Components.HdsTraducereSubtitrari import limbaTinta
		return (limbaTinta() or "")[:2]
	except Exception:
		return ""


def elevenlabs(text, voice, key):
	if not re.fullmatch("[a-zA-Z0-9_-]+", voice):
		raise ValueError("voice")
	limba = limbaCitita()
	for i in range(_eleven[0], len(MODELE_ELEVEN)):
		corp = {"text": text, "model_id": MODELE_ELEVEN[i]}
		if limba and "multilingual" not in MODELE_ELEVEN[i]:
			corp["language_code"] = limba
		try:
			data = post("api.elevenlabs.io", "/v1/text-to-speech/%s/stream?output_format=mp3_24000_48" % voice, corp, {"xi-api-key": key})
		except ValueError as e:
			if e.args[0] not in (400, 404, 422) or i + 1 == len(MODELE_ELEVEN):
				raise
			continue
		_eleven[0] = i
		return data


def contEleven(key):
	"""the voices of the user's own account and the characters used this month -> {"voci": [(id, name, "f" / "m" / "")],
	"folosite", "limita", "reia"}"""
	antete = {"xi-api-key": key, "Accept": "application/json"}
	r, data = cere("api.elevenlabs.io", "GET", "/v1/voices", None, antete)
	if r.status != 200:
		raise ValueError(r.status)
	voci = []
	for v in json.loads(data).get("voices") or []:
		gen = ((v.get("labels") or {}).get("gender") or "").lower()
		if v.get("voice_id"):
			voci.append((v["voice_id"], (v.get("name") or v["voice_id"])[:60], "m" if gen == "male" else "f" if gen == "female" else ""))
	voci.sort(key=lambda v: ({"m": 0, "f": 1}.get(v[2], 2), v[1].casefold()))
	rez = {"voci": voci[:200]}
	r, data = cere("api.elevenlabs.io", "GET", "/v1/user/subscription", None, antete)
	if r.status == 200:
		j = json.loads(data)
		rez.update(folosite=j.get("character_count"), limita=j.get("character_limit"), reia=j.get("next_character_count_reset_unix"))
	return rez


def casa(text, voice):
	global _server
	from Components.HdsVorbireCasa import inCasa
	if not _server or time.monotonic() > _server[1]:
		_server = None
		with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
			sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
			sock.settimeout(0.7)
			sock.sendto(b"HDS-DUBLAJ/1?", ("255.255.255.255", 49726))
			end = time.monotonic() + 0.7
			while time.monotonic() < end:
				data, (ip, port) = sock.recvfrom(128)
				if inCasa(ip) and port == 49726 and data == b"HDS-DUBLAJ/1":
					_server = ip, time.monotonic() + 60
					break
	if not _server:
		raise ValueError("LAN")
	try:
		return post(_server[0], "/voce", {"text": text, "voice": voice}, {}, 49726)
	except Exception:
		_server = None
		raise


_ssml = []


def _limbaInSsml():
	"""edge_tts writes xml:lang='en-US' for every voice (mkssml); the language of the voice is put there instead"""
	if _ssml:
		return
	_ssml.append(True)
	try:
		from edge_tts import communicate
		vechi = communicate.mkssml

		def mkssml(tc, *rest, **cuvinte):
			text = vechi(tc, *rest, **cuvinte)
			m = re.search(r"\(([a-z]{2,3}-[A-Za-z-]+), |name=['\"]([a-z]{2,3}-[A-Z]{2})-", text)
			return text.replace("xml:lang='en-US'", "xml:lang='%s'" % (m.group(1) or m.group(2)), 1) if m else text
		communicate.mkssml = mkssml
	except (ImportError, AttributeError):
		pass


async def edge(text, voice):
	import edge_tts
	_limbaInSsml()
	audio = bytearray()
	async for part in edge_tts.Communicate(text, voice, connect_timeout=5, receive_timeout=6).stream():
		if part["type"] == "audio":
			audio.extend(part["data"])
			if len(audio) > MAX:
				raise ValueError("audio")
	return bytes(audio)


def _peBucati(text, maxim=190):
	"""the text in pieces of at most `maxim` letters, cut after a sentence end, a comma, else between words"""
	bucati, text = [], " ".join(text.split())
	while len(text) > maxim:
		capat = max(text.rfind(s, 0, maxim) for s in (". ", "? ", "! ")) + 1
		if capat < maxim // 3:
			capat = max(text.rfind(s, 0, maxim) for s in (", ", "; ", ": ")) + 1
		if capat < maxim // 3:
			capat = text.rfind(" ", 0, maxim)
		if capat <= 0:
			capat = maxim
		bucati.append(text[:capat].strip())
		text = text[capat:].strip()
	return bucati + ([text] if text else [])


def googleFaraCheie(text, voice, termen=3):
	"""PRP2112A: the free voice of Google Translate (one woman's voice for each language), mp3; no key, no published
	limit: one request after another, never many at once; anything but sound (403, 429, a page) is a failure and the
	caller goes on to another voice at once"""
	from urllib.parse import quote
	limba = {"he": "iw"}.get(voice[:2], voice[:2])
	audio = b""
	with _google_zavor:
		for bucata in _peBucati(text):
			r, data = cere("translate.google.com", "GET", "/translate_tts?ie=UTF-8&client=tw-ob&tl=%s&q=%s" % (limba, quote(bucata)),
				None, {"User-Agent": "Mozilla/5.0", "Accept": "audio/mpeg"}, termen)
			if r.status != 200:
				raise ValueError(r.status)
			if not data or not (r.getheader("Content-Type") or "audio").startswith("audio") or len(audio) + len(data) > MAX:
				raise ValueError("audio")
			audio += data
	return audio


async def _edgePrima(cereri, asteapta, total):
	"""(audio, name) of the first request that answers; the next one of `cereri` [(name, coroutine function)] starts
	after `asteapta` s without an answer, or at once after a failure"""
	import asyncio
	sarcini, ramase, eroare = {}, list(cereri), None
	sfarsit = time.monotonic() + total
	try:
		while True:
			if ramase:
				nume, cere = ramase.pop(0)
				sarcini[asyncio.ensure_future(cere())] = nume
			elif not sarcini:
				raise eroare or TimeoutError()
			ramas = sfarsit - time.monotonic()
			if ramas <= 0:
				raise eroare or TimeoutError()
			gata, _rest = await asyncio.wait(list(sarcini), timeout=min(asteapta, ramas) if ramase else ramas,
				return_when=asyncio.FIRST_COMPLETED)
			for s in gata:
				nume = sarcini.pop(s)
				if s.exception() is None and s.result():
					return s.result(), nume
				eroare = s.exception() or eroare
	finally:
		for s in sarcini:
			s.cancel()
		if sarcini:
			await asyncio.gather(*sarcini, return_exceptions=True)


_executor = [None]


def _ajutoare():
	if _executor[0] is None:
		from concurrent.futures import ThreadPoolExecutor
		_executor[0] = ThreadPoolExecutor(2, "HdsDublajAjutor")
	return _executor[0]


def edgeAudio(text, voice, cere=None, google=None, ceas=time.monotonic, asteapta=None, total=None):
	import asyncio
	cere, google = cere or edge, google or googleFaraCheie
	femeie = voice not in EDGE or EDGE.index(voice) % 2 == 0

	async def vocea():
		return await cere(text, voice)

	async def ajutor():
		# threads of our own: they keep their connection, and asyncio.run does not wait for the slower answer at its end
		return await asyncio.get_running_loop().run_in_executor(_ajutoare(), google, text, voice)
	odihna = _edge_odihna.get(voice, 0) > ceas()
	cereri = [("google", ajutor), (voice, vocea)] if odihna else [(voice, vocea), ("google", ajutor)]
	# a cue whose turn is far away waits for its own voice; one that is needed now gets help soon
	rabdare = getattr(_fir, "rabdare", None)
	if asteapta is None and rabdare is not None:
		asteapta = min(EDGE_TOTAL_S - 1.5, max(EDGE_ASTEAPTA_S, rabdare - 1.0))
	cine = None
	try:
		data, cine = asyncio.run(_edgePrima(cereri, asteapta or EDGE_ASTEAPTA_S, total or EDGE_TOTAL_S))
	finally:
		if not odihna and femeie:
			if cine == voice:
				_edge_caderi.pop(voice, None)
				_edge_odihna.pop(voice, None)
			else:
				n = _edge_caderi[voice] = _edge_caderi.get(voice, 0) + 1
				if n >= EDGE_CADERI:
					_edge_caderi[voice] = 0
					_edge_odihna[voice] = ceas() + EDGE_PAUZA_S
					print("[HdsDublaj] the voice %s did not answer in time %d times: Google reads for %d s" % (voice, n,
						EDGE_PAUZA_S))
	_fir.ajutor = cine == "google"
	return data


def piper(text, voice):
	if voice not in PIPER:
		raise ValueError("voice")
	from Components.HdsDublajPiper import sintetizeaza
	with _piper_lock:
		return sintetizeaza(text, voice)


def audio(motor, voice, text, key="", region=""):
	if motor == "piper":
		return piper(text, voice)
	if motor == "paul":
		return wav48(paul(text, 100, 100))
	if motor == "casa":
		return casa(text, voice)
	if motor == "edge":
		return edgeAudio(text, voice)
	if motor == "google_gratuit":
		return googleFaraCheie(text, voice)
	if not key:
		raise ValueError("key")
	if motor == "gemini":
		data = post("generativelanguage.googleapis.com", "/v1beta/models/gemini-3.8-flash-tts:generateContent",
			{"contents": [{"parts": [{"text": "Read aloud exactly:\n" + text}]}],
			"generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
				"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}, {"x-goog-api-key": key})
		return base64.b64decode(json.loads(data)["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
	if motor == "openai":
		return post("api.openai.com", "/v1/audio/speech", {"model": "gpt-4o-mini-tts",
			"input": text, "voice": voice}, {"Authorization": "Bearer " + key})
	if motor == "elevenlabs":
		return elevenlabs(text, voice, key)
	lang = "-".join(voice.split("-")[:2])
	if motor == "google":
		data = post("texttospeech.googleapis.com", "/v1/text:synthesize", {"input": {"text": text},
			"voice": {"languageCode": lang, "name": voice}, "audioConfig": {"audioEncoding": "MP3"}},
			{"x-goog-api-key": key})
		return base64.b64decode(json.loads(data)["audioContent"])
	if motor != "azure" or not re.fullmatch("[a-z0-9]+", region) or voice not in EDGE:
		raise ValueError("region")
	from html import escape
	xml = '<speak version="1.0" xml:lang="%s"><voice name="%s">%s</voice></speak>' % (lang, voice, escape(text))
	return post(region + ".tts.speech.microsoft.com", "/cognitiveservices/v1", xml.encode(),
		{"Ocp-Apim-Subscription-Key": key, "Content-Type": "application/ssml+xml",
		"X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3", "User-Agent": "HD-Satelit"})


def grabeste(raw, factor, volum=100):
	"""48 kHz mono s16le PCM played `factor` times faster (pitch kept, ffmpeg atempo) and at `volum` % loudness; local,
	no new synthesis. DUB1912A: faster when film cues pile up, so the voice catches up instead of cutting or skipping;
	the voice volume is the dubbing setting "Voice volume"."""
	filtre = []
	if factor > 1.0:
		filtre.append("atempo=%.2f" % min(2.0, factor))
	filtre += filtruVolum(volum)
	if not filtre or not raw:
		return raw
	fmt = ["-f", "s16le", "-ar", "48000", "-ac", "1"]
	out = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-threads", "1"] + fmt + ["-i", "pipe:0", "-af",
		",".join(filtre)] + fmt + ["pipe:1"], input=raw, stdout=subprocess.PIPE,
		stderr=subprocess.DEVNULL, timeout=6, check=True).stdout
	return out or raw


DECODARE_S = 12
# PRP2112A (Eduard 21.12 13:00, the Google voice "a bit shrill"): the voice lower by resampling, with the pace put back by
# atempo and the hiss it brings out taken down; in the same ffmpeg run that decodes the cue. "jos" and "mult" are the
# samples he liked (mostre-voci D and E).
TONURI = {"normal": 1.0, "jos": 0.86, "mult": 0.76}
_fir = threading.local()		# .ton: tone of the voice asked on this thread; .ajutor: Google read in place of a Microsoft voice


def rataSursei(data, motor=""):
	"""samples a second of the sound a voice service sent (mp3, wav, or the raw one of Gemini); 0 when not known"""
	if motor == "gemini":
		return 24000
	if data[:4] == b"RIFF" and len(data) > 28:
		return int.from_bytes(data[24:28], "little")
	i = 10 + (data[6] << 21 | data[7] << 14 | data[8] << 7 | data[9]) if data[:3] == b"ID3" and len(data) > 10 else 0
	for i in range(i, min(len(data) - 3, i + 4096)):
		if data[i] == 0xFF and data[i + 1] & 0xE6 == 0xE2 and data[i + 2] >> 2 & 3 != 3 and data[i + 2] >> 4 not in (0, 15) and data[i + 1] >> 3 & 3 != 1:
			return (44100, 48000, 32000)[data[i + 2] >> 2 & 3] >> {3: 0, 2: 1, 0: 2}[data[i + 1] >> 3 & 3]
	return 0


def filtruTon(ton, speed, rata=0):
	"""(filters before the loudness, filters after it) for the pace (percent) and the tone. At the rate of the source and
	with a short last resampler the lower tone costs 20 ms a cue on a loaded ZGEMMA H8.2H Plus (0.70 s against 0.68)."""
	f = TONURI.get(ton, 1.0)
	tempo = speed / 100.0 / f
	if f == 1.0:
		return (["atempo=%.2f" % tempo] if tempo != 1.0 else []), []
	inainte = [] if rata else ["aresample=48000"]
	return inainte + ["asetrate=%d" % round((rata or 48000) * f), "atempo=%.4f" % tempo, "treble=g=-4:f=4500"], ["aresample=48000:filter_size=8"]


def tonAjutor(voice):
	"""Google in place of a Microsoft voice: a man's voice stays as near to a man's as it can"""
	return "mult" if voice in EDGE and EDGE.index(voice) % 2 else "jos"
VOLUM = [100]		# loudness of the film cues, applied in the one ffmpeg run that decodes them (HdsDublaj.Motor.cere)


def filtruVolum(volum):
	if volum == 100:
		return []
	# louder, never clipped
	return ["volume=%.2f" % (max(0, volum) / 100.0)] + (["alimiter=limit=0.95:attack=5:release=50:level=disabled"] if volum > 100 else [])


def decodeaza(data, motor, speed, ton="normal", volum=100, termen=DECODARE_S, maxim=18, nice=0):
	"""the answer of a voice service -> 48 kHz mono s16le, at this pace (percent), tone and loudness, in one ffmpeg run"""
	inainte, dupa = filtruTon(ton, speed, rataSursei(data, motor))
	filtre = inainte + filtruVolum(volum) + dupa
	fmt = ["-f", "s16le", "-ar", "24000" if motor == "gemini" else "48000", "-ac", "1"] if motor in ("gemini", "pcm") else []
	# AVA2112A (.107, 21.12, load 18: 25 s of voice take 1.7 s of processor and 4-10 s to get it): a voice waited for by the film
	# goes a little before the background work of the receiver
	cmd = (["nice", "-n", str(nice)] if nice and shutil.which("nice") else []) + ["ffmpeg", "-v", "error", "-nostdin", "-threads", "1"] + fmt + ["-i", "pipe:0"] + (
		["-af", ",".join(filtre)] if filtre else []) + ["-t", str(maxim), "-ar", "48000", "-ac", "1", "-f", "s16le", "pipe:1"]
	try:
		raw = subprocess.run(cmd, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=termen, check=True).stdout
	except subprocess.TimeoutExpired:
		# PRP2112A (ZGEMMA H8.2H Plus, load 16: 3-6 s for each start of ffmpeg): the receiver is busy, the voice service is
		# not to blame and another one would be decoded as slowly
		raise ValueError("local")
	if not raw:
		raise ValueError("pcm")
	return raw


def paul(text, speed, volum):
	from Components import HdsDublajPaul
	return HdsDublajPaul.pcm(text, speed, volum)


def wav48(pcm):
	return struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + len(pcm), b"WAVE", b"fmt ", 16, 1, 1, 48000, 96000, 2, 16, b"data", len(pcm)) + pcm


def pcm(motor, voice, text, speed, key, region):
	_fir.ajutor = False
	inceput = time.monotonic()
	if motor == "paul" and getattr(_fir, "ton", "normal") == "normal":
		try:
			return paul(text, speed, VOLUM[0])		# already 48 kHz, at its pace and loudness: no ffmpeg
		finally:
			_fir.serviciu_s = time.monotonic() - inceput
	try:
		data = audio(motor, voice, text, key, region)
	finally:
		_fir.serviciu_s = time.monotonic() - inceput		# how long the service took, without the decoding
	return decodeaza(data, motor, speed, tonAjutor(voice) if _fir.ajutor else getattr(_fir, "ton", "normal"), VOLUM[0])
