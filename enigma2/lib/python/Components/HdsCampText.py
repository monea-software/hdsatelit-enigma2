# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCampText.py: single-line text fields where one writes only at the end (on-screen keyboard, Search settings,
# "Name" row from Search channels).
#
# As much text as fits in the box is drawn as before, with the skin alignment. When it no longer fits, it aligns
# to the right: the whole row moves to the left, is cut at the left edge of the box and its end is seen (what
# you are writing now); upon deletion, when it fits again, it returns to the skin alignment. Right-aligning a row
# wider than the box moves it to the left (eTextPara::realign, lib/gdi/font.cpp: offset becomes negative), and
# the box cuts it (label: widget edge; list: entry rectangle, lib/gui/elistboxcontent.cpp).
#
# Fields with a moving cursor (InputBox box, text settings in lists) are moved by the core, after the letter with the
# cursor (lib/gui/elabel.cpp, lib/gui/elistboxcontent.cpp), not from here.
#
# Measurement: eLabel.calculateSize() on a label without line break (noWrap) gives the width of the entire row. A
# label with a line break never exceeds the width (lines break), so it remains as it was.

from .Label import Label

# name from skin -> eLabel constant name (skin.py, "halign")
ALINIERI = {"left": "alignLeft", "center": "alignCenter", "right": "alignRight", "block": "alignBlock"}


def latimeRand(eticheta):
	"""Width of the current text of an eLabel, in pixels; None if it cannot be measured."""
	try:
		return int(eticheta.calculateSize().width())
	except Exception:
		return None


def preaLat(eticheta, latime=None):
	"""Label text does not fit in its box (or in `latime` pixels)? On a measurement error: False (as before)."""
	l = latimeRand(eticheta)
	if l is None:
		return False
	try:
		if latime is None:
			latime = eticheta.size().width()
		return l > int(latime)
	except Exception:
		return False


class CampText(Label):
	"""Label of a single-line text field (noWrap): as long as the text fits, skin alignment; when it no longer fits, to the
	right (tail is seen). Any setText (and those coming from outside the screen, e.g., text sent from the web panel) passes through
	here. getText() gives the whole text, like Label."""

	def __init__(self, text=""):
		self.rtl = False
		self.aliniereSkin = "left"   # skin alignment (halign); without it, to the left
		self.alinierePusa = None     # what we put on the label; None = it remained the one from the skin
		Label.__init__(self, text)

	def applySkin(self, desktop, parent):
		for (atribut, valoare) in (self.skinAttributes or ()):
			if atribut == "halign" and valoare in ALINIERI:
				self.aliniereSkin = valoare
		rezultat = Label.applySkin(self, desktop, parent)
		# the skin just put its alignment; a long text from opening (e.g., an address) is seen from the tail
		self.alinierePusa = None
		self.potriveste()
		return rezultat

	def setText(self, text):
		Label.setText(self, text)
		if self.rtl:
			self._arataRtl()
		self.potriveste()

	def postWidgetCreate(self, instance):
		Label.postWidgetCreate(self, instance)
		if self.rtl:
			self._arataRtl()

	def setRtl(self, rtl):
		self.rtl = bool(rtl)
		self._arataRtl()
		self.potriveste()

	def _arataRtl(self):
		inst = getattr(self, "instance", None)
		if inst is not None:
			# The direction mark is display-only; getText keeps the original value.
			inst.setText(("\u200f" if self.rtl else "") + (self.getText() or ""))

	def potriveste(self):
		"""Alignment based on current text width; changed on the label only when it actually changes (setHAlign
		redraws the label)."""
		inst = getattr(self, "instance", None)
		if inst is None:
			return
		if self.rtl:
			dorita = "left" if preaLat(inst) else "right"
		else:
			dorita = "right" if preaLat(inst) else self.aliniereSkin
		if dorita == (self.alinierePusa or self.aliniereSkin):
			return
		try:
			inst.setHAlign(getattr(inst, ALINIERI[dorita]))
		except Exception:
			return
		self.alinierePusa = dorita

	def laCoada(self):
		"""True when the text tail is seen (text does not fit and is right-aligned)."""
		return self.alinierePusa == "right" and self.aliniereSkin != "right"


class Masura(object):
	"""Width of a text in a font, for boxes drawn in lists (MultiContent), where there is no label to measure:
	a hidden label, made from code in the screen window (nothing in skin). Last measurement is remembered (a
	row redrawn without new text does not measure again). close() removes it (when closing the screen)."""

	def __init__(self, parinte, font):
		self.eticheta = None
		self.ultima = (None, None)
		if parinte is None:
			return
		try:
			from enigma import eLabel
			e = eLabel(parinte)
			e.hide()
			e.setNoWrap(1)
			e.setFont(font)
			self.eticheta = e
		except Exception as ex:
			print("[HdsCampText] masura: %s" % ex)

	def latime(self, text):
		"""Text width in pixels, or None."""
		if self.ultima[0] == text:
			return self.ultima[1]
		e = self.eticheta
		if e is None:
			return None
		try:
			e.setText(text)
			l = latimeRand(e)
		except Exception:
			l = None
		self.ultima = (text, l)
		return l

	def preaLat(self, text, latime):
		"""Text does not fit in `latime` pixels? Without measurement: False (as before)."""
		l = self.latime(text)
		return l is not None and l > latime

	def inchide(self):
		self.eticheta = None
		self.ultima = (None, None)
