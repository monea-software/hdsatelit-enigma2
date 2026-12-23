# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsListeInternet.py: ready-made channel lists from known authors, chosen, downloaded, and installed from the
# receiver, without a screen. They use the "Channel lists from the internet" screen (Screens/HdsListeInternet.py, opened
# from Menu > Scan > Default channel lists) and the web page /lists-internet (HdsWebControl/liste_internet_web.py), so
# both see the same lists and perform the same installation.
#
# Authors (AUTHORS, one row each, so one can stop with a single row): each with their official public address,
# read directly by the receiver; no copy of the lists resides on our servers. Those in AUTHORS keep their lists as zip
# archives in a repository GitHub (file list via api.github.com, files from raw.githubusercontent.com) and provide
# them specifically for receiver list loaders. A third author (VHANNIBAL, with the list from his site which his official
# plugin reads) is read directly from the author. None of his lists are distributed with the image. Only verified
# HTTPS, no environment proxy and no redirects, only to HOSTS, with a timeout and limited size. When a list
# cannot be read (no internet, GitHub which requires a pause after many requests), the other authors remain; the
# read catalog is remembered for TINUT_MINTE_S seconds.
#
# List type (one satellite, two, more, motor) and positions are found from its name; date, also from the name (or from the author's
# list), without other requests. The receiver antenna (antena(), on thread enigma2) provides the chosen type at opening and the
# order: first lists with exactly the antenna's satellites, then those that include all of them, then the rest.
#
# Installation uses the image's channel import (Components/HdsImportSurse.py, same as "Import channels and settings"):
# the downloaded archive becomes a source like an archive sent from a computer, then the import lock (busy),
# preparation, automatic backup of current lists (hds-backup-setari-<date>, last five are kept), writing, restoring
# image bouquets, and reloading the list on thread enigma2 (incheie_importul). In addition to the import, the user's
# items remain: favorites (userbouquet.favourites.tv / .radio, when they have channels) and internet bouquets (only
# streams, do not depend on the channel list), with their row in the index (pastrate_in_pregatire).
#
# Restoring: in the folder of the backup made by the installation, a MARK is written (which list was installed and what new files
# it brought). "Restore" imports back the newest copy with a mark, deletes files brought by the list that were not in the
# copy, and removes the mark. A copy deleted in the meantime (five remain) means nothing to restore. Nothing is written
# except /etc/enigma2 (via import) and the download folder in /tmp, deleted at the end.
#
# Threads: catalog reading and installation run on their own thread (HdsImportSurse.Work); on thread
# enigma2 remain antena(), current settings text (for backup), and list reloading. The file imports nothing from
# enigma2 on load: PC tests use it directly.

import glob
import datetime
import hashlib
import html
import io
import json
import os
import re
import shutil
import ssl
import tempfile
import threading
import time
import zipfile

from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener
from Components.HdsListeText import decode_internet, repair_label

# ---------------------------------------------------------------- autorii

# (key, displayed name, list type, GitHub repository or list address)
VHANNIBAL = {"cheie": "vhannibal", "nume": "Vhannibal", "fel": "vhannibal", "lista": "https://www.vhannibal.net/", "baza": "https://www.vhannibal.net/",
	"pagini": ("hot_bird.php", "dual_feed.php", "motor.php", "quadri_trial.php")}
AUTORI = (
	{"cheie": "ciefp", "nume": "Ciefp", "fel": "github", "depozit": "ciefp/ciefpsettings-enigma2-zipped", "ramura": "master"},
	{"cheie": "morpheus883", "nume": "Morpheus883", "fel": "github", "depozit": "morpheus883/enigma2-zipped", "ramura": "master"},
	VHANNIBAL,
)
SATBASE = {"cheie": "satbase", "nume": "SatBase", "fel": "satbase",
	"lista": "https://satbase.hdsatelit.com/date/enigma2/catalog.json"}
GAZDE = ("api.github.com", "raw.githubusercontent.com", "satbase.hdsatelit.com") + (("www.vhannibal.net",) if VHANNIBAL in AUTORI else ())
API_GITHUB = "https://api.github.com/repos/%s/contents/?ref=%s"
RAW_GITHUB = "https://raw.githubusercontent.com/%s/%s/%s"
AGENT = "HDSatelit-Liste/1 (+https://www.hdsatelit.com)"

FELURI = ("toate", "unu", "doi", "multi", "motor")
DOSAR_DESCARCARI = "/tmp/hds-liste-internet"
CALE_ETC = "/etc/enigma2"
SEMN = "hds-liste-internet.json"
TERMEN_S = 25.0                       # a request
TERMEN_TOTAL_S = 90.0                 # o descarcare intreaga
MAX_CATALOG = 1024 * 1024             # an author's list
MAX_DESCARCARE = 16 * 1024 * 1024     # an archive (the largest ones are under 3 MB)
TINUT_MINTE_S = 30 * 60
PAUZA_S = 3 * 60                      # After a failed read, another one only if requested by the user (forced) or after a pause.
TOLERANTA = 6                         # Decimal degrees: one author's 19E is another's 19.2E.
MAX_LISTE = 200
OPTIUNE_AUTO = "hds-liste-actualizare.json"
INTERVAL_AUTO_S = 6 * 60 * 60

TIPAR_CIEFP = re.compile(r"^ciefp-E2-(?:(\d+)sat[A-Za-z]?-)?((?:[0-9.]+[EeWw]-?)+)-(\d{2})\.(\d{2})\.(\d{4})\.zip$")
TIPAR_MORPHEUS = re.compile(r"^E2_Morph883_([A-Za-z0-9.\-]+)_(\d{2})(\d{2})(\d{2})\.zip$")
TIPAR_POZ = re.compile(r"^([0-9]{1,3}(?:\.[0-9])?)([EeWw])$")
TIPAR_RAND_VH = re.compile(r'<td>\s*<a href="(autosetting/download\.php\?id=(\d{1,4})&(?:amp;)?action=download)">(.+?)</a>\s*</td>'
	r'\s*<td>\s*(\d{6})\s*</td>', re.S | re.I)
TIPAR_DATA_VH = re.compile(r'Aggiornato il (\d{2})/(\d{2})/(\d{2})', re.I)
TIPAR_LINK_VH = re.compile(r'<a\s+href="(download_setting\.php\?id=(\d{1,4})&(?:amp;)?action=download)"[^>]*>(.*?)</a>', re.S | re.I)
TIPAR_NUMAR_VH = re.compile(r"([0-9]{1,3}(?:[.,][0-9])?)\s*(?:°|&deg;|\xb0)?\s*([EW])?", re.I)
TIPAR_RAND_INDEX = re.compile(r'^#SERVICE:?\s+1:7:\d+:.*FROM BOUQUET\s+"([^"]+)"', re.I)


class _TiparBuchet(object):
	"""Bouquet filename rules: same as import (HdsImportSurse.TIPAR_BUCHET: letters with diacritics, spaces, and &
	allowed; paths and control characters not allowed), applied upon use."""

	def match(self, nume):
		return _I().TIPAR_BUCHET.match(nume)


TIPAR_BUCHET = _TiparBuchet()

FAVORITE =("userbouquet.favourites.tv", "userbouquet.favourites.radio")
INDEXURI = ("bouquets.tv", "bouquets.radio")
PREFIX_IMAGINE = "userbouquet.hds_"


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsListeInternet] %s" % text)


def _I():
	from Components import HdsImportSurse
	return HdsImportSurse


def _autor(cheie):
	for a in AUTORI + (VHANNIBAL, SATBASE):
		if a["cheie"] == cheie:
			return a
	raise KeyError(cheie)


def _satbase_config():
	from Components.config import config, ConfigYesNo
	if "hds_liste_satbase" not in config.usage.content.items:
		config.usage.hds_liste_satbase = ConfigYesNo(default=False)
	return config.usage.hds_liste_satbase


def satbase_pornit():
	try:
		return bool(_satbase_config().value)
	except (ImportError, AttributeError, KeyError):
		return False


def autori_activi():
	return AUTORI + ((SATBASE,) if satbase_pornit() else ())


