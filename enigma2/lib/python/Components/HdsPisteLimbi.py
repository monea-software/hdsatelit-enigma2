# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPisteLimbi - audio track and subtitle chosen automatically by language, with preferences, and what the user
# chooses manually on a channel is remembered for that channel.
#
# What it must do: subtitle to start automatically in the receiver's language,
# and if no subtitle exists in that language, start nothing; audio to start in the receiver's language,
# otherwise in English, otherwise the channel's default track; and a menu with 3 preferences for audio
# and subtitle, so the user can choose another order, including "never subtitles". 22:50
# time: what the user chooses manually on a channel NEVER CHANGES AGAIN, it is remembered on the
# channel, even after reboot.
#
# ORDER, at each channel startup (and when playing a recording of that channel):
#   audio: 1. manual choice remembered on the channel (recognized by language and type, not
#                  by PID, which can change); if that track no longer exists, move on
#               2. Preferences 1, 2, 3 (default: receiver language, English, channel default track).
#               3. Channel default track: nothing changed, kernel start remains;
#   subtitles: 1. manual choice remembered on channel: specific subtitle or "no subtitle".
#               2. "Never subtitles" (from settings): nothing.
#               3. Preferences 1, 2, 3 (factory, from 0.7.5: nothing; with "Receiver language" chosen: it, then nothing).
#               4. nothing
#   Manual choice takes precedence even over "never": the user started it manually on that channel.
#
# WITH SUBTITLE TRANSLATION ON (Components/HdsTraducereSubtitrari.py), the subtitle
# is chosen for each channel like this (alegeSubtitrareTradusa), after 1 (memory) and 2 ("never"),
# which remain stronger: a. a subtitle in
#               the translation language (without translation); b. otherwise,
#               with "Auto-translate from any available subtitle" = Yes (factory default): teletext (or file text) in another
#                  language, translated; no OCR; c. otherwise, still
#               with Yes: a DVB subtitle in another language, read with OCR and translated, only if the receiver has its
#                  language OCR model (Components/HdsOcrSubtitrari.poateCiti) and OCR is on; a DVB track without a known language
#                  is not taken (the model would be guessed); d.
#               otherwise 1, 2, 3 preferences, as without translation (on No, after a. these come directly).
#   a., b., and c. start a subtitle ONLY when the current audio is not already in the translation language (limbaSunetului:
#   language of the started audio track; without language, guessed by channel as with subtitles; in the original version or
#   without any source it is unknown, and then a., b., c. work as before). On a channel in the user's language, no subtitle
#   starts automatically for translation; memory, the never setting, and preferences remain. Nor on a channel where the user
#   turned off translation (traducerePeCanal).
#   Between multiple languages at b. and c.: languages from preferences (in their order), then English, then others, then those
#   without a known language; for the same language, the usual subtitle before the one for the hearing impaired. On
#   the same channel, a DVB subtitle set at c. changes only once to teletext (b.) or the translation language (a.) when these
#   appear later in the list (teletext pages found on the fly); any other started choice remains.
#
# MANUAL CHOICE FOUND LATER (0.6.2, with translation on or off): a teletext page without a language (found on the fly, not
# in PMT, e.g., TXT 777 on ZDF HD) is missing from the channel's first list, so at channel startup another subtitle is
# set (preferences or translation). When the remembered page appears in the list, the automatically set subtitle changes only
# once to it, so that after a reboot the user's choice returns automatically. A subtitle chosen by the user in the
# meantime (other than the one set automatically) does not change. From 0.6.3 and after zap and after waking from standby:
# the kernel gives no event when it finds the page, so the list is re-read for a few minutes (_trackLatePage).
#
# WHY "CHANNEL DEFAULT TRACK" MEANS "CHANGE NOTHING": selectTrack() from the kernel restarts the audio
# decoder (an interruption is heard) and writes the PID to lamedb (in the track format entry). The track started by the
# kernel already takes into account config.av.defaultac3 and what was chosen last time (lib/dvb/pmt.cpp
# r. 616-648). That is why selectTrack is called only when the desired track is DIFFERENT from the one
# running, and among multiple tracks in the same language, the one already running wins.
#
# LANGUAGE OF A TRACK: getTrackInfo(i).getLanguage() gives the ISO 639 code from the PMT ("deu", "rum", "deu/eng"
# for dual mono), BUT if the EIT has the component text, it gives that text ("Deutsch", "Originalton",
# "Audiodeskription") - lib/service/servicedvb.cpp r. 1824-1836. So both codes are recognized (with B/T
# variants: ron/rum/ro, deu/ger/de, fra/fre/fr), and language names (in English, in their own language, and how
# German TV writes them). The link between codes comes from Tools/ISO639.py, not from a manually written
# table here. Tracks with audio description (for the visually impaired) are not chosen automatically.
#
# SUBTITLES FOR HEARING IMPAIRED: the kernel does not tell Python about them yet (DVB 0x20-0x23 remains
# in the structure from pmt.h, teletext 0x05 is lost when reading PMT). The choice function knows about them (a
# 6rd field in the tuple from getSubtitleList, if the kernel provides it) and puts them after the usual ones in
# the same language. The change from the kernel is not done yet.
#
# WHAT IS REMEMBERED: /etc/enigma2/hdsatelit/piste-alese.json, written atomically (.new + fsync + os.replace),
# forever: limits (MAX_CANALE channels, MAX_OCTETI bytes) are above everything an antenna can catch and remain only
# as a safeguard; a corrupted or too large file is ignored (starts from zero, without crashing anything). Alongside,
# piste-parti.json: the audio part (left/right) set automatically for a dual mono track, or the sign that the
# user changed it (see "dual mono" below). A channel's key: SID, TSID, ONID, and the namespace
# from the reference (not the service type, which differs between lists); for network streams, the address
# (at the local T2 relay, the address and SID: an address provides a PLP there with multiple programs); for recordings, the source channel from .meta, so the choice made on the channel also
# works for its recordings.
#
# THE TOP OF THE FILE IS CLEAN (does not request enigma): the choice is tested on PC with dummy track lists
# (tests/test_piste_limbi.py). Everything that touches the service stays in the functions at the end,
# with late imports; they are also the API for other screens.

from __future__ import absolute_import

import json
import threading
from collections import deque
from copy import deepcopy
import os
import re
import time
import unicodedata

try:
	from Tools.ISO639 import LanguageCodes
except Exception:  # Without table (doesn't happen on receiver): at least receiver languages.
	LanguageCodes = {}

# ------------------------------------------------------------------ places and limits
CALE_ALEGERI = "/etc/enigma2/hdsatelit/piste-alese.json"
CALE_PARTI = "/etc/enigma2/hdsatelit/piste-parti.json"
# "Forever" (before 500 channels and 256 KB, and the old
# ones left): 20000 channels, more than the satellites an antenna can catch have in total. A remembered choice
# has ~150-250 bytes (the largest, sound and subtitle with long texts, ~240; the test measures it), so in 8
# MB all fit and the byte limit does not cut before the channel limit. Limits remain only as a safeguard
# for a corrupted or bloated file. The file is read again only when its size or time changes; at a few
# hundred channels it has under 100 KB.
MAX_CANALE = 20000
MAX_OCTETI = 8 * 1024 * 1024
MAX_TEXT = 40          # Remembered language text (code or name from EIT).
MAX_CHEIE = 200        # Channel key (stream address can be long).
MAX_PISTE = 32         # Multiple tracks are not read (normal PMT has 1-8).
MAX_SUBTITRARI = 200   # RBX2212A: a film from a streaming service has over 30 inside; the file next to it is the last one of the list

# Special values from preferences.
PREF_RECEPTOR = "receptor"
PREF_CANAL = "canal"   # Audio only: channel default track.
PREF_NIMIC = "nimic"   # Subtitles only: unused space.
VORBIRE = "vorbire"
# SPS2112A: speech chosen over a station subtitle that was giving text: the speech alone (VORBIRE = speech asked for on the
# channel, with the subtitle of the station read first when it has one)
VORBIRE_NUMAI = "vorbire-numai"
VORBIRI = (VORBIRE, VORBIRE_NUMAI)
OPRIT = "oprit"        # Remembered manual choice: no subtitle on this channel.

PREF_AUDIO_IMPLICITE = (PREF_RECEPTOR, "eng", PREF_CANAL)
PREF_SUBTITRARE_IMPLICITE = (PREF_RECEPTOR, PREF_NIMIC, PREF_NIMIC)
# Factory settings (0.7.5; Eduard 13.11.2026 22:42: like other images, where no subtitle is auto-selected; darog69,
# forum 479 #2242, and kegnkiwi): subtitles DO NOT start automatically. User starts them once per channel (SUBT key or
# menu) and choice is remembered; those wanting auto-start choose languages in subtitle settings.
# PREF_SUBTITRARE_IMPLICITE remains the order of selection functions (tests), and those setting "Receiver language" as
# first choice have previous behavior.
PREF_SUBTITRARE_SETARI = (PREF_NIMIC, PREF_NIMIC, PREF_NIMIC)

