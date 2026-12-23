# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsLicente.py: list of licenses in the image, read for the "Licenses" screen (Screens/HdsLicente.py) and for the
# /licences web page (Plugins/Extensions/HdsWebControl/licente_web.py). A single logic and the same texts in both.
#
# Data is made by the build (hds-licente class from the image layer): /usr/share/hdsatelit/licente/lista.json
# (one row per recipe, components from manufacturer packages, fonts, channel lists, image packages, build,
# source address) and texts/<id>.gz (each license text once; id = first 16 hex from sha256 of the text).
#
# List state (run-time test):
#   - "missing": lista.json does not exist (an image made without the hds-licente class);
#   - "broken": lista.json cannot be read or has a different format;
#   - "old": the list belongs to a build other than the one in /etc/image-version (enigma2 updated after build) or there
#     are packages installed after build in /var/lib/opkg/status; these also appear in the list, at the end, with the license
#     written in their package (/var/lib/opkg/info/<package>.control), without text. A manually installed access module
#     appears without the package name ("Access module"), with its version and license: the image does not show access module
#     names. The module is recognized by its shape, without any name written here: the category from the
#     package name (Components/HdsPachete.py, categorie_din_nume) or a script of module types placed by the package in /etc/init.d
#     (Components/HdsInterfeteCam.py, feluri_din_nume and e_script_modul), as in module management;
#   - "good": otherwise.
#
# THREAD: lista.json (about 80 KB) and package state (130 KB of status and control files of new packages) are read
# on a thread; cereStare() returns the last result, without waiting, and listaTinuta() gives the list read by the
# thread (on the enigma2 thread only a stat()). The list is kept until its date or size changes; the state is read
# again when the date or size of status, /etc/image-version or the list changes (three stat() on the enigma2 thread),
# so an installed or removed package is seen at the next opening. License texts are unpacked on demand, one by one:
# the one shown (textePentru() reads nothing, partiText() reads a single text).
#
# The module imports nothing from enigma2 on load: PC tests provide their paths.

import gzip
import io
import json
import os
import re
import threading
import time
import zlib

DOSAR = "/usr/share/hdsatelit/licente"
NUME_LISTA = "lista.json"
DOSAR_TEXTE = "texte"
IMAGE_VERSION = "/etc/image-version"
OPKG_STATUS = "/var/lib/opkg/status"
OPKG_INFO = "/var/lib/opkg/info"
# startup script folder, where access module packages place their type scripts
DOSAR_SCRIPTURI = "/etc/init.d"
# format of the access module category in the package name (enigma2-plugin-<category>-<name>), same
# as TIPAR_CATEGORIE_ACCES in Components/HdsPachete.py, for when that module cannot be loaded (PC probes)
_FORMA_ACCES = re.compile(r"^enigma2-plugin-[a-z]+cams-")
# maximum amount read from a package's file list (info/<package>.list)
MAX_LISTA_PACHET = 1024 * 1024
FORMAT = 1
# source code address when the list is missing (otherwise the one written in the list at build time, HDS_SURSA_ADRESA)
SURSA_IMPLICITA = "https://hdsatelit.com/codul-sursa/"

MAX_LISTA = 4 * 1024 * 1024
MAX_TEXT = 512 * 1024
MAX_STATUS = 4 * 1024 * 1024
# maximum number of rows for a part of a license text on screen: ScrollLabel holds at most ~64 pages, and setText
# passes the text through the surrogate filter on the enigma2 thread (a smaller part, a shorter slice)
RANDURI_PARTE = 300
# package status is read again even without file changes, after this many seconds (control files of new
# packages do not have stat in the key)
VARSTA_STARE = 600.0
# previous name and version limits on the list row, unused: the row shows the full text and, when it doesn't
# fit, scrolls (lib/gui/elabel.h)
MAX_NUME_RAND = 40
MAX_VERSIUNE_RAND = 18
# license expression on the list row; a longer one is replaced by the class name (the full expression is below the list)
MAX_LICENTA_RAND = 34
# number of package names written below the list (the rest are counted)
MAX_PACHETE_RAND = 3

