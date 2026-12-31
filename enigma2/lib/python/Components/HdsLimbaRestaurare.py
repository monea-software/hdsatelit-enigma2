# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Receiver add-ons, from the signed feed: chosen language, help, and text recognition.

Restores the language and help lost after a restore or update and fetches what is not in the image: a language from
the feed (small image, since 0.7.4: 15 languages in the image, others in the feed) and text recognition (hds-ocr),
when image subtitle translation requires it. Everything from the base signed feed (stare.json, signed indexes, package
sums), with dependencies taken from indexes, without any prompts. Rules:
- retry only when the network is missing, opkg is busy, or an update is running: at 10s in the first 3 minutes after
  boot or after a user choice, then every 5 minutes;
- a package not in the signed feed, a different base, or lack of space means "done until next boot", so
  receivers don't query the server indefinitely;
- a small message at the beginning (only when something is actually installed) and
one at the end. Since 0.7.5 (Eduard 13.11.2026 11:44) all add-ons are in the image on eMMC models (HDS_COMPLETARI_IN_IMAGINE
in layer), so nothing is missing here after the first boot; work remains on receivers with low memory (Solo SE). Without
internet (step 4d, 12.11.2026; file no longer on the image page since 13.11.2026, reading it remains for those who have it):
the user downloads the hdsatelit-<base>-<model>-completari.zip file from the image page (a
piece of the base signed feed: stare.json, stare.json.sig, entire <arch>/Packages and model ipks: languages, text recognition,
drivers), copies it to a stick as is (or unzipped) and inserts the stick. Rule: server first; when the receiver
has no network or the server doesn't respond (network without internet behind the router), the file from the stick, read
with the same verification (signature, signed indexes, sums), only with a different reader (SursaStick). It is searched for
at every clock attempt and every inserted stick (Plugins/SystemPlugins/Hotplug hotplugNotifier, "1"); a file read once
is not read again until a stick is inserted. The driver for an inserted Wi-Fi stick is taken from here
Components/HdsDriverLipsa (instaleazaDinStick), only its own, not all drivers in the file."""

import os
import re
import sys
import time
import zipfile

CALE = "etc/enigma2/hds-limba-restaurare.json"
PREFIX_PO = "enigma2-hdsatelit-po-"
AJUTOR = "hdsatelit-ajutor"
# text recognition: the program (with tesseract and leptonica as dependencies) and the models for the 8 languages
OCR = ("hds-ocr", "hds-ocr-modele-lista")
_MODELE_OCR = set()
# SUB0512A (05.12.2026): subtitle translation on the receiver (Components/HdsTraducereLocala.cereModel): the hds-traducator
# process and the user's language OPUS-MT model, requested only when the user has chosen the "On receiver" service; ~80 MB per
# model, so on a stick when they don't fit in internal memory (like the browser)
_TRADUCERE_LOCALA = set()
_PACHET_TRADUCERE = re.compile(r"^(?:hds-traducator|hds-traducere-model-[a-z]{2}-[a-z]{2}|hds-vorbire|hds-paul)\Z")
BINAR_OCR = "usr/bin/hds-ocr"
# web browser (NVM, 0.7.7; Eduard 15.11.2026 23:10-23:12: browser also on Vu+ Solo SE and other MIPS receivers): on receivers
# where it is not in the image (small internal memory: Solo SE, Solo2, Zero, Zgemma Star S) the user requests it from the
# Applications menu ("Web browser" card, Components/HdsAplicatii.instaleazaNavigator), and it comes from here, like OCR: from the
# signed feed, with its dependencies (WPE WebKit, ICU, fonts), with space calculation, without further prompts. Installed in
# the root (Solo SE V2's 512 MB NAND, the stick for those booting the image from USB); it doesn't fit on the 256 MB NAND.
NAVIGATOR = ("hds-navigator",)
BINAR_NAVIGATOR = "usr/bin/hds-navigator"
# space required by the browser in the root, for the card in Applications (before OK, without network): closing dependencies
# against the 0.7.6 image of Solo SE, unpacked, measured in the MIPS container (NVM, 16.11.2026: 18 packages, 136.2 MB, of
# which WPE WebKit 106.3 and ICU 24.7), plus LOC_REZERVA (32 MB)
NAVIGATOR_NEVOIE = 170 * 1024 * 1024
_LIMBA = re.compile(r"^[a-z]{2,3}(?:_[A-Za-z0-9-]{1,12})?\Z")
_PACHET = re.compile(
	r"^(?:enigma2-hdsatelit-po-|hdsatelit-ajutor-)[a-z]{2,3}"
	r"(?:-[a-z0-9]{2,8})?\Z")
REINCERCARE_MS = 5 * 60 * 1000
# after boot (when the chosen language has no catalog) or after a choice: frequent attempts, the user is waiting
REPEDE_MS = 10 * 1000
REPEDE_S = 180
PRIMA_MS = 60 * 1000
# space on root: indexes don't have Installed-Size, so an unpacked package is counted as 3 times its file size
LOC_FACTOR = 3
LOC_REZERVA = 32 * 1024 * 1024
DURATA_MESAJ_MS = 8000
# CAN2112B: packages put in internal memory by the user's choice (Components/HdsCompletariAutomate). LOC_FACTOR refused the
# browser although it fits: measured on the packages of ZGEMMA H8.2H Plus (0.8.2), browser with its libraries 42 MiB to download,
# 91 MiB as files in 4 KiB blocks, 52 MiB on UBIFS (which compresses); text recognition 16 / 33 / 18, calibration 4,3 / 5,4 / 4,6.
FACTOR_BLOCURI, FACTOR_COMPRIMAT = 2.5, 1.6
FS_COMPRIMATE = ("ubifs", "jffs2")
_MOTIVE_SPUSE = {}
# add-ons file on the stick (step 4d): the zip as downloaded (its name may receive " (1)" from the browser) or the
# unzipped folder, directly on the stick or in a folder with the zip's name ("Extract all" from Windows)
DOSAR_STICK = "hdsatelit-completari"
_ZIP_STICK = re.compile(r"^hdsatelit-.*completari.*\.zip\Z", re.I)
_DOSAR_DESCARCAT = re.compile(r"^hdsatelit-.*completari", re.I)
# network mounts in /media are not read (can be slow or down)
MEDIA_SARITE = ("net", "autofs")
_REL = re.compile(r"^[A-Za-z0-9+._~-]+\Z")
# "1" from hotplugNotifier comes before mounting (Hotplug: MOUNT_WAIT_MS); a second look for slow sticks
STICK_ASTEPTARE_MS = 10 * 1000
STICK_A_DOUA_MS = 15 * 1000

# packages refused until next boot (not in signed feed, different base, no space, opkg refused them)
_FINALE = set()
# The built-in OCR service and the standalone command used by plugins are separate requests.
_CERERI = {"ocr": False, "navigator": False, "tesseract": False}
# functions called on the interface thread after the browser has installed (Applications screen refreshes its grid)
_DUPA_NAVIGATOR = []
_SESIUNE = [None]
_CERUTA_LIMBA = [False]
# files on the stick already read, (path, size, mtime): not read again until a stick is inserted
_FOLOSITE = set()
_STICK = {"ceas": None, "a_doua": False, "legatura": None}


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _modul(nume):
	try:
		return __import__("Components." + nume, fromlist=[nume])
	except ImportError:
		return __import__(nume)


def _actualizari():
	return _modul("HdsActualizari")


def _politica():
	try:
		return _modul("HdsLimbiFeed")
	except ImportError:
		# Modules loaded by path in PC tests.
		import importlib.util
		spec = importlib.util.spec_from_file_location("HdsLimbiFeed",
			os.path.join(os.path.dirname(__file__), "HdsLimbiFeed.py"))
		m = importlib.util.module_from_spec(spec)
		spec.loader.exec_module(m)
		return m


def _r():
	return _modul("HdsReinstalare")


def _c(rad, rel):
	return os.path.join(rad or "/", *rel.split("/"))


def _cod(limba):
	return "pt-br" if limba == "pt_BR" else limba.split("_", 1)[0]


def _catalog(rad, limba):
	cod = _cod(limba)
	return _c(rad, "usr/share/enigma2/po/%s/LC_MESSAGES/enigma2.mo" % ("pt_BR" if cod == "pt-br" else cod))


def verifica(date):
	if not isinstance(date, dict) or not isinstance(date.get("limba"), str) \
			or not _LIMBA.fullmatch(date["limba"]):
		raise ValueError("limba nu are un cod bun")
	pachete = date.get("pachete")
	if not isinstance(pachete, list) or len(pachete) > 120 or any(
			not isinstance(n, str) or (n != AJUTOR and not _PACHET.fullmatch(n))
			for n in pachete):
		raise ValueError("lista pachetelor limbii nu e buna")
	return {"limba": date["limba"], "pachete": sorted(set(pachete))}


def citeste(rad="/"):
	try:
		return verifica(_r()._citeste_json(_c(rad, CALE)))
	except ValueError:
		return None


def _limba(rad, text=None):
	if text is None:
		try:
			with open(_c(rad, "etc/enigma2/settings"), encoding="utf-8") as f:
				text = f.read(1024 * 1024)
		except OSError:
			text = ""
	for rand in reversed(text.splitlines()):
		cheie, egal, valoare = rand.partition("=")
		if egal and cheie == "config.osd.language" and _LIMBA.fullmatch(valoare):
			return valoare
	return "ro_RO"


def _instalate(rad):
	A = _actualizari()
	inst = set(A.instalate(rad))
	P = _modul("HdsParteaDoua")
	conf = P.citesteConf(rad)
	if conf and P.radacinaNand(rad) and P.esteMontat(rad, conf):
		cale = _c(rad, P.montare(conf).lstrip("/") + "/var/lib/opkg/status")
		inst.update(s["package"] for s in A.P.citeste_strofe(cale)
			if s.get("status", "").split()[-1:] == ["installed"])
	# NAV8 (0.8.0): and applications installed on the stick (Components/HdsAplicatiiStick: opkg -d hdsstick), so they
	# don't install again in internal memory
	inst.update(_stick().instalate(rad))
	return inst


def _stick():
	try:
		return _modul("HdsAplicatiiStick")
	except ImportError:
		# PC tests load modules by path, without the Components package
		m = sys.modules.get("Components.HdsAplicatiiStick")
		if m is None:
			import importlib.util
			spec = importlib.util.spec_from_file_location("Components.HdsAplicatiiStick",
				os.path.join(os.path.dirname(os.path.abspath(__file__)), "HdsAplicatiiStick.py"))
			m = importlib.util.module_from_spec(spec)
			spec.loader.exec_module(m)
			sys.modules["Components.HdsAplicatiiStick"] = m
		return m


def planNavigator(rad="/", liber_intern=None):
	"""Where the browser is installed (NAV8): internal memory, chosen stick, without a good stick or the linked stick is
	missing (HdsAplicatiiStick.planLoc); same answer for card, web page, and installation. liber_intern in bytes (None: read)"""
	return _stick().planLoc(NAVIGATOR_NEVOIE, rad,
		liber_intern=None if liber_intern is None else liber_intern // (1024 * 1024))


def stare(rad="/", text_setari=None):
	pachete = [n for n in _instalate(rad) if n == AJUTOR or _PACHET.fullmatch(n)]
	# A copy made without network also keeps unfulfilled requests.
	pachete += (citeste(rad) or {}).get("pachete", [])
	return verifica({"limba": _limba(rad, text_setari), "pachete": pachete})


def pregateste(rad, date):
	date = verifica(date)
	if citeste(rad) != date:
		_r()._scrie_json(_c(rad, CALE), date)
	return date


def pastreaza(rad="/", limba=None):
	"""Before update: do not lose still unfulfilled requests."""
	date = stare(rad)
	if limba is not None:
		date["limba"] = limba
	if PREFIX_PO + _cod(date["limba"]) not in date["pachete"]:
		_politica().pastreazaCatalog(rad, date["limba"])
	return pregateste(rad, date)


def _peStick(rad):
	"""Vu+ Solo SE with the second part: internal memory (NAND) receives only languages, and those on a stick"""
	P = _modul("HdsParteaDoua")
	return bool(P.citesteConf(rad) and P.radacinaNand(rad))


def navigatorLipsa(rad="/"):
	"""Browser program missing from the receiver (Vu+ Solo SE and other MIPS without it in the image)"""
	return not os.access(_c(rad, BINAR_NAVIGATOR), os.X_OK)


def lipsa(rad="/", limba=None, ocr=False, navigator=False):
	"""Missing packages: chosen language without catalog, help the user had, and when ocr is true (image
	subtitle translation requires it), text recognition; when browser is true (user requested it from
	Applications), web browser."""
	date = citeste(rad)
	limba = _limba(rad) if limba is None else limba
	inst = _instalate(rad)
	nav = [n for n in NAVIGATOR if n not in inst] if navigator and navigatorLipsa(rad) else []
	ocr_lipsa = [n for n in OCR if n not in inst] if (
		ocr and not os.access(_c(rad, BINAR_OCR), os.X_OK) and not _peStick(rad)) else []
	trad = [n for n in _TRADUCERE_LOCALA if n not in inst]
	if not _LIMBA.fullmatch(limba):
		return sorted(set(nav + ocr_lipsa + trad))
	cod = _cod(limba)
	po = PREFIX_PO + cod
	automata = _politica().optiuni(rad)["hds_limbi_feed"]
	rez = [po] if automata and po not in inst and (
		not os.path.isfile(_catalog(rad, limba)) or _politica().separate(rad)) else []
	# Old help requests remain valid after settings restore.
	for n in (date or {}).get("pachete", []):
		if n in (AJUTOR, AJUTOR + "-" + cod) and n not in inst:
			rez.append(n)
	if automata and _politica().optiuni(rad)["hds_limbi_completari"]:
		rez += [n for n in _politica().completari(limba) if n not in inst]
	rez += ocr_lipsa
	# UNI0212B: OCR models requested separately (ocr true) remain, as in unire-083; LMB1 does not request them on language change
	if ocr:
		rez += [n for n in _MODELE_OCR if n not in inst]
	return sorted(set(rez + nav + trad))


def _oricare(nume):
	return True


# ---------------------------------------------------------------- add-on file from USB (offline)

def _cheie(cale):
	try:
		st = os.stat(cale)
	except OSError:
		return None
	return (cale, st.st_size, int(st.st_mtime))


def _caleCheie(sursa):
	fel, cale = sursa
	return cale if fel == "zip" else os.path.join(cale, "stare.json")


def candidatiStick(rad="/", toate=False):
	"""[(type, path)], type "zip" or "folder": add-ons files on sticks and disks in /media (zip, unzipped
	hdsatelit-completari folder, directly or in a folder with the zip's name); without those already read
	(all=True: them too). Only folder listings, no reads: works on the interface thread too."""
	rez = []
	media = _c(rad, "media")
	try:
		puncte = sorted(os.listdir(media))
	except OSError:
		return rez
	for p in puncte:
		if p in MEDIA_SARITE:
			continue
		d = os.path.join(media, p)
		try:
			nume = sorted(os.listdir(d))
		except OSError:
			continue
		for n in nume:
			cale = os.path.join(d, n)
			if _ZIP_STICK.match(n) and os.path.isfile(cale):
				rez.append(("zip", cale))
			elif n == DOSAR_STICK and os.path.isfile(os.path.join(cale, "stare.json")):
				rez.append(("dosar", cale))
			elif _DOSAR_DESCARCAT.match(n) and os.path.isfile(os.path.join(cale, DOSAR_STICK, "stare.json")):
				rez.append(("dosar", os.path.join(cale, DOSAR_STICK)))
	if not toate:
		rez = [x for x in rez if _cheie(_caleCheie(x)) not in _FOLOSITE]
	return rez


class SursaStick(object):
	"""Reader of the add-ons file, instead of urlopen (HdsActualizari._cere, descarca_stare, descarca_pachete,
	HdsParteaDoua.feedSemnat): address from the base feed (public or test) -> file in zip or folder. What is missing gives
	OSError, like a failed request; a path with ".." or strange signs is refused. The zip remains open until close()."""

	def __init__(self, fel, cale, baza, adresa_feed):
		self.fel, self.cale = fel, cale
		self.zip = None
		self.prefix = ""
		self.prefixe = tuple("%s/%s/%s/" % (adresa_feed, canal, baza) for canal in ("public", "proba"))
		if fel == "zip":
			self.zip = zipfile.ZipFile(cale)
			stari = [n for n in self.zip.namelist() if n == "stare.json" or n.endswith("/stare.json")]
			if not stari:
				self.inchide()
				raise OSError("stare.json lipsește din fișier")
			ales = min(stari, key=lambda n: (n.count("/"), n))
			self.prefix = ales[:-len("stare.json")]

	def cheie(self):
		return _cheie(_caleCheie((self.fel, self.cale)))

	def deschide(self, cerere, timeout=None):
		adresa = getattr(cerere, "full_url", cerere)
		rel = next((adresa[len(p):] for p in self.prefixe if adresa.startswith(p)), None)
		if rel is None or any(not _REL.match(x) or x in (".", "..") for x in rel.split("/")):
			raise OSError("adresă din afara completărilor")
		if self.zip is not None:
			try:
				return self.zip.open(self.prefix + rel)
			except KeyError:
				raise OSError("lipsește din fișier: %s" % rel)
		return open(os.path.join(self.cale, *rel.split("/")), "rb")

	def inchide(self):
		if self.zip is not None:
			try:
				self.zip.close()
			except Exception:
				pass
			self.zip = None


def _desfacut(strofa, marime):
	try:
		return int(strofa.get("installed-size") or 0) or LOC_FACTOR * marime
	except (TypeError, ValueError):
		return LOC_FACTOR * marime


def _cacheStick(rad, pe_stick):
	"""Keeps the destination directory open: removing the stick does not redirect the download to flash."""
	S = _stick()
	if S.destinatieGata(rad):
		raise OSError('stocarea externa nu mai este montata')
	cale = _c(rad, pe_stick.lstrip('/'))
	fd = os.open(cale, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
	try:
		if S.destinatieGata(rad) or os.fstat(fd).st_dev != os.stat(cale).st_dev:
			raise OSError('stocarea externa s-a schimbat')
		return '/proc/%d/fd/%d/hds-cache-completari' % (os.getpid(), fd), fd
	except Exception:
		os.close(fd)
		raise


def _nevoieInterna(rad, server, intrari):
	"""Bytes the packages take in internal memory: the unpacked size from the signed stare.json, otherwise from the size of the .ipk."""
	A = _actualizari()
	sisteme = [fs for _d, punct, fs, _o in _stick().montari(rad) if punct == "/"]
	comprimat = bool(sisteme) and sisteme[-1] in FS_COMPRIMATE
	total = 0
	for x in intrari:
		m = None
		try:
			m = A._marime_instalarii(A.pachet_din_stare(server, x["nume"], x["arhitectura"]) or {})
		except (AttributeError, KeyError, TypeError):
			pass
		if m is None:
			total += int(x["marime"] * (FACTOR_COMPRIMAT if comprimat else FACTOR_BLOCURI))
		else:
			total += m["octeti"] * 3 // 4 if comprimat else m["octeti"] + 4096 * m["intrari"]
	return total


def _instaleaza(rad, pachete, sursa=None, reinstaleaza=False, verifica_feed=None, destinatie_stick=False, numai_intern=False, plan_doar=None,
		citit=None):
	"""Same signature and same verified files as for updates, with dependencies from signed indexes. Returns
	{"puse": [...], "finale": [...] (not retried until next boot), "amanat": True when worth retrying (no
	network, opkg busy), "loc": (required, free) in bytes when it didn't fit, "stick": reason when the file on
	the stick could not be used}. source=(type,
	path) from candidatiStick: add-ons file on the stick instead of the server (no credentials, whatever the receiver
	channel: file is made from the public feed). A broken, unsigned file, from another receiver, or missing the requested
	package does nothing final: packages wait for internet or another stick.
	reinstaleaza=True reinstalls deleted files even if the version already appears in opkg; all checks remain.
	CAN2112B: numai_intern=True puts the packages, with everything they need, in internal memory, on a receiver whose image keeps
	them for the stick (the user's choice). plan_doar={} installs nothing and receives {"nevoie", "liber"} (bytes, reserve included).
	citit={}: the same dictionary given to the next calls does not read the feed again. For these additions (destinatie_stick or
	numai_intern) a package without its dependencies does not stop the others asked with it, and "motiv" says why something was
	not installed, "lipseste" = what the feed does not have."""
	rez = {"puse": [], "finale": [], "amanat": False, "loc": None, "stick": None, "motiv": "", "lipseste": "", "absente": []}
	cerute = tuple(pachete)
	if not destinatie_stick and not numai_intern:
		try:
			from Components.HdsCompletariAutomate import pachete as completariAutomate
			ale_stickului = set(pachete) & set(completariAutomate(rad))
			if ale_stickului and all(n.startswith(PREFIX_PO) for n in ale_stickului):
				# CAN2112B: the menu language goes in internal memory when there is no stick to hold it
				from Components.HdsCompletariAutomate import stickBun
				numai_intern = not stickBun(rad)
			destinatie_stick = bool(ale_stickului) and not numai_intern
		except ImportError:
			pass

	def motiv(text):
		if text:
			rez["motiv"] += ("; " if rez["motiv"] else "") + str(text)
			if plan_doar is None:
				_spuneMotivul(cerute, str(text))

	def final(nume, cauza=""):
		rez["finale"] = sorted(set(rez["finale"]) | set(nume))
		motiv(cauza)
		return rez

	def amanat(cauza=""):
		rez["amanat"] = True
		motiv(cauza)
		return rez

	def stick_rau(motiv):
		rez["stick"] = str(motiv) or "?"
		print("[HdsLimbaRestaurare] fisierul de pe stick nu se foloseste: %s" % rez["stick"])
		rez["motiv"] = rez["stick"]
		return amanat()

	def refuzat(cauza):
		return stick_rau(cauza) if sursa is not None else final(pachete, cauza)

	A = _actualizari()
	P = _modul("HdsParteaDoua")
	pc = A.P.citeste_configurarea(rad)
	if sursa is None:
		canal, surse, baza = A.canalul(rad, pc)
		# 0.7.9 (UNF9): the feed in addresses can also be a unique feed (different base than the written one); stare.json decides below
		if canal not in ("public", "proba") or not surse \
				or not A.baza_feed_potrivita(baza, A.baza_receptorului(rad)):
			return final(pachete, "receptorul nu foloseste feedul HD Satelit al bazei lui (%s, %s)" % (canal, baza))
	else:
		canal, surse, baza = "public", [], A.baza_receptorului(rad)
		if not baza:
			return stick_rau("baza receptorului nu se știe")
	conf = P.citesteConf(rad)
	# LMB1: requested language goes directly to flash, with space check below.
	pe_stick = not numai_intern and conf and P.radacinaNand(rad) and P.idLegat(rad) and not _politica().optiuni(rad)["hds_limbi_feed"]
	lacat = P.ocupaOperatia(rad)
	if lacat is None:
		return amanat("alta operatie cu pachete e in curs")
	dosar = _c(rad, "tmp/hds-limba-restaurare")
	stick = None
	cache_fd = None
	legaturi_scoase = False
	try:
		adresa = A.adresa_stare(canal, baza).rsplit("/", 1)[0]
		deschide = None
		if sursa is not None:
			try:
				stick = SursaStick(sursa[0], sursa[1], baza, A.ADRESA_FEED)
			except (OSError, zipfile.BadZipFile, ValueError) as e:
				_FOLOSITE.add(_cheie(_caleCheie(sursa)))
				return stick_rau(e)
			_FOLOSITE.add(stick.cheie())
			deschide = stick.deschide
		limbi = [n for n in pachete if n.startswith(PREFIX_PO)]
		if pe_stick and limbi:
			# Does not duplicate languages intended for the stick in internal memory.
			ok, _mesaj = P.actualizeazaContinut(rad, lacat=lacat, cerute=limbi, deschide=deschide)
			if not ok:
				return stick_rau(_mesaj) if stick else amanat(_mesaj)
			pachete = [n for n in pachete if n not in limbi]
			rez["puse"] = sorted(set(limbi) & _instalate(rad))
			if not pachete:
				return rez
		credentiale = A.citeste_netrc(rad) if canal == "proba" else None
		citit = {} if citit is None else citit
		tinut = citit.get("feed")
		server, eroare = (tinut[0], None) if tinut else A.descarca_stare(adresa + "/stare.json", credentiale, deschide=deschide)
		if eroare:
			return stick_rau(server.get("eroare") or eroare) if stick else amanat("feedul nu se citeste: %s" % (server.get("eroare") or eroare,))
		# VAN1 (0.8.0): imagine_noua only when it is also for this receiver (a model left out by a version has no new
		# image to put, so its languages come from the feed as before); architectures from arch.conf
		# Offline media has no feed URL. Use the signed base with the same unified-feed checks as online.
		scrisa = A.baza_receptorului(rad)
		baza_feed = server.get("baza") if stick else baza
		if (stick and not A.baza_feed_potrivita(baza_feed, scrisa)) or A.motiv_baza(server, baza_feed, scrisa) \
				or A.imagine_noua_pentru(server, pc.arhitecturi) \
				or server.get("canal", canal) != canal:
			return refuzat("fișierul e pentru altă versiune (%s), receptorul are %s" % (server.get("baza"), baza))
		if stick:
			# architectures from the file; feedSemnat keeps only the receiver's (arch.conf)
			surse = [("", "", arh) for arh in sorted(server.get("indexuri") or {})]
		try:
			feed = tinut[1] if tinut else P.feedSemnat(A, adresa, server, surse, pc, credentiale, deschide)
		except (OSError, ValueError) as e:
			return stick_rau(e) if stick else amanat("feedul nu se citeste: %s" % e)
		# Only add-ons of the chosen language that actually exist in the model's signed index. Requested
		# separately from the full OCR (which would bring all eight models). Help and
		# OCR model are optional: their absence in the feed does not refuse the catalog. lipsa()
		# has already requested only the saved language's add-ons.
		citit["feed"] = (server, feed)
		absente = [n for n in pachete if n not in feed]
		if stick:
			# what is not in the file waits for internet (not final)
			rez["amanat"] = bool(absente)
		else:
			rez["absente"] = absente
			final(absente, "nu sunt in feed: %s" % ", ".join(absente) if absente else "")
		pachete = [n for n in pachete if n in feed]
		if not pachete:
			if stick:
				rez["stick"] = "fișierul nu are pachetele cerute"
			return rez
		inst = dict(A.instalate(rad, pc))
		if destinatie_stick:
			inst.update(_stick().instalate(rad))
		if verifica_feed is not None and not verifica_feed(feed, inst, A):
			return refuzat('setul de pachete cerut nu este complet in feed')
		if reinstaleaza:
			# EPF1: a screen deleted from the gallery may still have the opkg entry.
			for nume in pachete:
				inst.pop(nume, None)
		for virtual, furnizori in A.furnizate(rad, pc).items():
			if virtual not in inst and furnizori:
				inst[virtual] = furnizori[0][0] or inst.get(furnizori[0][1], "")

		def planul(nume):
			plan = P.planContinut(feed, inst, nume, A, permise=_oricare)
			if destinatie_stick:
				# Drivers and firmware must exist before mounting external storage.
				interne = [x["nume"] for x in plan if _stick().numaiIntern(x["nume"])]
				if interne:
					eroare = ValueError("numai in memoria interna: %s" % ", ".join(interne[:3]))
					eroare.drivere = True
					raise eroare
			return plan
		try:
			plan = planul(pachete)
		except ValueError as e:
			if not (destinatie_stick or numai_intern):
				return refuzat(e)
			# CAN2112B: on H8.2H Plus the browser, without a library in the feed, had stopped all 16 additions
			bune, refuzate = [], []
			for n in pachete:
				try:
					planul([n])
					bune.append(n)
				except ValueError as eroare:
					refuzate.append(n)
					motiv("%s: %s" % (n, eroare))
					rez["lipseste"] = rez["lipseste"] or getattr(eroare, "lipseste", "")
					rez["drivere"] = rez.get("drivere") or getattr(eroare, "drivere", False)
			if not refuzate or not bune:
				return refuzat(e) if sursa is not None or not refuzate else final(pachete)
			if sursa is not None:
				# a file on a USB stick does nothing final: these wait for internet or for another file
				rez["amanat"] = True
			else:
				final(refuzate)
			pachete = bune
			try:
				plan = planul(pachete)
			except ValueError as eroare:
				return refuzat(eroare)
		if not plan:
			return rez
		intrari, eroare = A.pachete_semnate({"stare": server},
			{"server": server, "pachete": plan})
		if eroare or A.pachete_straine(intrari, pc.arhitecturi):
			return refuzat(eroare or "pachete pentru alt model")
		nevoie = sum(_desfacut(feed.get(x["nume"]) or {}, x["marime"]) for x in intrari) + LOC_REZERVA
		if destinatie_stick:
			nevoie += sum(x['marime'] for x in intrari)
		elif numai_intern:
			nevoie = _nevoieInterna(rad, server, intrari) + LOC_REZERVA
		liber = A.loc_liber(rad or "/")
		if plan_doar is not None:
			plan_doar.update(nevoie=nevoie, liber=liber)
			return rez
		# NAV8 (0.8.0): browser that doesn't fit in internal memory goes to the stick or USB disk (opkg -d, then links
		# from /usr to the stick); space is also calculated there
		S = _stick()
		pe_stick = None
		if destinatie_stick or not numai_intern and any(n in NAVIGATOR or n in _TRADUCERE_LOCALA for n in pachete):
			if destinatie_stick:
				# List removed from the image for space goes exclusively to the stick, even if flash seems free.
				loc = S.planLoc(nevoie - LOC_REZERVA, rad, liber_intern=0)
			else:
				minim = NAVIGATOR_NEVOIE if any(n in NAVIGATOR for n in pachete) else 0
				loc = S.planLoc(max(nevoie - LOC_REZERVA, minim), rad)
			if loc["unde"] == S.STICK:
				ok, pe_stick = S.leaga(loc["punct"], rad)
				if not ok:
					rez["loc"] = (nevoie, liber or 0)
					return amanat(pe_stick) if destinatie_stick else final(pachete, pe_stick)
				liber = S.liberMib(_c(rad, pe_stick.lstrip("/"))) * 1024 * 1024
			elif destinatie_stick:
				rez['asteapta_stick'] = True
				return amanat("nu are loc pe stick: trebuie %d MB (%s)" % (nevoie // 1048576 + 1, loc["unde"]))
			elif loc["unde"] in (S.STICK_LIPSA, S.FARA_STICK) and S.idLegat(rad):
				rez["loc"] = (nevoie, liber or 0)
				return final(pachete, "stickul legat lipseste sau e plin")
		if liber is not None and liber < nevoie:
			rez["loc"] = (nevoie, liber)
			cauza = "nu are loc: trebuie %d MB, sunt %d MB" % (nevoie // 1048576 + 1, liber // 1048576)
			if destinatie_stick:
				rez['asteapta_stick'] = True
				return amanat(cauza)
			return final(pachete, cauza)
		if destinatie_stick:
			try:
				dosar, cache_fd = _cacheStick(rad, pe_stick)
			except OSError as e:
				return amanat("dosarul de descarcare de pe stick: %s" % e)
		cai, eroare = A.descarca_pachete(intrari, adresa, credentiale, dosar, deschide)
		if eroare:
			if stick:
				return stick_rau(eroare[1])
			cauza = "descarcarea: %s" % " ".join(str(x) for x in eroare)
			if eroare[0] == "descarcare":
				return amanat(cauza)
			return final(pachete, cauza)
		comanda = _r()._opkg(rad, None)
		if not comanda:
			return final(pachete, "opkg lipseste")
		if reinstaleaza:
			comanda += ["--force-reinstall"]
		if A.opkg_ocupat(rad) or _actualizare_in_lucru(A):
			return amanat("opkg e ocupat")
		if pe_stick:
			# STK0612A: guard right before opkg: mounted stick, stable link (not folder), opkg destination the real path of
			# the stick; otherwise nothing (AS543: an installation started by itself was writing to internal memory)
			oprit = S.destinatieGata(rad)
			if oprit:
				print("[HdsLimbaRestaurare] pe stick nu se instaleaza acum: %s" % oprit)
				return amanat(oprit)
			_r()._ruleaza(comanda + ["install", "-d", S.DEST] + cai, 1800)
			S.dupaInstalare(rad)
		elif numai_intern:
			if S.idLegat(rad):
				# Our links lead to a stick that is out, or to files the package brings now: opkg would write through them. Without the
				# stick destination the packages from the stick do not count as installed. S.repara() puts both back, below.
				legaturi_scoase = True
				S.puneDestinatiaOpkg(rad, False)
				S.reconciliaza(rad, numai_scoate=True)
			_r()._ruleaza(comanda + ["install"] + cai, 1800)
		else:
			_r()._ruleaza(comanda + ["install"] + cai, 600)
		dupa = set(A.instalate(rad, pc)) if numai_intern else _instalate(rad)
		rez["puse"] = sorted(set(rez["puse"]) | (set(pachete) & dupa))
		# what opkg didn't put (another package would overwrite its files, a refused dependency) is not resumed at 5 minutes
		nepuse = [n for n in pachete if n not in dupa]
		return final(nepuse, "opkg nu a pus %s: %s" % (", ".join(nepuse), _cauzaOpkg(comanda, cai)) if nepuse else "")
	finally:
		if legaturi_scoase:
			_stick().repara(rad)
		A.goleste_dosarul(dosar)
		if cache_fd is not None:
			os.close(cache_fd)
		P.elibereazaOperatia(lacat)
		if stick is not None:
			stick.inchide()


def _spuneMotivul(cerute, text):
	"""In the interface log, once until it changes: canary 0.8.2, nine "installs itself" and never why it did not."""
	if _MOTIVE_SPUSE.get(cerute) != text:
		_MOTIVE_SPUSE[cerute] = text
		print("[HdsLimbaRestaurare] neinstalat %s%s: %s" % (", ".join(cerute[:3]), " (+%d)" % (len(cerute) - 3) if len(cerute) > 3 else "", text))


def _cauzaOpkg(comanda, cai):
	"""After a refusal, the same request without installing anything (--noaction), only for what opkg answers."""
	_cod, text = _r()._ruleaza_iesire(comanda + ["--noaction", "install"] + cai, 300)
	randuri = [r.strip(" *\t") for r in text.splitlines() if r.lstrip().startswith("*") or "rror" in r]
	return " / ".join(dict.fromkeys(r for r in randuri if r))[:400] or "fara raspuns de la opkg"


def _actualizare_in_lucru(A):
	actualizare = getattr(A, "actualizari", None)
	return actualizare is not None and (
		actualizare.faza != "liber" or actualizare.repornire)


def _aleCompletarilor(rad="/"):
	"""CAN2112B: packages this image keeps for the stick or for the user's choice. HdsCompletariAutomate is the only one that
	installs them (it says what is missing and where to put it); here only the menu language is still requested."""
	try:
		from Components.HdsCompletariAutomate import pachete
		return set(n for n in pachete(rad) if not n.startswith(PREFIX_PO))
	except ImportError:
		return set()


def navigatorDinCompletari(rad="/"):
	"""True on the images that keep the browser for the stick or for the user's choice (Screens/HdsCompletari.py)."""
	return bool(set(NAVIGATOR) & _aleCompletarilor(rad))


def lucreaza(rad="/", limba=None, ocr=False, navigator=False):
	"""Server first; without network or when the server doesn't respond, add-ons file on the stick (if an unread one exists)."""
	# A receiver without internet still takes everything from the additions file on a USB stick, as before.
	sarite = _FINALE | (set() if _actualizari().fara_retea(rad) and candidatiStick(rad) else _aleCompletarilor(rad))
	cerute = [n for n in lipsa(rad, limba, ocr, navigator) if n not in sarite]
	rez = _completeaza(rad, cerute)
	# Keep optional plugin dependencies out of the language, browser and full OCR transactions.
	if _CERERI["tesseract"] and rez["stare"] == "gata":
		if _areTesseract(rad) or "tesseract" in _instalate(rad) or "tesseract" in _FINALE:
			_CERERI["tesseract"] = False
		else:
			plugin = _completeaza(rad, ["tesseract"])
			_CERERI["tesseract"] = plugin["stare"] == "amanat"
			if not cerute:
				return plugin
	return rez


def _completeaza(rad, cerute):
	if not cerute:
		return {"stare": "gata", "puse": [], "cerute": []}
	A = _actualizari()
	if A.opkg_ocupat(rad) or _actualizare_in_lucru(A):
		return {"stare": "amanat", "puse": [], "cerute": cerute}
	rez = None
	puse = []
	if not A.fara_retea(rad):
		rez = _instaleaza(rad, cerute)
		_FINALE.update(rez["finale"])
		puse = list(rez["puse"])
	if rez is None or rez["amanat"]:
		for sursa in candidatiStick(rad):
			ramase = [n for n in cerute if n not in _FINALE and n not in puse]
			if not ramase:
				break
			r = _instaleaza(rad, ramase, sursa)
			_FINALE.update(r["finale"])
			puse += r["puse"]
			r["sursa"] = "stick"
			rez = r
			if not r["stick"]:
				break
	if rez is None:
		return {"stare": "amanat", "puse": [], "cerute": cerute}
	return {"stare": "amanat" if rez["amanat"] else "gata", "puse": sorted(set(puse)), "cerute": cerute,
		"finale": rez["finale"], "loc": rez["loc"], "sursa": rez.get("sursa", "retea"), "stick": rez.get("stick")}


def instaleazaDinStick(pachete, rad="/", surse=None):
	"""Install the requested driver and its firmware from the selected signed media."""
	rez = {"puse": [], "finale": [], "amanat": False, "loc": None, "stick": None, "gasit": False}
	if surse is None:
		surse = candidatiStick(rad, toate=True)
	for sursa in surse:
		# Unlike optional language assets, firmware and the module form one request.
		rez = _instaleaza(rad, list(pachete), sursa,
			verifica_feed=lambda feed, inst, A: all(p in feed or p in inst for p in pachete))
		rez["gasit"] = True
		if rez["puse"] or not rez["stick"]:
			break
	return rez


def _aleasa():
	# Cursor in the list changes the temporary value. Only the saved choice is downloaded.
	return _politica().aleasa()


def _asteaptaAlegerea():
	try:
		from Components.config import config
		return bool(config.misc.firstrun.value) and not _CERUTA_LIMBA[0]
	except (ImportError, AttributeError, KeyError):
		return False


def _activeaza(refa=False):
	from Components.Language import language
	try:
		_politica().restaureazaCatalog()
	except OSError as e:
		print("[HdsLimbaRestaurare] catalogul pastrat asteapta: %s" % e)
	aleasa = _aleasa()
	language.getLanguageList()
	if _asteaptaAlegerea():
		# First start: until GREEN the menus are in the language on the wizard's row (country or user). Nothing is saved yet, so
		# the saved language is the factory English, which appeared after a minute under a wizard in the user's language.
		return
	if aleasa in language.lang and (refa or language.getActiveLanguage() != aleasa):
		if refa:
			import gettext
			cale = os.path.abspath(_catalog('/', aleasa))
			for cheie in list(gettext._translations):
				if cheie[1] == cale:
					gettext._translations.pop(cheie, None)
		language.activateLanguage(aleasa)


def _ocrCerut():
	"""Interface thread: text recognition is requested by subtitle translation in the image (or by "DVB
	subtitle enlargement" = OCR, or by its value saved in a copy put on an image without OCR)."""
	if _CERERI["ocr"]:
		return True
	try:
		from Components import HdsOcrSubtitrari
		if HdsOcrSubtitrari.esteOcrPornit():
			return True
	except Exception:
		pass
	try:
		from Components.HdsSubtitrariAspect import initConfig
		return initConfig().hds_marire_dvb.saved_value == "ocr"
	except Exception:
		return False


def numeLimba(cod):
	"""Language name as in the "Menu language" list, in the language the menus are in now"""
	try:
		from Components.Language import language
		from Components.language_cache import LANG_TEXT
		date = language.toate.get(cod)
		cheie = "%s_%s" % (date[1], date[2]) if date else cod
		return LANG_TEXT.get(language.getLanguage(), {}).get(cheie) or (date[0] if date else cod)
	except Exception:
		return cod


def textSeDescarca(nume):
	"""Message after choosing a language from the feed (menu, wizard, web)"""
	return _t("Limba %s se descarcă și se instalează singură când receptorul are internet. "
		"Până atunci meniurile sunt în engleză.") % nume


def _parti(limba, cerute):
	parti = []
	if any(n.startswith(PREFIX_PO) for n in cerute):
		parti.append(_t("limba %s") % numeLimba(limba))
	if any(n in OCR or n.startswith("hds-ocr-modele-") for n in cerute):
		parti.append(_t("recunoașterea textului pentru subtitrări"))
	if any(n in NAVIGATOR for n in cerute):
		parti.append(_t("navigatorul web"))
	return parti


def _mesaj(text):
	s = _SESIUNE[0]
	if s is None or not text:
		return
	try:
		from Screens import HdsAnuntRetea
		HdsAnuntRetea.arata(s, text, "", DURATA_MESAJ_MS)
	except Exception as e:
		print("[HdsLimbaRestaurare] mesaj: %r" % (e,))


def _probabilLipsa(limba, ocr, rad="/", navigator=False):
	"""Interface thread, without opkg: what seems to be missing (language catalog, OCR program, browser), except for refused
	ones"""
	rez = []
	if _politica().optiuni(rad)["hds_limbi_feed"] and limba and _LIMBA.fullmatch(limba) and not os.path.isfile(_catalog(rad, limba)) \
			and PREFIX_PO + _cod(limba) not in _FINALE:
		rez.append(PREFIX_PO + _cod(limba))
	if ocr and not os.access(_c(rad, BINAR_OCR), os.X_OK) and not (set(OCR) & _FINALE):
		rez += list(OCR)
	if ocr:
		rez += [n for n in _MODELE_OCR if n not in _FINALE and not os.path.isfile(
			_c(rad, "usr/share/hds-ocr/tessdata/" + n[len("hds-ocr-modele-"):].replace("-", "_") + ".traineddata"))]
	if navigator and navigatorLipsa(rad) and not (set(NAVIGATOR) & _FINALE):
		rez += list(NAVIGATOR)
	for n in _TRADUCERE_LOCALA:
		fisier = "usr/bin/" + n if n in ("hds-traducator", "hds-vorbire", "hds-paul") else \
			"usr/share/hds-traducere/" + n[len("hds-traducere-model-"):] + "/model.bin"
		if n not in _FINALE and not os.path.isfile(_c(rad, fisier)):
			rez.append(n)
	if rez:
		sarite = _aleCompletarilor(rad)
		rez = [n for n in rez if n not in sarite]
	return rez


def _ocrPus(puse):
	if any(n in OCR or n.startswith("hds-ocr-modele-") for n in puse):
		try:
			from Components import HdsOcrSubtitrari
			HdsOcrSubtitrari.dupaInstalare()
		except Exception as e:
			print("[HdsLimbaRestaurare] OCR dupa instalare: %r" % (e,))


def _navigatorPus(spune=True):
	_CERERI["navigator"] = False
	try:
		from Components.SystemInfo import SystemInfo
		SystemInfo["HdsNavigator"] = True
	except Exception as e:
		print("[HdsLimbaRestaurare] SystemInfo HdsNavigator: %r" % (e,))
	for f in list(_DUPA_NAVIGATOR):
		try:
			f()
		except Exception as e:
			print("[HdsLimbaRestaurare] dupa navigator: %r" % (e,))
	if not spune:
		return
	text = _t("Navigatorul web este instalat. Îl găsești în Aplicații și în Media > Navigator web.")
	if "hds-navigator" in _stick().instalate():
		text += " " + _t("Este pe stick: lasă stickul în receptor ca să pornească.")
	_mesaj(text)


def dupaCompletari(puse, oprit=False):
	"""CAN2112B, interface thread: packages placed by HdsCompletariAutomate work without restarting the interface, like those
	installed from here. The browser says it is ready only to the user who asked for it in Applications. oprit = the rest does not
	come now (the stick is out, the feed refused)."""
	_ocrPus(puse)
	if set(NAVIGATOR) & set(puse) and not navigatorLipsa():
		_navigatorPus(spune=_CERERI["navigator"])
	elif oprit:
		_CERERI["navigator"] = False
	if any(n.startswith("enigma2-plugin-") for n in puse):
		try:
			from Components.PluginComponent import plugins
			from Tools.Directories import resolveFilename, SCOPE_PLUGINS
			plugins.readPluginList(resolveFilename(SCOPE_PLUGINS))
		except Exception as e:
			print("[HdsLimbaRestaurare] pluginurile noi: %r" % (e,))


class _Ceas:
	def __init__(self, repede=False):
		from enigma import eTimer
		self.lucrare = None
		self.din_nou = False
		self.anuntat = None
		self.stick_anuntat = None
		self.repede_pana = time.time() + REPEDE_S if repede else 0
		self.ceas = eTimer()
		try:
			self.legatura = self.ceas.timeout.connect(self.verifica)
		except AttributeError:
			self.ceas.callback.append(self.verifica)
		self.ceas.start(REPEDE_MS if repede else PRIMA_MS, True)

	def grabeste(self):
		"""a user choice: try now, then frequently, 3 minutes; a work in progress resumes immediately after it"""
		self.repede_pana = time.time() + REPEDE_S
		# a new request (another language, OCR, inserted stick): file on the stick is read again
		_FOLOSITE.clear()
		if self.lucrare is not None:
			self.din_nou = True
			return
		self.ceas.stop()
		self.verifica()

	def verifica(self):
		from Components.HdsImportSurse import Lucrare
		if self.lucrare is not None:
			return
		# Before wizard confirmation, do not bring OCR/help for the temporary language.
		aleasa = "" if _asteaptaAlegerea() else _aleasa()
		ocr = _ocrCerut()
		nav = bool(_CERERI["navigator"])
		self._anunta(aleasa, ocr, nav)
		self.lucrare = Lucrare(lambda: lucreaza(limba=aleasa, ocr=ocr, navigator=nav), self.gata)

	def _anunta(self, aleasa, ocr, nav=False):
		"""Start announcement, only once, only when something is missing and the receiver has a network"""
		try:
			cerute = _probabilLipsa(aleasa, ocr, navigator=nav)
			# without session (OCR requested from legaNucleul before boot) the announcement waits for the next attempt
			if not cerute or _SESIUNE[0] is None:
				return
			if _actualizari().fara_retea("/"):
				# without network: only when there is an unread add-ons file on the stick, once per stick
				stickuri = tuple(candidatiStick())
				if stickuri and stickuri != self.stick_anuntat:
					self.stick_anuntat = stickuri
					self.anuntat = _parti(aleasa, cerute)
					_mesaj(_t("Am găsit completările pe stick. Se instalează."))
				return
			parti = _parti(aleasa, cerute)
			if parti and self.anuntat != parti:
				self.anuntat = parti
				if set(cerute) <= set(NAVIGATOR):
					_mesaj(_t("Se instalează navigatorul web. Durează câteva minute; un mesaj îți spune când e gata."))
				else:
					_mesaj(_t("Se instalează completările receptorului: %s.") % ", ".join(parti))
		except Exception as e:
			print("[HdsLimbaRestaurare] anunt: %r" % (e,))

	def gata(self, rez, eroare):
		self.lucrare = None
		if eroare:
			print("[HdsLimbaRestaurare] reincerc: %s" % type(eroare).__name__)
		# Callback is on the interface thread, after background work.
		try:
			_activeaza()
			self._dupa(rez or {})
		finally:
			if self.din_nou:
				self.din_nou = False
				self.ceas.start(100, True)
			elif eroare or not rez or rez.get("stare") == "amanat" or _CERERI["tesseract"] or _asteaptaAlegerea():
				self.ceas.start(REPEDE_MS if time.time() < self.repede_pana else REINCERCARE_MS, True)

	def _dupa(self, rez):
		puse = rez.get("puse") or []
		_ocrPus(puse)
		if _CERERI["navigator"] and set(NAVIGATOR) & set(rez.get("cerute") or []):
			if self._dupaNavigator(rez, puse):
				self.anuntat = None
				return
		if rez.get("sursa") == "stick" and rez.get("stick") and not puse and self.anuntat is not None:
			# file on the stick is broken, unsigned, from another model or version: once per stick
			self.anuntat = None
			# 0.7.5: file no longer on the image page (Eduard 13.11.2026 11:44), so we don't send the user there
			_mesaj(_t("Fișierul cu completările de pe stick nu se potrivește cu acest receptor (alt model sau altă "
				"versiune) sau este stricat. Leagă receptorul la internet: completările se instalează singure."))
			return
		if self.anuntat is None or (rez.get("stare") == "amanat" and not puse):
			return
		self.anuntat = None
		if rez.get("loc"):
			trebuie, liber = rez["loc"]
			_mesaj(_t("Completările receptorului nu încap: trebuie %d MB liberi, sunt %d MB.") % (
				trebuie // 1048576 + 1, liber // 1048576))
		elif puse:
			_mesaj(_t("Completările receptorului sunt instalate."))
		elif rez.get("finale"):
			_mesaj(_t("Completările receptorului nu se pot instala acum. Receptorul încearcă din nou la următoarea "
				"pornire."))

	def _dupaNavigator(self, rez, puse):
		"""End of a browser installation requested by the user: its message (whatever the announcement was) and, when put,
		menu entries (SystemInfo["HdsNavigator"], read at menu opening) and Applications grid, without restarting the
		interface. True when the result is final (something was told to the user), False when retrying (no network, opkg busy)."""
		if set(NAVIGATOR) & set(puse) and not navigatorLipsa():
			_navigatorPus()
			return True
		if rez.get("loc"):
			_CERERI["navigator"] = False
			trebuie, liber = rez["loc"]
			_mesaj(textNavigatorNuIncape(trebuie, liber))
			return True
		if rez.get("stare") == "amanat":
			return False
		_CERERI["navigator"] = False
		_mesaj(_t("Navigatorul web nu se poate instala acum: nu este încă în feedul versiunii acestui receptor. "
			"Încearcă din nou după actualizarea receptorului."))
		return True


_CEAS = []
_PORNIRE = []


def _pastreazaPornirea(limba):
	# Only files and links on disk, no access to the config tree.
	pastreaza(limba=limba)
	_stick().repara()
	_mutaInterne()


def _mutaInterne():
	"""STK0612A (AS543): Packages arriving on the stick from 0.8.0 that do not run from there (access modules and their libraries,
	languages, help, OCR, image parts) move themselves to internal memory when space permits; on the boot thread, only when no
	other opkg or update is running. Do not discard."""
	try:
		A = _actualizari()
		if A.opkg_ocupat("/") or _actualizare_in_lucru(A):
			return None
	except Exception as e:
		print("[HdsLimbaRestaurare] mutarea in memoria interna: %r" % (e,))
		return None
	try:
		try:
			from Components.HdsPluginuriImagine import pacheteImagine
			imagine = pacheteImagine("/")
		except Exception:
			imagine = ()
		return _stick().mutaInterne(None, imagine)
	except Exception as e:
		print("[HdsLimbaRestaurare] mutarea in memoria interna: %r" % (e,))
		return None


def _dupaPastrare(rez, eroare):
	_PORNIRE[:] = []
	if eroare:
		print("[HdsLimbaRestaurare] pastrarea limbii la pornire: %s" % eroare)


def porneste(session=None, rezultat_copie=None):
	if rezultat_copie and rezultat_copie.get("repornire") == "ceruta":
		return
	if session is not None:
		_SESIUNE[0] = session
	aleasa = _aleasa()
	if not _PORNIRE:
		from Components.HdsImportSurse import Lucrare
		_PORNIRE.append(Lucrare(lambda: _pastreazaPornirea(aleasa), _dupaPastrare))
	_legaHotplug()
	if not _CEAS:
		# Start early for a missing language or a plugin detected before session startup.
		_CEAS.append(_Ceas(repede=_CERERI["tesseract"] or not os.path.isfile(_catalog("/", aleasa))))
	# NAV10: The missing navigator arrives on its own at the first clock attempt (after the network is up).
	navigatorAutomat()
	# Small NAND: The complete FFmpeg set comes via the same signed installer.
	from Components import HdsCodecuriFeed
	HdsCodecuriFeed.porneste()
	from Components import HdsCompletariAutomate
	HdsCompletariAutomate.porneste()
	from Components import HdsAlsa
	HdsAlsa.porneste()


def cereAcum(session=None, spus=False):
	"""User chose a language without a catalog (menu, wizard, web): attempt on the spot, without asking. Interface thread.
	spus=True: user already read that the language is downloading (menu and web say so), so no second announcement at the
	start; the end message remains."""
	if session is not None:
		_SESIUNE[0] = session
	aleasa = _aleasa()
	_CERUTA_LIMBA[0] = True
	# The choice is already saved in config.osd.language by the menu, wizard, or web. No
	# reading of the entire opkg state on the interface thread.
	_FINALE.discard(PREFIX_PO + _cod(aleasa))
	_FINALE.difference_update(_politica().completari(aleasa))
	if not _CEAS:
		_CEAS.append(_Ceas(repede=True))
	if spus:
		_CEAS[0].anuntat = _parti(aleasa, [PREFIX_PO + _cod(aleasa)])
	_CEAS[0].grabeste()


def cereModelOcr(model):
	"""Deduplicated request for track language; same signed installer as for the interface language."""
	if not isinstance(model, str) or not re.fullmatch(r"[a-z]{3}(?:_[a-z]{3,4})?", model):
		return False
	pachet = "hds-ocr-modele-" + model.replace("_", "-")
	if pachet in _MODELE_OCR or pachet in _FINALE or pachet in _aleCompletarilor():
		return False
	_MODELE_OCR.add(pachet)
	_CERERI["ocr"] = True
	_porneste_sau_grabeste()
	return True


def cereTraducereLocala(pachete):
	"""User chose subtitle translation on the receiver: the process and its language model from the signed feed, with space calculation
	(stick when space is insufficient), without further questioning. Deduplicated; a refusal remains until the next boot. True
	if something new was requested."""
	noi = [n for n in pachete if isinstance(n, str) and _PACHET_TRADUCERE.fullmatch(n)
		and n not in _TRADUCERE_LOCALA and n not in _FINALE]
	if not noi:
		return False
	_TRADUCERE_LOCALA.update(noi)
	_porneste_sau_grabeste()
	return True


def _areTesseract(rad):
	return any(os.access(_c(rad, d + "/tesseract"), os.X_OK) for d in ("usr/bin", "usr/local/bin", "bin"))


def cereTesseract(rad="/"):
	"""Queue only the OCR command. The first plugin scan can precede session startup."""
	if _CERERI["tesseract"] or "tesseract" in _FINALE or _areTesseract(rad):
		return False
	_CERERI["tesseract"] = True
	if _CEAS:
		_CEAS[0].grabeste()
	return True


def cereOcr():
	"""Subtitle translation from the image requires text recognition, which is missing (HdsOcrSubtitrari.puneLegatura,
	at every setting change and at boot). A single request; a refusal remains until the next boot."""
	if _CERERI["ocr"] or set(OCR) & _FINALE:
		return False
	if set(OCR) & _aleCompletarilor() and not candidatiStick():
		# CAN2112B: comes with the other additions of this image, on the stick or where the user puts them
		return False
	_CERERI["ocr"] = True
	_porneste_sau_grabeste()
	return True


def locNavigator(rad="/"):
	"""(required, free) in bytes for navigator in root, without network (the card in Applications shows it before
	OK): NAVIGATOR_NEVOIE (dependency closure measured on 0.7.6, unpacked, plus reserve) and free space; free None
	when it cannot be read. Installation recalculates from signed indexes."""
	try:
		st = os.statvfs(_c(rad, ""))
		liber = st.f_bavail * st.f_frsize
	except OSError:
		liber = None
	return NAVIGATOR_NEVOIE, liber


def _soloSe(rad="/"):
	"""Vu+ Solo SE: the only small model that also has the image booted from the stick (USB, chkroot), with space for the navigator."""
	try:
		with open(_c(rad, "proc/stb/info/vumodel")) as f:
			return f.read(32).strip() == "solose"
	except (IOError, OSError):
		return False


def textNavigatorNuIncape(trebuie, liber, rad="/"):
	"""What the user sees when the navigator has nowhere to go (NAV8: and what to do: stick of at least X GB, ext4)."""
	S = _stick()
	loc = planNavigator(rad)
	if loc["unde"] == S.STICK_LIPSA:
		if S.peStickLipsa("hds-navigator", rad):
			return _t("Navigatorul web e instalat pe stick, dar stickul nu e pus acum. Pune stickul la loc și apasă din nou OK.")
		return _t("Aplicațiile mari se instalează pe stickul folosit deja de receptor, iar el nu e pus acum. Pune stickul la loc "
			"și apasă din nou OK.")
	if loc["unde"] == S.FARA_STICK and loc["punct"]:
		return _t("Pe stickul de la %s nu mai e loc pentru navigatorul web: trebuie %d MB liberi.") % (
			loc["punct"], loc["trebuie_mib"] + S.REZERVA_STICK_MIB)
	text = _t("Navigatorul web nu încape în memoria internă: trebuie %d MB liberi, sunt %d MB.") % (
		trebuie // 1048576 + 1, liber // 1048576)
	if _soloSe(rad):
		text += " " + _t("Are loc în imaginea pentru stick (USB) a lui Vu+ Solo SE.")
	fat = loc.get("fara_legaturi") or []
	if fat:
		text += " " + _t("Stickul de la %s este %s, iar navigatorul are nevoie de ext4. Din Meniu > Discuri îl poți formata ext4 "
			"(se șterge tot de pe el), apoi apasă din nou OK.") % (fat[0]["punct"], S.numeFs(fat[0]["fs"]))
	else:
		text += " " + _t("Se poate instala pe un stick sau un disc USB cu cel puțin %d GB liberi, formatat ext4: pune-l în "
			"receptor și apasă din nou OK.") % loc["gb"]
	return text


def textUndeNavigator(rad="/"):
	"""Short, on the navigator card that can be installed: where it will go (NAV8)."""
	S = _stick()
	loc = S.planLoc(0, rad, liber_intern=0) if navigatorDinCompletari(rad) else planNavigator(rad)
	if loc["unde"] == S.STICK:
		return _t("pe stick (%s)") % loc["punct"]
	if loc["unde"] == S.INTERN:
		return _t("în memoria internă")
	return ""


def _fara_navigator(rad="/"):
	"""HD Satelit OS (OSL2812A): its feed has no web browser yet; "Installing the web browser..." announced something that never came."""
	return os.path.exists(_c(rad, "/etc/hdsatelit-os"))


def cereNavigator(session=None, rad="/"):
	"""User chose "Web navigator" in Applications (TV or web page) and the navigator is missing: it installs from the signed feed,
	without further questioning (the start announcement and end message are given by _Ceas). Interface thread. Returns None
	when started, otherwise text for the user (already installed, no space: then nothing starts)."""
	if session is not None:
		_SESIUNE[0] = session
	if not navigatorLipsa(rad):
		return _t("Navigatorul web este deja instalat.")
	if _fara_navigator(rad):
		return _t("Instalarea pachetelor nu este disponibilă în această imagine.")
	if navigatorDinCompletari(rad):
		from Components import HdsCompletariAutomate
		if not HdsCompletariAutomate.stickBun(rad):
			return HdsCompletariAutomate.textAlege()
		_CERERI["navigator"] = True
		HdsCompletariAutomate.grabeste(din_nou=True)
		return None
	trebuie, liber = locNavigator(rad)
	# NAV8: internal memory or stick (planNavigator); only without either does the user receive the explanation of what to do.
	S = _stick()
	if planNavigator(rad, liber)["unde"] not in (S.INTERN, S.STICK):
		return textNavigatorNuIncape(trebuie, liber or 0)
	_CERERI["navigator"] = True
	# A user request: an earlier refusal (no space, missing from feed) is attempted again.
	_FINALE.difference_update(NAVIGATOR)
	if not _CEAS:
		_CEAS.append(_Ceas(repede=True))
	# User already reads on the screen (or web page) that the navigator is installing: no second announcement at the start.
	_CEAS[0].anuntat = _parti(None, list(NAVIGATOR))
	_CEAS[0].grabeste()
	return None


def navigatorInLucru():
	return bool(_CERERI["navigator"])


def navigatorAutomat(rad="/", grabeste=False):
	"""NAV10 (0.8.0, Eduard 26.11.2026 22:08 and 23:55: without navigator it does not launch, even on weak receivers): on the
	receiver where the navigator is not in the image (Vu+ Solo SE on NAND: on V1 it does not fit next to the image) it installs
	ITSELF, without OK in Applications, when it has space: in internal memory (Solo SE V2) or on an ext4 stick (Solo SE V1).
	Called at interface boot and at every inserted stick. The start announcement and end message are given by _Ceas, as with the
	user request. True when installation was requested."""
	try:
		if os.path.exists(_c(rad, "/etc/enigma2/hds-navigator-scos")) or _fara_navigator(rad):
			return False
		if not navigatorLipsa(rad) or _CERERI["navigator"] or set(NAVIGATOR) & _FINALE:
			return False
		if navigatorDinCompletari(rad):
			# CAN2112B: the image's additions bring it. HbbTV passes here at every channel change: without a stick it only answers no.
			from Components import HdsCompletariAutomate
			return grabeste and HdsCompletariAutomate.navigatorulVine()
		S = _stick()
		trebuie, liber = locNavigator(rad)
		if planNavigator(rad, liber)["unde"] not in (S.INTERN, S.STICK):
			return False
	except Exception as e:
		print("[HdsLimbaRestaurare] navigatorul automat: %r" % (e,))
		return False
	print("[HdsLimbaRestaurare] navigatorul lipseste si are loc: se instaleaza singur")
	_CERERI["navigator"] = True
	if grabeste:
		_porneste_sau_grabeste()
	return True


def laNavigatorInstalat(functie):
	"""function() on the interface thread after the navigator has installed (once per function)."""
	if functie not in _DUPA_NAVIGATOR:
		_DUPA_NAVIGATOR.append(functie)


def faraNavigatorInstalat(functie):
	if functie in _DUPA_NAVIGATOR:
		_DUPA_NAVIGATOR.remove(functie)


def _porneste_sau_grabeste():
	if not _CEAS:
		_CEAS.append(_Ceas(repede=True))
	_CEAS[0].grabeste()


# ---------------------------------------------------------------- USB inserted (add-on file)

def _legaHotplug():
	"""stick notifier (Plugins/SystemPlugins/Hotplug hotplugNotifier), once"""
	try:
		from Plugins.SystemPlugins.Hotplug.plugin import hotplugNotifier
	except Exception as e:
		print("[HdsLimbaRestaurare] hotplug: %r" % (e,))
		return
	if laStick not in hotplugNotifier:
		hotplugNotifier.append(laStick)


def laStick(device, stare):
	"""hotplugNotifier: "1" = stick or disk inserted, before mounting; multiple partitions = a single look."""
	if stare != "1":
		# NAV8: applications stick removed: opkg destination is removed (updates do not write anything to a missing stick).
		_STICK["pluginuri_prezente"] = False
		_stick().repara()
		return
	# A re-inserted stick is read again.
	_FOLOSITE.clear()
	_STICK["a_doua"] = True
	_intarzieStick(STICK_ASTEPTARE_MS)


def _intarzieStick(ms):
	from enigma import eTimer
	if _STICK["ceas"] is None:
		_STICK["ceas"] = eTimer()
		try:
			_STICK["legatura"] = _STICK["ceas"].timeout.connect(stickMontat)
		except AttributeError:
			_STICK["ceas"].callback.append(stickMontat)
	_STICK["ceas"].start(ms, True)


def _recitestePluginuriStick(rezultat):
	"""Incremental re-reading after rebuilding links, once per stick appearance."""
	if rezultat != _stick().STICK:
		_STICK["pluginuri_prezente"] = False
		return
	if _STICK.get("pluginuri_prezente") or _SESIUNE[0] is None:
		return
	try:
		from Components.PluginComponent import plugins
		from Tools.Directories import resolveFilename, SCOPE_PLUGINS
		plugins.readPluginList(resolveFilename(SCOPE_PLUGINS))
	except Exception as e:
		print("[HdsLimbaRestaurare] pluginurile de pe stick: %r" % (e,))
		return
	_STICK["pluginuri_prezente"] = True


def stickMontat():
	"""After mounting: if the stick has the add-ons file, the language (and whatever else is missing) and the Wi-Fi stick driver."""
	# NAV8: applications (navigator) stick put back, wherever the system mounted it: links lead to it again.
	_recitestePluginuriStick(_stick().repara())
	from Components import HdsCompletariAutomate
	HdsCompletariAutomate.stickMontat()
	# NAV10: an ext4 stick inserted on a receiver without a navigator (Solo SE V1): the navigator installs itself on it.
	navigatorAutomat(grabeste=True)
	gasit = bool(candidatiStick())
	if not gasit and _STICK["a_doua"]:
		_STICK["a_doua"] = False
		_intarzieStick(STICK_A_DOUA_MS)
		return
	_STICK["a_doua"] = False
	if not gasit:
		return
	try:
		# What was refused earlier from the online feed (e.g., unpublished language) can come from the stick.
		_FINALE.discard(PREFIX_PO + _cod(_aleasa()))
		_FINALE.difference_update(OCR)
		_porneste_sau_grabeste()
	except Exception as e:
		print("[HdsLimbaRestaurare] stick: %r" % (e,))
	try:
		from Components import HdsDriverLipsa
		HdsDriverLipsa.stickNou()
	except Exception as e:
		print("[HdsLimbaRestaurare] driverul de pe stick: %r" % (e,))
