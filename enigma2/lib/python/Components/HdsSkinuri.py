# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSkinuri.py: alegerea skinului, aceeasi pe televizor (Skin Selection: Plugins/SystemPlugins/SkinSelector/plugin.py,
# deschis din Screens/SkinSelector.py) si in interfata web (HdsWebControl/intrari_web.py, pagina /skin), si pornirea
# sigura cu skinul ales (skin.py).
#
# - lista(): skinurile instalate de fapt, cate un dosar cu skin.xml chiar sub ${datadir}/enigma2
#   (/usr/share/enigma2/<dosar>/skin.xml), fara skin_default; skinul imaginii (HDSatelit) primul, apoi celelalte in
#   ordine alfabetica. skin.xml din radacina (o rama veche de 720x576 cu un singur ecran) nu e un skin de ales.
# - verificaSkin(): inainte de alegere, fisierul trebuie sa existe si sa inceapa cu elementul <skin> (numai inceputul
#   se citeste); rezolutia din <output> se citeste: ecranele HD Satelit care lipsesc din alt skin sunt scrise pentru
#   1920x1080 si skin.py le scaleaza la rezolutia lui (ScaraEcran), deci incap la orice rezolutie; numai la un skin mai
#   ingust de LATIME_LITERE_MICI (720x576) se spune ca literele lor ajung mici (avertismentRezolutie).
# - alege(): config.skin.primary_skin = "<dosar>/skin.xml", salvat; skinul se incarca la pornirea urmatoare a interfetei.
#
# PORNIREA (skinDePornit, chemat de skin.py inainte de ecrane): skinul ales se incarca primul, iar HDSatelit/skin.xml
# dupa el, ca rezerva: un ecran pe care skinul ales nu il are (ecranele proprii Hds* si celelalte ale imaginii) se ia
# din HDSatelit, scalat la rezolutia skinului ales si cu culorile si fonturile HDSatelit (skin.py); rama ferestrelor
# ramane a skinului ales. In modul sigur (HDS_MOD_SIGUR=1)
# skinul e mereu HDSatelit, ca la skin_user.xml. Tema interfetei (Clasic / Pro, Components/HdsTemaTv.py) e o varianta
# a skinului HDSatelit: skin_pro.xml se incarca numai cand skinul ales e HDSatelit, iar tema se alege numai atunci.
# Intoarcerea sigura pe HDSatelit, cu motivul spus omului:
#   - fisierul lipseste sau nu e un skin: se vede la pornire, se incarca HDSatelit;
#   - XML stricat (loadSkin cade): skin.py prinde eroarea, incarca HDSatelit si cheama incarcareCazuta();
#   - interfata se opreste neasteptat cu skinul ales (de pilda un font care nu e font: addFont opreste enigma2 din
#     cod nativ, fara exceptie Python): inainte de a-l incarca, skinDePornit scrie in RAM semnul PROBA (skinul si
#     secundele de la pornirea receptorului, ca /proc/uptime); daca la pornirea urmatoare semnul e tot acolo si
#     tools/enigma2.sh a scris intre timp o oprire neasteptata in /tmp/hds-enigma2.caderi (mecanismul modului sigur,
#     Components/HdsModSigur.py), skinul nu se mai incarca. Semnul se sterge dupa PROBA_S secunde de mers ale
#     interfetei (pornireReusita, din extensia SkinSelector la pornirea sesiunii). Peste el ramane modul sigur, la a
#     cincea oprire in 10 minute.
#   La intoarcere setarea se pune inapoi pe HDSatelit (salvata la pornirea sesiunii) si motivul se tine in RAM (REFUZ):
#   televizorul il spune o data dupa pornire (mesaj), ecranul Skin Selection si pagina /skin il arata cat e acolo. O
#   alegere noua il sterge (si a aceluiasi skin: omul vrea sa incerce din nou).
#   TEH0212B (TODO 15.11 nr 98, 02.12.2026; hotararea coordonatorului 10:10, dupa Eduard 06:29: o tema care merge pe alte
#   imagini nu se refuza, se repara imaginea):
#   - oprirea facuta de paznic (interfata nu mai raspundea) nu se pune pe seama temei (FARA_VINA_TEMEI): interfata se
#     reporneste cu aceeasi tema; pornirea oprita inainte de sfarsitul probei se numara totusi ca orice pornire
#     neterminata (MAX_INCERCARI), ca o tema care ingheata la fiecare pornire sa nu tina receptorul intr-o bucla;
#   - un refuz tine numai cat fisierul temei e acelasi (amprenta in REFUZ si in jurnalul activarii): tema care si-a primit
#     fisierul dupa refuz, actualizata sau cu FHD pus in setarile ei porneste singura la pornirea urmatoare;
#   - fisierul care lipseste la pornire (14 refuzuri "lipsa" in jurnalele 25.11-02.12: Obsidian-FHD, Fury-FHD, Dreamy,
#     Aglare-FHD-PLI, Luka-FHD-PLI, MeTrO, teme puse de panouri, fara pachet) nu mai ia alegerea omului
#     (pastreazaAlegerea) si se spune o singura data, cu ce se vede pe disc in detaliu (diagnosticLipsa);
#   - o tema pusa pe alt disc, cu dosarul ei de aici legatura simbolica, se poate alege (caleSkin).
#
# TEMELE EXTERNE (Components/HdsTemaExterna.py, incarcat numai pentru ele): la alegere verificarea intreaga (tot XML-ul si
# includerile, rezolutia, fonturile, componentele) si jurnalul activarii pe disc, inainte de schimbarea setarii; la pornire
# numararea pornirilor in proba (o tema care opreste receptorul nu se incarca la nesfarsit, si dupa o repornire intreaga) si
# retragerea dupa trei opriri neasteptate in zece minute, chiar daca proba s-a terminat. Trei erori de ecran in 30 de secunde
# (mytest.py) retrag tema cu MOTIV_ECRANE, inainte de singura repornire a interfetei, numai daca macar una a trecut prin
# fisierele temei (eroareDinTema); un plugin care cade singur reporneste interfata, dar tema ramane. Cu tema HD Satelit nu ruleaza nimic din ele.
#
# Modulul nu importa nimic din enigma2 la incarcare (skin.py il cheama inainte de ecrane; probele de pe PC dau radacina,
# config si fisierele din RAM).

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
	"""CMAP Unicode ales de FreeType, in biblioteca proprie, numai la evenimente.

	Aceeasi selectie ca rendererul. Cost liniar, cel mult 65536 coduri; fonturile
	cu o mapa mai mare raman pe lantul original, fara schimbare distructiva.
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
			# Verifica si conturul, nu numai o intrare CMAP structural valida.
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
	"""Rezerva imaginii, separata de aliasurile temei si de Fallback pentru simboluri.

	Se cheama numai la inregistrare sau schimbarea limbii. Desenarea ramane integral nativa.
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
		if self.context is None or not self.replacement:
			return
		addFont, setter, dosar, setterArab = self.context
		cale = os.path.join(dosar, "ae_AlMateen.ttf")
		imagine = self.glife(cale)
		if imagine is not None and not {0x627, 0x644, 0x64a, 0xfe8d, 0xfefb, 0xfdf2}.issubset(imagine):
			imagine = None
		arabe = (imagine or frozenset()).intersection(_coduriArabe())
		if setterArab is not None:
			# Capacitate nativa optionala: pastreaza integral toate celelalte fete.
			if arabe:
				amprenta = _amprentaFont(cale)
				if self.cache.get(cale, (None,))[0] != amprenta:
					return
				if self.inregistrat != amprenta:
					addFont(cale, self.ALIAS, 90, 0)
					self.inregistrat = amprenta
			setterArab(self.ALIAS if arabe else "")
			if self.activ != self.replacement:
				setter(self.replacement)
				self.activ = self.replacement
			self.limitat = False
			return
		repl = self.fonturi.get(self.replacement)
		if not repl:
			return
		fb = self.fonturi.get(self.fallback, (os.path.join(dosar, "fallback.font"), 100))
		original = self.glife(repl[0])
		fallback = self.glife(fb[0])
		acoperite = (original or frozenset()) | (fallback or frozenset())
		# Fallbackul nativ nu primeste U+2000..U+218F. Nu pierdem niciun
		# glyph al rezervei temei, inclusiv numele cerute direct de pluginuri.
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
# sub latimea aceasta (720x576 si alte skinuri SD) ecranele HD Satelit scalate au litere mici (avertismentRezolutie)
LATIME_LITERE_MICI = 1024