ID_TEXT = re.compile(r"[0-9a-f]{16}\Z")
NUME_PACHET = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+._-]{0,127}$")
# a long hex hash in a license filename (e.g., source commit): tells the user nothing
HASH_IN_NUME = re.compile(r"[-_.]?[0-9a-f]{20,}[-_.]?")

STARE_BUNA = "buna"
STARE_LIPSA = "lipsa"
STARE_STRICATA = "stricata"
STARE_VECHE = "veche"
# the list has not yet been read by the thread (screen and page show "Reading...")
STARE_CITESTE = "se_citeste"

CLASE = ("fara", "permisiva", "binar", "copyleft-slab", "copyleft", "necunoscuta", "inchisa")

# recipes made by us, for lists made before the al_nostru sign in lista.json
RETETE_NOASTRE = ("enigma2-hdsatelit", "hds-navigator", "hds-ocr", "hdsatelit-bootlogo", "hdsatelit-netguard",
	"hdsatelit-skin", "hdsatelit-watchdog")
RETETA_ENIGMA2 = "enigma2-hdsatelit"
# license identifiers shown to the user with one word (data in the list remains unchanged)
LICENTE_INCHISE = ("CLOSED", "Proprietary")

# image languages: component, font, and list texts are in all of them
LIMBI = ("cs", "de", "en", "es", "fr", "hu", "it", "nl", "pl", "pt", "ro", "ru", "tr")


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: table texts are translated upon use."""
	return text


# short class name, on the list row and web page
NUME_CLASA = {
	"fara": N_("liberă, fără condiții"),
	"permisiva": N_("liberă"),
	"binar": N_("numai binar"),
	"copyleft-slab": N_("LGPL sau MPL"),
	"copyleft": N_("GPL"),
	"necunoscuta": N_("necunoscută"),
	"inchisa": N_("închisă"),
}

# ce inseamna clasa, in cuvinte simple
CE_INSEAMNA = {
	"fara": N_("Se poate folosi și da mai departe fără nicio condiție."),
	"permisiva": N_("Se poate folosi și da mai departe, cu textul licenței și numele autorilor."),
	"binar": N_("Se dă numai ca program gata făcut, așa cum l-a dat autorul."),
	"copyleft-slab": N_("Codul sursă al bibliotecii se dă mai departe, la adresa codului sursă."),
	"copyleft": N_("Codul sursă se dă mai departe, la adresa codului sursă."),
	"necunoscuta": N_("Licența nu e în lista cunoscută."),
	"inchisa": N_("Program închis, fără cod sursă public."),
}

FEL_RETETA = "reteta"
FEL_COMPONENTA = "componenta"
FEL_FONT = "font"
FEL_LISTA = "lista"
FEL_PACHET = "pachet"


def _t(text):
	"""Translation of enigma2 (_ function from builtins), or the text itself if it does not exist (on PC)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _jurnal(text):
	print("[HdsLicente] %s" % text)


def limba():
	"""Interface language code (one of the LANGUAGES), "en" for a language without texts, "ro" if it cannot be determined."""
	try:
		from Components.Language import language
		cod = str(language.getLanguage() or "").split("_")[0].lower()
	except Exception:
		return "ro"
	return cod if cod in LIMBI else "en"


def textAutor():
	"""Top row stating whose image it is."""
	return _t("HD Satelit image: Monea Software for HD Satelit.")


# ------------------------------------------------------------------ lista.json

_lista = {"cheie": None, "date": None, "eroare": None}
_lacat_lista = threading.Lock()


def citesteLista(dosar=DOSAR):
	"""(date, error): list from <folder>/lista.json, held until its date or size changes.
	error = None | STARE_LIPSA | STARE_STRICATA."""
	cale = os.path.join(dosar, NUME_LISTA)
	try:
		st = os.stat(cale)
	except OSError:
		return None, STARE_LIPSA
	cheie = (cale, st.st_mtime, st.st_size)
	with _lacat_lista:
		if _lista["cheie"] == cheie:
			return _lista["date"], _lista["eroare"]
	date, eroare = None, None
	if st.st_size > MAX_LISTA:
		eroare = STARE_STRICATA
	else:
		try:
			with io.open(cale, "r", encoding="utf-8") as f:
				date = json.load(f)
			if not isinstance(date, dict) or date.get("format") != FORMAT or not isinstance(date.get("retete"), list):
				date, eroare = None, STARE_STRICATA
		except (IOError, OSError, ValueError) as e:
			_jurnal("lista nu se poate citi: %s" % e)
			date, eroare = None, STARE_STRICATA
	with _lacat_lista:
		_lista.update(cheie=cheie, date=date, eroare=eroare)
	return date, eroare


