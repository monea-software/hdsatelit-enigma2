# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# The plugin requests the reduced forecast, data for details, and location search.
# All modes use Open-Meteo on a worker thread, without a key. The
# reduced forecast has the form of the OE-Alliance Weatherinfo: values as text (see _textNumber), same keys, start(..., cityID).

import builtins
import copy
from datetime import datetime
from gettext import gettext
import json
import math
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen


_GEOCODARE = "https://geocoding-api.open-meteo.com/v1/search"
_PROGNOZA = "https://api.open-meteo.com/v1/forecast"
_LIMITA = 2 * 1024 * 1024
_CURENT = (
	"temperature_2m", "relative_humidity_2m", "apparent_temperature",
	"is_day", "weather_code", "pressure_msl", "wind_speed_10m",
	"wind_direction_10m",
	"wind_gusts_10m", "visibility", "uv_index", "precipitation",
	"precipitation_probability",
)
_ZILNIC = (
	"weather_code", "temperature_2m_max", "temperature_2m_min",
	"sunrise", "sunset", "precipitation_probability_max",
	"wind_speed_10m_max", "wind_direction_10m_dominant",
	"apparent_temperature_max", "apparent_temperature_min",
	"wind_gusts_10m_max", "uv_index_max", "precipitation_sum",
)
_ORAR = (
	"temperature_2m", "apparent_temperature", "relative_humidity_2m",
	"pressure_msl", "precipitation_probability", "wind_speed_10m",
	"wind_gusts_10m", "wind_direction_10m", "uv_index", "visibility",
	"weather_code",
)

# Own correspondence, with targets present in day/night switches in evidence.
# Multiple WMO codes share a target; font appearance does not appear in evidence.
_WMO_ICON = {
	0: ("32", "B"), 1: ("34", "B"), 2: ("30", "H"),
	3: ("28", "H"), 45: ("28", "H"), 48: ("28", "H"),
	51: ("11", "J"), 53: ("11", "J"), 55: ("11", "J"),
	56: ("16", "J"), 57: ("16", "J"),
	61: ("12", "J"), 63: ("12", "J"), 65: ("12", "J"),
	66: ("16", "J"), 67: ("16", "J"),
	71: ("16", "J"), 73: ("16", "J"), 75: ("16", "J"), 77: ("16", "J"),
	80: ("40", "J"), 81: ("40", "J"), 82: ("40", "J"),
	85: ("42", "J"), 86: ("42", "J"),
	95: ("4", "3"), 97: ("4", "3"), 96: ("3", "3"), 99: ("3", "3"),
}
def N_(text):
	return text


def receiverLocation(fallback):
	"""Public weather adapter: no network request and no changes to a plugin's saved favourites."""
	try:
		from Components.config import config
		if not config.usage.hds_vreme_loc.value:
			return fallback
		from Components import HdsLocul
		place = HdsLocul.stare()
		lat, lon = float(place["lat"]), float(place["lon"])
		if not place.get("stabilit") or not math.isfinite(lat) or not math.isfinite(lon):
			return fallback
		if not -90 <= lat <= 90 or not -180 <= lon <= 180:
			return fallback
		name = ", ".join(str(x) for x in (place.get("oras"), place.get("tara")) if x)
		return (name or HdsLocul.textLoc(), lon, lat)
	except (ImportError, AttributeError, KeyError, TypeError, ValueError):
		return fallback


_WMO_TEXT = {
	0: N_("Clear sky"),
	1: N_("Mainly clear"),
	2: N_("Partly cloudy"),
	3: N_("Overcast"),
	45: N_("Fog"),
	48: N_("Rime fog"),
	51: N_("Light drizzle"),
	53: N_("Drizzle"),
	55: N_("Dense drizzle"),
	56: N_("Freezing drizzle"),
	57: N_("Freezing drizzle"),
	61: N_("Light rain"),
	63: N_("Rain"),
	65: N_("Heavy rain"),
	66: N_("Freezing rain"),
	67: N_("Freezing rain"),
	71: N_("Light snow"),
	73: N_("Snow"),
	75: N_("Heavy snow"),
	77: N_("Snow grains"),
	80: N_("Rain showers"),
	81: N_("Rain showers"),
	82: N_("Heavy rain showers"),
	85: N_("Snow showers"),
	86: N_("Heavy snow showers"),
	95: N_("Thunderstorm"),
	96: N_("Thunderstorm with hail"),
	97: N_("Heavy thunderstorm"),
	99: N_("Thunderstorm with hail"),
}


# Weather memory on the spot (latitude, longitude, units), common to all plugins using this module. Why: a plugin with
# a 0 pause between requests (OAWeather with "Refresh interval" 0, darog69, AX HD51, forum 479, 14.11.2026) requested weather
# for the same city several times per second, until the weather service refused the user's address and the weather disappeared
# for the whole day. Now, no matter how often a plugin requests:
# - two responses for the same location come at least _SPACING_S seconds apart (the worker thread waits);
# - a good response is given from memory for _FRESH_S seconds (Open-Meteo updates its data every 15 minutes);
# - when the request fails, the newest good response is given, if it is not older than _OLD_S seconds; otherwise it fails as before. A new location
# (different city, different units) is requested immediately.
_PROASPAT_S = 10 * 60
_SPATIERE_S = 60
_VECHI_S = 6 * 60 * 60
_MEMORIE = {}
_LACATE = {}
_LACAT_MEMORIE = threading.Lock()
_ceas = time.monotonic
_dormi = time.sleep
_perete = time.time

