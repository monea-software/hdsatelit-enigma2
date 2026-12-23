# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# PositionerSetup.py — Satellite angle calculator + motor alignment assistant.
# Own 100% code, written from scratch. Azimuth/elevation/skew formulas for
# geostationary satellites are standard public math (spherical geometry), common
# to any such calculator, not code copied from any Enigma2 distribution. Verified
# against the value measured on the Amiko Viper 4K receiver
# (Bucharest approx 45.300N/23.270E towards
# Astra 19.2E -> Expected azimuth 185.72 degrees; the formula below gives 185.72).
#
# This screen moves NOTHING — it is just a calculator and text guide. Real motor
# movement (DiSEqC 1.2/USALS) remains in NimManager/sec.cpp, as before; the OSD
# banner with the rotating antenna is already Dish.py (InfoBarDish).

from math import radians, degrees, sin, cos, tan, atan, sqrt

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.config import config, ConfigSubsection, ConfigInteger, getConfigListEntry
from Components.Sources.StaticText import StaticText
from Components.NimManager import nimmanager

RAZA_PAMANT_KM = 6378.14
RAZA_ORBITA_GEO_KM = 42164.0


def initConfigPositioner():
	# HDSatelit: hasattr(config, ...) is NOT safe -- ConfigSubsection.__getattr__
	# throws KeyError (not AttributeError) for a missing key, and hasattr() from Python 3
	# catches only AttributeError. See HdsWebControl/plugin.py for the full explanation.
	if "hds_positioner" not in config.content.items:
		config.hds_positioner = ConfigSubsection()
		# Default Romania (same values as USALS default in NimManager).
		config.hds_positioner.lat = ConfigInteger(default=453, limits=(-900, 900))   # grade * 10 (45.3N)
		config.hds_positioner.lon = ConfigInteger(default=233, limits=(-1800, 1800))  # grade * 10 (23.3E)
	if "satelit" not in config.hds_positioner.content.items:
		config.hds_positioner.satelit = ConfigInteger(default=-1, limits=(-1, 3599))


def satelitiCalculator(loc=None):
	"""List useful to the calculator: satellites visible or configured on tuners."""
	if loc is None:
		from Components import HdsLocul
		loc = HdsLocul.grade()
	configurati = set()
	for nim in getattr(nimmanager, "nim_slots", ()):
		try:
			configurati.update(int(s[0]) for s in nimmanager.getSatListForNim(nim.slot))
		except (AttributeError, TypeError, ValueError, KeyError):
			continue
	rez = []
	for sat in nimmanager.satList:
		if len(sat) < 2:
			continue
		poz = int(sat[0])
		grade = orbpozToGrade(poz)
		if loc is None or poz in configurati or calculeazaUnghiuri(loc[0], loc[1], grade)[1] > 0:
			rez.append((grade, sat[1]))
	return sorted(rez, key=lambda x: x[0])


def satelitCalculator(lista, loc=None):
	"""Last choice, then current service/antenna, then location longitude."""
	initConfigPositioner()
	pozitii = [int(round(g * 10)) % 3600 for g, _n in lista]
	ales = config.hds_positioner.satelit.value
	if ales in pozitii:
		return pozitii.index(ales)
	try:
		import NavigationInstance
		service = NavigationInstance.instance.getCurrentService()
		tp = service.frontendInfo().getAll(True) or {}
		ales = tp.get("orbital_position") if tp.get("tuner_type", "DVB-S").startswith("DVB-S") else None
		if ales in pozitii:
			return pozitii.index(ales)
	except (AttributeError, TypeError, KeyError):
		pass
	try:
		from Components.HdsMotorComenzi import comenzi
		ales = comenzi().orbitalCurent()
		if ales in pozitii:
			return pozitii.index(ales)
	except (AttributeError, TypeError, KeyError):
		pass
	if loc is None:
		from Components import HdsLocul
		loc = HdsLocul.grade()
	lon = loc[1] if loc is not None else 0
	return min(range(len(lista)), key=lambda i: abs((lista[i][0] - lon + 180) % 360 - 180)) if lista else 0


def memoreazaSatelitCalculator(orbital):
	initConfigPositioner()
	poz = int(orbital)
	if poz not in [int(round(g * 10)) % 3600 for g, _n in satelitiCalculator()]:
		return False
	from Components.config import configfile
	e = config.hds_positioner.satelit
	if e.value != poz or str(e.saved_value) != str(poz):
		e.value = poz
		e.save()
		configfile.save()
	return True


