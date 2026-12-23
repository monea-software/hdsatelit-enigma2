# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Color display: same data and events, with output to the LCD desktop.
# Video runs via driver. We do not capture or compress frames in Python.

import os
import time

from Components import HdsAfisaj as A
from Components import HdsAfisajDate as D
from Components import HdsAfisajPersonaj as P
from Components import HdsAfisajCompat as K

DOSAR = "/usr/share/enigma2/HDSatelit/afisaj-color"
MODELE = {"vusolo4k": (480, 320, 32), "vuuno4kse": (400, 240, 32),
	"vuduo4k": (480, 320, 32), "vuduo4kse": (480, 320, 32),
	"gbquad4kpro": (400, 240, 16), "gbquad4k": (400, 240, 16), "gbue4k": (220, 176, 16),
	# Dream lcd.ko (20200321): 400x240, BGR_565_LE, 192000 bytes per frame.
	"dm900": (400, 240, 16), "dm920": (400, 240, 16),
	"dm820": (96, 64, 16),
	# Vu+ Duo 4K Lite: GigaBlue UHD Quad 4K Pro board (colorlcd400); driver values have priority
	"vuduo4klite": (400, 240, 16),
	# Vu+ Ultimo4K (colorlcd800 in vuultimo4k.conf, OE-Alliance): 800x480; driver values take precedence, and
	# character pictures are the 480x320 ones until an 800x480 set.
	"vuultimo4k": (800, 480, 32)}
LIVE = ("nu", "imagine", "osd", "osd_singur")
VERIFICA_S = 5.0          # How often we re-read the driver's live nodes (two small reads from /proc).
PICON = ("nu", "singur", "nume_ora")
# TV image via HdsLcdTv plugin, on displays without live image in driver (see IesireLive).
SOFT_ALEGERE = "/etc/enigma2/hdslcdtv"
SOFT_PLUGIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Plugins", "Extensions", "HdsLcdTv")


def _citeste(cale):
	try:
		with open(cale, "r", encoding="ascii") as f:
			return f.read(256).strip()
	except (OSError, UnicodeError):
		return ""


def osdDeschis(session):
	"""Displayed screen; InfoBar hidden means viewing without OSD."""
	ecran = getattr(session, "current_dialog", None)
	return bool(ecran is not None and getattr(ecran, "shown", False))


def _model():
	try:
		from boxbranding import getMachineBuild
		return getMachineBuild().lower()
	except ImportError:
		model = _citeste("/proc/stb/info/model").lower()
		return "vu" + model if "vu" + model in MODELE else model


def detecteaza(radacina="/proc/stb/lcd", model=None):
	"""Driver data takes precedence; model is backup when missing."""
	model = (_model() if model is None else model).lower().replace(" ", "")
	texte = [_citeste(os.path.join(radacina, n)) for n in ("xres", "yres", "bpp")]
	if all(texte):
		for baza in (16, 10):
			try:
				x, y, b = [int(t, baza) for t in texte]
			except ValueError:
				continue
			compact = ((model == "dm820" and (x, y, b) == (96, 64, 16)) or
				(model == "gbue4k" and (x, y, b) == (220, 176, 16)) or
				(model == "dreamtwo" and (x, y) == (240, 80) and b in (16, 24, 32)))
			if compact or (320 <= x <= 1920 and 180 <= y <= 1080 and b in (16, 24, 32)):
				return {"latime": x, "inaltime": y, "bpp": b}
		return None
	marime = MODELE.get(model)
	if marime:
		return {"latime": marime[0], "inaltime": marime[1], "bpp": marime[2]}
	return None


def _textColor(pereche, secunde=0):
	"""Full text, with diacritics; alternation follows real time."""
	if not pereche:
		return ""
	fel, v = pereche
	if fel in ("fix", "dreapta", "derulat", "punct"):
		return str(v)
	if fel == "bara":
		return "%d%%" % round(max(0.0, min(1.0, float(v))) * 100)
	if fel == "alternat":
		return str(v[int(secunde / 2) % len(v)]) if v else ""
	if fel == "secventa":
		for tip, text, ms in v:
			durata = ms / 1000.0 if ms else max(3.0, len(str(text)) * 0.16)
			if secunde < durata:
				return _textColor((tip, text), secunde)
			secunde -= durata
		return str(v[-1][1]) if v else ""
	if fel == "sageti":
		return A._("Vest") if v == "vest" else A._("Est")
	if fel == "inel":
		return A._("Se lucreaza")
	return ""


