# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# HDS-BRAND: skin HDSatelit, Monea Software for HD Satelit,
# 2026 Skin converter HDSatelit for the network icon in bars (from 0.4.4): cable or Wi-Fi (with
# signal levels) and state: internet working / router has no internet / no connection to router / checking.
#
#   <widget source="session.CurrentService" render="Pixmap" position=".." size="48,36" alphatest="blend">
#     <convert type="HdsReteaPictograma">Pictograma</convert></widget>
#
# Types: Icon (pixmap = HDSatelit/network/<key>.png, 48x36, text = key), Pictograma2x (same state, 96x72),
# Text (short state text, like web help).
#
# State comes from Components/HdsStareRetea.py (only on image HDSatelit: passive reading and checking on its own thread). The
# converter does not query the network and does not start threads: it reads the module memory. On other images (without
# module) only the connection type is shown (cable or Wi-Fi), by default route (HdsCommon.net_default), without badge.
# The timer runs only while the widget is visible; while visible, the module knows the icon is on screen (then it no
# longer shows the message in the middle of the screen on internet loss).
#
# Setting "Show internet icon in bars" (config.usage.hds_internet_pictograma, factory default): off, the icon widget
# is not visible and does not count as icon on screen (the message in the middle of the screen appears by its own
# rule). After "|", the argument can have the rules of neighbors that take back their place while the icon is hidden
# (Components/HdsPictogramaBare.py, only on image HDSatelit); the converter does not use them.
from __future__ import absolute_import

from Components.Converter.Converter import Converter
from Components.Converter.Poll import Poll
from Components.Element import cached

try:
	from Components.Converter import HdsCommon as C
except Exception as _e:
	C = None
	print("[HdsReteaPictograma] HdsCommon lipseste: %s" % _e)

TIPURI = ("Pictograma", "Pictograma2x", "Text")
INTERVAL_MS = 2000
DOSAR = "retea/"


def _modul():
	try:
		from Components import HdsStareRetea
		return HdsStareRetea
	except ImportError:
		return None


def stare_acum():
	"""Status for icon: from HdsStareRetea; on other images only connection type, with no internet
	response (None code = no badge) or, without default route, no connection."""
	m = _modul()
	if m is not None:
		try:
			return m.stare()
		except Exception as e:
			if C is not None:
				C.log_once("HdsReteaPictograma stare", e)
	iface, ip, wifi = C.net_default() if C is not None else (u"", u"", False)
	if not iface:
		return {"cod": "fara_router", "fel": "cablu", "treapta": 0}
	return {"cod": None, "fel": "wifi" if wifi else "cablu", "treapta": 0}


def cheie(st):
	m = _modul()
	if m is not None:
		return m.cheie_pictograma(st)
	fel = st.get("fel") or "cablu"
	if st.get("cod") == "fara_router":
		return "%s_fara_router" % fel
	return "%s_verific" % fel


def text_stare(st):
	m = _modul()
	if m is not None:
		return m.text_ajutor(st)
	return u""


def aratata():
	"""Setting "Show internet icon in bars" (HdsStareRetea.pictograma_aratata); on other images always enabled."""
	m = _modul()
	if m is None:
		return True
	try:
		return bool(m.pictograma_aratata())
	except Exception:
		return True


# MNV1812B: icon file name -> loaded picture (see getPixmap)
_POZE = {}


class HdsReteaPictograma(Poll, Converter):
	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		# after "|" neighbor rules can follow (Components/HdsPictogramaBare.py)
		self._tip = str(arg or "").split("|")[0].split(",")[0].strip()
		if self._tip not in TIPURI:
			print("[HdsReteaPictograma] tip necunoscut: %r" % (arg,))
			self._tip = "Pictograma"
		self._cheie = None
		self._text = u""
		self._vazut = False
		self._activ = False
		self._aratata = True if self._tip == "Text" else aratata()
		self.poll_interval = INTERVAL_MS

	def connectDownstream(self, downstream):
		Converter.connectDownstream(self, downstream)
		# icon hidden from settings: widget is hidden from the start
		if not self._aratata:
			try:
				downstream.visible = False
			except Exception:
				pass

	def _potriveste(self):
		"""Setting re-read; when changed, the icon widget is shown or hidden. -> True on change."""
		if self._tip == "Text":
			return False
		a = aratata()
		if a == self._aratata:
			return False
		self._aratata = a
		for x in self.downstream_elements:
			try:
				x.visible = a
			except Exception:
				pass
		return True

	def _citeste(self):
		try:
			st = stare_acum()
			k = cheie(st)
			t = text_stare(st) if self._tip == "Text" else u""
		except Exception as e:
			if C is not None:
				C.log_once("HdsReteaPictograma", e)
			k, t = "cablu_verific", u""
		schimbat = k != self._cheie or t != self._text
		self._cheie = k
		self._text = t
		return schimbat

	def _pe_ecran(self, da):
		m = _modul()
		if m is None or self._vazut == da:
			return
		self._vazut = da
		try:
			if da:
				m.arata_pictograma(id(self))
			else:
				m.ascunde_pictograma(id(self))
		except Exception:
			pass

	def doSuspend(self, suspended):
		try:
			self._activ = not suspended
			if suspended:
				self.poll_enabled = False
				self._pe_ecran(False)
			else:
				self._potriveste()
				self._pe_ecran(self._aratata)
				self.poll_enabled = True
				self._citeste()
				Converter.changed(self, (self.CHANGED_POLL,))
		except Exception as e:
			if C is not None:
				C.log_once("HdsReteaPictograma doSuspend", e)

	def changed(self, what):
		try:
			if what[0] == self.CHANGED_POLL:
				if self._potriveste() and self._activ:
					self._pe_ecran(self._aratata)
				if not self._citeste():
					return   # same image: nothing to redraw
			elif what[0] == self.CHANGED_SPECIFIC:
				return       # channel events do not change the network
			Converter.changed(self, what)
		except Exception as e:
			if C is not None:
				C.log_once("HdsReteaPictograma changed", e)

	@cached
	def getText(self):
		if self._cheie is None:
			self._citeste()
		return (self._text if self._tip == "Text" else self._cheie) or u""

	text = property(getText)

	@cached
	def getBoolean(self):
		return bool(self.getText())

	boolean = property(getBoolean)

	@cached
	def getPixmap(self):
		if self._cheie is None:
			self._citeste()
		try:
			nume = DOSAR + self._cheie + ("@2x" if self._tip == "Pictograma2x" else "") + ".png"
			# MNV1812B: the picture of each key loaded once per interface start (the theme and the screen size change only
			# with a restart of the interface): the icon of the Pro menu panel looked the file up in the skin folders and
			# loaded it at every showing of a menu (3.6-4.9 ms on Viper 4K V20, sonda /tmp/mnu-sonda-exec)
			poza = _POZE.get(nume)
			if poza is None:
				from Tools.Directories import resolveFilename, SCOPE_CURRENT_SKIN
				# for HDSatelit screen sizes (2K theme: scaled by 4/3, from HDSatelit/2k/ set when it exists)
				import skin
				poza = skin.pozaHds(resolveFilename(SCOPE_CURRENT_SKIN, nume))
				if poza is not None:
					_POZE[nume] = poza
			return poza
		except Exception as e:
			if C is not None:
				C.log_once("HdsReteaPictograma poza", e)
			return None

	pixmap = property(getPixmap)

	def destroy(self):
		try:
			self.poll_enabled = False
			self._pe_ecran(False)
		except Exception:
			pass
		try:
			Poll.destroy(self)
		except Exception:
			pass
		try:
			Converter.destroy(self)
		except Exception:
			pass