RAM = "/tmp"
PROBA = RAM + "/hds-skin-proba"
REFUZ = RAM + "/hds-skin-refuz"
# acelasi fisier ca in tools/enigma2.sh.in (HDS_CADERI) si Components/HdsModSigur.py (CADERI)
CADERI = os.environ.get("HDS_CADERI") or RAM + "/hds-enigma2.caderi"
UPTIME = "/proc/uptime"
PROBA_S = 60

MOTIV_LIPSA = "lipsa"
MOTIV_NU_E_SKIN = "nu_e_skin"
MOTIV_XML = "xml"
MOTIV_CADERE = "cadere"
MOTIV_ECRANE = "ecrane"
MOTIV_INCLUDE = "include"
MOTIV_REZOLUTIE = "rezolutie"
# R2K 0.7.5: placa nu primeste rezolutia temei (HdsTemaExterna.verificaRezolutiaPlacii); detaliul "1920x1080|2560x1440"
MOTIV_REZOLUTIE_PLACA = "rezolutie_placa"
MOTIV_SCRIERE = "scriere"
# atatea opriri neasteptate in zece minute retrag tema si dupa sfarsitul probei (modul sigur vine la cinci)
PRAG_CADERI = 3
# jurnalul activarii (Components/HdsTemaExterna.py); refuzul de acolo ramane si dupa repornirea receptorului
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


# ------------------------------------------------------------------ fisierele temelor care nu sunt UTF-8 de la cap la coada
# Temele facute sau schimbate de oameni cu un editor de Windows pot avea randuri salvate in codarea veche a limbii lor
# (MERCUS-FHD, darog69, forum 1342: ecranul vremii cu "Wilgotno\x9c\xe6" in Windows-1250, restul fisierului in UTF-8, fara
# antet <?xml encoding?>). Expat cere UTF-8 si refuza tot fisierul ("not well-formed (invalid token)"), in orice imagine.
# Aici, NUMAI dupa un asemenea refuz: randurile care sunt UTF-8 bun raman neatinse, iar celelalte se citesc in codarea veche
# a limbii receptorului (implicit Windows-1250). Pe rand intreg, nu pe octet: "SZCZEG\xd3\xa3\xd3W" are "\xd3\xa3" care ar
# trece drept UTF-8 (alta litera). Fisierul omului nu se schimba pe disc. Un fisier UTF-8 bun sau cu antetul altei codari
# nu ajunge niciodata aici (se citeste ca pana acum); unul stricat altfel ramane refuzat, cu eroarea lui.
CODARE_VECHE = "cp1250"
CODARE_LIMBA = {"ru": "cp1251", "uk": "cp1251", "bg": "cp1251", "mk": "cp1251", "be": "cp1251", "sr": "cp1251",
	"el": "cp1253", "tr": "cp1254", "lt": "cp1257", "lv": "cp1257", "et": "cp1257", "he": "cp1255", "ar": "cp1256",
	"de": "cp1252", "fr": "cp1252", "es": "cp1252", "it": "cp1252", "pt": "cp1252", "nl": "cp1252",
	"da": "cp1252", "sv": "cp1252", "no": "cp1252", "nb": "cp1252", "fi": "cp1252", "ca": "cp1252", "is": "cp1252"}
