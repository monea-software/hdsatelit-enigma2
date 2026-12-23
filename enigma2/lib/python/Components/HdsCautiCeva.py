# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCautiCeva.py: "Looking for something?", the proactive help (CAU0512A, Eduard 05.12.2026 14:40: the receiver should help the
# user itself when they cannot find settings, functions).
#
# When the user enters and exits menus without opening any screen (PRAG_MENIURI different menus in FEREASTRA_S seconds,
# without any setting or function opened between them), upon exiting a submenu a small window appears once: "Looking for
# something?" with "Yes, I'm looking" (opens "Search in menu"), up to three shortcuts to answers for common problems related
# to the menus they navigated (Components/HdsCautaRaspunsuri.py), "Not now", and "Don't show again" (stops the option).
# At most once per PAUZA_S; after two "Not now" in a row, it does not appear until the interface is restarted.
#
# Yes/No option: config.usage.hds_cauti_ceva (Components/UsageConfig.py), in General Settings (setup.xml, usage key) and therefore
# also in the web interface (/settings?id=usage). Enabled by default, after a second opinion (R/CAU0512A/parere): those who need
# help are precisely those who cannot find the settings, and thus not the option either; it does not change any old
# behavior. The state stays only in memory (counters) and in config (the option): no new path on disk.
#
# While an assistance session is running (Components/HdsAsistenta), the window does not appear and nothing is counted: the team
# navigates the menus, not
# the user. Link: Screens/Menu.py calls laMeniu(menu) at every onExecBegin and laIesire(menu) at onExecEnd. A screen that is
# not a menu, opened from a menu, is seen like this: menu A exits (onExecEnd) and the same A returns, without another menu
# between them. The file imports nothing from enigma2 on loading (PC tests).

import time

PRAG_MENIURI = 4           # different menus visited without any choice
PRAG_INTOARCERI = 2        # and at least this many returns from a submenu (a deep descent followed by an EXIT is not enough)
FEREASTRA_S = 90           # in that many seconds
PAUZA_S = 30 * 60          # between two windows
REFUZURI_MAXIME = 2        # "Not now" in a row after which it doesn't appear until restart
MAX_SCURTATURI = 3


def _(text):
	try:
		import builtins
		f = builtins.__dict__.get("_")
		return f(text) if f else text
	except Exception:
		return text


def _jurnal(text):
	print("[HdsCautiCeva] %s" % text)


class Stare(object):
	"""Counters; ceas() can be replaced in tests."""

	def __init__(self, ceas=time.monotonic):
		self.ceas = ceas
		self.vizite = []            # [(time, menu key)] from last choice
		self.intoarceri = []        # [time] returns from a submenu from last choice
		self.iesit = None           # the menu (id) that just exited, with number of visits since then
		self.ultimaFereastra = None
		self.refuzuri = 0
		self.oprit = False          # after REFUZURI_MAXIME, until restart

	def _curata(self, acum):
		self.vizite = [(t, k) for t, k in self.vizite if acum - t <= FEREASTRA_S]
		self.intoarceri = [t for t in self.intoarceri if acum - t <= FEREASTRA_S]

	def alegere(self):
		"""User opened a screen or function: doesn't rotate."""
		self.vizite = []
		self.intoarceri = []

	def iesire(self, ident):
		self.iesit = (ident, len(self.vizite), self.ceas())

	def intrare(self, ident, cheie, nou):
		"""A menu became active: new (opened now) or returned. True when window should be shown."""
		acum = self.ceas()
		if not nou and self.iesit is not None and self.iesit[0] == ident:
			# same menu returns: if no other menu opened in the meantime, user was in a screen (a choice)
			if len(self.vizite) == self.iesit[1]:
				self.iesit = None
				self.alegere()
				return False
		self.iesit = None
		self._curata(acum)
		self.vizite.append((acum, cheie))
		if nou:
			return False                # only upon exiting a submenu (user returns, didn't find)
		self.intoarceri.append(acum)
		diferite = len(set(k for _t, k in self.vizite))
		if diferite < PRAG_MENIURI or len(self.intoarceri) < PRAG_INTOARCERI or self.oprit:
			return False
		if self.ultimaFereastra is not None and acum - self.ultimaFereastra < PAUZA_S:
			return False
		return True

	def aratata(self):
		self.ultimaFereastra = self.ceas()
		self.vizite = []
		self.intoarceri = []

	def raspuns(self, ce):
		if ce == "nu":
			self.refuzuri += 1
			if self.refuzuri >= REFUZURI_MAXIME:
				self.oprit = True
		else:
			self.refuzuri = 0


STARE = Stare()


def _setare():
	try:
		from Components.config import config
		return config.usage.hds_cauti_ceva
	except Exception:
		return None


def pornit():
	s = _setare()
	try:
		return bool(s is not None and s.value)
	except Exception:
		return False


