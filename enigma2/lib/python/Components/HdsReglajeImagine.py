# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsReglajeImagine.py: brightness, contrast, colors, sharpness, and image noise on boards WITHOUT the HiSilicon
# quality block (/proc/msp/pq): Broadcom (Vu+ 4K, Dreambox DM900/DM920, GigaBlue), HiSilicon 3716MV430 (ZGEMMA
# H8.2H Plus) and any board whose driver has /proc/stb/vmpeg/0/pep_* files. Written from scratch for 0.8.0 (PQ2);
# on boards with /proc/msp/pq, the profile screen from Components/HdsCalitateImagine.py remains.
#
# A SINGLE LOGIC for the screen on the TV (Screens/HdsCalitateImagine.HdsReglajeImagine), web page
# (HdsWebControl/reglaje_imagine_web.py, at /image-quality), and PC tests.
#
# DRIVER: each setting is a file with a hex number (e.g., 00007fff); after writing, "1" in pep_apply puts it into the
# image. Read on ZGEMMA H8.2H Plus (26.11.2026): brightness, contrast, hue, saturation, sharpness = 7fff, pep_apply
# = 00000001. On Viper 4K V20 (HiSilicon 3798MV200) the files exist but are read as empty: nothing from here is offered
# there (it has /proc/msp/pq anyway).
#
# Rules, so as not to break the image on a board not tested by us:
# - a setting is shown only if its file exists AND reads as a hex number (empty or text = hidden);
# - factory values are those read at first interface boot after receiver boot, before any write;
#   kept in /tmp (CALE_FABRICA), so an interface reboot doesn't take what we wrote as "factory";
# - at startup and after video mode change, ONLY settings saved differently than factory are written; without anything saved,
#   nothing is written, not even pep_apply;
# - a write refused by the driver leaves the setting as it was and it is stated on the screen.
#
# Range: "wide" settings (brightness, contrast, saturation, hue, sharpness, dynamic contrast) have 0..ffff
# in the driver, shown as 0..100 (50 = middle: 8000 written, 7fff read, as at boot; see brutDinPozitie). "Small"
# settings (blocks, contour noise, banding, skin, green, blue) have 0..N steps written as such; "switched"
# (oblique lines) has 0 or 1. pep_scaler_sharpness remains for the "Image sharpness" row (AVSwitch.py).
#
# The file imports nothing from enigma2 on load: PC tests load it without a receiver.

import json
import os

RADACINA = "/proc/stb/vmpeg/0"
CALE_PQ = "/proc/msp/pq"
CALE_FABRICA = "/tmp/hds-reglaje-imagine-fabrica.json"
FISIER_APLICA = "pep_apply"
MAX_LAT = 0xffff
PAS_LAT = 2            # on TV and in web: 0, 2, 4 ... 100
INTARZIERE_MOD_MS = 1500   # after a new video mode, the driver needs a little time until it receives the settings

