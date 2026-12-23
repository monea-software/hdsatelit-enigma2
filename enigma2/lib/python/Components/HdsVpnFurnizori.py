# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsVpnFurnizori.py: "choose provider, enter account, choose country", no files, for VPN providers that have
# an OFFICIAL and documented path. Unified logic for the TV screen (Screens/HdsVpnFurnizor.py) and for the web
# page /vpn-provider (Plugins/Extensions/HdsWebControl/vpn_furnizori_web.py). Profiles created here proceed
# through public functions in Components/HdsVpn.py (import, salveazaCont, change, pornesteVpn): same whitelist,
# same 0600 files, same startup. The file changes nothing in HdsVpn.py.
#
# Providers with an official path (verified on 11.11.2026, sources in work-session/parallel-1111b/STAGE-V3-*):
#   mullvad WireGuard. Their "WireGuard on Linux terminal (advanced)" page and their mullvad-wg.sh script: public
#              server list (api.mullvad.net/public/relays/wireguard/v1/) and public key registration with account
#              number (POST api.mullvad.net/wg, in request body). The private key is created ON the receiver
#              (X25519 below) and goes nowhere; the same key works for all servers, so it is registered only once (the
#              account has a limited number of devices). The account number is not kept. nordvpn OpenVPN
#   with service credentials (not the email). Nord does not have a documented server list; official ones are the
#              ovpn.zip archive (their Linux guide, 68 MB) and the address of a server file (their OpenWrt guide). Only
#              the archive CONTENTS are read (two HTTP Range requests, ~3,3 MB), from which server names by country are
#              extracted, then server files for the chosen country are downloaded (as many as the "Servers by country"
#              row requests; over PRAG_ARHIVA from the same archive, with Range, in pieces placed in order).
#   pia Private Internet Access, OpenVPN with the username (p...) and password from the purchase email. Official archive
#              from their article "Linux - Set Up a Manual OpenVPN Connection Through Terminal" (166 of regions).
#              The disable-occ directive in their files is not in the HdsVpn.py whitelist; it is removed before
#              import (it only stops an option matching check, the link works without it). surfshark
#   OpenVPN with service credentials (Manual setup > Credentials). Official archive from their article "How to
#              set up manual OpenVPN connection using Linux Terminal".
#   ipvanish OpenVPN with IPVanish account username and password. PUBLIC directory configs.ipvanish.com/openvpn/v2.6.0-0/
#              from their Linux guides ("OpenVPN: Linux Command-Line", "OpenVPN setup in Ubuntu"; their site refuses
#              our tools, the coordinator read the guides in Chrome on 11.11.2026): server list from the directory
#              page, some servers from the chosen country, ca.ipvanish.com.crt alongside when missing from the file.
#              PIA's
# token path (WireGuard, addKey) is not used: the token lasts 24 hours and addKey requests it in the address.
#
# Providers without an official path for third-party devices (Proton VPN, ExpressVPN, CyberGhost, Windscribe, HMA) have
# only help text (where to get files and service data, according to their page), and files are imported from the VPN screen.
# CyberGhost: configuration is done in the online account (VPN, Configure Device, protocol, country, group, Save, View).
#
# What the user gets: choose provider, enter account (only once; the saved one is not requested again), choose country. The receiver
# downloads, imports one server per city (Nord and IPVanish: 3, 10 or all servers in the country, according to the "Servers by
# country" row, without exceeding HdsVpn.MAX_PROFILURI and the receiver's free space), chooses the first one, installs
# programs if missing, and starts the VPN (if VPN is already running on another server, it restarts it).
#
# User data (username, password, account number, private key) does not enter the log (_log hides it, then
# HdsVpn.log), does not enter any address (Mullvad: in the POST request body), and does not end up in the settings backup:
# everything stays in HdsVpn.FOLDER (/etc/hdsatelit-vpn, 0700), 0600 files. Only HTTPS, with verified
# certificate (ssl.create_default_context), no proxy, redirects only to https; responses have maximum size.
#
# THREAD: network functions run only through HdsVpn.JOBS (one thread at a time, shared by TV and web page); the
# screen and page read status(), which makes no requests. After a successful configuration, _after() waits for the
# job to finish and applies (change, program installation, VPN startup) on its own small thread. The file imports
# nothing from enigma2 upon loading: PC tests provide V (HdsVpn module), DOWNLOADER, and SYNC.

import base64
import ipaddress
import json
import os
import random
import re
import struct
import threading
import time
import zipfile
import zlib
import io

# PC tests: HdsVpn module, who makes HTTPS requests (url, data, interval, maximum) -> (code, bytes); LOC_LIBER:
# function that returns free bytes on the HdsVpn.DOSAR partition (on receiver os.statvfs).
V = None
DESCARCATOR = None
LOC_LIBER = None

MAX_DESCARCARE = 8 * 1024 * 1024
MAX_JSON = 2 * 1024 * 1024
MAX_FISIER = 65536
MAX_ORASE = 60
# "Servers per country" for NordVPN and IPVanish (tamiciav7, LinuxSat 164122 #970681: others show dozens of servers in France,
# Italy, Switzerland). Until 0.7.6 there were only 3, a simplicity choice from the first version (V3, 11.11.2026), not a
# technical limit. Now the user chooses 3, 10, or all (0); default 10 (second opinion, 15.11.2026). The number is the target
# for the country: those already added are kept and only missing ones are added. Measured on 15.11.2026: Nord has 7425 UDP
# servers in 156 countries (us 2615, uk 832, de 360, fr 255, it 171, ch 154, ro 29), file ~2.9 KB; IPVanish 3598 (us 1713).
SERVERE_ALESE = 10
ALEGERI_SERVERE = (3, 10, 0)
CU_ALEGERE_SERVERE = ("nordvpn", "ipvanish")
# "all" does not fill the receiver: at most HdsVpn.MAX_PROFILURI servers in total and at least LOC_RAMAS free on the settings
# partition after they are added (MARIME_SERVER: the file, its disk block, and index row, calculated with a buffer).
LOC_RAMAS = 10 * 1024 * 1024
MARIME_SERVER = 6 * 1024
# Nord, over PRAG_ARHIVA servers: files from the official archive, with Range requests in pieces arranged sequentially
# (a country's servers are sequential in ovpn.zip: Switzerland, 154 servers, = one ~660 KB request instead of 154).
# GOL_ARHIVA: how far the next file can be to fit in the same request; REZERVA_ANTET: extra field of the local header.
PRAG_ARHIVA = 10
GOL_ARHIVA = 65536
REZERVA_ANTET = 1024
# file by file (IPVanish, Nord up to PRAG_ARHIVA): how many simultaneous requests; servers are added to the receiver in batches.
FIRE_DESCARCARE = 4
LOT_IMPORT = 250
TIMP_S = 30
VALABIL_LISTA_S = 6 * 3600
VALABIL_ARHIVA_S = 3600
ASTEPTARE_LUCRARE_S = 1800

LUCRARE_TARI = "furnizor-tari"
LUCRARE_CONFIGURARE = "furnizor-configurare"

CALE_FURNIZORI = "/furnizori.json"          # under HdsVpn.DOSAR: whose account is saved (no secrets).
CALE_MULLVAD = "/furnizor-mullvad.json"     # under HdsVpn.DOSAR: private key and tunnel address (0600).

