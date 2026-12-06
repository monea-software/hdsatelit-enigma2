# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Pagini proprii, comune afisajului, editorului si celui de-al doilea ecran."""

import json
import math
import time


def N_(text):
	return text


MODURI = (("pornit", N_("În funcțiune")), ("asteptare", N_("În așteptare")),
	("redare", N_("Filme și redare")))
ELEMENTE = (
	("ora", N_("Ora")), ("data", N_("Data")), ("calendar", N_("Calendar")),
	("picon", N_("Pictograma canalului")), ("canal", N_("Canalul")),
	("acum", N_("Emisiunea")), ("apoi", N_("Urmează")),
	("progres", N_("Bara de progres colorată")), ("semnal", N_("Calitatea semnalului")),
	("tuner", N_("Tunerul folosit")), ("vreme", N_("Vremea")),
	("inregistrari", N_("Înregistrări și programări")), ("disc", N_("Spațiul liber pe disc")),
	("temperatura", N_("Temperatura procesorului")), ("procesor", N_("Cât lucrează procesorul, în procente")),
	("fotografii", N_("Fotografii din dosar")), ("text_fisier", N_("Text din fișier")),
	("text_internet", N_("Text de pe internet")), ("redare", N_("Filme și redare")),
	("analogic", N_("Ceas analogic")), ("luna", N_("Fazele Lunii")),
	("agenda", N_("Agenda iCalendar")), ("imagine_internet", N_("Imagine de pe internet")),
	("coperta", N_("Coperta filmului sau albumului")),
	("statie_meteo", N_("Stația meteo")), ("telefon", N_("Apeluri telefonice")),
	("posta", N_("Mesaje necitite")), ("audio", N_("Sistemul audio")),
)
OPTIUNI = (
	("pagini", N_("Pagini personale pe afișaj")),
	("ecran_browser", N_("Al doilea ecran în browser")),
	("fotografii", N_("Fotografii din dosar")),
	("text_fisier", N_("Text din fișier")), ("text_internet", N_("Text de pe internet")),
	("rama_samsung", N_("Ramă foto Samsung SPF")), ("rama_pearl", N_("Ramă foto Pearl DPF")),
	("analogic", N_("Ceas analogic")), ("luna", N_("Fazele Lunii")),
	("agenda", N_("Agenda iCalendar")), ("imagine_internet", N_("Imagine de pe internet")),
	("coperta", N_("Coperta filmului sau albumului")),
	("statie_meteo", N_("Stația meteo")), ("telefon", N_("Apeluri telefonice")),
	("posta", N_("Mesaje necitite")), ("audio", N_("Sistemul audio")),
)
CAMPURI = (("dosar_foto", N_("Dosarul fotografiilor")),
	("fisier_text", N_("Fișierul cu text")), ("adresa_text", N_("Adresa textului de pe internet")),
	("adresa_agenda", N_("Adresa sau fișierul agendei iCalendar")),
	("adresa_imagine", N_("Adresa imaginii de pe internet")),
	("adresa_statie", N_("Adresa stației meteo WeatherLink Live")),
	("tip_telefon", N_("Apeluri telefonice")),
	("gazda_telefon", N_("Adresa centralei telefonice")),
	("tip_audio", N_("Sistemul audio")),
	("gazda_audio", N_("Adresa sistemului audio")),
	("cont_posta", N_("Cont de poștă IMAP")))
# Liste, nu tupluri: ConfigSelection (choicesList din config.py) pune .type numai pentru list si dict; cu un tuplu, sub
# python -O (cum ruleaza enigma2) assert-ul dispare, .type lipseste si salvarea ecranului afisajului cadea (AS519).
ALEGERI_CAMPURI = {"tip_telefon": [("fritz", "FRITZ!Box"), ("ncid", "NCID")],
	"tip_audio": [("sonos", "Sonos"), ("yamaha", "Yamaha MusicCast"), ("bluos", "BluOS / Bluesound")]}
TITLU = N_("Așezarea elementelor")
EROARE = N_("Așezarea elementelor nu este validă.")
ETICHETE = {"mod": N_("Modul"), "pagina": N_("Pagina"), "element": N_("Elementul"),
	"da": N_("Activat"), "x": N_("Stânga (%)"), "y": N_("Sus (%)"),
	"w": N_("Lățime (%)"), "h": N_("Înălțime (%)"), "secunde": N_("Durata (secunde)"),
	"salveaza": N_("Salvează"), "renunta": N_("Renunță"),
	"ecran": N_("Al doilea ecran în browser"), "adauga": N_("Adaugă pagină"),
	"scoate": N_("Scoate pagina"), "plin": N_("Ecran complet"),
	"nota": N_("Mută elementele sau schimbă procentele. Fiecare element are activare Da/Nu."),
	"oprit": N_("Al doilea ecran este oprit. Îl poți porni din setările afișajului."),
	"asteapta": N_("Se pregătește afișajul..."), "setari": N_("Setări"),
	"eroare": N_("Salvarea nu a reușit."), "port": N_("Port"), "centru": N_("Centru")}
