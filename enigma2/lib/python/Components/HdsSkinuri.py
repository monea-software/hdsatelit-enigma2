# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSkinuri.py: skin selection, same on TV (Skin Selection: Plugins/SystemPlugins/SkinSelector/plugin.py, opened from
# Screens/SkinSelector.py) and in the web interface (HdsWebControl/intrari_web.py, /skin page), and safe boot
# with the chosen skin (skin.py).
#
# - lista(): actually installed skins, one folder with skin.xml right under ${datadir}/enigma2
#   (/usr/share/enigma2/<folder>/skin.xml), without skin_default; image skin (HDSatelit) first, then others
#   alphabetically. skin.xml in root (old 720x576 frame with a single screen) is not a selectable skin.
# - verificaSkin(): before choice, file must exist and start with <skin> element (only start is read); resolution
#   from <output> is read: HD Satelit screens missing from another skin are written for 1920x1080 and skin.py
#   scales them to its resolution (ScaraEcran), so they fit at any resolution; only for a skin narrower than
#   LATIME_LITERE_MICI (720x576) is it said that their letters end up small (avertismentRezolutie).
# - choose(): config.skin.primary_skin = "<folder>/skin.xml", saved; the skin loads on the next interface startup.
#
# STARTUP (skinDePornit, called by skin.py before screens): the chosen skin loads first, followed by HDSatelit/skin.xml as a
# fallback: a screen not present in the chosen skin (Hds* proprietary screens and other image screens) is taken from HDSatelit,
# scaled to the chosen skin's resolution and with HDSatelit colors and fonts (skin.py); window borders remain those of the
# chosen skin. In safe mode (HDS_MOD_SIGUR=1), the skin is
# always HDSatelit, as in skin_user.xml. The interface theme (Classic / Pro, Components/HdsTemaTv.py) is a variant of the
# HDSatelit skin: skin_pro.xml loads only when the chosen skin is HDSatelit, and the theme is chosen only then. Safe
# return to HDSatelit, with the reason explained to the user:
#   - File missing or not a skin: seen at boot, HDSatelit loads;
#   - Broken XML (loadSkin fails): skin.py catches error, loads HDSatelit and calls incarcareCazuta();
#   - Interface crashes with selected skin (e.g., invalid font: addFont crashes enigma2 from native code, no
#     Python exception): before loading, skinDePornit writes the PROBA flag to RAM (skin name and uptime in
#     seconds, like /proc/uptime); if the flag persists on next boot and tools/enigma2.sh logged an
#     unexpected crash in /tmp/hds-enigma2.caderi (safe mode mechanism, Components/HdsModSigur.py), the skin
#     won't load. The flag is cleared after PROBA_S seconds of interface uptime (pornireReusita, from
#     SkinSelector extension on session start). Safe mode remains if there are five crashes in 10 minutes. On
#     revert, the setting is reset
#   to HDSatelit (saved at session start) and the reason is kept in RAM (REFUZ): the TV displays it once after
#   boot (message), and the Skin Selection screen and /skin page show it while present. A new selection clears
#   it (even for the same skin: user wants to retry). TEH0212B (TODO 15.11
#   no 98, 02.12.2026; coordinator decision 10:10, after Eduard 06:29: a theme working on other images is
#   not rejected, the image is repaired):
#   - Crash caused by watchdog (interface unresponsive) is not attributed to the theme (FARA_VINA_TEMEI): interface
#     restarts with the same theme; a boot interrupted before the test ends is still counted like any
#     unfinished boot (MAX_INCERCARI), so a theme freezing at every boot doesn't keep the receiver in a loop;
#   - A refusal lasts only as long as the theme file is the same (fingerprint in REFUZ and activation log): a theme that received
#     its file after refusal, updated or with FHD enabled in its settings, starts automatically on the next boot;
#   - Missing file at boot (14 "missing" refusals in 25.11-02.12 logs: Obsidian-FHD, Fury-FHD, Dreamy, Aglare-FHD-PLI,
#     Luka-FHD-PLI, MeTrO, panel-installed themes without package) no longer takes the user's choice
#     (pastreazaAlegerea) and is reported once, with detailed disk diagnostics (diagnosticLipsa);
#   - a theme placed on another disk, with its folder linked here via symbolic link, can be chosen (caleSkin).
#
# EXTERNAL THEMES (Components/HdsTemaExterna.py, loaded only for them): upon selection, a full verification (entire XML and
# includes, resolution, fonts, components) and activation log on disk, before changing the setting; at startup, counting
# startup attempts (a theme that crashes the receiver does not load indefinitely, even after a full reboot) and withdrawal
# after three unexpected crashes in ten minutes, even if the test finished. Three screen errors in 30 seconds (mytest.py)
# withdraw the theme with MOTIV_ECRANE, before the only interface reboot, only if at least one passed through the theme
# files (eroareDinTema); a plugin that crashes on its own restarts the interface, but the theme remains. With HD theme Satelit, none of them run.
#
# The module does not import anything from enigma2 at load (skin.py calls it before screens; PC tests provide root,
# config, and files from RAM).

import json
import os
import re


