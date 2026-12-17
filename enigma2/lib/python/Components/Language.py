# Modificat de moneasoftware.com si hdsatelit.com, 2026
import gettext
import os
import re

from Tools.Directories import SCOPE_LANGUAGE, resolveFilename

from . import language_cache

# Limbile din lista de limbi (pe televizor, in asistentul de pornire si in interfata web): numai cele traduse complet,
# cu toate textele HD Satelit. Celelalte raman mai jos, cu catalogul lor (po/Makefile.am), dar nu se arata; o limba
# tradusa complet se aduce inapoi scriindu-i codul aici, intr-un singur loc.
LIMBI_COMPLETE = ("ro_RO", "en_EN", "de_DE", "fr_FR", "es_ES", "it_IT", "hu_HU", "cs_CZ", "pl_PL", "pt_PT", "nl_NL",
	"ru_RU", "tr_TR",
	"sk_SK", "hr_HR", "sr_YU", "sl_SI", "el_GR", "sv_SE", "da_DK", "no_NO", "fi_FI", "et_EE", "lt_LT", "lv_LV",
	"ca_AD", "is_IS", "fy_x-FY", "uk_UA", "ar_AE",
	"uz_UZ", "sq_AL", "bg_BG", "ka_GE", "zh_CN")  # UZB 14.11.2026: uzbeca (latin), a 31-a; SQI0 25.11.2026: albaneza, a 32-a;
# BGR1 26.11.2026: bulgara, a 33-a; TRL1312A 13.12.2026: georgiana si chineza simplificata, a 34-a si a 35-a
# Limba meniurilor cand cea salvata (config.osd.language) e ascunsa sau necunoscuta, ca in Converter/HdsLang.py
# (limba necunoscuta: engleza). Valoarea salvata nu se schimba: tara si limba pistelor o folosesc mai departe, iar cand
# limba ei intra in LIMBI_COMPLETE, meniurile revin singure in ea.
LIMBA_REZERVA = "en_EN"

def _puneNgettext(sursa):
	"""ngettext si pgettext pe langa _, ca in celelalte imagini: pluginurile le cheama fara sa le importe"""
	import builtins
	for nume in ("ngettext", "pgettext"):
		functie = getattr(sursa, nume, None)
		if functie is not None:
			setattr(builtins, nume, functie)


# Un specificator de formatare % (cu nume, stegulete, latime, precizie), ca in Python.
_SPECIFICATOR = re.compile(r"%(?:\(([^)]*)\))?[#0 +-]*(\*|\d+)?(?:\.(\*|\d+))?[hlL]?(.)", re.S)
_PROBA_FEL = {"d": 1, "i": 1, "o": 1, "u": 1, "x": 1, "X": 1, "c": 1, "e": 1.5, "E": 1.5, "f": 1.5, "F": 1.5,
	"g": 1.5, "G": 1.5, "s": "x", "r": "x", "a": "x"}


def _argumenteProba(text):
	"""Argumentele de proba pentru textul romanesc `text` (o tupla sau un dictionar cu cate o valoare de felul fiecarui
	specificator), sau None cand textul nu e unul de formatat cu % (fara specificatoare, cu specificatoare necunoscute,
	ca formatele de data %H:%M, sau cu nume si fara nume amestecate)."""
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
	"""Scoate din catalogul unei limbi (dictionarul gettext: textul romanesc -> traducerea) traducerile care nu primesc
	argumentele textului romanesc: alta ordine a specificatoarelor fara nume, alt fel, unul in plus sau un nume
	necunoscut. Cu ele, `_("Cheia API %d pentru %s") % (1, "DeepL")` arunca, iar o exceptie dintr-o tasta opreste
	interfata (in turca, „%s için API anahtarı %d”: receptorul reporneste la OK pe cheia API, forum 1589, 09.11 si
	16.11.2026). Fara intrare, ecranul arata textul romanesc, dar merge. Intoarce textele romanesti scoase. Numai textele
	simple (nu formele de plural) si numai cele care chiar sunt de formatat; poarta constructiei
	(verifica_limbi_complete.py) opreste deja asemenea traduceri, aici e plasa pentru orice limba si orice catalog."""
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
			del catalog[text]
			scoase.append(text)
	return scoase