# engleza nu e aici: interfata in engleza nu spune nimic despre limba temei (un polonez cu meniul in engleza ramane pe 1250)
SETARI = "/etc/enigma2/settings"


def codareVeche(setari=None):
	"""Codarea veche a limbii alese pe receptor (config.osd.language din settings), implicit Windows-1250."""
	try:
		with open(setari or SETARI, encoding="utf-8", errors="replace") as f:
			for rand in f:
				if rand.startswith("config.osd.language="):
					return CODARE_LIMBA.get(rand.split("=", 1)[1].strip()[:2].lower(), CODARE_VECHE)
	except (IOError, OSError):
		pass
	return CODARE_VECHE


def recodeaza(octeti, codare=None):
	"""(text UTF-8 in octeti, cate randuri s-au citit in codarea veche) sau None cand fisierul nu e de reparat aici: e UTF-8
	bun (eroarea XML e alta), are antetul altei codari (expat il citeste dupa antet) sau Python-ul n-are codarea veche."""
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
		return None  # fara codarea in Python-ul receptorului: tema ramane refuzata cu eroarea ei, ca pana acum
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
	"""Un rand cu litere UTF-8 si litere in codarea veche deodata (de pilda Ł in UTF-8 are octetul 0x81, pe care Windows-1250 nu
	il are, deci randul nu se poate citi intreg in nicio codare): bucatile UTF-8 bune raman, octetii ramasi se citesc in codarea
	veche (un octet fara litera acolo devine semnul de inlocuire), ca tema sa nu fie refuzata pentru un singur rand."""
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
	"""(octeti UTF-8, randuri) din fisierul de la cale, cand recodeaza() il poate repara, altfel None."""
	try:
		with open(cale, "rb") as f:
			octeti = f.read()
	except (IOError, OSError):
		return None
	return recodeaza(octeti, codare)


_GHILIMEA_CULOARE = re.compile(r'''(?<![A-Za-z0-9_.-])(?:[A-Za-z_][A-Za-z0-9_.-]*Color|color)\s*=\s*(?P<q>["'])\#[0-9a-fA-F]{1,8}(?P=q)(?P<extra>(?P=q))(?=[\s/>])''')


def _ghilimeleCulori(octeti, eroare):
	"""Numai delimitatorul repetat al unei culori hex, exact la eroarea XML. Valorile raman identice."""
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
	"""ET.parse normal; la refuz, codarea veche sau delimitatorul repetat al unei culori hex, fara schimbarea valorii.
	Restul erorilor XML raman reale; fisierul de pe disc nu se modifica."""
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
	"""Components/HdsTemaExterna.py, incarcat numai cand e nevoie; None unde nu exista (probele cu modulul singur)."""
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
	"""Numele skinurilor instalate (dosarele cu skin.xml chiar sub radacina), HDSatelit primul."""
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
	"""Dosarul temei, inclusiv cand extensia ei a generat un alt fisier XML."""
	if not isinstance(valoare, str) or "\\" in valoare or "\0" in valoare or ":" in valoare:
		return None
	parti = valoare.split("/")
	if len(parti) != 2 or not parti[-1].endswith(".xml") or any(not p or p.startswith(".") for p in parti):
		return None
	return parti[0]


def esteImaginii(valoare):
	"""True cand valoarea inseamna skinul imaginii (si cand e goala sau veche: "skin.xml" din radacina)."""
	return numeDinValoare(valoare) in (None, DOSAR_IMAGINE)


def curent(config=None):
	"""Dosarul temei alese, acelasi pentru fisierul de baza si varianta generata."""
	return numeDinValoare(_config(config).skin.primary_skin.value)


def fisier(nume):
	"""Valoarea pentru config.skin.primary_skin."""
	if nume == IMPLICIT:
		return "skin.xml"
	return nume + "/skin.xml"


def caleSkin(root, nume):
	"""Calea lui skin.xml pentru un nume din lista, sau None pentru un nume care nu poate fi din lista (cai cu .., cu
	bare, cu inceput absolut, skin_default, fara skin.xml chiar in dosarul lui)."""
	if not isinstance(nume, str) or not nume or "\0" in nume:
		return None
	if "/" in nume or "\\" in nume or nume in (".", "..") or nume.startswith("skin_default") or nume.startswith("."):
		return None
	# TEH0212B: numele e deja un singur dosar chiar sub radacina (fara bare si ..). O tema pusa pe alt disc, cu dosarul
	# ei de aici legatura simbolica spre acel disc (cum o lasa panourile care muta temele de pe memoria interna), se
	# alege ca pe orice alta tema: lista() o arata, iar Aspectul ecranelor si /skin o pot alege.
	cale = os.path.join(root, nume, "skin.xml")
	return cale if os.path.isfile(cale) else None


def previzualizare(root, nume, poza_lipsa=None):
	"""Calea pozei skinului (prev.png din dosarul lui), altfel `poza_lipsa` (noprev.png al extensiei)."""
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


def _inceputSkin(evenimente):
	"""elementele de la inceputul temei, pana la primul <screen>/<windowstyle>/<fonts> (verificaSkin nu citeste tot)"""
	for eveniment, el in evenimente:
		yield el
		if el.tag in ("screen", "windowstyle", "fonts"):
			return


