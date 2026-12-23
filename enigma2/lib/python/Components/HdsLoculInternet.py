# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsLoculInternet.py - antenna location found after the receiver's internet address. The unique USALS motor location
# remains in Components/HdsLocul.py; here it is found and written via HdsLocul.seteaza (source "internet").
#
# Until 0.7.9 the found location was only a proposal: the user chose "Find location by internet" and answered Yes to a question
# (location by address is approximate, sometimes the provider's city). From 0.8.0 (LOC2: default as long as there is internet,
# inactive only without internet) it is the default location. Until ANT0712A, with the motor configured, the result remained a proposal
# until a "Yes" on the screen or web page; the request ("On the receiver no antenna moves without a 'Yes'. Move
# what you want"): with the motor, the location is written the same as without a motor, and the location chosen by the user (city
# from table, written coordinates, previous tuner settings) remains theirs, as before (HdsLocul.automat()). On the motor, the type
# row says that the location by internet is approximate (TEXT_MOTOR_AUTOMAT). Like this:
#   - as long as HdsLocul.automatic() (human has not chosen a city or coordinates themselves), the location is found
#     itself at every boot (laPornire, from Components/SetupDevices.py: same answer as timezone, Components/HdsFusTara.py,
#     so no extra request when timezone already asked), after the first successful NTP if it didn't work at boot (dupaNtp)
#     and when opening the screen or web page; it is written only when it differs from the current location (set does
#     sec.update(), which forgets motor position), and while the antenna rotates or a recording runs it tries again later;
#   - "Find location via internet" (screen, web) re-finds the internet location and writes it immediately.
#   - With a VPN turned on on the receiver, the request goes out directly, bypassing the tunnel (LOC3, ocolesteVpn below), so the
#     server sees the user's home address, not the VPN server's; when it cannot go out directly, no request is sent.
#   - Without a route to the internet (read locally from /proc/net/route and /proc/net/ipv6_route, no connection), no request is
#     sent: the last known location remains, and the user can choose from the list of countries and cities.
#   - With a route: a single HTTPS GET request to our server (ADDRESS), without parameters and without anything about the receiver. The
#     server sees only the internet address from which the request comes, searches for the city in its database (DB-IP Lite, CC BY
#     4.0), and responds with the city, country, and coordinates; it does not keep the address. No foreign service is queried.
#   - The response is verified (size, JSON, each field, coordinate limits); a city from the image table (HdsLocul.orase,
#     the cities file) located at most RAZA_KM away, in the same country, takes its place: the Romanian name and coordinates
#     from the table, like choosing from the list.
#   - the list of countries and cities opens on the city from the table closest to the found location (pentruLista), even if
#     the found city is not in the table.
#
# Thread enigma2 does not wait: the request runs on a separate thread (Search.start), the location is written on thread
# enigma2 (reactor.callFromThread), and the screen and web page ask for the status (Search.status) on a clock. On import,
# nothing from enigma is touched, so that PC tests can place fake objects; the request, route, and threads can be replaced from
# tests.
import hashlib
import json
import math
import threading
import time
import unicodedata

ADRESA = "https://stb.hdsatelit.com/receptor/locul"
TIMP_S = 8.0
# How long the user waits at most: urlopen does not limit name resolution (DNS), which with a route but without internet can take
# tens of seconds; after LIMITA_S, the search is "server did not respond", and the delayed thread response is no longer taken.
LIMITA_S = TIMP_S + 4.0
MARIME_MAX = 4096
RAZA_KM = 10.0
# how far away the city in the table can be on which the list opens, when the found country is not in the table (pentruLista)
RAZA_LISTA_KM = 1500.0
# How long a found location remains valid for confirmation from the web page (its mark).
VALABIL_S = 1800.0
AGENT = "hdsatelit-receptor/1"
FISIER_RUTE4 = "/proc/net/route"
FISIER_RUTE6 = "/proc/net/ipv6_route"
# Attribution required by the server database license, when the response does not provide it.
SURSA_IMPLICITA = "IP Geolocation by DB-IP (db-ip.com), CC BY 4.0"
LUNGIME_ORAS = 80
LUNGIME_SURSA = 160

# Route flags from the Linux kernel (include/uapi/linux/route.h).
RTF_UP = 0x0001
RTF_REJECT = 0x0200

NIMIC = "nimic"
LUCREAZA = "lucreaza"
GASIT = "gasit"
EROARE = "eroare"
FARA_RETEA = "fara_retea"


def N_(text):
	return text


def _t(text):
	"""the enigma2 translation (the _ function from builtins), or the text itself on PC"""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


