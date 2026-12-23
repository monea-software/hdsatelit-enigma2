# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsImportExtra.py: parts of the import next to channels (Components/HdsImportSurse.py), without screen and without
# enigma2 at loading (PC probes use it directly):
#   - copy locations: copy root (folder above etc/enigma2), network files, picon folder, installed
#     package lists (radacina_copiei, fel_extra, locuri_extra);
#   - safe menu settings: CHEI_SIGURE, keys that mean the same thing in all Enigma2 images; each is taken only if it
#     exists here and if the value is one of those currently allowed (context_setari, read on the enigma2 thread from the
#     config tree; chei_sigure, on the import thread). Video mode of another image (config.av.videomode.<output>
#     and config.av.videorate.<mode>) becomes config.av.hds_videomode only when the TV declares the mode
#     (videomode_preferred). Language is not taken: it remains the one chosen in the wizard;
#   - picons: only .png with simple name, no links, with limit on number, bytes, and space (copiaza_piconuri);
#   - plugins: names from the copy's installed package list (citeste_pachete), excluding conditional access
#     module packages (the import adds those itself, below), matched with the receiver's package sources
#     (potriveste_pachete), for the offer after import;
#   - conditional access modules (rule from 31.10.2026): their files from the copy (LOCURI_ACCES) are copied as-is,
#     byte by byte, without being opened, read, filtered, shown, or sent; in texts, log, common state, and web, at
#     most their number arrives. Packages of modules installed in the copy are reinstalled from the receiver's
#     package sources, by name (reinstaleaza_acces), files are overwritten, and the module chosen in the copy is
#     selected here when its script exists (modul_de_ales; choice, on the enigma2 thread, in
#     HdsImportSurse.incheie_importul). What does not exist in package sources is reported to the user with
#     the package name; what cannot be installed now (no internet, opkg busy) enters the Components/HdsReinstalare.py
#     queue for the next boot. Current files replaced by the copy remain in DOSAR_INAINTE_ACCES/<date> (of
#     the last PASTRATE_INAINTE imports; outside /etc/enigma2, so neither settings copy nor assistance takes them). No module or type name
#     is written in the code: packages are recognized by category (TIPAR_CATEGORIE_ACCES, like HdsPachete), types
#     and scripts by the form in etc/init.d (HdsCopieSetari.feluri_din_nume_acces), folders by package list;
#   - network: connection type for cable and Wi-Fi and Wi-Fi network, from the copy's etc/network/interfaces,
#     etc/wpa_supplicant*.conf and etc/resolv.conf (citeste_retea). Network password stays only in the ParolaWifi
#     object (repr without it), does not enter texts, log, common state, or web. Application is in
#     Components/HdsImportRetea.py.

import os
import re
import shutil
import stat
import tempfile
import time

# ---------------------------------------------------------------- locations in copy

SUB_ETC_ENIGMA2 = "etc/enigma2"
REL_INTERFACES = "etc/network/interfaces"
REL_RESOLV = "etc/resolv.conf"
TIPAR_REL_WPA = re.compile(r"^etc/wpa_supplicant(\.[A-Za-z0-9_-]{1,20})?\.conf$")
# lists of installed packages that images leave next to or inside the copy (text: one name per line, "name -
# version" or "nume_versiune_arh.ipk") and the opkg status file from a root copy
REL_LISTE_PACHETE = ("tmp/ExtraInstalledPlugins", "installed-list.txt", "autoinstall")
REL_STARE_OPKG = ("var/lib/opkg/status", "usr/lib/opkg/status")
TIPAR_AUTOINSTALL = re.compile(r"^autoinstall[0-9A-Fa-f:]{0,17}$")
REL_PICON = ("usr/share/enigma2/picon", "picon")
MAX_FISIER_RETEA = 64 * 1024
MAX_LISTA_PACHETE = 4 * 1024 * 1024

DEST_PICON = "/usr/share/enigma2/picon"
MAX_PICONURI = 6000
MAX_PICON_OCTETI = 256 * 1024
MAX_PICON_TOTAL = 64 * 1024 * 1024
REZERVA_PICON = 32 * 1024 * 1024     # space left free in receiver memory after picons.
TERMEN_PICON_S = 120.0
TIPAR_PICON = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+-]{0,119}\.png$")

PREFIX_PLUGIN = "enigma2-plugin-"
TIPAR_NUME_PACHET = re.compile(r"^[a-z0-9][a-z0-9+.-]{1,120}$")
# categories not offered: skins of other images do not fit the image screens, channel lists would replace
# fetched channels, drivers belong to the image; conditional access modules are not offered, as the import adds them
# itself (choice "access", reinstaleaza_acces).
CATEGORII_NEOFERITE = ("skins", "settings", "drivers")
TIPAR_CUVANT_ACCES = re.compile(r"cams?d?[0-9]*$")
# module name from its configuration (enigma2-plugin-<category>-<module>-config): singular, without "cams".
TIPAR_CUVANT_CONFIG_ACCES = re.compile(r"camd?[0-9]*$")
# category of access module packages (same form as HdsPachete.TIPAR_CATEGORIE_ACCES).
TIPAR_CATEGORIE_ACCES = re.compile(r"^[a-z]+cams$")
# locations of access module files under an image root: configurations (with their subfolders) and keys.
LOCURI_ACCES = ("etc/tuxbox/config", "usr/keys", "var/keys")
DOSAR_CONFIG_ACCES = "etc/tuxbox/config"
MAX_FISIERE_ACCES = 1000
MAX_FISIER_ACCES = 4 * 1024 * 1024
MAX_TOTAL_ACCES = 32 * 1024 * 1024
REZERVA_ACCES = 2 * 1024 * 1024
TERMEN_ACCES_S = 120.0
# current files replaced by the import, under the receiver root, one folder per import date (only of the
# last PASTRATE_INAINTE imports: a second import does not delete originals kept by the first).
DOSAR_INAINTE_ACCES = "home/root/hds-restaurare/acces-inainte-de-import"
PASTRATE_INAINTE = 3
SUFIX_GOL_ACCES = "None"    # empty script of a type (<type>.None), like HdsCopieSetari.SUFIX_GOL_ACCES.
INFO_OPKG = "var/lib/opkg/info"
STARE_DPKG = "var/lib/dpkg/status"
INFO_DPKG = "var/lib/dpkg/info"


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsImportExtra] %s" % text)


def _nume_de_modul(nume):
	"""Same rule as HdsImportSurse._nume_de_modul (a test compares them): a word of the name has the form of
	conditional access module names."""
	return any(TIPAR_CUVANT_ACCES.search(c) for c in re.split(r"[^a-z0-9]+", (nume or "").lower()))


def radacina_copiei(dosar):
	"""Root of an image copy when `dosar` (disk path or folder from an archive, with "/") is its etc/enigma2: what
	is above it ("" for an archive with etc/enigma2 directly); None for a flat copy."""
	d = (dosar or "").replace("\\", "/").rstrip("/")
	if d == SUB_ETC_ENIGMA2:
		return ""
	if d.endswith("/" + SUB_ETC_ENIGMA2):
		return d[:-len(SUB_ETC_ENIGMA2) - 1]
	return None


def fel_extra(rel):
	""""network" or "packages" for a file path under the copy root, otherwise None."""
	if rel in (REL_INTERFACES, REL_RESOLV) or TIPAR_REL_WPA.match(rel or ""):
		return "retea"
	if rel in REL_LISTE_PACHETE or rel in REL_STARE_OPKG:
		return "pachete"
	return None


def _fisier_bun(cale, maxim):
	try:
		return (os.path.isfile(cale) and not os.path.islink(cale) and 0 < os.path.getsize(cale) <= maxim)
	except OSError:
		return False


def _are_png(dosar, cate=200):
	try:
		with os.scandir(dosar) as it:
			for i, e in enumerate(it):
				if i >= cate:
					break
				if TIPAR_PICON.match(e.name) and e.is_file(follow_symlinks=False):
					return True
	except OSError:
		pass
	return False