def verificaSkin(cale):
	"""{"bun", "motiv", "detaliu", "latime", "inaltime"}: fisierul exista si incepe cu <skin>; rezolutia din primul
	<output><resolution> (citire de la inceput, oprita la primul <screen>)."""
	rez = {"bun": False, "motiv": "", "detaliu": "", "latime": 0, "inaltime": 0}
	if not cale or not os.path.isfile(cale):
		# JRZ0112C 5a5870de (Fury-FHD, 0.8.0): raportul spunea numai "refuzata: lipsa"; detaliul spune ce fisier si daca
		# dosarul temei mai e (tema scoasa sau pe un disc nemontat, fata de un pachet de tema incomplet). Ecranul nu se schimba.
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
			# Aceeasi citire ca la incarcare, inclusiv codarea veche si delimitatorul de culoare repetat.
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
		# mai multe valori, despartite prin | in detaliu (MOTIV_REZOLUTIE_PLACA)
		p = (str(detaliu).split("|") + [""] * n)[:n]
		try:
			return t % tuple(p)
		except (TypeError, ValueError):
			return t
	return t % detaliu if n else t


def pastreazaAlegerea(r):
	"""True cand tema aleasa ramane aleasa dupa refuz: la rezolutia pe care placa n-o primeste (tema nu e stricata; cand omul
	pune FHD in setarile ei, fisierul se schimba si tema porneste singura: skinDePornit, laPornire) si la fisierul care lipseste
	la pornire (TEH0212B: tema pusa de un panou dupa alegere, sau pe un disc care nu era inca gata; ca in celelalte imagini,
	alegerea ramane si tema porneste singura la prima pornire a interfetei cu fisierul la locul lui)."""
	return bool(r) and r.get("motiv") in (MOTIV_REZOLUTIE_PLACA, MOTIV_LIPSA)


def avertismentRezolutie(nume, v, traducere=None):
	"""Textul pentru un skin pe care ecranele HD Satelit ajung cu litere mici, sau "". Ecranele noastre se scaleaza la
	rezolutia skinului ales (skin.py, ScaraEcran), deci incap la orice rezolutie (1280x720, 1024x576, 3840x2160 fara
	nimic de spus); fonturile se inmultesc cu latimea / 1920, ca textul sa incapa in cutii, deci pe un skin mai ingust de
	LATIME_LITERE_MICI (720x576: 30 px -> 11 px) literele lor sunt mici."""
	if not v.get("latime") or v["latime"] >= LATIME_LITERE_MICI:
		return ""
	return _t("Tema %s e făcută pentru %dx%d. Ecranele HD Satelit se micșorează ca să încapă în ea, deci literele lor "
		"sunt mici.", traducere) % (nume, v["latime"], v["inaltime"])


def alege(nume, config=None, root=None, traducere=None, refuz=None):
	"""OK pe ecran si /api/skin-select: (bun, mesaj, avertisment). Tema trebuie sa fie din lista si sa inceapa cu <skin>; o
	tema externa e verificata intreaga, iar jurnalul activarii se scrie inainte de schimbarea setarii. Alegerea se salveaza si
	se vede la pornirea urmatoare a interfetei. Refuzul tinut minte se sterge (si pentru aceeasi tema: omul vrea sa o incerce
	din nou)."""
	if root is None:
		root = radacina()
	if _restaurareNeconfirmata(nume, root):
		return False, _t("Restaurarea nu este confirmată. Tema de rezervă rămâne activă.", traducere), ""
	cale = caleSkin(root, nume)
	if cale is None:
		return False, _t("Tema nu există.", traducere), ""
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
	# o alegere noua: motivul vechi nu mai e de spus (iar aceeasi tema aleasa din nou primeste o noua incercare)
	stergeRefuz(refuz)
	return True, _t("Tema aleasă se vede după repornirea interfeței.", traducere), avertisment


def aspect(config=None):
	return _config(config).skin.layout_meniu.value


def seteazaAspect(valoare, config=None):
	"""Aspectul meniului (lista, dale sau coloane), salvat pe loc."""
	c = _config(config).skin.layout_meniu
	c.value = valoare
	c.save()


def comutaAspect(config=None, dale=None, coloane=None):
	"""Tasta galbena: lista -> dale -> coloane -> lista (MCL1312A), sarind ce nu se poate pe tema si ecranul de acum
	(dale / coloane None: intreaba meniul, Screens/Menu.py)."""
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


# ------------------------------------------------------------------ pornirea sigura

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


# Cuvintele din /tmp/hds-enigma2.caderi (al treilea, tools/enigma2.sh.in) care nu se pun pe seama temei: o oprire ceruta
# si oprirea facuta de paznic (hds-watchdog) cand interfata nu mai raspunde. TEH0212B (TODO 15.11 nr 98, hotararea
# coordonatorului 02.12 10:10, dupa Eduard 06:29): paznicul nu mai ia tema omului; interfata se reporneste, iar tema ramane
# aleasa si se incarca din nou. Cauza blocajului se cauta si se repara in imagine (stivele paznicului spun ce tinea firul).
# Pornirea oprita de paznic inainte de sfarsitul probei se numara totusi ca orice pornire neterminata (HdsTemaExterna.
# laPornire, MAX_INCERCARI, ca la o repornire din buton): numai o tema care nu ajunge la PROBA_S secunde de mers de
# MAX_INCERCARI ori la rand se retrage, altfel receptorul ar ramane intr-o bucla fara sfarsit (recenzia TEH0212B).
FARA_VINA_TEMEI = ("oprire", "paznic")


def _caderiDupa(pornit, caderi=None):
	"""True cand /tmp/hds-enigma2.caderi are o oprire neasteptata scrisa la sau dupa `pornit` (secunde de uptime). O oprire
	ceruta si oprirea paznicului (FARA_VINA_TEMEI) nu sunt vina skinului."""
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
	"""Selectorul si pagina web: refuzul din RAM sau, dupa o repornire a receptorului, cel din jurnalul activarii."""
	r = citesteRefuz(refuz)
	if r:
		return r
	a = _citesteJson(activare or ACTIVARE)
	if a and a.get("stare") == "refuzat":
		return {"skin": a.get("skin", ""), "motiv": a.get("motiv", ""), "detaliu": a.get("detaliu", ""), "aratat": True}
	return None