OPTIUNE = N_("Află locul după internet")
# Until ANT0712A: the question and the row on the motor (nothing puts them there anymore; they remain marked for catalogs).
INTREBARE_MOTOR = N_("Loc aproximativ după internet: %(loc)s (%(coordonate)s). Pentru antena cu motor trebuie locul exact; orașul furnizorului poate fi departe de casă. Folosești aceste coordonate pentru antenă?")
TEXT_MOTOR = N_("Pe antena cu motor, confirmă locul aproximativ după internet sau scrie coordonatele exacte ale antenei.")
# ANT0712A: the type of location on the motorized antenna, when found automatically via internet (the reason for the old question, as information).
TEXT_MOTOR_AUTOMAT = N_("Locul se află singur după internet și e aproximativ. Dacă antena cu motor nu nimerește sateliții, scrie coordonatele exacte ale casei.")
CAUT = N_("Caut locul după adresa de internet a receptorului...")
MESAJ_FARA_RETEA = N_("Receptorul nu are internet acum, deci locul nu se poate afla singur. Alege țara și orașul din listă.")
MESAJ_NU_RASPUNDE = N_("Serverul HD Satelit nu a răspuns sau nu poate da locul acum. Alege țara și orașul din listă.")
MESAJ_STRICAT = N_("Răspunsul serverului HD Satelit nu se poate folosi. Alege țara și orașul din listă.")
MESAJ_NEGASIT = N_("După adresa de internet a receptorului nu se știe orașul. Alege țara și orașul din listă.")
MESAJ_PREA_DES = N_("Locul s-a cerut de prea multe ori de la această adresă de internet. Încearcă peste un minut sau alege țara și orașul din listă.")
MESAJ_EXPIRAT = N_("Locul găsit nu mai este cel arătat. Caută din nou sau alege țara și orașul din listă.")
NOTA_SURSA = N_("Coordonatele orașelor din listă: %s. Locul după internet vine de la serverul HD Satelit, care nu păstrează adresa de internet.")
TEXT_SERVER = N_("prin serverul HD Satelit")
# Type of location, on TV and on the web page (LOC2).
TEXT_AUTOMAT = N_("Locul se află singur după internet. Dacă nu e orașul tău, alege-l din listă.")
# %s = OPTION row, translated (same name as in the screen list).
TEXT_ALES = N_("Locul l-ai ales tu. Ca să se afle singur, alege: %s.")


def jurnal(text):
	print("[HdsLoculInternet] %s" % text)


def _locul():
	from Components import HdsLocul
	return HdsLocul


# ---------------------------------------------------------------- internet route (local files only)

def _citesteRanduri(cale):
	try:
		with open(cale, "r", encoding="utf-8") as f:
			return f.read().splitlines()
	except (IOError, OSError):
		return []


def _steaguri(text):
	try:
		return int(text, 16)
	except ValueError:
		return None


def _ruta4(cale):
	"""An IPv4 default route started, not refused, on a real interface (not lo, not *)."""
	for rand in _citesteRanduri(cale)[1:]:
		c = rand.split()
		if len(c) < 8:
			continue
		interfata, destinatie, steaguri, masca = c[0], c[1], _steaguri(c[3]), c[7]
		if steaguri is None or destinatie != "00000000" or masca != "00000000":
			continue
		if steaguri & RTF_UP and not steaguri & RTF_REJECT and interfata not in ("lo", "*"):
			return True
	return False


def _ruta6(cale):
	"""An IPv6 default route (::/0) started, not refused, on a real interface; the ::/0 'unreachable' route on lo, which
	the kernel puts itself, does not count."""
	for rand in _citesteRanduri(cale):
		c = rand.split()
		if len(c) < 10:
			continue
		destinatie, prefix, steaguri, interfata = c[0], c[1], _steaguri(c[8]), c[9]
		if steaguri is None or destinatie != "0" * 32 or prefix != "00":
			continue
		if steaguri & RTF_UP and not steaguri & RTF_REJECT and interfata != "lo":
			return True
	return False


def retea(rute4=None, rute6=None):
	"""True if the receiver has a default route (IPv4 or IPv6). No connection: only kernel route tables.
	Without a route, no request goes out."""
	return _ruta4(rute4 or FISIER_RUTE4) or _ruta6(rute6 or FISIER_RUTE6)


# ---------------------------------------------------------------- bypassing the receiver's VPN (LOC3)
#
# From 0.8.0, the VPN does not apply to what is located after the user's internet location: the antenna location,
# time zone (HdsFusTara), and the language chosen solely by country (HdsLimbaTara). All three request our server via _citesteUrl,
# so the bypass only happens here.
#
# How: when a tunnel interface exists on the receiver (image VPN, Components/HdsVpn.py: hdsvpn0..5 and ipsec0, routed via table
# 51830 and "ip rule" rules; or a OpenVPN/WireGuard set up differently: tun, tap, wg), the IPv4 addresses of the server receive a
# /32 route in the main table for the duration of the request, via the default route gateway in main (the one before the VPN,
# which HdsVpn does not touch). The HdsVpn rule "lookup main suppress_prefixlength 0" lets a /32 pass before the VPN table (and
# before the total stop, "unreachable default" from the VPN table), and a /32 also beats the /1 halves of a foreign OpenVPN. After "ip route
# replace", it is verified with "ip -4 route get" that the output is the direct interface; the request goes only to the routed
# addresses (IPv4; the certificate and SNI remain those of the server name), and the routes are removed in finally. Without a tunnel
# interface, no command runs: the request is the one used until now. When the bypass is not possible
# (no direct default route in main, "ip" fails, the check shows the whole tunnel), the request does not leave: the location, time
# zone, and language remain the known ones, so the engine does not move to the VPN server's city. A VPN on the
# user's router is not visible from the receiver and cannot be bypassed: in that case, the server sees the VPN output, and the user
# chooses their city from the list.

# tunnel interfaces: OpenVPN tun/tap, WireGuard wg, HdsVpn hdsvpnN, strongSwan kernel-libipsec ipsec0
PREFIXE_TUNEL = ("tun", "tap", "wg", "hdsvpn", "ipsec")
FISIER_INTERFETE = "/proc/net/dev"
PROGRAM_IP = "/sbin/ip"
TIMP_IP_S = 5
RTF_GATEWAY = 0x0002
# How many IPv4 addresses of the server are routed at most (Cloudflare gives two).
MAX_ADRESE = 4
# PC probes: fn(argv without /sbin/ip, time) -> (code, text); fn(host, port) -> [IPv4 addresses].
RULATOR = None
REZOLVA = None
_ZAVOR_OCOLIRE = threading.Lock()


