# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Instalare la cerere și serverul opțional al calculatorului."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import threading
import time

from Components.HdsDublajAudio import PIPER

PORT = 49726
RELEASE = "https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_"
MODELS = "https://huggingface.co/rhasspy/piper-voices/resolve/8e602cc224300e0961258a0c885bccbfcc515a7f/"
HASH = {
	"de_DE-thorsten-medium-MODEL_CARD": "5196b5ab0794e6056263a1f37c18bec407b61ac187529bee29d1c366871e5c9e",
	"de_DE-thorsten-medium.onnx": "7e64762d8e5118bb578f2eea6207e1a35a8e0c30595010b666f983fc87bb7819",
	"de_DE-thorsten-medium.onnx.json": "974adee790533adb273a1ac88f49027d2a1b8f0f2cf4905954a4791e79264e85",
	"en_US-lessac-medium-MODEL_CARD": "ce49eb457742208166d399a40cdec2c7fa9db77960930031564ab56f12882645",
	"en_US-lessac-medium.onnx": "5efe09e69902187827af646e1a6e9d269dee769f9877d17b16b1b46eeaaf019f",
	"en_US-lessac-medium.onnx.json": "efe19c417bed055f2d69908248c6ba650fa135bc868b0e6abb3da181dab690a0",
	"es_ES-davefx-medium-MODEL_CARD": "17523d253d605b262341aac23226b49686c31992af90236bd0abb7d4d154774d",
	"es_ES-davefx-medium.onnx": "6658b03b1a6c316ee4c265a9896abc1393353c2d9e1bca7d66c2c442e222a917",
	"es_ES-davefx-medium.onnx.json": "0e0dda87c732f6f38771ff274a6380d9252f327dca77aa2963d5fbdf9ec54842",
	"fr_FR-siwis-medium-MODEL_CARD": "bd8b8d079d4d3d2c4cc20345889bbcd586d72f021a132f93357a763eb5232cce",
	"fr_FR-siwis-medium.onnx": "641d1ab097da2b81128c076810edb052b385decc8be3381814802a64a73baf99",
	"fr_FR-siwis-medium.onnx.json": "39479916c2db192b5ac9764daddd0c744d83e023ad890c6976c0633ae4df8959",
	"it_IT-paola-medium-MODEL_CARD": "c53fd0070dc93b438edbce06728eb83759ba030fff0cce523209ee4a0a6363c0",
	"it_IT-paola-medium.onnx": "6fc918b5a0ea6137382833dddfa567bffbe6a5060c02043c87192ee59c04210c",
	"it_IT-paola-medium.onnx.json": "aea19c0a7fce29fbc359b93f10e7902854401e4c95ae2ea328ae516b15d296cf",
	"linux_x86_64.tar.gz": "a50cb45f355b7af1f6d758c1b360717877ba0a398cc8cbe6d2a7a3a26e225992",
	"ro_RO-mihai-medium-MODEL_CARD": "f5d53558c24f8585b9c46072700c9396165c090d10c6bf0b15bce1944fd5adb1",
	"ro_RO-mihai-medium.onnx": "e0608bbbd53c80267c09ece681b09f5199f54e792356684c8073738e5f15d29f",
	"ro_RO-mihai-medium.onnx.json": "8cc0c9f077dc0cec3c25a6a055ec8046db8e40a2510591582f2c9c869f4bc47e",
	"windows_amd64.zip": "f3c58906402b24f3a96d92145f58acba6d86c9b5db896d207f78dc80811efcea",
}
_lock = threading.Lock()
_server = None
_status = ""


def pc():
	from Components.HdsResursePC import pePC
	return pePC() or os.name == "nt"


def root():
	if pc():
		return Path.home() / ".hdsatelit" / "dublaj"
	return Path("/media/hdd/hds-dublaj" if os.path.ismount("/media/hdd") else "/var/lib/hds-dublaj")


def program():
	return root() / "piper" / ("piper.exe" if os.name == "nt" else "piper") if pc() else Path("/usr/lib/hds-piper/piper")


def download(url, dest, sha):
	from urllib.request import urlopen
	temp = dest.with_name(dest.name + ".part")
	digest = hashlib.sha256()
	try:
		with urlopen(url, timeout=30) as src, temp.open("wb") as stream:
			for chunk in iter(lambda: src.read(65536), b""):
				digest.update(chunk)
				stream.write(chunk)
		if digest.hexdigest() != sha:
			raise ValueError("model")
		temp.replace(dest)
	finally:
		if temp.exists():
			temp.unlink()


def install(voice):
	global _status
	base = root()
	base.mkdir(parents=True, exist_ok=True)
	if not program().is_file():
		if pc():
			import shutil
			name = "windows_amd64.zip" if os.name == "nt" else "linux_x86_64.tar.gz"
			archive = base / name
			download(RELEASE + name, archive, HASH[name])
			shutil.unpack_archive(str(archive), str(base))
			archive.unlink()
		else:
			from Components.HdsLimbaRestaurare import _instaleaza
			_instaleaza("/", ["hds-piper"])
	if not program().is_file():
		raise FileNotFoundError("piper")
	locale, name, quality = voice.split("-")
	url = MODELS + "/".join((locale[:2], locale, name, quality)) + "/"
	for file in ("MODEL_CARD", voice + ".onnx.json", voice + ".onnx"):
		dest = voice + "-MODEL_CARD" if file == "MODEL_CARD" else file
		download(url + file, base / dest, HASH[dest])