def _amprentaFont(cale):
	try:
		s = os.stat(cale)
		return (os.path.realpath(cale), s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
	except OSError:
		return None


def _coduriArabe():
	return tuple(range(0x600, 0x700)) + tuple(range(0x750, 0x780)) + tuple(range(0x8a0, 0x900)) + tuple(range(0xfb50, 0xfe00)) + tuple(range(0xfe70, 0xff00))


def _citesteGlifeFont(cale):
	"""Unicode CMAP chosen by FreeType, in its own library, only for events.

	Same selection as the renderer. Linear cost, at most 65536 codes; fonts with
	a larger map remain on the original chain, without destructive change.
	"""
	try:
		import ctypes as C
	except ImportError:
		return None
	library = C.c_void_p()
	face = C.c_void_p()
	dll_dir = None
	try:
		if not 1024 <= os.path.getsize(cale) <= 64 * 1024 * 1024:
			return None
		if os.name == "nt":
			from ctypes.util import find_library
			nume = find_library("freetype")
			if not nume:
				return None
			if os.path.isabs(nume):
				dll_dir = os.add_dll_directory(os.path.dirname(nume))
		else:
			nume = "libfreetype.so.6"
		f = C.CDLL(nume)
		f.FT_Init_FreeType.argtypes = [C.POINTER(C.c_void_p)]
		f.FT_New_Face.argtypes = [C.c_void_p, C.c_char_p, C.c_long, C.POINTER(C.c_void_p)]
		f.FT_Select_Charmap.argtypes = [C.c_void_p, C.c_uint]
		f.FT_Get_First_Char.argtypes = [C.c_void_p, C.POINTER(C.c_uint)]
		f.FT_Get_Next_Char.argtypes = [C.c_void_p, C.c_ulong, C.POINTER(C.c_uint)]
		f.FT_Get_First_Char.restype = f.FT_Get_Next_Char.restype = C.c_ulong
		f.FT_Load_Glyph.argtypes = [C.c_void_p, C.c_uint, C.c_int32]
		f.FT_Done_Face.argtypes = f.FT_Done_FreeType.argtypes = [C.c_void_p]
		if f.FT_Init_FreeType(C.byref(library)) or f.FT_New_Face(library, os.fsencode(cale), 0, C.byref(face)):
			return None
		if f.FT_Select_Charmap(face, 0x756e6963):  # FT_ENCODING_UNICODE
			return None
		gasite = set()
		gid = C.c_uint()
		cp = f.FT_Get_First_Char(face, C.byref(gid))
		while gid.value:
			if cp > 0x10ffff or len(gasite) >= 65536:
				return None
			# Check the contour, not just a structurally valid CMAP entry.
			if f.FT_Load_Glyph(face, gid.value, 1):  # FT_LOAD_NO_SCALE
				return None
			gasite.add(cp)
			urmator = f.FT_Get_Next_Char(face, cp, C.byref(gid))
			if gid.value and urmator <= cp:
				return None
			cp = urmator
		return frozenset(gasite)
	except (OSError, ValueError, AttributeError):
		return None
	finally:
		if face.value:
			f.FT_Done_Face(face)
		if library.value:
			f.FT_Done_FreeType(library)
		if dll_dir is not None:
			dll_dir.close()


class RezervaAraba:
	"""Image reserve, separate from theme aliases and Fallback for symbols.

	Called only on registration or language change. Drawing remains entirely native.
	"""
	ALIAS = "HdsArabicFallback"

	def __init__(self):
		self.cache = {}
		self.fonturi = {}
		self.replacement = ""
		self.fallback = "Fallback"
		self.inregistrat = None
		self.activ = ""
		self.limitat = False
		self.context = None

	def glife(self, cale):
		amprenta = _amprentaFont(cale)
		if amprenta is None:
			return None
		vechi = self.cache.get(cale)
		if vechi is None or vechi[0] != amprenta:
			if len(self.cache) >= 64:
				self.cache.clear()
			coduri = _citesteGlifeFont(cale)
			if _amprentaFont(cale) != amprenta:
				return None
			vechi = (amprenta, coduri)
			self.cache[cale] = vechi
		return vechi[1]

	def inregistreaza(self, cale, nume, scala, rol, addFont, setter, dosar, setterArab=None):
		addFont(cale, nume, scala, rol)
		self.fonturi[nume] = (cale, scala)
		if nume == self.ALIAS:
			self.inregistrat = None
		if rol == -1:
			self.fallback = nume
		elif rol:
			self.replacement = nume
			self.activ = nume
		self.context = (addFont, setter, dosar, setterArab)
		self.aplica()

	def invalideaza(self):
		self.cache.clear()
		self.aplica()

	def aplica(self):
		if self.context is None:
			return
		addFont, setter, dosar, setterArab = self.context
		if setterArab is None and not self.replacement:
			return
		cale = os.path.join(dosar, "ae_AlMateen.ttf")
		imagine = self.glife(cale)
		if imagine is not None and not {0x627, 0x644, 0x64a, 0xfe8d, 0xfefb, 0xfdf2}.issubset(imagine):
			imagine = None
		if setterArab is not None:
			# The native slot is independent of any Replacement declared by the theme.
			if imagine:
				amprenta = _amprentaFont(cale)
				if self.cache.get(cale, (None,))[0] != amprenta:
					return
				if self.inregistrat != amprenta:
					addFont(cale, self.ALIAS, 90, 0)
					self.inregistrat = amprenta
			setterArab(self.ALIAS if imagine else "")
			if self.activ != self.replacement:
				setter(self.replacement)
				self.activ = self.replacement
			self.limitat = False
			return
		arabe = (imagine or frozenset()).intersection(_coduriArabe())
		repl = self.fonturi.get(self.replacement)
		if not repl:
			return
		fb = self.fonturi.get(self.fallback, (os.path.join(dosar, "fallback.font"), 100))
		original = self.glife(repl[0])
		fallback = self.glife(fb[0])
		acoperite = (original or frozenset()) | (fallback or frozenset())
		# Native fallback does not receive U+2000..U+218F. We lose no glyphs
		# from the theme reserve, including names requested directly by plugins.
		pastrate = (imagine or frozenset()) | frozenset(cp for cp in (fallback or ()) if cp < 0x2000 or cp >= 0x2190)
		sigur = original is not None and original.issubset(pastrate)
		dorit = self.replacement
		self.limitat = bool(arabe and not arabe.issubset(acoperite) and not sigur)
		if sigur and arabe and not arabe.issubset(acoperite):
			amprenta = _amprentaFont(cale)
			if self.cache.get(cale, (None,))[0] != amprenta:
				return
			if self.inregistrat != amprenta:
				addFont(cale, self.ALIAS, 90, 0)
				self.inregistrat = amprenta
			dorit = self.ALIAS
		if self.activ != dorit:
			setter(dorit)
			self.activ = dorit

IMPLICIT = "Default Skin"
NUME_POZA = "prev.png"
POZA_LIPSA = "SystemPlugins/SkinSelector/noprev.png"
DOSAR_IMAGINE = "HDSatelit"
SKIN_IMAGINE = DOSAR_IMAGINE + "/skin.xml"
LATIME_IMAGINE = 1920
INALTIME_IMAGINE = 1080
# Below this width (720x576 and other SD skins) scaled HD Satelit screens have small letters (avertismentRezolutie)
LATIME_LITERE_MICI = 1024

RAM = "/tmp"
PROBA = RAM + "/hds-skin-proba"
REFUZ = RAM + "/hds-skin-refuz"
# Same file as in tools/enigma2.sh.in (HDS_CADERI) and Components/HdsModSigur.py (CADERI)
CADERI = os.environ.get("HDS_CADERI") or RAM + "/hds-enigma2.caderi"
UPTIME = "/proc/uptime"
PROBA_S = 60

MOTIV_LIPSA = "lipsa"
MOTIV_DEZINSTALATA = "dezinstalata"
MOTIV_NU_E_SKIN = "nu_e_skin"
MOTIV_XML = "xml"
MOTIV_CADERE = "cadere"
MOTIV_ECRANE = "ecrane"
MOTIV_INCLUDE = "include"
MOTIV_REZOLUTIE = "rezolutie"
# R2K 0.7.5: board does not accept theme resolution (HdsTemaExterna.verificaRezolutiaPlacii); detail "1920x1080|2560x1440"
MOTIV_REZOLUTIE_PLACA = "rezolutie_placa"
MOTIV_SCRIERE = "scriere"
# That many unexpected crashes in ten minutes withdraw the theme even after the test ends (safe mode triggers at five)
PRAG_CADERI = 3
# Activation log (Components/HdsTemaExterna.py); refusal there persists after receiver reboot
ACTIVARE = "/etc/enigma2/hds-tema-activare.json"


def N_(text):
	return text


def _t(text, traducere=None):
	if traducere is not None:
		try:
			return traducere(text)
		except Exception:
			return text
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


TEXT_MOTIV = {
	MOTIV_LIPSA: N_("fișierul temei lipsește"),
	MOTIV_NU_E_SKIN: N_("fișierul nu e o temă"),
	MOTIV_XML: N_("fișierul temei nu se poate citi: %s"),
	MOTIV_CADERE: N_("interfața s-a oprit neașteptat cu ea; cauza exactă nu a fost stabilită"),
	MOTIV_ECRANE: N_("ecranele au dat erori de mai multe ori la rând; cauza exactă nu a fost stabilită"),
	MOTIV_INCLUDE: N_("lipsește sau e stricată o parte a temei: %s"),
	MOTIV_REZOLUTIE: N_("rezoluția temei nu e bună: %s"),
	MOTIV_REZOLUTIE_PLACA: N_("receptorul acesta arată interfața până la %s, iar tema cere %s. Alege FHD (1920x1080) în "
		"setările temei: tema revine singură la repornirea interfeței"),
	MOTIV_SCRIERE: N_("alegerea nu se poate ține minte pe receptor: discul e plin sau nu se poate scrie"),
}


def _jurnal(text):
	print("[HdsSkinuri] %s" % text)


# ------------------------------------------------------------------ theme files that are not UTF-8 from start to finish. Themes
# made or changed by people with a Windows editor may have lines saved in their old language encoding (MERCUS-FHD, darog69,
# forum 1342: weather screen with "Wilgotno\x9c\xe6" in Windows-1250, rest of the file in UTF-8, without <?xml encoding?>
# header). Expat requires UTF-8 and rejects the whole file ("not well-formed (invalid token)"), in any image. Here, ONLY
# after such a refusal: lines that are good UTF-8 remain untouched, and the others are read in the receiver's old language
# encoding (default Windows-1250). On the whole line, not per byte: "SZCZEG\xd3\xa3\xd3W" has "\xd3\xa3" which would pass
# as UTF-8 (another letter). The user's file is not changed on disk. A good UTF-8 file or one with another encoding header
# never reaches here (it is read as before); one corrupted otherwise remains rejected, with its error.
CODARE_VECHE = "cp1250"
CODARE_LIMBA = {"ru": "cp1251", "uk": "cp1251", "bg": "cp1251", "mk": "cp1251", "be": "cp1251", "sr": "cp1251",
	"el": "cp1253", "tr": "cp1254", "lt": "cp1257", "lv": "cp1257", "et": "cp1257", "he": "cp1255", "ar": "cp1256",
	"de": "cp1252", "fr": "cp1252", "es": "cp1252", "it": "cp1252", "pt": "cp1252", "nl": "cp1252",
	"da": "cp1252", "sv": "cp1252", "no": "cp1252", "nb": "cp1252", "fi": "cp1252", "ca": "cp1252", "is": "cp1252"}
# English is not here: English interface says nothing about theme language (a Pole with English menu stays on 1250)
SETARI = "/etc/enigma2/settings"


def codareVeche(setari=None):
	"""Old encoding of the language chosen on the receiver (config.osd.language from settings), default Windows-1250."""
	try:
		with open(setari or SETARI, encoding="utf-8", errors="replace") as f:
			for rand in f:
				if rand.startswith("config.osd.language="):
					return CODARE_LIMBA.get(rand.split("=", 1)[1].strip()[:2].lower(), CODARE_VECHE)
	except (IOError, OSError):
		pass
	return CODARE_VECHE


def recodeaza(octeti, codare=None):
	"""(UTF-8 text in bytes, number of lines read in old encoding) or None when the file cannot be repaired here: it is valid UTF-8
	(XML error is different), has another encoding header (expat reads it by header), or Python lacks the old encoding."""
	try:
		octeti.decode("utf-8")
		return None
	except UnicodeDecodeError:
		pass
	inceput = octeti[:200].lstrip(b"\xef\xbb\xbf \t\r\n")
	if inceput.startswith(b"<?xml"):
		antet = inceput.split(b"?>", 1)[0].lower().replace(b"'", b'"')
		if b"encoding=" in antet and b'encoding="utf-8"' not in antet and b'encoding="utf8"' not in antet:
			return None
	codare = codare or codareVeche()
	import codecs
	try:
		codecs.lookup(codare)
	except LookupError:
		return None  # Without encoding in receiver's Python: theme remains refused with its error, as before
	randuri, schimbate = [], 0
	for rand in octeti.split(b"\n"):
		try:
			randuri.append(rand.decode("utf-8"))
		except UnicodeDecodeError:
			try:
				randuri.append(rand.decode(codare))
			except UnicodeDecodeError:
				randuri.append(_randAmestecat(rand, codare))
			schimbate += 1
	return "\n".join(randuri).encode("utf-8"), schimbate


def _randAmestecat(rand, codare):
	"""A line with UTF-8 letters and old-encoding letters simultaneously (e.g., Ł in UTF-8 has byte 0x81, which Windows-1250
	lacks, so the line cannot be read entirely in any encoding): good UTF-8 parts remain, remaining bytes are read in old encoding
	(a byte without a letter there becomes the replacement sign), so the theme isn't refused for a single line."""
	bucati, i = [], 0
	while i < len(rand):
		try:
			bucati.append(rand[i:].decode("utf-8"))
			break
		except UnicodeDecodeError as e:
			bucati.append(rand[i:i + e.start].decode("utf-8"))
			bucati.append(rand[i + e.start:i + e.end].decode(codare, "replace"))
			i += e.end
	return "".join(bucati)


def _recodat(cale, codare=None):
	"""(UTF-8 bytes, lines) from the file at path, when recode() can repair it, otherwise None."""
	try:
		with open(cale, "rb") as f:
			octeti = f.read()
	except (IOError, OSError):
		return None
	return recodeaza(octeti, codare)


_GHILIMEA_CULOARE = re.compile(r'''(?<![A-Za-z0-9_.-])(?:[A-Za-z_][A-Za-z0-9_.-]*Color|color)\s*=\s*(?P<q>["'])\#[0-9a-fA-F]{1,8}(?P=q)(?P<extra>(?P=q))(?=[\s/>])''')


def _ghilimeleCulori(octeti, eroare):
	"""Only the repeated delimiter of a hex color, exactly at the XML error. Values remain identical."""
	import xml.etree.ElementTree as ET
	if len(octeti) > 4 * 1024 * 1024:
		return None
	try:
		text = octeti.decode("utf-8")
	except UnicodeDecodeError:
		return None
	antet = re.match(r'''\ufeff?\s*<\?xml\b[^?]*\bencoding\s*=\s*["']([^"']+)''', text, re.I)
	if antet and antet.group(1).lower() not in ("utf-8", "utf8"):
		return None
	anterior = (0, -1)
	for cate in range(1, 17):
		pozitie = getattr(eroare, "position", None)
		if not pozitie or pozitie <= anterior:
			return None
		linie, coloana = pozitie
		randuri = text.splitlines(keepends=True)
		if not 0 < linie <= len(randuri):
			return None
		gasite = [m for m in _GHILIMEA_CULOARE.finditer(randuri[linie - 1]) if m.start("extra") == coloana]
		if len(gasite) != 1:
			return None
		i = sum(len(r) for r in randuri[:linie - 1]) + coloana
		text = text[:i] + text[i + 1:]
		anterior = pozitie
		try:
			return ET.fromstring(text.encode("utf-8")), cate
		except ET.ParseError as e:
			eroare = e
	return None


def citesteXml(cale, codare=None):
	"""Normal ET.parse; on refusal, old encoding or repeated hex color delimiter, without changing the value.
	Other XML errors remain real; disk file is not modified."""
	import xml.etree.ElementTree as ET
	try:
		return ET.parse(cale).getroot()
	except ET.ParseError as eroare:
		r = _recodat(cale, codare)
		if r is None:
			try:
				with open(cale, "rb") as f:
					date = f.read(4 * 1024 * 1024 + 1)
			except (OSError, IOError):
				raise eroare
			reparat = _ghilimeleCulori(date, eroare)
			if reparat is None:
				raise
			_jurnal("%s: %d delimitatori de culoare repetati, corectati numai la citire" % (cale, reparat[1]))
			return reparat[0]
	_jurnal("%s: %d randuri care nu sunt UTF-8, citite ca %s" % (cale, r[1], codare or codareVeche()))
	try:
		return ET.fromstring(r[0])
	except ET.ParseError as eroare:
		reparat = _ghilimeleCulori(r[0], eroare)
		if reparat is None:
			raise
		_jurnal("%s: %d delimitatori de culoare repetati, corectati numai la citire" % (cale, reparat[1]))
		return reparat[0]


def radacina():
	from enigma import eEnv
	return eEnv.resolve("${datadir}/enigma2/")


def _temaExterna():
	"""Components/HdsTemaExterna.py, loaded only when needed; None where it doesn't exist (tests with module alone)."""
	try:
		from Components import HdsTemaExterna
		return HdsTemaExterna
	except ImportError:
		return None


def _config(config=None):
	if config is not None:
		return config
	from Components.config import config
	return config


def lista(root=None):
	"""Names of installed skins (folders with skin.xml directly under root), HDSatelit first."""
	if root is None:
		root = radacina()
	skinuri = []
	try:
		nume = os.listdir(root)
	except OSError:
		return skinuri
	for n in nume:
		if n.startswith("skin_default") or n.startswith("."):
			continue
		if os.path.isfile(os.path.join(root, n, "skin.xml")):
			skinuri.append(n)
	skinuri.sort(key=lambda x: (x != DOSAR_IMAGINE, x.lower()))
	return skinuri


_oferteTeme = (None, ())


def temeDisponibile():
	"""Read local feed indexes on a worker. Share only short labels with selectors."""
	global _oferteTeme
	from Components import HdsExtensiiLucru as L, HdsPachete as P
	if L.lucrareInCurs():
		return ()
	semn = (P._generatie_strofe, L.semnCatalog(None))
	vechi, oferte = _oferteTeme
	if vechi == semn:
		return oferte
	catalog = L.catalogLaZi()
	if catalog is None:
		catalog = P.incarca()
	oferte = tuple((p.nume, p.titlu) for p in catalog.din_categoria('skins')
		if not p.instalat and p.se_poate_instala)
	if semn == (P._generatie_strofe, L.semnCatalog(None)):
		_oferteTeme = semn, oferte
	return oferte


def numeDinValoare(valoare):
	"""Theme folder, including when its extension generated another XML file."""
	if not isinstance(valoare, str) or "\\" in valoare or "\0" in valoare or ":" in valoare:
		return None
	parti = valoare.split("/")
	if len(parti) != 2 or not parti[-1].endswith(".xml") or any(not p or p.startswith(".") for p in parti):
		return None
	return parti[0]


def esteImaginii(valoare):
	"""True when the value means the image skin (and when empty or old: "skin.xml" from root)."""
	return numeDinValoare(valoare) in (None, DOSAR_IMAGINE)


def curent(config=None):
	"""Selected theme folder, same for base file and generated variant."""
	return numeDinValoare(_config(config).skin.primary_skin.value)


def fisier(nume):
	"""Value for config.skin.primary_skin."""
	if nume == IMPLICIT:
		return "skin.xml"
	return nume + "/skin.xml"


def _numeSelectabil(nume):
	return (isinstance(nume, str) and bool(nume) and not nume.startswith(("skin_default", "."))
		and not any(c in nume for c in ("/", "\\", "\0")))


def caleSkin(root, nume):
	"""Path of skin.xml for a name in the list, or None for a name that cannot be in the list (paths with .., with
	slashes, absolute start, skin_default, without skin.xml directly in its folder)."""
	if not _numeSelectabil(nume):
		return None
	# TEH0212B: name is already a single folder directly under root (no slashes or ..). A theme on another disk, with
	# its folder linked here via symlink to that disk (as panels that move themes from internal memory do), is
	# selected like any other theme: lista() shows it, and Screen Aspect and /skin can select it.
	cale = os.path.join(root, nume, "skin.xml")
	return cale if os.path.isfile(cale) else None


def _temaIndisponibila(root, nume, sursa, traducere):
	"""Identify stale UI theme selections without logging user-supplied names."""
	if not _numeSelectabil(nume):
		reason = "invalid name"
	elif not os.path.isdir(os.path.join(root, nume)):
		reason = "folder unavailable"
	else:
		reason = "skin.xml unavailable"
	_jurnal("%s: %s" % (sursa, reason))
	return "%s\n%s" % (_t("Aspectul ecranelor", traducere), _t("Tema nu există.", traducere))


def previzualizare(root, nume, poza_lipsa=None):
	"""Path of the skin image (prev.png in its folder), otherwise `poza_lipsa` (extension's noprev.png)."""
	if nume == IMPLICIT:
		cale = os.path.join(root, NUME_POZA)
	else:
		cale = os.path.join(root, nume, NUME_POZA)
	if not os.path.exists(cale):
		if poza_lipsa is None:
			from Tools.Directories import resolveFilename, SCOPE_PLUGINS
			poza_lipsa = resolveFilename(SCOPE_PLUGINS, POZA_LIPSA)
		cale = poza_lipsa
	return cale


# MNV1812B (Eduard 18.12 16:01-16:03): on "Aspectul ecranelor" every theme shows two pictures, the menu (prev.png, as
# before) and the screen with the channel bar over the picture (prev_osd.png), with English texts, large and centred in the
# right column. Themes from the feed not downloaded yet: the two pictures come from our server, next to the theme package
# (made by us on a test receiver with the theme installed; the themes of others are not changed).
NUME_POZA_OSD = "prev_osd.png"
URL_POZE_TEME = "https://stb.hdsatelit.com/feed/teme-poze/%s/%s"
POZE_TEME = ("prev.jpg", "prev_osd.jpg")
DOSAR_POZE_TEME = "/tmp/hds-teme-poze"
POZA_MAXIM = 2 * 1024 * 1024
_pozeLipsa = set()


def previzualizareOsd(root, nume):
	"""The second picture of an installed theme (prev_osd.png next to prev.png), otherwise None."""
	cale = os.path.join(root, NUME_POZA_OSD) if nume == IMPLICIT else os.path.join(root, nume, NUME_POZA_OSD)
	return cale if os.path.exists(cale) else None


def _pachetSigur(pachet):
	return isinstance(pachet, str) and pachet and all(c.isalnum() or c in "-_.+" for c in pachet) and not pachet.startswith(".")


def pozeOferta(pachet, dosar=DOSAR_POZE_TEME):
	"""(menu, OSD) pictures of a theme from the feed already downloaded (descarcaPozeOferta); None where missing."""
	if not _pachetSigur(pachet):
		return None, None
	rez = []
	for nume in POZE_TEME:
		cale = os.path.join(dosar, pachet, nume)
		rez.append(cale if os.path.isfile(cale) else None)
	return tuple(rez)


def pozeOfertaCerute(pachet):
	"""True when the pictures of the package were already asked from the server in this process (found or not)."""
	return pachet in _pozeLipsa or pozeOferta(pachet)[0] is not None


def descarcaPozeOferta(pachet, dosar=DOSAR_POZE_TEME, cere=None):
	"""On a worker: the two pictures of a feed theme from URL_POZE_TEME into dosar/<pachet>/ (JPEG or PNG, at most
	POZA_MAXIM); the server is asked once per process, as the Pro theme backgrounds are (HdsFundalPro._cere: https only to
	our server, our User-Agent, no redirects). -> pozeOferta(pachet)"""
	if not _pachetSigur(pachet) or pachet in _pozeLipsa:
		return pozeOferta(pachet, dosar)
	_pozeLipsa.add(pachet)
	if cere is None:
		from Components.HdsFundalPro import _cere as cere
	tinta = os.path.join(dosar, pachet)
	for nume in POZE_TEME:
		cale = os.path.join(tinta, nume)
		if os.path.isfile(cale):
			continue
		try:
			date = cere(URL_POZE_TEME % (pachet, nume), POZA_MAXIM, 8)
		except Exception:
			continue
		if len(date) > POZA_MAXIM or not (date[:3] == b"\xff\xd8\xff" or date[:8] == b"\x89PNG\r\n\x1a\n"):
			continue
		try:
			os.makedirs(tinta, exist_ok=True)
			with open(cale + ".nou", "wb") as f:
				f.write(date)
			os.replace(cale + ".nou", cale)
		except OSError:
			pass
	return pozeOferta(pachet, dosar)


def _inceputSkin(evenimente):
	"""Elements at the beginning of the theme, until the first <screen>/<windowstyle>/<fonts> (verificaSkin does not read everything)"""
	for eveniment, el in evenimente:
		yield el
		if el.tag in ("screen", "windowstyle", "fonts"):
			return


def verificaSkin(cale):
	"""{"good", "reason", "detail", "width", "height"}: file exists and starts with <skin>; resolution from the
	first <output><resolution> (read from start, stopped at first <screen>)."""
	rez = {"bun": False, "motiv": "", "detaliu": "", "latime": 0, "inaltime": 0}
	if not cale or not os.path.isfile(cale):
		# JRZ0112C 5a5870de (Fury-FHD, 0.8.0): report only said "refused: missing"; detail says which file and if the theme
		# folder still exists (theme removed or on an unmounted disk, vs. an incomplete theme package). Screen does not change.
		rez["motiv"] = MOTIV_LIPSA
		if not cale:
			rez["detaliu"] = "calea temei goala"
		else:
			dosar = os.path.dirname(cale)
			rez["detaliu"] = "%s; %s" % (cale[-160:], "dosarul temei exista" if dosar and os.path.isdir(dosar)
				else "dosarul temei lipseste")
		return rez
	import xml.etree.ElementTree as ET
	try:
		try:
			evenimente = list(_inceputSkin(ET.iterparse(cale, events=("start",))))
		except ET.ParseError:
			# Same reading as at load, including old encoding and repeated color delimiter.
			radacina = citesteXml(cale)
			evenimente = list(_inceputSkin(("start", el) for el in radacina.iter()))
		radacina_gasita = False
		for el in evenimente:
			if not radacina_gasita:
				radacina_gasita = True
				if el.tag != "skin":
					rez["motiv"] = MOTIV_NU_E_SKIN
					return rez
				continue
			if el.tag == "resolution" and not rez["latime"]:
				try:
					rez["latime"] = int(el.get("xres") or 0)
					rez["inaltime"] = int(el.get("yres") or 0)
				except ValueError:
					pass
			if el.tag in ("screen", "windowstyle", "fonts"):
				break
	except Exception as eroare:
		rez["motiv"] = MOTIV_XML
		rez["detaliu"] = str(eroare)[:200]
		return rez
	rez["bun"] = True
	return rez


def textMotiv(motiv, detaliu="", traducere=None):
	if motiv in (MOTIV_CADERE, MOTIV_ECRANE):
		# Only the recorded kind is shown; exception values can contain private data.
		fel = str(detaliu).split(":", 1)[0].strip().lower()
		cauze = {
			"python": N_("a Python error was recorded"),
			"c++": N_("a native program error was recorded"),
			"memorie": N_("the system ran out of memory"),
			"paznic": N_("the interface stopped responding"),
			"extern": N_("another process stopped the interface"),
		}
		if fel in cauze:
			return _t("the interface stopped while this skin was active; %s", traducere) % _t(cauze[fel], traducere)
	t = TEXT_MOTIV.get(motiv)
	if t is None:
		return detaliu or motiv
	t = _t(t, traducere)
	n = t.count("%s")
	if n > 1:
		# Multiple values, separated by | in detail (MOTIV_REZOLUTIE_PLACA)
		p = (str(detaliu).split("|") + [""] * n)[:n]
		try:
			return t % tuple(p)
		except (TypeError, ValueError):
			return t
	return t % detaliu if n else t


def pastreazaAlegerea(r):
	"""True when the selected theme remains selected after refusal: at resolution the board doesn't accept (theme is not
	broken; when user sets FHD in its settings, file changes and theme starts automatically: skinDePornit, laPornire) and at
	missing file at boot (TEH0212B: theme placed by a panel after selection, or on a disk not yet ready; like in other images,
	selection remains and theme starts automatically at first interface boot with file in place)."""
	return bool(r) and r.get("motiv") in (MOTIV_REZOLUTIE_PLACA, MOTIV_LIPSA)


def avertismentRezolutie(nume, v, traducere=None):
	"""Text for a skin where HD Satelit screens arrive with small letters, or "". Our screens scale to the selected
	skin resolution (skin.py, ScaraEcran), so they fit at any resolution (1280x720, 1024x576, 3840x2160 with
	nothing to say); fonts are multiplied by width / 1920, so text fits in boxes, therefore on a skin narrower than
	LATIME_LITERE_MICI (720x576: 30 px -> 11 px) their letters are small."""
	if not v.get("latime") or v["latime"] >= LATIME_LITERE_MICI:
		return ""
	return _t("Tema %s e făcută pentru %dx%d. Ecranele HD Satelit se micșorează ca să încapă în ea, deci literele lor "
		"sunt mici.", traducere) % (nume, v["latime"], v["inaltime"])


def alege(nume, config=None, root=None, traducere=None, refuz=None, sursa="TV"):
	"""OK on screen and /api/skin-select: (good, message, warning). Theme must be in the list and start with <skin>;
	an external theme is verified entirely, and activation log is written before changing the setting. Selection is
	saved and seen at next interface boot. Remembered refusal is cleared (even for the same theme: user wants to try it
	again)."""
	if root is None:
		root = radacina()
	if _numeSelectabil(nume) and _restaurareNeconfirmata(nume, root):
		return False, _t("Restaurarea nu este confirmată. Tema de rezervă rămâne activă.", traducere), ""
	cale = caleSkin(root, nume)
	if cale is None:
		return False, _temaIndisponibila(root, nume, sursa, traducere), ""
	v = verificaSkin(cale)
	if not v["bun"]:
		return False, _t("Tema %s nu se poate folosi: %s.", traducere) % (nume, textMotiv(v["motiv"], v["detaliu"],
			traducere)), ""
	avertisment = avertismentRezolutie(nume, v, traducere)
	T = _temaExterna() if nume != DOSAR_IMAGINE else None
	if T is not None:
		verificata = T.verifica(cale, root)
		if not verificata["bun"]:
			return False, _t("Tema %s nu se poate folosi: %s.", traducere) % (nume, textMotiv(verificata["motiv"],
				verificata["detaliu"], traducere)), ""
		if not T.pregatesteActivarea(fisier(nume), cale):
			return False, _t("Tema %s nu se poate folosi: %s.", traducere) % (nume, textMotiv(MOTIV_SCRIERE, "", traducere)), ""
		lipsa = T.textAvertisment(verificata, traducere)
		avertisment = (avertisment + " " + lipsa).strip() if lipsa else avertisment
	c = _config(config).skin.primary_skin
	c.value = fisier(nume)
	c.save()
	# A new selection: old reason is no longer to be said (and the same theme selected again gets a new attempt)
	stergeRefuz(refuz)
	return True, _t("Tema aleasă se vede după repornirea interfeței.", traducere), avertisment


def aspect(config=None):
	return _config(config).skin.layout_meniu.value


def seteazaAspect(valoare, config=None):
	"""Menu layout (list, tiles or columns), saved on the spot."""
	c = _config(config).skin.layout_meniu
	c.value = valoare
	c.save()


def comutaAspect(config=None, dale=None, coloane=None):
	"""Yellow button: list -> tiles -> columns -> list (MCL1312A), skipping what is not possible on the current theme and
	screen (tiles / columns None: ask menu, Screens/Menu.py)."""
	from Components.HdsMeniuColoane import urmatorul
	if dale is None or coloane is None:
		try:
			from Screens.Menu import skinulAreDale, coloaneIncap
			dale = skinulAreDale() if dale is None else dale
			coloane = coloaneIncap() if coloane is None else coloane
		except Exception:
			dale = True if dale is None else dale
			coloane = True if coloane is None else coloane
	seteazaAspect(urmatorul(aspect(config), dale=dale, coloane=coloane), config)


# ------------------------------------------------------------------ safe startup

def _uptime(cale=None):
	try:
		with open(cale or UPTIME, encoding="utf-8", errors="replace") as f:
			return int(float(f.read().split()[0]))
	except (IOError, OSError, ValueError, IndexError):
		return 0


def _citesteJson(cale):
	try:
		with open(cale, encoding="utf-8") as f:
			d = json.load(f)
		return d if isinstance(d, dict) else None
	except (IOError, OSError, ValueError):
		return None


def _scrieJson(cale, date):
	try:
		temp = cale + ".nou"
		with open(temp, "w", encoding="utf-8") as f:
			json.dump(date, f, ensure_ascii=False)
		os.replace(temp, cale)
		return True
	except (IOError, OSError) as eroare:
		_jurnal("%s: %s" % (cale, eroare))
		return False


def _sterge(cale):
	try:
		os.unlink(cale)
	except OSError:
		pass


# Words from /tmp/hds-enigma2.caderi (third, tools/enigma2.sh.in) not attributed to the theme: a requested shutdown and
# shutdown by watchdog (hds-watchdog) when the interface stops responding. TEH0212B (TODO 15.11 no 98, coordinator
# decision 02.12 10:10, after Eduard 06:29): watchdog no longer takes the user's theme; interface restarts, and the theme
# remains selected and loads again. Cause of the freeze is sought and repaired in the image (watchdog stacks say what held
# the thread). Boot stopped by watchdog before test ends is still counted like any unfinished boot (HdsTemaExterna.laPornire,
# MAX_INCERCARI, like a button reboot): only a theme that doesn't reach PROBA_S seconds of uptime for MAX_INCERCARI
# times in a row is withdrawn, otherwise the receiver would remain in an endless loop (TEH0212B review).
# A traceback through an external plugin does not establish a theme failure.
# Explicit theme refusals and the consecutive unfinished trial limit still apply.
FARA_VINA_TEMEI = ("oprire", "paznic", "plugin")


def _caderiDupa(pornit, caderi=None):
	"""Check for an unexplained exit during this trial, using uptime seconds."""
	try:
		with open(caderi or CADERI, encoding="utf-8", errors="replace") as f:
			for rand in f:
				p = rand.split()
				if p and p[0].isdigit() and int(p[0]) >= pornit and (p[2:3] or [""])[0] not in FARA_VINA_TEMEI:
					return True
	except (IOError, OSError):
		pass
	return False


def citesteRefuz(cale=None):
	return _citesteJson(cale or REFUZ)


def refuzDeSpus(refuz=None, activare=None):
	"""Selector and web page: refusal from RAM or, after a receiver reboot, the one from the activation log."""
	r = citesteRefuz(refuz)
	if r:
		return r
	a = _citesteJson(activare or ACTIVARE)
	if a and a.get("stare") == "refuzat":
		return {"skin": a.get("skin", ""), "motiv": a.get("motiv", ""), "detaliu": a.get("detaliu", ""), "aratat": True}
	return None


def stergeRefuz(cale=None, activare=None):
	_sterge(cale or REFUZ)
	# Refusal remembered on disk is no longer to be said after a new selection (for an external theme, log is already rewritten)
	a = _citesteJson(activare or ACTIVARE)
	if a and a.get("stare") == "refuzat":
		_sterge(activare or ACTIVARE)


def _amprenta(cale):
	"""Theme file fingerprint (sha256, like HdsTemaExterna.amprentaFisier); "" when file cannot be read (missing)."""
	try:
		T = _temaExterna()
		if T is not None:
			return T.amprentaFisier(cale)
		import hashlib
		h = hashlib.sha256()
		with open(cale, "rb") as f:
			for b in iter(lambda: f.read(65536), b""):
				h.update(b)
		return h.hexdigest()
	except Exception:
		return ""


def _refuzVechi(r, cale_skin):
	"""True when refusal in RAM is still valid. TEH0212B: refusal of a theme that remains selected (pastreazaAlegerea: missing
	file, board resolution) lasts only as long as the theme file is the same as at refusal; a theme that received its file
	after refusal (missing at boot, then placed by panel or a disk ready later) or with FHD set in its settings starts at the
	next interface boot, without any re-selection. Other refusals (and those without fingerprint, written by an older image)
	remain as before: skin.py then puts the selection back to HD Satelit, and a crashed theme does not reload itself."""
	if r.get("motiv") in (MOTIV_LIPSA, MOTIV_DEZINSTALATA) and os.path.isfile(cale_skin):
		return False
	if "amprenta" not in r or not pastreazaAlegerea(r):
		return True
	return _amprenta(cale_skin) == r["amprenta"]


def refuza(valoare, motiv, detaliu="", cale=None, root=None):
	"""Remembers in RAM why the selected skin didn't start (for the TV message and for the page), with current
	file fingerprint ("" when missing). Missing file (selection remains, pastreazaAlegerea) is told to the user
	and team once for that selection, and after receiver reboot (HdsTemaExterna.marcheazaLipsa, in activation log,
	without rewriting it: returning theme starts as before, with its attempts and announcements)."""
	try:
		amprenta = _amprenta(os.path.join(root or radacina(), valoare))
	except Exception:
		# Without root (PC tests without enigma): without fingerprint, refusal remains as before (_refuzVechi)
		amprenta = None
	r = {"skin": valoare, "motiv": motiv, "detaliu": detaliu, "aratat": False}
	if amprenta is not None:
		r["amprenta"] = amprenta
	T = _temaExterna()
	if motiv == MOTIV_LIPSA:
		vechi = citesteRefuz(cale)
		if vechi and vechi.get("skin") == valoare and vechi.get("motiv") == motiv and vechi.get("aratat"):
			r["aratat"] = True
		if T is not None and T.marcheazaLipsa(valoare):
			r["aratat"] = True
	elif motiv == MOTIV_DEZINSTALATA:
		# A future reinstall must not inherit a failure from the removed package.
		if (_citesteJson(ACTIVARE) or {}).get("skin") == valoare:
			_sterge(ACTIVARE)
	elif T is not None:
		T.marcheazaRefuz(valoare, motiv, detaliu, amprenta=r.get("amprenta"))
	_scrieJson(cale or REFUZ, r)
	_jurnal("skinul %s nu porneste (%s %s), ramane %s%s" % (valoare, motiv, detaliu, SKIN_IMAGINE,
		" (spus deja)" if r["aratat"] else ""))
	return r


def _cauzaCaderii(pornit=None):
	"""MI6 0.7.5: cause of last crash (Components/HdsTemaExterna.cauzaCaderii), refusal detail MOTIV_CADERE for
	theme report; "" when unknown. Do not throw."""
	try:
		T = _temaExterna()
		return T.cauzaCaderii(pornit) if T is not None else ""
	except Exception:
		return ""


# TEH0212B: theme missing at boot. Nothing is awaited (second opinion, rule 1f: selection remains and theme
# returns itself when file is in place); refusal detail says what is seen on disk, so the next report shows
# the cause (e.g., broken link to a stick not yet mounted at cold boot).
def _legaturaFaraTinta(cale):
	"""Broken symlink on the theme path (theme folder or skin.xml), or None."""
	for c in (os.path.dirname(cale), cale):
		if os.path.islink(c) and not os.path.exists(c):
			return c
	return None


def diagnosticLipsa(root, valoare):
	"""What is seen on disk when theme's skin.xml is missing (refusal detail, thus also the report to the team): folder missing
	(and folder with same name written differently, if any), broken link, folder without skin.xml (some names from
	it). Only theme filenames, short. Do not throw."""
	try:
		nume = numeDinValoare(valoare) or str(valoare).split("/")[0]
		dosar = os.path.join(root, nume)
		cale = os.path.join(root, valoare)
		legatura = _legaturaFaraTinta(cale)
		if legatura is not None:
			return ("%s e legatura spre %s, care lipseste" % (os.path.relpath(legatura, root),
				os.readlink(legatura)))[:200]
		if not os.path.isdir(dosar):
			try:
				altele = [n for n in os.listdir(root) if n.lower() == nume.lower() and n != nume]
			except OSError:
				altele = []
			return ("dosarul %s nu exista%s" % (nume, "; exista %s" % altele[0] if altele else ""))[:200]
		try:
			continut = sorted(os.listdir(dosar))
		except OSError as eroare:
			return ("dosarul %s nu se poate citi: %s" % (nume, eroare))[:200]
		return ("dosarul %s exista fara %s (%d nume: %s)" % (nume, os.path.basename(cale), len(continut),
			", ".join(continut[:6])))[:200]
	except Exception:
		return ""


def _dezinstalareTema(root, valoare):
	"""Keep temporary absences recoverable. Only a missing directory can represent a legacy uninstall."""
	nume = numeDinValoare(valoare)
	root = os.path.abspath(root)
	if not nume or not root.replace("\\", "/").endswith("/usr/share/enigma2"):
		return ""
	try:
		os.lstat(os.path.join(root, nume))
	except FileNotFoundError:
		pass
	except OSError:
		return ""
	else:
		return ""
	rad = os.path.dirname(os.path.dirname(os.path.dirname(root)))
	try:
		# A saved local IPK knows the package name even when it differs from the folder.
		ref = _caleIpkTema(rad, STOC_TEME_IPK + "/" + nume + ".json")
		pachet = "enigma2-plugin-skins-" + nume.lower()
		if os.path.lexists(ref):
			date = json.loads(_citesteIpkTema(ref, 8 * 1024 * 1024))
			if not isinstance(date, dict) or date.get("tema") != nume or date.get("schema") != 1:
				return ""
			pachet = date.get("package")
		T = _temaExterna()
		return T.stergereConfirmata(rad, pachet, valoare) if T is not None else ""
	except (OSError, ValueError, TypeError, OverflowError, AttributeError):
		return ""


def _skinDePornit(valoare, mediu=None, root="/usr/share/enigma2", proba=None, refuz=None, caderi=None, uptime=None):
	"""Which skin skin.py loads: (value to load in addition to HDSatelit, or None; refusal, or None). None,
	None = only HDSatelit, with nothing to say (image skin is the selected one or safe mode)."""
	mediu = os.environ if mediu is None else mediu
	proba = proba or PROBA
	if esteImaginii(valoare):
		_sterge(proba)
		return None, None
	if mediu.get("HDS_MOD_SIGUR") == "1":
		return None, None
	if _restaurareNeconfirmata(numeDinValoare(valoare), root):
		return None, refuza(valoare, MOTIV_LIPSA, "restaurare neconfirmata", refuz, root)
	cale = os.path.join(root, valoare)
	r = citesteRefuz(refuz)
	if r and r.get("skin") == valoare:
		if _refuzVechi(r, cale):
			# An old missing-file warning can predate the completed removal.
			if r.get("motiv") == MOTIV_LIPSA:
				stearsa = _dezinstalareTema(root, valoare)
				if stearsa:
					_sterge(proba)
					return None, refuza(valoare, MOTIV_DEZINSTALATA, stearsa, refuz, root)
			return None, r
		# TEH0212B: theme file changed since refusal (appeared, updated, FHD in its settings): a new attempt
		_sterge(refuz or REFUZ)
	semn = _citesteJson(proba)
	pornit_proba = int(semn.get("pornit") or 0) if semn and semn.get("skin") == valoare else None
	if pornit_proba is not None and _caderiDupa(pornit_proba, caderi):
		_sterge(proba)
		return None, refuza(valoare, MOTIV_CADERE, _cauzaCaderii(pornit_proba), refuz, root)
	v = verificaSkin(cale)
	if not v["bun"]:
		_sterge(proba)
		detaliu = v["detaliu"]
		if v["motiv"] == MOTIV_LIPSA:
			stearsa = _dezinstalareTema(root, valoare)
			if stearsa:
				return None, refuza(valoare, MOTIV_DEZINSTALATA, stearsa, refuz, root)
			# UNI0212B: verificaSkin already gives JRZ0112C detail (path, theme folder exists/missing), so TEH0212B
			# diagnosis (folder written differently, broken link, folder without skin.xml) didn't reach the refusal; both.
			detaliu = "; ".join(x for x in (diagnosticLipsa(root, valoare), detaliu) if x)
		return None, refuza(valoare, v["motiv"], detaliu, refuz, root)
	acum = _uptime(uptime) if uptime is None or isinstance(uptime, str) else int(uptime)
	T = _temaExterna()
	if T is not None:
		if T.caderiRecente(acum, caderi or CADERI) >= PRAG_CADERI:
			_sterge(proba)
			return None, refuza(valoare, MOTIV_CADERE, _cauzaCaderii(), refuz, root)
		motiv = T.laPornire(valoare, cale)
		if motiv:
			_sterge(proba)
			return None, refuza(valoare, motiv[0], motiv[1], refuz, root)
	if not _scrieJson(proba, {"skin": valoare, "pornit": acum}) and T is not None:
		# Without the test flag, a crash at boot would no longer withdraw the theme: not activated
		return None, refuza(valoare, MOTIV_SCRIERE, "", refuz, root)
	return valoare, None


def skinDePornit(valoare, mediu=None, root="/usr/share/enigma2", proba=None, refuz=None, caderi=None, uptime=None):
	rezultat = _skinDePornit(valoare, mediu, root, proba, refuz, caderi, uptime)
	if esteImaginii(valoare):
		# We also keep the explicit return to the image theme without importing the external module.
		cale = ACTIVARE + '.porniri'
		istoric = _citesteJson(cale)
		if istoric and isinstance(istoric.get('porniri'), list):
			import time
			istoric['porniri'] = istoric['porniri'][-1:] + [{'aleasa': valoare, 'incarcata': SKIN_IMAGINE,
				'motiv': 'alegere_imagine', 'detaliu': '', 'ora': int(time.time()), 'pid': os.getpid()}]
			try:
				_scrieDurabilTema(cale, json.dumps(istoric, ensure_ascii=False).encode('utf-8'))
			except OSError:
				pass
		return rezultat
	T = _temaExterna()
	if T is not None:
		try:
			T.noteazaPornire(valoare, rezultat[0] or SKIN_IMAGINE, rezultat[1],
				(mediu if mediu is not None else os.environ).get("HDS_MOD_SIGUR") == "1")
		except (AttributeError, OSError, ValueError):
			pass
	return rezultat


def incarcareCazuta(valoare, eroare, proba=None, refuz=None):
	"""skin.py: loading of selected theme crashed, with the actual reason for the error."""
	motiv = getattr(eroare, "motiv", None)
	detaliu = getattr(eroare, "detaliu", "") if motiv else str(eroare)[:200]
	motiv = motiv or MOTIV_XML
	T = _temaExterna()
	if T is not None:
		try:
			T.actualizeazaPornire(valoare, SKIN_IMAGINE, motiv, detaliu)
		except (AttributeError, OSError, ValueError):
			pass
	_sterge(proba or PROBA)
	return refuza(valoare, motiv, detaliu, refuz)


def pornireReusita(proba=None):
	"""Interface ran for PROBA_S seconds with the selected skin: test flag is cleared."""
	_sterge(proba or PROBA)
	T = _temaExterna() if skinPornit() != SKIN_IMAGINE else None
	if T is not None:
		T.probaReusita()


# Flag written by hds-watchdog before SIGTERM (pid=, parent=, uptime=, reason=), same as HDS_PAZNIC_OPRIRE from
# tools/enigma2.sh.in
PAZNIC_OPRIRE = os.environ.get("HDS_PAZNIC_OPRIRE") or RAM + "/hds-paznic.oprire"


def _opritDePaznic(cale=None, pid=None):
	"""True when current exit is requested by watchdog (its flag carries this process's pid)."""
	try:
		with open(cale or PAZNIC_OPRIRE, encoding="utf-8", errors="replace") as f:
			randuri = f.read(4096).split()
	except (IOError, OSError):
		return False
	return ("pid=%d" % (os.getpid() if pid is None else pid)) in randuri


def iesireCeruta(paznic=None):
	"""mytest.py, when the interface stops on request: this startup does not count against the external skin. TEH0212B:
	not when the exit is the watchdog's SIGTERM (main loop returned after a hang): that startup remains counted, so a repeated
	hang in the probe does not keep the receiver in a loop (watchdog: stop signal, for probes)."""
	if skinPornit() != SKIN_IMAGINE:
		if _opritDePaznic(paznic):
			_jurnal("iesirea e ceruta de paznic: pornirea ramane numarata pentru tema")
			return
		T = _temaExterna()
		if T is not None:
			T.iesireCeruta()


def eroareDinTema(stiva, valoare=None, root=None, info=None):
	"""mytest.py, on every screen error: True when the stack passes through the started external skin files (its folder
	or its package files: converters, renderers, its plugin). With HD Satelit skin, False."""
	valoare = valoare or skinPornit()
	if valoare == SKIN_IMAGINE or esteImaginii(valoare):
		return False
	T = _temaExterna()
	if T is None:
		return True
	import posixpath
	dosar = posixpath.dirname(posixpath.join(root or radacina(), valoare))
	return T.stivaDinTema(stiva, dosar, info)


def eroriEcrane(detaliu="", dinTema=True):
	"""mytest.py, at the third screen error in 30 seconds, before interface restart: with an external theme, the theme is withdrawn, so
	the restart is a single one and the interface does not enter a loop. Only when at least one of the errors passed through the theme
	files (dinTema, eroareDinTema): a plugin that crashes on its own (OAWeatherOverview under Obsidian-FHD, 12.11.2026) does not take the theme
	away from the user. True if withdrawn."""
	valoare = skinPornit()
	if valoare == SKIN_IMAGINE:
		return False
	if not dinTema:
		_jurnal("erorile ecranului %s nu trec prin fisierele temei %s: tema ramane" % (detaliu, valoare))
		return False
	refuza(valoare, MOTIV_ECRANE, str(detaliu)[:200])
	return True


def textRefuz(r, traducere=None):
	if not r:
		return ""
	nume = numeDinValoare(r.get("skin")) or r.get("skin") or ""
	if r.get("motiv") == MOTIV_DEZINSTALATA:
		return _t("Tema %s a fost dezinstalată. Interfața a revenit la tema HD Satelit.", traducere) % nume
	return _t("Tema aleasă (%s) nu a pornit: %s. Interfața a revenit la tema HD Satelit.", traducere) % (nume,
		textMotiv(r.get("motiv"), r.get("detaliu", ""), traducere))


def textStareTema(traducere=None):
	"""The selector and the web page: what does not work from the external skin on the screen, or "" (also with HD Satelit skin)."""
	valoare = skinPornit()
	if valoare == SKIN_IMAGINE:
		return ""
	try:
		import skin
		T = _temaExterna()
		return T.textStare(numeDinValoare(valoare) or valoare, skin.raportTema, traducere) if T is not None else ""
	except Exception as eroare:
		_jurnal("starea temei: %s" % eroare)
		return ""


def deAratat(refuz=None):
	"""The refusal not yet spoken on the TV (and marks it as spoken), or None."""
	cale = refuz or REFUZ
	r = citesteRefuz(cale)
	if not r or r.get("aratat"):
		return None
	r["aratat"] = True
	_scrieJson(cale, r)
	return r


def skinPornit():
	"""Skin value with which the interface started now (skin.py.skinPornit), otherwise the image skin."""
	try:
		import skin
		return getattr(skin, "skinPornit", SKIN_IMAGINE) or SKIN_IMAGINE
	except Exception:
		return SKIN_IMAGINE


# ------------------------------------------------------------------ skin_user.xml written for another SKU
# theme (15.11.2026, support 452351, AX HD51, 0.7.5): a foreign theme's settings tool (MERCUS-FHD) writes
# /etc/enigma2/skin_user.xml with its screens and fonts (InfoBar, SecondInfoBar; Regular, Bold... from the theme folder).
# skin.py reads the file for any theme, before it, so after returning to HD Satelit the info bars remained those of the foreign
# theme. Now skin.py, after knowing the theme that is actually starting (skinPornit), asks skinUserPentruAltaTema:
# a skin_user.xml that points only to another theme's folders (fonts, pictures, paths) is not applied over the started theme.
# The file remains in place, untouched: upon returning to its theme it is applied again (settings made with the theme tool
# are not lost, and the tool finds it where it wrote it). A file without any theme path (manually written additions) is
# applied to any theme, as before. Files on the theme from OE-Alliance (skin_user_<theme>.xml) are not touched.
RADACINA_TEME = "/usr/share/enigma2/"
_CALE_TEMA = re.compile(r"/usr/share/enigma2/+([^/\s\"'<>,;|]+)/")
_BUCATI = re.compile(r"[\s,;|]+")
_NUME_DOSAR = re.compile(r"^[^\\/:*?\"<>|\s]+$")


def _dosarComun(nume):
	"""folders under the skins root that are not a skin: skin_default (of the image) and picons (placed by the user, sometimes
	missing or on a stick)"""
	n = nume.lower()
	return n.startswith("skin_default") or n.startswith("picon") or n.startswith(".")


def dosareTeme(radacina_xml, root=None):
	"""Skin folders to which an already read skin points (the <skin> element), {folder: count}: absolute paths under the
	skins root (/usr/share/enigma2/<folder>/..., for example fonts) and relative paths starting with a skin folder
	(<folder>/okna/bara.png). The image folder (HDSatelit) and folders with skin.xml are counted. A missing folder does not prove
	an uninstalled skin: it may be a manually written path. skin_default and picons are not counted."""
	if root is None:
		root = radacina()
	gasite = {}
	stiute = {}

	def eTema(d, absoluta):
		cheie = (d, absoluta)
		if cheie not in stiute:
			if d in (".", "..") or not _NUME_DOSAR.match(d) or _dosarComun(d):
				stiute[cheie] = False
			elif d == DOSAR_IMAGINE or os.path.isfile(os.path.join(root, d, "skin.xml")):
				stiute[cheie] = True
			else:
				stiute[cheie] = False
		return stiute[cheie]

	def numara(d, absoluta):
		if eTema(d, absoluta):
			gasite[d] = gasite.get(d, 0) + 1

	for el in radacina_xml.iter():
		valori = list(el.attrib.values())
		if el.text:
			valori.append(el.text)
		for v in valori:
			if not v or "/" not in v:
				continue
			for d in _CALE_TEMA.findall(v):
				numara(d, True)
			for bucata in _BUCATI.split(v):
				if "/" in bucata and not bucata.startswith("/"):
					numara(bucata.split("/", 1)[0], False)
	return gasite


def skinUserPentruAltaTema(radacina_user, tema, root=None, radacina_tema=None, proprietar=None):
	"""Theme folder for which skin_user.xml is written (already read), when it is different from `tema` (value of the starting
	theme, "MERCUS-FHD/skin.xml"); then the file is not applied. None when it applies: without any theme path (manually written)
	or when it also points to the started theme's folders. `radacina_tema` (the skin.xml of the started theme, read) adds the
	folders to which the theme itself points: a variant (X-Black) that takes its pictures from the base theme folder (X) also receives
	the file written in X. `proprietar` (TEM, amintireSkinUser): foreign theme in whose session the file was changed ("" = image
	theme session, None = unknown: in both cases the content decides, as before). It matters ONLY when the content does not point to
	any installed theme: when it points, the content decides (MERCUS-FHD case from support 452351)."""
	if root is None:
		root = radacina()
	gasite = dosareTeme(radacina_user, root)
	dosar = numeDinValoare(tema) or DOSAR_IMAGINE
	instalate = [d for d in gasite if d == DOSAR_IMAGINE or os.path.isfile(os.path.join(root, d, "skin.xml"))]
	if not instalate and proprietar:
		# without paths to an installed skin (a tool that writes fonts from /usr/share/fonts): the foreign skin in whose session the
		# file was changed decides. The proof remains even after uninstalling the skin; a missing path alone is not proof.
		if proprietar in (dosar, DOSAR_IMAGINE):
			return None
		if radacina_tema is not None and proprietar in dosareTeme(radacina_tema, root):
			return None
		return proprietar
	if not gasite:
		return None
	if dosar in gasite:
		return None
	if radacina_tema is not None and set(dosareTeme(radacina_tema, root)) & set(gasite):
		return None
	return max(sorted(gasite), key=lambda d: gasite[d])


# ------------------------------------------------------------------ memory of skin_user.xml and the file on theme
# TEM (16.11.2026; TODO 15.11 22:25 SKU, additions to TODO 15.11 13:05 FR11, support 452351):
# 1. The above sign (paths to the skin folder) does not see a skin tool that writes skin_user.xml without such paths. The additional
#    sign: the image remembers, next to skin_user.xml (hds-skin-user.json), the file fingerprint and the skin that started
#    last. When the fingerprint changed in a foreign skin's session, the file is its own. Changed under the image skin decides
#    nothing (it could be another skin's file put back from a copy). A path to a missing folder does not prove a skin.
#    The pre-existing file (without memory) remains at the sign from the content.
#    It is written only when the file or the started skin changes; any error = unknown.
# 2. The file per skin, as in OE-Alliance images (skin.py: USER_SKIN_TEMPLATE "skin_user_%s.xml" with the skin folder;
#    Tools/Directories.py, SCOPE_GUISKIN): when it exists for the starting skin, it applies instead of skin_user.xml.
AMINTIRE_SKIN_USER = "hds-skin-user.json"


def caiSkinUserTema(tema):
	"""Where the file for the started skin is searched, in the order from OE-Alliance images: [(name, "config"|"skin")]
	= /etc/enigma2/<folder>/skin_user_<folder>.xml, /etc/enigma2/skin_user_<folder>.xml, /usr/share/enigma2/<folder>/skin_user_<folder>.xml
	(name relative to /etc/enigma2, respectively to the skins root). [] when the value has no folder."""
	dosar = numeDinValoare(tema)
	if not dosar or not _NUME_DOSAR.match(dosar) or dosar in (".", ".."):
		return []
	nume = "skin_user_%s.xml" % dosar
	return [(dosar + "/" + nume, "config"), (nume, "config"), (dosar + "/" + nume, "skin")]


def _semnSkinUser(cale):
	"""the file md5, "" when missing; None when it cannot be read"""
	import hashlib
	try:
		with open(cale, "rb") as f:
			return hashlib.md5(f.read()).hexdigest()
	except (IOError, OSError) as eroare:
		if os.path.exists(cale):
			_jurnal("%s: %s" % (cale, eroare))
			return None
		return ""


def amintireSkinUser(cale_user, tema, cale_amintire=None):
	"""skin.py, at every startup (not in safe mode): whose skin_user.xml is after the session in which it was changed. Returns
	the foreign theme folder, "" (changed under the image theme; skinUserPentruAltaTema treats it as None) or None (unknown: file from before the memory, missing,
	error). Keeps the memory up to date: current fingerprint, its owner, and the theme starting now (`tema`, skinPornit)."""
	try:
		cale_amintire = cale_amintire or os.path.join(os.path.dirname(cale_user), AMINTIRE_SKIN_USER)
		semn = _semnSkinUser(cale_user)
		if semn is None:
			return None
		dosar = numeDinValoare(tema) or DOSAR_IMAGINE
		vechi = _citesteJson(cale_amintire)
		if vechi is None or not isinstance(vechi.get("semn"), str):
			proprietar = None
		elif vechi["semn"] == semn:
			proprietar = vechi.get("proprietar")
			if not (proprietar is None or isinstance(proprietar, str)):
				proprietar = None
		else:
			sesiune = vechi.get("sesiune")
			proprietar = "" if not isinstance(sesiune, str) or sesiune in ("", DOSAR_IMAGINE) else sesiune
		if not semn:
			proprietar = None
		nou = {"semn": semn, "proprietar": proprietar, "sesiune": dosar}
		if nou != vechi:
			_scrieJson(cale_amintire, nou)
		return proprietar
	except Exception as eroare:
		_jurnal("amintirea lui skin_user.xml: %s" % eroare)
		return None

# Keep the original as data. Recovery never invokes package scripts.
STOC_TEME_IPK = 'var/lib/hdsatelit/teme-ipk'
MAX_IPK_TEMA = 64 * 1024 * 1024
MAX_DATE_TEMA = 256 * 1024 * 1024


def _caleIpkTema(radacina, relativa, creare=False, mod=0o700):
	import stat
	parti = relativa.split('/')
	if any(not p or p in ('.', '..') or '\\' in p or ':' in p or '\0' in p for p in parti):
		raise ValueError(_t('Calea pachetului temei nu este sigură.'))
	cale = os.path.abspath(radacina)
	for i, p in enumerate(parti):
		cale = os.path.join(cale, p)
		try:
			s = os.lstat(cale)
		except FileNotFoundError:
			if creare and i < len(parti) - 1:
				os.mkdir(cale, mod)
			continue
		if stat.S_ISLNK(s.st_mode) or (i < len(parti)-1 and not stat.S_ISDIR(s.st_mode)):
			raise ValueError(_t('Calea pachetului temei nu este sigură.'))
	return cale


def _citesteIpkTema(cale, maxim=MAX_IPK_TEMA):
	import stat
	with os.fdopen(os.open(cale, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)), 'rb') as f:
		s = os.fstat(f.fileno())
		if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or s.st_size > maxim:
			raise ValueError(_t('Pachetul temei nu este un fișier obișnuit sau este prea mare.'))
		date = f.read(maxim+1)
		if len(date) > maxim:
			raise ValueError(_t('Pachetul temei este prea mare.'))
		return date