class FaraOcolire(IOError):
	"""VPN turned on on the receiver, but the request cannot go out directly: it does not go out."""


def interfeteTunel(cale=None):
	"""Names of the receiver's VPN tunnel interfaces (from /proc/net/dev, without any connection)."""
	rez = []
	for rand in _citesteRanduri(cale or FISIER_INTERFETE):
		if ":" not in rand:
			continue
		nume = rand.split(":", 1)[0].strip()
		# tunl0 (ipip) exists on some kernels without any VPN
		if nume.startswith(PREFIXE_TUNEL) and not nume.startswith("tunl"):
			rez.append(nume)
	return rez


def _ipDinHex(text):
	"""IPv4 address from /proc/net/route (host byte order, little-endian on all receivers)."""
	import socket
	import struct
	return socket.inet_ntoa(struct.pack("<I", int(text, 16)))


def poartaDirecta(rute4=None):
	"""(interface, gateway or None) of the IPv4 default route in the main table that is not on a tunnel, with the lowest
	metric; None if it does not exist (e.g., a foreign VPN that replaced the default route)."""
	bune = []
	for rand in _citesteRanduri(rute4 or FISIER_RUTE4)[1:]:
		c = rand.split()
		if len(c) < 8 or c[1] != "00000000" or c[7] != "00000000":
			continue
		steaguri = _steaguri(c[3])
		if steaguri is None or not steaguri & RTF_UP or steaguri & RTF_REJECT:
			continue
		if c[0] in ("lo", "*") or c[0].startswith(PREFIXE_TUNEL):
			continue
		try:
			metrica = int(c[6])
			poarta = _ipDinHex(c[2]) if steaguri & RTF_GATEWAY else None
		except (ValueError, OSError):
			continue
		bune.append((metrica, c[0], poarta))
	if not bune:
		return None
	bune.sort(key=lambda x: x[0])
	return bune[0][1], bune[0][2]


def _ip(argv, timp=TIMP_IP_S):
	if RULATOR is not None:
		return RULATOR(list(argv), timp)
	import subprocess
	try:
		p = subprocess.run([PROGRAM_IP] + list(argv), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
			stderr=subprocess.STDOUT, timeout=timp)
		return p.returncode, p.stdout.decode("utf-8", "replace")
	except (OSError, subprocess.SubprocessError) as e:
		return -1, "%s: %s" % (type(e).__name__, e)


def iesirea(adresa):
	"""interface on which a packet currently leaves for `adresa` (ip -4 route get, with VPN rules); None if
	route is refused (total stop) or unknown"""
	import re
	cod, text = _ip(["-4", "route", "get", adresa])
	if cod != 0:
		return None
	m = re.search(r"\bdev\s+(\S+)", text)
	return m.group(1) if m else None


def _adreseIpv4(gazda, port):
	if REZOLVA is not None:
		return list(REZOLVA(gazda, port))
	import socket
	rez = []
	for _f, _t2, _p, _c, sa in socket.getaddrinfo(gazda, port, socket.AF_INET, socket.SOCK_STREAM):
		if sa[0] not in rez:
			rez.append(sa[0])
	return rez


def _rutaArgv(adresa, interfata, poarta):
	return [adresa + "/32"] + (["via", poarta] if poarta else []) + ["dev", interfata]


def _deschideSpre(adrese):
	"""urlopen on the given IPv4 addresses (in order), with the server name kept for certificate, SNI, and Host."""
	import socket
	import http.client
	import urllib.request

	def conecteaza(adresa, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, source_address=None, *a, **k):
		eroare = None
		for ip in adrese:
			try:
				return socket.create_connection((ip, adresa[1]), timeout, source_address)
			except (OSError, socket.error) as e:
				eroare = e
		raise eroare or IOError("nicio adresa")

	class _Conexiune(http.client.HTTPSConnection):
		def __init__(self, *a, **k):
			http.client.HTTPSConnection.__init__(self, *a, **k)
			self._create_connection = conecteaza

	class _Https(urllib.request.HTTPSHandler):
		def https_open(self, req):
			return self.do_open(_Conexiune, req, context=self._context)

	return urllib.request.build_opener(_Https()).open


def ocolesteVpn(adresa, cerere, tunele=None, rute4=None):
	"""Run `cerere(deschide)` with the request to `adresa` going direct, not through the receiver VPN.
	`deschide(Request, timeout=)` is the urlopen to use. Throw FaraOcolire when direct exit is not possible."""
	try:
		from urllib.parse import urlsplit
	except ImportError:  # Python 2, PC only
		from urlparse import urlsplit
	tunele = interfeteTunel() if tunele is None else tunele
	if not tunele:
		return cerere(None)
	u = urlsplit(adresa)
	poarta = poartaDirecta(rute4)
	if poarta is None:
		raise FaraOcolire("VPN pornit (%s), dar nicio ruta implicita directa in main" % ",".join(tunele))
	interfata, gw = poarta
	adrese = _adreseIpv4(u.hostname, u.port or 443)[:MAX_ADRESE]
	if not adrese:
		raise FaraOcolire("serverul nu are adresa IPv4")
	with _ZAVOR_OCOLIRE:
		puse = []
		try:
			for ip in adrese:
				if iesirea(ip) == interfata:
					continue
				cod, text = _ip(["-4", "route", "replace"] + _rutaArgv(ip, interfata, gw))
				if cod != 0:
					raise FaraOcolire("ip route replace %s: %s" % (ip, text.strip()[:200]))
				puse.append(ip)
				dev = iesirea(ip)
				if dev != interfata:
					raise FaraOcolire("%s iese tot pe %s" % (ip, dev))
			jurnal("VPN pornit (%s): cererea iese direct pe %s" % (",".join(tunele), interfata))
			return cerere(_deschideSpre(adrese))
		finally:
			for ip in puse:
				cod, text = _ip(["-4", "route", "del"] + _rutaArgv(ip, interfata, gw))
				if cod != 0:
					jurnal("ruta %s/32 nu s-a scos: %s" % (ip, text.strip()[:200]))


