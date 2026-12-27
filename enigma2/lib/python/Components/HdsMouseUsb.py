# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsMouseUsb.py: mouse plugged directly into the receiver (USB, wireless mouse receiver, keyboard touchpad).
# lib/driver/rcinput.cpp recognizes the mouse once it knows what to send (REL_X, REL_Y, BTN_LEFT), and eRCMapper
# (lib/driver/rcmapper.cpp) aggregates movement, wheel, and buttons until EV_SYN, puts them in a queue, and announces via
# mouseEvent; getMouse() returns the packets (dx, dy, wheel, buttons) and clears the queue. Here:
# - cursor: a small window (EcranCursor: white arrow with dark outline, data/hds-cursor-mouse.png) above all screens
#   (zPosition ZPOZITIE), as big as the arrow (eWidget.setShapeFromPixmap: screens underneath are visible around
#   it), moved on movement and hidden by itself after ASCUNDE_MS without movement and without click. In standby it does
#   not appear and sends nothing;
# - gestures go to the cursor location via Components/HdsMouseEcran.MouseEcran, same as in the web panel: left =
#   click on button release (select; on selected row, at double-click or in a menu = OK; in settings two steps),
#   held and dragged = dragging on the list scrollbar; right = EXIT and middle (click on wheel) = MENU, on press;
#   wheel = one row per step, and steps aggregated as ROTITA_MS passes from the previous send (a fast rotation)
#   = one page (MouseEcran.rotita); while watching wheel = volume, and click on wheel and side buttons (BACK,
#   FORWARD) do what was chosen in Colored buttons and quick keys (MouseEcran, mouse as remote control);
# - MOU1512A: on move (once on queue clear) "move" gesture: small button bar appears on TV and movie image
#   for mouse (Components/HdsBaraMouse.py: Menu, Channels, Guide, Info, Audio, Subtitles, Teletext, volume);
# - web navigator and applications (YouTube): as long as the page has the screen, enigma2 cannot draw the cursor (lock on fb0),
#   so the navigator screen receives the movement (hdsMouseMiscare: arrow is drawn by the navigator) and gestures
#   (hdsGestMouse, via MouseEcran), see HdsNavigator/lansator.py, MOUSE. With remote control blocked for another program
#   (eRCInput.islocked) and without such a screen, the mouse does not press anything;
# - auto-start: porneste() is called when the bar starts (Screens/InfoBar.py); a hot-plugged mouse follows the same
#   path (eInputDeviceInit tracks /dev/input), without any settings. With an older enigma2 binary (without getMouse)
#   the module does nothing. The
# module does not import enigma2 on load: CititorMouse is tested on PC with fake packets and a fake MouseEcran.
import time

ASCUNDE_MS = 3000       # cursor hides after this much time without movement or clicks
GOLIRE_MS = 15          # packets are retrieved from the C++ queue after this much time from the first one (until then eRCMapper collects them)
ROTITA_MS = 80          # wheel steps received during this time since the previous transmission are sent together
PRAG_TRAS = 8           # pixels: more than this while holding the left button = drag, not click
DUBLU_CLIC_S = 0.45     # second click within this time ...
DUBLU_CLIC_PX = 12      # ... and at most this many pixels from the first =
# double click speed (|dx| + |dy| in a packet, in mouse units) -> movement multiplier: slow = precise, fast = far
ACCELERARE = ((6, 1.0), (20, 1.6), (None, 2.2))
VARF = 3                # arrow tip in the image (pixels from left and top; outline stays around it)
MARIME_CURSOR = (32, 48)
ZPOZITIE = 100
IMAGINE = "hds-cursor-mouse.png"
STANGA, DREAPTA, MIJLOC = 1, 2, 4
SPATE, FATA = 8, 16     # side buttons (lib/driver/rcmapper.cpp: BTN_SIDE/BTN_BACK, BTN_EXTRA/BTN_FORWARD)


def jurnal(text):
	print("[HdsMouseUsb] %s" % text)