def stergeRefuz(cale=None, activare=None):
	_sterge(cale or REFUZ)
	# refuzul tinut minte pe disc nu mai e de spus dupa o alegere noua (la o tema externa, jurnalul e deja scris din nou)
	a = _citesteJson(activare or ACTIVARE)
	if a and a.get("stare") == "refuzat":
		_sterge(activare or ACTIVARE)


def _amprenta(cale):
	"""Amprenta fisierului temei (sha256, ca HdsTemaExterna.amprentaFisier); "" cand fisierul nu se poate citi (lipseste)."""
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
	"""True cand refuzul din RAM e inca valabil. TEH0212B: refuzul unei teme care ramane aleasa (pastreazaAlegerea: fisierul
	lipsa, rezolutia placii) tine numai cat fisierul temei e acelasi ca la refuz; tema care si-a primit fisierul dupa refuz
	(lipsa la pornire, pusa apoi de panou sau de un disc gata mai tarziu) sau cu FHD pus in setarile ei porneste la pornirea
	urmatoare a interfetei, fara nicio realegere. Celelalte refuzuri (si cele fara amprenta, scrise de o imagine mai veche)
	raman ca inainte: skin.py pune atunci alegerea inapoi pe HD Satelit, iar o tema care a cazut nu se reincarca singura."""
	if r.get("motiv") == MOTIV_LIPSA and os.path.isfile(cale_skin):
		return False
	if "amprenta" not in r or not pastreazaAlegerea(r):
		return True
	return _amprenta(cale_skin) == r["amprenta"]


def refuza(valoare, motiv, detaliu="", cale=None, root=None):
	"""Tine minte in RAM de ce skinul ales nu a pornit (pentru mesajul de pe televizor si pentru pagina), cu amprenta
	fisierului de acum ("" cand lipseste). Fisierul care lipseste (alegerea ramane, pastreazaAlegerea) se spune omului si
	echipei o singura data pentru alegerea aceea, si dupa repornirea receptorului (HdsTemaExterna.marcheazaLipsa, in jurnalul
	activarii, fara sa-l rescrie: tema care revine porneste ca inainte, cu incercarile si anunturile ei)."""
	try:
		amprenta = _amprenta(os.path.join(root or radacina(), valoare))
	except Exception:
		# fara radacina (probele de pe PC fara enigma): fara amprenta, refuzul ramane ca inainte (_refuzVechi)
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
	elif T is not None:
		T.marcheazaRefuz(valoare, motiv, detaliu, amprenta=r.get("amprenta"))
	_scrieJson(cale or REFUZ, r)
	_jurnal("skinul %s nu porneste (%s %s), ramane %s%s" % (valoare, motiv, detaliu, SKIN_IMAGINE,
		" (spus deja)" if r["aratat"] else ""))
	return r


def _cauzaCaderii(pornit=None):
	"""MI6 0.7.5: cauza ultimei caderi (Components/HdsTemaExterna.cauzaCaderii), detaliul refuzului MOTIV_CADERE pentru
	raportul temei; "" cand nu se stie. Nu arunca."""
	try:
		T = _temaExterna()
		return T.cauzaCaderii(pornit) if T is not None else ""
	except Exception:
		return ""


# TEH0212B: tema care lipseste la pornire. Nu se asteapta nimic (a doua parere, regula 1f: alegerea ramane si tema revine
# singura cand fisierul e la locul lui); detaliul refuzului spune ce se vede pe disc, ca raportul urmator sa arate cauza
# (de pilda o legatura fara tinta spre un stick inca nemontat la pornirea rece).
def _legaturaFaraTinta(cale):
	"""Legatura simbolica fara tinta de pe drumul temei (dosarul temei sau skin.xml), sau None."""
	for c in (os.path.dirname(cale), cale):
		if os.path.islink(c) and not os.path.exists(c):
			return c
	return None


def diagnosticLipsa(root, valoare):
	"""Ce se vede pe disc cand skin.xml al temei lipseste (detaliul refuzului, deci si raportul catre echipa): dosarul lipseste
	(si dosarul cu acelasi nume scris altfel, daca e), legatura fara tinta, dosarul fara skin.xml (cateva nume din el).
	Numai nume de fisiere ale temei, scurt. Nu arunca."""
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


def _skinDePornit(valoare, mediu=None, root="/usr/share/enigma2", proba=None, refuz=None, caderi=None, uptime=None):
	"""Ce skin incarca skin.py: (valoarea de incarcat in plus fata de HDSatelit, sau None; refuzul, sau None).
	None, None = numai HDSatelit, fara nimic de spus (skinul imaginii e cel ales sau modul sigur)."""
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
			return None, r
		# TEH0212B: fisierul temei s-a schimbat de la refuz (a aparut, s-a actualizat, FHD in setarile ei): o noua incercare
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
			# UNI0212B: verificaSkin da deja detaliul JRZ0112C (calea, dosarul temei exista/lipseste), deci diagnosticul
			# TEH0212B (dosarul scris altfel, legatura fara tinta, dosarul fara skin.xml) nu mai ajungea in refuz; amandoua.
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
		# fara semnul probei, o oprire la pornire n-ar mai retrage tema: nu se activeaza
		return None, refuza(valoare, MOTIV_SCRIERE, "", refuz, root)
	return valoare, None