def _shaTema(date):
	import hashlib
	return hashlib.sha256(date).hexdigest()


def _numeArhivaTema(nume):
	if nume.startswith('./'):
		nume = nume[2:]
	nume = nume.rstrip('/')
	if nume in ('', '.'):
		return ''
	if any(not p or p in ('.', '..') or '\\' in p or ':' in p or any(ord(c) < 32 or ord(c) == 127 for c in p)
			for p in nume.split('/')):
		raise ValueError(_t('Arhiva temei conține căi nesigure.'))
	return nume


def _manifestIpkTema(date, nume):
	import tarfile
	try:
		return _citesteManifestIpkTema(date, nume)
	except (tarfile.TarError, UnicodeError, EOFError, OverflowError) as e:
		raise ValueError(_t('Pachetul temei este corupt.')) from e


def _citesteManifestIpkTema(date, nume, fisier_verificat=None):
	"""Read package data without extracting archive paths or running scripts."""
	import io
	import tarfile
	if nume is not None and (numeDinValoare(fisier(nume)) != nume or nume == DOSAR_IMAGINE or ':' in nume):
		raise ValueError(_t('Numele temei nu este valid.'))
	arhive = {}
	if date.startswith(b'!<arch>\n'):
		poz = 8
		while poz < len(date):
			antet = date[poz:poz+60]
			if len(antet) != 60 or antet[58:] != b'`\n':
				raise ValueError(_t('Pachetul temei este corupt.'))
			n = antet[:16].decode('ascii').strip().rstrip('/')
			marime = int(antet[48:58])
			poz += 60
			if marime < 0 or marime > MAX_IPK_TEMA or poz+marime > len(date) or n in arhive or len(arhive) >= 3:
				raise ValueError(_t('Pachetul temei este corupt.'))
			arhive[n] = date[poz:poz+marime]
			poz += marime + marime % 2
	else:
		with tarfile.open(fileobj=io.BytesIO(date), mode='r:*') as t:
			for m in t:
				n = _numeArhivaTema(m.name)
				if not n and m.isdir():
					continue
				if not m.isfile() or '/' in n or not n or n in arhive or len(arhive) >= 3 or m.size > MAX_IPK_TEMA:
					raise ValueError(_t('Pachetul temei este corupt.'))
				arhive[n] = t.extractfile(m).read(MAX_IPK_TEMA+1)
	control = [n for n in arhive if n in ('control.tar.gz', 'control.tar.xz', 'control.tar.bz2', 'control.tar')]
	payload = [n for n in arhive if n in ('data.tar.gz', 'data.tar.xz', 'data.tar.bz2', 'data.tar')]
	if len(control) != 1 or len(payload) != 1 or set(arhive) != {'debian-binary', control[0], payload[0]} or arhive['debian-binary'] != b'2.0\n':
		raise ValueError(_t('Pachetul temei este corupt.'))
	campuri, inventar = {}, {}
	for cheie in (control[0], payload[0]):
		vazute, total = set(), 0
		with tarfile.open(fileobj=io.BytesIO(arhive[cheie]), mode='r:*') as t:
			for m in t:
				n = _numeArhivaTema(m.name)
				if not n and m.isdir():
					continue
				if not n or n in vazute or not (m.isfile() or m.isdir()) or m.size < 0:
					raise ValueError(_t('Arhiva temei conține căi nesigure.'))
				vazute.add(n)
				total += m.size
				if len(vazute) > 20000 or total > MAX_DATE_TEMA or (cheie == control[0] and total > 1024*1024):
					raise ValueError(_t('Pachetul temei este prea mare.'))
				continut = t.extractfile(m).read(m.size+1) if m.isfile() else b''
				if m.isfile() and len(continut) != m.size:
					raise ValueError(_t('Pachetul temei este corupt.'))
				if cheie == control[0] and n == 'control' and m.isfile():
					for rand in continut.decode('utf-8').splitlines():
						if rand[:1].isspace():
							continue
						k, sep, v = rand.partition(':')
						if sep:
							k = k.lower()
							if k in campuri:
								raise ValueError(_t('Pachetul temei este corupt.'))
							campuri[k] = v.strip()
				if cheie == payload[0]:
					if fisier_verificat and m.isfile():
						fisier_verificat(n, continut)
					inventar[n] = {'fel': 'fisier' if m.isfile() else 'dosar', 'marime': m.size,
						'sha256': _shaTema(continut) if m.isfile() else ''}
	pachet = campuri.get('package', '')
	if not re.fullmatch(r'enigma2-plugin-skins-[a-z0-9][a-z0-9+.-]*', pachet) or not campuri.get('version') or not campuri.get('architecture'):
		raise ValueError(_t('Identitatea pachetului temei nu este completă.'))
	if nume is None:
		teme = {n.split('/')[3] for n, v in inventar.items() if n.startswith('usr/share/enigma2/') and
			len(n.split('/')) == 5 and n.endswith('/skin.xml') and v['fel'] == 'fisier'}
		if len(teme) != 1 or DOSAR_IMAGINE in teme:
			raise ValueError(_t('Pachetul nu identifică o singură temă externă.'))
		nume = teme.pop()
	baza = 'usr/share/enigma2/' + nume + '/'
	if inventar.get(baza+'skin.xml', {}).get('fel') != 'fisier':
		raise ValueError(_t('Pachetul nu conține fișierul original al temei alese.'))
	for n in inventar:
		parti = n.split('/')
		if any(inventar.get('/'.join(parti[:i]), {}).get('fel') == 'fisier' for i in range(1, len(parti))):
			raise ValueError(_t('Arhiva temei conține căi nesigure.'))
	return {'schema': 1, 'tema': nume, 'package': pachet, 'version': campuri['version'],
		'architecture': campuri['architecture'], 'sha256': _shaTema(date), 'inventar': inventar}