def listaTinuta(dosar=DOSAR):
	"""(date, error, ready) without reading the file: ready = False as long as the thread has not read the list or if the list has
	changed since then (date and error are then None). On the enigma2 thread it only performs a stat()."""
	cale = os.path.join(dosar, NUME_LISTA)
	try:
		st = os.stat(cale)
	except OSError:
		return None, STARE_LIPSA, True
	cheie = (cale, st.st_mtime, st.st_size)
	with _lacat_lista:
		if _lista["cheie"] == cheie:
			return _lista["date"], _lista["eroare"], True
	return None, None, False


def uitaLista():
	with _lacat_lista:
		_lista.update(cheie=None, date=None, eroare=None)


# ------------------------------------------------------------------ status: current build and packages

def buildAcum(cale=IMAGE_VERSION):
	"""version= from /etc/image-version, or ""."""
	try:
		with io.open(cale, "r", encoding="utf-8", errors="replace") as f:
			for rand in f:
				if rand.startswith("version="):
					return rand.strip().split("=", 1)[1]
	except (IOError, OSError):
		pass
	return ""


def pacheteInstalate(cale=OPKG_STATUS):
	"""{package: version} for packages with "Status: install ... installed" from opkg status, or None."""
	try:
		if os.path.getsize(cale) > MAX_STATUS:
			return None
		with io.open(cale, "r", encoding="utf-8", errors="replace") as f:
			text = f.read()
	except (IOError, OSError):
		return None
	rez = {}
	for bloc in text.split("\n\n"):
		pachet = versiune = stare = None
		for rand in bloc.split("\n"):
			if rand.startswith("Package:"):
				pachet = rand[8:].strip()
			elif rand.startswith("Version:"):
				versiune = rand[8:].strip()
			elif rand.startswith("Status:"):
				stare = rand[7:].split()
		if pachet and stare and stare[-1] == "installed":
			rez[pachet] = versiune or ""
	return rez


def licentaPachet(pachet, dosar=OPKG_INFO):
	"""License: field from the installed package's control file, or ""."""
	if not NUME_PACHET.match(pachet or ""):
		return ""
	try:
		with io.open(os.path.join(dosar, pachet + ".control"), "r", encoding="utf-8", errors="replace") as f:
			for rand in f:
				if rand.startswith("License:"):
					return rand[8:].strip()
	except (IOError, OSError):
		pass
	return ""


def _felurileAcces(scripturi):
	"""Access module types from the script folder (Components/HdsInterfeteCam.py, feluri_din_nume), or []
	when the folder is not read or that module cannot be loaded."""
	try:
		nume = os.listdir(scripturi)
	except OSError:
		return []
	try:
		from Components.HdsInterfeteCam import feluri_din_nume
	except Exception:
		return []

	def legatura(n):
		cale = os.path.join(scripturi, n)
		try:
			return os.readlink(cale) if os.path.islink(cale) else None
		except OSError:
			return None
	try:
		return feluri_din_nume(nume, legatura)
	except Exception as e:
		_jurnal("felurile modulelor: %s" % e)
		return []


