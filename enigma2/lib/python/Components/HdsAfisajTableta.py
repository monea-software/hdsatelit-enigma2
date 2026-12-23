# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Color display independent of hardware. Only native data remains in the interface."""
import base64
import copy
import hashlib
import hmac
import io
import os
import secrets
import threading
import time

from Components import HdsAfisaj as A
from Components import HdsAfisajColor as C
from Components import HdsAfisajPagini as P


def N_(text):
	return text


TEXTE = {
	"titlu": N_("Afișaj pe telefon sau tabletă"),
	"scaneaza": N_("Scanează codul cu telefonul sau tableta, în aceeași rețea Wi-Fi. Se deschide direct afișajul color."),
	"refa": N_("Refă legătura"),
	"revocat": N_("Legătura a fost refăcută. Scanează din nou codul de pe receptor."),
	"pornire": N_("Adaugă pe ecranul de pornire"),
	"manual": N_("Din meniul browserului alege Adaugă pe ecranul de pornire. Pe iPhone sau iPad folosește Partajare."),
	"aprins": N_("Ține ecranul aprins"),
	"aprins_manual": N_("Browserul cere HTTPS pentru ecranul aprins. Deschide legătura HTTPS sau oprește stingerea automată din setările tabletei."),
	"porneste": N_("Pornește afișajul"),
}
CALE_JETON = "/etc/enigma2/hds-afisaj/tableta-token"
_jeton = ""
_lacat = threading.Lock()
_serviciu = None


def legatura(refa=False, cale=None):
	"""On the worker. Separate token, for display only; does not appear in HTTP logs."""
	global _jeton
	cale = cale or CALE_JETON
	with _lacat:
		if not _jeton and not refa:
			try:
				with os.fdopen(os.open(cale, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)), "r") as f:
					v = f.read(80).strip()
				if len(v) == 43 and all(c.isalnum() or c in "-_" for c in v):
					_jeton = v
			except FileNotFoundError:
				pass
		if refa or not _jeton:
			v = secrets.token_urlsafe(32)
			os.makedirs(os.path.dirname(cale), mode=0o700, exist_ok=True)
			tmp = cale + "." + secrets.token_hex(6)
			try:
				with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
					f.write(v)
				os.replace(tmp, cale)
			finally:
				if os.path.exists(tmp):
					os.unlink(tmp)
			_jeton = v
		return _jeton


def valid(v):
	return bool(_jeton and isinstance(v, str) and len(v) == 43 and hmac.compare_digest(v, _jeton))


def marime(w, h):
	"""Preserves orientation and ratio; memory cap common to all browsers."""
	w, h = int(w), int(h)
	if not 160 <= w <= 8192 or not 160 <= h <= 8192:
		raise ValueError("rezolutie")
	k = min(1., 1920. / max(w, h), (2073600. / (w * h)) ** .5)
	return max(160, round(w * k)), max(160, round(h * k))


class Motor(C.Afisaj):
	"""Same list, themes, Character and events, without device, LED or driver."""
	def __init__(self, session, serviciu):
		self.serviciu = serviciu
		self.infoColor = dict(latime=800, inaltime=480)
		self._colorValoare = None
		self._vremeEcrane = set()
		self._refPicon, self._picon, self._piconLa = None, "", 0
		A.Afisaj.__init__(self, session)
		self.inAsteptare = A._inAsteptareAcum()
		if self.inAsteptare:
			from Screens.Standby import inStandby
			if inStandby is not None and self._iesiDinAsteptare not in inStandby.onClose:
				inStandby.onClose.append(self._iesiDinAsteptare)

	def permiteMotor(self):
		return True

	def scrie(self, sir):
		self.ultim = sir
		return True

	def _lumineaza(self, acum):
		pass

	def _legaUsb(self, leaga):
		pass

	def _laCeas(self):
		if self.oprit:
			return
		try:
			ms = self.pas()
		except Exception as e:
			A._jurnal("afisaj tableta: %s" % type(e).__name__)
			ms = 1000
		if not self.oprit:
			self.timer.start(max(100, min(ms, 1000)), True)

	def pas(self, acum=None):
		acum = self.ceas() if acum is None else acum
		ms = A.Afisaj.pas(self, acum)
		return self._deseneazaCurent(acum, ms)

	def _arataScena(self, scena, text, ms):
		self.serviciu.cere(scena, self.ctx, self.inAsteptare)
		return ms

	def _laInregistrare(self, serviciu, eveniment):
		C.Afisaj._laInregistrare(self, serviciu, eveniment)

	def opreste(self):
		# Also removes the standby exit notification of this engine.
		try:
			from Screens.Standby import inStandby
			if inStandby and self._iesiDinAsteptare in inStandby.onClose:
				inStandby.onClose.remove(self._iesiDinAsteptare)
		except ImportError:
			pass
		A.Afisaj.opreste(self)


