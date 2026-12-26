# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMouseTelecomanda.py (TST2312A): the "mouse" key of the Android box remotes, as on Android, and the right stick of a gamepad.
#
# - One press of the key (KEY_MOUSE) shows the arrow and UP/DOWN/LEFT/RIGHT move it, slowly at first, then faster while held; OK = click,
#   OK held = right click; the other keys (EXIT too) do what they always do. One more press ends it and the arrow goes away. The key held
#   goes to the coloured buttons of the screen (Components/HdsSagetiButoane.py), from any screen.
# - The right stick of a gamepad (Components/HdsControlere.py, action "mouse") moves the same arrow, as far as it is pushed, without
#   any mode; pressing it (action "mouse_clic") clicks. The arrow then goes away by itself, like the one of a USB mouse.
# The arrow, the clicks and the button bar over the TV picture are those of the USB mouse (HdsMouseUsb, HdsMouseEcran, HdsBaraMouse).
#
# The remote sends only a key: its code is seen here raw, through a binding without context (porneste, from mytest.py), placed before the web
# browser, which takes the keys while it is on the screen. No enigma2 import when loaded (teste/test_tst2312a_mouse.py).
import time

from Components import HdsMouseEcran as M
from Components.HdsMouseUsb import STANGA, DREAPTA

KEY_MOUSE = 530      # KEY_TOUCHPAD_TOGGLE (0x212): no other use on receivers; the key tables of the boxes give it to "mouse"
KEY_CLIC = 272       # BTN_LEFT
KEY_ENTER = 28
PRIORITATE = -0x7FFFFFFF      # bound at startup, so before the web browser (the same priority, bound when it opens)
APASARE, ELIBERARE, REPETARE, LUNGA = 0, 1, 2, 3
DIRECTII = {M.KEY_UP: (0, -1), M.KEY_DOWN: (0, 1), M.KEY_LEFT: (-1, 0), M.KEY_RIGHT: (1, 0)}
PAS_MS = 25
# speed in pixels a second at 1080 lines: at the press, the most, and after how long the most is reached
VITEZA_INCEPUT, VITEZA_MAXIMA, ACCELERARE_S = 180.0, 1500.0, 1.2
PRIMUL_PAS = 6       # one short press moves this much, at 1080 lines
MANETA_MAXIMA, PRAG_MANETA = 1500.0, 0.18
FARA_ELIBERARE_S = 0.7      # a remote that loses the release of a key: without its repeats the arrow stops


def jurnal(text):
	print("[HdsMouseTelecomanda] %s" % text)


class Miscare(object):
	"""From the held keys or the pushed stick to steps in pixels. scara = the height of the screen / 1080."""

	def __init__(self, scara=1.0, ceas=time.monotonic):
		self.scara, self.ceas = scara, ceas
		self.tinute = {}            # key -> when it was last heard
		self.inceput = self.ultim = 0.0
		self.maneta = (0.0, 0.0)
		self.rest = [0.0, 0.0]

	def activa(self):
		return bool(self.tinute) or self.maneta != (0.0, 0.0)

	def _porneste(self):
		if not self.activa():
			self.inceput = self.ultim = self.ceas()
			self.rest = [0.0, 0.0]

	def apasa(self, cod):
		"""-> the first step, at once."""
		self._porneste()
		self.tinute[cod] = self.ceas()
		dx, dy = DIRECTII[cod]
		pas = max(1, int(round(PRIMUL_PAS * self.scara)))
		return dx * pas, dy * pas

	def aud(self, cod):
		if cod in self.tinute:
			self.tinute[cod] = self.ceas()

	def ridica(self, cod):
		self.tinute.pop(cod, None)

	def impinge(self, x, y):
		"""The stick: -1..1 on both axes."""
		self._porneste()
		marime = (x * x + y * y) ** 0.5
		if marime < PRAG_MANETA:
			self.maneta = (0.0, 0.0)
			return
		k = min(1.0, (marime - PRAG_MANETA) / (1.0 - PRAG_MANETA)) ** 2 / marime
		self.maneta = (x * k, y * k)

	def opreste(self):
		self.tinute.clear()
		self.maneta = (0.0, 0.0)

	def pas(self):
		"""The pixels since the last step."""
		acum = self.ceas()
		dt, self.ultim = min(0.2, max(0.0, acum - self.ultim)), acum
		for cod in [c for c, t in self.tinute.items() if acum - t > FARA_ELIBERARE_S]:
			del self.tinute[cod]
		vx = vy = 0.0
		if self.tinute:
			crestere = min(1.0, (acum - self.inceput) / ACCELERARE_S)
			viteza = VITEZA_INCEPUT + (VITEZA_MAXIMA - VITEZA_INCEPUT) * crestere * crestere
			vx = viteza * sum(DIRECTII[c][0] for c in self.tinute)
			vy = viteza * sum(DIRECTII[c][1] for c in self.tinute)
		vx, vy = vx + self.maneta[0] * MANETA_MAXIMA, vy + self.maneta[1] * MANETA_MAXIMA
		self.rest[0] += vx * dt * self.scara
		self.rest[1] += vy * dt * self.scara
		dx, dy = int(self.rest[0]), int(self.rest[1])
		self.rest[0] -= dx
		self.rest[1] -= dy
		return dx, dy