def textColor(pereche, secunde=0, id_data="", id_format=""):
	text = _textColor(pereche, secunde)
	# Color screen can show missing separators from the simple display.
	ore = ("ceas.ora", "ceas.utc", "asteptare.ora", "asteptare.rec",
		"emisiune.inceput", "emisiune.sfarsit", "emisiune.interval",
		"inregistrari.urmatoarea_ora")
	doua_puncte = id_data in ore
	if id_data in ("ceas.secunde", "ceas.minutar", "ceas.cronometru",
			"redare.pozitie") and id_format == "ms":
		doua_puncte = True
	if id_data == "redare.ramas" and id_format == "hm_ms":
		doua_puncte = True          # Under an hour "5648" becomes 56:48; over an hour "1H26" remains as is.
	if id_data == "asteptare.ora_data":
		doua_puncte = int(secunde / 2) % 2 == 0
	if text.strip().isdigit() and len(text.strip()) in (3, 4):
		text = text.strip()
		if doua_puncte:
			return text[:-2] + ":" + text[-2:]
		if id_data == "ceas.data" or id_data == "asteptare.ora_data":
			return text[:-2] + "." + text[-2:]
	return text


# Photo frames of the same face. Masks remain only expression keys.
def pozaExpresie(expresie, cadru=0, marime="480x320"):
	e = P.expresie(expresie) if isinstance(expresie, str) else expresie
	if e is None:
		return ""
	m = tuple(e.cadre[cadru % len(e.cadre)])
	stari = {P.F_DESCHISI: 0, P.F_INCHISI: 2, P.F_STANGA: 3,
		P.F_DREAPTA: 4, P.F_JOS: 5, P.F_ZAMBET: 6, P.F_VESELI: 6,
		P.F_RAS: 7, P.F_MARI: 8, P.F_CU_OCHIUL: 9, P.F_SOMN: 10,
		P.F_SOMN_Z: 11, P.F_CASCAT: 12, P.F_TRIST: 13}
	stare = stari.get(m)
	if stare is None:
		if e.id == "ameteste":
			stare = (3, 4, 5, 13)[cadru % 4]
		elif m[:2] == (P.JOS, P.JOS):
			stare = 14
		elif m[2:] == (P.OCHI_MARE, P.OCHI_MARE):
			stare = 15
		else:
			stare = 2 if P.INCHIS in m else 0
	return "afisaj-color/%s/stari/%02d.png" % (marime, stare)


_PLANURI_LENTE = {}