class Serviciu:
	MAX_CLIENTI = 8
	MAX_MARIMI = 4

	def __init__(self, session, reactor):
		self.session, self.reactor = session, reactor
		self.motor = None
		self.clienti = {}
		self.revizie = 0
		self.epoca = 0
		self.ocupat = False
		self.cerut = None
		self.ultima = None
		self.prioritate = None
		self.cadre = {}
		self.oprit = False
		self.surse = P.Lucrator()
		self.ultim_batai = 0
		self.rezultat = None
		self.incalzire = []   # new sizes and (path, k, background): enlarged images to be prepared when nothing is being drawn
		self.incalzite = set()
		from enigma import eTimer
		self.ceas_rezultat = eTimer()
		self.ceas_rezultat.callback.append(self._preia)

	def adauga(self, client, dim):
		if len(self.clienti) >= self.MAX_CLIENTI or (dim not in self.clienti.values() and len(set(self.clienti.values())) >= self.MAX_MARIMI):
			return False
		self.clienti[client] = dim
		self.ultima = None
		if dim not in self.incalzite:
			self.incalzite.add(dim)
			self.incalzire.append(dim)
		if self.motor is None:
			if self.surse.oprit:
				self.surse = P.Lucrator()
			self.motor = Motor(self.session, self)
		self.motor.acum()
		return True

	def scoate(self, client):
		self.clienti.pop(client, None)
		active = set(self.clienti.values())
		self.cadre = {k:v for k,v in self.cadre.items() if k in active}
		# a size that no longer has a tablet (wheel) can be prepared again if it returns
		self.incalzite &= active
		if active:
			try:
				from Components import HdsAfisajRandare as R
				R.pastreazaMarite(active)
			except Exception as e:
				A._jurnal("pozele tabletei: %s" % type(e).__name__)
		if not self.clienti:
			self.revizie += 1
			self.epoca += 1
			self.cerut = self.ultima = None
			if self.motor is not None:
				self.motor.opreste()
				self.motor = None
			self.surse.opreste()
			self.incalzire, self.incalzite = [], set()
			try:
				from Components import HdsAfisajRandare as R
				R.golesteMarite()
			except Exception as e:
				A._jurnal("pozele tabletei: %s" % type(e).__name__)

	def revoca(self):
		for c in list(self.clienti):
			c.inchide("revocat")

	def cere(self, scena, ctx, asteptare):
		if self.oprit or not self.clienti:
			return
		acum = time.time()
		optiuni = P.setari(A._cfg())
		if optiuni["panou_ecran_browser"] != "da":
			for c in list(self.clienti):
				c.inchide("oprit")
			return
		if acum - self.ultim_batai >= 15:
			self.ultim_batai = acum
			for c in list(self.clienti):
				c.bate()
		scena = copy.deepcopy(scena)
		mod = "asteptare" if asteptare else "redare" if ctx.fisier() else "pornit"
		# External sources are on another worker: no HTTP/IMAP delays the zap.
		personal = (optiuni["panou_pagini"] == "da" and self.motor.mesajul is None
			and not self.motor._vremeEcrane and not (self.motor.recEsuatLa is not None
			and 0 <= acum - self.motor.recEsuatLa < A.REC_ESUAT_S))
		if personal:
			from Components import HdsAfisajDate as D
			baza = D.instantaneuPanou(ctx, mod, acum)
			date = dict(self.surse.date) if self.surse.date.get("mod") == mod else {}
			if self.surse.referinta != baza.get("referinta"):
				date = {}
			date.update(baza)
			date.pop("_citeste_semnal", None)
			date["canal"]["sigla"] = self.motor._sigla(acum)
			scena = P.scena(date, optiuni, acum)
			self.surse.cere(ctx, mod, optiuni, self.reactor, acum)
		dimensiuni = tuple(sorted(set(self.clienti.values())))
		# Standing, under the current screen sits the second color screen (time, weather or channel)
		insotitor = (self._insotitor(scena, ctx, asteptare, acum)
			if any(h > w for w, h in dimensiuni) else None)
		cheie = (scena, insotitor, dimensiuni)
		if cheie == self.ultima:
			return
		self.ultima = copy.deepcopy(cheie)
		canal = (scena.get("panou") or scena).get("canal") or {}
		ref = ctx.ref() if hasattr(ctx, "ref") else None
		self.prioritate = (self.epoca, ref.toString() if ref is not None else "", mod,
			scena.get("pagina"), scena.get("id_data"), scena.get("titlu"), canal.get("nume"),
			(canal.get("emisiune") or {}).get("titlu"),
			scena.get("valoare") if scena.get("pagina") == "generic" else None)
		self.revizie += 1
		self.cerut = (self.revizie, scena, dimensiuni, self.prioritate, insotitor)
		self._incepe()

	def _insotitor(self, scena, ctx, asteptare, acum):
		"""Second color screen, placed under the first when the tablet is standing: under clock and standby the weather (otherwise the watched
		channel), under any other screen the time with weather. Only values from memory, like on the LCD."""
		p = scena.get("pagina")
		if p in ("panou", "satfinder") or scena.get("stins"):
			return None
		from Components import HdsAfisajScena as S
		c = A._cfg()
		try:
			# large themes that already have a large clock receive the weather underneath, not the time again
			cu_ora = p == "tema_mare" and scena.get("tema") in ("text_mare", "ora_urmatoarea", "picon_ora",
				"picon_ora_emisiune", "canal_progres_ora")
			if cu_ora:
				v = S.scena(ctx, "vremea.acum", acum=acum)
				return v if (v.get("vreme") or {}).get("disponibila") else None
			if p in ("ceas", "ceas_vreme", "asteptare"):
				v = S.scena(ctx, "vremea.acum", acum=acum)
				if (v.get("vreme") or {}).get("disponibila"):
					return v
				if asteptare or not hasattr(ctx, "ref") or ctx.ref() is None:
					return None
				sigla = self.motor._sigla(acum) if getattr(c.color_picon, "value", "nu") != "nu" else ""
				rez = S.scena(ctx, "canal.numar_nume", acum=acum, detalii=dict(imagine=sigla))
			else:
				rez = S.scena(ctx, "ceas.ora", acum=acum)
		except Exception as e:
			A._jurnal("al doilea ecran tableta: %s" % type(e).__name__)
			return None
		rez["bara"] = getattr(getattr(c, "color_bara", None), "value", "da") == "da"
		return rez

	def _incalzeste(self):
		"""A single preparation step (a new size -> list of images, or an enlarged image), on the same worker as
		the drawing and only when waiting for no frame: a zap waits at most one step."""
		pas = self.incalzire.pop(0)
		self.ocupat = True
		self.ceas_rezultat.start(50, False)
		def lucru():
			try:
				from Components import HdsAfisajRandare as R
				if isinstance(pas[0], int):
					R.pastreazaMarite(set(self.clienti.values()) | {pas})
					self.incalzire.extend(R.deIncalzit(pas))
				elif R.pozaMarita(pas[0], pas[1], fond=pas[2], numaiDacaIncape=True) is None:
					# enlarged image memory is full: the rest is enlarged only when needed
					del self.incalzire[:]
			except Exception as e:
				A._jurnal("pozele tabletei: %s" % type(e).__name__)
			self.rezultat = ("incalzire",)
			self.reactor.callFromThread(self._preia)
		self.reactor.callInThread(lucru)

	def _incepe(self):
		if self.ocupat or self.oprit:
			return
		if self.cerut is None:
			if self.incalzire and self.clienti:
				self._incalzeste()
			return
		revizie, scena, dimensiuni, prioritate, insotitor = self.cerut
		self.cerut = None
		self.ocupat = True
		# Native mesh wakes the loop even when the reactor notification is delayed. Does not re-read
		# the service and does not request another drawing.
		self.ceas_rezultat.start(50, False)
		def lucru():
			cadre = {}
			try:
				from Components import HdsAfisajRandare as R
				for dim in dimensiuni:
					b = io.BytesIO()
					# JPEG 92 without color subsampling: on Viper 4K V20 146 ms instead of 595 ms (PNG 2) and 185 KB instead
					# of 563 KB per 1906x1087 frame; letters remain just as clear (AFC1512A/pc comparison)
					R.randeazaTableta(scena, dim, insotitor=insotitor).save(b, format="JPEG", quality=92, subsampling=0)
					png = b.getvalue()
					cadre[dim] = hashlib.sha256(png).digest(), base64.b64encode(png)
			except Exception as e:
				A._jurnal("desen tableta: %s" % type(e).__name__)
			self.rezultat = (revizie, cadre, prioritate)
			self.reactor.callFromThread(self._preia)
		self.reactor.callInThread(lucru)

	def _preia(self):
		rezultat, self.rezultat = self.rezultat, None
		if rezultat is not None:
			self.ceas_rezultat.stop()
			if rezultat == ("incalzire",):
				self.ocupat = False
				self._incepe()
			else:
				self._gata(*rezultat)

	def _gata(self, revizie, cadre, prioritate=None):
		self.ocupat = False
		# A slow processor may finish the clock/progress from the same broadcast.
		# A zap, another event or the last disconnection always reject the old frame.
		if (not self.oprit and self.clienti and (revizie == self.revizie or
				(prioritate is not None and prioritate == self.prioritate))):
			for c, dim in list(self.clienti.items()):
				if dim in cadre:
					c.cadru(*cadre[dim])
			self.cadre = cadre
		self._incepe()

	def opreste(self):
		self.oprit = True
		self.ceas_rezultat.stop()
		self.revoca()
		self.surse.opreste()