# Cataloagele deja verificate (id -> dictionarul). gettext tine minte catalogul fiecarei limbi si da la fiecare activare
# o copie cu acelasi dictionar, iar asistentul de pornire activeaza limba la fiecare STANGA / DREAPTA: verificarea se face
# o singura data pe limba. Dictionarul tinut aici (il tine oricum si gettext) nu lasa id-ul sa fie refolosit.
_VERIFICATE = {}


def _verificaCatalog(catalog):
	"""curataCatalog pe catalogul gettext al limbii activate, o data pe catalog; nimic din ce se intampla aici nu opreste
	activarea"""
	try:
		intrari = catalog._catalog
		if _VERIFICATE.get(id(intrari)) is intrari:
			return
		for text in curataCatalog(intrari):
			print("[Language] traducere fara argumentele textului, ramane textul romanesc: %r" % text)
		_VERIFICATE[id(intrari)] = intrari
	except Exception as eroare:
		print("[Language] verificarea catalogului: %s" % eroare.__class__.__name__)

# PRF0312B (03.12.2026): catalogul limbii era citit de gettext in Python la fiecare pornire a interfetei (~1 s pe ZGEMMA
# H8.2H Plus, 9 mostre ale firului principal la 10 pe secunda) si apoi verificat de curataCatalog. Acum catalogul deja
# verificat se tine minte in RAM (/tmp, un singur fisier, pierdut la repornirea receptorului), cu semnul fisierului .mo
# (cale, marime, data, inod), si se citeste cu marshal; intra si in memoria gettext (gettext._translations), deci orice
# alt cititor al aceluiasi catalog in proces primeste acelasi dictionar curatat, ca inainte. Un catalog deja citit de
# gettext in proces, un .mo schimbat (actualizare) sau mai multe cataloage pentru aceeasi limba merg pe calea veche.
# Traducerile si formele de plural sunt aceleasi.
CATALOG_TMP = "/tmp/hds-catalog.marshal"
_VERSIUNE_CATALOG = 1


def _pluralDinInfo(info):
	"""Expresia formelor de plural din antetul catalogului, ca in gettext (None fara antet)."""
	v = (info or {}).get("plural-forms")
	if not v:
		return None
	try:
		return v.split(";")[1].split("plural=")[1]
	except IndexError:
		return None


def _catalogTinutMinte(limba, dosar, cale=None):
	"""(catalog, cheie): catalogul tinut minte pentru acelasi .mo, sau (None, cheie) cand trebuie citit cu gettext;
	cheie None cand nu e nevoie sau nu se poate tine minte (deja in memoria gettext, fara .mo sau cu mai multe)."""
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
		# deja citit in proces (de pilda coltul semnaturii, inaintea limbii): gettext da copia lui, ca inainte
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
	_VERIFICATE[id(catalog._catalog)] = catalog._catalog     # verificat inainte de a fi tinut minte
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
	"""Limbile („tr”, „ro” ...) care au catalogul (po/<lang>/LC_MESSAGES/enigma2.mo) pe receptor, sau None cand dosarul
	nu are niciun catalog (pe PC, in probe): atunci nu se filtreaza nimic."""
	try:
		baza = resolveFilename(SCOPE_LANGUAGE, "")
		gasite = set(n for n in os.listdir(baza) if os.path.isfile(os.path.join(baza, n, "LC_MESSAGES", "enigma2.mo")))
	except Exception:
		return None
	return gasite or None


def areCatalog(lang, cataloage=None):
	"""True cand catalogul limbii e pe receptor (sau cand nu se poate sti). Pe receptoarele cu memorie mica (Vu+ Solo SE)
	fiecare limba e un pachet separat in feed (enigma2-hdsatelit-po-<limba>): o limba fara catalog nu se arata in liste
	si nu se activeaza. Defectul gasit pe 07.11.2026 (primul Solo SE, Ozgur): turca aleasa fara catalog lasa traducerea
	goala, deci textele HD Satelit ieseau in romana (cheile), cele de baza in engleza, iar tema in turca."""
	if cataloage is None:
		cataloage = cataloageDisponibile()
	return cataloage is None or lang in cataloage


