# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDishMotor.py - what is seen on the TV while the antenna rotates.
#
# Replaces the small frame in the top left (Screens/Dish.py, a single blinking picture) with a panel showing:
# direction, where it starts and where it goes (degrees and satellite names), current estimated position,
# how much is left to go, a progress bar, and a drawn antenna that rotates with the motor.
#
# All figures come from the true state of the motor (Components/HdsMotorStare.py, which takes them from
# eDVBSatelliteEquipmentControl). Position during movement is NOT reported by any motor, so it is estimated
# between departure and arrival and "estimated" is written on the screen. Nothing is a blind animation.
#
# The drawing is made with eCanvas (Components/Sources/CanvasSource.py + Renderer/Canvas.py) and shapes smoothed from the
# kernel (lib/gdi/desennetezit.cpp: lines, arcs, rings, circles, and polygons with smooth edges, no squares): without any
# new picture in the image. Skin HDSatelit is not touched from this file;
# the screen carries its own skin, inline, scaled with Tools/ScaledSkin.py like other proprietary screens.
#
# the "Antenna Rotation" screen (HdsDishMotorEcran) receives DiSEqC 1.2 commands
# (Components/HdsMotorComenzi.py) in a band below the panel; the top panel remains the one from before. The automatic panel stays
# hidden while the screen is open (otherwise the same drawing would appear twice), and when the target of a movement is unknown
# (step, movement without stop) the direction arrow is drawn instead of the old arc left on the canvas.
#
# satellites are points on the vault, departure
# (violet) and target (gold) larger with degrees written next to them, wide antenna in the center that rotates, signal radius
# a cone sharp at the satellite and wide at the antenna. The SVG drawing on the /motor web page has the same shape.
#
# 0.7.4 (forum, subject 795: Vu+ Solo4K, command to the motor left on another tuner jack, motor did not move): the
# automatic panel stayed practically all the time on screen and was drawn over menus. Its closing times were calculated
# only from a stop, and while the kernel says the motor is moving it had no limit; command resumption (arrival net,
# Components/HdsMotorPozitie.py, at stop + 11,5 s) and each zap started another move. Now, only at the automatic panel:
#   - the first stop without signal is shown as long as the state lasts (6 s, 15 s with cable prompt), then the panel no longer
#     appears for any move until an arrival with signal (_followsNoSignal); Antenna rotation and the web page show everything;
#   - EXIT hides it anytime, until the motor is stationary again; zap and motor are not affected;
#   - as long as another screen is over the bar (menu, channel list, settings) the panel is hidden (hdsInFata, from InfoBarDish);
#   - a mistake in a tick no longer leaves it frozen on the screen: the clock always restarts.

import math

import re

from .Screen import Screen
from .ChoiceBox import ChoiceBox
from .InputBox import InputBox
from .MessageBox import MessageBox
from Components.ActionMap import ActionMap
from Components.config import config
from Components.Input import Input
from Components.Sources.CanvasSource import CanvasSource
from Components.Sources.StaticText import StaticText
from Components.Label import Label
from Components.HdsMotorStare import gradeText, secundeText, stareMotor, panou_automat_oprit, panouAutomatAscuns, satelitiPeArc, istoricTinta, desenDinSpate, boltaVizibila, unghiPeBolta, pozitiiCuCanale
try:
	from Components.HdsMotorStare import elevatieDesen
except ImportError:
	elevatieDesen = lambda: 0.0
from Components import HdsGrade
from Components import HdsMarireText as MT
from Tools.ScaledSkin import LAYOUT_WIDTH, scaledSkin

from enigma import eTimer, ePoint, eSize, getDesktop, RT_HALIGN_CENTER, RT_HALIGN_LEFT, RT_HALIGN_RIGHT, RT_VALIGN_CENTER

# how often it is redrawn. The motor moves at ~0,5 degrees per second, so 4 frames per second are already smooth; more
# often would load the receiver for nothing (measured in emulator).
MS_IN_MISCARE = 500
# how often we check if any movement has started, while the screen is hidden
MS_IN_ASTEPTARE = 1000
# after arrival, the bar and antenna reach the end smoothly in ~1,2 s (Components/HdsMotorViteza.ALUNECARE_S): then more often, so
# the transition is seen smoothly and not in two steps
MS_IN_ALUNECARE = 200
# how long a command message remains in the strip (errors remain until the next command)
MESAJ_S = 8
# automatic panel after a move finished without signal (_followsNoSignal): NORMAL = as before; MESSAGE = shows the stop without
# signal as long as the state lasts; QUIET = no longer shown for any move, until an arrival with signal
NORMAL, MESAJ, LINISTIT = "normal", "mesaj", "linistit"


def _repausSigur():
	"""HdsMotorStare.rest() (PRF0212C); an image without it: False, so stareMotor() at every tick, as before"""
	try:
		from Components.HdsMotorStare import repaus
	except ImportError:
		return False
	return repaus()
# EXIT on the automatic panel: before the bar (ShowHideActions 1) and the black screen message (-1), only while the panel is visible
PRIO_IESIRE = -2

# canvas (coordinates inside it, at layout width 1280). Shape: satellites are
# points on the vault, of a different color than it and slightly thicker; departure and target each have their own color and are
# slightly larger, with degrees written next to them; wide antenna sits in the center and rotates; signal radius is a cone sharp
# at the satellite and wide at the antenna. The center and radius of the vault are chosen so the dish turned horizontally does
# not touch the bottom bar, and the labels above the vault fit in the canvas. The SVG drawing on the /motor web page
# (Plugins/Extensions/HdsWebControl/antena_web.py, draw function) has the same figures, so it looks the same.
PANZA_L, PANZA_I = 860, 250
CENTRU_X, CENTRU_Y = 430, 192
RAZA = 156
MARGINE_GRADE = 4.0          # how much space we leave to the left and right of the antenna path
# ends: the dish is a thick arc from the circle with radius TALER_RAZA, with the middle at TALER_DEPARTE from the hub, opened
# with TALER_DESCHIDERE degrees on each side of the axis; LNB sits in the focus, at half the radius, in front of the dish
TALER_DEPARTE = 16
TALER_RAZA = 40
TALER_DESCHIDERE = 50.0
TALER_GROS = 8
# points on the vault (radii) and labels with the departure and target degrees
PUNCT_SATELIT = 4.5
PUNCT_PLECARE = 6.5
PUNCT_TINTA = 7.0
ETICHETA_L, ETICHETA_I = 86, 24
ETICHETA_FONT = 19
# progress bar: a capsule under the antenna
BARA_Y, BARA_GROS = 235, 12

FOND = 0x101820
ARC = 0x2d4356
ARC_FACUT = 0x38b6ff
SATELIT = 0x6f8ba3           # other satellites on the vault
PLECARE = 0xb99cff
TINTA = 0xffc250
TINTA_INEL = 0x80ffc250      # top byte is transparency (0 = opaque, as in skin): ring around the target
ANTENA = 0xf2f6fa
BRAT = 0xbfd4e6
BARA_FOND = 0x1b2836
BARA = 0x38b6ff
BARA_GATA = 0x4ad991
# signal radius, two layers with the tip in the same place: the wide one, fainter, up to the edges of the dish, and the
# narrow one, brighter, up to its middle. Blue while the antenna moves, gold when it has reached the target.
CON_MERS = (0xc038b6ff, 0x9038b6ff)
CON_SOSIT = (0xb8ffc250, 0x80ffc250)
# entire vault (established location; HdsMotorStare.boltaVizibila): satellites outside (below the horizon or beyond a motor limit)
# are red rings; those below the horizon stay below the horizon line, on their side, at most SUB_ORIZONT_MAX degrees on the circle
# (above the bottom bar); vault ends have the degrees of the satellite at the end (its horizon, with the "Minimum elevation in rotation
# drawing" setting, practical limit of the antenna; HdsMotorStare.elevatieDesen), south and limits have a short mark each
AFARA = 0xff6b6b
CAPAT = 0x8aa2b8
LIMITA = 0xffa040
SUB_ORIZONT_MAX = 8.0


def _parte(jos, sus, grade):
	"""fraction of the path: 0 = left end (west), 1 = right end (east)"""
	parte = 0.5 if sus <= jos else (grade - jos) / (sus - jos)
	return min(1.0, max(0.0, parte))


def _unghi(parte, din_spate=False):
	"""angle on screen, in degrees, like at eCanvas and as in SVG (0 = right, positive clockwise with y down):
	180 = west (left), 270 = top, 360 = east (right). `din_spate` ("Rotation drawing seen from behind the antenna"
	setting, config.usage.hds_motor_din_spate): horizontal mirror, east on the left and west on the right, as when
	you stand behind the antenna facing south"""
	return 180.0 + 180.0 * ((1.0 - parte) if din_spate else parte)


def unghiEcranBolta(unghi_motor, a, din_spate=False):
	"""Entire vault: angle on screen (180..360) for motor angle `unghi_motor` (east positive): 0 = south, top (270); -a =
	horizon in the west, on the left (180); +a = horizon in the east, on the right (360); seen from behind, mirror. The
	/motor web page (antena_web.py, unghiBolta) follows the same rule."""
	parte = max(-1.0, min(1.0, unghi_motor / a)) if a else 0.0
	return 270.0 + 90.0 * (-parte if din_spate else parte)


def unghiEcranAfara(unghi_motor, a, din_spate=False):
	"""Satellite outside the vault: above the horizon (beyond a motor limit) at its place; below the horizon, below the horizon
	line on its side, the further away it is, the lower it is (at most SUB_ORIZONT_MAX)"""
	if abs(unghi_motor) <= a:
		return unghiEcranBolta(unghi_motor, a, din_spate)
	jos = min(SUB_ORIZONT_MAX, 2.0 + (abs(unghi_motor) - a) * 0.5)
	spre_est = (unghi_motor > 0) != bool(din_spate)
	return 360.0 + jos if spre_est else 180.0 - jos


def capeteBolta(de_la, la, din_spate=False, sud=None):
	"""(bottom, top) in degrees: path ends with MARGINE_GRADE on each side. Seen from behind the antenna, with the known location (`sud`
	= location longitude, satellite in the south), the ends are placed symmetrically relative to the south, so the south is at the
	peak of the curve. The SVG drawing on the /motor web page (antena_web.py, capeteBolta) follows the same rule."""
	jos = min(de_la, la) - MARGINE_GRADE
	sus = max(de_la, la) + MARGINE_GRADE
	if din_spate and sud is not None:
		d = max(abs(jos - sud), abs(sus - sud))
		jos, sus = sud - d, sud + d
	return jos, sus


def _pe(unghi, raza, x, y):
	a = math.radians(unghi)
	return (x + raza * math.cos(a), y + raza * math.sin(a))


def gradeScurt(grade):
	"""13.0 -> "13,0°E", -5.0 -> "5,0°W" ("5.0°W" in English): label next to the point on the vault, in the menu
	language (Components/HdsGrade.py); the web page receives the same label (HdsMotorStare.stareJson, la_scurt)"""
	return HdsGrade.pozitie(grade)


def cutieEticheta(unghi):
	"""(left, top, alignment) for the point label at `unghi`, at layout width: glued to the vault on the outside,
	stretched to the left in the west part, to the right in the east part, centered top; does not exit the canvas"""
	x, y = _pe(unghi, RAZA + 13, CENTRU_X, CENTRU_Y)
	a = math.radians(unghi)
	stanga = x + math.cos(a) * ETICHETA_L / 2.0 - ETICHETA_L / 2.0
	sus = y + math.sin(a) * ETICHETA_I / 2.0 - ETICHETA_I / 2.0
	stanga = min(max(0.0, stanga), float(PANZA_L - ETICHETA_L))
	sus = min(max(0.0, sus), float(PANZA_I - ETICHETA_I))
	aliniere = "dreapta" if math.cos(a) < -0.3 else ("stanga" if math.cos(a) > 0.3 else "centru")
	return stanga, sus, aliniere


def seSuprapun(a, b, spatiu=4):
	return not (a[0] + ETICHETA_L + spatiu <= b[0] or b[0] + ETICHETA_L + spatiu <= a[0] or
		a[1] + ETICHETA_I + spatiu <= b[1] or b[1] + ETICHETA_I + spatiu <= a[1])