def skinDePornit(valoare, mediu=None, root="/usr/share/enigma2", proba=None, refuz=None, caderi=None, uptime=None):
	rezultat = _skinDePornit(valoare, mediu, root, proba, refuz, caderi, uptime)
	if esteImaginii(valoare):
		# Pastram si intoarcerea explicita la tema imaginii fara importul modulului extern.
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
	"""skin.py: incarcarea temei alese a cazut, cu motivul efectiv al erorii."""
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
	"""Interfata a mers PROBA_S secunde cu skinul ales: semnul probei se sterge."""
	_sterge(proba or PROBA)
	T = _temaExterna() if skinPornit() != SKIN_IMAGINE else None
	if T is not None:
		T.probaReusita()


# semnul scris de hds-watchdog inainte de SIGTERM (pid=, parinte=, uptime=, motiv=), acelasi ca HDS_PAZNIC_OPRIRE din
# tools/enigma2.sh.in
PAZNIC_OPRIRE = os.environ.get("HDS_PAZNIC_OPRIRE") or RAM + "/hds-paznic.oprire"


def _opritDePaznic(cale=None, pid=None):
	"""True cand iesirea de acum e ceruta de paznic (semnul lui poarta pid-ul acestui proces)."""
	try:
		with open(cale or PAZNIC_OPRIRE, encoding="utf-8", errors="replace") as f:
			randuri = f.read(4096).split()
	except (IOError, OSError):
		return False
	return ("pid=%d" % (os.getpid() if pid is None else pid)) in randuri


def iesireCeruta(paznic=None):
	"""mytest.py, cand interfata se opreste la cerere: pornirea asta nu se numara impotriva temei externe. TEH0212B: nu si
	cand iesirea e SIGTERM-ul paznicului (bucla principala s-a intors dupa un blocaj): pornirea aceea ramane numarata, ca un
	blocaj repetat in proba sa nu tina receptorul intr-o bucla (paznic: semnul opririi, pentru probe)."""
	if skinPornit() != SKIN_IMAGINE:
		if _opritDePaznic(paznic):
			_jurnal("iesirea e ceruta de paznic: pornirea ramane numarata pentru tema")
			return
		T = _temaExterna()
		if T is not None:
			T.iesireCeruta()


def eroareDinTema(stiva, valoare=None, root=None, info=None):
	"""mytest.py, la fiecare eroare de ecran: True cand stiva trece prin fisierele temei externe pornite (dosarul ei sau
	fisierele pachetului ei: convertoare, randatoare, pluginul ei). Cu tema HD Satelit, False."""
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
	"""mytest.py, la a treia eroare de ecran in 30 de secunde, inainte de repornirea interfetei: cu o tema externa, tema se
	retrage, deci repornirea e una singura si interfata nu intra in bucla. Numai cand macar una dintre erori a trecut prin
	fisierele temei (dinTema, eroareDinTema): un plugin care cade singur (OAWeatherOverview sub Obsidian-FHD, 12.11.2026) nu
	ia omului tema. True daca s-a retras."""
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
	return _t("Tema aleasă (%s) nu a pornit: %s. Interfața a revenit la tema HD Satelit.", traducere) % (nume,
		textMotiv(r.get("motiv"), r.get("detaliu", ""), traducere))


def textStareTema(traducere=None):
	"""Selectorul si pagina web: ce nu merge din tema externa de pe ecran, sau "" (si cu tema HD Satelit)."""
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
	"""Refuzul nespus inca pe televizor (si il marcheaza spus), sau None."""
	cale = refuz or REFUZ
	r = citesteRefuz(cale)
	if not r or r.get("aratat"):
		return None
	r["aratat"] = True
	_scrieJson(cale, r)
	return r


def skinPornit():
	"""Valoarea skinului cu care a pornit interfata acum (skin.py.skinPornit), altfel skinul imaginii."""
	try:
		import skin
		return getattr(skin, "skinPornit", SKIN_IMAGINE) or SKIN_IMAGINE
	except Exception:
		return SKIN_IMAGINE


# ------------------------------------------------------------------ skin_user.xml scris pentru alta tema
# SKU (15.11.2026, asistenta 452351, AX HD51, 0.7.5): unealta de setari a unei teme straine (MERCUS-FHD) scrie
# /etc/enigma2/skin_user.xml cu ecranele si fonturile ei (InfoBar, SecondInfoBar; Regular, Bold... din dosarul temei).
# skin.py citeste fisierul la orice tema, inaintea ei, deci dupa intoarcerea pe HD Satelit barele de informatii ramaneau
# cele ale temei straine. Acum skin.py, dupa ce stie tema care porneste de fapt (skinPornit), intreaba
# skinUserPentruAltaTema: un skin_user.xml care trimite numai in dosarele altei teme (fonturi, poze, cai) nu se aplica peste
# tema pornita. Fisierul ramane pe loc, neatins: la intoarcerea pe tema lui se aplica iar (setarile facute cu unealta temei
# nu se pierd, iar unealta il gaseste unde l-a scris). Un fisier fara nicio cale de tema (adaugirile scrise de mana) se
# aplica la orice tema, ca pana acum. Fisierele pe tema din OE-Alliance (skin_user_<tema>.xml) nu sunt atinse.
RADACINA_TEME = "/usr/share/enigma2/"
_CALE_TEMA = re.compile(r"/usr/share/enigma2/+([^/\s\"'<>,;|]+)/")
_BUCATI = re.compile(r"[\s,;|]+")
_NUME_DOSAR = re.compile(r"^[^\\/:*?\"<>|\s]+$")


def _dosarComun(nume):
	"""dosarele de sub radacina temelor care nu sunt ale unei teme: skin_default (al imaginii) si piconurile (puse de om,
	uneori lipsa sau pe stick)"""
	n = nume.lower()
	return n.startswith("skin_default") or n.startswith("picon") or n.startswith(".")