ADRESA_MULLVAD_SERVERE = "https://api.mullvad.net/public/relays/wireguard/v1/"
ADRESA_MULLVAD_CHEIE = "https://api.mullvad.net/wg"
DNS_MULLVAD = "10.64.0.1"
PORT_MULLVAD = 51820
ADRESA_NORD_ARHIVA = "https://downloads.nordcdn.com/configs/archives/servers/ovpn.zip"
ADRESA_NORD_SERVER = "https://downloads.nordcdn.com/configs/files/ovpn_udp/servers/%s.nordvpn.com.udp.ovpn"
ADRESA_PIA = "https://www.privateinternetaccess.com/openvpn/openvpn.zip"
ADRESA_SURFSHARK = "https://surfshark.com/api/v1/server/configurations"
ADRESA_IPVANISH = "https://configs.ipvanish.com/openvpn/v2.6.0-0/"


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: text is translated upon use."""
	return text


def _hv():
	global V
	if V is None:
		from Components import HdsVpn
		V = HdsVpn
	return V


SINCRON = False   # tests: _dupa() applies immediately, without a thread.


# ---------------------------------------------------------------- countries (ISO code, English name from PIA files,
# Romanian name, translated on display)

TARI = (
	("ad", "andorra", N_("Andorra")), ("ae", "united_arab_emirates", N_("Emiratele Arabe Unite")),
	("af", "afghanistan", N_("Afganistan")), ("ag", "antigua_and_barbuda", N_("Antigua și Barbuda")),
	("al", "albania", N_("Albania")), ("am", "armenia", N_("Armenia")), ("ao", "angola", N_("Angola")),
	("ar", "argentina", N_("Argentina")), ("at", "austria", N_("Austria")), ("au", "australia", N_("Australia")),
	("az", "azerbaijan", N_("Azerbaidjan")), ("ba", "bosnia_and_herzegovina", N_("Bosnia și Herțegovina")),
	("bb", "barbados", N_("Barbados")), ("bd", "bangladesh", N_("Bangladesh")), ("be", "belgium", N_("Belgia")),
	("bf", "burkina_faso", N_("Burkina Faso")), ("bg", "bulgaria", N_("Bulgaria")), ("bh", "bahrain", N_("Bahrain")),
	("bj", "benin", N_("Benin")), ("bm", "bermuda", N_("Bermude")), ("bn", "brunei", N_("Brunei")),
	("bo", "bolivia", N_("Bolivia")), ("br", "brazil", N_("Brazilia")), ("bs", "bahamas", N_("Bahamas")),
	("bt", "bhutan", N_("Bhutan")), ("bw", "botswana", N_("Botswana")), ("bz", "belize", N_("Belize")),
	("ca", "canada", N_("Canada")), ("ch", "switzerland", N_("Elveția")), ("cl", "chile", N_("Chile")),
	("cn", "china", N_("China")), ("co", "colombia", N_("Columbia")), ("cr", "costa_rica", N_("Costa Rica")),
	("cv", "cape_verde", N_("Capul Verde")), ("cy", "cyprus", N_("Cipru")), ("cz", "czech_republic", N_("Cehia")),
	("de", "germany", N_("Germania")), ("dk", "denmark", N_("Danemarca")),
	("do", "dominican_republic", N_("Republica Dominicană")), ("dz", "algeria", N_("Algeria")),
	("ec", "ecuador", N_("Ecuador")), ("ee", "estonia", N_("Estonia")), ("eg", "egypt", N_("Egipt")),
	("es", "spain", N_("Spania")), ("et", "ethiopia", N_("Etiopia")), ("fi", "finland", N_("Finlanda")),
	("fj", "fiji", N_("Fiji")), ("fr", "france", N_("Franța")), ("gb", "united_kingdom", N_("Regatul Unit")),
	("gd", "grenada", N_("Grenada")), ("ge", "georgia", N_("Georgia")), ("gh", "ghana", N_("Ghana")),
	("gi", "gibraltar", N_("Gibraltar")), ("gl", "greenland", N_("Groenlanda")), ("gm", "gambia", N_("Gambia")),
	("gq", "equatorial_guinea", N_("Guineea Ecuatorială")), ("gr", "greece", N_("Grecia")),
	("gt", "guatemala", N_("Guatemala")), ("gu", "guam", N_("Guam")), ("gy", "guyana", N_("Guyana")),
	("hk", "hong_kong", N_("Hong Kong")), ("hn", "honduras", N_("Honduras")), ("hr", "croatia", N_("Croația")),
	("ht", "haiti", N_("Haiti")),
	("hu", "hungary", N_("Ungaria")), ("id", "indonesia", N_("Indonezia")), ("ie", "ireland", N_("Irlanda")),
	("il", "israel", N_("Israel")), ("im", "isle_of_man", N_("Insula Man")), ("in", "india", N_("India")),
	("iq", "iraq", N_("Irak")), ("is", "iceland", N_("Islanda")), ("it", "italy", N_("Italia")),
	("je", "jersey", N_("Jersey")), ("jm", "jamaica", N_("Jamaica")), ("jo", "jordan", N_("Iordania")),
	("jp", "japan", N_("Japonia")), ("ke", "kenya", N_("Kenya")), ("kg", "kyrgyzstan", N_("Kârgâzstan")),
	("kh", "cambodia", N_("Cambodgia")), ("km", "comoros", N_("Comore")), ("kr", "south_korea", N_("Coreea de Sud")),
	("kw", "kuwait", N_("Kuweit")), ("ky", "cayman_islands", N_("Insulele Cayman")),
	("kz", "kazakhstan", N_("Kazahstan")), ("la", "laos", N_("Laos")), ("lb", "lebanon", N_("Liban")),
	("lc", "saint_lucia", N_("Sfânta Lucia")), ("li", "liechtenstein", N_("Liechtenstein")),
	("lk", "sri_lanka", N_("Sri Lanka")), ("lr", "liberia", N_("Liberia")), ("ls", "lesotho", N_("Lesotho")),
	("lt", "lithuania", N_("Lituania")), ("lu", "luxembourg", N_("Luxemburg")), ("lv", "latvia", N_("Letonia")),
	("ly", "libya", N_("Libia")), ("ma", "morocco", N_("Maroc")), ("mc", "monaco", N_("Monaco")),
	("md", "moldova", N_("Republica Moldova")), ("me", "montenegro", N_("Muntenegru")),
	("mg", "madagascar", N_("Madagascar")), ("mk", "north_macedonia", N_("Macedonia de Nord")),
	("mm", "myanmar", N_("Myanmar")), ("mn", "mongolia", N_("Mongolia")), ("mo", "macao", N_("Macao")),
	("mr", "mauritania", N_("Mauritania")), ("mt", "malta", N_("Malta")), ("mu", "mauritius", N_("Mauritius")),
	("mv", "maldives", N_("Maldive")), ("mw", "malawi", N_("Malawi")), ("mx", "mexico", N_("Mexic")),
	("my", "malaysia", N_("Malaysia")), ("mz", "mozambique", N_("Mozambic")), ("ng", "nigeria", N_("Nigeria")),
	("ni", "nicaragua", N_("Nicaragua")),
	("nl", "netherlands", N_("Țările de Jos")), ("no", "norway", N_("Norvegia")), ("np", "nepal", N_("Nepal")),
	("nz", "new_zealand", N_("Noua Zeelandă")), ("pa", "panama", N_("Panama")), ("pe", "peru", N_("Peru")),
	("pg", "papua_new_guinea", N_("Papua-Noua Guinee")), ("ph", "philippines", N_("Filipine")),
	("pk", "pakistan", N_("Pakistan")), ("pl", "poland", N_("Polonia")), ("pr", "puerto_rico", N_("Puerto Rico")),
	("pt", "portugal", N_("Portugalia")), ("py", "paraguay", N_("Paraguay")), ("qa", "qatar", N_("Qatar")),
	("ro", "romania", N_("România")), ("rs", "serbia", N_("Serbia")), ("sa", "saudi_arabia", N_("Arabia Saudită")),
	("sc", "seychelles", N_("Seychelles")), ("se", "sweden", N_("Suedia")), ("sg", "singapore", N_("Singapore")),
	("si", "slovenia", N_("Slovenia")), ("sk", "slovakia", N_("Slovacia")), ("sl", "sierra_leone", N_("Sierra Leone")),
	("sm", "san_marino", N_("San Marino")), ("sn", "senegal", N_("Senegal")), ("so", "somalia", N_("Somalia")),
	("sr", "suriname", N_("Suriname")), ("sv", "el_salvador", N_("El Salvador")), ("td", "chad", N_("Ciad")),
	("th", "thailand", N_("Thailanda")), ("tj", "tajikistan", N_("Tadjikistan")), ("tn", "tunisia", N_("Tunisia")),
	("tr", "turkey", N_("Turcia")), ("tt", "trinidad_and_tobago", N_("Trinidad și Tobago")),
	("tw", "taiwan", N_("Taiwan")), ("tz", "tanzania", N_("Tanzania")), ("ua", "ukraine", N_("Ucraina")),
	("us", "united_states", N_("Statele Unite")), ("uy", "uruguay", N_("Uruguay")),
	("uz", "uzbekistan", N_("Uzbekistan")), ("ve", "venezuela", N_("Venezuela")), ("vn", "vietnam", N_("Vietnam")),
	("ws", "samoa", N_("Samoa")), ("ye", "yemen", N_("Yemen")), ("za", "south_africa", N_("Africa de Sud")),
	("zm", "zambia", N_("Zambia")),
)
_TARA = dict((c, ro) for c, _en, ro in TARI)
_ENGLEZA = dict((en, c) for c, en, _ro in TARI)
_COD = re.compile(r"^[a-z]{2}\Z")


def codTara(cod):
	"""ISO code from the provider code (Nord and Surfshark write uk for United Kingdom)."""
	cod = (cod or "").lower()
	return "gb" if cod == "uk" else cod


def numeTara(cod):
	"""Country name in the receiver's language; an unknown code remains in uppercase."""
	ro = _TARA.get(cod)
	return _(ro) if ro else (cod or "?").upper()


