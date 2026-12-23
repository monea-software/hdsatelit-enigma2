# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# campuri.py: the text written in the web interface (phone, computer) reaches the active text field on the TV.
#
# Where it reaches, in order:
#   1. an enigma2 text window currently open (VirtualKeyBoard, and the browser password one;
#      InputBox): text replaces its content, user confirms with OK as usual;
#   2. a settings screen with a selected text setting (ConfigText): its value, without saving;
#   3. web browser, when on screen and has a focused field: text enters at cursor;
#   4. otherwise nothing, with
# reason. Text is not written to any log; only the length and field type reach the log.

from . import lansator as L

TEXT_MAXIM = L.TEXT_MAXIM


def _fereastra(sesiune):
	try:
		return sesiune.current_dialog if sesiune is not None else None
	except Exception:
		return None


def _setareText(d):
	"""Text setting selected in a ConfigListScreen, or None."""
	try:
		from Components.config import ConfigText
		lista = d["config"]
		rand = lista.getCurrent()
	except Exception:
		return None
	if rand and len(rand) > 1 and isinstance(rand[1], ConfigText):
		return rand
	return None


def tinta(sesiune):
	"""Where text would reach now: (type, password), type in: keyboard, box, setting, browser, None."""
	d = _fereastra(sesiune)
	try:
		from Screens.VirtualKeyBoard import VirtualKeyBoard
		from Screens.InputBox import InputBox
	except Exception:
		VirtualKeyBoard = InputBox = None
	if d is not None and VirtualKeyBoard is not None and isinstance(d, VirtualKeyBoard):
		return "tastatura", bool(getattr(d, "hdsCampSecret", False))
	if d is not None and InputBox is not None and isinstance(d, InputBox):
		return "caseta", bool(getattr(d, "hdsCampSecret", False))
	if d is not None and _setareText(d) is not None:
		rand = _setareText(d)
		verifica = getattr(d["config"], "campSecretActual", None)
		if verifica is not None:
			return "setare", verifica()
		return "setare", bool(getattr(rand[1], "hdsSecret", False)
			or "ConfigPassword" in [c.__name__ for c in type(rand[1]).__mro__])
	n = L.activ()
	if n is not None and n.stare == L.ARATAT and n.camp != "niciunul":
		return "navigator", n.camp == "parola"
	return None, False


def trimite(sesiune, text):
	"""(True, type) if text reached somewhere, otherwise (False, reason)."""
	text = (text or "")[:TEXT_MAXIM]
	if not text:
		return False, "gol"
	fel, _parola = tinta(sesiune)
	if _parola:
		if fel == "navigator":
			refuza = L.activ().refuzaSecret(sesiune)
		else:
			from Components.HdsAsistentaControl import cereOprirePentruSecret
			refuza = cereOprirePentruSecret(sesiune)
		if refuza:
			return False, "asistenta"
	d = _fereastra(sesiune)
	try:
		if fel == "tastatura":
			d.text = text
			d["text"].setText(text)
		elif fel == "caseta":
			d["input"].setText(text)
		elif fel == "setare":
			rand = _setareText(d)
			rand[1].setValue(text)
			d["config"].invalidateCurrent()
		elif fel == "navigator":
			if not L.activ().textInCamp(text):
				return False, "navigator"
		else:
			return False, "fara-camp"
	except Exception as e:
		print("[HdsNavigator] text trimis: %s" % e.__class__.__name__)
		return False, "eroare"
	print("[HdsNavigator] text trimis: %d semne, spre %s" % (len(text), fel))
	return True, fel