# reasons for the choice with translation on (alegeSubtitrareTradusa)
MOTIV_TRADUCERE_TINTA = "traducere-tinta"          # Subtitle in translation language.
MOTIV_TRADUCERE_TEXT = "traducere-teletext"        # Teletext (or file) in another language, translated.
MOTIV_TRADUCERE_DVB = "traducere-dvb"              # DVB in another language, read via OCR and translated.


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: language names translated at use."""
	return text


# Menu languages: receiver languages (Components/Language.py) plus Bulgarian (neighbors, satellite channels);
# names are msgids from Language.py, already translated in po.
LIMBI_MENIU = (
	("ron", N_("Romanian")), ("eng", N_("English")), ("deu", N_("German")), ("fra", N_("French")),
	("ita", N_("Italian")), ("spa", N_("Spanish")), ("por", N_("Portuguese")), ("hun", N_("Hungarian")),
	("bul", N_("Bulgarian")), ("srp", N_("Serbian")), ("hrv", N_("Croatian")), ("slv", N_("Slovenian")),
	("slk", N_("Slovakian")), ("ces", N_("Czech")), ("pol", N_("Polish")), ("rus", N_("Russian")),
	("ukr", N_("Ukrainian")), ("tur", N_("Turkish")), ("ell", N_("Greek")), ("nld", N_("Dutch")),
	("swe", N_("Swedish")), ("nor", N_("Norwegian")), ("dan", N_("Danish")), ("fin", N_("Finnish")),
	("ara", N_("Arabic")), ("cat", N_("Catalan")), ("est", N_("Estonian")), ("lit", N_("Lithuanian")),
	("lav", N_("Latvian")), ("isl", N_("Icelandic")), ("fry", N_("Frisian")),
)

# today's languages that are not in LIMBI_MENIU, have channels on satellites in Europe (or in their diaspora) and in
# Tools/ISO639.py have an untranslated or old name ("Gallegan", "Letzeburgesch", "Kirghiz", "Oriya", "Romany"): their current
# names, translated in po (numeLimba); the other living language codes remain with the names from Tools/ISO639.py
LIMBI_ALTE = (
	("kaz", N_("Kazakh")), ("tuk", N_("Turkmen")), ("uzb", N_("Uzbek")), ("kir", N_("Kyrgyz")), ("tgk", N_("Tajik")),
	("aze", N_("Azerbaijani")), ("tat", N_("Tatar")), ("bak", N_("Bashkir")), ("che", N_("Chechen")),
	("kat", N_("Georgian")), ("hye", N_("Armenian")), ("ben", N_("Bengali")), ("urd", N_("Urdu")),
	("pan", N_("Punjabi")), ("guj", N_("Gujarati")), ("tam", N_("Tamil")), ("tel", N_("Telugu")),
	("mal", N_("Malayalam")), ("ori", N_("Odia")), ("sin", N_("Sinhala")), ("nep", N_("Nepali")), ("pus", N_("Pashto")),
	("amh", N_("Amharic")), ("tir", N_("Tigrinya")), ("som", N_("Somali")), ("swa", N_("Swahili")), ("hau", N_("Hausa")),
	("afr", N_("Afrikaans")), ("ber", N_("Berber")), ("kab", N_("Kabyle")), ("syr", N_("Syriac")),
	("glg", N_("Galician")), ("ltz", N_("Luxembourgish")), ("gla", N_("Scottish Gaelic")), ("rom", N_("Romani")),
	("yid", N_("Yiddish")), ("msa", N_("Malay")), ("tgl", N_("Tagalog")), ("mon", N_("Mongolian")), ("lat", N_("Latin")),
)
_NUME_ALTE = dict(LIMBI_ALTE)

# ISO 639-2 codes that aren't today's channel languages: extinct languages, invented ones, jargons, and language
# groups ("... (Other)", "... languages"). On satellites they appear only by mistake: Greek subtitles labeled
# grc, teletext subtitle page with non, audio of some Chinese channels with chn, test services with vol, ina,
# inc. Not in search filters ("Audio language" and "Subtitle" rows); channel tracks show them further. Liturgical
# languages remain (Latin, Slavonic, Coptic, Sanskrit, Pali), used today in broadcasts.
LIMBI_FARA_FILTRU = frozenset((
	# Extinct or old.
	"akk", "ang", "ave", "chg", "dum", "egy", "elx", "enm", "frm", "fro", "gmh", "goh", "got", "grc", "hit", "kaw",
	"kho", "mga", "non", "ota", "pal", "peo", "pro", "sga", "sog", "sux", "uga",
	# Invented and jargons.
	"afh", "art", "chn", "ile", "ina", "vol",
	# language groups
	"afa", "alg", "apa", "ath", "aus", "bai", "bat", "bnt", "cai", "cau", "cel", "cmc", "cpe", "cpf", "cpp", "crp", "cus",
	"dra", "fiu", "gem", "inc", "ine", "ira", "iro", "khi", "map", "mkh", "mno", "mun", "myn", "nai", "nic", "nub", "oto",
	"paa", "phi", "pra", "roa", "sai", "sal", "sem", "sio", "sit", "sla", "smi", "ssa", "tai", "tut", "wak", "ypk",
))


def limbaInFiltre(cod):
	"""Does the canonical code enter the search filters by language? Not for LIMBI_FARA_FILTRU and not for codes that do
	not mean a language (_NO_LANGUAGE: undetermined, multiple, no speech)."""
	return bool(cod) and cod not in LIMBI_FARA_FILTRU and cod not in _FARA_LIMBA

# ------------------------------------------------------------------ language table

# ISO 639-2/B codes (bibliographic); canonical form is /T code, as used by ISO 639-3.
_COD_B = frozenset(("alb", "arm", "baq", "bur", "chi", "cze", "dut", "fre", "geo", "ger", "gre", "ice",
	"mac", "mao", "may", "per", "rum", "scc", "scr", "slo", "tib", "wel"))
# Old codes or variants meaning the same language for the user.
_ALIAS = {"mol": "ron", "mo": "ron", "nob": "nor", "nno": "nor", "nb": "nor", "nn": "nor",
	"iw": "heb", "ji": "yid", "in": "ind"}
# no language: undetermined, multiple, no speech, "original" (qaa-qtz are locale codes, usually "original
# version" or "audio description", without a specific language)
_FARA_LIMBA = frozenset(("", "und", "unk", "mis", "mul", "zxx", "xxx", "---", "orig", "original",
	"originalton", "ov", "vo", "vos", "omu", "nar"))
_LOCAL = re.compile(r"^q[a-t][a-z]$")

# language names as they appear in EIT or files: in their native language, in Romanian, in German
# (ARD/ZDF/ORF), in French and Italian; no diacritics, lowercase
_NUME_LOCALE = {
	"ron": ("romana", "romaneste", "rumanisch", "roumain", "rumeno", "rumano", "roman", "moldoveneasca"),
	"eng": ("english", "engleza", "englisch", "anglais", "inglese", "ingles", "angol", "angielski", "anglicky"),
	"deu": ("deutsch", "germana", "allemand", "tedesco", "aleman", "nemet", "niemiecki", "nemecky"),
	"fra": ("francais", "franceza", "franzosisch", "francese", "frances", "francia", "francuski"),
	"ita": ("italiano", "italiana", "italienisch", "italien", "olasz", "wloski"),
	"spa": ("espanol", "spaniola", "spanisch", "espagnol", "spagnolo", "castellano", "spanyol"),
	"por": ("portugues", "portugheza", "portugiesisch", "portugais", "portoghese"),
	"hun": ("magyar", "maghiara", "ungarisch", "hongrois", "ungherese"),
	"bul": ("bulgarski", "bulgara", "bulgarisch", "bulgare", "български"),
	"srp": ("srpski", "sarba", "serbisch", "serbe", "српски"),
	"hrv": ("hrvatski", "croata", "kroatisch", "croate"),
	"slv": ("slovenscina", "slovena", "slowenisch", "slovene"),
	"slk": ("slovencina", "slovaca", "slowakisch", "slovaque"),
	"ces": ("cestina", "ceha", "tschechisch", "tcheque"),
	"pol": ("polski", "poloneza", "polnisch", "polonais"),
	"rus": ("russkij", "rusa", "russisch", "russe", "russo", "ruso", "русский"),
	"ukr": ("ukrainska", "ucraineana", "ukrainisch", "ukrainien", "українська"),
	"tur": ("turkce", "turca", "turkisch", "turc", "turco"),
	"ell": ("ellinika", "greaca", "griechisch", "grec", "greco", "greek", "ελληνικα"),
	"nld": ("nederlands", "olandeza", "niederlandisch", "hollandisch", "neerlandais", "flamand", "vlaams"),
	"swe": ("svenska", "suedeza", "schwedisch", "suedois"),
	"nor": ("norsk", "norvegiana", "norwegisch", "norvegien"),
	"dan": ("dansk", "daneza", "danisch", "danois"),
	"fin": ("suomi", "finlandeza", "finnisch", "finnois"),
	"ara": ("arabisch", "araba", "arabe", "العربية"),
	"cat": ("catala", "catalana", "katalanisch"),
	"est": ("eesti", "estona", "estnisch"),
	"lit": ("lietuviu", "lituaniana", "litauisch"),
	"lav": ("latviesu", "letona", "lettisch"),
	"isl": ("islenska", "islandeza", "islandisch"),
	"fry": ("frysk", "frizona", "friesisch"),
}

# audio description for the visually impaired: recognized by text (EIT) or by keyword
_DESCRIERE_AUDIO = ("audiodeskription", "audio description", "audiodescription", "audio-description",
	"audiodescriere", "descriere audio", "audiodescripcion", "audiodescrizione", "horfilm", "hoerfilm",
	"audio desc")
_DESCRIERE_CUVINTE = frozenset(("ad", "qad", "blind", "blinde"))
# "ohne Audiodeskription", "without audio description": track states there is NO audio description
_FARA_DESCRIERE = re.compile(r"\b(?:ohne|without|sans|fara|no|non|senza|sin|bez)\s+(?:%s)" % "|".join(
	re.escape(s) for s in _DESCRIERE_AUDIO))


def _faraDiacritice(text):
	"""Lowercase, no diacritics (ș, ț, ä, é become s, t, a, e); Cyrillic and Greek remain."""
	if text.isascii():
		return text.lower().strip()
	t = unicodedata.normalize("NFKD", text)
	t = u"".join(c for c in t if not unicodedata.combining(c))
	return t.lower().strip()


def _text(valoare):
	"""Any value from the kernel (str, bytes, None) -> text."""
	if valoare is None:
		return u""
	if isinstance(valoare, bytes):
		try:
			return valoare.decode("utf-8")
		except UnicodeDecodeError:
			return valoare.decode("latin-1")
	return u"%s" % (valoare,)


def _construiesteTabele():
	coduri = {}
	nume = {}
	grupuri = {}
	for cod, valoare in LanguageCodes.items():
		try:
			englez = valoare[0]
		except Exception:
			continue
		grupuri.setdefault(englez, []).append(cod.lower())
	for englez, lista in grupuri.items():
		trei = sorted(c for c in lista if len(c) == 3 and c not in _COD_B)
		canonic = trei[0] if trei else sorted(lista, key=lambda c: (-len(c), c))[0]
		for cod in lista:
			coduri[cod] = canonic
		cheie = _faraDiacritice(englez)
		nume.setdefault(cheie, canonic)
		scurt = cheie.split(",")[0].split("(")[0].strip()   # „greek, modern (1453-)" -> „greek"
		if scurt:
			nume.setdefault(scurt, canonic)
	for vechi, nou in _ALIAS.items():
		coduri[vechi] = coduri.get(nou, nou)
	for canonic, lista in _NUME_LOCALE.items():
		coduri.setdefault(canonic, canonic)
		for n in lista:
			nume[_faraDiacritice(n)] = canonic
	# "norwegian bokmal/nynorsk" from the table have a different tuple: for the user, they are Norwegian
	for n in ("norwegian bokmal", "norwegian nynorsk", "norwegian"):
		nume[n] = "nor"
	# among words in a long text ("Deutsch Mehrkanal") search only for languages in the menu, in English
	# and local form: the ISO table also has short names that are common words ("Ga", "Tiv")
	cuvinte = {}
	for canonic, englez in LIMBI_MENIU:
		cuvinte[_faraDiacritice(englez)] = canonic
	for canonic, lista in _NUME_LOCALE.items():
		for n in lista:
			cuvinte[_faraDiacritice(n)] = canonic
	return coduri, nume, cuvinte


_CODURI, _NUME, _NUME_CUVANT = _construiesteTabele()
_CUVANT = re.compile(r"\w+", re.UNICODE)
_DESPARTIRE = re.compile(r"[/,;+&|]")


def _cod(parte):
	"""A piece of text that is actually a code (2-3 letters) -> canonical code, or None."""
	if parte in _FARA_LIMBA or _LOCAL.match(parte):
		return None
	if 2 <= len(parte) <= 3 and parte.isalpha():
		return _CODURI.get(parte)
	return None


def limbiDinText(text):
	"""Language text of a track ("rum", "deu/eng", "Deutsch", "Română", "und", "Originalton") ->
	list of canonical ISO 639-2/T codes, no duplicates, in the order from the text. [] = language unknown."""
	t = _faraDiacritice(_text(text))
	if not t:
		return []
	rezultat = []
	for parte in _DESPARTIRE.split(t):
		parte = parte.strip()
		if not parte or parte in _FARA_LIMBA:
			continue
		c = _cod(parte)
		if c is None:
			c = _NUME.get(parte)
		if c is not None:
			if c not in rezultat:
				rezultat.append(c)
			continue
		# "Deutsch Mehrkanal", "Original English": search for names among words (not codes: "ton"
		# from "Originalton" would be Tongan)
		for cuvant in _CUVANT.findall(parte):
			c = _NUME_CUVANT.get(cuvant)
			if c is not None and c not in rezultat:
				rezultat.append(c)
	return rezultat


def limbaCanonica(text):
	"""A language code or name -> canonical code (ron, deu, fra, ...), or None."""
	l = limbiDinText(text)
	return l[0] if l else None


def esteDescriereAudio(text):
	t = _FARA_DESCRIERE.sub(u" ", _faraDiacritice(_text(text)))
	if not t.strip():
		return False
	for semn in _DESCRIERE_AUDIO:
		if semn in t:
			return True
	return any(c in _DESCRIERE_CUVINTE for c in _CUVANT.findall(t))


def _scurt(text):
	return _text(text).strip()[:MAX_TEXT]


# ------------------------------------------------------------------ tracks, in common form

def pistaAudio(index, limba, descriere=u"", pid=None):
	"""An audio track in the format understood by the selection:
	{"index", "pid", "type" (codec: MPEG, AC3, AAC, ...), "text" (raw language), "languages" (canonical codes),
	"description" (True = audio description for the visually impaired)}."""
	try:
		pid = int(pid) if pid is not None else None
	except (TypeError, ValueError):
		pid = None
	return {
		"index": int(index),
		"pid": pid,
		"fel": _text(descriere).strip().upper()[:16],
		"text": _scurt(limba),
		"limbi": limbiDinText(limba)[:4],
		"descriere": esteDescriereAudio(limba),
	}


FEL_SUBTITRARE = {0: "dvb", 1: "ttx", 2: "fisier"}
_ORDINE_FEL = {"dvb": 0, "fisier": 1, "ttx": 2}


def subtitrareDinTuplu(tuplu, index=0, doar_tuplu=False):
	"""A tuple from getSubtitleList() -> common format, or None if the tuple is invalid.
	DVB: (0, pid, composition page, auxiliary page, language); teletext: (1, pid, page, magazine, language);
	file: (2, index, type, 0, language). A 6th field (if provided by the kernel): 1 = for the hearing impaired, 2 = forced
	(only the lines in another language). doar_tuplu preserves validation without building display fields."""
	if not isinstance(tuplu, (list, tuple)) or len(tuplu) < 4:
		return None
	try:
		tip, pid, a, b = int(tuplu[0]), int(tuplu[1]), int(tuplu[2]), int(tuplu[3])
	except (TypeError, ValueError):
		return None
	if doar_tuplu:
		return {"tuplu": tuple(tuplu)}
	limba = tuplu[4] if len(tuplu) > 4 else u""
	pagina = ("%x%02x" % ((b & 7) or 8, a & 0xFF)) if tip == 1 else None
	return {
		"index": int(index),
		"fel": FEL_SUBTITRARE.get(tip, "alt"),
		"pid": pid,
		"pagina": pagina,
		"text": _scurt(limba),
		"limbi": limbiDinText(limba)[:4],
		"surzi": bool(len(tuplu) > 5 and tuplu[5] and tuplu[5] != 2),
		"forced": bool(len(tuplu) > 5 and tuplu[5] == 2),
		"tuplu": tuple(tuplu),
	}


def aceeasiSubtitrare(a, b):
	"""Do two subtitle tuples show the same subtitle? (first 4 fields; getCachedSubtitle gives
	4, getSubtitleList 5 or more)"""
	try:
		return bool(a) and bool(b) and len(a) >= 4 and len(b) >= 4 and tuple(a[:4]) == tuple(b[:4])
	except TypeError:
		return False


# ------------------------------------------------------------------ choice (clean)

def _limbaPreferinta(pref, limbaReceptor):
	if pref == PREF_RECEPTOR:
		return limbaCanonica(limbaReceptor)
	if pref in (None, u"", PREF_CANAL, PREF_NIMIC):
		return None
	return limbaCanonica(pref)


def _acelasiSet(a, b):
	return set(a or ()) == set(b or ())


def potrivesteAudio(piste, memorat):
	"""Track remembered, found among current tracks by language and type; None if it no longer exists."""
	if not isinstance(memorat, dict) or not piste:
		return None
	limbi = memorat.get("limbi") or []
	fel = memorat.get("fel") or u""
	pid = memorat.get("pid")
	desc = bool(memorat.get("descriere"))
	text = _faraDiacritice(_text(memorat.get("text")))
	if limbi:
		acelasi = [p for p in piste if p["limbi"] and _acelasiSet(p["limbi"], limbi) and p["descriere"] == desc]
		trepte = (
			[p for p in acelasi if p["fel"] == fel and p["pid"] == pid],
			[p for p in acelasi if p["fel"] == fel],
			acelasi,
		)
	else:
		fara = [p for p in piste if not p["limbi"]]
		trepte = (
			[p for p in fara if text and _faraDiacritice(p["text"]) == text and p["fel"] == fel and p["pid"] == pid],
			[p for p in fara if text and _faraDiacritice(p["text"]) == text and p["fel"] == fel],
			[p for p in fara if p["fel"] == fel and pid is not None and p["pid"] == pid],
			[p for p in fara if text and _faraDiacritice(p["text"]) == text],
		)
	for treapta in trepte:
		if treapta:
			return treapta[0]
	return None


def potrivesteSubtitrare(subtitrari, memorat):
	"""Subtitle remembered, found by language and type (and page/PID when there are multiple)."""
	if not isinstance(memorat, dict) or not subtitrari:
		return None
	limbi = memorat.get("limbi") or []
	fel = memorat.get("fel")
	pid = memorat.get("pid")
	pagina = memorat.get("pagina")
	surzi = bool(memorat.get("surzi"))

	def acelasiLoc(s):
		return (s["pagina"] == pagina) if s["fel"] == "ttx" else (s["pid"] == pid)

	if limbi:
		acelasi = [s for s in subtitrari if s["limbi"] and _acelasiSet(s["limbi"], limbi)]
		trepte = (
			[s for s in acelasi if s["fel"] == fel and s["surzi"] == surzi and acelasiLoc(s)],
			[s for s in acelasi if s["fel"] == fel and s["surzi"] == surzi],
			[s for s in acelasi if s["fel"] == fel],
			[s for s in acelasi if s["surzi"] == surzi],
			acelasi,
		)
	else:
		# no language (teletext pages found on the fly): only same type and same page/PID
		trepte = ([s for s in subtitrari if not s["limbi"] and s["fel"] == fel and acelasiLoc(s)],)
	for treapta in trepte:
		if treapta:
			return treapta[0]
	return None


def _celMaiBunAudio(candidati, limba, curenta, preferaAC3):
	def cheie(p):
		return (
			0 if p["limbi"] and p["limbi"][0] == limba else 1,   # "eng" before "deu/eng"
			0 if p["index"] == curenta else 1,                   # the one already running: without interruption
			1 if (preferaAC3 and p["fel"] == "MPEG") else 0,     # config.av.defaultac3
			p["index"],
		)
	return sorted(candidati, key=cheie)[0]


def alegePistaAudio(piste, preferinte=PREF_AUDIO_IMPLICITE, limbaReceptor="ro", curenta=None,
		memorat=None, preferaAC3=False):
	"""-> (index of track to start, reason). Index None = keep track started by kernel (default
	channel track). Reasons: remembered, preference-1/2/3, channel, no-tracks."""
	if not piste:
		return (None, "fara-piste")
	if memorat:
		p = potrivesteAudio(piste, memorat)
		if p is not None:
			return (p["index"], "memorat")
	for nr, pref in enumerate(tuple(preferinte or ())[:3]):
		if pref == PREF_CANAL:
			return (None, "canal")
		limba = _limbaPreferinta(pref, limbaReceptor)
		if not limba:
			continue
		candidati = [p for p in piste if limba in p["limbi"] and not p["descriere"]]
		if candidati:
			return (_celMaiBunAudio(candidati, limba, curenta, preferaAC3)["index"], "preferinta-%d" % (nr + 1))
	return (None, "canal")


# ------------------------------------------------------------------ dual mono: audio part (clean) A track
# with two languages on a single audio stream ("deu/eng", dual mono) chosen by language
# was heard with both languages. lib/dvb/pmt.cpp joins with "/" the languages from the ISO 639 descriptor of the stream,
# in their order: the first is on the left channel, the second on the right (EN 300 468, dual mono). The part is
# set via iAudioChannelSelection (0 left, 1 stereo, 2 right), as in the audio screen.
#
# The kernel remembers the part on the channel, in lamedb (cACHANNEL, lib/service/servicedvb.cpp selectChannel), and puts it
# back at each channel startup (updateDecoder), and after reboot. That is why what the automatic choice sets is also remembered
# here, in piste-parti.json, not only while enigma2 is running: when the channel switches to a normal track, the part set by
# us is removed (stereo), otherwise the normal track would be heard only on one side. The part changed by the user (from the
# audio screen, from the second bar, from the web) is no longer touched on that channel (PARTE_DE_MANA), until "Forget";
# after "Forget" (PARTE_UITATA), the automatic choice starts over, from the part that is running.
CANAL_STANGA, CANAL_STEREO, CANAL_DREAPTA = 0, 1, 2
PARTE_DE_MANA = -1
PARTE_UITATA = -2
_PARTI_TINUTE = (CANAL_STANGA, CANAL_DREAPTA, PARTE_DE_MANA, PARTE_UITATA)
_NUME_PARTE = {CANAL_STANGA: "stanga", CANAL_STEREO: "stereo", CANAL_DREAPTA: "dreapta"}


def _partiDualMono(text):
	""""deu/eng" -> ["deu", "eng"] (canonical code or None on each side); None if track is not dual mono."""
	parti = [p.strip() for p in _text(text).split(u"/")]
	if len(parti) != 2 or not all(parti):
		return None
	return [limbaCanonica(p) for p in parti]


def canalDualMono(pista, limba):
	"""Dual mono track and desired language -> CANAL_STANGA or CANAL_DREAPTA; None for any other track, for
	audio description and when the language is on both parts or neither."""
	if not pista or not limba or pista.get("descriere"):
		return None
	parti = _partiDualMono(pista.get("text"))
	if not parti or parti[0] == parti[1]:
		return None
	if parti[0] == limba:
		return CANAL_STANGA
	if parti[1] == limba:
		return CANAL_DREAPTA
	return None


def canalPentruAlegere(piste, index, motiv, preferinte=PREF_AUDIO_IMPLICITE, limbaReceptor="ro", curenta=None):
	"""After track choice (alegePistaAudio): desired audio part. CANAL_STANGA or CANAL_DREAPTA for a dual mono track
	chosen by language; CANAL_STEREO for a regular track and for dual mono without a suitable language (only a part set
	by automatic choice is removed, see decideParte); None = do not touch (manually chosen dual mono: the user chooses
	the part in the sound screen)."""
	if motiv == "fara-piste" or not piste:
		return None
	i = index if index is not None else curenta
	pista = None
	for p in piste:
		if p["index"] == i:
			pista = p
			break
	if pista is None:
		return None
	if _partiDualMono(pista.get("text")) is None:
		return CANAL_STEREO
	if motiv == "memorat":
		return None
	limba = None
	if motiv and motiv.startswith("preferinta-"):
		try:
			limba = _limbaPreferinta(tuple(preferinte or ())[int(motiv.split("-")[1]) - 1], limbaReceptor)
		except (ValueError, IndexError):
			limba = None
	parte = canalDualMono(pista, limba)
	return CANAL_STEREO if parte is None else parte


def decideParte(dorit, acum, pus, pusInSesiune=False):
	"""Audio part to set now and what is remembered on the channel
	(clean). desired: from canalPentruAlegere; now: running part (None = service does not have); set: what the
	channel remembers (CANAL_STANGA/CANAL_DREAPTA = set by automatic choice, PARTE_DE_MANA, PARTE_UITATA or None);
	pusInSesiune: automatic choice set it since enigma2 runs (then the kernel had no way to lose
	it). -> (part to set now or None, what is remembered from now: a part, PARTE_DE_MANA, PARTE_UITATA or None)"""
	if dorit is None or acum is None or pus == PARTE_DE_MANA:
		return (None, pus)
	laterala = dorit in (CANAL_STANGA, CANAL_DREAPTA)
	if pus == PARTE_UITATA:
		return (dorit if acum != dorit else None, dorit if laterala else None)
	if pus in (CANAL_STANGA, CANAL_DREAPTA) and acum != pus:
		if acum != CANAL_STEREO or pusInSesiune:
			return (None, PARTE_DE_MANA)          # changed by user after automatic selection set it
		pus = None                                 # kernel lost it (stopped without saving lamedb): start from scratch
	if pus is None:
		if laterala and acum == CANAL_STEREO:
			return (dorit, dorit)
		return (None, None)                        # stereo, or a part set by someone else: do not touch
	if dorit != pus:                               # our part is still running: other part, or stereo
		return (dorit, dorit if laterala else None)
	return (None, pus)


def alegeSubtitrare(subtitrari, preferinte=PREF_SUBTITRARE_IMPLICITE, limbaReceptor="ro", niciodata=False,
		memorat=None):
	"""-> (subtitle to start in common format, or None for no subtitle; reason).
	Reasons: remembered, remembered-off, never, preference-1/2/3, no-match."""
	if memorat == VORBIRE:
		return (None, "vorbire")
	if memorat == OPRIT:
		return (None, "memorat-oprit")
	if memorat and subtitrari:
		s = potrivesteSubtitrare(subtitrari, memorat)
		if s is not None:
			return (s, "memorat")
	if niciodata:
		return (None, "niciodata")
	for nr, pref in enumerate(tuple(preferinte or ())[:3]):
		limba = _limbaPreferinta(pref, limbaReceptor)
		if not limba:
			continue
		candidati = [s for s in (subtitrari or ()) if limba in s["limbi"]]
		if candidati:
			ales = sorted(candidati, key=lambda s: (
				1 if s["surzi"] else 0,                           # regular ones before those for the hearing impaired
				0 if s["limbi"][0] == limba else 1,
				_ORDINE_FEL.get(s["fel"], 9),                    # DVB, then file, then teletext
				s["index"],
			))[0]
			return (ales, "preferinta-%d" % (nr + 1))
	return (None, "fara-potrivire")


def _ordineLimbiTraducere(preferinte, limbaReceptor, tinta):
	"""Languages from which it is best to translate, in order: those from subtitle preferences (excluding translation language),
	then English."""
	ordine = []
	for pref in tuple(preferinte or ())[:3]:
		limba = _limbaPreferinta(pref, limbaReceptor)
		if limba and limba != tinta and limba not in ordine:
			ordine.append(limba)
	if "eng" != tinta and "eng" not in ordine:
		ordine.append("eng")
	return ordine


def _cheieTraducere(s, ordine):
	"""Order of candidates from another language: language (from `ordine`, then the other known ones, then no language), regular
	subtitle before the one for the deaf, then order from the list."""
	limba = s["limbi"][0] if s["limbi"] else None
	if limba is None:
		loc = len(ordine) + 1
	elif limba in ordine:
		loc = ordine.index(limba)
	else:
		loc = len(ordine)
	return (loc, 1 if s["surzi"] else 0, s["index"])


def alegeSubtitrareTradusa(subtitrari, tinta, preferinte=PREF_SUBTITRARE_IMPLICITE, limbaReceptor="ro",
		niciodata=False, memorat=None, traduOrice=True, poateCiti=None, limbaSunet=None):
	"""Choice with subtitle translation on (see "WITH TRANSLATION" above). target = translation language (any code or name);
	poateCiti(language) -> True if a DVB track in that language can be read with OCR now (None = none). limbaSunet =
	running sound language (code or name; a function without arguments that gives it, called only when needed; None =
	unknown): when it is actually the translation language, a., b. and c. do not start anything (the user already hears
	their language), preferences remain (d.), as without
	translation. -> (subtitle in common form or None; reason). Reasons: remembered, remembered-off, never, translation-target,
	translation-teletext, translation-dvb, then those from alegeSubtitrare (preference-1/2/3, no-match)."""
	if memorat == VORBIRE:
		return (None, "vorbire")
	if memorat == OPRIT:
		return (None, "memorat-oprit")
	if memorat and subtitrari:
		s = potrivesteSubtitrare(subtitrari, memorat)
		if s is not None:
			return (s, "memorat")
	if niciodata:
		return (None, "niciodata")
	lista = list(subtitrari or ())
	t = limbaCanonica(tinta) if tinta else None
	sunet = []

	def sunetInTinta():
		"""running sound is already in the translation language (found once, only when there is a candidate)"""
		if not sunet:
			try:
				v = limbaSunet() if callable(limbaSunet) else limbaSunet
			except Exception:
				v = None
			sunet.append(limbaCanonica(v) if v else None)
		return sunet[0] is not None and sunet[0] == t
	if t:
		candidati = [s for s in lista if t in s["limbi"]]
		if candidati and not sunetInTinta():
			ales = sorted(candidati, key=lambda s: (
				1 if s["surzi"] else 0,
				0 if s["limbi"][0] == t else 1,
				_ORDINE_FEL.get(s["fel"], 9),
				s["index"],
			))[0]
			return (ales, MOTIV_TRADUCERE_TINTA)
	if traduOrice and t:
		ordine = _ordineLimbiTraducere(preferinte, limbaReceptor, t)
		text = [s for s in lista if s["fel"] in ("ttx", "fisier")]
		if text and not sunetInTinta():
			return (min(text, key=lambda s: _cheieTraducere(s, ordine)), MOTIV_TRADUCERE_TEXT)
		dvb = []
		for s in lista:
			if s["fel"] != "dvb" or not s["limbi"] or poateCiti is None:
				continue
			try:
				if poateCiti(s["limbi"][0]):
					dvb.append(s)
			except Exception:
				pass
		if dvb and not sunetInTinta():
			return (min(dvb, key=lambda s: _cheieTraducere(s, ordine)), MOTIV_TRADUCERE_DVB)
	return alegeSubtitrare(lista, preferinte, limbaReceptor, False, None)


# ------------------------------------------------------------------ channel key (clean)

# Local relays providing MULTIPLE programs on the same address: DVB-T2 from satellite (Hds/DabT2, relay on 8889 serves an entire
# PLP on /t2/<feed>/<plp>, program is chosen by SID from reference). Their key also includes the SID: without it, a manually
# chosen track on one program was remembered for the entire PLP and applied itself to all its programs (AS546, 06.12.2026:
# 4 UHD programs jumped to track 2 with reason "remembered"). Other addresses already contain the program (DAB: /dab/<feed>/<SID>,
# 8001 and Stream Relay: full reference) or are a single channel (IPTV), so their key remains as it was.
_ADRESA_MAI_MULTE_PROGRAME = re.compile(r"^http(?::|%3a)//(?:127\.0\.0\.1|localhost|\[::1\])(?::|%3a)[0-9]+/t2/", re.I)


def cheieDinReferinta(text):
	"""Text of a service reference -> channel key in the settings file, or None. DVB:
	"sid:tsid:onid:space" in hexadecimal (excluding service type, which differs between lists);
	network stream: "url:" + address (for local T2 relay plus "#sid:<SID>", see _ADRESA_MAI_MULTE_PROGRAME); file
	(recording, movie): None - key is provided by the source channel."""
	t = _text(text).strip()
	if not t:
		return None
	campuri = t.split(":")
	if len(campuri) < 10:
		return None
	cale = campuri[10] if len(campuri) > 10 else u""
	if cale:
		if cale.startswith("/"):
			return None
		cheie = u"url:" + cale
		if _ADRESA_MAI_MULTE_PROGRAME.match(cale):
			try:
				sid = int(campuri[3] or "0", 16)
			except ValueError:
				sid = 0
			if sid:
				sufix = u"#sid:%x" % sid
				return cheie[:MAX_CHEIE - len(sufix)] + sufix
		return cheie[:MAX_CHEIE]
	try:
		sid, tsid, onid, spatiu = [int(x or "0", 16) for x in campuri[3:7]]
	except ValueError:
		return None
	if not (sid or tsid or onid or spatiu):
		return None
	return u"%x:%x:%x:%x" % (sid, tsid, onid, spatiu)


def referintaDinCheie(cheie, tip=1):
	"""DVB channel key -> a service reference with which the channel name can be searched (webpage). Service
	type is not in the key: `tip` is given (1 = SD TV; 0x19, 0x16, 0x1f = HD TV; 2 = radio). None for
	streams and bad keys."""
	campuri = _text(cheie).split(":")
	if len(campuri) != 4:
		return None
	try:
		sid, tsid, onid, spatiu = [int(x, 16) for x in campuri]
	except ValueError:
		return None
	return u"1:0:%X:%X:%X:%X:%X:0:0:0:" % (tip, sid, tsid, onid, spatiu)


# ------------------------------------------------------------------ what is remembered

def amprentaAudio(pista):
	"""What is written to file for a manually chosen audio track."""
	return {
		"limbi": list(pista.get("limbi") or [])[:4],
		"text": _scurt(pista.get("text")),
		"fel": _text(pista.get("fel")).strip().upper()[:16],
		"pid": pista.get("pid") if isinstance(pista.get("pid"), int) else None,
		"descriere": bool(pista.get("descriere")),
	}


def amprentaSubtitrare(sub):
	"""What is written to file for a manually chosen subtitle (None -> OFF)."""
	if not sub:
		return OPRIT
	return {
		"limbi": list(sub.get("limbi") or [])[:4],
		"text": _scurt(sub.get("text")),
		"fel": sub.get("fel") if sub.get("fel") in ("dvb", "ttx", "fisier", "alt") else "alt",
		"pid": sub.get("pid") if isinstance(sub.get("pid"), int) else None,
		"pagina": _scurt(sub.get("pagina"))[:4] if sub.get("pagina") else None,
		"surzi": bool(sub.get("surzi")),
	}


_COD_LIMBA = re.compile(r"^[a-z]{2,3}$")


def _curataLimbi(valoare):
	if not isinstance(valoare, list):
		return []
	return [x for x in valoare if isinstance(x, str) and _COD_LIMBA.match(x)][:4]


def _curataIntreg(valoare):
	return valoare if isinstance(valoare, int) and not isinstance(valoare, bool) and 0 <= valoare < 0x10000 else None


def _curataAudio(v):
	if not isinstance(v, dict):
		return None
	return {
		"limbi": _curataLimbi(v.get("limbi")),
		"text": _scurt(v.get("text")) if isinstance(v.get("text"), str) else u"",
		"fel": v.get("fel").strip().upper()[:16] if isinstance(v.get("fel"), str) else u"",
		"pid": _curataIntreg(v.get("pid")),
		"descriere": v.get("descriere") is True,
	}


def _curataSub(v):
	if isinstance(v, str) and v in (OPRIT,) + VORBIRI:
		return v
	if not isinstance(v, dict):
		return None
	fel = v.get("fel")
	pagina = v.get("pagina")
	return {
		"limbi": _curataLimbi(v.get("limbi")),
		"text": _scurt(v.get("text")) if isinstance(v.get("text"), str) else u"",
		"fel": fel if fel in ("dvb", "ttx", "fisier", "alt") else "alt",
		"pid": _curataIntreg(v.get("pid")),
		"pagina": pagina[:4] if isinstance(pagina, str) and re.match(r"^[0-9a-f]{3}$", pagina[:4]) else None,
		"surzi": v.get("surzi") is True,
	}


def _curataDate(obiect, maxCanale):
	"""Content read from file -> {key: {"a": ..., "s": ..., "t": ...}}; anything invalid is discarded."""
	if not isinstance(obiect, dict) or obiect.get("versiune") != 1 or not isinstance(obiect.get("canale"), dict):
		return None
	date = {}
	for cheie, valoare in obiect["canale"].items():
		if not isinstance(cheie, str) or not cheie or len(cheie) > MAX_CHEIE or not isinstance(valoare, dict):
			continue
		intrare = {}
		a = _curataAudio(valoare.get("a")) if "a" in valoare else None
		s = _curataSub(valoare.get("s")) if "s" in valoare else None
		if a is not None:
			intrare["a"] = a
		if s is not None:
			intrare["s"] = s
		if not intrare:
			continue
		t = valoare.get("t")
		intrare["t"] = int(t) if isinstance(t, (int, float)) and not isinstance(t, bool) and t > 0 else 0
		date[cheie] = intrare
	return _taieVechi(date, maxCanale)


def _taieVechi(date, maxCanale):
	if len(date) <= maxCanale:
		return date
	pastrate = sorted(date.items(), key=lambda kv: (kv[1].get("t", 0), kv[0]), reverse=True)[:maxCanale]
	return dict(pastrate)


_stareAlegeri = threading.Lock()
_scrieriAlegeri = {}


def _serieAlegeri(memorie, functie, args, asteapta=False):
	# Reserve RAM briefly. A concurrent UI choice queues a plain delta, never waits on IO.
	cale = os.path.normcase(os.path.abspath(memorie.cale))
	raspuns = None
	with _stareAlegeri:
		coada = _scrieriAlegeri.get(cale)
		if coada is not None:
			if asteapta:
				return 0
			raspuns = [threading.Event(), False]
			coada.append((memorie, functie, deepcopy(args), raspuns))
		else:
			coada = _scrieriAlegeri[cale] = deque()
	if raspuns is not None:
		if threading.current_thread() is threading.main_thread():
			return True
		raspuns[0].wait()
		return raspuns[1]
	rezultat = None
	esec = False
	r = False
	try:
		while True:
			memorie._semn = None
			r = functie(*args)
			if raspuns is not None:
				raspuns[1] = r
				raspuns[0].set()
				raspuns = None
			if rezultat is None:
				rezultat = r
			esec = esec or r is False
			with _stareAlegeri:
				if not coada:
					del _scrieriAlegeri[cale]
					return False if esec else rezultat
				memorie, functie, args, raspuns = coada.popleft()
	finally:
		if raspuns is not None:
			raspuns[0].set()
		with _stareAlegeri:
			if _scrieriAlegeri.get(cale) is coada:
				for m, f, a, rez in coada:
					rez[0].set()
				del _scrieriAlegeri[cale]


class MemorieAlegeri(object):
	"""Manual choices remembered on the channel, in file CALE_ALEGERI.
	Reading is done at every request, but the file is parsed only when its size or time has changed
	(a zap costs an os.stat). Writing: .new + fsync + os.replace; a corrupted file stops nothing."""
	_curata = staticmethod(_curataDate)

	def __init__(self, cale=CALE_ALEGERI, maxCanale=MAX_CANALE, maxOcteti=MAX_OCTETI, ceas=None):
		self.cale = cale
		self.maxCanale = maxCanale
		self.maxOcteti = maxOcteti
		self.ceas = ceas or time.time
		self._date = {}
		self._semn = None

	def _citeste(self):
		try:
			st = os.stat(self.cale)
		except OSError:
			self._date = {}
			self._semn = None
			return self._date
		semn = (getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9)), st.st_size)
		if semn == self._semn:
			return self._date
		self._semn = semn
		self._date = {}
		if st.st_size > self.maxOcteti:
			print("[HdsPisteLimbi] %s are %d octeti, peste limita de %d: nu il folosesc" % (self.cale, st.st_size, self.maxOcteti))
			return self._date
		try:
			with open(self.cale, "rb") as f:
				obiect = json.loads(f.read(self.maxOcteti + 1).decode("utf-8"))
		except (OSError, IOError, ValueError, UnicodeDecodeError):
			print("[HdsPisteLimbi] %s nu se poate citi: il ignor si pornesc de la zero" % self.cale)
			return self._date
		date = self._curata(obiect, self.maxCanale)
		if date is None:
			print("[HdsPisteLimbi] %s nu are forma asteptata: il ignor si pornesc de la zero" % self.cale)
			return self._date
		self._date = date
		return self._date

	def _scrie(self, date):
		date = _taieVechi(date, self.maxCanale)
		text = json.dumps({"versiune": 1, "canale": date}, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
		while len(text) > self.maxOcteti and date:
			cel_vechi = min(date.items(), key=lambda kv: (kv[1].get("t", 0), kv[0]))[0]
			del date[cel_vechi]
			text = json.dumps({"versiune": 1, "canale": date}, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
		nou = self.cale + ".nou"
		try:
			dosar = os.path.dirname(self.cale)
			if dosar and not os.path.isdir(dosar):
				os.makedirs(dosar)
			with open(nou, "wb") as f:
				f.write(text.encode("ascii"))
				f.flush()
				os.fsync(f.fileno())
			for incercare in range(3):
				try:
					os.replace(nou, self.cale)
					break
				except OSError:
					if incercare == 2:
						raise
					time.sleep(0.05)
		except (OSError, IOError) as e:
			print("[HdsPisteLimbi] alegerea nu s-a putut scrie in %s: %s" % (self.cale, e))
			try:
				os.unlink(nou)
			except OSError:
				pass
			return False
		self._date = date
		try:
			st = os.stat(self.cale)
			self._semn = (getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9)), st.st_size)
		except OSError:
			self._semn = None
		return True

	def alegere(self, cheie):
		"""{"a": audio fingerprint, "s": subtitle fingerprint or OFF} for channel ({} if nothing)."""
		if not cheie:
			return {}
		intrare = self._citeste().get(cheie)
		return dict(intrare) if intrare else {}

	def noteazaAudio(self, cheie, amprenta):
		return self._noteaza(cheie, "a", _curataAudio(amprenta))

	def noteazaSubtitrare(self, cheie, amprenta):
		return self._noteaza(cheie, "s", _curataSub(amprenta))

	def _noteaza(self, cheie, camp, valoare):
		return _serieAlegeri(self, self._noteazaDirect, (cheie, camp, valoare))

	def _noteazaDirect(self, cheie, camp, valoare):
		if not cheie or len(cheie) > MAX_CHEIE or valoare is None:
			return False
		date = dict(self._citeste())
		intrare = dict(date.get(cheie) or {})
		intrare[camp] = valoare
		intrare["t"] = int(self.ceas())
		date[cheie] = intrare
		return self._scrie(date)

	def uita(self, cheie=None):
		return _serieAlegeri(self, self._uitaDirect, (cheie,), asteapta=True)

	def _uitaDirect(self, cheie=None):
		"""Delete choices for a channel (or all, key=None). Returns how many channels were deleted."""
		date = dict(self._citeste())
		if cheie is None:
			numar = len(date)
			if not numar and not os.path.exists(self.cale):
				return 0
			return numar if self._scrie({}) else 0
		if cheie not in date:
			return 0
		del date[cheie]
		return 1 if self._scrie(date) else 0

	def numar(self):
		return len(self._citeste())

	def toate(self):
		"""Copy of all choices: {key: {"a", "s", "t"}} (for web page)."""
		return dict((cheie, dict(intrare)) for cheie, intrare in self._citeste().items())


_MEMORIE = None


def memorie():
	global _MEMORIE
	if _MEMORIE is None:
		_MEMORIE = MemorieAlegeri()
	return _MEMORIE


def _curataParti(obiect, maxCanale):
	"""Content of piste-parti.json -> {key: {"p": part, "t": time}}; anything invalid is discarded."""
	if not isinstance(obiect, dict) or obiect.get("versiune") != 1 or not isinstance(obiect.get("canale"), dict):
		return None
	date = {}
	for cheie, valoare in obiect["canale"].items():
		if not isinstance(cheie, str) or not cheie or len(cheie) > MAX_CHEIE or not isinstance(valoare, dict):
			continue
		p = valoare.get("p")
		if not isinstance(p, int) or isinstance(p, bool) or p not in _PARTI_TINUTE:
			continue
		t = valoare.get("t")
		date[cheie] = {"p": p, "t": int(t) if isinstance(t, (int, float)) and not isinstance(t, bool) and t > 0 else 0}
	return _taieVechi(date, maxCanale)


class MemoriePartiAudio(MemorieAlegeri):
	"""piste-parti.json: on each channel, the audio part set by automatic choice for a dual mono track,
	or PARTE_DE_MANA / PARTE_UITATA. Same type of file as choices: atomic, limited, corrupted = ignored."""
	_curata = staticmethod(_curataParti)

	def __init__(self, cale=CALE_PARTI, maxCanale=MAX_CANALE, maxOcteti=MAX_OCTETI, ceas=None):
		MemorieAlegeri.__init__(self, cale, maxCanale, maxOcteti, ceas)

	def parte(self, cheie):
		intrare = self._citeste().get(cheie) if cheie else None
		return intrare["p"] if intrare else None

	def pune(self, cheie, parte):
		return _serieAlegeri(self, self._puneDirect, (cheie, parte))

	def _puneDirect(self, cheie, parte):
		"""part None = deleted. -> True if file has valid content (written only on change)."""
		if not cheie or len(cheie) > MAX_CHEIE or isinstance(parte, bool) or (parte is not None and parte not in _PARTI_TINUTE):
			return False
		date = dict(self._citeste())
		if parte is None:
			if cheie not in date:
				return True
			del date[cheie]
		else:
			if (date.get(cheie) or {}).get("p") == parte:
				return True
			date[cheie] = {"p": parte, "t": int(self.ceas())}
		return self._scrie(date)

	def deMana(self):
		"""Keys of channels where the user changed the audio part."""
		return set(k for k, v in self._citeste().items() if v.get("p") == PARTE_DE_MANA)

	def uitaDeMana(self, cheie=None):
		"""“Forget”: the user-changed part (on one or all channels) reverts to automatic selection (PARTE_UITATA).
		Parts set by automatic selection are remembered so they can be removed. -> number of channels."""
		date = dict(self._citeste())
		chei = [k for k, v in date.items() if v.get("p") == PARTE_DE_MANA and (cheie is None or k == cheie)]
		if not chei:
			return 0
		acum = int(self.ceas())
		for k in chei:
			date[k] = {"p": PARTE_UITATA, "t": acum}
		return len(chei) if self._scrie(date) else 0


_MEMORIE_PARTI = None


def memoriePartilor():
	global _MEMORIE_PARTI
	if _MEMORIE_PARTI is None:
		_MEMORIE_PARTI = MemoriePartiAudio()
	return _MEMORIE_PARTI


# ------------------------------------------------------------------ settings (config)

def _mesajLipsaSchimbat(element):
	pornit = bool(element.value)
	if pornit == element._hdsMesajLipsaAnterior:
		return
	element._hdsMesajLipsaAnterior = pornit
	from Components import HdsSubtitrareLipsa
	HdsSubtitrareLipsa.setareSchimbata(pornit)


def _leagaMesajLipsa(c):
	if _mesajLipsaSchimbat not in c.mesaj_lipsa.notifiers:
		c.mesaj_lipsa._hdsMesajLipsaAnterior = bool(c.mesaj_lipsa.value)
		c.mesaj_lipsa.addNotifier(_mesajLipsaSchimbat, initial_call=False)


def initConfig():
	"""config.hds_piste: number of 3 preferences for audio and subtitles, plus “never subtitles”. Can
	be called any number of times."""
	from Components.config import config, ConfigSubsection, ConfigSelection, ConfigYesNo
	if "hds_piste" in config.content.items:
		c = config.hds_piste
		if "tradu_orice" not in c.content.items:
			c.tradu_orice = ConfigYesNo(default=True)
		if "mesaj_lipsa" not in c.content.items:
			c.mesaj_lipsa = ConfigYesNo(default=True)
		_scrieMereu(c)
		_leagaMesajLipsa(c)
		return c
	limbi = sorted(((cod, _(nume)) for cod, nume in LIMBI_MENIU), key=lambda x: _faraDiacritice(x[1]))
	receptor = (PREF_RECEPTOR, _("Limba receptorului"))
	alegeriAudio = [receptor, (PREF_CANAL, _("Pista implicită a canalului"))] + limbi
	alegeriSub = [receptor, (PREF_NIMIC, _("Nimic"))] + limbi
	config.hds_piste = ConfigSubsection()
	config.hds_piste.audio1 = ConfigSelection(choices=alegeriAudio, default=PREF_AUDIO_IMPLICITE[0])
	config.hds_piste.audio2 = ConfigSelection(choices=alegeriAudio, default=PREF_AUDIO_IMPLICITE[1])
	config.hds_piste.audio3 = ConfigSelection(choices=alegeriAudio, default=PREF_AUDIO_IMPLICITE[2])
	config.hds_piste.sub1 = ConfigSelection(choices=alegeriSub, default=PREF_SUBTITRARE_SETARI[0])
	config.hds_piste.sub2 = ConfigSelection(choices=alegeriSub, default=PREF_SUBTITRARE_SETARI[1])
	config.hds_piste.sub3 = ConfigSelection(choices=alegeriSub, default=PREF_SUBTITRARE_SETARI[2])
	config.hds_piste.fara_subtitrari = ConfigYesNo(default=False)
	# with subtitle translation enabled: Yes = also choose a subtitle in another language (teletext, then DVB with OCR) to be
	# translated; No = only one in the translation language, then preferences above.
	config.hds_piste.tradu_orice = ConfigYesNo(default=True)
	# 0.8.0 (tfrc, LinuxSat 164126 #973065): the short message "the channel is not sending subtitles on page N"
	# (Components/HdsSubtitrareLipsa.py) can be switched off; on by default, as before
	config.hds_piste.mesaj_lipsa = ConfigYesNo(default=True)
	_scrieMereu(config.hds_piste)
	_leagaMesajLipsa(config.hds_piste)
	return config.hds_piste


# the 9 settings of the Sound and Subtitle Language screen (and web page /languages)
SETARI_CONFIG = ("audio1", "audio2", "audio3", "fara_subtitrari", "sub1", "sub2", "sub3", "tradu_orice", "mesaj_lipsa")


def _scrieMereu(c):
	"""What the user saved once (Green in screen, Save in web) remains written in settings even when equal to factory value
	(save_forced on settings that already have their row). config.py does not write a value equal to default, and the
	default of the first subtitle changed in 0.7.5 from "Receiver language" to "None": those who chose "Receiver
	language" then had no row in settings and after update received "None" (forum 451 #3449). Settings
	never saved have no row and do not receive one (not even on a config.save() on the whole tree), so they follow
	the image default."""
	for nume in SETARI_CONFIG:
		element = c.content.items.get(nume)
		if element is not None and element.saved_value is not None:
			element.save_forced = True


def salveazaAlegerea(element):
	"""Saving a setting from screen or web: written to settings even when equal to current default."""
	element.save_forced = True
	element.save()


def preferinteAudio():
	c = initConfig()
	return (c.audio1.value, c.audio2.value, c.audio3.value)


def preferinteSubtitrare():
	c = initConfig()
	return (c.sub1.value, c.sub2.value, c.sub3.value)


def faraSubtitrariNiciodata():
	return bool(initConfig().fara_subtitrari.value)


def traduOrice():
	""""Automatically translate from any available subtitle" (Yes by default)."""
	return bool(initConfig().tradu_orice.value)


def mesajLipsa():
	""""Notify when channel does not send subtitles" (Yes by default)."""
	return bool(initConfig().mesaj_lipsa.value)


def limbaTraducerii():
	"""Canonical language code of the translation (“ron”) when subtitle translation is on, otherwise
	None (Components/HdsTraducereSubtitrari.py: config.hds_traducere.on, limbaTinta())."""
	try:
		from Components import HdsTraducereSubtitrari as T
		s = T.initConfig()
		if not s.pornit.value:
			return None
		return limbaCanonica(T.limbaTinta(s)) or None
	except Exception as e:
		print("[HdsPisteLimbi] limba traducerii nu se poate citi: %s" % e)
		return None


def _ocrPoateCiti(limba):
	"""Components/HdsOcrSubtitrari.poateCiti: a DVB track in `limba` language can now be read as text."""
	try:
		from Components import HdsOcrSubtitrari
		return bool(HdsOcrSubtitrari.poateCiti(limba))
	except Exception as e:
		print("[HdsPisteLimbi] OCR: %s" % e)
		return False


def textTraducere():
	"""Phrase about translation below preferences (screen and web page): what "Automatically translate from any available
	subtitle" does now."""
	tinta = limbaTraducerii()
	if not tinta:
		return _("Cu traducerea subtitrărilor pornită, „Tradu automat din orice subtitrare disponibilă” alege singură "
			"și o subtitrare în altă limbă, ca să fie tradusă.")
	if traduOrice():
		return _("Traducerea subtitrărilor e pornită (în %s): dacă nu există subtitrare în limba aceasta, se alege "
			"singură una în altă limbă, întâi teletextul, apoi DVB citită ca text, și se traduce.") % numeLimba(tinta)
	return _("Traducerea subtitrărilor e pornită (în %s): se alege numai o subtitrare în limba aceasta, apoi "
		"preferințele de mai sus.") % numeLimba(tinta)