# 0.7.7 (DRG, darog69, forum 1455 #2572: "429 Too Many Requests" from Open-Meteo on both receivers, which go out to the internet
# on the same address). Free limits are per address: 600 requests per minute, 5.000 per hour, 10.000 per day, and a request
# with over 10 variables counts as multiple (our request has 37, so ~3,7). The memory above keeps rare requests, but it
# was only in the interface process (an interface restart requested again) and after a refusal it tried again every
# minute. Now:
# - after a service refusal (HTTP 429 or 503) no forecast request leaves until the end of the pause: Retry-After when it comes;
#   otherwise after the reason in the response (minute, hour, or day exceeded); otherwise 15, 30, 60, 120 minutes; consecutive
#   refusals lengthen the pause. During the pause, the newest good response is given (under _OLD_S), otherwise the error;
# - good responses and the pause are also kept in _MEMORY_FILE (in the receiver's RAM, /var/volatile), so they remain
#   across interface restarts (not across receiver restarts). Without that folder (tests on PC) it is not written.
_FISIER_MEMORIE = "/var/volatile/tmp/hds-vremea-memorie.json"
_PAUZA_INCEPUT_S = 15 * 60
_PAUZA_TREPTE = 3
_PAUZA_MAX_S = 24 * 60 * 60
_PAUZA_MIN_S = 60
_LOCURI_PE_DISC = 4
_pauza = {"pana": 0.0, "pas": 0, "motiv": ""}
_disc = {"citit": False}
_LACAT_DISC = threading.Lock()


class PauzaServiciu(ValueError):
	"""Request does not leave: the weather service refused the receiver's address and the pause has not ended."""
	_hds_scris = True


def _corpEroare(esec):
	"""Body of an HTTP error response (Open-Meteo puts the reason there), read only once."""
	if not hasattr(esec, "_hds_corp"):
		corp = ""
		if callable(getattr(esec, "read", None)):
			try:
				corp = " ".join(esec.read(300).decode("utf-8", "replace").split())
			except Exception:
				corp = ""
		try:
			esec._hds_corp = corp
		except Exception:
			return corp
	return esec._hds_corp


def _refuzServiciu(esec):
	return getattr(esec, "code", None) in (429, 503)


def _retryAfter(esec):
	try:
		valoare = (getattr(esec, "headers", None) or {}).get("Retry-After")
		return int(str(valoare).strip()) if valoare is not None else None
	except (TypeError, ValueError, AttributeError):
		return None


def durataPauzei(retry_after, motiv, pas, perete):
	"""Seconds of pause after the `pas`-th consecutive refusal (0 = first). `perete`: current time (time.time)."""
	motiv = (motiv or "").lower()
	trepte = _PAUZA_INCEPUT_S * (2 ** min(pas, _PAUZA_TREPTE))
	if retry_after is not None and retry_after > 0:
		secunde = retry_after
	elif "minut" in motiv:
		secunde = 65
	elif "hour" in motiv:
		secunde = 3600 - int(perete) % 3600 + 60
	elif "daily" in motiv or "day" in motiv:
		secunde = 86400 - int(perete) % 86400 + 120
	else:
		secunde = trepte
	if pas >= 2:
		# refused again after the requested pause: the service counts differently than we think; we no longer ask it often
		secunde = max(secunde, _PAUZA_INCEPUT_S * (2 ** min(pas - 2, _PAUZA_TREPTE)))
	return max(_PAUZA_MIN_S, min(int(secunde), _PAUZA_MAX_S))