class IesireLive(object):
	"""Small commands, only on change; no video frame loop."""
	def __init__(self, radacina="/proc/stb/lcd"):
		self.radacina = radacina
		self.eroare = ""
		self.mod = None
		self.plan = {"nu": []}
		self._verificatLa = 0.0
		self._asteptat = {}
		inceput = time.monotonic()
		tinut = _PLANURI_LENTE.get(radacina)
		if tinut is not None and inceput < tinut[0]:
			self.plan = {k: list(v) for k, v in tinut[1].items()}
			return
		# GigaBlue 7252 Pro driver (UHD Quad 4K Pro, Duo 4K Lite) has live_enable and mode WITHOUT *_choices files, and
		# dvb_init starts live image by itself: no choices, known values (OE-Alliance: config.lcd.modeminitv, 0 Normal, 1
		# MiniTV, 3 MiniTV with OSD, written at startup and 0 at standby). Otherwise, the display remained a copy
		# of the TV, and empty in standby.
		live = os.path.join(radacina, "live_enable")
		alegeri = _citeste(live + "_choices").split()
		if os.path.exists(live) and (not alegeri or {"enable", "disable"}.issubset(alegeri)):
			self.plan = {"nu": [(live, "disable")], "imagine": [(live, "enable")]}
		# Some drivers have a separate selector for video and OSD.
		mode = os.path.join(radacina, "mode")
		moduri = _citeste(mode + "_choices").split()
		# Without mode_choices, only when live_enable also has no choices (GigaBlue); Vu+ 4K (live_enable_choices) remain as before.
		if os.path.exists(mode) and ({"0", "1", "3"}.issubset(moduri) or (not moduri and not alegeri)):
			# GigaBlue 7252 Pro (dvb.ko and dvb_init, read from 20261020 binary): enigma2 drawing reaches the screen
			# only with live_enable=disable AND mode=0; with live_enable=enable the TV image comes regardless of mode,
			# so only "echo 0 > mode" lets the screen jump between clock and image (a tester, 14.11.2026). The kernel
			# receives only "enable"/"disable" (0 and 1 are ignored). So live_enable stops in all three choices, and
			# mode chooses: 0 normal, 1 image only, 3 image with OSD.
			inainte = [(live, "disable")] if os.path.exists(live) and not alegeri and not moduri else []
			self.plan = {"nu": inainte + [(mode, "0")], "imagine": inainte + [(mode, "1")],
				"osd": inainte + [(mode, "3")]}
		# Dreambox DM900/DM920 (0.8.0, built and confirmed on a user's DM900): the driver lacks live_enable / sd_detach, so
		# the selection only had "No". The HdsLcdTv plugin copies the image (grab) to the display and reads the selection
		# from /etc/enigma2/hdslcdtv (0 no, 1 image, 3 with OSD). Only on Dream display (colorformat BGR_565_LE).
		if len(self.plan) == 1 and _citeste(os.path.join(radacina, "colorformat")) == "BGR_565_LE" and \
				os.path.isdir(SOFT_PLUGIN):
			self.plan = {"nu": [(SOFT_ALEGERE, "0")], "imagine": [(SOFT_ALEGERE, "1")], "osd": [(SOFT_ALEGERE, "3")],
				"osd_singur": [(SOFT_ALEGERE, "2")]}
		self._verificatLa = 0.0
		self._asteptat = {}     # what the driver shows after our write (some drivers display a different format than they receive)
		if time.monotonic() - inceput >= .1:
			if len(_PLANURI_LENTE) >= 8:
				_PLANURI_LENTE.pop(next(iter(_PLANURI_LENTE)))
			_PLANURI_LENTE[radacina] = time.monotonic()+30, {k: tuple(v) for k, v in self.plan.items()}

	def capabilitati(self):
		return tuple(m for m in LIVE if m in self.plan)

	def potrivit(self, mod):
		"""Do the driver nodes still show the selection? (someone else might change them: a plugin, a startup script)"""
		return all(_citeste(cale) in (valoare, self._asteptat.get((cale, valoare), valoare)) for cale, valoare in self.plan.get(mod, ()))

	def aplica(self, mod, acum=None):
		if not K.permite("live", color=True):
			self.mod = None
			return False
		if mod not in self.plan:
			self.eroare = A._("Driverul nu ofera acest mod live pe afisaj.")
			return False
		if self.mod == mod:
			# the selection is already written: we re-read it at most once every VERIFICA_S and put it back if someone else changed it
			acum = time.time() if acum is None else acum
			if 0 <= acum - self._verificatLa < VERIFICA_S:
				return True
			self._verificatLa = acum
			if self.potrivit(mod):
				return True
		vechi = []
		try:
			for cale, valoare in self.plan[mod]:
				inainte = _citeste(cale)
				if inainte not in (valoare, self._asteptat.get((cale, valoare), valoare)):
					with open(cale, "w", encoding="ascii") as f:
						f.write(valoare)
					vechi.append((cale, inainte))
					ecou = _citeste(cale)
					if ecou != inainte:
						# only when the write changed something: an ignored write does not make the old value a match
						self._asteptat[(cale, valoare)] = ecou
		except OSError as eroare:
			for cale, valoare in reversed(vechi):
				try:
					with open(cale, "w", encoding="ascii") as f:
						f.write(valoare)
				except OSError:
					pass
			self.eroare = A._("Afisajul nu primeste comanda live: %s") % eroare
			return False
		self.mod = mod
		self.eroare = ""
		return True

	def opreste(self):
		return self.aplica("nu")