def locuri_extra(cale, fel, cale_arhiva="", radacina_pregatita=None):
	"""Where parts near channels stay in the copy: {"network": {"interfaces", "resolv", "wpa": [paths]} or None,
	"picon": folder or None, "packages": [paths]}.
	- `fel` "folder": `cale` is the copy folder on media; root is above its etc/enigma2 (radacina_copiei), and a
	  flat copy has only picon/ and package lists in or next to it;
	- `fel` "archive": files extracted during preparation reside under `radacina_pregatita` (the "extra" preparation folder),
	  with their path under the copy root; next to the archive, on the media, package lists are searched. Picons are not taken
	  from archives (a picon folder exceeds the limit of copy archive members)."""
	rez = {"retea": None, "picon": None, "pachete": []}
	if fel == "arhiva":
		rad = radacina_pregatita
		langa = [os.path.dirname(cale_arhiva)] if cale_arhiva else []
	else:
		r = radacina_copiei(cale)
		rad = r if r else None
		if rad is None:
			langa = [cale, os.path.dirname(cale.rstrip("/\\"))]
			for n in ("picon",):
				d = os.path.join(cale, n)
				if os.path.isdir(d) and not os.path.islink(d) and _are_png(d):
					rez["picon"] = d
		else:
			langa = [os.path.dirname(rad.rstrip("/\\"))]
	if rad:
		interfaces = os.path.join(rad, *REL_INTERFACES.split("/"))
		resolv = os.path.join(rad, *REL_RESOLV.split("/"))
		wpa = []
		try:
			for n in sorted(os.listdir(os.path.join(rad, "etc"))):
				if TIPAR_REL_WPA.match("etc/" + n) and _fisier_bun(os.path.join(rad, "etc", n), MAX_FISIER_RETEA):
					wpa.append(os.path.join(rad, "etc", n))
		except OSError:
			pass
		if _fisier_bun(interfaces, MAX_FISIER_RETEA):
			rez["retea"] = {"interfaces": interfaces, "resolv": resolv if _fisier_bun(resolv, MAX_FISIER_RETEA) else None,
				"wpa": wpa, "radacina": rad}
		if fel != "arhiva":
			for rel in REL_PICON:
				d = os.path.join(rad, *rel.split("/"))
				if os.path.isdir(d) and not os.path.islink(d) and _are_png(d):
					rez["picon"] = d
					break
		for rel in REL_LISTE_PACHETE + REL_STARE_OPKG:
			c = os.path.join(rad, *rel.split("/"))
			if _fisier_bun(c, MAX_LISTA_PACHETE):
				rez["pachete"].append(c)
	for d in langa:
		if not d:
			continue
		nume = list(REL_LISTE_PACHETE[1:])
		try:
			# scheduled copy of some images puts the list with MAC address in the name: autoinstall<MAC>.
			nume += sorted(n for n in os.listdir(d) if TIPAR_AUTOINSTALL.match(n))
		except OSError:
			pass
		for rel in nume:
			c = os.path.join(d, rel)
			if _fisier_bun(c, MAX_LISTA_PACHETE) and c not in rez["pachete"]:
				rez["pachete"].append(c)
	return rez


def cuprins_extra(cale, fel, cale_arhiva="", membri_extra=()):
	"""Source fields for search: {"network": bool, "picon": bool, "packages": bool, "access": bool}. For an archive,
	`membri_extra` are paths under the copy root found in it (fel_extra); module files in an archive are counted
	by the search (HdsImportSurse), so here "access" is False. For a folder: copy root has files in
	LOCURI_ACCES (by name only, stopped at the first)."""
	if fel == "arhiva":
		feluri = set(fel_extra(r) for r in membri_extra)
		loc = locuri_extra(cale, fel, cale_arhiva)
		return {"retea": REL_INTERFACES in membri_extra, "picon": False,
			"pachete": "pachete" in feluri or bool(loc["pachete"]), "acces": False}
	loc = locuri_extra(cale, fel)
	rad = radacina_copiei(cale)
	return {"retea": loc["retea"] is not None, "picon": loc["picon"] is not None, "pachete": bool(loc["pachete"]),
		"acces": bool(rad and fisiere_acces(rad, 1)[0])}


# ---------------------------------------------------------------- safe menu settings

# keys that mean the same thing in all Enigma2 images and do not change image screens.
CHEI_SIGURE = (
	"config.timezone.area",
	"config.timezone.val",
	"config.av.aspect",
	"config.av.aspectratio",
	"config.av.policy_169",
	"config.av.policy_43",
	"config.usage.infobar_timeout",
	"config.usage.show_infobar_on_zap",
	"config.usage.show_infobar_on_skip",
	"config.usage.show_infobar_on_event_change",
	"config.usage.hdd_standby",
	"config.usage.on_movie_start",
	"config.usage.on_movie_stop",
	"config.usage.on_movie_eof",
	"config.usage.on_long_powerpress",
	"config.usage.on_short_powerpress",
	"config.usage.show_message_when_recording_starts",
	"config.usage.load_length_of_movies_in_moviellist",
)
CHEIE_MOD_VIDEO = "config.av.hds_videomode"
TIPAR_MOD_VIDEO = re.compile(r"^(\d{3,4})([ip])$")
TIPAR_RATA = re.compile(r"^(\d{2,3})\s*Hz$", re.I)
MIN_MODURI_TV = 3   # like VideoOutput.TV_MIN_MODES: a shorter list comes from a turned-off TV.


def _element(config, cheie):
	"""Config element for "config.a.b.c", or None (ConfigSubsection throws KeyError, as in VideoOutput)."""
	nod = config
	for parte in cheie.split(".")[1:]:
		try:
			continut = getattr(nod, "content", None)
			items = getattr(continut, "items", None)
			nod = items[parte] if isinstance(items, dict) else getattr(nod, parte)
		except (KeyError, AttributeError, TypeError):
			return None
	return nod


def valori_permise(element):
	"""Values written in settings that the element receives now, or None (other element type)."""
	if element is None:
		return None
	alegeri = getattr(element, "choices", None)
	if alegeri is not None and not isinstance(alegeri, (int, float)):
		try:
			return [str(x) for x in alegeri]
		except TypeError:
			return None
	if type(getattr(element, "value", None)) is bool:
		return ["true", "false"]
	return None


def context_setari(config=None, moduri_tv=None):
	"""On thread enigma2, before the import thread: {"allowed": {key: [values]}, "moduri_tv": [modes]}. The config tree
	is not read from another thread. `moduri_tv`: modes declared by the TV and offered by the driver
	(VideoOutput); implicitly read from here, [] without video output or with a list too short."""
	if config is None:
		from Components.config import config
	permise = {}
	for cheie in CHEI_SIGURE:
		v = valori_permise(_element(config, cheie))
		if v:
			permise[cheie] = v
	if moduri_tv is None:
		moduri_tv = []
		try:
			from Components import VideoOutput
			iesire = VideoOutput.videoOutput
			if iesire is not None and _element(config, CHEIE_MOD_VIDEO) is not None:
				oferite = list(iesire.choices.get("videomode") or [])
				tv = [m for m in (iesire.preferred or []) if m in oferite]
				moduri_tv = tv if len(tv) >= MIN_MODURI_TV else []
		except Exception as eroare:
			_jurnal("modurile video: %s" % eroare.__class__.__name__)
	return {"permise": permise, "moduri_tv": list(moduri_tv)}


def mod_video_din_copie(toate):
	"""Video mode of another image, in the driver name ("1080i50"), from config.av.videoport, config.av.videomode.<p> and
	config.av.videorate.<mode>; None without them."""
	port = toate.get("config.av.videoport", "HDMI").strip() or "HDMI"
	mod = (toate.get("config.av.videomode.%s" % port) or "").strip()
	m = TIPAR_MOD_VIDEO.match(mod)
	if not m:
		return None
	rata = (toate.get("config.av.videorate.%s" % mod) or "").strip()
	r = TIPAR_RATA.match(rata)
	if r:
		return mod + r.group(1)
	return mod


def chei_sigure(toate, context):
	"""({key: value}, how many were left aside) from the copy settings (`toate`), only CHEI_SIGURE that exist here with
	a currently allowed value (`context` from context_setari) and the video mode when the TV declares it. What does
	not match is left aside, without error."""
	context = context or {}
	permise = context.get("permise") or {}
	rez = {}
	lasate = 0
	for cheie in CHEI_SIGURE:
		if cheie not in toate:
			continue
		valoare = (toate[cheie] or "").split("\n", 1)[0].strip()
		if valoare in (permise.get(cheie) or ()):
			rez[cheie] = valoare
		else:
			lasate += 1
	mod = mod_video_din_copie(toate)
	if mod:
		tv = context.get("moduri_tv") or ()
		potrivit = mod if mod in tv else None
		if potrivit is None and mod[-1:] in ("i", "p"):
			# without rate in copy: mode with the lowest rate declared by the TV (50 Hz in Europe).
			potrivite = sorted((m for m in tv if m.startswith(mod) and m[len(mod):].isdigit()), key=lambda m: int(m[len(mod):]))
			potrivit = potrivite[0] if potrivite else None
		if potrivit:
			rez[CHEIE_MOD_VIDEO] = potrivit
		else:
			lasate += 1
	return rez, lasate


# ---------------------------------------------------------------- picons

def _spatiu_liber(dosar):
	d = dosar
	while d and not os.path.isdir(d):
		d = os.path.dirname(d.rstrip("/\\"))
	try:
		st = os.statvfs(d or "/")
		return st.f_bavail * st.f_frsize
	except (AttributeError, OSError):
		return None


