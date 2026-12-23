# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDvbIRegistru: DVB-I list registries ("list of lists") and reading their response, so the user can choose the country
# and list without typing addresses by hand. A registry response is a ServiceListEntryPoints document: providers, each
# with their lists (name, address, target countries). Reading uses only local element names, so it works on all
# schema versions; documents with DOCTYPE/ENTITY are rejected (like the lists themselves).
from __future__ import absolute_import, unicode_literals

import xml.etree.ElementTree as ET

try:
	from urllib.request import Request, urlopen
	from urllib.parse import quote
except ImportError:  # Python 2
	from urllib2 import Request, urlopen
	from urllib import quote

REGISTRU_REFERINTA = "https://dvb-i-reference.dvb.org/client/backend/servicelist_registry.php"

# Registries that respond (verified from Romania): the global one, the German one, and one with lists from multiple countries.
REGISTRE = (
	("https://query.slrdb.org/providers", "mondial"),
	("https://csr.dvb-i-slr.de/query", "Germania"),
	("https://csr.dtv.fi/api/query", "mai multe tari"),
	("https://competition-csr.dvb-i.tv/api/query", "DVB"),
	(REGISTRU_REFERINTA, "DVB Reference"),
)
MAX_RASPUNS = 2 * 1024 * 1024


def _local(tag):
	return tag.split("}")[-1]


def _copii(el, nume):
	return [c for c in list(el) if _local(c.tag) == nume]


def _text(el):
	return (el.text or "").strip() if el is not None else ""


def _primul(el, nume):
	for c in el.iter():
		if _local(c.tag) == nume and _text(c):
			return _text(c)
	return ""


def citeste(xml_bytes):
	"""[{"provider", "list", "address", "countries": [..]}] from a registry response; [] on any error"""
	if not xml_bytes or len(xml_bytes) > MAX_RASPUNS:
		return []
	cap = xml_bytes[:4096].upper()
	if b"<!DOCTYPE" in cap or b"<!ENTITY" in cap:
		return []
	try:
		rad = ET.fromstring(xml_bytes)
	except Exception:
		return []
	liste = []
	for oferta in rad.iter():
		if _local(oferta.tag) != "ProviderOffering":
			continue
		prov = _copii(oferta, "Provider")
		furnizor = _primul(prov[0], "Name") if prov else ""
		for sl in _copii(oferta, "ServiceListOffering"):
			nume = ""
			for c in sl.iter():
				if _local(c.tag) == "ServiceListName" and _text(c):
					nume = _text(c)
					break
			adresa = ""
			# List URI has priority over other URIs (logo, program guide).
			locatii = [c for c in sl.iter() if _local(c.tag) == "ServiceListURI"]
			for locatie in locatii or [sl]:
				for c in locatie.iter():
					text = _text(c)
					if _local(c.tag) in ("URI", "ServiceListURI") and text.startswith(("http://", "https://")):
						if not any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
							adresa = quote(text, safe=":/?=&%[]+;,~!$()*@#")
							break
				if adresa:
					break
			if not adresa:
				continue
			tari = sorted(set(_text(c) for c in sl.iter() if _local(c.tag) == "TargetCountry" and _text(c)))
			liste.append({"furnizor": furnizor, "lista": nume or furnizor, "adresa": adresa, "tari": tari})
	return liste


def pentruTara(liste, tara):
	"""lists for a country (3-letter ISO code, like DEU); those without a target country remain, being for everyone"""
	tara = (tara or "").upper()
	return [l for l in liste if not l["tari"] or tara in [t.upper() for t in l["tari"]]]


def intreaba(adresa, termen=10, deschide=None):
	"""a registry's lists, [] if it doesn't respond; 'open' replaces urlopen in tests. Do not raise."""
	deschide = deschide or urlopen
	try:
		r = deschide(Request(adresa, headers={"User-Agent": "HDSatelit"}), timeout=termen)
		try:
			return citeste(r.read(MAX_RASPUNS + 1))
		finally:
			r.close()
	except Exception:
		return []


def toateTarile(liste):
	return sorted(set(t for l in liste for t in l["tari"]))