def porneste(session):
	global _serviciu
	if P.setari(A._cfg())["panou_ecran_browser"] != "da":
		return None
	if _serviciu is None:
		from twisted.internet import reactor
		_serviciu = Serviciu(session, reactor)
		def citeste():
			try:
				legatura()
			except OSError:
				A._jurnal("legatura tableta: citire nereusita")
		reactor.callInThread(citeste)
	return _serviciu


def opreste():
	global _serviciu
	if _serviciu is not None:
		_serviciu.opreste()
		_serviciu = None


def actualizeaza():
	if _serviciu is not None and _serviciu.motor is not None:
		_serviciu.motor.citesteSetarile()
		_serviciu.motor.previzualizare = None
		_serviciu.motor.previzualizareAsteptare = None
		_serviciu.motor.previzualizarePana = None
		_serviciu.motor.reporneste()


def mesaj(id_data, valoare, secunde=None):
	if _serviciu is not None and _serviciu.motor is not None:
		try:
			return _serviciu.motor.mesaj(id_data, valoare, secunde)
		except Exception as e:
			A._jurnal("mesaj tableta: %s" % type(e).__name__)
	return False


def expresie(id_):
	if _serviciu is None or _serviciu.motor is None:
		return False
	from Components import HdsAfisajPersonaj as PP
	e = PP.expresie(id_)
	if e is None:
		return False
	try:
		_serviciu.motor.arataExpresia(e)
		return True
	except Exception as eroare:
		A._jurnal("personaj tableta: %s" % type(eroare).__name__)
		return False


def vremeDeschisa(ecran, pornita):
	if _serviciu is not None and _serviciu.motor is not None:
		m = _serviciu.motor
		if pornita:
			m._vremeEcrane.add(id(ecran))
		else:
			m._vremeEcrane.discard(id(ecran))
		m.timer.start(0, True)