def cere(voice):
	global _status
	if voice not in PIPER or not _lock.acquire(False):
		return False
	_status = _("Instalez vocea Piper…")
	def worker():
		global _status
		try:
			install(voice)
			_status = _("Vocea este instalată. Poți asculta mostra.")
		except Exception:
			_status = _("Nu am putut instala vocea. Verifică internetul și spațiul liber.")
		finally:
			_lock.release()
	threading.Thread(target=worker, daemon=True).start()
	return True


class Rezident(object):
	"""PRP2112A: Piper kept with its voice in memory: a new process loads the 60 MB again for each cue (7 s on Hi3798MV200)"""
	INACTIV_S = 120.0

	def __init__(self):
		self.p = self.model = None
		self.folosit = 0.0
		self.zavor = threading.Lock()

	def cere(self, text, model, termen=40.0):
		import select
		with self.zavor:
			if self.p is None or self.p.poll() is not None or self.model != model:
				self.opreste()
				self.model = model
				self.p = subprocess.Popen([str(program()), "-m", str(model), "-q", "--json-input"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
					stderr=subprocess.DEVNULL, bufsize=0)
				threading.Thread(target=self._veghe, args=(self.p,), name="HdsDublajPiper", daemon=True).start()
			fisier = "/tmp/hds-piper-%d.wav" % self.p.pid
			try:
				self.folosit = time.monotonic() + termen
				self.p.stdin.write((json.dumps({"text": text, "output_file": fisier}) + "\n").encode())
				if os.name != "nt" and not select.select([self.p.stdout], [], [], termen)[0] or not self.p.stdout.readline():
					raise ValueError("local")
				with open(fisier, "rb") as f:
					return f.read()
			except Exception:
				self.opreste()
				raise
			finally:
				self.folosit = time.monotonic()
				try:
					os.remove(fisier)
				except OSError:
					pass

	def _veghe(self, p):
		while p.poll() is None:
			time.sleep(10)
			if time.monotonic() - self.folosit > self.INACTIV_S:
				with self.zavor:
					if self.p is p and time.monotonic() - self.folosit > self.INACTIV_S:
						self.opreste()

	def opreste(self):
		p, self.p = self.p, None
		if p is not None:
			try:
				p.kill()
				p.wait()
			except OSError:
				pass


_rezident = Rezident()


def sintetizeaza(text, voice):
	if voice not in PIPER or not 0 < len(text) <= 800:
		raise ValueError("voice")
	model = root() / (voice + ".onnx")
	if not pc():
		return _rezident.cere(" ".join(text.split()), model)
	cmd = [str(program()), "-m", str(model), "-f", "-"]
	return subprocess.run(cmd, input=(" ".join(text.split()) + "\n").encode(),
		stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15, check=True).stdout


def serveste(stop, bind=""):
	from http.server import BaseHTTPRequestHandler, HTTPServer
	from Components.HdsVorbireCasa import inCasa

	class Handler(BaseHTTPRequestHandler):
		def log_message(self, *args):
			pass

		def do_POST(self):
			if not inCasa(self.client_address[0]) or self.path != "/voce":
				self.send_error(403)
				return
			try:
				n = int(self.headers["Content-Length"])
				if not 0 < n <= 12000:
					raise ValueError("text")
				body = json.loads(self.rfile.read(n))
				data = sintetizeaza(body["text"], body["voice"])
			except Exception:
				self.send_error(400)
				return
			self.send_response(200)
			self.send_header("Content-Type", "audio/wav")
			self.send_header("Content-Length", str(len(data)))
			self.end_headers()
			self.wfile.write(data)

	class Server(HTTPServer):
		def get_request(self):
			sock, peer = super().get_request()
			sock.settimeout(4)
			return sock, peer

	import select
	with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp, Server((bind, PORT), Handler) as http:
		udp.bind((bind, PORT))
		while not stop.is_set():
			ready = select.select([udp, http], [], [], 0.4)[0]
			if udp in ready:
				req, peer = udp.recvfrom(128)
				if inCasa(peer[0]) and req == b"HDS-DUBLAJ/1?":
					udp.sendto(b"HDS-DUBLAJ/1", peer)
			if http in ready:
				http.handle_request()


def server(enabled):
	global _server
	if not enabled:
		if _server:
			_server.set()
			_server = None
	elif not _server and pc():
		_server = threading.Event()
		def work(stop):
			global _server, _status
			try:
				serveste(stop)
			except OSError:
				_status = _("Nu am putut porni serverul de voce.")
				if _server is stop:
					_server = None
		threading.Thread(target=work, args=(_server,), daemon=True).start()
