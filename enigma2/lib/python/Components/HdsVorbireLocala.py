# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Client IPC. Modelul si calculele raman exclusiv in procesul separat."""
import io
import json
import os
import platform
import queue
import shutil
import struct
import subprocess
import threading
import time
import wave

PROGRAM = "/usr/bin/hds-vorbire"
MODEL = "/usr/share/hds-vorbire/moonshine-tiny-en"
PACHETE = ("hds-vorbire", "hds-vorbire-model-en")
_stare = {"motiv": "", "secunde": None, "memorie_kb": None}
_instalare = threading.Lock()
_cerut = False
_urmatoare = 0.0


def cerePachete():
	global _cerut, _urmatoare
	with _instalare:
		if _cerut or time.monotonic() < _urmatoare:
			return
		_cerut = True
		_urmatoare = time.monotonic()+60
	_stare["motiv"] = "lipsa"
	def lucru():
		global _cerut, _urmatoare
		pauza = 60
		try:
			try:
				os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 19)
			except (AttributeError, OSError):
				pass
			from Components import HdsLimbaRestaurare as R
			# Existing installer: signed feed, package lock, space and architecture checks.
			r = R._instaleaza("/", list(PACHETE))
			if r.get("finale") or r.get("amanat"):
				pauza = 300 if r.get("finale") else 30
				_stare["motiv"] = "instalare_amanata"
		except Exception:
			_stare["motiv"] = "instalare_amanata"
		finally:
			with _instalare:
				_cerut = False
				_urmatoare = time.monotonic()+pauza
	try:
		threading.Thread(target=lucru, name="HdsVorbirePachete", daemon=True).start()
	except RuntimeError:
		with _instalare:
			_cerut = False
		_stare["motiv"] = "instalare_amanata"


def stare():
	return dict(_stare)


def mesaj():
	from Components.HdsVorbire import _t
	return {"lent": _t("Recunoașterea pe receptor este prea lentă aici. Folosesc serviciul de pe internet."),
		"limba": _t("Recunoașterea pe receptor este pregătită pentru engleză. Pentru această limbă folosesc internetul."),
		"lipsa": _t("Se instalează recunoașterea pe receptor. Până atunci folosesc internetul."),
		"pregateste": _t("Se pregătește recunoașterea pe receptor. Până atunci folosesc internetul."),
		"instalare_amanata": _t("Completarea pentru vorbire nu este disponibilă încă. Reîncerc singur; până atunci folosesc internetul."),
		"resurse": _t("Nu este suficientă memorie liberă pentru recunoașterea pe receptor. Folosesc internetul."),
		"procesor": _t("Motorul local cere un procesor cu NEON. Pe acest receptor folosesc internetul."),
		"eroare": _t("Recunoașterea pe receptor nu a răspuns. Folosesc serviciul de pe internet.")}.get(_stare["motiv"], "")


def pcm(date):
	with wave.open(io.BytesIO(date), "rb") as w:
		if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (16000, 1, 2):
			raise ValueError("format")
		raw = w.readframes(128001)
	if not raw or len(raw) > 256000:
		raise ValueError("format")
	return raw


def potrivire():
	m = platform.machine().lower()
	if not m.startswith(("arm", "aarch64", "x86", "amd64", "i686")):
		return "procesor"
	try:
		if m.startswith("arm"):
			with open("/proc/cpuinfo") as f:
				if "neon" not in f.read().lower():
					return "procesor"
		with open("/proc/meminfo") as f:
			liber = next(int(x.split()[1]) for x in f if x.startswith("MemAvailable:"))
		from Components.HdsResursePC import pePC
		if liber < 300000 and not pePC():
			return "resurse"
	except (OSError, StopIteration):
		pass
	return ""


