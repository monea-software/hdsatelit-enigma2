# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsEcranePornire.py: boot screen data and commands (picture set by enigma2.sh with showiframe
# /usr/share/backdrop.mvi, before the interface starts). Same source for the TV screen
# (Screens/HdsEcranPornire.py) and for the web interface (HdsWebControl/ecran_pornire_web.py).
#
# The gallery is installed by the hdsatelit-bootlogo recipe in /usr/share/hdsatelit/ecrane-pornire/: one .mvi for each screen
# (supplements come from the feed on small flash), feed.json with package names,
# ecrane.json (groups, screens, default screen and "replacements": screen removed from gallery -> the one taking
# its place) and mici/<id>.jpg, previews of 480x270. Pictures have no text: the line with sites and image version is
# written on OSD, over the picture, at boot (Components/HdsSemnaturaPornire.py). Same for the user's picture: it is brought
# to 1920x1080 and encoded without any line written in it.
#
# Rules:
# 1. Bytes received from network are not written over /usr/share/backdrop.mvi. Uploaded image is first written to its
#    folder (/etc/enigma2/hdsatelit/ecrane-mele/), converted there, and only the resulting .mvi file is placed in the
#    active screen location via write + os.replace (a power outage in the middle leaves the old file intact, not a
#    half-written one that would stop the receiver at the logo).
# 2. No name received from network enters a path. Only identifiers from [a-z0-9-] are accepted, and the constructed
#    path is verified at the end with os.path.realpath to ensure it stays within its folder.
# 3. Flash memory does not fill up: before receiving an image, free space is checked, at most MAX_PROPRII custom
#    screens are kept, and the source image is kept only if small.
# 4. Setting a screen does not restart the interface and does not touch showiframe (see aplica() and note next to it).
# 5. Gallery selection is kept independently of opkg in ecrane-pastrate, next to settings. The recipe also saves the old
#    version selection during the first migration. verificaLaPornire() restores the background after an update, without network.
# 6. Gallery screens can be deleted to free up space (not the default screen, nor the one currently set or chosen).
#    Files (.mvi and thumbnail) are deleted from disk, and the ID is remembered in ecrane-sterse.json, next to the
#    selection: a package update brings them back, and verificaLaPornire() deletes them again. "Reset" clears the
#    list; feed screens become visible immediately and are downloaded upon selection. Their thumbnails and
#    kept copies of user choices are not deleted.
# 7. Without internet, choosing a supplement remains in ecran-pornire-asteptare.json. A separate thread retries at one
#    minute and after reboot. The download does not hold the gallery's common lock and does not block the interface.
#
# Group and screen names: in ecrane.json in Romanian (and English, for those reading the file); on TV they are translated into
# the interface language like any text (_t on the Romanian name, NUME_GALERIE shows them to xgettext), and the web page, which
# is in Romanian, takes them as Romanian.

from __future__ import absolute_import

import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import threading
import time

# ------------------------------------------------------------------ disk locations
CALE_GALERIE = "/usr/share/hdsatelit/ecrane-pornire"
CALE_GALERIE_MICI = CALE_GALERIE + "/mici"
CALE_LISTA = CALE_GALERIE + "/ecrane.json"
CALE_ACTIV = "/usr/share/backdrop.mvi"
CALE_PROPRII = "/etc/enigma2/hdsatelit/ecrane-mele"
CALE_ALES = "/etc/enigma2/hdsatelit/ecran-pornire-ales.json"

# screen set by recipe as /usr/share/backdrop.mvi, when ecrane.json does not specify another
IMPLICIT = "grila"

# ------------------------------------------------------------------ limits (and why so much)
# User picture: 8 MB. A phone picture of 12 megapixels in JPG is 3-6 MB, and a PNG of 1920x1080 is 1,3-2,8 MB. More is
# pointless: the image is scaled to 1920x1080 anyway, and the request body stays in the enigma2 process memory until
# fully read. The rest of the routes remain at 64 KB.
MAX_POZA = 8 * 1024 * 1024
# Below this, it cannot be a real image (the header alone is larger).
MIN_POZA = 128
# Decompression bomb: a 100-byte PNG can declare 60000x60000 and fill decoder memory. Max supported
# side; 10000 pixels covers any commercial camera.
MAX_LATURA = 10000
# How many custom screens to keep (receiver flash memory is small).
MAX_PROPRII = 6
# Maximum JPEG markers read while searching for picture size (see masuraPoza).
MAX_PASI_JPEG = 2000
# Source image is kept (to be able to recreate the screen) only if below this.
MAX_POZA_PASTRATA = 1024 * 1024
# Below this free space, nothing is received: a full rootfs stops the receiver entirely, not just this function.
MIN_SPATIU_LIBER = 20 * 1024 * 1024

