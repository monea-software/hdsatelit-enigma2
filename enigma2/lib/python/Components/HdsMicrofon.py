# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Comenzi vocale. Captura, rețeaua și recunoașterea nu rulează pe firul UI."""
import queue
import re
import threading
import time

_control = None


def initConfig():
	from Components.config import config, ConfigSubsection, ConfigSelection, ConfigYesNo, ConfigText, ConfigPassword, NoSave
	from Components.HdsResursePC import pePC
	if "hds_microfon" in config.content.items:
		return config.hds_microfon
	c = config.hds_microfon = ConfigSubsection()
	c.activ = ConfigYesNo(default=False)
	c.trezire = ConfigYesNo(default=False)
	c.server = ConfigYesNo(default=False)
	c.pc = NoSave(ConfigYesNo(default=pePC()))
	c.motor = ConfigSelection(default="local", choices=[("local", _("Local, fără internet")),
		("casa", _("Pe calculatorul din casă")), ("gemini", _("Gemini")), ("google", _("Google Speech")),
		("openai", _("OpenAI")), ("azure", _("Azure Speech"))])
	c.limba = ConfigSelection(default="auto", choices=[("auto", _("Limba interfeței")), ("ro", _("Română"))])
	c.model = ConfigSelection(default="base", choices=[("tiny", _("Whisper tiny")), ("base", _("Whisper base"))])
	for k in ("gemini", "google", "openai", "azure"):
		setattr(c, "cheie_" + k, ConfigPassword(default=""))
	c.regiune = ConfigText(default="westeurope", fixed_size=False)
	c.regiune.web_text_max = 40
	return c


def configuratie(c):
	from Components.Language import language
	limba = language.getLanguage().replace("_", "-")
	if c.limba.value == "ro" or not re.fullmatch("[a-z]{2}-[A-Z]{2}", limba):
		limba = "ro-RO"
	motor = c.motor.value
	cheie = getattr(c, "cheie_" + motor).value.strip() if motor in ("gemini", "openai", "google", "azure") else ""
	return motor, limba, c.model.value, cheie, c.regiune.value.strip()


def fir(f, *args):
	threading.Thread(target=f, args=args, name="HdsMicrofon", daemon=True).start()


def standby():
	from Screens import Standby
	return Standby.inStandby is not None


def eroare(motiv):
	return {
		"microfon": _("Nu am găsit un microfon disponibil."),
		"liniste": _("Nu am auzit comanda. Încearcă din nou."),
		"model": _("Modelul local nu este încă disponibil. Verifică instalarea Whisper."),
		"cheie": _("Completează cheia serviciului în Comenzi vocale."),
		"regiune": _("Verifică regiunea Azure Speech."),
		"casa": _("Nu am găsit un calculator cu recunoașterea pornită în casă."),
		"server": _("Serverul de recunoaștere nu a pornit pe acest calculator."),
	}.get(motiv, _("Nu am putut recunoaște comanda. Verifică motorul ales."))


def afisaj(session):
	from Screens.Screen import Screen
	from Components.Label import Label
	class HdsMesajMicrofon(Screen):
		skin = """<screen name="HdsMesajMicrofon" position="center,45" size="680,86" flags="wfNoBorder" zPosition="20" backgroundColor="#152236">
			<widget name="text" position="12,3" size="656,80" font="Regular;24" halign="center" valign="center" foregroundColor="#ffffff" backgroundColor="#152236" />
		</screen>"""
		def __init__(self, session):
			Screen.__init__(self, session)
			self["text"] = Label("")
	return session.instantiateDialog(HdsMesajMicrofon)


def spune(text):
	try:
		from Components.config import config
		if config.usage.hds_cititor.value:
			from Components import HdsDublaj
			HdsDublaj.spune(text, canal="cititor", viteza=int(HdsDublaj.setari().viteza.value))
	except Exception:
		pass


