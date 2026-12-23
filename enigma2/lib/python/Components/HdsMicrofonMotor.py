# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Un singur motor ales explicit. Configurația este un instantaneu făcut pe firul UI."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import threading
import time

from Components.HdsMicrofonAudio import proces

MODELE = {
	"tiny": "818710568da3ca15689e31a743197b520007872ff9576237bda97bd1b469c3d7",
	"base": "422f1ae452ade6f30a004d7e5c6a43195e4433bc370bf23fac9cc591f01a8898",
}
WIN = "b1514ebc099765e39fa37eb780b92a140a94c86bb0b3b3d98226b38825979732"
_ZAVOR = threading.Lock()
_proc = threading.Lock()


def adu(url, cale, amprenta, stop):
	import tempfile
	import urllib.request
	hash_ = hashlib.sha256()
	cale.parent.mkdir(exist_ok=True, parents=True)
	with tempfile.NamedTemporaryFile(dir=cale.parent, delete=False) as f:
		tmp = Path(f.name)
	try:
		with urllib.request.urlopen(url, timeout=30) as r, tmp.open("wb") as f:
			while not stop.is_set():
				b = r.read(131072)
				if not b:
					break
				hash_.update(b)
				f.write(b)
				if f.tell() > 70000000:
					raise ValueError("model")
		if stop.is_set() or hash_.hexdigest() != amprenta:
			raise ValueError("model")
		tmp.replace(cale)
	finally:
		if tmp.exists():
			tmp.unlink()


def cai(model):
	from Components.HdsResursePC import caleProgram
	nume = "ggml-%s-q5_1.bin" % model
	exe = "whisper-cli.exe" if os.name == "nt" else "whisper-cli"
	cache = Path.home() / ".hdsatelit" / "vorbire"
	app = Path(caleProgram())
	dirs = (app, app / "bin", Path("/usr/bin"), Path("/usr/share/hds-vorbire"), cache)
	program = next((str(d / exe) for d in dirs if (d / exe).is_file()), None) or shutil.which(exe)
	fisier = next((d / nume for d in dirs if (d / nume).is_file()), cache / nume)
	return program, fisier, cache


def instaleazaLinux(cache, stop):
	"""Pentru programul Linux fără CLI inclus, folosește uneltele locale de construcție."""
	import tempfile
	import tarfile
	if not shutil.which("cmake") or not shutil.which("c++"):
		raise ValueError("model")
	with tempfile.TemporaryDirectory() as d:
		root = Path(d)
		tgz, build = root / "whisper.tar.gz", root / "build"
		adu("https://codeload.github.com/ggml-org/whisper.cpp/tar.gz/refs/tags/v1.8.2", tgz,
			"bcee25589bb8052d9e155369f6759a05729a2022d2a8085c1aa4345108523077", stop)
		with tarfile.open(tgz) as f:
			f.extractall(root, filter="data")
		proces(["cmake", "-S", str(root / "whisper.cpp-1.8.2"), "-B", str(build),
			"-DCMAKE_BUILD_TYPE=Release", "-DBUILD_SHARED_LIBS=OFF", "-DWHISPER_BUILD_TESTS=OFF",
			"-DWHISPER_BUILD_SERVER=OFF"], stop, 120)
		proces(["cmake", "--build", str(build), "--target", "whisper-cli", "-j2"], stop, 1200)
		cache.mkdir(exist_ok=True, parents=True)
		shutil.copy2(build / "bin" / "whisper-cli", cache / "whisper-cli.tmp")
		(cache / "whisper-cli.tmp").replace(cache / "whisper-cli")


def pregateste(model, stop):
	"""O singură dată la activare. Recunoașterea propriu-zisă nu descarcă nimic."""
	from Components.HdsResursePC import pePC
	with _ZAVOR:
		program, fisier, cache = cai(model)
		if stop.is_set() or (program and fisier.is_file()):
			return
		if not pePC() or os.path.isfile("/etc/hdsatelit-os"):
			from Components.HdsVorbireLocala import potrivire
			if not potrivire():
				from Components.HdsLimbaRestaurare import _instaleaza
				_instaleaza("/", ["hds-whisper", "hds-whisper-model-" + model])
			return
		if not program and os.name == "nt":
			import zipfile
			arhiva = cache / "motor.zip"
			adu("https://github.com/ggml-org/whisper.cpp/releases/download/v1.8.2/whisper-bin-x64.zip",
				arhiva, WIN, stop)
			try:
				with zipfile.ZipFile(arhiva) as z:
					for nume in ("ggml-base.dll", "ggml-cpu.dll", "ggml.dll", "whisper.dll", "whisper-cli.exe"):
						(cache / nume).write_bytes(z.read("Release/" + nume))
			finally:
				arhiva.unlink()
		if not program and os.name != "nt":
			instaleazaLinux(cache, stop)
		if not fisier.is_file() and not stop.is_set():
			adu("https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/"
				+ fisier.name, fisier, MODELE[model], stop)


