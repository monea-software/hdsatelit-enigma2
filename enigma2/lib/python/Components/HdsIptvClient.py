# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsIptvClient: talks to the user's provider server and reads the lists: playlist M3U / M3U8, Xtream account, Stalker portal.
# Client only: access data is entered by the user, from their provider. No portals, accounts, or MAC addresses are searched, and
# no protection is bypassed.
#
# Everything coming from the server or a list is untrusted: bounds on size and time, only http and https for sources,
# only permitted schemes for streams (HdsIptvSurse.fluxBun), sanitized names (numeCurat), no shell, no file paths.
# M3U parsing is linear: no regex on long parts of a line (a hostile line cannot hold the thread).
#
# Error messages state what happened and what the user needs to do. No text here includes the address with the password: only
# the host goes to the log. Runs on its own thread (Components/HdsIptvLucru.py), never on the enigma2 thread.
#
# The file imports nothing from enigma2: PC tests use it as is, with its own server on 127.0.0.1.

import base64
import hashlib
import json
import os
import re
import socket
import ssl
import subprocess
import time
import threading
import math
from email.utils import parsedate_to_datetime

try:
	from urllib.request import Request, HTTPRedirectHandler, HTTPSHandler, HTTPHandler, build_opener
	from urllib.error import HTTPError, URLError
	from urllib.parse import quote, urlencode, parse_qsl, urljoin
except ImportError:  # Python 2
	from urllib2 import Request, HTTPRedirectHandler, HTTPSHandler, HTTPHandler, build_opener, HTTPError, URLError
	from urllib import quote, urlencode

from Components import HdsIptvSurse as I
from Components.HdsIptvSurse import N_
from Components.HdsListeText import decode_internet as _text, repair_label
from Components import HdsAdresa as A   # ADR0512A: an address mistyped by the user corrects itself.

MAX_LISTA = 64 * 1024 * 1024         # a playlist or a server response
MAX_RAND = 8192                      # a playlist row that is too long is skipped
MAX_STICK = MAX_LISTA
TERMEN_S = 20                        # a request to the server
TERMEN_TOTAL_S = 180                 # downloading a list, including with a slow server
TERMEN_ADRESA_S = 8                  # a channel address at startup: the user waits in front of the TV
AGENT = "VLC/3.0.21 LibVLC/3.0.21"
# 0.7.7 (FLM, FLM2): without the 2000 movie ceiling (set on 04.11 without measurement). Movies no longer stay in the channel list: those
# of an Xtream account are read from the provider on demand (IPTV app, Movies and series), those of a playlist run on the fly in
# their file (HdsIptvSurse.ScriitorFilme, ceiling I.MAX_FILME_SURSA) and are browsed the same way. The channel list keeps the
# source ceiling, I.MAX_CANALE (measured on Octagon SF8008: IPTV groups are read in the core only at opening,
# lib/dvb/db.cpp isLazyBouquet, so bouquet reloading remains 2-6 ms and with 30000 entries).

# what the user sees
E_REFUZ = N_("Serverul a refuzat utilizatorul sau parola. Verifică-le și încearcă din nou.")
E_EXPIRAT = N_("Abonamentul a expirat sau este oprit. Vorbește cu furnizorul tău.")
E_EXPIRAT_DATA = N_("Abonamentul a expirat la %s. Vorbește cu furnizorul tău.")
E_NU_RASPUNDE = N_("Serverul nu răspunde. Verifică adresa și internetul, apoi încearcă din nou.")
E_NU_E_LISTA = N_("La această adresă nu este o listă de canale. Verifică adresa dată de furnizor.")
E_FARA_CANALE = N_("Lista nu are niciun canal pe care receptorul să-l poată porni.")
E_PREA_MARE = N_("Lista este prea mare pentru receptor.")
E_NU_E_CONT = N_("La această adresă nu răspunde un server de tip Xtream. Verifică serverul și portul.")
E_NU_E_PORTAL = N_("La această adresă nu răspunde un portal. Verifică adresa dată de furnizor.")
E_MAC = N_("Portalul a refuzat adresa MAC. Verifică adresa MAC dată de furnizor.")
E_FISIER = N_("Fișierul nu se poate citi. Verifică stickul și încearcă din nou.")
E_ADRESA = N_("Adresa nu este bună. Scrie adresa dată de furnizor, cu http sau https.")
E_CERTIFICAT = N_("Serverul are un certificat de securitate nevalid, așa că legătura s-a oprit.")
E_NUME = N_("Numele nu este bun. Scrie un nume mai scurt, fără semne speciale.")
E_UTILIZATOR = N_("Scrie utilizatorul primit de la furnizor.")
E_PAROLA = N_("Scrie parola primită de la furnizor.")
E_FORMA_MAC = N_("Adresa MAC trebuie să aibă 12 cifre hexazecimale (0-9, A-F). Exemplu: 00:1A:79:12:34:56. Poți folosi și liniuțe, puncte sau nicio despărțire.")
E_PREA_MULTE = N_("Ai ajuns la numărul cel mai mare de surse. Șterge una ca să poți adăuga alta.")
E_DEMO = N_("Lista demo nu s-a putut descărca. Verifică internetul și încearcă din nou.")
E_DEMO_LIPSA = N_("Lista demo nu este încă în feedul imaginii. Încearcă din nou mai târziu.")
# 0.7.7 (IPX; LinuxSat 164155 #970837, e-mail 6520): what it means, who can hold the connections (and an IPTV plugin on the same receiver, with the same
# account; a playback just stopped is still counted for a few seconds) and what the user does; no cause given as certain.
E_CONEXIUNI = N_("Abonamentul IPTV are toate conexiunile ocupate și nu mai permite încă o redare. Le poate folosi alt aparat (telefon, "
	"televizor, alt receptor) sau alt program de pe acest receptor, cu același cont, iar o redare abia oprită mai contează câteva "
	"secunde. Oprește redarea acolo, așteaptă puțin și încearcă din nou.")
E_CANAL_LIPSA = N_("Canalul nu mai este la această adresă. Furnizorul l-a scos sau l-a mutat.")
E_PREA_MULTE_CERERI = N_("S-au făcut prea multe cereri către server. Mai încearcă peste puțin.")
E_REFUZ_REDARE = N_("Furnizorul a refuzat redarea acestui canal (cod %d). Dacă folosești același cont pe alt aparat sau în alt program de "
	"pe acest receptor, oprește redarea acolo, așteaptă câteva secunde și încearcă din nou.")
E_SERVER_CAZUT = N_("Serverul furnizorului are o problemă acum (cod %d). Mai încearcă peste puțin.")
# 0.8.0 FX3: the name of the server is not found (DNS), not "the server does not answer"
E_NUME_SERVER = N_("Numele serverului nu se găsește. Verifică adresa din listă și internetul receptorului.")
E_ANTETE = N_("User-Agent sau Referer nu este bun. Folosește valorile primite de la furnizor, fără rânduri noi.")


# what servers respond when the account already has an open connection
COD_CONEXIUNI = (429, 453, 456, 458, 509, 512, 513)
COD_TEMPORAR = (500, 502, 503, 504)


class EroareIptv(Exception):
	"""message = one of the E_* texts; translated upon display. network (VOD0112A): type of link failure, when an HTTP response did not arrive
	("timeout", "refused", "closed", "ssl" or the exception name), without the address; written by the source log (HdsIptvLucru)."""
	retea = ""
	dns = False

	def __init__(self, mesaj, expira=0, cod=0, dupa=0):
		Exception.__init__(self, mesaj)
		self.mesaj = mesaj
		self.expira = expira
		self.cod = cod      # the HTTP code, when one arrived
		self.dupa = dupa    # Retry-After, in seconds, when the server stated it

	def pentruOm(self):
		if self.mesaj == E_EXPIRAT and 0 < self.expira <= time.time():
			try:
				return _tradus(E_EXPIRAT_DATA) % time.strftime("%d.%m.%Y", time.localtime(self.expira))
			except (ValueError, OverflowError, OSError):
				pass
		return self.mesaj