# ---------------------------------------------------------------- request and response verification

def _citesteUrl(adresa, timp, limita):
	"""(HTTP code, body) for a GET; throw only on network errors (no response, timeout, certificate). Read
	body at most up to limit + 1 bytes. With VPN on the receiver, the request goes direct (ocolesteVpn)."""
	return ocolesteVpn(adresa, lambda deschide: _citesteUrlPrin(deschide, adresa, timp, limita))


def _citesteUrlPrin(deschide, adresa, timp, limita):
	try:
		from urllib.request import Request, urlopen
		from urllib.error import HTTPError
	except ImportError:  # Python 2, PC only
		from urllib2 import Request, urlopen, HTTPError
	cerere = Request(adresa, headers={"User-Agent": AGENT, "Accept": "application/json", "Accept-Encoding": "identity"})
	try:
		r = (deschide or urlopen)(cerere, timeout=timp)
	except HTTPError as e:
		try:
			corp = e.read(limita + 1)
		except Exception:
			corp = b""
		return e.code, corp
	try:
		return r.getcode(), r.read(limita + 1)
	finally:
		r.close()


def _numar(x, maxim):
	if isinstance(x, bool) or not isinstance(x, (int, float)):
		return None
	x = float(x)
	if math.isnan(x) or math.isinf(x) or not -maxim <= x <= maxim:
		return None
	return x


def _text(x, maxim):
	"""A short text to display: NFC form, no control characters, no spaces at the ends; None if missing or
	too long."""
	if not isinstance(x, str):
		return None
	x = unicodedata.normalize("NFC", x)
	x = u"".join(c for c in x if not unicodedata.category(c).startswith("C")).strip()
	if not x or len(x) > maxim:
		return None
	return x


def verifica(corp):
	"""Response body (bytes) -> {"city", "country", "tara_nume", "lat_mii", "lon_mii", "source"}; ValueError with reason
	if it cannot be used. Coordinates are in thousandths of a degree, north and east positive."""
	if not isinstance(corp, (bytes, bytearray)):
		raise ValueError("corpul nu e octeti")
	if len(corp) > MARIME_MAX:
		raise ValueError("raspuns prea mare")
	try:
		d = json.loads(bytes(corp).decode("utf-8"))
	except (UnicodeDecodeError, ValueError):
		raise ValueError("raspunsul nu e JSON")
	if not isinstance(d, dict):
		raise ValueError("raspunsul nu e un obiect")
	lat, lon = _numar(d.get("lat"), 90), _numar(d.get("lon"), 180)
	if lat is None or lon is None:
		raise ValueError("coordonate lipsa sau in afara limitelor: %r, %r" % (d.get("lat"), d.get("lon")))
	if abs(lat) < 0.01 and abs(lon) < 0.01:
		raise ValueError("coordonatele 0, 0 nu sunt un loc")
	tara = d.get("tara")
	if not isinstance(tara, str) or len(tara) != 2 or not all("A" <= c <= "Z" for c in tara.upper()):
		raise ValueError("codul tarii lipseste sau nu e bun: %r" % (tara,))
	oras = _text(d.get("oras"), LUNGIME_ORAS)
	if oras is None:
		raise ValueError("orasul lipseste sau nu e bun")
	return {"oras": oras, "tara": tara.upper(), "tara_nume": _text(d.get("tara_nume"), LUNGIME_ORAS) or "",
		"lat_mii": int(round(lat * 1000)), "lon_mii": int(round(lon * 1000)),
		"sursa": _text(d.get("sursa"), LUNGIME_SURSA) or SURSA_IMPLICITA}


def distantaKm(lat1, lon1, lat2, lon2):
	"""Distance on the sphere (haversine), in km; coordinates in degrees."""
	f1, f2 = math.radians(lat1), math.radians(lat2)
	df, dl = f2 - f1, math.radians(lon2 - lon1)
	a = math.sin(df / 2) ** 2 + math.cos(f1) * math.cos(f2) * math.sin(dl / 2) ** 2
	return 2 * 6371.0 * math.asin(min(1.0, math.sqrt(a)))


def potrivesteTabel(rez, orase=None):
	"""The nearest city from the image table, in the same country and at most RAZA_KM, replaces the found one (name and
	coordinates from the table, din_tabel=True); otherwise, those from the server remain, rounded to 0,01 degrees, as in the
	table. `orase` (samples): [(name, lat_mii, lon_mii)] of the country."""
	rez = dict(rez)
	if orase is None:
		try:
			orase = _locul().orase(rez["tara"])
		except Exception as e:
			jurnal("tabelul oraselor: %r" % (e,))
			orase = []
	lat, lon = rez["lat_mii"] / 1000.0, rez["lon_mii"] / 1000.0
	cel_mai_bun = None
	for nume, lat_t, lon_t in orase:
		d = distantaKm(lat, lon, lat_t / 1000.0, lon_t / 1000.0)
		if d <= RAZA_KM and (cel_mai_bun is None or d < cel_mai_bun[0]):
			cel_mai_bun = (d, nume, lat_t, lon_t)
	if cel_mai_bun is not None:
		rez.update(oras=cel_mai_bun[1], lat_mii=int(cel_mai_bun[2]), lon_mii=int(cel_mai_bun[3]), din_tabel=True)
	else:
		rez.update(lat_mii=int(round(rez["lat_mii"] / 10.0)) * 10, lon_mii=int(round(rez["lon_mii"] / 10.0)) * 10,
			din_tabel=False)
	return rez


