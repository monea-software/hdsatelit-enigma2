# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsLimbaTara.py: language of the first-boot wizard, after the country found from the internet address.
#
# Rule: the language of the country where the receiver is located. When the country is unknown (no network, server unresponsive, address not in
# database) or the country's language is not among the image languages, use English. Romanian only for Romania and Moldova. Reason: with Romanian
# as the factory default, a user in another country would see an unrecognized language upon first boot.
#
# How it works:
#   - laPornire(language) from Components/SetupDevices.py, immediately after config.osd.language took its value from
#     settings: remembers if the user already has a chosen language and, only at first boot (config.misc.firstrun)
#     without one, starts country search on a thread. With assistant finished (firstrun False) nothing is asked.
#   - User-chosen language = config.osd.language row in settings, different from factory value (settings restored from
#     copy, language changed from web page). A row equal to the factory value is also written by
#     HdsCopieSetari.fixeaza_setari (save_forced) at every boot, even with the wizard unfinished, so it does not
#     mean a choice. The choice made here is NOT written to config.osd.language: the wizard writes it at GREEN.
#   - Thread: waits for default route (HdsLoculInternet.retea, kernel tables only, no connection) at most
#     ASTEPTARE_RETEA_S, then a GET to our server, same address as antenna location (HdsLoculInternet.ADRESA), with
#     TIMP_CERERE_S. Only the country code is taken from the response; city and coordinates are not kept or written.
#     On a network error, it retries after PAUZA_S, until TERMEN_S from thread start: after flash, the clock
#     starts from the saved time (fake-hwclock) and the server certificate may seem invalid until
#     Components/HdsCeas.py sets the time from NTP. Nothing waits for the thread: boot continues.
#   - The assistant (Screens/HdsStartWizard.py) requests limbaDeInceput(codes) on open: user language, country language if the
#     thread finished, otherwise English. While the thread is working (inLucru), the assistant checks INTERVAL_MS again and sets
#     limbaDupaTara(codes) only if the user has not touched the language row and is still on the first page.
#   - A line in the interface log: which language and why (country code, never address, city, or coordinates).
#
# The file imports nothing from enigma on load: PC tests use it directly (network, request, clock, and thread
# can be replaced).

import json
import threading
import time

ROMANA = "ro_RO"
ENGLEZA = "en_EN"

# How long the thread waits for the default route (DHCP may come after interface boot).
ASTEPTARE_RETEA_S = 20.0
PAS_RETEA_S = 0.5
# Duration of a request (as in Components/HdsLoculInternet.py, DNS name resolution is not limited by it; the term below
# stops the thread anyway).
TIMP_CERERE_S = 3.0
PAUZA_S = 2.0
# After this much time from thread start, the country is no longer searched, and a response arriving later is ignored.
TERMEN_S = 90.0
# How often the wizard checks if the thread has finished.
INTERVAL_MS = 500

NIMIC = "nimic"
OM = "om"
LUCREAZA = "lucreaza"
GATA = "gata"

# Why (in the log).
DIN_SERVER = "aflata de la serverul HD Satelit"
FARA_RETEA = "fara retea"
NEGASIT = "adresa fara loc in baza serverului"
STRICAT = "raspunsul serverului nu se poate folosi"
TERMEN = "serverul nu a raspuns la timp"

