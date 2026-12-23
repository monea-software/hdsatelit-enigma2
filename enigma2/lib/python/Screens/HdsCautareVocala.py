# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Search in YouTube: tastatura originala, captura Jio verificata, rezultat unic."""
import glob
import os
import queue
import re
import shutil
import struct
import subprocess
import threading
import time

from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from enigma import eActionMap, eTimer

SEARCH, BACK, HOME = 217, 158, 172
PRIORITATE = -2147483645
SECUNDE = 4
RATA = 16000
MAX_PCM = SECUNDE * RATA * 2
TERMEN = 15


class Lipsa(Exception):
	pass


def microfon(radacina="/proc/asound", executabil=None):
	"""Do not confuse HID input, Bluetooth output or channel sound with a microphone."""
	arecord = executabil or shutil.which("arecord")
	if not arecord:
		raise Lipsa("microfon")
	for cale in sorted(glob.glob(os.path.join(radacina, "card*", "pcm*c", "info"))):
		try:
			card = os.path.dirname(os.path.dirname(cale))
			with open(os.path.join(card, "id"), encoding="ascii") as f:
				identitate = f.read().strip()
			with open(cale, encoding="utf-8") as f:
				info = f.read(4096)
		except (OSError, UnicodeError):
			continue
		if re.search(r"\bjio\b", identitate + " " + info, re.I) and re.fullmatch(r"[A-Za-z0-9_]+", identitate):
			dev = re.search(r"^device:\s*(\d+)\s*$", info, re.M)
			if dev and re.search(r"^stream:\s*CAPTURE\s*$", info, re.M):
				return arecord, "plughw:CARD=%s,DEV=%s" % (identitate, dev[1])
	raise Lipsa("microfon")


def wavDinPcm(pcm):
	if not pcm or len(pcm) % 2 or len(pcm) > MAX_PCM or len(pcm) < RATA:
		raise Lipsa("audio")
	# Silence is not a voice search.
	if not any(pcm):
		raise Lipsa("audio")
	return (b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " +
		struct.pack("<IHHIIHH", 16, 1, 1, RATA, RATA * 2, 2, 16) +
		b"data" + struct.pack("<I", len(pcm)) + pcm)