class CititorMouse(object):
	"""Mouse packets -> cursor position and gestures. mouse: an object with gest(type, x, y, ...) (MouseEcran); size:
	(width, height) of the enigma2 screen; clock: seconds. The cursor starts from the middle of the screen."""

	def __init__(self, mouse, marime=(1920, 1080), ceas=time.monotonic):
		self.mouse = mouse
		self.w, self.h = marime
		self.ceas = ceas
		self.x, self.y = self.w // 2, self.h // 2
		self.butoane = 0
		self._apasat = None             # (x0, y0): where the left button was pressed
		self._tras = False
		self._ultimClic = (-1000.0, 0, 0)
		self.rotita = 0                 # steps not yet retrieved (> 0 = down, towards the user)

	def misca(self, dx, dy):
		viteza = abs(dx) + abs(dy)
		k = 1.0
		for prag, k in ACCELERARE:
			if prag is None or viteza < prag:
				break
		self.x = min(max(int(round(self.x + dx * k)), 0), self.w - 1)
		self.y = min(max(int(round(self.y + dy * k)), 0), self.h - 1)

	def _gest(self, fel, **arg):
		try:
			return self.mouse.gest(fel, **arg)
		except Exception as e:
			jurnal("gestul %s a cazut: %r" % (fel, e))
			return None

	def pachet(self, dx, dy, roti, butoane):
		"""A packet: first movement (and drag, with left held), then button changes, then wheel (summed in
		self.rotita; sent via trimiteRotita)."""
		if dx or dy:
			self.misca(dx, dy)
			if self.butoane & STANGA and self._apasat is not None:
				x0, y0 = self._apasat
				if self._tras or abs(self.x - x0) > PRAG_TRAS or abs(self.y - y0) > PRAG_TRAS:
					self._gest("drag", x=self.x, y=self.y, x0=x0, y0=y0, nou=not self._tras)
					self._tras = True
		schimbate = butoane ^ self.butoane
		self.butoane = butoane
		if schimbate & STANGA:
			if butoane & STANGA:
				self._apasat = (self.x, self.y)
				self._tras = False
			else:
				self._ridicare()
		if schimbate & DREAPTA and butoane & DREAPTA:
			self._gest("dreapta", x=self.x, y=self.y)
		if schimbate & MIJLOC and butoane & MIJLOC:
			self._gest("mijloc", x=self.x, y=self.y)
		if schimbate & SPATE and butoane & SPATE:
			self._gest("lateral_spate", x=self.x, y=self.y)
		if schimbate & FATA and butoane & FATA:
			self._gest("lateral_fata", x=self.x, y=self.y)
		if roti:
			# REL_WHEEL > 0 = wheel pushed towards the screen = up; MouseEcran wants steps > 0 = down
			self.rotita -= roti

	def _ridicare(self):
		tras, self._tras = self._tras, False
		apasat, self._apasat = self._apasat, None
		if tras:
			return self._gest("dragend", x=self.x, y=self.y)
		if apasat is None:
			return None
		acum = self.ceas()
		t, ux, uy = self._ultimClic
		if acum - t < DUBLU_CLIC_S and abs(self.x - ux) <= DUBLU_CLIC_PX and abs(self.y - uy) <= DUBLU_CLIC_PX:
			clicuri = 2
			self._ultimClic = (-1000.0, 0, 0)   # the third click starts another double click
		else:
			clicuri = 1
			self._ultimClic = (acum, self.x, self.y)
		return self._gest("clic", x=self.x, y=self.y, clicuri=clicuri)

	def misc(self):
		"""Cursor position after a move (gesture "move": bar on TV image, MouseEcran.move)."""
		return self._gest("miscare", x=self.x, y=self.y)

	def trimiteRotita(self):
		"""Steps gathered, at once (3 or more = one page in MouseEcran.wheel)."""
		pasi, self.rotita = self.rotita, 0
		if pasi:
			return self._gest("rotita", x=self.x, y=self.y, pasi=pasi)
		return None