# ---------------------------------------------------------------- X25519 (RFC 7748), for key WireGuard

_P = 2 ** 255 - 19


def _x25519(scalar, u):
	k = bytearray(scalar)
	k[0] &= 248
	k[31] &= 127
	k[31] |= 64
	k = int.from_bytes(bytes(k), "little")
	uu = bytearray(u)
	uu[31] &= 127
	x1 = int.from_bytes(bytes(uu), "little") % _P
	x2, z2, x3, z3, schimb = 1, 0, x1, 1, 0
	for t in range(254, -1, -1):
		bit = (k >> t) & 1
		schimb ^= bit
		if schimb:
			x2, x3, z2, z3 = x3, x2, z3, z2
		schimb = bit
		a = x2 + z2
		aa = a * a % _P
		b = x2 - z2
		bb = b * b % _P
		e = aa - bb
		c = x3 + z3
		d = x3 - z3
		da = d * a % _P
		cb = c * b % _P
		x3 = (da + cb) * (da + cb) % _P
		z3 = x1 * (da - cb) * (da - cb) % _P
		x2 = aa * bb % _P
		z2 = e * (aa + 121665 * e) % _P
	if schimb:
		x2, x3, z2, z3 = x3, x2, z3, z2
	return (x2 * pow(z2, _P - 2, _P) % _P).to_bytes(32, "little")


def cheiePublica(privata_b64):
	return base64.b64encode(_x25519(base64.b64decode(privata_b64), b"\x09" + b"\x00" * 31)).decode("ascii")


def cheieNoua():
	"""WireGuard private key, like `wg genkey`: 32 bytes from os.urandom, clamped, in base64."""
	k = bytearray(os.urandom(32))
	k[0] &= 248
	k[31] &= 127
	k[31] |= 64
	return base64.b64encode(bytes(k)).decode("ascii")


# ---------------------------------------------------------------- our log and files

_SECRETE = set()


def _jurnal(text):
	text = "%s" % (text,)
	_hv().jurnal("furnizori: " + text)


def _cale(rel):
	v = _hv()
	return v.RADACINA + v.DOSAR + rel


def _citesteJson(rel):
	try:
		with open(_cale(rel), "rb") as f:
			return json.loads(f.read(MAX_FISIER).decode("utf-8", "replace"))
	except (OSError, IOError, ValueError):
		return None


def _scrieJson(rel, obiect):
	"""Written entirely or not at all (.nou file, fsync, os.replace), 0600, in DOSAR (0700)."""
	v = _hv()
	dosar = v.RADACINA + v.DOSAR
	if not os.path.isdir(dosar):
		os.makedirs(dosar, 0o700)
	tinta = _cale(rel)
	tmp = tinta + ".nou"
	date = json.dumps(obiect, ensure_ascii=False, sort_keys=True).encode("utf-8")
	fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
	try:
		os.write(fd, date)
		os.fsync(fd)
	finally:
		os.close(fd)
	os.chmod(tmp, 0o600)
	os.replace(tmp, tinta)


def _sterge(rel):
	try:
		os.remove(_cale(rel))
		return True
	except OSError:
		return False


def _semnCont():
	"""File signature with username and password from HdsVpn (size, write time, inode), without its content: if the user enters
	another account from the VPN screen, the signature changes and the account is no longer treated as belonging to the provider here."""
	v = _hv()
	try:
		st = os.stat(v.RADACINA + v.CALE_CONT)
	except OSError:
		return None
	return [st.st_size, st.st_mtime_ns, st.st_ino]


def contulEsteAl():
	"""Provider for which the username and password from this screen were written (only if HdsVpn still has them,
	unchanged)."""
	date = _citesteJson(CALE_FURNIZORI) or {}
	f = date.get("cont")
	if not isinstance(f, str) or not _hv().areCont():
		return ""
	semn = _semnCont()
	return f if (semn is not None and date.get("semn") == semn) else ""


def _contAl(furnizor):
	date = _citesteJson(CALE_FURNIZORI) or {}
	date["cont"] = furnizor
	date["semn"] = _semnCont()
	_scrieJson(CALE_FURNIZORI, date)


# ---------------------------------------------------------------- "Servers by country" (NordVPN, IPVanish)

def serverePeTara(fid):
	"""How many servers of the country the `fid` provider adds: 3, 10, or 0 (all); choice remembered in furnizori.json."""
	date = _citesteJson(CALE_FURNIZORI) or {}
	s = date.get("servere")
	n = s.get(fid) if isinstance(s, dict) else None
	return n if (type(n) is int and n in ALEGERI_SERVERE) else SERVERE_ALESE


def seteazaServerePeTara(fid, numar):
	"""Remembers the choice (same on TV and web). False for a provider or an unknown number."""
	if fid not in CU_ALEGERE_SERVERE or type(numar) is not int or numar not in ALEGERI_SERVERE:
		return False
	date = _citesteJson(CALE_FURNIZORI) or {}
	s = date.get("servere") if isinstance(date.get("servere"), dict) else {}
	if s.get(fid) == numar:
		return True
	s[fid] = numar
	date["servere"] = s
	_scrieJson(CALE_FURNIZORI, date)
	return True


def textServere(numar):
	return _("Toate") if numar == 0 else "%d" % numar


def _locLiber():
	"""Free bytes on the HdsVpn.DOSAR partition (or the first parent directory that exists); None if unknown."""
	if LOC_LIBER is not None:
		return LOC_LIBER()
	v = _hv()
	cale = v.RADACINA + v.DOSAR
	while cale and not os.path.isdir(cale):
		parinte = os.path.dirname(cale)
		if parinte == cale:
			break
		cale = parinte
	try:
		st = os.statvfs(cale or "/")
	except (AttributeError, OSError):
		return None
	return st.f_bavail * st.f_frsize


