# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Intarzierea nativa DVB/teletext, memorata pe canal. Filmul si traducerea au ceasurile lor.

aplica() este chemat la actualizarea serviciului, inaintea alegerii subtitrarii. Nu porneste subtitrari.
TV (SUB) si web (/languages) folosesc aceeasi memorie si acelasi setter nativ.
"""
import json
import os

MAXIM = 10000
CALE = "/etc/enigma2/hdsatelit/subtitrari-canale.json"
_memorie = None


class Memorie:
	def __init__(self, cale=CALE):
		self.cale = cale
		self.date = None

	def citeste(self, cheie):
		if self.date is None:
			self.date = {}
			try:
				with open(self.cale, "r", encoding="utf-8") as f:
					d = json.loads(f.read(256 * 1024))
				self.date = {k: v for k, v in d.items() if isinstance(k, str) and len(k) <= 100
					and type(v) is int and abs(v) <= MAXIM}
			except (OSError, ValueError, AttributeError):
				pass
		return self.date.get(cheie, 0)

	def pune(self, cheie, ms):
		self.citeste(cheie)
		date = dict(self.date)
		if ms:
			date[cheie] = ms
		else:
			date.pop(cheie, None)
		# Maximum 3000 manually adjusted channels; retain the channel being edited.
		while len(date) > 3000:
			date.pop(next(k for k in date if k != cheie))
		tmp = self.cale + ".nou"
		try:
			os.makedirs(os.path.dirname(self.cale), exist_ok=True)
			with open(tmp, "w", encoding="utf-8") as f:
				json.dump(date, f, ensure_ascii=False)
			os.replace(tmp, self.cale)
		except OSError as e:
			print("[HdsSubtitrariCanal] salvare: %s" % e)
			return False
		self.date = date
		return True


def memorie():
	global _memorie
	if _memorie is None:
		_memorie = Memorie()
	return _memorie


def _context(session):
	if session is None:
		return None, None
	try:
		ref = session.nav.getCurrentlyPlayingServiceReference()
		if ref is None or ref.type != 1 or ref.getPath():
			return None, None
		from Components.HdsPisteLimbi import cheieDinReferinta
		cheie = cheieDinReferinta(ref.toString())
		service = session.nav.getCurrentService()
		sub = service and service.subtitle()
		if not cheie or sub is None or not hasattr(sub, "setNativeSubtitleDelay"):
			return None, None
		return cheie, sub
	except (AttributeError, RuntimeError):
		return None, None


def stare(session):
	cheie, sub = _context(session)
	return {"disponibil": sub is not None, "cheie": cheie or "", "ms": memorie().citeste(cheie) if cheie else 0,
		"minim": -MAXIM, "maxim": MAXIM}


def aplica(session):
	cheie, sub = _context(session)
	if sub is not None:
		ms = memorie().citeste(cheie)
		if sub.getNativeSubtitleDelay() != ms:
			return sub.setNativeSubtitleDelay(ms) == 0
	return False


def alege(session, ms, cheie=None):
	actuala, sub = _context(session)
	# A web form or an open TV menu must not carry a value over to another channel after zap.
	if sub is None or (cheie is not None and actuala != cheie) or type(ms) is not int or abs(ms) > MAXIM:
		return False
	vechi = sub.getNativeSubtitleDelay()
	if sub.setNativeSubtitleDelay(ms) != 0:
		return False
	if not memorie().pune(actuala, ms):
		sub.setNativeSubtitleDelay(vechi)
		return False
	return True