def copiaza_piconuri(sursa, dest=DEST_PICON, max_fisiere=MAX_PICONURI, max_octeti=MAX_PICON_OCTETI,
		max_total=MAX_PICON_TOTAL, rezerva=REZERVA_PICON, termen_s=TERMEN_PICON_S):
	"""Copies picons from folder `sursa` to `dest`: only regular .png files with simple names (TIPAR_PICON), each
	at most `max_octeti`, at most `max_fisiere` and `max_total` bytes, leaving `rezerva` free. Returns {"copied",
	"skipped", "stopped": reason or ""}. Runs on the import thread."""
	rez = {"copiate": 0, "sarite": 0, "oprit": ""}
	termen = time.time() + termen_s
	try:
		intrari = sorted(os.listdir(sursa))
	except OSError:
		rez["oprit"] = "necitit"
		return rez
	alese = []
	total = 0
	for n in intrari:
		if len(alese) >= max_fisiere:
			rez["oprit"] = "limita"
			break
		if not TIPAR_PICON.match(n):
			continue
		c = os.path.join(sursa, n)
		try:
			if os.path.islink(c) or not os.path.isfile(c):
				continue
			m = os.path.getsize(c)
		except OSError:
			continue
		if not 0 < m <= max_octeti:
			rez["sarite"] += 1
			continue
		if total + m > max_total:
			rez["oprit"] = "limita"
			break
		total += m
		alese.append(n)
	liber = _spatiu_liber(dest)
	if liber is not None and liber - total < rezerva:
		rez["oprit"] = "spatiu"
		return rez
	try:
		os.makedirs(dest, exist_ok=True)
	except OSError:
		rez["oprit"] = "necitit"
		return rez
	for n in alese:
		if time.time() > termen:
			rez["oprit"] = "timp"
			break
		tinta = os.path.join(dest, n)
		if os.path.islink(tinta):
			rez["sarite"] += 1
			continue
		try:
			shutil.copyfile(os.path.join(sursa, n), tinta + ".nou")
			os.replace(tinta + ".nou", tinta)
			rez["copiate"] += 1
		except (OSError, IOError):
			rez["sarite"] += 1
			try:
				os.remove(tinta + ".nou")
			except OSError:
				pass
	return rez


# ---------------------------------------------------------------- plugins

def _categorie(nume):
	"""A treia parte a numelui (enigma2-plugin-<categorie>-...)."""
	parti = nume.split("-")
	return parti[2] if len(parti) > 3 else ""


def pachet_bun(nume):
	"""Plugin name that can be offered: enigma2-plugin-..., valid name, not of a conditional access module."""
	if not nume.startswith(PREFIX_PLUGIN) or not TIPAR_NUME_PACHET.match(nume):
		return False
	if _pachet_modul_sau_config(nume):
		return False
	return _categorie(nume) not in CATEGORII_NEOFERITE


def _pachet_modul_sau_config(nume):
	"""Module category or module configuration; suffix alone does not prove a module. CAM6 (CP2):
	module configuration has the module name in singular (...cam, ...camd, with digits or not); plural "cams" is in
	package names only for the category (enigma2-plugin-<category>-), so a plugin of another type with "cams" in the
	name (webcams-config, livecams-config) is offered like any plugin."""
	if este_pachet_acces(nume):
		return True
	if not nume.endswith("-config"):
		return False
	# the rest of the name (category, in plural, does not have the ...cam form): and module configuration placed without category.
	scurt = nume[len(PREFIX_PLUGIN):-len("-config")]
	return any(TIPAR_CUVANT_CONFIG_ACCES.search(c) for c in re.split(r"[^a-z0-9]+", scurt.lower()))


def _din_text(text):
	nume = set()
	if "Package:" in text:
		pachet = None
		for rand in text.splitlines() + [""]:
			if rand.startswith("Package:"):
				pachet = rand.split(":", 1)[1].strip()
			elif rand.startswith("Status:") and pachet:
				if "installed" in rand.split() and "not-installed" not in rand:
					nume.add(pachet)
			elif not rand.strip():
				pachet = None
		return nume
	for rand in text.splitlines():
		rand = rand.strip()
		if not rand or rand.startswith("#"):
			continue
		cuvant = rand.split()[0]
		cuvant = os.path.basename(cuvant)
		if cuvant.endswith(".ipk"):
			cuvant = cuvant[:-4].split("_", 1)[0]
		nume.add(cuvant.lower())
	return nume


def citeste_pachete(cai):
	"""(plugins that can be offered, how many plugins the copy had) from the copy's installed package list files.
	Conditional access module packages do not enter the count; skins, channel lists, and drivers are
	counted but not offered."""
	toate = set()
	for cale in cai or ():
		try:
			with open(cale, "r", encoding="utf-8", errors="replace") as f:
				toate |= _din_text(f.read(MAX_LISTA_PACHETE))
		except (OSError, IOError):
			continue
	pluginuri = sorted(n for n in toate if n.startswith(PREFIX_PLUGIN) and TIPAR_NUME_PACHET.match(n)
		and not _pachet_modul_sau_config(n))
	return [n for n in pluginuri if pachet_bun(n)], len(pluginuri)


def potriveste_pachete(nume, catalog):
	"""Copy plugins versus receiver package sources (HdsPachete.Catalog): {"offered": [[name, title]] (in sources and uninstalled),
	"installed": how many are already there, "missing": how many are not in sources, "fara_lista": True when the receiver
	does not yet have the source list}."""
	rez = {"oferite": [], "instalate": 0, "lipsa": 0, "fara_lista": False}
	pachete = getattr(catalog, "pachete", None) or {}
	if not getattr(catalog, "varsta_liste", 0):
		rez["fara_lista"] = True
	for n in nume:
		p = pachete.get(n)
		if p is None:
			rez["lipsa"] += 1
		elif p.instalat:
			rez["instalate"] += 1
		elif p.se_poate_instala and getattr(p, "categorie", "") != "acces":
			rez["oferite"].append([n, p.titlu or n])
		else:
			rez["lipsa"] += 1
	return rez


# ---------------------------------------------------------------- conditional access modules

def _reinstalare():
	try:
		from Components import HdsReinstalare as R
	except ImportError:  # PC tests: module next to this.
		import HdsReinstalare as R
	return R


def _copie():
	try:
		from Components import HdsCopieSetari as C
	except ImportError:  # probes on PC
		import HdsCopieSetari as C
	return C


def _c(rad, rel):
	return os.path.join(rad or "/", *rel.split("/"))


def este_pachet_acces(nume):
	"""enigma2-plugin-<category>-<name>, with the access module category (TIPAR_CATEGORIE_ACCES)."""
	nume = nume or ""
	return (nume.startswith(PREFIX_PLUGIN) and bool(TIPAR_NUME_PACHET.match(nume))
		and bool(TIPAR_CATEGORIE_ACCES.match(_categorie(nume))))


def nume_scurt(nume):
	"""Display name of a package: without enigma2-plugin-<category>- (like HdsReinstalare._scurt)."""
	if nume.startswith(PREFIX_PLUGIN):
		rest = nume[len(PREFIX_PLUGIN):]
		return rest.split("-", 1)[1] if "-" in rest else rest
	return nume


def este_loc_acces(rel):
	"""`rel` (path under copy root, with /) is under one of the LOCURI_ACCES."""
	rel = (rel or "").replace("\\", "/").strip("/")
	return any(rel.startswith(loc + "/") for loc in LOCURI_ACCES)


def _cale_cu_legatura(rad, rel):
	"""Any name in `rel` (from the copy root downwards) is a symbolic link (/var/keys -> /usr/keys
	in a root would point to receiver files)."""
	cale = rad
	for parte in rel.split("/"):
		cale = os.path.join(cale, parte)
		if os.path.islink(cale):
			return True
	return False


def fisiere_acces(rad, max_fisiere=MAX_FISIERE_ACCES):
	"""([(rel, size)], cut): regular files in LOCURI_ACCES under root `rad`, found only by name and lstat
	(nothing is opened), without links and without linked folders, at most `max_fisiere`."""
	rez = []
	if not rad:
		return rez, False
	for loc in LOCURI_ACCES:
		baza = _c(rad, loc)
		if not os.path.isdir(baza) or _cale_cu_legatura(rad, loc):
			continue
		for d, dosare, fisiere in os.walk(baza):
			dosare[:] = sorted(x for x in dosare if not os.path.islink(os.path.join(d, x)))
			for n in sorted(fisiere):
				c = os.path.join(d, n)
				try:
					st = os.lstat(c)
				except OSError:
					continue
				if not stat.S_ISREG(st.st_mode):
					continue
				rez.append((os.path.relpath(c, rad).replace("\\", "/"), st.st_size))
				if len(rez) >= max_fisiere:
					return rez, True
	return rez, False


def _spatiu_liber_acces(rad_sistem):
	return _spatiu_liber(_c(rad_sistem, "etc"))