def esteModulAcces(pachet, info=OPKG_INFO, feluri=None):
	"""A package of an access module: by category from the name (Components/HdsPachete.py, categorie_din_nume)
	or by a script of a module type (types, from _accessTypes) put by it in DOSAR_SCRIPTURI (list of its files from
	info/<package>.list has receiver paths). Without any module name in the code."""
	pachet = pachet or ""
	try:
		from Components.HdsPachete import categorie_din_nume
		if categorie_din_nume(pachet) == "acces":
			return True
	except Exception:
		if _FORMA_ACCES.match(pachet):
			return True
	if not feluri or not NUME_PACHET.match(pachet):
		return False
	try:
		from Components.HdsInterfeteCam import e_script_modul
	except Exception:
		return False
	try:
		with io.open(os.path.join(info, pachet + ".list"), "r", encoding="utf-8", errors="replace") as f:
			text = f.read(MAX_LISTA_PACHET)
	except (IOError, OSError):
		return False
	for rand in text.split("\n"):
		cale = rand.split("\t", 1)[0].strip()
		if cale.rsplit("/", 1)[0] == DOSAR_SCRIPTURI and e_script_modul(cale.rsplit("/", 1)[-1], feluri):
			return True
	return False


def stare(lista, eroare, build, instalate, info=OPKG_INFO, scripturi=DOSAR_SCRIPTURI):
	"""{"state", "build_lista", "build_acum", "pachete_noi": [{"name", "version", "license", "access"}]}.
	installed = {package: version} from now, or None (unread): then packages are not compared. access = package is an
	access module (esteModulAcces): on screen and web page it appears without its name."""
	rez = {"stare": STARE_BUNA, "build_lista": "", "build_acum": build or "", "pachete_noi": []}
	if eroare or lista is None:
		rez["stare"] = eroare or STARE_LIPSA
		return rez
	rez["build_lista"] = lista.get("build") or ""
	if build and rez["build_lista"] != build:
		rez["stare"] = STARE_VECHE
	if instalate is not None:
		la_construire = set(lista.get("instalate") or [])
		noi = sorted(set(instalate) - la_construire)
		feluri = _felurileAcces(scripturi) if noi else []
		for pachet in noi:
			rez["pachete_noi"].append({"nume": pachet, "versiune": instalate[pachet],
				"licenta": licentaPachet(pachet, info), "acces": esteModulAcces(pachet, info, feluri)})
		if rez["pachete_noi"]:
			rez["stare"] = STARE_VECHE
	return rez


def _semn(cale):
	"""(date, size) of a file, or None if missing: changes when the file is rewritten"""
	try:
		st = os.stat(cale)
	except OSError:
		return None
	return (st.st_mtime, st.st_size)


class _Cititor(object):
	"""Reading status (build, opkg status, new package licenses) on a thread; one thread at a time. Result is kept
	as long as status, /etc/image-version and lista.json have the same date and size (at most VARSTA_STARE)."""

	def __init__(self):
		self.lacat = threading.Lock()
		self.fir = None
		self.rezultat = None
		self.cand = 0.0
		self.cai = None
		self.semne = None

	def cere(self, dosar, image_version, status, info, din_nou=False):
		cai = (dosar, image_version, status, info)
		semne = (_semn(status), _semn(image_version), _semn(os.path.join(dosar, NUME_LISTA)))
		with self.lacat:
			proaspat = (self.rezultat is not None and self.cai == cai and self.semne == semne
				and time.time() - self.cand < VARSTA_STARE)
			if proaspat and not din_nou:
				return self.rezultat, False
			if self.fir is None:
				self.fir = threading.Thread(target=self._citeste, args=cai + (semne,), name="HdsLicente")
				self.fir.daemon = True
				self.fir.start()
			return (self.rezultat if self.cai == cai else None), True

	def _citeste(self, dosar, image_version, status, info, semne):
		try:
			lista, eroare = citesteLista(dosar)
			rez = stare(lista, eroare, buildAcum(image_version), pacheteInstalate(status), info)
		except Exception as e:
			_jurnal("starea nu se poate citi: %s" % e)
			rez = {"stare": STARE_STRICATA, "build_lista": "", "build_acum": "", "pachete_noi": []}
		with self.lacat:
			self.rezultat = rez
			self.cand = time.time()
			self.cai = (dosar, image_version, status, info)
			self.semne = semne
			self.fir = None


_cititor = _Cititor()


