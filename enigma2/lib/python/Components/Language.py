# Modified by moneasoftware.com and hdsatelit.com, 2026
import gettext
import os
import re

from Tools.Directories import SCOPE_LANGUAGE, resolveFilename

from . import language_cache

# Languages in the language list (on TV, in the startup wizard, and web interface): only those fully translated with
# all HD Satelit texts. The others remain below with their catalog (po/Makefile.am) but are not shown; a fully
# translated language is brought back by entering its code here, in one place.
LIMBI_COMPLETE = ("ro_RO", "en_EN", "de_DE", "fr_FR", "es_ES", "it_IT", "hu_HU", "cs_CZ", "pl_PL", "pt_PT", "nl_NL",
	"ru_RU", "tr_TR",
	"sk_SK", "hr_HR", "sr_YU", "sl_SI", "el_GR", "sv_SE", "da_DK", "no_NO", "fi_FI", "et_EE", "lt_LT", "lv_LV",
	"ca_AD", "is_IS", "fy_x-FY", "uk_UA", "ar_AE",
	"uz_UZ", "sq_AL", "bg_BG", "ka_GE", "zh_CN")  # UZB 14.11.2026: Uzbek (Latin), the 31-th; SQI0 25.11.2026: Albanian, the
# 32-th; BGR1 26.11.2026: Bulgarian, the 33-th; TRL1312A 13.12.2026: Georgian and Simplified Chinese, the 34-th
# and 35-th. Menu language when saved one (config.osd.language) is hidden or unknown, as in Converter/HdsLang.py
# (unknown language: English). Saved value does not change: country and track language use it further, and when its
# language enters LIMBI_COMPLETE, menus return to it automatically.
LIMBA_REZERVA = "en_EN"
# Eduard, 22.12.2026: when neither the chosen language nor English has its catalog, the menus are in English, never in the first language
# of the list and never in the Romanian texts of the code. This copy of the English catalog belongs to the main package.
ENGLEZA_REZERVA = "engleza-rezerva.mo"     # in /usr/share/enigma2

def _puneNgettext(sursa):
	"""ngettext and pgettext alongside _, as in other images: plugins call them without importing."""
	import builtins
	for nume in ("ngettext", "pgettext"):
		functie = getattr(sursa, nume, None)
		if functie is not None:
			setattr(builtins, nume, functie)


def _numeleTasteiInapoi():
	"""RBX2212A: on the remote of an Android box the key that does EXIT has only a back arrow on it: the texts that name it say so, in every
	screen and language, instead of a second copy of each text."""
	import builtins
	try:
		from boxbranding import getMachineBuild
		from Components.HdsControlere import TELECOMANDA_CU_INAPOI
		if getMachineBuild() not in TELECOMANDA_CU_INAPOI:
			return
	except Exception:
		return
	traduce = builtins.__dict__["_"]

	def cuInapoi(text):
		t = traduce(text)
		if not isinstance(t, str) or "EXIT" not in t:      # a plugin may give it None or a number: returned as before
			return t
		inapoi = traduce("Înapoi")
		# "EXIT: back" would become "Back: back"
		return re.sub(r"%s: %s\b" % ((re.escape(inapoi),) * 2), lambda _m: inapoi, t.replace("EXIT", inapoi), flags=re.I)
	builtins.__dict__["_"] = cuInapoi


# A % format specifier (with name, flags, width, precision), as in Python.
_SPECIFICATOR = re.compile(r"%(?:\(([^)]*)\))?[#0 +-]*(\*|\d+)?(?:\.(\*|\d+))?[hlL]?(.)", re.S)
_PROBA_FEL = {"d": 1, "i": 1, "o": 1, "u": 1, "x": 1, "X": 1, "c": 1, "e": 1.5, "E": 1.5, "f": 1.5, "F": 1.5,
	"g": 1.5, "G": 1.5, "s": "x", "r": "x", "a": "x"}


def _argumenteProba(text):
	"""Test arguments for the Romanian text `text` (a tuple or dictionary with one value per specifier
	type), or None when the text is not to be formatted with % (no specifiers, unknown specifiers
	like date formats %H:%M, or mixed named and unnamed)."""
	pozitionale, cu_nume = [], {}
	for m in _SPECIFICATOR.finditer(text):
		nume, latime, precizie, fel = m.groups()
		if fel == "%":
			continue
		if fel not in _PROBA_FEL:
			return None
		if nume is not None:
			cu_nume[nume] = _PROBA_FEL[fel]
			continue
		pozitionale.extend([1] * ((latime == "*") + (precizie == "*")))
		pozitionale.append(_PROBA_FEL[fel])
	if (pozitionale and cu_nume) or not (pozitionale or cu_nume):
		return None
	argumente = cu_nume if cu_nume else tuple(pozitionale)
	try:
		text % argumente
	except (TypeError, ValueError, KeyError, OverflowError):
		return None
	return argumente