def copiaza_acces(perechi, rad_sistem="/", inainte=None, termen_s=TERMEN_ACCES_S, max_fisier=MAX_FISIER_ACCES,
		max_total=MAX_TOTAL_ACCES, rezerva=REZERVA_ACCES):
	"""Copies files `perechi` [(source path, target rel)] as-is under `rad_sistem`: shutil.copyfile (byte by byte; nothing
	is opened as text), written next to the target and moved in one piece. A now-identical file (filecmp, byte by byte)
	is not rewritten; a different one is kept first in `inainte` (if given), with the same path. A target that is a
	link or folder is not touched. Mode: of the current file, otherwise 0755 / 0644 by source.
	Returns {"copied", "la_fel", "kept", "skipped", "stopped": "" / "space" / "limit" / "time"}."""
	import filecmp
	rez = {"copiate": 0, "la_fel": 0, "pastrate": 0, "sarite": 0, "oprit": ""}
	termen = time.time() + termen_s
	alese = []
	total = 0
	for sursa, rel in perechi:
		if not este_loc_acces(rel) or ".." in rel.replace("\\", "/").split("/"):
			rez["sarite"] += 1
			continue
		try:
			marime = os.path.getsize(sursa)
		except OSError:
			rez["sarite"] += 1
			continue
		if marime > max_fisier:
			rez["sarite"] += 1
			continue
		if total + marime > max_total:
			rez["oprit"] = "limita"
			break
		total += marime
		alese.append((sursa, rel))
	liber = _spatiu_liber_acces(rad_sistem)
	if liber is not None and liber - total < rezerva:
		rez["oprit"] = "spatiu"
		return rez
	for sursa, rel in alese:
		if time.time() > termen:
			rez["oprit"] = "timp"
			break
		tinta = _c(rad_sistem, rel)
		try:
			if _cale_cu_legatura(rad_sistem, rel) or os.path.isdir(tinta):
				rez["sarite"] += 1
				continue
			exista = os.path.isfile(tinta)
			if exista and os.path.exists(sursa) and os.path.samefile(sursa, tinta):
				rez["la_fel"] += 1
				continue
			if exista and filecmp.cmp(sursa, tinta, shallow=False):
				rez["la_fel"] += 1
				continue
			if exista:
				mod = stat.S_IMODE(os.stat(tinta).st_mode)
				if inainte:
					pastrat = os.path.join(inainte, *rel.split("/"))
					os.makedirs(os.path.dirname(pastrat), mode=0o700, exist_ok=True)
					shutil.copyfile(tinta, pastrat)
					os.chmod(pastrat, 0o600)
					rez["pastrate"] += 1
			else:
				mod = 0o755 if os.stat(sursa).st_mode & 0o111 else 0o644
				os.makedirs(os.path.dirname(tinta), mode=0o755, exist_ok=True)
			fd, nou = tempfile.mkstemp(dir=os.path.dirname(tinta), prefix=".hds-nou-")
			os.close(fd)
			try:
				shutil.copyfile(sursa, nou)
				os.chmod(nou, mod)
				os.replace(nou, tinta)
			finally:
				if os.path.exists(nou):
					os.unlink(nou)
			rez["copiate"] += 1
		except (OSError, IOError):
			rez["sarite"] += 1
	return rez


def pachete_acces_din_copie(cai):
	"""Packages of access modules installed in the copy, from its package lists (same as citeste_pachete, which
	leaves them aside); only names, ordered."""
	toate = set()
	for cale in cai or ():
		try:
			with open(cale, "r", encoding="utf-8", errors="replace") as f:
				toate |= _din_text(f.read(MAX_LISTA_PACHETE))
		except (OSError, IOError):
			continue
	return sorted(n for n in toate if este_pachet_acces(n))


def _lista_pachetului(rad, nume):
	"""Read file ownership from the package manager of this root."""
	for folder in (INFO_OPKG, INFO_DPKG):
		rel = "%s/%s.list" % (folder, nume)
		if folder == INFO_DPKG and _cale_cu_legatura(rad, rel):
			continue
		try:
			with open(_c(rad, rel), "r", encoding="utf-8", errors="replace") as f:
				text = f.read(MAX_LISTA_PACHETE)
		except OSError:
			continue
		return [r.split("\t", 1)[0].strip().lstrip("/") for r in text.splitlines() if r.strip()]
	return []


def dosare_config_pachet(rad, nume):
	"""Folders under etc/tuxbox/config (first level: etc/tuxbox/config/<x>) placed by package `nume` under `rad`."""
	rez = []
	prefix = DOSAR_CONFIG_ACCES + "/"
	for c in _lista_pachetului(rad, nume):
		if c.startswith(prefix):
			d = prefix + c[len(prefix):].split("/", 1)[0]
			if d != prefix and d not in rez:
				rez.append(d)
	return rez


def _module_acces():
	try:
		from Components import HdsModuleAcces as M
	except ImportError:  # probes on PC
		import HdsModuleAcces as M
	return M


def dosare_config_aici(rad, nume):
	"""Configuration folders (etc/tuxbox/config/<x>) of package `nume` installed under `rad`: from its opkg list
	(dosare_config_pachet) or, when the list does not have the folder (opkg does not always list folders), from
	its <type>.<x> script (the -c / --config-dir argument of boot, HdsModuleAcces.dosar_configurare_din_script; the
	package script is read, not user files)."""
	rez = dosare_config_pachet(rad, nume)
	if rez:
		return rez
	try:
		M = _module_acces()
		feluri = _copie().feluri_acces(rad)
	except Exception as eroare:
		_jurnal("dosarul modulului: %s" % eroare.__class__.__name__)
		return rez
	for _fel, script in scripturi_pachet(rad, nume, feluri):
		try:
			with open(_c(rad, "etc/init.d/" + script), "r", encoding="utf-8", errors="replace") as f:
				dosar = M.dosar_configurare_din_script(f.read(64 * 1024))
		except (OSError, IOError, ValueError):
			continue
		rel = (dosar or "").strip("/")
		if rel.startswith(DOSAR_CONFIG_ACCES + "/"):
			d = DOSAR_CONFIG_ACCES + "/" + rel[len(DOSAR_CONFIG_ACCES) + 1:].split("/", 1)[0]
			if d not in rez:
				rez.append(d)
	return rez


def scripturi_pachet(rad, nume, feluri):
	"""[(type, script)]: <type>.<x> scripts in etc/init.d placed by package `nume`, for the given types."""
	rez = []
	for c in _lista_pachetului(rad, nume):
		if c.startswith("etc/init.d/"):
			script = c[len("etc/init.d/"):]
			fel, _p, sufix = script.partition(".")
			if fel in feluri and sufix and sufix != SUFIX_GOL_ACCES and "/" not in script:
				rez.append((fel, script))
	return rez


def alese_in_copie(rad):
	"""{type: script}: the chosen module of each type in the copy's etc/init.d (link <type> -> <type>.<x>, read
	with os.readlink: nothing is followed or opened). Types by form (HdsCopieSetari.feluri_din_nume_acces)."""
	initd = _c(rad, "etc/init.d")
	if not rad or not os.path.isdir(initd) or _cale_cu_legatura(rad, "etc/init.d"):
		return {}

	def legatura(n):
		c = os.path.join(initd, n)
		try:
			return os.readlink(c) if os.path.islink(c) else None
		except OSError:
			return None
	try:
		nume = os.listdir(initd)
	except OSError:
		return {}
	rez = {}
	for fel in _copie().feluri_din_nume_acces(nume, legatura):
		tinta = legatura(fel)
		if not tinta:
			continue
		script = os.path.basename(tinta)
		if script.startswith(fel + ".") and script != fel + "." + SUFIX_GOL_ACCES:
			rez[fel] = script
	return rez


def pachet_al_scriptului(rad, script, pachete):
	"""The package (among `pachete`) that placed etc/init.d/<script> under `rad`, according to opkg lists; None."""
	for p in pachete:
		if "etc/init.d/" + script in _lista_pachetului(rad, p):
			return p
	return None


def modul_de_ales(rad_copie, rad_sistem, pachete_copie, instalate_aici):
	"""Which module is chosen after import: {"type", "suffix", "name" (the package, short), "restart"} or None.
	- the module chosen in the copy (alese_in_copie), when its script exists here, or, with another name, the script of the same package,
	  installed here;
	- the copy without links (a copy archive does not have them): when the copy had a single module package, now installed
	  here, and its type has no module chosen here.
	"restart": the script is already the chosen one here (its files have just changed, so restart, not choice)."""
	C = _copie()
	feluri = C.feluri_acces(rad_sistem)
	initd = _c(rad_sistem, "etc/init.d")

	def ales_aici(fel):
		try:
			t = os.readlink(os.path.join(initd, fel))
		except OSError:
			return None
		b = os.path.basename(t)
		return b if b.startswith(fel + ".") and b != fel + "." + SUFIX_GOL_ACCES else None

	def rezultat(fel, script, pachet):
		sufix = script[len(fel) + 1:]
		return {"fel": fel, "sufix": sufix, "nume": nume_scurt(pachet) if pachet else sufix,
			"reporneste": ales_aici(fel) == script}

	alese = alese_in_copie(rad_copie)
	for fel, script in sorted(alese.items()):
		if fel not in feluri:
			continue
		pachet = pachet_al_scriptului(rad_copie, script, pachete_copie)
		if os.path.isfile(os.path.join(initd, script)) and not os.path.islink(os.path.join(initd, script)):
			return rezultat(fel, script, pachet)
		if pachet and pachet in instalate_aici:
			for f, s in scripturi_pachet(rad_sistem, pachet, (fel,)):
				if os.path.isfile(os.path.join(initd, s)):
					return rezultat(f, s, pachet)
	if alese or len(pachete_copie) != 1 or pachete_copie[0] not in instalate_aici:
		return None
	pachet = pachete_copie[0]
	for f, s in scripturi_pachet(rad_sistem, pachet, feluri):
		if ales_aici(f) is None and os.path.isfile(os.path.join(initd, s)):
			return rezultat(f, s, pachet)
	return None