def _scrieDurabilTema(cale, date, exclusiv=False):
	import tempfile
	fd, tmp = tempfile.mkstemp(prefix='.tema-', dir=os.path.dirname(cale))
	try:
		with os.fdopen(fd, 'wb') as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		if exclusiv:
			# Publish a complete file only if no other writer has supplied it.
			os.chmod(tmp, 0o644)
			os.link(tmp, cale)
			os.unlink(tmp)
		else:
			os.replace(tmp, cale)
		if os.name != 'nt':
			fd = os.open(os.path.dirname(cale), os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
			try:
				os.fsync(fd)
			finally:
				os.close(fd)
	finally:
		if os.path.exists(tmp):
			os.unlink(tmp)


class _ZavorTema:
	def __init__(self, radacina):
		cale = _caleIpkTema(radacina, STOC_TEME_IPK+'/restaurare.lock', True)
		self.fd = os.open(cale, os.O_RDWR | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0), 0o600)
		try:
			if os.name == 'nt':
				import msvcrt
				# The byte exists even when the previous process stopped unexpectedly.
				if os.fstat(self.fd).st_size == 0:
					os.write(self.fd, b'0')
				os.lseek(self.fd, 0, 0)
				msvcrt.locking(self.fd, msvcrt.LK_NBLCK, 1)
			else:
				import fcntl
				fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
		except OSError as e:
			os.close(self.fd)
			raise ValueError(_t('O restaurare este deja în curs. Încearcă din nou după încheierea ei.')) from e
		except BaseException:
			os.close(self.fd)
			raise

	def close(self):
		if self.fd is not None:
			os.close(self.fd)
			self.fd = None