def _celMaiAproape(lat, lon, orase):
	"""(distance in km, name) of the city from `orase` [(name, lat_mii, lon_mii)] closest to lat, lon (degrees); None
	when the list is empty"""
	cel = None
	for nume, lat_t, lon_t in orase:
		d = distantaKm(lat, lon, lat_t / 1000.0, lon_t / 1000.0)
		if cel is None or d < cel[0]:
			cel = (d, nume)
	return cel


def pentruLista(rez, orase=None, coduri=None):
	"""Country/city from the image table where the list opens when the location is not found: the city closest to the
	found location in the found country, regardless of distance (potrivesteTabel replaces it only within RAZA_KM).
	When the found country is not in the table: the closest city of any country in the table, within RAZA_LISTA_KM.
	("", "") when nothing matches (the list opens at the current location). `orase(cod)` -> [(name, lat_mii,
	lon_mii)] and `coduri` (country codes) are replaced in probes."""
	try:
		lat, lon = rez["lat_mii"] / 1000.0, rez["lon_mii"] / 1000.0
		din_fisier = orase is None
		orase = orase or _locul().orase
		cel = _celMaiAproape(lat, lon, orase(rez["tara"]))
		if cel is not None:
			return rez["tara"], cel[1]
		if din_fisier and coduri is None:
			# Everyone from a single read of the city file (not one read per country)
			for cod, nume, lat_t, lon_t in _locul().toateOrasele():
				d = distantaKm(lat, lon, lat_t / 1000.0, lon_t / 1000.0)
				if d <= RAZA_LISTA_KM and (cel is None or d < cel[0]):
					cel = (d, nume, cod)
			return (cel[2], cel[1]) if cel is not None else ("", "")
		if coduri is None:
			coduri = [cod for cod, _nume in _locul().tari()]
		for cod in coduri:
			g = _celMaiAproape(lat, lon, orase(cod))
			if g is not None and g[0] <= RAZA_LISTA_KM and (cel is None or g[0] < cel[0]):
				cel = (g[0], g[1], cod)
		if cel is not None:
			return cel[2], cel[1]
	except Exception as e:
		jurnal("orasul pentru lista: %r" % (e,))
	return "", ""


def _mesajCeas(eroare):
	"""The text "receiver clock is wrong" when the certificate fails due to the clock (Components/HdsCeasHttps.py)"""
	try:
		from Components import HdsCeasHttps
		return HdsCeasHttps.mesaj(eroare)
	except Exception:
		return None


def cauta(citeste_url=None, adresa=None, timp=TIMP_S):
	"""Request and verification. Blocking: only on the search thread. -> (FOUND, result) or (ERROR, user message).
	`citeste_url(address, time, limit)` -> (HTTP code, body) is replaced in probes."""
	citeste_url = citeste_url or _citesteUrl
	try:
		cod, corp = citeste_url(adresa or ADRESA, timp, MARIME_MAX)
	except Exception as e:
		jurnal("cererea nu a mers: %s: %s" % (type(e).__name__, e))
		return EROARE, _mesajCeas(e) or _t(MESAJ_NU_RASPUNDE)
	if cod == 429:
		return EROARE, _t(MESAJ_PREA_DES)
	if cod == 404:
		# 404 with {"error": "not found"} is the service response (address has no city in the database); any other 404 (web
		# server page, service not yet deployed) means the server cannot provide the location
		try:
			negasit = json.loads(bytes(corp).decode("utf-8")).get("eroare") == "negasit"
		except Exception:
			negasit = False
		return EROARE, _t(MESAJ_NEGASIT if negasit else MESAJ_NU_RASPUNDE)
	if cod != 200:
		jurnal("serverul a raspuns HTTP %s" % cod)
		return EROARE, _t(MESAJ_NU_RASPUNDE)
	try:
		rez = verifica(corp)
	except ValueError as e:
		jurnal("raspuns respins: %s" % e)
		return EROARE, _t(MESAJ_STRICAT)
	return GASIT, potrivesteTabel(rez)


# ---------------------------------------------------------------- human-readable texts

def numeTara(rez):
	"""Country name in the image table (Romanian), otherwise the one from the server, otherwise the code"""
	try:
		nume = _locul().numeTara(rez["tara"])
	except Exception:
		nume = ""
	return nume or rez.get("tara_nume") or rez["tara"]


def textCoordonate(rez):
	try:
		return _locul().textCoordonate(rez["lat_mii"], rez["lon_mii"], 2)
	except Exception:
		return "%.2f, %.2f" % (rez["lat_mii"] / 1000.0, rez["lon_mii"] / 1000.0)


def textLoc(rez):
	return u"%s, %s" % (rez["oras"], numeTara(rez))


def textSursa(rez):
	return u"%s, %s" % (rez["sursa"], _t(TEXT_SERVER))