def reinstaleaza_acces(nume, rad_sistem="/", opkg=None):
	"""On the import thread: packages `nume` (of modules in the copy) placed again from receiver package sources:
	opkg update once, then opkg install on each missing one (like HdsReinstalare.work). Returns {"placed",
	"already", "missing", "postponed"}: missing = does not exist in package sources (said only after a successful
	update); postponed = could not be installed now (no internet, opkg busy)."""
	R = _reinstalare()
	rez = {"puse": [], "deja": [], "lipsa": [], "amanate": []}
	acum = R.instalate(rad_sistem)
	de_pus = []
	for n in nume:
		(rez["deja"] if n in acum else de_pus).append(n)
	if not de_pus:
		return rez
	comanda = R._opkg(rad_sistem, opkg)
	actualizat = comanda is not None and R._ruleaza(comanda + _argumenteUpdate(rad_sistem), R.TERMEN_UPDATE_S) == 0
	disponibile = R._in_liste(rad_sistem)
	for n in de_pus:
		if n not in disponibile:
			rez["lipsa" if actualizat else "amanate"].append(n)
		elif comanda is not None and R._ruleaza(comanda + ["install", n], R.TERMEN_INSTALARE_S) == 0:
			rez["puse"].append(n)
		else:
			rez["amanate"].append(n)
	return rez


def _fisiere_dosar(rad, rel, recursiv=True):
	"""[(path, rel_in_dosar)]: regular files in the rel folder under root, without links."""
	baza = _c(rad, rel)
	rez = []
	if not os.path.isdir(baza) or _cale_cu_legatura(rad, rel):
		return rez
	for d, dosare, fisiere in os.walk(baza):
		dosare[:] = sorted(x for x in dosare if recursiv and not os.path.islink(os.path.join(d, x)))
		for n in sorted(fisiere):
			c = os.path.join(d, n)
			if os.path.isfile(c) and not os.path.islink(c):
				rez.append((c, os.path.relpath(c, baza).replace("\\", "/")))
	return rez


def dosar_din_copie(rad_copie, rad_sistem, pachet, dosar_aici, ocupate):
	"""For a package installed now by import, whose configuration folder here (`dosar_aici`, etc/tuxbox/config/<x>) has no
	pair in the copy: the folder in the copy where the old image kept the module files, so they are copied into the folder
	read here. Only by name: (1) the folder placed by the same package in the copy (its opkg list); (2) the only copy
	folder under etc/tuxbox/config, unoccupied by another module here (`ocupate`), which has files with the same names as
	those placed now by installation in `dosar_aici`; (3) files on the first level of etc/tuxbox/config from the copy
	(old images kept them there), with the same names. Returns (rel, recursive) or None."""
	if _fisiere_dosar(rad_copie, dosar_aici):
		return None
	for d in dosare_config_pachet(rad_copie, pachet):
		if d not in ocupate and _fisiere_dosar(rad_copie, d):
			return d, True
	nume_aici = set(os.path.basename(c) for c, _r in _fisiere_dosar(rad_sistem, dosar_aici))
	if not nume_aici:
		return None
	config = _c(rad_copie, DOSAR_CONFIG_ACCES)
	potrivite = []
	try:
		intrari = sorted(os.listdir(config)) if not _cale_cu_legatura(rad_copie, DOSAR_CONFIG_ACCES) else []
	except OSError:
		intrari = []
	for n in intrari:
		rel = DOSAR_CONFIG_ACCES + "/" + n
		if rel in ocupate or not os.path.isdir(os.path.join(config, n)) or os.path.islink(os.path.join(config, n)):
			continue
		if nume_aici & set(os.path.basename(c) for c, _r in _fisiere_dosar(rad_copie, rel, False)):
			potrivite.append(rel)
	if len(potrivite) == 1:
		return potrivite[0], True
	if not potrivite and nume_aici & set(os.path.basename(c) for c, _r in _fisiere_dosar(rad_copie, DOSAR_CONFIG_ACCES,
			False)):
		return DOSAR_CONFIG_ACCES, False
	return None


def _dosar_inainte(rad_sistem):
	"""The folder of this import for now-replaced files: DOSAR_INAINTE_ACCES/<date>[-n] (made only when something
	is actually kept, by copiaza_acces)."""
	baza = os.path.join(_c(rad_sistem, DOSAR_INAINTE_ACCES), time.strftime("%Y%m%d_%H%M%S"))
	d, n = baza, 1
	while os.path.exists(d):
		n += 1
		d = "%s-%d" % (baza, n)
	return d


def _curata_inainte(rad_sistem, pastrate=PASTRATE_INAINTE):
	"""Only files replaced by the last `pastrate` imports remain (folder names have the date)."""
	baza = _c(rad_sistem, DOSAR_INAINTE_ACCES)
	try:
		dosare = sorted(n for n in os.listdir(baza) if os.path.isdir(os.path.join(baza, n))
			and not os.path.islink(os.path.join(baza, n)))
	except OSError:
		return
	for n in dosare[:max(0, len(dosare) - pastrate)]:
		shutil.rmtree(os.path.join(baza, n), ignore_errors=True)


def importa_acces(rad_copie, liste_pachete, rad_sistem="/", opkg=None, reinstalare=True):
	"""All work with import access modules, on its thread: copy files copied as-is (those now replaced kept in
	DOSAR_INAINTE_ACCES), reinstalled packages, files placed again over what the installation wrote (also in the
	folder read here, when the old image kept them in another: dosar_din_copie), queue for the next boot with what
	could not be installed now, module to choose. Returns {"copied", "kept", "stopped", "packages", "placed",
	"already", "missing", "postponed", "choose"}: only numbers and package names; no paths and no content."""
	rez = {"copiate": 0, "pastrate": 0, "oprit": "", "pachete": 0, "puse": [], "deja": [], "lipsa": [], "amanate": [],
		"alege": None}
	fisiere, taiat = fisiere_acces(rad_copie)
	perechi = [(_c(rad_copie, rel), rel) for rel, _m in fisiere]
	if perechi:
		inainte = _dosar_inainte(rad_sistem)
		r = copiaza_acces(perechi, rad_sistem, inainte)
		_curata_inainte(rad_sistem)
		rez["copiate"] = r["copiate"] + r["la_fel"]
		rez["pastrate"] = r["pastrate"]
		rez["oprit"] = r["oprit"] or ("limita" if taiat else "")
		_jurnal("modulele de acces: %d fisiere copiate ca atare (%d la fel), %d pastrate, %d sarite%s" % (r["copiate"],
			r["la_fel"], r["pastrate"], r["sarite"], (", oprit: " + rez["oprit"]) if rez["oprit"] else ""))
		if r["oprit"] == "spatiu":
			return rez
	# A mounted host may use dpkg. Only use installed package names for
	# the selected module import. Installation still uses the local feed.
	status = _c(rad_copie, STARE_DPKG)
	if rad_copie and not _cale_cu_legatura(rad_copie, STARE_DPKG) and _fisier_bun(status, MAX_LISTA_PACHETE):
		liste_pachete = list(liste_pachete or ()) + [status]
	pachete = pachete_acces_din_copie(liste_pachete)
	rez["pachete"] = len(pachete)
	if not pachete or not reinstalare:
		return rez
	try:
		inst = reinstaleaza_acces(pachete, rad_sistem, opkg)
	except Exception as eroare:
		_jurnal("instalarea modulelor: %s" % eroare.__class__.__name__)
		inst = {"puse": [], "deja": [], "lipsa": [], "amanate": list(pachete)}
	for k in ("puse", "deja", "lipsa", "amanate"):
		rez[k] = list(inst[k])
	if inst["puse"] and perechi:
		# installation can write to module files (startup configuration): their copy placed again, without keeping
		copiaza_acces(perechi, rad_sistem, None)
		ocupate = set()
		for p in set(inst["puse"]) | set(inst["deja"]):
			ocupate.update(dosare_config_aici(rad_sistem, p))
		for p in inst["puse"]:
			for d in dosare_config_aici(rad_sistem, p):
				gasit = dosar_din_copie(rad_copie, rad_sistem, p, d, ocupate - set([d]))
				if gasit:
					rel_copie, recursiv = gasit
					mutate = [(c, d + "/" + r) for c, r in _fisiere_dosar(rad_copie, rel_copie, recursiv)]
					m = copiaza_acces(mutate, rad_sistem, None)
					_jurnal("modulele de acces: %d fisiere puse si in dosarul citit de modulul instalat acum" %
						(m["copiate"] + m["la_fel"]))
	if inst["amanate"]:
		try:
			legaturi = {}
			for fel, script in alese_in_copie(rad_copie).items():
				if pachet_al_scriptului(rad_copie, script, inst["amanate"]):
					legaturi["etc/init.d/" + fel] = script
			_reinstalare().adauga(rad_sistem, [(n, "acces") for n in inst["amanate"]], legaturi)
		except Exception as eroare:
			_jurnal("coada modulelor: %s" % eroare.__class__.__name__)
	try:
		rez["alege"] = modul_de_ales(rad_copie, rad_sistem, pachete, set(inst["puse"]) | set(inst["deja"]))
	except Exception as eroare:
		_jurnal("modulul de ales: %s" % eroare.__class__.__name__)
	return rez