def dosareTeme(radacina_xml, root=None):
	"""Dosarele de teme spre care trimite un skin deja citit (elementul <skin>), {dosar: de cate ori}: cai absolute sub
	radacina temelor (/usr/share/enigma2/<dosar>/..., de pilda fonturile) si cai relative care incep cu dosarul unei teme
	(<dosar>/okna/bara.png). Se numara dosarul imaginii (HDSatelit) si dosarele cu skin.xml. Un dosar lipsa nu dovedeste o
	tema dezinstalata: poate fi o cale scrisa de mana. skin_default si piconurile nu se numara."""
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
	"""Dosarul temei pentru care e scris skin_user.xml (deja citit), cand e alta decat `tema` (valoarea temei care porneste,
	"MERCUS-FHD/skin.xml"); atunci fisierul nu se aplica. None cand se aplica: fara nicio cale de tema (scris de mana) sau
	cand trimite si in dosarele temei pornite. `radacina_tema` (skin.xml-ul temei pornite, citit) adauga dosarele spre care
	trimite chiar tema: o varianta (X-Black) care isi ia pozele din dosarul temei de baza (X) primeste si fisierul scris in X.
	`proprietar` (TEM, amintireSkinUser): tema straina in a carei sesiune s-a schimbat fisierul ("" = sesiunea temei imaginii,
	None = nu se stie: in ambele cazuri hotaraste continutul, ca pana acum). Conteaza NUMAI cand continutul nu trimite in nicio
	tema instalata: cand trimite, hotaraste continutul (cazul MERCUS-FHD de la asistenta 452351)."""
	if root is None:
		root = radacina()
	gasite = dosareTeme(radacina_user, root)
	dosar = numeDinValoare(tema) or DOSAR_IMAGINE
	instalate = [d for d in gasite if d == DOSAR_IMAGINE or os.path.isfile(os.path.join(root, d, "skin.xml"))]
	if not instalate and proprietar:
		# fara cai spre o tema instalata (unealta care scrie fonturi din /usr/share/fonts): hotaraste tema straina in a carei
		# sesiune s-a schimbat fisierul. Dovada ramane si dupa dezinstalarea temei; o cale lipsa singura nu e dovada.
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


# ------------------------------------------------------------------ amintirea lui skin_user.xml si fisierul pe tema
# TEM (16.11.2026; TODO 15.11 22:25 SKU, completari la TODO 15.11 13:05 FR11, asistenta 452351):
# 1. Semnul de mai sus (caile spre dosarul temei) nu vede unealta unei teme care scrie skin_user.xml fara asemenea cai. Semnul
#    in plus: imaginea tine minte, langa skin_user.xml (hds-skin-user.json), amprenta fisierului si tema care a pornit ultima
#    data. Cand amprenta s-a schimbat in sesiunea unei teme straine, fisierul e al ei. Schimbat sub tema imaginii nu hotaraste
#    nimic (poate fi un fisier al altei teme pus la loc dintr-o copie). O cale spre un dosar lipsa nu dovedeste o tema.
#    Fisierul existent dinainte (fara amintire) ramane la semnul din continut.
#    Se scrie numai cand se schimba fisierul sau tema pornita; orice greseala = nu se stie.
# 2. Fisierul pe tema, ca in imaginile OE-Alliance (skin.py: USER_SKIN_TEMPLATE "skin_user_%s.xml" cu dosarul temei;
#    Tools/Directories.py, SCOPE_GUISKIN): cand exista pentru tema care porneste, se aplica el in locul lui skin_user.xml.
AMINTIRE_SKIN_USER = "hds-skin-user.json"


def caiSkinUserTema(tema):
	"""Unde se cauta fisierul pe tema pornita, in ordinea din imaginile OE-Alliance: [(nume, "config"|"skin")] =
	/etc/enigma2/<dosar>/skin_user_<dosar>.xml, /etc/enigma2/skin_user_<dosar>.xml, /usr/share/enigma2/<dosar>/
	skin_user_<dosar>.xml (nume relativ la /etc/enigma2, respectiv la radacina temelor). [] cand valoarea nu are dosar."""
	dosar = numeDinValoare(tema)
	if not dosar or not _NUME_DOSAR.match(dosar) or dosar in (".", ".."):
		return []
	nume = "skin_user_%s.xml" % dosar
	return [(dosar + "/" + nume, "config"), (nume, "config"), (dosar + "/" + nume, "skin")]


def _semnSkinUser(cale):
	"""md5-ul fisierului, "" cand lipseste; None cand nu se poate citi"""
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
	"""skin.py, la fiecare pornire (nu in modul sigur): a cui e skin_user.xml dupa sesiunea in care s-a schimbat. Intoarce
	dosarul temei straine, "" (schimbat sub tema imaginii; skinUserPentruAltaTema il trateaza ca None) sau None (nu se stie: fisier dinainte de amintire, lipsa,
	greseala). Tine la zi amintirea: amprenta de acum, proprietarul ei si tema care porneste acum (`tema`, skinPornit)."""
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

# Pachetul original este pastrat ca date. Numai instalatorul comun il poate instala.
STOC_TEME_IPK = 'var/lib/hdsatelit/teme-ipk'
MAX_IPK_TEMA = 64 * 1024 * 1024
MAX_DATE_TEMA = 256 * 1024 * 1024


def _caleIpkTema(radacina, relativa, creare=False):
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
				os.mkdir(cale, 0o700)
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


def _citesteManifestIpkTema(date, nume):
	"""Citeste octetii verificati, fara extractall, import sau executie de scripturi."""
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