def orbpozToGrade(orbpos):
	"""Converts orbpos Enigma2 (tenths of degree, 0-3599, East 0-1800, West 1801-3599) into signed degrees (East +, West -)."""
	if orbpos > 1800:
		return -(3600 - orbpos) / 10.0
	return orbpos / 10.0


def calculeazaUnghiuri(lat_grade, lon_grade, sat_lon_grade):
	"""Azimuth (0=North, 90=East, 180=South, 270=West), Elevation and Skew (degrees), for geostationary satellite."""
	lat = radians(lat_grade)
	dlon = radians(sat_lon_grade - lon_grade)

	# Elevatie
	cos_el = cos(lat) * cos(dlon)
	numitor = sqrt(max(1e-9, 1 - cos_el * cos_el))
	elevatie = degrees(atan((cos_el - RAZA_PAMANT_KM / RAZA_ORBITA_GEO_KM) / numitor))

	# Azimuth (standard formula for observer's reference hemisphere)
	if lat == 0:
		azimut = 90.0 if dlon > 0 else 270.0
	else:
		a = degrees(atan(abs(tan(dlon)) / sin(abs(lat))))
		if lat_grade >= 0:  # emisfera nordica
			azimut = (180 - a) if sat_lon_grade > lon_grade else (180 + a)
		else:  # emisfera sudica
			azimut = a if sat_lon_grade > lon_grade else (360 - a)

	# LNB Skew (standard approximation, LNB head rotation angle relative to vertical)
	skew = 0.0 if lat == 0 else degrees(atan(sin(dlon) / tan(lat)))

	return azimut, elevatie, skew


def N_(text):
	return text


# the 16 compass directions, from 22,5 in 22,5 degrees, starting from north: (abbreviation, word)
DIRECTII = (
	(N_("N"), N_("nord")), (N_("NNE"), N_("nord-nord-est")), (N_("NE"), N_("nord-est")), (N_("ENE"), N_("est-nord-est")),
	(N_("E"), N_("est")), (N_("ESE"), N_("est-sud-est")), (N_("SE"), N_("sud-est")), (N_("SSE"), N_("sud-sud-est")),
	(N_("S"), N_("sud")), (N_("SSV"), N_("sud-sud-vest")), (N_("SV"), N_("sud-vest")), (N_("VSV"), N_("vest-sud-vest")),
	(N_("V"), N_("vest")), (N_("VNV"), N_("vest-nord-vest")), (N_("NV"), N_("nord-vest")), (N_("NNV"), N_("nord-nord-vest")),
)