def cereStare(din_nou=False, dosar=DOSAR, image_version=IMAGE_VERSION, status=OPKG_STATUS, info=OPKG_INFO):
	"""(status or None, se_citeste): last status read; starts reading on thread if files changed, if missing
	or requested again. None as long as the first read is not finished."""
	return _cititor.cere(dosar, image_version, status, info, din_nou)


# ------------------------------------------------------------------ list rows

def _scurtat(text, cat):
	text = text or ""
	return text if len(text) <= cat else text[:cat - 3].rstrip() + "..."


def licentaOm(expresie):
	"""License expression with CLOSED and Proprietary written as "closed" and Commercial as "commercial" (on screen and page;
	data remains unchanged)."""
	def cuvant(m):
		atom = m.group(0)
		if atom.startswith("LicenseRef-"):
			atom = atom[len("LicenseRef-"):]
		if atom in LICENTE_INCHISE or atom.startswith("Proprietary"):
			return _t("închisă")
		if atom.startswith("Commercial"):
			return _t("comercială")
		return atom
	return re.sub(r"[^\s()&|;]+", cuvant, expresie or "")


def _licentaRand(expresie, clasa):
	"""License on the list row: expression for the user, or class name when the expression is long. A package installed after
	build has no class (license is the one written in the package): its expression remains full (the row scrolls)."""
	text = licentaOm(expresie)
	if len(text) <= MAX_LICENTA_RAND:
		return text
	if clasa not in NUME_CLASA or clasa == "necunoscuta":
		return text
	return _t(NUME_CLASA[clasa])


def _scurt(nume, versiune, licenta, clasa, cu_prefix=""):
	stanga = ("%s%s %s" % (cu_prefix, nume or "", versiune or "")).strip()
	return "%s  ·  %s" % (stanga, _licentaRand(licenta, clasa))


def _textLimba(valoare, lb):
	if isinstance(valoare, dict):
		return valoare.get(lb) or valoare.get("en") or valoare.get("ro") or ""
	return valoare or ""


def _alNostru(r):
	if "al_nostru" in r:
		return bool(r.get("al_nostru"))
	return (r.get("nume") or "") in RETETE_NOASTRE


def _textePereche(r):
	return [t for t in r.get("texte") or [] if isinstance(t, list) and len(t) == 2]


def _randuriPachete(pachete_noi):
	"""Rows for packages installed after build. An access module (access=True) appears as "Access module", without
	the package name and not in the id (the id goes into web page links), with its version and license."""
	rez = []
	module = 0
	for p in pachete_noi or []:
		licenta = p.get("licenta") or ""
		detaliu = _t("Instalat după construirea imaginii. Licența e cea scrisă în pachet, fără textul ei.")
		if licenta:
			explicatie = _t("Pachetul a fost instalat după construirea imaginii. Licența scrisă în el: %s.") % licenta
		else:
			detaliu += " " + _t("Pachetul nu scrie ce licență are.")
			explicatie = _t("Pachetul a fost instalat după construirea imaginii și nu scrie ce licență are.")
		if p.get("acces"):
			module += 1
			nume, id_rand = _t("Modul de acces"), "p:modul-acces-%d" % module
		else:
			nume, id_rand = p["nume"], "p:%s" % p["nume"]
		rez.append({
			"id": id_rand, "fel": FEL_PACHET, "nume": nume, "versiune": p.get("versiune") or "",
			"licenta": licenta, "licenta_om": licenta or _t("nescrisă în pachet"), "clasa": "", "texte": [],
			"scurt": _scurt(nume, p.get("versiune") or "", licenta or _t("nescrisă în pachet"), ""),
			"detaliu": detaliu, "explicatie": explicatie,
		})
	return rez