class Control:
	def __init__(self, session, c):
		from enigma import eTimer
		self.session, self.c = session, c
		self.coada = queue.Queue()
		self.stop = threading.Event()
		self.servicii = threading.Event()
		self.ultima = None
		self.dialog = self.fereastra = None
		self.ocupat = self.trezire = False
		self.modelGata = False
		self.urmator = 0
		self.ceas = eTimer()
		self.ceas.callback.append(self.pas)
		self.ascunde = eTimer()
		self.ascunde.callback.append(self.sterge)
		self.verifica = eTimer()
		self.verifica.callback.append(self.aplica)
		for el in c.content.items.values():
			el.addNotifier(self.schimbat, initial_call=False)
		from Components.Language import language
		language.addCallback(lambda: self.schimbat(None))
		self.schimbat(None)

	def schimbat(self, el):
		self.verifica.start(150, True)

	def aplica(self):
		c = self.c
		if any(el.isChanged() for el in c.content.items.values() if el is not c.pc):
			self.verifica.start(500, True)
			return
		stare = (c.activ.value, c.trezire.value, c.server.value and c.pc.value, configuratie(c))
		if stare == self.ultima:
			return
		self.anuleaza()
		self.servicii.set()
		self.servicii = threading.Event()
		self.ultima = stare
		self.modelGata = False
		self.urmator = 0
		activ, trezire, server, cfg = stare
		if not activ:
			self.ceas.stop()
			return
		if self.fereastra is None:
			self.fereastra = afisaj(self.session)
		if cfg[0] == "local" or trezire or server:
			self.urmator = float("inf")
			fir(self.pregateste, self.servicii, cfg[2], server)
		self.ceas.start(250, True)

	def pregateste(self, stop, model, server):
		try:
			from Components import HdsMicrofonMotor as M
			M.pregateste(model, stop)
			if not stop.is_set():
				p, m, _cache = M.cai(model)
				if not p or not m.is_file():
					raise ValueError
		except Exception:
			self.coada.put((stop, "eroare", "model"))
			return
		self.coada.put((stop, "gata", None))
		if server and not stop.is_set():
			try:
				from Components import HdsMicrofonCasa
				HdsMicrofonCasa.ruleaza(model, stop)
			except Exception:
				self.coada.put((stop, "eroare", "server"))

	def sterge(self):
		if self.fereastra is not None:
			self.fereastra.hide()

	def arata(self, text, citeste=True, durata=4000):
		if self.fereastra is not None:
			self.fereastra["text"].setText(text)
			self.fereastra.show()
			self.ascunde.start(durata, True)
		if citeste:
			spune(text)

	def anuleaza(self):
		self.stop.set()
		self.ocupat = self.trezire = False
		self.sterge()

	def __call__(self, cod, flag):
		# Linux KEY_VOICECOMMAND, KEY_ASSISTANT și F11 (SDL). SEARCH lung pe telecomandă.
		if cod not in (582, 583, 87, 217) or not self.ultima or not self.ultima[0] or not self.c.activ.value:
			return 0
		if cod == 217 and flag != 3:
			if flag == 1 and getattr(self, "cautareLunga", False):
				self.cautareLunga = False
				return 1
			if flag == 0:
				self.cautareLunga = False
			return 0
		if flag in (0, 3) and (cod == 217 or flag == 0) and not standby():
			if cod == 217:
				self.cautareLunga = True
			if self.ocupat and not self.trezire:
				self.anuleaza()
				self.urmator = time.monotonic() + 1
			else:
				self.incepe(False)
		return 1

	def incepe(self, trezire):
		self.stop.set()
		self.stop = threading.Event()
		self.dialog = self.session.current_dialog
		self.ocupat, self.trezire = True, trezire
		self.ceas.start(25, True)
		fir(self.asculta, self.stop, self.ultima[3], trezire)

	def asculta(self, stop, cfg, trezire):
		motiv = "microfon"
		try:
			from Components import HdsMicrofonAudio as A, HdsMicrofonMotor as M
			if not trezire:
				self.coada.put((stop, "ascult", None))
			wav = A.captura(stop, 2 if trezire else A.DURATA)
			if stop.is_set():
				return
			motiv = "motor"
			if trezire:
				from Components.HdsMicrofonComenzi import simplu
				text = simplu(M.local(wav, cfg[1][:2], cfg[2], stop))
				self.coada.put((stop, "trezire", text in ("satelit", "satellite")))
				return
			self.coada.put((stop, "astept", None))
			text = M.recunoaste(wav, cfg, stop).strip()
			self.coada.put((stop, "text", text[:241]))
		except Exception as e:
			if not stop.is_set():
				if isinstance(e, ValueError) and e.args and e.args[0] in ("liniste", "model", "regiune", "casa", "cheie"):
					motiv = e.args[0]
				self.coada.put((stop, "trezire" if trezire else "eroare", None if trezire else motiv))

	def cauta(self, functie, gata):
		self.ocupat = True
		stop = self.stop
		def lucru():
			try:
				val = functie()
				self.coada.put((stop, "rezultat", (gata, val)))
			except Exception:
				self.coada.put((stop, "eroare", "cautare"))
		fir(lucru)

	def pas(self):
		if not self.ultima or not self.ultima[0]:
			return
		try:
			if standby() or not self.c.activ.value:
				self.anuleaza()
				return
			if self.ocupat and self.session.current_dialog is not self.dialog:
				self.anuleaza()
			while not self.coada.empty():
				stop, tip, val = self.coada.get_nowait()
				if stop.is_set():
					continue
				if stop is self.servicii:
					if tip == "gata":
						self.modelGata = True
						self.urmator = 0
						continue
					if val == "model":
						self.urmator = float("inf")
					self.arata(eroare(val))
					continue
				if tip == "ascult":
					self.arata(_("Te ascult…"), False, 8000)
					continue
				if tip == "astept":
					self.arata(_("Recunosc comanda…"), False, 45000)
					continue
				self.ocupat = self.trezire = False
				self.urmator = time.monotonic() + (0 if tip == "trezire" and val is not None else 1)
				if tip == "trezire":
					if val:
						self.incepe(False)
					continue
				if self.dialog is not self.session.current_dialog:
					continue
				if tip == "text":
					from Components.HdsMicrofonComenzi import executa
					self.arata(executa(self, val, self.dialog))
				elif tip == "rezultat":
					self.arata(val[0](val[1]))
				else:
					self.arata(eroare(val))
			if not self.ocupat and self.modelGata and self.ultima[1] and self.c.trezire.value and time.monotonic() >= self.urmator:
				self.incepe(True)
		except Exception as e:
			self.anuleaza()
			print("[HdsMicrofon]", type(e).__name__)
			self.arata(_("Nu am putut aplica această comandă."), False)
		finally:
			self.ceas.start(40 if self.ocupat else 500, True)


def porneste(session):
	global _control
	if _control is None:
		from enigma import eActionMap
		_control = Control(session, initConfig())
		eActionMap.getInstance().bindAction("", -2147483646, _control)
	return _control
