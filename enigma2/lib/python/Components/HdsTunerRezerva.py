# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsTunerRezerva.py: the network fallback tuner (in OE-Alliance "fallback tuner", settings
# config.usage.remote_fallback_enabled and config.usage.remote_fallback). When the receiver's tuners cannot take the requested
# channel (they are busy with recordings, the receiver lacks the cable or terrestrial antenna tuner for the channel, the satellite
# is not connected), the TV receives the channel from another receiver Enigma2 in the house, through its stream server (port 8001),
# as a 1 type channel with an http address (source eHdsFluxHttp, lib/service/hdsfluxhttp.cpp). The bar, guide, logo, and channel
# list see the channel as usual.
#
# SETTING: a single row, "Network fallback tuner": Off / each receiver found alone in the house / Other address
# (address row appears only then). On TV: Menu > Tuners and scanning > Network fallback tuner (the OE-Alliance location)
# and the last row in Tuner Settings (Screens/Satconfig.py); in web /settings?id=hds_tuner_rezerva and the
# tuner card in /antenna/tuner (scanare_web.py). config.usage.hds_tuner_rezerva holds the choice (receiver
# address, "" or OTHER), config.usage.hds_tuner_rezerva_adresa the address written by the user. Upon saving, the
# OE-Alliance names are also written (remote_fallback_enabled, remote_fallback = http://<host>:<port>), which the zap reads
# and which plugins written for other images know; a settings copy brought from another OE-Alliance image (only with
# them) is recognized at boot.
#
# FINDING, without port scanning: a single mDNS query (224.0.0.251:5353, direct response to the query port)
#  - for _e2stream._tcp.local: the stream server announced by OE-Alliance receivers (streamserver) and HD Satelit ones from
#    0.7.7 (ANNOUNCEMENT below); their .local name is the hostname, which does not change when the router assigns a different
#    IP address;
#  - for hdsatelit.local, hdsatelit2.local ...: older HD Satelit receivers, which do not announce the stream server. Each
# found receiver receives a single TCP connection to its port, without any request (it takes no tuner), so we know if the
# server accepts network requests. The receiver itself does not appear. The .local name is remembered, not the IP address
# (the router may give a different address after a reboot); at each zap, getaddrinfo finds it (libnss-mdns, in the
# image). The search starts upon opening Tuner Settings, the setting screen, the tuner page, and the setting page (if the
# last one is older than VECHIME_S), on a thread; screens read the result from memory, choices are put on the enigma2 thread.
#
# ZAP: Navigation.playServiceUltima (called after all zap extensions, when none took the channel: browser transmission,
# Components/HdsTransmisie.py, DAB+ / DVB-T2 relays and 8001 streams requested from the network, Hds/DabT2/server8001.py la_zap,
# already left their tuner in their extensions), set only while the fallback is chosen. For a
# DVB channel (type 1, no path) that the tuner manager cannot start now (isPlayable), the player receives the channel
# reference with the path http://<host>:<port>/<channel reference> (a 1 type channel with http address), and the navigation stays
# on the channel (like Stream Relay, Components/HdsStreamRelay.py). Unlike Stream Relay, the namespace remains the same:
# here nothing from the receiver requests the true channel (the stream comes from another receiver), so the program in the
# bar comes from the channel guide when the stream lacks EIT (eDVBServicePlay::getEvent searches for the reference without
# path). From one channel via fallback to another on a different transponder,
# the player starts after INTARZIERE_MS, so that the home receiver first releases the old channel's tuner.
#
# ANNOUNCEMENT: as long as the image's stream server receives network requests (config.misc.hds_fluxuri_retea_acasa, enabled by
# default; Hds/DabT2/server8001.py), FISIER_ANUNT announces _e2stream._tcp on 8001, like the OE-Alliance streamserver, so
# other receivers in the house find it themselves as a fallback. If disabled, the file is removed. avahi-daemon reads the
# services folder again at SIGHUP.
#
# ALTERNATIVE GROUPS (0.7.7): when none of the alternatives has a tuner, not even after the group's extension yields
# (Navigation.grupFaraTuner), Navigation.grupFaraTunerUltima (laGrup, set together with playServiceUltima) gives the DVB
# alternative chosen as if by enigma2 among the free alternatives (according to tuner type priority,
# config.usage.alternatives_priority; in case of a tie, the first in the group), and the zap starts it via fallback, like any channel.
#
# LIMITS: recordings and the second window (PiP) do not use the fallback (recording network streams does not exist
# yet); the channel must be in this receiver's list (the list and guide are not taken from the home receiver).
# When the home receiver is off or has no free tuner, source eHdsFluxHttp retries by itself, with increasing pauses
# (like any 1 type channel with an http address), and the image comes when the home receiver responds again.
# The home receiver's TV has priority: when it needs the tuner held by this stream, its stream server stops
# it (Hds/DabT2/server8001.py, la_zap), and here the source retries until a tuner is freed there.
#
# WITH FALLBACK DISABLED remain: the announcement (below) and the search (a mDNS query and one TCP connection without
# request to the found receivers), only upon opening Tuner Settings, the screen, and the pages above.
#
# The module imports nothing from enigma2 on load: PC tests use it directly.

import os
import socket
import struct
import threading
import time
import sys

