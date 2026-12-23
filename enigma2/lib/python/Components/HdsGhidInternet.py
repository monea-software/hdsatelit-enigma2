# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsGhidInternet.py: TV guide from the internet (EPGImport, from the external feed) for the user's country, in a single step.
#
# Why (TODO 14.11 22:14, INS): to have the guide from the internet, the user had to install EPG Import from Extensions,
# find among ~80 sources those of their country, check them, start the import, and schedule it. Now a single row
# ("TV guide from the internet", in Media, in the guide menu, and on the web page /guide-internet) and an OK:
#   1. EPG Import and source list (epgimport-sources) are installed from feed if missing (opkg update, then standard
#      Extensions opkg job, Components/HdsExtensiiLucru.Lucrare); plugin enters lists without interface
#      restart (PluginComponent.activeazaAcum, like Components/HdsModuleLipsa.py);
#   2. ONLY country sources are checked: /etc/enigma2/epgimport.conf (EPG Import choice: pickle {"sources": [descriptions]});
#      previous choice is kept once in epgimport.conf.inainte-hds;
#   3. import started once now and scheduled daily (config.plugins.epgimport.enabled; time remains the plugin's).
#
# User's country, in this order:
#   - our server's response on first boot (Components/HdsLimbaTara.py, only in that session);
#   - timezone (config.timezone.val; Components/HdsFusTara.py sets it automatically from internet) via zone.tab: Europe/Vienna
#     gives Austria, even with German menus;
#   - menu language (de_DE: Germany), only when unknown. When the menu language
#   is of a different country than the current one (a Romanian in Germany, factory timezone Europe/Bucharest with German
#   menu), the country is uncertain: the screen and page ask between the two. 1f rule: with a certain country, nothing is
#   selected, just an OK.
#
# Sources are taken from installed files (/etc/epgimport/*.sources.xml), after the beginning of the description, with collapsed
# spaces; in selection, the EXACT description from the file is written (EPG Import compares the entire strings, and some have
# two spaces: "Deutschland - Basis (xz)").
#
# Countries without a free source in the installed list receive a clear message.
#
# Russia, Ukraine, Belarus, Kazakhstan (GTR, TODO 15.11 07:51): russian.sources.xml has one source for each satellite (AMOS 4.0W, Astra
# 19.2E, Express 80.0E...), not per country. For them, the satellite sources from the user's tuners are checked, all in a
# single step and without questions (NimManager, as in the tuner screen; for the motor, only the satellites for which the user has
# channels, otherwise the whole list would be imported). Source position: from the description (the last one, "Astra 2E/2F/2G 28.2E"
# = 28.2E) or, when the description lacks it ("Eutelsat 36B/36C", "Tricolor"), from the channels-360E.xml.gz address.
#
# The file imports nothing from enigma at load: PC tests use the effect-free part directly.

import os
import hashlib
import json
import pickle
import re
import tempfile
import threading
import xml.etree.ElementTree as ET

DOSAR_SURSE = "/etc/epgimport"
FISIER_ALEGERE = "/etc/enigma2/epgimport.conf"
SUFIX_COPIE = ".inainte-hds"
FISIER_ZONE = "/usr/share/zoneinfo/zone.tab"
PACHET_PLUGIN = "enigma2-plugin-extensions-epgimport"
PACHET_SURSE = "epgimport-sources"
DOSAR_PLUGIN = "/usr/lib/enigma2/python/Plugins/Extensions/EPGImport"
MODUL_PLUGIN = "Plugins.Extensions.EPGImport.plugin"
MARIME_MAX_SURSE = 2 * 1024 * 1024
_CHEIE_IDENTITATI = "hds_surse_v1"
_SUFIX_IDENTITATI = ".hds-identitati"
_LACAT_ALEGERE = threading.RLock()
POLSKA = "HD Satelit - Polska (epg.ovh)"
URL_POLSKA = "https://epg.ovh/pltv.gz"
_AZMAN = {"Polska - Podstawowy": "azman_basic.xml.xz", "Polska - Dodatkowy": "azman_misc.xml.xz"}


def N_(text):
	return text


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


# Country (ISO 3166-1) -> starts of its source descriptions from epgimport-sources (OE-Alliance EPGImport-Sources,
# 4eaaa70: rytec, polandAzman, spainKoala, turkish). Compared case-insensitively and with collapsed spaces.
_DACH = ("Deutschland/Osterreich/Switzerland - Gemeinsam", "Deutschland/Osterreich/Switzerland - Sports/Film")
_CZSK = ("Ceska/Slovensko - Rozdeleny", "Ceska/Slovensko - Sportove/Filmy")
TARI_GOLF = ("BH", "AE", "SA", "QA", "KW", "OM")
SURSA_GOLF = "HD Satelit - 7.0W / 26.0E (EPGShare01 AE1)"
URL_GOLF = "https://epgshare01.online/epgshare01/epg_ripper_AE1.xml.gz"
HARTA_GOLF = "hds-golf.channels.xml"
SURSE_TARII = {
	"DE": ("Deutschland - Basis",) + _DACH,
	"AT": ("Osterreich - Basis",) + _DACH,
	"CH": ("Switzerland - Basis",) + _DACH,
	"LI": ("Switzerland - Basis",) + _DACH,
	"CZ": ("Ceska - Bazicky",) + _CZSK,
	"SK": ("Slovensko - Bazicky",) + _CZSK,
	"HU": ("Hungary - Magyar EPG (EPGShare01)",),
	"PL": (POLSKA,),
	"RO": ("Romania - Baza", "Romania - Sport/Film"),
	"MD": ("Romania - Baza", "Romania - Sport/Film"),
	"NL": ("Nederland - Basis", "Vlaanderen/Nederland - Gemeenschappelijk", "Nederland - Sport/Movies"),
	"BE": ("Vlaanderen - Basis", "Vlaanderen/Nederland - Gemeenschappelijk", "Wallonie - Telesat Base",
		"France/Wallonie - Commun"),
	"FR": ("France - TNT", "France/Wallonie - Commun", "France - Mixte", "France - Sport/Cinema"),
	"MC": ("France - TNT", "France/Wallonie - Commun", "France - Mixte", "France - Sport/Cinema"),
	"BG": ("Bulgaria",),
	"DK": ("Danmark - ",),
	"NO": ("Norge - ",),
	"SE": ("Sverige - ",),
	"FI": ("Suomi - ",),
	"GR": ("Ellada - ",),
	"CY": ("Ellada - ",),
	"IT": ("Italia - ",),
	"SM": ("Italia - ",),
	"VA": ("Italia - ",),
	"PT": ("Portugal",),
	"HR": ("Hrvatska - ",),
	"BA": ("Hrvatska - ",),
	"RS": ("Srbija/Crna Gora - ",),
	"ME": ("Srbija/Crna Gora - ",),
	"SI": ("Slovenija - ",),
	"GB": ("UK/Ireland - ",),
	"IE": ("UK/Ireland - ",),
	"ES": ("Koala 7 dias",),
	"TR": ("Open-EPG - Turkey",),
	**dict.fromkeys(TARI_GOLF, (SURSA_GOLF,)),
}

NUME_TARA = {
	"DE": N_("Germania"), "AT": N_("Austria"), "CH": N_("Elveția"), "LI": N_("Liechtenstein"),
	"CZ": N_("Cehia"), "SK": N_("Slovacia"), "PL": N_("Polonia"), "RO": N_("România"), "MD": N_("Republica Moldova"),
	"NL": N_("Olanda"), "BE": N_("Belgia"), "FR": N_("Franța"), "MC": N_("Monaco"), "BG": N_("Bulgaria"),
	"DK": N_("Danemarca"), "NO": N_("Norvegia"), "SE": N_("Suedia"), "FI": N_("Finlanda"), "GR": N_("Grecia"),
	"CY": N_("Cipru"), "IT": N_("Italia"), "SM": N_("San Marino"), "VA": N_("Vatican"), "PT": N_("Portugalia"),
	"HR": N_("Croația"), "BA": N_("Bosnia și Herțegovina"), "RS": N_("Serbia"), "ME": N_("Muntenegru"),
	"SI": N_("Slovenia"), "GB": N_("Marea Britanie"), "IE": N_("Irlanda"), "ES": N_("Spania"), "TR": N_("Turcia"),
	"HU": N_("Ungaria"), "UA": N_("Ucraina"), "RU": N_("Rusia"), "EE": N_("Estonia"), "LT": N_("Lituania"),
	"LV": N_("Letonia"), "LU": N_("Luxemburg"), "BY": N_("Belarus"), "KZ": N_("Kazahstan"),
	"BH": N_("Bahrain"), "AE": N_("Emiratele Arabe Unite"), "SA": N_("Arabia Saudită"),
	"QA": N_("Qatar"), "KW": N_("Kuweit"), "OM": N_("Oman"),
}