def randuri(lista, pachete_noi=None, lb=None):
	"""Screen and web page lines: downloaded OCR models, recipes (alphabetical), components from manufacturer
	packages, fonts, channel lists and, at the end, packages installed after build (_packageLines). Each line:
	id, type, name, version, license (entire expression), licenta_om (same, with words instead of CLOSED),
	class, short (line text from list), detail (line below list), texts ([name, id]), explanation (what OK shows
	when it has no texts)."""
	lb = lb or limba()
	rez = []
	# OCR models downloaded after build (Components/HdsOcrModele.py): Apache-2.0, hds-ocr-modele recipe texts
	texte_modele = []
	for r in (lista or {}).get("retete") or []:
		if r.get("nume") == "hds-ocr-modele":
			texte_modele = _textePereche(r)
	try:
		from Components.HdsOcrModele import licenteDescarcate
		descarcate = licenteDescarcate()
	except Exception:
		descarcate = []
	for m in descarcate:
		nume = "hds-ocr-modele-%s" % m["model"]
		detaliu = _t("Modelul OCR pentru %s, descărcat după construirea imaginii. Licența: %s.") % (m["nume"], m["licenta"])
		rez.append({"id": "o:%s" % m["model"], "fel": FEL_PACHET, "nume": nume, "versiune": m["commit"][:8],
			"licenta": m["licenta"], "licenta_om": m["licenta"], "clasa": "permisiva", "texte": texte_modele,
			"scurt": _scurt(nume, m["commit"][:8], m["licenta"], "permisiva"), "detaliu": detaliu,
			"explicatie": "" if texte_modele else detaliu})
	if not lista:
		return rez + _randuriPachete(pachete_noi)
	fonturi_pe_reteta = {}
	for f in lista.get("fonturi") or []:
		if f.get("reteta"):
			fonturi_pe_reteta.setdefault(f["reteta"], []).append(f.get("nume") or "")
	for r in lista.get("retete") or []:
		clasa = r.get("clasa") if r.get("clasa") in CLASE else "necunoscuta"
		licenta = " ; ".join(r.get("licente") or [])
		pachete = r.get("pachete") or []
		nume = r.get("nume") or ""
		if _alNostru(r):
			if nume == RETETA_ENIGMA2:
				cine = _t("Interfața receptorului: enigma2, schimbat de Monea Software pentru HD Satelit.")
			else:
				cine = _t("Făcut de Monea Software pentru HD Satelit.")
			if clasa == "inchisa":
				ce_inseamna = _t("Făcut de Monea Software pentru HD Satelit, fără cod sursă public.")
			else:
				ce_inseamna = "%s %s" % (_t(CE_INSEAMNA[clasa]), cine)
		else:
			ce_inseamna = _t(CE_INSEAMNA[clasa])
		detaliu = "%s %s. %s" % (_t("Licența:"), licentaOm(licenta) or "-", ce_inseamna)
		for font in fonturi_pe_reteta.get(nume, []):
			detaliu += " " + _t("Fontul și licența lui sunt la rândul „Font: %s”.") % font
		if pachete and pachete != [nume]:
			if len(pachete) <= MAX_PACHETE_RAND:
				detaliu += " " + _t("Pachete: %s.") % ", ".join(pachete)
			else:
				detaliu += " " + _t("Pachete: %d (primele: %s).") % (len(pachete),
					", ".join(pachete[:MAX_PACHETE_RAND]))
		rez.append({
			"id": "r:%s" % nume, "fel": FEL_RETETA, "nume": nume, "versiune": r.get("versiune") or "",
			"licenta": licenta, "licenta_om": licentaOm(licenta), "clasa": clasa, "texte": _textePereche(r),
			"scurt": _scurt(nume, r.get("versiune") or "", licenta, clasa),
			"detaliu": detaliu, "explicatie": "" if _textePereche(r) else detaliu,
		})
	for fel, grup, prefix in ((FEL_COMPONENTA, "componente", "c"), (FEL_FONT, "fonturi", "f"),
			(FEL_LISTA, "liste", "l")):
		for i, c in enumerate(lista.get(grup) or []):
			clasa = c.get("clasa") if c.get("clasa") in CLASE else "necunoscuta"
			ce = _textLimba(c.get("ce"), lb)
			licenta = c.get("licenta") or ""
			detaliu = "%s %s %s." % (ce, _t("Licența:"), licentaOm(licenta) or "-")
			if fel == FEL_FONT:
				if c.get("fisier"):
					detaliu += " " + c["fisier"]
				explicatie = "%s\n\n%s %s\n%s %s" % (ce, _t("Licența:"), licentaOm(licenta) or "-", _t("Fișierul:"),
					c.get("fisier") or "-")
				scurt = _scurt(c.get("nume") or "", "", licenta, clasa, _t("Font:") + " ")
			else:
				if c.get("pachet"):
					detaliu += " " + _t("În pachetul %s.") % c["pachet"]
				explicatie = "%s\n\n%s %s\n%s %s\n%s %s" % (ce, _t("Licența:"), licentaOm(licenta) or "-",
					_t("Fișierul:"), c.get("fisier") or "-", _t("Pachetul:"), c.get("pachet") or "-")
				if fel == FEL_COMPONENTA and c.get("pachet"):
					scurt = "%s  (%s)" % (_scurt(c.get("nume") or "", "", licenta, clasa), _t("în pachetul fabricantului"))
				elif fel == FEL_COMPONENTA:
					# brought by the image, not the manufacturer (mpegts.js, the TV page wasm decoder in the browser)
					scurt = _scurt(c.get("nume") or "", "", licenta, clasa)
				else:
					scurt = _scurt(c.get("nume") or "", "", licenta, clasa, _t("Listă:") + " ")
			if clasa == "inchisa":
				explicatie += "\n\n" + _t("Program închis, dat fără textul unei licențe.")
			rez.append({
				"id": "%s:%d" % (prefix, i), "fel": fel, "nume": c.get("nume") or "", "versiune": "",
				"licenta": licenta, "licenta_om": licentaOm(licenta), "clasa": clasa, "texte": _textePereche(c),
				"scurt": scurt, "detaliu": detaliu, "explicatie": explicatie,
			})
	return rez + _randuriPachete(pachete_noi)