def seteaza_satbase(pornit):
	if type(pornit) is not bool:
		raise ValueError("bool required")
	if _STARE["lucreaza"] or _STARE["citeste"]:
		return {"result": False, "message": _("Se lucrează la liste. Încearcă din nou după terminare.")}
	c = _satbase_config(); c.value = pornit; c.save()
	from Components.config import configfile
	configfile.save()
	_STARE["cand"] = _STARE["incercat"] = 0
	if not pornit:
		_STARE["liste"] = [l for l in _STARE["liste"] if l["autor"] != "satbase"]
		_STARE["erori"].pop("satbase", None)
	return {"result": True, "satbase": pornit}


# ---------------------------------------------------------------- texts (same on TV and web)

def text_fel(fel):
	return {
		"toate": _("Toate"),
		"unu": _("Un satelit"),
		"doi": _("Doi sateliți"),
		"multi": _("Mai mulți sateliți"),
		"motor": _("Motor"),
	}.get(fel, fel)


def text_autor(cheie):
	if not cheie:
		return _("Toți autorii")
	for a in autori_activi():
		if a["cheie"] == cheie:
			return a["nume"]
	return cheie


def text_intro():
	return _("Listele gata făcute de %s, după sateliții antenei tale. Lista de acum se păstrează și se pune la loc cu "
		"un buton.") % ", ".join(a["nume"] for a in autori_activi())


def text_instalata(semn):
	"""The index of the list installed during the last installation (from its copy mark), or ""."""
	i = (semn or {}).get("lista") or {}
	if not i:
		return ""
	return _("Instalată acum: %s (%s)") % ("%s: %s" % (i.get("autor", ""), i.get("nume", "")), i.get("data", ""))


def text_schimbata():
	return _("Lista aleasă s-a schimbat la autor. Citesc din nou listele.")


def text_gol():
	return _("Nicio listă pentru alegerea asta. Schimbă sateliții sau autorul.")


def text_ajutor():
	return _("Stânga și dreapta: sateliții. Albastru: autorul. OK: instalează lista.")


# ---------------------------------------------------------------- positions and list types

def pozitie(text):
	"""'19E', '19.2E', '0.8w', '30W' -> position in tenths of a degree East (0..3599); None if not a position."""
	m = TIPAR_POZ.match((text or "").strip())
	if not m:
		return None
	zecimi = int(round(float(m.group(1)) * 10))
	if zecimi > 1800:
		return None
	if m.group(2) in "Ww":
		return (3600 - zecimi) % 3600
	return zecimi