def directie(azimut):
	"""Azimuth (degrees, 0 = north) -> (abbreviation, word) translated, for compass."""
	i = int(((azimut % 360) + 11.25) // 22.5) % 16
	return _(DIRECTII[i][0]), _(DIRECTII[i][1])


def puncteCardinale():
	"""N, E, S, W in menu language (web page compass)."""
	return [_(DIRECTII[i][0]) for i in (0, 4, 8, 12)]


def directieInCuvinte(azimut, elevatie, numar=None):
	"""What the user does with the dish, in one sentence: direction and elevation. `numar` writes the angle in the menu
	language (Components.HdsGrade.numar); without it, one decimal place."""
	if elevatie <= 0:
		return _("Satelitul e sub orizont din locul acesta: nu se poate prinde.")
	prescurtare, cuvant = directie(azimut)
	scrie = numar or (lambda x, z: "%.*f" % (z, x))
	return _("Îndreaptă antena spre %s (%s, %s°), la %s° deasupra orizontului.") % (
		cuvant, prescurtare, scrie(azimut, 0), scrie(elevatie, 0))


# Compass drawn on the TV (INB, 15.11.2026; TODO 14.11 22:14): same compass as on web page /antenna/calculator (scanare_web.py,
# busola()): north at the top, arrow pointing to the satellite; next to it, elevation (quarter-circle from horizon
# upwards) and LNB skew seen from behind the dish. Opaque colors from theme HDSatelit (hdsPanelDialog, hdsText, hdsText2).
BUSOLA_CULORI = {
	"fond": 0x10162A, "inel": 0x5A6478, "liniute": 0x8A94A8, "text": 0xF2F4F8, "text2": 0xC9D2E3,
	"sageata": 0x2E8BFF, "orizont": 0x6B7A90, "lnb": 0xF5C518,
}


def _peBusola(cx, cy, azimut, raza):
	"""compass point at `azimut` (0 = north, top; 90 = east, right), as x/y from the web page SVG"""
	u = radians(azimut)
	return cx + sin(u) * raza, cy - cos(u) * raza


def deseneazaBusola(panza, latime, inaltime, azimut=None, elevatie=None, skew=None, puncte=None, font=None,
		numar=None, aliniere=0, culori=BUSOLA_CULORI):
	"""Draws the compass, elevation, and LNB skew on `panza` (CanvasSource or a test canvas with the same methods). `latime`
	and `inaltime` = actual canvas size in pixels. `azimut` None = background only (location not set). `font(marime)`
	provides the font for letters and labels (None = drawing without letters); `numar(x, zecimale)` writes the angle in
	the menu language (Components.HdsGrade.numar); `aliniere` = writeText flags for centered text. Satellite
	below horizon: compass without arrow, elevation, or LNB (like the web page, which does not draw the compass)."""
	c = culori
	scrie = numar or (lambda x, z: "%.*f" % (z, x))
	panza.clear()
	panza.fill(0, 0, int(latime), int(inaltime), c["fond"])
	if azimut is None or latime <= 0 or inaltime <= 0:
		panza.flush()
		return

	def text(x, y, l, i, culoare, sir, marime):
		f = font(max(1, int(round(marime)))) if font else None
		if f is not None and sir:
			panza.writeText(int(round(x)), int(round(y)), int(round(l)), int(round(i)), culoare, c["fond"], f, sir, aliniere)

	# compass: a square on the left, equal to the canvas height
	zona = min(float(inaltime), latime * 0.4)
	cx, cy = zona / 2.0, inaltime / 2.0
	r = zona / 2.0 - max(4.0, zona * 0.04)
	panza.drawRing(cx, cy, r, max(1.5, r * 0.02), c["inel"])
	for i in range(16):
		lung = r * (0.12 if i % 4 == 0 else 0.06)
		x0, y0 = _peBusola(cx, cy, i * 22.5, r - lung)
		x1, y1 = _peBusola(cx, cy, i * 22.5, r)
		panza.drawLine(x0, y0, x1, y1, max(1.0, r * 0.015), c["liniute"])
	litere = puncte if puncte and len(puncte) == 4 else ["N", "E", "S", "V"]
	cutie = r * 0.34
	for i, litera in enumerate(litere):
		x, y = _peBusola(cx, cy, i * 90.0, r * 0.74)
		text(x - cutie / 2.0, y - cutie / 2.0, cutie, cutie, c["text"] if i == 0 else c["text2"], litera, r * 0.2)
	vizibil = elevatie is not None and elevatie > 0
	if vizibil:
		vx, vy = _peBusola(cx, cy, azimut, r * 0.6)
		panza.drawLine(cx, cy, vx, vy, max(2.0, r * 0.05), c["sageata"])
		panza.fillCircle(vx, vy, max(3.0, r * 0.08), c["sageata"])
	panza.fillCircle(cx, cy, max(2.0, r * 0.04), c["text"])

	if not vizibil:
		panza.flush()
		return

	# elevation: quarter-circle in the bottom corner, horizon at the bottom, radius towards the satellite
	rest = latime - zona
	lz = rest / 2.0
	eticheta = inaltime * 0.26
	marime = inaltime * 0.085
	ox, oy = zona + lz * 0.12, inaltime - eticheta
	re = max(4.0, min(lz * 0.76, oy - inaltime * 0.08))
	panza.drawLine(ox, oy, ox + re, oy, max(1.5, re * 0.015), c["orizont"])
	panza.drawLine(ox, oy, ox, oy - re, max(1.0, re * 0.01), c["inel"])
	panza.drawArc(ox, oy, re, max(1.5, re * 0.015), 270.0, 90.0, c["inel"], 0)
	u = radians(max(0.0, min(90.0, elevatie)))
	ex, ey = ox + cos(u) * re, oy - sin(u) * re
	panza.drawArc(ox, oy, re * 0.32, max(2.0, re * 0.03), 360.0 - degrees(u), degrees(u), c["sageata"], 0)
	panza.drawLine(ox, oy, ex, ey, max(2.0, re * 0.04), c["sageata"])
	panza.fillCircle(ex, ey, max(3.0, re * 0.06), c["sageata"])
	text(zona, oy + inaltime * 0.02, lz, marime * 1.3, c["text2"], _("Elevație"), marime)
	text(zona, oy + inaltime * 0.02 + marime * 1.3, lz, marime * 1.3, c["text"], scrie(elevatie, 1) + "°", marime)

	# LNB seen from behind the dish: head circle and its bar, rotated with the skew (positive = counter-clockwise, as seen
	# from behind the dish towards a satellite located to the east); thin line = position without rotation
	lx = zona + lz + lz / 2.0
	ly = (inaltime - eticheta) / 2.0 + inaltime * 0.04
	rl = max(4.0, min(lz * 0.22, (inaltime - eticheta) * 0.3))
	panza.drawLine(lx - rl * 1.9, ly, lx + rl * 1.9, ly, max(1.0, rl * 0.03), c["orizont"])
	panza.drawRing(lx, ly, rl, max(1.5, rl * 0.06), c["inel"])
	a = radians(-(skew or 0.0))
	dx, dy = cos(a) * rl * 1.6, sin(a) * rl * 1.6
	panza.drawLine(lx - dx, ly - dy, lx + dx, ly + dy, max(3.0, rl * 0.16), c["lnb"])
	panza.fillCircle(lx, ly, max(2.0, rl * 0.12), c["text"])
	text(zona + lz, oy + inaltime * 0.02, lz, marime * 1.3, c["text2"], _("Rotirea LNB-ului (skew)"), marime)
	text(zona + lz, oy + inaltime * 0.02 + marime * 1.3, lz, marime * 1.3, c["text"],
		u"%s%s°  %s" % ("+" if (skew or 0) > 0 else "", scrie(skew or 0.0, 1), _("privit din spatele antenei")), marime * 0.8)
	panza.flush()


class HdsPositionerSetup(Screen, ConfigListScreen):
	# HDSatelit (found via grep on `<screen name="..."` in skin.xml): class
	# was named `PositionerSetup`, a
	# name that COLLIDED with `<screen name="PositionerSetup">` already existing in skin.xml
	# ("list"/"Lock"/"lock_off" widgets, STOCK motor control screen DiSEqC -- nothing that uses the custom calculator,
	# "config"/"result"/"guide"/"key_red"/"key_green"). Renamed `Hds...`, same pattern as
	# HdsSoftwareUpdate/TempFanControl/HdsLogManager/HdsButtonSetup.
	skin = """
	<screen name="HdsPositionerSetup" resolution="1920,1080" position="center,center" size="1000,820" title="Calculator de unghiuri">
		<widget name="config" position="30,30" size="940,110" scrollbarMode="showOnDemand" font="Regular;24" secondfont="Regular;16" itemHeight="42" />
		<widget source="rezultat" render="Label" position="30,150" size="940,120" font="Regular;26" />
		<widget source="busola" render="Canvas" position="30,280" size="940,300" />
		<widget source="ghid" render="Label" position="30,590" size="940,160" font="Regular;20" />
		<widget source="key_red" render="Label" position="30,760" size="260,40" zPosition="1" font="Regular;22" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
		<widget source="key_green" render="Label" position="310,760" size="260,40" zPosition="1" font="Regular;22" halign="center" valign="center" backgroundColor="#1f771f" transparent="0" />
	</screen>
	"""

	def __init__(self, session):
		Screen.__init__(self, session)
		ConfigListScreen.__init__(self, [], session=session)
		# title as the menu row (Angle calculator, translated into all languages)
		self.setTitle(_("Calculator de unghiuri"))
		initConfigPositioner()

		# Actual satellite list from lamedb/satellites.xml already loaded by nimmanager (no invented custom data).
		# Entries in nimmanager.satList have more than two fields (position, name, flags): take the first two
		self._sateliti = satelitiCalculator()
		if not self._sateliti:
			self._sateliti = [(19.2, _("Astra (implicit, nicio listă de sateliți încărcată)"))]
		self._index_sat = satelitCalculator(self._sateliti)
		self.onClose.append(self._memoreazaSatelit)

		self["rezultat"] = StaticText("")
		# drawn compass (deseneazaBusola): eCanvas canvas, redrawn at every calculation
		from Components.Sources.CanvasSource import CanvasSource
		self["busola"] = CanvasSource()
		# second row opens Antenna setup (request AS535, 06.12.2026: the user with a motor arrived here, not there, and in Arabic the
		# guide named the screen differently than the menu)
		self["ghid"] = StaticText(_(
			"Locul tău e locul antenei, același pentru motorul USALS: OK pe primul rând îl schimbă (țara și orașul "
			"sau coordonatele). Satelitul se alege cu Galben/Albastru, iar azimutul, elevația și skew-ul se calculează "
			"pe loc. Ecranul e doar calculator: antena se mișcă din Rotirea antenei, cu OK pe al doilea rând."))
		self["key_red"] = StaticText(_("Înapoi"))
		self["key_green"] = StaticText(_("Recalculează"))

		self["actiuni"] = ActionMap(
			["OkCancelActions", "ColorActions"],
			{
				"ok": self._alegeLocul,
				"cancel": self.close,
				"red": self.close,
				"green": self._recalculeaza,
				"yellow": self._satelitAnterior,
				"blue": self._satelitUrmator,
			}, -2)

		# location: the unique dish location (Components/HdsLocul.py), not a copy of the calculator; the row only shows it, OK changes
		# it. Import here: /antenna web page (scanare_web) loads the module only for calculeazaUnghiuri.
		from Components.config import ConfigSelection, NoSave
		self._loc = NoSave(ConfigSelection([("loc", "")], "loc"))
		self._motor = NoSave(ConfigSelection([("motor", _("Deschide"))], "motor"))
		self.list = [getConfigListEntry(_("Locul tău"), self._loc), getConfigListEntry(_("Rotirea antenei"), self._motor)]
		self._scrieLoc()
		self["config"].list = self.list
		self["config"].onSelectionChanged.append(self._recalculeaza)
		self.onLayoutFinish.append(self._recalculeaza)

	def _scrieLoc(self):
		from Components import HdsLocul
		self._loc.setChoices([("loc", HdsLocul.textLoc())], "loc")
		try:
			self["config"].invalidateCurrent()
		except Exception:
			pass

	def _alegeLocul(self):
		curent = self["config"].getCurrent()
		if curent is not None and curent[1] is getattr(self, "_motor", None):
			# „Antenna setup" row: the screen that moves the motor (step, 0 position, stored positions, limits, signal)
			from Screens.HdsDishMotor import HdsDishMotorEcran
			self.session.open(HdsDishMotorEcran)
			return
		from Screens.HdsLocul import deschide

		def gata(schimbat):
			self._scrieLoc()
			self._recalculeaza()
		deschide(self.session, gata)

	def _satelitAnterior(self):
		if self._sateliti:
			self._index_sat = (self._index_sat - 1) % len(self._sateliti)
			self._recalculeaza()

	def _memoreazaSatelit(self):
		if self._sateliti:
			memoreazaSatelitCalculator(int(round(self._sateliti[self._index_sat][0] * 10)) % 3600)

	def _satelitUrmator(self):
		if self._sateliti:
			self._index_sat = (self._index_sat + 1) % len(self._sateliti)
			self._recalculeaza()

	def _recalculeaza(self):
		# satellite position and angles in the menu language (letters and decimal separator): Components/HdsGrade.py
		from Components import HdsGrade, HdsLocul
		sat_lon, sat_nume = self._sateliti[self._index_sat]
		loc = HdsLocul.grade()
		if loc is None:
			self["rezultat"].setText("%s\n%s" % (_("Locul antenei nu e stabilit. Apasă OK și alege țara și orașul."),
				_("Satelit: %s (%s)") % (sat_nume, HdsGrade.pozitie(sat_lon))))
			self._deseneazaBusola(None, None, None)
			return
		lat, lon = loc
		az, el, skew = calculeazaUnghiuri(lat, lon, sat_lon)
		self["rezultat"].setText(_(
			"Satelit: %s (%s)\n"
			"Azimut: %s grade  |  Elevație: %s grade  |  Skew LNB: %s grade") % (
			sat_nume, HdsGrade.pozitie(sat_lon), HdsGrade.numar(az, 1), HdsGrade.numar(el, 1), HdsGrade.numar(skew, 1))
			+ "\n" + directieInCuvinte(az, el, HdsGrade.numar))
		self._deseneazaBusola(az, el, skew)

	def _marimePanza(self):
		"""actual size of the compass canvas (after skin and its scaling), or None before placement"""
		for e in getattr(self["busola"], "downstream_elements", ()):
			inst = getattr(e, "instance", None)
			if inst is not None:
				m = inst.size()
				if m.width() > 0 and m.height() > 0:
					return m.width(), m.height()
		return None

	def _deseneazaBusola(self, az, el, skew):
		"""compass, elevation, and LNB on the canvas; font set from code follows Text size (Components/HdsMarireText)"""
		m = self._marimePanza()
		if m is None:
			return
		from Components import HdsGrade
		from enigma import RT_HALIGN_CENTER, RT_VALIGN_CENTER

		def font(marime):
			try:
				import skin
				from Components import HdsMarireText as MT
				try:
					familie = skin.fontHds("Regular")
				except Exception:
					familie = "Regular"
				return MT.fontCod(familie, marime)
			except Exception:
				return None
		try:
			deseneazaBusola(self["busola"], m[0], m[1], az, el, skew, puncteCardinale(), font, HdsGrade.numar,
				RT_HALIGN_CENTER | RT_VALIGN_CENTER)
		except Exception as e:
			print("[HdsPositionerSetup] busola: %s" % e)