def _semn_cititoare(cale):
	try:
		s = os.stat(cale)
		return (s.st_dev, s.st_ino, s.st_mtime_ns, s.st_size)
	except OSError:
		return None


_CITITOR = re.compile(br"(?im)^[ \t]*\[[ \t]*reader[ \t]*\]")


def _server_fara_cititoare(cale):
	try:
		if not os.path.isfile(cale) or os.path.islink(cale):
			return False
		with open(cale, "rb") as f:
			date = f.read(MAX_FISIER_ACCES + 1)
		return len(date) <= MAX_FISIER_ACCES and not _CITITOR.search(date.removeprefix(b"\xef\xbb\xbf"))
	except OSError:
		return False


def _dosar_cititoare(sistem, script):
	# LASTDIR refers to the native config even when the process uses a derived runtime directory.
	M = _module_acces()
	if "choose_confdir" in script:
		ales = M.dosar_ales_ultima_data(sistem, script)
		if ales:
			return ales
	return M.dosar_configurare_din_script(script)


def _surse_locale(sistem, fel, pereche):
	# Prefer the selected module, then installed variants and files left after removal.
	baza = "/" + DOSAR_CONFIG_ACCES
	try:
		nume = sorted(os.listdir(sistem.cale("/etc/init.d")))
	except OSError:
		nume = []
	try:
		ales = os.path.basename(os.readlink(sistem.cale("/etc/init.d/" + fel)))
		if ales in nume:
			nume.remove(ales)
			nume.insert(0, ales)
	except OSError:
		pass
	for n in nume:
		if not n.lower().startswith(fel + "." + pereche["sursa"]):
			continue
		try:
			cale = "/etc/init.d/" + n
			if not os.path.isfile(sistem.cale(cale)):
				continue
			script = sistem.citeste(cale, _module_acces().SCRIPT_CONFIG_MAXIM)
			dosar = _dosar_cititoare(sistem, script)
			if dosar:
				yield dosar
		except OSError:
			continue
	for varianta in pereche["variante"]:
		yield baza + "/" + varianta
	yield baza
	yield "/var/tuxbox/config"
	yield "/usr/local/etc"


def _sectiuni_cititoare(cale):
	"""Keep reader blocks byte for byte, excluding other sections and the file header."""
	with open(cale, "rb") as f:
		date = f.read(MAX_FISIER_ACCES + 1)
	if len(date) > MAX_FISIER_ACCES or b"\0" in date:
		return b""
	blocuri = re.split(br"(?m)(?=^[ \t]*\[)", date.removeprefix(b"\xef\xbb\xbf"))
	return b"".join(b for b in blocuri if _CITITOR.match(b) and re.search(br"(?m)^[ \t]*\w+[ \t]*=", b))


def _plan_local(sistem, fel, pereche, tinta):
	if not os.path.isdir(os.path.dirname(tinta)):
		return None
	semn = _semn_cititoare(tinta)
	if os.path.lexists(tinta) and (semn is None or not _server_fara_cititoare(tinta)):
		return None
	vazute = set()
	for dosar in _surse_locale(sistem, fel, pereche):
		cale = sistem.cale(dosar.rstrip("/") + "/" + pereche["sursa"] + ".server")
		if cale in vazute:
			continue
		vazute.add(cale)
		if not _fisier_bun(cale, MAX_FISIER_ACCES):
			continue
		semn_sursa = _semn_cititoare(cale)
		try:
			if semn_sursa and _sectiuni_cititoare(cale):
				return dict(local=pereche["nume"], destinatie=pereche["destinatie"],
					cale=cale, tinta=tinta, semn=semn, semn_copie=semn_sursa)
		except OSError:
			continue


def _aplica_local(plan, valid):
	import tempfile
	tinta, sursa = plan["tinta"], plan["cale"]
	sistem = plan["sistem"]

	def actual():
		script = sistem.citeste("/etc/init.d/%s.%s" % (plan["fel"], plan["sufix"]), _module_acces().SCRIPT_CONFIG_MAXIM)
		dosar = _dosar_cititoare(sistem, script)
		return (dosar and sistem.cale(dosar) == os.path.dirname(tinta) and valid()
			and not os.path.islink(tinta) and not os.path.islink(sursa)
			and _semn_cititoare(tinta) == plan["semn"] and _semn_cititoare(sursa) == plan["semn_copie"])

	if not actual():
		return False
	date = _sectiuni_cititoare(sursa)
	if not date:
		return False
	vechi = b""
	if plan["semn"] is not None:
		with open(tinta, "rb") as f:
			vechi = f.read(MAX_FISIER_ACCES + 1)
		if _CITITOR.search(vechi.removeprefix(b"\xef\xbb\xbf")):
			return False
		if vechi and not vechi.endswith(b"\n"):
			vechi += b"\n"
	if len(vechi) + len(date) > MAX_FISIER_ACCES:
		return False
	fd, nou = tempfile.mkstemp(prefix=".hds-cititoare-", dir=os.path.dirname(tinta))
	try:
		with os.fdopen(fd, "wb") as f:
			f.write(vechi)
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		if not actual():
			return False
		if plan["semn"] is None:
			# Fail if another writer created the previously missing target.
			os.link(nou, tinta)
		else:
			os.replace(nou, tinta)
		return True
	finally:
		if os.path.exists(nou):
			os.unlink(nou)


def plan_cititoare(surse, tinta):
	"""Private offer, only for the server without readers. Does not open the copy content."""
	import tarfile
	if not _server_fara_cititoare(tinta):
		return None
	nume = os.path.basename(tinta)
	if not nume.endswith(".server"):
		return None
	for s in surse:
		if s.get("fel") != "arhiva" or not s.get("acces") or s.get("arhiva_interioara"):
			continue
		rad = radacina_copiei(s.get("dosar_arhiva"))
		if rad is None:
			continue
		try:
			with tarfile.open(s["cale"], "r:*") as t:
				for i, m in enumerate(t):
					if i >= 25000:
						break
					from Components import HdsImportSurse as I
					n = I._normalizat(m.name)
					if n is None:
						continue
					rel = n[len(rad) + 1:] if rad and n.startswith(rad + "/") else n if not rad else ""
					if m.isreg() and 0 < m.size <= MAX_FISIER_ACCES and rel.startswith("etc/tuxbox/config/") and os.path.basename(rel) == nume:
						return {"sursa": dict(s), "rel": rel, "tinta": tinta, "semn": _semn_cititoare(tinta),
							"semn_copie": _semn_cititoare(s["cale"])}
		except (OSError, tarfile.TarError):
			continue
	return None


def aplica_cititoare(plan, valid=lambda: True):
	"""Import only readers, keeping all other settings intact."""
	import tempfile
	from Components import HdsImportSurse as I, HdsAccesLocal
	if not plan or not valid():
		return False
	# Never write the readers file next to the module programs (FAP1612A), on either path.
	if HdsAccesLocal.in_dosar_programe(plan["tinta"], getattr(plan.get("sistem"), "radacina", "/")):
		return False
	if plan.get("local"):
		with HdsAccesLocal._lacat(os.path.dirname(plan["tinta"])):
			return _aplica_local(plan, valid)
	tinta, s = plan["tinta"], plan["sursa"]
	if _semn_cititoare(tinta) != plan["semn"] or _semn_cititoare(s["cale"]) != plan["semn_copie"]:
		return False
	with tempfile.TemporaryDirectory(prefix="hds-cititoare-") as d:
		pregatit, eroare = I.pregateste(s, dest=os.path.join(d, "copie"), cu_acces=True)
		if eroare or not pregatit:
			return False
		sursa = os.path.join(pregatit, "extra", *plan["rel"].split("/"))
		if not os.path.isfile(sursa) or _server_fara_cititoare(sursa):
			return False
		fd, nou = tempfile.mkstemp(prefix=".hds-cititoare-", dir=os.path.dirname(tinta))
		try:
			os.close(fd)
			shutil.copyfile(sursa, nou)
			os.chmod(nou, stat.S_IMODE(os.stat(tinta).st_mode))
			if not valid() or _semn_cititoare(tinta) != plan["semn"]:
				return False
			os.replace(nou, tinta)
			return True
		finally:
			if os.path.exists(nou):
				os.unlink(nou)


_CITITOARE = {"generatie": 0, "oferta": None, "lucrare": None, "text": ""}
_CLASA_CITITOARE = []