PORT = 8001
SERVICIU = "_e2stream._tcp.local"
NUME_HDS = ["hdsatelit.local"] + ["hdsatelit%d.local" % n for n in range(2, 7)]
MDNS = ("224.0.0.251", 5353)
TERMEN_S = 1.5              # how long to wait for mDNS responses to a query
TERMEN_CONECTARE_S = 0.8    # connection to the port of each found receiver
VECHIME_S = 60.0            # an older search is redone upon opening the screens
INTARZIERE_MS = 600         # from one channel via fallback to another, on a different transponder
ANUNT_DUPA_MS = 30000       # the announcement is set at this time after interface boot
FISIER_ANUNT = "/etc/avahi/services/hds-e2stream.service"
NUME_PROPRIU = "/var/run/hds-nume-local.nume"   # hdsatelitN name published by hds-nume-local (without .local)
PID_AVAHI = ("/run/avahi-daemon/pid", "/var/run/avahi-daemon/pid")   # /var/run is not always a link to /run
OPRIT = ""
ALTA = "adresa"
TIP_A, TIP_PTR, TIP_SRV = 1, 12, 33


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: texts are translated upon use."""
	return text


def _t(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsTunerRezerva] %s" % text)


T_OPRIT = N_("Oprit")
T_ALTA = N_("Altă adresă")
T_NEGASIT = N_("%s (negăsit acum)")
T_STARE_OPRIT = N_("Oprit: când tunerele acestui receptor sunt ocupate sau nu pot lua canalul, canalul nu pornește.")
T_STARE_PORNIT = N_("Pornit: când tunerele acestui receptor sunt ocupate sau nu pot lua canalul, canalul vine de la %s, prin rețea.")
T_CAUT = N_("Caut receptoarele din casă...")
T_GASITE = N_("Receptoare găsite în casă: %s.")
T_NICIUNUL = N_("Niciun alt receptor găsit în casă. Dacă știi adresa lui, alege Altă adresă și scrie-o.")
T_NU_PRIMESTE = N_("%s nu răspunde la portul fluxurilor. Dacă e un receptor HD Satelit, pe el pornește rândul Fluxuri pentru alte aparate din rețeaua de acasă (Meniu > Acces condiționat > Stream Relay).")
T_FARA_ADRESA = N_("Scrie adresa receptorului din casă (de pildă 192.168.1.20 sau numele lui .local).")
T_ADRESA_GRESITA = N_("Adresa %s nu e bună. Scrie numai adresa receptorului, de pildă 192.168.1.20 sau 192.168.1.20:8001.")
T_ULTIMA = N_("Ultima dată la %s: %s a venit de la %s.")
T_FARA_RETEA = N_("Receptorul nu e conectat la nicio rețea.")


# ------------------------------------------------------------------ address

def adresa(text):
	"""User-supplied address -> "http://<host>:<port>" or "" if not good. Receives 192.168.1.20, 192.168.1.20:8001,
	sf8008.local, http://192.168.1.20:8001 and http://utilizator:parola@host:port (stream server with a password); without
	path after port (channel reference is set on zap)."""
	a = (text or "").strip()
	if not a or any(c.isspace() for c in a) or len(a) > 120:
		return ""
	if "://" in a:
		schema, a = a.split("://", 1)
		if schema.lower() != "http":
			return ""
	a, _bara, cale = a.partition("/")
	if cale:
		return ""
	cont = ""
	if "@" in a:
		cont, a = a.rsplit("@", 1)
		cont += "@"
	if not a or a.startswith("["):
		return ""
	gazda, port = a, PORT
	if ":" in a:
		gazda, p = a.rsplit(":", 1)
		try:
			port = int(p)
		except ValueError:
			return ""
		if not 0 < port < 65536:
			return ""
	if not gazda or not all(c.isalnum() or c in ".-_" for c in gazda):
		return ""
	return "http://%s%s:%d" % (cont, gazda, port)


def gazda(url):
	"""Host from "http://[user@]host:port" (without user), for texts."""
	a = (url or "").split("://", 1)[-1].split("/", 1)[0]
	a = a.rsplit("@", 1)[-1]
	return a.rsplit(":", 1)[0] if ":" in a else a


# ------------------------------------------------------------------ mDNS prompt

def _nume_dns(nume):
	return b"".join(struct.pack("B", len(e)) + e.encode("utf-8") for e in nume.strip(".").split(".") if e) + b"\x00"


def intrebare(intrebari, ident=0):
	"""An mDNS message with queries [(name, type)], each with the QU bit (direct response to the query port)."""
	corp = b"".join(_nume_dns(n) + struct.pack(">HH", t, 0x8001) for n, t in intrebari)
	return struct.pack(">HHHHHH", ident, 0, len(intrebari), 0, 0, 0) + corp


def intrebarea_intai():
	return intrebare([(SERVICIU, TIP_PTR)] + [(n, TIP_A) for n in NUME_HDS])


def inregistrari(date):
	"""Responses of an mDNS message -> [(name, type, value)]: PTR -> instance name, SRV -> (port, target), A -> IP
	address; the rest is skipped. A corrupted message returns what could be read until it."""
	from Components.HdsAparateRetea import _citeste_nume
	rez = []
	try:
		if len(date) < 12:
			return rez
		_id, steaguri, qd, an, ns, ar = struct.unpack(">HHHHHH", date[:12])
		if not steaguri & 0x8000 or steaguri & 0x000F:
			return rez
		i = 12
		for _k in range(qd):
			_n, i = _citeste_nume(date, i)
			i += 4
		for _k in range(an + ns + ar):
			nume, i = _citeste_nume(date, i)
			tip, _cls, _ttl, lung = struct.unpack(">HHIH", date[i:i + 10])
			i += 10
			corp = date[i:i + lung]
			if tip == TIP_PTR:
				rez.append((nume.lower(), tip, _citeste_nume(date, i)[0]))
			elif tip == TIP_SRV and lung >= 7:
				_prio, _greut, port = struct.unpack(">HHH", corp[:6])
				rez.append((nume.lower(), tip, (port, _citeste_nume(date, i + 6)[0].lower())))
			elif tip == TIP_A and lung == 4:
				rez.append((nume.lower(), tip, socket.inet_ntoa(corp)))
			i += lung
	except (struct.error, ValueError, IndexError, OSError):
		pass
	return rez


def receptoare(inreg, proprii=()):
	"""From mDNS records -> [{"name", "host", "ip", "port", "url"}], one per IP address, excluding the receiver's
	own addresses. _e2stream._tcp instances have priority (hostname does not change); old HD Satelit names complete
	them. Those without an IP address remain with ip "" (the next query searches for them)."""
	instante, srv, adrese, gazde_proprii = [], {}, {}, set()
	sufix = "." + SERVICIU
	for nume, tip, val in inreg:
		if tip == TIP_PTR and nume == SERVICIU and val.lower().endswith(sufix):
			if val not in instante:
				instante.append(val)
		elif tip == TIP_SRV:
			srv[nume] = val
		elif tip == TIP_A:
			adrese.setdefault(nume, val)
			if val in proprii:
				gazde_proprii.add(nume)
	rez, vazute, gazde_vazute = [], set(), set()
	for inst in instante:
		port, tinta = srv.get(inst.lower(), (PORT, ""))
		# An invalid announcement does not claim the host or IP before a valid announcement.
		if not 0 < port < 65536:
			continue
		eticheta = inst[:-len(sufix)]
		ip = adrese.get(tinta, "") if tinta else ""
		if ((ip and ip in vazute) or ip in proprii or tinta in gazde_proprii
				or (tinta and tinta in gazde_vazute)):
			continue
		if ip:
			vazute.add(ip)
		if tinta:
			gazde_vazute.add(tinta)
		g = tinta or ""
		rez.append({"nume": eticheta, "gazda": g, "ip": ip, "port": port, "url": "http://%s:%d" % (g, port) if g else ""})
	for n in NUME_HDS:
		ip = adrese.get(n)
		if not ip or ip in vazute or ip in proprii or n in gazde_proprii or n in gazde_vazute:
			continue
		vazute.add(ip)
		rez.append({"nume": "HD Satelit", "gazda": n, "ip": ip, "port": PORT, "url": "http://%s:%d" % (n, PORT)})
	return rez


def eticheta(r):
	"""Choice text: announced name and .local name (once, when they are the same)."""
	nume, g = r.get("nume") or "", r.get("gazda") or ""
	scurt = g[:-6] if g.endswith(".local") else g
	if not nume or nume.lower() == scurt.lower():
		return g or r.get("ip") or ""
	return "%s (%s)" % (nume, g) if g else nume


# ------------------------------------------------------------------ search

class Cautare(object):
	"""Search for home receivers, on a thread. For tests: fabrica_soclu (fake socket.socket), clock, adrese_proprii
	(receiver address function), connect (TCP connection function)."""

	def __init__(self, fabrica_soclu=None, ceas=None, adrese_proprii=None, conecteaza=None, descopera=None):
		self.fabrica_soclu = fabrica_soclu or socket.socket
		self.ceas = ceas or time.monotonic
		self.adrese_proprii = adrese_proprii or _adrese_proprii
		self.conecteaza = conecteaza or _conecteaza
		self.descopera = descopera if descopera is not None else (
			_cautaLan if sys.platform == "win32" and fabrica_soclu is None else None)
		self._zavor = threading.Lock()
		self.st = {"stare": "nimic", "receptoare": [], "cand": None, "eroare": ""}
		self.trimise = []

	def rezultat(self):
		with self._zavor:
			st = dict(self.st)
			# Expiration uses the same clock and threshold as search renewal, including during it.
			valabil = st["cand"] is not None and 0 <= self.ceas() - st["cand"] <= VECHIME_S
			st["receptoare"] = [dict(r) for r in self.st["receptoare"]] if valabil else []
		return st

	def veche(self):
		st = self.rezultat()
		if st["stare"] == "lucreaza":
			return False
		return st["cand"] is None or self.ceas() - st["cand"] > VECHIME_S

	def porneste(self, la_gata=None, pe_loc=False):
		"""Starts the search (on a thread; pe_loc=True in tests). False if one is already running. la_gata() is called at
		the end (on the search thread)."""
		with self._zavor:
			if self.st["stare"] == "lucreaza":
				return False
			self.st = dict(self.st, stare="lucreaza", eroare="")
		if pe_loc:
			self._lucreaza(la_gata)
		else:
			fir = threading.Thread(target=self._lucreaza, args=(la_gata,), name="hdsrezerva")
			fir.daemon = True
			fir.start()
		return True

	def _lucreaza(self, la_gata):
		try:
			gasite, eroare = self._cauta(), ""
		except Exception as e:
			_jurnal("cautarea: %r" % (e,))
			gasite, eroare = [], str(e)
		with self._zavor:
			self.st = {"stare": "gata", "receptoare": gasite, "cand": self.ceas(), "eroare": eroare}
		_jurnal("cautarea: %d receptoare (%s)" % (len(gasite), ", ".join("%s %s" % (r["gazda"], r["ip"]) for r in gasite)))
		if la_gata is not None:
			try:
				la_gata()
			except Exception as e:
				_jurnal("dupa cautare: %r" % (e,))

	def _cauta(self):
		proprii = self.adrese_proprii()
		if not proprii:
			raise RuntimeError(_t(T_FARA_RETEA))
		inreg = []
		for ip in proprii:
			try:
				inreg.extend(self._intreaba(intrebarea_intai(), ip))
			except OSError as e:
				_jurnal("mDNS pe %s: %s" % (ip, e))
		gasite = receptoare(inreg, proprii)
		# second query, only for what is missing: SRV targets of instances and target addresses
		lipsa = []
		for r in gasite:
			if not r["gazda"]:
				lipsa.append((r["nume"] + "." + SERVICIU, TIP_SRV))
			elif not r["ip"]:
				lipsa.append((r["gazda"], TIP_A))
		if lipsa:
			for ip in proprii:
				try:
					inreg += self._intreaba(intrebare(lipsa), ip)
				except OSError:
					pass
			gasite = receptoare(inreg, proprii)
		gasite = [r for r in gasite if r["gazda"] and r["ip"] and adresa(r["url"])]
		for r in gasite:
			r["primeste"] = bool(self.conecteaza(r["ip"], r["port"]))
		if self.descopera is not None and not any(r["primeste"] for r in gasite):
			vazute = {r["ip"] for r in gasite}
			for r in self.descopera(proprii):
				if r["ip"] not in vazute:
					gasite.append(r)
					vazute.add(r["ip"])
		return gasite

	def _intreaba(self, mesaj, ip_propriu):
		s = self.fabrica_soclu(socket.AF_INET, socket.SOCK_DGRAM)
		rez = []
		try:
			# Port efemer: raspuns unicast, fara a concura cu serviciul mDNS Windows.
			bind = getattr(s, "bind", None)
			if bind is not None:
				bind((ip_propriu, 0))
			try:
				s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
				s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip_propriu))
			except (OSError, socket.error, AttributeError):
				pass
			s.sendto(mesaj, MDNS)
			self.trimise.append(MDNS)
			sfarsit = self.ceas() + TERMEN_S
			while True:
				rest = sfarsit - self.ceas()
				if rest <= 0:
					break
				try:
					s.settimeout(min(0.2, rest))
					date, _dela = s.recvfrom(9000)
				except socket.timeout:
					continue
				except (OSError, socket.error):
					time.sleep(0.05)
					continue
				rez.extend(inregistrari(date))
		finally:
			s.close()
		return rez


def _adrese_proprii():
	"""IPv4 addresses of the receiver (excluding 127.x), the first being that of the default route."""
	if sys.platform == "win32":
		from HdsReteaWindows import adaptoare
		return list(dict.fromkeys(a["ip"] for a in adaptoare()))
	from Components import HdsAparateRetea as A
	r = A.reteaua()
	toate = A._adrese_locale()
	if r is not None and r["ip"] in toate:
		toate.remove(r["ip"])
		toate.insert(0, r["ip"])
	return toate


def _gazdeLan(proprii):
	"""Cel mult /24 pe fiecare legatura fizica, fara adresele calculatorului."""
	import ipaddress
	proprii = set(proprii)
	adaptoare = {a: 24 for a in proprii}
	if sys.platform == "win32":
		from HdsReteaWindows import adaptoare as citeste
		adaptoare = {a["ip"]: a["prefix"] for a in citeste() if a["ip"] in proprii}
	vazute = set()
	for local, prefix in adaptoare.items():
		retea = ipaddress.ip_network("%s/%d" % (local, max(24, min(32, prefix))), strict=False)
		for ip in retea.hosts():
			s = str(ip)
			if s not in proprii and s not in vazute:
				vazute.add(s)
				yield s, local


def _receptorLan(pereche):
	"""Doar conectare la flux si citirea descrierii web; nu cere niciun canal."""
	import http.client
	import json
	import xml.etree.ElementTree as ET
	ip, local = pereche
	def portDeschis(port):
		s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
		try:
			s.settimeout(0.3)
			s.bind((local, 0))
			return s.connect_ex((ip, port)) == 0
		except OSError:
			return False
		finally:
			s.close()
	flux = portDeschis(PORT)
	nume = ""
	if portDeschis(80):
		for cale in ("/web/about", "/api/about"):
			c = http.client.HTTPConnection(ip, 80, timeout=0.5, source_address=(local, 0))
			try:
				c.request("GET", cale, headers={"Connection": "close"})
				r = c.getresponse()
				date = r.read(65536) if r.status == 200 else b""
				if cale == "/web/about" and b"<e2about>" in date:
					root = ET.fromstring(date)
					nume = root.findtext(".//e2model") or root.findtext(".//e2enigmaversion") or "Enigma2"
				elif cale == "/api/about" and date:
					d = json.loads(date)
					if isinstance(d, dict) and (d.get("brand") == "HD Satelit" or "enigmaversion" in d or "e2enigmaversion" in d):
						nume = str(d.get("model") or d.get("brand") or "Enigma2")
				if nume:
					break
			except (OSError, ValueError, ET.ParseError, http.client.HTTPException):
				pass
			finally:
				c.close()
	if flux or nume:
		return {"nume": nume or ip, "gazda": ip, "ip": ip, "port": PORT,
			"url": "http://%s:%d" % (ip, PORT), "primeste": flux}
	return None


def _cautaLan(proprii):
	from concurrent.futures import ThreadPoolExecutor
	with ThreadPoolExecutor(max_workers=32, thread_name_prefix="hds-lan") as pool:
		return [r for r in pool.map(_receptorLan, _gazdeLan(proprii)) if r is not None]


def _conecteaza(ip, port):
	"""A TCP connection without any request: does the stream server listen from the network? (does not take any tuner)."""
	s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
	s.settimeout(TERMEN_CONECTARE_S)
	try:
		s.connect((ip, int(port)))
		return True
	except (OSError, socket.error, ValueError):
		return False
	finally:
		s.close()


_CAUTARE = []


def cautare():
	if not _CAUTARE:
		_CAUTARE.append(Cautare())
	return _CAUTARE[0]


def cautaDacaE(nevoie=True):
	"""Starts a search if the last one is older than VECHIME_S (opening screens and pages). Does not wait."""
	c = cautare()
	if nevoie and c.veche():
		c.porneste(la_gata=_dupaCautare)


def _dupaCautare():
	"""On the search thread: choices are put on the enigma2 thread."""
	try:
		from twisted.internet import reactor
		reactor.callFromThread(puneAlegerile)
	except Exception:
		pass


# ------------------------------------------------------------------ settings

def alegeri(gasite, ales="", adresa_scrisa=""):
	"""[(value, text)] for the setting line: Off, found receivers, current choice if not found now, Other
	address."""
	rez = [(OPRIT, _t(T_OPRIT))]
	for r in gasite:
		if r.get("url") and r["url"] not in [v for v, _x in rez]:
			rez.append((r["url"], eticheta(r)))
	# The last destination is retained by remote_fallback when the user selects Off.
	# Keep it selectable even if discovery cannot currently find that receiver.
	for candidat in (ales, adresa(adresa_scrisa) if adresa_scrisa else ""):
		if candidat and candidat not in (OPRIT, ALTA) and candidat not in [v for v, _x in rez]:
			rez.append((candidat, _t(T_NEGASIT) % gazda(candidat)))
	rez.append((ALTA, _t(T_ALTA)))
	return rez


def urlAles(ales, adresa_scrisa):
	"""Address used at zap for the line choice: "" (off or wrongly written address)."""
	if ales == OPRIT:
		return ""
	if ales == ALTA:
		return adresa(adresa_scrisa)
	return adresa(ales)


def _config():
	from Components.config import config
	return config


def puneAlegerile():
	"""Line choices after the last search (enigma2 thread); the chosen value remains."""
	try:
		u = _config().usage
		el = u.hds_tuner_rezerva
	except Exception:
		return
	ales = el.value
	el.setChoices(alegeri(cautare().rezultat()["receptoare"], ales, u.remote_fallback.value), default=OPRIT)
	if el.value != ales:
		el.value = ales


def _schimbat(_el=None):
	"""Notifier of the two lines (on save and cancel): OE-Alliance name and zap link."""
	try:
		config = _config()
		u = config.usage
		url = urlAles(u.hds_tuner_rezerva.value, u.hds_tuner_rezerva_adresa.value)
		if bool(url) != bool(u.remote_fallback_enabled.value) or (url and url != u.remote_fallback.value):
			_jurnal("rezerva: %s" % (gazda(url) or "oprita"))
		u.remote_fallback_enabled.value = bool(url)
		if url:
			u.remote_fallback.value = url
		u.remote_fallback_enabled.save()
		u.remote_fallback.save()
		leagaZap()
		# HD Satelit on a computer that has no satellite channel yet: the ones of the chosen receiver are offered (Components/HdsCanaleRetea.py)
		from Components import HdsCanaleRetea
		HdsCanaleRetea.dupa_rezerva(url)
	except Exception as e:
		_jurnal("setarea: %r" % (e,))


def initConfig():
	"""From InitUsageConfig: OE-Alliance name, choice and address line, zap link and announcement."""
	from Components.config import config, ConfigYesNo, ConfigText, ConfigSelection
	u = config.usage
	u.remote_fallback_enabled = ConfigYesNo(default=False)
	u.remote_fallback = ConfigText(default="", fixed_size=False)
	u.hds_tuner_rezerva_adresa = ConfigText(default="", fixed_size=False)
	u.hds_tuner_rezerva_adresa.web_text_max = 64
	stocat = u.content.stored_values.get("hds_tuner_rezerva")
	if stocat is None and u.remote_fallback_enabled.value and adresa(u.remote_fallback.value):
		# OE-Alliance settings brought from another image, without our choice
		stocat = adresa(u.remote_fallback.value)
	u.hds_tuner_rezerva = ConfigSelection(default=OPRIT, choices=alegeri([], stocat or "", u.remote_fallback.value))
	if stocat and u.hds_tuner_rezerva.value != stocat:
		u.hds_tuner_rezerva.value = stocat
		u.hds_tuner_rezerva.save()
	for el in (u.hds_tuner_rezerva, u.hds_tuner_rezerva_adresa):
		el.callNotifiersOnSaveAndCancel = True
		el.addNotifier(_schimbat, initial_call=False)
		el.hdsStare = _stareSetare
	# chosen line and OE-Alliance name the same from boot (an old settings copy may have them different)
	url = urlAles(u.hds_tuner_rezerva.value, u.hds_tuner_rezerva_adresa.value)
	if bool(url) != bool(u.remote_fallback_enabled.value) or (url and url != u.remote_fallback.value):
		u.remote_fallback_enabled.value = bool(url)
		if url:
			u.remote_fallback.value = url
		u.remote_fallback_enabled.save()
		u.remote_fallback.save()
	leagaZap()
	try:
		from Components import HdsCanaleRetea
		HdsCanaleRetea.initConfig()
	except Exception as e:
		_jurnal("channels from the network: %r" % (e,))
	try:
		from Components import HdsTunerCautaRetea
		HdsTunerCautaRetea.initConfig()
	except Exception as e:
		_jurnal("cautarea tunerelor din retea: %r" % (e,))
	try:
		config.misc.hds_fluxuri_retea_acasa.addNotifier(_anuntSchimbat, initial_call=False)
		from enigma import eTimer
		_CEAS_ANUNT.append(eTimer())
		_CEAS_ANUNT[0].callback.append(anunta)
		_CEAS_ANUNT[0].start(ANUNT_DUPA_MS, True)
	except Exception as e:
		_jurnal("anuntul: %r" % (e,))


_CEAS_ANUNT = []


def urlFolosit():
	"""Address from zap: OE-Alliance name (booted and with good address), otherwise ""."""
	try:
		u = _config().usage
		if not u.remote_fallback_enabled.value:
			return ""
		return adresa(u.remote_fallback.value)
	except Exception:
		return ""


# ------------------------------------------------------------------ state

_ULTIMA = [None]   # (time, channel name, host) of the last start via fallback


def liniiStare(st=None, ales=None, adresa_scrisa=None):
	"""Status lines, translated: same on TV (above the help) and in web."""
	if st is None:
		st = cautare().rezultat()
	if ales is None or adresa_scrisa is None:
		try:
			u = _config().usage
			ales, adresa_scrisa = u.hds_tuner_rezerva.value, u.hds_tuner_rezerva_adresa.value
		except Exception:
			ales, adresa_scrisa = OPRIT, ""
	rez = []
	url = urlAles(ales, adresa_scrisa)
	if ales == OPRIT:
		rez.append(_t(T_STARE_OPRIT))
	elif ales == ALTA and not adresa_scrisa.strip():
		rez.append(_t(T_FARA_ADRESA))
	elif not url:
		rez.append(_t(T_ADRESA_GRESITA) % adresa_scrisa.strip()[:40])
	else:
		rez.append(_t(T_STARE_PORNIT) % numeAles(url, st.get("receptoare") or []))
	gasite = st.get("receptoare") or []
	if st.get("stare") == "lucreaza":
		rez.append(_t(T_CAUT))
	elif st.get("eroare"):
		rez.append(st["eroare"])
	elif st.get("cand") is not None:
		if gasite:
			rez.append(_t(T_GASITE) % ", ".join(eticheta(r) for r in gasite))
		else:
			rez.append(_t(T_NICIUNUL))
	for r in gasite:
		if url and r.get("url") == url and r.get("primeste") is False:
			rez.append(_t(T_NU_PRIMESTE) % eticheta(r))
	u = _ULTIMA[0]
	if u and url:
		rez.append(_t(T_ULTIMA) % u)
	return rez


def _stareSetare():
	cautaDacaE()
	puneAlegerile()
	return liniiStare()


def numeAles(url, gasite=None):
	"""Name of the chosen receiver, as in the list (announced name and .local name), or host from the address."""
	if gasite is None:
		gasite = cautare().rezultat()["receptoare"]
	for r in gasite:
		if r.get("url") and adresa(r["url"]) == url:
			return eticheta(r)
	return gazda(url)


def stareScurta():
	"""Text of the line in Tuner settings: Off or the name of the chosen receiver. Also starts the search, if old."""
	cautaDacaE()
	url = urlFolosit()
	return numeAles(url) if url else _t(T_OPRIT)


def stareWeb():
	"""For the tuner card in /antenna/tuner: {"enabled", "text", "lines", "address"}."""
	cautaDacaE()
	url = urlFolosit()
	return {"pornit": bool(url), "text": numeAles(url) if url else _t(T_OPRIT), "linii": liniiStare(),
		"adresa": "/settings?id=hds_tuner_rezerva"}


# ------------------------------------------------------------------ zap-ul

def textRezerva(cheie_canal, url, nume=""):
	"""Reference played via fallback for a channel (HdsStreamRelay.key, "1:0:19:SID:TSID:ONID:NS:0:0:0:"): same
	10 fields, path <url>/<key> (with ':' written %3a, as in any reference), then the name."""
	parti = cheie_canal.split(":")
	cale = "%s/%s" % (url.rstrip("/"), cheie_canal)
	nume = (nume or "").replace(":", " ").replace("\n", " ")
	return "%s%s:%s" % (":".join(parti[:10]) + ":", cale.replace(":", "%3a"), nume)


# Priority of tuner types among a group's alternatives, like prio_map in lib/service/servicedvb.cpp
# (eStaticServiceDVBBouquetInformation::isPlayable): one line for each config.usage.alternatives_priority value (0 =
# DVB-S/-C/-T ... 5 = DVB-T/-S/-C), locations (DVB-S, DVB-C, DVB-T); higher = chosen first.
PRIORITATE_TIPURI = ((3, 2, 1), (3, 1, 2), (2, 3, 1), (1, 3, 2), (1, 2, 3), (2, 1, 3))


def ordineTipuri():
	"""config.usage.alternatives_priority as a number (0-5); 0, as in factory, when it cannot be read (PC tests)."""
	try:
		import sys
		v = int(sys.modules["Components.config"].config.usage.alternatives_priority.value)
	except Exception:
		return 0
	return v if 0 <= v < len(PRIORITATE_TIPURI) else 0


def prioritateTip(text, ordine=0):
	"""Location of the `text` alternative (DVB reference) by its tuner type, in `ordine` order: namespace EEEE.... = DVB-T,
	FFFF.... = DVB-C, otherwise DVB-S (as the default branch from isPlayable)."""
	rand = PRIORITATE_TIPURI[ordine if 0 <= ordine < len(PRIORITATE_TIPURI) else 0]
	try:
		sus = (int(str(text or "").split(":")[6], 16) >> 16) & 0xFFFF
	except (IndexError, ValueError):
		sus = 0
	return rand[2] if sus == 0xEEEE else rand[1] if sus == 0xFFFF else rand[0]


class Zap(object):
	"""Zap status via fallback. For tests: free (isPlayable function), play (player start), name, clock, order
	(alternatives_priority)."""

	def __init__(self, liber=None, reda=None, nume=None, ceas=None, url=None, propriu=None, ordine=None):
		self.liber = liber or _tunerLiber
		self.reda = reda or _reda
		self.nume = nume or _numeCanal
		self.url = url or urlFolosit
		self.propriu = propriu or gazdaProprie
		self.ordine = ordine or ordineTipuri
		self.ceas = ceas
		self.prin = None          # (url, key) of the current channel started via fallback
		self.asteapta = None      # (nav, playref, text, url, key) until INTARZIERE_MS
		self.local = None
		self.generatie = None

	def peZap(self, nav, playref):
		"""Navigation.playServiceUltima: (playref, True) when the channel starts via fallback, otherwise playref."""
		vechi, self.prin = self.prin, None
		self.asteapta = None
		self.local = None
		self.generatie = None
		url = self.url()
		if not url:
			return playref
		from Components.HdsStreamRelay import cheie, _acelasiTransponder
		k = cheie(playref)
		if not k:
			return playref
		if self.liber(playref):
			self.local = (nav, playref, k, getattr(nav, "hdsGeneratieZap", None))
			return playref
		if self.propriu(gazda(url)):
			# hdsatelitN.local names can change between receivers after a simultaneous boot: does not request from itself
			_jurnal("adresa rezervei (%s) e chiar acest receptor: canalul porneste direct" % gazda(url))
			return playref
		nume = self.nume(playref)
		text = textRezerva(k, url, nume)
		if vechi and vechi[0] == url and not _acelasiTransponder(k, vechi[1]):
			self.asteapta = (nav, playref, text, url, k)
			self.generatie = getattr(nav, "hdsGeneratieZap", None)
			self._pornesteCeas()
			return playref, True
		if self.reda(nav, text):
			self._pornit(url, k, nume)
			return playref, True
		return playref

	def laEroare(self, nav):
		"""Try the selected reserve once after a local tuning failure."""
		a = self.local
		if a is None or a[0] is not nav or a[3] != getattr(nav, "hdsGeneratieZap", None):
			return False
		from Components.HdsStreamRelay import cheie
		url = self.url()
		acum = nav.getCurrentlyPlayingServiceReference()
		if not url or self.propriu(gazda(url)) or acum is None or cheie(acum) != a[2]:
			return False
		self.local = None
		self.generatie = a[3]
		self.asteapta = (nav, a[1], textRezerva(a[2], url, self.nume(a[1])), url, a[2])
		self._pornesteCeas()
		return True

	def alternativa(self, nav, grup):
		"""Navigation.grupFaraTunerUltima: for an alternative group without any free alternative (not even after group
		extension yields), the DVB alternative provided by the backup, chosen as by enigma2 among free alternatives: by
		tuner type priority (config.usage.alternatives_priority, prioritateTip), in case of a tie the first in the group;
		Navigation starts it, and peZap (playServiceUltima) takes it via backup. None when backup is not selected or it
		is this very receiver (zap stops, as before)."""
		url = self.url()
		if not url or self.propriu(gazda(url)):
			return None
		from Components.HdsStreamRelay import cheie
		ordine = self.ordine()
		alesa, loc = None, 0
		for text in nav.alternativeDvb(grup):
			k = cheie(text)
			if not k:
				continue
			p = prioritateTip(text, ordine)
			if p > loc:
				alesa, loc = (text, k), p
		if alesa is None:
			return None
		text, k = alesa
		try:
			from enigma import eServiceReference
			ref = eServiceReference(text)
		except Exception as e:
			_jurnal("alternativa grupului: %r" % (e,))
			return None
		_jurnal("grupul n-are alternativa libera: %s merge prin rezerva" % k)
		return ref

	def _pornit(self, url, k, nume):
		self.prin = (url, k)
		_ULTIMA[0] = (time.strftime("%H:%M"), nume or k, gazda(url))
		_jurnal("tunerele nu pot lua %s: canalul vine de la %s" % (k, gazda(url)))

	def _pornesteCeas(self):
		if self.ceas is None:
			from enigma import eTimer
			self.ceas = eTimer()
			self.ceas.callback.append(self.dupaIntarziere)
		self.ceas.start(INTARZIERE_MS, True)

	def dupaIntarziere(self):
		a, self.asteapta = self.asteapta, None
		if a is None:
			return
		nav, playref, text, url, k = a
		if self.url() != url or (self.generatie is not None and
				self.generatie != getattr(nav, "hdsGeneratieZap", None)):
			return
		from Components.HdsStreamRelay import cheie
		try:
			acum = nav.getCurrentlyPlayingServiceReference()
		except Exception:
			acum = None
		if acum is None or cheie(acum) != k:
			return      # another zap in the meantime
		generatie = getattr(nav, "hdsGeneratieZap", None)
		redat = self.reda(nav, text)
		if generatie != getattr(nav, "hdsGeneratieZap", None):
			return
		if redat:
			# Replacing the failed service emits evEnd, which clears Navigation's cache.
			nav.currentlyPlayingServiceReference = playref
			nav.currentlyPlayingService = None
			self._pornit(url, k, self.nume(playref))
		else:
			try:
				nav.pnav.playService(playref)
				if generatie == getattr(nav, "hdsGeneratieZap", None):
					nav.currentlyPlayingServiceReference = playref
					nav.currentlyPlayingService = None
			except Exception as e:
				_jurnal("canalul nu a pornit: %r" % (e,))


def gazdaProprie(g, nume_propriu=NUME_PROPRIU, adrese=None):
	"""Host from the fallback address is this very receiver: the hdsatelitN.local name published by it, its network name
	(.local) or one of its IPv4 addresses."""
	g = (g or "").lower().rstrip(".")
	if not g:
		return False
	nume = set()
	try:
		nume.add(((_citeste(nume_propriu) or "").strip() + ".local").lower())
	except Exception:
		pass
	try:
		nume.add(socket.gethostname().split(".", 1)[0].lower() + ".local")
	except Exception:
		pass
	if g in nume or g in ("localhost", "127.0.0.1"):
		return True
	try:
		if adrese is None:
			from Components import HdsAparateRetea as A
			adrese = A._adrese_locale()
		return g in adrese
	except Exception:
		return False


def _tunerLiber(ref):
	"""Tuner manager can start the channel now (old service is already stopped)."""
	try:
		from enigma import eServiceCenter, eServiceReference
		info = eServiceCenter.getInstance().info(ref)
		return bool(info and info.isPlayable(ref, eServiceReference()))
	except Exception as e:
		_jurnal("isPlayable: %r" % (e,))
		return True


def _reda(nav, text):
	from enigma import eServiceReference
	pnav = getattr(nav, "pnav", None)
	if pnav is None:
		return False
	ref = eServiceReference(text)
	try:
		# WIN3012A: on a computer the stream of the other receiver goes to the network player, like every channel with an address (type 1 needs the demultiplexer of a board).
		# Navigation did it only for its own zap: up to 0.8.2.1 a channel through the fallback tuner stayed black there, without a single request to the receiver.
		from Navigation import _fluxFaraPlaca
		ref = _fluxFaraPlaca(ref)
	except ImportError:
		pass
	rez = pnav.playService(ref)
	if rez:
		_jurnal("playerul nu porneste prin rezerva (%s)" % rez)
		return False
	return True


def _numeCanal(ref):
	try:
		from ServiceReference import ServiceReference
		return ServiceReference(ref).getServiceName() or ""
	except Exception:
		return ""


_ZAP = []


def zap():
	if not _ZAP:
		_ZAP.append(Zap())
	return _ZAP[0]


def laZap(nav, playref, event, infobar):
	return zap().peZap(nav, playref)


def laGrup(nav, grup):
	return zap().alternativa(nav, grup)


def leagaEvenimente(nav):
	"""The deferred retry must not replace a service inside event dispatch."""
	from enigma import iPlayableService
	def eveniment(ev):
		if ev == iPlayableService.evTuneFailed:
			zap().laEroare(nav)
	nav.event.append(eveniment)


def textDiagnostic(cod):
	if cod == 400:
		return _t(N_("Receptorul de rezervă a refuzat canalul. Tunerul poate fi ocupat cu alt canal; preluarea nu este posibilă acum."))
	if cod == 404:
		return _t(N_("Receptorul de rezervă nu găsește canalul cerut (HTTP 404)."))
	if cod == 401:
		return _t(N_("Receptorul de rezervă cere autentificare pentru flux (HTTP 401)."))
	if cod == 403:
		return _t(N_("Receptorul de rezervă nu permite acest flux (HTTP 403)."))
	if cod >= 400:
		return _t(N_("Receptorul de rezervă nu poate trimite canalul acum (HTTP %d).")) % cod
	if cod == -1:
		return _t(N_("Receptorul de rezervă nu răspunde la cererea de flux."))
	if cod == -2:
		return _t(N_("Fluxul de la receptorul de rezervă s-a întrerupt sau nu trimite date."))
	if cod == -4:
		return _t(N_("Receptorul de rezervă a răspuns cu un flux care nu poate fi redat."))
	return ""


def diagnostic(ref, service):
	"""Only the source's measured result, with no extra network request."""
	if not _ZAP or not ref:
		return ""
	z = _ZAP[0]
	if not z.prin:
		return ""
	try:
		from Components.HdsStreamRelay import cheie
		if cheie(ref) != z.prin[1]:
			return ""
		from enigma import iServiceInformation
		info = service.info() if service is not None else None
		# Older native players return -1 for unknown fields, not a connection failure.
		if info is None or info.getInfo(iServiceInformation.sUser + 43) != 0x484453:
			return ""
		return textDiagnostic(info.getInfo(iServiceInformation.sUser + 42))
	except (AttributeError, ImportError, TypeError):
		return ""


