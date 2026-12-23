# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsLocul.py - antenna location (house latitude and longitude): a single source for the USALS motor.
#
# Until 0.2.4 the USALS motor worked with 45,300 N / 23,270 E (default values from NimManager.py) when the location was not
# written in Tuner settings. Anyone living elsewhere received a wrongly rotated antenna, without any sign.
#
# What the module does:
#   - config.hds_locul is the unique location (thousandths of a degree, north and east positive) and says if it is established;
#   - The copies read by the kernel (config.Nims[N] in simple mode and config.Nims[N].advanced.lnb[M] with DiSEqC 1.2,
#     NimManager.SecConfigure -> sec.cpp, USALS calculation) are written only by this module: all at the chosen
#     location; at boot and for a new LNB with DiSEqC 1.2, only those that have no location key in settings.
#   - migration, only once, at the first boot of the version that brings it (flag: config.hds_locul.migrated in settings;
#     FISIER_SEMN is just a note on disk): where a tuner has a motor and location keys are missing from settings, the old
#     values (OLD) are written explicitly, so the antenna moves exactly as before. Without a motor, the location remains
#     unset. A 0.2.4 settings copy put back after migration (same fingerprint, so same receiver, which used the old values)
#     brings settings without the flag: migration is done again and the location remains the previous one;
#   - With the location unset, SecConfigure does not provide the kernel with satellites requiring USALS calculation: no path (zap,
#     recording, scan, "Go to satellite") can rotate the antenna based on an invented location. Steps, continuous movement, stored
#     positions, and limits do not need a location and work as before.
#   - countries and cities (from GeoNames, CC BY 4.0): everyone from 0.8.0, with the country name in the menu
#     language (tariAfisate) and search by letters (match). Countries are in Components/HdsLocuriDate.py (their names are
#     msgid), cities (~76.000 from 0.8.0, LOC2) in FISIER_ORASE, read only when someone asks for a country's cities;
#   - the location found by internet address (Components/HdsLoculInternet.py) also enters through set(), with source
#     SURSA_INTERNET; with motor only after confirmation, without motor automatically (LOC2): as long as the
#     human has not chosen a city or coordinates (automatic()), the receiver finds the location itself at boot and when opening
#     the screen; without internet it remains the last known location. A city or coordinates chosen by the human stop this ("chosen"
#     mode), "Find location by internet" starts it again ("internet" mode);
#   - open screens learn of a new location (written from the TV or web page) through laSchimbare(): seteaza() notifies its
#     subscribers after the location is written.
#
# On import, nothing from enigma is touched: config, configfile, and nimmanager are taken into functions, so that PC tests
# can place fake objects.
import json
import os
import unicodedata

FISIER_SEMN = "/etc/enigma2/hds-locul-migrat"
# Motor position remembered between boots (Components/HdsMotorPozitie.py): sign that the motor has been used.
FISIER_POZITII = "/etc/enigma2/hds-motor-pozitie.json"

CAMPURI = ("latitude", "latitudeOrientation", "longitude", "longitudeOrientation")
# Default values up to 0.2.4 (NimManager.py, ConfigFloat [45,300] and [23,270], "north" and "east"), in the form written
# in settings; written only during migration, only where the key is missing.
VECHI = {"latitude": "45.300", "latitudeOrientation": "north", "longitude": "23.270", "longitudeOrientation": "east"}

SURSA_TABEL = "tabel"
SURSA_MANA = "mana"
SURSA_MIGRARE = "migrare"
SURSA_TUNER = "tuner"
SURSA_INTERNET = "internet"

ATRIBUIRE = "GeoNames (geonames.org), CC BY 4.0"
LAT_MAX = 90000
LON_MAX = 180000


def N_(text):
	return text


def _t(text):
	"""the enigma2 translation (the _ function from builtins), or the text itself on PC"""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


MESAJ_FARA_LOC = N_("Locul antenei nu e stabilit, deci motorul nu știe încotro să rotească antena. Alege țara și orașul sau scrie coordonatele, apoi încearcă din nou.")
MESAJ_MISCARE = N_("Antena se rotește acum. Locul se schimbă după ce se oprește motorul.")
MESAJ_INREGISTRARE = N_("O înregistrare folosește acum tunerul. Locul se schimbă după ce se termină.")
MESAJ_LIMITE = N_("Latitudinea se scrie între 0 și 90 de grade, longitudinea între 0 și 180 de grade.")
MESAJ_ORAS = N_("Orașul ales nu e în tabel.")
# Location written by hand far from the receiver's country, with a close variant (swapped hemispheres or swapped latitude and
# longitude): the prompt on the TV and web page; "Yes" writes the variant, "No" writes what was written (satellite below the
# horizon from the antenna's location: same calculation as the kernel, Components/DishMath.py): without a USALS command towards it.
MESAJ_SUB_ORIZONT = N_("Din locul antenei (%(loc)s), satelitul %(sat)s e sub orizont, deci motorul nu rotește antena spre el. Verifică Locul antenei: emisfera (Nord sau Sud) și partea față de Greenwich (Est sau Vest).")
MESAJ_DEPARTE = N_("Locul scris (%(scris)s) e departe de %(tara)s. Verifică emisferele, ordinea coordonatelor și cifrele gradelor. Salvez varianta %(propus)s?")
# ANT0712A (request: "Move what you want", no questions): instead of the prompt above, an information line;
# the variant saves itself only when proven (locScris), otherwise what was written is saved
MESAJ_DEPARTE_ALES = N_("Am salvat %(propus)s în loc de %(scris)s: locul scris e departe de %(tara)s, iar varianta cu emisferele sau coordonatele schimbate e lângă locul de până acum.")
MESAJ_DEPARTE_INFO = N_("Locul scris (%(scris)s) e departe de %(tara)s. Dacă antena nu nimerește sateliții, verifică emisferele, ordinea coordonatelor și cifrele gradelor (poate %(propus)s).")
TEXT_NESTABILIT = N_("nestabilit")
TEXT_MANA = N_("scris de mână")
TEXT_MIGRARE = N_("from previous settings")


def jurnal(text):
	print("[HdsLocul] %s" % text)


# ---------------------------------------------------------------- settings

def initConfig():
	"""config.hds_locul (created once). The subsection binds to config before the fields, so each field takes its
	value from settings (config.py, ConfigSubsection.__setattr__)."""
	from Components.config import config, ConfigSubsection, ConfigYesNo, ConfigInteger, ConfigText
	if "hds_locul" in config.content.items:
		return config.hds_locul
	config.hds_locul = ConfigSubsection()
	s = config.hds_locul
	s.stabilit = ConfigYesNo(default=False)
	s.lat = ConfigInteger(default=0, limits=(-LAT_MAX, LAT_MAX))
	s.lon = ConfigInteger(default=0, limits=(-LON_MAX, LON_MAX))
	s.tara = ConfigText(default="", fixed_size=False)
	s.oras = ConfigText(default="", fixed_size=False)
	s.sursa = ConfigText(default="", fixed_size=False)
	s.migrat = ConfigYesNo(default=False)
	# "" = the human has not chosen anything yet (see automatic()), MOD_INTERNET = location by internet, MOD_ALES = chosen by human
	s.mod = ConfigText(default="", fixed_size=False)
	return s