def _clasa_cititoare():
	if _CLASA_CITITOARE:
		return _CLASA_CITITOARE[0]
	from Screens.MessageBox import MessageBox
	from enigma import eTimer

	class IntrebareCititoare(MessageBox):
		def __init__(self, session, text, generatie, implicit=True):
			MessageBox.__init__(self, session, text, type=MessageBox.TYPE_YESNO, default=implicit)
			self._generatie_cititoare = generatie
			self._ceas_cititoare = eTimer()
			self._ceas_cititoare.callback.append(self._verifica_cititoare)
			self._ceas_cititoare.start(500, False)
			self.onClose.append(self._ceas_cititoare.stop)

		def _verifica_cititoare(self):
			if self._generatie_cititoare != _CITITOARE["generatie"] or _CITITOARE["oferta"] is None:
				self.close(None)

	_CLASA_CITITOARE.append(IntrebareCititoare)
	return IntrebareCititoare


def stare_cititoare():
	o = _CITITOARE["oferta"]
	local = o and o.get("local")
	return {"oferta": bool(o), "generatie": str(_CITITOARE["generatie"]), "text": _CITITOARE["text"],
		"da": _("Da") if local else _("Preia cititoarele"), "nu": _("Nu") if local else _("Renunță")}


def raspunde_cititoare(da, generatie):
	from Components import HdsImportSurse as I
	st = _CITITOARE
	if str(generatie) != str(st["generatie"]) or st["oferta"] is None:
		return False
	plan = st["oferta"]
	st["oferta"] = None
	st["generatie"] += 1
	g = st["generatie"]
	st["text"] = ""
	if da:
		def gata(ok, eroare):
			if g != st["generatie"]:
				return
			st["lucrare"] = None
			if plan.get("local"):
				st["text"] = (_("Am copiat cititoarele în %s.") % plan["destinatie"] if ok and not eroare else
					_("Nu am putut copia cititoarele. Verifică setările celor două module."))
			else:
				st["text"] = (_("Cititoarele din copie au fost preluate.") if ok and not eroare else
					_("Cititoarele nu au fost preluate. Copia sau configurarea s-a schimbat."))
			from Tools import Notifications
			from Screens.MessageBox import MessageBox
			Notifications.AddPopup(text=st["text"], type=MessageBox.TYPE_INFO if ok and not eroare else MessageBox.TYPE_ERROR,
				timeout=8, id="HdsCititoareCopie")
			if ok and not eroare:
				from Components import HdsModuleAcces as M
				if M._ales_pentru_profil(plan["sistem"], plan["fel"], plan["sufix"]):
					M.Operatie("reporneste", fel=plan["fel"], sistem=plan["sistem"]).porneste()
		st["lucrare"] = I.Lucrare(lambda: aplica_cititoare(plan, lambda: g == st["generatie"]), gata)
	return True


def ofera_cititoare_noi(fel, sufix, sistem):
	"""Use the same asynchronous installation offer on TV and web."""
	if sistem.radacina != "/" or _CITITOARE["lucrare"] is not None:
		return
	from Components import HdsImportSurse as I, HdsModuleAcces as M
	st = _CITITOARE
	st["generatie"] += 1
	g = st["generatie"]
	st["oferta"], st["text"] = None, ""

	def cauta():
		from Components import HdsAccesLocal
		script = sistem.citeste("/etc/init.d/%s.%s" % (fel, sufix), M.SCRIPT_CONFIG_MAXIM)
		dosar = _dosar_cititoare(sistem, script)
		if not dosar:
			return None
		dosar = sistem.cale(dosar)
		pereche = HdsAccesLocal.pereche_cititoare(fel, sufix)
		if pereche:
			tinta = os.path.join(dosar, pereche["tinta"] + ".server")
			p = _plan_local(sistem, fel, pereche, tinta)
			if p:
				return dict(p, fel=fel, sufix=sufix, sistem=sistem)
			tinte = [tinta]
		else:
			tinte = [os.path.join(dosar, n) for n in sorted(os.listdir(dosar))[:32] if n.endswith(".server")]
		tinte = [t for t in tinte if _server_fara_cititoare(t)]
		if not tinte:
			return None
		surse = [s for s in I.cauta_surse(memorie=False, dosar_calculator="") if s.get("cale", "").startswith("/media/")]
		p = None
		for tinta in tinte:
			p = plan_cititoare(surse, tinta)
			if p:
				break
		if p:
			p.update(fel=fel, sufix=sufix, sistem=sistem)
		return p

	def gata(plan, eroare):
		st["lucrare"] = None
		if g != st["generatie"] or not plan or eroare:
			return
		st["oferta"] = plan
		local = plan.get("local")
		if local:
			st["text"] = _("Salvez în %s o copie a cititoarelor din %s?") % (plan["destinatie"], local)
		else:
			st["text"] = _("Modulul instalat nu are cititoare. Am găsit o copie pe disc. Preiau cititoarele din ea?")
		from Tools import Notifications
		args = (lambda da: raspunde_cititoare(da is True, g), _clasa_cititoare(), st["text"], g, not local)
		# The normal notification queue waits for the user to close CamSetup.
		try:
			from Screens.InfoBar import InfoBar
			from Screens.CamSetup import CamSetup
			session = InfoBar.instance.session
			if isinstance(session.current_dialog, CamSetup) and session.current_dialog.execing:
				session.openWithCallback(*args)
				return
		except (ImportError, AttributeError, RuntimeError):
			pass
		Notifications.AddNotificationWithCallback(*args)

	st["lucrare"] = I.Lucrare(cauta, gata)


def texte_acces(r):
	"""Rows for the user from the importa_acces result (numbers and short package names)."""
	mesaje = []
	if r.get("oprit") == "spatiu":
		mesaje.append(_("Fișierele modulelor de acces nu încap în memoria receptorului; nu le-am copiat."))
	elif r.get("copiate"):
		mesaje.append(ngettext("Module de acces: %d fișier copiat așa cum era.",
			"Module de acces: %d fișiere copiate așa cum erau.", r["copiate"]) % r["copiate"])
		if r.get("oprit"):
			mesaje.append(_("Copia are mai multe fișiere ale modulelor decât încap în import; am copiat o parte."))
	if r.get("pastrate"):
		mesaje.append(ngettext("%d fișier al modulelor, înlocuit de copie, a rămas păstrat pe receptor.",
			"%d fișiere ale modulelor, înlocuite de copie, au rămas păstrate pe receptor.", r["pastrate"]) % r["pastrate"])
	if r.get("puse"):
		mesaje.append(_("Module de acces instalate din nou: %s.") % ", ".join(nume_scurt(n) for n in r["puse"]))
	if r.get("lipsa"):
		mesaje.append(_("Nu există în sursele de pachete ale imaginii: %s. Fișierele lor sunt copiate; alege alt modul "
			"din Meniu, Acces condiționat, Module de acces condiționat.") % ", ".join(nume_scurt(n) for n in r["lipsa"]))
	if r.get("amanate"):
		mesaje.append(_("Nu s-au putut instala acum (fără internet sau cu sursele de pachete ocupate): %s. Se instalează "
			"singure la următoarea pornire a receptorului.") % ", ".join(nume_scurt(n) for n in r["amanate"]))
	return mesaje


def ngettext(unu, multe, n):
	"""Translated plural (Components/HdsPlural.ngettext); without the Components package (PC tests), the Romanian form: one
	for n == 1, otherwise many. The name is the one known by xgettext."""
	try:
		from Components.HdsPlural import ngettext as plural
	except ImportError:
		return unu if n == 1 else multe
	return plural(unu, multe, n)


# ---------------------------------------------------------------- network in copy

class ParolaWifi(object):
	"""Wi-Fi network from the copy: SSID (bytes), security and password. The password does not appear in repr, in texts or in the log."""

	__slots__ = ("ssid", "securitate", "parola", "ascunsa")

	def __init__(self, ssid, securitate, parola, ascunsa=False):
		self.ssid = ssid
		self.securitate = securitate
		self.parola = parola
		self.ascunsa = ascunsa

	def __repr__(self):
		return "<ParolaWifi>"

	__str__ = __repr__


def _ip(text):
	parti = (text or "").strip().split(".")
	if len(parti) != 4:
		return None
	try:
		n = [int(p) for p in parti]
	except ValueError:
		return None
	return n if all(0 <= x <= 255 for x in n) else None


def _masca(text):
	text = (text or "").strip()
	if text.isdigit() and 0 <= int(text) <= 32:
		biti = (0xFFFFFFFF << (32 - int(text))) & 0xFFFFFFFF
		return [(biti >> s) & 255 for s in (24, 16, 8, 0)]
	return _ip(text)


def este_wifi(placa):
	return (placa or "").startswith(("wlan", "ra", "wifi", "wl"))


