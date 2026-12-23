# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTastaturaNumere.py (MOU1512A, Eduard 15.12 19:09: totul cu mouse-ul, tastatura numai daca vrea omul): campurile cu numere (adresa IP,
# masca, DNS, ora, PIN, frecventa, ConfigInteger, ConfigNumber) se scriu si ele cu tastatura de pe ecran, apasata cu
# mouse-ul. Textul se da tastaturii ca pe ecran ("192.168.001.010", "21:30", "1234"); la OK cifrele se iau in blocuri
# (orice semn care nu e cifra le desparte) si se pun numai daca sunt cate blocuri are campul si fiecare e in limitele
# lui; altfel valoarea ramane cum era. ConfigMAC (cifre hexazecimale) nu intra. Fara enigma2 la incarcare: functiile
# fara ecran se probeaza pe PC (teste/test_mou1512a_mouse.py). Folosit de Components/HdsMouseEcran.py (clicul pe un
# rand cu numere din setari).
import re


def esteNumarDeScris(el):
	"""True pentru un camp cu numere: ConfigNumber si ConfigSequence (IP, ceas, PIN, ConfigInteger, ConfigFloat,
	ConfigPosition), fara ConfigMAC."""
	clase = [c.__name__ for c in type(el).__mro__]
	if "ConfigMAC" in clase:
		return False
	return "ConfigNumber" in clase or "ConfigSequence" in clase


def textNumar(el):
	"""Textul de pus in tastatura: cel de pe ecran; gol la un camp ascuns cu stelute (PIN)."""
	clase = [c.__name__ for c in type(el).__mro__]
	if "ConfigNumber" in clase:
		return str(el.value)
	if getattr(el, "censor_char", ""):
		return ""
	try:
		return el.getText()
	except Exception:
		return ""


def numarDinText(el, text):
	"""Pune in `el` numerele scrise in `text`. -> True daca s-au pus (blocurile potrivite si in limite)."""
	clase = [c.__name__ for c in type(el).__mro__]
	blocuri = re.findall(r"[0-9]+", text or "")
	if "ConfigNumber" in clase:
		if len(blocuri) != 1:
			return False
		el.value = int(blocuri[0])
		return True
	if "ConfigSequence" not in clase or "ConfigMAC" in clase:
		return False
	limite = list(getattr(el, "limits", None) or [])
	if not limite or len(blocuri) != len(limite):
		return False
	valori = [int(b) for b in blocuri]
	for v, (mic, mare) in zip(valori, limite):
		if v < mic or v > mare:
			return False
	if "ConfigInteger" in clase:
		el.value = valori[0]
	else:
		el.value = valori
	return True


def deschideTastaturaNumere(session, el, titlu="", gata=None):
	"""Tastatura de pe ecran pentru un camp cu numere. gata(True | False | None): pus / text nepotrivit / iesire."""
	from Screens.VirtualKeyBoard import VirtualKeyBoard

	def laInchidere(text=None):
		pus = None
		if text is not None:
			try:
				pus = numarDinText(el, text)
			except Exception as e:
				print("[ConfigList] numarul scris: %r" % (e,))
				pus = False
			if not pus:
				print("[ConfigList] numarul scris nu se potriveste campului: %r" % (text,))
		if gata is not None:
			gata(pus)
	secret = bool(getattr(el, "censor_char", ""))
	return session.openWithCallback(laInchidere, VirtualKeyBoard, title=titlu, text=textNumar(el), hdsSecret=secret)
