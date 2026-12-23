# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMargini: screen margins (overscan), same logic for the TV screen (Screens/OSDCalibration.py) and for
# the /margini-ecran web page (HdsWebControl/margini_web.py).
#
# Four margins (top, right, bottom, left), in screen pixels (1920 x 1080 at skin HDSatelit), each between 0 and 5%
# of its side. They are kept in the same settings as before: config.osd.cal_left = left, cal_top = top,
# cal_width = -(left + right), cal_height = -(top + bottom); so the saved values remain.
#
# The receiver driver (/proc/stb/fb/dst_left, dst_top, dst_width, dst_height and, where it exists, dst_apply) reads the numbers in base 16, in
# the 720 x 576 space, and asks the display for a reduction across the whole screen (TV image and menus): left = left * W /
# 720, top = top * H / 576, right = (720 - left - width) * W / 720, bottom = (576 - top - height) * H / 576, at most 200 points
# per side. On a receiver without these files (and in the emulator)
# nothing is written: the screen shows only where the margins would end up.
#
# The module imports nothing from enigma2 on load: PC tests use it with their own config and folder.
import os

LATURI = ("sus", "dreapta", "jos", "stanga")
TOATE = "toate"
ALEGERI = (TOATE,) + LATURI
PAS = 2
PROCENT_MAXIM = 5
CALE_FB = "/proc/stb/fb"
SPATIU = (720, 576)


def N_(text):
	"""Marker for xgettext (--keyword=N_): texts are translated upon use."""
	return text


NUME = {
	TOATE: N_("Toate laturile odată"),
	"sus": N_("Latura de sus"),
	"dreapta": N_("Latura din dreapta"),
	"jos": N_("Latura de jos"),
	"stanga": N_("Latura din stânga"),
}


def implicite():
	return dict((l, 0) for l in LATURI)