class Client:
	def __init__(self, program=PROGRAM, model=MODEL, termen=6.3):
		self.program, self.model, self.termen = program, model, termen
		self.proces = None
		self.zavor = threading.Lock()
		self.oprit = threading.Event()
		self.refuz = None
		self.pregatit = False
		self.pregatire = None
		self.lansat = 0

	def opreste(self):
		# Main loop: no wait, disk access, pipe close or join here.
		self.oprit.set()
		p = self.proces
		if p is not None:
			try:
				p.kill()
			except OSError:
				pass

	def inchide(self):
		self.opreste()
		self._inchideProces()

	def _inchideProces(self):
		# Worker only. A seek cancels this process, without disabling the next chunk.
		with self.zavor:
			p, self.proces = self.proces, None
		if p is not None:
			try:
				p.kill()
			except OSError:
				pass
			p.wait()
			p.stdin.close()
			p.stdout.close()

	def recunoaste(self, date, limba, stop):
		start = time.monotonic()
		if self.refuz:
			raise ValueError(self.refuz)
		if limba != "en":
			_stare["motiv"] = "limba"
			raise ValueError("limba")
		if stop.is_set() or self.oprit.is_set():
			raise ValueError("oprit")
		raw = pcm(date)
		if self.proces is None:
			motiv = potrivire()
			if motiv:
				self.refuz = _stare["motiv"] = motiv
				raise ValueError(motiv)
		if not os.path.isfile(self.program) or not os.path.isfile(os.path.join(self.model, "tokens.txt")):
			if _stare["motiv"] not in ("lipsa", "instalare_amanata"):
				_stare["motiv"] = "lipsa"
			cerePachete()
			raise ValueError("lipsa")
		with self.zavor:
			if self.oprit.is_set():
				raise ValueError("oprit")
			if self.proces is not None and self.proces.poll() is not None:
				self.proces.stdin.close()
				self.proces.stdout.close()
				self.proces = None
				self.pregatit = False
			if self.proces is None:
				nice = shutil.which("nice")
				if not nice:
					raise ValueError("prioritate")
				fire = "2" if (os.cpu_count() or 1) >= 4 else "1"
				self.proces = subprocess.Popen([nice, "-n", "19", self.program, "moonshine", self.model, fire],
					stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
				self.pregatire = queue.Queue(1)
				self.lansat = time.monotonic()
				self.pregatit = False
				p = self.proces
				q = self.pregatire
				def pregateste():
					try:
						q.put(json.loads(p.stdout.readline(4097)).get("ready") is True)
					except (ValueError, OSError):
						q.put(False)
				threading.Thread(target=pregateste, name="HdsVorbirePregatire", daemon=True).start()
			p = self.proces
		if self.oprit.is_set() or stop.is_set():
			self._inchideProces()
			raise ValueError("oprit")
		if not self.pregatit:
			if time.monotonic()-self.lansat > 30:
				self.refuz = _stare["motiv"] = "lent"
				self._inchideProces()
				raise ValueError("lent")
			try:
				self.pregatit = self.pregatire.get_nowait()
			except queue.Empty:
				_stare["motiv"] = "pregateste"
				raise ValueError("pregateste")
			if not self.pregatit:
				self.refuz = _stare["motiv"] = "eroare"
				self._inchideProces()
				raise ValueError("proces")
		q = queue.Queue(1)
		def schimb():
			try:
				# One short exchange; cancellation kills the child and releases both pipes.
				packet = struct.pack("<I", len(raw)//2) + raw
				view = memoryview(packet)
				while view:
					n = p.stdin.write(view)
					if not n:
						raise ValueError("proces")
					view = view[n:]
				line = p.stdout.readline(65537)
				if len(line) > 65536:
					raise ValueError("raspuns")
				q.put((json.loads(line), None))
			except (OSError, ValueError) as e:
				q.put((None, e))
		fir = threading.Thread(target=schimb, name="HdsVorbireIPC", daemon=True)
		fir.start()
		try:
			while True:
				if stop.is_set() or self.oprit.is_set():
					raise ValueError("oprit")
				if time.monotonic() - start > self.termen:
					self.refuz = _stare["motiv"] = "lent"
					raise ValueError("lent")
				try:
					r, err = q.get(timeout=0.025)
					break
				except queue.Empty:
					pass
			if err:
				raise ValueError("proces")
			text = r["result"]["text"]
			if not isinstance(text, str) or len(text) > 1200:
				raise ValueError("raspuns")
			_stare.update(motiv="", secunde=round(time.monotonic()-start, 3), memorie_kb=r.get("rss_kb"))
			return text.strip(), "en", "receptor"
		except (ValueError, KeyError, TypeError):
			if not self.refuz and not stop.is_set() and not self.oprit.is_set():
				self.refuz = _stare["motiv"] = "eroare"
			self._inchideProces()
			raise ValueError(self.refuz or "proces")
		finally:
			if self.oprit.is_set():
				fir.join(timeout=1)