# ------------------------------------------------------------------ all registries, remembered on disk
# Registries respond with test lists (demos, trade fair lists, local network addresses) mixed with real ones. User
# chooses country; its lists that are not test ones are taken automatically, test ones remain to be checked by hand.
# All registries' response stays in PATH (JSON), so screen and web page don't query registries on thread enigma2.
CALE = "/etc/enigma2/hdsdvbi-registre.json"
VECHIME_MAX_S = 24 * 3600
CUVINTE_PROBA = ("test", "demo", "staging", "example", "uat", "messe", "ibc", "poc", "5g", "pilot", "reference",
	"localhost")


def adresaPublica(adresa):
	"""False for local network addresses (localhost, 127.x, 10.x, 172.16-31.x, 192.168.x, .local): a list from a registry
	with such an address belongs to no one on the internet"""
	try:
		gazda = adresa.split("://", 1)[1].split("/", 1)[0].split("@")[-1]
	except IndexError:
		return False
	if gazda.startswith("["):
		return False
	gazda = gazda.split(":", 1)[0].lower()
	if not gazda or gazda == "localhost" or gazda.endswith(".local") or gazda.endswith(".localhost"):
		return False
	p = gazda.split(".")
	if len(p) == 4 and all(x.isdigit() for x in p):
		a, b = int(p[0]), int(p[1])
		if a in (0, 10, 127) or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168) or (a == 169 and b == 254):
			return False
	return True


def deProba(lista):
	"""True for a test list (name, provider, or address indicates test, demo, preparation...)"""
	text = " ".join((lista.get("lista", ""), lista.get("furnizor", ""), lista.get("adresa", ""))).lower()
	return any(c in text for c in CUVINTE_PROBA)


def intreabaToate(termen=10, deschide=None, acum=None, registre=None):
	"""queries all registries (on the caller's thread). -> {"time", "registries": [{"address", "name", "lists"}], "lists":
	[...]}: "lists" without duplicates (same address from two registries once, with countries merged), without local
	network addresses, each with "registry" (registry address) and "test"; "lists" -1 for a registry that did not
	respond"""
	import time
	rez = {"ora": int(time.time() if acum is None else acum), "registre": [], "liste": []}
	dupa_adresa = {}
	for adresa, nume in (registre or REGISTRE):
		liste = intreaba(adresa, termen=termen, deschide=deschide)
		rez["registre"].append({"adresa": adresa, "nume": nume, "liste": len(liste) if liste else -1})
		for l in liste:
			if not adresaPublica(l["adresa"]):
				continue
			vechi = dupa_adresa.get(l["adresa"])
			if vechi is not None:
				vechi["tari"] = sorted(set(vechi["tari"]) | set(l["tari"]))
				continue
			nou = dict(l)
			nou["registru"] = adresa
			nou["suplimentara"] = adresa in ("https://competition-csr.dvb-i.tv/api/query", REGISTRU_REFERINTA)
			nou["proba"] = adresa == REGISTRU_REFERINTA or deProba(l)
			dupa_adresa[l["adresa"]] = nou
			rez["liste"].append(nou)
	return cuListeLocale(rez) if registre is None and deschide is None else rez


def cuListeLocale(raspuns):
	"""Replaces the withdrawn Italian entry with the verified list included in the image."""
	from Components import HdsDvbIItalia as I
	rez = dict(raspuns or {})
	liste = rez.get("liste", [])
	pozitie = next((i for i, l in enumerate(liste) if l.get("adresa") in (I.VECHIE, I.ADRESA)), len(liste))
	rez["liste"] = [l for l in liste if l.get("adresa") not in (I.VECHIE, I.ADRESA)]
	rez["liste"].insert(min(pozitie, len(rez["liste"])), I.intrare())
	return cuListePublice(rez)


def aleTarii(liste, tara):
	"""only lists that have the country among target countries (excluding those "for everyone": in registries those are tests)"""
	tara = (tara or "").upper()
	return [l for l in liste if tara and tara in [t.upper() for t in l.get("tari", [])]]


def implicite(liste, tara):
	"""country list addresses that are taken automatically: all those that are not tests"""
	return [l["adresa"] for l in aleTarii(liste, tara) if not l.get("proba")]