class Afisaj(A.Afisaj):
	"""The common engine remains responsible for the list, events, and waiting."""
	def __init__(self, session, info=None, ceas=None):
		self.infoColor = info or detecteaza()
		self.live = IesireLive()
		self.ecran = None
		self.color_imagine = ""
		self.color_text = ""
		self.color_scena = None
		self.color_revizie = ""
		self.color_cadru = None
		self._colorValoare = None
		self._vremeEcrane = set()
		self._refPicon = None
		self._picon = ""
		self._piconLa = 0
		A.Afisaj.__init__(self, session, ceas=ceas)
		if session is not None:
			from Screens.HdsAfisajColor import HdsAfisajColor
			self.ecran = session.instantiateSummaryDialog(
				HdsAfisajColor, self.infoColor, zPosition=20)
			if K.permite("lcd", color=True):
				self.ecran.show()

	def scrie(self, sir):
		# The common engine does not write any segment bytes to the LCD.
		self.ultim = sir
		self.eroare = None
		return True

	def _lumineaza(self, acum):
		if not K.permite("lumina", color=True):
			self.lumina = None
			return
		treapta = self.treaptaDorita(acum)
		if treapta == self.lumina:
			return
		if treapta is not None:
			from enigma import eDBoxLCD
			# The LCD API expects a decimal number 0..255.
			eDBoxLCD.getInstance().setLCDBrightness(int(A.valoareLumina(treapta, A.TREPTE_LUMINA_COLOR)))
		self.lumina = treapta

	def _temaMare(self):
		"""Selected big theme, when its page is on the display: as long as you are watching (not in standby), with no short message
		other than the new channel and without the weather open on the TV. Otherwise None (regular page)."""
		tema = A.temaColor() if hasattr(A, "temaColor") else "orbita"
		if tema == "orbita" or self.inAsteptare or self._vremeEcrane:
			return None
		m = self.mesajul
		if m is not None and m.intrare.d.id != "evenimente.zap":
			return None
		if self.recEsuatLa is not None and 0 <= self.ceas() - self.recEsuatLa < A.REC_ESUAT_S:
			return None
		return tema

	def _sigla(self, acum):
		from Tools.PiconResolver import cauta_sigla_fundal as cauta_sigla, generatie_sigle, revizie_fundal
		ref = self.ctx.ref()
		ref = ref.toString() if ref is not None else ""
		g = (generatie_sigle(), revizie_fundal())
		if (ref != self._refPicon or acum - self._piconLa >= 60
				or g != getattr(self, "_piconGeneratie", -1)):
			self._picon = cauta_sigla(ref, nume=self.ctx.numeServiciu()) if ref else ""
			self._refPicon, self._piconLa = ref, acum
			self._piconGeneratie = g
		return self._picon

	def pas(self, acum=None):
		acum = self.ceas() if acum is None else acum
		if not K.permite("lcd", color=True):
			self._colorCedat = True
			self.live.mod = None
			self.lumina = None
			if self.ecran is not None:
				self.ecran.hide()
			if K.permite("lumina", color=True):
				self._lumineaza(acum)
			return 1000
		if getattr(self, "_colorCedat", False):
			self._colorCedat = False
			self.ultim, self.lumina, self.arata = None, None, None
		c = A._cfg()
		satfinder = None if self.inAsteptare else A.satfinderScena()
		if satfinder is not None:
			self.live.aplica("nu")
			self._lumineaza(acum)
			return self._arataScena(satfinder, satfinder["titlu"], 400)
		mod = "nu" if self.inAsteptare else c.color_live.value
		canalFaraOsd = (mod == "osd_singur" and getattr(getattr(c, "color_osd_canal", None), "value", "nu") == "da"
			and not osdDeschis(self.session))
		if canalFaraOsd:
			mod = "nu"
		if not self.live.aplica(mod):
			eroare = self.live.eroare
			self.live.aplica("nu")
			self.live.eroare = eroare
			mod = "nu"
		if mod != "nu":
			self.ultim = "live"
			self.color_cadru = None
			self.color_revizie = "live"
			if self.ecran is not None:
				self.ecran.hide()
			self.color_imagine = ""
			self.color_text = A._("Numai OSD") if mod == "osd_singur" else A._("Numai imaginea") if mod == "imagine" else A._("Imaginea cu OSD")
			self._lumineaza(acum)
			return 1000
		ms = A.Afisaj.pas(self, acum)
		if canalFaraOsd:
			from Components import HdsAfisajScena as S
			sigla = self._sigla(acum)
			scena = S.scena(self.ctx, "canal.numar_nume", "", None, acum,
				dict(imagine=sigla, picon_mode="nume_ora"))
			if sigla:
				scena.update(pagina="picon", imagine=sigla, stins=False,
					titlu=self.ctx.numeServiciu(), picon_mode="nume_ora")
			scena["bara"] = getattr(getattr(c, "color_bara", None), "value", "da") == "da"
			scena["valoare"] = self.ctx.numeServiciu()
			return self._arataScena(scena, self.ctx.numeServiciu(), min(ms, 400))
		from Components import HdsAfisajPagini as PP
		optiuni = PP.setari(c)
		if (optiuni["panou_pagini"] == "da" and self.mesajul is None and not self._vremeEcrane
				and not (self.recEsuatLa is not None and 0 <= acum - self.recEsuatLa < A.REC_ESUAT_S)):
			if not hasattr(self, "panou"):
				self.panou = PP.Lucrator()
			try:
				from twisted.internet import reactor
				mod_panou = "asteptare" if self.inAsteptare else "redare" if self.ctx.fisier() else "pornit"
				self.panou.cere(self.ctx, mod_panou, optiuni, reactor, acum)
				if self.panou.date.get("mod") == mod_panou:
					date = dict(self.panou.date)
					return self._arataScena(PP.scena(date, optiuni, acum), "", 1000)
			except (ImportError, ValueError):
				pass
			ms = min(ms, 1000)
		return self._deseneazaCurent(acum, ms)

	def _deseneazaCurent(self, acum, ms):
		c = A._cfg()
		a = self.mesajul or self.arata
		if a is None:
			return ms
		from Components import HdsAfisajScena as S
		tema = self._temaMare()
		if tema is not None:
			# big theme: the channel being watched, in large letters, instead of the rotation list
			sigla = self._sigla(acum) if tema in S.TEME_CU_PICON else ""
			scena = S.scenaTema(self.ctx, tema, acum, dict(imagine=sigla))
			scena["bara"] = baraTema(tema, c)
			return self._arataScena(scena, scena.get("valoare", ""), ms)
		secunde = max(0.0, acum - a.cititLa)
		id_ = a.intrare.d.id
		if self._vremeEcrane and self.mesajul is None and not self.inAsteptare:
			id_ = "vremea.acum"
		format_ = getattr(getattr(a.intrare, "f", None), "id", "")
		text = textColor(a.pereche, secunde, id_, format_)
		fel = a.pereche[0] if a.pereche else "fix"
		animatii = getattr(getattr(c, "color_animatii", None), "value", "nu") == "da"
		imagine = ""
		if fel == "personaj":
			marime = "400x240" if self.infoColor["latime"] == 400 else "480x320"
			imagine = pozaExpresie(a.intrare.expresie, a.cadru if animatii else 0, marime)
			if animatii:
				# A single intermediate picture when blinking.
				e = a.intrare.expresie
				urmator = min(a.cadru + 1, len(e.cadre) - 1)
				inchis = tuple(e.cadre[a.cadru]) == P.F_INCHISI
				inchide = tuple(e.cadre[urmator]) == P.F_INCHISI
				if inchis or inchide:
					ramas = a.cadruLa + e.durate[a.cadru] / 1000.0 - acum
					if 0 < ramas <= 0.085:
						imagine = "afisaj-color/%s/stari/01.png" % marime
					elif ramas > 0.085:
						ms = min(ms, max(20, int((ramas - 0.08) * 1000)))
		elif id_ in ("canal.numar", "canal.nume", "canal.numar_nume", "evenimente.zap"):
			imagine = self._sigla(acum) if c.color_picon.value != "nu" else ""
		detalii = dict(imagine=imagine, format=format_,
			titlu=A._(getattr(a.intrare.d, "eticheta", "")),
			picon_mode=c.color_picon.value)
		if self._colorValoare and self._colorValoare[0] is a:
			detalii["valoare"] = self._colorValoare[1]
		if self.inAsteptare:
			detalii["asteptare"] = self.previzualizareAsteptare or c.asteptare.value
		if self.recEsuatLa is not None and 0 <= acum - self.recEsuatLa < A.REC_ESUAT_S:
			if id_ != "evenimente.actualizare":
				detalii["rec_esuat"] = True
				id_ = "evenimente.rec_esuata"
		scena = S.scena(self.ctx, id_, text, a.pereche, acum, detalii)
		# "Single picon" and "with name and time" take up the whole display; "Next to channel name" remains on the channel page
		if (c.color_picon.value in ("singur", "nume_ora") and not self.inAsteptare
				and self.mesajul is None and not self._vremeEcrane):
			picon = self._sigla(acum)
			if picon and scena["pagina"] != "inregistrare_esuata":
				scena.update(pagina="picon", imagine=picon, stins=False,
					titlu=self.ctx.numeServiciu(), picon_mode=c.color_picon.value)
		scena["bara"] = getattr(getattr(c, "color_bara", None), "value", "da") == "da"
		return self._arataScena(scena, text, ms)

	def _arataScena(self, scena, text, ms):
		self.color_scena = scena
		self.color_imagine, self.color_text = scena.get("imagine", ""), scena.get("valoare", text)
		if getattr(self, "session", None) is not None:
			try:
				from twisted.internet import reactor
			except ImportError:
				pass
			else:
				self._cereCadru(scena, reactor)
				return ms
		from Components import HdsAfisajRandare as R
		try:
			self.color_cadru = R.cadru(scena, (self.infoColor["latime"], self.infoColor["inaltime"]))
		except OSError as eroare:
			# Missing assets or a removed display must not interrupt the timer.
			cheie = (eroare.errno, eroare.filename)
			if getattr(self, "_eroareCadru", None) != cheie:
				A._jurnal("nu pot pregati cadrul LCD: %s" % eroare)
			self._eroareCadru = cheie
			return max(ms, 1000)
		self._eroareCadru = None
		self.color_revizie = self.color_cadru[2]
		R.pastreaza(self.color_cadru[1])
		if self.ecran is not None:
			self.ecran.arataCadru(self.color_cadru[1])
			self.ecran.show()
		return ms

	def _cereCadru(self, scena, reactor):
		"""The scene is read in the interface; PIL and its files belong to the worker."""
		if getattr(self, "_cadruOprit", False):
			return
		if scena == getattr(self, "_cadruUltimCerut", None):
			return
		from copy import deepcopy
		self._cadruUltimCerut = deepcopy(scena)
		self._cadruGeneratie = getattr(self, "_cadruGeneratie", 0) + 1
		self._cadruCerut = (self._cadruGeneratie, self._cadruUltimCerut,
			(self.infoColor["latime"], self.infoColor["inaltime"]))
		self._pornesteCadru(reactor)

	def _pornesteCadru(self, reactor):
		if getattr(self, "_cadruPeFir", False) or getattr(self, "_cadruOprit", False):
			return
		cerere = getattr(self, "_cadruCerut", None)
		if cerere is None:
			return
		self._cadruCerut = None
		self._cadruPeFir = True
		pregateste = getattr(self.ecran, "pregatesteCadru", None)

		def lucru():
			cadru = eroare = lcd = None
			try:
				from Components import HdsAfisajRandare as R
				cadru = R.cadru(cerere[1], cerere[2])
				R.pastreaza(cadru[1])
				if pregateste is not None:
					lcd = pregateste(cadru[1])
			except Exception as e:
				eroare = e
			reactor.callFromThread(gata, cadru, eroare, lcd)

		def gata(cadru, eroare, lcd):
			self._cadruPeFir = False
			if getattr(self, "_cadruOprit", False):
				return
			if not K.permite("lcd", color=True):
				self._cadruUltimCerut = None
				self._cadruCerut = None
				return
			if eroare is not None:
				self._cadruUltimCerut = None
				semn = (type(eroare).__name__, getattr(eroare, "errno", None))
				if getattr(self, "_eroareCadru", None) != semn:
					A._jurnal("nu pot pregati cadrul LCD: %s" % semn[0])
				self._eroareCadru = semn
			elif cerere[0] == self._cadruGeneratie:
				self._eroareCadru = None
				self.color_cadru = cadru
				self.color_revizie = cadru[2]
				if self.ecran is not None:
					if lcd is not None:
						self.ecran.arataCadru(cadru[1], pregatit=lcd)
					else:
						self.ecran.arataCadru(cadru[1])
					self.ecran.show()
			self._pornesteCadru(reactor)

		try:
			reactor.callInThread(lucru)
		except Exception as e:
			self._cadruPeFir = False
			self._cadruUltimCerut = None
			A._jurnal("cadrul LCD pe fir: %s" % type(e).__name__)

	def _trebuieNumar(self):
		return True

	def _puneExpresia(self, e, acum):
		m = self.mesajul
		if m and m.intrare.d.id in ("evenimente.actualizare", "evenimente.fara_semnal"):
			return
		if self.recEsuatLa is not None and 0 <= acum - self.recEsuatLa < A.REC_ESUAT_S:
			return
		A.Afisaj._puneExpresia(self, e, acum)

	def _pana(self, a, acum):
		# LED frames do not dictate LCD redraws. A static scene stays in place.
		c = A._cfg()
		animatii = getattr(getattr(c, "color_animatii", None), "value", "nu") == "da"
		if a.pereche and a.pereche[0] == "personaj" and animatii:
			return A.Afisaj._pana(self, a, acum)
		cand = [acum + A.DORMI_MAXIM_S]
		if self._vremeEcrane:
			cand.append(acum + 10)
		for termen in (a.pana, self.previzualizarePana):
			if termen is not None:
				cand.append(termen)
		if self.recEsuatLa is not None:
			sfarsit = self.recEsuatLa + A.REC_ESUAT_S
			if sfarsit > acum:
				cand.append(sfarsit)
		if self.motorPana is not None:
			cand.append(acum + A.MOTOR_PAS_S)
		if self.mesajul is None:
			r = self._candCiteste(a)
			if r is not None:
				cand.append(r)
		r = self._personajCand(acum)
		if r is not None:
			cand.append(r)
		if self._temaMare() is not None:
			# big theme: time at the minute change, channel and program at the latest at 10 s
			cand.append(acum - acum % 60 + 60.05)
			cand.append(acum + 10)
		id_ = a.intrare.d.id
		if id_.startswith(("canal.", "emisiune.")) or id_ == "evenimente.zap":
			cand.append(acum + 1)
		elif a.pereche and a.pereche[0] in ("alternat", "secventa"):
			cand.append(acum + 2)
		return max(20, int((min(cand) - acum) * 1000 + 0.5))

	def _laInregistrare(self, serviciu, eveniment):
		A.Afisaj._laInregistrare(self, serviciu, eveniment)
		# The REC sign and error do not depend on the character animation.
		self.timer.start(0, True)

	def _puneMesaj(self, id_data, valoare, secunde=None):
		# The current update cannot be covered by volume or zap.
		m = self.mesajul
		if m is not None and m.intrare.d.id == "evenimente.actualizare":
			if id_data != "evenimente.actualizare" and m.pana > self.ceas():
				return False
		if secunde is None:
			secunde = {"evenimente.volum": 2, "evenimente.mut": 2,
				"evenimente.zap": 8, "evenimente.rec": 4}.get(id_data)
		if not A.Afisaj._puneMesaj(self, id_data, valoare, secunde):
			return False
		self._colorValoare = (self.mesajul, valoare)
		return True

	def textAcum(self):
		return self.color_text

	def _iesiDinAsteptare(self):
		self.lumina = None
		A.Afisaj._iesiDinAsteptare(self)

	def opreste(self):
		if hasattr(self, "panou"):
			self.panou.opreste()
		self._cadruOprit = True
		self._cadruCerut = None
		if self.pastreazaLaOprire and self.color_scena:
			from Components import HdsAfisajRandare as R
			s = dict(self.color_scena, pagina="actualizare", progres=None,
				procent=None, valoare="", detaliu=A._("Se scrie"))
			self.color_scena = s
			try:
				self.color_cadru = R.cadru(s, (self.infoColor["latime"], self.infoColor["inaltime"]))
			except OSError as eroare:
				A._jurnal("nu pot pregati cadrul LCD la oprire: %s" % eroare)
			else:
				self.color_revizie = self.color_cadru[2]
				if self.ecran is not None:
					self.ecran.arataCadru(self.color_cadru[1])
		A.Afisaj.opreste(self)
		if K.permite("live", color=True):
			self.live.opreste()
		if self.ecran is not None and not self.pastreazaLaOprire:
			self.session.deleteDialog(self.ecran)
			self.ecran = None