def leagaZap(navigatie=None):
	"""Navigation.playServiceUltima = laZap and Navigation.grupFaraTunerUltima = laGrup only while fallback is chosen
	(without it, zap does nothing extra)."""
	try:
		if navigatie is None:
			from Navigation import Navigation as navigatie
	except Exception:
		return
	if urlFolosit():
		navigatie.playServiceUltima = laZap
		if hasattr(navigatie, "grupFaraTunerUltima"):
			navigatie.grupFaraTunerUltima = laGrup
	else:
		if getattr(navigatie, "playServiceUltima", None) is laZap:
			navigatie.playServiceUltima = None
		if getattr(navigatie, "grupFaraTunerUltima", None) is laGrup:
			navigatie.grupFaraTunerUltima = None


# ------------------------------------------------------------------ _e2stream._tcp announcement

def numeAnunt():
	"""Name with which the receiver announces itself: HD Satelit and the model (brand and model from BoxInfo)."""
	try:
		from Components.SystemInfo import getBoxDisplayName
		marca, model = getBoxDisplayName()
	except Exception:
		marca, model = "", ""
	nume = " ".join(x for x in ("HD Satelit", marca, model) if x).strip()
	nume = "".join(c for c in nume if c.isalnum() or c in " -_+()")
	return nume.encode("utf-8")[:60].decode("utf-8", "ignore").strip() or "HD Satelit"