def conservaIpkTema(cale, nume, radacina='/', sha256=None):
	"""Before local installation: durable original copy and SHA inventory, without execution.

	SHA given by the verified source is mandatory; the simple .ipk extension does not certify the origin.
	"""
	date = _citesteIpkTema(cale)
	if not sha256 or _shaTema(date) != sha256:
		raise ValueError(_t('Amprenta pachetului temei nu corespunde copiei verificate.'))
	return _pastreazaIpkTema(date, _manifestIpkTema(date, nume), radacina, False)


def conservaIpkLocalTema(cale, radacina='/', in_asteptare=False):
	"""Read the chosen file once, before the installer starts any scripts."""
	date = _citesteIpkTema(cale)
	return _pastreazaIpkTema(date, _manifestIpkTema(date, None), radacina, in_asteptare)


def _pastreazaIpkTema(date, manifest, radacina, in_asteptare):
	import shutil
	zavor = _ZavorTema(radacina)
	try:
		stoc = _caleIpkTema(radacina, STOC_TEME_IPK+'/'+manifest['sha256']+'.ipk', True)
		if not os.path.isfile(stoc) or _citesteIpkTema(stoc) != date:
			if shutil.disk_usage(os.path.dirname(stoc)).free < len(date)*2 + 1024*1024:
				raise ValueError(_t('Nu este suficient spațiu pentru copia pachetului temei.'))
			_scrieDurabilTema(stoc, date)
		if not in_asteptare:
			_publicaIpkTema(manifest, radacina, True)
		return manifest
	finally:
		zavor.close()