def traducerePeCanal():
	"""False when the user has turned off translation on the active channel (Components/HdsTraducereSubtitrari.opritPeCanalulDeAcum):
	the selection there is "no translation", so it does not automatically start a translation subtitle."""
	try:
		from Components import HdsTraducereSubtitrari as T
		oprit = getattr(T, "opritPeCanalulDeAcum", None)
		return not (oprit is not None and oprit())
	except Exception as e:
		print("[HdsPisteLimbi] canalele fara traducere nu se pot citi: %s" % e)
		return True


# original sound version: its language is usually different from the channel's, so it is not guessed from the channel
VERSIUNE_ORIGINALA_SUNET = frozenset(("orig", "original", "originalton", "ov", "vo", "vos", "qaa"))


def _componentaSubtitrare(c):
	try:
		return int(c[2]) == 0x03
	except (TypeError, ValueError, IndexError):
		return False


def limbaSunetului(service):
	"""Language (canonical code) of running sound, for subtitle selection with translation enabled: of the started
	audio track; when it does not state its language, guessed from channel as for subtitles (Components/HdsOcrLimbaGhicita:
	other sound tracks, TV guide without subtitle components, transponder). None when it cannot be found and for
	original version (qaa, Original)."""
	try:
		piste, curenta = pisteAudio(service)
	except Exception as e:
		print("[HdsPisteLimbi] pistele de sunet: %s" % e)
		return None
	pista = next((p for p in piste if p["index"] == curenta), None)
	if pista is not None and pista["limbi"]:
		return pista["limbi"][0]
	text = _faraDiacritice(pista["text"]) if pista is not None else u""
	if _DESPARTIRE.split(text)[0].strip() in VERSIUNE_ORIGINALA_SUNET:
		return None
	try:
		from Components import HdsOcrLimbaGhicita as G
		date = G.dateCanalDeAcum() or {}
		componente = [c for c in (date.get("componente") or ()) if not _componentaSubtitrare(c)]
		return G.ghiceste(componente, date.get("audio"), date.get("transponder"))[0]
	except Exception as e:
		print("[HdsPisteLimbi] limba sunetului: %s" % e)
		return None