def _clasaCursor():
	from Screens.Screen import Screen
	from Components.Pixmap import Pixmap

	class EcranCursor(Screen):
		skin = """<screen name="EcranCursor" position="0,0" size="%d,%d" flags="wfNoBorder" backgroundColor="#ff000000" zPosition="%d">
			<widget name="sageata" position="0,0" size="%d,%d" alphatest="blend" transparent="1" zPosition="1" />
		</screen>""" % (MARIME_CURSOR[0], MARIME_CURSOR[1], ZPOZITIE, MARIME_CURSOR[0], MARIME_CURSOR[1])

		def __init__(self, session):
			Screen.__init__(self, session)
			self["sageata"] = Pixmap()
			self.onLayoutFinish.append(self._imagine)

		def _imagine(self):
			from Tools.Directories import resolveFilename, SCOPE_SKIN_IMAGE
			from Tools.LoadPixmap import LoadPixmap
			p = LoadPixmap(resolveFilename(SCOPE_SKIN_IMAGE, IMAGINE))
			if p is not None:
				self["sageata"].instance.setPixmap(p)
				# window covers only the arrow (eWidget.setShapeFromPixmap): screens underneath are visible around it; a transparent
				# background would show the video image (hole in the menu), not the menu
				if hasattr(self.instance, "setShapeFromPixmap"):
					self.instance.setShapeFromPixmap(p)
			else:
				jurnal("lipseste imaginea cursorului %s" % IMAGINE)

	return EcranCursor