STILURI = {"rotire": N_("Rotire (grade)"), "culoare": N_("Culoarea textului"),
	"fundal": N_("Culoarea fundalului"), "font": N_("Mărimea literelor (0 = automat)"),
	"aliniere": N_("Alinierea textului"), "imagine": N_("Imaginea de fundal din fișier")}
STIL_IMPLICIT = dict(rotire=0, culoare="#DCE9F4", fundal="#0C1828", font=0, aliniere="center", imagine="")
CHEI = tuple("panou_" + k for k, _ in OPTIUNI + CAMPURI) + ("panou_plan",)


def sursaValida(cheie, valoare):
	"""Validare pura inaintea salvarii; datele de acces nu intra in adresele panoului."""
	if not valoare:
		return True
	if cheie in ("panou_gazda_audio", "panou_gazda_telefon"):
		import re
		return re.fullmatch(r"[a-zA-Z0-9.:%_-]{1,253}", valoare) is not None
	if cheie in ("panou_adresa_text", "panou_adresa_imagine", "panou_adresa_agenda"):
		if cheie == "panou_adresa_agenda" and valoare.startswith("/"):
			return True
		from urllib.parse import urlsplit
		try:
			u = urlsplit(valoare)
			return bool(u.scheme in ("http", "https") and u.hostname and
				u.username is None and u.password is None and (u.port is None or 1 <= u.port <= 65535))
		except ValueError:
			return False
	return True


def implicit():
	def el(id_, x, y, w, h):
		return dict(id=id_, da=True, x=x, y=y, w=w, h=h)
	return {
		"pornit": [dict(secunde=10, elemente=[el("ora", 2, 2, 42, 18),
			el("canal", 46, 2, 52, 18), el("picon", 2, 24, 30, 48),
			el("acum", 35, 24, 63, 23), el("apoi", 35, 50, 63, 22),
			el("progres", 2, 77, 96, 5), el("data", 2, 86, 96, 12)])],
		"asteptare": [dict(secunde=15, elemente=[el("ora", 5, 5, 90, 30),
			el("calendar", 5, 39, 90, 59)])],
		"redare": [dict(secunde=10, elemente=[el("ora", 2, 2, 96, 20),
			el("redare", 2, 25, 96, 48), el("progres", 2, 80, 96, 8)])],
	}


