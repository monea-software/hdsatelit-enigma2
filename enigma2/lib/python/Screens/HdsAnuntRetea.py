# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAnuntRetea.py: small message in the center of the screen when the receiver loses internet or when internet
# is restored (from 0.4.4). When and what text: Components/HdsStareRetea.py (only once per
# loss, only when no network icon bar is open and the receiver is not in standby).
#
# The window is non-modal (session.instantiateDialog): it does not capture keys. It disappears on its own after DURATA_MS
# or upon the first key press; that key is then passed on to whatever is on the screen (bar, list, full-screen
# application). Skin HDSatelit has it (HdsAnuntRetea in skin.xml); in other skins, the one here is used, scaled to the
# screen. Text that does not fit (message from an external plugin, Components/HdsPluginExtern: four sentences) makes the window
# and text taller, centered on the screen; text that fits keeps the skin dimensions (_fit).

import time

from enigma import eActionMap, eTimer

from Components.Label import Label
from Components.Pixmap import Pixmap
from Screens.Screen import Screen

DURATA_MS = 6000
# CPT1: a message hidden by a key with at most that many seconds before a capture enters the capture (a colored key held
# pressed starts capture after ~1 s, short RED on release; a message closed by the user with another key does not return
# after that)
CAPTURA_DUPA_TASTA_S = 1.5


def _jurnal(text):
	print("[HdsAnuntRetea] %s" % text)


def _tastaDeLaEchipa():
	"""Current key is sent by the team via support (Components/HdsAsistentaControl.apasaTasta), not pressed by the user; only
	from what is already loaded (without support started, the module is not even loaded)."""
	import sys
	C = sys.modules.get("Components.HdsAsistentaControl")
	try:
		return bool(C is not None and C.tastaDeLaEchipa())
	except Exception:
		return False


def _cale_poza(cheie):
	"""network/<key>@2x.png from the chosen skin, otherwise from the HDSatelit skin; "" when there is neither."""
	import os
	from Tools.Directories import resolveFilename, SCOPE_CURRENT_SKIN, SCOPE_SKIN
	nume = "retea/%s@2x.png" % cheie
	for cale in (resolveFilename(SCOPE_CURRENT_SKIN, nume), resolveFilename(SCOPE_SKIN, "HDSatelit/" + nume)):
		if cale and os.path.isfile(cale):
			return cale
	return ""