def local(wav, limba, model, stop):
	if model not in MODELE or not re.fullmatch("[a-z]{2}", limba):
		raise ValueError("model")
	program, fisier, _cache = cai(model)
	if not program or not fisier.is_file():
		raise ValueError("model")
	with _proc:
		# -of diferit de "-" păstrează afișarea segmentelor la citirea de pe stdin.
		args = [program, "-m", str(fisier), "-l", limba, "-t", "2", "-nt", "-np",
			"-of", "microfon", "-f", "-"]
		if os.name != "nt" and shutil.which("nice"):
			args[:0] = ["nice", "-n", "12"]
		return proces(args, stop, 40, wav).decode("utf-8").strip()


def casa(wav, limba, stop):
	from Components import HdsVorbireCasa as V
	for server in V.descopera(stop):
		if stop.is_set():
			break
		try:
			info = V._cerere(server, "GET", termen=.6)
		except (OSError, ValueError):
			continue
		if info.get("protocol") == 1 and limba in info.get("languages", []) and not stop.is_set():
			r = V._cerere(server, "POST", wav, limba, termen=45)
			if r.get("language") == limba and isinstance(r.get("text"), str):
				return r["text"]
			break
	raise ValueError("casa")


def cerere(serv, cheie, regiune, limba, wav, model=None):
	import uuid
	antete = {"Content-Type": "application/json"}
	if serv == "azure":
		if not re.fullmatch("[a-z0-9]{2,40}", regiune):
			raise ValueError("regiune")
		url = "https://%s.stt.speech.microsoft.com/speech/recognition/conversation/cognitiveservices/v1?language=%s"
		return url % (regiune, limba), {"Ocp-Apim-Subscription-Key": cheie,
			"Content-Type": "audio/wav; codecs=audio/pcm; samplerate=16000"}, wav
	if serv == "openai":
		b = uuid.uuid4().hex
		corp = ('--%s\r\nContent-Disposition: form-data; name="model"\r\n\r\nwhisper-1\r\n'
			'--%s\r\nContent-Disposition: form-data; name="language"\r\n\r\n%s\r\n'
			'--%s\r\nContent-Disposition: form-data; name="file"; filename="mic.wav"\r\n'
			'Content-Type: audio/wav\r\n\r\n' % (b, b, limba[:2], b)).encode() + wav + ("\r\n--%s--\r\n" % b).encode()
		return "https://api.openai.com/v1/audio/transcriptions", {"Authorization": "Bearer " + cheie,
			"Content-Type": "multipart/form-data; boundary=" + b}, corp
	audio = base64.b64encode(wav).decode("ascii")
	antete["x-goog-api-key"] = cheie
	if serv == "google":
		url = "https://speech.googleapis.com/v1/speech:recognize"
		body = {"config": {"languageCode": limba, "encoding": "LINEAR16", "sampleRateHertz": 16000},
			"audio": {"content": audio}}
	elif serv == "gemini":
		from Components.HdsTraducereSubtitrari import GEMINI_ADRESA
		url = GEMINI_ADRESA % model
		body = {"contents": [{"parts": [{"text": "Transcribe only the spoken TV command in %s. "
			"No translation, answers or commentary. Return empty text for silence." % limba},
			{"inlineData": {"mimeType": "audio/wav", "data": audio}}]}],
			"generationConfig": {"temperature": 0, "maxOutputTokens": 256}}
	else:
		raise ValueError("motor")
	return url, antete, json.dumps(body).encode()


def extrage(serv, j):
	if serv == "azure":
		return j.get("DisplayText", "")
	if serv == "google":
		return " ".join(x["alternatives"][0]["transcript"] for x in j.get("results", []) if x.get("alternatives"))
	if serv == "gemini":
		return " ".join(x.get("text", "") for x in j["candidates"][0]["content"]["parts"] if not x.get("thought"))
	return j.get("text", "")


def recunoaste(wav, cfg, stop):
	motor, limba, model, cheie, regiune = cfg
	if stop.is_set():
		raise InterruptedError
	if motor == "local":
		return local(wav, limba[:2], model, stop)
	if motor == "casa":
		return casa(wav, limba[:2], stop)
	from Components import HdsTraducereSubtitrari as T, HdsVorbire as V
	if not cheie and motor == "gemini":
		cheie = T.configuratia(serviciu="gemini").get("cheie")
	if not cheie:
		raise ValueError("cheie")
	for _i in range(len(V.MODELE_GEMINI_VOCE) + 1):
		if stop.is_set():
			raise InterruptedError
		m = V.modelGeminiLiber(T.MODEL_GEMINI_IMPLICIT, time.monotonic()) if motor == "gemini" else None
		url, headers, body = cerere(motor, cheie, regiune, limba, wav, m)
		cod, raw = T.trimite(url, headers, body, 15)
		if cod == 429 and m:
			V._cota_model[m] = time.monotonic() + 60
			if V.modelGeminiLiber(m, time.monotonic(), True):
				continue
		if cod == 200:
			return extrage(motor, json.loads(raw))
		break
	raise ValueError("serviciu")