# Country (ISO 3166-1, two letters) -> language from the 35 in the image (Components/Language.py, LIMBI_COMPLETE): official
# or majority language. A country not here receives English. Faroe Islands (fy_x-FY) does not have its own country.
LIMBA_TARII = {
	"RO": "ro_RO", "MD": "ro_RO",
	"DE": "de_DE", "AT": "de_DE", "CH": "de_DE", "LI": "de_DE", "LU": "de_DE",
	"FR": "fr_FR", "MC": "fr_FR",
	"ES": "es_ES", "MX": "es_ES", "AR": "es_ES", "CO": "es_ES", "CL": "es_ES", "PE": "es_ES", "VE": "es_ES",
	"EC": "es_ES", "GT": "es_ES", "CU": "es_ES", "BO": "es_ES", "DO": "es_ES", "HN": "es_ES", "PY": "es_ES",
	"SV": "es_ES", "NI": "es_ES", "CR": "es_ES", "PA": "es_ES", "UY": "es_ES", "PR": "es_ES", "GQ": "es_ES",
	"IT": "it_IT", "SM": "it_IT", "VA": "it_IT",
	"HU": "hu_HU",
	"CZ": "cs_CZ",
	"PL": "pl_PL",
	"PT": "pt_PT", "BR": "pt_PT", "AO": "pt_PT", "MZ": "pt_PT", "CV": "pt_PT", "GW": "pt_PT", "ST": "pt_PT",
	"TL": "pt_PT",
	"NL": "nl_NL", "BE": "nl_NL", "SR": "nl_NL", "AW": "nl_NL", "CW": "nl_NL", "SX": "nl_NL",
	"RU": "ru_RU", "BY": "ru_RU", "KZ": "ru_RU", "KG": "ru_RU",
	"TR": "tr_TR",
	"SK": "sk_SK",
	"HR": "hr_HR", "BA": "hr_HR",
	"RS": "sr_YU", "ME": "sr_YU",
	"SI": "sl_SI",
	"GR": "el_GR", "CY": "el_GR",
	"SE": "sv_SE", "AX": "sv_SE",
	"DK": "da_DK", "GL": "da_DK", "FO": "da_DK",
	"NO": "no_NO", "SJ": "no_NO",
	"FI": "fi_FI",
	"EE": "et_EE",
	"LT": "lt_LT",
	"LV": "lv_LV",
	"AD": "ca_AD",
	"IS": "is_IS",
	"UA": "uk_UA",
	"UZ": "uz_UZ",
	"AL": "sq_AL", "XK": "sq_AL",
	"BG": "bg_BG",
	"GE": "ka_GE",
	"CN": "zh_CN",
	"AE": "ar_AE", "SA": "ar_AE", "EG": "ar_AE", "IQ": "ar_AE", "JO": "ar_AE", "KW": "ar_AE", "LB": "ar_AE",
	"LY": "ar_AE", "OM": "ar_AE", "QA": "ar_AE", "SY": "ar_AE", "YE": "ar_AE", "BH": "ar_AE", "PS": "ar_AE",
	"SD": "ar_AE", "DZ": "ar_AE", "MA": "ar_AE", "TN": "ar_AE", "MR": "ar_AE",
}

# Code and body: server response (HTTP 200 or 404), kept for time zone (Components/HdsFusTara.py), so that at first
# boot only one request goes out for language and time zone.
_STARE = {"stare": NIMIC, "tara": "", "motiv": "", "limba_om": "", "pornit": 0.0, "cod": None, "corp": b""}
_ZAVOR = threading.Lock()


def jurnal(text):
	print("[HdsLimbaTara] %s" % text)


def stare():
	"""Copy of the state (for tests and diagnostic log)."""
	with _ZAVOR:
		return dict(_STARE)


def _pune(**valori):
	with _ZAVOR:
		_STARE.update(valori)


# ---------------------------------------------------------------- selection (no effects)

def limbaTarii(tara):
	"""Country code ("TR", "md") -> image language ("tr_TR", "ro_RO"); English when country is unknown or its language is not
	in the image."""
	if not isinstance(tara, str):
		return ENGLEZA
	return LIMBA_TARII.get(tara.strip().upper(), ENGLEZA)


def alege(tara, coduri=None):
	"""Country language, only from `coduri` (languages in the assistant list; on Vu+ Solo SE with the second part only those with a
	catalog): otherwise English, and if English is not in the list, the first language in it."""
	limba = limbaTarii(tara)
	if coduri:
		coduri = list(coduri)
		if limba not in coduri:
			limba = ENGLEZA if ENGLEZA in coduri else coduri[0]
	return limba


def aleasaDeOm(element):
	"""Language from settings chosen by the user ("" if none): config.osd.language row, different from factory value."""
	valoare = getattr(element, "saved_value", None)
	if not isinstance(valoare, str) or not valoare.strip():
		return ""
	if valoare == getattr(element, "default", None):
		return ""
	return valoare