def tari(liste):
	"""[(code, how many lists, how many are not tests)] for each country in registries, in code order"""
	n = {}
	for l in liste:
		for t in l.get("tari", []):
			t = t.upper()
			a, b = n.get(t, (0, 0))
			n[t] = (a + 1, b + (0 if l.get("proba") else 1))
	return [(t, a, b) for t, (a, b) in sorted(n.items())]


def salveaza(raspuns, cale=None):
	"""writes registry response (via .new and rename). -> True if written"""
	import json
	import os
	cale = cale or CALE
	nou = cale + ".nou"
	try:
		with open(nou, "w", encoding="utf-8") as f:
			json.dump(raspuns, f)
		os.replace(nou, cale)
		_CITIT.update(semn=None, date=None)
		return True
	except (IOError, OSError, TypeError, ValueError):
		try:
			os.unlink(nou)
		except OSError:
			pass
		return False


_CITIT = {"semn": None, "date": None}


def incarca(cale=None):
	"""cached response ({"time": 0, "registries": [], "lists": []} if missing or corrupted); read again
	only when file changes"""
	import json
	import os
	cale = cale or CALE
	try:
		st = os.stat(cale)
		semn = (cale, st.st_mtime_ns, st.st_size, st.st_ino)
	except OSError:
		return {"ora": 0, "registre": [], "liste": []}
	if _CITIT["semn"] == semn and _CITIT["date"] is not None:
		return _CITIT["date"]
	try:
		with open(cale, encoding="utf-8") as f:
			date = json.load(f)
		if not isinstance(date, dict) or not isinstance(date.get("liste"), list):
			raise ValueError("forma")
	except (IOError, OSError, ValueError):
		return {"ora": 0, "registre": [], "liste": []}
	date.setdefault("ora", 0)
	date.setdefault("registre", [])
	_CITIT.update(semn=semn, date=date)
	return date


def deIntrebat(raspuns, acum=None):
	"""True when the remembered response is missing, is older than VECHIME_MAX_S, or has no list"""
	import time
	acum = time.time() if acum is None else acum
	return not raspuns.get("liste") or acum - raspuns.get("ora", 0) > VECHIME_MAX_S or acum < raspuns.get("ora", 0)


# Data addresses published in registries, verified on PC on 01.12.2026.
# Preserves discovery of public projects even when a registry fails to respond;
# content and logos continue to be downloaded directly from each provider.
CATALOG_PUBLIC = (
	("AUS", "Freeview Australia", "Service List Registry", "https://query.slrdb.org/lists/aus/freeview"),
	("CHN", "China Demo", "Service List Registry", "https://query.slrdb.org/lists/chn/test"),
	("DEU", "TheFamousMetzServiceList", "bmt", "https://dvb-i-testcases.bmt-technik.de/service-list"),
	("ESP", "CCMA service list", "CCMA", "https://dvbi-statics.3cat.cat/servicelist/pilot_dvbi_3cat.xml?version=1.0"),
	("IRL", "Saorview", "Saorview", "https://dvbipoc.private.saorview.ie/dvb-i/api/serviceList/saorview"),
	("NZL", "Freeview New Zealand", "Freeview New Zealand", "https://slr.switch.tv/static/servicelists/dvbi_service_list_uat.xml"),
)


def cuListePublice(raspuns):
	"""Adds public lists only once, via the same Yes/No option. An
	existing registry entry keeps its initial choice and metadata. Does not
	modify received response objects, also used by the web screen.
	"""
	rez = dict(raspuns or {})
	rez["liste"] = [dict(l) for l in rez.get("liste", [])]
	adrese = {l["adresa"] for l in rez["liste"]}
	for tara, nume, furnizor, adresa in CATALOG_PUBLIC:
		if adresa not in adrese:
			rez["liste"].append(dict(adresa=adresa, lista=nume, furnizor=furnizor,
				tari=[tara], suplimentara=True, proba=deProba(dict(lista=nume, adresa=adresa)),
				registru=(REGISTRE[0][0] if tara in ("AUS", "CHN") else
					REGISTRE[2][0] if tara == "DEU" else REGISTRE[3][0])))
			adrese.add(adresa)
	return rez