def limbiPeStick():
	"""Vu+ Solo SE cu partea a doua (Components/HdsParteaDoua.py): limbile fara catalog se pun pe stick, nu in memoria
	interna. Pe celelalte receptoare (imaginea mica, de la 0.7.4: 15 limbi in imagine, celelalte in feed) o limba fara
	catalog se descarca singura cand e aleasa (Components/HdsLimbaRestaurare.py)."""
	try:
		from Components.HdsLimbiFeed import optiuni
		if optiuni()["hds_limbi_feed"]:
			return False
		from Components import HdsParteaDoua as P
		return bool(P.citesteConf() and P.radacinaNand())
	except (ImportError, OSError):
		return False


def etichetaFaraCatalog():
	"""Ce se scrie dupa numele unei limbi fara catalog in lista limbilor (meniu, asistent, web)."""
	return _("(pe stick)") if limbiPeStick() else _("(se descarcă)")


def limbaInterfata():
	"""Limba in care sunt textele interfetei acum („en_EN” cand cea salvata nu are catalog sau e ascunsa), "" inainte de
	prima activare. Tema (Converter/HdsCommon), separatorul zecimal (HdsGrade) si fontul (HdsFontInterfata) o folosesc pe
	ea, nu config.osd.language, ca tot ecranul sa fie in aceeasi limba; config.osd.language ramane alegerea omului
	(limba pistelor, a subtitrarilor, tara)."""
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
		# toate limbile cu catalog, si cele ascunse (pentru language_cache.py, precalcLanguageList)
		self.toate = {}
		self.toatelist = []
		# limbile cu catalog pe receptor (o singura citire a dosarului po; None = nu se filtreaza)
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
		self.addLanguage(_("Uzbek"), "uz", "UZ")  # UZB 14.11.2026: alfabetul latin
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
			# numai limbile traduse complet si cu catalogul pe receptor (areCatalog)
			if cheie in LIMBI_COMPLETE and (self.cataloage is None or areCatalog(lang, self.cataloage)):
				self.lang[cheie] = self.toate[cheie]
				self.langlist.append(cheie)
		except:
			print("Language " + str(name) + " not found")

	def activateLanguage(self, index, catalogPregatit=None):
		if index not in self.lang:
			# limba ascunsa (nu e in LIMBI_COMPLETE), fara catalog pe receptor sau necunoscuta: meniurile in limba de
			# rezerva (sau in prima limba cu catalog, daca nici ea nu e), toate, nu jumatate in cheile textelor
			rezerva = LIMBA_REZERVA if LIMBA_REZERVA in self.lang else (self.langlist[0] if self.langlist else LIMBA_REZERVA)
			print("[Language] limba %r nu e in lista (ascunsa sau fara catalog), meniurile sunt in %s" % (index, rezerva))
			index = rezerva
		return self._activeaza(index, catalogPregatit)

	def _activeaza(self, index, catalogPregatit=None):
		# Rezultatul lucratorului apartine exact limbii si directorului cerute.
		# Expirarea cacheului gettext nu invalideaza obiectul deja consumat acolo.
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
				catalog = gettext.translation('enigma2', dosar, languages=[lang[1]])
			_verificaCatalog(catalog)
			if nou and cheie is not None:
				_tineMinteCatalog(lang[1], cheie, catalog)
			catalog.install()
			_puneNgettext(catalog)
			# HDS AS549 06.12.2026: limba si in mediu (LANGUAGE): pluginurile altor autori (XStreamity, WireGuard, EPGImport)
			# isi traduc textele cu gettext.dgettext pe domeniul lor, care afla limba numai din mediu; fara ea raman in
			# engleza desi au catalogul limbii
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
		# Un catalog nou de pe stick sau din feed apare fara a salva o limba inexistenta.
		self.cataloage = cataloageDisponibile()
		self.langlist = [x for x in self.toatelist if x in LIMBI_COMPLETE and
			(self.cataloage is None or areCatalog(self.toate[x][1], self.cataloage))]
		self.lang = {x: self.toate[x] for x in self.langlist}
		if suplimentare:
			# lista lunga, pe orice receptor: si limbile fara catalog (etichetaFaraCatalog), care vin din feed sau,
			# pe Vu+ Solo SE, de pe stick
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
			return str(self.lang[self.activeLanguage][1]) + "_" + str(self.lang[self.activeLanguage][2])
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
		# toate limbile, si cele ascunse: o limba adusa inapoi in LIMBI_COMPLETE isi are deja numele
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

# Duratele de pornire separa asteptarea de CPU, fara texte sau argumente private.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['Language.getLanguageList'])