def taraDinRaspuns(corp, marime_max=4096):
	"""Response body (bytes) -> country code ("RO"); ValueError if it cannot be used. Only the "country" field."""
	if not isinstance(corp, (bytes, bytearray)) or len(corp) > marime_max:
		raise ValueError("raspuns lipsa sau prea mare")
	try:
		d = json.loads(bytes(corp).decode("utf-8"))
	except (UnicodeDecodeError, ValueError):
		raise ValueError("raspunsul nu e JSON")
	tara = d.get("tara") if isinstance(d, dict) else None
	if not isinstance(tara, str) or len(tara) != 2 or not all("A" <= c <= "Z" for c in tara.upper()):
		raise ValueError("codul tarii lipseste sau nu e bun")
	return tara.upper()


def _deCe(tara, motiv, limba):
	if tara and limba == limbaTarii(tara):
		return "tara %s, %s" % (tara, motiv)
	if tara:
		return "tara %s nu are limba ei intre limbile din lista, %s" % (tara, motiv)
	return "tara nu se stie (%s)" % motiv


# ---------------------------------------------------------------- country search (wired)

def _locul():
	from Components import HdsLoculInternet
	return HdsLoculInternet


def cautaTara(retea_=None, citeste_url=None, ceas=None, dormi=None, adresa=None):
	"""Blocking: thread only. -> (country, reason); country "" when unknown. `retea_()`, `citeste_url(address, time,
	limit)` -> (HTTP code, body), `ceas()` and `dormi(s)` are replaced in probes. Terms are calculated on the monotonic
	clock: the NTP time moves the regular clock days ahead even in the case where it is retried (certificate)."""
	ceas = ceas or time.monotonic
	dormi = dormi or time.sleep
	if retea_ is None or citeste_url is None or adresa is None:
		L = _locul()
		retea_ = retea_ or L.retea
		citeste_url = citeste_url or L._citesteUrl
		adresa = adresa or L.ADRESA
	inceput = ceas()
	while not retea_():
		if ceas() - inceput >= ASTEPTARE_RETEA_S:
			return "", FARA_RETEA
		dormi(PAS_RETEA_S)
	while True:
		try:
			cod, corp = citeste_url(adresa, TIMP_CERERE_S, 4096)
		except Exception as e:
			# No response: clock behind (certificate), DNS, server down; retries until term.
			motiv = "eroare de retea %s" % type(e).__name__
			if ceas() - inceput + PAUZA_S >= TERMEN_S:
				return "", motiv
			dormi(PAUZA_S)
			continue
		if cod in (200, 404):
			_pune(cod=cod, corp=bytes(corp or b"")[:4096] if cod == 200 else b"")
		if ceas() - inceput > TERMEN_S:
			return "", TERMEN
		if cod == 404:
			return "", NEGASIT
		if cod != 200:
			return "", "serverul a raspuns HTTP %s" % cod
		try:
			return taraDinRaspuns(corp), DIN_SERVER
		except ValueError:
			return "", STRICAT


def _lucreaza(**k):
	try:
		tara, motiv = cautaTara(**k)
	except Exception as e:
		tara, motiv = "", "eroare %s" % type(e).__name__
	_pune(stare=GATA, tara=tara, motiv=motiv)
	jurnal("cautarea tarii s-a terminat: %s" % (("tara %s, %s" % (tara, motiv)) if tara else motiv))


def porneste(fir=None, **k):
	"""Starts the search on a daemon thread (`fir(functie)` is replaced in probes); does not wait."""
	_pune(stare=LUCREAZA, tara="", motiv="", pornit=time.monotonic())

	def functie():
		_lucreaza(**k)
	if fir is not None:
		fir(functie)
		return
	t = threading.Thread(target=functie, name="HdsLimbaTara")
	t.daemon = True
	t.start()


def _primaPornire():
	"""config.misc.firstrun (Screens/StartWizard.py); False if it does not exist."""
	try:
		from Components.config import config
		el = config.misc.content.items.get("firstrun")
		return bool(el is not None and el.value)
	except Exception:
		return False


# Windows and Linux names of languages whose code in the menus has other first letters
ALTE_NUME = {"nb": "no_NO", "nn": "no_NO", "bs": "hr_HR", "mo": "ro_RO"}


