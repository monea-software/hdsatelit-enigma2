# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAnuntStocare.py: notification window for inserting/removing a USB stick, hard disk, or card (from 0.8.0). When
# and what text: Components/HdsAnuntStocare.py.
#
# The window is non-modal (session.instantiateDialog) and stays ABOVE any screen (zPosition 100; themes place their screens between
# 0 and 10): it does not enter the screen stack and does not capture keys from the screen below. It leaves on its own after its
# duration. While on screen, only the Details key belongs to it: INFO or EPG opens the disk page (the bottom row states this). Other keys are passed
# on to the screen below; after the first TINE_LA_TASTA_S seconds (so a key pressed right then doesn't clear the unread notification),
# any other key also hides it.

import time

from enigma import eActionMap, eTimer

from Components.Label import Label
from Screens.Screen import Screen

# Details keys: INFO or EPG (on some remotes there is only one of them)
KEY_INFO = 358
KEY_EPG = 365
TASTE_DETALII = (KEY_INFO, KEY_EPG)
TINE_LA_TASTA_S = 3.0


def _inStandby():
	try:
		from Screens import Standby
		return Standby.inStandby is not None
	except Exception:
		return False


class HdsAnuntStocare(Screen):
	skin = """
	<screen name="HdsAnuntStocare" resolution="1920,1080" position="center,center" size="1100,250" flags="wfNoBorder" backgroundColor="#0010162A" zPosition="100">
		<eLabel position="0,0" size="1100,2" backgroundColor="#00374EA1" zPosition="1" />
		<eLabel position="0,0" size="12,250" backgroundColor="#00374EA1" zPosition="1" />
		<widget name="text" position="36,12" size="1040,176" font="Regular;28" foregroundColor="#00F2F4F8" backgroundColor="#0010162A" transparent="1" valign="center" zPosition="2" />
		<eLabel position="36,194" size="1040,1" backgroundColor="#00374EA1" zPosition="1" />
		<widget name="taste" position="36,200" size="1040,40" font="Regular;24" foregroundColor="#00B8C0D0" backgroundColor="#0010162A" transparent="1" valign="center" zPosition="2" />
	</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self["text"] = Label("")
		self["taste"] = Label("")
		self.ceas = eTimer()
		self.ceas.callback.append(self.ascunde)
		self.ceasTasta = eTimer()
		self.ceasTasta.callback.append(self._dupaTasta)
		self.legat = False
		self.disc = None
		self.aratatLa = 0.0
		self.infoApasat = False
		self.deschide = False
		self.asezare = None		# places and sizes from the skin, before the first long text

	def _incape(self):
		"""LOT2212C (CAN2212A): the window grows with its text and keeps its middle; a text of five rows lost its first and last
		row (a longer translation, text enlarged in the settings, another theme). What is below the text goes down with it."""
		try:
			from enigma import ePoint, eSize, getDesktop
			text, w = self["text"].instance, self.instance
			if text is None or w is None:
				return
			restul = [x.instance for x in [self["taste"]] + list(self.additionalWidgets) if getattr(x, "instance", None) is not None]
			if self.asezare is None:
				def loc(i):
					p, s = i.position(), i.size()
					return p.x(), p.y(), s.width(), s.height()
				self.asezare = loc(w), loc(text), [loc(i) for i in restul]
			(wx, wy, wl, wh), (tx, ty, tl, th), locuri = self.asezare
			ecran = getDesktop(0).size().height()
			plus = max(0, min(text.calculateSize().height() + 16 - th, ecran - wh))
			w.resize(eSize(wl, wh + plus))
			w.move(ePoint(wx, max(0, min(wy - plus // 2, ecran - wh - plus))))
			text.resize(eSize(tl, th + plus))
			for i, (x, y, l, h) in zip(restul, locuri):
				if y >= ty + th:
					i.move(ePoint(x, y + plus))
				elif h >= th:		# the bar on the side
					i.resize(eSize(l, h + plus))
		except Exception as e:
			print("[HdsAnuntStocare] the size of the window: %r" % (e,))

	def anunta(self, text, disc, durata_ms):
		"""disk: disk name for Details (None: no key, for example on removal)."""
		self.disc = disc
		self.deschide = False
		self["text"].setText(text)
		self.ceasTasta.stop()
		self["taste"].setText(_("INFO sau EPG: detalii și formatare") if disc else "")
		self._incape()
		self.aratatLa = time.monotonic()
		self.show()
		self.ceas.start(int(durata_ms), True)
		self._leaga(True)

	def ascunde(self):
		self.ceas.stop()
		self.ceasTasta.stop()
		# Details key still pressed (announcement expired between press and release): binding remains until release, so
		# release doesn't reach the screen below, which didn't see the press
		if not self.infoApasat:
			self._leaga(False)
		self.hide()

	def _leaga(self, da):
		if da and not self.legat:
			eActionMap.getInstance().bindAction("", -0x7FFFFFFF, self._tasta)
			self.legat = True
		elif not da and self.legat:
			eActionMap.getInstance().unbindAction("", self._tasta)
			self.legat = False

	def _tasta(self, tasta, steag):
		"""INFO or EPG (when announcement has Details) belongs to the window, from press to release (1 = key stopped here);
		page opens on release, after eActionMap has finished. Any other key continues (0)."""
		if not self.shown:
			# announcement left with Details key pressed: its release stops here and the binding is undone
			if tasta in TASTE_DETALII and steag != 1:
				return 1
			self.infoApasat = False
			self._leaga(False)
			return 1 if tasta in TASTE_DETALII else 0
		if _inStandby():
			self.infoApasat = False
			self.ceasTasta.start(0, True)
			return 0
		if self.disc and tasta in TASTE_DETALII:
			if steag == 0:
				self.infoApasat = True
			elif steag == 1 and self.infoApasat:
				self.infoApasat = False
				self.deschide = True
				self.ceasTasta.start(0, True)
			return 1
		if steag == 0 and time.monotonic() - self.aratatLa >= TINE_LA_TASTA_S:
			self.deschide = False
			self.ceasTasta.start(0, True)
		return 0

	def _dupaTasta(self):
		deschide, disc = self.deschide, self.disc
		self.deschide = False
		self.ascunde()
		if deschide and disc:
			from Components import HdsAnuntStocare as C
			C.deschideDetalii(self.session, disc)


_fereastra = [None]


def arata(session, text, disc=None, durata_ms=12000):
	"""Show the announcement (or replace the one on screen)."""
	if not text:
		return
	if _fereastra[0] is None:
		_fereastra[0] = session.instantiateDialog(HdsAnuntStocare)
	_fereastra[0].anunta(text, disc, durata_ms)