def valideaza(text):
	"""Geometrie in procente, maxim 9 pagini/mod si 32 elemente/pagina."""
	if not isinstance(text, str) or len(text) > 65536:
		raise ValueError(EROARE)
	try:
		plan = json.loads(text) if text.strip() else implicit()
		if plan == {}:
			plan = implicit()
		if not isinstance(plan, dict) or set(plan) != {k for k, _ in MODURI}:
			raise ValueError()
		for pagini in plan.values():
			if not isinstance(pagini, list) or not 1 <= len(pagini) <= 9:
				raise ValueError()
			for p in pagini:
				if set(p) != {"secunde", "elemente"} or type(p["secunde"]) is not int or not 3 <= p["secunde"] <= 300:
					raise ValueError()
				if not isinstance(p["elemente"], list) or len(p["elemente"]) > 32:
					raise ValueError()
				for e in p["elemente"]:
					if not {"id", "da", "x", "y", "w", "h"} <= set(e) or set(e) - {"id", "da", "x", "y", "w", "h", "stil"} or e["id"] not in dict(ELEMENTE) or type(e["da"]) is not bool:
						raise ValueError()
					stil = e.get("stil", {})
					if not isinstance(stil, dict) or set(stil) - set(STILURI):
						raise ValueError()
					import re
					for k, v in stil.items():
						if k == "rotire" and (type(v) is not int or v not in (0, 90, 180, 270)):
							raise ValueError()
						if k == "font" and (type(v) is not int or not 0 <= v <= 256):
							raise ValueError()
						if k in ("culoare", "fundal") and (not isinstance(v, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", v)):
							raise ValueError()
						if k == "aliniere" and v not in ("left", "center", "right"):
							raise ValueError()
						if k == "imagine" and (not isinstance(v, str) or len(v) > 1024 or any(ord(c) < 32 for c in v)):
							raise ValueError()
					for k in ("x", "y", "w", "h"):
						if type(e[k]) not in (int, float) or not math.isfinite(e[k]) or not 0 <= e[k] <= 100:
							raise ValueError()
					if e["w"] < 1 or e["h"] < 1 or e["x"] + e["w"] > 100 or e["y"] + e["h"] > 100:
						raise ValueError()
	except (ValueError, TypeError, KeyError, AttributeError):
		raise ValueError(EROARE)
	return plan


def setari(c):
	return {k: getattr(getattr(c, k, None), "value", "{}" if k == "panou_plan" else "nu" if k in {
		"panou_" + n for n, _ in OPTIUNI} else "") for k in CHEI}


def pagina(plan, mod, acum):
	pagini = plan[mod]
	poz = int(acum) % sum(p["secunde"] for p in pagini)
	for i, p in enumerate(pagini):
		if poz < p["secunde"]:
			return i, p
		poz -= p["secunde"]


def scena(date, setari_, acum=None):
	acum = time.time() if acum is None else acum
	if date.get("sincronizat") is True:
		date = dict(date)
		t = time.localtime(acum)
		date["ora"] = time.strftime("%H:%M", t)
		if setari_.get("panou_analogic") == "da":
			date["analogic"] = dict(ora=t.tm_hour, minut=t.tm_min)
	plan = valideaza(setari_.get("panou_plan", "{}"))
	mod = date.get("mod", "pornit")
	i, p = pagina(plan, mod, acum)
	return dict(pagina="panou", mod=mod, numar_pagina=i, elemente=p["elemente"],
		panou=date, optiuni=setari_)


class Lucrator:
	"""O singura citire activa. Rezultatele vechi sunt respinse dupa oprire."""
	def __init__(self):
		self.ocupat = False
		self.oprit = False
		self.urmator = 0
		self.date = {}
		self.memo = {}
		self.eroare = ""
		self.png = None
		self.rame = None
		self.referinta = None

	def cere(self, ctx, mod, setari_, reactor, acum, sigla="", prepara_png=False, prepara_rame=False):
		if self.oprit or self.ocupat or acum < self.urmator:
			return
		from Components import HdsAfisajDate as D
		# Numai valorile mici din memoria serviciului se iau in interfata.
		baza = D.instantaneuPanou(ctx, mod, acum)
		referinta = baza.get("referinta")
		baza["canal"]["sigla"] = sigla
		self.ocupat = True
		self.urmator = acum + 5
		def lucru():
			png = None
			try:
				rez = D.citestePanou(baza, setari_, self.memo, acum)
				if prepara_rame and not self.oprit:
					if self.rame is None:
						from Components import HdsAfisajRame as RM
						self.rame = RM.Rame()
					self.rame.aplica(scena(rez, setari_, acum), setari_)
				if prepara_png:
					import io
					from Components import HdsAfisajRandare as R
					b = io.BytesIO()
					R.randeaza(scena(rez, setari_, acum), (800, 480)).save(b, format="PNG")
					png = b.getvalue()
				eroare = ""
			except Exception as e:
				rez, eroare = {}, type(e).__name__
			if self.oprit:
				self._inchideRame(surse=True)
			reactor.callFromThread(gata, rez, eroare, png)
		def gata(rez, eroare, png):
			self.ocupat = False
			if not self.oprit:
				self.date, self.eroare = rez, eroare
				self.referinta = referinta
				self.png = png
		try:
			reactor.callInThread(lucru)
		except Exception:
			self.ocupat = False

	def opreste(self):
		self.oprit = True
		if not self.ocupat:
			try:
				from twisted.internet import reactor
				reactor.callInThread(self._inchideRame, True)
			except ImportError:
				pass

	def _inchideRame(self, surse=False):
		if self.rame is not None:
			for fel in ("samsung", "pearl"):
				self.rame.inchide(fel)
		if not surse:
			return
		apeluri = self.memo.pop("apeluri", None)
		if apeluri is not None:
			apeluri.inchide()
		dosar = self.memo.pop("dosar_imagini", None)
		if dosar is not None:
			dosar.cleanup()


_serviciu = None


class Serviciu:
	def __init__(self, session):
		from enigma import eTimer
		from Components import HdsAfisajDate as D
		self.ctx = D.Context(session)
		self.lucrator = Lucrator()
		self.timer = eTimer()
		self.timer.callback.append(self.pas)

	def pas(self):
		from Components import HdsAfisaj as A
		from twisted.internet import reactor
		optiuni = setari(A._cfg())
		active = any(optiuni["panou_rama_" + k] == "da" for k in ("samsung", "pearl"))
		from Components.HdsAfisajStapan import ramePermise
		active = active and ramePermise()
		if not active and not getattr(self.lucrator.rame, "active", None):
			self.timer.stop()
			return
		self.ctx.laInfo()
		mod = "asteptare" if A._inAsteptareAcum() else "redare" if self.ctx.fisier() else "pornit"
		self.lucrator.cere(self.ctx, mod, optiuni, reactor, time.time(), prepara_rame=True)
		self.timer.start(5000, True)


def porneste(session):
	global _serviciu
	if _serviciu is None:
		_serviciu = Serviciu(session)
	actualizeaza()


def actualizeaza():
	if _serviciu is not None:
		_serviciu.timer.start(1, True)


def opreste():
	global _serviciu
	if _serviciu is not None:
		_serviciu.timer.stop()
		_serviciu.lucrator.opreste()
		_serviciu = None


def stareRame():
	lucrator = getattr(_serviciu, "lucrator", None)
	rame = getattr(lucrator, "rame", None)
	return dict(getattr(rame, "stare", {}))