def limbaCalculatorului(nume=None):
	"""The language of the computer (HD Satelit for Windows and Linux) as one of the 35 of the menus, "" when it is not known. Windows: the
	region chosen by the user, then the language of Windows itself. Linux: the language of the desktop, kept by the launcher in
	HDS_GAZDA_LIMBA (the program itself runs in C.UTF-8)."""
	import os
	import sys
	if nume is None:
		nume = []
		if sys.platform == "win32":
			try:
				import ctypes
				k32, loc = ctypes.windll.kernel32, ctypes.create_unicode_buffer(85)
				if k32.GetUserDefaultLocaleName(loc, 85):
					nume.append(loc.value)
				if k32.LCIDToLocaleName(k32.GetUserDefaultUILanguage(), loc, 85, 0):
					nume.append(loc.value)
			except (AttributeError, OSError) as e:
				jurnal("limba calculatorului: %r" % (e,))
		else:
			nume = [os.environ.get(x, "") for x in ("HDS_GAZDA_LIMBA", "LC_ALL", "LC_MESSAGES", "LANG")]
	from Components.Language import LIMBI_COMPLETE
	coduri = dict((c[:2], c) for c in LIMBI_COMPLETE)
	coduri.update(ALTE_NUME)
	for n in nume:
		cod = coduri.get(n[:2].lower()) if len(n) == 2 or n[2:3] in ("-", "_") else None
		if cod:
			return cod
	return ""


def _peCalculator():
	try:
		from Components.HdsSetariAplicatie import pe_pc
		return pe_pc()
	except ImportError:
		return False


def _dupaCalculator(element):
	"""HD Satelit Windows starts without the wizard: with no language row in settings, the menus take the language of the computer. A language
	once chosen (in the installer, in Settings) has its row, so it is never changed."""
	if getattr(element, "saved_value", None) or not _peCalculator():
		return
	limba = limbaCalculatorului()
	if limba:
		element.value = limba
		element.save()
		jurnal("limba de inceput %s: cea a calculatorului" % limba)


def laPornire(element, prima=None, **k):
	"""From Components/SetupDevices.py, after config.osd.language (`element`) has read its row from settings. Do not discard."""
	try:
		if prima is None:
			prima = _primaPornire()
		_pune(stare=NIMIC, tara="", motiv="", limba_om="", cod=None, corp=b"")
		if not prima:
			_dupaCalculator(element)
			return
		om = aleasaDeOm(element)
		if om:
			_pune(stare=OM, limba_om=om)
			jurnal("prima pornire cu limba aleasa deja de om (%s, din setari): tara nu se cauta" % om)
			return
		porneste(**k)
	except Exception as e:
		jurnal("cautarea tarii nu a pornit: %r" % (e,))


# ---------------------------------------------------------------- what the assistant requests

def inLucru():
	return stare()["stare"] == LUCREAZA


def limbaDeInceput(coduri):
	"""Language used to open the assistant, from `coduri`, with a row in the log."""
	s = stare()
	if s["stare"] == OM and s["limba_om"] in (coduri or ()):
		jurnal("limba de inceput %s: aleasa deja de om (setari)" % s["limba_om"])
		return s["limba_om"]
	if s["stare"] == GATA:
		limba = alege(s["tara"], coduri)
		jurnal("limba de inceput %s: %s" % (limba, _deCe(s["tara"], s["motiv"], limba)))
		return limba
	limba = limbaCalculatorului() if _peCalculator() else ""
	if limba not in (coduri or ()):
		limba = alege("", coduri)
	if s["stare"] == LUCREAZA:
		jurnal("limba de inceput %s pana raspunde serverul (tara se cauta inca)" % limba)
	elif s["stare"] == OM:
		jurnal("limba de inceput %s: limba aleasa de om (%s) nu e in lista" % (limba, s["limba_om"]))
	else:
		jurnal("limba de inceput %s: tara nu s-a cautat" % limba)
	return limba


def limbaDupaTara(coduri):
	"""Country language from `coduri`, after the thread finished (None while it is still working or if it has not started)."""
	s = stare()
	if s["stare"] != GATA:
		return None
	return alege(s["tara"], coduri)


def deCe(coduri):
	"""Reason for choice, for the wizard's log row ("" if the thread hasn't finished)."""
	s = stare()
	if s["stare"] != GATA:
		return ""
	return _deCe(s["tara"], s["motiv"], alege(s["tara"], coduri))