def maxim(latura, latime, inaltime):
	"""Max margin per side: 5% of width (left, right) or height (top, bottom), even number."""
	baza = inaltime if latura in ("sus", "jos") else latime
	return int(baza * PROCENT_MAXIM // 100) // 2 * 2


def limiteaza(margini, latime, inaltime):
	"""Integer margins, between 0 and max; a missing or invalid side is 0."""
	rez = {}
	for l in LATURI:
		try:
			v = int((margini or {}).get(l, 0))
		except (TypeError, ValueError):
			v = 0
		rez[l] = max(0, min(maxim(l, latime, inaltime), v))
	return rez


def muta(margini, latura, delta, latime, inaltime):
	"""Margins after the chosen side (or all) moved by `delta` toward center (+) or edge (-)."""
	m = dict(limiteaza(margini, latime, inaltime))
	for l in (LATURI if latura == TOATE else (latura,)):
		if l in m:
			m[l] += delta
	return limiteaza(m, latime, inaltime)


def ajutorPotrivire(faza, traduce):
	"""Use the same visual checkpoints on the receiver and in the browser."""
	if faza == "scan":
		return traduce("Cadrul se micșorează automat. Apasă OK când vezi toate cele patru laturi pe televizor.")
	if faza == "confirm":
		return traduce("Se vede tot cadrul? Salvează în 20 de secunde sau revii la reglajul anterior.")
	if faza == "limit":
		return traduce("Ai ajuns la limită. Dacă vezi tot cadrul, apasă OK în 20 de secunde. Altfel, renunță.")
	if faza == "error":
		return traduce("Receptorul nu a putut aplica marginile.")
	return traduce("Albastru pornește potrivirea asistată.")


class Potrivire:
	"""Sweep in desktop pixels. Only the viewer can observe cropping after HDMI."""

	def __init__(self, latime, inaltime):
		self.latime, self.inaltime = latime, inaltime
		self.margini = implicite()
		self.faza = "scan"
		# Distinguish delayed web actions from a new preview.
		self.id = os.urandom(8).hex()

	def avanseaza(self):
		self.margini = muta(self.margini, TOATE, PAS, self.latime, self.inaltime)
		if all(self.margini[l] == maxim(l, self.latime, self.inaltime) for l in LATURI):
			self.faza = "limit"


def delta_sageata(latura, sageata, pas=PAS):
	"""Margin change per arrow press: arrow toward the side edge shrinks it, opposite arrow expands it; for all
	sides, Top and Right expand the frame, Bottom and Left shrink it; an arrow along the side does nothing."""
	if latura == TOATE:
		return -pas if sageata in ("up", "right") else pas
	spre_margine = {"sus": "up", "jos": "down", "stanga": "left", "dreapta": "right"}[latura]
	opusa = {"up": "down", "down": "up", "left": "right", "right": "left"}[spre_margine]
	if sageata == spre_margine:
		return -pas
	if sageata == opusa:
		return pas
	return 0


def urmatoarea(latura):
	"""Side after `latura` at OK: all, top, right, bottom, left, then all again."""
	i = ALEGERI.index(latura) if latura in ALEGERI else 0
	return ALEGERI[(i + 1) % len(ALEGERI)]


def dreptunghi(margini, latime, inaltime):
	"""(x, y, width, height) of the area remaining between margins."""
	m = limiteaza(margini, latime, inaltime)
	return m["stanga"], m["sus"], latime - m["stanga"] - m["dreapta"], inaltime - m["sus"] - m["jos"]


def valori_driver(margini, latime, inaltime):
	"""(left, top, width, height) for /proc/stb/fb/dst_*, in 720 x 576 space."""
	m = limiteaza(margini, latime, inaltime)
	sx, sy = SPATIU
	stanga = int(round(m["stanga"] * sx / float(latime)))
	dreapta = int(round(m["dreapta"] * sx / float(latime)))
	sus = int(round(m["sus"] * sy / float(inaltime)))
	jos = int(round(m["jos"] * sy / float(inaltime)))
	return stanga, sus, sx - stanga - dreapta, sy - sus - jos


def areDriver(cale=CALE_FB):
	"""Receiver can move display: has /proc/stb/fb/dst_left (like CanChangeOsdPosition in SystemInfo and
	OE-Alliance). dst_apply NOT required: old Vu+ drivers (Vu+ Solo SE, 0.7.4 and 0.7.5) only have dst_left, dst_top,
	dst_width and dst_height and apply changes automatically; with dst_apply requested, nothing was written to them, and saved
	margins didn't reach the driver (Ozgur, e-mail 6322; driver remained at 0, 0, 2D0, 240; TODO 14.11 23:45)."""
	return os.path.isfile(os.path.join(cale, "dst_left"))


def aplica(margini, latime, inaltime, cale=CALE_FB, la_pornire=False):
	"""Writes margins to driver (per 16, as read), then dst_apply only where available (like OE-Alliance). At
	boot, with all margins 0, corrects a driver that started undersized; skips write if values already
	correct or unreadable. Returns true if written."""
	if not areDriver(cale):
		return False
	m = limiteaza(margini, latime, inaltime)
	valori = valori_driver(m, latime, inaltime)
	if la_pornire and not any(m.values()):
		try:
			acum = []
			for nume in ("dst_left", "dst_top", "dst_width", "dst_height"):
				with open(os.path.join(cale, nume), encoding="ascii") as f:
					acum.append(int(f.read().strip(), 16))
		except (IOError, OSError, ValueError):
			return False
		if tuple(acum) == valori:
			return False
	stanga, sus, w, h = valori
	try:
		for nume, v in (("dst_left", stanga), ("dst_top", sus), ("dst_width", w), ("dst_height", h)):
			with open(os.path.join(cale, nume), "w", encoding="ascii") as f:
				f.write("%08x\n" % v)
		if os.path.isfile(os.path.join(cale, "dst_apply")):
			with open(os.path.join(cale, "dst_apply"), "w", encoding="ascii") as f:
				f.write("1\n")
	except (IOError, OSError) as e:
		print("[HdsMargini] nu s-a putut scrie in %s: %s" % (cale, e))
		return False
	return True


def initConfig(config=None):
	if config is None:
		from Components.config import config
	if "osd" not in config.content.items:
		from Components.config import ConfigSubsection
		config.osd = ConfigSubsection()
	items = config.osd.content.items
	if "cal_left" not in items or "cal_top" not in items or "cal_width" not in items or "cal_height" not in items:
		from Components.config import ConfigInteger
		# Limits include saved values from old screen (negative offsets); screen brings them between 0 and max.
		if "cal_left" not in items:
			config.osd.cal_left = ConfigInteger(default=0, limits=(-60, 200))
		if "cal_top" not in items:
			config.osd.cal_top = ConfigInteger(default=0, limits=(-60, 200))
		if "cal_width" not in items:
			config.osd.cal_width = ConfigInteger(default=0, limits=(-400, 0))
		if "cal_height" not in items:
			config.osd.cal_height = ConfigInteger(default=0, limits=(-400, 0))
	return config.osd


def citeste(latime, inaltime, config=None):
	"""Saved margins (or currently set in config), brought between 0 and max."""
	o = initConfig(config)
	stanga, sus = int(o.cal_left.value), int(o.cal_top.value)
	return limiteaza({"stanga": stanga, "sus": sus, "dreapta": -int(o.cal_width.value) - stanga,
		"jos": -int(o.cal_height.value) - sus}, latime, inaltime)


def pune(margini, latime, inaltime, config=None, salveaza=False, configfile=None):
	"""Margins in config (cal_*); with save=True, also on disk."""
	o = initConfig(config)
	m = limiteaza(margini, latime, inaltime)
	o.cal_left.value = m["stanga"]
	o.cal_top.value = m["sus"]
	o.cal_width.value = -(m["stanga"] + m["dreapta"])
	o.cal_height.value = -(m["sus"] + m["jos"])
	if salveaza:
		for el in (o.cal_left, o.cal_top, o.cal_width, o.cal_height):
			el.save()
		if configfile is None:
			try:
				from Components.config import configfile
			except ImportError:
				configfile = None
		if configfile is not None:
			configfile.save()
	return m


def marimeEcran():
	try:
		from enigma import getDesktop
		s = getDesktop(0).size()
		if s.width() > 0 and s.height() > 0:
			return s.width(), s.height()
	except Exception:
		pass
	return 1920, 1080


def textValori(margini, traducere=None):
	t = traducere or (lambda s: s)
	# N_: xgettext sees text only via keywords in po/Makefile.am (t is not one of them).
	return t(N_("Sus %(sus)s · Dreapta %(dreapta)s · Jos %(jos)s · Stânga %(stanga)s")) % dict(
		(l, "%d px" % margini[l]) for l in LATURI)


def stare(config=None, latime=None, inaltime=None, cale=CALE_FB, traducere=None):
	"""For web page."""
	t = traducere or (lambda s: s)
	if latime is None or inaltime is None:
		latime, inaltime = marimeEcran()
	m = citeste(latime, inaltime, config)
	driver = areDriver(cale)
	return {
		"margini": m,
		"maxim": dict((l, maxim(l, latime, inaltime)) for l in LATURI),
		"pas": PAS,
		"latime": latime,
		"inaltime": inaltime,
		"driver": driver,
		"text": textValori(m, t),
		"nota": t(N_("Receptorul micșorează imaginea pe loc, cât reglezi.")) if driver else
			t(N_("Acest receptor nu poate muta imaginea; cadrul arată numai unde ar ajunge marginile.")),
	}


def seteaza(argumente, config=None, latime=None, inaltime=None, cale=CALE_FB, configfile=None):
	"""Margins from web (top, right, bottom, left, in pixels; missing = current), saved and applied.
	(True, margins) or (False, reason)."""
	if latime is None or inaltime is None:
		latime, inaltime = marimeEcran()
	m = citeste(latime, inaltime, config)
	for l in LATURI:
		v = argumente.get(l)
		if v is None or v == "":
			continue
		try:
			n = int(v)
		except (TypeError, ValueError):
			return False, N_("Marginile se dau în pixeli, numere întregi.")
		if n < 0 or n > maxim(l, latime, inaltime):
			return False, N_("O margine e între 0 și 5 la sută din latura ei.")
		m[l] = n
	m = pune(m, latime, inaltime, config, salveaza=True, configfile=configfile)
	aplica(m, latime, inaltime, cale)
	return True, m