class Mod(object):
	"""The keys. mouse: muta(dx, dy), clic(buton), tine(da) (HdsMouseUsb.MouseUsb); amana(f) calls f after the current key; butoane() goes to
	the coloured buttons; ceas(da) starts or stops the calls of pas()."""

	def __init__(self, mouse, miscare, amana, ceasul, butoane=None, liber=None):
		self._mouse, self.miscare, self._amana, self._ceasul = mouse, miscare, amana, ceasul
		self._butoane, self._liber = butoane, liber or (lambda: True)
		self.pornit = False
		self.lunga = False
		self.luate = set()

	def comuta(self, pornit=None):
		self.pornit = (not self.pornit) if pornit is None else bool(pornit)
		self.miscare.opreste()
		self._ceasul(False)
		mouse = self._mouse()
		if mouse is None:
			self.pornit = False
			return
		mouse.tine(self.pornit)

	def tasta(self, cod, steag):
		"""1 = the key stops here."""
		try:
			if steag != APASARE:
				return self._dupa(cod, steag)
			self.luate.discard(cod)
			rez = self._apasare(cod)
		except Exception as e:
			jurnal("tasta %s: %r" % (cod, e))
			return 0
		if rez:
			self.luate.add(cod)
		return rez

	def _apasare(self, cod):
		if not self._liber():
			if self.pornit:
				self.comuta(False)      # after standby the arrows move the menus again
			return 0
		if cod == KEY_MOUSE:
			self.lunga = False
			return 1
		if cod == KEY_CLIC:
			self._clic(STANGA)
			return 1
		if not self.pornit or M.gestMouseActiv():
			return 0
		if cod in DIRECTII:
			self._muta(*self.miscare.apasa(cod))
			self._ceasul(True)
			return 1
		if cod in (M.KEY_OK, KEY_ENTER):
			self.lunga = False
			return 1
		return 0

	def _dupa(self, cod, steag):
		if cod not in self.luate:
			return 0
		if steag == ELIBERARE:
			self.luate.discard(cod)
		if cod in DIRECTII:
			if steag == ELIBERARE:
				self.miscare.ridica(cod)
			else:
				self.miscare.aud(cod)
		elif cod == KEY_MOUSE:
			if steag == LUNGA:
				self.lunga = True
				if self._butoane is not None:
					if self.pornit:
						self.comuta(False)
					self._amana(self._butoane)
			elif steag == ELIBERARE and not self.lunga:
				self._amana(self.comuta)
		elif cod in (M.KEY_OK, KEY_ENTER):
			if steag == LUNGA:
				self.lunga = True
				self._clic(DREAPTA)
			elif steag == ELIBERARE and not self.lunga:
				self._clic(STANGA)
		return 1

	def _clic(self, buton):
		def acum():
			mouse = self._mouse()
			if mouse is not None:
				mouse.clic(buton)
		self._amana(acum)

	def _muta(self, dx, dy):
		mouse = self._mouse()
		if mouse is not None and (dx or dy):
			mouse.muta(dx, dy)

	def maneta(self, x, y):
		"""The right stick of a gamepad, -1..1."""
		if not self._liber():
			self.miscare.opreste()
			return
		self.miscare.impinge(x, y)
		if self.miscare.activa():
			self._ceasul(True)

	def pas(self):
		self._muta(*self.miscare.pas())
		if not self.miscare.activa():
			self._ceasul(False)


class _Receptor(object):
	def __init__(self, session):
		from enigma import eTimer
		self.session = session
		self.amanate = []
		self.tAmana = eTimer()
		self.tAmana.callback.append(self._goleste)
		self.tPas = eTimer()
		self.tPas.callback.append(self._pas)
		self.mod = Mod(self.mouse, Miscare(M.marimeEcran()[1] / 1080.0), self.amana, self.ceasul, self.butoane, self.liber)
		try:
			from Components.config import config
			config.misc.standbyCounter.addNotifier(self._laStandby, initial_call=False)
		except Exception as e:
			jurnal("standby: %r" % (e,))

	def _laStandby(self, _element):
		"""The arrow does not stay over the black screen of the standby."""
		if self.mod.pornit:
			self.mod.comuta(False)

	def mouse(self):
		from Components import HdsMouseUsb
		return HdsMouseUsb.mouse(self.session)

	@staticmethod
	def liber():
		from Components.HdsMouseUsb import MouseUsb
		return not MouseUsb._inStandby()

	@staticmethod
	def butoane():
		from Components import HdsSagetiButoane
		HdsSagetiButoane.laButoane()

	def ceasul(self, da):
		if not da:
			self.tPas.stop()
		elif not self.tPas.isActive():
			self.tPas.start(PAS_MS, False)

	def _pas(self):
		try:
			self.mod.pas()
		except Exception as e:
			jurnal("pasul: %r" % (e,))
			self.tPas.stop()

	def amana(self, functie):
		self.amanate.append(functie)
		self.tAmana.start(0, True)

	def _goleste(self):
		amanate, self.amanate = self.amanate, []
		for f in amanate:
			try:
				f()
			except Exception as e:
				jurnal("dupa tasta: %r" % (e,))


_STARE = {}


def porneste(session):
	"""Once, from mytest.py, before the first screen."""
	if "r" in _STARE:
		return _STARE["r"]
	from enigma import eActionMap
	r = _Receptor(session)
	_STARE["r"] = r
	eActionMap.getInstance().bindAction("", PRIORITATE, r.mod.tasta)
	return r


def maneta(x, y):
	"""From Components/HdsControlere.py: the place of a stick set to move the arrow."""
	r = _STARE.get("r")
	if r is not None:
		r.mod.maneta(x, y)