MOD_INTERNET = "internet"
MOD_ALES = "ales"


def automat():
	"""True when the location is found automatically via internet: the user chose "Find location via internet" (internet mode) or has
	not chosen anything yet and the location is unset or still from the internet. A location from the table, written by hand, or remaining
	from previous tuner settings (migration, tuner) is the user's: an update does not silently move an antenna that is working."""
	try:
		s = initConfig()
		mod = s.mod.value
		if mod == MOD_INTERNET:
			return True
		if mod == MOD_ALES:
			return False
		return not s.stabilit.value or s.sursa.value in ("", SURSA_INTERNET)
	except Exception as e:
		jurnal("felul locului nu se poate citi: %r" % (e,))
		return False


def alegeInternet():
	"""The user chose "Find location via internet": from now on, the location is found automatically (also at boot)."""
	try:
		s = initConfig()
		if s.mod.value != MOD_INTERNET:
			s.mod.value = MOD_INTERNET
			s.mod.save()
			_salveazaSettings()
	except Exception as e:
		jurnal("felul locului nu se poate scrie: %r" % (e,))


def stabilit():
	try:
		return bool(initConfig().stabilit.value)
	except Exception as e:
		jurnal("starea locului nu se poate citi: %r" % (e,))
		return False


def locul():
	"""(latitude, longitude) in thousandths of a degree, north and east positive; None when the location is not set."""
	try:
		s = initConfig()
		if not s.stabilit.value:
			return None
		return int(s.lat.value), int(s.lon.value)
	except Exception as e:
		jurnal("locul nu se poate citi: %r" % (e,))
		return None


def grade():
	"""(latitude, longitude) in degrees, north and east positive; None when the location is not set."""
	l = locul()
	if l is None:
		return None
	return l[0] / 1000.0, l[1] / 1000.0


def stare():
	"""Everything needed by screens and the web page (when settings cannot be read: unset)."""
	l = locul()
	rez = {"stabilit": l is not None, "tara": "", "tara_nume": "", "oras": "", "sursa": "", "lat": None, "lon": None,
		"text": textLoc(), "coordonate": ""}
	if l is None:
		return rez
	rez.update(lat=l[0] / 1000.0, lon=l[1] / 1000.0, coordonate=textCoordonate(l[0], l[1]))
	try:
		s = initConfig()
		rez.update(tara=s.tara.value, tara_nume=_t(numeTara(s.tara.value)) if numeTara(s.tara.value) else "",
			oras=s.oras.value, sursa=s.sursa.value,
			coordonate=textCoordonate(l[0], l[1], _zecimale(s.sursa.value)))
	except Exception as e:
		jurnal("locul nu se poate citi: %r" % (e,))
	return rez


# ---------------------------------------------------------------- texts

def _zecimale(sursa):
	return 2 if sursa in (SURSA_TABEL, SURSA_INTERNET) else 3


_HDS_GRADE = []


def _grade_():
	"""Components/HdsGrade.py, searched only once (a failed import costs as much as dozens of list lines)."""
	if not _HDS_GRADE:
		try:
			from Components import HdsGrade
		except ImportError:  # on PC, in tests, Components is actually the module folder.
			import HdsGrade
		_HDS_GRADE.append(HdsGrade)
	return _HDS_GRADE[0]


def textCoordonate(lat_mii, lon_mii, zecimale=2, cod=None):
	"""„44,43 N, 26,11 E" in Romanian (V for west, as in Antenna setup), „44.43 N, 26.11 W" in English: the letters and
	decimal separator of the menu language, from Components/HdsGrade.py, as satellite positions and page /antenna/locul. `cod`
	(language, HdsGrade.language()) is given once for a long list (LOC2: USA has ~8.600 locations)"""
	return _grade_().coordonate(int(lat_mii) / 1000.0, int(lon_mii) / 1000.0, zecimale, cod)


def textCoordonateLista(orase_):
	"""the written coordinates of each city from [(name, lat_mii, lon_mii)], with the language found only once"""
	try:
		cod = _grade_().limba()
	except Exception:
		cod = None
	return [textCoordonate(lat, lon, 2, cod) for _nume, lat, lon in orase_]


def textOrase(orase_):
	"""[(text shown in list, name)] for a country's cities: names and coordinates."""
	return [(u"%s   (%s)" % (o[0], text), o[0]) for o, text in zip(orase_, textCoordonateLista(orase_))]


def textLoc():
	""""Bucharest, Romania (44,43 N, 26,11 E)"; "44,430 N, 26,100 E (entered manually)"; "unset\""""
	try:
		s = initConfig()
	except Exception:
		return _t(TEXT_NESTABILIT)
	l = locul()
	if l is None:
		return _t(TEXT_NESTABILIT)
	sursa = s.sursa.value
	coordonate = textCoordonate(l[0], l[1], _zecimale(sursa))
	if sursa in (SURSA_TABEL, SURSA_INTERNET) and s.oras.value:
		# A country not in the table (location via internet) is shown with its code; name, in the menu language.
		tara = numeTaraAfisat(s.tara.value)
		loc = "%s, %s" % (s.oras.value, tara) if tara else s.oras.value
		return "%s (%s)" % (loc, coordonate)
	if sursa in (SURSA_MIGRARE, SURSA_TUNER):
		return "%s (%s)" % (coordonate, _t(TEXT_MIGRARE))
	return "%s (%s)" % (coordonate, _t(TEXT_MANA))


# ---------------------------------------------------------------- countries and cities table

_ORDINE = u"aăâbcdefghiîjklmnopqrsștțuvwxyz"
_RANG = dict((c, i) for i, c in enumerate(_ORDINE))
# s and t with cedilla (old form, from pre-Unicode 3 fonts) are the Romanian letters with comma.
_CEDILA = {u"ş": u"ș", u"Ş": u"Ș", u"ţ": u"ț", u"Ţ": u"Ț"}
_LIGATURI = {u"ß": u"ss", u"æ": u"ae", u"œ": u"oe", u"ø": u"o", u"ł": u"l", u"đ": u"d", u"ð": u"d", u"ı": u"i",
	u"þ": u"th"}


def nfc(text):
	return unicodedata.normalize("NFC", text or u"")


def curata(text):
	"""NFC form, with ș and ț with comma (Romanian texts; in Turkish the cedilla is correct, so city names remain as they are in the
	table)."""
	text = unicodedata.normalize("NFC", text or u"")
	return u"".join(_CEDILA.get(c, c) for c in text)