def textFel():
	"""What the current location does: found automatically via internet (on the motor, sequentially as it is approximate) or chosen by the user"""
	try:
		if _locul().automat():
			return _t(TEXT_MOTOR_AUTOMAT) if _locul().areMotor() else _t(TEXT_AUTOMAT)
		return _t(TEXT_ALES) % _t(OPTIUNE)
	except Exception:
		return ""


def semn(rez):
	"""Found location sign: web page confirms exactly the location shown"""
	text = u"%s|%s|%d|%d" % (rez["tara"], rez["oras"], rez["lat_mii"], rez["lon_mii"])
	return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- search (single, for screen and web page)

def _firDaemon(functie):
	t = threading.Thread(target=functie, name="hds-locul-internet")
	t.daemon = True
	t.start()
	return t


def _peFirulPrincipal(functie):
	"""`functie` on thread enigma2 (the location is written to config and kernel only from there)"""
	principal = getattr(threading, "main_thread", None)
	if principal is not None and threading.current_thread() is principal():
		functie()
		return
	from twisted.internet import reactor
	reactor.callFromThread(functie)


def laFel(rez, L=None):
	"""True when the found location is the same as the current one (same coordinates, same country and city): do not rewrite
	(seteaza would trigger sec.update(), which forgets the motor position)"""
	L = L or _locul()
	try:
		st = L.stare()
	except Exception:
		return False
	return bool(st.get("stabilit")) and L.locul() == (int(rez["lat_mii"]), int(rez["lon_mii"])) and \
		st.get("tara") == rez["tara"] and st.get("oras") == rez["oras"]


def aplica(rez, actualizeaza_sec=True, L=None, confirmat=True):
	"""The found location becomes the antenna location, and on the motor (ANT0712A: without prompt; `confirmat` no longer changes
	anything). On thread enigma2. -> (True, "") (written or already the same) or (False, reason for the user: antenna is rotating,
	a recording...)"""
	L = L or _locul()
	if laFel(rez, L):
		jurnal("locul dupa internet ramane %s" % textLoc(rez))
		return True, ""
	ok, text = L.seteaza(rez["lat_mii"], rez["lon_mii"], rez["tara"], rez["oras"], L.SURSA_INTERNET,
		actualizeaza_sec=actualizeaza_sec)
	if ok:
		jurnal("locul dupa internet scris: %s" % textLoc(rez))
	return ok, text


def intrebareMotor(rez):
	"""Old prompt text on the motor (until ANT0712A); nothing triggers it anymore"""
	return _t(INTREBARE_MOTOR) % {"loc": textLoc(rez), "coordonate": textCoordonate(rez)}


def _alegerea(L=None):
	"""Snapshot of the choice, including manual rewriting of the same location."""
	L = L or _locul()
	st = L.stare()
	return (getattr(L, "revizie", lambda: 0)(), L.automat(), st.get("stabilit"),
		st.get("lat"), st.get("lon"), st.get("tara"), st.get("oras"), st.get("sursa"))