def baraTema(tema, c=None):
	"""Program progress bar in a big theme: only in themes with the current program (HdsAfisajScena.TEME_CU_BARA)
	and after "Colored progress bar" (color_bara)."""
	from Components import HdsAfisajScena as S
	if tema not in S.TEME_CU_BARA:
		return False
	c = A._cfg() if c is None else c
	return getattr(getattr(c, "color_bara", None), "value", "da") == "da"


def _siglaPrevizualizare(motor, ctx):
	"""Picon of the watched channel for preview: the engine's (same cache), otherwise searched the same way."""
	if motor is not None and hasattr(motor, "_sigla"):
		return motor._sigla(motor.ceas())
	try:
		from Tools.PiconResolver import cauta_sigla_fundal as cauta_sigla
		ref = ctx.ref()
		ref = ref.toString() if ref is not None else ""
		return cauta_sigla(ref, nume=ctx.numeServiciu()) if ref else ""
	except Exception:
		return ""


def cadruTema(tema, picon=None, valori=None, marime=None, sigla=None):
	"""How the watched channel looks in a theme ("Display theme") and with the chosen picon: preview from the menu and
	web page, before saving. Does not write to the device."""
	from Components import HdsAfisajRandare as R
	from Components import HdsAfisajScena as S
	if tema not in A.TEME_COLOR:
		raise ValueError("Tema necunoscuta")
	if picon is not None and picon not in A.VALORI["color_picon"]:
		raise ValueError("Pictograma necunoscuta")
	motor = getattr(A, "_afisaj", None)
	if marime is None:
		info = getattr(motor, "infoColor", None) or A.colorInfo() or dict(latime=480, inaltime=320)
		marime = (info["latime"], info["inaltime"])
	valori = valori or A.Valori(getattr(motor, "session", None))
	ctx = valori.ctx
	c = A._cfg()
	if picon is None:
		picon = getattr(getattr(c, "color_picon", None), "value", "nu")
	if sigla is None:
		sigla = _siglaPrevizualizare(motor, ctx) if (tema in S.TEME_CU_PICON or picon != "nu") else ""
	if tema != "orbita":
		s = S.scenaTema(ctx, tema, detalii=dict(imagine=sigla))
		s["bara"] = baraTema(tema, c)
		return R.cadru(s, marime)
	d = D.DUPA_ID.get("canal.numar_nume")
	if d is not None:
		# the reading counts the channel (ctx.number), as in the selection preview
		valori.valoare(d)
	s = S.scena(ctx, "canal.numar_nume", "", None, detalii=dict(imagine=sigla if picon != "nu" else ""))
	if picon in ("singur", "nume_ora") and sigla:
		s.update(pagina="picon", imagine=sigla, stins=False, titlu=s.get("canal", {}).get("nume", ""),
			picon_mode=picon)
	s["bara"] = getattr(getattr(c, "color_bara", None), "value", "da") == "da"
	return R.cadru(s, marime)