def text_pozitie(p):
	"""1920 -> '19.2°E', 3592 -> '0.8°W'."""
	if p is None:
		return ""
	if p > 1800:
		v, d = 3600 - p, "W"
	else:
		v, d = p, "E"
	if v % 10:
		return "%d.%d°%s" % (v // 10, v % 10, d)
	return "%d°%s" % (v // 10, d)


def fel_din_pozitii(pozitii, motor=False):
	if motor:
		return "motor"
	n = len(pozitii or ())
	if n == 1:
		return "unu"
	if n == 2:
		return "doi"
	return "multi" if n > 2 else ""


def _aproape(a, b):
	d = abs(a - b) % 3600
	return min(d, 3600 - d) <= TOLERANTA


def _cuprinde(mari, mici):
	return all(any(_aproape(x, y) for y in mari) for x in mici)


def potrivire(lista, ant):
	"""0 = antenna satellites only (or motor to motor), 1 = includes all, 2 = the rest."""
	if not ant or not (ant.get("pozitii") or ant.get("fel") == "motor"):
		return 2
	if ant.get("fel") == "motor":
		return 0 if lista["fel"] == "motor" else 2
	if lista["fel"] == "motor":
		return 1
	ale, are = lista["pozitii"], ant["pozitii"]
	if _cuprinde(ale, are):
		return 0 if _cuprinde(are, ale) else 1
	return 2


def _scurt(pozitii, motor_text=""):
	if motor_text:
		return motor_text
	if len(pozitii) <= 3:
		return ", ".join(text_pozitie(p) for p in pozitii)
	return _("%d sateliți (%s - %s)") % (len(pozitii), text_pozitie(pozitii[0]), text_pozitie(pozitii[-1]))


def _lista(autor, id_lista, nume, url, zi, luna, an, pozitii, motor=False, marime=0, terestru=False, extra=""):
	try:
		timp = time.mktime((an, luna, zi, 12, 0, 0, 0, 0, -1))
	except (OverflowError, ValueError):
		timp = 0
	return {
		"id": "%s:%s" % (autor["cheie"], id_lista),
		"autor": autor["cheie"],
		"autor_nume": autor["nume"],
		"nume": nume,
		"url": url,
		"data": "%02d.%02d.%04d" % (zi, luna, an),
		"timp": timp,
		"pozitii": list(pozitii),
		"fel": fel_din_pozitii(pozitii, motor),
		"terestru": bool(terestru),
		"marime": int(marime or 0),
		"detalii": extra,
	}


def liste_satbase(raw, autor=SATBASE):
	try:
		data = json.loads(decode_internet(raw))
		rows = data["liste"]
		if data.get("format") != 1 or not isinstance(rows, list) or len(rows) > 512:
			raise ValueError("catalog")
		result, seen = [], set()
		for r in rows:
			ident, sha = r["id"], r["sha256"]
			if not isinstance(ident, str) or not re.fullmatch(r"(?:satelit|pachet)-[a-z0-9-]{1,40}", ident):
				raise ValueError("id")
			if ident in seen or not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{64}", sha):
				raise ValueError("digest")
			seen.add(ident)
			url = "https://satbase.hdsatelit.com/date/enigma2/" + ident + "-" + sha[:16] + ".zip"
			if r["url"] != url:
				raise ValueError("url")
			positions = r["pozitii"]
			if not isinstance(positions, list) or not positions or len(positions) > 100:
				raise ValueError("positions")
			if any(type(p) is not int or not 0 <= p < 3600 for p in positions):
				raise ValueError("position")
			size = r["marime"]
			if type(size) is not int or not 1 <= size <= MAX_DESCARCARE:
				raise ValueError("size")
			name = r["nume"]
			if not isinstance(name, str) or not name or len(name) > 160 or any(ord(c) < 32 for c in name):
				raise ValueError("name")
			date = datetime.date.fromisoformat(r["data"])
			l = _lista(autor, ident, repair_label(name), url, date.day, date.month, date.year, positions, marime=size,
				extra=_("Canale din catalogul SatBase, cu parametri DVB verificați."))
			l["sha256"] = sha
			result.append(l)
		return result
	except (ValueError, TypeError, KeyError, AttributeError):
		raise EroareDescarcare(_("Lista autorului nu se poate citi."))


def liste_ciefp(intrari, autor=None):
	"""List of files from Ciefp's repository (api.github.com/.../contents response) -> known lists."""
	autor = autor or _autor("ciefp")
	rez = []
	for e in _intrari_valide(intrari):
		if e.get("type") != "file":
			continue
		nume = e.get("name") or ""
		m = TIPAR_CIEFP.match(nume)
		if not m:
			continue
		poz = [pozitie(t) for t in m.group(2).strip("-").split("-") if t]
		if not poz or None in poz:
			continue
		motor = not m.group(1)
		zi, luna, an = int(m.group(3)), int(m.group(4)), int(m.group(5))
		if not _data_valida(zi, luna, an):
			continue
		if motor:
			scurt = _("Motor %s - %s") % (text_pozitie(poz[0]), text_pozitie(poz[-1]))
			poz_lista = []
		else:
			scurt = _scurt(poz)
			poz_lista = poz
		url = RAW_GITHUB % (autor["depozit"], autor["ramura"], quote(nume))
		rez.append(_lista(autor, nume, scurt, url, zi, luna, an, poz_lista, motor, e.get("size"),
			extra=(" - " if motor else ", ").join(text_pozitie(p) for p in poz)))
		rez[-1]["sha"] = e.get("sha", "")
	return rez


def liste_morpheus(intrari, autor=None):
	"""List of files from Morpheus883's repository -> known lists (the all-lists package is skipped)."""
	autor = autor or _autor("morpheus883")
	rez = []
	for e in _intrari_valide(intrari):
		if e.get("type") != "file":
			continue
		nume = e.get("name") or ""
		m = TIPAR_MORPHEUS.match(nume)
		if not m:
			continue
		zi, luna, an = int(m.group(2)), int(m.group(3)), 2000 + int(m.group(4))
		if not _data_valida(zi, luna, an):
			continue
		url = RAW_GITHUB % (autor["depozit"], autor["ramura"], quote(nume))
		corp = m.group(1)
		if corp.lower() == "motor":
			rez.append(_lista(autor, nume, _("Motor"), url, zi, luna, an, [], True, e.get("size")))
			rez[-1]["sha"] = e.get("sha", "")
			continue
		poz = [pozitie(t) for t in corp.split("-") if t]
		if not poz or None in poz:
			continue
		rez.append(_lista(autor, nume, _scurt(poz), url, zi, luna, an, poz, False, e.get("size"),
			extra=", ".join(text_pozitie(p) for p in poz)))
		rez[-1]["sha"] = e.get("sha", "")
	return rez


def _data_valida(zi, luna, an):
	try:
		datetime.date(an, luna, zi)
		return True
	except ValueError:
		return False


def _intrari_valide(intrari):
	for e in intrari or []:
		if not isinstance(e, dict) or not isinstance(e.get("name"), str):
			continue
		marime = e.get("size", 0)
		if not isinstance(marime, int) or isinstance(marime, bool) or not 0 <= marime <= MAX_DESCARCARE:
			continue
		sha = e.get("sha", "")
		if not isinstance(sha, str) or (sha and not re.match(r"^[0-9a-f]{40}$", sha)):
			continue
		yield e


def varianta(lista):
	"""Stable author variant, including A/B distinctions, without the release date."""
	id_lista = lista.get("id", "")
	if not isinstance(id_lista, str) or ":" not in id_lista:
		return ""
	autor, nume = id_lista.split(":", 1)
	if autor == "ciefp" and TIPAR_CIEFP.match(nume):
		return autor + ":" + nume.rsplit("-", 1)[0]
	if autor == "morpheus883" and TIPAR_MORPHEUS.match(nume):
		return autor + ":" + nume.rsplit("_", 1)[0]
	if autor == "vhannibal" and re.fullmatch(r"[0-9]{1,4}", nume):
		return id_lista
	if autor == "satbase" and re.fullmatch(r"(?:satelit|pachet)-[a-z0-9-]{1,40}", nume):
		return id_lista
	return ""


def _pozitii_vhannibal(nume):
	"""Positions in a list name ('Dual 13, 19°E', 'Trial 13, 19°E, 30°W'): the direction also applies to numbers preceding
	it without a direction."""
	text = nume.split("+", 1)[0]
	numere = TIPAR_NUMAR_VH.findall(text)
	rez, fara = [], []
	for numar, directie in numere:
		v = numar.replace(",", ".")
		if not directie:
			fara.append(v)
			continue
		for x in fara + [v]:
			p = pozitie(x + directie)
			if p is not None:
				rez.append(p)
		fara = []
	for x in fara:
		p = pozitie(x + "E")
		if p is not None:
			rez.append(p)
	return rez


def liste_vhannibal(text, autor=None):
	"""Read current UTF-8 and older single-byte catalogues, skipping picons."""
	autor = autor or VHANNIBAL
	text = decode_internet(text)
	rez = []
	randuri = TIPAR_RAND_VH.findall(text)
	# The main catalogue is current; the older machine-readable page can lag months.
	for rand in re.findall(r'<tr\b[^>]*>(.*?)</tr>', text, re.S | re.I):
		data = TIPAR_DATA_VH.search(rand)
		link = TIPAR_LINK_VH.search(rand)
		if data and link:
			zi, luna, an = data.groups()
			randuri.append((*link.groups(), an + luna + zi))
	vazute = set()
	for cale, id_vh, nume, data in randuri:
		nume = repair_label(html.unescape(re.sub(r"<[^>]+>", "", nume))).strip()
		if not nume or "picon" in nume.lower():
			continue
		if nume.lower().startswith("vhannibal "):
			nume = nume[len("vhannibal "):].strip()
		mic = nume.lower()
		terestru = "dtt" in mic
		if mic.startswith("hot bird"):
			poz, motor = [130], False
		elif mic.startswith("dual") and not _pozitii_vhannibal(nume):
			poz, motor = [130, 192], False
		else:
			poz = _pozitii_vhannibal(nume)
			motor = mic.startswith("motor") or not poz
			if motor:
				poz = []
		an, luna, zi = 2000 + int(data[0:2]), int(data[2:4]), int(data[4:6])
		if not _data_valida(zi, luna, an) or id_vh in vazute:
			continue
		vazute.add(id_vh)
		url = autor["baza"] + html.unescape(cale)
		rez.append(_lista(autor, id_vh, nume, url, zi, luna, an, poz, motor, 0, terestru,
			extra=", ".join(text_pozitie(p) for p in poz)))
	return rez


# ---------------------------------------------------------------- download

class EroareDescarcare(Exception):
	pass


class _FaraRedirectionari(HTTPRedirectHandler):
	def redirect_request(self, req, fp, code, msg, headers, newurl):
		raise EroareDescarcare(_("Serverul autorului a trimis în altă parte."))


def gazda_permisa(url):
	m = re.match(r"^https://([A-Za-z0-9.-]+)(?::[0-9]{1,5})?(?:/|$)", url or "")
	return bool(m) and m.group(1).lower() in GAZDE


def citeste(url, limita, termen_s=TERMEN_S, total_s=TERMEN_TOTAL_S, accept=None, context=None):
	"""Bytes from url (HTTPS to HOSTS only, no redirects, at most `limita`). EroareDescarcare with text for
	the user."""
	if not gazda_permisa(url):
		raise EroareDescarcare(_("Adresa nu e a unui autor cunoscut."))
	if context is None:
		context = ssl.create_default_context()
	deschide = build_opener(ProxyHandler({}), HTTPSHandler(context=context), _FaraRedirectionari())
	antete = {"User-Agent": AGENT, "Accept-Encoding": "identity"}
	if accept:
		antete["Accept"] = accept
	inceput = time.time()
	try:
		with deschide.open(Request(url, headers=antete), timeout=termen_s) as r:
			cod = r.getcode()
			if cod != 200:
				raise EroareDescarcare(_("Serverul autorului a răspuns cu %d.") % cod)
			lungime = r.headers.get("Content-Length")
			if lungime is not None and lungime.isdigit() and int(lungime) > limita:
				raise EroareDescarcare(_("Fișierul descărcat e prea mare."))
			date = bytearray()
			while True:
				if time.time() - inceput > total_s:
					raise EroareDescarcare(_("Descărcarea a durat prea mult."))
				bucata = r.read(min(65536, limita + 1 - len(date)))
				if not bucata:
					break
				date.extend(bucata)
				if len(date) > limita:
					raise EroareDescarcare(_("Fișierul descărcat e prea mare."))
			if lungime is not None and lungime.isdigit() and len(date) != int(lungime):
				raise EroareDescarcare(_("Descărcarea nu e întreagă."))
			return bytes(date)
	except EroareDescarcare:
		raise
	except Exception as eroare:
		cod = getattr(eroare, "code", None)
		if cod in (403, 429):
			raise EroareDescarcare(_("Serverul autorului cere o pauză. Încearcă din nou peste o oră."))
		if cod:
			raise EroareDescarcare(_("Serverul autorului a răspuns cu %d.") % cod)
		_jurnal("%s: %s" % (url.split("?", 1)[0], eroare.__class__.__name__))
		raise EroareDescarcare(_("Receptorul nu are legătură cu internetul."))


def catalog_autor(autor, citeste_url=None):
	"""An author's lists (read now from them)."""
	citeste_url = citeste_url or citeste
	if autor["fel"] == "satbase":
		return liste_satbase(citeste_url(autor["lista"], MAX_CATALOG), autor)
	if autor["fel"] == "github":
		date = citeste_url(API_GITHUB % (autor["depozit"], autor["ramura"]), MAX_CATALOG,
			accept="application/vnd.github+json")
		try:
			intrari = json.loads(decode_internet(date))
		except ValueError:
			raise EroareDescarcare(_("Lista autorului nu se poate citi."))
		if not isinstance(intrari, list):
			raise EroareDescarcare(_("Lista autorului nu se poate citi."))
		if autor["cheie"] == "ciefp":
			return liste_ciefp(intrari, autor)
		return liste_morpheus(intrari, autor)
	if autor["fel"] == "vhannibal":
		liste = {}
		for url in [autor["lista"]] + [autor["baza"] + pagina for pagina in autor.get("pagini", ())]:
			for lista in liste_vhannibal(citeste_url(url, MAX_CATALOG), autor):
				liste[lista["id"]] = lista
		return list(liste.values())
	return []


def catalog(autori=None, citeste_url=None):
	"""(all authors' lists, {author key: error text}). Runs on a separate thread."""
	liste, erori = [], {}
	for autor in autori or autori_activi():
		try:
			liste.extend(catalog_autor(autor, citeste_url)[:MAX_LISTE])
		except EroareDescarcare as eroare:
			erori[autor["cheie"]] = str(eroare)
		except Exception as eroare:
			_jurnal("lista %s: %s" % (autor["cheie"], eroare))
			erori[autor["cheie"]] = _("Lista autorului nu se poate citi.")
	return liste, erori


# ---------------------------------------------------------------- antenna and order

def antena(nm=None):
	"""{"type", "positions"} based on the receiver's satellite tuners (on the enigma2 thread): motor if a tuner has a rotor,
	otherwise configured satellite positions (no duplicates)."""
	try:
		if nm is None:
			from Components.NimManager import nimmanager as nm
		pozitii = set()
		for slot in range(len(nm.nim_slots)):
			try:
				if nm.getRotorSatListForNim(slot):
					return {"fel": "motor", "pozitii": []}
			except Exception:
				pass
			try:
				for s in nm.getSatListForNim(slot) or []:
					pozitii.add(int(s[0]) % 3600)
			except Exception:
				continue
		poz = sorted(pozitii)
		return {"fel": fel_din_pozitii(poz), "pozitii": poz}
	except Exception as eroare:
		_jurnal("antena: %s" % eroare)
		return {"fel": "", "pozitii": []}


def fel_implicit(ant):
	return (ant or {}).get("fel") or "toate"


def filtreaza(liste, fel="toate", autor="", ant=None):
	"""Lists of the chosen type and author, first those matching the antenna, then by author, then by number of
	satellites."""
	ordine_autor = dict((a["cheie"], i) for i, a in enumerate(autori_activi()))
	rez = [l for l in liste if (fel in ("", "toate") or l["fel"] == fel) and (not autor or l["autor"] == autor)]
	rez.sort(key=lambda l: (potrivire(l, ant), ordine_autor.get(l["autor"], 99), l["terestru"], len(l["pozitii"]),
		l["nume"].lower()))
	return rez


def descriere(lista, ant=None, cu_nume=True):
	"""Text below the list for the chosen list (on web without the first row, name is above). Satellites are written only when
	the name does not specify them all."""
	randuri = ["%s: %s" % (lista["autor_nume"], lista["nume"])] if cu_nume else []
	if lista.get("detalii") and lista["detalii"] not in lista["nume"]:
		randuri.append((_("Motor: %s") if lista["fel"] == "motor" else _("Sateliți: %s")) % lista["detalii"])
	randuri.append(_("Actualizată: %s") % lista["data"])
	if potrivire(lista, ant) == 0 and ant and (ant.get("pozitii") or ant.get("fel") == "motor"):
		randuri.append(_("Potrivită antenei tale."))
	return "\n".join(randuri)


# ---------------------------------------------------------------- favorites and user internet bouquets

def _randuri(cale):
	try:
		with io.open(cale, "r", encoding="utf-8", errors="surrogateescape", newline="") as f:
			return f.read()
	except (OSError, IOError):
		return None


def _servicii(text):
	"""#SERVICE rows that are not markers (1:64)."""
	D = _date_lamedb()
	return ["#SERVICE " + i._ref_brut for i in D.citeste_buchet("", text or "", lambda: 0).intrari
		if i.fel not in ("marcaj", "spatiu")]


def _fara_lista(servicii):
	"""The bouquet does not depend on the channel list (lamedb): only internet streams and bouquets within it (IPTV, Online Radio,
	DVB-I from the image and user have sub-bouquets), or empty."""
	for s in servicii:
		mic = s.lower()
		if "%3a//" in mic or "http" in mic or re.match(r"^#service\s+1:7:", mic):
			continue
		return False
	return True


def buchete_de_pastrat(dest=CALE_ETC):
	"""[(index, filename, row from index or None)]: user's favorites with channels and bouquets from the current
	index that do not depend on the channel list (internet: IPTV, Online Radio, DVB-I, user streams). Import
	restores userbouquet.hds_* bouquets."""
	rez = []
	vazute = set()
	for index in INDEXURI:
		text = _randuri(os.path.join(dest, index)) or ""
		for rand in text.split("\n"):
			if rand in ("", "\r"):
				break
			m = TIPAR_RAND_INDEX.match(rand.strip())
			if not m:
				continue
			nume = m.group(1)
			if nume in vazute or not TIPAR_BUCHET.match(nume) or nume.startswith(PREFIX_IMAGINE):
				continue
			servicii = _servicii(_randuri(os.path.join(dest, nume)))
			if (nume in FAVORITE and servicii) or (nume not in FAVORITE and _fara_lista(servicii)):
				vazute.add(nume)
				rez.append((index, nume, rand.rstrip("\r\n")))
	for nume in FAVORITE:
		if nume not in vazute and _servicii(_randuri(os.path.join(dest, nume))):
			rez.append(("bouquets.radio" if nume.endswith(".radio") else "bouquets.tv", nume, None))
	return rez


def _date_lamedb():
	from Components import HdsEditorCanaleDate
	return HdsEditorCanaleDate


def _citeste_baza(dest):
	D = _date_lamedb()
	for nume in ("lamedb", "lamedb5"):
		cale = os.path.join(dest, nume)
		if os.path.lexists(cale):
			if os.path.islink(cale) or not os.path.isfile(cale):
				raise ValueError("lamedb link")
			with open(cale, "rb") as f:
				return D.citeste_lamedb(f.read())
	return D.Lamedb()


def _scrie_atomic(cale, date):
	"""Own temporary file, then replace; does not reuse user's temporary files."""
	fd, nou = tempfile.mkstemp(prefix=".hds-lista-", dir=os.path.dirname(cale))
	try:
		with os.fdopen(fd, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		if os.path.isfile(cale) and not os.path.islink(cale):
			shutil.copymode(cale, nou)
		os.replace(nou, cale)
	finally:
		if os.path.exists(nou):
			os.remove(nou)


def _curata_lista_7w(pregatit, baza, dest):
	"""Drop the obsolete 7W service block only from staged default lists."""
	# AS798: the old 10921 V carrier is also listed as 10922 V. Keep the
	# tuning frequency available for scans and never guess replacement SIDs.
	cheie = (0x0dca0000, 0x11, 0x6e)
	tp = baza.transpondere.get(cheie)
	if not tp or tp.poz != 3530 or tp.frecv not in (10921, 10922) or tp.pol != "V" or tp.sr != 27500:
		return False
	# A stream or T2-MI selector identifies a different transport.
	if tp._int(11) not in (None, -1) or tp._int(14) not in (None, -1):
		return False
	vechi = [s for s in baza.servicii.values() if 0x7e5 <= s.sid <= 0x7f0 and s.tp_cheie == cheie]
	if not vechi:
		return False
	expirate = {s.cheie for s in vechi}
	for s in vechi:
		baza.scoate(s.k5)
	# A personal favourite still needs tuning data for PAT diagnosis and
	# rescanning. The tuning record alone adds no channel to the list.
	D = _date_lamedb()
	favorit = dest and any(i.r.cheie() in expirate for nume in FAVORITE
		for i in D.citeste_buchet(nume, _randuri(os.path.join(dest, nume)) or "", lambda: 0).intrari)
	if not favorit and not any(s.tp_cheie == cheie for s in baza.servicii.values()):
		del baza.transpondere[cheie]

	# Filter before personal bouquets are restored. Preserve unknown lines,
	# stream URLs, descriptions of other entries and original line endings.
	for nume in fisiere_lista(pregatit):
		if not nume.endswith((".tv", ".radio")):
			continue
		cale = os.path.join(pregatit, nume)
		pastrate = []
		omis = descriere = False
		with open(cale, "rb") as f:
			for rand in f:
				if descriere and rand.startswith((b"#DESCRIPTION ", b"#DESCRIPTION:")):
					descriere = False
					continue
				descriere = False
				if rand.startswith((b"#SERVICE ", b"#SERVICE:")) and b"dca0000" in rand.lower():
					ref = rand[9:].strip().decode("utf-8", "surrogateescape")
					if D.cheie_din_ref(ref) in expirate:
						omis = descriere = True
						continue
				pastrate.append(rand)
		if omis:
			_scrie_atomic(cale, b"".join(pastrate))
	return True


def _uneste_ct(pregatit, vechi, dest=None):
	"""Keep local cable and terrestrial services when installing a satellite list."""
	noi = _citeste_baza(pregatit)
	curatat = _curata_lista_7w(pregatit, noi, dest)
	if curatat and not noi.servicii:
		# A package consisting entirely of retired entries has no list to install.
		return None
	chei = {k for k, t in vechi.transpondere.items() if t.fel in ("c", "t")}
	for k in chei:
		if k in noi.transpondere and noi.transpondere[k].fel not in ("c", "t"):
			raise ValueError("transponder conflict")
		noi.transpondere[k] = vechi.transpondere[k]
	servicii = {k: s for k, s in vechi.servicii.items() if s.tp_cheie in chei}
	noi.servicii.update(servicii)
	if curatat or chei or noi.versiune != 4 or not os.path.isfile(os.path.join(pregatit, "lamedb")):
		_scrie_atomic(os.path.join(pregatit, "lamedb"), noi.text().encode("utf-8", "surrogateescape"))
	# Only native format is imported, no second list with different data.
	cale5 = os.path.join(pregatit, "lamedb5")
	if os.path.isfile(cale5):
		os.remove(cale5)
	return set(servicii)


def _buchete_ct(dest, chei, pastrate):
	"""Keep mixed bouquets, their parents and children, including alternatives and cycles."""
	D = _date_lamedb()
	legaturi, ct = {}, set()
	def local(nume):
		return bool(D._NUME_FISIER.match(nume))

	pendinte = [n for n in os.listdir(dest) if local(n) and n.endswith((".tv", ".radio"))
		and n.startswith(("userbouquet.", "subbouquet.", "alternatives."))]
	indexuri = {}
	for index in INDEXURI:
		cale = os.path.join(dest, index)
		text = ""
		if os.path.lexists(cale):
			if os.path.islink(cale) or not os.path.isfile(cale):
				raise ValueError("index not regular")
			with io.open(cale, "r", encoding="utf-8", errors="surrogateescape", newline="") as f:
				text = f.read()
		intrari = D.citeste_buchet(index, text, lambda: 0).intrari
		indexuri[index] = [(i.fisier, "#SERVICE " + i._ref_brut) for i in intrari
			if i.fisier and local(i.fisier) and i.fel in ("subbuchet", "alternative")]
		pendinte.extend(n for n, _r in indexuri[index])
	while pendinte:
		nume = pendinte.pop()
		if nume in legaturi:
			continue
		cale = os.path.join(dest, nume)
		if os.path.islink(cale):
			raise ValueError("bouquet link")
		if not os.path.exists(cale):
			continue
		if not os.path.isfile(cale):
			raise ValueError("bouquet not regular")
		copii = set()
		with io.open(cale, "r", encoding="utf-8", errors="surrogateescape", newline="") as f:
			text = f.read()
		for intrare in D.citeste_buchet(nume, text, lambda: 0).intrari:
			r = intrare.r
			if r.k5() in chei:
				ct.add(nume)
			f = r.fisier()
			if f and local(f) and r.fel() in ("subbuchet", "alternative"):
				copii.add(f)
		legaturi[nume] = copii
		pendinte.extend(copii - legaturi.keys())
	# Parents remain even when only one sub-bouquet contains C/T channels.
	while True:
		parinti = {n for n, copii in legaturi.items() if copii & ct} - ct
		if not parinti:
			break
		ct.update(parinti)
	rez = list(pastrate)
	vazute = {n for _i, n, _r in rez}
	for index in INDEXURI:
		for nume, rand in indexuri[index]:
			if nume in ct and nume not in vazute:
				vazute.add(nume)
				rez.append((index, nume, rand))
	# Unlinked ones remain unlinked, but their files are not overwritten even if the name is the same.
	vazute.update(ct)
	# Only the C/T graph receives the new protection; other satellites are replaced as before.
	pendinte = list(ct)
	parcurse = set(ct)
	while pendinte:
		for nume in legaturi.get(pendinte.pop(), ()):
			if nume in legaturi and nume not in parcurse:
				parcurse.add(nume)
				vazute.add(nume)
				pendinte.append(nume)
	# Main indexes remain those of the chosen list, even in a cycle.
	return rez, vazute - set(INDEXURI)


def _importa_sigur(pregatit, dest, text_setari, sursa, dupa_import=None):
	"""Use the exact import copy; restore all files touched on error."""
	I = _I()
	plan = fisiere_lista(pregatit) | set(INDEXURI) | {I.NUME_ORIGINE}
	for nume in plan:
		cale = os.path.join(dest, nume)
		if os.path.lexists(cale + ".nou") or os.path.islink(cale) or (os.path.lexists(cale) and not os.path.isfile(cale)):
			raise ValueError("destination unavailable")
	inainte = {n for n in plan if os.path.isfile(os.path.join(dest, n))}
	copie = []

	def salveaza(d):
		r = I.copie_de_siguranta(d, text_setari=text_setari)
		if not r[2]:
			copie.append(r[0])
		return r

	try:
		rez = I.importa(pregatit, {"canale": True}, dest=dest, text_setari=text_setari, sursa=sursa, copie=salveaza)
		if rez.get("ok"):
			if dupa_import is not None:
				dupa_import(copie[0])
			return rez
	except Exception:
		if not copie:
			raise
	if copie:
		erori = []
		for nume in sorted(plan, key=lambda n: n == "lamedb"):
			try:
				cale = os.path.join(dest, nume)
				if nume in inainte:
					with open(os.path.join(copie[0], nume), "rb") as f:
						date = f.read()
					aceleasi = False
					if os.path.isfile(cale):
						with open(cale, "rb") as f:
							aceleasi = f.read() == date
					if not aceleasi:
						_scrie_atomic(cale, date)
				elif os.path.isfile(cale):
					os.remove(cale)
				if os.path.isfile(cale + ".nou"):
					os.remove(cale + ".nou")
			except OSError:
				erori.append(nume)
		if erori:
			return {"ok": False, "canale": 0, "mesaje": [_("Instalarea s-a oprit. Punerea la loc nu s-a terminat; "
				"copia de siguranță este în %s.") % os.path.basename(copie[0])]}
		# Keep the previous installation and its undo visible after a complete rollback.
		try:
			_scrie_atomic(os.path.join(copie[0], SEMN), b'{"esec_revenit": true}')
		except OSError:
			pass
		return {"ok": False, "canale": 0, "mesaje": [_("Instalarea nu a mers. Lista de dinainte a fost pusă la loc.")]}
	return rez


def nume_buchet(dest, nume):
	"""Displayed bouquet name (#NAME row from its file), otherwise filename without userbouquet and type."""
	for rand in (_randuri(os.path.join(dest, nume)) or "").splitlines()[:5]:
		if rand.upper().startswith("#NAME "):
			text = rand[6:].strip()
			if text:
				return text
	return re.sub(r"^userbouquet\.|\.(tv|radio)$", "", nume)


def _rand_index(index, nume):
	tip = 2 if index.endswith(".radio") else 1
	return '#SERVICE 1:7:%d:0:0:0:0:0:0:0:FROM BOUQUET "%s" ORDER BY bouquet' % (tip, nume)


def pastrate_in_pregatire(dosar, pastrate):
	"""In the folder prepared for import (the one copied from): list files with the same name as the user's are removed
	(user's remain on receiver), and their rows enter the index (favorites at the top, internet bouquets at the
	end). Returns kept names."""
	nume_pastrate = []
	for index, nume, rand in pastrate:
		cale = os.path.join(dosar, nume)
		if os.path.isfile(cale) and not os.path.islink(cale):
			os.remove(cale)
		cale_index = os.path.join(dosar, index)
		text = _randuri(cale_index)
		if text is None:
			continue
		randuri = text.splitlines()
		# Enigma2 does not read rows after the first empty line.
		sfarsit = next((i for i, r in enumerate(randuri) if not r), len(randuri))
		are = set(m.group(1) for m in (TIPAR_RAND_INDEX.match(r.strip()) for r in randuri[:sfarsit]) if m)
		nume_pastrate.append(nume)
		if nume in are:
			continue
		capat = "\r\n" if "\r\n" in text else "\n"
		rand_nou = rand or _rand_index(index, nume)
		if nume in FAVORITE:
			loc = 1 if randuri and randuri[0].upper().startswith("#NAME") else 0
			randuri.insert(loc, rand_nou)
		else:
			randuri.insert(sfarsit, rand_nou)
		with io.open(cale_index + ".nou", "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
			f.write(capat.join(randuri) + capat)
		os.replace(cale_index + ".nou", cale_index)
	return nume_pastrate


# ---------------------------------------------------------------- installation and restoration (their thread)

def fisiere_lista(dest=CALE_ETC):
	"""Names of channel list files on the receiver (what a list can bring)."""
	I = _I()
	try:
		nume = os.listdir(dest)
	except OSError:
		return set()
	return set(n for n in nume if (n in I.FISIERE_CANALE or TIPAR_BUCHET.match(n))
		and os.path.isfile(os.path.join(dest, n)))


def _copii(dest):
	I = _I()
	return set(d for d in glob.glob(os.path.join(dest, I.PREFIX_COPIE_RECEPTOR + "*")) if os.path.isdir(d))


def _scrie_semn(dosar_copie, date):
	_scrie_atomic(os.path.join(dosar_copie, SEMN), json.dumps(date, ensure_ascii=False, sort_keys=True).encode("utf-8"))


def ultima_instalare(dest=CALE_ETC):
	"""(copy folder, mark) when the receiver's newest backup is from an installation here, otherwise (None, None).
	A newer copy (another import, a restore) means the list has changed since then: restoring would delete that
	change too, so it is no longer offered (the copy remains in Import channels and settings)."""
	I = _I()
	copii = sorted(d for d in glob.glob(os.path.join(dest, I.PREFIX_COPIE_RECEPTOR + "*"))
		if os.path.isdir(d) and not os.path.islink(d))
	if not copii:
		return None, None
	for dosar in reversed(copii):
		try:
			with io.open(os.path.join(dosar, SEMN), "r", encoding="utf-8") as f:
				semn = json.load(f)
		except (OSError, IOError, ValueError):
			return None, None
		if isinstance(semn, dict) and semn.get("esec_revenit") is True:
			continue
		# Older installs can carry a broken label. Leave the backup itself untouched.
		lista = semn.get("lista") if isinstance(semn, dict) else None
		if isinstance(lista, dict) and isinstance(lista.get("nume"), str):
			lista["nume"] = repair_label(lista["nume"])
		return (dosar, semn) if isinstance(semn, dict) else (None, None)
	return None, None


def _salveaza_arhiva(lista, date, dosar):
	if os.path.islink(dosar):
		raise EroareDescarcare(_("Fișierul descărcat nu se poate scrie pe receptor."))
	shutil.rmtree(dosar, ignore_errors=True)
	os.makedirs(dosar)
	nume = re.sub(r"[^A-Za-z0-9._-]+", "_", "%s-%s" % (lista["autor"], lista["id"].split(":", 1)[-1]))[:120]
	if not nume.lower().endswith(".zip"):
		nume += ".zip"
	cale = os.path.join(dosar, nume)
	with open(cale, "wb") as f:
		f.write(date)
	return cale


def sursa_descarcata(lista, cale, dosar):
	"""Archive downloaded as import source (like an archive sent from PC), or None when it has no channels."""
	I = _I()
	try:
		if not zipfile.is_zipfile(cale):
			return None
	except OSError:
		return None
	gasite = I.cauta_pe_mediu({"fel": "calculator", "punct": dosar, "eticheta": ""}, time.time() + I.TERMEN_S,
		adancime=0, max_arhiva=MAX_DESCARCARE)
	for s in gasite:
		# a channel list has lamedb; bouquets alone would leave the old list with another list's index
		if s.get("cale") == cale and s.get("canale"):
			s["mediu"] = "internet"
			s["mediu_nume"] = _("Descărcată de pe internet")
			return s
	return None


def instaleaza(lista, text_setari=None, dest=CALE_ETC, dosar=DOSAR_DESCARCARI, citeste_url=None, dest_tmp=None, anulat=None):
	"""Keep import busy until preparation, rollback, and copy mark are finished."""
	with _I()._InLucru():
		return _instaleaza(lista, text_setari, dest, dosar, citeste_url, dest_tmp, anulat)


def _instaleaza(lista, text_setari, dest, dosar, citeste_url, dest_tmp, anulat=None):
	"""On installation thread: download, verification, then channel import (backup, writing), with
	user's favorites and internet bouquets kept, and mark in copy. List is not reloaded here
	(incheie_importul, on enigma2 thread). Returns import result, with "list" and "kept"."""
	I = _I()
	dest_tmp = dest_tmp or I.DOSAR_TMP
	citeste_url = citeste_url or citeste
	lucru = None
	try:
		try:
			date = citeste_url(lista["url"], MAX_DESCARCARE, total_s=TERMEN_TOTAL_S)
			if anulat and anulat():
				return _fara_actualizare()
			if lista.get("sha"):
				sha = hashlib.sha1(b"blob " + str(len(date)).encode("ascii") + b"\0" + date).hexdigest()
				if sha != lista["sha"]:
					raise EroareDescarcare(text_schimbata())
			if lista.get("sha256") and hashlib.sha256(date).hexdigest() != lista["sha256"]:
				raise EroareDescarcare(text_schimbata())
			lucru = tempfile.mkdtemp(prefix=os.path.basename(dosar) + "-", dir=os.path.dirname(dosar))
			cale = _salveaza_arhiva(lista, date, lucru)
		except EroareDescarcare as eroare:
			return {"ok": False, "mesaje": [_("Descărcarea nu a mers: %s") % eroare]}
		except (OSError, IOError):
			return {"ok": False, "mesaje": [_("Descărcarea nu a mers: %s") %
				_("Fișierul descărcat nu se poate scrie pe receptor.")]}
		sursa = sursa_descarcata(lista, cale, lucru)
		if sursa is None:
			return {"ok": False, "mesaje": [_("Fișierul descărcat nu are o listă de canale.")]}
		pastrate = buchete_de_pastrat(dest)
		inainte = fisiere_lista(dest)
		try:
			pregatit, motiv = I.pregateste(sursa, dest_tmp)
			if pregatit is None:
				return {"ok": False, "mesaje": [_("Importul nu a pornit: %s.") % motiv]}
			baza_stricata = False
			try:
				vechi = _citeste_baza(dest)
			except _date_lamedb().Stricat:
				# A valid list can repair the local database; the copy keeps original bytes.
				vechi = _date_lamedb().Lamedb()
				baza_stricata = True
			chei_ct = _uneste_ct(pregatit, vechi, dest)
			if chei_ct is None:
				return {"ok": False, "mesaje": [_("Fișierul descărcat nu are o listă de canale.")]}
			pastrate, protejate = _buchete_ct(dest, chei_ct, pastrate)
			for nume in protejate:
				cale_b = os.path.join(pregatit, nume)
				if os.path.isfile(cale_b):
					os.remove(cale_b)
			nume_pastrate = pastrate_in_pregatire(pregatit, pastrate)
			lista_instalata = {"id": lista["id"], "autor": lista["autor_nume"], "nume": lista["nume"], "data": lista["data"]}
			lista_instalata.update(varianta=varianta(lista), sha=lista.get("sha", ""),
				sha256=lista.get("sha256", ""), timp=lista.get("timp", 0))
			def semn_instalare(copie):
				_scrie_semn(copie, {"lista": lista_instalata,
					"cand": int(time.time()), "fisiere_noi": sorted(fisiere_lista(dest) - inainte)})

			if anulat and anulat():
				return _fara_actualizare()
			rez = _importa_sigur(pregatit, dest, text_setari, sursa, semn_instalare)
		except (OSError, ValueError):
			return {"ok": False, "mesaje": [_("Instalarea nu a pornit: listele de canale nu s-au putut pregăti în siguranță.")]}
		finally:
			I.curata_tmp(dest_tmp)
		rez["lista"] = lista_instalata
		rez["pastrate"] = nume_pastrate
		rez["ct_pastrate"] = len(chei_ct) if rez.get("ok") else 0
		if rez.get("canale"):
			mesaje = rez.setdefault("mesaje", [])
			mesaje.insert(0, _("Lista %s e instalată. Lista de dinainte e păstrată și se poate pune la loc.")
				% ("%s: %s" % (lista["autor_nume"], lista["nume"])))
			if baza_stricata:
				rez["baza_stricata"] = True
				mesaje.insert(1, _("Lista locală era deteriorată. Am păstrat copia exactă, dar canalele de cablu și terestre nu au putut fi recuperate."))
			elif chei_ct:
				mesaje.insert(1, _("Am păstrat canalele tale de cablu și terestre și buchetele care le folosesc."))
			elif nume_pastrate:
				mesaje.insert(1, _("Am păstrat favoritele și buchetele tale de internet: %s.")
					% ", ".join(nume_buchet(dest, n) for n in nume_pastrate))
		return rez
	finally:
		if lucru is not None:
			shutil.rmtree(lucru, ignore_errors=True)


def _in_index(dest):
	rez = set()
	for index in INDEXURI:
		for rand in (_randuri(os.path.join(dest, index)) or "").splitlines():
			m = TIPAR_RAND_INDEX.match(rand.strip())
			if m:
				rez.add(m.group(1))
	return rez


def pune_la_loc(dosar_copie, semn, text_setari=None, dest=CALE_ETC):
	"""On task thread: list from the copy made at installation is imported back, files brought by the list that were not in the
	copy and are no longer in the index are deleted, mark is removed."""
	I = _I()
	sursa = None
	for s in I.copii_receptor(dest):
		if os.path.normpath(s["cale"]) == os.path.normpath(dosar_copie):
			sursa = s
			break
	if sursa is None or not sursa.get("canale"):
		return {"ok": False, "mesaje": [_("Nu este nicio listă de pus la loc.")]}
	rez = I.importa(dosar_copie, {"canale": True}, dest=dest, text_setari=text_setari, sursa=sursa)
	if rez.get("canale"):
		in_copie = set(os.listdir(dosar_copie))
		folosite = _in_index(dest)
		sterse = 0
		for nume in (semn or {}).get("fisiere_noi") or []:
			if not (TIPAR_BUCHET.match(nume) or nume in I.FISIERE_CANALE) or nume in in_copie or nume in folosite:
				continue
			cale = os.path.join(dest, nume)
			if os.path.isfile(cale) and not os.path.islink(cale):
				try:
					os.remove(cale)
					sterse += 1
				except OSError:
					pass
		rez["sterse"] = sterse
		try:
			os.remove(os.path.join(dosar_copie, SEMN))
		except OSError:
			pass
		rez.setdefault("mesaje", []).insert(0, _("Lista de dinainte e pusă la loc."))
	return rez


# ---------------------------------------------------------------- common status (TV and web)

_AUTOMAT = False
_AUTO_GENERATIE = 0
_AUTO_CEAS = None
_AUTO_CITESTE = False
_AUTO_INCARCAT = False
_AUTO_ABONATI = []


def text_automat():
	if not _AUTO_INCARCAT:
		return _("Se citește opțiunea de actualizare automată...")
	return _("Actualizare automată: %s (MENU)") % (_("Da") if _AUTOMAT else _("Nu"))


def citeste_automat(dest=CALE_ETC):
	cale = os.path.join(dest, OPTIUNE_AUTO)
	if not os.path.lexists(cale):
		return False
	if os.path.islink(cale) or not os.path.isfile(cale):
		raise ValueError("automatic option not regular")
	with open(cale, "rb") as f:
		date = f.read(1025)
	if len(date) > 1024:
		raise ValueError("automatic option too large")
	date = json.loads(date.decode("utf-8"))
	if not isinstance(date, dict) or type(date.get("automat")) is not bool:
		raise ValueError("automatic option invalid")
	return date["automat"]


def salveaza_automat(activ, dest=CALE_ETC):
	"""Worker only; private atomic file, no global settings rewrite."""
	if type(activ) is not bool:
		raise ValueError("automatic option invalid")
	cale = os.path.join(dest, OPTIUNE_AUTO)
	if os.path.lexists(cale) and (os.path.islink(cale) or not os.path.isfile(cale)):
		raise ValueError("automatic option not regular")
	try:
		vechi = citeste_automat(dest)
	except (ValueError, UnicodeError):
		vechi = None
	if activ != vechi:
		_scrie_atomic(cale, json.dumps({"automat": activ}).encode("ascii"))
	return {"ok": True, "automat": activ, "mesaje": [_("Actualizarea automată este pornită.") if activ else
		_("Actualizarea automată este oprită.")]}


def _fara_actualizare():
	return {"ok": True, "mesaje": []}


def _cauta_actualizarea(dest, citeste_catalog=None):
	if not citeste_automat(dest):
		return None
	_dosar, semn = ultima_instalare(dest)
	instalata = (semn or {}).get("lista") or {}
	cheie = varianta(instalata)
	if not cheie:
		return None
	autor = _autor(cheie.split(":", 1)[0])
	if autor["cheie"] == "satbase" and not satbase_pornit():
		return None
	noi = (citeste_catalog or catalog_autor)(autor)
	aceleasi = [l for l in noi if varianta(l) == cheie]
	if not aceleasi:
		return None
	noua = max(aceleasi, key=lambda l: l["timp"])
	vechi = time.mktime(time.strptime(instalata["data"], "%d.%m.%Y"))
	zi_noua = time.mktime(time.strptime(noua["data"], "%d.%m.%Y"))
	if instalata.get("sha256") and noua.get("sha256"):
		return noua if zi_noua >= vechi and noua["sha256"] != instalata["sha256"] else None
	if instalata.get("sha") and noua.get("sha") == instalata["sha"]:
		return None
	if zi_noua < vechi or (zi_noua == vechi and (not instalata.get("sha") or not noua.get("sha"))):
		return None
	return noua


def actualizeaza(text_setari=None, dest=CALE_ETC, dosar=DOSAR_DESCARCARI, citeste_url=None,
		dest_tmp=None, citeste_catalog=None, anulat=None):
	"""Fresh author catalog, exact installed variant, shared backup and C/T import."""
	with _I()._InLucru():
		try:
			if (anulat and anulat()) or not citeste_automat(dest):
				return _fara_actualizare()
			noua = _cauta_actualizarea(dest, citeste_catalog)
			if noua is None:
				return _fara_actualizare()
			if anulat and anulat():
				return _fara_actualizare()
			return instaleaza(noua, text_setari, dest, dosar, citeste_url, dest_tmp, anulat)
		except (OSError, ValueError, KeyError, EroareDescarcare):
			return {"ok": False, "mesaje": [_("Actualizarea automată nu a mers. Lista instalată a rămas neschimbată.")]}


def porneste_setare_automat(activ, la_sfarsit=None):
	global _AUTO_GENERATIE
	if type(activ) is not bool:
		return "invalid", None

	def gata(rez):
		global _AUTOMAT, _AUTO_INCARCAT
		if rez and rez.get("ok"):
			_AUTOMAT = activ
			_AUTO_INCARCAT = True
			_anunta_automat()
			if activ and _AUTO_CEAS is not None:
				_AUTO_CEAS.start(1000, True)
		if la_sfarsit:
			la_sfarsit(rez)

	l = _porneste_lucrul("optiune", lambda text: salveaza_automat(activ), gata, cu_setari=False)
	if l is not None:
		_AUTO_GENERATIE += 1
	return ("pornit" if l is not None else "ocupat"), l


def porneste_actualizarea():
	"""Timer callback on the main thread; all file and network IO is on Lucrare."""
	global _AUTO_CITESTE
	if _AUTO_CITESTE:
		return None
	_AUTO_CITESTE = True
	generatie = _AUTO_GENERATIE
	lucrare, terminat = [], []

	def lucru():
		activ = citeste_automat()
		try:
			return activ, _cauta_actualizarea(CALE_ETC) if activ else None, False
		except (OSError, ValueError, KeyError, EroareDescarcare):
			return activ, None, True

	def gata(rez, eroare):
		global _AUTOMAT, _AUTO_CITESTE, _AUTO_INCARCAT
		terminat.append(True)
		_AUTO_CITESTE = False
		for l in lucrare:
			_scoate(l)
		if generatie != _AUTO_GENERATIE:
			return
		_AUTO_INCARCAT = True
		if isinstance(rez, tuple):
			_AUTOMAT, noua, esuat = rez
			if noua is not None:
				_porneste_lucrul("actualizare", lambda text: actualizeaza(text,
					citeste_catalog=lambda a: [noua], anulat=lambda: generatie != _AUTO_GENERATIE), None)
		else:
			esuat = True
		if esuat:
			_STARE["ultimul"] = {"ok": False, "mesaje": [_("Actualizarea automată nu a mers. Lista instalată a rămas neschimbată.")]}
		_anunta_automat()

	try:
		l = _I().Lucrare(lucru, gata)
	except Exception:
		_AUTO_CITESTE = False
		raise
	lucrare.append(l)
	_tine(l, terminat)
	return l


def _anunta_automat():
	for functie in list(_AUTO_ABONATI):
		try:
			functie()
		except Exception:
			pass


def demareaza_automat():
	"""One process timer, also when the TV list screen has never been opened."""
	global _AUTO_CEAS
	if _AUTO_CEAS is not None:
		return
	try:
		from enigma import eTimer
		ceas = eTimer()
		def tic():
			try:
				porneste_actualizarea()
			finally:
				ceas.start(INTERVAL_AUTO_S * 1000, True)
		ceas.callback.append(tic)
		_AUTO_CEAS = ceas
		ceas.start(1000, True)
	except ImportError:
		return

_STARE = {"liste": [], "erori": {}, "cand": 0, "incercat": 0, "citeste": False, "lucreaza": "", "ultimul": None}
_ZAVOR = threading.Lock()
_VII = []


def stare():
	return _STARE


def are_catalog_proaspat(acum=None):
	return bool(_STARE["liste"]) and (acum or time.time()) - _STARE["cand"] < TINUT_MINTE_S


def _de_citit(fortat, acum=None):
	"""A new read: requested by user, or catalog is not fresh and last attempt was not a few minutes ago (without
	internet, web page would otherwise request a read at every query)."""
	acum = acum or time.time()
	if fortat:
		return True
	if are_catalog_proaspat(acum):
		return False
	return acum - _STARE["incercat"] >= PAUZA_S


def uneste(vechi, noi, erori):
	"""New lists; those of authors who did not respond now remain as read before."""
	return list(noi) + [l for l in vechi if l["autor"] in erori]


def lista_dupa_id(id_lista):
	for l in _STARE["liste"]:
		if l["id"] == id_lista:
			return l
	return None


def _tine(l, terminat):
	if not terminat:
		_VII.append(l)


def _scoate(l):
	if l in _VII:
		_VII.remove(l)


def porneste_citirea(la_sfarsit=None, fortat=False):
	"""Read catalog (on its thread) if not fresh; la_sfarsit() on enigma2 thread. None when not needed or a read
	is already running."""
	with _ZAVOR:
		if _STARE["citeste"] or not _de_citit(fortat):
			return None
		_STARE["citeste"] = True
		_STARE["incercat"] = time.time()
	lucrare, terminat = [], []

	def _gata(rez, eroare):
		terminat.append(True)
		if isinstance(rez, tuple):
			liste, erori = rez
		else:
			_jurnal("catalogul: %s" % eroare)
			liste, erori = [], dict((a["cheie"], "") for a in autori_activi())
		toate = uneste(_STARE["liste"], liste, erori)
		_STARE.update(liste=toate, erori=erori, cand=time.time() if liste else _STARE["cand"], citeste=False)
		for l in lucrare:
			_scoate(l)
		if la_sfarsit is not None:
			la_sfarsit()

	try:
		l = _I().Lucrare(catalog, _gata)
	except Exception:
		_STARE["citeste"] = False
		raise
	lucrare.append(l)
	_tine(l, terminat)
	return l


def _porneste_lucrul(fel, functie, la_sfarsit, cu_setari=True):
	I = _I()
	if not I.ocupa():
		return None
	_STARE["lucreaza"] = fel
	lucrare, terminat = [], []

	def _gata(rez, eroare):
		terminat.append(True)
		for l in lucrare:
			_scoate(l)

		def dupa(rezultat):
			_STARE["lucreaza"] = ""
			_STARE["ultimul"] = rezultat
			if la_sfarsit is not None:
				la_sfarsit(rezultat)
		I.incheie_importul(rez, eroare, dupa=dupa)

	try:
		text = I.text_setari_acum() if cu_setari else None
		l = I.Lucrare(lambda: functie(text), _gata)
	except Exception as eroare:
		_STARE["lucreaza"] = ""
		I.elibereaza({"ok": False, "mesaje": [_("Importul nu a pornit: %s.") % eroare]})
		raise
	lucrare.append(l)
	_tine(l, terminat)
	return l


def porneste_instalarea(id_lista, la_sfarsit=None):
	"""On enigma2 thread: ("started"|"busy"|"unknown", task)."""
	lista = lista_dupa_id(id_lista)
	if lista is None:
		return "necunoscuta", None
	l = _porneste_lucrul("instaleaza", lambda text: instaleaza(lista, text), la_sfarsit)
	return ("pornit" if l is not None else "ocupat"), l


def porneste_punerea_la_loc(la_sfarsit=None):
	"""On enigma2 thread: ("started"|"busy"|"nothing", task)."""
	dosar, semn = ultima_instalare()
	if dosar is None:
		return "nimic", None
	l = _porneste_lucrul("pune", lambda text: pune_la_loc(dosar, semn, text), la_sfarsit)
	return ("pornit" if l is not None else "ocupat"), l


def lista_publica(l, ant=None):
	return {"id": l["id"], "autor": l["autor"], "autor_nume": l["autor_nume"], "nume": l["nume"], "data": l["data"],
		"fel": l["fel"], "terestru": l["terestru"], "potrivita": potrivire(l, ant) == 0 and bool(ant and (
			ant.get("pozitii") or ant.get("fel") == "motor")), "descriere": descriere(l, ant, cu_nume=False)}


def stare_publica(ant=None):
	"""What the screen and web page see (without download addresses)."""
	_dosar, semn = ultima_instalare()
	ultimul = _STARE.get("ultimul") or None
	erori = _STARE.get("erori") or {}
	return {
		"automat": _AUTOMAT,
		"satbase": satbase_pornit(),
		"automat_incarcat": _AUTO_INCARCAT,
		"citeste": _STARE["citeste"],
		"lucreaza": _STARE["lucreaza"],
		"liste": [lista_publica(l, ant) for l in filtreaza(_STARE["liste"], "toate", "", ant)],
		"erori": [_("Nu am putut citi listele de la %s.") % text_autor(c) + (" " + t if t else "")
			for c, t in sorted(erori.items()) if c],
		"autori": [{"cheie": a["cheie"], "nume": a["nume"]} for a in autori_activi()],
		"feluri": [{"cheie": f, "nume": text_fel(f)} for f in FELURI],
		"fel_implicit": fel_implicit(ant),
		"instalata": (semn or {}).get("lista"),
		"instalata_text": text_instalata(semn),
		"poate_pune_la_loc": semn is not None,
		"ultimul": {"ok": bool(ultimul.get("ok")), "mesaje": list(ultimul.get("mesaje") or [])} if ultimul else None,
	}