LAT = "lat"
MIC = "mic"
COMUTAT = "comutat"


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: texts are translated upon use."""
	return text


def _t(text):
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _jurnal(text):
	print("[HdsReglajeImagine] %s" % text)


# (key, file in ROOT, type, max step for SMALL/SWITCHED, label, description)
REGLAJE = (
	("luminozitate", "pep_brightness", LAT, 0, N_("Luminozitate"),
		N_("Cât de luminoasă e imaginea.")),
	("contrast", "pep_contrast", LAT, 0, N_("Contrast"),
		N_("Diferența dintre părțile întunecate și cele luminoase.")),
	("saturatie", "pep_saturation", LAT, 0, N_("Saturație"),
		N_("Cât de puternice sunt culorile.")),
	("nuanta", "pep_hue", LAT, 0, N_("Nuanță"),
		N_("Mută culorile spre verde sau spre roșu, pentru fețe naturale.")),
	("claritate", "pep_sharpness", LAT, 0, N_("Claritate"),
		N_("Contururi mai precise după mărirea imaginii. Prea mult face margini albe în jurul obiectelor.")),
	("contrast_dinamic", "pep_dynamic_contrast", LAT, 0, N_("Contrast adaptiv"),
		N_("Receptorul potrivește singur contrastul după fiecare scenă.")),
	("blocuri", "pep_block_noise_reduction", MIC, 5, N_("Pătrățelele compresiei"),
		N_("Șterge marginile pătrățelelor care apar pe canalele cu debit mic.")),
	("contururi", "pep_mosquito_noise_reduction", MIC, 5, N_("Zgomotul de pe contururi"),
		N_("Șterge tremurul din jurul literelor și al marginilor ascuțite.")),
	("dungi", "pep_digital_contour_removal", MIC, 5, N_("Dungile de culoare"),
		N_("Netezește trecerile în trepte dintre culori, pe cer și pe pereți.")),
	("piele", "pep_auto_flesh", MIC, 4, N_("Îmbunătățirea culorilor"),
		N_("Culori mai vii și pielea mai naturală.")),
	("verde", "pep_green_boost", MIC, 4, N_("Verde mai viu"),
		N_("Face iarba și frunzele mai vii.")),
	("albastru", "pep_blue_boost", MIC, 4, N_("Albastru mai viu"),
		N_("Face cerul și apa mai vii.")),
	("linii_oblice", "pep_scaler_vertical_dejagging", COMUTAT, 1, N_("Liniile oblice"),
		N_("Netezește treptele de pe liniile oblice după mărirea imaginii.")),
)
CHEI = tuple(r[0] for r in REGLAJE)
REGLAJ = dict((r[0], r) for r in REGLAJE)


def numarHex(text):
	"""Driver text (e.g., "00007fff\\n") -> number, or None if it is not a hex number between 0 and ffffffff."""
	if text is None:
		return None
	t = text.strip().lower()
	if t.startswith("0x"):
		t = t[2:]
	if not t or len(t) > 8 or any(ch not in "0123456789abcdef" for ch in t):
		return None
	return int(t, 16)


def textHex(n):
	return "%08x" % n


def pozitii(cheie):
	"""Positions shown to user for setting: 0..100 from 2 in 2 (WIDE) or 0..N (SMALL, SWITCHED)."""
	r = REGLAJ[cheie]
	if r[2] == LAT:
		return tuple(range(0, 101, PAS_LAT))
	return tuple(range(0, r[3] + 1))


def textPozitie(cheie, poz, traduce=True):
	"""Position text; translate=False for setting choices (ConfigSelection translates them on display)."""
	t = _t if traduce else N_
	r = REGLAJ[cheie]
	if r[2] == COMUTAT:
		return t("Pornit") if poz else t("Oprit")
	if r[2] == MIC and poz == 0:
		return t("Oprit")
	return str(poz)


def brutDinPozitie(cheie, poz, fabrica_brut=None):
	"""Position -> number written in driver. WIDE: smallest number giving exact position percent in driver that divides
	by 65536 and truncates (measured on ZGEMMA .129: 7fff written = 49 percent, read 7d70; 8000 = 50, read 7fff, as
	at boot; b333 = 70, b332 = 69); above ffff driver keeps ffff. On a driver with 16 true bits it's the same number,
	with at most one unit extra. fabrica_brut remains for old calls (changes nothing)."""
	r = REGLAJ[cheie]
	if r[2] == LAT:
		return min(MAX_LAT, -(-int(poz) * 65536 // 100))
	return int(poz)


def pozitieDinBrut(cheie, brut):
	"""Driver number -> closest shown position (7fff and 7d70 = 50 percent from 2 in 2)."""
	r = REGLAJ[cheie]
	if r[2] == LAT:
		p = int(brut * 100.0 / MAX_LAT + 0.5)
		return max(0, min(100, int(p / float(PAS_LAT) + 0.5) * PAS_LAT))
	return max(0, min(r[3], int(brut)))


class Reglaje(object):
	"""Board state: what settings it has (read once), factory values, what was written now."""

	def __init__(self, radacina=RADACINA, cale_pq=CALE_PQ, cale_fabrica=CALE_FABRICA):
		self.radacina = radacina
		self.cale_pq = cale_pq
		self.cale_fabrica = cale_fabrica
		self.fabrica = {}      # key -> driver number read at startup
		self.scris = {}        # key -> last number written by us (for cancel)
		self.eroare = None     # text of the last refused write, for screen and web
		self._citesteFabrica()
		self.oferit = bool(self.fabrica) and not os.path.exists(self.cale_pq) and not self._areProfiluri()

	def _areProfiluri(self):
		"""Quality driver without its text file but answering at /dev/hi_pq: the profile page is offered instead."""
		try:
			from Components.HdsProfilCuloare import numaiNodul
		except ImportError:
			return False
		return numaiNodul(self.cale_pq)

	# ---- driver

	def cale(self, cheie):
		return os.path.join(self.radacina, REGLAJ[cheie][1])

	def _citesteFisier(self, cale):
		try:
			with open(cale) as f:
				return f.read(64)
		except (IOError, OSError):
			return None

	def citeste(self, cheie):
		return numarHex(self._citesteFisier(self.cale(cheie)))

	def _scrieFisier(self, cale, text):
		try:
			with open(cale, "w") as f:
				f.write(text)
			return True
		except (IOError, OSError) as e:
			_jurnal("%s <- %s: %s" % (cale, text, e))
			return False

	def _citesteFabrica(self):
		"""Factory values: from /tmp if the interface has started before since receiver startup, otherwise
		read now (before any write) and kept in /tmp."""
		pastrate = None
		try:
			with open(self.cale_fabrica) as f:
				pastrate = json.load(f)
		except (IOError, OSError, ValueError):
			pastrate = None
		for cheie in CHEI:
			if not os.path.exists(self.cale(cheie)):
				continue
			acum = self.citeste(cheie)
			if acum is None:
				continue   # empty or text: driver does not process it, not shown
			r = REGLAJ[cheie]
			if acum > (MAX_LAT if r[2] == LAT else r[3]):
				_jurnal("%s: %s e peste gama cunoscuta, nu se arata" % (r[1], hex(acum)))
				continue   # range other than the known one: better hidden than written incorrectly
			if isinstance(pastrate, dict) and isinstance(pastrate.get(cheie), int):
				self.fabrica[cheie] = pastrate[cheie]
			else:
				self.fabrica[cheie] = acum
		if self.fabrica and not isinstance(pastrate, dict):
			try:
				with open(self.cale_fabrica, "w") as f:
					json.dump(self.fabrica, f)
			except (IOError, OSError) as e:
				_jurnal("valorile din fabrica nu s-au pastrat: %s" % e)

	def chei(self):
		"""Board settings, in the order from SETTINGS."""
		return [c for c in CHEI if c in self.fabrica]

	def pozitieFabrica(self, cheie):
		return pozitieDinBrut(cheie, self.fabrica[cheie])

	def scrie(self, valori):
		"""values: {key: position}. Writes the numbers, then pep_apply once. Returns True if the driver received them
		all; a refusal leaves self.error."""
		scrise = False
		bine = True
		self.eroare = None
		for cheie in self.chei():
			if cheie not in valori:
				continue
			brut = brutDinPozitie(cheie, int(valori[cheie]), self.fabrica[cheie])
			if self._scrieFisier(self.cale(cheie), textHex(brut)):
				self.scris[cheie] = brut
				scrise = True
			else:
				bine = False
				self.eroare = _t("Placa nu a primit această valoare.")
		if scrise:
			aplica = os.path.join(self.radacina, FISIER_APLICA)
			if os.path.exists(aplica):
				self._scrieFisier(aplica, "1")
		return bine


_STARE = {"reglaje": None, "timer": None, "citire": False, "inchis": False, "provizoriu": None}


def reglaje():
	if _STARE["reglaje"] is None:
		if _STARE["citire"]:
			return _STARE["provizoriu"]
		_STARE["reglaje"] = Reglaje()
	return _STARE["reglaje"]


def disponibil():
	return reglaje().oferit


# ---------------------------------------------------------------- settings

def initConfig():
	"""config.hds_reglaje.<key>: position, with the board's factory value as default (so only changed
	settings end up in the settings file). Only for board settings; the second call does nothing."""
	from Components.config import config, ConfigSubsection, ConfigSelection
	r = reglaje()
	try:
		sectiune = config.hds_reglaje
	except (AttributeError, KeyError):
		config.hds_reglaje = ConfigSubsection()
		sectiune = config.hds_reglaje
	for cheie in r.chei():
		if cheie in sectiune.dict():
			continue
		alegeri = [(str(p), textPozitie(cheie, p, traduce=False)) for p in pozitii(cheie)]
		setattr(sectiune, cheie, ConfigSelection(default=str(r.pozitieFabrica(cheie)), choices=alegeri))
	return sectiune


def element(cheie):
	from Components.config import config
	return getattr(config.hds_reglaje, cheie)


def valori(salvate=False):
	"""{key: position}: those from the screen (value) or those saved."""
	rez = {}
	for cheie in reglaje().chei():
		e = element(cheie)
		v = e.saved_value if salvate and e.saved_value is not None else (e.default if salvate else e.value)
		rez[cheie] = int(v)
	return rez


def schimbate():
	"""{key: position} only for settings saved other than factory defaults."""
	r = reglaje()
	return dict((c, p) for c, p in valori(salvate=True).items() if p != r.pozitieFabrica(c))


def incearca(cheie=None, poz=None):
	"""Preview: setting (or all on screen) written on the fly, not saved."""
	if cheie is not None:
		element(cheie).value = str(poz)
		return reglaje().scrie({cheie: int(poz)})
	# All rows on screen or web: only those moved from factory or already written by us.
	r = reglaje()
	return r.scrie(dict((c, p) for c, p in valori().items() if c in r.scris or p != r.pozitieFabrica(c)))


def salveaza():
	from Components.config import configfile
	for cheie in reglaje().chei():
		element(cheie).save()
	configfile.save()
	return reglaje().scrie(dict((c, p) for c, p in valori().items() if c in reglaje().scris or
		p != reglaje().pozitieFabrica(c)))


def anuleaza():
	"""Restore saved: screen reverts to saved values and driver receives only what we wrote differently."""
	r = reglaje()
	salvate = valori(salvate=True)
	for cheie in r.chei():
		element(cheie).value = str(salvate[cheie])
	deScris = dict((c, salvate[c]) for c in list(r.scris) if r.scris[c] != brutDinPozitie(c, salvate[c], r.fabrica[c]))
	if deScris:
		r.scrie(deScris)
	return True


def implicite(salveaza_acum=True):
	"""Factory values: on screen, saved and written to driver (only those changed by us)."""
	r = reglaje()
	for cheie in r.chei():
		element(cheie).value = str(r.pozitieFabrica(cheie))
	deScris = dict((c, r.pozitieFabrica(c)) for c in list(r.scris) if r.scris[c] != r.fabrica[c])
	if salveaza_acum:
		from Components.config import configfile
		for cheie in r.chei():
			element(cheie).save()
		configfile.save()
	if deScris:
		r.scrie(deScris)
	return True


def aplicaSalvate():
	"""At boot and after a new video mode: only settings saved other than factory defaults."""
	if not disponibil():
		return False
	s = schimbate()
	if not s:
		return False
	reglaje().scrie(s)
	_jurnal("puse la loc: %s" % ", ".join("%s=%s" % (c, p) for c, p in sorted(s.items())))
	return True


def dupaModVideo():
	"""Called from VideoOutput.apply after a video mode received by driver: settings are applied again, after INTARZIERE_MOD_MS."""
	if _STARE["reglaje"] is None or not _STARE["reglaje"].oferit:
		return
	try:
		if not schimbate():
			return
	except Exception:
		return
	try:
		from enigma import eTimer
	except ImportError:
		aplicaSalvate()
		return
	if _STARE["timer"] is None:
		_STARE["timer"] = eTimer()
		_STARE["timer"].callback.append(aplicaSalvate)
	_STARE["timer"].start(INTARZIERE_MOD_MS, True)


def _publicaPornirea(r):
	"""At interface startup: reading the board (before any write), SystemInfo, settings, saved settings."""
	_STARE["reglaje"] = r
	try:
		from Components.SystemInfo import SystemInfo
		SystemInfo["HdsReglajeImagine"] = r.oferit
	except ImportError:
		pass
	if not r.oferit:
		return r
	initConfig()
	try:
		from Components import HdsCautaSetari
		HdsCautaSetari.inregistreaza("hds_reglaje_imagine", RANDURI_CAUTARE)
	except Exception as e:
		_jurnal("Caută setări: %s" % e)
	aplicaSalvate()
	return r


def citestePlaca():
	"""MNV1812A: the board read in the boot stage, before the interface (nothing waits for it there), so the menu row
	(SystemInfo["HdsReglajeImagine"]) is known before the submenus are built; porneste() then publishes the rest from
	this read, without a second one. While the read on the thread runs (porneste already called), nothing is done."""
	if _STARE["reglaje"] is None and _STARE["citire"]:
		return None
	r = reglaje()
	from Components.SystemInfo import SystemInfo
	SystemInfo["HdsReglajeImagine"] = r.oferit
	return r


def porneste():
	"""Initial reading of driver nodes does not hold the interface thread."""
	if _STARE["reglaje"] is not None:
		return _publicaPornirea(_STARE["reglaje"])
	if _STARE["citire"]:
		return _STARE["provizoriu"]
	try:
		from twisted.internet import reactor
	except ImportError:
		return _publicaPornirea(reglaje())
	provizoriu = Reglaje.__new__(Reglaje)
	provizoriu.radacina, provizoriu.cale_pq, provizoriu.cale_fabrica = RADACINA, CALE_PQ, CALE_FABRICA
	provizoriu.fabrica, provizoriu.scris, provizoriu.eroare, provizoriu.oferit = {}, {}, None, False
	_STARE.update(citire=True, provizoriu=provizoriu)

	def gata(r, eroare):
		_STARE["citire"] = False
		if _STARE["inchis"]:
			return
		if eroare is not None:
			_jurnal("citirea placii: %s" % type(eroare).__name__)
			return
		_publicaPornirea(r)

	def lucru():
		r = eroare = None
		try:
			r = Reglaje()
		except Exception as e:
			eroare = e
		reactor.callFromThread(gata, r, eroare)

	try:
		reactor.addSystemEventTrigger("before", "shutdown", lambda: _STARE.update(inchis=True))
		reactor.callInThread(lucru)
	except Exception as e:
		_STARE["citire"] = False
		_jurnal("citirea placii pe fir: %s" % type(e).__name__)
	return provizoriu


# Screen rows for "Search settings" (Components/HdsCautaSetari.register): text, setting, words.
RANDURI_CAUTARE = (
	(N_("Luminozitate"), "", ""),
	(N_("Contrast"), "", ""),
	(N_("Saturație"), "", N_("culori")),
	(N_("Claritate"), "", N_("claritate imagine ascuțire")),
	(N_("Reducerea zgomotului"), "", N_("zgomot purici")),
)