class Cautare(object):
	"""Common TV/web search. With write=True, the result reaches the main thread and is applied, with or without motor (ANT0712A), only
	as long as the location is still the one from the internet or the user requested it now (la_cerere)."""

	def __init__(self, cauta_=None, retea_=None, fir=None, ceas=None, pe_fir=None, aplica_=None):
		self._cauta = cauta_ or cauta
		self._retea = retea_ or retea
		self._fir = fir or _firDaemon
		self._ceas = ceas or time.time
		self._peFir = pe_fir or _peFirulPrincipal
		self._aplica = aplica_ or aplica
		self._zavor = threading.Lock()
		self._generatie = 0
		self._inceput = None
		self._scrie = False
		self._actualizeaza_sec = True
		self._laCerere = False
		self._alegere = None
		self._pune(NIMIC)

	def _pune(self, stare, rezultat=None, mesaj="", scris=None, mesaj_scris="", confirmare=False):
		self._stare = stare
		self._rezultat = rezultat
		self._mesaj = mesaj
		self._scris = scris
		self._mesajScris = mesaj_scris
		self._confirmare = confirmare
		self._semn = (semn(rezultat) + "-%d" % self._generatie) if rezultat is not None else ""
		# City from the table where the list opens (once, when the location is found)
		self._lista = pentruLista(rezultat) if rezultat is not None else ("", "")
		self._cand = self._ceas() if rezultat is not None else None

	def porneste(self, scrie=False, actualizeaza_sec=True, la_cerere=False):
		"""True: a search started (or was already in progress). False: the receiver has no route to the internet, so no request
		leaves; stare() says why. With `scrie`, the found location is applied (also on the motor, ANT0712A)."""
		with self._zavor:
			if self._confirmare and self._alegere == _alegerea() and self._cand is not None and \
					0 <= self._ceas() - self._cand <= VALABIL_S:
				return True
			if self._stare == LUCREAZA:
				self._scrie = self._scrie or scrie
				self._laCerere = self._laCerere or la_cerere
				if la_cerere:
					# A new press can follow a manual selection; we reuse the network,
					# but the proposal now belongs to this explicit request.
					self._alegere = _alegerea()
				return True
		if not self._retea():
			with self._zavor:
				self._generatie += 1
				self._pune(FARA_RETEA, mesaj=_t(MESAJ_FARA_RETEA))
			return False
		with self._zavor:
			self._generatie += 1
			generatie = self._generatie
			self._scrie = scrie
			self._actualizeaza_sec = actualizeaza_sec
			self._laCerere = la_cerere
			self._alegere = _alegerea()
			self._pune(LUCREAZA, mesaj=_t(CAUT))
			self._inceput = self._ceas()
		self._fir(lambda: self._lucreaza(generatie))
		return True

	def _lucreaza(self, generatie):
		try:
			stare, x = self._cauta()
		except Exception as e:
			jurnal("cautarea: %r" % (e,))
			stare, x = EROARE, _t(MESAJ_NU_RASPUNDE)
		with self._zavor:
			if generatie != self._generatie:
				return
			scrie, actualizeaza_sec = self._scrie, self._actualizeaza_sec
		if stare == GASIT and scrie:
			self._peFir(lambda: self._scrieSiPune(generatie, x, actualizeaza_sec))
			return
		with self._zavor:
			if generatie != self._generatie:
				return
			if stare == GASIT:
				self._pune(GASIT, rezultat=x)
			else:
				self._pune(EROARE, mesaj=x)

	def _scrieSiPune(self, generatie, rez, actualizeaza_sec):
		# Verification precedes any effect, including an expected callback on the main thread.
		with self._zavor:
			if generatie != self._generatie:
				return
		# User manually chose a city or coordinates while searching (response may arrive after ~12 s): their choice remains
		try:
			automat = self._alegere == _alegerea() and (self._laCerere or _locul().automat())
		except Exception:
			automat = False
		if not automat:
			jurnal("locul gasit nu se scrie: omul a ales intre timp locul")
			with self._zavor:
				if generatie == self._generatie:
					self._pune(GASIT, rezultat=rez, scris=None)
			return
		try:
			ok, text = self._aplica(rez, actualizeaza_sec=actualizeaza_sec)
		except Exception as e:
			jurnal("scrierea locului gasit: %r" % (e,))
			ok, text = False, _t(MESAJ_NU_RASPUNDE)
		with self._zavor:
			if generatie != self._generatie:
				return
			if ok:
				self._alegere = _alegerea()
			self._pune(GASIT, rezultat=rez, scris=bool(ok), mesaj_scris=text or "")

	def propune(self, rez):
		"""Common result at boot, without write or new network request. Until ANT0712A, boot requested it on
		the motor (proposal with prompt); now nothing calls it."""
		with self._zavor:
			if self._stare == LUCREAZA or (self._confirmare and self._alegere == _alegerea()):
				return
			self._generatie += 1
			self._alegere = _alegerea()
			self._pune(GASIT, rezultat=rez, confirmare=True)

	def renunta(self, semn_):
		"""Refusing the proposal does not write the mode or coordinates and invalidates old confirmations."""
		with self._zavor:
			if not semn_ or semn_ != self._semn or not self._confirmare:
				return False
			self._generatie += 1
			self._pune(NIMIC)
		return True

	def stare(self):
		"""{"state", "message", "sign", "found": {...} or None, "written": True/False/None, "mesaj_scris"}: a copy, good for
		the screen and page. A search that passes LIMITA_S becomes an error here ("server did not respond"); its thread no
		longer changes anything."""
		with self._zavor:
			if self._stare == LUCREAZA and self._inceput is not None and \
					not 0 <= self._ceas() - self._inceput <= LIMITA_S:
				jurnal("cautarea a trecut de %d s" % LIMITA_S)
				self._generatie += 1
				self._pune(EROARE, mesaj=_t(MESAJ_NU_RASPUNDE))
			st, rez, mesaj, s, lista = self._stare, self._rezultat, self._mesaj, self._semn, self._lista
			scris, mesaj_scris = self._scris, self._mesajScris
			confirmare = self._confirmare and self._alegere == _alegerea() and \
				self._cand is not None and 0 <= self._ceas() - self._cand <= VALABIL_S
		d = {"stare": st, "mesaj": mesaj, "semn": s, "gasit": None, "scris": scris, "mesaj_scris": mesaj_scris}
		# ANT0712A: no prompt (keys remain, empty, for old screens and pages); an old proposal
		# (propune) can still be used with uses(sign)
		d["confirmare"] = bool(confirmare)
		d["intrebare"] = ""
		if st == GASIT and rez is not None:
			# tara_lista and oras_lista: where the list opens (the found city may be missing from the table)
			d["gasit"] = {"oras": rez["oras"], "tara": rez["tara"], "tara_nume": numeTara(rez),
				"lat": rez["lat_mii"] / 1000.0, "lon": rez["lon_mii"] / 1000.0, "coordonate": textCoordonate(rez),
				"sursa": textSursa(rez), "loc": textLoc(rez), "din_tabel": bool(rez.get("din_tabel")),
				"tara_lista": lista[0], "oras_lista": lista[1]}
		return d

	def foloseste(self, semn_=None, actualizeaza_sec=True):
		"""Explicit confirmation of the found location (HdsLocul.set, internet source). With `semn_`, only
		if it is indeed the shown location and VALABIL_S has not passed. -> (True, "") or (False, reason)."""
		with self._zavor:
			st, rez, s, cand = self._stare, self._rezultat, self._semn, self._cand
			alegere, scris = self._alegere, self._scris
		if st != GASIT or rez is None or (semn_ is not None and semn_ != s):
			return False, _t(MESAJ_EXPIRAT)
		acum = self._ceas()
		if cand is not None and not 0 <= acum - cand <= VALABIL_S:
			return False, _t(MESAJ_EXPIRAT)
		if alegere != _alegerea():
			return False, _t(MESAJ_EXPIRAT)
		if scris:
			return True, ""
		ok, text = aplica(rez, actualizeaza_sec=actualizeaza_sec, confirmat=True)
		if ok:
			_locul().alegeInternet()
			with self._zavor:
				self._confirmare = False
				self._scris, self._mesajScris = True, ""
				self._alegere = _alegerea()
		return ok, text