def curataCatalog(catalog):
	"""Remove from a language catalog (gettext dictionary: Romanian text -> translation) translations that do not receive
	the Romanian text arguments: different order of unnamed specifiers, different type, an extra one, or an unknown
	name. With them, `_("API key %d for %s") % (1, "DeepL")` throws, and an exception from a key stops the interface
	(in Turkish, "%s için API anahtarı %d": receiver reboots on OK on the API key, forum 1589, 09.11 and 16.11.2026).
	Without the entry, the screen shows the Romanian text, but it works. Returns the removed Romanian texts. Only simple texts
	(not plural forms) and only those that are actually to be formatted; the build pipeline
	(verifica_limbi_complete.py) already stops such translations, this is a safety net for any language and any catalog."""
	scoase = []
	for text, traducere in list(catalog.items()):
		if not isinstance(text, str) or "%" not in text or not isinstance(traducere, str) or traducere == text:
			continue
		argumente = _argumenteProba(text)
		if argumente is None:
			continue
		try:
			traducere % argumente
		except (TypeError, ValueError, KeyError, OverflowError):
			# Python reads "50% grey" as "% g" and "100% arată" as "% a".
			# Only keep prose if every percent follows a digit and starts a word.
			if "% " in text and len(re.findall(r"\d% [^\W\d_]{2}", text)) == text.count("%"):
				continue
			del catalog[text]
			scoase.append(text)
	return scoase


# Catalogs already verified (id -> dictionary). gettext remembers each language's catalog and provides a copy with the same
# dictionary upon each activation, and the startup wizard activates the language on every LEFT / RIGHT: verification is done
# once per language. The dictionary kept here (gettext keeps it anyway) prevents the id from being reused.
_VERIFICATE = {}


def _verificaCatalog(catalog):
	"""curataCatalog on the activated language's gettext catalog, once per catalog; nothing happening here stops
	activation."""
	try:
		intrari = catalog._catalog
		if _VERIFICATE.get(id(intrari)) is intrari:
			return
		for text in curataCatalog(intrari):
			print("[Language] traducere fara argumentele textului, ramane textul romanesc: %r" % text)
		_VERIFICATE[id(intrari)] = intrari
	except Exception as eroare:
		print("[Language] verificarea catalogului: %s" % eroare.__class__.__name__)

# PRF0312B (03.12.2026): the language catalog was read by gettext in Python at every interface startup (~1 s on ZGEMMA
# H8.2H Plus, 9 samples of the main thread at 10 per second) and then verified by curataCatalog. Now the already
# verified catalog is kept in RAM (/tmp, a single file, lost on receiver reboot), with the .mo file signature (path,
# size, date, inode), and read with marshal; it also enters gettext memory (gettext._translations), so any other reader
# of the same catalog in the process receives the same cleaned dictionary, as before. A catalog already read by
# gettext in the process, a changed .mo (update), or multiple catalogs for the same language follow the old path.
# Translations and plural forms are the same.
CATALOG_TMP = "/tmp/hds-catalog.marshal"
_VERSIUNE_CATALOG = 2


def _pluralDinInfo(info):
	"""Plural form expression from the catalog header, as in gettext (None without header)."""
	v = (info or {}).get("plural-forms")
	if not v:
		return None
	try:
		return v.split(";")[1].split("plural=")[1]
	except IndexError:
		return None