def cauta(randuri_lista, id_rand):
	for r in randuri_lista:
		if r["id"] == id_rand:
			return r
	return None


# ------------------------------------------------------------------ texts

def citesteText(id_text, dosar=DOSAR):
	"""License text <id_text> (str), or None if the id is not good, missing, too large or broken. The id is
	strictly verified (16 hex, nothing after), so the path remains in the text folder."""
	if not isinstance(id_text, str) or not ID_TEXT.match(id_text):
		return None
	cale = os.path.join(dosar, DOSAR_TEXTE, id_text + ".gz")
	try:
		with gzip.open(cale, "rb") as g:
			octeti = g.read(MAX_TEXT + 1)
	except (IOError, OSError, EOFError, ValueError, zlib.error):
		return None
	if len(octeti) > MAX_TEXT:
		return None
	for codare in ("utf-8", "latin-1"):
		try:
			text = octeti.decode(codare)
			break
		except UnicodeDecodeError:
			continue
	return text.replace("\r\n", "\n").replace("\r", "\n").replace("\f", "\n").replace("\t", "    ")


def numeText(nume):
	"""name of a text for the user: generic SPDX texts (generic_GPL-2.0-only) carry the license name, and a long hex
	hash from the name (source commit) is removed"""
	nume = nume or ""
	if nume.startswith("generic_"):
		nume = nume[8:]
	curat = " ".join(HASH_IN_NUME.sub(" ", nume).split())
	return curat or nume


def textePentru(rand):
	"""[(name for user, id)] texts of a row, without reading any."""
	return [(numeText(n), i) for n, i in _textePereche(rand)]


def bucati(text):
	"""Text divided into parts of at most RANDURI_PARTE lines (at least one part)."""
	randuri_text = text.split("\n")
	parti_text = ["\n".join(randuri_text[i:i + RANDURI_PARTE]).strip("\n")
		for i in range(0, len(randuri_text), RANDURI_PARTE)]
	return parti_text or [""]


def partiText(id_text, dosar=DOSAR):
	"""Parts of a single text (read now), or [explanation] if the text is missing from the image."""
	text = citesteText(id_text, dosar)
	if text is None:
		return [_t("Textul acestei licențe lipsește din imagine.")]
	return bucati(text)