def textAnunt(nume):
	return ("<?xml version=\"1.0\" standalone='no'?>\n"
		"<!DOCTYPE service-group SYSTEM \"avahi-service.dtd\">\n"
		"<!-- HD Satelit: serverul de flux (portul 8001), ca streamserverul OE-Alliance; il gasesc receptoarele din casa "
		"care il folosesc ca tuner de rezerva -->\n"
		"<service-group>\n"
		"  <name>%s</name>\n"
		"  <service>\n"
		"    <type>_e2stream._tcp</type>\n"
		"    <port>%d</port>\n"
		"  </service>\n"
		"</service-group>\n") % (nume, PORT)


def _citeste(cale):
	try:
		with open(cale, "r") as f:
			return f.read()
	except (IOError, OSError):
		return None


def anunta(pornit=None, cale=FISIER_ANUNT, nume=None, semnal=None):
	"""Sets or removes the announcement after network stream settings; avahi-daemon reads the folder again only when
	the file has changed. -> "set", "removed" or "" (nothing changed)."""
	if pornit is None:
		try:
			pornit = bool(_config().misc.hds_fluxuri_retea_acasa.value)
		except Exception:
			return ""
	vechi = _citeste(cale)
	schimbat = ""
	try:
		if pornit:
			nou = textAnunt(nume or numeAnunt())
			if vechi != nou and os.path.isdir(os.path.dirname(cale)):
				with open(cale + ".nou", "w") as f:
					f.write(nou)
				os.rename(cale + ".nou", cale)
				schimbat = "pus"
		elif vechi is not None:
			os.unlink(cale)
			schimbat = "scos"
	except (IOError, OSError) as e:
		_jurnal("anuntul: %r" % (e,))
		return ""
	if schimbat:
		(semnal or _semnalAvahi)()
		_jurnal("anuntul _e2stream._tcp %s" % schimbat)
	return schimbat


def _anuntSchimbat(_el=None):
	anunta()


def _semnalAvahi():
	import signal
	for cale in PID_AVAHI:
		try:
			os.kill(int((_citeste(cale) or "").strip()), signal.SIGHUP)
			return
		except (ValueError, OSError):
			continue