def cheieRomaneasca(text):
	"""Sorting key according to the Romanian alphabet: a ă â b ... i î ... s ș t ț ... z. Letters of other languages with
	signs (é, ö, ç, ł...) stay at their base letter and follow it only when the rest is identical. Spaces, hyphens,
	apostrophes, and parentheses do not count in the first comparison; digits come before letters."""
	primar, secundar = [], []
	for c in curata(text).lower():
		if c in _RANG:
			primar.append(_RANG[c])
			secundar.append(0)
			continue
		if c in _LIGATURI:
			for x in _LIGATURI[c]:
				primar.append(_RANG[x])
				secundar.append(1)
			continue
		if c.isdigit():
			primar.append(-10 + (int(c) if c in u"0123456789" else 0))
			secundar.append(0)
			continue
		baza = unicodedata.normalize("NFD", c)[0]
		if baza in _RANG:
			primar.append(_RANG[baza])
			secundar.append(1 + sum(ord(x) for x in unicodedata.normalize("NFD", c)[1:]) % 1000)
	return (primar, secundar, text)


def _date():
	from Components import HdsLocuriDate
	return HdsLocuriDate


_cache = {}


def tari():
	"""[(code, name)] in Romanian alphabetical order."""
	if "tari" not in _cache:
		_cache["tari"] = sorted(((cod, nfc(nume)) for cod, nume in _date().TARI), key=lambda t: cheieRomaneasca(t[1]))
	return list(_cache["tari"])


def numeTara(cod):
	for c, nume in tari():
		if c == cod:
			return nume
	return ""


# Everyone (LOC1, 26.11.2026; lme, Canada, LinuxSat 163972: "Canada & us are not even listed in the dish location menu"):
# the table now has every country with cities in GeoNames (~245) and ~2900 cities, so lists are shown with the country name
# in the menu language, in the alphabetical order of that name, and can be searched by letters (Screens/HdsLocul.py,
# HdsLoculAlegere; /antenna/location page).

def _limbaMeniului():
	try:
		from Components import HdsGrade
	except ImportError:  # on PC, in tests, Components is actually the module folder.
		try:
			import HdsGrade
		except ImportError:
			return "ro"
	try:
		return (HdsGrade.limba() or "ro")[:2].lower()
	except Exception:
		return "ro"


def faraSemne(text):
	"""the text for search: lowercase, no signs (ă->a, é->e, ß->ss), no spaces, hyphens and apostrophes, so
	"sao", "São" and "SAO" match; letters of other alphabets remain (Cyrillic, Greek). Remembered: a large
	country's list (USA, ~8.600 cities) is filtered at every keypress."""
	try:
		return _faraSemneTinut[text]
	except (KeyError, TypeError):
		pass
	rez = _faraSemne(text)
	if isinstance(text, str):
		if len(_faraSemneTinut) >= 30000:
			_faraSemneTinut.clear()
		_faraSemneTinut[text] = rez
	return rez


_faraSemneTinut = {}


def _faraSemne(text):
	# A single NFD decomposition on the whole text (LOC2: several times faster on long lists than letter by letter).
	t = curata(text).lower()
	if not t.isascii():
		t = u"".join(_LIGATURI.get(c, c) for c in t)
		t = unicodedata.normalize("NFD", t)
		return u"".join(x for x in t if x.isalnum() and unicodedata.category(x) != "Mn")
	return u"".join(x for x in t if x.isalnum())


def potriveste(nume, cautat):
	"""True if the searched letters (without signs) are in the name; an empty text matches everything."""
	c = faraSemne(cautat)
	return not c or c in faraSemne(nume)


def filtreaza(randuri, cautat, nume=lambda r: r):
	"""rows whose name (`nume` function) contains the searched letters: first those whose name starts with them, then those
	with a word that starts with them ("york" -> "New York City"), then the rest, each group in the order from before (from 0.8.0
	a country's list also has thousands of locations: "mont" in Canada gives first Mont-Laurier, Montmagny, Montréal...,
	then Deux-Montagnes, then Edmonton)"""
	c = faraSemne(cautat)
	if not c:
		return list(randuri)
	intai, cuvant, apoi = [], [], []
	for r in randuri:
		n = nume(r)
		f = faraSemne(n)
		if c not in f:
			continue
		if f.startswith(c):
			intai.append(r)
		elif any(faraSemne(x).startswith(c) for x in curata(n).replace("-", " ").split()):
			cuvant.append(r)
		else:
			apoi.append(r)
	return intai + cuvant + apoi


def cheieAfisare(text, limba=None):
	"""Sorting key of a shown name: Romanian alphabet in Romanian, otherwise letters without signs."""
	if (limba or _limbaMeniului()) == "ro":
		return cheieRomaneasca(text)
	return (faraSemne(text), text)


def numeTaraAfisat(cod):
	"""Country name in the menu language (translation of the Romanian name from the table); code when the country is not in the table."""
	nume = numeTara(cod)
	return _t(nume) if nume else (cod or "")


def tariAfisate():
	"""[(code, name in menu language)] in alphabetical order of the shown name."""
	limba = _limbaMeniului()
	lista = [(cod, nfc(_t(nume))) for cod, nume in tari()]
	return sorted(lista, key=lambda t: cheieAfisare(t[1], limba))


def taraImplicita():
	"""Country chosen previously in lists: the one chosen last time, otherwise the country of the menu language, if in the table."""
	try:
		tara = initConfig().tara.value
		if tara and numeTara(tara):
			return tara
	except Exception:
		pass
	try:
		from Components import NimManager
		tara = NimManager.taraReceptorului()
		if tara and numeTara(tara):
			return tara
	except Exception:
		pass
	return ""


# Cities (LOC2, 26.11.2026; until then 35 cities in Canada and 122 in USA, too few): all settlements of at least
# 5000 inhabitants from GeoNames, plus capitals and seats (PPLA, PPLA2) no matter how small, ~76.000. As Python tuples
# it would be >10 MB in memory and ~2 MB of .py loaded at first use, so they stay in a gzip file (~0,7 MB) made by
# scripts/locations/genereaza_locuri.py: header has "#..." lines and one "#index CC,start,end;..." (bytes of each country
# after header), then, country by country, "name<TAB>lat<TAB>lon" lines (hundredths of a degree), already in Romanian
# alphabetical order. It is read only when someone asks for a country's cities; in memory remain only the cities of the
# last TARI_TINUTE countries, not everyone.
FISIER_ORASE = "/usr/share/enigma2/hds-locuri.tsv.gz"
TARI_TINUTE = 3


def caleOrase():
	"""City file: the one in the image, otherwise (on PC, in tests) data/ from the source tree."""
	if os.path.exists(FISIER_ORASE):
		return FISIER_ORASE
	aici = os.path.dirname(os.path.abspath(__file__))
	for sus in (("..", "..", ".."), ("..", "..")):
		cale = os.path.normpath(os.path.join(aici, *(sus + ("data", "hds-locuri.tsv.gz"))))
		if os.path.exists(cale):
			return cale
	return FISIER_ORASE