def postulIntai():
	"""SPS2112A (Eduard 21.12 19:53: "any station with a subtitle that has content should be the source of the reading"): the
	setting "Use the station's subtitle first", on from the factory"""
	try:
		from Components.HdsPistePornire import sectiune
		return bool(sectiune("hds_vorbire").intai_postul.value)
	except Exception:
		return True


def vorbireaPesteTot():
	"""the speech is recognised on every channel (not only on the chosen ones)"""
	from Components.HdsPistePornire import sectiune
	s = sectiune("hds_vorbire")
	return bool(s.pornit.value and not getattr(getattr(s, "numai_alese", None), "value", False))


def numaiVorbirea(memorat):
	"""this choice of a channel means the speech alone, even when the station has a subtitle; a "speech" saved before the
	speech was picked over a working subtitle only says that speech is wanted there"""
	return memorat == VORBIRE_NUMAI or (memorat == VORBIRE and not postulIntai())


def vocea():
	"""the dubbing voice reads the subtitles (its module is loaded with the subtitle window)"""
	import sys
	D = sys.modules.get("Components.HdsDublaj")
	try:
		return D if D is not None and D.activ() else None
	except Exception:
		return None


def ascunsaPentruVoce(memorat):
	"""subtitles turned off by the person (on this channel or "never") while the voice is on: the text of the station is still
	read by the voice, and not shown"""
	return (memorat == OPRIT or (not memorat and faraSubtitrariNiciodata())) and vocea() is not None and postulIntai()