def _catalogTinutMinte(limba, dosar, cale=None):
	"""(catalog, key): the catalog remembered for the same .mo, or (None, key) when it must be read with gettext;
	key None when not needed or cannot be remembered (already in gettext memory, without .mo or with multiple)."""
	import copy
	try:
		gasite = gettext.find("enigma2", dosar, languages=[limba], all=True)
		if len(gasite) != 1:
			return None, None
		st = os.stat(gasite[0])
		cheie = [_VERSIUNE_CATALOG, gasite[0], st.st_size, st.st_mtime_ns, st.st_ino]
		k = (gettext.GNUTranslations, os.path.abspath(gasite[0]))
	except (OSError, TypeError, ValueError):
		return None, None
	if k in gettext._translations:
		# already read in the process (e.g., signature corner, before language): gettext gives its copy, as before.
		return None, None
	try:
		import marshal
		with open(cale or CATALOG_TMP, "rb") as f:
			date = marshal.load(f)
		if not isinstance(date, tuple) or len(date) != 4 or date[0] != cheie or not isinstance(date[1], dict) or 				not isinstance(date[2], dict):
			return None, cheie
		catalog = gettext.GNUTranslations()
		catalog._catalog, catalog._info, catalog._charset = date[1], date[2], date[3]
		plural = _pluralDinInfo(date[2])
		catalog.plural = gettext.c2py(plural) if plural else (lambda n: int(n != 1))
	except Exception:
		return None, cheie
	_VERIFICATE[id(catalog._catalog)] = catalog._catalog     # verified before being remembered.
	catalog = gettext._translations.setdefault(k, catalog)
	return copy.copy(catalog), cheie


def _tineMinteCatalog(limba, cheie, catalog, cale=None):
	cale = cale or CATALOG_TMP
	try:
		import marshal
		date = marshal.dumps((cheie, catalog._catalog, catalog._info, catalog._charset))
		with open(cale + ".nou", "wb") as f:
			f.write(date)
		os.replace(cale + ".nou", cale)
	except Exception as eroare:
		print("[Language] catalogul tinut minte: %s" % eroare.__class__.__name__)
		try:
			os.remove(cale + ".nou")
		except OSError:
			pass


def cataloageDisponibile():
	"""Languages ("tr", "ro" ...) that have the catalog (po/<lang>/LC_MESSAGES/enigma2.mo) on the receiver, or None when
	the folder has no catalog (on PC, in tests): then nothing is filtered."""
	try:
		baza = resolveFilename(SCOPE_LANGUAGE, "")
		gasite = set(n for n in os.listdir(baza) if os.path.isfile(os.path.join(baza, n, "LC_MESSAGES", "enigma2.mo")))
	except Exception:
		return None
	return gasite or None


def areCatalog(lang, cataloage=None):
	"""True when the language catalog is on the receiver (or when it cannot be known). On receivers with low memory (Vu+ Solo SE) each
	language is a separate package in the feed (enigma2-hdsatelit-po-<language>): a language without a catalog is not shown in lists
	and is not activated. Defect found on 07.11.2026 (first Solo SE, Ozgur): Turkish chosen without a catalog left the translation
	empty, so HD Satelit texts appeared in Romanian (keys), basic ones in English, and the theme in Turkish."""
	if cataloage is None:
		cataloage = cataloageDisponibile()
	return cataloage is None or lang in cataloage


def _caleRezerva():
	return os.path.join(os.path.dirname(os.path.abspath(resolveFilename(SCOPE_LANGUAGE, ""))), ENGLEZA_REZERVA)


def _englezaRezerva():
	"""The English catalog kept in the main package, for a receiver whose language packages are gone."""
	try:
		with open(_caleRezerva(), "rb") as f:
			return gettext.GNUTranslations(f)
	except (OSError, ValueError, UnicodeError) as eroare:
		print("[Language] engleza de rezerva: %s" % eroare.__class__.__name__)
		return gettext.NullTranslations()


def limbiPeStick():
	"""Vu+ Solo SE with the second part (Components/HdsParteaDoua.py): languages without a catalog are placed on a stick, not
	in internal memory. On other receivers (small image, from 0.7.4: 15 languages in the image, others in the feed) a language
	without a catalog downloads itself when chosen (Components/HdsLimbaRestaurare.py)."""
	try:
		from Components.HdsLimbiFeed import optiuni
		if optiuni()["hds_limbi_feed"]:
			return False
		from Components import HdsParteaDoua as P
		return bool(P.citesteConf() and P.radacinaNand())
	except (ImportError, OSError):
		return False


def etichetaFaraCatalog():
	"""What is written after the name of a language without a catalog in the language list (menu, wizard, web)."""
	return _("(pe stick)") if limbiPeStick() else _("(se descarcă)")


def limbaInterfata():
	"""Language in which interface texts are now ("en_EN" when the saved one has no catalog or is hidden), "" before the
	first activation. The theme (Converter/HdsCommon), decimal separator (HdsGrade), and font (HdsFontInterfata) use it, not
	config.osd.language, so the whole screen is in the same language; config.osd.language remains the user's choice
	(track language, subtitles, country)."""
	try:
		a = language.activeLanguage
	except NameError:
		return ""
	return a if isinstance(a, str) else ""