def captura(sursa, stop, popen=subprocess.Popen, ceas=time.monotonic):
	exe, dispozitiv = sursa
	if stop.is_set():
		raise Lipsa("anulat")
	p = popen([exe, "-q", "-D", dispozitiv, "-t", "raw", "-f", "S16_LE", "-c", "1",
		"-r", str(RATA), "-d", str(SECUNDE)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
	limita = ceas() + SECUNDE + 3
	try:
		while not stop.is_set():
			if ceas() >= limita:
				raise Lipsa("termen")
			try:
				pcm, _err = p.communicate(timeout=0.1)
				if p.returncode:
					raise Lipsa("audio")
				if stop.is_set():
					raise Lipsa("anulat")
				return wavDinPcm(pcm)
			except subprocess.TimeoutExpired:
				continue
		raise Lipsa("anulat")
	finally:
		if p.poll() is None:
			p.kill()
			p.communicate()


def motorDisponibil():
	from Components import HdsTraducereSubtitrari as T
	from Components import HdsVorbire as V
	order = ("nvidia", "groq") if V.initConfig().serviciu.value == "nvidia" else ("groq", "nvidia")
	for service in order:
		cfg = T.configuratia(serviciu=service)
		if cfg.get("cheie"):
			cfg["chei"] = T.chei().citeste_toate().get(service, [])
			return V.Motor({"tinta": T.limbaMeniului(), "recunoastere": [cfg], "traducere": []})
	raise Lipsa("motor")


class Lucrare:
	"""One wire, one capture, one transcription. No UI object on wire."""
	def __init__(self, gaseste=microfon, motor=motorDisponibil, inregistreaza=captura):
		self.stop = threading.Event()
		self.rezultate = queue.Queue(4)
		self.gaseste, self.motor, self.inregistreaza = gaseste, motor, inregistreaza
		self.fir = threading.Thread(target=self.ruleaza, name="HdsCautareVocala", daemon=True)

	def ruleaza(self):
		try:
			sursa = self.gaseste()
			motor = self.motor()
			if self.stop.is_set():
				return
			self.rezultate.put_nowait(("ascult", ""))
			audio = self.inregistreaza(sursa, self.stop)
			if self.stop.is_set():
				return
			self.rezultate.put_nowait(("recunosc", ""))
			text, _limba, _serviciu = motor.recunoaste(audio, "wav", self.stop)
			if not isinstance(text, str) or not text.strip():
				raise Lipsa("audio")
			if not self.stop.is_set():
				self.rezultate.put_nowait(("gata", " ".join(text.split())[:200]))
		except Lipsa as e:
			if not self.stop.is_set():
				self.rezultate.put_nowait(("eroare", str(e)))
		except Exception:
			if not self.stop.is_set():
				self.rezultate.put_nowait(("eroare", "serviciu"))


def tip(d):
	if d is None or getattr(d, "closing", True):
		return None
	cls = type(d)
	# A keyboard opened for a YouTube search already provides the text fallback.
	# Verify its owner and callback so unrelated text fields never start recording.
	identitate = cls.__module__, cls.__name__
	if identitate in (("Screens.VirtualKeyBoard", "VirtualKeyBoard"),
			("Plugins.Extensions.YouTube.YouTubeSearch", "YouTubeVirtualKeyBoard")):
		stiva = getattr(d.session, "dialog_stack", None)
		if not stiva:
			return None
		parinte = stiva[-1][0]
		if cls.__name__ == "VirtualKeyBoard":
			origine, metoda = ("Screens.HdsYouTube", "HdsYouTube"), "_dupaTastatura"
		else:
			origine, metoda = ("Plugins.Extensions.YouTube.YouTubeSearch", "YouTubeSearch"), "keyBoardCallback"
		if ((type(parinte).__module__, type(parinte).__name__) == origine
				and not getattr(parinte, "closing", True)
				and getattr(d, "callback", None) == getattr(parinte, metoda, None)
				and callable(getattr(d, "callback", None))):
			return "text"
		return None
	return {( "Screens.HdsYouTube", "HdsYouTube"): "hds",
		("Plugins.Extensions.YouTube.YouTubeUi", "YouTubeMain"): "extern",
		("Plugins.Extensions.YouTube.YouTubeSearch", "YouTubeSearch"): "text"}.get(identitate)


def pregatesteText(session, d):
	"""Uses only public inputs of original screens, without plugin modification."""
	fel = tip(d)
	if fel == "hds":
		d.tastatura()
	elif fel == "extern":
		# cancel() keeps original history. We do not rewrite yts or plugin callbacks.
		for _pas in range(64):
			stiva = d.yts
			if not stiva or len(stiva) > 64:
				return None
			if stiva[0].get("list") in ("main", "search"):
				break
			if len(stiva) <= 1:
				return None
			d.cancel()
		else:
			return None
		for cautat in ("Search", "Searchvideo"):
			lista = d["list"]
			for index, rand in enumerate(lista.list):
				if rand[0] == cautat:
					lista.index = index
					d.ok()
					break
		if session.current_dialog is d:
			return None
	elif fel != "text":
		return None
	text = session.current_dialog
	if text is not d or fel == "text":
		return text
	return None


class HdsCautareVocala(Screen):
	skin = """<screen name="HdsCautareVocala" position="center,center" size="760,250" title="">
		<widget name="stare" position="25,20" size="710,150" font="Regular;26" />
		<widget name="taste" position="25,185" size="710,45" font="Regular;24" />
	</screen>"""

	def __init__(self, session, lucrare=None):
		Screen.__init__(self, session)
		self.setTitle(_("Căutare vocală YouTube"))
		self["stare"] = Label(_("Verific microfonul și recunoașterea vocală..."))
		self["taste"] = Label(_("Căutare text: OK / Galben     Anulare: Back / Roșu"))
		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"ok": self.text, "yellow": self.text, "cancel": self.anuleaza, "red": self.anuleaza}, -2)
		self.lucrare = lucrare or Lucrare()
		self.final = False
		self.limita = time.monotonic() + TERMEN
		self.timer = eTimer()
		self.timer.callback.append(self.pas)
		self.onFirstExecBegin.append(self.pornire)
		self.onExecBegin.append(self.reluare)
		self.onExecEnd.append(self.opreste)
		self.onClose.append(self.opreste)

	def pornire(self):
		self.lucrare.fir.start()
		self.timer.start(50, False)

	def opreste(self):
		if getattr(self, "final", True):
			return
		self.final = True
		self.lucrare.stop.set()
		self.timer.stop()

	def reluare(self):
		if self.final:
			self["stare"].setText(_("Căutarea vocală a fost anulată. Poți continua cu o căutare text."))

	def text(self):
		self.opreste()
		self.close(None)

	def anuleaza(self):
		self.opreste()
		self.close(None)

	def pas(self):
		if getattr(self, "final", True):
			return
		if self.session.current_dialog is not self or not self.execing:
			self.opreste()
			return
		if time.monotonic() >= self.limita:
			self.eroare("termen")
			return
		while not self.final:
			try:
				fel, text = self.lucrare.rezultate.get_nowait()
			except queue.Empty:
				return
			if fel == "gata":
				self.opreste()
				self.close(text)
			elif fel == "eroare":
				self.eroare(text)
			elif fel == "ascult":
				self["stare"].setText(_("Ascult 4 secunde..."))
			elif fel == "recunosc":
				self["stare"].setText(_("Recunosc ce ai spus..."))

	def eroare(self, motiv):
		self.opreste()
		mesaj = {"microfon": _("Nu este disponibilă o intrare audio Jio. Poți continua cu o căutare text."),
			"motor": _("Recunoașterea vocală nu este configurată. Poți continua cu o căutare text."),
			"termen": _("Căutarea vocală a depășit timpul de așteptare. Poți continua cu o căutare text.")}
		self["stare"].setText(mesaj.get(motiv, _("Sunetul nu a putut fi recunoscut. Poți continua cu o căutare text.")))