class MouseUsb(object):
	"""Connection with eRCMapper and the screen: C++ queue -> CititorMouse -> cursor and MouseEcran."""

	def __init__(self, session, mapper):
		from enigma import eTimer
		from Components.HdsMouseEcran import MouseEcran, marimeEcran
		self.session = session
		self.mapper = mapper
		self.cititor = CititorMouse(MouseEcran(self._ecranCurent), marimeEcran())
		self.cursor = None
		self._vizibil = False
		self.tGolire = eTimer()
		self.tGolire.callback.append(self.goleste)
		self.tAscunde = eTimer()
		self.tAscunde.callback.append(self.ascunde)
		self.tRotita = eTimer()
		self.tRotita.callback.append(self.laRotita)
		self._tinut = False      # TST2312A: the mouse mode of the remote is on: the arrow stays on the screen
		if mapper is not None:
			mapper.mouseEvent.get().append(self.anunt)
			jurnal("pornit (mouse-ul USB se recunoaste singur, si la cald)")

	def _ecranCurent(self):
		return getattr(self.session, "current_dialog", None)

	@staticmethod
	def _inStandby():
		try:
			from Screens import Standby
			return Standby.inStandby is not None
		except Exception:
			return False

	def anunt(self, _numar):
		if not self.tGolire.isActive():
			self.tGolire.start(GOLIRE_MS, True)

	@staticmethod
	def _rcBlocat():
		try:
			from enigma import eRCInput
			rc = eRCInput.getInstance()
			return bool(rc is not None and hasattr(rc, "islocked") and rc.islocked())
		except Exception:
			return False

	def _arunca(self, pachete):
		# nothing is sent; buttons are remembered, so a later release is not a click
		self.cititor.rotita = 0
		self.cititor.butoane = pachete[-1][3]
		self.cititor._apasat = None
		self.cititor._tras = False
		self.ascunde()

	def _miscareLaEcran(self):
		"""The top screen draws the arrow itself (web browser): it provides the mouse position. True if it took it."""
		miscare = getattr(self._ecranCurent(), "hdsMouseMiscare", None)
		if miscare is None:
			return False
		try:
			return bool(miscare(self.cititor.x, self.cititor.y))
		except Exception as e:
			jurnal("miscarea spre ecran a cazut: %r" % (e,))
			return False

	def goleste(self):
		try:
			pachete = self.mapper.getMouse()
		except Exception as e:
			jurnal("getMouse a cazut: %r" % (e,))
			return
		if not pachete:
			return
		if self._inStandby():
			# in standby nothing is sent
			self._arunca(pachete)
			return
		if self._rcBlocat() and getattr(self._ecranCurent(), "hdsMouseMiscare", None) is None:
			# remote control belongs to another program (rc.cpp lets the mouse pass even with the lock on, for the browser)
			self._arunca(pachete)
			return
		# cursor first, so the screen opened by a click doesn't cover it until the next packet
		miscat = False
		for dx, dy, roti, butoane in pachete:
			miscat = miscat or bool(dx or dy)
			self.cititor.pachet(dx, dy, roti, butoane)
		if self._miscareLaEcran():
			self.ascunde()       # browser arrow takes the place of the cursor
		else:
			self.arata()
			if miscat:
				# MOU1512A: small button bar appears on TV image (Components/HdsBaraMouse.py), once on queue clear
				self.cititor.misc()
		if self.cititor.rotita and not self.tRotita.isActive():
			self.cititor.trimiteRotita()
			self.tRotita.start(ROTITA_MS, True)

	def laRotita(self):
		if self.cititor.rotita:
			self.cititor.trimiteRotita()
			self.tRotita.start(ROTITA_MS, True)

	def arata(self):
		try:
			from enigma import ePoint
			if self.cursor is None:
				self.cursor = self.session.instantiateDialog(_clasaCursor())
			self.cursor.instance.move(ePoint(self.cititor.x - VARF, self.cititor.y - VARF))
			if not self._vizibil:
				self.cursor.show()
				self._vizibil = True
		except Exception as e:
			jurnal("cursorul nu se poate arata: %r" % (e,))
		if self._tinut:
			self.tAscunde.stop()
		else:
			self.tAscunde.start(ASCUNDE_MS, True)

	# TST2312A: the arrow moved by the "mouse" key of the remote or by a gamepad (Components/HdsMouseTelecomanda.py)
	def _dupaMiscare(self):
		if self._miscareLaEcran():
			self.ascunde()
		else:
			self.arata()
			self.cititor.misc()

	def muta(self, dx, dy):
		c = self.cititor
		c.x = min(max(c.x + dx, 0), c.w - 1)
		c.y = min(max(c.y + dy, 0), c.h - 1)
		self._dupaMiscare()

	def clic(self, buton):
		self.cititor.pachet(0, 0, 0, buton)
		self.cititor.pachet(0, 0, 0, 0)
		if self._tinut:
			self._dupaMiscare()

	def tine(self, da):
		self._tinut = bool(da)
		if da:
			self._dupaMiscare()
		else:
			self.ascunde()

	def ascunde(self):
		self.tAscunde.stop()
		if self.cursor is not None and self._vizibil:
			self.cursor.hide()
		self._vizibil = False


_MOUSE = {}


def mouse(session):
	"""The mouse of the receiver; without the USB one (an older binary), an arrow only for the remote and the gamepad."""
	m = porneste(session)
	if m is None:
		m = _MOUSE.get("t")
		if m is None:
			m = _MOUSE["t"] = MouseUsb(session, None)
	return m


def porneste(session):
	"""Started once, from Screens/InfoBar.py. Without eRCMapper.getMouse (older enigma2 binary): nothing."""
	if "m" in _MOUSE:
		return _MOUSE["m"]
	try:
		from enigma import eRCMapper
		mapper = eRCMapper.getInstance()
	except Exception:
		mapper = None
	if mapper is None or not hasattr(mapper, "getMouse") or not hasattr(mapper, "mouseEvent"):
		jurnal("binarul enigma2 nu da mouse-ul (fara eRCMapper.getMouse)")
		_MOUSE["m"] = None
		return None
	try:
		_MOUSE["m"] = MouseUsb(session, mapper)
	except Exception as e:
		jurnal("nu a pornit: %r" % (e,))
		_MOUSE["m"] = None
	return _MOUSE["m"]