def _citesteOrase(cod, cale=None):
	"""[(name, lat_mii, lon_mii)] of country `cod` from the cities file, in file order; [] when missing"""
	import gzip
	try:
		with gzip.open(cale or caleOrase(), "rb") as f:
			date = f.read()
	except (IOError, OSError, EOFError) as e:
		jurnal("orasele nu se pot citi: %r" % (e,))
		return []
	i, index = 0, {}
	while date.startswith(b"#", i):
		j = date.find(b"\n", i)
		if j < 0:
			return []
		rand = date[i:j]
		if rand.startswith(b"#index "):
			for bucata in rand[7:].decode("ascii").split(";"):
				c, a, b = bucata.split(",")
				index[c] = (int(a), int(b))
		i = j + 1
	if cod not in index:
		return []
	a, b = index[cod]
	rez = []
	for rand in date[i + a:i + b].decode("utf-8").split("\n"):
		if not rand:
			continue
		nume, lat, lon = rand.split("\t")
		rez.append((nume, int(lat) * 10, int(lon) * 10))
	return rez


def toateOrasele(cale=None):
	"""(code, name, lat_mii, lon_mii) for every city in the world, from a single file read, without keeping them
	all in memory (nearest city when country is not in table, HdsLoculInternet.pentruLista)"""
	import gzip
	try:
		with gzip.open(cale or caleOrase(), "rb") as f:
			date = f.read()
	except (IOError, OSError, EOFError) as e:
		jurnal("orasele nu se pot citi: %r" % (e,))
		return
	i, index = 0, []
	while date.startswith(b"#", i):
		j = date.find(b"\n", i)
		if j < 0:
			return
		if date.startswith(b"#index ", i):
			index = [x.split(",") for x in date[i + 7:j].decode("ascii").split(";")]
		i = j + 1
	for cod, a, b in index:
		for rand in date[i + int(a):i + int(b)].decode("utf-8").split("\n"):
			if rand:
				nume, lat, lon = rand.split("\t")
				yield cod, nume, int(lat) * 10, int(lon) * 10


_tinute = []


def orase(cod):
	"""[(name, lat_mii, lon_mii)] of country `cod`, in Romanian alphabetical order"""
	cheie = "orase-" + str(cod)
	if cheie not in _cache:
		_cache[cheie] = _citesteOrase(cod)
		_tinute.append(cheie)
		while len(_tinute) > TARI_TINUTE:
			_cache.pop(_tinute.pop(0), None)
	return list(_cache[cheie])


def gasesteOras(cod, nume):
	"""(lat_mii, lon_mii) or None"""
	nume = nfc(nume)
	for n, lat, lon in orase(cod):
		if n == nume:
			return lat, lon
	return None


# ---------------------------------------------------------------- copies from config.Nims

def _camp(sectiune, nume):
	try:
		return sectiune.content.items.get(nume)
	except AttributeError:
		return None


def _valoare(sectiune, nume, implicit=None):
	el = _camp(sectiune, nume)
	try:
		return el.value if el is not None else implicit
	except Exception:
		return implicit


def _esteFloat(el):
	from Components.config import ConfigFloat
	return isinstance(el, ConfigFloat)


def grupuriConfig():
	"""[(name, section, motor)] for each location in config.Nims where coordinates reside: the satellite tuner itself
	(simple mode; fields exist on any DVB-S tuner) and every advanced LNB that has them (DiSEqC 1.2). `motor` = the
	tuner actually sends motor commands from these coordinates (simple "positioner"; LNB 1.2 used by a satellite)."""
	from Components.config import config
	rez = []
	nims = config.content.items.get("Nims")
	if nims is None:
		return rez
	for slot in range(len(nims)):
		nim = nims[slot]
		if not _esteFloat(_camp(nim, "latitude")):
			continue
		mod = _valoare(nim, "configMode", "nothing")
		rez.append(("config.Nims.%d" % slot, nim, mod == "simple" and _valoare(nim, "diseqcMode") == "positioner"))
		avansat = _camp(nim, "advanced")
		lnburi = _camp(avansat, "lnb") if avansat is not None else None
		if lnburi is None:
			continue
		folosite = set()
		sateliti = _camp(avansat, "sat")
		for _orbital, sat in (list(sateliti.items()) if sateliti is not None else []):
			try:
				folosite.add(int(sat.lnb.value))
			except Exception:
				continue
		for numar in sorted(lnburi.keys()):
			sectiune = lnburi[numar]
			if not _esteFloat(_camp(sectiune, "latitude")):
				continue
			motor = mod == "advanced" and int(numar) in folosite and _valoare(sectiune, "diseqcMode") == "1_2"
			rez.append(("config.Nims.%d.advanced.lnb.%d" % (slot, int(numar)), sectiune, motor))
	return rez


def areMotor():
	"""Motor configured, including LNB 1.2 with stored positions, on any tuner."""
	return any(motor for _nume, _sectiune, motor in grupuriConfig())


def _cheiScrise(sectiune):
	"""{field: text from settings} for location keys that are in settings."""
	rez = {}
	for camp in CAMPURI:
		el = _camp(sectiune, camp)
		if el is not None and el.saved_value is not None:
			rez[camp] = el.saved_value
	return rez