def ascunsaAcum():
	"""the subtitle that runs is only read by the voice: on the lists and for the SUBT key it is off"""
	D = vocea()
	return bool(D is not None and getattr(D, "peCanalAscuns", lambda: False)())


def _ascunde(pe):
	import sys
	D = sys.modules.get("Components.HdsDublaj")
	if D is not None and hasattr(D, "ascundePeCanal"):
		D.ascundePeCanal(pe)


def paginaDeCautat(infobar, memorat, ultima):
	"""no subtitle is on, and the translation or the voice could use one: the pages of the teletext are found one by one, without
	an event (the same timer as for a remembered choice)"""
	if infobar.subtitles_enabled or ultima.get("tuplu") is not None or not postulIntai() or numaiVorbirea(memorat):
		return False
	if memorat == OPRIT and not ascunsaPentruVoce(memorat):
		return False
	return bool(limbaTraducerii() and traducerePeCanal())


def alegeAcum(lista, memorat, service=None):
	"""Subtitle selection for a channel: with translation on (and not disabled on this channel) alegeSubtitrareTradusa, with
	the audio language of the given service (limbaSunetului, found only when needed), otherwise alegeSubtitrare."""
	niciodata = faraSubtitrariNiciodata()
	if ascunsaPentruVoce(memorat):
		memorat, niciodata = None, False
	elif memorat in VORBIRI and not numaiVorbirea(memorat):
		memorat = None		# the speech is wanted here, and the subtitle of the station goes before it
	tinta = limbaTraducerii()
	if tinta and not traducerePeCanal():
		tinta = None
	if tinta:
		sunet = []

		def limbaSunet():
			if not sunet:
				sunet.append(limbaSunetului(service) if service is not None else None)
			return sunet[0]
		ales, motiv = alegeSubtitrareTradusa(lista, tinta, preferinteSubtitrare(), limbaReceptor(),
			niciodata, memorat, traduOrice(), _ocrPoateCiti, limbaSunet)
		if sunet and sunet[0] and sunet[0] == limbaCanonica(tinta):
			print("[HdsPisteLimbi] sunetul e deja in limba traducerii (%s): nicio subtitrare pornita pentru traducere"
				% sunet[0])
		return ales, motiv
	return alegeSubtitrare(lista, preferinteSubtitrare(), limbaReceptor(), niciodata, memorat)


def limbaReceptor():
	"""Receiver menu language, canonical code ("ron" for ro_RO)."""
	valoare = u""
	try:
		from Components.config import config
		valoare = _text(config.osd.language.value)
	except Exception:
		valoare = u""
	if not valoare:
		try:
			from Components.Language import language
			valoare = _text(language.getLanguage())
		except Exception:
			valoare = u""
	return limbaCanonica(valoare[:2]) or "eng"


def preferaAC3():
	try:
		from Components.config import config
		return bool(config.av.defaultac3.value)
	except Exception:
		return False


def _sunetDupaPista(service):
	"""Common HDMI AC3/E-AC3 mode follows new track even when selectTrack does not give an event."""
	try:
		from Components import HdsSunet
		HdsSunet.laSchimbareaPistei(service)
	except Exception as err:
		print("[HdsPisteLimbi] iesirea Dolby dupa pista: %s" % err)


def _pista51(piste, index, curenta, motiv):
	"""Components/HdsSunet.py: when AC3 goes unchanged to TV, AC3 / AC3+ track in the same language."""
	try:
		from Components import HdsSunet
	except ImportError:
		return index
	try:
		return HdsSunet.pistaPreferata(piste, index, curenta, motiv)
	except Exception as e:
		print("[HdsPisteLimbi] pista AC3: %s" % e)
		return index


def _pistaFaraDolby(piste, index, curenta, motiv, ref=None):
	"""Components/HdsSunet.py: board without Dolby decoder (ZGEMMA H8.2H Plus) and AC-3 decoded by receiver: AC3 / AC3+ track
	would be silent, so another track, when channel has one. Only for DVB services (type 1: channels, recordings, 1:0 streams),
	which run on the board decoder; movies (4097, 5001, 5002) have AC-3 decoded by FFmpeg (DLB1)."""
	try:
		if ref is None or ref.type != 1:
			return index
	except Exception:
		return index
	try:
		from Components import HdsSunet
	except ImportError:
		return index
	try:
		return HdsSunet.pistaFaraDolby(piste, index, curenta, motiv)
	except Exception as e:
		print("[HdsPisteLimbi] pista fara Dolby: %s" % e)
		return index


def numeLimba(cod):
	"""Canonical code -> language name, translated ("ron" -> "Română")."""
	for c, nume in LIMBI_MENIU:
		if c == cod:
			return _(nume)
	if cod in _NUME_ALTE:
		return _(_NUME_ALTE[cod])
	valoare = LanguageCodes.get(cod or u"")
	return _(valoare[0]) if valoare else (cod or u"")


_TEXT_MOTIV = {
	"memorat": N_("aleasă de mână pe canalul acesta"),
	"memorat-oprit": N_("oprită de mână pe canalul acesta"),
	"niciodata": N_("oprite din setări"),
	"canal": N_("pista implicită a canalului"),
	"fara-potrivire": N_("nu există în limbile alese"),
	"fara-piste": "",
	MOTIV_TRADUCERE_TINTA: N_("în limba traducerii"),
	MOTIV_TRADUCERE_TEXT: N_("teletext tradus automat"),
	MOTIV_TRADUCERE_DVB: N_("DVB citită ca text și tradusă automat"),
}


def textMotiv(motiv):
	"""Reason for selection, for the user ("by preference 1", "manually chosen on this channel")."""
	if motiv and motiv.startswith("preferinta-"):
		return _("după preferința %s") % motiv.split("-")[1]
	text = _TEXT_MOTIV.get(motiv or u"", u"")
	return _(text) if text else u""


# ------------------------------------------------------------------ link to service (enigma)

# last selection made on the running service, for screens showing tracks (PID page)
_ULTIMA = {"audio": None, "subtitrare": None}


def ultimaAlegere():
	"""{"audio": {"key", "index", "reason"} or None, "subtitle": {"key", "tuple", "reason"} or None}"""
	return {"audio": dict(_ULTIMA["audio"]) if _ULTIMA["audio"] else None,
		"subtitrare": dict(_ULTIMA["subtitrare"]) if _ULTIMA["subtitrare"] else None}


def _refText(ref):
	try:
		return _text(ref.toString()) if ref is not None else u""
	except Exception:
		return u""


def cheieCanal(ref):
	"""Reference of running service -> channel key. For a recording, the source channel (.meta)."""
	if ref is None:
		return None
	text = _refText(ref)
	try:
		cale = _text(ref.getPath())
	except Exception:
		cale = u""
	if cale.startswith("/"):
		try:
			from enigma import eServiceCenter, iServiceInformation
			info = eServiceCenter.getInstance().info(ref)
			origine = info and info.getInfoString(ref, iServiceInformation.sServiceref)
		except Exception:
			origine = None
		return cheieDinReferinta(origine) if origine else None
	return cheieDinReferinta(text)


_AUDIO_DATE = {"owner": None, "ptr": None, "tracks": []}


def inregistreazaAudio(service, tracks=(), owner=None):
	"""Metadata from an image player, only for its exact native service instance."""
	if service is None:
		if _AUDIO_DATE["owner"] == owner:
			_AUDIO_DATE.update(owner=None, ptr=None, tracks=[])
		return
	_AUDIO_DATE.update(owner=owner, ptr=service.getPtrString(), tracks=list(tracks)[:MAX_PISTE])


def limbaAudio(service, index, native=u""):
	if any(language not in ("und", "unk") for language in limbiDinText(native)):
		return native
	try:
		tracks = _AUDIO_DATE["tracks"]
		if service.getPtrString() == _AUDIO_DATE["ptr"] and 0 <= index < len(tracks):
			language = tracks[index].get("limba") or ""
			return limbaCanonica(language) or limbaCanonica(language.split("-",1)[0]) or native
	except (AttributeError, TypeError):
		pass
	return native


def audioTracks(service):
	"""service.audioTracks(), or the sound list of the home server (Emby, Jellyfin) when its film plays (Components/HdsSunetServer.py):
	everything that shows or chooses a sound track asks here."""
	try:
		from Components import HdsSunetServer
	except ImportError:
		return service and service.audioTracks()
	return HdsSunetServer.piste(service)


def alegeDinLista(infos, curenta, cale):
	"""Before a film of a home server starts: number of the track wanted from `infos` (the tracks in the shape of iAudioTrackInfo), by
	what the user chose for this film, then by the preferred languages; None = the one the server chooses. `cale`: its address."""
	piste = [pistaAudio(i, info.getLanguage(), info.getDescription(), getattr(info, "semn", None)) for i, info in enumerate(infos[:MAX_PISTE])]
	cheie = cheieDinReferinta(u"4097:0:1:0:0:0:0:0:0:0:%s:" % _text(cale).replace(":", "%3a"))
	memorat = memorie().alegere(cheie).get("a") if cheie else None
	return alegePistaAudio(piste, preferinteAudio(), limbaReceptor(), curenta, memorat, preferaAC3())[0]


def pisteAudio(service):
	"""Running service -> (list of audio tracks in common format, index of the started one or -1)."""
	audio = audioTracks(service)
	if not audio:
		return ([], -1)
	try:
		n = int(audio.getNumberOfTracks() or 0)
	except Exception:
		n = 0
	piste = []
	for i in range(min(n, MAX_PISTE)):
		info = audio.getTrackInfo(i)
		if info is None:
			piste.append(pistaAudio(i, u"", u"", None))
			continue
		pid = None
		try:
			pid = getattr(info, "semn", None)       # a track of a home server has its number there instead of a PID
			if pid is None:
				pid = info.getPID()
		except Exception:
			pid = None
		piste.append(pistaAudio(i, limbaAudio(service, i, info.getLanguage()), info.getDescription(), pid))
	try:
		curenta = int(audio.getCurrentTrack())
	except Exception:
		curenta = -1
	return (piste, curenta)


def subtitrari(sursa, doar_tupluri=False):
	"""Active service, or InfoBar screen -> list of subtitles in common format (each with original tuple in
	"tuple"), plus fields required by the interactive display: "type" (dvb/ttx/file), "language" (human-readable
	name), "pid_sau_pagina" and "on". Speech requires doar_tupluri: same validated tracks, without
	name translation or reading the selection for the display."""
	if sursa is not None and hasattr(sursa, "subtitle_window") and hasattr(sursa, "session"):
		infobar = sursa
		service = infobar.session.nav.getCurrentService()
	else:
		infobar = None
		service = sursa
	sub = service and service.subtitle()
	lista = (sub and sub.getSubtitleList()) or []
	pornita = None if doar_tupluri else subtitrare_pornita(infobar if infobar is not None else infobarActiv())
	rezultat = []
	for tuplu in list(lista)[:MAX_SUBTITRARI]:
		s = subtitrareDinTuplu(tuplu, len(rezultat), doar_tuplu=doar_tupluri)
		if s is not None:
			if doar_tupluri:
				rezultat.append(s)
				continue
			s["tip"] = s["fel"]
			s["limba"] = numeLimba(s["limbi"][0]) if s["limbi"] else s["text"]
			s["pid_sau_pagina"] = s["pagina"] if s["fel"] == "ttx" else s["pid"]
			s["pornita"] = aceeasiSubtitrare(s["tuplu"], pornita)
			rezultat.append(s)
	return rezultat


# Streams played via dvr on HiSilicon. A service type 1 with address (eHdsFluxHttp -> eFilePushThread -> dvr: DVB-T2 from satellite
# via Hds/DabT2, IPTV type 1, Stream Relay) would stop completely if the audio decoder was turned off and on in the first second of
# playback: the playback demux would stop taking anything from the driver's TS buffer, the player would stop reading, the relay
# would drop it (AS546, Novaler 4K SE, 06.12.2026). Reproduced on ZGEMMA H8.2H Plus (HiSilicon without libreader) with a HEVC stream
# with three tracks: switching at 1 s after zap stops playback, at 2, 3, 5 s and at 25 s the same switch works. On Octagon SF8008
# (with libreader) the same switch in the first second works. On HiSilicon boards without libreader, automatic track selection is
# therefore performed on streams only at AMANARE_FLUX_MS after the track list has arrived, only if in the meantime the channel,
# tracks, and active track have remained the same (the user hasn't chosen another). Antenna channels, recordings, movies,
# and other boards remain as before.
AMANARE_FLUX_MS = 5000
LIBREADER = "/usr/bin/libreader"   # sign of HiSilicon boards with libreader (as in Components/HdsUltimaImagine.py)
_AMANATA = {"ceas": None, "date": None}


def fluxPrinDvr(refText):
	"""Reference text -> True for a type 1 service with network address ("http%3a//..." path), played by board via dvr."""
	campuri = _text(refText).split(":")
	if len(campuri) < 11 or campuri[0].strip() != "1":
		return False
	cale = campuri[10].lower()
	return "%3a//" in cale or "://" in cale


