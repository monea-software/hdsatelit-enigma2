# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsFusTara.py: time zone found via internet address, from our server, only as long as the user hasn't chosen it themselves.
#
# Why: before, Timezones.autoDetectTimezone asked a foreign service (ip-api.com) once, at interface boot, with 2,5 s
# wait: at the first boot the network wasn't ready yet, so the time zone remained Europe/Bucharest until a reboot; and
# at every boot with internet it overwrote the time zone, even when the user had chosen another one (with VPN: wrong time
# zone). Now:
#   - config.timezone.automat (Yes by default): No = timezone chosen by user, no longer touched. Becomes No by itself when the user
#     chooses a timezone on the TV (Screens/Time.py) or on the web page /clock (Components/HdsCeas.seteaza); the
#     "Timezone by internet" row turns it back to Yes.
#   - the response comes from our server (HdsLoculInternet.ADRESA, /receptor/locul): country and city coordinates. The request
#     is HdsLoculInternet._readUrl, which goes outside the receiver's VPN (ocolesteVpn), so the timezone is the user's local
#     one even with the VPN on (likewise the language chosen by country, Components/HdsLimbaTara.py); For
#     UA: Europe/Kyiv or the alias Europe/Kiev, if it exists in the screen list; otherwise the timezone remains unchanged.
#     For other countries: the "timezone" field if the server provides it; otherwise the country's timezone from /usr/share/zoneinfo/zone.tab
#     (the tzdata-core package, on all models) closest to the coordinates (Spain: Madrid or Canaries; Russia: 11
#     timezones). Only timezones from /etc/timezone.xml (screen list) can be set. No foreign service is queried;
#   - at first boot the assistant language (Components/HdsLimbaTara.py) already queries the server: the timezone uses
#     the same response (a single request). At other boots a dedicated thread waits for the default route (no connection,
#     only kernel tables) and retries until TERMEN_S (after flash the certificate may seem invalid until NTP);
#   - After the first successful NTP of the boot (Components/HdsCeas.py), if the timezone has not been found yet, a new attempt: at the user's,
#     the internet sometimes comes only after a drop, after tens of minutes.
#   - the time zone is set on the enigma2 thread (reactor.callFromThread), not from the thread: the notification of config.timezone.val changes
#     /etc/localtime and TZ.
#
# The file does not import anything from enigma on load: PC tests replace the network, request, thread, files, and
# application.

import json
import math
import threading
import time

FISIER_ZONE = "/usr/share/zoneinfo/zone.tab"
MARIME_MAX = 4096
ASTEPTARE_RETEA_S = 60.0
PAS_RETEA_S = 1.0
TIMP_CERERE_S = 4.0
PAUZA_S = 5.0
TERMEN_S = 180.0
# how long the thread waits for the language response at first boot (HdsLimbaTara.TERMEN_S is 90 s)
ASTEPTARE_LIMBA_S = 100.0

NIMIC = "nimic"
LUCREAZA = "lucreaza"
GATA = "gata"

# Response: the last (code, body) received from the server, also used by the antenna location (HdsLoculInternet, a single request).
_STARE = {"stare": NIMIC, "fus": "", "motiv": "", "dupa_ntp": False, "raspuns": None}
_ZAVOR = threading.Lock()


def N_(text):
	return text


