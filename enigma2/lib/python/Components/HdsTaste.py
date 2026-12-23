# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Last local presses, only in the Enigma2 process memory."""
from collections import deque
from datetime import datetime
import sys
import threading

MAXIM = 50
_istoric = None
_harta = None


class Istoric:

	def __init__(self, context, echipa, nume, ceas=None):
		self._context = context
		self._echipa = echipa
		self._nume = dict(nume)
		self._ceas = ceas or (lambda: datetime.now().astimezone().isoformat(timespec="milliseconds"))
		self._inel = deque(maxlen=MAXIM)
		self._lacat = threading.Lock()

	def noteaza(self, cod, flag):
		# Make=0: repeat, long press and release are not new presses. We
		# always return 0, including if the diagnostic cannot be collected.
		try:
			if flag != 0 or self._echipa():
				return 0
			ecran, secret = self._context()
			rand = {"ora": self._ceas(), "cod": "***" if secret else cod,
				"nume": "***" if secret else self._nume.get(cod, "KEY_UNKNOWN"), "ecran": ecran}
			with self._lacat:
				self._inel.append(rand)
		except Exception:
			pass
		return 0

	def ultimele(self):
		"""Independent chronological copy; reading does not clear the ring."""
		with self._lacat:
			return [dict(rand) for rand in self._inel]


def _context(session, control):
	ecran = getattr(session, "current_dialog", None)
	nume = "(pornire)" if ecran is None else type(ecran).__module__ + "." + type(ecran).__name__
	# A running browser can be hidden behind a native dialog or preloading HbbTV.
	# Only label a visible page. Never override a native password or PIN marker.
	nav = sys.modules.get("Plugins.Extensions.HdsNavigator.lansator")
	activ = nav.activ() if nav is not None else None
	secret = False
	aratat = getattr(nav, "ARATAT", "aratat")
	if activ is not None and getattr(activ, "stare", aratat) == aratat:
		nume = "HdsNavigator/%s (%s)" % (activ.mod, nume)
		secret = getattr(activ, "camp", None) == "parola"
	if ecran is None or secret:
		return nume, secret
	clase = control._clase(ecran)
	if getattr(ecran, "hdsSecret", False) or getattr(ecran, "hdsCampSecret", False) or "PinInput" in clase:
		return nume, True
	if "VirtualKeyBoard" in clase and control.tastaturaParola(ecran, control.stiva(session)):
		return nume, True
	if "VirtualKeyBoard" in clase or "InputBox" in clase:
		titlu = control._titlu(ecran)
		secret = control._etichetaParola(titlu) or control.cheieSecreta(titlu)
	try:
		config = ecran["config"]
	except (KeyError, TypeError, AttributeError):
		config = None
	if config is not None:
		rand = config.getCurrent()
		if isinstance(rand, (list, tuple)) and len(rand) > 1:
			secret = secret or control.campParola(rand[1], str(rand[0]))
			if any(c in control._clase(rand[1]) for c in ("ConfigText", "ConfigSearchText")):
				secret = secret or control.cheieSecreta(str(rand[0]))
	return nume, secret


def porneste(session, harta=None):
	"""Bound early on the GUI thread, before maps that consume keys."""
	global _istoric, _harta
	if _harta is not None:
		return
	from Components import HdsAsistentaControl as control
	from keyids import KEYIDS
	if harta is None:
		from enigma import eActionMap
		harta = eActionMap.getInstance()
	nume = {cod: nume for nume, cod in sorted(KEYIDS.items(), reverse=True)}
	istoric = Istoric(lambda: _context(session, control), control.tastaDeLaEchipa, nume)
	harta.bindAction("", -0x80000000, istoric.noteaza)
	_istoric, _harta = istoric, harta


def ultimele():
	istoric = _istoric
	return istoric.ultimele() if istoric is not None else []