def _inFloat(mii):
	a = abs(int(mii))
	return [a // 1000, a % 1000]


def _scrieGrup(sectiune, lat_mii, lon_mii, salveaza=True):
	"""The 4 fields of a copy. With save, and save(): coordinates (other than the neutral default 0,000) enter settings
	at the next configfile.save(); orientations equal to the default remain default, like in the rest of the
	settings. Without save_forced: a save_forced left on an element would write to settings the value put back by
	"LNB Configuration" at "Return" (HdsLnbAplicare), which must be missing."""
	valori = {"latitude": _inFloat(lat_mii), "latitudeOrientation": "north" if lat_mii >= 0 else "south",
		"longitude": _inFloat(lon_mii), "longitudeOrientation": "east" if lon_mii >= 0 else "west"}
	for camp in CAMPURI:
		el = _camp(sectiune, camp)
		if el is None:
			continue
		el.value = valori[camp]
		if salveaza:
			el.save()


def umpleGrup(sectiune):
	"""A new copy (an LNB switched now to DiSEqC 1.2, NimManager.configDiSEqCModeChanged): with the location set and without
	any location key in settings, it takes the unique location, only in memory (like a default): it reaches the disk through whoever
	saves the LNB (Tuner Settings, LNB Configuration) or at the next boot (synchronize). Thus, an unsaved test from
	"LNB Configuration" leaves nothing in settings. With the location unset, nothing changes."""
	try:
		l = locul()
		if l is None or _cheiScrise(sectiune):
			return
		_scrieGrup(sectiune, l[0], l[1], salveaza=False)
	except Exception as e:
		jurnal("copia noua a locului: %r" % (e,))


# ---------------------------------------------------------------- migration (one-time)

def miiDinText(text):
	"""Text of a ConfigFloat from settings -> thousandths of a degree. The part after the dot are the thousandths written without
	leading zeros (config.py, ConfigSequence.tostring): "45.300" = 45,300, and "44.30" = 44,030, not 44,30."""
	parti = str(text).strip().split(".")
	grade_ = int(parti[0])
	mii = int(parti[1]) if len(parti) > 1 and parti[1] else 0
	return grade_ * 1000 + mii


def coordonateGrup(valori):
	"""{field: text} with all 4 fields -> (lat_mii, lon_mii) flagged"""
	lat = miiDinText(valori["latitude"])
	lon = miiDinText(valori["longitude"])
	if valori["latitudeOrientation"] == "south":
		lat = -lat
	if valori["longitudeOrientation"] == "west":
		lon = -lon
	return lat, lon


def planMigrare(grupuri, pozitii_exista):
	"""Migration plan, without anything from enigma. `grupuri`: [{"name", "motor": bool, "written": {field: text}}] (written =
	location keys that are in settings). Returns {"write": [(name, field, text)], "location": (lat_mii, lon_mii) or None}: only
	groups with motor receive missing keys, with old values; the unique location is that of the first group with motor (what the
	kernel used until now); without motor, but with remembered motor positions, the unique location is the old one; otherwise
	None (unset)."""
	scrie = []
	loc = None
	for g in grupuri:
		if not g.get("motor"):
			continue
		scrise = g.get("scrise") or {}
		valori = {}
		for camp in CAMPURI:
			if camp in scrise:
				valori[camp] = scrise[camp]
			else:
				valori[camp] = VECHI[camp]
				scrie.append((g["nume"], camp, VECHI[camp]))
		if loc is None:
			loc = coordonateGrup(valori)
	if loc is None and pozitii_exista:
		loc = coordonateGrup(VECHI)
	return {"scrie": scrie, "locul": loc}


def pozitiiExista(fisier=None):
	"""True if the motor position file (HdsMotorPozitie) has any tuner: the motor has been used on the receiver."""
	try:
		with open(fisier or FISIER_POZITII, "rb") as f:
			date = json.loads(f.read().decode("utf-8"))
		sloturi = date.get("sloturi") or {}
		return any(isinstance(v, dict) for v in sloturi.values())
	except Exception:
		return False


def migrat():
	"""Only the flag in settings decides: settings coming from an older copy (without flag) are migrated again, with the
	old values, just like at the first boot. The file is only a backup when config cannot be read."""
	try:
		s = initConfig()
		return bool(s.migrat.value)
	except Exception:
		return os.path.exists(FISIER_SEMN)


def _salveazaSettings():
	from Components.config import configfile
	configfile.save()


def _scrieSemn():
	nou = FISIER_SEMN + ".nou"
	try:
		with open(nou, "w", encoding="utf-8") as f:
			f.write("locul antenei: migrarea facuta\n")
		os.replace(nou, FISIER_SEMN)
	except Exception as e:
		jurnal("semnul migrarii nu s-a putut scrie (%r); ramane cel din settings" % (e,))


def _puneLocul(s, loc, tara, oras, sursa):
	s.lat.value = int(loc[0])
	s.lon.value = int(loc[1])
	s.tara.value = tara or ""
	s.oras.value = oras or ""
	s.sursa.value = sursa
	s.stabilit.value = True
	for el in (s.stabilit, s.lat, s.lon, s.tara, s.oras, s.sursa):
		el.save()


def migreaza():
	"""Actual migration, on config elements (see planMigrare). Noted in settings and in FISIER_SEMN, only
	after settings is written."""
	s = initConfig()
	grupuri = grupuriConfig()
	intrare = [{"nume": nume, "motor": motor, "scrise": _cheiScrise(sectiune)} for nume, sectiune, motor in grupuri]
	plan = planMigrare(intrare, pozitiiExista())
	dupa_nume = dict((nume, sectiune) for nume, sectiune, _m in grupuri)
	for nume, camp, text in plan["scrie"]:
		el = _camp(dupa_nume[nume], camp)
		el.value = el.fromstring(text)
		el.save_forced = True
		el.save()
	if plan["locul"] is not None:
		_puneLocul(s, plan["locul"], "", "", SURSA_MIGRARE)
	s.migrat.value = True
	s.migrat.save()
	_salveazaSettings()
	_scrieSemn()
	if plan["locul"] is not None:
		jurnal("migrare: motor gasit, locul de pana acum ramane (%s); chei scrise: %d" % (
			textCoordonate(plan["locul"][0], plan["locul"][1], 3), len(plan["scrie"])))
	else:
		jurnal("migrare: niciun motor; locul ramane nestabilit pana il alege omul")
	return plan


def _preiaDinTuner(s):
	"""Location unset, but a tuner with a motor has coordinates written explicitly in settings (an older settings copy restored
	after migration): those are chosen by the user, so they become the unique location."""
	for _nume, sectiune, motor in grupuriConfig():
		if not motor:
			continue
		scrise = _cheiScrise(sectiune)
		if "latitude" not in scrise or "longitude" not in scrise:
			continue
		valori = dict(VECHI)
		valori.update(dict((c, str(_valoare(sectiune, c))) for c in ("latitudeOrientation", "longitudeOrientation")))
		valori["latitude"], valori["longitude"] = scrise["latitude"], scrise["longitude"]
		loc = coordonateGrup(valori)
		if loc == (0, 0):
			# The neutral default written somehow explicitly is not a location chosen by the user.
			continue
		_puneLocul(s, loc, "", "", SURSA_TUNER)
		_salveazaSettings()
		jurnal("locul luat din coordonatele scrise ale tunerului: %s" % textLoc())
		return True
	return False


def sincronizeaza():
	"""Copies without any location key in settings take the unique location (set location). Returns how many were written."""
	l = locul()
	if l is None:
		return 0
	n = 0
	for _nume, sectiune, _motor in grupuriConfig():
		if _cheiScrise(sectiune):
			continue
		_scrieGrup(sectiune, l[0], l[1])
		n += 1
	return n


def laPornire():
	"""Called from NimManager.InitNimManager, after config.Nims is complete and before SecConfigure: migration (once),
	location taken from the written coordinates of a tuner with a motor (when unset), copies without keys."""
	try:
		s = initConfig()
		if not migrat():
			migreaza()
		if not s.stabilit.value:
			_preiaDinTuner(s)
		if sincronizeaza():
			_salveazaSettings()
	except Exception as e:
		jurnal("pornirea: %r" % (e,))


# ---------------------------------------------------------------- location selection

def _miscareInCurs():
	try:
		from Components import HdsMotorTuner
		sec = HdsMotorTuner.controlSec()
		return sec is not None and int(sec.hdsRotorMovingSlot()) >= 0
	except Exception:
		return False


def _inregistrareInCurs():
	"""True while a recording is running (or their list cannot be read): sec.update() changes the kernel's LNBs and forgets
	the motor position, so it is not done during a recording (same rule as for motor commands and LNB
	Configuration)."""
	try:
		import NavigationInstance
		nav = NavigationInstance.instance
	except Exception:
		return False
	if nav is None:
		return False
	try:
		return bool(nav.getRecordings())
	except Exception:
		return True


def _actualizeazaSec():
	"""The kernel receives the new copies (and, with the location set, USALS satellites). sec.update() forgets the motor position
	on all tuners (sec.cpp:1020-1021): the next tuning sends the command again, now with the correct location."""
	try:
		from Components.NimManager import nimmanager
		nimmanager.sec.update()
		return True
	except Exception as e:
		jurnal("sec.update() dupa schimbarea locului: %r" % (e,))
		return False


_ascultatori = []
_revizieLoc = 0


def revizie():
	"""Location choice from this process; invalidates delayed internet results."""
	return _revizieLoc


def laSchimbare(functie):
	"""`functie()` is called after every location written with set(), from wherever it comes (TV screen, web page): the
	open screen shows the new location itself. Whoever subscribes also unsubscribes (nuMaiAscultaLaSchimbare)."""
	if functie not in _ascultatori:
		_ascultatori.append(functie)


def nuMaiAscultaLaSchimbare(functie):
	if functie in _ascultatori:
		_ascultatori.remove(functie)


def _anunta():
	"""Each subscriber receives the announcement; one that crashes does not stop the others."""
	for functie in list(_ascultatori):
		try:
			functie()
		except Exception as e:
			jurnal("abonat la schimbarea locului: %r" % (e,))


def seteaza(lat_mii, lon_mii, tara="", oras="", sursa=SURSA_MANA, actualizeaza_sec=True):
	"""New location: unique location, all copies in config.Nims, settings written, kernel up to date. (True, "") or (False, reason
	for human). After the location is written, subscribers (laSchimbare) find out."""
	try:
		lat_mii, lon_mii = int(lat_mii), int(lon_mii)
	except (TypeError, ValueError):
		return False, _t(MESAJ_LIMITE)
	if not (-LAT_MAX <= lat_mii <= LAT_MAX and -LON_MAX <= lon_mii <= LON_MAX):
		return False, _t(MESAJ_LIMITE)
	if _miscareInCurs():
		return False, _t(MESAJ_MISCARE)
	if actualizeaza_sec and _inregistrareInCurs():
		return False, _t(MESAJ_INREGISTRARE)
	global _revizieLoc
	s = initConfig()
	_puneLocul(s, (lat_mii, lon_mii), tara, oras, sursa)
	# Location via internet keeps "internet" type; any location chosen by the user (table, by hand) stops automatic finding.
	s.mod.value = MOD_INTERNET if sursa == SURSA_INTERNET else MOD_ALES
	s.mod.save()
	for _nume, sectiune, _motor in grupuriConfig():
		_scrieGrup(sectiune, lat_mii, lon_mii)
	_salveazaSettings()
	if actualizeaza_sec:
		_actualizeazaSec()
	_revizieLoc += 1
	jurnal("locul antenei: %s" % textLoc())
	_anunta()
	return True, ""


# Hand-written location, judged by receiver country (ROT, 14.11.2026, assistance 681415, Turkey): the human had chosen
# Sultanbeyli correctly from the table, then wrote by hand "30,000 S, 41,000 W" and "41,000 S, 29,000 W" (good numbers,
# hemispheres swapped with arrows, first time and latitude with longitude swapped, order from other images' Tuner settings).
# USALS sent the antenna to the end of the travel, and the screen kept saying it was moving. A location further than
# PRAG_DEPARTE_KM from any city of the country in the table, with a close variant, is prompted before writing.
PRAG_DEPARTE_KM = 800


def _distantaKm(lat1, lon1, lat2, lon2):
	"""Distance on the globe (haversine formula, mean radius 6371 km), coordinates in degrees."""
	import math
	f1, f2 = math.radians(lat1), math.radians(lat2)
	df, dl = f2 - f1, math.radians(lon2 - lon1)
	a = math.sin(df / 2) ** 2 + math.cos(f1) * math.cos(f2) * math.sin(dl / 2) ** 2
	return 2 * 6371.0 * math.asin(min(1.0, math.sqrt(a)))


def taraVerificare():
	"""Country by which a hand-written location is judged: the one chosen last time from the table, otherwise the menu language
	country (NimManager.taraReceptorului); "" when none has cities in the table."""
	try:
		tara = initConfig().tara.value
		if tara and orase(tara):
			return tara
	except Exception:
		pass
	try:
		from Components import NimManager
		tara = NimManager.taraReceptorului()
		if tara and orase(tara):
			return tara
	except Exception:
		pass
	return ""


def variantaPotrivita(lat_mii, lon_mii, tara=None):
	"""For a handwritten location: (lat_mii, lon_mii) of the variant with swapped hemispheres or inverted latitude and
	longitude that is close to the country (at most PRAG_DEPARTE_KM from one of its cities in the table), when the handwritten location
	is far from all its cities; otherwise None (the location seems good, the country is unknown, or no variant matches: the
	user might be in another country)."""
	tara = taraVerificare() if tara is None else tara
	lista = orase(tara) if tara else []
	if not lista:
		return None
	lat_mii, lon_mii = int(lat_mii), int(lon_mii)

	def departe(lat, lon):
		return min(_distantaKm(lat / 1000.0, lon / 1000.0, o[1] / 1000.0, o[2] / 1000.0) for o in lista)

	if departe(lat_mii, lon_mii) <= PRAG_DEPARTE_KM:
		return None
	variante = set()
	# A digit of the degrees might actually be the first decimal (162,340 -> 16,234).
	# Only an explicit suggestion, only if the initial location is far from the country.
	redus_lat = int(round(lat_mii / 10.0))
	redus_lon = int(round(lon_mii / 10.0))
	for a, b in ((lat_mii, lon_mii), (lon_mii, lat_mii), (redus_lat, lon_mii),
			(lat_mii, redus_lon), (redus_lat, redus_lon)):
		if abs(a) > LAT_MAX or abs(b) > LON_MAX:
			continue
		for semn_a in (1, -1):
			for semn_b in (1, -1):
				variante.add((semn_a * abs(a), semn_b * abs(b)))
	variante.discard((lat_mii, lon_mii))
	cea = None
	for v in sorted(variante):
		d = departe(v[0], v[1])
		if d <= PRAG_DEPARTE_KM and (cea is None or d < cea[0]):
			cea = (d, v)
	return cea[1] if cea else None


def intrebareDeparte(lat_mii, lon_mii, tara=None):
	"""(question text, proposed (lat_mii, lon_mii)) for TV and web, or (None, None) when there is nothing
	to ask."""
	tara = taraVerificare() if tara is None else tara
	v = variantaPotrivita(lat_mii, lon_mii, tara)
	if v is None:
		return None, None
	return _t(MESAJ_DEPARTE) % {"scris": textCoordonate(lat_mii, lon_mii, 3), "tara": _t(numeTara(tara)),
		"propus": textCoordonate(v[0], v[1], 3)}, v


def locScris(lat_mii, lon_mii, tara=None, acum=None):
	"""A handwritten location, without a question (ANT0712A): (lat_mii, lon_mii to save, info row or ""). The
	same on TV (Antenna location, Tuner settings) and on the web page.
	- The written location is good (close to the country, or the country is unknown, or no variant matches): it, without a row.
	- PROVEN (the variant saves itself): there is a variant close to the country (variantaPotrivita: the written location is more
	  than PRAG_DEPARTE_KM from any city in the country, the variant is at most that far) AND the variant is at most PRAG_DEPARTE_KM from
	  the currently saved location, when that is established and comes from the table, from the internet, or is handwritten (not
	  migrated). This way, a user who writes the same location again more accurately, with swapped hemispheres or inverted latitude
	  and longitude (ROT, 14.11.2026: Sultanbeyli chosen from the table, then "41,000 S, 29,000 W"), receives the good variant.
	- otherwise what was written, with the row that says the variant (the human can even be in another country); same when the current
	  location is the very variant saved last time and the human writes the same thing again (saw their row and knows what they are
	writing). `acum`: (lat_mii, lon_mii, source) of the location saved now (tests); implicit those from settings."""
	lat_mii, lon_mii = int(lat_mii), int(lon_mii)
	tara = taraVerificare() if tara is None else tara
	v = variantaPotrivita(lat_mii, lon_mii, tara)
	if v is None:
		return lat_mii, lon_mii, ""
	date = {"scris": textCoordonate(lat_mii, lon_mii, 3), "tara": _t(numeTara(tara)),
		"propus": textCoordonate(v[0], v[1], 3)}
	if acum is None:
		try:
			l = locul()
			acum = (l[0], l[1], initConfig().sursa.value) if l is not None else None
		except Exception:
			acum = None
	# Current location is the variant, handwritten: the user saw the "Saved..." row and writes again what they had written, so their
	# location is indeed that (they moved to another country); what they wrote is saved, otherwise they could never set it again.
	reluat = acum is not None and acum[2] == SURSA_MANA and (int(acum[0]), int(acum[1])) == (int(v[0]), int(v[1]))
	if (acum is not None and not reluat and acum[2] in (SURSA_TABEL, SURSA_INTERNET, SURSA_MANA)
			and _distantaKm(v[0] / 1000.0, v[1] / 1000.0, acum[0] / 1000.0, acum[1] / 1000.0) <= PRAG_DEPARTE_KM):
		return v[0], v[1], _t(MESAJ_DEPARTE_ALES) % date
	return lat_mii, lon_mii, _t(MESAJ_DEPARTE_INFO) % date


def seteazaOras(tara, oras):
	"""Location from the table: (True, "") or (False, reason)."""
	loc = gasesteOras(tara, oras)
	if loc is None:
		return False, _t(MESAJ_ORAS)
	return seteaza(loc[0], loc[1], tara, nfc(oras), SURSA_TABEL)


# ---------------------------------------------------------------- actions requiring location

def _nims():
	from Components.config import config
	return config.Nims


def cereLoc(slot, orbital=None):
	"""True if tuning the `slot` tuner to `orbital` (or any satellite, with orbital=None) would rotate the antenna using the
	USALS calculation, i.e., based on the location. Same rule as SecConfigure (NimManager.py): simple "positioner" = all
	satellites; advanced = LNB with DiSEqC 1.2 and "Use usals" on the satellite, or LNBs "all satellites" 34-36 (33 without usals
	works on the memorized position)."""
	try:
		nim = _nims()[slot]
		mod = nim.configMode.value
		if mod == "simple":
			return nim.diseqcMode.value == "positioner"
		if mod != "advanced":
			return False
		sateliti = nim.advanced.sat
		lnburi = nim.advanced.lnb

		def ceLnb(orb):
			try:
				return int(sateliti[orb].lnb.value)
			except Exception:
				return 0

		def lnbCere(numar, orb):
			if not numar or numar not in lnburi:
				return False
			sectiune = lnburi[numar]
			if numar > 32:
				return bool(sateliti[3604 - (36 - numar)].usals.value) or numar >= 34
			return _valoare(sectiune, "diseqcMode") == "1_2" and bool(sateliti[orb].usals.value)

		toate = [ceLnb(x) for x in range(3601, 3605)]
		if orbital is None:
			if any(lnbCere(n, None) for n in toate if n):
				return True
			return any(lnbCere(ceLnb(orb), orb) for orb in list(sateliti.keys()) if int(orb) < 3600)
		numar = ceLnb(orbital)
		if numar:
			return lnbCere(numar, orbital)
		return any(lnbCere(n, orbital) for n in toate if n)
	except Exception as e:
		jurnal("cereLoc(%s, %s): %r" % (slot, orbital, e))
		return False


def refuzUsals(slot, orbital=None):
	"""Refusal text when a USALS movement would start with an unset location or toward a satellite below the horizon from the antenna
	location, otherwise None."""
	if stabilit():
		if orbital is not None and not vizibilDinLoc(orbital) and cereLoc(slot, int(orbital)):
			return textSubOrizont(orbital)
		return None
	if cereLoc(slot, orbital):
		return _t(MESAJ_FARA_LOC)
	return None


def gradeOrbital(orbital):
	"""orbital position (0..3599, west over 1800) in degrees, east positive"""
	orbital = int(orbital)
	return (orbital - 3600) / 10.0 if orbital > 1800 else orbital / 10.0


def elevatieDinLoc(orbital, loc=None):
	"""Elevation of the `orbital` satellite from the antenna location (degrees, with refraction, like the core: Components/DishMath.py), or
	None when the location is not set."""
	loc = locul() if loc is None else loc
	if loc is None:
		return None
	try:
		from Components import DishMath
	except ImportError:  # on PC, in tests, Components is actually the module folder.
		import DishMath
	try:
		return DishMath.elevation(gradeOrbital(orbital) % 360.0, loc[0] / 1000.0, (loc[1] / 1000.0) % 360.0)
	except (ValueError, ZeroDivisionError, TypeError):
		return -99.0


def vizibilDinLoc(orbital, loc=None):
	"""True when the satellite is above the horizon from the antenna location or when the location is unknown (then the unset location
	rule decides); False only when the location is set and the satellite is below the horizon (it would also be over the motor's
	visible arc, Components/HdsMotorPlafon.py)."""
	e = elevatieDinLoc(orbital, loc)
	return e is None or e >= 0.0


def textSubOrizont(orbital, loc=None):
	loc = locul() if loc is None else loc
	try:
		from Components import HdsGrade
	except ImportError:
		import HdsGrade
	return _t(MESAJ_SUB_ORIZONT) % {"loc": textCoordonate(loc[0], loc[1], 3) if loc else u"",
		"sat": HdsGrade.pozitie(gradeOrbital(orbital))}


def blocatDeOrizont(orbital):
	"""True if satellite `orbital` cannot be caught because it is below the horizon from the established location: at least one tuner
	would catch it with USALS motor and no tuner catches it without USALS (fixed antenna, memorized position); like blocatDeLoc."""
	if not stabilit() or vizibilDinLoc(orbital):
		return False
	try:
		from Components.NimManager import nimmanager
		gasit = False
		for nim in nimmanager.nim_slots:
			try:
				if not nim.isCompatible("DVB-S"):
					continue
				if int(orbital) not in [int(x[0]) for x in nimmanager.getSatListForNim(nim.slot)]:
					continue
			except Exception:
				continue
			if cereLoc(nim.slot, int(orbital)):
				gasit = True
			else:
				return False
		return gasit
	except Exception as e:
		jurnal("blocatDeOrizont(%s): %r" % (orbital, e))
		return False


def blocatDeLoc(orbital):
	"""True if the `orbital` satellite cannot be received now only because the location is not set: at least one tuner would receive
	it with the USALS motor and no tuner receives it without a location (fixed antenna, memorized position)."""
	if stabilit():
		return False
	try:
		from Components.NimManager import nimmanager
		gasit = False
		for nim in nimmanager.nim_slots:
			try:
				if not nim.isCompatible("DVB-S"):
					continue
				if int(orbital) not in [int(x[0]) for x in nimmanager.getSatListForNim(nim.slot)]:
					continue
			except Exception:
				continue
			if cereLoc(nim.slot, int(orbital)):
				gasit = True
			else:
				return False
		return gasit
	except Exception as e:
		jurnal("blocatDeLoc(%s): %r" % (orbital, e))
		return False


def orbitalDinReferinta(ref):
	"""Orbital position (0..3599) of a DVB-S service from its reference (namespace >> 16), or None."""
	try:
		text = ref.toString() if hasattr(ref, "toString") else str(ref)
		campuri = text.split(":")
		ns = int(campuri[6], 16)
	except Exception:
		return None
	orbital = (ns >> 16) & 0xFFFF
	if orbital in (0xEEEE, 0xFFFF) or orbital >= 3600:
		return None
	return orbital


# Degrees from "Antenna coordinates" typed like on a calculator (LOC, 14.11.2026, orion_bilo, LinuxSat comment7467, GigaBlue UHD
# Quad 4K Pro). ConfigFloat (ConfigSequence, config.py) writes each digit on a fixed position of the degree field (2 positions
# for latitude, 3 for longitude). In the old order, the user wrote "030" on the first row (latitude): "03" and the zero in decimals,
# so "the leading zero doesn't enter, only at the end". With longitude on the first row, a worse trap remained: "30" gave 3 on
# hundreds (300, clamped to 180), then 100, i.e., 100 E, without any sign. Here, degree digits add up like on a calculator:
# "30" and "030" give 30; "41" and "041" give 41 for latitude; the field switches to decimals by itself when it has
# 3 digits left or when one more digit would exceed the maximum (90 or 180). Decimals remain in place, as before. RIGHT
# from degrees jumps to decimals, LEFT from decimals returns to the beginning of degrees; upon returning to the row,
# it starts from degrees again. Tuner settings (NimManager, ConfigFloat 0..359) do not change.
_CLASA_GRADE = []


def _clasaGrade():
	if _CLASA_GRADE:
		return _CLASA_GRADE[0]
	from Components import config as C

	class ConfigGradeCalculator(C.ConfigFloat):
		def __init__(self, default, limits):
			C.ConfigFloat.__init__(self, default=default, limits=limits)
			self.hdsCifre = ""
			self.hdsDupaGrade = False

		def hdsLatime(self):
			"""How many positions the degree field has on the screen (2 for 90, 3 for 180)."""
			return len(str(self.limits[0][1]))

		def handleKey(self, key):
			latime = self.hdsLatime()
			if key in C.KEY_NUMBERS or key == C.KEY_ASCII:
				if self.marked_pos >= latime:
					self.hdsCifre = ""
					self.hdsDupaGrade = False
					return C.ConfigFloat.handleKey(self, key)
				if key == C.KEY_ASCII:
					cod = C.getPrevAsciiCode()
					if cod in (ord("."), ord(",")):
						self.hdsCifre = ""
						self.marked_pos = latime
						self.changed()
						return
					if cod < 48 or cod > 57:
						return
					cifra = cod - 48
				else:
					cifra = C.getKeyNumber(key)
				maxim = self.limits[0][1]
				self.hdsCifre += str(cifra)
				self._value[0] = min(int(self.hdsCifre), maxim)
				if len(self.hdsCifre) >= 3 or int(self.hdsCifre + "0") > maxim:
					self.hdsCifre = ""
					self.marked_pos = latime
					self.hdsDupaGrade = True
				else:
					self.marked_pos = min(len(self.hdsCifre), latime - 1)
				self.changed()
				return
			if key == C.KEY_RIGHT and self.hdsDupaGrade:
				self.hdsDupaGrade = False
				self.marked_pos = latime
				self.changed()
				return
			self.hdsDupaGrade = False
			self.hdsCifre = ""
			inainte = self.marked_pos
			C.ConfigFloat.handleKey(self, key)
			if key == C.KEY_LEFT and self.marked_pos < latime:
				self.marked_pos = 0
			elif key == C.KEY_RIGHT and inainte < latime:
				self.marked_pos = latime

		def onSelect(self, session):
			self.hdsCifre = ""
			self.hdsDupaGrade = False
			self.marked_pos = 0
			C.ConfigFloat.onSelect(self, session)

		def onDeselect(self, session):
			self.hdsCifre = ""
			C.ConfigFloat.onDeselect(self, session)

	_CLASA_GRADE.append(ConfigGradeCalculator)
	return ConfigGradeCalculator


def campGrade(maxim, valoare_mii):
	"""Degree field of the "Antenna coordinates" screen: `maximum` 90 (latitude) or 180 (longitude), absolute value in thousandths
	of a degree; [degrees, thousandths] as ConfigFloat, with degrees typed like on a calculator."""
	valoare_mii = abs(int(valoare_mii))
	return _clasaGrade()(default=[valoare_mii // 1000, valoare_mii % 1000], limits=[(0, int(maxim)), (0, 999)])