def _hisiliconFaraLibreader():
	"""HiSilicon board without libreader (ZGEMMA H8/H9, Novaler Multibox, AB-COM PULSe 4K...), where stream blocked."""
	try:
		from Components.SystemInfo import SystemInfo
		return bool(SystemInfo.get("HiSilicon")) and not os.path.exists(LIBREADER)
	except Exception:
		return False


def _amanaPista(nav, semn, index, curenta, motiv, piste, preferinte, limba, cheie):
	try:
		ceas = _AMANATA["ceas"]
		if ceas is None:
			from enigma import eTimer
			ceas = eTimer()
			ceas.callback.append(_pistaAmanata)
			_AMANATA["ceas"] = ceas
	except Exception as e:
		print("[HdsPisteLimbi] pista amanata nu se poate programa: %s" % e)
		return
	_AMANATA["date"] = (nav, semn, index, curenta, motiv, piste, preferinte, limba, cheie)
	ceas.start(AMANARE_FLUX_MS, True)
	print("[HdsPisteLimbi] sunet: pista %d din %d (%s, %s), %s, peste %d ms (flux prin dvr pe HiSilicon)" % (index + 1,
		len(piste), piste[index]["text"] or "-", piste[index]["fel"] or "-", motiv, AMANARE_FLUX_MS))


def _pistaAmanata():
	# called from eTimer (from C++): no exception leaves here
	date, _AMANATA["date"] = _AMANATA["date"], None
	if not date:
		return
	nav, semn, index, curenta, motiv, piste, preferinte, limba, cheie = date
	try:
		service = nav.getCurrentService()
		ref = nav.getCurrentlyPlayingServiceReference()
		pisteAcum, curentaAcum = pisteAudio(service)
		if (_refText(ref), tuple((p["pid"], p["fel"]) for p in pisteAcum)) != semn:
			print("[HdsPisteLimbi] sunet: alt canal sau alte piste, pista amanata nu se mai pune")
			return
		if curentaAcum != curenta:
			print("[HdsPisteLimbi] sunet: pista schimbata intre timp, pista amanata nu se mai pune")
			return
		service.audioTracks().selectTrack(index)
		print("[HdsPisteLimbi] sunet: pista %d din %d (%s, %s), %s, dupa amanare" % (index + 1, len(piste),
			piste[index]["text"] or "-", piste[index]["fel"] or "-", motiv))
		_puneCanalAudio(service, ref, canalPentruAlegere(piste, index, motiv, preferinte, limba, curenta), cheie)
	except Exception as e:
		print("[HdsPisteLimbi] pista amanata: %s" % e)


# HTTP STREAMS (eHdsFluxHttp: local relay 127.0.0.1, T2-MI streams, 1-type IPTV lists): changing audio track
# RIGHT AFTER START stops player from reading (AS546 06.12, AS645 07.12: after 9-35 MB DVR buffer no longer empties,
# picture freezes; without change same channel runs for hours). Automatic track selection on such a stream is delayed
# until stream has flowed for FLUX_ASTEAPTA_MIN_S seconds and decoder has picture (or until
# FLUX_ASTEAPTA_MAX_S for channels without picture); satellite and other players do not wait. A eTimer reads it
# (evUpdatedInfo no longer comes alone). Manual selection does not delay.
FLUX_ASTEAPTA_MIN_S = 5.0
FLUX_ASTEAPTA_MAX_S = 15.0
FLUX_PAS_MS = 1000
FLUX_ELIBERAT_S = 30.0  # After release, same reference no longer waits that many seconds.
FLUX_ELIBERARE_PROASPATA_S = 3.0  # the release call of _fluxBataie, not a later zap back
_FLUX = {"ref": None, "t0": 0.0, "ceas": None, "session": None, "gata": None, "gata_t": 0.0}


def _portReleu():
	"""Port of the local Stream Relay of the access module (17999 from the factory)."""
	try:
		from Components.config import config
		return int(config.misc.acces_streamrelay_port.value) or 17999
	except Exception:
		return 17999


def _esteFluxHttp(ref):
	"""Detect explicit local relay URLs and DVB services actually playing through Stream Relay."""
	try:
		if ref.type != 1:
			return False
		cale = _text(ref.getPath())
		if not cale:
			# Navigation keeps the DVB reference. Inspect the active route without loading the relay.
			from sys import modules
			sr = modules.get("Components.HdsStreamRelay")
			if not sr or not sr._RELEU:
				return False
			r = sr.releu()
			return bool(r._prinReleu and r._refReleu and r._refReleu == sr.cheie(ref))
		if not cale.lower().startswith("http://"):
			return False
		gazda = cale[7:].split("/", 1)[0].lower()
		return gazda in ("127.0.0.1:%d" % _portReleu(), "localhost:%d" % _portReleu())
	except Exception:
		return False


def _fluxGata(service, t):
	"""Stream has flowed long enough: minimum elapsed and picture started, or maximum elapsed."""
	if t >= FLUX_ASTEAPTA_MAX_S:
		return True
	if t < FLUX_ASTEAPTA_MIN_S:
		return False
	try:
		from enigma import iServiceInformation
		latime = service.info().getInfo(iServiceInformation.sVideoWidth)
	except Exception:
		return True  # Without enigma (PC tests) or without info: passes minimum.
	return latime is None or latime > 0 or t >= FLUX_ASTEAPTA_MAX_S


def _fluxOpresteCeas():
	ceas = _FLUX["ceas"]
	if ceas is not None:
		ceas.stop()
	_FLUX.update(ref=None, t0=0.0, session=None)


def _cheieFlux(session, ref):
	# A quick return to the same channel starts a new stream with the same reference.
	return _refText(ref), getattr(session.nav, "hdsGeneratieZap", None)


def _fluxBataie():
	# Called from eTimer (from C++): no exception escapes from here.
	try:
		session = _FLUX["session"]
		if session is None or _FLUX["ref"] is None:
			_fluxOpresteCeas()
			return
		ref = session.nav.getCurrentlyPlayingServiceReference()
		if ref is None or _cheieFlux(session, ref) != _FLUX["ref"] or not _esteFluxHttp(ref):
			_fluxOpresteCeas()
			return
		service = session.nav.getCurrentService()
		t = time.time() - _FLUX["t0"]
		if (service is None and t < FLUX_ASTEAPTA_MAX_S) or (service is not None and not _fluxGata(service, t)):
			return
		if service is None:  # Maximum elapsed and no service: nothing to select.
			_fluxOpresteCeas()
			return
		_FLUX.update(gata=_FLUX["ref"], gata_t=time.time())
		_fluxOpresteCeas()
		aplicaAudio(session, None)
	except Exception as e:
		print("[HdsPisteLimbi] alegerea amanata pe flux: %s" % e)
		_fluxOpresteCeas()


def _fluxAsteapta(session, service, ref, text=u""):
	"""True if track selection is delayed (HTTP stream just started); starts timer that retries it."""
	if not _esteFluxHttp(ref):
		return False
	k = _cheieFlux(session, ref)
	acum = time.time()
	if _FLUX["gata"] == k and acum - _FLUX["gata_t"] < FLUX_ELIBERAT_S:
		return False
	if _FLUX["ref"] != k:
		_FLUX.update(ref=k, t0=acum)
	if _fluxGata(service, acum - _FLUX["t0"]):
		_FLUX.update(ref=None, t0=0.0, gata=k, gata_t=acum)
		return False
	ceas = _FLUX["ceas"]
	if ceas is None:
		try:
			from enigma import eTimer
			ceas = eTimer()
			ceas.callback.append(_fluxBataie)
		except Exception:
			return False  # Without enigma: no delay.
		_FLUX["ceas"] = ceas
	_FLUX["session"] = session
	if not ceas.isActive():
		ceas.start(FLUX_PAS_MS, False)
		print("[HdsPisteLimbi] sunet: flux HTTP abia pornit, pista aleasa se pune dupa ce fluxul curge")
	return True


def _fluxTocmaiEliberat(k):
	"""True right after _fluxBataie released this reference (the stream already flows)."""
	return _FLUX["gata"] == k and 0 <= time.time() - _FLUX["gata_t"] < FLUX_ELIBERARE_PROASPATA_S


def aplicaAudio(session, semn=None):
	"""Called at evUpdatedInfo: choose audio track by memory and preferences. Returns track sign
	(reference + PIDs + codecs); as long as sign does not change, nothing else is done."""
	service = session.nav.getCurrentService()
	piste, curenta = pisteAudio(service)
	if not piste:
		return semn
	ref = session.nav.getCurrentlyPlayingServiceReference()
	semnNou = (_refText(ref), tuple((p["pid"], p["fel"]) for p in piste))
	if getattr(ref, "type", None) == 4097 and not _AUDIO_DATE["ptr"]:
		# JFA2112A: the language of the track that is heard can come a moment after the list: the choice is made again with it
		semnNou += (sum(1 for p in piste if p["limbi"]),)
	if semnNou == semn:
		return semn
	_AMANATA["date"] = None     # a deferred change for another channel or other tracks is no longer performed
	cheie = cheieCanal(ref)
	if len(piste) == 1 and _partiDualMono(piste[0]["text"]) is None:
		try:
			_puneCanalAudio(service, ref, CANAL_STEREO, cheie)
		except Exception as e:
			print("[HdsPisteLimbi] partea audio nu s-a putut pune: %s" % e)
		_ULTIMA["audio"] = {"cheie": cheie, "index": 0, "motiv": "canal"}
		return semnNou
	memorat = memorie().alegere(cheie).get("a") if cheie else None
	preferinte, limba = preferinteAudio(), limbaReceptor()
	index, motiv = alegePistaAudio(piste, preferinte, limba, curenta, memorat, preferaAC3())
	index = _pista51(piste, index, curenta, motiv)
	inainte = index
	index = _pistaFaraDolby(piste, index, curenta, motiv, ref)
	if index != inainte:
		motiv = "fara-dolby"
	# The local Stream Relay waits until the stream flows and shows a picture (PST0712A, AS645), on every board; the
	# other fluxes played through dvr wait AMANARE_FLUX_MS on HiSilicon without libreader (PST0612A). A relay stream
	# released by PST0712A this very moment does not wait a second time.
	if index is not None and index != curenta and _fluxAsteapta(session, service, ref, piste[index]["text"]):
		return semn
	if (index is not None and index != curenta and fluxPrinDvr(semnNou[0]) and _hisiliconFaraLibreader()
			and not _fluxTocmaiEliberat(_cheieFlux(session, ref))):
		_amanaPista(session.nav, semnNou, index, curenta, motiv, piste, preferinte, limba, cheie)
		_ULTIMA["audio"] = {"cheie": cheie, "index": index, "motiv": motiv}
		return semnNou
	audio = audioTracks(service)
	if getattr(audio, "laServer", False):
		# a stream made by the server already came with the wanted track (HdsVodServere._sunetDorit): only the user changes it, a change
		# starts the film again
		index = curenta
	if index is not None and index != curenta:
		audio.selectTrack(index)
		_sunetDupaPista(service)
		print("[HdsPisteLimbi] sunet: pista %d din %d (%s, %s), %s" % (index + 1, len(piste),
			piste[index]["text"] or "-", piste[index]["fel"] or "-", motiv))
	try:
		_puneCanalAudio(service, ref, canalPentruAlegere(piste, index, motiv, preferinte, limba, curenta), cheie)
	except Exception as e:
		print("[HdsPisteLimbi] partea audio nu s-a putut pune: %s" % e)
	_ULTIMA["audio"] = {"cheie": cheie, "index": index if index is not None else curenta, "motiv": motiv}
	return semnNou


# audio part (dual mono, see decideParte), remembered on what the kernel also keeps (cACHANNEL, servicedvb.cpp):
# - channel from lamedb (reference without path): the kernel keeps it on the service from lamedb, so we do too in piste-parti.json,
#   by channel key;
# - recording: the kernel keeps it in its .meta (written on playback stop, ~eDVBServicePlay), a different location than
#   the live channel; network stream: none, every start begins in stereo; movie from MediaPlayer: not DVB. For all these, the
#   part is remembered only while enigma2 is running, in _PARTI_FARA_CHEIE, by reference.
# _CANAL_PUS: parts set by automatic selection while enigma2 is running, also by reference. Only for channels from
# lamedb does it mean "the kernel had no way to lose it" (for a stream, it loses it at every start).
_CANAL_PUS = {}
_PARTI_FARA_CHEIE = {}


def _cheieSesiune(ref):
	return u"ref:" + _refText(ref)


def _eViu(ref):
	"""Reference without path: a DVB channel from lamedb (not a recording, not a stream, not a file)."""
	try:
		return ref is not None and not _text(ref.getPath())
	except Exception:
		return False


def _partePusa(cheie, ref):
	"""What is remembered about the audio part on the `ref` service (key = channel key or None)."""
	if cheie and _eViu(ref):
		return memoriePartilor().parte(cheie)
	return _PARTI_FARA_CHEIE.get(_cheieSesiune(ref))


def _selecteazaParte(service, n):
	canal = service and service.audioChannel()
	if not canal:
		return False
	canal.selectChannel(n)
	return True


def _puneCanalAudio(service, ref, dorit, cheie=None):
	if dorit is None:
		return
	acum = canal_audio(service)
	if acum is None:
		return
	k = _cheieSesiune(ref)
	cheieFisier = cheie if (cheie and _eViu(ref)) else None
	pus = _partePusa(cheie, ref)
	dePus, tinut = decideParte(dorit, acum, pus, cheieFisier is not None and k in _CANAL_PUS)
	if dePus is not None and _selecteazaParte(service, dePus):
		print("[HdsPisteLimbi] sunet: partea audio %s" % _NUME_PARTE.get(dePus, dePus))
	if tinut in (CANAL_STANGA, CANAL_DREAPTA):
		if dePus is not None:
			_CANAL_PUS[k] = tinut
	else:
		_CANAL_PUS.pop(k, None)
	if tinut != pus:
		if tinut == PARTE_DE_MANA:
			print("[HdsPisteLimbi] sunet: partea audio schimbata de om, nu o mai ating pe canalul acesta")
		if cheieFisier:
			memoriePartilor().pune(cheieFisier, tinut)
		elif tinut is None:
			_PARTI_FARA_CHEIE.pop(k, None)
		else:
			_PARTI_FARA_CHEIE[k] = tinut


def _tineParteDeMana(cheie, ref):
	k = _cheieSesiune(ref)
	_CANAL_PUS.pop(k, None)
	if cheie and _eViu(ref):
		return memoriePartilor().pune(cheie, PARTE_DE_MANA)
	_PARTI_FARA_CHEIE[k] = PARTE_DE_MANA
	return True