def deseneazaRotirea(panza, factor, de_la, la, acum, procent, a_ajuns, secunde_trecute, sateliti=(), antena=True,
		plecare=True, sosit=False, eticheta=None, din_spate=False, sud=None, bolta=None, repaus=False):
	"""Draw travel or idle geometry over the opaque canvas background.

	Angles in bolta take precedence over orbital longitudes. An unknown
	position keeps the dish upright without a beam or a completed path.
	Idle frames omit the progress bar. Return the number of primitives.
	"""
	g = lambda v: v * factor
	cx, cy = g(CENTRU_X), g(CENTRU_Y)
	if bolta is not None:
		a = bolta["a"]
		u_de_la, u_la, u_acum = (unghiEcranBolta(bolta["de_la"], a, din_spate), unghiEcranBolta(bolta["la"], a, din_spate),
			unghiEcranBolta(bolta["acum"], a, din_spate))
		jos = sus = None
	else:
		jos, sus = capeteBolta(de_la, la, din_spate, sud)
		u_de_la, u_la, u_acum = (_unghi(_parte(jos, sus, de_la), din_spate), _unghi(_parte(jos, sus, la), din_spate),
			_unghi(_parte(jos, sus, acum), din_spate))
	n = 0

	# signal radius: tip on the vault, where the antenna is pointed; base on the dish mouth. Before the vault, so the
	# vault and points remain clean over it.
	if antena:
		centru_taler = _pe(u_acum, g(TALER_DEPARTE + TALER_RAZA), cx, cy)
		varf = _pe(u_acum, g(RAZA), cx, cy)
		for culoare, deschidere in zip(CON_SOSIT if sosit else CON_MERS, (TALER_DESCHIDERE, TALER_DESCHIDERE * 0.45)):
			panza.fillPolygon([varf, _pe(u_acum + 180.0 - deschidere, g(TALER_RAZA), *centru_taler),
				_pe(u_acum + 180.0 + deschidere, g(TALER_RAZA), *centru_taler)], culoare)
			n += 1

	# vault: the whole path thin, then the piece already done, thicker and brighter
	panza.drawArc(cx, cy, g(RAZA), g(4), 180.0, 180.0, ARC, 1)
	n += 1
	mic, mare = sorted((u_de_la, u_acum))
	if antena and plecare and mare - mic > 0.05:
		panza.drawArc(cx, cy, g(RAZA), g(6), mic, mare - mic, ARC_FACUT, 1)
		n += 1

	# other satellites in the tuner list: points of a different color than the vault, slightly thicker than it
	if bolta is not None:
		# south (motor angle 0) and motor limits: short marks on the outside of the vault
		semne = [(unghiEcranBolta(0.0, bolta["a"], din_spate), ARC)]
		for limita in bolta.get("limite") or ():
			if limita is not None:
				semne.append((unghiEcranBolta(limita, bolta["a"], din_spate), LIMITA))
		for u, culoare in semne:
			panza.drawLine(*(_pe(u, g(RAZA + 4), cx, cy) + _pe(u, g(RAZA + 13), cx, cy) + (g(2.5), culoare)))
			n += 1
		for unghi, afara in bolta.get("sateliti") or ():
			if afara:
				x, y = _pe(unghiEcranAfara(unghi, bolta["a"], din_spate), g(RAZA), cx, cy)
				panza.drawRing(x, y, g(PUNCT_SATELIT + 1), g(1.8), AFARA)
			else:
				x, y = _pe(unghiEcranBolta(unghi, bolta["a"], din_spate), g(RAZA), cx, cy)
				panza.fillCircle(x, y, g(PUNCT_SATELIT), SATELIT)
			n += 1
	for grade in (sateliti if bolta is None else ()):
		if jos <= grade <= sus:
			x, y = _pe(_unghi(_parte(jos, sus, grade), din_spate), g(RAZA), cx, cy)
			panza.fillCircle(x, y, g(PUNCT_SATELIT), SATELIT)
			n += 1
	# departure (violet) and target (gold, with a ring around it): larger than regular points
	if plecare:
		x, y = _pe(u_de_la, g(RAZA), cx, cy)
		panza.fillCircle(x, y, g(PUNCT_PLECARE), PLECARE)
		n += 1
	if la is not None:
		x, y = _pe(u_la, g(RAZA), cx, cy)
		panza.drawRing(x, y, g(PUNCT_TINTA + 4), g(1.6), TINTA_INEL)
		panza.fillCircle(x, y, g(PUNCT_TINTA), TINTA)
		n += 2

	n += _deseneazaAntena(panza, factor, u_acum if antena else 270.0)

	# labels: degrees of departure and target, on the outside of the vault, in the point's color. When the departure is too
	# close to the target, only the target label remains.
	if eticheta is not None:
		cutie_la = cutieEticheta(u_la)
		cutii = [(cutie_la, TINTA, gradeScurt(la))] if la is not None else []
		if plecare:
			cutie_de_la = cutieEticheta(u_de_la)
			if not seSuprapun(cutie_de_la, cutie_la):
				cutii.append((cutie_de_la, PLECARE, gradeScurt(de_la)))
		if bolta is not None:
			# Prefer the current position and destination over limit and horizon labels.
			for limita, text in zip(bolta.get("limite") or (), bolta.get("etichete_limite") or ()):
				if limita is not None and text:
					cutie = cutieEticheta(unghiEcranBolta(limita, bolta["a"], din_spate))
					if not any(seSuprapun(cutie, c[0]) for c in cutii):
						cutii.append((cutie, LIMITA, text))
			text_vest, text_est = bolta.get("capete") or ("", "")
			for u, text in ((unghiEcranBolta(-bolta["a"], bolta["a"], din_spate), text_vest),
					(unghiEcranBolta(bolta["a"], bolta["a"], din_spate), text_est),
					(unghiEcranBolta(0.0, bolta["a"], din_spate), bolta.get("sud") or "")):
				cutie = cutieEticheta(u)
				if text and not any(seSuprapun(cutie, c[0]) for c in cutii):
					cutii.append((cutie, CAPAT, text))
		for (stanga, sus_e, aliniere), culoare, text in cutii:
			eticheta(g(stanga), g(sus_e), g(ETICHETA_L), g(ETICHETA_I), culoare, text, aliniere)
			n += 1

	if not repaus:
		n += deseneazaBara(panza, factor, procent, a_ajuns, secunde_trecute)
	return n


def _deseneazaAntena(panza, factor, unghi):
	"""antenna rotated towards `unghi`: pole and base (fixed), short arm, wide dish (thick arc concave towards
	the sky), LNB arm with two wires from the dish edges, LNB and hub"""
	g = lambda v: v * factor
	cx, cy = g(CENTRU_X), g(CENTRU_Y)
	a = math.radians(unghi)
	ux, uy = math.cos(a), math.sin(a)          # towards the sky
	nx, ny = -uy, ux                            # perpendicular to the dish axis, the
	# pole and base, under the hub: they do not rotate
	panza.drawLine(cx, cy, cx, cy + g(26), g(6), BRAT)
	panza.fillPolygon([(cx - g(20), cy + g(32)), (cx + g(20), cy + g(32)), (cx + g(9), cy + g(22)), (cx - g(9), cy + g(22))], BRAT)
	# arm to the middle of the dish, then the dish: arc from the circle with the center in front of it, on the axis
	vx, vy = cx + g(TALER_DEPARTE) * ux, cy + g(TALER_DEPARTE) * uy
	panza.drawLine(cx, cy, vx, vy, g(6), BRAT)
	fx, fy = vx + g(TALER_RAZA) * ux, vy + g(TALER_RAZA) * uy
	panza.drawArc(fx, fy, g(TALER_RAZA), g(TALER_GROS), unghi + 180.0 - TALER_DESCHIDERE, 2 * TALER_DESCHIDERE, ANTENA, 1)
	# LNB arm to the focus, plus two thin wires from the dish edges
	focar_x, focar_y = vx + g(TALER_RAZA / 2.0) * ux, vy + g(TALER_RAZA / 2.0) * uy
	panza.drawLine(vx, vy, focar_x, focar_y, g(2.5), BRAT)
	for semn in (-1, 1):
		mx, my = _pe(unghi + 180.0 + semn * (TALER_DESCHIDERE - 5), g(TALER_RAZA), fx, fy)
		panza.drawLine(mx, my, focar_x, focar_y, g(1.4), BRAT)
	# LNB: a small rectangle with cut corners, turned towards the dish
	lnb = []
	for lung, lat in ((-4, -5), (3, -5), (5, -3), (5, 3), (3, 5), (-4, 5)):
		lnb.append((focar_x + g(lung) * ux + g(lat) * nx, focar_y + g(lung) * uy + g(lat) * ny))
	panza.fillPolygon(lnb, TINTA)
	# hub and a thin ring around it
	panza.fillCircle(cx, cy, g(8), ANTENA)
	panza.drawRing(cx, cy, g(11.5), g(2), ARC_FACUT)
	return 10


def deseneazaFaraTinta(panza, factor, directie, procent, a_ajuns, secunde_trecute, din_spate=False):
	"""Show direction only for manual steps, with a neutral dish and no invented position."""
	g = lambda v: v * factor
	cx, cy = g(CENTRU_X), g(CENTRU_Y)
	panza.drawArc(cx, cy, g(RAZA), g(4), 180.0, 180.0, ARC, 1)
	n = 1 + _deseneazaAntena(panza, factor, 270.0)
	if directie in ("est", "vest"):
		semn = 1.0 if directie == "est" else -1.0
		if din_spate:
			semn = -semn
		r = g(RAZA * 0.62)
		inceput, capat = 270.0 - semn * 32.0, 270.0 + semn * 32.0
		panza.drawArc(cx, cy, r, g(7), inceput, capat - inceput, ARC_FACUT, 1)
		# arrow tip, at the end towards the direction: a triangle with the tip further on the circle
		panza.fillPolygon([_pe(capat + semn * 9.0, r, cx, cy), _pe(capat - semn * 1.0, r - g(12), cx, cy),
			_pe(capat - semn * 1.0, r + g(12), cx, cy)], ARC_FACUT)
		n += 2
	return n + deseneazaBara(panza, factor, procent, a_ajuns, secunde_trecute)


def deseneazaBara(panza, factor, procent, a_ajuns, secunde_trecute):
	"""progress bar: a capsule (thick line with round ends), background plus piece done"""
	g = lambda v: v * factor
	gros = g(BARA_GROS)
	y = g(BARA_Y)
	x0, x1 = gros / 2 + g(1), g(PANZA_L) - gros / 2 - g(1)
	panza.drawLine(x0, y, x1, y, gros, BARA_FOND)
	n = 1
	if procent < 0:
		# we don't know how much was done: a short piece that floats, not an invented percentage
		pas = (secunde_trecute * 140) % (PANZA_L + 160) - 160
		inceput, sfarsit = max(x0, g(max(0.0, pas))), min(x1, g(min(float(PANZA_L), pas + 160)))
		if sfarsit - inceput > 0.5:
			panza.drawLine(inceput, y, sfarsit, y, gros, BARA)
			n += 1
	else:
		lung = (x1 - x0) * min(100.0, procent) / 100.0
		if lung > 0.5:
			panza.drawLine(x0, y, x0 + lung, y, gros, BARA_GATA if a_ajuns else BARA)
			n += 1
	return n


# MTC0312A (LinuxSat 164248, Azzurra, SF8008): labels under the drawing have three lines when the satellite is known ("Until", degrees,
# satellite name), while the theme box (skin.xml, 420x96 at 1080) holds two: the satellite name was cut off at the bottom; at Text
# Size 130 % the lines underneath were also cut (and boxes enlarged symmetrically overlapped with 1-2 px). The panel grows downwards
# as much as the text requires (it only grows, from the theme geometry, whatever the theme), what is under an enlarged label
# goes down with it, and a line that would start over the one above goes down below it.
ETICHETE_CARE_CRESC = ("plecare", "curent", "tinta", "ramas", "detaliu", "viteza")
MARGINE_ECRAN = 8