def _punePauza(esec):
	motiv = _corpEroare(esec)
	secunde = durataPauzei(_retryAfter(esec), motiv, _pauza["pas"], _perete())
	_pauza.update(pana=_ceas() + secunde, pas=_pauza["pas"] + 1, motiv=motiv[:200])
	print("[Weatherinfo] serviciul meteo a refuzat cererea (HTTP %s%s); urmatoarea cerere de prognoza peste %d minute" % (
		getattr(esec, "code", "?"), (": " + motiv[:120]) if motiv else "", (secunde + 59) // 60))
	return secunde


def _inPauza():
	return _ceas() < _pauza["pana"]


def _citesteDisc():
	"""Only once: good responses and the pause from _MEMORY_FILE (written by the interface before restart)."""
	with _LACAT_DISC:
		if _disc["citit"]:
			return
		_disc["citit"] = True
		try:
			import os
			if not os.path.isdir(os.path.dirname(_FISIER_MEMORIE)) or not os.path.isfile(_FISIER_MEMORIE):
				return
			with open(_FISIER_MEMORIE, "r", encoding="utf-8") as f:
				date = json.load(f)
			trecut = _perete() - float(date.get("scris", 0))
			if not 0 <= trecut < _VECHI_S:
				return
			acum = _ceas()
			pauza = date.get("pauza") or {}
			ramas = float(pauza.get("ramas", 0)) - trecut
			if ramas > 0:
				_pauza.update(pana=acum + min(ramas, _PAUZA_MAX_S), pas=int(pauza.get("pas", 0)), motiv=str(pauza.get("motiv", ""))[:200])
			for loc in date.get("locuri") or []:
				lat, lon, units = loc["cheie"]
				varsta = float(loc["varsta"]) + trecut
				if not 0 <= varsta < _VECHI_S or not isinstance(loc.get("date"), dict):
					continue
				cheie = (round(float(lat), 4), round(float(lon), 4), str(units))
				with _LACAT_MEMORIE:
					intrare = _MEMORIE.setdefault(cheie, {"date": None, "primit": 0.0, "raspuns": None})
					if intrare["date"] is None:
						intrare["date"], intrare["primit"] = loc["date"], acum - varsta
		except Exception as e:
			print("[Weatherinfo] memoria de pe disc: %s" % type(e).__name__)


def _scrieDisc():
	"""Good responses (the newest _LOCATIONS_ON_DISK locations) and the pause, in _MEMORY_FILE; the write is atomic."""
	try:
		import os
		dosar = os.path.dirname(_FISIER_MEMORIE)
		if not os.path.isdir(dosar):
			return
		acum = _ceas()
		with _LACAT_MEMORIE:
			locuri = sorted(((k, dict(v)) for k, v in _MEMORIE.items() if v.get("date") is not None),
				key=lambda kv: -kv[1]["primit"])[:_LOCURI_PE_DISC]
		date = {"scris": _perete(), "pauza": {"ramas": max(0.0, _pauza["pana"] - acum), "pas": _pauza["pas"],
			"motiv": _pauza["motiv"]}, "locuri": [{"cheie": list(k), "varsta": max(0.0, acum - v["primit"]), "date": v["date"]}
			for k, v in locuri]}
		with _LACAT_DISC:
			nou = _FISIER_MEMORIE + ".nou"
			with open(nou, "w", encoding="utf-8") as f:
				json.dump(date, f, separators=(",", ":"))
			os.replace(nou, _FISIER_MEMORIE)
	except Exception as e:
		print("[Weatherinfo] memoria pe disc: %s" % type(e).__name__)


def _lacatLoc(cheie):
	with _LACAT_MEMORIE:
		return _LACATE.setdefault(cheie, threading.Lock())


def _sir(valoare):
	return "" if valoare is None else str(valoare)


def _data_iso(valoare):
	if isinstance(valoare, str):
		try:
			datetime.fromisoformat(valoare)
			return valoare
		except ValueError:
			pass
	return ""


def _valoare(valoare, implicit=""):
	if isinstance(valoare, (int, float)) and not isinstance(valoare, bool):
		return valoare if math.isfinite(valoare) else implicit
	return implicit


def _textNumar(valoare, zecimale=0, implicit=""):
	"""A reduced forecast number as TEXT, as given by the OE-Alliance Weatherinfo ("{:.0f}"): plugins and themes written for it put
	it directly on a label (eLabel.setText receives only text: with a number the screen crashed during the day, when the UV index exceeds
	0) or perform int() on wind when showing it in m/s (with "12.9" the wind remained empty). Without "-0" (winter, "-0
	°C"); with decimals (precipitation in mm or inch), without trailing zeros. A missing value gives `implicit`."""
	valoare = _valoare(valoare, None)
	if valoare is None:
		return implicit
	text = "{:.{}f}".format(valoare, zecimale)
	if zecimale:
		text = text.rstrip("0").rstrip(".")
	return "0" if text == "-0" else text


def _element(date, cheie, index, implicit=""):
	lista = date.get(cheie, [])
	if isinstance(lista, list) and 0 <= index < len(lista):
		return implicit if lista[index] is None else lista[index]
	return implicit


def _icons(cod):
	try:
		pereche = _WMO_ICON.get(int(cod), ("", ""))
	except (ValueError, TypeError, OverflowError):
		pereche = ("", "")
	return dict(zip(("yahooCode", "meteoCode"), pereche))


def _text(cod):
	try:
		text = _WMO_TEXT.get(int(cod), "")
	except (ValueError, TypeError, OverflowError):
		text = ""
	return getattr(builtins, "_", gettext)(text) if text else ""


def _direction(grade):
	grade = _valoare(grade, None)
	if grade is None:
		return " "
	index = int((grade % 360 + 22.5) // 45) % 8
	return ("↓ N", "↙ NE", "← E", "↖ SE", "↑ S", "↗ SW", "→ W", "↘ NW")[index]


def _perioada():
	# All values are text (see _textNumber), except isNight; keys ProviderCode, dayText, daySummary1 and nightSummary1 are also given
	# by the OE-Alliance Weatherinfo (a theme that requests them saw "n/a").
	date = dict.fromkeys((
		"date", "day", "shortDay", "dayText", "text", "daySummary0", "nightSummary0",
		"daySummary1", "nightSummary1",
		"source", "observationPoint", "observationTime", "sunrise", "sunset",
		"moonrise", "moonset", "temp", "feelsLike", "humidity", "raintext",
		"windDir", "uvIndex", "visibility", "pressure", "maxTemp", "minTemp",
		"maxFeelsLike", "minFeelsLike", "domWindDir", "maxUvIndex",
		"maxVisibility", "precipitation", "umbrellaIndex", "ProviderCode", "yahooCode", "meteoCode",
	), "")
	# wind: "0" when missing, because the plugin performs int() on it when showing it in m/s
	date.update(dict.fromkeys(("windSpeed", "windGusts", "maxWindSpeed", "maxWindGusts"), "0"))
	date.update({"isNight": False, "windDirSign": " ", "domWindDirSign": " "})
	return date


def _detalii_ready(info, mode):
	if mode == "owm":
		return bool(info.get("list"))
	if mode == "msn":
		try:
			zile = info["responses"][0]["weather"][0]["forecast"]["days"]
			return bool(zile[0]["hourly"])
		except (KeyError, IndexError, TypeError):
			return False
	ora = info.get("hourly", {})
	timpi = ora.get("time", [])
	if not timpi:
		return False
	for i, timp in enumerate(timpi):
		try:
			datetime.fromisoformat(timp)
		except (ValueError, TypeError):
			return False
		for cheie in _ORAR:
			if _valoare(_element(ora, cheie, i), None) is None:
				return False
	zile = info.get("daily", {})
	numar_zile = len({timp[:10] for timp in timpi})
	return len(zile.get("sunrise", [])) == len(zile.get("sunset", [])) >= numar_zile > 0


def _redus(native, geodata, units):
	# Reduced forecast for plugins (OAWeather and themes with its converter), with values as TEXT, like the OE-Alliance
	# Weatherinfo: rounded integers ("{:.0f}"), precipitation in mm (inch) with one decimal (two), isNight bool.
	curent, zilnic, orar = native["current"], native["daily"], native["hourly"]
	imperial = units == "imperial"
	divizor = 1609.344 if imperial else 1000
	zecimale_ploaie = 2 if imperial else 1

	def vizibilitate(val):
		val = _valoare(val, None)
		return _textNumar(val / divizor) if val is not None else ""

	def ziText(moment, scurt):
		# like "%a, %d." from OE-Alliance, with the day translated
		return "%s, %02d." % (scurt, moment.day)

	def agregat(cheie, data, functie):
		valori = [
			_valoare(_element(orar, cheie, i), None)
			for i, timp in enumerate(orar["time"]) if _sir(timp).startswith(data + "T")
		]
		valori = [v for v in valori if v is not None]
		return functie(valori) if valori else ""

	prognoza = {}
	for i in range(max(5, len(zilnic["time"]))):
		zi = _perioada()
		data = _sir(_element(zilnic, "time", i))
		zi["date"] = data
		if data:
			moment = datetime.fromisoformat(data)
			zi["day"] = getattr(builtins, "_", gettext)(moment.strftime("%A"))
			zi["shortDay"] = getattr(builtins, "_", gettext)(moment.strftime("%a"))
			zi["dayText"] = ziText(moment, zi["shortDay"])
		for cheie, camp in (
			("maxTemp", "temperature_2m_max"), ("minTemp", "temperature_2m_min"),
			("maxFeelsLike", "apparent_temperature_max"), ("minFeelsLike", "apparent_temperature_min"),
			("maxUvIndex", "uv_index_max"), ("umbrellaIndex", "precipitation_probability_max"),
		):
			zi[cheie] = _textNumar(_element(zilnic, camp, i))
		zi["precipitation"] = _textNumar(_element(zilnic, "precipitation_sum", i), zecimale_ploaie)
		zi["maxWindSpeed"] = _textNumar(_element(zilnic, "wind_speed_10m_max", i), implicit="0")
		zi["maxWindGusts"] = _textNumar(_element(zilnic, "wind_gusts_10m_max", i), implicit="0")
		grade = _valoare(_element(zilnic, "wind_direction_10m_dominant", i))
		zi["domWindDir"] = _textNumar(grade)
		zi["domWindDirSign"] = zi["windDirSign"] = _direction(grade)
		for cheie in ("sunrise", "sunset"):
			zi[cheie] = _sir(_element(zilnic, cheie, i))
		cod = _element(zilnic, "weather_code", i)
		zi.update(_icons(cod))
		zi["ProviderCode"] = _textNumar(cod)
		zi["text"] = _text(cod)
		zi["pressure"] = _textNumar(agregat("pressure_msl", data, lambda v: sum(v) / len(v))) if data else ""
		zi["maxVisibility"] = vizibilitate(agregat("visibility", data, max)) if data else ""
		prognoza[i] = zi

	acum = copy.deepcopy(prognoza[0])
	acum.update({
		"source": "Open-Meteo", "observationPoint": _sir(geodata[0]),
		"observationTime": _sir(curent.get("time")),
		"isNight": curent.get("is_day") == 0,
		"windDirSign": _direction(curent.get("wind_direction_10m")),
		"windDir": _textNumar(curent.get("wind_direction_10m")),
		"visibility": vizibilitate(curent.get("visibility")),
	})
	for cheie, camp in (
		("temp", "temperature_2m"), ("feelsLike", "apparent_temperature"),
		("humidity", "relative_humidity_2m"), ("pressure", "pressure_msl"),
		("uvIndex", "uv_index"), ("umbrellaIndex", "precipitation_probability"),
	):
		acum[cheie] = _textNumar(curent.get(camp))
	acum["precipitation"] = _textNumar(curent.get("precipitation"), zecimale_ploaie)
	acum["windSpeed"] = _textNumar(curent.get("wind_speed_10m"), implicit="0")
	acum["windGusts"] = _textNumar(curent.get("wind_gusts_10m"), implicit="0")
	acum.update(_icons(curent.get("weather_code")))
	acum["ProviderCode"] = _textNumar(curent.get("weather_code"))
	acum["text"] = _text(curent.get("weather_code"))
	return {
		"source": "Open-Meteo", "name": _sir(geodata[0]),
		"longitude": _sir(native.get("longitude")) or _sir(geodata[1]),
		"latitude": _sir(native.get("latitude")) or _sir(geodata[2]),
		"pressunit": "hPa", "tempunit": "°F" if imperial else "°C",
		"windunit": "mph" if imperial else "km/h", "visibiliyunit": "mile" if imperial else "km",
		"precunit": "inch" if imperial else "mm", "uvindexunit": "", "current": acum, "forecast": prognoza,
	}


def _scrieEroarea(esec):
	"""Reason for a failed request, in the interface log: type, message (shortened, without the request address, which has
	the city coordinates) and the place in the code. Plugins (OAWeather) keep only the type name and do not write it, so without
	this line the cause was not visible even in support (darog69, AX HD51, forum 479 #2242: "paused 5 mins" at every
	request, without reason). A mistake here does not change the request result."""
	if getattr(esec, "_hds_scris", False):
		# pause after service refusal: the reason was written once, at refusal (_setPause)
		return
	try:
		import traceback
		mesaj = " ".join(str(esec).split())
		if "?" in mesaj:
			mesaj = mesaj.split("?", 1)[0] + "?..."
		# HTTPError: Open-Meteo states the reason in the response body ({"error": true, "reason": "..."})
		corp = _corpEroare(esec)
		if corp:
			mesaj += " | " + corp
		loc = traceback.extract_tb(esec.__traceback__)[-1] if esec.__traceback__ else None
		unde = " (%s:%s %s)" % (loc.filename.replace("\\", "/").rsplit("/", 1)[-1], loc.lineno, loc.name) if loc else ""
		print("[Weatherinfo] eroare: %s: %s%s" % (type(esec).__name__, mesaj[:300], unde))
	except Exception:
		pass


def _json(url):
	cerere = Request(url, headers={"User-Agent": "HDSatelit-Weather/0.7.1"})
	with urlopen(cerere, timeout=10) as raspuns:
		continut = raspuns.read(_LIMITA + 1)
	if len(continut) > _LIMITA:
		raise ValueError("raspuns prea mare")
	date = json.loads(continut.decode("utf-8"))
	if not isinstance(date, dict) or date.get("error"):
		raise ValueError("raspuns meteo invalid: %s" % (str(date.get("reason", ""))[:200] if isinstance(date, dict) else type(date).__name__))
	return date


def _coordonate(latitude, longitude):
	lat, lon = float(latitude), float(longitude)
	if not math.isfinite(lat) or not math.isfinite(lon):
		raise ValueError("coordonate invalide")
	if not -90 <= lat <= 90 or not -180 <= lon <= 180:
		raise ValueError("coordonate in afara limitelor")
	return lat, lon


def _gol():
	# Native form is kept separately from the plugin's reduced dictionary.
	return {
		"latitude": "", "longitude": "", "timezone": "",
		"current": dict.fromkeys(("time",) + _CURENT, ""),
		"daily": {cheie: [] for cheie in ("time",) + _ZILNIC},
		"current_units": {}, "daily_units": {},
		"hourly": {cheie: [] for cheie in ("time",) + _ORAR}, "hourly_units": {},
		"utc_offset_seconds": 0,
	}


def _full_info(native, mode, geodata, units):
	# Details read the service form, keeping Open-Meteo data separately.
	from datetime import timedelta, timezone
	info = copy.deepcopy(native)
	info["open_meteo"] = copy.deepcopy(native)
	try:
		from Components.config import config
		windunit = config.plugins.OAWeather.windspeedMetricUnit.value
	except Exception:
		windunit = "km/h"
	windunit = "m/s" if windunit == "m/s" else "km/h"
	if windunit == "m/s":
		factor = 0.44704 if units == "imperial" else 1.0 / 3.6
	else:
		factor = 1.609344 if units == "imperial" else 1.0

	def wind_value(value):
		number = _valoare(value, None)
		return number * factor if number is not None else value

	hourly = info.get("hourly", {})
	if not isinstance(hourly, dict):
		hourly = {}
	aliases = {
		"relativehumidity_2m": "relative_humidity_2m",
		"windspeed_10m": "wind_speed_10m",
		"winddirection_10m": "wind_direction_10m",
		"weathercode": "weather_code",
	}
	for old, new in aliases.items():
		if new in hourly:
			hourly[old] = copy.deepcopy(hourly[new])
	for key in ("windspeed_10m", "wind_gusts_10m"):
		if isinstance(hourly.get(key), list):
			hourly[key] = [wind_value(value) for value in hourly[key]]
	hourunits = info.setdefault("hourly_units", {})
	if isinstance(hourunits, dict):
		hourunits["windspeed_10m"] = windunit
		hourunits["wind_gusts_10m"] = windunit
	info["hourly"] = hourly
	# The parser iterates sunrise and indexes sunset with the same index.
	# Absent times remain empty, without invented astronomical events.
	for key in ("sunrise", "sunset"):
		info["daily"][key] = [
			_data_iso(_element(native["daily"], key, index))
			for index in range(len(native["daily"]["time"]))
		]
	if mode == "omw":
		return info

	current = info.get("current", {})
	if not isinstance(current, dict):
		current = {}
	daily = info.get("daily", {})
	if not isinstance(daily, dict):
		daily = {}
	current_aliases = {
		"relative_humidity_2m": "relativehumidity_2m",
		"wind_speed_10m": "windspeed_10m",
		"wind_direction_10m": "winddirection_10m",
		"weather_code": "weathercode",
	}
	for new, old in current_aliases.items():
		if new not in current and old in current:
			current[new] = current[old]
	offset = _valoare(info.get("utc_offset_seconds"), 0)
	if not -86400 < offset < 86400:
		offset = 0
	zone = timezone(timedelta(seconds=offset))

	def iso(value):
		value = _sir(value)
		try:
			datetime.fromisoformat(value)
		except (ValueError, TypeError):
			return ""
		return value

	def timestamp(value):
		value = iso(value)
		if not value:
			return 0
		date = datetime.fromisoformat(value)
		if date.tzinfo is None:
			date = date.replace(tzinfo=zone)
		return int(date.timestamp())

	def symbol(value):
		value = _valoare(value, None)
		return "hds-wmo:%d" % int(value) if value is not None else ""

	def numeric(target, source, fields):
		for outkey, inkey in fields.items():
			value = _valoare(source.get(inkey), None)
			if value is not None:
				target[outkey] = value

	raw_hourly = native.get("hourly", {})
	if not isinstance(raw_hourly, dict):
		raw_hourly = {}
	times = raw_hourly.get("time", [])
	if not isinstance(times, list):
		times = []
	rows = []
	for index, value in enumerate(times):
		value = iso(value)
		if value:
			row = {"time": value}
			for key in raw_hourly:
				if key != "time":
					row[key] = _element(raw_hourly, key, index, None)
			for old, new in aliases.items():
				if new not in row and old in row:
					row[new] = row[old]
			rows.append(row)

	if mode == "msn":
		fields = {
			"baro": "pressure_msl", "temp": "temperature_2m",
			"feels": "apparent_temperature", "rh": "relative_humidity_2m",
			"windSpd": "wind_speed_10m", "windDir": "wind_direction_10m",
			"windGust": "wind_gusts_10m", "uv": "uv_index",
		}

		def msn_row(source):
			text = _text(source.get("weather_code"))
			result = {"pvdrCap": "Open-Meteo", "raintext": text, "summary": text}
			numeric(result, source, fields)
			for key in ("windSpd", "windGust"):
				if key in result:
					result[key] = wind_value(result[key])
			visibility = _valoare(source.get("visibility"), None)
			if visibility is not None:
				result["vis"] = visibility / 1000.0
			result["symbol"] = symbol(source.get("weather_code"))
			return result

		weather_current = msn_row(current)
		weather_current["created"] = iso(current.get("time"))
		days = []
		daytimes = daily.get("time", [])
		if not isinstance(daytimes, list):
			daytimes = []
		for index, day in enumerate(daytimes):
			day = _sir(day)[:10]
			almanac = {
				"sunrise": iso(_element(daily, "sunrise", index)),
				"sunset": iso(_element(daily, "sunset", index)),
				"moonrise": "", "moonset": "",
			}
			# Without the current time there is no correct comparison with sunrise.
			if index == 0 and not weather_current["created"]:
				almanac["sunrise"] = almanac["sunset"] = ""
			hours = []
			for row in rows:
				if row["time"][:10] == day:
					precip = _valoare(row.get("precipitation_probability"), None)
					if precip is None:
						continue
					hour = msn_row(row)
					hour["valid"] = row["time"]
					hour["precip"] = precip
					hours.append(hour)
			days.append({"almanac": almanac, "hourly": hours})
		if days:
			weather = {"current": weather_current, "forecast": {"days": days}}
			info["responses"] = [{"weather": [weather]}]
		return info

	if mode == "owm":
		def owm_row(source):
			main = {}
			wind = {}
			numeric(main, source, {
				"pressure": "pressure_msl", "temp": "temperature_2m",
				"feels_like": "apparent_temperature",
				"humidity": "relative_humidity_2m",
			})
			numeric(wind, source, {
				"speed": "wind_speed_10m", "deg": "wind_direction_10m",
				"gust": "wind_gusts_10m",
			})
			for key in ("speed", "gust"):
				if key in wind:
					wind[key] = wind_value(wind[key])
			result = {
				"main": main, "wind": wind,
				"weather": [{"id": symbol(source.get("weather_code")),
					"description": _text(source.get("weather_code"))}],
			}
			numeric(result, source, {"visibility": "visibility"})
			precip = _valoare(source.get("precipitation_probability"), None)
			if precip is not None:
				result["pop"] = precip / 100.0
			return result

		info.update(owm_row(current))
		info["dt"] = timestamp(current.get("time"))
		info["city"] = {
			"name": _sir(geodata[0]),
			"sunrise": timestamp(_element(daily, "sunrise", 0)),
			"sunset": timestamp(_element(daily, "sunset", 0)),
		}
		info["list"] = []
		for row in rows:
			item = owm_row(row)
			item["dt"] = timestamp(row["time"])
			item["dt_txt"] = datetime.fromtimestamp(item["dt"]).isoformat()
			info["list"].append(item)
	return info


class Weatherinfo:
	def __init__(self, mode="omw", apikey=""):
		# All observed modes use the same service here without a key.
		self._lock = threading.RLock()
		self._generation = 0
		self._thread = None
		self.callback = None
		self.info = {}
		self.set_mode(mode, apikey)

	def stop(self):
		# HTTP request has timeout; shutdown does not wait for the thread and no longer publishes data.
		with self._lock:
			self._generation += 1
			self._thread = None
			self.callback = None
			self._ready = False

	def set_mode(self, mode="omw", apikey=""):
		with self._lock:
			self.stop()
			self.mode = mode
			self.apikey = apikey
			self.info = {}
			self.error = None if mode in ("msn", "omw", "owm") else "mod meteo necunoscut"

	def get_data_ready(self):
		return self._ready and not self.error

	# Same contract used by older versions of weather plugins.
	setmode = set_mode

	@staticmethod
	def direction_sign(grade):
		return _direction(grade)

	@staticmethod
	def convert2icon(source, code):
		# MSN/OWM are local adapters here; we do not claim codes of another service.
		if isinstance(code, str) and code.startswith("hds-wmo:"):
			return _icons(code.split(":", 1)[1])
		return _icons(code) if str(source).upper() == "OMW" else _icons(None)

	def start(self, geodata=None, units="metric", scheme="en-GB", reduced=True, callback=None, cityID=None):
		# Reset also comes from the worker. The callback can request a new location.
		# cityID: received and set aside, as in the OE-Alliance Weatherinfo ("left only for compatibility"); older versions of
		# the OAWeather plugin send it, and without it every refresh crashed with TypeError and the weather did not come.
		with self._lock:
			if callback is not None:
				return self._start(geodata, units, scheme, reduced, callback)
			self.stop()
			generatie, mode = self._generation, self.mode
			self.callback = None
			self.info, self.error = {}, None
		# Caller without callback requests the result on the spot. We do not hold the
		# lock over the network: stop() or a new request can cancel the old publication.
		try:
			rezultat, eroare = self._dateCerute(mode, geodata, units), None
		except Exception as esec:
			rezultat, eroare = None, type(esec).__name__
			_scrieEroarea(esec)
		with self._lock:
			if generatie != self._generation:
				return None
			self.error = eroare
			self.info = {} if eroare else rezultat[0]
			self._ready = not eroare and _detalii_ready(self.info, mode)
			return None if eroare else rezultat[1 if reduced else 0]

	def _dateCerute(self, mode, geodata, units):
		if mode not in ("msn", "omw", "owm"):
			raise ValueError("mod meteo necunoscut")
		if not isinstance(geodata, (tuple, list)) or len(geodata) != 3:
			raise ValueError("localitate invalida")
		if units not in ("metric", "imperial"):
			raise ValueError("unitati invalide")
		date = self._weather(geodata[2], geodata[1], units)
		return _full_info(date, mode, geodata, units), _redus(date, geodata, units)

	def _start(self, geodata, units, scheme, reduced, callback):
		self.stop()
		self.callback = callback
		self.info = {}
		self.error = None
		mode = self.mode

		def lucru():
			# Plugin selection keeps the order name, longitude, latitude.
			return self._dateCerute(mode, geodata, units)

		def incheie(rezultat, eroare):
			self.error = eroare
			self.info = {} if eroare else rezultat[0]
			self._ready = not eroare and _detalii_ready(self.info, mode)
			date = None if eroare else (rezultat[1] if reduced else self.info)
			if self.callback is not None:
				self.callback(date, eroare)

		# scheme is the requested language; Open-Meteo gives codes, texts go through _().
		return self._lanseaza(lucru, incheie, None)

	def _cities(self, weathercity, language, count, country=None):
		count = max(1, min(100, int(count)))
		limba = str(language or "en").replace("_", "-").split("-")[0].lower()
		params = {
			"name": str(weathercity), "language": limba, "count": count,
			"format": "json",
		}
		if country:
			params["countryCode"] = country
		date = _json(_GEOCODARE + "?" + urlencode(params))
		intrari = date.get("results", [])
		if not isinstance(intrari, list):
			raise ValueError("lista de localitati invalida")
		for intrare in intrari[:count]:
			if not isinstance(intrare, dict):
				continue
			try:
				lat, lon = _coordonate(intrare["latitude"], intrare["longitude"])
			except (KeyError, ValueError, TypeError, OverflowError):
				continue
			yield intrare, lon, lat

	def _citylist(self, weathercity, language, count):
		lista = []
		for intrare, lon, lat in self._cities(weathercity, language, count):
			nume = ", ".join(dict.fromkeys(
				_sir(intrare.get(camp)) for camp in ("name", "admin1", "country") if intrare.get(camp)
			))
			if nume:
				lista.append((nume, str(lon), str(lat)))
		return lista

	def request_unique_city(self, name, country, callback):
		"""Only accept a single exact match for a town without coordinates."""
		def lookup():
			match = None
			for row, lon, lat in self._cities(name, "en", 20, country):
				if (row.get("country_code") != country or not isinstance(row.get("name"), str)
						or row["name"].casefold() != name.casefold() or (lat, lon) == (0, 0)):
					continue
				if match is not None:
					return None
				match = (name + ", " + country, lon, lat)
			return match
		return self._request(lookup, callback, None, None)

	def get_citylist(self, weathercity, language, count=15):
		# The observed call waits immediately for a list, without callback.
		# On the main thread we cannot wait for the network; we return an empty failure.
		if threading.current_thread() is threading.main_thread():
			self.error = "cautarea localitatilor necesita fir de lucru"
			return []
		try:
			lista = self._citylist(weathercity, language, count)
			self.error = None
			return lista
		except Exception as eroare:
			self.error = type(eroare).__name__
			return []

	def _weather(self, latitude, longitude, units="metric"):
		"""Weather for a location, via the memory above (_MEMORY): at most one request to the service at _SPACING_S
		seconds and none while the good response is newer than _FRESH_S. Runs on the worker thread (can wait)."""
		lat, lon = _coordonate(latitude, longitude)
		cheie = (round(lat, 4), round(lon, 4), units)
		_citesteDisc()
		with _lacatLoc(cheie):
			with _LACAT_MEMORIE:
				intrare = _MEMORIE.setdefault(cheie, {"date": None, "primit": 0.0, "raspuns": None})
			if intrare["raspuns"] is not None:
				asteapta = intrare["raspuns"] + _SPATIERE_S - _ceas()
				if asteapta > 0:
					_dormi(min(asteapta, _SPATIERE_S))
			acum = _ceas()
			intrare["raspuns"] = acum
			if intrare["date"] is not None and acum - intrare["primit"] < _PROASPAT_S:
				return copy.deepcopy(intrare["date"])
			if _inPauza():
				# 0.7.7: the service refused the address; no request until the end of the pause (see _MEMORY_FILE above)
				if intrare["date"] is not None and acum - intrare["primit"] < _VECHI_S:
					return copy.deepcopy(intrare["date"])
				raise PauzaServiciu("serviciul meteo a limitat cererile acestei adrese; incearca singur din nou peste %d minute"
					% ((_pauza["pana"] - acum + 59) // 60))
			try:
				rezultat = self._cereVremea(lat, lon, units)
			except Exception as esec:
				intrare["raspuns"] = _ceas()
				if _refuzServiciu(esec):
					_punePauza(esec)
					_scrieDisc()
					esec._hds_scris = True
				if intrare["date"] is not None and _ceas() - intrare["primit"] < _VECHI_S:
					_scrieEroarea(esec)
					print("[Weatherinfo] raspunsul de acum %d minute, din memorie" % ((_ceas() - intrare["primit"]) // 60))
					return copy.deepcopy(intrare["date"])
				raise
			intrare["date"], intrare["primit"] = rezultat, _ceas()
			intrare["raspuns"] = intrare["primit"]
			_pauza.update(pas=0, motiv="")
			_scrieDisc()
			return copy.deepcopy(rezultat)

	def _cereVremea(self, lat, lon, units="metric"):
		url = _PROGNOZA + "?" + urlencode({
			"latitude": lat, "longitude": lon, "timezone": "auto",
			"current": ",".join(_CURENT), "daily": ",".join(_ZILNIC),
			"hourly": ",".join(_ORAR),
			"forecast_days": 7, "temperature_unit": "fahrenheit" if units == "imperial" else "celsius",
			"wind_speed_unit": "mph" if units == "imperial" else "kmh",
			"precipitation_unit": "inch" if units == "imperial" else "mm",
		})
		date = _json(url)
		curent, zilnic = date.get("current"), date.get("daily")
		if not isinstance(curent, dict) or not isinstance(zilnic, dict):
			raise ValueError("date meteo lipsa")
		rezultat = _gol()
		for cheie in ("latitude", "longitude", "timezone", "utc_offset_seconds"):
			rezultat[cheie] = date.get(cheie, "")
		rezultat["utc_offset_seconds"] = _valoare(date.get("utc_offset_seconds"), 0)
		for cheie in rezultat["current"]:
			valoare = curent.get(cheie)
			rezultat["current"][cheie] = "" if valoare is None else valoare
		rezultat["current"]["time"] = _data_iso(rezultat["current"]["time"])
		for cheie in rezultat["daily"]:
			valoare = zilnic.get(cheie)
			rezultat["daily"][cheie] = ["" if v is None else v for v in valoare] if isinstance(valoare, list) else []
		for cheie in ("time", "sunrise", "sunset"):
			rezultat["daily"][cheie] = [_data_iso(v) for v in rezultat["daily"][cheie]]
		orar = date.get("hourly", {})
		if isinstance(orar, dict):
			for cheie in rezultat["hourly"]:
				valoare = orar.get(cheie)
				rezultat["hourly"][cheie] = ["" if v is None else v for v in valoare] if isinstance(valoare, list) else []
		for cheie in ("current_units", "daily_units", "hourly_units"):
			valoare = date.get(cheie)
			rezultat[cheie] = valoare if isinstance(valoare, dict) else {}
		return rezultat

	def _lanseaza(self, lucru, incheie, gol):
		with self._lock:
			generatie = self._generation

		def publica(date, eroare):
			with self._lock:
				if generatie != self._generation:
					return
				self._thread = None
				try:
					incheie(date, eroare)
				except Exception as esec:
					print("[Weatherinfo] callback: %s" % type(esec).__name__)

		try:
			from twisted.internet import reactor
		except Exception:
			self.error = "bucla principala indisponibila"
			if threading.current_thread() is threading.main_thread():
				publica(gol, self.error)
			return None

		def lucreaza():
			# Linux worker TID, without changing the interface priority.
			import os
			try:
				os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
			except (AttributeError, OSError):
				pass
			try:
				date, eroare = lucru(), None
			except Exception as esec:
				date, eroare = gol, type(esec).__name__
				_scrieEroarea(esec)
			try:
				reactor.callFromThread(publica, date, eroare)
			except Exception:
				with self._lock:
					if generatie == self._generation:
						self.error = "bucla principala indisponibila"

		try:
			from Tools.HdsFirFundal import FirFundal
			fir = FirFundal(target=lucreaza, name="Weatherinfo")
			self._thread = fir
			fir.start()
			return fir
		except Exception as esec:
			if threading.current_thread() is threading.main_thread():
				publica(gol, type(esec).__name__)
			else:
				try:
					reactor.callFromThread(publica, gol, type(esec).__name__)
				except Exception:
					self.error = "bucla principala indisponibila"
			return None

	def _request(self, lucru, callback, error_callback, gol):
		def incheie(date, esec):
			self.error = esec
			if esec and error_callback is not None:
				error_callback()
			elif callback is not None:
				callback(date)

		return self._lanseaza(lucru, incheie, gol)

	def request_citylist(self, weathercity, language, callback, error_callback=None, count=15):
		# Own extension: callback(list), error_callback(), on the main thread.
		return self._request(
			lambda: self._citylist(weathercity, language, count),
			callback, error_callback, [],
		)

	def request_weather(self, latitude, longitude, callback, error_callback=None):
		# Own extension: native Open-Meteo data; weather codes remain WMO.
		return self._request(
			lambda: self._weather(latitude, longitude),
			callback, error_callback, _gol(),
		)