_ID_BUN = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
SURSE = ("galerie", "propriu")
CONTRIBUTOR_ECHIPA = "echipa-hdsatelit"


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself on PC."""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def N_(text):
	"""Mark a text for xgettext (--keyword=N_) without translating it now."""
	return text


# Romanian names of groups and screens from ecrane.json (hdsatelit-bootlogo recipe), so xgettext puts them in po/*.po;
# when displayed they pass through _t. A new group or screen in the gallery is added here too.
NUME_GALERIE = (
	N_("Logo"), N_("Natură"), N_("Peisaje"), N_("Flori"), N_("Sărbători"), N_("Univers"), N_("Animale"),
	N_("Picturi"),
	N_("Grilă"), N_("Unde"), N_("Orbită"), N_("Auroră"), N_("Antenă"), N_("Fibre"), N_("Valuri"), N_("Particule"),
	N_("Fagure"), N_("Circuit"), N_("Pădure"), N_("Cascadă"), N_("Toamnă"), N_("Primăvară"), N_("Plajă"),
	N_("Munți"), N_("Lac de munte"), N_("Deșert"), N_("Lavandă"), N_("Trandafiri"), N_("Orhidee"),
	N_("Cireș înflorit"), N_("Lalele"), N_("Crăciun"), N_("Sat de iarnă"), N_("Paște"), N_("Inel orbital"),
	N_("Calea Lactee"), N_("Pisoi"), N_("Cățeluș"), N_("Vulpe"), N_("Căprioară"), N_("Pictură"), N_("Acuarelă"),
)


def _ro(d):
	"""Romanian name of a group or screen from ecrane.json (the ID if missing)."""
	return d.get("ro") or d["id"]


def _inLimba(d, limba):
	"""Name from a language written in ecrane.json ("ro", "en"), otherwise the Romanian one."""
	return d.get(limba) or _ro(d)


# ------------------------------------------------------------------ cai sigure
def _idBun(text):
	return isinstance(text, str) and bool(_ID_BUN.match(text))


# realpath of our folders, once per folder (lista() requests dozens of paths every time the screen is drawn)
_RADACINI = {}


def _radacina(dosar):
	r = _RADACINI.get(dosar)
	if r is None:
		r = _RADACINI[dosar] = os.path.realpath(dosar)
	return r


def _inDosar(dosar, nume):
	"""Path folder/name, but only if after realpath it actually stays in the folder. Otherwise None."""
	cale = os.path.join(dosar, nume)
	try:
		real = os.path.realpath(cale)
		radacina = _radacina(dosar)
	except OSError:
		return None
	if real != radacina and not real.startswith(radacina + os.sep):
		return None
	return cale


def caleEcran(sursa, id_ecran):
	""".mvi file of a screen, or None if source/id are invalid or file does not exist."""
	if sursa == "comunitate" and _galerieSigle is not None:
		if not _galerieSigle._id(id_ecran):
			return None
		try:
			return next((_galerieSigle.localPath(i) for i in _galerieSigle.downloaded()
				if i["id"] == id_ecran and i["role"] == "backdrop"), None)
		except (OSError, _galerieSigle.GalleryError):
			return None
	if sursa not in SURSE or not _idBun(id_ecran):
		return None
	if sursa == "galerie":
		pastrat = _calePastrat(id_ecran)
		if pastrat and os.path.isfile(pastrat):
			return pastrat
	dosar = CALE_GALERIE if sursa == "galerie" else CALE_PROPRII
	cale = _inDosar(dosar, id_ecran + ".mvi")
	if cale is None or not os.path.isfile(cale):
		return None
	return cale


def _calePastrat(id_ecran):
	if not _idBun(id_ecran):
		return None
	return _inDosar(os.path.join(os.path.dirname(CALE_ALES), "ecrane-pastrate"), id_ecran + ".mvi")


def _pachetFeed(id_ecran):
	"""Name comes only from the catalog installed by the image, never from a web request."""
	if not _idBun(id_ecran):
		return None
	try:
		with open(os.path.join(CALE_GALERIE, "feed.json"), encoding="utf-8") as f:
			feed = json.load(f)
	except (OSError, ValueError):
		return None
	nume = "hdsatelit-ecrane-pornire-" + id_ecran
	return nume if isinstance(feed, dict) and feed.get(id_ecran) == nume else None


def _caleAsteptareFeed():
	return os.path.join(os.path.dirname(CALE_ALES), "ecran-pornire-asteptare.json")


def _dateAsteptareFeed():
	try:
		with open(_caleAsteptareFeed(), encoding="utf-8") as f:
			date = json.load(f)
		ident = date.get("id") if isinstance(date, dict) else None
		return date if _pachetFeed(ident) else None
	except (OSError, ValueError):
		return None


def _asteptareFeed():
	return (_dateAsteptareFeed() or {}).get("id")


def _contextAlegere():
	# The separate community gallery can also change the background during download.
	sigla = _galerieSigle.status().get("roles", {}).get("backdrop") if _galerieSigle is not None else None
	return {"alegere": _ales(), "sigla": sigla}


def _scrieAsteptareFeed(ident):
	cale = _caleAsteptareFeed()
	if ident is None:
		try:
			os.unlink(cale)
		except FileNotFoundError:
			pass
		return
	os.makedirs(os.path.dirname(cale), exist_ok=True)
	with open(cale + ".nou", "w", encoding="utf-8") as f:
		json.dump({"id": ident, "context": _contextAlegere()}, f)
		f.flush()
		os.fsync(f.fileno())
	os.replace(cale + ".nou", cale)


def _instaleazaFeed(pachet):
	# Existing installer checks signatures, base, architecture, space, and opkg lock.
	from Components import HdsLimbaRestaurare
	return HdsLimbaRestaurare._instaleaza("/", [pachet], reinstaleaza=True)


_FIR_FEED = None
_ZAVOR_CERERI = threading.RLock()


def _reiaFeed():
	with _ZAVOR_CERERI:
		date = _dateAsteptareFeed()
		if date:
			if "context" in date and date["context"] != _contextAlegere():
				_scrieAsteptareFeed(None)
				return True, ""
			return aplica("galerie", date["id"])
	return True, ""


def _pornesteReluareFeed():
	"""A single background wait, including after reboot; does not hold the interface thread."""
	global _FIR_FEED
	if _FIR_FEED is not None and _FIR_FEED.is_alive():
		return
	def lucru():
		while True:
			threading.Event().wait(60)
			try:
				_reiaFeed()
			except Exception as eroare:
				print("[HdsEcranePornire] ecranul din feed asteapta: %s" % eroare)
	_FIR_FEED = threading.Thread(target=lucru, name="HdsEcranFeed", daemon=True)
	_FIR_FEED.start()


def caleMic(sursa, id_ecran):
	"""Preview thumbnail (JPG), or None. For custom screens, if the thumbnail made on the receiver is
	missing, the kept source image is returned (also a real image)."""
	if sursa == "comunitate" and _galerieSigle is not None:
		return _galerieSigle.localPreview(id_ecran)
	if sursa not in SURSE or not _idBun(id_ecran):
		return None
	if sursa == "galerie":
		cale = _inDosar(CALE_GALERIE_MICI, id_ecran + ".jpg")
		return cale if cale and os.path.isfile(cale) else None
	for nume in (id_ecran + "-mic.jpg", id_ecran + ".jpg", id_ecran + ".png"):
		cale = _inDosar(CALE_PROPRII, nume)
		if cale and os.path.isfile(cale):
			return cale
	return None


def tipulPozei(cale):
	"""MIME type of a preview, read from the first bytes (not by extension)."""
	try:
		with open(cale, "rb") as f:
			inceput = f.read(8)
	except OSError:
		return None
	fel = felPoza(inceput + b"\0" * MIN_POZA)
	if fel == "jpg":
		return "image/jpeg"
	if fel == "png":
		return "image/png"
	return None


# ------------------------------------------------------------------ list of screens
def _citesteDate():
	"""Entire ecrane.json, with verified fields: {"grupe", "ecrane", "implicit", "inlocuiri"}."""
	gol = {"grupe": [], "ecrane": [], "implicit": IMPLICIT, "inlocuiri": {}}
	try:
		with open(CALE_LISTA, "r", encoding="utf-8") as f:
			date = json.load(f)
	except (OSError, ValueError):
		return gol
	if not isinstance(date, dict):
		return gol
	grupe = [g for g in date.get("grupe", []) if isinstance(g, dict) and _idBun(g.get("id", ""))]
	ecrane = [e for e in date.get("ecrane", []) if isinstance(e, dict) and _idBun(e.get("id", ""))]
	implicit = date.get("implicit")
	inlocuiri = date.get("inlocuiri")
	if not isinstance(inlocuiri, dict):
		inlocuiri = {}
	return {
		"grupe": grupe,
		"ecrane": ecrane,
		"implicit": implicit if _idBun(implicit) else IMPLICIT,
		"inlocuiri": dict((k, v) for k, v in inlocuiri.items() if _idBun(k) and _idBun(v)),
	}


def _citesteLista():
	date = _citesteDate()
	return date["grupe"], date["ecrane"]


def implicit():
	"""Screen set by recipe, "Factory screen" (grid, if ecrane.json does not say otherwise). Reads only the list, does not search for
	the currently set screen."""
	return _citesteDate()["implicit"]


def _amprenta(cale):
	"""Size and a cheap summary of the file, so we know which screen is active without reading the whole gallery.
	Not cryptography: just to recognize the same file."""
	try:
		marime = os.path.getsize(cale)
		with open(cale, "rb") as f:
			cap = f.read(4096)
			if marime > 8192:
				f.seek(-4096, os.SEEK_END)
				coada = f.read(4096)
			else:
				coada = b""
	except OSError:
		return None
	h = hashlib.sha256()
	h.update(str(marime).encode("ascii"))
	h.update(cap)
	h.update(coada)
	return h.hexdigest()


def _ales():
	try:
		with open(CALE_ALES, "r", encoding="utf-8") as f:
			date = json.load(f)
	except (OSError, ValueError):
		return None
	if not isinstance(date, dict):
		return None
	if date.get("sursa") not in SURSE or not _idBun(date.get("id", "")):
		return None
	return date


def _scrieAles(sursa, id_ecran):
	a = _ales()
	if a is not None and a["sursa"] == sursa and a["id"] == id_ecran:
		return  # same choice: nothing to write to flash
	try:
		os.makedirs(os.path.dirname(CALE_ALES), exist_ok=True)
		nou = CALE_ALES + ".nou"
		with open(nou, "w", encoding="utf-8") as f:
			json.dump({"sursa": sursa, "id": id_ecran, "cand": int(time.time())}, f)
			f.flush()
			try:
				os.fsync(f.fileno())
			except OSError:
				pass
		os.replace(nou, CALE_ALES)
	except OSError:
		pass  # choice was still applied; we just can't remember it


# ------------------------------------------------------------------ screens deleted from gallery
def _caleSterse():
	"""ecrane-sterse.json, in the same folder as the choice (/etc/enigma2/hdsatelit): passes through both updates and
	the settings copy made during image writing."""
	return os.path.join(os.path.dirname(CALE_ALES), "ecrane-sterse.json")


def sterse():
	"""IDs of gallery screens deleted by the user, in order of deletion."""
	try:
		with open(_caleSterse(), "r", encoding="utf-8") as f:
			date = json.load(f)
	except (OSError, ValueError):
		return []
	ids = date.get("sterse") if isinstance(date, dict) else None
	if not isinstance(ids, list):
		return []
	rez = []
	for i in ids:
		if _idBun(i) and i not in rez:
			rez.append(i)
	return rez


def _scrieSterse(ids):
	cale = _caleSterse()
	try:
		if not ids:
			if os.path.exists(cale):
				os.remove(cale)
			return True
		os.makedirs(os.path.dirname(cale), exist_ok=True)
		nou = cale + ".nou"
		with open(nou, "w", encoding="utf-8") as f:
			json.dump({"sterse": ids}, f)
			f.flush()
			try:
				os.fsync(f.fileno())
			except OSError:
				pass
		os.replace(nou, cale)
		return True
	except OSError:
		return False


def _stergeFisiereleGaleriei(id_ecran):
	"""Deletes .mvi and thumbnail of a gallery screen. Returns how many bytes were freed."""
	ales = _ales()
	if ales and ales["sursa"] == "galerie" and ales["id"] == id_ecran:
		return 0
	eliberat = 0
	for dosar, nume in ((CALE_GALERIE, id_ecran + ".mvi"), (CALE_GALERIE_MICI, id_ecran + ".jpg")):
		if dosar == CALE_GALERIE_MICI and _pachetFeed(id_ecran):
			continue  # thumbnail remains available for selection from the feed
		cale = _inDosar(dosar, nume)
		if cale and os.path.isfile(cale):
			try:
				marime = os.path.getsize(cale)
				os.remove(cale)
				eliberat += marime
			except OSError:
				pass
	return eliberat


def _refuzStergereGalerie(id_ecran, date=None):
	"""Why the gallery screen cannot be deleted, or None if it can."""
	if date is None:
		date = _citesteDate()
	if id_ecran == date["implicit"]:
		return _t("Ecranul din fabrică nu se șterge: receptorul se întoarce la el când lipsește altul.")
	a = activ()
	if a is not None and a["sursa"] == "galerie" and a["id"] == id_ecran:
		return _t("Acesta este ecranul pus acum. Alege întâi altul, apoi șterge-l.")
	ales = _ales()
	if ales is not None and ales["sursa"] == "galerie" and ales["id"] == id_ecran:
		return _t("Acesta este ecranul ales. Alege întâi altul, apoi șterge-l.")
	return None


def laLoc():
	""""Reset deleted screens": forgets the list. What is still on disk is seen immediately; the rest returns with
	the next gallery package update. Returns (success, message)."""
	ids = sterse()
	if not ids:
		return False, _t("Nu ai șters niciun ecran din galerie.")
	if not _scrieSterse([]):
		return False, _t("Nu am putut scrie lista ecranelor șterse.")
	lipsa = [i for i in ids if caleEcran("galerie", i) is None]
	if lipsa:
		if all(_pachetFeed(i) for i in lipsa):
			return True, _t("Ecranele sunt din nou în galerie. Se descarcă atunci când le alegi.")
		return True, _t("Ecranele șterse revin la următoarea actualizare a imaginii.")
	return True, _t("Ecranele șterse sunt din nou în galerie.")


def activ():
	"""Which screen is currently set, by FILE on disk, not just by record: a package update can replace
	backdrop.mvi under us. Returns {'sursa','id'} or None."""
	if _galerieSigle is not None and _galerieSigle.managesBackdrop():
		i = _galerieSigle.status().get("roles", {}).get("backdrop")
		if not i:
			return None
		cale = _galerieSigle.localPath(i)
		if not cale or _amprenta(cale) != _amprenta(CALE_ACTIV):
			return None
		if i.get("source") == "factory":
			return {"sursa": "galerie", "id": implicit()}
		return {"sursa": "comunitate", "id": i["id"]}
	a = _ales()
	if a is None:
		# user never chose: default screen from package is set, if the active file is indeed it
		din_fabrica = implicit()      # a local named `implicit` hid the function from the whole of activ()
		cale = caleEcran("galerie", din_fabrica)
		if cale is not None and _amprenta(cale) == _amprenta(CALE_ACTIV):
			return {"sursa": "galerie", "id": din_fabrica}
		return None
	cale = caleEcran(a["sursa"], a["id"])
	if cale is None:
		return None
	if _amprenta(cale) != _amprenta(CALE_ACTIV):
		return None  # someone or something changed the active screen: we don't call it "currently set" about another
	return {"sursa": a["sursa"], "id": a["id"]}


def _numeFrumos(id_ecran):
	nume = id_ecran.replace("-", " ").strip()
	return nume[:1].upper() + nume[1:]


def proprii():
	"""Screens made from user images, newest first."""
	rezultat = []
	try:
		nume_fisiere = sorted(os.listdir(CALE_PROPRII))
	except OSError:
		return rezultat
	for nume in nume_fisiere:
		if not nume.endswith(".mvi"):
			continue
		id_ecran = nume[:-4]
		if not _idBun(id_ecran):
			continue
		cale = os.path.join(CALE_PROPRII, nume)
		try:
			cand = int(os.path.getmtime(cale))
		except OSError:
			cand = 0
		rezultat.append({
			"id": id_ecran,
			"sursa": "propriu",
			"nume": _numeFrumos(id_ecran),
			"grup": "proprii",
			"are_poza": caleMic("propriu", id_ecran) is not None,
			"cand": cand,
		})
	rezultat.sort(key=lambda x: -x["cand"])
	return rezultat


def contextPrivat():
	"""On interface thread: receiver proof for user's private logos (HdsGalerieSigle.contextPrivat), or
	None. Passed to lista(comunitate=True, privat=...) on the worker thread."""
	if _galerieSigle is None:
		return None
	try:
		return _galerieSigle.contextPrivat()
	except Exception:
		return None


def _autorEcran(e):
	"""Author of the factory screen: team, or the person who gave it to us (author / autor_id fields in ecrane.json,
	with their name on screen, like community screens; 11.12.2026, oktus)."""
	nume = e.get("autor")
	ident = e.get("autor_id")
	if isinstance(nume, str) and nume.strip() and isinstance(ident, str) and _idBun(ident.lower()):
		return {"id": ident, "nume": nume.strip()[:80]}
	return {"id": CONTRIBUTOR_ECHIPA, "nume": "HD Satelit"}


def lista(limba=None, comunitate=False, rezolutie="1920x1080", contributor=None, privat=None):
	"""Everything needed to draw the screen and page: groups that have at least one screen (an empty group is not
	shown), gallery screens (excluding those deleted by user), custom screens, default screen, and which one is currently
	set. limba=None: name in interface language (TV screen); "ro": Romanian names (web page, which is in Romanian);
	other code: name from ecrane.json in that language, if available."""
	sigle, nota = _listaComunitate(comunitate, rezolutie, contributor, privat)
	# a factory screen taken from the gallery (galerie_id) does not appear a second time in community
	din_fabrica = set(e.get("galerie_id") for e in _citesteDate()["ecrane"] if e.get("galerie_id"))
	sigle = [s for s in sigle if s["id"] not in din_fabrica]
	numere = _galerieSigle.stats(online=comunitate) if _galerieSigle is not None else None
	contributori = _galerieSigle.contributors(online=comunitate) if _galerieSigle is not None else None
	date = _citesteDate()
	date_sterse = sterse()
	pus = activ()
	ales = _ales()

	def folosit(sursa, id_ecran):
		return any(x is not None and x["sursa"] == sursa and x["id"] == id_ecran for x in (pus, ales))

	iesire = []
	for e in date["ecrane"]:
		if e["id"] in date_sterse and e["id"] != date["implicit"] and not folosit("galerie", e["id"]):
			continue  # deleted by user; file may still be on disk until boot verification
		if caleEcran("galerie", e["id"]) is None and not _pachetFeed(e["id"]):
			continue  # Listed but file not installed: not shown Keep local
		# storage independent of authorship, including older catalogs.
		autor = _autorEcran(e)
		iesire.append({
			"id": e["id"],
			"sursa": "galerie",
			"contributor": autor,
			"nume": _t(_ro(e)) if limba is None else _inLimba(e, limba),
			"grup": e.get("grup", ""),
			"are_poza": caleMic("galerie", e["id"]) is not None,
			"de_descarcat": caleEcran("galerie", e["id"]) is None,
			# can be deleted: not the factory screen, nor the one currently set or chosen (see sterge())
			"se_sterge": e["id"] != date["implicit"] and not folosit("galerie", e["id"]),
		})
		if autor["id"] != CONTRIBUTOR_ECHIPA or e.get("galerie_id"):
			item = iesire[-1]
			item.update(grup="comunitate", autor=autor["nume"])
			item["eticheta"] = _t("%s - din comunitate - Autor: %s") % (item["nume"], autor["nume"])
	stiute = {"comunitate"} | set(g["id"] for g in date["grupe"])
	for e in iesire:
		if e["grup"] not in stiute:
			e["grup"] = "altele"      # missing group from list: screen does not disappear, stays in "Others"
	cu_ecrane = set(e["grup"] for e in iesire)
	iesire_grupe = [{"id": g["id"], "nume": _t(_ro(g)) if limba is None else _inLimba(g, limba)}
		for g in date["grupe"] if g["id"] in cu_ecrane and g["id"] != "comunitate"]
	if "altele" in cu_ecrane and "altele" not in stiute:
		iesire_grupe.append({"id": "altele", "nume": "Altele" if limba == "ro" else _t("Altele")})
	mele = proprii()
	for e in mele:
		e["se_sterge"] = not folosit("propriu", e["id"])
		e["contributor"] = None
	if mele:
		iesire_grupe.append({"id": "proprii", "nume": "Pozele mele" if limba == "ro" else _t("Pozele mele")})
	iesire.sort(key=lambda e: e["id"] != date["implicit"])
	if sigle or "comunitate" in cu_ecrane:
		iesire_grupe.append({"id": "comunitate", "nume": _t("Din comunitate")})
	for e in iesire + sigle:
		if numere is not None and not e.get("privata"):
			ident = "imagine-" + e["id"] if e["sursa"] == "galerie" else e["id"]
			e.update(numere.get(ident, {"likes": 0, "downloads": 0}))
	alegeri = {}
	for e in iesire + sigle:
		om = e.get("contributor")
		if om and not e.get("privata"):
			if om["id"] not in alegeri:
				alegeri[om["id"]] = dict(om, sigle=0)
			alegeri[om["id"]]["sigle"] += 1
	if contributori is not None:
		# Server number also includes logos older than the general list.
		for om in contributori:
			alegeri[om["id"]] = {k: om[k] for k in ("id", "nume", "sigle")}
	return {
		"lista": iesire + mele + sigle,
		"contributori": sorted(alegeri.values(), key=lambda i: (i["nume"].casefold(), i["id"])),
		"clasament_contributori": contributori[:10] if contributori is not None else [],
		"nota_contributori": "" if contributori is not None else
			_t("Clasamentul contributorilor apare când există rețea."),
		"nota_comunitate": nota,
		"comunitate_online": _galerieSigle is not None and _galerieSigle.cachedCatalog(
			contributor if contributor and contributor != CONTRIBUTOR_ECHIPA else None)["ok"],
		"grupe": iesire_grupe,
		"ecrane": iesire,
		"proprii": mele,
		"activ": pus,
		"implicit": date["implicit"],
		"sterse": len([i for i in date_sterse if i != date["implicit"]]),
		"max_octeti": MAX_POZA,
		"max_proprii": MAX_PROPRII,
		"poate_converti": bool(pregatitDeConversie()),
	}


def ordoneaza(ecrane, ordine="implicit", contributor=None):
	"""Equalities preserve the order of the default list."""
	if contributor:
		ecrane = [e for e in ecrane if (e.get("contributor") or {}).get("id") == contributor]
	if ordine not in ("likes", "downloads"):
		return list(ecrane)
	return sorted(ecrane, key=lambda e: -e.get(ordine, 0))


def etichetaNumere(ecran):
	if "likes" not in ecran or "downloads" not in ecran:
		return ""
	return _t("Aprecieri: %(likes)d | Descărcări: %(downloads)d") % ecran


# short reason for a private logo, on TV and web (code comes from gallery: items.motiv_privat)
MOTIV_PRIVAT = {
	"marca": N_("are sigla altei firme"),
	"internet": N_("poza există pe alte site-uri"),
	"echipa": N_("nu se publică"),
}


def motivPrivat(ecran):
	"""Short reason, translated, for a private logo; "" for others."""
	if not ecran.get("privata"):
		return ""
	return _t(MOTIV_PRIVAT.get(ecran.get("motiv"), MOTIV_PRIVAT["echipa"]))


def _listaComunitate(actualizeaza, rezolutie, contributor=None, privat=None):
	"""Network is read only at the request of the worker thread. User's private logos (08.11.2026) come only with
	private (contextPrivat, read on interface thread) and only on a receiver linked to their account."""
	if _galerieSigle is None:
		return [], _t("Siglele comunității apar când există rețea.")
	M = _galerieSigle
	ales = contributor if contributor and contributor != CONTRIBUTOR_ECHIPA else None
	cat = (M.catalog(ales) if ales else M.catalog()) if actualizeaza else M.cachedCatalog(ales)
	rez = {}
	for i in cat.get("items", []):
		if i.get("variants", {}).get(rezolutie, {}).get("backdrop"):
			rez[i["id"]] = {"id": i["id"], "nume": i["title"],
				"autor": i["author"], "preview_tag": i.get("preview_tag"), "descarcat": False, "contributor": i.get("contributor")}
	try:
		privatele = M.privateCatalog(privat, online=bool(actualizeaza and privat))
	except Exception:
		privatele = []
	for i in privatele:
		if i["id"] not in rez and i.get("variants", {}).get(rezolutie, {}).get("backdrop"):
			rez[i["id"]] = {"id": i["id"], "nume": i["title"], "autor": i["author"], "preview_tag": i.get("preview_tag"), "descarcat": False,
				"contributor": i.get("contributor"), "privata": True, "motiv": i.get("motiv")}
	try:
		for i in M.downloaded():
			if i["role"] == "backdrop" and i["resolution"] == rezolutie and M.localPath(i):
				# Current catalog has the account name up to date, including for old copies.
				om = (rez.get(i["id"]) or {}).get("contributor") or M._contributor(i.get("contributor"))
				# private: by current list (approved in the meantime = public), otherwise by what was remembered at download
				acum = rez.get(i["id"])
				privata = acum.get("privata", False) if acum is not None else i.get("privata") is True
				motiv = acum.get("motiv") if acum is not None else i.get("motiv")
				rez[i["id"]] = {"id": i["id"],
					"nume": M._text(i.get("title"), 120) or i["id"], "preview_tag": (acum or {}).get("preview_tag"),
					"autor": M._text(i.get("author"), 80), "descarcat": True, "contributor": om}
				if privata:
					rez[i["id"]].update({"privata": True, "motiv": motiv})
	except (OSError, M.GalleryError):
		cat = {"ok": False}
	for e in rez.values():
		e.update({"sursa": "comunitate", "grup": "comunitate", "se_sterge": False,
			"are_poza": True})
		if e.get("privata"):
			e["eticheta"] = _t("%s - privată: %s") % (e["nume"], motivPrivat(e))
		else:
			e["eticheta"] = _t("%s - din comunitate - Autor: %s") % (e["nume"], e["autor"])
	nota = cat.get("message", "") if cat.get("ok") else \
		_t("Siglele comunității apar când există rețea.")
	return list(rez.values()), nota


def previzualizareComunitate(id_ecran):
	"""Called only on a worker thread, like logo download."""
	if _galerieSigle is None:
		return {"ok": False}
	return _galerieSigle.preview(id_ecran)


def inlocuitor(id_ecran, date=None):
	"""Gallery screen that takes the place of id_ecran when it is no longer installed (or user deleted it): the one from
	"replacements", then the first in the same group, then the default screen. Returns an existing ID, or None if gallery is
	missing."""
	if date is None:
		date = _citesteDate()
	fara = set(sterse()) - set([date["implicit"]])
	instalate = [e for e in date["ecrane"] if e["id"] not in fara and caleEcran("galerie", e["id"]) is not None]
	ids = [e["id"] for e in instalate]
	if id_ecran in ids:
		return id_ecran
	nou = date["inlocuiri"].get(id_ecran)
	if nou in ids:
		return nou
	# group of the requested screen; if it is no longer in the list, group of the screen that took its place (also deleted by user)
	grup = None
	for cautat in (id_ecran, nou):
		for e in date["ecrane"]:
			if e["id"] == cautat:
				grup = e.get("grup")
		if grup:
			break
	for e in instalate:
		if grup and e.get("grup") == grup:
			return e["id"]
	if date["implicit"] in ids:
		return date["implicit"]
	return ids[0] if ids else None


# ------------------------------------------------------------------ setting the screen
# A single lock for everything that sets a boot screen: the TV screen, web interface, the conversion thread of an
# uploaded picture, and the boot check can request setting at the same time; without the lock, a mixed backdrop.mvi
# would result from two files.
try:
	from Components import HdsGalerieSigle as _galerieSigle
except ImportError:
	_galerieSigle = None
_ZAVOR_PUNERE = _galerieSigle.LOCK if _galerieSigle is not None else threading.RLock()

# An MPEG-2 I-frame starts with sequence header 00 00 01 B3. Our screens are tens of KB; below 4 KB it cannot
# be a full 1920x1080 screen.
_INCEPUT_MPEG2 = b"\x00\x00\x01\xb3"
_MARIME_MINIMA = 4096

# SETTING DOES NOTHING WHILE INTERFACE IS RUNNING, EXCEPT WRITING THE FILE: does not restart enigma2, does not call
# or stop showiframe (on u5/u4 it holds HDMI and demux; enigma2.sh starts it with backdrop.mvi ONLY before enigma2
# and stops it ONLY after enigma2 has exited, and it does not keep the file open), does not write to the logo
# partition. Path: temporary file next to target, fsync, read back and compared with chosen screen (size and
# sha256), only then os.replace and fsync on folder. New screen is seen at next receiver boot. Work is done on
# a separate thread, both from TV screen and web: enigma2 thread does not wait for flash memory.


class EroarePunere(OSError):
	"""Screen copy was not identical to the chosen file (nothing is set)."""


def _pareEcranBun(cale):
	"""Is the file actually a boot screen? (sensible size and MPEG-2 sequence header)"""
	try:
		if os.path.getsize(cale) < _MARIME_MINIMA:
			return False
		with open(cale, "rb") as f:
			return f.read(4) == _INCEPUT_MPEG2
	except OSError:
		return False


def _rezumat(cale):
	"""sha256 of the entire file (screens are hundreds of KB: read in chunks)."""
	h = hashlib.sha256()
	with open(cale, "rb") as f:
		while True:
			bucata = f.read(65536)
			if not bucata:
				break
			h.update(bucata)
	return h.hexdigest()


def _fsyncDosar(dosar):
	"""New name (after os.replace) reaches flash only with fsync on folder. Where not possible (Windows), nothing."""
	try:
		fd = os.open(dosar or ".", os.O_RDONLY)
	except (OSError, AttributeError):
		return
	try:
		os.fsync(fd)
	except OSError:
		pass
	finally:
		os.close(fd)


def _curataRamase(tinta):
	"""Deletes temporary files left from an interrupted setting (power failure between copy and move): only those with
	our format, <target>.<pid>.<thread>.nou. Called under _ZAVOR_PUNERE, so it does not touch a setting in progress from
	this process."""
	dosar, nume = os.path.split(tinta)
	tipar = re.compile(r"^%s\.[0-9]+\.[0-9]+\.nou$" % re.escape(nume))
	try:
		nume_fisiere = os.listdir(dosar or ".")
	except OSError:
		return 0
	sterse = 0
	for n in nume_fisiere:
		if tipar.match(n):
			try:
				os.unlink(os.path.join(dosar, n))
				sterse += 1
			except OSError:
				pass
	return sterse


def _copiazaAtomic(sursa, tinta):
	"""source -> target: temporary next to target, fsync, verification (size and sha256 equal to source), os.replace, fsync on
	folder. On any failure, temporary is deleted, target remains as it was and OSError (EroarePunere at verification) is raised."""
	# unique temporary name: two settings at once do not write to the same file
	nou = "%s.%d.%d.nou" % (tinta, os.getpid(), threading.current_thread().ident or 0)
	try:
		asteptat = _rezumat(sursa)
		marime = os.path.getsize(sursa)
		shutil.copyfile(sursa, nou)
		with open(nou, "rb") as f:
			try:
				os.fsync(f.fileno())
			except OSError:
				pass
		if os.path.getsize(nou) != marime or _rezumat(nou) != asteptat:
			raise EroarePunere(_t("copia nu este identică cu ecranul ales"))
		os.replace(nou, tinta)
	except BaseException:
		try:
			os.unlink(nou)
		except OSError:
			pass
		raise
	_fsyncDosar(os.path.dirname(tinta))


def aplica(sursa, id_ecran, rezolutie="1920x1080", anunta=True):
	# Startup already holds the file lock; does not wait for a download in progress.
	if not anunta:
		return _aplica(sursa, id_ecran, rezolutie, anunta)
	with _ZAVOR_CERERI:
		rezultat = _aplica(sursa, id_ecran, rezolutie, anunta)
		if rezultat[0] and anunta:
			try:
				_scrieAsteptareFeed(None)
			except OSError:
				pass
		return rezultat


def _aplica(sursa, id_ecran, rezolutie="1920x1080", anunta=True):
	"""Sets the chosen screen to the active screen location. Returns (success, message). Only writes the file (see above):
	does not restart interface and does not touch showiframe; screen is seen at next boot. Called from a separate
	thread (TV screen and web), not from enigma2 thread."""
	if sursa == "comunitate" and _galerieSigle is not None:
		r = _galerieSigle.install(id_ecran, "backdrop", rezolutie)
		if r.get("ok"):
			return True, _t("Ecranul de pornire a fost schimbat. "
				"Se vede la următoarea pornire a receptorului.")
		return False, r.get("message", "")
	cale = caleEcran(sursa, id_ecran)
	context_descarcare = None
	if anunta and sursa == "galerie" and _pachetFeed(id_ecran) and id_ecran not in sterse() and (
			cale is None or (cale != _calePastrat(id_ecran) and not _pareEcranBun(cale))):
		try:
			_scrieAsteptareFeed(id_ecran)
		except OSError:
			return False, _t("Nu am putut păstra alegerea ecranului. Verifică locul liber din receptor.")
		try:
			context_descarcare = _contextAlegere()
			rez = _instaleazaFeed(_pachetFeed(id_ecran))
			cale = caleEcran(sursa, id_ecran)
			if cale is None:
				if rez.get("loc"):
					return False, _t("Nu mai este loc în memoria receptorului pentru acest ecran.")
				_pornesteReluareFeed()
				return False, _t("Ecranul se descarcă la prima conexiune la internet.")
		except (OSError, ImportError, ValueError):
			_pornesteReluareFeed()
			return False, _t("Ecranul se descarcă la prima conexiune la internet.")
	if cale is None:
		return False, _t("Ecranul cerut nu există.")
	if not _pareEcranBun(cale):
		# a screen left half-written (power failure during conversion, interrupted copy) DOES NOT become a boot screen:
		# receiver would boot without image
		return False, _t("Fișierul acelui ecran nu este întreg. Alege altul sau pune-l din nou.")
	with _ZAVOR_PUNERE:
		if context_descarcare is not None and context_descarcare != _contextAlegere():
			_scrieAsteptareFeed(None)
			return False, _t("Ai ales între timp alt ecran. Alegerea nouă a fost păstrată.")
		if sursa == "galerie" and (_pachetFeed(id_ecran) or os.path.isfile(os.path.join(CALE_GALERIE, "feed.json"))):
			try:
				pastrat = _calePastrat(id_ecran)
				if pastrat is None:
					raise OSError("cale nesigura")
				if not os.path.isfile(pastrat):
					os.makedirs(os.path.dirname(pastrat), exist_ok=True)
					_copiazaAtomic(cale, pastrat)
				cale = pastrat
			except OSError as eroare:
				return False, _t("Nu am putut păstra ecranul ales: %s") % eroare
		if _galerieSigle is not None and _galerieSigle.managesBackdrop():
			try:
				with open(cale, "rb") as fisier:
					octeti = fisier.read(_galerieSigle.MAX_MVI + 1)
				if len(octeti) > _galerieSigle.MAX_MVI:
					return False, _t("Fisierul ecranului este prea mare.")
				_galerieSigle.putLocalBackdrop(octeti)
			except (OSError, _galerieSigle.GalleryError) as eroare:
				return False, _t("Nu am putut pune ecranul: %s") % eroare
			_scrieAles(sursa, id_ecran)
			if anunta and sursa == "galerie":
				_galerieSigle.announceDownload("imagine-" + id_ecran)
			return True, _t("Ecranul de pornire a fost schimbat. "
				"Se vede la urmatoarea pornire a receptorului.")
		_curataRamase(CALE_ACTIV)
		try:
			deja = os.path.isfile(CALE_ACTIV) and _rezumat(CALE_ACTIV) == _rezumat(cale)
		except OSError:
			deja = False
		if not deja:
			# same screen set again writes nothing to flash
			try:
				_copiazaAtomic(cale, CALE_ACTIV)
			except OSError as eroare:
				return False, _t("Nu am putut pune ecranul: %s") % eroare
		_scrieAles(sursa, id_ecran)
	if anunta and sursa == "galerie" and _galerieSigle is not None:
		_galerieSigle.announceDownload("imagine-" + id_ecran)
	return True, _t("Ecranul de pornire a fost schimbat. Se vede la următoarea pornire a receptorului.")


def _verificaLocala():
	"""Sets the chosen screen again, if the active file is no longer it (package update replaced default screen) or
	if the chosen screen was removed from gallery (then the one that takes its place). Returns (what was
	done, source, id) for log; nothing is written when the set screen is already the right one."""
	# screens deleted by user and brought back by a package update are deleted again (except default and chosen
	# ones, which cannot be deleted anyway)
	a = _ales()
	implicit_ = implicit()
	for id_sters in sterse():
		if id_sters != implicit_ and not (a is not None and a["sursa"] == "galerie" and a["id"] == id_sters):
			if _stergeFisiereleGaleriei(id_sters):
				print("[HdsEcranePornire] la pornire: sters din nou galerie/%s" % id_sters)
	if a is None:
		return "nimic", None, None       # user never chose: default screen from package remains
	sursa, id_ecran = a["sursa"], a["id"]
	if caleEcran(sursa, id_ecran) is None:
		if sursa == "galerie":
			nou = inlocuitor(id_ecran)
		else:
			nou = _citesteDate()["implicit"]    # custom image deleted from disk: default screen
		if nou is None or caleEcran("galerie", nou) is None:
			return "fara-galerie", sursa, id_ecran
		bun, _mesaj = aplica("galerie", nou, anunta=False)
		return ("inlocuit" if bun else "esuat"), "galerie", nou
	if _amprenta(caleEcran(sursa, id_ecran)) == _amprenta(CALE_ACTIV):
		return "la-zi", sursa, id_ecran
	bun, _mesaj = aplica(sursa, id_ecran, anunta=False)
	return ("pus-din-nou" if bun else "esuat"), sursa, id_ecran


def _verifica():
	# Common lock closes the window between verification and copy at boot.
	with _ZAVOR_PUNERE:
		if _galerieSigle is not None:
			try:
				_galerieSigle.startup()
			except (OSError, _galerieSigle.GalleryError) as eroare:
				print("[HdsGalerieSigle] la pornire: %s" % eroare)
				return "galerie-online-esuat", None, None
			if _galerieSigle.managesBackdrop():
				return "la-zi", "galerie-online", None
		return _verificaLocala()


def verificaLaPornire():
	"""Called once at interface startup: _verifica() on a separate thread (reading and, rarely, writing to flash do not hold the
	enigma2 thread). Does not raise: receiver boot does not depend on it."""
	def fir():
		try:
			ce, sursa, id_ecran = _verifica()
			if ce not in ("nimic", "la-zi"):
				print("[HdsEcranePornire] la pornire: %s %s/%s" % (ce, sursa, id_ecran))
			if _asteptareFeed():
				_pornesteReluareFeed()
		except Exception as eroare:
			print("[HdsEcranePornire] verificarea de la pornire: %s" % eroare)
	t = threading.Thread(target=fir, name="HdsEcranePornire")
	t.daemon = True
	t.start()
	return t


def sterge(id_ecran, sursa=None):
	"""Deletes a custom screen or one from the gallery. Without source: custom image with this ID, if it exists, otherwise gallery
	screen. Factory screen and currently set or chosen screen are not deleted. Returns (success, message)."""
	if not _idBun(id_ecran) or sursa not in (None,) + SURSE:
		return False, _t("Ecranul cerut nu există.")
	if sursa is None:
		sursa = "propriu" if caleEcran("propriu", id_ecran) is not None else "galerie"
	if sursa == "galerie":
		return _stergeDinGalerie(id_ecran)
	if caleEcran("propriu", id_ecran) is None:
		return False, _t("Ecranul cerut nu există.")
	a = activ()
	if a is not None and a["sursa"] == "propriu" and a["id"] == id_ecran:
		return False, _t("Acesta este ecranul pus acum. Alege întâi altul, apoi șterge-l.")
	ales = _ales()
	if ales is not None and ales["sursa"] == "propriu" and ales["id"] == id_ecran:
		return False, _t("Acesta este ecranul ales. Alege întâi altul, apoi șterge-l.")
	sterse = 0
	for nume in (id_ecran + ".mvi", id_ecran + "-mic.jpg", id_ecran + ".jpg", id_ecran + ".png"):
		cale = _inDosar(CALE_PROPRII, nume)
		if cale and os.path.isfile(cale):
			try:
				os.remove(cale)
				sterse += 1
			except OSError:
				pass
	return (sterse > 0), (_t("Ecranul a fost șters.") if sterse else _t("Nu am putut șterge ecranul."))


def _stergeDinGalerie(id_ecran):
	"""Delete a screen from the gallery: files on disk and the cached ID (see rule 6 above)."""
	date = _citesteDate()
	if not any(e["id"] == id_ecran for e in date["ecrane"]) or id_ecran in sterse():
		return False, _t("Ecranul cerut nu există.")
	refuz = _refuzStergereGalerie(id_ecran, date)
	if refuz:
		return False, refuz
	ids = sterse() + [id_ecran]
	if not _scrieSterse(ids):
		return False, _t("Nu am putut șterge ecranul.")
	_stergeFisiereleGaleriei(id_ecran)
	return True, _t("Ecranul a fost șters din galerie. „Pune la loc ecranele șterse” îl aduce înapoi.")


# ------------------------------------------------------------------ user picture: checks
def felPoza(octeti):
	"""Determine image type BY CONTENT, not by filename. 'jpg', 'png', or None."""
	if not octeti or len(octeti) < MIN_POZA:
		return None
	if octeti[:3] == b"\xff\xd8\xff":
		return "jpg"
	if octeti[:8] == b"\x89PNG\r\n\x1a\n":
		return "png"
	return None


def masuraPoza(octeti, fel):
	"""(width, height) read from the image HEADER, without decoding. None if unreadable."""
	try:
		if fel == "png":
			if octeti[12:16] != b"IHDR":
				return None
			latime, inaltime = struct.unpack(">II", octeti[16:24])
			return int(latime), int(inaltime)
		if fel == "jpg":
			# Called on the reactor (web) thread, so steps are counted: padding bytes are skipped with find() (in
			# C), and after MAX_PASI_JPEG markers without SOF, the image is considered corrupt. A real image has
			# dozens of markers before SOF; 2000 steps take at most a few milliseconds.
			i = 2
			n = len(octeti)
			pasi = 0
			while i + 9 < n:
				pasi += 1
				if pasi > MAX_PASI_JPEG:
					return None
				if octeti[i] != 0xFF:
					i = octeti.find(b"\xff", i)
					if i < 0:
						return None
					continue
				marcaj = octeti[i + 1]
				if marcaj == 0xFF:
					i += 1  # padding bytes between markers
					continue
				if marcaj == 0x01 or 0xD0 <= marcaj <= 0xD8:
					i += 2  # markers without content
					continue
				if marcaj in (0xD9, 0xDA):
					return None  # reached image data without finding size
				if marcaj == 0x00:
					i += 2  # FF00: padding byte in image data, not a marker (as in libjpeg)
					continue
				lungime = struct.unpack(">H", octeti[i + 2:i + 4])[0]
				if lungime < 2:
					return None
				# SOF0..SOF15 carry the size; C4 (Huffman tables), C8 and CC are not SOF
				if 0xC0 <= marcaj <= 0xCF and marcaj not in (0xC4, 0xC8, 0xCC):
					inaltime, latime = struct.unpack(">HH", octeti[i + 5:i + 9])
					return int(latime), int(inaltime)
				i += 2 + lungime
			return None
	except (struct.error, IndexError):
		return None
	return None


def verificaPoza(octeti):
	"""All checks on bytes received from network. (type, width, height, mesaj_eroare)."""
	if not octeti or len(octeti) < MIN_POZA:
		return None, 0, 0, _t("Fișierul este gol sau prea mic pentru o poză.")
	if len(octeti) > MAX_POZA:
		return None, 0, 0, _t("Poza este prea mare (peste %d MB).") % (MAX_POZA // (1024 * 1024))
	fel = felPoza(octeti)
	if fel is None:
		return None, 0, 0, _t("Fișierul nu este o poză JPG sau PNG.")
	masura = masuraPoza(octeti, fel)
	if masura is None:
		return None, 0, 0, _t("Poza pare stricată: nu i se poate citi mărimea.")
	latime, inaltime = masura
	if latime < 16 or inaltime < 16:
		return None, 0, 0, _t("Poza este prea mică (cel puțin 16x16 puncte).")
	if latime > MAX_LATURA or inaltime > MAX_LATURA:
		return None, 0, 0, _t("Poza are laturile prea mari (cel mult %d puncte).") % MAX_LATURA
	return fel, latime, inaltime, ""


def _spatiuLiber(dosar):
	try:
		s = os.statvfs(dosar)
		return s.f_bavail * s.f_frsize
	except (OSError, AttributeError, ValueError):
		return None


def _taieLaCuvant(id_ecran, n):
	"""ID of at most n characters, truncated at the last whole word: the name remains readable on screen ("wedding-photo",
	not "wedding-pho"). A single word longer than n characters is truncated regardless."""
	if len(id_ecran) <= n:
		return id_ecran
	taiat = id_ecran[:n + 1]
	if "-" in taiat:
		return taiat[:taiat.rfind("-")].strip("-")
	return id_ecran[:n]


def _idLiber(nume_cerut):
	"""An identifier consisting only of [a-z0-9-], based on the filename provided by the user. The name received from the
	network NEVER reaches a path as it was received."""
	baza = os.path.basename((nume_cerut or "").replace("\\", "/"))
	baza = os.path.splitext(baza)[0].lower()
	for semn, inlocuitor_ in (("ă", "a"), ("â", "a"), ("î", "i"), ("ș", "s"), ("ş", "s"), ("ț", "t"), ("ţ", "t")):
		baza = baza.replace(semn, inlocuitor_)
	baza = _taieLaCuvant(re.sub(r"[^a-z0-9]+", "-", baza).strip("-"), 24)
	if not baza or not _idBun(baza):
		baza = "poza"
	candidat = baza
	n = 1
	while os.path.exists(os.path.join(CALE_PROPRII, candidat + ".mvi")):
		n += 1
		candidat = "%s-%d" % (_taieLaCuvant(baza, 20) or "poza", n)
		if not _idBun(candidat):
			candidat = "poza-%d" % n
		if n > 999:
			return None
	return candidat


# ------------------------------------------------------------------ receiver converter The user
# picture becomes a boot screen ONLY through our MPEG-2 encoder (Components/HdsCodorMpeg2.py ->
# lib/gdi/ecranpornire.cpp). It reads the size from the picture header and stops pictures that are too large BEFORE requesting
# memory, verifies the size again after decoding, decodes with libjpeg/libpng, and scales the picture to 1920x1080
# without distortion or any text written on
# it. DO NOT switch to gst-launch-1.0, mpeg2enc or ffmpeg: those tools have no size gate, and with enigma2 compiled
# with -fno-exceptions (configure.ac), a failed allocation cannot be caught, causing the receiver to stop without any
# message. Our encoder is the only path; if it rejects the picture, the user gets a clear message (HdsCodorMpeg2.MESSAGES).


def _unealta(nume):
	for dosar in ("/usr/bin", "/bin", "/usr/sbin", "/sbin", "/usr/local/bin"):
		cale = os.path.join(dosar, nume)
		if os.path.isfile(cale) and os.access(cale, os.X_OK):
			return cale
	return None


def pregatitDeConversie():
	"""Name of encoder doing the conversion, or '' if not in image (should not happen: HdsCodorMpeg2 is
	part of image). Shown also in web page (poate_converti)."""
	try:
		from Components.HdsCodorMpeg2 import faceEcranPornire  # noqa: F401
	except Exception:
		return ""
	return "HdsCodorMpeg2"


def _sterge(cale):
	try:
		os.remove(cale)
	except OSError:
		pass


def _ruleaza(comanda, timeout_s=120, intrare=None):
	p = subprocess.run(comanda, input=intrare, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout_s)
	return p.returncode, p.stdout, (p.stderr or b"").decode("utf-8", "replace")[-400:]


def converteste(cale_poza, cale_mvi):
	"""User picture -> MPEG-2 I-frame (1920x1080), without any text written in it (line with sites and version is written
	by interface over picture, at boot). (good, message, unealta_folosita). Write first in .new, then os.replace."""
	nou = cale_mvi + ".nou"
	eroare_codor = _t("Receptorul nu poate transforma poza în ecran de pornire (%s).")
	try:
		from Components.HdsCodorMpeg2 import faceEcranPornire
	except Exception as eroare:
		return False, eroare_codor % eroare, ""
	try:
		iesit = faceEcranPornire(cale_poza, nou, "")
	except Exception as eroare:
		_sterge(nou)
		return False, eroare_codor % eroare, ""
	if iesit is not False and os.path.isfile(nou) and os.path.getsize(nou) > 1024:
		os.replace(nou, cale_mvi)
		return True, "", "HdsCodorMpeg2.faceEcranPornire"
	_sterge(nou)
	return False, eroare_codor % _t("codorul nu a scris fișierul"), ""


def _facePozaMica(cale_poza, cale_mica):
	"""Small preview for the web page and TV screen (480x270 JPG). If not possible, no problem: an empty
	border is shown. Only attempts to use what already exists on the receiver."""
	gst = _unealta("gst-launch-1.0")
	if not gst:
		return False
	nou = cale_mica + ".nou"
	try:
		cod, _iesire, _eroare = _ruleaza([
			gst, "-q", "filesrc", "location=" + cale_poza, "!", "decodebin", "!",
			"videoconvert", "!", "videoscale", "add-borders=true", "!",
			"video/x-raw,format=I420,width=480,height=270", "!",
			"jpegenc", "quality=75", "!", "filesink", "location=" + nou,
		], timeout_s=60)
		if cod == 0 and os.path.isfile(nou) and os.path.getsize(nou) > 512:
			os.replace(nou, cale_mica)
			return True
	except (OSError, subprocess.SubprocessError):
		pass
	_sterge(nou)
	return False


# ------------------------------------------------------------------ user picture: the whole path
def primestePoza(octeti, nume_cerut="", aplica_acum=True):
	"""Verifies received bytes, writes them to the local screens folder, converts, and (if requested) sets the screen.
	NEVER writes received bytes over the active screen."""
	fel, latime, inaltime, eroare = verificaPoza(octeti)
	if fel is None:
		return {"result": False, "message": eroare}
	try:
		os.makedirs(CALE_PROPRII, exist_ok=True)
	except OSError as e:
		return {"result": False, "message": _t("Nu am putut pregăti dosarul ecranelor: %s") % e}
	liber = _spatiuLiber(CALE_PROPRII)
	if liber is not None and liber < MIN_SPATIU_LIBER:
		return {"result": False, "message": _t("Nu mai este loc în memoria receptorului. Șterge un ecran propriu.")}
	if len(proprii()) >= MAX_PROPRII:
		return {"result": False,
			"message": _t("Ai deja %d ecrane proprii. Șterge unul înainte de a pune altul.") % MAX_PROPRII}
	if not pregatitDeConversie():
		return {"result": False,
			"message": _t("Receptorul nu are încă unealta care face ecranul de pornire dintr-o poză.")}

	id_ecran = _idLiber(nume_cerut)
	if id_ecran is None:
		return {"result": False, "message": _t("Nu am putut alege un nume pentru ecran.")}
	cale_poza = os.path.join(CALE_PROPRII, id_ecran + "." + fel)
	cale_mvi = os.path.join(CALE_PROPRII, id_ecran + ".mvi")
	cale_mica = os.path.join(CALE_PROPRII, id_ecran + "-mic.jpg")
	try:
		nou = cale_poza + ".nou"
		with open(nou, "wb") as f:
			f.write(octeti)
			f.flush()
			os.fsync(f.fileno())
		os.replace(nou, cale_poza)
	except OSError as e:
		return {"result": False, "message": _t("Nu am putut salva poza: %s") % e}

	bun, mesaj, unealta = converteste(cale_poza, cale_mvi)
	if not bun:
		_sterge(cale_poza)
		return {"result": False, "message": mesaj}

	_facePozaMica(cale_poza, cale_mica)
	try:
		if os.path.getsize(cale_poza) > MAX_POZA_PASTRATA:
			# Large source picture is NOT kept on flash, even if preview could not be made: otherwise six pictures
			# of 8 MB each would occupy 48 MB of rootfs (exactly what MIN_SPATIU_LIBER guards), and the page
			# would send the whole picture to the phone as "preview". Without preview, the frame shows "no preview".
			_sterge(cale_poza)
	except OSError:
		pass

	raspuns = {
		"result": True,
		"id": id_ecran,
		"sursa": "propriu",
		"latime": latime,
		"inaltime": inaltime,
		"unealta": unealta,
		"message": _t("Poza a fost pregătită ca ecran de pornire."),
	}
	if aplica_acum:
		pus, mesaj_pus = aplica("propriu", id_ecran)
		raspuns["pus"] = pus
		raspuns["message"] = mesaj_pus if pus else (
			_t("Poza a fost pregătită, dar nu am putut pune ecranul: %s") % mesaj_pus)
	return raspuns