def aplicaSubtitrare(infobar, semn=None):
	"""Called at evUpdatedInfo from InfoBarSubtitleSupport: starts or stops subtitles based on memory, "never",
	and preferences. Returns the list sign (reference + subtitles); as long as it doesn't change, nothing else
	is done (so it doesn't conflict with what the user starts from the menu)."""
	_urmaresteTraducerea()
	session = infobar.session
	from Components.HdsSubtitrariCanal import aplica as aplicaIntarziereNativa
	aplicaIntarziereNativa(session)
	service = session.nav.getCurrentService()
	lista = subtitrari(service)
	ref = session.nav.getCurrentlyPlayingServiceReference()
	# The asynchronous settings save must not leave a window for evUpdatedInfo to replace speech.
	cheie = cheieCanal(ref)
	memorat_canal = memorie().alegere(cheie).get("s") if cheie else None
	ref_text = _refText(ref)
	if memorat_canal not in (None,) + VORBIRI and getattr(infobar, "_hds_vorbire_manuala", None) != ref_text:
		infobar._hds_vorbire_numai = None
	elif memorat_canal in VORBIRI:
		infobar._hds_vorbire_numai = ref_text if numaiVorbirea(memorat_canal) else None
	if cheie:
		_ascunde(ascunsaPentruVoce(memorat_canal))
	if getattr(infobar, "_hds_vorbire_manuala", None) == ref_text or memorat_canal in VORBIRI:
		if memorat_canal in VORBIRI:
			infobar._hds_vorbire_manuala = ref_text
			v = getattr(infobar, "hdsVorbire", None)
			if v is None and getattr(infobar, "hdsPistePornire", None):
				v = infobar.hdsPistePornire.vorbireAcum()
			if v:
				v.trezeste()
		if getattr(infobar, "_hds_vorbire_numai", None) == ref_text or not cheie or not postulIntai():
			_pune(infobar, None)
			return (ref_text, tuple(tuple(s["tuplu"][:4]) for s in lista))
		memorat_canal = None		# SPS2112A: the station's own subtitle first, chosen below as on any other channel
	elif cheie and not memorat_canal and vorbireaPesteTot() and not postulIntai():
		_pune(infobar, None)		# "the station's subtitle first" is off: the speech, unless a subtitle was chosen here
		return (ref_text, tuple(tuple(s["tuplu"][:4]) for s in lista))
	if ascunsaPentruVoce(memorat_canal):
		memorat_canal = None
	from Components import HdsSubtitrareLipsa
	if not memorat_canal:
		lista = [s for s in lista if HdsSubtitrareLipsa.disponibilaAutomat(s["tuplu"], _refText(ref))]
	semnNou = (_refText(ref), tuple(tuple(s["tuplu"][:4]) for s in lista))
	if semnNou == semn:
		return semn
	_subtitrareAutomata(session, ref)
	# Subtitles were not appearing on the image, neither automatically nor manually chosen (on 0.1.1 they
	# worked): on the same channel, the list grows as the kernel discovers teletext pages, so the sign changes and the choice is
	# reapplied: the subtitle (and the one chosen by the user) was turned off and on again at every increment and didn't have time
	# to render, and on a channel without subtitles in the receiver's language, it was turned off completely. Now the choice is
	# made once per channel (first non-empty list); after that, on the same channel, the module does NOT turn off and does
	# NOT change a running subtitle; it can only start one if nothing is running and preferences require it.
	# For a movie from a file (MKV, MP4, AVI), the choice waits for the subtitle list next to the movie (searched on a thread
	# in Components/HdsSubtitrariFilm.py, at most a few seconds): otherwise, a track from the movie started before would not
	# be replaced by the file in the same language. The sign remains the old one, so the next event resumes the choice.
	film = _filmSubtitrari(ref)
	if film is not None and not film.pregatit(session):
		return semn
	if film is None:
		# an internet subtitle remembered for this channel (same show) or this recording returns by itself,
		# once per service (Components/HdsSubtitrariInternet/tv.py, resumes)
		_reiaSubtitrareaDeInternet(session)
	if film is None and infobar.subtitles_enabled and esteFisierPeCanal(infobar.selected_subtitle):
		# an internet subtitle started on a channel or a recording (Components/HdsSubtitrariInternet/tv.py): automatic
		# selection does not stop or change it when the channel list changes
		return semnNou
	acelasiCanal = semn is not None and semn[0] == semnNou[0] and bool(semn[1])
	cheie = cheieCanal(ref)
	if acelasiCanal and infobar.subtitles_enabled:
		# on the same channel, an automatically set subtitle (not the remembered one) changes only once when it appears
		# later in the list:
		#  - manually remembered choice on channel (0.6.2): a teletext page found on the fly (without language, e.g., TXT
		#    777 on ZDF HD) is not in the first list, so at channel start (and after any reboot) something else was
		#    set, and the user's choice never came back, even though it was in piste-alese.json;
		#  - with translation: instead of a DVB subtitle read via OCR, the teletext or the translation language.
		# The running subtitle must be the one set automatically (a choice made by the user in the meantime remains).
		ultima = _ULTIMA["subtitrare"]
		if film is not None or not ultima or ultima.get("motiv") in ("memorat", "memorat-oprit", "internet") \
				or ultima.get("cheie") != cheie or not aceeasiSubtitrare(infobar.selected_subtitle, ultima.get("tuplu")):
			return semnNou
		try:
			ales, motiv = alegeAcum(lista, memorie().alegere(cheie).get("s") if cheie else None, service)
		except Exception as e:
			print("[HdsPisteLimbi] subtitrarea tradusa: %s" % e)
			return semnNou
		if ales is None:
			return semnNou
		if motiv != "memorat" and (ultima.get("motiv") != MOTIV_TRADUCERE_DVB or
				motiv not in (MOTIV_TRADUCERE_TINTA, MOTIV_TRADUCERE_TEXT)):
			return semnNou
		_pune(infobar, ales["tuplu"])
		print("[HdsPisteLimbi] subtitrare: %s %s, %s (in locul celei puse la pornirea canalului)" % (
			ales["text"] or "-", ales["fel"], motiv))
		_ULTIMA["subtitrare"] = {"cheie": cheie, "tuplu": ales["tuplu"], "motiv": motiv}
		return semnNou
	ales = None
	if film is not None:
		# the movie has its own memory (on the movie file, not the channel), the file next to the movie takes precedence over the track in
		# the movie for the same language, and a "forced" subtitle is chosen based on the audio language
		try:
			ales, motiv = film.alege(lista, preferinteSubtitrare(), limbaReceptor(), faraSubtitrariNiciodata(), session)
		except Exception as e:
			print("[HdsPisteLimbi] subtitrarea filmului: %s" % e)
			film = None
	if film is None:
		memorat = memorie().alegere(cheie).get("s") if cheie else None
		ales, motiv = alegeAcum(lista, memorat, service)
		if ales is None and motiv == "fara-potrivire" and _filmPeAdresa(infobar, ref):
			from Components import HdsSubtitrariFilm
			ales, motiv = HdsSubtitrariFilm.singura(lista, limbaReceptor(), service)
	dorita = ales["tuplu"] if ales else None
	if acelasiCanal and dorita is None:
		return semnNou
	if dorita is None and ultimaDinRotatie(infobar, ref_text):
		return semnNou		# the speech looks for the subtitle of the station and has put this track on this channel
	_pune(infobar, dorita)
	if ales is not None:
		print("[HdsPisteLimbi] subtitrare: %s %s, %s" % (ales["text"] or "-", ales["fel"], motiv))
	elif motiv == "memorat-oprit":
		print("[HdsPisteLimbi] subtitrare: niciuna, %s" % motiv)
	_ULTIMA["subtitrare"] = {"cheie": cheie, "tuplu": dorita, "motiv": motiv}
	if film is None and not acelasiCanal:
		_urmarestePaginaTarzie(infobar, ref, cheie, semnNou)
	return semnNou


def ultimaDinRotatie(infobar, ref_text):
	v = getattr(infobar, "hdsVorbire", None)
	pista = getattr(v, "ultima_auto", None)
	return bool(pista and getattr(v, "canal_prioritate", None) == ref_text and infobar.subtitles_enabled and
		aceeasiSubtitrare(infobar.selected_subtitle, pista))


def pusaSingura(infobar, ref):
	"""the subtitle that runs was only taken by the receiver to be translated: another one may be tried when it has no text
	(one in the language of the person stays, AS658)"""
	ultima = _ULTIMA["subtitrare"]
	return bool(ultima and ultima.get("tuplu") and ultima.get("motiv") in (MOTIV_TRADUCERE_TEXT, MOTIV_TRADUCERE_DVB) and
		ultima.get("cheie") and ultima.get("cheie") == cheieCanal(ref) and aceeasiSubtitrare(infobar.selected_subtitle, ultima.get("tuplu")))


def subtitrareAbsenta(ref_text, tuplu):
	"""Advance only an automatic choice on the same live service. Never rewrite its memory."""
	owner = infobarActiv()
	if owner is None:
		return False
	ref = owner.session.nav.getCurrentlyPlayingServiceReference()
	if (_refText(ref) != ref_text or getattr(owner, "_hds_vorbire_manuala", None) == ref_text or
			not owner.subtitles_enabled or not aceeasiSubtitrare(owner.selected_subtitle, tuplu)):
		return False
	cheie = cheieCanal(ref)
	ultima = _ULTIMA["subtitrare"]
	if ((cheie and memorie().alegere(cheie).get("s")) or not ultima or ultima.get("cheie") != cheie or
			ultima.get("motiv") in ("memorat", "memorat-oprit", "internet", "vorbire") or
			not aceeasiSubtitrare(ultima.get("tuplu"), tuplu)):
		return False
	aplicaSubtitrare(owner, None)
	if limbaTraducerii() and traducerePeCanal() and not faraSubtitrariNiciodata():
		owner._hds_vorbire_automata = ref_text
		v = getattr(owner, "hdsVorbire", None)
		if v:
			v.trezeste()
	return True


# CHOICE REMEMBERED AFTER ZAP AND STANDBY (0.6.3): the branch for the same channel above sets the user's choice when its
# page appears later in the list, but it is called only at evUpdatedInfo, and the kernel (lib/dvb/teletext.cpp) adds
# teletext pages found on the fly without any event. After a reboot, an evUpdatedInfo would come after the page (2 of 2
# on ZDF HD), but after zap and waking from standby, it would not (TXT 777 would not return). Therefore, after choosing
# on a new channel (zap, wake, start), as long as the remembered choice is not set, the list is re-read at
# PAGINA_TARZIE_MS, at most PAGINA_TARZIE_BATAI times: as soon as the page appears, it is set once. It stops at
# the set choice, at any user choice in the meantime, at another channel or standby (another service or none), and
# at the maximum time. No on-screen messages; a beat without change is a list read and comparison.
PAGINA_TARZIE_MS = 4000
PAGINA_TARZIE_BATAI = 75          # 75 x 4 s = 5 minute
_PAGINA_TARZIE = {"ceas": None, "infobar": None, "ref": None, "cheie": None, "semn": None, "batai": 0,
	"in_bataie": False}


def _ceasPaginaTarzie():
	"""the tracking eTimer, created once (None on PC, without enigma)."""
	if _PAGINA_TARZIE["ceas"] is None:
		try:
			from enigma import eTimer
			ceas = eTimer()
			ceas.callback.append(_bataiePaginaTarzie)
		except Exception:
			return None
		_PAGINA_TARZIE["ceas"] = ceas
	return _PAGINA_TARZIE["ceas"]


def _deAsteptatPagina(infobar, cheie):
	"""True as long as a subtitle is remembered on the channel (not the choice without subtitles) that is not set, and the running subtitle is
	still the one set automatically (the user hasn't chosen anything in the meantime)."""
	ultima = _ULTIMA["subtitrare"]
	if not cheie or not ultima or ultima.get("cheie") != cheie \
			or ultima.get("motiv") in ("memorat", "memorat-oprit", "internet"):
		return False
	try:
		s = memorie().alegere(cheie).get("s")
	except Exception:
		return False
	if not s or s in (OPRIT,) + VORBIRI:
		return paginaDeCautat(infobar, s, ultima)
	if infobar.subtitles_enabled:
		return not esteFisierPeCanal(infobar.selected_subtitle) and \
			aceeasiSubtitrare(infobar.selected_subtitle, ultima.get("tuplu"))
	return ultima.get("tuplu") is None


def _opresteUrmarirea(motiv=None):
	ceas = _PAGINA_TARZIE["ceas"]
	activ = _PAGINA_TARZIE["infobar"] is not None
	if ceas is not None:
		ceas.stop()
	_PAGINA_TARZIE.update(infobar=None, ref=None, cheie=None, semn=None, batai=0)
	if activ and motiv:
		print("[HdsPisteLimbi] subtitrarea tinuta minte: urmarirea oprita (%s)" % motiv)


def _urmarestePaginaTarzie(infobar, ref, cheie, semn):
	"""After choosing on a new channel: starts tracking if the remembered choice is not yet set."""
	if _PAGINA_TARZIE["in_bataie"] and _PAGINA_TARZIE["ref"] == _refText(ref):
		# channel choice made during the beat (first list was empty): tracking continues, without another term
		_PAGINA_TARZIE["semn"] = semn
		if not _deAsteptatPagina(infobar, cheie):
			_opresteUrmarirea("pusa sau nimic de asteptat")
		return
	_opresteUrmarirea()
	if not _deAsteptatPagina(infobar, cheie):
		return
	ceas = _ceasPaginaTarzie()
	if ceas is None:
		return
	_PAGINA_TARZIE.update(infobar=infobar, ref=_refText(ref), cheie=cheie, semn=semn, batai=0)
	ceas.start(PAGINA_TARZIE_MS, False)
	print("[HdsPisteLimbi] subtitrarea tinuta minte nu e inca in lista: se asteapta pagina ei")


def _bataiePaginaTarzie():
	# called from eTimer (from C++): no exception leaves here
	try:
		_bataie()
	except Exception as e:
		print("[HdsPisteLimbi] subtitrarea tinuta minte: %s" % e)
		_opresteUrmarirea("eroare")


def _bataie():
	infobar = _PAGINA_TARZIE["infobar"]
	if infobar is None:
		_opresteUrmarirea()
		return
	_PAGINA_TARZIE["batai"] += 1
	try:
		ref = infobar.session.nav.getCurrentlyPlayingServiceReference()
	except Exception:
		ref = None
	if ref is None or _refText(ref) != _PAGINA_TARZIE["ref"]:
		# another channel or standby: the new channel starts its own tracking (evUpdatedInfo)
		_opresteUrmarirea("alt serviciu")
		return
	cheie = _PAGINA_TARZIE["cheie"]
	if not _deAsteptatPagina(infobar, cheie):
		_opresteUrmarirea("alegerea omului")
		return
	_PAGINA_TARZIE["in_bataie"] = True
	try:
		semn = aplicaSubtitrare(infobar, _PAGINA_TARZIE["semn"])
	finally:
		_PAGINA_TARZIE["in_bataie"] = False
	if _PAGINA_TARZIE["infobar"] is None:
		return
	_PAGINA_TARZIE["semn"] = semn
	if not _deAsteptatPagina(infobar, cheie):
		_opresteUrmarirea("pusa")
	elif _PAGINA_TARZIE["batai"] >= PAGINA_TARZIE_BATAI:
		_opresteUrmarirea("timpul maxim")


_URMARIT_TRADUCERE = [False]


def _urmaresteTraducerea():
	"""Translation started or stopped, or its language changed (TV, web): the running channel subtitle is chosen
	again on the spot (like reaplicaAcum). Notifications are set only once."""
	if _URMARIT_TRADUCERE[0]:
		return
	_URMARIT_TRADUCERE[0] = True
	try:
		from Components import HdsTraducereSubtitrari as T
		s = T.initConfig()
		from Components.HdsPistePornire import sectiune
		for element in (s.pornit, s.limba, sectiune("hds_vorbire").intai_postul):
			element.addNotifier(_traducereSchimbata, initial_call=False)
	except Exception as e:
		print("[HdsPisteLimbi] setarile traducerii nu se pot urmari: %s" % e)


def _traducereSchimbata(element=None):
	infobar = infobarActiv()
	if infobar is not None and hasattr(infobar, "subtitle_window"):
		try:
			aplicaSubtitrare(infobar, None)
		except Exception as e:
			print("[HdsPisteLimbi] subtitrarea nu s-a putut alege dupa schimbarea traducerii: %s" % e)


def _subtitrareAutomata(session, ref):
	"""Sets the subtitle automatically when a movie starts (Components/HdsSubtitrariInternet/automat.py): if the option
	is on, it starts the 10s timer for a single attempt on the movie; with the option off (default), it does nothing."""
	try:
		from Components.HdsSubtitrariInternet import automat
		automat.noteaza(session, _refText(ref))
	except Exception as e:
		print("[HdsPisteLimbi] subtitrarea automata: %s" % e.__class__.__name__)


def _filmPeAdresa(infobar, ref):
	"""RBX2212A: a film (not a channel) played from an ordinary address, which _filmSubtitrari does not know: the player of our Movies
	and series screen, or an address that ends like a film file."""
	try:
		cale = _text(ref.getPath()) if ref is not None else u""
		if not cale.startswith("http"):
			return False
		from Components import HdsSubtitrariFilm
		return bool(getattr(infobar, "hdsFilm", False)) or HdsSubtitrariFilm.esteAdresaDeFilm(cale)
	except Exception:
		return False