class HdsAnuntRetea(Screen):
	skin = """
	<screen name="HdsAnuntRetea" resolution="1920,1080" position="center,center" size="1000,150" flags="wfNoBorder" backgroundColor="#0010162A" zPosition="10">
		<eLabel position="0,0" size="1000,2" backgroundColor="#00374EA1" zPosition="1" />
		<widget name="pictograma" position="24,39" size="96,72" alphatest="blend" zPosition="2" />
		<widget name="text" position="140,10" size="836,130" font="Regular;30" foregroundColor="#00F2F4F8" backgroundColor="#0010162A" transparent="1" valign="center" zPosition="2" />
	</screen>"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self["pictograma"] = Pixmap()
		self["text"] = Label("")
		# window bar and margins from the theme (only in HDSatelit skin); keep full height
		for nume in ("felBara", "ramaDr", "ramaJos"):
			self[nume] = Label("")
		self.ceas = eTimer()
		self.ceas.callback.append(self.ascunde)
		self.ceasTasta = eTimer()
		self.ceasTasta.callback.append(self.ascunde)
		# hiding at key pressed later (ascunde_la_tasta in ms)
		self.ceasLegare = eTimer()
		self.ceasLegare.callback.append(lambda: self._leaga(True))
		self.legat = False
		self._marimi = None
		# CPT1: time of hiding at key and message kept on screen for a capture
		self.ascunsDeTastaLa = None
		self.pentruCaptura = False
		_toate.append(self)

	def anunta(self, text, cheie, durata_ms=None, ascunde_la_tasta=True):
		"""Show text with key icon. durata_ms: how long it stays (default DURATA_MS); ascunde_la_tasta=False: does
		not disappear at the first key (keys go through anyway); a number (ms): disappears at the first key pressed
		after that many milliseconds, so a key pressed just then doesn't erase it unread (team messages from support)."""
		self["text"].setText(text)
		# a new message is no longer the one hidden by the key (nor the one kept for a capture)
		self.ascunsDeTastaLa = None
		self.pentruCaptura = False
		cale = _cale_poza(cheie)
		try:
			if cale and self["pictograma"].instance is not None:
				# at screen size HDSatelit (theme at 2K: from set HDSatelit/2k/, as window enlarged by 4/3)
				import skin
				poza = skin.pozaHds(cale)
				if poza is not None:
					self["pictograma"].instance.setPixmap(poza)
					self["pictograma"].show()
			elif not cale:
				self["pictograma"].hide()
		except Exception as e:
			_jurnal("pictograma: %r" % (e,))
		self._potriveste()
		self.show()
		self.ceas.start(int(durata_ms or DURATA_MS), True)
		self.ceasLegare.stop()
		if isinstance(ascunde_la_tasta, bool) or not ascunde_la_tasta:
			self._leaga(bool(ascunde_la_tasta))
		else:
			self._leaga(False)
			self.ceasLegare.start(int(ascunde_la_tasta), True)

	def _potriveste(self):
		"""Window height after text: sizes from the skin, and when text doesn't fit in the label, the label and window
		grow by what's missing (at most to the screen edges) and the window remains centered on the same spot."""
		try:
			from enigma import ePoint, eSize, getDesktop
			fer, et = self.instance, self["text"].instance
			if fer is None or et is None:
				return
			if self._marimi is None:
				self._marimi = (fer.size().width(), fer.size().height(), fer.position().x(), fer.position().y(),
					et.size().width(), et.size().height())
			fl, fh, fx, fy, el, eh = self._marimi
			et.resize(eSize(el, eh))
			from Components.HdsMarireText import inaltimeText
			plus = max(0, inaltimeText(et) + 8 - eh)
			plus = min(plus, max(0, getDesktop(0).size().height() - fh - 40))
			et.resize(eSize(el, eh + plus))
			fer.resize(eSize(fl, fh + plus))
			fer.move(ePoint(fx, max(0, fy - plus // 2)))
			if self["felBara"].skinAttributes is not None:
				for nume in ("felBara", "ramaDr"):
					w = self[nume].instance
					w.resize(eSize(w.size().width(), fh + plus))
				self["ramaJos"].instance.move(ePoint(0, fh + plus - 1))
		except Exception as e:
			_jurnal("marimea mesajului: %r" % (e,))

	def ascunde(self):
		self.ceas.stop()
		self.ceasTasta.stop()
		self.ceasLegare.stop()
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
		"""Any user key hides the message; the key continues (0). Hiding is done after eActionMap has finished.
		Keys sent by the team via support (op keys, op text) do not hide it: the message is for the user."""
		if _tastaDeLaEchipa():
			return 0
		# CPT1: the key that hides it can be the capture key itself (short RED starts capture on release): hiding
		# time remains, so the message can enter the capture (tinePentruCaptura)
		self.ascunsDeTastaLa = time.monotonic()
		self.ceasTasta.start(0, True)
		return 0


_fereastra = [None]
# CPT1: all windows of this type (the one here and those of other modules, for example team messages from support)
_toate = []


def _tine(f):
	"""A window for capture -> True when capture catches it."""
	if f.shown:
		if not f.legat:
			# message doesn't leave at key (or not yet): it remains with its duration, capture catches it anyway
			return True
		# leave at key: hiding, duration and keys wait for capture
		f.ceasTasta.stop()
		f.ceas.stop()
		f.ceasLegare.stop()
		f._leaga(False)
	else:
		la = getattr(f, "ascunsDeTastaLa", None)
		if la is None or not 0 <= time.monotonic() - la <= CAPTURA_DUPA_TASTA_S:
			return False
		f.show()
	f.pentruCaptura = True
	return True


def tinePentruCaptura():
	"""CPT1 (Components/HdsCapturi.capture, on thread enigma2): the message on screen that leaves at key remains until
	after capture, and one hidden by the key that started capture (of at most CAPTURA_DUPA_TASTA_S) is shown again for
	it, without linked keys. True when capture catches a message; dupaCaptura() then hides those kept."""
	prins = False
	for f in list(_toate):
		try:
			prins = _tine(f) or prins
		except Exception as e:
			_jurnal("mesajul pentru captura: %r" % (e,))
	return prins


def dupaCaptura():
	"""After capture: messages kept for it are hidden (the pressed key hid them anyway)."""
	ascunse = False
	for f in list(_toate):
		if not getattr(f, "pentruCaptura", False):
			continue
		f.pentruCaptura = False
		f.ascunsDeTastaLa = None
		try:
			f.ascunde()
			ascunse = True
		except Exception as e:
			_jurnal("mesajul dupa captura: %r" % (e,))
	return ascunse


def arata(session, text, cheie, durata_ms=None):
	"""Show the message (or replace the one on screen) for durata_ms (default DURATA_MS)."""
	if not text:
		return
	try:
		if _fereastra[0] is None:
			_fereastra[0] = session.instantiateDialog(HdsAnuntRetea)
		if durata_ms:
			_fereastra[0].anunta(text, cheie, durata_ms)
		else:
			_fereastra[0].anunta(text, cheie)
	except Exception as e:
		_jurnal("arata: %r" % (e,))