def _publicaIpkTema(manifest, radacina, reusit):
	# A failed update must not displace the last usable original.
	ref = _caleIpkTema(radacina, STOC_TEME_IPK+'/'+manifest['tema']+'.json', True)
	try:
		vechi = json.loads(_citesteIpkTema(ref, 8*1024*1024))
	except (FileNotFoundError, ValueError):
		vechi = {}
	sha = vechi.get('sha256') if isinstance(vechi, dict) else None
	if reusit:
		_scrieDurabilTema(ref, json.dumps(manifest, ensure_ascii=False, sort_keys=True).encode('utf-8'))
	vechi_sha = sha if reusit else manifest['sha256']
	if sha != manifest['sha256'] and isinstance(vechi_sha, str) and re.fullmatch('[a-f0-9]{64}', vechi_sha):
		_sterge(_caleIpkTema(radacina, STOC_TEME_IPK+'/'+vechi_sha+'.ipk'))
	return reusit


def confirmaIpkTema(manifest, radacina, reusit):
	zavor = _ZavorTema(radacina)
	try:
		if reusit:
			try:
				_registruTema(manifest, radacina)
			except (OSError, ValueError):
				_publicaIpkTema(manifest, radacina, False)
				raise
		return _publicaIpkTema(manifest, radacina, reusit)
	finally:
		zavor.close()