def cadruPrevizualizare(alegere="", expresie="", cadru=0, valori=None, tema=None, picon=None):
	"""The only native frame, for LCD, menu, and web; does not write to the device. `tema`/`picon`: how the channel would look with
	the chosen theme and picon (cadruTema)."""
	from Components import HdsAfisajRandare as R
	from Components import HdsAfisajScena as S
	if tema or picon:
		return cadruTema(tema or A.temaColor(), picon, valori)
	motor = getattr(A, "_afisaj", None)
	if not alegere and not expresie and not getattr(motor, "inAsteptare", False):
		satfinder = A.satfinderScena()
		if satfinder is not None:
			info = getattr(motor, "infoColor", None) or A.colorInfo() or dict(latime=400, inaltime=240)
			return R.cadru(satfinder, (info["latime"], info["inaltime"]))
	if not alegere and not expresie and getattr(motor, "ultim", None) == "live":
		raise ValueError("Previzualizarea video este oferita de driver")
	info = getattr(motor, "infoColor", None) or A.colorInfo() or dict(latime=480, inaltime=320)
	marime = (info["latime"], info["inaltime"])
	if not alegere and not expresie and getattr(motor, "color_cadru", None):
		return motor.color_cadru
	valori = valori or A.Valori(getattr(motor, "session", None))
	ctx = valori.ctx
	if expresie:
		e = P.expresie(expresie)
		if e is None:
			raise ValueError("Expresie necunoscuta")
		c = A._cfg()
		animatii = getattr(getattr(c, "color_animatii", None), "value", "nu") == "da"
		poza = pozaExpresie(e, cadru if animatii else 0,
			"400x240" if marime[0] == 400 else "480x320")
		s = S.scena(ctx, "personaj." + expresie, detalii=dict(imagine=poza))
	else:
		d, f = D.alegere(alegere or "ceas.ora:24")
		if d is None:
			raise ValueError("Alegere necunoscuta")
		v = valori.valoare(d)
		per = D.pereche(d, f, v)
		if per is None and d.grupa == D.GRUPA_EVENIMENTE:
			v = D.exemplu(d, f)
			per = D.pereche(d, f, v)
		detalii = dict(valoare=v, format=f.id, titlu=A._(d.eticheta))
		if motor is not None and hasattr(motor, "_sigla"):
			if getattr(getattr(A._cfg(), "color_picon", None), "value", "nu") != "nu":
				detalii["imagine"] = motor._sigla(motor.ceas())
		s = S.scena(ctx, d.id, textColor(per, 0, d.id, f.id), per, detalii=detalii)
	s["bara"] = getattr(getattr(A._cfg(), "color_bara", None), "value", "da") == "da"
	return R.cadru(s, marime)


def vremeDeschisa(ecran, pornita):
	from Components import HdsAfisajTableta as AT
	AT.vremeDeschisa(ecran, pornita)
	motor = getattr(A, "_afisaj", None)
	if not isinstance(motor, Afisaj):
		return
	if pornita:
		motor._vremeEcrane.add(id(ecran))
	else:
		motor._vremeEcrane.discard(id(ecran))
	motor.timer.start(0, True)

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['Afisaj.__init__'])