def _cheieNod(nod):
	return (nod.get("key") or nod.get("entryID") or nod.get("text") or "") if nod is not None else ""


def _cheie(meniu):
	return _cheieNod(getattr(meniu, "parentNode", None))


def laIesire(meniu):
	try:
		STARE.iesire(id(meniu))
	except Exception as e:
		_jurnal("iesirea: %s" % e)


def laMeniu(meniu):
	"""onExecBegin of a menu (Screens/Menu.py)."""
	try:
		nou = not getattr(meniu, "_hdsCautiVazut", False)
		meniu._hdsCautiVazut = True
		if _asistentaPornita():
			# while assistance runs, team navigates menus, not user: nothing counted, no window
			STARE.alegere()
			return
		if not STARE.intrare(id(meniu), _cheie(meniu), nou) or not pornit():
			return
		_amana(meniu)
	except Exception as e:
		_jurnal("meniul: %s" % e)


def _amana(meniu):
	"""Window opens shortly after return, only if menu is still on top and receiver is not in standby."""
	from enigma import eTimer
	ceas = eTimer()

	def arata():
		try:
			sesiune = meniu.session
			if getattr(sesiune, "current_dialog", None) is not meniu or _inStandby() or _asistentaPornita():
				return
			vizitate = set(k for _t, k in list(STARE.vizite))     # before aratata() forgets them
			STARE.aratata()
			deschide(sesiune, meniu, vizitate)
		except Exception as e:
			_jurnal("fereastra: %s" % e)
	ceas.callback.append(arata)
	meniu._hdsCautiCeas = ceas      # kept alive while the menu is active
	ceas.start(300, True)


def _asistentaPornita():
	"""True while an assistance session is running (Components/HdsAsistenta: sesiune().activa(), i.e., verifying,
	recording, waiting or connected): team navigates menus and window would hinder the user (coordinator, 05.12
	evening). Module is taken only if already loaded: without it there can be no session."""
	import sys
	A = sys.modules.get("Components.HdsAsistenta")
	if A is None:
		return False
	try:
		ses = A.sesiune()
		return bool(ses is not None and ses.activa())
	except Exception:
		return False


def _inStandby():
	try:
		from Screens import Standby
		return bool(Standby.inStandby)
	except Exception:
		return False


def scurtaturi(cheiVizitate, idx=None):
	"""Answers to common problems related to visited menus (their target is under one of them): [entry]."""
	if idx is None:
		try:
			from Components import HdsCautaSetari
			idx = HdsCautaSetari._INDEX_PREGATIT.get("index") or HdsCautaSetari._INDEX.get("index")
		except Exception:
			idx = None
	if idx is None:
		return []
	rez = []
	for i in idx.intrari:
		if i.fel != "raspuns":
			continue
		t = (i.date or {}).get("tinta")
		if t is None:
			continue
		# without main menu (parent of all) and without empty keys: otherwise any answer would fit
		chei = set(_cheieNod(p) for p in t.parinti[1:])
		if t.fel == "grup":
			chei.add(_cheieNod(t.nod))
		chei.discard("")
		if chei & cheiVizitate:
			rez.append(i)
			if len(rez) >= MAX_SCURTATURI:
				break
	return rez


def deschide(sesiune, meniu, vizitate=()):
	from Screens.MessageBox import MessageBox
	vizitate = (set(vizitate) | set(k for _t, k in list(STARE.vizite)) | {_cheie(meniu)}) - {""}
	alegeri = [(_("Da, caut"), "caut")]
	for i in scurtaturi(vizitate):
		alegeri.append((i.titlu, i))
	alegeri.append((_("Nu acum"), "nu"))
	alegeri.append((_("Nu mai arăta"), "niciodata"))

	def ales(ce=None):
		if ce == "liniste":
			return                  # time elapsed without answer: not a refusal, window returns after pause
		if ce is None or ce is False:
			ce = "nu"               # EXIT
		STARE.raspuns(ce if isinstance(ce, str) else "da")
		if ce == "caut":
			try:
				meniu.cautaSetari()
			except Exception as e:
				_jurnal("cautarea: %s" % e)
		elif ce == "niciodata":
			s = _setare()
			if s is not None:
				s.value = False
				s.save()
				try:
					from Components.config import configfile
					configfile.save()
				except Exception:
					pass
		elif not isinstance(ce, str):
			try:
				from Components import HdsCautaSetari
				HdsCautaSetari.deschide(sesiune, ce)
			except Exception as e:
				_jurnal("scurtatura: %s" % e)

	return sesiune.openWithCallback(ales, MessageBox,
		_("Cauți ceva? Scrie ce cauți și te duc acolo. Poți scrie și problema, de exemplu „nu am sunet”."),
		MessageBox.TYPE_YESNO, list=alegeri, timeout=20, timeout_default="liniste", titlu=_("Cauți ceva?"))