class Tasta:
	def __init__(self, session):
		self.session = session
		self.apasat = None
		self.inapoi = False
		self.rezerva = None
		self.lansare = eTimer()
		self.lansare.callback.append(self.deschide)

	def __call__(self, cod, steag):
		d = self.session.current_dialog
		# The dispatcher drops the previous release when another key is pressed.
		if steag == 0:
			self.inapoi = False
			self.apasat = None
		if cod == BACK and self.inapoi:
			if steag == 1:
				self.inapoi = False
			return 1
		if isinstance(d, HdsCautareVocala) and cod in (BACK, HOME):
			if steag == 0:
				self.inapoi = cod == BACK
				if cod == BACK:
					d.anuleaza()
				else:
					# Home continues in the same modal session, without intermediate close.
					d.opreste()
					d.reluare()
			return 1 if cod == BACK else 0
		if isinstance(d, HdsCautareVocala) and cod == SEARCH:
			return 1
		if cod != SEARCH:
			return 0
		if steag == 0:
			self.apasat = d if tip(d) and getattr(d, "execing", False) else None
			return 1 if self.apasat is not None else 0
		if self.apasat is None:
			return 0
		if steag == 1:
			vechi, self.apasat = self.apasat, None
			if d is vechi and tip(d) and getattr(d, "execing", False):
				try:
					self.rezerva = pregatesteText(self.session, d)
					if self.rezerva is not None:
						self.lansare.start(0, True)
				except Exception:
					print("[HdsCautareVocala] search_contract_failed")
		return 1

	def deschide(self):
		d, self.rezerva = self.rezerva, None
		if d is None or self.session.current_dialog is not d or getattr(d, "closing", True) or not d.execing:
			return
		def gata(text=None):
			if text and self.session.current_dialog is d and not getattr(d, "closing", True) and d.execing:
				d.close(text)
		self.session.openWithCallback(gata, HdsCautareVocala)


def porneste(session):
	if getattr(session, "hdsCautareVocala", None) is None:
		tasta = Tasta(session)
		eActionMap.getInstance().bindAction("", PRIORITATE, tasta)
		session.hdsCautareVocala = tasta