def _t(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


RAND_AUTOMAT = N_("Fus orar după internet")
TEXT_AUTOMAT = N_("Fusul orar se află singur după internet, de la serverul HD Satelit, la fiecare pornire.")
TEXT_ALES = N_("Fusul orar l-ai ales tu și rămâne așa. Pentru cel aflat după internet, pune Da la Fus orar după internet.")


def jurnal(text):
	print("[HdsFusTara] %s" % text)


def stare():
	with _ZAVOR:
		return dict(_STARE)


def _pune(**valori):
	with _ZAVOR:
		_STARE.update(valori)


# ---------------------------------------------------------------- timezone selection (no effects)

def coordonate(text):
	"""Coordinates from zone.tab (ISO 6709: +DDMM+DDDMM or +DDMMSS+DDDMMSS) -> (lat, lon) in degrees; None if not."""
	if not isinstance(text, str) or len(text) < 11 or text[0] not in "+-":
		return None
	for i in range(1, len(text)):
		if text[i] in "+-":
			break
	else:
		return None
	a, b = text[:i], text[i:]

	def grade(t, cifre_grade):
		semn = -1 if t[0] == "-" else 1
		t = t[1:]
		if not t.isdigit() or len(t) not in (cifre_grade + 2, cifre_grade + 4):
			return None
		g, m, s = int(t[:cifre_grade]), int(t[cifre_grade:cifre_grade + 2]), int(t[cifre_grade + 2:] or 0)
		return semn * (g + m / 60.0 + s / 3600.0)
	lat, lon = grade(a, 2), grade(b, 3)
	if lat is None or lon is None:
		return None
	return lat, lon


def citesteZone(cale=None, text=None):
	"""zone.tab -> [(country, lat, lon, timezone)], in file order; [] if missing."""
	if text is None:
		try:
			with open(cale or FISIER_ZONE, "r", encoding="utf-8") as f:
				text = f.read()
		except (IOError, OSError):
			return []
	zone = []
	for rand in text.splitlines():
		if not rand or rand.startswith("#"):
			continue
		c = rand.split("\t")
		if len(c) < 3 or len(c[0]) != 2:
			continue
		xy = coordonate(c[1])
		if xy is None:
			continue
		zone.append((c[0].upper(), xy[0], xy[1], c[2].strip()))
	return zone


def _numar(x, maxim):
	if isinstance(x, bool) or not isinstance(x, (int, float)):
		return None
	x = float(x)
	if math.isnan(x) or math.isinf(x) or not -maxim <= x <= maxim:
		return None
	return x


def dinRaspuns(corp):
	"""Server response body (bytes) -> {"country", "lat", "lon", "timezone"}; lat/lon None and timezone "" when
	missing. ValueError if unusable (without country code nothing is known)."""
	if not isinstance(corp, (bytes, bytearray)) or len(corp) > MARIME_MAX:
		raise ValueError("raspuns lipsa sau prea mare")
	try:
		d = json.loads(bytes(corp).decode("utf-8"))
	except (UnicodeDecodeError, ValueError):
		raise ValueError("raspunsul nu e JSON")
	if not isinstance(d, dict):
		raise ValueError("raspunsul nu e un obiect")
	tara = d.get("tara")
	if not isinstance(tara, str) or len(tara) != 2 or not all("A" <= c <= "Z" for c in tara.upper()):
		raise ValueError("codul tarii lipseste sau nu e bun")
	lat, lon = _numar(d.get("lat"), 90), _numar(d.get("lon"), 180)
	if lat is None or lon is None or (abs(lat) < 0.01 and abs(lon) < 0.01):
		lat = lon = None
	fus = d.get("fus")
	if not isinstance(fus, str) or not 0 < len(fus) <= 64 or not all(ch.isalnum() or ch in "/_-+" for ch in fus):
		fus = ""
	return {"tara": tara.upper(), "lat": lat, "lon": lon, "fus": fus}


def distantaKm(lat1, lon1, lat2, lon2):
	f1, f2 = math.radians(lat1), math.radians(lat2)
	df, dl = f2 - f1, math.radians(lon2 - lon1)
	a = math.sin(df / 2) ** 2 + math.cos(f1) * math.cos(f2) * math.sin(dl / 2) ** 2
	return 2 * 6371.0 * math.asin(min(1.0, math.sqrt(a)))


def alegeFus(loc, zone, disponibile):
	"""location (from dinRaspuns), zones (citesteZone), available (timezones from timezone.xml) -> (timezone, motive); timezone "" when
	it cannot be chosen without guessing"""
	disponibile = set(disponibile or ())
	# Points in zone.tab do not delimit the territory of a timezone.
	if loc["tara"] == "UA":
		for fus in ("Europe/Kyiv", "Europe/Kiev"):
			if fus in disponibile:
				return fus, _t("Fusul automat pentru Ucraina.")
		return "", _t("Fusurile Europe/Kyiv și Europe/Kiev lipsesc din lista receptorului; fusul actual rămâne neschimbat.")
	if loc.get("fus") and loc["fus"] in disponibile:
		return loc["fus"], "fusul dat de server"
	ale_tarii = [z for z in zone if z[0] == loc["tara"] and z[3] in disponibile]
	if not ale_tarii:
		return "", "tara %s nu are niciun fus in lista receptorului" % loc["tara"]
	if len(ale_tarii) == 1:
		return ale_tarii[0][3], "singurul fus al tarii %s" % loc["tara"]
	if loc.get("lat") is None:
		return "", "tara %s are mai multe fusuri, iar serverul nu a dat locul" % loc["tara"]
	z = min(ale_tarii, key=lambda z: distantaKm(loc["lat"], loc["lon"], z[1], z[2]))
	return z[3], "cel mai apropiat fus al tarii %s" % loc["tara"]


# ---------------------------------------------------------------- user sign and screen timezones (enigma)

def automat():
	"""True as long as the user has not chosen the timezone themselves (config.timezone.automat); True also when the sign does not exist yet."""
	try:
		from Components.config import config
		el = config.timezone.content.items.get("automat")
		return True if el is None else bool(el.value)
	except Exception:
		return True


def _disponibile():
	"""[(name from screen, timezone)] from /etc/timezone.xml (Components/Timezones.py)."""
	from Components.Timezones import timezones
	return list(timezones.timezones)


def aplica(fus, motiv):
	"""On the enigma2 thread: set the timezone in config.timezone.val (its notification changes /etc/localtime), if the user has not
	chosen it in the meantime. -> True if something changed."""
	if not automat():
		jurnal("fusul %s nu se pune: omul a ales intre timp fusul" % fus)
		return False
	from Components.config import config, configfile
	nume = next((a for (a, b) in _disponibile() if b == fus), None)
	if nume is None:
		return False
	el = config.timezone.val
	if el.value == nume:
		jurnal("fusul ramane %s (%s)" % (fus, motiv))
		return False
	el.value = nume
	el.save()
	configfile.save()
	jurnal("fusul pus dupa internet: %s (%s)" % (fus, motiv))
	return True


def _peFirulPrincipal(functie):
	principal = getattr(threading, "main_thread", None)
	if principal is not None and threading.current_thread() is principal():
		functie()
		return
	from twisted.internet import reactor
	reactor.callFromThread(functie)


# ---------------------------------------------------------------- request (on thread)

def _locul():
	from Components import HdsLoculInternet
	return HdsLoculInternet


def _limba():
	from Components import HdsLimbaTara
	return HdsLimbaTara


def raspunsLimba(ceas=None, dormi=None, limba=None):
	"""At first boot: the response received by the language search (waits while it works). -> (code, body) or None if
	the language did not query the server (or received no response)."""
	ceas = ceas or time.monotonic
	dormi = dormi or time.sleep
	try:
		L = limba or _limba()
		inceput = ceas()
		while L.inLucru():
			if ceas() - inceput >= ASTEPTARE_LIMBA_S:
				return None
			dormi(0.5)
		s = L.stare()
	except Exception:
		return None
	if s.get("cod") in (200, 404):
		return s["cod"], s.get("corp") or b""
	return None


def cere(retea_=None, citeste_url=None, ceas=None, dormi=None, adresa=None):
	"""Blocking, only on thread: -> (code, body) or (None, motive)."""
	ceas = ceas or time.monotonic
	dormi = dormi or time.sleep
	if retea_ is None or citeste_url is None or adresa is None:
		L = _locul()
		retea_ = retea_ or L.retea
		citeste_url = citeste_url or L._citesteUrl
		adresa = adresa or L.ADRESA
	inceput = ceas()
	while not retea_():
		if ceas() - inceput >= ASTEPTARE_RETEA_S:
			return None, "fara retea"
		dormi(PAS_RETEA_S)
	while True:
		try:
			return citeste_url(adresa, TIMP_CERERE_S, MARIME_MAX)
		except Exception as e:
			motiv = "eroare de retea %s" % type(e).__name__
			if ceas() - inceput + PAUZA_S >= TERMEN_S:
				return None, motiv
			dormi(PAUZA_S)


def afla(raspuns=None, zone=None, disponibile=None, **k):
	"""-> (timezone, motive). `raspuns` = (code, body) already received (first boot); otherwise a request."""
	cod, corp = raspuns if raspuns is not None else cere(**k)
	if cod is None:
		return "", corp
	_pune(raspuns=(cod, corp))
	if cod == 404:
		return "", "adresa fara loc in baza serverului"
	if cod != 200:
		return "", "serverul a raspuns HTTP %s" % cod
	try:
		loc = dinRaspuns(corp)
	except ValueError as e:
		return "", "raspunsul serverului nu se poate folosi (%s)" % e
	if zone is None:
		zone = citesteZone()
	if disponibile is None:
		disponibile = [b for (a, b) in _disponibile()]
	return alegeFus(loc, zone, disponibile)


def _lucreaza(prima, aplica_=None, pe_fir=None, **k):
	try:
		raspuns = raspunsLimba() if prima else None
		fus, motiv = afla(raspuns=raspuns, **k)
	except Exception as e:
		fus, motiv = "", "eroare %s" % type(e).__name__
	_pune(stare=GATA, fus=fus, motiv=motiv)
	if not fus:
		jurnal("fusul nu s-a aflat: %s" % motiv)
		return
	aplica_ = aplica_ or aplica
	(pe_fir or _peFirulPrincipal)(lambda: aplica_(fus, motiv))


def porneste(prima=False, fir=None, **k):
	"""Starts discovery on a daemon thread (does not wait). Nothing if the user has chosen the timezone or if the thread is already working."""
	if not automat():
		return False
	with _ZAVOR:
		if _STARE["stare"] == LUCREAZA:
			return False
		_STARE.update(stare=LUCREAZA, fus="", motiv="")

	def functie():
		_lucreaza(prima, **k)
	if fir is not None:
		fir(functie)
		return True
	t = threading.Thread(target=functie, name="HdsFusTara")
	t.daemon = True
	t.start()
	return True


def laPornire(prima=None, **k):
	"""From Components/SetupDevices.py, by language (HdsLimbaTara.laPornire). Do not discard."""
	try:
		_pune(stare=NIMIC, fus="", motiv="", dupa_ntp=False, raspuns=None)
		if not automat():
			jurnal("fusul orar l-a ales omul: nu se cauta")
			return
		if prima is None:
			prima = _limba()._primaPornire()
		porneste(prima=prima, **k)
	except Exception as e:
		jurnal("aflarea fusului nu a pornit: %r" % (e,))


def dupaNtp(**k):
	"""From Components/HdsCeas.py, on the enigma2 thread, after a successful NTP: a new attempt, once per boot, if the timezone has
	not been found yet. Do not throw."""
	try:
		s = stare()
		if s["dupa_ntp"] or s["stare"] == LUCREAZA or (s["stare"] == GATA and s["fus"]):
			return False
		_pune(dupa_ntp=True)
		return porneste(prima=False, **k)
	except Exception as e:
		jurnal("aflarea fusului dupa NTP: %r" % (e,))
		return False


def omulAAles():
	"""From screen and web, when the user chooses a timezone: No sign, saved."""
	try:
		from Components.config import config
		el = config.timezone.content.items.get("automat")
		if el is not None and el.value:
			el.value = False
			el.save()
	except Exception as e:
		jurnal("semnul fusului ales: %r" % (e,))


def textStare():
	"""Status row for screen and web."""
	return _t(TEXT_AUTOMAT) if automat() else _t(TEXT_ALES)