class Language:
	def __init__(self):
		gettext.install('enigma2', resolveFilename(SCOPE_LANGUAGE, ""))
		_puneNgettext(gettext)
		self.activeLanguage = 0
		self.lang = {}
		self.langlist = []
		# all languages with a catalog, and hidden ones (for language_cache.py, precalcLanguageList).
		self.toate = {}
		self.toatelist = []
		# languages with a catalog on the receiver (a single read of the po folder; None = no filtering).
		self.cataloage = cataloageDisponibile()
		# FIXME make list dynamically
		# name, iso-639 language, iso-3166 country. Please don't mix language&country!
		# also, see "precalcLanguageList" below on how to re-create the language cache after you added a language
		self.addLanguage(_("English"), "en", "EN")
		self.addLanguage(_("German"), "de", "DE")
		self.addLanguage(_("Arabic"), "ar", "AE")
		self.addLanguage(_("Catalan"), "ca", "AD")
		self.addLanguage(_("Croatian"), "hr", "HR")
		self.addLanguage(_("Czech"), "cs", "CZ")
		self.addLanguage(_("Danish"), "da", "DK")
		self.addLanguage(_("Dutch"), "nl", "NL")
		self.addLanguage(_("Estonian"), "et", "EE")
		self.addLanguage(_("Finnish"), "fi", "FI")
		self.addLanguage(_("French"), "fr", "FR")
		self.addLanguage(_("Greek"), "el", "GR")
		self.addLanguage(_("Hungarian"), "hu", "HU")
		self.addLanguage(_("Lithuanian"), "lt", "LT")
		self.addLanguage(_("Latvian"), "lv", "LV")
		self.addLanguage(_("Icelandic"), "is", "IS")
		self.addLanguage(_("Italian"), "it", "IT")
		self.addLanguage(_("Norwegian"), "no", "NO")
		self.addLanguage(_("Polish"), "pl", "PL")
		self.addLanguage(_("Portuguese"), "pt", "PT")
		self.addLanguage(_("Romanian"), "ro", "RO")
		self.addLanguage(_("Russian"), "ru", "RU")
		self.addLanguage(_("Serbian"), "sr", "YU")
		self.addLanguage(_("Slovakian"), "sk", "SK")
		self.addLanguage(_("Slovenian"), "sl", "SI")
		self.addLanguage(_("Spanish"), "es", "ES")
		self.addLanguage(_("Swedish"), "sv", "SE")
		self.addLanguage(_("Turkish"), "tr", "TR")
		self.addLanguage(_("Ukrainian"), "uk", "UA")
		self.addLanguage(_("Uzbek"), "uz", "UZ")  # UZB 14.11.2026: Latin alphabet
		self.addLanguage(_("Albanian"), "sq", "AL")  # SQI0 25.11.2026
		self.addLanguage(_("Bulgarian"), "bg", "BG")  # BGR1 26.11.2026 (pepi73)
		self.addLanguage(_("Georgian"), "ka", "GE")  # TRL1312A 13.12.2026
		self.addLanguage(_("Chinese"), "zh", "CN")  # TRL1312A 13.12.2026: chineza simplificata
		self.addLanguage(_("Frisian"), "fy", "x-FY") # there is no separate country for frisian

		self.callbacks = []

	def addLanguage(self, name, lang, country):
		try:
			cheie = str(lang + "_" + country)
			self.toate[cheie] = ((_(name), lang, country))
			self.toatelist.append(cheie)
			# only fully translated languages with catalog on receiver (areCatalog)
			if cheie in LIMBI_COMPLETE and (self.cataloage is None or areCatalog(lang, self.cataloage)):
				self.lang[cheie] = self.toate[cheie]
				self.langlist.append(cheie)
		except:
			print("Language " + str(name) + " not found")

	def activateLanguage(self, index, catalogPregatit=None):
		# no catalog at all (cataloage None): on a PC nothing is filtered, on a receiver the kept English is there
		if index not in self.lang or (self.cataloage is None and os.path.isfile(_caleRezerva())):
			# hidden language (not in LIMBI_COMPLETE), no catalog on receiver or unknown: menus in the fallback language, all, not half
			# in text keys. Never the first language of the list: on H8.2H SE updated from 0.8.0 (canary, 22.12.2026) the usual
			# languages were gone and a Romanian receiver started in Arabic (_englezaRezerva).
			rezerva = LIMBA_REZERVA
			print("[Language] limba %r nu e in lista (ascunsa sau fara catalog), meniurile sunt in %s" % (index, rezerva))
			index = rezerva
		return self._activeaza(index, catalogPregatit)

	def _activeaza(self, index, catalogPregatit=None):
		# The worker's result belongs exactly to the requested language and directory.
		# gettext cache expiration does not invalidate the object already consumed there.
		if catalogPregatit is not None:
			lang = self.toate.get(index)
			if (type(catalogPregatit) is not tuple or len(catalogPregatit) != 3 or
				lang is None or catalogPregatit[0] != index or
				catalogPregatit[1] != (resolveFilename(SCOPE_LANGUAGE, ""), lang[1]) or
				not isinstance(catalogPregatit[2], gettext.GNUTranslations)):
				raise ValueError("catalog pregatit pentru alt context")
		instalat = False
		try:
			lang = self.toate[index]
			print("Activating language " + lang[0])
			dosar = resolveFilename(SCOPE_LANGUAGE, "")
			catalog, cheie = ((catalogPregatit[2], None) if catalogPregatit is not None else
				_catalogTinutMinte(lang[1], dosar))
			nou = catalog is None
			if nou:
				try:
					catalog = gettext.translation('enigma2', dosar, languages=[lang[1]])
				except OSError:
					if index != LIMBA_REZERVA:
						raise
					catalog = _englezaRezerva()
			if isinstance(catalog, gettext.GNUTranslations):
				_verificaCatalog(catalog)
			if nou and cheie is not None:
				_tineMinteCatalog(lang[1], cheie, catalog)
			catalog.install()
			_puneNgettext(catalog)
			_numeleTasteiInapoi()
			# HDS AS549 06.12.2026: language also in environment (LANGUAGE): plugins by other authors (XStreamity, WireGuard, EPGImport) translate their
			# texts with gettext.dgettext on their domain, which finds the language only from the environment; without it, they remain in English
			# even if they have the language catalog.
			os.environ["LANGUAGE"] = index
			print("[Language] LANGUAGE=%s" % index)
			self.activeLanguage = index
			instalat = True
			for x in self.callbacks:
				x()
		except:
			if catalogPregatit is not None and not instalat:
				raise
			print("Selected language does not exist!")

	def activateLanguageIndex(self, index):
		if index < len(self.langlist):
			self.activateLanguage(self.langlist[index])

	def getLanguageList(self, suplimentare=False):
		# A new catalog from a stick or feed appears without saving a non-existent language.
		self.cataloage = cataloageDisponibile()
		self.langlist = [x for x in self.toatelist if x in LIMBI_COMPLETE and
			(self.cataloage is None or areCatalog(self.toate[x][1], self.cataloage))]
		self.lang = {x: self.toate[x] for x in self.langlist}
		if suplimentare:
			# long list, on any receiver: also languages without catalog (etichetaFaraCatalog), which come from feed or,
			# on Vu+ Solo SE, from stick
			return [(x, self.toate[x]) for x in self.toatelist if x in LIMBI_COMPLETE]
		return [(x, self.lang[x]) for x in self.langlist]

	def getActiveLanguage(self):
		return self.activeLanguage
	
	def getActiveLanguageIndex(self):
		idx = 0
		for x in self.langlist:
			if x == self.activeLanguage:
				return idx
			idx += 1
		return None			

	def getLanguage(self):
		try:
			return str(self.toate[self.activeLanguage][1]) + "_" + str(self.toate[self.activeLanguage][2])
		except:
			return ''

	def addCallback(self, callback):
		self.callbacks.append(callback)

	def precalcLanguageList(self):
		# excuse me for those T1, T2 hacks please. The goal was to keep the language_cache.py as small as possible, *and* 
		# don't duplicate these strings.
		T1 = _("Please use the UP and DOWN keys to select your language. Afterwards press the OK button.")
		T2 = _("Language selection")
		l = open("language_cache.py", "w", encoding="utf-8")
		print("# -*- coding: UTF-8 -*-", file=l)
		print("LANG_TEXT = {", file=l)
		# all languages, including hidden ones: a language brought back into LIMBI_COMPLETE already has its name
		for language in self.toatelist:
			self._activeaza(language)
			print('"%s": {' % language, file=l)
			for name, lang, country in list(self.toate.values()):
				print('\t"%s_%s": "%s",' % (lang, country, _(name)), file=l)

			print('\t"T1": "%s",' % (_(T1)), file=l)
			print('\t"T2": "%s",' % (_(T2)), file=l)
			print('},', file=l)
		print("}", file=l)

language = Language()

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['Language.getLanguageList'])