def explicatieFaraText(rand):
	"""What is shown at OK on a row without license texts (same text on TV and web page)."""
	if rand.get("explicatie"):
		return rand["explicatie"]
	if rand.get("fel") == FEL_PACHET:
		if rand.get("licenta"):
			return _t("Pachetul a fost instalat după construirea imaginii. Licența scrisă în el: %s.") % rand["licenta"]
		return _t("Pachetul a fost instalat după construirea imaginii și nu scrie ce licență are.")
	if rand.get("clasa") == "inchisa":
		return _t("Program închis, dat fără textul unei licențe.")
	return _t("Textul acestei licențe lipsește din imagine.")


def parti(rand, dosar=DOSAR):
	"""All parts of a row's texts: [(label, text)] (PC probes; screen reads only the shown text). A row without
	texts gives a single part with the explanation."""
	rez = []
	for nume, id_text in textePentru(rand):
		bucatile = partiText(id_text, dosar)
		for j, bucata in enumerate(bucatile):
			rez.append((nume if len(bucatile) == 1 else "%s (%d/%d)" % (nume, j + 1, len(bucatile)), bucata))
	if not rez:
		rez.append(("", explicatieFaraText(rand)))
	return rez


def linieParte(nume, k, n, j=0, m=1):
	"""Top line of the text: which text (k of n), its name and the part (j of m) when the text is split."""
	if m > 1:
		nume = "%s (%d/%d)" % (nume, j + 1, m)
	if n > 1:
		return _t("Textul %d din %d: %s") % (k + 1, n, nume)
	return nume


# ------------------------------------------------------------------ top texts

def numeBuild(build):
	"""build from /etc/image-version (0, version digits, then year, month, day, hour and minute of commit) in
	human-readable format: version with dots and date "day.month.year hour:minute"; otherwise unchanged. Version digits
	are one per part (16 digits in total) or, when a part exceeds 9, two per part (19 digits, 0.3.10)."""
	m = re.match(r"^0(\d)(\d)(\d)(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})$", build or "") or \
		re.match(r"^0(\d{2})(\d{2})(\d{2})(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})$", build or "")
	if not m:
		return build or "-"
	v = m.groups()
	return "%d.%d.%d (%s.%s.%s %s:%s)" % (int(v[0]), int(v[1]), int(v[2]), v[5], v[4], v[3], v[6], v[7])


def texteSus(lista, st, lb=None):
	"""(text, detail): list status in simple words (at most two rows and at the largest font sizes; for an old
	list only what changed) and source code address (one row)."""
	if st is not None and st.get("stare") == STARE_CITESTE:
		return _t("Se citește lista licențelor..."), ""
	if lista is None:
		text = _t("Lista licențelor lipsește din această imagine.")
		if st is not None and st.get("stare") == STARE_STRICATA:
			text = _t("Lista licențelor din această imagine nu se poate citi.")
		return text, _t("Codul sursă și licențele: %s") % SURSA_IMPLICITA
	if st is not None and st.get("stare") == STARE_VECHE:
		parti_text = []
		if st.get("build_acum") and st.get("build_lista") != st.get("build_acum"):
			parti_text.append(_t("Lista e de la %s, receptorul are %s.") % (numeBuild(st.get("build_lista")),
				numeBuild(st.get("build_acum"))))
		noi = len(st.get("pachete_noi") or [])
		if noi:
			parti_text.append(_t("Pachete instalate după construire: %d, la sfârșitul listei.") % noi)
		text = " ".join(parti_text) or _t("Programele din imagine și licențele lor.")
	else:
		# manufacturer components: those with a package (excluding mpegts.js and wasm decoder, brought by the image)
		text = _t("Programele din imagine și licențele lor. Programe: %d, componente ale fabricantului: %d, fonturi: %d.") % (
			len(lista.get("retete") or []), len([c for c in lista.get("componente") or [] if c.get("pachet")]),
			len(lista.get("fonturi") or []))
	adresa = lista.get("sursa") or SURSA_IMPLICITA
	detaliu = _t("Codul sursă al versiunii %s: %s") % (lista.get("versiune") or "-", adresa)
	return text, detaliu


def randFaraLista():
	"""List row when the license list is missing or broken: where the licenses are."""
	return _t("Licențele programelor din imagine sunt și la adresa de mai sus.")