def felRetea(motiv):
	"""Type of a network failure, from the exception, without its text (the text may include the address)."""
	if isinstance(motiv, (socket.timeout, TimeoutError)):
		return "timeout"
	if isinstance(motiv, ConnectionRefusedError):
		return "refuzat"
	if isinstance(motiv, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
		return "inchis"
	if isinstance(motiv, ssl.SSLError):
		return "ssl"
	return type(motiv).__name__ if isinstance(motiv, BaseException) else ""


def _eroareRetea(motiv, mesaj=None):
	e = EroareIptv(mesaj or E_NU_RASPUNDE)
	e.retea = felRetea(motiv)
	return e


def eroareDns():
	"""0.8.0 FX3: the name of the server was not found. Still E_NU_RASPUNDE for every check that retries (a router
	restart is a passing DNS failure), with dns = True for the sentence on screen and the zap log."""
	e = EroareIptv(E_NU_RASPUNDE)
	e.dns = True
	return e


def _jurnal(text):
	print("[HdsIptv] %s" % text)


# ------------------------------------------------------------------ download

class _Redirectionari(HTTPRedirectHandler):
	"""Only towards http and https: a server cannot send the client to a file or another scheme."""
	max_redirections = 5

	def redirect_request(self, req, fp, code, msg, headers, newurl):
		if not newurl.lower().startswith(("http://", "https://")):
			raise EroareIptv(E_NU_E_LISTA)
		return HTTPRedirectHandler.redirect_request(self, req, fp, code, msg, headers, newurl)


def _context():
	ctx = ssl.create_default_context()
	return ctx


def anteteCurate(date):
	rez = {}
	for k, v in (date.items() if isinstance(date, dict) else ()):
		nume = {"user-agent": "User-Agent", "referer": "Referer", "referrer": "Referer"}.get(str(k).lower())
		if nume and isinstance(v, str) and v and I.textBun(v, 2048):
			rez[nume] = v
	return rez


def anteteSursa(s):
	a = {"User-Agent": s.get("user_agent") or (_AGENT_PORTAL if s.get("fel") == "stalker" else AGENT)}
	if s.get("referer"):
		a["Referer"] = s["referer"]
	return anteteCurate(a)


def _dupa(antete):
	"""Retry-After: at most 300 s; HTTP date requires an already set clock."""
	try:
		valoare = (antete.get("Retry-After") or "0").strip()
		if valoare.isdigit():
			cifre = valoare.lstrip("0") or "0"
			return 300 if len(cifre) > 3 else min(300, int(cifre))
		acum = time.time()
		if time.gmtime(acum).tm_year < 2025:
			return 60
		diferenta = parsedate_to_datetime(valoare).timestamp() - acum
		return int(math.ceil(diferenta)) if 0 <= diferenta <= 300 else 60
	except (AttributeError, TypeError, ValueError, OverflowError, OSError):
		return 60


class _UrmaresteSoclul:
	"""Let the owner interrupt a pending HTTP response, including after a redirect."""

	def do_open(self, http_class, req, **kwargs):
		owner = self.owner

		class Connection(http_class):
			def connect(self):
				super().connect()
				owner(self.sock)

		return super().do_open(Connection, req, **kwargs)


class _HttpViu(_UrmaresteSoclul, HTTPHandler):
	pass


class _HttpsViu(_UrmaresteSoclul, HTTPSHandler):
	pass


def deschide(adresa, antete=None, termen=TERMEN_S, metoda=None, soclu=None):
	if I.adresaListaBuna(adresa) is None or adresa.startswith("/"):
		raise EroareIptv(E_ADRESA)
	try:
		req = Request(adresa, headers=dict({"User-Agent": AGENT, "Accept": "*/*", "Accept-Encoding": "identity"}, **(antete or {})), method=metoda)
		if soclu is not None:
			http, https = _HttpViu(), _HttpsViu(context=_context())
			http.owner = https.owner = soclu
			return build_opener(_Redirectionari(), http, https).open(req, timeout=termen)
		return build_opener(_Redirectionari(), HTTPHandler(), HTTPSHandler(context=_context())).open(req, timeout=termen)
	except HTTPError as e:
		cod = e.code
		dupa = _dupa(e.headers)
		e.close()
		raise EroareIptv(E_CONEXIUNI if cod in COD_CONEXIUNI else E_REFUZ if cod in (401, 403) else E_NU_RASPUNDE, cod=cod, dupa=dupa)
	except (URLError, OSError, ValueError) as e:
		motiv = getattr(e, "reason", e)
		if isinstance(motiv, socket.gaierror):
			raise eroareDns()
		raise _eroareRetea(motiv, E_CERTIFICAT if isinstance(motiv, ssl.SSLError) else E_NU_RASPUNDE)


def descarca(adresa, antete=None, maxim=MAX_LISTA, termen=TERMEN_S, total=TERMEN_TOTAL_S):
	"""GET with margin on size and time. -> bytes. Throws EroareIptv; the text does not include the address."""
	if not adresa.lower().startswith(("http://", "https://")):
		raise EroareIptv(E_ADRESA)
	cerere = Request(adresa, headers=dict({"User-Agent": AGENT, "Accept": "*/*"}, **(antete or {})))
	deschizator = build_opener(_Redirectionari(), HTTPHandler(), HTTPSHandler(context=_context()))
	inceput = time.time()
	try:
		raspuns = deschizator.open(cerere, timeout=termen)
		try:
			bucati = []
			n = 0
			while True:
				b = raspuns.read1(65536)
				if not b:
					break
				n += len(b)
				if n > maxim:
					raise EroareIptv(E_PREA_MARE)
				if time.time() - inceput > total:
					raise _eroareRetea(TimeoutError())
				bucati.append(b)
			return b"".join(bucati)
		finally:
			raspuns.close()
	except EroareIptv:
		raise
	except HTTPError as e:
		cod = e.code
		dupa = _dupa(e.headers)
		e.close()
		if cod in (429, 453):
			raise EroareIptv(E_CONEXIUNI, cod=cod, dupa=dupa)
		if cod in (401, 403):
			raise EroareIptv(E_REFUZ, cod=cod, dupa=dupa)
		_jurnal("raspuns %d de la %s" % (cod, I.gazdaAdresei(adresa)))
		raise EroareIptv(E_NU_E_LISTA if cod == 404 else E_NU_RASPUNDE, cod=cod, dupa=dupa)
	except URLError as e:
		motiv = getattr(e, "reason", None)
		if isinstance(motiv, ssl.SSLError):
			_jurnal("certificat sau TLS la %s: %s" % (I.gazdaAdresei(adresa), type(motiv).__name__))
			raise _eroareRetea(motiv, E_CERTIFICAT)
		_jurnal("legatura la %s: %s" % (I.gazdaAdresei(adresa), type(motiv).__name__))
		raise eroareDns() if isinstance(motiv, socket.gaierror) else _eroareRetea(motiv)
	except (socket.timeout, socket.error, ssl.SSLError, ValueError, OSError) as e:
		_jurnal("legatura la %s: %s" % (I.gazdaAdresei(adresa), type(e).__name__))
		raise _eroareRetea(e)


def _json(octeti, eroare):
	try:
		return json.loads(_text(octeti))
	except ValueError:
		raise EroareIptv(eroare)


# ------------------------------------------------------------------ M3U

def _atributeExtinf(text):
	"""Attributes key="value" from an #EXTINF row. Manual, linear analysis: each step advances the index, never goes back
	over what it read (a regex with groups on a hostile row took seconds)."""
	rezultat = {}
	i, n = 0, len(text)
	while i < n:
		while i < n and text[i] in " \t":
			i += 1
		start = i
		while i < n and (text[i].isalnum() or text[i] in "_-"):
			i += 1
		if i == start:
			i += 1
			continue
		cheie = text[start:i]
		if i + 1 >= n or text[i] != "=" or text[i + 1] != '"':
			continue
		i += 2
		start = i
		while i < n and text[i] != '"':
			i += 1
		if i >= n:
			break
		rezultat[cheie.lower()] = text[start:i]
		i += 1
	return rezultat


def _desparteExtinf(rand):
	"""Row #EXTINF:-1 a="b",Name -> (attributes, name). The name's comma is the first one outside quotes; values can have commas."""
	rest = rand[8:] if rand[:8].upper() == "#EXTINF:" else ""
	in_ghilimele = False
	for i, c in enumerate(rest):
		if c == '"':
			in_ghilimele = not in_ghilimele
		elif c == "," and not in_ghilimele:
			return _atributeExtinf(rest[:i]), rest[i + 1:].strip()
	return _atributeExtinf(rest), ""


def _m3u(flux, info):
	from Components.HdsIptvCitire import randuri
	atribute, nume, grupa, antete = {}, "", "", {}
	for octeti in randuri(flux):
		rand = _text(octeti).strip().lstrip("\ufeff")
		if not rand:
			continue
		mare = rand.upper()
		if mare.startswith("#EXTM3U"):
			info["antet"] = True
			a = _atributeExtinf(rand)
			url = (a.get("url-tvg") or a.get("x-tvg-url") or "").split(",", 1)[0].strip()
			if I.adresaListaBuna(url):
				info["epg_url"] = url
		elif mare.startswith("#EXTINF:"):
			info["antet"] = True
			atribute, nume = _desparteExtinf(rand)
			antete = {}
		elif mare.startswith("#EXTGRP:"):
			grupa = rand[8:].strip()
		elif mare.startswith("#EXTVLCOPT:"):
			k, _, v = rand[11:].partition("=")
			k = {"http-user-agent": "User-Agent", "http-referrer": "Referer", "http-referer": "Referer"}.get(k.lower())
			if k:
				antete.update(anteteCurate({k: v}))
		elif mare.startswith("#EXTHTTP:"):
			try:
				antete.update(anteteCurate(json.loads(rand[9:])))
			except ValueError:
				pass
		elif rand.startswith("#"):
			continue
		else:
			url, _, coada = rand.partition("|")
			antete.update(anteteCurate(dict(parse_qsl(coada, keep_blank_values=True))))
			adresa = I.fluxBun(url)
			if adresa:
				canal = {"nume": nume or atribute.get("tvg-name") or "", "grupa": atribute.get("group-title") or grupa,
					"tvg_id": atribute.get("tvg-id") or "", "logo": atribute.get("tvg-logo") or "", "antete": antete, "adresa": adresa}
				ident = I.identitateEpg(atribute.get("hds-epg-ref"))
				if ident:
					canal["epg_ref"] = ident
				yield canal
			else:
				info["sarite"] = info.get("sarite", 0) + 1
			atribute, nume, grupa, antete = {}, "", "", {}


def citesteM3U(text):
	import io
	info = {}
	rez = list(_m3u(io.BytesIO(text.encode("utf-8")), info))
	return rez, info.get("sarite", 0), info.get("antet", False)


def _eFilm(adresa):
	"""A movie from a playlist that mixes them (after the address end, without parameters; I.EXT_FILM)."""
	return I.eAdresaFilm(adresa)


def _decodeazaRef(text):
	"""The inverse of eServiceReference::encode, for the path and name from a bouquet row."""
	rez = []
	i, n = 0, len(text)
	while i < n:
		c = text[i]
		if c == "%" and i + 2 < n + 0 and text[i + 1:i + 3].isalnum():
			try:
				rez.append(chr(int(text[i + 1:i + 3], 16)))
				i += 3
				continue
			except ValueError:
				pass
		rez.append(c)
		i += 1
	return "".join(rez)


def citesteBuchet(text):
	"""An Enigma2 list from a provider (a bouquet file): #SERVICE rows with stream, #DESCRIPTION with the name, markers are groups. Same
	form as citesteM3U. DVB channels without an address have no place here and are skipped."""
	canale = []
	sarite = 0
	grupa = ""
	inceput = 0
	lungime = len(text)
	ultimul = None
	while inceput < lungime:
		sfarsit = text.find("\n", inceput)
		if sfarsit < 0:
			sfarsit = lungime
		rand = text[inceput:sfarsit].strip()
		inceput = sfarsit + 1
		if len(rand) > MAX_RAND:
			continue
		if rand.startswith("#SERVICE "):
			ultimul = None
			parti = rand[9:].split(":")
			if len(parti) < 11:
				sarite += 1
				continue
			if parti[1] == "64":
				grupa = _decodeazaRef(":".join(parti[11:])).strip()
				ultimul = "marcaj"
				continue
			adresa = I.fluxBun(_decodeazaRef(parti[10]))
			if adresa is None:
				sarite += 1
				continue
			ultimul = {"nume": _decodeazaRef(":".join(parti[11:])).strip(), "grupa": grupa, "tvg_id": "", "adresa": adresa}
			ident = I.identitateEpg(rand[9:])
			if ident:
				ultimul["epg_ref"] = ident
			canale.append(ultimul)
		elif rand.startswith("#DESCRIPTION "):
			if ultimul == "marcaj":
				grupa = rand[13:].strip()
			elif ultimul is not None:
				ultimul["nume"] = rand[13:].strip()
			ultimul = None
	return canale, sarite, True


def canaleDinLineup(octeti, filtru=None):
	"""HTTP list of a network tuner, according to public fields GuideNumber/GuideName/URL. Keeps
	protection signaling and codecs; does not transform a protected stream into a free stream.
	"""
	if len(octeti) > MAX_LISTA:
		raise EroareIptv(E_PREA_MARE)
	try:
		lista = json.loads(_text(octeti).lstrip("\ufeff"))
	except (ValueError, TypeError):
		raise EroareIptv(E_NU_E_LISTA)
	if not isinstance(lista, list) or not lista or not any(isinstance(c, dict) and
		all(k in c for k in ("GuideNumber", "GuideName", "URL")) for c in lista):
		raise EroareIptv(E_NU_E_LISTA)
	filtru = filtru or I.Filtru()
	rez, vazute, sarite, protejate = [], {}, 0, 0
	for c in lista:
		if not isinstance(c, dict):
			sarite += 1
			continue
		numar = str(c.get("GuideNumber", ""))
		url = c.get("URL")
		nume = I.numeCurat(c.get("GuideName") if isinstance(c.get("GuideName"), str) else "")
		if not re.fullmatch(r"[0-9]{1,5}(?:\.[0-9]{1,5})?", numar) or not isinstance(url, str) or not nume:
			sarite += 1
			continue
		url = I.fluxBun(url)
		if not url or not I.adresaDirecta(url)[1]:
			sarite += 1
			continue
		tags = c.get("Tags", "")
		tags = {x.strip().lower() for x in tags.split(",")} if isinstance(tags, str) else set()
		drm = "drm" in tags or c.get("DRM") in (True, 1, "1")
		cheie = I.cheieDinNume("hdhr:" + numar, nume, vazute)
		if not filtru.primeste("Tuner de rețea", cheie, len(rez) >= I.MAX_CANALE):
			continue
		meta = {"tvg_id": "hdhr:" + numar, "hdhr_numar": numar, "hdhr_drm": drm}
		for field, key in (("VideoCodec", "hdhr_video"), ("AudioCodec", "hdhr_audio")):
			if isinstance(c.get(field), str) and re.fullmatch(r"[A-Za-z0-9 ._+-]{1,32}", c[field]):
				meta[key] = c[field]
		rez.append([cheie, repair_label(nume), "Tuner de rețea", url, meta])
		protejate += int(drm)
	if not rez and not filtru.grupe:
		raise EroareIptv(E_FARA_CANALE)
	_jurnal("tuner retea: canale=%d protejate=%d sarite=%d; codecurile declarate sunt pastrate in lista" %
		(len(rez), protejate, sarite))
	return rez, {"taiate": filtru.taiate, "sarite": sarite, "vii": len(rez), "filme": 0,
		"taiate_filme": 0, "epg_url": "", "hdhr_protejate": protejate}


def _playlist_labels(c, vazute):
	# Keep the original key for existing favourites, including duplicate numbering.
	nume = I.numeCurat(c["nume"]) or I.numeCurat(c["adresa"].rsplit("/", 1)[-1]) or I.gazdaAdresei(c["adresa"])
	cheie = I.cheieDinNume(c["tvg_id"], nume, vazute)
	return cheie, repair_label(nume), repair_label(I.numeCurat(c["grupa"]))


def canaleDinM3U(octeti, filtru=None, filme=None):
	"""A M3U playlist or a Enigma2 list. -> (channels for HdsIptvSurse.scrieCanale, how many were capped, how many were skipped). Movies
	(by address) do not enter channels: they go into `filme` (HdsIptvSurse.ScriitorFilme; 0.7.7, FLM2). Discard EroareIptv if it is not
	a list."""
	text = _text(octeti)
	inceput = text[:256].lstrip()
	if inceput.startswith("["):
		canale, info = canaleDinLineup(octeti, filtru)
		return canale, info["taiate"], info["sarite"]
	if inceput.startswith("<"):
		raise EroareIptv(E_NU_E_LISTA)
	filme = filme if filme is not None else I.ScriitorFilme()
	if inceput.startswith("#NAME") or inceput.startswith("#SERVICE"):
		lista, sarite, are_antet = citesteBuchet(text)
	else:
		import io
		rez, info = _playlistFlux(io.BytesIO(octeti), filtru, filme)
		return rez, info["taiate"], info["sarite"]
	if not lista:
		raise EroareIptv(E_FARA_CANALE if are_antet else E_NU_E_LISTA)
	filtru = filtru or I.Filtru()
	vazute = {}
	rez = []
	for c in lista:
		_directa, bun = I.adresaDirecta(c["adresa"])
		if not bun:
			sarite += 1
			continue
		cheie, nume, grupa = _playlist_labels(c, vazute)
		if _eFilm(c["adresa"]):
			# groups hidden by the user (Groups) remain hidden for movies too; their group stays in the catalog, so it can be shown again
			if filtru.primeste(grupa, cheie, False, film=True):
				filme.scrie([cheie, nume, grupa, c["adresa"], {}])
		elif filtru.primeste(grupa, cheie, len(rez) >= I.MAX_CANALE):
			meta = {k: c[k] for k in ("tvg_id", "epg_ref") if c.get(k)}
			rez.append([cheie, nume, grupa, c["adresa"]] + ([meta] if meta else []))
	if not rez and not filme.scrise and not filtru.grupe:
		raise EroareIptv(E_FARA_CANALE)
	return rez, filtru.taiate + filme.taiate, sarite


def _playlistFlux(flux, filtru=None, filme=None, canale_gata=None):
	"""Playlist read in chunks. 0.7.7 (FLM2, Eduard 16.11 11:01): movies (by address) no longer enter the channel list; they go on the
	fly into `filme` (HdsIptvSurse.ScriitorFilme, their file, their cap) and are browsed in the IPTV app, under their source, and in
	Movies and series. Channel and movie keys are generated together (same duplicates), so they do not overwrite each other."""
	info, vii, vazute = {}, [], {}
	sarite = 0
	filtru = filtru or I.Filtru()
	filme = filme if filme is not None else I.ScriitorFilme()
	ultima_salvare = time.monotonic()
	trimise = 0
	for c in _m3u(flux, info):
		if not I.adresaDirecta(c["adresa"])[1]:
			sarite += 1
			continue
		cheie, nume, grupa = _playlist_labels(c, vazute)
		meta = {"tvg_id": c["tvg_id"][:256], "logo": c["logo"][:I.MAX_ADRESA], "antete": c["antete"]}
		if c.get("epg_ref"):
			meta["epg_ref"] = c["epg_ref"]
		if canale_gata and vii and (not trimise or time.monotonic() - ultima_salvare >= 30) and len(vii) != trimise and (_eFilm(c["adresa"]) or len(vii) % 500 == 0):
			canale_gata(vii)
			trimise, ultima_salvare = len(vii), time.monotonic()
		if _eFilm(c["adresa"]):
			# groups hidden by the user (Groups, for example one for adults) remain hidden for movies too: neither in the IPTV application, nor
			# in Movies and series; their group stays in the group catalog, so it can be shown again
			if filtru.primeste(grupa, cheie, False, film=True):
				filme.scrie([cheie, nume, grupa, c["adresa"], meta])
			continue
		if not filtru.primeste(grupa, cheie, len(vii) >= I.MAX_CANALE):
			continue
		vii.append([cheie, nume, grupa, c["adresa"], meta])
	if not vii and not filme.scrise and not filtru.grupe:
		raise EroareIptv(E_FARA_CANALE if info.get("antet") else E_NU_E_LISTA)
	return vii, {"taiate": filtru.taiate + filme.taiate, "sarite": sarite + info.get("sarite", 0), "epg_url": info.get("epg_url", ""),
		"vii": len(vii), "filme": filme.scrise, "taiate_filme": filme.taiate}


def aducePlaylist(s, canale_gata=None):
	from Components.HdsIptvCitire import CuInceput
	adresa = s.get("adresa") or ""
	if I.adresaListaBuna(adresa) is None:
		raise EroareIptv(E_ADRESA)
	filtru = I.Filtru(s)
	# 0.7.7 (FLM2): list movies, in their file; put in place of the old ones only after a good read
	filme = I.ScriitorFilme(s.get("id"))
	live_salvate = [0]
	def salva_live(canale):
		canale_gata(canale)
		live_salvate[0] = len(canale)
	try:
		with open(adresa, "rb") if adresa.startswith("/") else deschide(adresa, anteteSursa(s)) as f:
			prima, inceput = b"", time.monotonic()
			while len(prima) < 512 and b"\n" not in prima:
				if time.monotonic() - inceput > TERMEN_S:
					raise _eroareRetea(TimeoutError())
				b = getattr(f, "read1", f.read)(512 - len(prima))
				if not b:
					break
				prima += b
			flux = CuInceput(prima, f)
			if prima.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"["):
				b = flux.read(MAX_LISTA + 1)
				canale, info = canaleDinLineup(b, filtru)
			elif prima.lstrip(b"\xef\xbb\xbf \t\r\n").startswith((b"#NAME", b"#SERVICE")):
				b = flux.read(MAX_LISTA + 1)
				if len(b) > MAX_LISTA:
					raise EroareIptv(E_PREA_MARE)
				canale, taiate, sarite = canaleDinM3U(b, filtru, filme)
				info = {"taiate": taiate, "sarite": sarite, "vii": len(canale), "filme": filme.scrise, "taiate_filme": filme.taiate}
			else:
				canale, info = _playlistFlux(flux, filtru, filme, salva_live if canale_gata else None)
	except OSError as e:
		filme.renunta()
		# VOD0112A: type of failure (timeout, link closed) reaches the source log, without its text
		raise EroareIptv(E_FISIER) if adresa.startswith("/") else _eroareRetea(e)
	except ValueError as e:
		filme.renunta()
		if str(e) == "termen":
			mesaj = _tradus(N_("Citirea catalogului IPTV a depășit timpul disponibil: %d secunde, %d KiB citite. Poți folosi contul Xtream, dacă furnizorul îl oferă.")) % (int(getattr(e, "secunde", 180)), int(getattr(e, "octeti", 0)) // 1024)
			if live_salvate[0]:
				mesaj += " " + _tradus(N_("Canalele TV salvate rămân disponibile; catalogul vechi de filme este păstrat."))
			raise EroareIptv(mesaj)
		raise EroareIptv(E_PREA_MARE)
	except BaseException:
		filme.renunta()
		raise
	filme.gata()
	info["fara_https"] = not adresa.startswith("/") and not I.fluxCriptat(adresa)
	info["catalog"] = filtru.catalog()
	return canale, info


# ------------------------------------------------------------------ Xtream

def _baze(server):
	"""Addresses to try, HTTPS first when the user hasn't chosen the scheme. A mistyped scheme ("http//", from sources saved
	before ADR0512A) is repaired here (HdsAdresa.pentruCamp)."""
	d = I.desparteServer(A.pentruCamp(server, I.desparteServer))
	if d is None:
		raise EroareIptv(E_ADRESA)
	schema, gazda, port, cale = d
	loc = gazda + (":" + port if port else "")
	if schema:
		return ["%s://%s%s" % (schema, loc, cale)]
	return ["https://%s%s" % (loc, cale), "http://%s%s" % (loc, cale)]


def _apiXtream(baza, utilizator, parola, actiune=None, maxim=MAX_LISTA, termen=TERMEN_S, antete=None):
	parametri = {"username": utilizator, "password": parola}
	if actiune:
		parametri["action"] = actiune
	return descarca("%s/player_api.php?%s" % (baza, urlencode(parametri)), antete=antete, maxim=maxim, termen=termen)


def _urlXtream(s, actiune=None, parametri=None):
	baza = s.get("baza") or _baze(s.get("server") or "")[0]
	q = {"username": s.get("utilizator") or "", "password": s.get("parola") or ""}
	if actiune:
		q["action"] = actiune
	q.update(parametri or {})
	return "%s/player_api.php?%s" % (baza, urlencode(q))


def listaXtream(s, actiune, parametri=None):
	from Components.HdsIptvCitire import listaJson
	try:
		with deschide(_urlXtream(s, actiune, parametri), anteteSursa(s)) as f:
			for obj in listaJson(f):
				yield obj
	except ValueError:
		raise EroareIptv(E_NU_E_CONT)


def fluxXtream(s, actiune, parametri=None):
	"""The open response of a player_api.php request, read on the fly by whoever calls it (and closed by them, with with)."""
	return deschide(_urlXtream(s, actiune, parametri), anteteSursa(s))


def dateXtream(s, actiune, parametri=None):
	return _json(descarca(_urlXtream(s, actiune, parametri), anteteSursa(s), maxim=2 * 1024 * 1024), E_NU_E_CONT)


def _stareCont(s):
	"""What the Xtream account says when a channel doesn't start: the appropriate text or None, when the account is good or cannot be determined."""
	if s.get("fel") != "xtream":
		return None
	try:
		date = _json(_apiXtream(s.get("baza") or "", s.get("utilizator") or "", s.get("parola") or "",
			maxim=65536, termen=TERMEN_ADRESA_S, antete=anteteSursa(s)), E_NU_E_CONT)
		info, _srv = _verificaLogare(date)
		if int(info.get("max_connections") or 0) > 0 and int(info.get("active_cons") or 0) >= int(info["max_connections"]):
			return E_CONEXIUNI
	except EroareIptv as e:
		if e.mesaj in (E_REFUZ, E_EXPIRAT):
			return e.pentruOm()
	except (TypeError, ValueError):
		pass
	return None


# 0.7.5 (IPI): Xtream account status on IPTV opening (Screens/IptvSetup.py, web /api/iptv-account). On direct
# stream refusal, the log requests only the status separately, without storing it in source memory.
T_CONT_ACTIV = N_("Contul e activ până la %s (%s).")
T_CONT_ACTIV_FARA_DATA = N_("Contul e activ, fără dată de expirare.")
T_CONT_EXPIRAT = N_("Contul a expirat la %s.")
T_CONT_OPRIT = N_("Contul e oprit la furnizor (%s).")
T_CONT_REFUZAT = N_("Serverul nu mai primește utilizatorul și parola.")
T_CONT_ZILE = N_("încă %d zile")
T_CONT_ZILE_DE = N_("încă %d de zile")
T_CONT_O_ZI_INTREAGA = N_("încă o zi")
T_CONT_O_ZI = N_("mai puțin de o zi")
T_CONT_CONEXIUNI = N_("Conexiuni: %d folosite acum din %d.")
T_CONT_PROBA = N_("Cont de probă.")
PASTRARE_CONT_S = 60
_conturi = {}


def stareContDinInfo(info, acum=None):
	"""user_info (player_api.php) -> {"status": active|expired|stopped|refused, "expires", "active", "maximum", "trial"}. Without access data."""
	acum = time.time() if acum is None else acum
	if not isinstance(info, dict):
		return {"stare": "necunoscut"}

	def _int(cheie):
		try:
			return max(0, int(info.get(cheie) or 0))
		except (TypeError, ValueError):
			return 0
	rez = {"expira": _int("exp_date"), "active": _int("active_cons"), "maxim": _int("max_connections"),
		"proba": str(info.get("is_trial", "0")).strip() in ("1", "true", "True")}
	stare = str(info.get("status") or "Active").strip().lower()
	if str(info.get("auth", "1")) != "1":
		rez["stare"] = "refuzat"
	elif 0 < rez["expira"] <= acum or stare == "expired":
		rez["stare"] = "expirat"
	elif stare not in ("active", "activ"):
		rez["stare"] = "oprit"
		rez["stare_server"] = stare[:20]
	else:
		rez["stare"] = "activ"
	return rez


def textStareCont(d, acum=None):
	"""The sentence for the user (a single line), from stareContDinInfo; "" when nothing is known."""
	acum = time.time() if acum is None else acum
	stare = (d or {}).get("stare")
	data = time.strftime("%d.%m.%Y %H:%M", time.localtime(d["expira"])) if (d or {}).get("expira") else ""
	if stare == "refuzat":
		return _tradus(T_CONT_REFUZAT)
	if stare == "expirat":
		return _tradus(T_CONT_EXPIRAT) % (data or "?")
	if stare == "oprit":
		parti = [_tradus(T_CONT_OPRIT) % d.get("stare_server", "")]
	elif stare == "activ":
		if data:
			zile = int((d["expira"] - acum) // 86400)
			if zile < 1:
				rest = _tradus(T_CONT_O_ZI)
			elif zile == 1:
				rest = _tradus(T_CONT_O_ZI_INTREAGA)
			else:
				# Romanian: 2-19 days, 20 days, 101 days, 120 days
				rest = _tradus(T_CONT_ZILE_DE if zile % 100 >= 20 or (zile >= 100 and zile % 100 == 0) else T_CONT_ZILE) % zile
			parti = [_tradus(T_CONT_ACTIV) % (data, rest)]
		else:
			parti = [_tradus(T_CONT_ACTIV_FARA_DATA)]
	else:
		return ""
	if d.get("maxim"):
		parti.append(_tradus(T_CONT_CONEXIUNI) % (d.get("active") or 0, d["maxim"]))
	if d.get("proba"):
		parti.append(_tradus(T_CONT_PROBA))
	return " ".join(parti)


def contFluxXtream(cale):
	"""Inverse of /live/ form for a direct channel. Headers and stream parameters are not retrieved."""
	from urllib.parse import urlsplit, unquote
	try:
		url = urlsplit(cale.split("|", 1)[0])
		baza = "%s://%s" % (url.scheme, url.netloc)
		if url.scheme not in ("http", "https") or not I.desparteServer(baza):
			return None
		m = re.fullmatch(r"/live/([^/]+)/([^/]+)/[0-9]+(?:\.(?:ts|m3u8))?", url.path)
		if m:
			return baza, unquote(m[1], errors="strict"), unquote(m[2], errors="strict")
	except (AttributeError, ValueError):
		pass
	return None


def stareContFlux(cont):
	"""On the worker thread, a single player_api request to the channel server. Only a known status reaches the screen."""
	date = _json(_apiXtream(*cont, maxim=65536, termen=2), E_NU_E_CONT)
	info = date.get("user_info") if isinstance(date, dict) else None
	if not isinstance(info, dict):
		return None
	if str(info.get("auth", "1")) == "0":
		return "refuzat"
	if str(info.get("status", "")).strip().lower() not in ("active", "activ", "expired", "banned", "disabled"):
		return None
	return stareContDinInfo(info)["stare"]


def stareContXtream(s, proaspat=False):
	"""Ask the server (a small request, 64 KB, the term of a channel address). -> dict above or None (not Xtream, stopped,
	server doesn't respond). Runs on the caller's thread, not the TV thread."""
	if not isinstance(s, dict) or s.get("fel") != "xtream":
		return None
	try:
		from Components.config import config
		if not config.usage.hds_iptv_cont.value:
			return None
	except (AttributeError, KeyError, ImportError):
		pass
	sid = str(s.get("id") or "")
	vechi = _conturi.get(sid)
	if vechi and not proaspat and time.time() - vechi[0] < PASTRARE_CONT_S:
		return vechi[1]
	try:
		date = _json(_apiXtream(s.get("baza") or _baze(s.get("server") or "")[0], s.get("utilizator") or "", s.get("parola") or "",
			maxim=65536, termen=TERMEN_ADRESA_S, antete=anteteSursa(s)), E_NU_E_CONT)
	except EroareIptv as e:
		if e.mesaj == E_REFUZ:
			rez = {"stare": "refuzat"}
		else:
			return None
	except (OSError, ValueError, TypeError):
		return None
	else:
		rez = stareContDinInfo(date.get("user_info") if isinstance(date, dict) else None)
		if rez.get("stare") == "necunoscut":
			return None
	_conturi[sid] = (time.time(), rez)
	if len(_conturi) > 32:
		_conturi.pop(next(iter(_conturi), None), None)
	return rez


def mesajRedare(s, mesaj):
	if mesaj not in (E_REFUZ, E_NU_RASPUNDE):
		return mesaj
	return _stareCont(s) or mesaj


def mesajEroareRedare(s, e):
	"""A channel didn't start: -> (what is told to the user, it is a source problem and not a channel one). The meaning of a code is taken as much as possible
	from the account response: 403 alone does not mean wrong password, and 509 is not a standard code."""
	cod = e.cod
	if getattr(e, "dns", False) and e.mesaj == E_NU_RASPUNDE:
		return E_NUME_SERVER, True
	if e.mesaj == E_CANAL_LIPSA or cod in (404, 410):
		return E_CANAL_LIPSA, False
	if cod == 429:
		return E_PREA_MULTE_CERERI, True
	if cod in COD_TEMPORAR:
		return _tradus(E_SERVER_CAZUT) % cod, True
	if cod in (403, 509):
		return _stareCont(s) or _tradus(E_REFUZ_REDARE) % cod, True
	if 400 <= cod <= 499 and e.mesaj == E_NU_RASPUNDE:
		# 0.8.0 FX3: a 4xx left as "the server does not answer" (407 and the other codes without their own text) is the
		# provider's answer; E_CONEXIUNI / E_REFUZ keep their own text
		return _stareCont(s) or _tradus(E_REFUZ_REDARE) % cod, True
	return mesajRedare(s, e.pentruOm()), True


def _verificaLogare(date):
	if not isinstance(date, dict) or not isinstance(date.get("user_info"), dict):
		raise EroareIptv(E_NU_E_CONT)
	info = date["user_info"]
	if str(info.get("auth", "")) != "1":
		raise EroareIptv(E_REFUZ)
	try:
		expira = max(0, int(info.get("exp_date") or 0))
	except (ValueError, TypeError):
		expira = 0
	stare = str(info.get("status") or "Active").lower()
	if stare not in ("active", "activ"):
		raise EroareIptv(E_EXPIRAT, expira)
	if 0 < expira <= time.time():
		raise EroareIptv(E_EXPIRAT, expira)
	return info, date.get("server_info") if isinstance(date.get("server_info"), dict) else {}


def xtreamConecteaza(s):
	"""Logging. Try HTTPS, then HTTP; after HTTP, the HTTPS port stated by the server. -> (base, user_info, server_info)."""
	server, utilizator, parola = s.get("server") or "", s.get("utilizator") or "", s.get("parola") or ""
	eroare = None
	for baza in _baze(server):
		try:
			date = _json(_apiXtream(baza, utilizator, parola, maxim=2 * 1024 * 1024, antete=anteteSursa(s)), E_NU_E_CONT)
			info, srv = _verificaLogare(date)
		except EroareIptv as e:
			if e.mesaj in (E_REFUZ, E_EXPIRAT):
				raise
			eroare = e
			continue
		if baza.startswith("http://"):
			https = str(srv.get("https_port") or "")
			d = I.desparteServer(baza)
			if I.portBun(https) and https != "0" and d is not None:
				sigura = "https://%s:%s%s" % (d[1], https, d[3])
				try:
					date2 = _json(_apiXtream(sigura, utilizator, parola, termen=6, antete=anteteSursa(s)), E_NU_E_CONT)
					info, srv = _verificaLogare(date2)
					baza = sigura
				except EroareIptv as e:
					if e.mesaj == E_REFUZ:
						raise
		return baza, info, srv
	raise eroare or EroareIptv(E_NU_RASPUNDE)


def _extensieVie(info):
	formate = info.get("allowed_output_formats")
	if isinstance(formate, list) and formate and "ts" not in formate and "m3u8" in formate:
		return "m3u8"
	return "ts"


def _categorii(date):
	rez = {}
	for c in date:
		if isinstance(c, dict):
			rez[str(c.get("category_id"))] = repair_label(I.numeCurat(c.get("category_name")))
		if len(rez) >= I.MAX_GRUPE:
			break
	return rez


def _categoriiXtream(s, actiune):
	try:
		return _categorii(listaXtream(s, actiune))
	except (EroareIptv, OSError, ValueError):
		return {}


def _idNumeric(v):
	v = str(v if v is not None else "").strip()
	return v if v.isdigit() and len(v) <= 12 else None


def _conexiuni(info):
	"""How many connections the account allows (max_connections); 1 when it doesn't say."""
	try:
		return max(1, int(info.get("max_connections") or 1))
	except (TypeError, ValueError):
		return 1


def aduceXtream(s):
	"""The account's live channels. -> (channels, info to put in the source). Movies and series do not enter the channel list: they all
	stay in 'Movies and series' (Components/HdsVod.SursaXtream, read on demand, by categories). Until 0.7.6, at most 2000 movies
	entered here, the first ones from the provider's list, and the card said 'Movies: 2000 of 9000 entered' (Eduard 16.11 09:28:
	'why don't they all enter?'). A movie put by the user in Favorites goes further: its address is made from the key
	(xtreamAdresa), and its row remains in the source channels (HdsIptvSurse.pastreazaDinBuchete)."""
	baza, info, _srv = xtreamConecteaza(s)
	utilizator, parola = s.get("utilizator") or "", s.get("parola") or ""
	cont = dict(s, baza=baza)
	categorii = _categoriiXtream(cont, "get_live_categories")
	fluxuri = listaXtream(cont, "get_live_streams")
	canale = []
	sarite = 0
	filtru = I.Filtru(s)
	for f in fluxuri:
		if not isinstance(f, dict):
			continue
		sid = _idNumeric(f.get("stream_id"))
		nume = repair_label(I.numeCurat(f.get("name")))
		if sid is None or not nume:
			sarite += 1
			continue
		grupa = categorii.get(str(f.get("category_id")), "")
		if not filtru.primeste(grupa, "l" + sid, len(canale) >= I.MAX_CANALE):
			continue
		meta = {"tvg_id": str(f.get("epg_channel_id") or "")[:256], "logo": str(f.get("stream_icon") or "")[:I.MAX_ADRESA]}
		zile = zileArhiva(f)
		if zile:
			meta["arhiva"] = zile  # 0.7.5 (IPI): emisiunile trecute (Screens/HdsIptvArhiva.py)
		canale.append(["l" + sid, nume, grupa, "", meta])
	if not canale and not filtru.grupe:
		raise EroareIptv(E_FARA_CANALE)
	del fluxuri
	try:
		expira = int(info.get("exp_date") or 0)
	except (TypeError, ValueError):
		expira = 0
	return canale, {"taiate": filtru.taiate, "sarite": sarite, "catalog": filtru.catalog(), "baza": baza, "format": _extensieVie(info),
		"vii": len(canale), "filme": 0, "taiate_filme": 0,
		"fara_https": not I.fluxCriptat(baza), "expira": expira, "conexiuni": _conexiuni(info),
		"epg_url": "%s/xmltv.php?%s" % (baza, urlencode({"username": utilizator, "password": parola}))}


# 0.7.7 (BQT, Ozgur e-mail 6514, Vu+ Solo SE): the card of a cut list says exactly what entered, TV channels and movies
# separately; until 0.7.6 it said "the first 30000 entered" even when only movies over 2000 were cut, and the user thought
# it was a mistake. On TV (Screens/IptvSetup.mesajSursa) and on the web page (internet_web.stareIptv, taiate_text).
T_TAIATE_CANALE = N_("Canalele TV: au intrat %(intrate)d din %(toate)d.")
T_TAIATE_FILME = N_("Filmele: au intrat %(intrate)d din %(toate)d.")


def textTaiate(p, tr=None):
	"""Sentences about what did not fit from the `p` source list (HdsIptvSurse.public), "" when nothing was cut. A list
	brought by an old version (without live / movies / taiate_filme fields) receives the general group text."""
	tr = tr or _tradus
	taiate = int(p.get("taiate") or 0)
	if taiate <= 0:
		return ""
	# 0.7.7 (FLM): movies of an Xtream account are not cut (Movies and series reads them from the provider), so they are not counted as cut;
	# an Xtream source brought by 0.7.6 (without fields, or with movies from then) says nothing about movies until the daily update
	catalog = p.get("fel") == "xtream"
	if p.get("taiate_filme") is None:
		if catalog:
			return ""
		canale = int(p.get("canale") or 0)
		return tr(I.T_GRUPE_TAIATE) % {"vazute": canale, "toate": canale + taiate}
	filme_taiate = max(0, min(taiate, int(p.get("taiate_filme") or 0)))
	vii, filme = int(p.get("vii") or 0), int(p.get("filme") or 0)
	if catalog:
		taiate -= filme_taiate
		filme = filme_taiate = 0
		if taiate <= 0:
			return ""
	parti = []
	if vii or taiate > filme_taiate:   # a list with only movies does not say "TV Channels: 0 of 0"
		parti.append(tr(T_TAIATE_CANALE) % {"intrate": vii, "toate": vii + taiate - filme_taiate})
	if filme or filme_taiate:
		parti.append(tr(T_TAIATE_FILME) % {"intrate": filme, "toate": filme + filme_taiate})
	return " ".join(parti)


def _tradus(text):
	try:
		return _(text)
	except NameError:  # PC tests
		return text


def xtreamAdresa(s, cheie):
	"""Address of a channel or movie: <base>/live/<user>/<password>/<id>.<format>, <base>/movie/.../<id>.<extension>. Key: l<id>,
	v<id>.<extension> (keys were made by aduceXtream)."""
	baza = s.get("baza")
	if not baza or not cheie:
		return None
	cont = "%s/%s" % (quote(s.get("utilizator") or "", safe=""), quote(s.get("parola") or "", safe=""))
	if cheie[0] == "l" and _idNumeric(cheie[1:]) is not None:
		return "%s/live/%s/%s.%s" % (baza, cont, cheie[1:], s.get("format") or "ts")
	arhiva = desparteArhiva(cheie)
	if arhiva is not None:
		# <base>/timeshift/<user>/<password>/<minutes>/<YYYY-MM-DD:HH-MM>/<id>.<format>; time is the one written by the server (its time)
		flux, (an, luna, zi, ora, minut), minute = arhiva
		return "%s/timeshift/%s/%d/%s-%s-%s:%s-%s/%s.%s" % (baza, cont, minute, an, luna, zi, ora, minut, flux, s.get("format") or "ts")
	if cheie[0] in ("v", "e"):
		sid, _punct, ext = cheie[1:].partition(".")
		if _idNumeric(sid) is not None and ext.isalnum() and len(ext) <= 5:
			return "%s/%s/%s/%s.%s" % (baza, "series" if cheie[0] == "e" else "movie", cont, sid, ext)
	return None


# ------------------------------------------------------------------ archive (0.7.5, IPI): past shows of Xtream channels. The provider
# keeps an archive on channels with tv_archive=1 (tv_archive_duration days). The list of shows from the archive is requested ONLY when the user
# opens "Past shows" (Screens/HdsIptvArhiva.py, web /api/iptv-archive), on a thread: get_simple_data_table gives shows with has_archive=1. A
# show is played via relay (Components/HdsIptvAdrese.py) with the key a<id>-<AAAALLZZHHMM>-<minutes>; the real address (/timeshift/...) is
# created by xtreamAdresa, with the start time WRITTEN BY SERVER (the "start" field, its time), not calculated on the receiver: otherwise a different
# time zone moves the show. The password does not enter the reference. Optional: config.usage.hds_iptv_arhiva (Factory default).
_CHEIE_ARHIVA = re.compile(r"^a(\d{1,12})-(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})-(\d{1,4})$")
_START_SERVER = re.compile(r"^\s*(\d{4})-\s?(\d{1,2})-(\d{1,2})[ T:\-](\d{1,2})[:\-](\d{1,2})")
MAX_MINUTE_ARHIVA = 1440
MAX_PROGRAME_ARHIVA = 400


def zileArhiva(f):
	"""Archive days of a channel from get_live_streams (tv_archive=1 and tv_archive_duration > 0), otherwise 0."""
	if not isinstance(f, dict) or str(f.get("tv_archive") or "0").strip() != "1":
		return 0
	try:
		return max(0, min(int(str(f.get("tv_archive_duration") or "0").strip() or 0), 60))
	except (TypeError, ValueError):
		return 0


def cheieArhiva(flux, start_server, minute):
	"""Key of a show from the archive. stream: channel ID (without "l"); start_server: server's "start" field ("2026-11-13
	19:00:00"); minutes: how long it lasts. -> key or None."""
	m = _START_SERVER.match(str(start_server or ""))
	if _idNumeric(flux) is None or m is None:
		return None
	an, luna, zi, ora, minut = (int(x) for x in m.groups())
	if not (1 <= luna <= 12 and 1 <= zi <= 31 and 0 <= ora <= 23 and 0 <= minut <= 59):
		return None
	try:
		minute = max(1, min(int(minute), MAX_MINUTE_ARHIVA))
	except (TypeError, ValueError):
		return None
	return "a%s-%04d%02d%02d%02d%02d-%d" % (flux, an, luna, zi, ora, minut, minute)


def desparteArhiva(cheie):
	"""key a... -> (id, (year, month, day, hour, minute) as text, minutes) or None."""
	m = _CHEIE_ARHIVA.match(cheie or "")
	if m is None:
		return None
	minute = int(m.group(7))
	if not 1 <= minute <= MAX_MINUTE_ARHIVA:
		return None
	return m.group(1), m.group(2, 3, 4, 5, 6), minute


def eArhiva(cheie):
	return desparteArhiva(cheie) is not None


def _text64(v):
	"""Titles and descriptions from get_simple_data_table come in base64; some servers give them directly."""
	v = str(v or "").strip()
	if not v:
		return ""
	try:
		t = base64.b64decode(v, validate=True).decode("utf-8")
		if t and "\x00" not in t:
			v = t
	except (ValueError, TypeError, UnicodeDecodeError):
		pass
	v = "".join(c if ord(c) >= 32 and ord(c) != 127 else " " for c in v)
	return " ".join(repair_label(v).split())[:600]


def _ts(v):
	try:
		v = int(str(v or "").strip())
		return v if v > 0 else None
	except (TypeError, ValueError):
		return None


def programeDinTabel(date, flux, acum=None):
	"""Response of get_simple_data_table -> archive shows, newest first: [{"start", "end" (UTC seconds), "title",
	"description", "key", "now" (current show, from start)}]. Only those with has_archive=1, start in the past."""
	acum = time.time() if acum is None else acum
	lista = date.get("epg_listings") if isinstance(date, dict) else None
	rez = []
	for p in lista if isinstance(lista, list) else ():
		if not isinstance(p, dict) or str(p.get("has_archive") or "0").strip() != "1":
			continue
		inceput, sfarsit = _ts(p.get("start_timestamp")), _ts(p.get("stop_timestamp"))
		if inceput is None or sfarsit is None or sfarsit <= inceput or inceput >= acum:
			continue
		cheie = cheieArhiva(flux, p.get("start"), (sfarsit - inceput + 59) // 60)
		if cheie is None:
			continue
		rez.append({"inceput": inceput, "sfarsit": sfarsit, "titlu": _text64(p.get("title")), "descriere": _text64(p.get("description")),
			"cheie": cheie, "acum": sfarsit > acum})
	rez.sort(key=lambda p: -p["inceput"])
	return rez[:MAX_PROGRAME_ARHIVA]


def arhivaActiva():
	try:
		from Components.config import config
		return bool(config.usage.hds_iptv_arhiva.value)
	except (AttributeError, KeyError, ImportError):
		return True


def programeArhiva(s, cheie_canal):
	"""Archive shows of an Xtream channel (key l<id>). Ask the server: only on a thread, only when the user has opened the list.
	-> list above. Throws EroareIptv (server doesn't respond, account)."""
	if not isinstance(s, dict) or s.get("fel") != "xtream" or not cheie_canal or cheie_canal[0] != "l":
		return []
	flux = _idNumeric(cheie_canal[1:])
	if flux is None:
		return []
	date = dateXtream(dict(s, baza=s.get("baza") or _baze(s.get("server") or "")[0]), "get_simple_data_table", {"stream_id": flux})
	return programeDinTabel(date, flux)


# ------------------------------------------------------------------ Stalker

# The portal responds only to a client that presents itself as a decoder: that's what its usual protocol asks for, with the MAC address given by the provider.
_AGENT_PORTAL = "Mozilla/5.0 (QtEmbedded; U; Linux; C) AppleWebKit/533.3 (KHTML, like Gecko) MAG200 stbapp ver: 2 rev: 250 Safari/533.3"
_CAI_API = ("/portal.php", "/server/load.php", "/stalker_portal/server/load.php")


def _antetePortal(s, baza, jeton=None):
	mac = I.macCurat(s.get("mac")) or ""
	antete = {
		"User-Agent": s.get("user_agent") or _AGENT_PORTAL,
		"X-User-Agent": s.get("x_user_agent") or "Model: %s; Link: WiFi" % (s.get("stb_type") or "MAG250"),
		"Referer": s.get("referer") or baza + "/",
		"Cookie": "mac=%s; stb_lang=en; timezone=Europe/Bucharest" % quote(mac, safe=":"),
	}
	if jeton:
		antete["Authorization"] = "Bearer %s" % jeton
	return antete


def _bazePortal(portal):
	"""Portal written by the user ('.../c/', '.../stalker_portal/c/', or just the host) -> roots to try."""
	rez = []
	for baza in _baze(portal):
		for sfarsit in ("/c", "/stalker_portal/c", "/stalker_portal"):
			# Match only the path, even when the hostname itself is "c".
			if baza.partition("://")[2].endswith(sfarsit):
				baza = baza[:-len(sfarsit)]
				break
		if baza not in rez:
			rez.append(baza)
	return rez


def _cerePortal(s, api, baza, parametri, jeton=None, maxim=MAX_LISTA, termen=TERMEN_S, activa=None):
	stare = _starePortal(s)
	with stare["lacat"]:
		_verificaPornirePortal(activa)
		_verificaPauzaPortal(stare)
		date = dict(parametri, JsHttpRequest="1-xml")
		try:
			octeti = descarca("%s?%s" % (api, urlencode(date)), antete=_antetePortal(s, baza, jeton), maxim=maxim, termen=termen)
		except EroareIptv as e:
			if e.dupa:
				stare["pauza"] = (time.monotonic(), min(300, e.dupa), e.mesaj, e.cod)
			raise
	r = _json(octeti, E_NU_E_PORTAL)
	if not isinstance(r, dict) or "js" not in r:
		raise EroareIptv(E_NU_E_PORTAL)
	return r["js"]


def stalkerConecteaza(s, termen=TERMEN_S):
	"""Handshake: finds the portal's API path and requests the token, then the profile. -> (base, api, token)."""
	stare = _starePortal(s)
	with stare["lacat"]:
		if stare.pop("reia", False):
			stare["pauza"] = None
		_verificaPauzaPortal(stare)
		stare["sesiune"] = None
		stare["stream"] = True
		sesiune = _conecteazaPortal(s, termen)
		stare["sesiune"] = sesiune
		return sesiune


def _conecteazaPortal(s, termen, activa=None):
	if not I.macBun(s.get("mac") or ""):
		raise EroareIptv(E_MAC)
	eroare = None
	for baza in _bazePortal(s.get("portal") or ""):
		cai = _CAI_API
		# A saved API URL already names the script. Keep the usual fallbacks
		# relative to its base and never append another script to it.
		if baza.lower().endswith(".php") and "/" in baza.partition("://")[2]:
			cale_api = next((c for c in reversed(_CAI_API) if baza.endswith(c)), baza[baza.rfind("/"):])
			baza = baza[:-len(cale_api)]
			cai = (cale_api,) + tuple(c for c in cai if c != cale_api)
		for cale in cai:
			api = baza + cale
			try:
				js = _cerePortal(s, api, baza, {"type": "stb", "action": "handshake", "token": ""}, termen=termen, activa=activa)
				jeton = js.get("token") if isinstance(js, dict) else None
				if not jeton:
					raise EroareIptv(E_MAC)
				parametri = {"type": "stb", "action": "get_profile", "hd": "1"}
				if s.get("stb_type"):
					parametri["stb_type"] = s["stb_type"]
				profil = _cerePortal(s, api, baza, parametri, jeton, termen=termen, activa=activa)
				# kreidlerboy's fix, LinuxSat #971520: 0 and 1 can both mean an active account.
				if _profilPortalRefuzat(profil):
					raise EroareIptv(E_MAC)
				return baza, api, jeton
			except EroareIptv as e:
				_verificaPornirePortal(activa)
				if e.mesaj == E_MAC or e.cod in (401, 403, 429) or e.dupa:
					raise
				eroare = e
	raise eroare or EroareIptv(E_NU_E_PORTAL)


def _profilPortalRefuzat(profil):
	"""The number in status alone does not distinguish an account refused on all portals."""
	if not isinstance(profil, dict):
		if profil is None or profil is False:
			return True
		raise EroareIptv(E_NU_E_PORTAL)
	if str(profil.get("error") or "").strip().lower() not in ("", "0", "false"):
		return True
	for cheie in ("blocked", "is_blocked"):
		if str(profil.get(cheie, "")).strip().lower() in ("1", "true", "yes"):
			return True
	if "auth" in profil and str(profil["auth"]).strip().lower() in ("0", "false"):
		return True
	return str(profil.get("status", "")).strip().lower() in ("blocked", "disabled", "expired", "rejected", "error")


def aduceStalker(s):
	"""Portal channels. Key: c<id>; the fourth column is the channel command, requested at startup by create_link. -> (channels, info)."""
	baza, api, jeton = stalkerConecteaza(s)
	grupe = {}
	js = _cerePortal(s, api, baza, {"type": "itv", "action": "get_genres"}, jeton)
	if isinstance(js, list):
		for g in js:
			if isinstance(g, dict):
				grupe[str(g.get("id"))] = repair_label(I.numeCurat(g.get("title")))
	js = _cerePortal(s, api, baza, {"type": "itv", "action": "get_all_channels"}, jeton)
	lista = js.get("data") if isinstance(js, dict) else js
	if not isinstance(lista, list):
		raise EroareIptv(E_NU_E_PORTAL)
	canale = []
	sarite = 0
	filtru = I.Filtru(s)
	for c in lista:
		if not isinstance(c, dict):
			continue
		cid = _idNumeric(c.get("id"))
		nume = repair_label(I.numeCurat(c.get("name")))
		comanda = c.get("cmd")
		if cid is None or not nume or not isinstance(comanda, str) or not comanda or len(comanda) > I.MAX_ADRESA:
			sarite += 1
			continue
		grupa = grupe.get(str(c.get("tv_genre_id")), "")
		if not filtru.primeste(grupa, "c" + cid, len(canale) >= I.MAX_CANALE):
			continue
		logo = c.get("logo")
		meta = {}
		if isinstance(logo, str) and logo and len(logo) <= I.MAX_ADRESA:
			logo = urljoin(baza.rstrip("/") + "/", logo)
			if I.fluxBun(logo) and logo.lower().startswith(("http://", "https://")):
				meta["logo"] = logo
		canale.append(["c" + cid, nume, grupa, comanda] + ([meta] if meta else []))
	if not canale and not filtru.grupe:
		raise EroareIptv(E_FARA_CANALE)
	return canale, {"taiate": filtru.taiate, "sarite": sarite, "catalog": filtru.catalog(), "baza": baza, "fara_https": not I.fluxCriptat(baza)}


def _adresaDinComanda(text):
	"""create_link response: 'ffmpeg http://...' or just the address. -> good address or None."""
	if not isinstance(text, str):
		return None
	text = (text or "").strip()
	if " " in text:
		text = text.rsplit(" ", 1)[-1]
	return I.fluxBun(text)


_SESIUNI = {}
_LACAT_SESIUNI = threading.Lock()


def _starePortal(s):
	"""Memory only in RAM, on source; changing data forgets the token and request form."""
	date = tuple(s.get(k) or "" for k in ("portal", "mac", "user_agent", "referer", "x_user_agent", "stb_type"))
	cheie = s.get("id") or date
	with _LACAT_SESIUNI:
		stare = _SESIUNI.get(cheie)
		if stare is None or stare["date"] != date:
			stare = {"date": date, "sesiune": None, "stream": True, "pauza": None, "lacat": threading.RLock()}
			_SESIUNI[cheie] = stare
		return stare


def _verificaPauzaPortal(stare):
	pauza = stare["pauza"]
	if pauza:
		ramas = pauza[1] - int(math.floor(time.monotonic() - pauza[0]))
		if ramas > 0:
			raise EroareIptv(pauza[2], cod=pauza[3], dupa=ramas)
		stare["pauza"] = None


def reiaPortal(s):
	"""The TV/web form explicitly requests a new attempt, without the old pause."""
	if s.get("fel") == "stalker":
		stare = _starePortal(s)
		stare["pauza"] = None
		# And the request already in progress can bring a pause until the form reaches the queue.
		stare["reia"] = True


def _verificaPornirePortal(activa):
	if activa is not None and not activa():
		raise EroareIptv(E_NU_RASPUNDE)


def _streamDinComanda(comanda):
	"""Takes the stream value from the command, decoded once, before urlencode of the API request."""
	# kreidlerboy's fix, LinuxSat #971520.
	m = re.search(r"[?&]stream=([^&#\s]+)", comanda or "")
	return parse_qsl("stream=" + m.group(1))[0][1] if m else ""


def _legaturaPortal(s, api, baza, jeton, comanda, stare, buget, activa=None):
	parametri = {"type": "itv", "action": "create_link", "cmd": comanda, "series": "",
		"forced_storage": "0", "disable_ad": "0", "download": "0"}
	stream = _streamDinComanda(comanda)
	forme = (stare["stream"], not stare["stream"]) if stream else (False,)
	for separat in forme:
		if buget[0] <= 0:
			break
		buget[0] -= 1
		try:
			js = _cerePortal(s, api, baza, dict(parametri, stream=stream) if separat else parametri,
				jeton, maxim=256 * 1024, termen=TERMEN_ADRESA_S, activa=activa)
			_verificaPornirePortal(activa)
			if _adresaDinComanda(js.get("cmd") if isinstance(js, dict) else None):
				if stream:
					stare["stream"] = separat
				return js
		except EroareIptv as e:
			_verificaPornirePortal(activa)
			# Reserved only for the incompatible form; no access refusal or Retry-After is repeated here.
			if e.dupa or e.cod == 429 or (e.cod not in (400, 405, 422) and e.mesaj != E_NU_E_PORTAL):
				raise
			if buget[0] <= 0:
				raise
	raise EroareIptv(E_NU_E_PORTAL)


def stalkerAdresa(s, comanda, activa=None):
	"""Address of a channel at startup (create_link): changes every time, so it is not kept anywhere. The token is kept in memory
	and requested again once, when the portal no longer accepts it. Short term: the user waits in front of the TV."""
	stare = _starePortal(s)
	if not stare["lacat"].acquire(timeout=10):
		raise EroareIptv(E_NU_RASPUNDE)
	try:
		_verificaPornirePortal(activa)
		_verificaPauzaPortal(stare)
		# At most two create_link with the old token and one single one after renewal.
		buget = [2]
		for incercare in (1, 2):
			if stare["sesiune"] is None:
				stare["sesiune"] = _conecteazaPortal(s, TERMEN_ADRESA_S, activa=activa)
			baza, api, jeton = stare["sesiune"]
			try:
				js = _legaturaPortal(s, api, baza, jeton, comanda, stare, buget, activa=activa)
				return _adresaDinComanda(js["cmd"])
			except EroareIptv as e:
				_verificaPornirePortal(activa)
				jeton_refuzat = e.cod in (401, 403) or (not e.cod and e.mesaj == E_NU_E_PORTAL)
				if jeton_refuzat:
					stare["sesiune"] = None
				if e.dupa or not jeton_refuzat or incercare == 2:
					raise
				buget = [1]
		raise EroareIptv(E_NU_RASPUNDE)
	finally:
		stare["lacat"].release()


# ------------------------------------------------------------------ what the user wrote

def verificaDate(fel, date, sursa_id=None):
	publica = fel == "publica"
	if publica:
		tara = (date.get("tara") or "").strip().lower()
		if not re.fullmatch(r"[a-z]{2}", tara):
			return None, N_("Scrie codul țării din două litere, de exemplu ro sau dz.")
		date = dict(date, adresa="https://iptv-org.github.io/iptv/countries/%s.m3u" % tara,
			nume=date.get("nume") or "IPTV " + tara.upper())
		fel = "m3u"
	s, eroare = _verificaDate(fel, date)
	if eroare:
		return s, eroare
	# MAC editing keeps channel references and source settings.
	if fel == "stalker" and sursa_id:
		veche = I.sursa(sursa_id)
		if veche and veche.get("fel") == fel and I.identitatePortal(veche.get("portal")) == I.identitatePortal(s["portal"]):
			s["id"] = sursa_id
	if fel == "m3u":
		for v in I.citesteSurse():
			if v.get("fel") == "m3u" and I.identitatePlaylist(v.get("adresa")) == I.identitatePlaylist(s.get("adresa")):
				s["id"] = v["id"]
				break
	veche = I.sursa(s["id"]) or {}
	if publica and veche:
		return dict(veche), None
	optiuni, eroare = verificaOptiuni(date, veche)
	if eroare:
		return None, eroare
	s.update(optiuni)
	for cheie in ("user_agent", "referer", "x_user_agent", "stb_type"):
		v = date.get(cheie, veche.get(cheie, ""))
		if not isinstance(v, str) or not I.textBun(v, 2048):
			return None, E_ANTETE
		s[cheie] = v.strip()
	return s, None


def _verificaDate(fel, date):
	"""Data written by the user, verified the same on TV and web. For a source that already exists, an empty password remains the old one. ->
	(source, None) or (None, error text, to be translated upon display)."""
	nume = date.get("nume") or ""
	if not I.textBun(nume, I.MAX_NUME * 2):
		return None, E_NUME
	# ADR0512A: what the user wrote, self-corrected (Components/HdsAdresa.py): "http//host", "htp://", "host/list.m3u" without
	# scheme; what was received until now remains unchanged
	if fel == "m3u":
		adresa = I.adresaListaBuna(A.pentruCamp(date.get("adresa"), I.adresaListaBuna))
		if adresa is None:
			return None, E_ADRESA
		return I.sursaNouaM3U(adresa, nume), None
	if fel == "xtream":
		server = A.pentruCamp((date.get("server") or "").strip(), I.desparteServer)
		utilizator = (date.get("utilizator") or "").strip()
		parola = date.get("parola") or ""
		if I.desparteServer(server) is None:
			return None, E_ADRESA
		if not utilizator or not I.textBun(utilizator):
			return None, E_UTILIZATOR
		if not parola:
			veche = I.sursa(I.idSursa("xtream", server, utilizator))
			parola = (veche or {}).get("parola") or ""
		if not parola or not I.textBun(parola):
			return None, E_PAROLA
		return I.sursaNouaXtream(server, utilizator, parola, nume), None
	if fel == "stalker":
		portal = A.pentruCamp((date.get("portal") or "").strip(), I.desparteServer)
		mac = I.macCurat(date.get("mac"))
		if I.desparteServer(portal) is None:
			return None, E_ADRESA
		if mac is None:
			return None, E_FORMA_MAC
		return I.sursaNouaStalker(portal, mac, nume), None
	return None, E_ADRESA


# ------------------------------------------------------------------ a source, whatever it may be

# demo list: a package from the image feed, not stored in the image; fetched and updated from there, no shell.
CALE_DEMO = "/usr/share/enigma2/hds-lista-demo/lista.json"
PACHET_DEMO = "enigma2-plugin-extensions-hds-lista-demo"
TERMEN_OPKG_S = 180


# Demo list groups are countries (and "European Union"), written in Romanian in the package; marked here for po, so the image displays them in
# the receiver's language (countries already have translations in HdsOperatoriSatelit.NUME_TARI). A new group in the list = one row here.
GRUPE_DEMO = (N_("Uniunea Europeană"),)
TARI_DEMO = (N_("Spania"), N_("Danemarca"), N_("Islanda"), N_("Suedia"), N_("Finlanda"), N_("Letonia"), N_("Cehia"), N_("Croația"),
	N_("Bulgaria"), N_("Luxemburg"), N_("Franța"), N_("Italia"), N_("Germania"), N_("Austria"), N_("Belgia"), N_("Țările de Jos"),
	N_("Polonia"), N_("Ungaria"), N_("Grecia"), N_("Portugalia"), N_("Irlanda"), N_("România"))


def _tradus(text):
	try:
		return _(text)  # noqa: F821 (the gettext placed by enigma2 in builtins)
	except NameError:
		return text


def instaleazaDemo():
	"""opkg update and install: installs the package or updates it. An error leaves the old list, if any.
	-> None (installed or up to date), "lipsa" (opkg update succeeded, but package not in feed), or "internet" (others)."""
	from Components.HdsPachete import cu_lista
	coduri = []
	for argumente in (["opkg"] + _argumenteUpdate(), ["opkg", "install", PACHET_DEMO]):
		try:
			with open(os.devnull, "wb") as nimic:
				coduri.append(cu_lista(argumente, lambda a: subprocess.call(a, stdout=nimic, stderr=nimic, timeout=TERMEN_OPKG_S)))         # COR2412A
		except (OSError, subprocess.SubprocessError) as e:
			_jurnal("lista demo: %s" % type(e).__name__)
			coduri.append(None)
	# 0.7.9 (BLD8): packages downloaded by opkg reside in /var/cache/opkg, in RAM; deleted after installation.
	try:
		from Components import HdsCuratenie
		HdsCuratenie.golesteCacheOpkgDupa(["opkg", "install", PACHET_DEMO])
	except Exception:
		pass
	if coduri[-1] == 0:
		return None
	try:
		with open(os.devnull, "wb") as nimic:
			in_liste = bool(subprocess.check_output(["opkg", "list", PACHET_DEMO], stderr=nimic, timeout=60).strip())
	except (OSError, subprocess.SubprocessError, ValueError):
		in_liste = True
	motiv = "lipsa" if coduri[0] == 0 and not in_liste else "internet"
	_jurnal("lista demo: opkg update %s, install %s, %s" % (coduri[0], coduri[-1], motiv))
	return motiv


def _citesteFisierDemo(cale=None):
	try:
		with open(cale or CALE_DEMO, encoding="utf-8") as f:
			date = json.load(f)
		return date if isinstance(date, dict) and isinstance(date.get("grupe"), list) else None
	except (IOError, OSError, ValueError):
		return None


def citesteDemo(cale=None):
	"""Demo list from the feed package, ready to be shown and put into bouquets: {"version", "groups": [{"name" (translated), "channels":
	[{"name", "address", "page", "quote", "assignment", "headers"?}]}]}. In package: "groups" (I read all images) and "grupe_cu_antete"
	(channels that require their headers, e.g., User-Agent; only 0.7.5+), joined here by group name. -> dict or None."""
	date = _citesteFisierDemo(cale)
	if date is None:
		return None
	grupe = {}  # insertion order (Python 3.7+)
	for cheie in ("grupe", "grupe_cu_antete"):
		for g in date.get(cheie) if isinstance(date.get(cheie), list) else ():
			if not isinstance(g, dict) or not isinstance(g.get("canale"), list):
				continue
			nume = I.numeCurat(g.get("nume"))
			grupe.setdefault(nume, []).extend(c for c in g["canale"] if isinstance(c, dict))
	# an empty name is not translated: gettext would return the catalog header.
	return {"versiune": str(date.get("versiune") or ""), "grupe": [{"nume": I.numeCurat(_tradus(n)) if n else "", "canale": c}
		for n, c in grupe.items()]}


def aduceDemo(s, cale=None):
	motiv = instaleazaDemo() if cale is None else None
	date = citesteDemo(cale)
	if date is None:
		raise EroareIptv(E_DEMO_LIPSA if motiv == "lipsa" else E_DEMO)
	canale = []
	vazute = {}
	for g in date["grupe"]:
		grupa = g["nume"]
		for c in g["canale"]:
			adresa = I.fluxBun(c.get("adresa"))
			nume = I.numeCurat(c.get("nume"))
			if adresa and nume:
				rand = [I.cheieDinNume(c.get("id") or "", nume, vazute), nume, grupa, adresa]
				antete = anteteCurate(c.get("antete"))
				if antete:
					rand.append({"antete": antete})
				canale.append(rand)
	if not canale:
		raise EroareIptv(E_FARA_CANALE)
	return canale, {"taiate": 0, "sarite": 0, "fara_https": False}


def aduce(s, canale_gata=None):
	"""Source channels from server or file. -> (channels, info to put in source). Throws EroareIptv."""
	fel = s.get("fel")
	if fel == "m3u":
		canale, info = aducePlaylist(s, canale_gata) if canale_gata else aducePlaylist(s)
	elif fel == "xtream":
		canale, info = aduceXtream(s)
	elif fel == "stalker":
		canale, info = aduceStalker(s)
	elif fel == "demo":
		canale, info = aduceDemo(s)
	else:
		raise EroareIptv(E_ADRESA)
	# 0.7.7 (BQT): fields of cut texts (textTaiate) are written at each fetch, including 0, because the source updates
	# over the old one (HdsIptvSurse.actualizeazaSursa): a cut from yesterday does not remain in the card.
	info.setdefault("taiate_filme", 0)
	info.setdefault("filme", 0)
	info.setdefault("vii", len(canale) - info["filme"])
	canale = I.pastreazaIdentitatiEpg(s["id"], canale, I.citesteCanale(s["id"]))
	return canale, info


# Options belong to the source; access data does not need to be rewritten to change them.
E_OPTIUNI = N_("Alege un player din listă și Da sau Nu pentru piconuri.")


def _epgBun(epg):
	return epg.lower().startswith(("http://", "https://")) and I.adresaListaBuna(epg) is not None


def verificaOptiuni(date, veche=None):
	veche = veche or {}
	player = str(date.get("player", I.playerSursa(veche)))
	piconuri = date.get("piconuri", veche.get("piconuri") is True)
	if player not in I.PLAYERE or str(piconuri).lower() not in ("true", "false", "1", "0"):
		return None, E_OPTIUNI
	epg = date.get("epg_personal", veche.get("epg_personal", ""))
	if not isinstance(epg, str):
		return None, N_("Scrie o adresă HTTP sau HTTPS pentru ghidul XMLTV.")
	epg = A.pentruCamp(epg.strip(), _epgBun)
	if epg and not _epgBun(epg):
		return None, N_("Scrie o adresă HTTP sau HTTPS pentru ghidul XMLTV.")
	rez = {"player": player, "piconuri": str(piconuri).lower() in ("true", "1")}
	if "epg_personal" in date or "epg_personal" in veche:
		rez["epg_personal"] = epg
	return rez, None


def salveazaOptiuni(sursa_id, date):
	s = I.sursa(sursa_id)
	if not s:
		return N_("Sursa aleasă nu mai e în listă. Pagina se încarcă din nou.")
	optiuni, eroare = verificaOptiuni(date, s)
	if eroare:
		return eroare
	epg_schimbat = s.get("epg_personal", "") != optiuni.get("epg_personal", "")
	s = I.actualizeazaSursa(sursa_id, **optiuni)
	if epg_schimbat:
		from Components import HdsIptvEpg
		HdsIptvEpg.cere(s)
	from Components import HdsIptvLucru as L
	L.cere(L._REFACERE, din_nou=True)
	cerePiconuri(s)
	return None


# Single thread, independent of list fetching and the TV thread. Standard
# PNG, until the end of the list (0.8.0, PCN9: ceilings of 2048 channels / 1 MiB text / 64 MiB / 8192 files cut
# large bouquets in half); stops only when disk space would fall below pragLiber(). Valid logos are kept; on the
# next list fetch (daily or requested from menu) it continues where it left off (already written ones are skipped).
LIBER_PICONURI_OCTETI = 16 * 1024 * 1024    # on USB stick or disk
LIBER_INTERN_OCTETI = 32 * 1024 * 1024      # on internal memory: as much as requested plus the rest of the image (HdsIptvFisier.LOC_LIBER_DUPA)
REGISTRU_LA_PICONURI = 25        # the registry is written once every N new icons and at the end, not after each one.
_PICON_PROPRIU = re.compile(r"^(4097|5001|5002)_0_1_[0-9A-F]+_[0-9A-F]+_[0-9A-F]+_FFFE[0-9A-F]{4}_0_0_0[.]png$")
_picon_lacat = threading.Lock()
_picon_coada = {}
_picon_fir = None
_picon_stop = threading.Event()
_picon_iesire_legata = False


def _dosarPiconuri():
	for cale in ("/media/hdd/picon", "/media/usb/picon", "/usr/share/enigma2/picon"):
		if os.path.isdir(cale) and os.access(cale, os.W_OK):
			return cale
	return "/usr/share/enigma2/picon"


def _perechiPiconuri(s, canale):
	"""Single source: (reference, logo, headers) on the fly (generator), for all channels; only the current channel
	stays in memory, regardless of list size."""
	ascunse = frozenset(s.get("ascunse") or ())
	for c in canale:
		if _picon_stop.is_set():
			break
		if len(c) < 5 or not isinstance(c[4], dict) or I._eFilmSursei(c) or I._DESPARTIRE.match(c[1] or ""):
			continue
		if I.eAscunsa(ascunse, c[2] or I.numeSursa(s)):
			continue
		logo = c[4].get("logo")
		if not isinstance(logo, str) or len(logo) > I.MAX_ADRESA or not logo.lower().startswith(("http://", "https://")):
			continue
		ref = I.refCanal(s["id"], c[0], player=I.playerSursa(s))
		yield (ref, logo, anteteCurate(c[4].get("antete")))


def _canalePiconuri(sid):
	"""On-the-fly reading of own JSON list: one row, maximum 64 KiB buffer. An
	incomplete list or a row that is too large only stops this attempt."""
	decodor = json.JSONDecoder()
	try:
		with open(I._caleCanale(sid), encoding="utf-8") as f:
			tampon = f.read(16384).lstrip()
			if not tampon.startswith("["):
				return
			tampon = tampon[1:]
			for n in range(I.MAX_CANALE):
				while True:
					tampon = tampon.lstrip()
					if tampon.startswith("]") or _picon_stop.is_set():
						return
					try:
						canal, capat = decodor.raw_decode(tampon)
						break
					except ValueError:
						if len(tampon) >= 49152:
							return
						bucata = f.read(16384)
						if not bucata:
							return
						tampon += bucata
				if isinstance(canal, list) and len(canal) >= 4:
					yield canal
				tampon = tampon[capat:].lstrip()
				while not tampon:
					tampon = f.read(16384).lstrip()
					if not tampon:
						return
				if not tampon.startswith(","):
					return
				tampon = tampon[1:]
	except (OSError, UnicodeError):
		return


def _piconValid(cale):
	from PIL import Image
	try:
		if os.path.islink(cale):
			return False
		with Image.open(cale) as im:
			if im.format != "PNG":
				return False
			im.verify()
		return True
	except Image.DecompressionBombError:
		# We do not interpret a huge image as permission to delete it.
		return True
	except (OSError, ValueError, SyntaxError):
		return False


def _caleRegistruPiconuri(dosar):
	# One registry for each destination, only in the private IPTV folder.
	semn = hashlib.sha256(os.path.abspath(dosar).encode("utf-8")).hexdigest()[:16]
	return os.path.join(I.DOSAR, "piconuri-%s.json" % semn)


def _registruPiconuri(dosar):
	try:
		with open(_caleRegistruPiconuri(dosar), "rb") as f:
			date = f.read()
		date = json.loads(date)
		if not isinstance(date, dict):
			return {}
		return {n: v for n, v in date.items() if _PICON_PROPRIU.fullmatch(n) and
			isinstance(v, list) and len(v) == 4 and all(type(x) is int for x in v[:3]) and
			isinstance(v[3], str) and re.fullmatch(r"[0-9a-f]{64}", v[3])}
	except (OSError, ValueError, TypeError):
		return {}


def _piconAltPlayer(dosar, nume):
	"""True when the same channel logo exists under one of the other two players (4097_/5001_/5002_)."""
	tip, sep, rest = nume.partition("_")
	if not sep or tip not in ("4097", "5001", "5002"):
		return False
	return any(os.path.lexists(os.path.join(dosar, "%s_%s.png" % (alt, rest)))
		for alt in ("4097", "5001", "5002") if alt != tip)


def _poateScriePicon(cale, nota):
	if not os.path.lexists(cale):
		return True
	return bool(nota and _identitatePicon(cale) == nota and not _piconValid(cale))


def _identitatePicon(cale):
	"""Complete proof, including size and checksum; we do not adopt a modified file."""
	import stat
	try:
		st = os.lstat(cale)
		if not stat.S_ISREG(st.st_mode) or not st.st_ino or st.st_size > 256 * 1024:
			return None
		with open(cale, "rb") as f:
			citit = os.fstat(f.fileno())
			date = f.read(256 * 1024 + 1)
		if (st.st_dev, st.st_ino, st.st_size) != (citit.st_dev, citit.st_ino, len(date)):
			return None
		return [st.st_dev, st.st_ino, len(date), hashlib.sha256(date).hexdigest()]
	except OSError:
		return None


def _permitePicon(s):
	# Under the common lock, EXCLUSIVELY memory is consulted, no disk callbacks.
	with I._LACAT:
		return not _picon_stop.is_set() and I._stare_piconuri.get(s["id"]) == (
			True, I.playerSursa(s), tuple(s.get("ascunse") or ()))


def _curataTemporarePiconuri(dosar):
	import stat
	try:
		with os.scandir(dosar) as intrari:
			for intrare in intrari:
				if intrare.name.startswith(".hds-picon-"):
					try:
						st = intrare.stat(follow_symlinks=False)
						if stat.S_ISREG(st.st_mode) and st.st_mtime < time.time() - 600:
							os.unlink(intrare.path)
					except OSError:
						pass
	except OSError:
		pass


def pragLiber(dosar):
	"""How much must remain free on the folder disk after an icon or logo: LIBER_PICONURI_OCTETI on a stick or disk;
	on internal memory (same disk as /etc/enigma2) LIBER_INTERN_OCTETI plus space for a new copy of the largest
	channel list and bouquets (I._scrie writes .new next to the old one), so list refresh and updates can occur."""
	try:
		if os.stat(dosar).st_dev != os.stat(I.DIRECTOR).st_dev:
			return LIBER_PICONURI_OCTETI
	except OSError:
		return LIBER_PICONURI_OCTETI
	mare = 0
	try:
		with os.scandir(I.DOSAR) as intrari:
			for i in intrari:
				if i.name.startswith("canale-") and i.name.endswith(".json"):
					mare = max(mare, i.stat(follow_symlinks=False).st_size)
	except OSError:
		pass
	return LIBER_INTERN_OCTETI + 2 * mare


def _publicaPicon(nou, cale):
	"""Exclusive: a destination that appeared between checks remains
	untouched. Proof comes from our descriptor, never from the reopened destination."""
	with open(nou, "rb") as f:
		date = f.read(256 * 1024 + 1)
		st = os.fstat(f.fileno())
	if len(date) > 256 * 1024:
		return None
	suma = hashlib.sha256(date).hexdigest()
	try:
		os.link(nou, cale)
		return [st.st_dev, st.st_ino, len(date), suma]
	except FileExistsError:
		return None
	except OSError:
		# FAT and systems without hardlink: O_EXCL arbitrates the race, without rename.
		try:
			fd = os.open(cale, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
		except FileExistsError:
			return None
		with os.fdopen(fd, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
			st = os.fstat(f.fileno())
		return [st.st_dev, st.st_ino, len(date), suma]


def descarcaPiconuri(s, canale, dosar=None, continua=None, perechi=None):
	"""Only on worker thread. Source provides the logo, name comes from the bouquet
	reference. Small PNG/JPEG verified, converted to PNG; no address in name or log.
	Disabled option creates no folders and uses no network."""
	rez = {"scrise": 0}
	if not s or s.get("piconuri") is not True:
		return rez
	from Components import HdsIptvSigle as S
	dosar = dosar or _dosarPiconuri()
	os.makedirs(dosar, exist_ok=True)
	registru = {n: v for n, v in _registruPiconuri(dosar).items()
		if os.path.lexists(os.path.join(dosar, n))}
	nescrise = [0]

	def scrieRegistrul():
		if nescrise[0]:
			I._asiguraDosar()
			I._scrie(_caleRegistruPiconuri(dosar), json.dumps(registru, sort_keys=True).encode("utf-8"), 0o600)
			nescrise[0] = 0
	if perechi is None:
		perechi = _perechiPiconuri(s, canale)
	try:
		_descarcaPerechi(s, S, dosar, registru, perechi, continua, rez, nescrise, scrieRegistrul)
	finally:
		scrieRegistrul()
	if rez["scrise"]:
		try:
			from Tools.PiconResolver import resetPiconPath
			resetPiconPath()
		except ImportError:
			pass
	return rez


def _descarcaPerechi(s, S, dosar, registru, perechi, continua, rez, nescrise, scrieRegistrul):
	"""Download loop (descarcaPiconuri): all pairs, until request stops or disk fills."""
	from PIL import Image
	import io
	import shutil
	import tempfile
	prag = pragLiber(dosar)
	for ref, adresa, antete in perechi:
		if _picon_stop.is_set() or (continua and not continua()) or not _permitePicon(s):
			break
		nume = S.nume(ref)
		if not nume:
			continue
		cale = os.path.join(dosar, nume + ".png")
		if not _poateScriePicon(cale, registru.get(nume + ".png")):
			continue
		if not os.path.lexists(cale) and _piconAltPlayer(dosar, nume):
			# Logo already saved under another player of this source; the resolver finds it (no new download).
			continue
		nou = None
		try:
			if shutil.disk_usage(dosar).free < prag:
				break
			date = S.descarcaSigla(s, adresa, antete)
			S.verifica(date)
			with Image.open(io.BytesIO(date)) as im:
				im.load()
				im = im.convert("RGBA")
				im.thumbnail((220, 132))
				out = io.BytesIO()
				im.save(out, "PNG")
			date = out.getvalue()
			if shutil.disk_usage(dosar).free - len(date) < prag:
				break
			with tempfile.NamedTemporaryFile(dir=dosar, prefix=".hds-picon-", delete=False) as f:
				nou = f.name
				f.write(date)
				f.flush()
				os.fsync(f.fileno())
				st_propriu = os.fstat(f.fileno())
			os.chmod(nou, 0o644)
			nota = registru.get(nume + ".png")
			if not _poateScriePicon(cale, nota):
				continue
			if (continua and not continua()) or not _permitePicon(s):
				break
			# After this check, at most one additional icon may remain.
			if nota and not _piconValid(cale) and _identitatePicon(cale) == nota:
				# Only recreating an own file with all proofs unchanged. Full
				# verification is IMMEDIATELY before replace, without unlink.
				os.replace(nou, cale)
				dovada = [st_propriu.st_dev, st_propriu.st_ino, len(date), hashlib.sha256(date).hexdigest()]
			else:
				dovada = _publicaPicon(nou, cale)
			if dovada:
				registru[nume + ".png"] = dovada
				nescrise[0] += 1
				if nescrise[0] >= REGISTRU_LA_PICONURI:
					scrieRegistrul()
				rez["scrise"] += 1
		except Exception:
			# A missing or wrong logo does not prevent the next channel.
			pass
		finally:
			if nou and os.path.exists(nou):
				os.unlink(nou)


def _piconBucla():
	global _picon_fir
	try:
		os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
	except (AttributeError, OSError):
		pass
	# A single cleanup per thread run, without holding any common lock.
	I.incarcaStarePiconuri()
	_curataTemporarePiconuri(_dosarPiconuri())
	while True:
		with _picon_lacat:
			if _picon_stop.is_set() or not _picon_coada:
				if _picon_stop.is_set():
					_picon_coada.clear()
				_picon_fir = None
				return
			sid = next(iter(_picon_coada))
			_picon_coada.pop(sid)
		try:
			# Newest settings, including shutdown performed while waiting in queue.
			s = I.sursa(sid)
			if s and s.get("piconuri") is True:
				perechi = _perechiPiconuri(s, _canalePiconuri(sid))
				descarcaPiconuri(s, None, perechi=perechi)
				del perechi
		except Exception as e:
			_jurnal("piconuri: %s" % type(e).__name__)


def cerePiconuri(s, canale=None):
	"""Queue contains only identifiers. The list on disk is already saved by the caller.
	The old channels parameter is accepted but not kept in memory."""
	global _picon_fir
	if not s or s.get("piconuri") is not True:
		return
	with _picon_lacat:
		if s["id"] not in _picon_coada and len(_picon_coada) >= I.MAX_SURSE:
			_picon_coada.pop(next(iter(_picon_coada)))
		if _picon_stop.is_set():
			return
		_picon_coada[s["id"]] = None
		if _picon_fir is None:
			_picon_fir = threading.Thread(target=_piconBucla, name="HdsIptvPiconuri", daemon=True)
			_picon_fir.start()


def oprestePiconuri():
	# Signal only: no lock, no disk, no join on the output path. The
	# daemon thread checks the signal under I._LACAT before publishing.
	_picon_stop.set()


def pornestePiconuri():
	"""Linked once on the main thread, and when no sources exist yet."""
	global _picon_iesire_legata
	if _picon_iesire_legata:
		return
	import atexit
	atexit.register(oprestePiconuri)
	try:
		from twisted.internet import reactor
		reactor.addSystemEventTrigger("before", "shutdown", oprestePiconuri)
	except ImportError:
		pass
	_picon_iesire_legata = True


def _argumenteUpdate(rad="/"):
	"""OPK1 (0.8.0): ['update'], or ['-f', <conf>, 'update'] when a dead foreign source is skipped (HdsSurseOpkg)"""
	try:
		try:
			from Components import HdsSurseOpkg
		except ImportError:
			import HdsSurseOpkg
		return HdsSurseOpkg.argumente_update(rad)
	except Exception as e:
		print("[HdsSurseOpkg] %r" % (e,))
		return ["update"]