# Satellite source files (not per country) -> their countries. russian.sources.xml (category "Russian XMLTV",
# runigma): Russian and Ukrainian channels on each satellite, from 4.0W (AMOS) to 96.5E (Express-AM33).
SURSE_SATELIT = {"russian.sources.xml": ("RU", "UA", "BY", "KZ")}

# How far source position can be from tuner satellite, in tenths of a degree: sources write Thor 1.0W, Sirius
# 4.9E, ABS 74.9E, satellite list 0.8W, 4.8E, 75.0E, while C-band sits one tenth further (96.5E = 966). Below 5:
# Astra 31.5E must not pick Turksat 31.0E, and Belintersat 51.5E must not pick 52.0E.
TOLERANTA_POZITIE = 3

_POZ_DESCRIERE = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d)?)\s*°?\s*([EW])(?![A-Za-z0-9])")
_POZ_ADRESA = re.compile(r"channels-(?:[a-z]+-)?(\d{3,4})([ew])\.xml", re.I)

# menu language -> country, where second part of code is not country (sr_YU, en_EN, fy_x-FY)
_TARA_LIMBII = {"YU": "RS", "EN": "", "X-FY": "NL"}

TEXT_FARA_SURSA = N_("Pentru %s nu avem încă o sursă liberă de ghid din internet. Poți alege altă țară.")
TEXT_NECUNOSCUTA = N_("Nu știu încă în ce țară ești. Alege țara ta.")
TEXT_NESIGURA = N_("Alege țara ghidului: %s sau %s.")
TEXT_FARA_SATELIT = N_("Pe sateliții de la tunerele tale nu avem încă surse de ghid din internet pentru %s.")
# EPG1 (0.8.0): imported guide location is calculated based on receiver memory (lib/dvb/hdsepgloc.h); when full,
# user learns how many didn't fit and what can be done (eEPGCache.getExternRefused, current or last import count)
TEXT_PLIN = N_("Ghidul TV s-a umplut la ultimul import: %d emisiuni nu au mai încăput. Alege mai puține surse în EPG Import.")


def numeTara(cod):
	n = NUME_TARA.get((cod or "").upper())
	return _t(n) if n else (cod or "").upper()


def _strans(text):
	return " ".join((text or "").split()).lower()


# ---------------------------------------------------------------- sources (no effects)

def adresaLocala(url):
	return bool(re.match(r"^https?://(?:127\.0\.0\.1|localhost|\[::1\])(?::[0-9]+)?/", url, re.I))


def _exportLocal(sursa, cale, fisiere):
	"""Recognize loopback exporters and plugins that write paired channel maps."""
	if sursa.get("type", "gen_xmltv") != "gen_xmltv":
		return False
	url = (sursa.findtext("url") or "").strip()
	if not url:
		return False
	if adresaLocala(url) and all(adresaLocala((u.text or "").strip()) for u in sursa.findall("url")[1:]):
		return True
	nume = os.path.basename(cale)
	pereche = nume[:-len(".sources.xml")] + ".channels.xml"
	if nume.startswith("hds-completari-") or pereche not in fisiere:
		return False
	canale = sursa.get("channels") or nume.split(".", 1)[0] + ".channels.xml"
	fisier = os.path.join(os.path.dirname(cale), pereche)
	return canale in (pereche, fisier) and os.path.isfile(fisier)


def _surseLocale(surse):
	"""Only unambiguous labels can be selected by the importer."""
	locale = {}
	for s in surse:
		nume = s["descriere"]
		locale[nume] = nume not in locale and s.get("locala", False)
	return [n for n in locale if locale[n]]


def citesteSurse(dosar=None):
	"""/etc/epgimport/*.sources.xml -> [{"descriere", "categorie", "fisier"}], in file order and from file.
	"descriere" is exact text (how EPG Import puts it in choice); sources without description are skipped (EPG
	Import gives them a random URL name)."""
	dosar = dosar or DOSAR_SURSE
	try:
		continut = set(os.listdir(dosar))
		fisiere = sorted(f for f in continut if f.endswith(".sources.xml"))
	except OSError:
		return []
	surse, documente, aliasuri = [], [], {}
	for f in fisiere:
		cale = os.path.join(dosar, f)
		try:
			if os.path.getsize(cale) > MARIME_MAX_SURSE:
				continue
			radacina = ET.parse(cale).getroot()
		except (OSError, ET.ParseError):
			continue
		documente.append((f, cale, radacina))
		for element in radacina.iter("channel"):
			if element.get("name"):
				aliasuri.setdefault(element.get("name"), []).append((radacina, element))
	for f, cale, radacina in documente:
		for cat in [radacina] + list(radacina.iter("sourcecat")):
			nume_cat = cat.get("sourcecatname", "")
			copii = cat.findall("source") if cat is radacina else cat.iter("source")
			for s in copii:
				d = s.findtext("description")
				if d and d.strip():
					sursa = {"descriere": d, "categorie": nume_cat, "fisier": f,
						"channels": s.get("channels", ""), "format": s.get("format", "xml"),
						"identitate": _identitateSursa(s, cale, radacina, aliasuri)}
					if _exportLocal(s, cale, continut):
						sursa["locala"] = True
					if _polskaVeche(sursa) and sursa["identitate"]:
						harta = sursa["channels"]
						if harta in aliasuri and s.attrib == {"type": "gen_xmltv", "channels": harta}:
							sursa["azman_standard"] = (_oglinziAzman(s, _AZMAN[d])
								and _oglinziAzman(aliasuri[harta][0][1], harta))
					surse.append(sursa)
	return surse


def _identitateSursa(sursa, cale, radacina, aliasuri):
	"""Content identity, independent of label, category and mirror order."""
	urluri = sorted(set((u.text or "").strip() for u in sursa.findall("url") if (u.text or "").strip()))
	if not urluri:
		return ""
	channels = sursa.get("channels") or os.path.basename(cale).split(".", 1)[0] + ".channels.xml"
	definitii = aliasuri.get(channels, [])
	if definitii:
		# External aliases, duplicates or source-defined ones depend on importer order/cache.
		if len(definitii) != 1 or definitii[0][0] is not radacina:
			return ""
		definitie = definitii[0][1]
		ordine = list(radacina.iter())
		if ordine.index(definitie) > ordine.index(sursa):
			return ""
		legatura = [channels, sorted(set((u.text or "").strip() for u in definitie.findall("url")))]
	else:
		legatura = channels if "://" in channels else _caleCanale(os.path.dirname(cale), channels)
	return _amprentaSursa(sursa.get("type", "gen_xmltv"), sursa.get("format", "xml"), urluri, legatura)


def _caleCanale(dosar, channels):
	return os.path.normpath(os.path.join(dosar, channels))