def _referintaTema(nume, radacina):
	# A reference is only a hint until both the archive and opkg are checked.
	if numeDinValoare(fisier(nume)) != nume or ':' in nume or nume == DOSAR_IMAGINE:
		raise ValueError(_t('Numele temei nu este valid.'))
	ref = _caleIpkTema(radacina, STOC_TEME_IPK+'/'+nume+'.json')
	try:
		manifest = json.loads(_citesteIpkTema(ref, 8*1024*1024).decode('utf-8'))
	except (ValueError, UnicodeError) as e:
		raise ValueError(_t('Referința pachetului temei este coruptă.')) from e
	if not isinstance(manifest, dict):
		raise ValueError(_t('Referința pachetului temei este coruptă.'))
	sha = manifest.get('sha256', '')
	if not isinstance(sha, str) or not re.fullmatch('[a-f0-9]{64}', sha):
		raise ValueError(_t('Referința pachetului temei este coruptă.'))
	if manifest.get('tema') != nume or not isinstance(manifest.get('inventar'), dict):
		raise ValueError(_t('Referința pachetului temei este coruptă.'))
	return manifest


def _originalTema(nume, radacina):
	manifest = _referintaTema(nume, radacina)
	sha = manifest['sha256']
	cale = _caleIpkTema(radacina, STOC_TEME_IPK+'/'+sha+'.ipk')
	date = _citesteIpkTema(cale)
	if _shaTema(date) != sha or _manifestIpkTema(date, nume) != manifest:
		raise ValueError(_t('Amprenta pachetului temei nu corespunde copiei verificate.'))
	return manifest, date


def _registruTema(manifest, radacina):
	from Components import HdsPachete as P
	conf = P.citeste_configurarea(radacina)
	cale = _caleIpkTema(radacina, conf.status_file.lstrip('/'))
	status = _citesteIpkTema(cale, 16*1024*1024).decode('utf-8')
	gasite = []
	for strofa in re.split(r'\r?\n\s*\r?\n', status):
		campuri = dict((k.lower(), v.strip()) for k, sep, v in (r.partition(':') for r in strofa.splitlines()) if sep)
		if campuri.get('package') == manifest['package']:
			gasite.append(campuri)
	if (len(gasite) != 1 or any(gasite[0].get(k) != manifest[k] for k in ('package', 'version', 'architecture'))
			or gasite[0].get('status') not in ('install ok installed', 'install user installed')):
		raise ValueError(_t('Pachetul păstrat nu corespunde versiunii instalate a temei.'))
	cale = _caleIpkTema(radacina, conf.info_dir.lstrip('/')+'/'+manifest['package']+'.list')
	lista = _citesteIpkTema(cale, 8*1024*1024)
	# opkg may append the octal mode after a tab. Keep the full bytes in the confirmation.
	nume = [_numeArhivaTema(r.split('\t', 1)[0].lstrip('/')) for r in lista.decode('utf-8').splitlines() if r.strip()]
	inventar = manifest['inventar']
	fisiere = {n for n, v in inventar.items() if v['fel'] == 'fisier'}
	permise = set(inventar)
	for n in inventar:
		parti = n.split('/')
		permise.update('/'.join(parti[:i]) for i in range(1, len(parti)))
	if len(nume) != len(set(nume)) or not fisiere.issubset(nume) or not set(nume).issubset(permise | {''}):
		raise ValueError(_t('Inventarul instalat al temei diferă de pachetul păstrat.'))
	return _shaTema(json.dumps(gasite[0], sort_keys=True).encode('utf-8') + b'\0' + lista)


def temeFaraXml(root, radacina):
	# Called on the inventory worker. Never open an IPK while populating the menu.
	try:
		stoc = _caleIpkTema(radacina, STOC_TEME_IPK)
		refs = os.listdir(stoc)
	except (OSError, ValueError):
		return []
	rezultat = []
	for ref in refs:
		if not ref.endswith('.json') or ref.endswith('.restaurare.json'):
			continue
		nume = ref[:-5]
		if caleSkin(root, nume):
			continue
		try:
			manifest = _referintaTema(nume, radacina)
			_registruTema(manifest, radacina)
			rezultat.append(nume)
		except (OSError, ValueError, KeyError, TypeError, AttributeError):
			continue
	return rezultat


def planRestaurareTema(nume, radacina='/'):
	"""Verifiable plan; does not write the skin and does not start the installer."""
	try:
		manifest, _date = _originalTema(nume, radacina)
	except FileNotFoundError:
		raise ValueError(_t('Nu am găsit copia locală a pachetului temei.')) from None
	return _planFisiereTema(manifest, radacina)