def _filmSubtitrari(ref):
	"""Components.HdsSubtitrariFilm module when `ref` is a movie played from a file (MKV, MP4, AVI, ...), otherwise None
	(channel, .ts recording, stream, or module missing). A movie from a network location played via address
	(Components/HdsStocareRetea) is a movie, with subtitles downloaded next to its virtual path."""
	try:
		cale = _text(ref.getPath()) if ref is not None else u""
	except Exception:
		return None
	if not cale.startswith("/") and not cale.startswith("http"):
		return None
	try:
		from Components import HdsSubtitrariFilm
	except ImportError:
		return None
	except Exception as e:
		print("[HdsPisteLimbi] Components/HdsSubtitrariFilm.py nu se poate incarca: %s" % e)
		return None
	try:
		return HdsSubtitrariFilm if HdsSubtitrariFilm.esteFilm(cale) else None
	except Exception:
		return None


def _alegereStraina(infobar):
	"""VRT0712A: a subtitle set (or stopped) by anyone other than the speech rotation (HdsVorbireTV.puneNativa, which
	holds HdsVorbire._alegere_nativa) is no longer the rotation's, even if it is the same track it had set (the choice from
	zap, from a movie waiting for its list, reapplication after translation): the rotation keeps it."""
	import sys
	V = sys.modules.get("Components.HdsVorbire")
	if V is not None and getattr(V, "_alegere_nativa", False):
		return
	v = getattr(infobar, "hdsVorbire", None)
	if v is not None:
		v.ultima_auto = None


def _pune(infobar, dorita):
	"""Starts the desired subtitle (tuple) or stops any subtitle (None), via properties in
	InfoBarSubtitleSupport."""
	_alegereStraina(infobar)
	pornita = infobar.subtitles_enabled
	if dorita is None:
		if pornita:
			infobar.subtitles_enabled = False
		return
	if pornita and aceeasiSubtitrare(infobar.selected_subtitle, dorita):
		return
	if pornita:
		infobar.subtitles_enabled = False
	infobar.selected_subtitle = dorita
	infobar.subtitles_enabled = True


def infobarActiv(session=None):
	"""The InfoBar screen currently receiving service events (InfoBar, recording player,
	MediaPlayer), the one that has the subtitle window."""
	try:
		from Components.ServiceEventTracker import ServiceEventTracker
		for ecran in reversed(ServiceEventTracker.InfoBarStack[:ServiceEventTracker.InfoBarStackSize]):
			if hasattr(ecran, "subtitle_window"):
				return ecran
	except Exception:
		pass
	try:
		from Screens.InfoBar import InfoBar
		return InfoBar.instance
	except Exception:
		return None


def noteazaAudio(session, index):
	"""The user manually chose audio track `index` on the running service: it is remembered on the channel."""
	service = session.nav.getCurrentService()
	piste, curenta = pisteAudio(service)
	if not piste:
		# the film of a home server starts again for the chosen track: the list is that of the server
		from Components import HdsSunetServer
		lista = HdsSunetServer.pisteStiute()
		piste = [pistaAudio(i, x["limba"], HdsSunetServer.Pista(x).getDescription(), x["index"]) for i, x in enumerate(lista.sunete)] if lista else piste
	if not (0 <= index < len(piste)):
		return False
	ref = session.nav.getCurrentlyPlayingServiceReference()
	cheie = cheieCanal(ref)
	_ULTIMA["audio"] = {"cheie": cheie, "index": index, "motiv": "memorat"}
	_parteDupaPistaDeMana(service, ref, cheie, piste[index])
	if not cheie:
		return False
	return memorie().noteazaAudio(cheie, amprentaAudio(piste[index]))


def _parteDupaPistaDeMana(service, ref, cheie, pista):
	"""A regular track chosen by the user: the part set by automatic selection is removed on the spot (one set by the user
	remains). For a dual mono track chosen by the user, the part is not touched: the user chooses it."""
	if pista is None or _partiDualMono(pista.get("text")) is not None:
		return
	try:
		_puneCanalAudio(service, ref, CANAL_STEREO, cheie)
	except Exception as e:
		print("[HdsPisteLimbi] partea audio nu s-a putut pune: %s" % e)


def _subtitrariInternetTv():
	"""The internet subtitle module on the channel (Components/HdsSubtitrariInternet/tv.py), only if it is already loaded:
	without it, nothing is remembered, so it is not loaded unnecessarily for every channel."""
	import sys
	return sys.modules.get("Components.HdsSubtitrariInternet.tv")


def _reiaSubtitrareaDeInternet(session):
	tv = _subtitrariInternetTv()
	if tv is None:
		return
	try:
		tv.reia(session)
	except Exception as e:
		print("[HdsPisteLimbi] subtitrarea de pe internet nu a revenit: %s" % e)


def esteFisierPeCanal(tuplu):
	"""A subtitle file set on a DVB service (channel or .ts recording) by Components/HdsSubtitrariInternet/tv.py: (2,
	100 + i, ...). For a movie from a file, the same numbers are the files next to the movie (whoever asks knows it
	is not a movie)."""
	try:
		return bool(tuplu) and len(tuplu) > 1 and int(tuplu[0]) == 2 and int(tuplu[1]) >= 100
	except (TypeError, ValueError):
		return False


def noteazaSubtitrare(session, tuplu):
	"""The user manually started subtitle `tuplu` (or turned it off: None) on the active service."""
	import sys
	owner = infobarActiv(session)
	if owner is not None:
		owner._hds_vorbire_manuala = owner._hds_vorbire_automata = owner._hds_vorbire_numai = None
	HdsVorbireTV = sys.modules.get("Components.HdsVorbireTV")
	v = (HdsVorbireTV.activ() or HdsVorbireTV.nativa()) if HdsVorbireTV is not None else None
	if v:
		v.invalideazaNativa()
		# VRT0712A: the track chosen now is the person's, also when it is the one the speech rotation had put (the
		# remembered choice reaches the speech step only at the next read of the file, ~1 s)
		v.ultima_auto = None
		referinta = session.nav.getCurrentlyPlayingServiceReference()
		if tuplu is None:
			v.anulat = referinta.toString() if referinta is not None else ""
		v.opreste()
	ref = session.nav.getCurrentlyPlayingServiceReference()
	cheie = cheieCanal(ref)
	if cheie and esteFisierPeCanal(tuplu) and _filmSubtitrari(ref) is None:
		# the internet subtitle of a movie on a channel is not the channel's choice: for the next movie on it, it does not
		# exist (the channel list no longer has it), so it is not remembered
		_ULTIMA["subtitrare"] = {"cheie": cheie, "tuplu": tuple(tuplu), "motiv": "internet"}
		return False
	if ref is not None and not esteFisierPeCanal(tuplu) and _filmSubtitrari(ref) is None:
		# another subtitle (or none) chosen manually on the channel or recording: the internet one does not return
		# upon return
		tv = _subtitrariInternetTv()
		if tv is not None:
			tv.uitaRef(ref)
	if tuplu:
		s = None
		for x in subtitrari(session.nav.getCurrentService()):
			if aceeasiSubtitrare(x["tuplu"], tuplu):
				s = x
				break
		if s is None:
			s = subtitrareDinTuplu(tuplu)
		amprenta = amprentaSubtitrare(s)
		_ULTIMA["subtitrare"] = {"cheie": cheie, "tuplu": tuple(tuplu), "motiv": "memorat"}
	else:
		amprenta = OPRIT
		_ULTIMA["subtitrare"] = {"cheie": cheie, "tuplu": None, "motiv": "memorat-oprit"}
	# a movie from a file has no channel: the choice is remembered on the movie (Components/HdsSubtitrariFilm.py). RBX2212A: one from
	# a home server too, it has an address, but aplicaSubtitrare asks the memory of the movie, not the one of the channel
	film = _filmSubtitrari(ref)
	if film is not None:
		try:
			return film.noteazaAlegere(session, tuple(tuplu) if tuplu else None)
		except Exception as e:
			print("[HdsPisteLimbi] alegerea la film nu s-a tinut minte: %s" % e)
			return False
	if not cheie or amprenta is None:
		return False
	if _filmPeAdresa(owner, ref):
		from Components import HdsSubtitrariFilm
		HdsSubtitrariFilm.tineMinteLimba(tuple(tuplu) if tuplu else None)
	r = memorie().noteazaSubtitrare(cheie, amprenta)
	ascuns = ascunsaPentruVoce(amprenta)
	_ascunde(ascuns)
	if ascuns and owner is not None and hasattr(owner, "subtitle_window"):
		aplicaSubtitrare(owner, None)		# off on the screen: the voice goes on with the text of the station
	return r


def noteazaParteDeMana(session):
	"""The user changed the audio part (left, stereo, right) on the running service, from the sound screen: on this
	channel, automatic selection no longer touches it, until "Forget"."""
	ref = session.nav.getCurrentlyPlayingServiceReference()
	return _tineParteDeMana(cheieCanal(ref), ref)


def alegeAudioDeMana(session, index):
	"""For other screens (PID page): starts track `index` and remembers it on the channel."""
	service = session.nav.getCurrentService()
	audio = audioTracks(service)
	if not audio:
		return False
	try:
		n = int(audio.getNumberOfTracks() or 0)
		curenta = int(audio.getCurrentTrack())
	except Exception:
		return False
	if not (0 <= index < n):
		return False
	if index != curenta:
		audio.selectTrack(index)
		_sunetDupaPista(service)
	noteazaAudio(session, index)
	return True


def alegeSubtitrareDeMana(session, tuplu, infobar=None):
	"""For other screens: starts subtitle `tuplu` (from getSubtitleList) or turns them all off (None)
	and remembers the choice per channel."""
	infobar = infobar or infobarActiv(session)
	if infobar is None or not hasattr(infobar, "subtitle_window"):
		return False
	_pune(infobar, tuple(tuplu) if tuplu else None)
	noteazaSubtitrare(session, tuplu)
	return True


def stareCanal(session):
	"""For screens: what is remembered on the running channel, the last automatic choice and the audio part ("part":
	PARTE_DE_MANA if the user changed it, the part set by automatic selection, PARTE_UITATA or None)."""
	ref = session.nav.getCurrentlyPlayingServiceReference()
	cheie = cheieCanal(ref)
	return {"cheie": cheie, "memorat": memorie().alegere(cheie) if cheie else {}, "ultima": ultimaAlegere(),
		"parte": _partePusa(cheie, ref)}


def numarAlegeri():
	"""How many channels have something chosen manually: sound, subtitle, or audio part."""
	return len(set(memorie().toate()) | memoriePartilor().deMana())


def uitaAlegeri(session=None, toate=False):
	"""Deletes manual choices: of the running channel (session) or all (toate=True); the audio part changed by
	the user reverts to automatic selection. Returns how many channels were forgotten."""
	if toate:
		alegeri, parti = set(memorie().toate()), memoriePartilor().deMana()
		uitate = set()
		if alegeri and memorie().uita(None):
			uitate |= alegeri
		if parti and memoriePartilor().uitaDeMana(None):
			uitate |= parti
		return len(uitate)
	if session is None:
		return 0
	return uitaCheie(cheieCanal(session.nav.getCurrentlyPlayingServiceReference()))


def uitaCheie(cheie):
	"""For the web page: forget manual channel choices `cheie` (and manually chosen audio part). -> 0 or 1"""
	if not cheie:
		return 0
	sterse = memorie().uita(cheie)
	parti = memoriePartilor().uitaDeMana(cheie)
	return 1 if (sterse or parti) else 0


def canaleCuAlegeri():
	"""For the web page: {key: {"a": ..., "s": ... or OFF, "t": seconds, "parte_de_mana": True/False}}, on all
	channels with something chosen manually (sound, subtitle, or audio part)."""
	canale = memorie().toate()
	deMana = memoriePartilor().deMana()
	for cheie in deMana:
		canale.setdefault(cheie, {"t": 0})
	for cheie, intrare in canale.items():
		intrare["parte_de_mana"] = cheie in deMana
	return canale


# ------------------------------------------------------------------ names required by the interactive
# display The skin's interactive display (second bar, PID page) calls the module with these names. They only select
# and return the result; redrawing is requested by
# the display. manual=True = choice made by user: remembered per channel forever (and None = no subtitle).

def _refServiciu(service):
	"""Channel reference for the given service: from service.info(); if missing, the running service."""
	ref = None
	try:
		from enigma import iServiceInformation, eServiceReference
		info = service and service.info()
		text = info and info.getInfoString(iServiceInformation.sServiceref)
		if text:
			ref = eServiceReference(text)
	except Exception:
		ref = None
	if ref is None:
		try:
			import NavigationInstance
			ref = NavigationInstance.instance.getCurrentlyPlayingServiceReference()
		except Exception:
			ref = None
	return ref


def piste_audio(service):
	"""-> list of {index, codec, language, pid, started} (plus common form fields: type, text, languages, description)."""
	piste, curenta = pisteAudio(service)
	for p in piste:
		p["codec"] = p["fel"]
		p["limba"] = numeLimba(p["limbi"][0]) if p["limbi"] else p["text"]
		p["pornita"] = p["index"] == curenta
	return piste


def alege_audio(service, index, manual=True):
	"""Starts audio track `index`; manual=True remembers it on the channel. -> True/False"""
	audio = audioTracks(service)
	if not audio:
		return False
	try:
		n = int(audio.getNumberOfTracks() or 0)
		curenta = int(audio.getCurrentTrack())
	except Exception:
		return False
	if not (0 <= index < n):
		return False
	if index != curenta:
		audio.selectTrack(index)
		_sunetDupaPista(service)
	if manual:
		ref = _refServiciu(service)
		cheie = cheieCanal(ref)
		_ULTIMA["audio"] = {"cheie": cheie, "index": index, "motiv": "memorat"}
		piste = pisteAudio(service)[0]
		if index < len(piste):
			_parteDupaPistaDeMana(service, ref, cheie, piste[index])
			if cheie:
				memorie().noteazaAudio(cheie, amprentaAudio(piste[index]))
	return True


def alege_subtitrare(infobar, tuplu, manual=True):
	"""Starts subtitle `tuplu` or turns them all off (None); manual=True remembers per channel. -> True/False"""
	if infobar is None or not hasattr(infobar, "subtitle_window"):
		return False
	_pune(infobar, tuple(tuplu) if tuplu else None)
	if manual:
		noteazaSubtitrare(infobar.session, tuplu)
	return True


def subtitrare_pornita(infobar):
	"""The tuple of the subtitle started on the InfoBar screen, or None."""
	try:
		if infobar is not None and infobar.subtitles_enabled and infobar.selected_subtitle:
			return tuple(infobar.selected_subtitle)
	except Exception:
		pass
	return None


def canal_audio(service):
	"""Audio channel: 0 left, 1 stereo, 2 right; None if the service does not have it."""
	canal = service and service.audioChannel()
	if not canal:
		return None
	try:
		return int(canal.getCurrentChannel())
	except Exception:
		return None


def alege_canal_audio(service, n, manual=True):
	"""Sets the audio channel (0 left, 1 stereo, 2 right); manual=True: choice made by the user, automatic selection no
	longer touches it on this channel, until "Forget". -> True/False"""
	if isinstance(n, bool) or n not in (0, 1, 2) or not _selecteazaParte(service, n):
		return False
	if manual:
		ref = _refServiciu(service)
		_tineParteDeMana(cheieCanal(ref), ref)
	return True


def reaplicaAcum(session):
	"""After a change in settings: applies memory and preferences on the spot to the running channel."""
	try:
		aplicaAudio(session, None)
	except Exception as e:
		print("[HdsPisteLimbi] sunetul nu s-a putut alege acum: %s" % e)
	infobar = infobarActiv(session)
	if infobar is not None and hasattr(infobar, "subtitle_window"):
		try:
			aplicaSubtitrare(infobar, None)
		except Exception as e:
			print("[HdsPisteLimbi] subtitrarea nu s-a putut alege acum: %s" % e)