CAUTARE = Cautare()


# ---------------------------------------------------------------- auto-location at startup (LOC2)

# How many times and at what interval to retry writing when the antenna is rotating or a recording is active
REINCERCARI = 10
PAUZA_REINCERCARE_S = 120.0
# How long the boot thread waits for the timezone response (HdsFusTara: until TERMEN_S, 180 s, plus language wait)
ASTEPTARE_FUS_S = 300.0

_PORNIRE = {"facut": False, "dupa_ntp": False, "lucreaza": False}
_ZAVOR_PORNIRE = threading.Lock()


def _fus():
	from Components import HdsFusTara
	return HdsFusTara


def _maiTarziu(secunde, functie):
	from twisted.internet import reactor
	reactor.callLater(secunde, functie)


def _raspunsPornire(fus=None, ceas=None, dormi=None):
	"""(code, body) for the boot location: response received by the timezone (one request per boot), otherwise
	our request (HdsFusTara.cere: waits for route, retries on network errors)"""
	F = fus or _fus()
	ceas = ceas or time.monotonic
	dormi = dormi or time.sleep
	inceput = ceas()
	try:
		while F.stare().get("stare") == F.LUCREAZA and ceas() - inceput < ASTEPTARE_FUS_S:
			dormi(1.0)
		r = F.stare().get("raspuns")
	except Exception:
		r = None
	if r and r[0] == 200:
		return r
	return F.cere()


def _dinRaspuns(raspuns):
	"""(code, body) -> result matched with the table or None"""
	cod, corp = raspuns
	if cod != 200:
		jurnal("locul la pornire: serverul a raspuns %s" % (corp if cod is None else "HTTP %s" % cod))
		return None
	try:
		return potrivesteTabel(verifica(corp))
	except ValueError as e:
		jurnal("locul la pornire: raspuns respins: %s" % e)
		return None


def _scrieLaPornire(rez, ramase, L=None, mai_tarziu=None, alegere=None):
	"""On the enigma2 thread: found location, if the location is still the one from the internet; while antenna is rotating
	or recording is active, one more attempt after PAUZA_REINCERCARE_S (at most REINCERCARI times)"""
	L = L or _locul()
	if not L.automat() or (alegere is not None and alegere != _alegerea(L)):
		jurnal("locul l-a ales omul intre timp: ramane")
		return False
	# ANT0712A: location is also written on the motor (previously it was only a proposal with a prompt)
	ok, text = aplica(rez, L=L)
	if ok:
		# The optional weather plugin may have loaded before the network was ready.
		from sys import modules
		plugin = modules.get("Plugins.Extensions.OAWeather.plugin")
		if plugin is not None:
			from Components.HdsAdaptariPluginuri import completeazaFavoriteMeteo
			completeazaFavoriteMeteo(plugin)
		return True
	jurnal("locul dupa internet nu s-a scris acum (%s)" % text)
	if ramase > 0:
		(mai_tarziu or _maiTarziu)(PAUZA_REINCERCARE_S, lambda: _scrieLaPornire(rez, ramase - 1, L, mai_tarziu, alegere))
	return False


def _lucreazaPornire(raspuns_=None, pe_fir=None, mai_tarziu=None, alegere=None):
	try:
		rez = _dinRaspuns((raspuns_ or _raspunsPornire)())
	except Exception as e:
		jurnal("locul la pornire: %r" % (e,))
		rez = None
	finally:
		with _ZAVOR_PORNIRE:
			_PORNIRE["lucreaza"] = False
	if rez is None:
		return False
	with _ZAVOR_PORNIRE:
		_PORNIRE["facut"] = True
	(pe_fir or _peFirulPrincipal)(lambda: _scrieLaPornire(rez, REINCERCARI, mai_tarziu=mai_tarziu, alegere=alegere))
	return True


def porneste(fir=None, L=None, **k):
	"""Automatic discovery, on a thread (non-blocking). Nothing when the user has chosen the location or when the thread is already working.
	With receiver VPN on, the request goes out directly (ocolesteVpn)."""
	L = L or _locul()
	if not L.automat():
		jurnal("locul l-a ales omul: nu se cauta dupa internet")
		return False
	with _ZAVOR_PORNIRE:
		if _PORNIRE["lucreaza"]:
			return False
		_PORNIRE["lucreaza"] = True
	alegere = _alegerea(L)
	(fir or _firDaemon)(lambda: _lucreazaPornire(alegere=alegere, **k))
	return True


def laPornire(**k):
	"""From Components/SetupDevices.py, after timezone (HdsFusTara.laPornire). Do not discard."""
	try:
		return porneste(**k)
	except Exception as e:
		jurnal("aflarea locului la pornire nu a pornit: %r" % (e,))
		return False


def dupaNtp(**k):
	"""From Components/HdsCeas.py, after a successful NTP: one more attempt, once per boot, if the location has not been found yet
	(internet sometimes comes only after a drop). Do not discard."""
	try:
		with _ZAVOR_PORNIRE:
			if _PORNIRE["facut"] or _PORNIRE["dupa_ntp"] or _PORNIRE["lucreaza"]:
				return False
			_PORNIRE["dupa_ntp"] = True
		return porneste(**k)
	except Exception as e:
		jurnal("aflarea locului dupa NTP: %r" % (e,))
		return False