def _scrieDurabilTema(cale, date):
	import tempfile
	fd, tmp = tempfile.mkstemp(prefix='.tema-', dir=os.path.dirname(cale))
	try:
		with os.fdopen(fd, 'wb') as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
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
				# Byte-ul exista si cand procesul precedent s-a oprit neasteptat.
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
	"""Inaintea instalarii locale: copie originala durabila si inventar SHA, fara executie.

	SHA dat de sursa verificata este obligatoriu; simpla extensie .ipk nu certifica provenienta.
	"""
	date = _citesteIpkTema(cale)
	if not sha256 or _shaTema(date) != sha256:
		raise ValueError(_t('Amprenta pachetului temei nu corespunde copiei verificate.'))
	manifest = _manifestIpkTema(date, nume)
	try:
		vechi, original = _originalTema(nume, radacina)
		if vechi == manifest and original == date:
			return manifest
	except (OSError, ValueError):
		pass
	zavor = _ZavorTema(radacina)
	try:
		stoc = _caleIpkTema(radacina, STOC_TEME_IPK+'/'+manifest['sha256']+'.ipk', True)
		import shutil
		if shutil.disk_usage(os.path.dirname(stoc)).free < len(date)*2 + 1024*1024:
			raise ValueError(_t('Nu este suficient spațiu pentru copia pachetului temei.'))
		_scrieDurabilTema(stoc, date)
		ref = _caleIpkTema(radacina, STOC_TEME_IPK+'/'+nume+'.json', True)
		_scrieDurabilTema(ref, json.dumps(manifest, ensure_ascii=False, sort_keys=True).encode('utf-8'))
		return manifest
	finally:
		zavor.close()


def conservaIpkLocalTema(cale, radacina='/'):
	"""Hook al instalatorului: originalul ales local, verificat structural inainte de scripturi."""
	date = _citesteIpkTema(cale)
	manifest = _manifestIpkTema(date, None)
	return conservaIpkTema(cale, manifest['tema'], radacina, manifest['sha256'])


def _originalTema(nume, radacina):
	# Validam numele inainte sa compunem calea referintei.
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
	if not re.fullmatch('[a-f0-9]{64}', sha):
		raise ValueError(_t('Referința pachetului temei este coruptă.'))
	cale = _caleIpkTema(radacina, STOC_TEME_IPK+'/'+sha+'.ipk')
	date = _citesteIpkTema(cale)
	if _manifestIpkTema(date, nume) != manifest:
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
	if len(gasite) != 1 or any(gasite[0].get(k) != manifest[k] for k in ('package', 'version', 'architecture')) or gasite[0].get('status') != 'install ok installed':
		raise ValueError(_t('Pachetul păstrat nu corespunde versiunii instalate a temei.'))
	cale = _caleIpkTema(radacina, conf.info_dir.lstrip('/')+'/'+manifest['package']+'.list')
	lista = _citesteIpkTema(cale, 8*1024*1024)
	nume = [_numeArhivaTema(r.lstrip('/')) for r in lista.decode('utf-8').splitlines() if r.strip()]
	inventar = manifest['inventar']
	fisiere = {n for n, v in inventar.items() if v['fel'] == 'fisier'}
	permise = set(inventar)
	for n in inventar:
		parti = n.split('/')
		permise.update('/'.join(parti[:i]) for i in range(1, len(parti)))
	if len(nume) != len(set(nume)) or not fisiere.issubset(nume) or not set(nume).issubset(permise | {''}):
		raise ValueError(_t('Inventarul instalat al temei diferă de pachetul păstrat.'))
	return _shaTema(json.dumps(gasite[0], sort_keys=True).encode('utf-8') + b'\0' + lista)


def planRestaurareTema(nume, radacina='/'):
	"""Plan verificabil; nu scrie tema si nu porneste instalatorul."""
	manifest, date = _originalTema(nume, radacina)
	registru = _registruTema(manifest, radacina)
	lipsa = []
	baza = 'usr/share/enigma2/'+nume+'/'
	for n, v in manifest['inventar'].items():
		cale = _caleIpkTema(radacina, n)
		if v['fel'] == 'fisier' and n.startswith(baza) and not os.path.exists(cale):
			lipsa.append(n)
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
	# Rootul standard si radacinile private au acelasi sufix. Nu cercetam alte discuri.
	root = os.path.abspath(root)
	if not nume or not root.replace('\\', '/').endswith('/usr/share/enigma2'):
		return False
	rad = os.path.dirname(os.path.dirname(os.path.dirname(root)))
	try:
		cale = _caleIpkTema(rad, STOC_TEME_IPK+'/'+nume+'.restaurare.json')
		return os.path.lexists(cale)
	except ValueError:
		return True


class RestaurareTema:
	"""Pregatire si verificare pe lucrator; Lucrare si callbackuri pe firul interfetei."""
	def __init__(self, plan, radacina, gata, instalator, pe_fir):
		self.plan, self.radacina, self.gata = plan, radacina, gata
		self.instalator, self.pe_fir = instalator, pe_fir
		self.lucrare = None
		self.zavor = self.tmp = self.manifest = self.semn = None
		self.hdsTemaRestaurata = False
		self.mesaj = ''
		self.terminata = False
		self.faza = 'pregatire'
		self.pe_fir(self._pregateste, self._pregatit)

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
			if self.instalator is None:
				from Components import HdsExtensiiLucru
				self.instalator = HdsExtensiiLucru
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
		# Niciun alt opkg pornit intre pregatire si predarea pe firul interfetei.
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
	"""Confirmarea explicita este obligatorie; nu schimba alegerea sau tema in uz."""
	if confirmat is not True:
		return None
	# Fotografia confirmata nu poate fi schimbata de apelant cat lucreaza firul.
	from copy import deepcopy
	return RestaurareTema(deepcopy(plan), radacina, gata, instalator, pe_fir or _peFirTema)