def locServere():
	"""(how many new servers can still fit on the receiver, reason for limit: "number" = HdsVpn.MAX_PROFILURI, "space" = memory)."""
	v = _hv()
	n, motiv = max(0, v.MAX_PROFILURI - len(v.profiluri())), "numar"
	liber = _locLiber()
	if liber is not None:
		k = max(0, int((liber - LOC_RAMAS) // MARIME_SERVER))
		if k < n:
			n, motiv = k, "loc"
	return n, motiv


def _progres(gata, total, faza="descarca"):
	_STARE["progres"] = (faza, gata, total)


# ---------------------------------------------------------------- HTTPS requests

class EroareRetea(Exception):
	pass


def _numaiHttps():
	from urllib.request import HTTPRedirectHandler

	class NumaiHttps(HTTPRedirectHandler):
		def redirect_request(self, req, fp, code, msg, headers, newurl):
			if not str(newurl).lower().startswith("https://"):
				return None
			return HTTPRedirectHandler.redirect_request(self, req, fp, code, msg, headers, newurl)
	return NumaiHttps()


def _descarca(url, date=None, interval=None, maxim=MAX_DESCARCARE):
	"""(HTTP code, response bytes). `date`: dict sent in body of a POST request (never in address);
	`interval`: Range header ("-65557", "100-199"). HTTPS only, verified certificate, no proxy."""
	if not url.startswith("https://"):
		raise EroareRetea("numai https")
	if DESCARCATOR is not None:
		return DESCARCATOR(url, date, interval, maxim)
	import ssl
	from urllib.error import HTTPError
	from urllib.parse import urlencode
	from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener
	antet = {"User-Agent": _hv().UA}
	if interval:
		antet["Range"] = "bytes=%s" % interval
	corp = urlencode(date).encode("ascii") if date else None
	if corp is not None:
		antet["Content-Type"] = "application/x-www-form-urlencoded"
	cerere = Request(url, data=corp, headers=antet)
	deschizator = build_opener(ProxyHandler({}), HTTPSHandler(context=ssl.create_default_context()), _numaiHttps())
	try:
		r = deschizator.open(cerere, timeout=TIMP_S)
		cod = r.getcode()
		continut = r.read(maxim + 1)
	except HTTPError as eroare:
		cod = eroare.code
		try:
			continut = eroare.read(4096)
		except Exception:
			continut = b""
	if len(continut) > maxim:
		raise EroareRetea("raspuns prea mare")
	return cod, continut


def _mesajRetea(eroare, furnizor):
	try:
		from Components import HdsCeasHttps
		ceas = HdsCeasHttps.mesaj(eroare)
	except Exception:
		ceas = None
	if ceas:
		return ceas
	return _("Nu am putut vorbi cu %s. Verifică legătura la internet și încearcă din nou.") % furnizor


def _cere(url, furnizor, coduri=(200,), **k):
	cod, continut = _descarca(url, **k)
	if cod not in coduri:
		_jurnal("%s: HTTP %s la %s" % (furnizor, cod, url))
		raise EroareRetea(_("%s a răspuns neașteptat (HTTP %s).") % (furnizor, cod))
	return continut


def _descarcaToate(furnizor, lista, fire=None):
	"""{key: bytes} for [(key, address)]: how many FIRE_DESCARCARE simultaneous requests (each with its own opener),
	progress in _STARE. A file that does not arrive (e.g., a server removed in the meantime, HTTP 404) is set aside and
	written to the log; if none arrive, the first error proceeds (no connection: after several consecutive errors)."""
	rez = {}
	greseli = []
	coada = list(lista)
	lacat = threading.Lock()

	def lucreaza():
		while True:
			with lacat:
				if not coada or (len(greseli) >= 6 and not rez):
					return
				cheie, adresa = coada.pop(0)
			try:
				date = _cere(adresa, furnizor, maxim=MAX_FISIER)
			except Exception as eroare:
				with lacat:
					greseli.append(eroare)
				continue
			with lacat:
				rez[cheie] = date
				_progres(len(rez), len(lista))
	n = min(FIRE_DESCARCARE if fire is None else fire, len(lista))
	if n <= 1:
		lucreaza()
	else:
		fire_ = [threading.Thread(target=lucreaza, name="HdsVpnFurnizori-fisiere") for _i in range(n)]
		for f in fire_:
			f.daemon = True
			f.start()
		for f in fire_:
			f.join()
	if greseli:
		_jurnal("%s: %d din %d fisiere nu au venit (%r)" % (furnizor, len(greseli), len(lista), greseli[0]))
		if not rez:
			raise greseli[0]
	return rez


# ---------------------------------------------------------------- furnizorii

_GAZDA = re.compile(r"^(?=.{1,253}\Z)[A-Za-z0-9](?:[A-Za-z0-9\-]{0,62}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9\-]{0,62}[A-Za-z0-9])?)+\Z")
_CHEIE_WG = re.compile(r"^[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]=\Z")
_ORAS = re.compile(r"[^\w .'\-]", re.U)


class Furnizor(object):
	"""What it asks the user, where it gets the country list, and how it creates files for HdsVpn.importa."""
	id = ""
	titlu = ""
	fel = "openvpn"
	cont = "nume_parola"       # or "number"

	def tari(self):
		"""{code: [city, ...]} (network job)"""
		raise NotImplementedError

	def fisiere(self, cod, cont):
		"""[(file name, bytes)] for country `code` (network job)"""
		raise NotImplementedError

	def numeFisier(self, cod, oras, extensie):
		parti = [self.titlu.split(" ")[0], numeTara(cod)] + ([oras] if oras else [])
		return ".".join(re.sub(r"[._\-/\\]+", " ", p).strip() for p in parti) + extensie


class _ArhivaOvpn(Furnizor):
	"""Providers with official OpenVPN file archive (one file per location): list of countries from file names."""
	adresa = ""
	_cache = None

	def _arhiva(self):
		c = type(self)._cache
		if c and time.time() - c[0] < VALABIL_ARHIVA_S:
			return c[1]
		date = _cere(self.adresa, self.titlu)
		try:
			z = zipfile.ZipFile(io.BytesIO(date))
		except (zipfile.BadZipFile, ValueError):
			raise EroareRetea(_("Arhiva de la %s nu se poate deschide.") % self.titlu)
		type(self)._cache = (time.time(), z)
		return z

	def loc(self, nume):
		"""(code, city) from file name or None."""
		raise NotImplementedError

	def _locuri(self):
		z = self._arhiva()
		rez = {}
		for info in z.infolist():
			n = info.filename.replace("\\", "/").rsplit("/", 1)[-1]
			if info.is_dir() or info.file_size > MAX_FISIER or not n.lower().endswith(".ovpn"):
				continue
			l = self.loc(n)
			if l:
				rez.setdefault(l[0], []).append((l[1], info.filename))
		for cod in rez:
			rez[cod].sort()
		return rez

	def tari(self):
		return dict((cod, [o for o, _n in l]) for cod, l in self._locuri().items())

	def curata(self, text):
		return text

	def fisiere(self, cod, cont):
		z = self._arhiva()
		rez = []
		for oras, nume in self._locuri().get(cod, [])[:MAX_ORASE]:
			text = z.read(nume).decode("utf-8", "replace")
			rez.append((self.numeFisier(cod, oras, ".ovpn"), self.curata(text).encode("utf-8")))
		return rez


class Surfshark(_ArhivaOvpn):
	id = "surfshark"
	titlu = "Surfshark"
	adresa = ADRESA_SURFSHARK
	_NUME = re.compile(r"^([a-z]{2})-([a-z0-9]{2,8})\.prod\.surfshark\.com_udp\.ovpn\Z")

	def loc(self, nume):
		m = self._NUME.match(nume)
		return (codTara(m.group(1)), m.group(2).upper()) if m else None


class Pia(_ArhivaOvpn):
	id = "pia"
	titlu = "PIA (Private Internet Access)"
	adresa = ADRESA_PIA
	_NUME = re.compile(r"^([a-z0-9_]{2,60})\.ovpn\Z")

	def loc(self, nume):
		m = self._NUME.match(nume.lower())
		if not m:
			return None
		baza = m.group(1)
		if re.match(r"^[a-z]{2}_", baza):
			cod, rest = codTara(baza[:2]), baza[3:]
		else:
			cod, rest = "", ""
			for en in sorted(_ENGLEZA, key=len, reverse=True):
				if baza == en or baza.startswith(en + "_"):
					cod, rest = _ENGLEZA[en], baza[len(en) + 1:]
					break
			if not cod:
				return None
		return cod, " ".join(x.capitalize() for x in rest.split("_") if x)

	def curata(self, text):
		# disable-occ: not in HdsVpn.py whitelist; only stops option matching check.
		return "\n".join(r for r in text.split("\n") if r.strip().lower() != "disable-occ")


class Nordvpn(Furnizor):
	id = "nordvpn"
	titlu = "NordVPN"
	_cache = None
	_NUME = re.compile(r"^ovpn_udp/([a-z]{2})([0-9]{1,5})\.nordvpn\.com\.udp\.ovpn\Z")

	def _servere(self):
		"""{ISO code: [server names]} from official archive contents (without downloading it entirely). Next to the
		list, for each server, the file's location in the archive is remembered (start of local header, compressed size,
		CRC, method, size), so _dinArhiva can request it with Range."""
		c = type(self)._cache
		if c and time.time() - c[0] < VALABIL_LISTA_S:
			return c[1]
		coada = _cere(ADRESA_NORD_ARHIVA, self.titlu, coduri=(206,), interval="-65557", maxim=65557)
		i = coada.rfind(b"PK\x05\x06")
		if i < 0 or len(coada) < i + 22:
			raise EroareRetea(_("Lista serverelor %s nu se poate citi.") % self.titlu)
		_s, _d, _cd, _n, total, marime, inceput, _l = struct.unpack("<IHHHHIIH", coada[i:i + 22])
		if total == 0xFFFF or marime == 0xFFFFFFFF or inceput == 0xFFFFFFFF or marime > MAX_DESCARCARE:
			raise EroareRetea(_("Lista serverelor %s nu se poate citi.") % self.titlu)
		cd = _cere(ADRESA_NORD_ARHIVA, self.titlu, coduri=(206,), interval="%d-%d" % (inceput, inceput + marime - 1),
			maxim=marime)
		rez = {}
		locuri = {}
		p = 0
		while p + 46 <= len(cd) and cd[p:p + 4] == b"PK\x01\x02":
			metoda, = struct.unpack("<H", cd[p + 10:p + 12])
			crc, comprimat, necomprimat = struct.unpack("<III", cd[p + 16:p + 28])
			ln, le, lc = struct.unpack("<HHH", cd[p + 28:p + 34])
			loc, = struct.unpack("<I", cd[p + 42:p + 46])
			nume = cd[p + 46:p + 46 + ln].decode("utf-8", "replace")
			p += 46 + ln + le + lc
			m = self._NUME.match(nume)
			if m:
				server = m.group(1) + m.group(2)
				rez.setdefault(codTara(m.group(1)), []).append(server)
				locuri[server] = (loc, comprimat, crc, metoda, necomprimat)
		if not rez:
			raise EroareRetea(_("Lista serverelor %s nu se poate citi.") % self.titlu)
		type(self)._cache = (time.time(), rez, locuri)
		return rez

	def tari(self):
		return dict((cod, l) for cod, l in self._servere().items())

	@staticmethod
	def numeInArhiva(server):
		return "ovpn_udp/%s.nordvpn.com.udp.ovpn" % server

	def _dinArhiva(self, alese):
		"""{server: file bytes} taken from official archive with Range requests, in pieces of servers arranged sequentially
		(at most MAX_DESCARCARE per request); each file verified (local header with its name, CRC, size). None if
		the archive no longer matches the remembered contents (Nord replaced it in the meantime)."""
		self._servere()
		locuri = type(self)._cache[2]
		lista = sorted((locuri[s][0], s) for s in alese if s in locuri)
		if len(lista) != len(alese):
			return None
		bucati = []
		for loc, s in lista:
			sfarsit = loc + 30 + len(self.numeInArhiva(s)) + locuri[s][1] + REZERVA_ANTET
			if bucati and loc - bucati[-1][1] <= GOL_ARHIVA and sfarsit - bucati[-1][0] <= MAX_DESCARCARE:
				bucati[-1][1] = max(bucati[-1][1], sfarsit)
				bucati[-1][2].append(s)
			else:
				bucati.append([loc, sfarsit, [s]])
		rez = {}
		for inceput, sfarsit, servere in bucati:
			date = _cere(ADRESA_NORD_ARHIVA, self.titlu, coduri=(206,), interval="%d-%d" % (inceput, sfarsit - 1),
				maxim=sfarsit - inceput)
			for s in servere:
				text = self._membru(date, locuri[s][0] - inceput, s, locuri[s])
				if text is None:
					_jurnal("nordvpn: %s nu se potriveste in arhiva" % s)
					return None
				rez[s] = text
			_progres(len(rez), len(alese))
		return rez

	def _membru(self, date, i, server, loc):
		"""Server file from piece `date` of archive (local header at `i`), verified; otherwise None."""
		_loc, comprimat, crc, metoda, marime = loc
		if i < 0 or len(date) < i + 30 or date[i:i + 4] != b"PK\x03\x04":
			return None
		ln, le = struct.unpack("<HH", date[i + 26:i + 30])
		if date[i + 30:i + 30 + ln] != self.numeInArhiva(server).encode("ascii"):
			return None
		j = i + 30 + ln + le
		brut = date[j:j + comprimat]
		if len(brut) != comprimat or marime > MAX_FISIER:
			return None
		try:
			if metoda == 8:
				text = zlib.decompressobj(-15).decompress(brut, MAX_FISIER + 1)
			elif metoda == 0:
				text = brut
			else:
				return None
		except zlib.error:
			return None
		if len(text) != marime or (zlib.crc32(text) & 0xFFFFFFFF) != crc:
			return None
		return text

	def fisiere(self, cod, cont):
		servere = list(self._servere().get(cod, []))
		alese = _alegeServere(self.id, servere, r"\s([a-z]{2}[0-9]{1,5})(?: \(UDP\))?\Z", lambda m: m.group(1))
		alese = sorted(alese, key=lambda x: (len(x), x))
		date = None
		if len(alese) > PRAG_ARHIVA:
			for _incercare in range(2):
				try:
					date = self._dinArhiva(alese)
				except EroareRetea as eroare:
					_jurnal("nordvpn: arhiva: %s" % (eroare,))
					break
				if date is not None:
					break
				# remembered contents are old: read again once, then file by file.
				type(self)._cache = None
		if date is None:
			date = _descarcaToate(self.titlu, [(s, ADRESA_NORD_SERVER % s) for s in alese])
		return [(self.numeFisier(cod, s, ".ovpn"), date[s]) for s in alese if s in date]


def _alegeServere(fid, servere, tipar, cheie, numar=None):
	"""Servers to set for country: target is serverePeTara(fid) (or `numar`; 0 = all country servers). First those of the
	country already set (recognized in titles with `tipar`; `cheie(potrivire)` gives server name), so the second country
	choice does not add others; then, as many as missing until target, others at random, only as many as fit on the receiver
	(locServere). How many were wanted and reason for cutting remain in _STARE["alese"] for the final message."""
	n = serverePeTara(fid) if numar is None else numar
	in_tara = set(servere)
	puse = []
	for p in _hv().profiluriGrup(grupPentru(fid)):
		m = re.search(tipar, p.get("titlu", ""))
		if m and cheie(m) in in_tara and cheie(m) not in puse:
			puse.append(cheie(m))
	dorite = len(servere) if n == 0 else min(n, len(servere))
	_STARE["alese"] = {"dorite": dorite, "motiv": ""}
	if len(puse) >= dorite:
		return puse[:dorite]
	luate = set(puse)
	alte = [s for s in servere if s not in luate]
	lipsa = dorite - len(puse)
	loc, motiv = locServere()
	if loc < lipsa:
		_STARE["alese"]["motiv"] = motiv
		lipsa = loc
	return puse + (alte if lipsa >= len(alte) else random.sample(alte, lipsa))


class Ipvanish(Furnizor):
	"""IPVanish: PUBLIC directory of OpenVPN files (their Linux guides on support.ipvanish.com, read by coordinator in
	Chrome on 11.11.2026: "OpenVPN: Linux Command-Line" and "OpenVPN setup in Ubuntu"). Server list comes from the directory
	page (one file per server, ipvanish-<COUNTRY>-<City>-<code>-<nr>.ovpn), without the whole archive; files for a few
	servers from the chosen country are downloaded; ca.ipvanish.com.crt is added only if a file does not have the certificate
	inside it. Account: IPVanish account username and password."""
	id = "ipvanish"
	titlu = "IPVanish"
	_cache = None
	_ca = None
	_NUME = re.compile(r"^ipvanish-([A-Z]{2})-([A-Za-z0-9.\-]{1,80}?)-([a-z]{3})-([a-z][0-9]{2,4})\.ovpn\Z")
	_HREF = re.compile(r'href="(?:\./)?(ipvanish-[A-Za-z0-9.\-]{1,120}\.ovpn)"')

	def _servere(self):
		"""{ISO code: [file names]} from public directory page."""
		c = type(self)._cache
		if c and time.time() - c[0] < VALABIL_LISTA_S:
			return c[1]
		html = _cere(ADRESA_IPVANISH, self.titlu, maxim=MAX_DESCARCARE).decode("utf-8", "replace")
		rez = {}
		for nume in self._HREF.findall(html):
			m = self._NUME.match(nume)
			if m:
				l = rez.setdefault(codTara(m.group(1).lower()), [])
				if nume not in l:
					l.append(nume)
		if not rez:
			raise EroareRetea(_("Lista serverelor %s nu se poate citi.") % self.titlu)
		type(self)._cache = (time.time(), rez)
		return rez

	def tari(self):
		return dict((cod, l) for cod, l in self._servere().items())

	@classmethod
	def descriere(cls, nume):
		"""(city, server) from file name: ipvanish-RO-Bucharest-otp-a01.ovpn -> ("Bucharest", "otp-a01")."""
		m = cls._NUME.match(nume)
		return re.sub(r"\s+", " ", m.group(2).replace("-", " ")).strip(), "%s-%s" % (m.group(3), m.group(4))

	def _certificat(self):
		if type(self)._ca is None:
			ca = _cere(ADRESA_IPVANISH + "ca.ipvanish.com.crt", self.titlu, maxim=MAX_FISIER)
			if b"-----BEGIN CERTIFICATE-----" not in ca:
				raise EroareRetea(_("Certificatul %s nu se poate citi.") % self.titlu)
			type(self)._ca = ca
		return type(self)._ca

	def fisiere(self, cod, cont):
		servere = list(self._servere().get(cod, []))
		dupa_server = dict((self.descriere(n)[1], n) for n in servere)
		alese = _alegeServere(self.id, list(dupa_server), r"\s([a-z]{3}) ([a-z][0-9]{2,4})(?: \(UDP\))?\Z",
			lambda m: "%s-%s" % (m.group(1), m.group(2)))
		alese = sorted(alese)
		date = _descarcaToate(self.titlu, [(s, ADRESA_IPVANISH + dupa_server[s]) for s in alese])
		rez = []
		cu_ca = False
		for s in alese:
			if s not in date:
				continue
			text = date[s]
			oras, server = self.descriere(dupa_server[s])
			cu_ca = cu_ca or b"<ca>" not in text
			rez.append((self.numeFisier(cod, "%s %s" % (oras, server), ".ovpn"), text))
		if cu_ca:
			rez.append(("ca.ipvanish.com.crt", self._certificat()))
		return rez


class Mullvad(Furnizor):
	id = "mullvad"
	titlu = "Mullvad"
	fel = "wireguard"
	cont = "numar"
	_cache = None

	def _relee(self):
		c = type(self)._cache
		if c and time.time() - c[0] < VALABIL_LISTA_S:
			return c[1]
		try:
			date = json.loads(_cere(ADRESA_MULLVAD_SERVERE, self.titlu, maxim=MAX_JSON).decode("utf-8"))
		except ValueError:
			raise EroareRetea(_("Lista serverelor %s nu se poate citi.") % self.titlu)
		rez = {}
		for tara in (date.get("countries") or []) if isinstance(date, dict) else []:
			cod = codTara(str(tara.get("code") or ""))
			if not _COD.match(cod):
				continue
			for oras in tara.get("cities") or []:
				nume = _ORAS.sub("", str(oras.get("name") or ""))[:40].strip()
				bune = []
				for r in oras.get("relays") or []:
					try:
						ip = str(ipaddress.IPv4Address(str(r.get("ipv4_addr_in"))))
					except (ipaddress.AddressValueError, ValueError):
						continue
					cheie = str(r.get("public_key") or "")
					gazda = str(r.get("hostname") or "")
					if _CHEIE_WG.match(cheie) and re.match(r"^[a-z0-9\-]{1,40}\Z", gazda):
						bune.append((gazda, ip, cheie))
				if nume and bune:
					rez.setdefault(cod, []).append((nume, sorted(bune)[0]))
		if not rez:
			raise EroareRetea(_("Lista serverelor %s nu se poate citi.") % self.titlu)
		for cod in rez:
			rez[cod].sort()
		type(self)._cache = (time.time(), rez)
		return rez

	def tari(self):
		return dict((cod, [o for o, _r in l]) for cod, l in self._relee().items())

	@staticmethod
	def numarBun(numar):
		n = re.sub(r"[\s\-]", "", numar or "")
		return n if re.match(r"^[0-9]{16}\Z", n) else ""

	def cheia(self, numar):
		"""(private key, tunnel address): the one already registered, otherwise a new one, registered with the account number."""
		date = _citesteJson(CALE_MULLVAD) or {}
		if _CHEIE_WG.match(str(date.get("cheie") or "")) and adresaMullvadBuna(str(date.get("adresa") or "")):
			_SECRETE.add(date["cheie"])
			return date["cheie"], date["adresa"]
		n = self.numarBun(numar)
		if not n:
			raise EroareRetea(_("Scrie numărul contului Mullvad (16 cifre)."))
		_SECRETE.add(n)
		privata = cheieNoua()
		_SECRETE.add(privata)
		cod, continut = _descarca(ADRESA_MULLVAD_CHEIE, date={"account": n, "pubkey": cheiePublica(privata)},
			maxim=4096)
		text = continut.decode("utf-8", "replace").strip()
		if cod != 200 or not adresaMullvadBuna(text):
			motiv = re.sub(r"[^A-Za-z0-9 .,:_\-]", "", text)[:120]
			_jurnal("mullvad: cheia nu s-a inregistrat (HTTP %s) %s" % (cod, motiv))
			if cod in (400, 401, 403, 404):
				raise EroareRetea(_("Mullvad nu a primit cheia: verifică numărul contului și dacă mai are timp sau loc "
					"pentru un aparat nou."))
			raise EroareRetea(_("%s a răspuns neașteptat (HTTP %s).") % (self.titlu, cod))
		adresa = ", ".join(x.strip() for x in text.split(","))
		_scrieJson(CALE_MULLVAD, {"cheie": privata, "adresa": adresa})
		_jurnal("mullvad: cheia receptorului s-a inregistrat")
		return privata, adresa

	def fisiere(self, cod, cont):
		privata, adresa = self.cheia(cont.get("numar", ""))
		rez = []
		for oras, (_gazda, ip, cheie) in self._relee().get(cod, [])[:MAX_ORASE]:
			text = ("[Interface]\nPrivateKey = %s\nAddress = %s\nDNS = %s\n\n[Peer]\nPublicKey = %s\nAllowedIPs = "
				"0.0.0.0/0, ::/0\nEndpoint = %s:%d\n") % (privata, adresa, DNS_MULLVAD, cheie, ip, PORT_MULLVAD)
			rez.append((self.numeFisier(cod, oras, ".conf"), text.encode("ascii")))
		return rez


def adresaMullvadBuna(text):
	"""Address given by Mullvad upon key registration: 1-2 networks (IPv4 and IPv6) with prefix, separated by comma."""
	if not text or len(text) > 120 or not re.match(r"^[0-9a-fA-F:/., ]+\Z", text):
		return False
	parti = [x.strip() for x in text.split(",") if x.strip()]
	if not 1 <= len(parti) <= 2:
		return False
	try:
		for x in parti:
			ipaddress.ip_interface(x)
			if "/" not in x:
				return False
	except ValueError:
		return False
	return True


FURNIZORI = {"mullvad": Mullvad(), "nordvpn": Nordvpn(), "pia": Pia(), "surfshark": Surfshark(), "ipvanish": Ipvanish()}
ORDINE = ("nordvpn", "surfshark", "pia", "ipvanish", "mullvad")

# providers without official path for third-party devices: help text only (files are imported from the VPN screen).
CU_FISIERE = ("protonvpn", "expressvpn", "cyberghost", "windscribe", "hma")


def titlu(fid):
	if fid in FURNIZORI:
		return FURNIZORI[fid].titlu
	return {"protonvpn": "Proton VPN", "expressvpn": "ExpressVPN", "cyberghost": "CyberGhost",
		"windscribe": "Windscribe", "hma": "HMA (HideMyAss)"}.get(fid, fid)


def grupPentru(fid):
	"""Group in HdsVpn that servers enter: the provider, when HdsVpn has it in FURNIZORI, otherwise its type."""
	f = FURNIZORI[fid]
	return fid if fid in _hv().FURNIZORI else f.fel


def grupFisiere(fid):
	"""Group in HdsVpn for file import of a provider without an official path."""
	return fid if fid in _hv().FURNIZORI else "openvpn"


def indisponibil(fid):
	"""Text for a provider that does not run on this receiver, otherwise empty string."""
	v = _hv()
	if fid in FURNIZORI and FURNIZORI[fid].fel == "wireguard" and v.wireguardIndisponibil():
		return _(v.TEXT_WG_INDISPONIBIL)
	return ""


# ---------------------------------------------------------------- status (no network, no secrets)

# progress: (phase, done, total) how the configuration is going; chosen: {"desired", "reason"} set by _alegeServere
_STARE = {"tari": {}, "eroare": {}, "gata": None, "aplica": "", "progres": None, "alese": None}
_LACAT = threading.Lock()


def contSalvat(fid):
	if fid == "mullvad":
		date = _citesteJson(CALE_MULLVAD) or {}
		return bool(_CHEIE_WG.match(str(date.get("cheie") or "")))
	return contulEsteAl() == fid


def listaTarilor(fid):
	"""[{"code", "title", "cities"}] after the country name, or None if the list has not been read yet."""
	with _LACAT:
		t = _STARE["tari"].get(fid)
	if not t:
		return None
	rez = [{"cod": cod, "titlu": numeTara(cod), "orase": len(orase)} for cod, orase in t[1].items()]
	rez.sort(key=lambda x: _fara_diacritice(x["titlu"]).lower())
	return rez


def _fara_diacritice(text):
	import unicodedata
	return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def stare(fid=""):
	"""What the screen and page show: providers, and for `fid` the account (saved or not), countries, task."""
	v = _hv()
	l = v.LUCRARI.stare()
	rez = {
		"furnizori": [[f, titlu(f)] for f in ORDINE] + [[f, titlu(f)] for f in CU_FISIERE],
		"cu_cont": list(ORDINE), "cu_fisiere": list(CU_FISIERE),
		"lucreaza": l["lucreaza"], "ultima": l["ultima"],
		"text_lucreaza": textLucrare(l["lucreaza"]) if l["lucreaza"] else "",
		"aplica": _STARE["aplica"],
	}
	if fid in FURNIZORI:
		f = FURNIZORI[fid]
		rez.update({"furnizor": fid, "titlu": f.titlu, "fel": f.fel, "fel_cont": f.cont, "cont": contSalvat(fid),
			"date_acces": (v.contSalvat() if fid != "mullvad" and contulEsteAl() == fid else (_citesteJson(CALE_MULLVAD) or {}) if fid == "mullvad" else {}),
			"eticheta_cont": textCont(fid), "nota_cont": textNotaCont(fid), "tari": listaTarilor(fid),
			"eroare": _STARE["eroare"].get(fid, ""), "indisponibil": indisponibil(fid), "ajutor": textAjutor(fid)})
		if fid in CU_ALEGERE_SERVERE:
			# "Servers by country": the choice, the three values, and how many new servers can still fit on the receiver.
			rez.update({"servere": serverePeTara(fid), "loc_servere": locServere()[0],
				"alegeri_servere": [[n, textServere(n)] for n in ALEGERI_SERVERE]})
	elif fid in CU_FISIERE:
		rez.update({"furnizor": fid, "titlu": titlu(fid), "ajutor": textAjutor(fid), "fel": "fisiere"})
	return rez


# ---------------------------------------------------------------- jobs (via HdsVpn.LUCRARI)

def _jobTari(fid):
	f = FURNIZORI[fid]
	try:
		t = f.tari()
	except EroareRetea as eroare:
		mesaj = "%s" % eroare
		_STARE["eroare"][fid] = mesaj
		return False, mesaj
	except Exception as eroare:
		mesaj = _mesajRetea(eroare, f.titlu)
		_jurnal("%s: lista: %r" % (fid, eroare))
		_STARE["eroare"][fid] = mesaj
		return False, mesaj
	with _LACAT:
		_STARE["tari"][fid] = (time.time(), t)
	_STARE["eroare"].pop(fid, None)
	return True, _("Țări: %d. Alege țara.") % len(t)


def pornesteTarile(fid, din_nou=False):
	"""The task number that reads the country list, 0 if the list is already read, None if another task is running."""
	if fid not in FURNIZORI:
		return None
	with _LACAT:
		t = _STARE["tari"].get(fid)
	if t and not din_nou and time.time() - t[0] < VALABIL_LISTA_S:
		return 0
	return _hv().LUCRARI.porneste(LUCRARE_TARI, _jobTari, fid)


def verificaCont(fid, nume="", parola="", numar=""):
	"""(good, message, account to give the task): the account written now or, if nothing was written, the saved one."""
	f = FURNIZORI.get(fid)
	if f is None:
		return False, _("Alege întâi furnizorul."), None
	v = _hv()
	if f.cont == "numar":
		if contSalvat(fid) and not numar:
			return True, "", {}
		n = Mullvad.numarBun(numar)
		if not n:
			return False, _("Scrie numărul contului Mullvad (16 cifre)."), None
		return True, "", {"numar": n}
	if not nume and not parola:
		if contSalvat(fid):
			return True, "", {}
		return False, _("Scrie întâi numele și parola de serviciu."), None
	nume = (nume or "").strip()
	if not (0 < len(nume) <= v.MAX_CAMP_CONT) or not (0 < len(parola or "") <= v.MAX_CAMP_CONT):
		return False, _("Scrie întâi numele și parola de serviciu."), None
	return True, "", {"nume": nume, "parola": parola}


def _jobConfigureaza(fid, cod, cont):
	v = _hv()
	f = FURNIZORI[fid]
	for x in cont.values():
		_SECRETE.add(x)
	if indisponibil(fid):
		return False, indisponibil(fid)
	with _LACAT:
		t = _STARE["tari"].get(fid)
	if t and cod not in t[1]:
		return False, _("Țara aleasă nu mai este în lista furnizorului.")
	if f.fel == "openvpn" and cont.get("nume"):
		reusit, mesaj = v.salveazaCont(cont["nume"], cont["parola"])
		if not reusit:
			return False, mesaj
		_contAl(fid)
	_STARE["progres"] = None
	_STARE["alese"] = None
	try:
		fisiere = f.fisiere(cod, cont)
	except EroareRetea as eroare:
		return False, "%s" % eroare
	except Exception as eroare:
		_jurnal("%s: fisierele: %r" % (fid, eroare))
		return False, _mesajRetea(eroare, f.titlu)
	finally:
		_STARE["progres"] = None
	alese = _STARE.get("alese") or {}
	if not fisiere:
		if alese.get("motiv") == "numar":
			return False, _("Sunt deja %d servere; șterge din ele.") % v.MAX_PROFILURI
		if alese.get("motiv") == "loc":
			return False, _("Nu mai e loc pe receptor pentru alte servere VPN. Fă loc și încearcă din nou.")
		return False, _("%s nu are servere în %s acum.") % (f.titlu, numeTara(cod))
	grup = grupPentru(fid)
	inainte = set(p["id"] for p in v.profiluriGrup(grup))
	reusit, mesaj = _importaInLoturi(v, fisiere, grup)
	if not reusit:
		return False, mesaj
	# the servers (without the accompanying certificates, e.g., ca.ipvanish.com.crt)
	servere = [n for n, _d in fisiere if n.lower().endswith((".ovpn", ".conf"))]
	titluri = [v.titluDinNume(n, "udp" if f.fel == "openvpn" else "") for n in servere]
	acum = v.profiluriGrup(grup)
	noi = [p for p in acum if p["id"] not in inainte]
	ales = None
	for tt in titluri:
		for p in (noi or acum):
			if p["titlu"] == tt:
				ales = p
				break
		if ales:
			break
	if ales is None and noi:
		ales = noi[0]
	if ales is None:
		return False, mesaj
	_STARE["gata"] = {"furnizor": fid, "grup": grup, "profil": ales["id"], "fel": f.fel}
	_jurnal("%s: %s, %d servere (%s)" % (fid, cod, len(servere), mesaj))
	if alese.get("motiv") and alese.get("dorite", 0) > len(servere):
		return True, _("Gata: %s, %s (servere: %d din %d; celelalte nu mai încap pe receptor). VPN-ul pornește.") % (
			f.titlu, numeTara(cod), len(servere), alese["dorite"])
	return True, _("Gata: %s, %s (servere: %d). VPN-ul pornește.") % (f.titlu, numeTara(cod), len(servere))


def _importaInLoturi(v, fisiere, grup):
	"""HdsVpn.imports in batches of LOT_IMPORT servers (with the accompanying files in each batch), with progress in _STATE: for
	"all" (up to several thousand files) the RAM remains low and the user sees how much has been added. (success, message)."""
	servere = [(n, d) for n, d in fisiere if n.lower().endswith((".ovpn", ".conf"))]
	alaturi = [(n, d) for n, d in fisiere if not n.lower().endswith((".ovpn", ".conf"))]
	if len(servere) <= LOT_IMPORT:
		reusit, mesaj, _detalii = v.importa(fisiere, grup)
		return reusit, mesaj
	reusit_vreunul = False
	primul_mesaj = ""
	try:
		for i in range(0, len(servere), LOT_IMPORT):
			_progres(i, len(servere), "salveaza")
			reusit, mesaj, _detalii = v.importa(servere[i:i + LOT_IMPORT] + alaturi, grup)
			reusit_vreunul = reusit_vreunul or reusit
			primul_mesaj = primul_mesaj or mesaj
			if not reusit and not reusit_vreunul:
				return False, mesaj
	finally:
		_STARE["progres"] = None
	return reusit_vreunul, primul_mesaj


def configureaza(fid, cod, cont, servere=None):
	"""Start job that makes profiles for country `cod` (account from verificaCont). Job number or None if
	another is running. On success, _aplica() chooses server and starts VPN. `servere`: "Servers by country" (3,
	10 or 0 = all), remembered for provider before startup (web page sends it with country)."""
	v = _hv()
	if fid not in FURNIZORI or not _COD.match(cod or ""):
		return None
	if servere is not None:
		seteazaServerePeTara(fid, servere)
	_STARE["gata"] = None
	numar = v.LUCRARI.porneste(LUCRARE_CONFIGURARE, _jobConfigureaza, fid, cod, dict(cont or {}))
	if numar is not None:
		_dupa(numar, _aplica)
	return numar


def _asteapta(numar=None, maxim=ASTEPTARE_LUCRARE_S):
	"""Wait for end of job `numar` (or any job); last job (dict) or None."""
	v = _hv()
	pana = time.time() + maxim
	while True:
		s = v.LUCRARI.stare()
		if not s["lucreaza"] and (numar is None or (s["ultima"] and s["ultima"]["id"] >= numar)):
			return s["ultima"]
		if time.time() > pana:
			return None
		time.sleep(0.3)


def _dupa(numar, functie):
	if SINCRON or _hv().LUCRARI.sincron:
		u = _hv().LUCRARI.stare()["ultima"]
		if u and u["id"] == numar and u["reusit"]:
			functie()
		return

	def fir():
		u = _asteapta(numar)
		if u and u["id"] == numar and u["reusit"]:
			try:
				functie()
			except Exception as eroare:
				_jurnal("aplicarea: %r" % (eroare,))
	t = threading.Thread(target=fir, name="HdsVpnFurnizori-dupa")
	t.daemon = True
	t.start()


def _aplica():
	"""After configuration: the programs (installed if missing), the server chosen in HdsVpn, the VPN started or restarted."""
	v = _hv()
	g = _STARE["gata"]
	if not g:
		return
	_STARE["aplica"] = ""
	s = v.setari()
	if s["pornit"] and s["furnizor"] != g["grup"]:
		numar = v.opresteVpn()
		if numar is None or not _asteapta(numar):
			_STARE["aplica"] = _("Oprește VPN-ul și alege apoi serverul din ecranul VPN.")
			return
		s = v.setari()
	# the programs of this provider's type (not the provider chosen previously in HdsVpn)
	if not v.programe().get(g["fel"], True):
		numar = v.pornesteInstalarea(g["fel"])
		u = _asteapta(numar) if numar is not None else None
		if not u or not u["reusit"]:
			_STARE["aplica"] = _("Instalează programele VPN din ecranul VPN, apoi pornește VPN-ul.")
			return
	reusit, mesaj, numar = v.schimba(furnizor=g["grup"], profil=g["profil"])
	if not reusit:
		_STARE["aplica"] = mesaj
		return
	if not v.setari()["pornit"]:
		if v.pornesteVpn() is None:
			_STARE["aplica"] = _("Pornește VPN-ul din ecranul VPN.")


def stergeDatele(fid):
	"""Deletes this provider's account from the receiver (Mullvad key, or the saved name and password for it)."""
	v = _hv()
	if fid == "mullvad":
		_sterge(CALE_MULLVAD)
		_jurnal("mullvad: cheia receptorului a fost stearsa")
		return True, _("Cheia Mullvad a fost ștearsă de pe receptor. Serverele importate rămân până le ștergi din "
			"ecranul VPN.")
	if fid in FURNIZORI and contulEsteAl() == fid:
		v.stergeCont()
		date = _citesteJson(CALE_FURNIZORI) or {}
		date.pop("cont", None)
		_scrieJson(CALE_FURNIZORI, date)
		return True, _("Numele și parola au fost șterse de pe receptor.")
	return False, _("Nu sunt date salvate pentru acest furnizor.")


# ---------------------------------------------------------------- texts

def textLucrare(nume):
	if nume == LUCRARE_TARI:
		return _("Se citește lista țărilor de la furnizor...")
	if nume == LUCRARE_CONFIGURARE:
		p = _STARE.get("progres")
		if p and p[2] > 1:
			if p[0] == "salveaza":
				return _("Se salvează serverele pe receptor (%d din %d)...") % (p[1], p[2])
			return _("Se pregătesc serverele țării alese (%d din %d)...") % (p[1], p[2])
		return _("Se pregătesc serverele țării alese...")
	return _hv().textLucrare(nume)


def textCont(fid):
	if fid == "mullvad":
		return _("Numărul contului Mullvad")
	if fid == "pia":
		return _("Numele și parola PIA")
	if fid == "ipvanish":
		return _("Numele și parola IPVanish")
	return _("Numele și parola de serviciu")


def textNotaCont(fid):
	if fid == "mullvad":
		return _("Cele 16 cifre ale contului. Receptorul își face singur cheia WireGuard și o înregistrează o singură "
			"dată; numărul nu se păstrează.")
	if fid == "pia":
		return _("Numele (începe cu p) și parola din e-mailul primit la cumpărarea abonamentului PIA. După salvare nu "
			"se mai arată nicăieri.")
	if fid == "nordvpn":
		return _("Din contul Nord: NordVPN, Set up NordVPN manually, Service credentials. Nu sunt e-mailul și parola "
			"contului. După salvare nu se mai arată nicăieri.")
	if fid == "ipvanish":
		return _("Numele și parola contului IPVanish, cele cu care intri în aplicația lor. După salvare nu se mai arată "
			"nicăieri.")
	return _("Din contul Surfshark: VPN, Manual setup, OpenVPN, Credentials. Nu sunt e-mailul și parola contului. "
		"După salvare nu se mai arată nicăieri.")


def textAjutor(fid):
	"""In short, what the receiver does (providers with an official path) or where you get the files from (the others)."""
	if fid == "mullvad":
		return _("Mullvad: scrii numărul contului și alegi țara. Receptorul ia lista serverelor de la Mullvad și "
			"folosește WireGuard.")
	if fid == "nordvpn":
		return _("NordVPN: scrii datele de serviciu și alegi țara. Receptorul ia fișierele OpenVPN ale serverelor de "
			"la Nord.")
	if fid == "pia":
		return _("PIA: scrii numele și parola și alegi țara. Receptorul ia fișierele OpenVPN de la PIA.")
	if fid == "surfshark":
		return _("Surfshark: scrii datele de serviciu și alegi țara. Receptorul ia fișierele OpenVPN de la Surfshark.")
	if fid == "ipvanish":
		return _("IPVanish: scrii numele și parola contului și alegi țara. Receptorul ia fișierele OpenVPN ale "
			"serverelor de la IPVanish.")
	if fid == "protonvpn":
		return _("Proton VPN nu are o cale pentru receptoare fără fișiere. În contul Proton: Downloads, OpenVPN "
			"configuration files (câte unul pe server); numele și parola sunt cele de OpenVPN din Account, nu cele de "
			"logare. Fișierele le imporți din ecranul VPN, la furnizorul Proton VPN.")
	if fid == "expressvpn":
		return _("ExpressVPN nu are o cale pentru receptoare fără fișiere. Pe pagina lor de configurare: Advanced setup "
			"(sau Show other devices), Manual configuration; numele și parola sunt la pasul 1, iar fișierele .ovpn pe "
			"locație la pasul 2. Fișierele le imporți din ecranul VPN, la furnizorul OpenVPN.")
	if fid == "cyberghost":
		return _("CyberGhost nu are o cale pentru receptoare fără fișiere. În contul online CyberGhost: VPN, Configure "
			"Device; alegi protocolul (OpenVPN UDP sau TCP), țara și grupul de servere, apoi Save Configuration. La "
			"configurația făcută apeși View: acolo sunt numele și parola de serviciu și fișierele. O țară pe "
			"configurație. Fișierele le imporți din ecranul VPN, la furnizorul OpenVPN.")
	if fid == "windscribe":
		return _("Windscribe nu are o cale pentru receptoare fără fișiere. Fișierele OpenVPN sau WireGuard se fac din "
			"Config Generators, pe site-ul lor, cu un cont plătit. Le imporți din ecranul VPN.")
	if fid == "hma":
		return _("HMA a oprit în 2023 configurarea manuală pentru routere și Linux, deci nu are cale pentru receptor. "
			"Alege alt furnizor din listă.")
	return ""