def asezareCrescuta(panou, cutii, cerute):
	"""panel = (x, y, w, h); boxes = {key: (x, y, w, h)}, all panel elements (coordinates in panel); required = {key:
	height required by text} for labels that can grow. Labels with the same y form a row and grow together, as much as
	the tallest one requires; a row that would start over the bottom of the one above goes down below it; an element that
	starts lower than a row goes down as much as the row went down and grew; the entire background (from 0, as much as the
	panel) grows with everything. -> (new panel, {key: (x, y, w, h)}, total growth)"""
	crestere, inalt = {}, {}
	for k, cerut in cerute.items():
		x, y, l, h = cutii[k]
		crestere[y] = max(crestere.get(y, 0), max(0, int(cerut) - h))
		inalt[y] = max(inalt.get(y, 0), h)
	coborat, dupa, total, fund = {}, [], 0, None
	for ry in sorted(crestere):
		y_nou = ry + total
		if fund is not None and y_nou < fund:
			total += fund - y_nou
			y_nou = fund
		coborat[ry] = total
		total += crestere[ry]
		fund = y_nou + inalt[ry] + crestere[ry]
		dupa.append((ry, total))

	def coborare(y):
		rez = 0
		for ry, t in dupa:
			if ry < y:
				rez = t
		return rez
	px, py, pl, ph = panou
	nou = {}
	for k, (x, y, l, h) in cutii.items():
		if k in cerute:
			nou[k] = (x, y + coborat[y], l, h + crestere[y])
		elif y <= 0 and h >= ph:
			nou[k] = (x, y, l, h + total)
		else:
			nou[k] = (x, y + coborare(y), l, h)
	return (px, py, pl, ph + total), nou, total


