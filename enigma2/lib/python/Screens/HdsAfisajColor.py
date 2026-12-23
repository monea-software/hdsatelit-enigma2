# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# LCD receives same frame as menu and web page.
#
# Dream display (DM900/DM920, /proc/stb/lcd/colorformat = BGR_565_LE) shows red and blue inverted compared to
# rendered frame (dark-blue background came out brown, logos with red and blue swapped; TODO 23.11 01:35, 23.11
# 18:50). On it screen loads a copy of frame with red and blue swapped, next to original; web page receives
# original. Copies are remembered (max COPII_BGR), so pages switching between them are not converted again.

from collections import OrderedDict
import os
import threading

from Screens.Screen import Screen
from Components.Pixmap import Pixmap

COPII_BGR = 8


def _bgr(cale="/proc/stb/lcd/colorformat"):
	"""The display requires red and blue inverted (Dream driver says BGR_565_LE)."""
	try:
		with open(cale, "r") as f:
			return f.read().strip() == "BGR_565_LE"
	except (OSError, IOError):
		return False


_BGR = _bgr()
_copii = OrderedDict()   # original frame -> copy with red and blue swapped
_lacatCopii = threading.Lock()


def cadruBgr(cale, bgr=None):
	"""Loading path on LCD: the original, or for BGR display, its copy with red and blue swapped."""
	with _lacatCopii:
		return _cadruBgr(cale, bgr)


def _cadruBgr(cale, bgr):
	if not (_BGR if bgr is None else bgr) or not cale:
		return cale
	nou = _copii.get(cale)
	if nou is not None:
		_copii.move_to_end(cale)
		return nou
	nou = cale[:-4] + ".bgr.png" if cale.endswith(".png") else cale + ".bgr.png"
	try:
		from PIL import Image
		im = Image.open(cale)
		im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
		benzi = im.split()
		Image.merge(im.mode, (benzi[2], benzi[1], benzi[0]) + tuple(benzi[3:])).save(nou, format="PNG", compress_level=1)
	except Exception as e:
		print("[HdsAfisajColor] cadrul BGR: %s" % e)
		return cale
	_copii[cale] = nou
	while len(_copii) > COPII_BGR:
		_vechi, copie = _copii.popitem(last=False)
		try:
			os.unlink(copie)
		except OSError:
			pass
	return nou


class HdsAfisajColor(Screen):
	def __init__(self, session, info):
		self.w, self.h = info["latime"], info["inaltime"]
		self.skin = ('<screen position="0,0" size="%d,%d" '
			'flags="wfNoBorder" backgroundColor="#00000000">'
			'<widget name="cadru" position="0,0" size="%d,%d" '
			'alphatest="off" scale="1" /></screen>') % (
			self.w, self.h, self.w, self.h)
		Screen.__init__(self, session)
		self["cadru"] = Pixmap()
		self.animat = False
		self._cale = None
		self._caleLcd = None
		self._pregatit = False
		if hasattr(self, "onLayoutFinish"):
			self.onLayoutFinish.append(self._gata)
		else:
			self._pregatit = self["cadru"].instance is not None

	def _gata(self):
		self._pregatit = True
		if self._cale:
			self["cadru"].instance.setPixmapFromFile(
				self._caleLcd if self._caleLcd is not None else cadruBgr(self._cale))

	@staticmethod
	def pregatesteCadru(cale):
		"""Conversion is part of PNG processing, without access to screen objects."""
		return cadruBgr(cale)

	def arataCadru(self, cale, pregatit=None):
		if cale != self._cale:
			self._cale = cale
			self._caleLcd = pregatit
			if self._pregatit:
				self["cadru"].instance.setPixmapFromFile(pregatit if pregatit is not None else cadruBgr(cale))