def _planFisiereTema(manifest, radacina):
	nume = manifest['tema']
	registru = _registruTema(manifest, radacina)
	lipsa = []
	baza = 'usr/share/enigma2/'+nume+'/'
	for n, v in manifest['inventar'].items():
		if v['fel'] == 'fisier' and n.startswith(baza):
			cale = _caleIpkTema(radacina, n)
			if not os.path.exists(cale):
				lipsa.append(n)
			elif not os.path.isfile(cale):
				raise ValueError(_t('Calea pachetului temei nu este sigură.'))
	semn = _caleIpkTema(radacina, STOC_TEME_IPK+'/'+nume+'.restaurare.json')
	if not lipsa and not os.path.lexists(semn):
		raise ValueError(_t('Fișierele originale ale temei sunt prezente.'))
	return {'tema': nume, 'package': manifest['package'], 'version': manifest['version'],
		'architecture': manifest['architecture'], 'sha256': manifest['sha256'], 'registru': registru,
		'lipsa': sorted(lipsa), 'inventar': manifest['inventar']}


def textRestaurareTema(plan, traducere=None):
	return _t('Restaurezi fișierele lipsă ale temei %s din pachetul local verificat?\nPachet: %s\nVersiune: %s\nArhitectură: %s\nSHA256: %s\nFișiere lipsă: %d', traducere) % (
		plan['tema'], plan['package'], plan['version'], plan['architecture'], plan['sha256'], len(plan['lipsa']))


def _restaurareNeconfirmata(nume, root):
	# The standard root and private roots have the same suffix. We do not search other disks.
	root = os.path.abspath(root)
	if not nume or not root.replace('\\', '/').endswith('/usr/share/enigma2'):
		return False
	rad = os.path.dirname(os.path.dirname(os.path.dirname(root)))
	try:
		cale = _caleIpkTema(rad, STOC_TEME_IPK+'/'+nume+'.restaurare.json')
		return os.path.lexists(cale)
	except ValueError:
		return True


def _refaceFisiereTema(plan, radacina):
	"""Recover only missing skin files. Never reinstall a bundled plugin or run its scripts."""
	import shutil
	from Components import HdsTemaStergere as T
	nume = plan['tema']
	manifest, date = _originalTema(nume, radacina)
	lipsa = set(plan['lipsa'])
	inventar = manifest['inventar']
	if not lipsa.issubset(inventar):
		raise ValueError(_t('Starea temei s-a schimbat. Verifică din nou restaurarea.'))
	necesar = sum(inventar[n]['marime'] for n in lipsa)
	dest = _caleIpkTema(radacina, 'usr/share/enigma2')
	if shutil.disk_usage(dest).free < necesar + 1024*1024:
		raise ValueError(_t('Nu este suficient spațiu pentru restaurarea temei.'))
	semn = _caleIpkTema(radacina, STOC_TEME_IPK+'/'+nume+'.restaurare.json')
	def scrie(n, continut):
		if n in lipsa:
			if _shaTema(continut) != inventar[n]['sha256']:
				raise ValueError(_t('Pachetul temei este corupt.'))
			_scrieDurabilTema(_caleIpkTema(radacina, n, True, 0o755), continut, exclusiv=True)
	with T._lacatOpkg(radacina):
		T._verificaOpkg()
		if _planFisiereTema(manifest, radacina) != plan:
			raise ValueError(_t('Starea temei s-a schimbat. Verifică din nou restaurarea.'))
		# A retry must also verify all files published before an interruption.
		verifica = set(lipsa)
		if os.path.exists(semn):
			precedent = json.loads(_citesteIpkTema(semn, 8*1024*1024))
			if precedent.get('sha256') == plan['sha256']:
				verifica.update(n for n in precedent.get('lipsa', ()) if n in inventar and
					n.startswith('usr/share/enigma2/'+nume+'/') and inventar[n]['fel'] == 'fisier')
		_scrieDurabilTema(semn, json.dumps({'sha256': plan['sha256'], 'lipsa': sorted(verifica)}).encode('utf-8'))
		# Second pass over the same immutable bytes, after full manifest validation.
		_citesteManifestIpkTema(date, nume, scrie)
		for n in verifica:
			if _shaTema(_citesteIpkTema(_caleIpkTema(radacina, n), MAX_DATE_TEMA)) != inventar[n]['sha256']:
				raise ValueError(_t('Pachetul temei este corupt.'))
		T._verificaOpkg()
		final = _planFisiereTema(manifest, radacina)
		if final['lipsa'] or final['registru'] != plan['registru']:
			raise ValueError(_t('Starea temei s-a schimbat. Verifică din nou restaurarea.'))
		os.unlink(semn)


_restaurariActive = set()


class RestaurareTema:
	"""Keep the worker alive even when its screen closes before the callback."""
	def __init__(self, plan, radacina, gata, instalator, pe_fir):
		self.plan, self.radacina, self.gata = plan, radacina, gata
		self.instalator, self.pe_fir = instalator, pe_fir
		self.lucrare = None
		self.zavor = self.tmp = self.manifest = self.semn = None
		self.hdsTemaRestaurata = False
		self.mesaj = ''
		self.terminata = False
		self.faza = 'pregatire'
		if instalator is not None:
			# Retain the explicit installer adapter contract for existing callers.
			self.pe_fir(self._pregateste, self._pregatit)
			return
		_restaurariActive.add(self)
		try:
			self.fir = self.pe_fir(self._reface, self._refacut)
		except Exception:
			_restaurariActive.discard(self)
			raise

	def _reface(self):
		try:
			self.zavor = _ZavorTema(self.radacina)
			_refaceFisiereTema(self.plan, self.radacina)
			return True, _t('Fișierele temei au fost restaurate și verificate. Poți alege din nou tema.')
		except ValueError as e:
			return False, str(e)
		except OSError as e:
			_jurnal('restaurare tema: %s' % type(e).__name__)
			return False, _t('Restaurarea nu este confirmată. Tema de rezervă rămâne activă.')
		finally:
			self._inchide()

	def _refacut(self, rezultat, eroare):
		_restaurariActive.discard(self)
		if eroare or not rezultat:
			_jurnal('restaurare tema: %s' % eroare)
			self._sfarsit(False, _t('Restaurarea nu este confirmată. Tema de rezervă rămâne activă.'))
		else:
			self._sfarsit(*rezultat)

	def _inchide(self):
		try:
			if self.tmp and os.path.exists(self.tmp):
				os.unlink(self.tmp)
		except OSError as e:
			_jurnal('temporarul restaurarii: %s' % type(e).__name__)
		finally:
			if self.zavor:
				self.zavor.close()

	def _pregateste(self):
		try:
			self.zavor = _ZavorTema(self.radacina)
			if planRestaurareTema(self.plan['tema'], self.radacina) != self.plan:
				raise ValueError(_t('Starea temei s-a schimbat. Verifică din nou restaurarea.'))
			if self.instalator.lucrareInCurs():
				raise ValueError(_t('O instalare este deja în curs. Încearcă restaurarea după încheierea ei.'))
			self.manifest, date = _originalTema(self.plan['tema'], self.radacina)
			import shutil
			import tempfile
			necesar = len(date)*2 + sum(v['marime'] for v in self.manifest['inventar'].values())*2 + 4*1024*1024
			for relativa in ('tmp/.hds-tema', 'usr/share/enigma2/.hds-tema'):
				cale = _caleIpkTema(self.radacina, relativa)
				if shutil.disk_usage(os.path.dirname(cale)).free < necesar:
					raise ValueError(_t('Nu este suficient spațiu pentru restaurarea temei.'))
			fd, self.tmp = tempfile.mkstemp(prefix='hds-tema-', suffix='.ipk', dir=os.path.dirname(_caleIpkTema(self.radacina, 'tmp/.hds-tema')))
			with os.fdopen(fd, 'wb') as f:
				f.write(date)
				f.flush()
				os.fsync(f.fileno())
			from Components import HdsPachete as P
			interior = '/'+os.path.relpath(self.tmp, self.radacina).replace(os.sep, '/')
			catalog = P.incarca(self.radacina)
			catalog.radacina = self.radacina
			f = P.FisierIpk(interior, len(date), radacina=self.radacina)
			ipkg_plan, eroare = self.instalator.planFisier(f, catalog=catalog)
			if ipkg_plan is None:
				raise ValueError(eroare[0])
			ipkg_plan['hds_tema_restaurare'] = self.plan['sha256']
			if _shaTema(_citesteIpkTema(self.tmp)) != self.plan['sha256'] or _registruTema(self.manifest, self.radacina) != self.plan['registru']:
				raise ValueError(_t('Starea temei s-a schimbat. Verifică din nou restaurarea.'))
			self.semn = _caleIpkTema(self.radacina, STOC_TEME_IPK+'/'+self.plan['tema']+'.restaurare.json')
			_scrieDurabilTema(self.semn, json.dumps({'sha256': self.plan['sha256'], 'stare': 'neconfirmata'}).encode('utf-8'))
			return ipkg_plan, ''
		except Exception as e:
			self._inchide()
			return None, str(e)

	def _pregatit(self, risultato, eroare):
		plan, mesaj = risultato if risultato and not eroare else (None, _t('Pachetul local al temei nu a putut fi verificat.'))
		if plan is None:
			self._sfarsit(False, mesaj)
			return
		# No other opkg started between preparation and handover on the interface thread.
		if self.instalator.lucrareInCurs():
			self._inchide()
			self._sfarsit(False, _t('O instalare este deja în curs. Încearcă restaurarea după încheierea ei.'))
			return
		try:
			self.lucrare = self.instalator.Lucrare(plan, din_web=False)
			self.faza = 'instalare'
			self.lucrare.radacina = self.radacina
			self.lucrare.asculta(self._terminat)
			self.lucrare.porneste()
		except Exception:
			self._inchide()
			self._sfarsit(False, _t('Restaurarea nu este confirmată. Tema de rezervă rămâne activă.'))

	def _terminat(self, *eveniment):
		if not eveniment or eveniment[0] != 'gata':
			return
		self.lucrare.lasa(self._terminat)
		self.faza = 'verificare'
		cod = eveniment[1] if len(eveniment) > 1 else -1
		def verifica():
			try:
				if cod != 0 or self.lucrare.oprit:
					return False
				_registruTema(self.manifest, self.radacina)
				for n, v in self.manifest['inventar'].items():
					if v['fel'] == 'fisier' and _shaTema(_citesteIpkTema(_caleIpkTema(self.radacina, n), MAX_DATE_TEMA)) != v['sha256']:
						return False
				os.unlink(self.semn)
				return True
			except (OSError, ValueError):
				return False
			finally:
				self._inchide()
		def verificat(bun, eroare):
			bun = bun is True and not eroare
			self._sfarsit(bun, _t('Fișierele temei au fost restaurate și verificate. Poți alege din nou tema.') if bun else
				_t('Restaurarea nu este confirmată. Tema de rezervă rămâne activă.'))
		self.pe_fir(verifica, verificat)

	def _sfarsit(self, bun, mesaj):
		self.hdsTemaRestaurata, self.mesaj = bun, mesaj
		self.terminata, self.faza = True, 'gata'
		if self.lucrare:
			self.lucrare.hdsTemaRestaurata, self.lucrare.hdsTemaMesaj = bun, mesaj
		if self.gata:
			self.gata(bun, mesaj)


def _peFirTema(lucru, apoi):
	from Components.HdsImportSurse import Lucrare
	return Lucrare(lucru, apoi)


def restaureazaTema(plan, confirmat=False, radacina='/', gata=None, instalator=None, pe_fir=None):
	"""Explicit confirmation is mandatory; does not change the choice or the skin in use."""
	if confirmat is not True:
		return None
	# The confirmed snapshot cannot be changed by the caller while the thread is working.
	from copy import deepcopy
	return RestaurareTema(deepcopy(plan), radacina, gata, instalator, pe_fir or _peFirTema)