def incapeCuDesen(panou, cutii, desen, inaltime):
	"""The command screen keeps the entire text and gives up some of the drawing space."""
	px, py, pl, ph = panou
	noi = dict(cutii)
	if desen not in noi or ph <= inaltime:
		return panou, noi
	x, y, l, h = noi[desen]
	scadere = min(max(0, ph - inaltime), max(0, h - 1))
	if not scadere:
		return panou, noi
	nh = h - scadere
	nl = max(1, l * nh // h)
	for k, (cx, cy, cl, ch) in cutii.items():
		if k == desen:
			noi[k] = (x + (l - nl) // 2, y, nl, nh)
		elif cy <= 0 and ch >= ph:
			noi[k] = (cx, cy, cl, ch - scadere)
		elif cy >= y + h:
			noi[k] = (cx, cy - scadere, cl, ch)
		if noi[k][1] < 0:
			cx, _cy, cl, ch = noi[k]
			noi[k] = (cx, 0, cl, ch)
	return (px, py, pl, ph - scadere), noi


def pasRand(eticheta, text=""):
	"""step of a label row (its font, by Text Size): two rows minus one, measured only once, at layout.
	calculateSize() gives up to the edge of the letters of the last row, not the row step."""
	try:
		eticheta.setText("Ag")
		unu = eticheta.calculateSize().height()
		eticheta.setText("Ag\nAg")
		return max(0, eticheta.calculateSize().height() - unu)
	except Exception:
		return 0
	finally:
		try:
			eticheta.setText(text)
		except Exception:
			pass


def inaltimeRanduri(masurat, pas):
	"""height in which all rows of a measured text `masurat` (calculateSize) fit entirely with step `pas`: full rows plus
	one-eighth of a row for the tail of the letters on the last row; without step, as much as was measured"""
	if masurat <= 0:
		return 0
	if pas <= 0:
		return masurat
	randuri = (masurat - 1) // pas + 1
	return randuri * pas + pas // 8


def _fontHds(nume):
	"""HD font Satelit with role `nume` under a foreign skin (skin.fontHds); with HDSatelit chosen, `nume`
	"""
	try:
		import skin
		return skin.fontHds(nume)
	except Exception:
		return nume


def _treceMaiDeparte():
	"""OK on the automatic panel: key moves on, to the bar (ActionMap.action: 0 = not caught)"""
	return 0


class HdsDishMotor(Screen):
	skinName = ["HdsDishMotor"]
	# True = panel placed automatically over the bar program (InfoBarDish); the screen in the menu (HdsDishMotorEcran) makes it False
	AUTOMAT = True

	SKIN = """
	<screen name="HdsDishMotor" flags="wfNoBorder" position="center,center" size="900,478" zPosition="100" backgroundColor="#101820" title="Antena se roteste">
		<eLabel position="0,0" size="900,478" backgroundColor="#0b1219" zPosition="-2" />
		<eLabel position="0,0" size="900,3" backgroundColor="#38b6ff" zPosition="-1" />
		<widget source="titlu" render="Label" position="20,14" size="860,40" font="Regular;30" foregroundColor="#ffffff" backgroundColor="#0b1219" transparent="1" halign="center" valign="center" noWrap="1" />
		<widget source="canvas" render="Canvas" position="20,60" size="860,250" />
		<widget source="plecare" render="Label" position="20,318" size="280,64" font="Regular;22" foregroundColor="#b99cff" backgroundColor="#0b1219" transparent="1" halign="left" valign="top" />
		<widget source="curent" render="Label" position="310,318" size="280,64" font="Regular;22" foregroundColor="#38b6ff" backgroundColor="#0b1219" transparent="1" halign="center" valign="top" />
		<widget source="tinta" render="Label" position="600,318" size="280,64" font="Regular;22" foregroundColor="#ffc250" backgroundColor="#0b1219" transparent="1" halign="right" valign="top" />
		<widget source="ramas" render="Label" position="20,388" size="860,30" font="Regular;24" foregroundColor="#d7e3ec" backgroundColor="#0b1219" transparent="1" halign="center" valign="center" noWrap="1" />
		<widget source="detaliu" render="Label" position="20,420" size="860,26" font="Regular;16" foregroundColor="#6f8ba3" backgroundColor="#0b1219" transparent="1" halign="center" valign="center" noWrap="1" />
		<widget source="viteza" render="Label" position="20,446" size="860,26" font="Regular;18" foregroundColor="#8fb3cc" backgroundColor="#0b1219" transparent="1" halign="center" valign="center" noWrap="1" />
	</screen>
	"""

	def __init__(self, session):
		self.skin = scaledSkin(self.SKIN)
		Screen.__init__(self, session)

		self["canvas"] = CanvasSource()
		self["titlu"] = StaticText("")
		self["plecare"] = StaticText("")
		self["curent"] = StaticText("")
		self["tinta"] = StaticText("")
		self["ramas"] = StaticText("")
		self["detaliu"] = StaticText("")
		self["viteza"] = StaticText("")
		# automatic panel catches only EXIT and only while visible (_mapExit, from _show / _hide): zap and remote
		# control work as before; OK passes on to the bar. The screen in the menu has its own map (actions).
		self._in_fata = True          # bar is the screen in front (hdsInFata); without connection to the bar remains true
		self._inchis_de_om = False    # EXIT: hidden until the motor is stationary again
		self._fara_semnal = NORMAL
		if self.AUTOMAT:
			self["iesire_panou"] = ActionMap(["InfobarShowHideActions"], {"hide": self._iesireOm,
				"toggleShow": _treceMaiDeparte}, PRIO_IESIRE)

		# canvas receives the already scaled size from the skin, so the drawing also scales with the same factor
		try:
			self._factor = float(getDesktop(0).size().width()) / LAYOUT_WIDTH
		except Exception:
			self._factor = 1.0
		if self._factor <= 0:
			self._factor = 1.0

		self._vazut = False
		self._pornit = False
		# `config.usage.showdish` decides only if the panel is shown; the clock ticks anyway, so motor
		# moves are learned even when the panel is off (Components/HdsMotorViteza.py)
		self._panouPornit = True
		self._cheie = None
		self._texte = {}
		self._sateliti_cheie = None
		self._sateliti = []
		# labels with degrees next to departure and target; without font the drawing works even without them. The font is
		# set from code, so it follows Text Size (Components/HdsMarireText), and its box grows in _label
		try:
			self._font = MT.fontCod(_fontHds("Regular"), max(1, int(round(ETICHETA_FONT * self._factor))))
		except Exception:
			self._font = None

		self._ceas = eTimer()
		try:
			self._ceas.callback.append(self._bate)
		except AttributeError:
			self._ceas_conn = self._ceas.timeout.connect(self._bate)

		# antenna position remembered between startups is given back to the core only once, here: automatic panel is
		# created by InfoBar (InfoBarGenerics.py:52) before the first zap (ChannelSelection.py:1241-1243)
		try:
			from Components.HdsMotorPozitie import restaureaza
			restaureaza()
		except Exception as e:
			print("[HdsMotor] pozitia motorului nu a putut fi redata: %r" % (e,))

		config.usage.showdish.addNotifier(self._setareSchimbata, initial_call=False)
		self.onClose.append(self._laInchidere)
		self._asezare_baza = None
		self._asezare_pusa = None
		self.onLayoutFinish.append(self._bazaAsezarii)
		self._setareSchimbata(config.usage.showdish)

	# ------------------------------------------------------------------ start / stop

	def _setareSchimbata(self, element):
		"""The old setting `config.usage.showdish` remains respected: off = nothing appears. The clock still ticks
		once per second, only so the motor learns its speed from each move (otherwise moves made with
		the panel off would be lost); nothing is shown and nothing is drawn. We
		do not check if any tuner has a motor: the old Dish.py also constantly watches `isRotorMoving`, and
		a condition read only once at boot would leave those who just configured their motor and
		changed the channel without a panel until the next reboot. The idle cost is one query per second."""
		self._panouPornit = bool(element.value)
		if not self._panouPornit:
			self._ascunde()
		self._porneste()

	def _porneste(self):
		if not self._pornit:
			self._pornit = True
			self._ceas.start(MS_IN_ASTEPTARE, True)

	def _laInchidere(self):
		self._ceas.stop()
		self._hartaIesire(False)
		try:
			config.usage.showdish.notifiers.remove(self._setareSchimbata)
		except Exception:
			pass

	# ------------------------------------------------------------------ shown / hidden (automatic panel)

	def _arata(self):
		if not self._vazut:
			self._vazut = True
			self._cheie = None
			self._texte = {}
			self.show()
		self._hartaIesire(True)

	def _ascunde(self):
		"""the only path to hide the automatic panel: remove the EXIT map too, otherwise EXIT would remain trapped by an invisible
		panel and would never reach the bar"""
		if self._vazut:
			self._vazut = False
			self.hide()
		self._hartaIesire(False)

	def _hartaIesire(self, activa):
		"""EXIT belongs to the panel only while it is visible (ActionMap.execBegin / execEnd binds and unbinds, without duplicates)"""
		harta = self.get("iesire_panou") if self.AUTOMAT else None
		if harta is None:
			return
		if activa:
			harta.execBegin()
		else:
			harta.execEnd()

	def _iesireOm(self):
		"""EXIT on the automatic panel: the panel hides and does not reappear until the motor is at rest again (end of the move and
		its resumption, a zap in motion); the zap, motor, and bar are not touched"""
		self._inchis_de_om = True
		self._ascunde()

	def hdsInFata(self, da):
		"""InfoBarDish: the channel bar is the front screen (execBegin) or another screen has come over it (execEnd: menu, channel
		list, settings). The panel has zPosition 150 in the skin, above the menus: as long as another screen is in front, it stays
		hidden so it is not drawn over it. Hiding is immediate, showing is on the next tick."""
		self._in_fata = bool(da)
		if not self._in_fata:
			self._ascunde()

	def _urmeazaFaraSemnal(self, stare):
		"""A motor that does not respond (cable, command on another port) no longer keeps the panel on screen at every move:
		- MESSAGE: the first stop without signal is shown as long as the state lasts (HdsMotorStare: 6 s, 15 s with cable prompt);
		- QUIET: from the moment the state is no longer that stop (resuming the command from stop + 11, 5 s, a zap, motor
		  at rest), the automatic panel no longer shows at any move;
		- NORMAL again at a stop with signal: arrival noted by the kernel (hdsRotorArrived = 2) or program blocked after stop.
		  The second one counts: on tuners that measure motor current (sec.cpp, stop by current) any good move stops with
		  the 1 sign and the signal comes a moment later; same when the signal comes after the maximum time. Otherwise a good
		  motor would have remained quiet until reboot. The state is followed
		even when the panel is not visible (another screen in front, EXIT). Antenna rotation and the web page show everything."""
		oprire_fara_semnal = bool(stare.get("a_ajuns") and stare.get("fara_semnal_la_sosire"))
		cu_semnal = stare.get("sosire") == "semnal" or bool(stare.get("semnal_stiut") and stare.get("semnal_prins"))
		if stare.get("a_ajuns") and cu_semnal:
			self._fara_semnal = NORMAL
		elif self._fara_semnal == NORMAL and oprire_fara_semnal:
			self._fara_semnal = MESAJ
		elif self._fara_semnal == MESAJ and not oprire_fara_semnal:
			self._fara_semnal = LINISTIT

	# ------------------------------------------------------------------ clock tick

	def _bate(self):
		if not self._pornit:
			return
		urmatoarea = MS_IN_ASTEPTARE
		try:
			urmatoarea = self._bataie()
		except Exception as e:
			# a mistake here leaves the panel frozen on screen forever (the clock would no longer start)
			print("[HdsDishMotor] panoul automat: %r" % (e,))
			try:
				self._ascunde()
			except Exception as e2:
				print("[HdsDishMotor] panoul automat nu s-a ascuns: %r" % (e2,))
		self._ceas.start(urmatoarea, True)

	def _bataie(self):
		"""a tick of the automatic panel; returns after how many milliseconds the next one comes"""
		if panouAutomatAscuns():
			# Antenna rotation or Signal finder is open and it shows the movement (and reads the state, so it also learns): the
			# automatic panel stays hidden
			self._ascunde()
			return MS_IN_ASTEPTARE
		if _repausSigur():
			# PRF0212C: motor at rest for a long time, free commands: stareMotor() would give the idle state (active False, no
			# arrival, no known signal). Same consequences as it, without the texts and the rest of the state every second: the
			# message after a stop without signal switches to QUIET, the user's EXIT watches, the panel stays hidden.
			if self._fara_semnal == MESAJ:
				self._fara_semnal = LINISTIT
			self._inchis_de_om = False
			self._ascunde()
			return MS_IN_ASTEPTARE
		stare = stareMotor()
		# first the states (even with the panel unseen), only then the visibility gates
		self._urmeazaFaraSemnal(stare)
		if not stare["activ"]:
			# motor is at rest: the user's EXIT ended with the move
			self._inchis_de_om = False
		# `showdish` off: the state was read only to learn the speed; nothing on screen `tacut`
		# (MOT1): target is the last position caught with signal, so a safety move; the panel does not appear (not even over
		# the boot screen); a move finished without signal shows the usual message
		if not (self._panouPornit and stare["activ"] and self._in_fata) or self._inchis_de_om or \
				self._fara_semnal == LINISTIT or (self.AUTOMAT and stare.get("tacut")):
			self._ascunde()
			return MS_IN_ASTEPTARE
		self._arata()
		self._scrie(stare)
		self._deseneaza(stare)
		return MS_IN_ALUNECARE if stare.get("alunecare") else MS_IN_MISCARE

	# ------------------------------------------------------------------ texts

	def _pune(self, nume, text):
		"""write in the label only if something changed: otherwise enigma2 resets the text in vain"""
		if self._texte.get(nume) != text:
			self._texte[nume] = text
			self[nume].setText(text)
			# the theme bar shows the window title, not its status row
			if nume == "titlu" and text:
				self.setTitle(text)

	def _scrie(self, stare):
		self._pune("titlu", stare["stare_text"])

		if stare.get("plecare_nestiuta"):
			# MOT1: no "From / unknown"; estimated departure (last position caught with signal), when it is
			if stare.get("plecare_estimata_grade") is not None:
				self._pune("plecare", "%s\n%s" % (_("De la (estimat)"), gradeText(stare["plecare_estimata_grade"])))
			else:
				self._pune("plecare", "")
		else:
			plecare = gradeText(stare["de_la_grade"])
			if stare["de_la_nume"]:
				plecare = "%s\n%s" % (plecare, stare["de_la_nume"])
			self._pune("plecare", "%s\n%s" % (_("De la"), plecare))

		tinta = gradeText(stare["la_grade"])
		if stare["la_nume"]:
			tinta = "%s\n%s" % (tinta, stare["la_nume"])
		self._pune("tinta", "%s\n%s" % (_("Pana la"), tinta))

		if stare.get("curent_text"):
			# after a manual move, neither the departure nor the target say where the antenna is (revision m2)
			self._pune("curent", stare["curent_text"])
		elif stare["pozitie_grade"] is None and stare.get("pozitie_estimata_grade") is not None:
			self._pune("curent", "%s\n%s" % (_("Acum (estimat)"), gradeText(stare["pozitie_estimata_grade"])))
		elif stare["pozitie_grade"] is None and stare.get("plecare_nestiuta"):
			# the bottom row already says the previous position is unknown
			self._pune("curent", "")
		elif stare["pozitie_grade"] is None:
			self._pune("curent", _("Pozitia de plecare nu e cunoscuta"))
		else:
			self._pune("curent", "%s\n%s" % (_("Acum (estimat)"), gradeText(stare["pozitie_grade"])))

		if stare.get("ramas_text") and not stare.get("manual"):
			# unknown departure or maximum time passed without signal (Components/HdsMotorStare._faptele):
			# only what is known, same row as in the web page
			self._pune("ramas", stare["ramas_text"])
		elif stare["a_ajuns"]:
			# `manual` = the movement was finished by a command (step, stop, limit), not the arrival seen by the kernel: target is not the
			# place where the antenna remained
			if stare["la_grade"] is not None and not stare.get("manual"):
				self._pune("ramas", _("Drumul s-a terminat la %s") % gradeText(stare["la_grade"]))
			else:
				self._pune("ramas", _("Motorul s-a oprit"))
		elif stare.get("oprire_automata_s") is not None and stare.get("manual"):
			self._pune("ramas", _("Oprire singură în %s") % secundeText(stare["oprire_automata_s"]))
		elif stare["grade_ramase"] is None:
			self._pune("ramas", _("Motorul merge, timpul nu se poate estima"))
		elif stare.get("intarziat") or stare["secunde_ramase"] is None:
			# predicted time has passed: antenna is close, kernel waits for the signal on target; neither "0 s", nor an invented time
			self._pune("ramas", _("Aproape gata, se așteaptă semnalul pe satelitul nou"))
		else:
			self._pune("ramas", _("Mai are de mers %s grade, aproximativ %s") % (
				HdsGrade.numar(stare["grade_ramase"], 1), secundeText(stare["secunde_ramase"])))

		bucati = []
		# DiSEqC bytes (E0 31 6E ...) only in the "Antenna rotation" screen and on the web page, not on the panel placed automatically
		# over the program (MOT1)
		if stare["comanda_text"] and not self.AUTOMAT:
			bucati.append(_("comanda %s") % stare["comanda_text"])
		if stare["unghi_motor"] is not None:
			# motor angle explained: 0 = local south, with sign towards east or west
			unghi = HdsGrade.numar(abs(stare["unghi_motor"]), 1)
			if stare["unghi_motor"] >= 0:
				bucati.append(_("antena la %s° spre est de sud") % unghi)
			else:
				bucati.append(_("antena la %s° spre vest de sud") % unghi)
		if stare["grade_total"] is not None:
			if stare.get("unghi_real"):
				# motor degrees (USALS hour angle), not the difference of orbital positions
				bucati.append(_("rotire %s grade") % HdsGrade.numar(stare["grade_total"], 1))
			else:
				bucati.append(_("drum total %s grade") % HdsGrade.numar(stare["grade_total"], 1))
		bucati.append(_("tuner %d") % (stare["slot"] + 1))
		self._pune("detaliu", "   |   ".join(bucati))
		# bottom row: speed and, when it fits, the last signal caught on the target position (Components/HdsIstoricSemnal.py)
		viteza = stare.get("viteza_text") or ""
		istoric = istoricTinta(stare)
		if istoric and len(viteza) + len(istoric) <= 90:
			viteza = "%s   |   %s" % (viteza, istoric) if viteza else istoric
		self._pune("viteza", viteza)
		self._reaseaza()

	# ------------------------------------------------------------------ layout (MTC0312A)

	def _bazaAsezarii(self):
		"""after applying the skin (and Text size): theme geometry, from which the panel only grows"""
		self._asezare_pusa = None
		try:
			cutii, etichete = {}, {}
			elemente = [r.instance for r in self.renderer] + [w.instance for w in self.additionalWidgets]
			elemente += [v.instance for v in self.values() if getattr(v, "instance", None) is not None]
			for w in elemente:
				if w is None or id(w) in cutii:
					continue
				p, s = w.position(), w.size()
				cutii[id(w)] = (w, (p.x(), p.y(), s.width(), s.height()))
			for r in self.renderer:
				for nume in ETICHETE_CARE_CRESC + (() if self.AUTOMAT else
						("comenzi_stare", "limite", "limite_oprite", "mesaj", "semnal", "ajutor",
						 "key_red", "key_green", "key_yellow", "key_blue")):
					if self.get(nume) is not None and getattr(r, "source", None) is self[nume] and r.instance is not None:
						etichete[id(r.instance)] = (nume, pasRand(r.instance, self[nume].getText()))
			p, s = self.instance.position(), self.instance.size()
			self._asezare_baza = ((p.x(), p.y(), s.width(), s.height()), cutii, etichete,
				getDesktop(0).size().height())
		except Exception as e:
			print("[HdsDishMotor] asezarea temei nu s-a citit: %r" % (e,))
			self._asezare_baza = None
		self._reaseaza()

	def _reaseaza(self):
		"""the panel grows downwards as much as the label texts require (three rows with satellite name, Text size) and
		returns to theme geometry when the texts fit; it moves only when something changes"""
		baza = self._asezare_baza
		if baza is None:
			return
		panou, cutii, etichete, inaltime_ecran = baza
		try:
			cerute = {}
			for k, (nume, pas) in etichete.items():
				cerute[k] = inaltimeRanduri(cutii[k][0].calculateSize().height(), pas) if self[nume].getText() else 0
			nou_panou, noi, _total = asezareCrescuta(panou, dict((k, v[1]) for k, v in cutii.items()), cerute)
			desen = None
			if not self.AUTOMAT:
				for r in self.renderer:
					if getattr(r, "source", None) is self["canvas"] and r.instance is not None:
						desen = id(r.instance)
						break
				nou_panou, noi = incapeCuDesen(nou_panou, noi, desen, inaltime_ecran - 2 * MARGINE_ECRAN)
				if desen in noi:
					self._factor = float(noi[desen][3]) / PANZA_I
			x, y, l, h = nou_panou
			if y + h > inaltime_ecran - MARGINE_ECRAN:
				y = max(MARGINE_ECRAN, inaltime_ecran - MARGINE_ECRAN - h)
			semn = ((x, y, l, h), tuple(sorted(noi.items())))
			if semn == self._asezare_pusa:
				return
			self._asezare_pusa = semn
			for k, (cx, cy, cl, ch) in noi.items():
				w = cutii[k][0]
				w.move(ePoint(cx, cy))
				w.resize(eSize(cl, ch))
				if k == desen and getattr(self, "_panza_size", None) != (cl, ch):
					# setSize replaces the backing pixmap. Paint only after the final layout.
					w.setSize(eSize(cl, ch))
					self._panza_size = (cl, ch)
					self._cheie = None
			self.instance.resize(eSize(l, h))
			self.instance.move(ePoint(x, y))
		except Exception as e:
			print("[HdsDishMotor] asezarea panoului: %r" % (e,))

	# ------------------------------------------------------------------ drawing

	def _s(self, valoare):
		"""layout coordinate (width 1280) -> real coordinate on the canvas scaled by the skin"""
		return int(round(valoare * self._factor))

	def _deseneaza(self, stare):
		"""The canvas is redrawn entirely at each frame: `CanvasSource.clear()` starts a new sequence, and rendering
		(Renderer/Canvas.py) resumes the list from the beginning. Shapes are smoothed (deseneazaRotirea above), some 25 per
		frame, drawn in C++ on the gRC thread; times were measured in the emulator. A partial
		erase is not possible: the area swept by the antenna and the beam is a circular sector."""
		panza = self["canvas"]
		de_la, la = stare["de_la_grade"], stare["la_grade"]
		acum = stare["pozitie_grade"]
		if la is None:
			# target is unknown (step, movement without stop, memorized position without linked satellite): until now the canvas remained
			# with the movement arc from before; now it shows only the direction, if known
			self._deseneazaFaraTinta(panza, stare)
			return
		procent = stare["procent"]
		if de_la is None and acum is None and stare.get("plecare_estimata_grade") is not None and \
				stare.get("pozitie_estimata_grade") is not None:
			# departure unknown, but estimated from the last position caught with signal (MOT1): antenna moves on an arc
			# according to motor speed, like a known move
			de_la, acum = stare["plecare_estimata_grade"], stare["pozitie_estimata_grade"]
		if procent < 0 and stare.get("procent_estimat", -1) >= 0:
			# estimated bar (from the estimated path or, without departure, from time)
			procent = stare["procent_estimat"]
		plecare = de_la is not None
		if de_la is None:
			de_la = la
		# A target alone does not establish a current direction.
		fara_antena = acum is None
		if acum is None:
			acum = de_la

		din_spate, sud = desenDinSpate()
		bolta = self._bolta(stare, de_la, la, acum)
		panza.clear()
		panza.fill(0, 0, self._s(PANZA_L), self._s(PANZA_I), FOND)
		deseneazaRotirea(panza, self._factor, de_la, la, acum, procent, bool(stare.get("pozitie_confirmata")),
			stare["secunde_trecute"], sateliti=self._satelitiPeArc(stare), antena=not fara_antena, plecare=plecare,
			sosit=bool(stare.get("pozitie_confirmata")) and not stare.get("manual") and not stare.get("fara_semnal_la_sosire"),
			eticheta=self._eticheta if self._font is not None else None, din_spate=din_spate, sud=sud, bolta=bolta)
		panza.flush()

	def _deseneazaFaraTinta(self, panza, stare):
		panza.clear()
		panza.fill(0, 0, self._s(PANZA_L), self._s(PANZA_I), FOND)
		deseneazaFaraTinta(panza, self._factor, stare.get("directie"), stare["procent"], stare["a_ajuns"],
			stare["secunde_trecute"], din_spate=desenDinSpate()[0])
		panza.flush()

	def _eticheta(self, x, y, latime, inaltime, culoare, text, aliniere):
		"""degrees next to a point on the arc. The background given to the text is the canvas background: the text is smoothed towards it and
		does not fill anything around (eTextPara::blit writes only the pixels of the letters). With enlarged text, the box grows to the font
		size: towards the side where the label extends (after alignment) and likewise up and down, without leaving the canvas."""
		orizontal = {"stanga": RT_HALIGN_LEFT, "dreapta": RT_HALIGN_RIGHT}.get(aliniere, RT_HALIGN_CENTER)
		l2, i2 = MT.inaltimeCod(int(round(latime))), MT.inaltimeCod(int(round(inaltime)))
		if (l2, i2) != (int(round(latime)), int(round(inaltime))):
			if aliniere == "dreapta":
				x -= l2 - latime
			elif aliniere != "stanga":
				x -= (l2 - latime) / 2.0
			y -= (i2 - inaltime) / 2.0
			x = min(max(0.0, x), float(max(0, self._s(PANZA_L) - l2)))
			y = min(max(0.0, y), float(max(0, self._s(PANZA_I) - i2)))
			latime, inaltime = l2, i2
		self["canvas"].writeText(int(round(x)), int(round(y)), int(round(latime)), int(round(inaltime)), culoare, FOND,
			self._font, text, orizontal | RT_VALIGN_CENTER)

	def _bolta(self, stare, de_la, la, acum):
		"""entire arc for deseneazaRotirea (established location), or None: geometry (HdsMotorStare.boltaVizibila) and
		satellites with channels are taken once per move, departure, target, and position angles at each frame"""
		# minimum elevation of the drawing (setting, 0.7.7) enters the key: changed, ends are recalculated. And
		# satellites with channels (HdsMotorStare.pozitiiCuCanale, lamedb read by its worker, not on the interface thread):
		# when the list comes or changes, the arc is rebuilt at the next frame, without waiting (FSD0412A, MPC0412A).
		cu_canale = pozitiiCuCanale()
		cheie = (stare["slot"], stare["de_la_orbital"], stare["la_orbital"], stare.get("plecare_estimata_orbital", -1), elevatieDesen(),
			cu_canale)
		if getattr(self, "_bolta_cheie", None) != cheie:
			self._bolta_cheie = cheie
			b = boltaVizibila(stare["slot"])
			self._bolta_baza = None
			if b is not None:
				sateliti = []
				for orbital, grade in satelitiPeArc(stare["slot"]):
					if orbital in cu_canale and orbital not in (stare["de_la_orbital"], stare["la_orbital"], stare.get("plecare_estimata_orbital", -1)):
						unghi, afara = unghiPeBolta(grade, b)
						if unghi is not None:
							sateliti.append((unghi, afara))
				self._bolta_baza = (b, sateliti)
		if self._bolta_baza is None:
			return None
		b, sateliti = self._bolta_baza
		unghiuri = [unghiPeBolta(grade, b)[0] for grade in (de_la, la, acum)]
		if None in unghiuri:
			return None
		return {"a": b["a"], "de_la": unghiuri[0], "la": unghiuri[1], "acum": unghiuri[2], "sateliti": sateliti,
			"capete": (gradeScurt(b["grade_vest"]), gradeScurt(b["grade_est"])), "sud": gradeScurt(b["sud"]),
			"limite": (b["limita_vest"], b["limita_est"])}

	def _satelitiPeArc(self, stare):
		"""degrees of the other satellites in the tuner list (without departure and target). List is taken once per move,
		not twice per second."""
		cheie = (stare["slot"], stare["de_la_orbital"], stare["la_orbital"], stare.get("plecare_estimata_orbital", -1))
		if self._sateliti_cheie != cheie:
			self._sateliti_cheie = cheie
			self._sateliti = [grade for orbital, grade in satelitiPeArc(stare["slot"])
				if orbital not in (stare["de_la_orbital"], stare["la_orbital"], stare.get("plecare_estimata_orbital", -1))]
		return self._sateliti


# releasing and holding the arrows also reach the key maps (keymap.xml:616-624); standard dialogs do not have
# them, so enigma2 wrote "unknown action" in the log at every Down from a list. Ours do nothing with them.
TASTE_FARA_EFECT = ("leftUp", "rightUp", "upUp", "downUp", "leftRepeated", "rightRepeated", "upRepeated", "downRepeated")


def _fara_efect():
	pass


def _linisteste(ecran):
	harta = ecran.get("actions")
	if harta is not None:
		for nume in TASTE_FARA_EFECT:
			harta.actions.setdefault(nume, _fara_efect)


class HdsMotorAlegere(ChoiceBox):
	"""list (satellites, memorized positions, limits, tuners): image ChoiceBox, without color shortcuts"""

	def __init__(self, session, **k):
		ChoiceBox.__init__(self, session, **k)
		self.skinName = ["ChoiceBox"]
		_linisteste(self)


class HdsMotorActiuni(HdsMotorAlegere):
	"""Fit keyless rows to the actual list height, including scaled 720p skins."""

	def __init__(self, session, **options):
		HdsMotorAlegere.__init__(self, session, **options)
		self.onLayoutFinish.append(self._fitRows)

	def _fitRows(self):
		menu = self["list"]
		height = menu.instance.getItemHeight()
		width = menu.instance.size().width()
		if height <= 0 or width <= 0:
			return
		from enigma import gFont
		menu.l.setFont(0, gFont(_fontHds("Regular"), max(1, round(height * .58))))
		for row in self.list:
			label = row[1]
			row[1] = (label[0], height // 3, 0, width - height, height) + label[5:]
		menu.setList(self.list)


class HdsMotorLimite(ChoiceBox):
	"""“Limits” window: commands, with what the receiver knows about limits above (last command sent) and below
	(when the east and west limit were set), in place of the "description" of the ChoiceBox in the skin."""

	def __init__(self, session, descriere="", **k):
		ChoiceBox.__init__(self, session, **k)
		self.skinName = ["ChoiceBox"]
		self["description"] = Label(descriere)
		self.setTitle(_("Limite"))
		self._titluLimite = k.get("title", "")
		self.onLayoutFinish.append(self._unRand)
		_linisteste(self)

	def _unRand(self):
		"""top text on a single row: when it does not fit, it scrolls (in the skin's two-row box a long status broke
		into three rows and was cut, especially with enlarged text)"""
		try:
			self["text"].instance.setNoWrap(1)
			self["text"].setText("")
			self["text"].setText(self._titluLimite)
		except Exception as e:
			print("[HdsDishMotor] textul limitelor pe un rand: %r" % (e,))


class HdsMotorNumar(InputBox):
	"""memorized position number: image InputBox"""

	def __init__(self, session, **k):
		InputBox.__init__(self, session, **k)
		self.skinName = ["InputBox"]
		_linisteste(self)


class HdsMotorIntrebare(MessageBox):
	"""Until ANT0712A, the question before commands that overwrite something in the motor (memorization, limits). The request:
	"No antenna moves on the receiver without a «Yes». Move what you want": commands go directly, and
	the screen no longer opens it. The class remains for extensions or skins that request it by name."""

	def __init__(self, session, text):
		MessageBox.__init__(self, session, text, type=MessageBox.TYPE_YESNO, default=False)
		self.skinName = ["MessageBox"]
		_linisteste(self)

	def alwaysOK(self):
		pass


class HdsDishMotorEcran(HdsDishMotor):
	"""Same panel, opened by user from menu ("Antenna rotation"), plus motor commands in a band below it. It remains on screen even
	when the motor is at rest. All commands pass through Components/HdsMotorComenzi.py (same place as the web page); the screen
	only calls them and shows what they say. The tuner is taken only at the first command (whoever opens the screen just to
	see the rotation does not lose their program) and is given back at exit, with the program restored."""
	skinName = ["HdsDishMotorEcran", "HdsDishMotor"]
	# screen requested from menu: without the automatic panel's EXIT map (EXIT is cancel from the action map, which closes it)
	AUTOMAT = False
	# POWER on remote control: standby is received (mytest.py requests ALLOW_SUSPEND), and standby stops the
	# motor, starts the limits, and gives the tuner back (revision m3); without this, POWER did nothing while the screen was open
	ALLOW_SUSPEND = Screen.SUSPEND_STOPS

	SKIN = """
	<screen name="HdsDishMotorEcran" flags="wfNoBorder" position="center,center" size="900,694" zPosition="100" backgroundColor="#101820" title="Rotirea antenei">
		<eLabel position="0,0" size="900,694" backgroundColor="#0b1219" zPosition="-2" />
		<eLabel position="0,0" size="900,3" backgroundColor="#38b6ff" zPosition="-1" />
		<widget source="titlu" render="Label" position="20,14" size="860,40" font="Regular;30" foregroundColor="#ffffff" backgroundColor="#0b1219" transparent="1" halign="center" valign="center" noWrap="1" />
		<widget source="canvas" render="Canvas" position="20,60" size="860,250" />
		<widget source="plecare" render="Label" position="20,318" size="280,64" font="Regular;22" foregroundColor="#b99cff" backgroundColor="#0b1219" transparent="1" halign="left" valign="top" />
		<widget source="curent" render="Label" position="310,318" size="280,64" font="Regular;22" foregroundColor="#38b6ff" backgroundColor="#0b1219" transparent="1" halign="center" valign="top" />
		<widget source="tinta" render="Label" position="600,318" size="280,64" font="Regular;22" foregroundColor="#ffc250" backgroundColor="#0b1219" transparent="1" halign="right" valign="top" />
		<widget source="ramas" render="Label" position="20,388" size="860,30" font="Regular;24" foregroundColor="#d7e3ec" backgroundColor="#0b1219" transparent="1" halign="center" valign="center" noWrap="1" />
		<widget source="detaliu" render="Label" position="20,420" size="860,26" font="Regular;16" foregroundColor="#6f8ba3" backgroundColor="#0b1219" transparent="1" halign="center" valign="center" noWrap="1" />
		<widget source="viteza" render="Label" position="20,446" size="860,26" font="Regular;18" foregroundColor="#8fb3cc" backgroundColor="#0b1219" transparent="1" halign="center" valign="center" noWrap="1" />
		<eLabel position="20,476" size="860,2" backgroundColor="#1b2836" />
		<widget source="comenzi_stare" render="Label" position="20,486" size="420,28" font="Regular;21" foregroundColor="#d7e3ec" backgroundColor="#0b1219" transparent="1" halign="left" valign="center" noWrap="1" />
		<widget source="limite" render="Label" position="450,486" size="430,28" font="Regular;21" foregroundColor="#d7e3ec" backgroundColor="#0b1219" transparent="1" halign="right" valign="center" noWrap="1" />
		<widget source="limite_oprite" render="Label" position="20,486" size="860,28" font="Regular;21" foregroundColor="#ff6b6b" backgroundColor="#0b1219" transparent="1" halign="right" valign="center" noWrap="1" />
		<widget source="mesaj" render="Label" position="20,516" size="860,52" font="Regular;21" foregroundColor="#ffc250" backgroundColor="#0b1219" transparent="1" halign="left" valign="top" />
		<widget source="semnal" render="Label" position="20,570" size="860,28" font="Regular;21" foregroundColor="#4ad991" backgroundColor="#0b1219" transparent="1" halign="left" valign="center" noWrap="1" />
		<widget source="ajutor" render="Label" position="20,600" size="860,56" font="Regular;17" foregroundColor="#6f8ba3" backgroundColor="#0b1219" transparent="1" halign="left" valign="top" noWrap="1" />
		<widget name="bara_rosu" position="20,664" size="6,22" backgroundColor="#e53935" />
		<widget source="key_red" render="Label" position="32,661" size="200,28" font="Regular;19" foregroundColor="#d7e3ec" backgroundColor="#0b1219" transparent="1" halign="left" valign="center" noWrap="1" />
		<widget name="bara_verde" position="240,664" size="6,22" backgroundColor="#43a047" />
		<widget source="key_green" render="Label" position="252,661" size="200,28" font="Regular;19" foregroundColor="#d7e3ec" backgroundColor="#0b1219" transparent="1" halign="left" valign="center" noWrap="1" />
		<widget source="key_yellow" render="Label" position="472,661" size="200,28" font="Regular;19" foregroundColor="#d7e3ec" backgroundColor="#0b1219" transparent="1" halign="left" valign="center" noWrap="1" />
		<widget name="bara_galben" position="460,664" size="6,22" backgroundColor="#fdd835" />
		<widget name="bara_albastru" position="680,664" size="6,22" backgroundColor="#1e88e5" />
		<widget source="key_blue" render="Label" position="692,661" size="188,28" font="Regular;19" foregroundColor="#d7e3ec" backgroundColor="#0b1219" transparent="1" halign="left" valign="center" noWrap="1" />
	</screen>
	"""

	@staticmethod
	def skinMarit(skin, procent):
		"""Screen skin at text size `procent` (config.osd.fontscale; skin.py enlarges the font, not the box): the message
		(refusal of a command, "no tuner") has room for two full rows, and what is below it and the window descends
		by the difference. The box of 52 px (at 1280) held one row and a bit: from 105 % the second row was cut. At
		100 % (and below) the skin remains the previous one."""
		k = max(100, int(procent))
		if k <= 100:
			return skin
		e = 52 * k * k // 10000 - 52 + 8
		# the screen (694 at layout width 1280) does not exceed the 720 rows of the screen: with help on two rows (MOT0612A)
		# at 130 % it would have reached 737 and the colored keys would have fallen below the TV edge (capture from emulator);
		# 16 are enough for two full rows of the message at 130 %, and 10 remain for the taller letters of the keys
		e = min(e, 720 - 694 - 10)

		def muta(m):
			x, y = int(m.group(1)), int(m.group(2))
			return 'position="%d,%d"' % (x, y + e if y >= 570 else y)
		skin = re.sub(r'position="(\d+),(\d+)"', muta, skin)
		skin = skin.replace('size="900,694"', 'size="900,%d"' % (694 + e))
		return skin.replace('position="20,516" size="860,52"', 'position="20,516" size="860,%d"' % (52 + e))

	def __init__(self, session):
		try:
			import skin
			self.SKIN = self.skinMarit(HdsDishMotorEcran.SKIN, skin.getFontScalePercent())
		except Exception:
			pass
		HdsDishMotor.__init__(self, session)
		for nume in ("comenzi_stare", "limite", "limite_oprite", "mesaj", "semnal", "ajutor", "key_red", "key_green",
				"key_yellow", "key_blue"):
			self[nume] = StaticText("")
		for nume in BARE:
			self[nume] = Label("")
		self._bare_vazute = None
		self._memorareAfisata = None
		self.setTitle(_("Rotirea antenei"))
		self["actiuni"] = ActionMap(["OkCancelActions", "DirectionActions", "ColorActions", "NumberActions"], {
			"cancel": self.iesire,
			"ok": self._okMotor,
			"red": self.oprire,
			"left": lambda: self._comanda(lambda c: c.pas(False, "ecran")),
			"right": lambda: self._comanda(lambda c: c.pas(True, "ecran")),
			"up": lambda: self._marime(+1),
			"down": lambda: self._marime(-1),
			"4": lambda: self._comanda(lambda c: c.continuu(False, "ecran")),
			"6": lambda: self._comanda(lambda c: c.continuu(True, "ecran")),
			"green": self.satelit,
			"yellow": self.pozitii,
			"blue": self.limite,
			# releasing and holding the arrows also reach the map (keymap.xml:616-624): they do nothing, otherwise the log
			# would write "unknown action" at every press. Holding does not repeat the step: each step is a press.
			"leftUp": self._nimic, "rightUp": self._nimic, "upUp": self._nimic, "downUp": self._nimic,
			"leftRepeated": self._nimic, "rightRepeated": self._nimic, "upRepeated": self._nimic, "downRepeated": self._nimic,
			# NumberActions sends all digits (keymap.xml:307-318); 0 = motor 0 position, 2 = satellite on which the signal is
			# measured (antenna does not move), 4/6 = movement without stop (request AS535, 06.12.2026: the person who lost
			# their satellite searches for it from here), 5 = automatic fine-tuning (request from forum 829: receiver searches
			# by itself, with small steps, for the signal peak; second press stops it). The others do nothing, so the log
			# does not write "unknown action NumberActions/N" at every press
			"0": self.laZero,
			"2": self.masoaraPe,
			"3": self.transponder,
			"5": self.reglajFin,
			"1": self._tasta1,
			"7": self._nimic, "8": self._nimic, "9": self._nimic,
		}, -1)
		panou_automat_oprit("ecran", True)
		# Paint synchronously after layout, before the first visible frame.
		self.onShown.append(self._bate)
		self._pornit = True

	# ------------------------------------------------------------------ commands

	def _comenzi(self):
		from Components.HdsMotorComenzi import comenzi
		return comenzi()

	def _arata(self, rezultat):
		"""Show the command result and refresh the panel immediately."""
		try:
			_ok, text = rezultat
		except (TypeError, ValueError):
			text = ""
		if text:
			self._comenzi()._spune(text)
		# A longer reply can resize the canvas. Paint in the same event.
		self._bate()

	def _comanda(self, functie):
		self._cuSlot(lambda: self._arata(functie(self._comenzi())))

	def _marime(self, delta):
		self._arata(self._comenzi().marimePas(delta))

	def _okMotor(self):
		"""Stop immediately, including while a command is being prepared."""
		c = self._comenzi()
		if c.seMisca() or c.ocupat() or c.reglajInCurs():
			self.oprire()
			return
		items = [
			(_("Mergi la satelit"), "green"),
			(_("Măsoară semnalul pe alt satelit"), "2"),
			(_("Transponder / frecvență"), "3"),
			(_("Poziții memorate"), "yellow"),
			(_("Limite"), "blue"),
			(_("Reglaj fin automat"), "5"),
			(_("Pas spre vest"), "left"), (_("Pas spre est"), "right"),
			(_("Pas mai mic"), "down"), (_("Pas mai mare"), "up"),
			(_("Mișcare spre vest"), "4"), (_("Mișcare spre est"), "6"),
			(_("Mergi la poziția 0 (referința motorului)"), "0"),
			(_("Ieșire"), "cancel")]
		self.session.openWithCallback(self._alegeComanda, HdsMotorActiuni,
			title=_("Rotirea antenei"), list=items, keys=[])

	def _alegeComanda(self, result):
		if result:
			self["actiuni"].actions[result[1]]()

	def hdsGestMouse(self, fel, x=None, y=None, **options):
		"""Use the live canvas bounds after layout. Leave the colour keys to the shared handler."""
		if fel in ("clic", "dublu") and x is not None and y is not None:
			for renderer in self.renderer:
				if getattr(renderer, "source", None) is self["canvas"] and renderer.instance is not None:
					widget = renderer.instance
					p, size = widget.getAbsolutePosition(), widget.size()
					if p.x() <= x < p.x() + size.width() and p.y() <= y < p.y() + size.height():
						self._okMotor()
						return {"facut": "buton", "nume": "key_ok"}
		return None

	def oprire(self):
		self._arata(self._comenzi().opreste("ecran"))

	def iesire(self):
		self.close()

	def _opresteInainteDeDialog(self):
		"""while a dialog is open the motor is at rest: opening it first sends the stop (project B 2.2). Returns True if
		it stopped something (then the dialog does not open: the key was the stop)."""
		c = self._comenzi()
		if c.seMisca() or c.stare in ("trimite", "oprire", "eliberare") or c.reglajInCurs():
			self._arata(c.opreste("ecran"))
			return True
		return False

	def _poateComanda(self):
		c = self._comenzi()
		motiv = c.motivIndisponibil()
		if motiv:
			c._spune(motiv)
			self._bate()
			return False
		return True

	def _cuSlot(self, apoi):
		"""when there are multiple tuners with motor, the first thing is choosing it (once, while the tuner is not taken)"""
		from Components import HdsMotorTuner
		c = self._comenzi()
		tunere = HdsMotorTuner.tunereCuMotor()
		if len(tunere) < 2 or c.tuner is not None or getattr(self, "_slot_ales", False):
			apoi()
			return

		def ales(rezultat):
			if rezultat:
				c.alegeSlot(rezultat[1])
				self._slot_ales = True
				apoi()
		self.session.openWithCallback(ales, HdsMotorAlegere, title=_("Alege tunerul cu motor"),
			list=[(_("Tunerul %s") % nume, slot) for slot, nume in tunere], keys=[])

	def _tasta1(self):
		# the band offers "1: store the fine-tuned position" first; otherwise 1 starts the USALS realignment
		if self._memorareAfisata:
			self.memoreazaReglaj()
		else:
			self.aliniere()

	def aliniere(self):
		if not self._opresteInainteDeDialog() and self._poateComanda():
			self._cuSlot(self._alegeAliniere)

	def _alegeAliniere(self):
		from Components import HdsMotorComenzi, HdsMotorTuner
		c = self._comenzi()
		slot = c._slotAles()
		reason = HdsMotorTuner.refuzFaraLoc(slot)
		if reason:
			self._alegeLocul(reason, self._alegeAliniere)
			return
		sats, best = HdsMotorComenzi.satelitiAliniere(slot)
		if not sats:
			self._arata((False, _("Alege un satelit cu USALS disponibil din locul antenei.")))
			return
		guide = c.stareDict().get("aliniere") or {}
		if guide.get("reper") is not None:
			title = _("Verifică alt satelit fără să miști suportul")
			best = next((o for o, name in sats if o not in (guide["reper"], guide["tinta"])), guide["reper"])
		else:
			title = _("Alege un satelit puternic. Bip la LOCK.")
			if best is not None:
				title += "\n" + _("Propunere după semnalul din istoric")
			else:
				best = c.orbitalCurent()
		items = [("%s   (%s)" % (name, gradeText(_gradeDin(o))), o) for o, name in sats]
		index = next((i for i, item in enumerate(items) if item[1] == best), 0)

		items.insert(0, (_("Schimbă locul antenei"), "loc"))

		def selected(item):
			if item and item[1] == "loc":
				self._alegeLocul(None, self._alegeAliniere)
			elif item:
				self._arata(c.laSatelit(item[1], "ecran", aliniere=True))
		self.session.openWithCallback(selected, HdsMotorAlegere, title=title, list=items, keys=[], selection=index + 1)

	def satelit(self):
		if self._opresteInainteDeDialog() or not self._poateComanda():
			return
		c = self._comenzi()
		refuz = c._refuzFaraLimite() or c._refuzLacat()
		if refuz:
			self._arata((False, refuz))
			return
		self._cuSlot(self._alegeSatelit)

	def _alegeLocul(self, mesaj, apoi):
		"""choosing antenna location (Screens/HdsLocul.py); `apoi()` only if the location changed"""
		from Screens.HdsLocul import deschide
		deschide(self.session, lambda schimbat: apoi() if schimbat else None, mesaj=mesaj)

	def _alegeSatelit(self):
		from Components import HdsMotorTuner, HdsLocul
		c = self._comenzi()
		slot = c._slotAles()
		refuz = HdsMotorTuner.refuzFaraLoc(slot)
		if refuz:
			# without antenna location the USALS motor does not start: message in the band and location choice, then satellite list
			self._arata((False, refuz))
			self._alegeLocul(refuz, self._alegeSatelit)
			return
		toti = HdsMotorTuner.sateliti(slot)
		if not toti:
			self._arata((False, _("Pentru satelitul ales nu există niciun transponder în lista de sateliți, deci receptorul nu are ce acorda.")))
			return
		# only satellites that the kernel has: USALS ones below the horizon from the antenna location would be refused (d45ed988b;
		# assistance 457322, 15.11.2026). When none remain, the location is probably written wrong: reason in the band and list
		# with row "Change antenna location"
		sateliti = HdsMotorTuner.satelitiPrimiti(slot)
		if not sateliti:
			self._arata((False, HdsMotorTuner.refuzFaraLoc(slot, toti[0][0]) or
				_("Pentru satelitul ales nu există niciun transponder în lista de sateliți, deci receptorul nu are ce acorda.")))
		curent = c.orbitalCurent()
		lista, ales = [], 0
		for i, (orbital, nume) in enumerate(sateliti):
			lista.append(("%s   (%s)" % (nume, gradeText(_gradeDin(orbital))), orbital))
			if orbital == curent:
				ales = i
		titlu = _("Mergi la satelit")
		if HdsLocul.stabilit():
			# list text has room for two rows in the skin (ChoiceBox, 836 x 88)
			titlu = "%s\n%s" % (titlu, _("Locul antenei: %s") % HdsLocul.textLoc())
		# first row changes antenna location (same for all tuners), the rest are satellites
		lista.insert(0, (_("Schimbă locul antenei"), "loc"))
		from Components.HdsMotorComenzi import unghiManualPermis
		if unghiManualPermis():
			lista.append((_("Manual motor angle"), "unghi"))
		self.session.openWithCallback(self._satelitAles, HdsMotorAlegere, title=titlu, list=lista, keys=[],
			selection=ales + 1 if sateliti else 0)

	def _satelitAles(self, rezultat):
		if rezultat and rezultat[1] == "unghi":
			self.session.openWithCallback(self._unghiScris, HdsMotorNumar,
				title=_("Enter a motor angle from -90 to 90 degrees (east +, west -)."), text="0.00")
			return
		if rezultat and rezultat[1] == "loc":
			self._alegeLocul(None, self._alegeSatelit)
			return
		if rezultat:
			self._arata(self._comenzi().laSatelit(rezultat[1], "ecran"))

	def _unghiScris(self, text):
		if text is not None:
			self._arata(self._comenzi().laUnghi(text, "ecran"))

	def laZero(self):
		"""0 key: motor to position 0 (its reference), like the row in Memorized positions"""
		if not self._poateComanda():
			return
		self._comanda(lambda c: c.laReferinta("ecran"))

	def memoreazaReglaj(self):
		# Use the number actually shown, even if a different result arrived since the last redraw.
		p = self._memorareAfisata
		if p:
			self._arata(self._comenzi().confirmaReglaj(p["pozitie"], p["id"], "ecran"))

	def reglajFin(self):
		"""5 key: automatic fine-tuning on the satellite on which the signal is measured (Components/HdsMotorReglajFin.py);
		while it runs, 5, OK, Red or any command key stops it"""
		c = self._comenzi()
		if not c.reglajInCurs() and not self._poateComanda():
			return
		self._comanda(lambda c: c.reglajFin("ecran"))

	def masoaraPe(self):
		"""2 key: satellite on which the signal is measured, without moving the antenna (after position 0 or after steps the person sees if
		they reached the searched satellite)"""
		if self._opresteInainteDeDialog() or not self._poateComanda():
			return
		self._cuSlot(self._alegeAscultat)

	def _alegeAscultat(self):
		c = self._comenzi()
		sateliti = c.satelitiAscultare()
		if not sateliti:
			self._arata((False, _("Pentru satelitul ales nu există niciun transponder în lista de sateliți, deci receptorul nu are ce acorda.")))
			return
		curent = c.orbitalCurent()
		lista, ales = [], 0
		for i, (orbital, nume) in enumerate(sateliti):
			lista.append(("%s   (%s)" % (nume, gradeText(_gradeDin(orbital))), orbital))
			if orbital == curent:
				ales = i
		self.session.openWithCallback(self._ascultatAles, HdsMotorAlegere, title=_("Măsoară semnalul pe (antena nu se mișcă)"),
			list=lista, keys=[], selection=ales)

	def _ascultatAles(self, rezultat):
		if rezultat:
			self._arata(self._comenzi().asculta(rezultat[1], "ecran"))

	def transponder(self):
		if self._opresteInainteDeDialog() or not self._poateComanda():
			return
		self._cuSlot(self._dialogTransponder)

	def _dialogTransponder(self):
		from Components import HdsMotorTuner as T
		from Components.HdsMotorComenzi import transponderAscultare
		from Components.ConfigList import ConfigListScreen
		from Components.config import ConfigSelection, ConfigInteger, getConfigListEntry
		c = self._comenzi()
		orbital = c.orbitalCurent()
		if orbital is None:
			self._alegeAscultat()
			return
		slot = c._slotAles()
		lista = T.transpondereBune(orbital, slot)
		ref = c.referinta or (lista[0] if lista else {})
		ales = next((str(i) for i, t in enumerate(lista) if t == ref), "0" if lista else "manual")

		class HdsMotorTransponder(Screen, ConfigListScreen):
			skin = '''<screen name="HdsMotorTransponder" position="center,center" size="1100,650" title="Transponder / frecvență">
			<widget name="config" position="30,30" size="1040,480" font="Regular;28" itemHeight="48" scrollbarMode="showOnDemand" />
			<widget source="key_red" render="Label" position="30,570" size="450,45" font="Regular;28" />
			<widget source="key_green" render="Label" position="570,570" size="500,45" font="Regular;28" /></screen>'''

			def __init__(dialog, session):
				Screen.__init__(dialog, session)
				dialog.setTitle(_("Transponder / frecvență"))
				dialog.fields = {
					"tp": ConfigSelection([(str(i), T.transponderText(t)) for i, t in enumerate(lista)] + [("manual", _("Introducere manuală"))], ales),
					"frecventa": ConfigInteger(default=ref.get("frequency", 11000000) // 1000, limits=(1, 100000)),
					"sr": ConfigInteger(default=ref.get("symbol_rate", 27500000) // 1000, limits=(1, 100000)),
					"pol": ConfigSelection([(str(i), p) for i, p in enumerate("HVLR")], str(ref.get("polarisation", 0))),
					"sistem": ConfigSelection([("0", "DVB-S"), ("1", "DVB-S2")], str(ref.get("system", 0))),
					"mod": ConfigSelection([("1", "QPSK"), ("2", "8PSK")], str(ref.get("modulation", 1))),
				}
				labels = {"tp": _("Transponder / frecvență"), "frecventa": _("Frecvență (MHz)"), "sr": _("Rata de simbol (kSymb/s)"),
					"pol": _("Polarizare"), "sistem": _("Sistem"), "mod": _("Modulație")}
				ConfigListScreen.__init__(dialog, [getConfigListEntry(labels[k], v) for k, v in dialog.fields.items()], session=session)
				dialog["key_red"] = StaticText(_("Anulează"))
				dialog["key_green"] = StaticText(_("Măsoară semnalul"))
				dialog["actions"] = ActionMap(["OkCancelActions", "ColorActions"], {"cancel": dialog.close, "red": dialog.close,
					"green": dialog.accepta}, -2)

			def accepta(dialog):
				values = {k: v.value for k, v in dialog.fields.items()}
				values.update(fec=0, rolloff=0, pilot=2)
				tp, mesaj = transponderAscultare(orbital, slot, values)
				if tp is None:
					dialog.session.open(MessageBox, mesaj, type=MessageBox.TYPE_ERROR)
				else:
					dialog.close(tp)

		self._tp_dialog = getattr(self, "_tp_dialog", 0) + 1
		generation = self._tp_dialog
		def gata(tp=None):
			if tp is not None and self._pornit and generation == self._tp_dialog and slot == c._slotAles():
				self._arata(c.asculta(orbital, "ecran", transponder=tp))
		self.session.openWithCallback(gata, HdsMotorTransponder)

	def pozitii(self):
		if self._opresteInainteDeDialog() or not self._poateComanda():
			return
		lista = [(_("Mergi la poziția memorată..."), "la"), (_("Memorează aici poziția..."), "memoreaza"),
			(_("Mergi la poziția 0 (referința motorului)"), "zero")]
		c = self._comenzi()
		if c.referinta is not None:
			# first row: position found by the person, memorized and linked to the satellite listened to in Tuner settings (request AS535)
			from Components.HdsMotorComenzi import satelitText
			lista.insert(0, (_("Păstrează aici poziția pentru %s...") % satelitText(c.referinta["orbital_position"]), "pastreaza"))
			lista.append((_("Reperul 0, apoi %s") % satelitText(c.referinta["orbital_position"]),
				("reper", c.referinta["orbital_position"])))
		self._cuSlot(lambda: self.session.openWithCallback(self._pozitieAleasa, HdsMotorAlegere, title=_("Poziții memorate"),
			list=lista, keys=[]))

	def _pozitieAleasa(self, rezultat):
		if not rezultat:
			return
		if isinstance(rezultat[1], tuple) and rezultat[1][0] == "reper":
			self._arata(self._comenzi().reperApoiSatelit(rezultat[1][1], "ecran"))
			return
		if rezultat[1] == "zero":
			self._arata(self._comenzi().laReferinta("ecran"))
			return
		if rezultat[1] == "pastreaza":
			_orbital, propusa, motiv = self._comenzi().pastrarePropusa()
			if motiv:
				self._arata((False, motiv))
				return
			self.session.openWithCallback(self._numarPastrare, HdsMotorNumar,
				title=_("Numărul poziției (1-255)"), windowTitle=_("Poziții memorate"), text=str(propusa), type=Input.NUMBER)
			return
		if rezultat[1] == "memoreaza":
			self._alegeMemorie()
			return
		self.session.openWithCallback(lambda text: self._numarPozitie(rezultat[1], text), HdsMotorNumar,
			title=_("Numărul poziției (1-255)"), windowTitle=_("Poziții memorate"), text="1", type=Input.NUMBER)

	def _alegeMemorie(self):
		from Components import HdsMotorTuner as T
		from Components.HdsMotorComenzi import satelitText
		c = self._comenzi()
		slot = c._slotAles()
		pozitii = T.pozitiiMemorate(slot)
		legaturi = {n: o for n, o, _nume in pozitii}

		def valabil(n):
			if slot is not None and c._slotAles() == slot and (n is None or T.pozitieLegata(slot, n) == legaturi.get(n, -1)):
				return True
			self._arata((False, _("Setările tunerului s-au schimbat. Alege din nou.")))
			return False

		def confirma(text):
			self._numarPozitie("memoreaza", text, valabil)

		def alege(rand):
			if rand and valabil(rand[1]):
				# OK in the editable number field is the final store action.
				self.session.openWithCallback(confirma, HdsMotorNumar, title=_("Numărul poziției (1-255)"),
					windowTitle=_("Memorează aici poziția"), text=str(rand[1] or 1), type=Input.NUMBER)

		lista = [(_("Numărul poziției (1-255)"), None)]
		if not pozitii:
			alege(lista[0])
			return
		curent = c.orbitalCurent()
		ales = 0
		for n, orbital, nume in pozitii:
			if orbital == curent:
				ales = len(lista)
			lista.append(("%03d   |   %s" % (n, nume or satelitText(orbital)), n))
		self.session.openWithCallback(alege, HdsMotorAlegere, title=_("Memorează aici poziția..."),
			list=lista, keys=[], selection=ales)

	def _numarPozitie(self, actiune, text, verifica=None):
		if text is None:
			return
		try:
			pozitie = int(text)
		except ValueError:
			pozitie = 0
		if not 1 <= pozitie <= 255:
			self._arata((False, _("Poziția trebuie să fie un număr între 1 și 255.")))
			return
		c = self._comenzi()
		if actiune == "la":
			self._arata(c.laPozitie(pozitie, "ecran"))
			return
		if verifica is not None and not verifica(pozitie):
			return
		self._arata(c.memoreaza(pozitie, True, "ecran"))

	def _numarPastrare(self, text):
		if text is None:
			return
		try:
			pozitie = int(text)
		except ValueError:
			pozitie = 0
		if not 1 <= pozitie <= 255:
			self._arata((False, _("Poziția trebuie să fie un număr între 1 și 255.")))
			return
		c = self._comenzi()
		self._arata(c.pastreaza(pozitie, True, "ecran"))

	def limite(self):
		if self._opresteInainteDeDialog() or not self._poateComanda():
			return
		lista = [(_("Limita de est este aici"), "est"), (_("Limita de vest este aici"), "vest"),
			(_("Pornește limitele"), "pornite"), (_("Oprește limitele (periculos)"), "oprite")]
		# above the commands, what the receiver knows about limits (motor does not report them): last command sent
		# and when each limit was set (Components/HdsMotorComenzi.limiteTexte, same texts as in web)
		from Components import HdsMotorComenzi
		texte = HdsMotorComenzi.stareComenzi().get("limite_texte") or {}
		titlu = texte.get("stare") or _("Limite")
		descriere = "\n".join(t for t in (texte.get("est_scurt"), texte.get("vest_scurt")) if t)
		self._cuSlot(lambda: self.session.openWithCallback(self._limitaAleasa, HdsMotorLimite, title=titlu,
			list=lista, keys=[], descriere=descriere))

	def _limitaAleasa(self, rezultat):
		if not rezultat:
			return
		c = self._comenzi()
		actiune = rezultat[1]
		if actiune == "pornite":
			self._arata(c.limitePornite("ecran"))
		elif actiune == "est":
			self._arata(c.limitaEst(True, "ecran"))
		elif actiune == "vest":
			self._arata(c.limitaVest(True, "ecran"))
		elif actiune == "oprite":
			# the warning (stopper, cable) comes in the message at the end, and the band stays red while they are stopped
			self._arata(c.limiteOprite(True, "ecran"))

	# ------------------------------------------------------------------ bottom band

	def _banda(self, stare=None):
		from Components import HdsMotorComenzi
		d = (stare or {}).get("comenzi") or HdsMotorComenzi.stareComenzi()
		c = self._comenzi()
		motiv = c.motivIndisponibil()
		bucati = []
		self._memorareAfisata = None
		if motiv:
			# without tuner with motor the band says the reason and that's it; command keys do nothing, EXIT closes
			for nume in ("comenzi_stare", "limite", "limite_oprite", "semnal", "key_red", "key_green", "key_yellow", "key_blue"):
				self._pune(nume, "")
			self._arataBarele(False)
			self._pune("mesaj", motiv)
			self._pune("ajutor", _("EXIT: ieșire"))
			self._reaseaza()
			return
		self._arataBarele(True)
		# own msgid: "Stop" is translated everywhere as receiver shutdown ("Shutdown")
		self._pune("key_red", _("Oprește motorul"))
		self._pune("key_green", _("Mergi la satelit"))
		# A lock is a cue to open the existing position list, never a request to write to the motor.
		signal = d.get("semnal") or {}
		can_save = signal.get("citit") and signal.get("prins") and not d.get("reglaj") and not d.get("lacat_proba")
		self._pune("key_yellow", _("Salvează") + "..." if can_save else _("Poziții memorate"))
		self._pune("key_blue", _("Limite"))
		if d.get("oprire_automata_s") is None:
			# before the first command the state does not have the tuner: names of tuners with motor, from their settings
			tuner = d.get("tuner") or ""
			if not tuner:
				try:
					from Components import HdsMotorTuner
					tuner = ", ".join(n for _s, n in HdsMotorTuner.tunereCuMotor())
				except Exception:
					tuner = ""
			if tuner:
				bucati.append(_("Tunerul %s are motor") % tuner)
		bucati.append(_("Pas: %d") % d["pas"])
		if d.get("oprire_automata_s") is not None:
			# while the motor runs, the tuner name place is taken by automatic stop (otherwise the row is cut at "6 min 8 s")
			bucati.append(_("Oprire singură în %s") % secundeText(d["oprire_automata_s"]))
		self._pune("comenzi_stare", "   |   ".join(bucati))
		# limit status: from commands given now or, until the first one, from the last command remembered by the receiver
		texte = d.get("limite_texte") or {}
		if d.get("limite_stare", d["limite"]) == "oprite":
			self._pune("limite", "")
			self._pune("limite_oprite", texte.get("scurt") or _("Limitele sunt oprite. Pornesc singure la ieșire."))
		else:
			self._pune("limite_oprite", "")
			self._pune("limite", texte.get("scurt") or (_("Limite: pornite") if d["limite"] == "pornite" else _("Limite: nu se știe")))
		mesaj = d.get("motiv") or ""
		vechime = d.get("motiv_de_acum_s")
		if mesaj and not d.get("eroare") and vechime is not None and vechime > MESAJ_S and d["stare"] != "misca_nucleu":
			mesaj = ""
		if d.get("reglaj_text") and not (d.get("eroare") and mesaj):
			# automatic fine-tuning: progress or result, until the next command (a motor error has priority)
			mesaj = d["reglaj_text"]
			if not d.get("lacat_proba"):
				self._memorareAfisata = c.pozitieReglata("ecran")
				if self._memorareAfisata:
					mesaj += "\n1: " + self._memorareAfisata["text"]
		guide = d.get("aliniere")
		if guide and not d.get("eroare"):
			mesaj = guide["text"]
			self._pune("titlu", _("Verificare USALS") if guide["verificare"] else _("Realiniere USALS"))
			self._pune("ramas", _("1: verifică alt satelit") if guide["reper"] is not None else _("Bip la LOCK"))
			self._pune("detaliu", d.get("referinta_scurt") or "")
		if d.get("lacat_proba"):
			mesaj = _("Mod de probă: se pot trimite numai oprirea și pornirea limitelor.")
		self._pune("mesaj", mesaj)
		self._pune("semnal", self._textSemnal(d))
		# history and dB peak on the same row, without covering each other (TUR1212J, AS590)
		randuri = [t for t in (signal.get("istoric_text"), signal.get("varf_text")) if t]
		if randuri:
			self._pune("viteza", "   ".join(randuri))
		# LTR marks keep the two physical keys in order even when both labels are right-to-left.
		keys = _("Stânga/Dreapta: un pas   Sus/Jos: mărimea pasului   4/6: mișcare fără oprire   OK: oprire   EXIT: ieșire")
		if not (c.seMisca() or c.ocupat() or c.reglajInCurs()):
			# at rest OK opens the commands: the rest of the row already translated for that state
			repaus = _("← Vest / Est →: un pas   Sus/Jos: mărimea pasului   4/6: mișcare fără oprire   OK/clic: comenzi   EXIT: ieșire")
			keys = "   ".join(keys.split("   ")[:1] + repaus.split("   ")[1:])
		self._pune("ajutor", "%s\n\u200e← %s \u200e/ %s →\u200e   %s" % (
			keys,
			_("Vest"), _("Est"),
			_("0: poziția 0 a motorului   2: semnalul pe alt satelit   5: reglaj fin automat")))
		self._reaseaza()

	def _arataBarele(self, da):
		if self._bare_vazute is not da:
			self._bare_vazute = da
			for nume in BARE:
				if da:
					self[nume].show()
				else:
					self[nume].hide()

	def _nimic(self):
		pass

	def _textSemnal(self, d):
		if not d.get("tuner_luat"):
			return _("La prima comandă programul se oprește; revine când ieși.")
		semnal = d.get("semnal")
		# briefly ("7,0°V 11680 H"), so that SNR and power fit on the same row (request AS535, 06.12.2026)
		loc = d.get("referinta_scurt") or ("%s  %s" % (d.get("referinta_satelit", ""), d.get("referinta", ""))).strip()
		if semnal is None:
			return ""
		if not semnal.get("citit"):
			return _("Semnalul nu se poate citi pe acest tuner.")
		if semnal.get("prins"):
			if semnal.get("calitate") is not None:
				text = _("Semnal pe %s: recepționat, calitate %d %%") % (loc, semnal["calitate"])
			else:
				text = _("Semnal pe %s: recepționat") % loc
		else:
			text = _("Semnal pe %s: fără semnal") % loc
		try:
			from Components.HdsMotorComenzi import semnalDetalii
			text += semnalDetalii(semnal)
		except ImportError:
			pass
		return text

	# ------------------------------------------------------------------ clock and closing

	def _bate(self):
		if not self._pornit:
			return
		stare = stareMotor()
		from Components.HdsSemnalDetalii import enabled
		bare = enabled("hds_motor_bare_semnal")
		if stare["activ"]:
			self._scrie(stare)
			self._cheie = None
			self._ceas.start(MS_IN_ALUNECARE if stare.get("alunecare") else MS_IN_MISCARE, True)
		else:
			from Components.HdsMotorStare import desenRepaus
			desen = desenRepaus()
			for nume in ("plecare", "curent", "tinta", "viteza"):
				self._pune(nume, "")
			# during a guided USALS realignment the bottom band writes the title, the step and the reference in these labels
			if not (stare.get("comenzi") or {}).get("aliniere"):
				self._pune("titlu", _("Rotirea antenei"))
				self._pune("ramas", desen["sat_text"] or _("Poziția nu se știe"))
				ajutor = _("1: am mutat antena. Realiniere USALS")
				self._pune("detaliu", "%s   %s" % (ajutor, _("3: alt transponder")) if desen["slot"] is not None else ajutor)
			self._ceas.start(MS_IN_ASTEPTARE, True)
		try:
			self._banda(stare)
		except Exception as e:
			print("[HdsMotor] banda ecranului: %r" % (e,))
		if bare:
			self._semnalMare((stare.get("comenzi") or {}).get("semnal"))
		elif stare["activ"]:
			self._deseneaza(stare)
		elif self._cheie is not desen:
			self._deseneazaRepaus(desen)
			self._cheie = desen

	def _deseneazaRepaus(self, desen):
		b = desen["bolta"]
		acum = b["acum"] if b["acum"] is not None else 0.0
		bolta = {"a": b["a"], "de_la": acum, "la": acum, "acum": acum,
			"sateliti": [(sat["unghi"], sat["afara"]) for sat in b["sateliti"]],
			"capete": (b.get("vest_scurt"), b.get("est_scurt")), "sud": b.get("sud_scurt"),
			"limite": (b["limita_vest"], b["limita_est"]),
			"etichete_limite": (b.get("limita_vest_scurt"), b.get("limita_est_scurt"))}
		panza = self["canvas"]
		panza.clear()
		l, h = getattr(self, "_panza_size", (self._s(PANZA_L), self._s(PANZA_I)))
		panza.fill(0, 0, l, h, FOND)
		poz = desen["pozitie_grade"]
		deseneazaRotirea(panza, self._factor, poz, poz, poz, 0, False, 0,
			antena=poz is not None, plecare=False, sosit=True, repaus=True, bolta=bolta,
			din_spate=desen["din_spate"], eticheta=self._eticheta if self._font is not None else None)
		panza.flush()

	def _semnalMare(self, semnal):
		"""Same reading as the motor band, without an extra ioctl for drawing."""
		self._cheie = None
		panza = self["canvas"]
		panza.clear()
		panza.fill(0, 0, self._s(PANZA_L), self._s(PANZA_I), FOND)
		for y, cheie, text, culoare in ((10, "calitate", _("Calitate"), 0x4ad991),
				(130, "putere", _("Putere"), 0x38b6ff)):
			valoare = (semnal or {}).get(cheie)
			if not (semnal or {}).get("citit"):
				valoare = None
			valoare = max(0, min(100, int(valoare))) if valoare is not None else None
			sir = "%s: %s" % (text, "%d %%" % valoare if valoare is not None else "?")
			if self._font is not None:
				self._eticheta(self._s(20), self._s(y), self._s(820), self._s(45), culoare, sir, "stanga")
			panza.fill(self._s(20), self._s(y + 55), self._s(820), self._s(38), BARA_FOND)
			if valoare:
				panza.fill(self._s(20), self._s(y + 55), self._s(820 * valoare / 100.0), self._s(38), culoare)
		panza.flush()

	def _setareSchimbata(self, element):
		"""the screen requested from the menu does not listen to `config.usage.showdish`: that concerns automatic appearance"""
		pass

	def _laInchidere(self):
		"""stopping, limits, position memory, tuner and program: the chain remains in the command module and ends even after
		the screen has closed (does not touch anything on the screen)"""
		HdsDishMotor._laInchidere(self)
		panou_automat_oprit("ecran", False)
		try:
			self._comenzi().elibereaza("ecran")
		except Exception as e:
			print("[HdsMotor] iesirea din ecran: %r" % (e,))


BARE = ("bara_rosu", "bara_verde", "bara_galben", "bara_albastru")


def _gradeDin(orbital):
	from Components.DishMath import orbitalToDegrees
	return orbitalToDegrees(orbital)