def citeste_interfaces(text):
	"""{card: {"auto": bool, "dhcp": bool, "ip", "mask", "gateway" (lists of 4 or None), "wpa_conf": path or None,
	"dns": [lists of 4]}} from etc/network/interfaces (the form written by Enigma2 images)."""
	placi = {}
	auto = set()
	curenta = None
	for rand in (text or "").splitlines():
		r = rand.split("#", 1)[0].strip()
		if not r:
			continue
		cuv = r.split()
		if cuv[0] in ("auto", "allow-hotplug"):
			auto.update(cuv[1:])
			curenta = None
		elif cuv[0] == "iface" and len(cuv) >= 4:
			curenta = None
			if cuv[2] != "inet" or cuv[1] == "lo":
				continue
			curenta = placi.setdefault(cuv[1], {"dhcp": cuv[3] == "dhcp", "ip": None, "masca": None, "poarta": None,
				"wpa_conf": None, "dns": [], "metoda": cuv[3]})
		elif curenta is not None and len(cuv) >= 2:
			if cuv[0] == "address":
				curenta["ip"] = _ip(cuv[1].split("/")[0])
				if "/" in cuv[1] and curenta["masca"] is None:
					curenta["masca"] = _masca(cuv[1].split("/", 1)[1])
			elif cuv[0] == "netmask":
				curenta["masca"] = _masca(cuv[1])
			elif cuv[0] == "gateway":
				curenta["poarta"] = _ip(cuv[1])
			elif cuv[0] == "dns-nameservers":
				curenta["dns"] += [x for x in (_ip(c) for c in cuv[1:]) if x]
			elif cuv[0] == "wpa-conf":
				curenta["wpa_conf"] = cuv[1]
			elif cuv[0] in ("pre-up", "up") and "wpa_supplicant" in r:
				m = re.search(r"-c\s*(\S+)", r)
				if m:
					curenta["wpa_conf"] = m.group(1)
	for nume, p in placi.items():
		p["auto"] = nume in auto
	return placi


def _valoare_conf(v):
	v = v.strip()
	if len(v) >= 2 and v[0] == "\"" and v[-1] == "\"":
		return v[1:-1], True
	return v, False


def retea_wifi_din_conf(text):
	"""Wi-Fi network from wpa_supplicant.conf of the copy (the first booted one, the one with the highest priority), as
	ParolaWifi; (None, reason) when it is not one the image can use ("none", "unsupported")."""
	from Components import WlanTools
	retele = []
	for ssid, bloc in WlanTools.parseConf(text or "")[1]:
		if ssid is None:
			continue
		campuri = {}
		for rand in bloc.splitlines()[1:]:
			r = rand.strip()
			if "=" in r and not r.startswith("#"):
				k, v = r.split("=", 1)
				campuri[k.strip()] = v
		if campuri.get("disabled", "").strip() == "1":
			continue
		try:
			prioritate = int(campuri.get("priority", "0").strip())
		except ValueError:
			prioritate = 0
		retele.append((-prioritate, len(retele), ssid, campuri))
	if not retele:
		return None, "fara"
	retele.sort(key=lambda r: (r[0], r[1]))
	_p, _i, ssid, c = retele[0]
	mgmt = set((c.get("key_mgmt") or "WPA-PSK").replace("\"", "").split())
	psk, psk_text = _valoare_conf(c.get("psk", ""))
	ascunsa = c.get("scan_ssid", "").strip() == "1"
	if mgmt == {"NONE"} and not c.get("wep_key0"):
		return ParolaWifi(ssid, WlanTools.SECURITY_OPEN, "", ascunsa), None
	if mgmt == {"OWE"}:
		return ParolaWifi(ssid, WlanTools.SECURITY_OWE, "", ascunsa), None
	if "SAE" in mgmt:
		# Quoted strings are literal; unquoted SAE values contain UTF-8 hex bytes.
		# Never use a malformed explicit SAE value as a password or fall back to PSK.
		sae = ""
		if "sae_password" in c:
			try:
				sae = WlanTools.ssidFromConfValue(c["sae_password"]).decode("utf-8")
			except (AttributeError, UnicodeError, ValueError):
				return None, "neacceptata"
		parola = sae if "sae_password" in c else (psk if psk_text else "")
		if not parola:
			return None, "neacceptata"
		fel = WlanTools.SECURITY_WPA2_WPA3 if mgmt & {"WPA-PSK", "WPA-PSK-SHA256"} else WlanTools.SECURITY_WPA3
		return ParolaWifi(ssid, fel, parola, ascunsa), None
	if mgmt & {"WPA-PSK", "WPA-PSK-SHA256"} and psk:
		return ParolaWifi(ssid, WlanTools.SECURITY_WPA2, psk, ascunsa), None
	return None, "neacceptata"


def _citeste_text(cale, maxim=MAX_FISIER_RETEA):
	try:
		if os.path.islink(cale):
			return None
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			return f.read(maxim)
	except (OSError, IOError, TypeError):
		return None


def _dns_din_resolv(text):
	rez = []
	for rand in (text or "").splitlines():
		cuv = rand.split("#", 1)[0].split()
		if len(cuv) >= 2 and cuv[0] == "nameserver":
			ip = _ip(cuv[1])
			if ip and ip not in rez:
				rez.append(ip)
	return rez[:3]


def _wpa_pentru(placa, setari, loc):
	"""The copy's path for wpa_supplicant for the Wi-Fi card: the one from interfaces (under the copy root), otherwise
	etc/wpa_supplicant.<card>.conf, otherwise etc/wpa_supplicant.conf."""
	rad = loc.get("radacina") or ""
	alese = []
	if setari.get("wpa_conf"):
		rel = setari["wpa_conf"].replace("\\", "/").lstrip("/")
		if ".." not in rel.split("/"):
			alese.append(os.path.join(rad, *rel.split("/")))
	pe_nume = dict((os.path.basename(c), c) for c in loc.get("wpa") or ())
	for n in ("wpa_supplicant.%s.conf" % placa, "wpa_supplicant.conf"):
		if n in pe_nume:
			alese.append(pe_nume[n])
	alese += list(loc.get("wpa") or ())
	for c in alese:
		if c in (loc.get("wpa") or ()) or _fisier_bun(c, MAX_FISIER_RETEA):
			return c
	return None


def citeste_retea(loc):
	"""Network plan from the copy (loc = locuri_extra(...)["network"]): {"cable": {"dhcp", "ip", "mask", "gateway"} or
	None, "wifi": {"dhcp", "ip", "mask", "gateway", "network": ParolaWifi, "name": text} or None, "dns": [ip],
	"notes": [short reasons]}. None without the interfaces file."""
	if not loc:
		return None
	text = _citeste_text(loc.get("interfaces"))
	if text is None:
		return None
	placi = citeste_interfaces(text)
	plan = {"cablu": None, "wifi": None, "dns": [], "note": []}
	for nume in sorted(placi):
		p = placi[nume]
		if not p.get("auto") or p.get("metoda") not in ("dhcp", "static"):
			continue
		if not p["dhcp"] and not (p["ip"] and p["masca"]):
			continue
		date = {"dhcp": p["dhcp"], "ip": p["ip"] or [0, 0, 0, 0], "masca": p["masca"] or [255, 255, 255, 0],
			"poarta": p["poarta"], "placa_copie": nume}
		if este_wifi(nume):
			if plan["wifi"] is not None:
				continue
			cale = _wpa_pentru(nume, p, loc)
			retea, motiv = retea_wifi_din_conf(_citeste_text(cale) or "") if cale else (None, "fara")
			if retea is None:
				plan["note"].append("wifi-" + motiv)
				continue
			from Components import WlanTools
			date["retea"] = retea
			date["nume"] = WlanTools.ssidName(retea.ssid)
			plan["wifi"] = date
		elif plan["cablu"] is None:
			plan["cablu"] = date
		if not p["dhcp"] and p["dns"] and not plan["dns"]:
			plan["dns"] = p["dns"][:3]
	if not plan["dns"]:
		statice = [d for d in (plan["cablu"], plan["wifi"]) if d and not d["dhcp"]]
		if statice:
			plan["dns"] = _dns_din_resolv(_citeste_text(loc.get("resolv")) if loc.get("resolv") else "")
	if plan["cablu"] is None and plan["wifi"] is None:
		return None if not plan["note"] else plan
	return plan


def text_ip(ip):
	return ".".join(str(int(x)) for x in ip) if ip else ""


def descriere_retea(plan):
	"""Describes imported interfaces, network name and DHCP or static addressing, without passwords."""
	rez = []
	for cheie, eticheta in (("cablu", _("cablu")), ("wifi", "Wi-Fi")):
		d = (plan or {}).get(cheie)
		if not d:
			continue
		fel = _("adresă automată (DHCP)") if d["dhcp"] else _("adresă fixă %s") % text_ip(d["ip"])
		if cheie == "wifi":
			rez.append("%s „%s”: %s" % (eticheta, d.get("nume", ""), fel))
		else:
			rez.append("%s: %s" % (eticheta, fel))
	return rez


def _argumenteUpdate(rad="/"):
	"""OPK1 (0.8.0): ['update'], or ['-f', <conf>, 'update'] when a dead foreign source is skipped (HdsSurseOpkg)"""
	try:
		try:
			from Components import HdsSurseOpkg
		except ImportError:
			import HdsSurseOpkg
		return HdsSurseOpkg.argumente_update(rad)
	except Exception as e:
		print("[HdsSurseOpkg] %r" % (e,))
		return ["update"]