def _amprentaSursa(tip, format_sursa, urluri, legatura):
	date = [tip, format_sursa, urluri, legatura]
	return hashlib.sha256(json.dumps(date, ensure_ascii=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def pozitieSursa(descriere, channels=""):
	"""orbital position of a satellite source, like in NimManager (0..3599, west 3600 - x): last position in description
	("Astra 2E/2F/2G 28.2E" = 282, "AMOS 4.0W" = 3560, "Express 80.0°E" = 800); otherwise from channels-360E.xml.gz
	address (only 3-4 digits, in tenths: "4W" and "49E" from same list don't reliably tell tenths). None for a
	source without satellite ("IPTV")."""
	gasite = _POZ_DESCRIERE.findall(descriere or "")
	if gasite:
		zecimi, parte = int(round(float(gasite[-1][0]) * 10)), gasite[-1][1]
	else:
		m = _POZ_ADRESA.search(channels or "")
		if not m:
			return None
		zecimi, parte = int(m.group(1)), m.group(2).upper()
	if zecimi > 1800:
		return None
	return (3600 - zecimi) % 3600 if parte == "W" else zecimi


def textPozitie(poz):
	"""282 -> "28.2E", 3560 -> "4.0W" """
	poz = int(poz) % 3600
	if poz > 1800:
		return "%d.%dW" % divmod(3600 - poz, 10)
	return "%d.%dE" % divmod(poz, 10)


def _distanta(a, b):
	d = abs(int(a) - int(b)) % 3600
	return min(d, 3600 - d)


def fisiereSatelit(tara):
	"""country satellite source files (empty for countries with country sources)"""
	tara = (tara or "").upper()
	return tuple(f for f, tari in sorted(SURSE_SATELIT.items()) if tara in tari)


def peSatelit(tara):
	return bool(fisiereSatelit(tara))


def areSursa(tara):
	"""country has sources in epgimport-sources: per country (SURSE_TARII) or per satellite (SURSE_SATELIT)"""
	return (tara or "").upper() in SURSE_TARII or peSatelit(tara)


def sursePentru(tara, surse, pozitii=None):
	"""exact descriptions of country sources, without duplicates, in file order; [] for a country without source. For
	countries with satellite sources: only sources of satellites from `pozitii` (tuner satellites, pozitiiTunere)."""
	fisiere = fisiereSatelit(tara)
	alese = []
	if fisiere:
		for s in surse:
			d = s["descriere"]
			if s.get("fisier") not in fisiere or d in alese:
				continue
			p = pozitieSursa(d, s.get("channels", ""))
			if p is not None and any(_distanta(p, q) <= TOLERANTA_POZITIE for q in pozitii or ()):
				alese.append(d)
		return alese
	if (tara or "").upper() == "PL":
		# Raw package inventories can still be inspected before the local source exists.
		if any(s["descriere"] == POLSKA for s in surse):
			return [POLSKA]
		return list(dict.fromkeys(s["descriere"] for s in surse if _polskaVeche(s)))
	inceputuri = [_strans(p) for p in SURSE_TARII.get((tara or "").upper(), ())]
	for s in surse:
		d = s["descriere"]
		if d not in alese and any(_strans(d).startswith(p) for p in inceputuri):
			alese.append(d)
	return alese


def _areSurseSatelit(tara, surse):
	fisiere = fisiereSatelit(tara)
	return any(s.get("fisier") in fisiere and pozitieSursa(s["descriere"], s.get("channels", "")) is not None
		for s in surse)


def tariCuSursa(surse=None):
	"""codes of countries that have sources (in installed list, if given), in name order. Countries with satellite
	sources appear when their file is installed, regardless of tuner satellites (message says if none
	matches)."""
	# Normalize the installed catalogue once for the TV and web country pickers.
	# The Gulf source is local and can be created on demand with any catalogue.
	descrieri = [_strans(s["descriere"]) for s in surse or ()]
	def disponibila(cod):
		if surse is None or cod in TARI_GOLF:
			return True
		prefixe = tuple(_strans(p) for p in SURSE_TARII[cod])
		return any(d.startswith(prefixe) for d in descrieri)

	coduri = [c for c in SURSE_TARII if disponibila(c)]
	for tari in SURSE_SATELIT.values():
		coduri += [c for c in tari if c not in coduri and (surse is None or _areSurseSatelit(c, surse))]
	return sorted(coduri, key=lambda c: _strans(numeTara(c)))


def pozitiiDinTunere(tunere, cu_canale=()):
	"""tuners: [(tuner satellite positions, motor)] -> positions to consider. For motor, NimManager gives all
	satellites; there only positions where user has channels (cu_canale, from lamedb), within tolerance."""
	rez = set()
	for pozitii, motor in tunere:
		for p in pozitii:
			p = int(p)
			if p < 0 or p >= 3600:
				continue
			if not motor or any(_distanta(p, q) <= TOLERANTA_POZITIE for q in cu_canale):
				rez.add(p)
	return rez


# ---------------------------------------------------------------- EPG Import selection

def _containerAlegere(cale):
	try:
		with open(cale, "rb") as f:
			raw = f.read()
	except FileNotFoundError:
		return {}, None
	d = pickle.loads(raw)
	if not isinstance(d, dict):
		raise ValueError("epgimport.conf: container invalid")
	return d, raw


def _descrieri(d):
	s = d.get("sources")
	return list(dict.fromkeys(x for x in s if isinstance(x, str))) if isinstance(s, (list, tuple, set)) else []


def _registru(d, cale):
	r = d.get(_CHEIE_IDENTITATI)
	if not isinstance(r, dict):
		try:
			with open(cale + _SUFIX_IDENTITATI, "rb") as f:
				r = pickle.load(f)
		except (OSError, ValueError, EOFError, pickle.PickleError):
			return {}
	if not isinstance(r, dict) or r.get("versiune") != 1:
		return {}
	if not isinstance(r.get("alese"), list) or not isinstance(r.get("publicate"), list):
		return {}
	if any(not isinstance(x, dict) or not isinstance(x.get("id"), str) or not isinstance(x.get("descriere"), str)
		for x in r["alese"]) or any(not isinstance(x, str) for x in r["publicate"]):
		return {}
	return r


def _reconciliaza(d, cale, surse, explicite=None, adauga=(), adaugate=()):
	"""Only publish unambiguous labels and remember temporarily unavailable sources."""
	raw = _descrieri(d) if explicite is None else list(dict.fromkeys(explicite))
	r = _registru(d, cale) if explicite is None else {}
	dupa_id, dupa_nume = {}, {}
	for s in surse:
		i, nume = s.get("identitate"), s["descriere"]
		if i:
			dupa_id.setdefault(i, set()).add(nume)
		dupa_nume.setdefault(nume, set()).add(i)
	publicate = r.get("publicate", [])
	extern = raw != publicate or bool(r) and _CHEIE_IDENTITATI not in d
	vechi = r.get("alese", [])
	alese = {x["id"]: dict(x) for x in vechi if not extern or x["descriere"] in raw}
	legate = {x["descriere"] for x in vechi}
	libere = []
	if adauga:
		raw = list(dict.fromkeys(raw + list(adauga)))
	# Detect external edits before extending the list. An automatic addition
	# must not look like the user unchecked all temporarily missing sources.
	raw.extend(adaugate)
	for nume in raw:
		if nume in legate:
			continue
		ids = dupa_nume.get(nume, set())
		if not ids and explicite is None and nume == "HD Satelit - IPTV guidatv.uno (4 TV)":
			# The original local generator shipped these exact paths before the registry existed.
			# Recover only its unique identity, never infer a match from a channel count.
			baza = "/etc/epgimport/as516-guidatv"
			i = _amprentaSursa("gen_xmltv", "xml", [baza + ".xml"], _caleCanale(DOSAR_SURSE, baza + ".channels.xml"))
			etichete = dupa_id.get(i, set())
			if len(etichete) == 1 and dupa_nume[next(iter(etichete))] == {i}:
				ids = {i}
		if len(ids) == 1 and "" not in ids:
			i = next(iter(ids))
			alese[i] = {"id": i, "descriere": nume}
		else:
			libere.append(nume)
	rez = []
	for i, x in alese.items():
		nume = dupa_id.get(i, set())
		# An identity with two distinct labels is still ambiguous for historical choice.
		if len(nume) == 1:
			n = next(iter(nume))
			if dupa_nume[n] <= set(alese):
				x["descriere"] = n
				rez.append(n)
	rez = list(dict.fromkeys(rez + libere))
	nou = dict(d)
	nou["sources"] = rez
	nou[_CHEIE_IDENTITATI] = {"versiune": 1, "alese": list(alese.values()), "publicate": rez}
	return nou


def _scrieAtomic(cale, date, verifica=None):
	fd, tmp = tempfile.mkstemp(prefix=os.path.basename(cale) + ".hds-", dir=os.path.dirname(os.path.abspath(cale)))
	try:
		with os.fdopen(fd, "wb") as f:
			pickle.dump(date, f, pickle.HIGHEST_PROTOCOL)
			f.flush()
			os.fsync(f.fileno())
		if verifica is not None:
			verifica()
		os.replace(tmp, cale)
	finally:
		if os.path.exists(tmp):
			os.unlink(tmp)


def _salveazaAlegerea(cale, vechi, raw, nou):
	def incaActual():
		if _containerAlegere(cale)[1] != raw:
			raise OSError("epgimport.conf: alegere schimbata intre timp")

	if nou != vechi:
		# Do not overwrite external save made during XML reading.
		incaActual()
		copie = cale + SUFIX_COPIE
		if raw is not None and not os.path.exists(copie):
			with open(copie, "xb") as f:
				f.write(raw)
				f.flush()
				os.fsync(f.fileno())
		_scrieAtomic(cale, nou, incaActual)
	# Plugin can rewrite only sources. Own copy preserves identities.
	try:
		with open(cale + _SUFIX_IDENTITATI, "rb") as f:
			identic = pickle.load(f) == nou[_CHEIE_IDENTITATI]
	except (OSError, ValueError, EOFError, pickle.PickleError):
		identic = False
	if not identic:
		_scrieAtomic(cale + _SUFIX_IDENTITATI, nou[_CHEIE_IDENTITATI])


def citesteAlegerea(cale=None, *, dupa_salvare=False):
	cale = cale or FISIER_ALEGERE
	with _LACAT_ALEGERE:
		try:
			d, raw = _containerAlegere(cale)
			if raw is None:
				return []
			if cale.endswith(SUFIX_COPIE):
				return _descrieri(d)
			# An explicit save may select a replacement with a previously used label.
			nou = _reconciliaza(d, cale, citesteSurse(), explicite=_descrieri(d) if dupa_salvare else None)
			_salveazaAlegerea(cale, d, raw, nou)
			return _descrieri(nou)
		except Exception as e:
			print("[HdsGhidInternet] reconcilierea alegerii: %s" % type(e).__name__)
			try:
				return _descrieri(_containerAlegere(cale)[0])
			except Exception:
				return []


def _oglinziAzman(element, fisier):
	# All four stock mirrors are either missing the file or serving October 2026 listings.
	urluri = {(u.text or "").strip() for u in element.findall("url")}
	return bool(urluri) and urluri <= {"http://%s/%s" % (gazda, fisier) for gazda in (
		"www.topolowa4.pl", "www.xmltvepg.nl", "rytecepg.wanwizard.eu", "epg.vuplus-community.net")}


def _polskaVeche(s):
	return (s.get("fisier") == "polandAzman.sources.xml" and s.get("channels") == "azman.channels.xml.xz"
		and s["descriere"] in _AZMAN)


def _sursaPolska():
	from Components.HdsGhidCompletari import scrieSursa
	baza = os.path.join(DOSAR_SURSE, "hds-completari-polska")
	scrieSursa(baza + ".sources.xml", baza + ".channels.xml", POLSKA, URL_POLSKA)


def _inlocuiriPolska(alese, surse):
	vechi = {s["descriere"] for s in surse if s.get("azman_standard") and s["descriere"] in alese}
	vechi.difference_update(s["descriere"] for s in surse if not s.get("azman_standard"))
	if vechi:
		if any(s["descriere"] == POLSKA and s["fisier"] != "hds-completari-polska.sources.xml" for s in surse):
			return set(), surse
		try:
			_sursaPolska()
		except OSError as e:
			print("[HdsGhidInternet] Polska: %s" % type(e).__name__)
			return set(), surse
		surse = citesteSurse()
	elif POLSKA not in alese:
		return set(), surse
	if [s["fisier"] for s in surse if s["descriere"] == POLSKA] != ["hds-completari-polska.sources.xml"]:
		return set(), surse
	# The full map already covers the old local Eleven supplement.
	eleven = "HD Satelit - Eleven Polska"
	if eleven in alese and [s["fisier"] for s in surse if s["descriere"] == eleven] == ["hds-completari-eleven.sources.xml"]:
		vechi.add(eleven)
	return vechi, surse


def _migrarePolska(nou, surse):
	"""Replace unambiguous stock selections and keep unrelated and dormant identities."""
	alese = nou["sources"]
	vechi, surse = _inlocuiriPolska(alese, surse)
	if not vechi:
		return nou
	nou["sources"] = list(dict.fromkeys(POLSKA if n in vechi else n for n in alese))
	r = nou[_CHEIE_IDENTITATI]
	r["alese"] = [x for x in r["alese"] if x["descriere"] not in vechi]
	r["publicate"] = nou["sources"]
	return _reconciliaza(nou, FISIER_ALEGERE, surse)


def _sursaDvb(sursa):
	"""Rytec uses the same map for DVB countries and for the IPTV list."""
	d = sursa["descriere"]
	nume = _strans(d)
	if re.search(r"\biptv\b", nume):
		return False
	if pozitieSursa(d, sursa.get("channels", "")) is not None:
		return True
	if re.search(r"\b(?:dvb[- ]?s2?|sat)\b", nume):
		return True
	if sursa.get("fisier", "").lower() in ("rytec.sources.xml", "hds-completari-eleven.sources.xml"):
		return True
	# The stock azman Polska sources left SURSE_TARII with FAJ1612K; they still guide satellite channels.
	if sursa.get("fisier") and _polskaVeche(sursa):
		return True
	return any(nume.startswith(_strans(p)) for grup in SURSE_TARII.values() for p in grup)


def _permiteDvb(surse, alese):
	"""Corrects the filter left over from an IPTV selection before the import screenshot."""
	try:
		filtru = _config().plugins.epgimport.import_onlyiptv
	except (ImportError, AttributeError):
		# The plugin may not yet be active on first selection.
		return
	if not filtru.value:
		return
	bifate = set(alese)
	# The Polska migration can select the local source after the list was read; absent sources stay ignored.
	if POLSKA in bifate and all(s["descriere"] != POLSKA for s in surse):
		surse = list(surse) + [{"descriere": POLSKA}]
	if any(s["descriere"] in bifate and _sursaDvb(s) for s in surse):
		from Components.config import configfile
		filtru.value = False
		filtru.save()
		configfile.save()


def pregatesteImport():
	"""Strict barrier for import: write error does not allow using old label."""
	with _LACAT_ALEGERE:
		d, raw = _containerAlegere(FISIER_ALEGERE)
		if raw is None:
			return []
		surse = citesteSurse()
		nou = _migrarePolska(_reconciliaza(d, FISIER_ALEGERE, surse), surse)
		_salveazaAlegerea(FISIER_ALEGERE, d, raw, nou)
		alese = _descrieri(nou)
		_permiteDvb(surse, alese)
		return alese


def scrieAlegerea(descrieri, cale=None):
	"""writes EPG Import choice (same format as EPGConfig.storeUserSettings), via temp file and move; first
	time keeps previous choice in <cale>.inainte-hds"""
	cale = cale or FISIER_ALEGERE
	with _LACAT_ALEGERE:
		d, raw = _containerAlegere(cale)
		surse = citesteSurse()
		nou = _reconciliaza(d, cale, surse, explicite=list(descrieri))
		_salveazaAlegerea(cale, d, raw, nou)
		if os.path.abspath(cale) == os.path.abspath(FISIER_ALEGERE):
			_permiteDvb(surse, _descrieri(nou))


def _cheieCanal(ref):
	"""Use the service identifiers, never the stream URL or the display name."""
	try:
		fields = ref.split(":", 7)
		kind = int(fields[0])
		if kind not in (1, 4097, 5001, 5002, 8193):
			return ""
		sid, tsid, onid, namespace = (int(x, 16) for x in fields[3:7])
		if not sid or not (tsid or onid):
			return ""
		return "%s:%X:%X:%X:%X" % ("dvb" if kind == 1 else "ip", sid, tsid, onid, namespace)
	except (AttributeError, ValueError, TypeError):
		return ""


def _catalogCanal(surse):
	# Ambiguous labels cannot be selected by the importer. Whole database files bypass XMLTV.
	labels, ids = {}, {}
	for source in surse:
		name, ident = source["descriere"], source.get("identitate")
		labels.setdefault(name, set()).add(ident)
		ids.setdefault(ident, set()).add(name)
	return {s["identitate"]: s["descriere"] for s in surse if s.get("identitate")
		and s.get("format", "xml") == "xml" and len(labels[s["descriere"]]) == len(ids[s["identitate"]]) == 1}


def _alegeriCanale():
	try:
		return _containerAlegere(FISIER_ALEGERE + ".hds-canale")[0]
	except (OSError, ValueError, EOFError, pickle.PickleError):
		return {}


def _surseCanale(surse=None):
	saved = _alegeriCanale()
	if not saved:
		return {}
	catalog = _catalogCanal(citesteSurse() if surse is None else surse)
	return {key: catalog[i] for key, i in saved.items() if isinstance(i, str) and i in catalog}


def sursaCanal(session, surse=None):
	try:
		nav = getattr(session, "nav", None)
		ref = nav.getCurrentlyPlayingServiceReference() if nav else None
		key = _cheieCanal(ref.toString()) if ref else ""
		if not key:
			return {}
		service = nav.getCurrentService()
		info = service.info() if service else None
		name = (info and info.getName()) or key
	except (AttributeError, RuntimeError, TypeError):
		# Playback may have stopped while the guide was open.
		return {}
	catalog = _catalogCanal(citesteSurse() if surse is None else surse)
	selected = _alegeriCanale().get(key)
	return {"cheie": key, "nume": name, "ales": selected if selected in catalog else "",
		"lista": [(_t("Automat"), "")] + sorted((name, i) for i, name in catalog.items())}


def alegeSursaCanal(session, key, ident):
	with _LACAT_ALEGERE:
		current = sursaCanal(session)
		if not current or key != current["cheie"] or ident not in {i for name, i in current["lista"]}:
			raise ValueError(_t("Canalul sau lista de surse s-a schimbat. Alege din nou."))
		saved = _alegeriCanale()
		if ident:
			saved[key] = ident
		else:
			saved.pop(key, None)
		_scrieAtomic(FISIER_ALEGERE + ".hds-canale", saved)


def _filtreazaCanale(rows, selected, name, general):
	# A single XMLTV event may be mapped to several services. Keep the shared map intact.
	allowed = {}
	def accept(ref):
		if ref not in allowed:
			allowed[ref] = selected.get(_cheieCanal(ref), name if general else None) == name
		return allowed[ref]
	for row in rows:
		if row is None:
			yield None
			continue
		refs, event = row
		if isinstance(refs, str):
			if accept(refs):
				yield row
		else:
			kept = [ref for ref in refs if accept(ref)]
			if kept:
				yield kept, event


def _adapteazaCanale(cfg, imp):
	# Only extend import runs. The global checklist must never acquire a channel-only source.
	enumerate_sources = getattr(cfg, "enumSources", None)
	iterator = getattr(imp, "createIterator", None)
	if not callable(enumerate_sources) or not callable(iterator):
		return

	def sources(path, filter=None, categories=False):
		if categories or filter is None or os.path.abspath(path) != os.path.abspath(DOSAR_SURSE):
			return enumerate_sources(path, filter, categories)
		selected = _surseCanale()
		if not selected:
			return enumerate_sources(path, filter, categories)
		general = set(filter)
		def run():
			for source in enumerate_sources(path, general.union(selected.values()), categories):
				source._hdsCanale = (selected, source.description, source.description in general)
				yield source
		return run()

	def events(*args, **kwargs):
		selection = getattr(imp.source, "_hdsCanale", None)
		rows = iterator(*args, **kwargs)
		return _filtreazaCanale(rows, *selection) if selection else rows

	cfg.enumSources, imp.createIterator = sources, events


def completeazaAlegerea(selectate, noi):
	"""Append automatic sources only if the selection still matches the worker snapshot."""
	with _LACAT_ALEGERE:
		cale = FISIER_ALEGERE
		d, raw = _containerAlegere(cale)
		if _descrieri(d) != selectate:
			return None
		nou = _reconciliaza(d, cale, citesteSurse(), adaugate=noi)
		_salveazaAlegerea(cale, d, raw, nou)
		return _descrieri(nou)


def adapteazaImportator(plugin):
	"""Image adapter for automated reads; plugin files remain intact."""
	from Components.HdsEpgImportLucru import instaleaza
	instaleaza(plugin)
	cfg = getattr(plugin, "EPGConfig", None)
	if cfg is None or getattr(cfg, "_hds_identitati", False):
		return cfg is not None
	citire = getattr(cfg, "loadUserSettings", None)
	scriere = getattr(cfg, "storeUserSettings", None)
	if not callable(citire) or not callable(scriere):
		return False
	try:
		if hasattr(plugin, "config") and _configureazaPornirea(plugin.config.plugins.epgimport, existent=True):
			from Components.config import configfile
			configfile.save()
	except Exception as e:
		print("[HdsGhidInternet] boot schedule: %s" % type(e).__name__)
	from functools import wraps

	def fisierPrincipal(args, kwargs):
		cale = args[0] if args else kwargs.get("filename", getattr(cfg, "SETTINGS_FILE", FISIER_ALEGERE))
		return os.path.abspath(cale) == os.path.abspath(FISIER_ALEGERE)

	@wraps(citire)
	def incarca(*args, **kwargs):
		with _LACAT_ALEGERE:
			if fisierPrincipal(args, kwargs):
				pregatesteImport()
			return citire(*args, **kwargs)

	@wraps(scriere)
	def salveaza(*args, **kwargs):
		with _LACAT_ALEGERE:
			rezultat = scriere(*args, **kwargs)
			if fisierPrincipal(args, kwargs):
				# Bind newly selected sources before the catalog can change on restart.
				citesteAlegerea(dupa_salvare=True)
			return rezultat

	_adapteazaCanale(cfg, getattr(plugin, "epgimport", None))
	cfg.loadUserSettings, cfg.storeUserSettings = incarca, salveaza
	enumera = getattr(cfg, "enumSources", None)
	if callable(enumera):
		@wraps(enumera)
		def surseImport(path, filter=None, categories=False):
			# One-shot imports bypass loadUserSettings. Leave the saved selection and catalogue alone.
			if (not categories and isinstance(filter, (list, tuple)) and any(n in filter for n in _AZMAN)
					and os.path.abspath(path) == os.path.abspath(DOSAR_SURSE)):
				with _LACAT_ALEGERE:
					vechi, _ = _inlocuiriPolska(filter, citesteSurse())
					if vechi:
						filter = list(dict.fromkeys(POLSKA if n in vechi else n for n in filter))
			return enumera(path, filter, categories)
		cfg.enumSources = surseImport
	cfg._hds_identitati = True
	return True


# ---------------------------------------------------------------- user country (no effects)

def zoneTari(cale=None, text=None):
	"""zone.tab -> {timezone: country}; {} if missing"""
	if text is None:
		try:
			with open(cale or FISIER_ZONE, "r", encoding="utf-8") as f:
				text = f.read(256 * 1024)
		except (IOError, OSError):
			return {}
	zone = {}
	for rand in text.splitlines():
		if not rand or rand.startswith("#"):
			continue
		c = rand.split("\t")
		if len(c) >= 3 and len(c[0]) == 2:
			zone[c[2].strip()] = c[0].upper()
	return zone


def fusDinNume(valoare, lista, legatura=""):
	"""config.timezone.val holds screen name (/etc/timezone.xml, Components/Timezones.py: [(name, timezone)]), not timezone:
	name -> timezone ("Europe/Vienna"). Fallback: symlink target (/etc/localtime (.../zoneinfo/Europe/Vienna)); otherwise
	value, when already a timezone."""
	for nume, fus in lista or ():
		if nume == valoare and fus:
			return fus
	if legatura and "/zoneinfo/" in legatura:
		return legatura.split("/zoneinfo/", 1)[1]
	return valoare or ""


def taraDinLimba(limba):
	"""de_DE -> DE, cs_CZ -> CZ, sr_YU -> RS; "" for English and non-country codes"""
	if not isinstance(limba, str) or "_" not in limba:
		return ""
	c = limba.split("_", 1)[1].upper()
	if c in _TARA_LIMBII:
		return _TARA_LIMBII[c]
	return c if len(c) == 2 and c.isalpha() else ""


def _limbaTarii(tara):
	try:
		from Components.HdsLimbaTara import limbaTarii
	except ImportError:
		try:
			from HdsLimbaTara import limbaTarii
		except ImportError:
			return ""
	return limbaTarii(tara)


def taraOmului(server="", fus="", limba="", zone=None):
	"""{"tara": secure code or "", "candidati": [codes], "sigur": bool}. server: country found on first boot
	(HdsLimbaTara); timezone: config.timezone.val; language: config.osd.language."""
	t_fus = (zone or {}).get(fus or "", "")
	t_limba = taraDinLimba(limba)
	principala = (server or "").upper() or t_fus or t_limba
	candidati = []
	for c in (principala, t_limba):
		if c and c not in candidati:
			candidati.append(c)
	sigur = bool(principala) and (not t_limba or t_limba == principala or _limbaTarii(principala) == limba)
	return {"tara": principala if sigur else "", "candidati": candidati, "sigur": sigur}


# ---------------------------------------------------------------- on receiver

_STARE = {"faza": "", "mesaj": "", "tara": "", "lucru": None}
_ASCULTATORI = []
_HU_IMPORT_PORNIT = False
_HU_TIMER = None


def _completeazaSurse(gata):
	try:
		from Components import HdsGhidCompletari
		import sys
		return HdsGhidCompletari.completeazaInFundal(sys.modules[__name__], gata)
	except Exception as e:
		print("[HdsGhidInternet] completarea surselor: %s" % type(e).__name__)
		gata(False)
		return False


def pornesteImportAles(session):
	"""A Hungarian source already chosen is imported after boot, without extra OK."""
	global _HU_TIMER
	if _HU_TIMER is not None:
		return
	from enigma import eTimer
	_HU_TIMER = eTimer()
	incercari = [0]

	def incearca():
		global _HU_IMPORT_PORNIT
		incercari[0] += 1
		try:
			italiene = sursePentru("IT", citesteSurse())
			if any(d in citesteAlegerea() for d in italiene):
				from Components import HdsGhidRegional
				HdsGhidRegional.start()
		except Exception:
			print("[HdsGhidInternet] regional_start_failed")
		if _HU_IMPORT_PORNIT:
			return
		_completeazaSurse(dupaCompletare)

	def dupaCompletare(completat):
		global _HU_IMPORT_PORNIT
		if _HU_IMPORT_PORNIT:
			return
		try:
			descrieri = sursePentru("HU", citesteSurse())
			if not completat and (not any(d in citesteAlegerea() for d in descrieri) or not instalat()):
				return
			activeazaPlugin(session)
			import importlib
			p = importlib.import_module(MODUL_PLUGIN)
			c = _config().plugins.epgimport
			# The boot check already handled this selection. Only newly added
			# sources need another pass after the delayed country check.
			if getattr(getattr(c, "hds_boot_policy", None), "value", "") == "auto":
				if not c.enabled.value or (not completat and getattr(p, "autoStartTimer", None) is not None):
					return
			if not c.enabled.value:
				from Components.config import configfile
				c.enabled.value = True
				c.enabled.save()
				_configureazaPornirea(c)
				configfile.save()
			timer = getattr(p, "autoStartTimer", None)
			if timer is None:
				p.autostart(0, session=session)
				timer = getattr(p, "autoStartTimer", None)
			if timer is None:
				raise RuntimeError("EPG Import nu este inca pregatit")
			timer.update()
			imp = getattr(p, "epgimport", None)
			if imp is None or not imp.isImportRunning():
				pregatesteImport()
				timer.runImport()
			_HU_IMPORT_PORNIT = True
			print("[HdsGhidInternet] sursa HU aleasa: import automat si programare zilnica")
		except Exception as e:
			print("[HdsGhidInternet] import automat HU: %r" % (e,))
			if incercari[0] < 5:
				_HU_TIMER.start(60000, True)

	_HU_TIMER.callback.append(incearca)
	_HU_TIMER.start(60000, True)

GATA = "gata"
EROARE = "eroare"
LUCREAZA = ("actualizez", "instalez", "aplic")


def asculta(functie):
	from Components import HdsEpgImportDiagnostic
	HdsEpgImportDiagnostic.asculta(functie)
	if functie not in _ASCULTATORI:
		_ASCULTATORI.append(functie)


def lasa(functie):
	from Components import HdsEpgImportDiagnostic
	HdsEpgImportDiagnostic.lasa(functie)
	if functie in _ASCULTATORI:
		_ASCULTATORI.remove(functie)


def _pune(faza, mesaj, tara=None):
	_STARE["faza"] = faza
	_STARE["mesaj"] = mesaj
	if tara is not None:
		_STARE["tara"] = tara
	print("[HdsGhidInternet] %s: %s" % (faza, mesaj))
	for f in list(_ASCULTATORI):
		try:
			f()
		except Exception as e:
			print("[HdsGhidInternet] ascultator: %r" % (e,))


def inLucru():
	return _STARE["faza"] in LUCREAZA


def instalat(dosar_plugin=None, dosar_surse=None):
	try:
		return os.path.isdir(dosar_plugin or DOSAR_PLUGIN) and any(
			f.endswith(".sources.xml") for f in os.listdir(dosar_surse or DOSAR_SURSE))
	except OSError:
		return False


def _config():
	from Components.config import config
	return config


def vpnPentruImport():
	try:
		return bool(_config().usage.hds_epg_vpn.value)
	except (AttributeError, ImportError):
		return False


def seteazaVpnImport(pornit):
	from Components.config import configfile
	element = _config().usage.hds_epg_vpn
	element.value = bool(pornit)
	element.save()
	configfile.save()


def taraAcum():
	"""taraOmului with receiver data"""
	server = ""
	try:
		from Components import HdsLimbaTara
		s = HdsLimbaTara.stare()
		if s.get("stare") == HdsLimbaTara.GATA:
			server = s.get("tara") or ""
	except Exception:
		pass
	c = _config()
	fus = limba = ""
	try:
		lista = []
		try:
			from Components.Timezones import timezones
			lista = list(timezones.timezones)
		except Exception:
			pass
		legatura = os.path.realpath("/etc/localtime") if os.path.exists("/etc/localtime") else ""
		fus = fusDinNume(c.timezone.val.value, lista, legatura)
	except Exception:
		pass
	try:
		limba = c.osd.language.value
	except Exception:
		pass
	return taraOmului(server, fus, limba, zoneTari())


def pozitiiTunere():
	"""satellite positions from satellite tuners (tuner configuration, NimManager.getSatListForNim); for motor only those
	with channels in lamedb. Fallback, when NimManager doesn't respond: saved tuner positions in settings and those with
	channels (Components/HdsSatelitiImagine, like satellite merging)."""
	try:
		from Components.NimManager import nimmanager
		tunere = []
		for slot in range(len(nimmanager.nim_slots)):
			if not nimmanager.nim_slots[slot].isCompatible("DVB-S"):
				continue
			pozitii = [x[0] for x in nimmanager.getSatListForNim(slot)]
			if pozitii:
				tunere.append((pozitii, bool(nimmanager.getRotorSatListForNim(slot))))
		cu_canale = ()
		if any(motor for _p, motor in tunere):
			from Components.HdsSatelitiImagine import pozitii_lamedb
			cu_canale = pozitii_lamedb()
		return pozitiiDinTunere(tunere, cu_canale)
	except Exception as e:
		print("[HdsGhidInternet] satelitii de la tunere: %r" % (e,))
	try:
		from Components.HdsSatelitiImagine import pozitii_lamedb, pozitii_setari
		return set(pozitii_setari()) | set(pozitii_lamedb())
	except Exception as e:
		print("[HdsGhidInternet] satelitii din settings: %r" % (e,))
		return set()


def _configureazaPornirea(ep, existent=False):
	"""Set boot recovery once, including schedules created before this default."""
	if not all(hasattr(ep, key) for key in ("runboot", "runboot_day", "runboot_restart", "deepstandby", "repeat_import")):
		return False
	if not hasattr(ep, "hds_boot_policy"):
		from Components.config import ConfigSelection
		ep.hds_boot_policy = ConfigSelection(choices=["", "auto", "custom"], default="")
	if ep.hds_boot_policy.value or not ep.enabled.value:
		return False
	if existent:
		# Do not scan XML files or rewrite the selection during plugin discovery.
		with _LACAT_ALEGERE:
			if not _descrieri(_containerAlegere(FISIER_ALEGERE)[0]):
				return False
	# Saving "never" removes the default key. Remember the decision separately
	# so a later opt-out survives a restart and a change of guide countries.
	implicit = (ep.runboot.value == 4 and ep.runboot.saved_value is None
		and ep.deepstandby.value == "skip" and not ep.repeat_import.value
		and not getattr(getattr(ep, "run_after_standby", None), "value", False)
		and not ep.runboot_restart.value and not ep.runboot_day.value)
	if implicit:
		for setting, value in ((ep.runboot, 1), (ep.runboot_restart, True), (ep.runboot_day, True)):
			setting.value = value
			setting.save()
	ep.hds_boot_policy.value = "auto" if implicit else "custom"
	ep.hds_boot_policy.save()
	return True


def _programare():
	"""(scheduled, "HH:MM", last import) from EPG Import settings, when plugin is loaded"""
	try:
		ep = _config().plugins.epgimport
		ora = "%02d:%02d" % tuple(ep.wakeup.value[:2])
		programat = bool(ep.enabled.value)
	except Exception:
		return False, "", ""
	ultimul = ""
	try:
		ultimul = _config().plugins.extra_epgimport.last_import.value
	except Exception:
		pass
	return programat, ora, ultimul


def emisiuniRefuzate():
	"""how many broadcasts didn't fit in guide during current or last import; 0 when everything fit or no cache"""
	try:
		from enigma import eEPGCache
		e = eEPGCache.getInstance()
		return max(0, int(e.getExternRefused())) if e is not None and hasattr(e, "getExternRefused") else 0
	except Exception:
		return 0


def textPlin(n):
	"""text for user when guide is full, "" when everything fit"""
	return _t(TEXT_PLIN) % n if n else ""


def progresImport():
	"""Read only the loaded importer. Never rescan XML or tuner settings on a tick."""
	import sys
	from Components import HdsEpgImportDiagnostic
	plugin = sys.modules.get(MODUL_PLUGIN)
	imp = getattr(plugin, "epgimport", None)
	rezultat = getattr(plugin, "lastImportResult", None)
	diagnostic = HdsEpgImportDiagnostic.text()
	activ = False
	mesaj = ""
	if imp is not None:
		try:
			activ = bool(imp.isImportRunning())
		except Exception:
			pass
		if activ:
			_STARE["anterior"] = rezultat
			sursa = getattr(getattr(imp, "source", None), "description", "")
			n = getattr(imp, "eventCount", None)
			mesaj = _t("Se pregătește importul...")
			if sursa and isinstance(n, int):
				mesaj = _t("Import în curs. Emisiuni: %d. Sursa: %s") % (n, " ".join(str(sursa).split()))
		elif "anterior" in _STARE and rezultat is _STARE["anterior"]:
			# A stopped job must not inherit the previous run's count.
			mesaj = _t("Importul s-a oprit fără rezultat.")
		elif isinstance(rezultat, (tuple, list)) and len(rezultat) == 2 and isinstance(rezultat[1], int):
			# The live counter is cleared after the completion callback.
			mesaj = (_t("Import încheiat cu erori. Emisiuni: %d.") if diagnostic else
				_t("Import încheiat. Emisiuni: %d.")) % rezultat[1]
	return {"import_activ": activ, "progres_import": mesaj, "diagnostic_import": diagnostic}


def stare():
	"""Full snapshot for the guide screen and the web page."""
	t = taraAcum()
	prezent = instalat()
	toate = citesteSurse()
	surse = toate if prezent else []
	bifate = citesteAlegerea()
	oferta = ""
	if any(not prezent or d not in bifate for d in _surseLocale(toate)):
		oferta = _t("Importă ghidul local") if prezent else _t("Instalează EPG Import și importă ghidul local")
	programat, ora, ultimul = _programare()
	tara = _STARE["tara"] or t["tara"]
	if surse and not any(s["descriere"] == POLSKA for s in surse):
		# Advertise the built-in source without writing files on a status request.
		surse.append({"descriere": POLSKA})
	lista = surse or None
	pe_satelit = peSatelit(tara)
	pozitii = pozitiiTunere() if pe_satelit else set()
	return {
		"multiple": multipleTari(), "countries": tariAlese(tara),
		"tara": tara, "nume": numeTara(tara) if tara else "", "sigur": t["sigur"] or bool(_STARE["tara"]),
		"candidati": [{"cod": c, "nume": numeTara(c), "are": areSursa(c)} for c in t["candidati"]],
		"tari": [{"cod": c, "nume": numeTara(c)} for c in tariCuSursa(lista)],
		"are_sursa": areSursa(tara),
		"pe_satelit": pe_satelit, "sateliti": [textPozitie(p) for p in sorted(pozitii, key=lambda x: x - 3600 if x > 1800 else x)],
		"instalat": prezent, "bifate": bifate, "pe_canale": bool(_surseCanale(surse)), "oferta_locala": oferta,
		"surse_tarii": sursePentru(tara, surse, pozitii) if tara else [],
		"programat": programat, "ora": ora, "ultimul": ultimul,
		"faza": _STARE["faza"], "mesaj": _STARE["mesaj"], "in_lucru": inLucru(),
		"refuzate": emisiuniRefuzate(),
		**progresImport(),
		"regionale": _stareRegionale(),
		"vpn_import": vpnPentruImport(), "diagnostic_vpn": _diagnosticVpn(),
	}


def _diagnosticVpn():
	from Components.HdsEpgImportVpn import text
	return text()


def _stareRegionale():
	try:
		from Components import HdsGhidRegional
		return HdsGhidRegional.status()
	except ImportError:
		return {}


def textStare(s=None):
	"""status on a few lines, for screen"""
	s = s or stare()
	r = []
	if s.get("oferta_locala"):
		r.append("INFO · " + s["oferta_locala"])
	if s.get("progres_import") and not s.get("in_lucru") and s.get("faza") != EROARE:
		r.append(s["progres_import"])
	if s.get("diagnostic_import"):
		r.append(s["diagnostic_import"])
	if s["tara"]:
		r.append(_t("Țara: %s") % s["nume"])
		if not s["are_sursa"]:
			r.append(_t(TEXT_FARA_SURSA) % s["nume"])
	elif len(s["candidati"]) > 1:
		r.append(_t(TEXT_NESIGURA) % (s["candidati"][0]["nume"], s["candidati"][1]["nume"]))
	else:
		r.append(_t(TEXT_NECUNOSCUTA))
	if s.get("pe_satelit"):
		r.append(_t("Sateliții de la tunere: %s") % (", ".join(s.get("sateliti") or ()) or _t("niciunul")))
		if s["instalat"] and not s["surse_tarii"]:
			r.append(_t(TEXT_FARA_SATELIT) % s["nume"])
	if s["surse_tarii"]:
		r.append(_t("Sursele: %s") % ", ".join(" ".join(d.split()) for d in s["surse_tarii"]))
	if s["programat"] and s["bifate"]:
		r.append(_t("Importul se face zilnic la %s.") % s["ora"])
	if s["ultimul"]:
		r.append(_t("Ultimul import: %s") % s["ultimul"])
	if s.get("refuzate"):
		r.append(textPlin(s["refuzate"]))
	for name, count in sorted(s.get("regionale", {}).items()):
		r.append((_t("%s: %d emisiuni din grila publicată.") % (name, count)) if count else
			(_t("%s: nu am putut citi acum ore complete pentru import. Ghidul existent se păstrează.") % name))
	if s["mesaj"] and (s.get("faza") != GATA or not s.get("progres_import")):
		r.append(s["mesaj"])
	r.append(_t('VPN înaintea importului: %s. MENU pentru alegere.') % _t('Da' if s.get('vpn_import') else 'Nu'))
	if s.get('diagnostic_vpn'):
		r.append(s['diagnostic_vpn'])
	return "\n".join(r)


def porneste(tara, session=None):
	"""One OK: installs (if missing), checks country sources, starts import and schedules it daily. None if
	started (result comes via listen/status), otherwise text for user."""
	tara = (tara or "").upper()
	if inLucru():
		return _t("Ghidul TV din internet se pregătește deja. Așteaptă puțin.")
	if not areSursa(tara):
		return _t(TEXT_FARA_SURSA) % numeTara(tara) if tara else _t(TEXT_NECUNOSCUTA)
	_STARE["tara"] = tara
	if instalat():
		_aplica(tara, session)
	else:
		_actualizeaza(tara, session)
	return None


def pornesteLocal(session=None):
	"""Import plugin sources on demand without replacing the country or its schedule."""
	if inLucru():
		return _t("The TV guide is already being prepared.")
	if instalat():
		return _aplicaLocal(session)
	if not _surseLocale(citesteSurse()):
		return _t("Nu mai există surse locale de ghid.")
	_actualizeaza(None, session)


def _aplicaLocal(session):
	text = _descarcaAlegerea(session, local=True)
	if not text:
		_pune(GATA, _t("Importul a început."))
	return text


def _adaugaLocale():
	try:
		with _LACAT_ALEGERE:
			surse = citesteSurse()
			locale = _surseLocale(surse)
			if not locale:
				return _t("Nu mai există surse locale de ghid.")
			d, raw = _containerAlegere(FISIER_ALEGERE)
			nou = _reconciliaza(d, FISIER_ALEGERE, surse, adauga=locale)
			_salveazaAlegerea(FISIER_ALEGERE, d, raw, nou)
	except Exception as e:
		return _t("Alegerea surselor nu s-a putut scrie: %s") % e


def _opkgOcupat():
	try:
		from Components.HdsActualizari import opkg_ocupat
		return bool(opkg_ocupat("/"))
	except Exception as e:
		print("[HdsGhidInternet] zavorul opkg: %r" % (e,))
		return False


def _actualizeaza(tara, session):
	if _opkgOcupat():
		_pune(EROARE, _t("Alt program instalează acum pachete. Încearcă din nou peste un minut."))
		return
	from Components.Ipkg import IpkgComponent
	ipkg = IpkgComponent()
	_STARE["lucru"] = ipkg
	_pune("actualizez", _t("Se citește lista pachetelor..."), tara)

	def gata(eveniment, parametru):
		if eveniment in (IpkgComponent.EVENT_DONE, IpkgComponent.EVENT_ERROR):
			ipkg.removeCallback(gata)
			# failed list (no internet) is visible on install, with opkg reason
			_instaleaza(tara, session)
	ipkg.addCallback(gata)
	ipkg.startCmd(IpkgComponent.CMD_UPDATE)


def planInstalare(argumente):
	"""opkg job plan (Components/HdsExtensiiLucru.Lucrare), like Components/HdsModuleLipsa.planModul"""
	titlu = "EPG Import"
	pachete = [PACHET_PLUGIN, PACHET_SURSE]
	return {"fel": "instaleaza", "titlu": titlu, "nume": titlu, "subtitlu": _t("Ghidul TV din internet"), "icoana": "altele",
		"randuri": [], "nota": "", "externe": [], "notaCuloare": "", "buton": N_("Instalează"), "argumente": argumente,
		"repornire": False, "pachete": pachete,
		"tinte": [{"nume": p, "titlu": p, "la": "", "de": "", "acces": False} for p in pachete], "automat": True}


def _instaleaza(tara, session):
	from Components import HdsExtensiiLucru as X
	from Components.Ipkg import opkgArguments
	argumente = opkgArguments("install", [PACHET_PLUGIN, PACHET_SURSE])
	if argumente is None:
		_pune(EROARE, _t("EPG Import nu se poate instala."))
		return
	l = X.Lucrare(planInstalare(argumente))
	_STARE["lucru"] = l
	_pune("instalez", _t("Se instalează EPG Import..."), tara)

	def ascultator(eveniment, *date):
		if eveniment != "gata":
			return
		l.lasa(ascultator)
		rez = getattr(l, "rezultat", None) or {}
		if not instalat():
			stare = rez.get("stare") or _t("Operațiunea nu a reușit.")
			# The Extensions hint tells to download the list again with the blue key; on this screen (TV and web)
			# blue is Countries and the list was just read again, so say what is missing instead.
			if stare == _t("Extensia nu se mai află în feed. Descarcă din nou lista (tasta albastră)."):
				stare = _t("EPG Import nu se află încă în feedul acestui receptor.")
			_pune(EROARE, _t("EPG Import nu s-a instalat: %s") % stare)
			return
		if tara is None:
			text = _aplicaLocal(session)
			if text:
				_pune(EROARE, text)
		else:
			_aplica(tara, session)
	l.asculta(ascultator)
	l.porneste()


def activeazaPlugin(session, plugins=None):
	"""EPG Import installed now enters lists without interface restart (session start of it, autoStartTimer)"""
	try:
		if plugins is None:
			from Components.PluginComponent import plugins
		cai = [c for c in getattr(plugins, "amanateToate", {}) if (c or "").rstrip("/").endswith("/Extensions/EPGImport")]
		if cai and hasattr(plugins, "activeazaAcum"):
			return plugins.activeazaAcum(cai, session)
	except Exception as e:
		print("[HdsGhidInternet] pornirea pluginului: %r" % (e,))
	return []


def multipleTari():
	try:
		return bool(_config().usage.hds_epg_multiple_countries.value)
	except (AttributeError, KeyError):
		return False


def tariAlese(tara):
	"""Single country until explicit activation of multiple selection."""
	try:
		u = _config().usage
		if multipleTari():
			return list(dict.fromkeys(([tara] if tara else []) + [x for x in u.hds_epg_countries.value.split(',') if areSursa(x)]))
	except (AttributeError, KeyError):
		pass
	return [tara] if tara else []


def seteazaTari(tari, multiplu):
	valori = list(dict.fromkeys(str(t).upper() for t in tari))
	if not valori or any(not areSursa(t) for t in valori):
		raise ValueError(_t("Choose countries from the list."))
	from Components.config import configfile
	u = _config().usage
	u.hds_epg_multiple_countries.value = bool(multiplu)
	u.hds_epg_countries.value = ','.join(valori)
	u.hds_epg_multiple_countries.save()
	u.hds_epg_countries.save()
	configfile.save()


def _lanseazaImport(plugin, timer, local=False):
	"""Some imports finish synchronously. An empty source list starts no job."""
	if not local:
		pregatesteImport()
	anterior = getattr(plugin, "lastImportResult", None)
	timer.runImport()
	if hasattr(plugin, "lastImportResult") and plugin.lastImportResult is anterior:
		_STARE["anterior"] = anterior
		imp = getattr(plugin, "epgimport", None)
		if imp is None or not imp.isImportRunning():
			return _t("Importul ghidului TV nu a pornit.")
	return None


def descarcaAcum(session=None):
	"""Imports existing choice without rewriting it and without changing scheduling."""
	if inLucru():
		return _t("The TV guide is already being prepared.")
	if not instalat() or not (citesteAlegerea() or _surseCanale()):
		return _t("Choose the guide countries and start the guide first.")
	return _descarcaAlegerea(session)


def _descarcaAlegerea(session, local=False):
	activeazaPlugin(session)
	try:
		import importlib
		p = importlib.import_module(MODUL_PLUGIN)
		if getattr(p, "epgimport", None) is not None and p.epgimport.isImportRunning():
			return _t("An import is already running.")
		timer = getattr(p, "autoStartTimer", None)
		if timer is None and session is not None:
			p.autostart(0, session=session)
			timer = getattr(p, "autoStartTimer", None)
		if timer is None:
			return _t("The guide importer is not ready yet.")
		if local:
			text = _adaugaLocale()
			if text:
				return text
		eroare = _lanseazaImport(p, timer, local)
		_pune(EROARE if eroare else GATA, eroare or "")
		return eroare
	except Exception as e:
		print("[HdsGhidInternet] import now: %r" % (e,))
		eroare = _t("Importul ghidului TV nu a pornit.")
		_pune(EROARE, eroare)
		return eroare


def _aplica(tara, session):
	_pune("aplic", _t("Se bifează sursele..."), tara)
	pe_satelit = peSatelit(tara)
	tari = tariAlese(tara)
	if any(t in TARI_GOLF for t in tari):
		from Components.HdsGhidCompletari import scrieSursa
		try:
			scrieSursa(os.path.join(DOSAR_SURSE, "hds-golf.sources.xml"), HARTA_GOLF, SURSA_GOLF, URL_GOLF)
		except OSError as e:
			_pune(EROARE, _t("Alegerea surselor nu s-a putut scrie: %s") % e)
			return
	surse = citesteSurse()
	pozitii = pozitiiTunere() if any(peSatelit(t) for t in tari) else None
	if "PL" in tari:
		try:
			_sursaPolska()
		except OSError as e:
			_pune(EROARE, _t("Alegerea surselor nu s-a putut scrie: %s") % e)
			return
		surse.append({"descriere": POLSKA})
	alese = list(dict.fromkeys(d for t in tari for d in sursePentru(t, surse, pozitii if peSatelit(t) else None)))
	if not alese:
		if pe_satelit:
			_pune(EROARE, _t(TEXT_FARA_SATELIT) % numeTara(tara))
		else:
			_pune(EROARE, _t("Lista surselor EPG Import nu are încă surse pentru %s.") % numeTara(tara))
		return
	try:
		if len(tari) > 1:
			alese = list(dict.fromkeys(citesteAlegerea() + alese))
		scrieAlegerea(alese)
	except OSError as e:
		_pune(EROARE, _t("Alegerea surselor nu s-a putut scrie: %s") % e)
		return
	# installed now, or earlier from Extensions without interface restart: deferred plugin starts now
	activeazaPlugin(session)
	_completeazaSurse(lambda _completat: _pornesteImportCompletat(tara, session))


def _pornesteImportCompletat(tara, session):
	"""On interface, after worker finished source files."""
	try:
		import importlib
		P = importlib.import_module(MODUL_PLUGIN)
		from Components.config import configfile
		ep = _config().plugins.epgimport
		ep.enabled.value = True
		ep.enabled.save()
		_configureazaPornirea(ep)
		configfile.save()
		if getattr(P, "autoStartTimer", None) is None and session is not None:
			P.autostart(0, session=session)
		temporizator = getattr(P, "autoStartTimer", None)
		if temporizator is None:
			_pune(EROARE, _t("Sursele sunt bifate; importul pornește după repornirea interfeței."))
			return
		temporizator.update()
		imp = getattr(P, "epgimport", None)
		eroare = None
		if imp is not None and imp.isImportRunning():
			text = _t("Importul era deja în lucru.")
		else:
			eroare = _lanseazaImport(P, temporizator)
			text = _t("Importul a început.")
	except Exception as e:
		print("[HdsGhidInternet] pornirea importului: %r" % (e,))
		_pune(EROARE, _t("Sursele sunt bifate, dar importul nu a pornit: %s") % e)
		return
	if eroare:
		_pune(EROARE, eroare)
	else:
		ora = _programare()[1]
		_pune(GATA, _t("Ghidul TV din internet pentru %s e pornit. %s Se repetă zilnic la %s.") % (numeTara(tara), text, ora))
	if "IT" in tariAlese(tara):
		try:
			from Components import HdsGhidRegional
			HdsGhidRegional.start()
		except Exception:
			print("[HdsGhidInternet] regional_start_failed")
