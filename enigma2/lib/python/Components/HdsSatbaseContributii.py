# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSatbaseContributii.py: what the receiver finds (blind search and satellite scan) ends up in SatBase, the common frequency
# list for all HD Satelit receivers, and the "My contributions to SatBase" screen shows what was entered (0.7.8).
#
# CHECKBOX: config.hds_satbase.send, "Send what I find to SatBase", Not factory default: separate checkbox, for anyone, with its
# text on the same screen (blind search, on TV and on /blind web page), without an extra step. It enters the settings copy like
# any setting in config.
# WHAT LEAVES: after a finished or stopped blind search (Components/HdsCautareOarba, _after_change) and after a satellite
# channel scan (Components/HdsScanareUltima, at "finished" / "stopped"): for each position, the transponders WITH SIGNAL (frequency,
# rate, polarization; system, modulation and FEC only when the tuner provides them), satellite SDT services (DVB identifiers, type, name, provider, CAIDs), searched bands, model, image
# version, time (UTC, to the minute) and satellite name from the receiver list. Cable and terrestrial do not leave. Nothing about
# the user: the contribution identifier is a random number created here (config.hds_satbase.id), not the beta tester one. The
# country is set by the server (from the address at Cloudflare, country only); the IP address is not
# kept anywhere. NAME: only the registered beta tester (beta tester program, with their public name) who saw the name row on
# the screen (config.hds_satbase.nume_vazut) sends their tester ID; then SatBase shows their name on what they first sent or
# corrected, and if the receiver is linked to a hdsatelit.com account, the account receives 10 XP per accepted contribution.
# Otherwise the contribution is anonymous ("Sent by
# anonymous"). WHERE: POST https://stb.hdsatelit.com/api/testers/satbase (tester server; it sends it further to SatBase), gzip,
# verified certificate; disk queue (QUEUE), at most RAPOARTE_COADA, sent on a thread, at most RAPOARTE_PE_CERERE at once; what
# does not leave (no network) remains and leaves on the next attempt.
#
# Nothing from enigma2 during loading: module is tested on PC.
from __future__ import absolute_import, unicode_literals

import gzip
import json
import os
import random
import re
import threading
import time
from types import SimpleNamespace

SERVER = "https://stb.hdsatelit.com/api/testeri/satbase"
SERVER_CONTRIBUTII = "https://stb.hdsatelit.com/api/testeri/satbase-contributii"
ADRESA_SATBASE = "https://satbase.hdsatelit.com/"
CACHE_LISTA = "/var/lib/hdsatelit/satbase/satellites.xml"
COADA = "/etc/enigma2/hds-satbase-coada.json"
RAPOARTE_COADA = 40
RAPOARTE_PE_CERERE = 20
GASITE_MAXIM = 600
TIMP_CERERE_S = 30
CACHE_CONTRIBUTII_S = 600
PRAG_BANDA_C_KHZ = 5000000
MARGINE_KHZ = 3000
POLARIZARI = ("H", "V", "L", "R")
SISTEME = {0: "s", 1: "s2"}
MODULATII = {0: "auto", 1: "qpsk", 2: "8psk", 3: "qam16", 4: "16apsk", 5: "32apsk"}
FEC = {0: "auto", 1: "1/2", 2: "2/3", 3: "3/4", 4: "5/6", 5: "7/8", 6: "8/9", 7: "3/5", 8: "4/5", 9: "9/10", 10: "6/7"}


def N_(text):
	return text


def _t(text):
	try:
		return _(text)  # noqa: F821 - gettext-ul enigma2, pus in builtins
	except NameError:
		return text


# ------------------------------------------------------------------ texts (TV and web)
TEXT_BIFA = N_("Trimit ce găsesc la SatBase")
TEXT_EXPLICATIE = N_("Ajuți lista comună de frecvențe pentru toți. Pleacă numai frecvențele găsite și țara, fără date despre tine.")
TEXT_NUME = N_("Dacă ești beta tester și ți-ai dat numele, el apare pe SatBase la ce trimiți primul sau corectezi; altfel "
	"contribuția e anonimă.")
TEXT_CONTRIBUTII = N_("Contribuțiile mele la SatBase")
TEXT_NAVIGATOR = N_("SatBase în navigator")
TEXT_NIMIC = N_("Încă n-ai contribuit cu nimic la SatBase. Pune pe Da rândul '%s' și caută: ce găsești ajută pe toți.")
TEXT_FARA_TESTER = N_("Ca să-ți apară numele, înscrie-te ca beta tester: Meniu > Setări > Beta tester.")
TEXT_FARA_CONT = N_("Dacă îți legi receptorul de un cont pe hdsatelit.com, primești 10 XP pentru fiecare contribuție "
	"acceptată.")
TEXT_SE_INCARCA = N_("Se încarcă...")
TEXT_FARA_RETEA = N_("SatBase nu răspunde acum. Încearcă mai târziu.")


# ------------------------------------------------------------------ settings
def initConfig(config=None):
	"""config.hds_satbase, created on first use."""
	if config is None:
		from Components.config import config
	from Components.config import ConfigSubsection, ConfigYesNo, ConfigText
	if "hds_satbase" in config.content.items:
		s = config.hds_satbase
	else:
		s = ConfigSubsection()
		s.trimite = ConfigYesNo(default=False)
		s.id = ConfigText(default="", fixed_size=False)
		s.nume_vazut = ConfigYesNo(default=False)
		config.hds_satbase = s
	if not hasattr(s, "actualizeaza_lista"):
		from Components.config import ConfigSelection
		s.actualizeaza_lista = ConfigYesNo(default=False)
		s.perioada_lista = ConfigSelection(default="saptamanal", choices=[
			("zilnic", _t("Zilnic")), ("saptamanal", _t("Săptămânal"))])
	return s


def _s(s=None):
	return s if s is not None else initConfig()


def trimite_pornit(s=None):
	return bool(_s(s).trimite.value) and (s is None or not hasattr(s, "generatie") or
		s.generatie == _STARE.get("generatie", 0))


def pune_trimite(da, s=None):
	s = _s(s)
	_STARE["generatie"] = _STARE.get("generatie", 0) + 1
	s.trimite.value = bool(da)
	s.trimite.save()
	if da:
		nume_vazut(s)
	_salveaza()


def _salveaza():
	try:
		from Components.config import configfile
		configfile.save()
	except Exception as e:
		print("[HdsSatbaseContributii] salvarea setarilor: %s" % e)


def id_valid(text):
	return bool(re.match(r"^[0-9a-f]{32}$", text or ""))


def id_contributii(s=None):
	"""Random contribution identifier (32 hex digits), made and saved at first need."""
	s = _s(s)
	if not id_valid(s.id.value):
		s.id.value = "%032x" % random.SystemRandom().getrandbits(128)
		s.id.save()
		_salveaza()
	return s.id.value


def nume_vazut(s=None):
	"""User saw name row (blind search screen, web page): from now on tester ID can leave."""
	s = _s(s)
	if not s.nume_vazut.value:
		s.nume_vazut.value = True
		s.nume_vazut.save()
		_salveaza()


def tester_id(s=None, beta=None):
	"""Beta tester ID, only if user is registered and saw name row; otherwise None (anonymous)."""
	if s is not None and hasattr(s, "tester_capturat"):
		return s.tester_capturat
	if not _s(s).nume_vazut.value:
		return None
	try:
		if beta is None:
			from Components import HdsBetaTester as beta
		b = beta.initConfig()
		if beta.inscris(b) and beta.idValid(b.id.value):
			return b.id.value
	except Exception as e:
		print("[HdsSatbaseContributii] beta tester: %s" % e)
	return None


def model_si_versiune():
	try:
		from Components import HdsBetaTester as beta
		model, _paza = beta.modelSiPaza()
		return _text_scurt(model), _text_scurt(beta.versiuneImagine())
	except Exception:
		return None, None


def _text_scurt(text):
	"""Like TEXT_SCURT from SatBase: letters, digits, spaces and . _ + / ( ) -, at most 40; otherwise None."""
	text = (text or "").strip()[:40]
	return text if re.match(r"^[A-Za-z0-9][A-Za-z0-9 ._+/()-]{0,39}$", text) else None


def _nume_satelit(text):
	text = (text or "").strip()[:60]
	return text if re.match(r"^[A-Za-z0-9][A-Za-z0-9 ._+/()&',-]{0,59}$", text) else None


def ora_utc(secunde=None):
	return time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(time.time() if secunde is None else secunde))


def banda(f_khz):
	return "c" if int(f_khz) < PRAG_BANDA_C_KHZ else "ku"


# ------------------------------------------------------------------ reports
def _gasit(f_khz, sr_sym, pol, sistem=None, modulatie=None, fec=None, calitate=None):
	g = {"f": int(f_khz), "sr": int(sr_sym), "pol": pol, "sys": SISTEME.get(sistem), "mod": MODULATII.get(modulatie),
		"fec": FEC.get(fec), "calitate": None}
	if calitate is not None:
		g["calitate"] = max(0, min(100, int(calitate)))
	# system, modulation and FEC leave only together (SatBase takes them only all three)
	if g["sys"] is None or g["mod"] is None or g["fec"] is None:
		g["sys"] = g["mod"] = g["fec"] = None
	return g


def _benzi_din(gasite):
	"""What was searched at regular scan: on each polarization, from lowest to highest frequency attempted."""
	pe_pol = {}
	for g in gasite:
		a, b = pe_pol.get(g["pol"], (g["f"], g["f"]))
		pe_pol[g["pol"]] = (min(a, g["f"]), max(b, g["f"]))
	return [{"pol": p, "de_la": max(2500000, a - MARGINE_KHZ), "pana_la": b + MARGINE_KHZ}
		for p, (a, b) in sorted(pe_pol.items())]


def raport_din_cautare(c, model=None, versiune=None, acum=None):
	"""Report of a finished (DONE) or stopped (STOPPED) blind search with found transponders; None otherwise."""
	from Components import HdsCautareOarba as O
	if c.faza not in (O.GATA, O.OPRIT) or not c.gasite or c.orbpos is None:
		return None
	lo = c.benzi[0]["lo"] if c.benzi else 9750000
	gasite = []
	for tp in c.gasite[:GASITE_MAXIM]:
		gasite.append(_gasit(tp["frequency"], tp["symbol_rate"], POLARIZARI[int(tp["polarisation"]) % 4], tp.get("system"),
			tp.get("modulation"), tp.get("fec"), tp.get("calitate")))
	cautat = []
	for b in c.benzi:
		for p in c.polarizari:
			cautat.append({"pol": p, "de_la": int(b["real_start"]), "pana_la": int(b["real_stop"])})
	durata = int(max(0, (c.t_sfarsit or 0) - (c.t_inceput or 0)))
	return {"pozitie": int(c.orbpos), "banda": "c" if O.e_banda_c(lo) else "ku", "potrivite": None, "cautat": cautat[:16],
		"trepte": int(c.trepte or 1), "stare": "gata" if c.faza == O.GATA else "oprita", "durata_s": min(durata, 86400),
		"model": model, "versiune": versiune, "tuner": None, "cand": ora_utc(acum), "gasite": gasite,
		"satelit": _nume_satelit(c.nume_satelit), "fel": "oarba"}


def rapoarte_din_scanare(corp, model=None, versiune=None, acum=None, nume_sateliti=None):
	"""Reports of a channel scan (Components/HdsScanareUltima, body): one satellite position and one band = one report,
	only transponders with signal. No unfound: regular scan attempts receiver list, does not search band."""
	if not corp or corp.get("stare") not in ("terminata", "oprita"):
		return []
	pe = {}
	mux = {}
	for t in corp.get("transpondere") or []:
		if not t.get("semnal") or t.get("poz") is None or t.get("pol") not in POLARIZARI or not t.get("sr"):
			continue
		f = int(t.get("f_khz") or 0)
		if f < 2500000 or f > 22000000:
			continue
		g = _gasit(f, int(t["sr"]) * 1000, t["pol"])
		pe.setdefault((int(t["poz"]), banda(f)), [])
		if not any(x["f"] == g["f"] and x["pol"] == g["pol"] for x in pe[(int(t["poz"]), banda(f))]):
			pe[(int(t["poz"]), banda(f))].append(g)
			if t.get("tp"):
				mux[t["tp"]] = (g, t.get("sistem_sat"))
	# Only SDT rows from the same locked satellite mux. Never send local lists or favourites.
	for service in corp.get("servicii") or []:
		key = service.get("cheie", "")
		entry = mux.get(key.partition(":")[2])
		if entry:
			g, system = entry
			g["sistem_sat"] = system
			g.setdefault("sdt", []).append([key, service.get("tip"), service.get("nume"),
				service.get("furnizor"), service.get("caid") or []])
	rez = []
	for (poz, b), gasite in sorted(pe.items()):
		gasite = sorted(gasite, key=lambda g: (g["f"], g["pol"]))[:GASITE_MAXIM]
		rez.append({"pozitie": poz, "banda": b, "potrivite": None, "cautat": _benzi_din(gasite), "trepte": 1, "stare": "oprita",
			"durata_s": None, "model": model, "versiune": versiune, "tuner": None, "cand": ora_utc(acum), "gasite": gasite,
			"satelit": _nume_satelit((nume_sateliti or {}).get(poz)), "fel": "scanare"})
		if any("sdt" in g for g in gasite):
			rez[-1]["completa"] = corp["stare"] == "terminata" and not corp.get("eroare") and not corp.get("doar_libere")
	return rez


# ------------------------------------------------------------------ queue and sending
_LACAT = threading.Lock()
_STARE = {"fir": None, "ultima": None, "contributii": None, "contributii_la": 0, "contributii_fir": None}


def citeste_coada(cale=COADA):
	try:
		with open(cale, "rb") as f:
			o = json.loads(f.read().decode("utf-8"))
		return o if isinstance(o, list) else []
	except (IOError, OSError, ValueError):
		return []


def scrie_coada(lista, cale=COADA):
	nou = cale + ".nou"
	try:
		with open(nou, "wb") as f:
			f.write(json.dumps(lista, separators=(",", ":")).encode("utf-8"))
		os.replace(nou, cale)
		return True
	except (IOError, OSError) as e:
		print("[HdsSatbaseContributii] coada: %s" % e)
		return False


def pune_in_coada(rapoarte, s=None, cale=COADA):
	"""Reports enter the queue only with the checkbox enabled; the queue keeps the newest RAPOARTE_COADA."""
	if not rapoarte or not trimite_pornit(s):
		return 0
	with _LACAT:
		coada = (citeste_coada(cale) + list(rapoarte))[-RAPOARTE_COADA:]
		if not scrie_coada(coada, cale):
			return 0
	return len(rapoarte)


def _posteaza(url, corp, timp=TIMP_CERERE_S):
	"""Compressed JSON POST; certificate is verified (default context). -> (HTTP code, response dictionary)."""
	from urllib.request import Request, urlopen
	from urllib.error import HTTPError
	gz = gzip.compress(json.dumps(corp, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
	cerere = Request(url, data=gz, method="POST", headers={"Content-Type": "application/json", "Content-Encoding": "gzip",
		"User-Agent": "hdsatelit-receptor/1", "Accept": "application/json"})
	try:
		r = urlopen(cerere, timeout=timp)
		try:
			cod, octeti = r.getcode(), r.read(1024 * 1024)
		finally:
			r.close()
	except HTTPError as e:
		cod, octeti = e.code, b""
	try:
		o = json.loads(octeti.decode("utf-8"))
	except (ValueError, UnicodeDecodeError):
		o = {}
	return cod, o if isinstance(o, dict) else {}


def trimite_acum(s=None, cale=COADA, posteaza=None):
	"""Send queue (at most RAPOARTE_PE_CERERE per request). What the server received (200) and what it refused (400, 413) leaves the
	queue; without network or 5xx/429/503 it remains. Returns how many left."""
	posteaza = posteaza or _posteaza
	plecate = 0
	for _lot in range(RAPOARTE_COADA):
		with _LACAT:
			coada = citeste_coada(cale)
		if not coada or not trimite_pornit(s):
			return plecate
		lot = coada[:RAPOARTE_PE_CERERE]
		# Keep large multi-position scans below the receiver API request limit.
		if any("completa" in r for r in lot):
			lot = lot[:1]
		corp = {"v": 1, "contributie": id_contributii(s), "rapoarte": lot}
		tester = tester_id(s)
		if tester:
			corp["tester"] = tester
		try:
			cod, _r = posteaza(SERVER, corp)
		except Exception as e:
			print("[HdsSatbaseContributii] trimiterea: %s" % e)
			return plecate
		if cod not in (200, 400, 413) or (cod == 200 and _r.get("ok") is not True):
			return plecate
		with _LACAT:
			rest = citeste_coada(cale)
			for raport in lot:
				if raport in rest:
					rest.remove(raport)
			if not scrie_coada(rest, cale):
				return plecate
		if cod != 200:
			print("[HdsSatbaseContributii] lot refuzat HTTP %d: %d rapoarte" % (cod, len(lot)))
		if cod == 200:
			plecate += len(lot)
			_STARE["contributii_la"] = 0          # "My contributions" screen refreshes.
		if not rest:
			return plecate
	return plecate


def instantaneu(s=None):
	s = _s(s)
	return SimpleNamespace(trimite=SimpleNamespace(value=trimite_pornit(s)),
		id=SimpleNamespace(value=id_contributii(s)), tester_capturat=tester_id(s),
		generatie=_STARE.get("generatie", 0))


def trimite_pe_fir(s=None):
	"""Sending on a thread, so the interface does not wait for the network; one thread at a time."""
	f = _STARE.get("fir")
	if f is not None and f.is_alive():
		return
	if not trimite_pornit(s):
		return
	s = instantaneu(s)
	t = threading.Thread(target=lambda: trimite_acum(s), name="hds-satbase")
	t.daemon = True
	_STARE["fir"] = t
	t.start()


# ------------------------------------------------------------------ links from the image
def dupa_cautarea_oarba(c):
	"""Called at the end of a blind scan (HdsCautareOarba._dupa_schimbare). Does not raise exceptions."""
	try:
		if not trimite_pornit():
			return
		model, versiune = model_si_versiune()
		r = raport_din_cautare(c, model, versiune)
		if r and pune_in_coada([r]):
			trimite_pe_fir()
	except Exception as e:
		print("[HdsSatbaseContributii] dupa cautarea oarba: %s" % e)


def nume_sateliti():
	"""{position: name from receiver list} (NimManager), {} when not possible."""
	try:
		from Components.NimManager import nimmanager
		return dict((int(p), n) for p, n, _f in nimmanager.satList)
	except Exception:
		return {}


def dupa_scanare(corp, s=None):
	"""Called when a channel scan has finished (Components/ServiceScan, "finished" / "stopped"). The checkbox is on the blind scan
	screen (and in /blind, in "My contributions"), not on the scan screens: from the regular scan it leaves only after the user has seen
	the checkbox and the row about the name (nume_vazut) there. Does not raise exceptions."""
	try:
		if not trimite_pornit(s) or not _s(s).nume_vazut.value:
			return
		model, versiune = model_si_versiune()
		r = rapoarte_din_scanare(corp, model, versiune, nume_sateliti=nume_sateliti())
		if r and pune_in_coada(r, s):
			trimite_pe_fir(s)
	except Exception as e:
		print("[HdsSatbaseContributii] dupa scanare: %s" % e)


# ------------------------------------------------------------------ "My contributions"
def cere_contributii(s=None, posteaza=None):
	"""Contributions of this receiver (tester server -> SatBase). -> response dictionary or None (no network)."""
	posteaza = posteaza or _posteaza
	corp = {"contributie": id_contributii(s)}
	tester = tester_id(s)
	if tester:
		corp["tester"] = tester
	try:
		cod, r = posteaza(SERVER_CONTRIBUTII, corp)
	except Exception as e:
		print("[HdsSatbaseContributii] contributiile: %s" % e)
		return None
	return r if cod == 200 and r.get("ok") is True else None


def contributii(s=None, posteaza=None, acum=None):
	"""Last known contributions (from cache); if they are older than CACHE_CONTRIBUTII_S, it requests them again on a thread.
	-> (dictionary or None, se_incarca)."""
	s = _s(s)
	if not trimite_pornit(s) and not id_valid(s.id.value):
		return {"ok": True, "tester": False, "cont": False, "trimise_aici": 0, "satbase": None}, False
	acum = time.time() if acum is None else acum
	vechi = acum - _STARE["contributii_la"] >= CACHE_CONTRIBUTII_S
	f = _STARE.get("contributii_fir")
	if vechi and (f is None or not f.is_alive()):
		s = instantaneu(s)
		def lucru():
			r = cere_contributii(s, posteaza)
			_STARE["contributii"] = r
			_STARE["contributii_la"] = time.time()
		t = threading.Thread(target=lucru, name="hds-satbase-contributii")
		t.daemon = True
		_STARE["contributii_fir"] = t
		t.start()
		return _STARE["contributii"], True
	return _STARE["contributii"], bool(f is not None and f.is_alive())


def randuri_contributii(d, s=None, in_coada=None):
	"""Text for the "My contributions to SatBase" screen (TV and web): list of rows."""
	rez = []
	in_coada = len(citeste_coada()) if in_coada is None else in_coada
	sb = (d or {}).get("satbase") or {}
	# What the tester server received (and when SatBase does not respond) or what entered SatBase, plus what is pending on the receiver.
	trimise = max(int(sb.get("rapoarte") or 0), int((d or {}).get("trimise_aici") or 0))
	if not trimise:
		rez.append(_t(TEXT_NIMIC) % _t(TEXT_BIFA))
	else:
		rez.append(_t("Rapoarte trimise: %d") % trimise)
		rez.append(_t("Transpondere noi aduse de tine: %d (acceptate: %d)") % (int(sb.get("transpondere_noi") or 0),
			int(sb.get("confirmate") or 0)))
		if sb.get("transpondere_corectate"):
			rez.append(_t("Transpondere corectate: %d") % int(sb["transpondere_corectate"]))
		if (d or {}).get("cont"):
			rez.append(_t("XP câștigat pe SatBase: %d") % int(sb.get("xp") or 0))
		for x in (sb.get("sateliti") or [])[:8]:
			rez.append(_t("%s: %d găsite, %d noi, ultima %s") % (x.get("nume") or "", int(x.get("gasite") or 0),
				int(x.get("noi") or 0), x.get("ultima") or ""))
	if in_coada:
		rez.append(_t("Rapoarte în așteptare pe receptor: %d") % in_coada)
	if not trimite_pornit(s):
		rez.append(_t("%s: Nu") % _t(TEXT_BIFA))
	if d is not None and not d.get("tester"):
		rez.append(_t(TEXT_FARA_TESTER))
	elif d is not None and not d.get("cont"):
		rez.append(_t(TEXT_FARA_CONT))
	return rez


# ------------------------------------------------------------------ satellite list source (About, updates)
# image list first (the copy put by tuxbox-common, which no channel list touches), then the used list
LISTE = (CACHE_LISTA, "/usr/share/tuxbox/satbase.xml", "/usr/share/hdsatelit/satellites-imagine.xml", "/etc/tuxbox/satellites.xml")
TEXT_LISTA = N_("Lista de sateliți")
TITLU_ACTUALIZARE = N_("Lista de sateliți (SatBase)")
_CAP = re.compile(r"^\t(?:Lista de sateliți|Sursa): SatBase \(satbase\.hdsatelit\.com\).*?versiunea (\d{4})\.(\d{2})\.(\d{2})\.\d{4}")


def versiune_satbase(version):
	"""A complete dated package marker, not an arbitrary '+sb' substring."""
	match = re.search(r"\+sb(\d{12})(?=$|[-+.~])", version or "")
	if not match:
		return None
	try:
		import datetime
		return datetime.datetime.strptime(match[1], "%Y%m%d%H%M").strftime("%Y-%m-%d")
	except ValueError:
		return None


def data_listei_satbase(cale):
	"""SatBase list date (YYYY-MM-DD) from the file header (line 3), or None when the file is not a SatBase list."""
	try:
		with open(cale, "rb") as f:
			cap = f.read(1024).decode("utf-8", "replace").splitlines()
	except (IOError, OSError):
		return None
	m = _CAP.match(cap[2]) if len(cap) > 2 and cap[1] == "<!--" else None
	return "%s-%s-%s" % m.groups() if m else None


def sursa_listei(liste=LISTE):
	"""Text "SatBase (satbase.hdsatelit.com), YYYY-MM-DD" when the image satellite list is a SatBase list; None otherwise
	(then About shows the previous source: SatBase is written only when true)."""
	for cale in liste:
		if os.path.exists(cale):
			data = data_listei_satbase(cale)
			if data:
				return "SatBase (satbase.hdsatelit.com), %s" % data
			return None
	return None


def deschide_navigator(session):
	"""SatBase in the receiver browser (SatBase application from HdsAplicatii); without browser: None and the user gets the QR code with the
	address (Screens/HdsSatbaseContributii). -> None if it started, otherwise the text for the user."""
	try:
		from Components import HdsAplicatii as A
		a = next((x for x in A.toate() if x.get("id") == "satbase"), None)
		if a is None:
			return _t(TEXT_FARA_RETEA)
		if A.stareMagazin(a) != A.INSTALAT:
			return "qr"             # No browser on the receiver (e.g., MIPS): address as QR code, for phone.
		return A.porneste(session, a)
	except Exception as e:
		print("[HdsSatbaseContributii] navigatorul: %s" % e)
		return "qr"


def porneste():
	"""Resumes persistent queue every five minutes, without network access on the interface thread."""
	if _STARE.get("ceas") is not None:
		return
	from enigma import eTimer
	ceas = eTimer()
	def tic():
		if _STARE.get("ceas") is not ceas:
			return
		try:
			_actualizator_lista().proceseaza()
			acum = time.monotonic()
			if acum < _STARE.get("reluare_la", 0):
				return
			_STARE["reluare_la"] = acum + 300
			actualizeaza_lista()
			if trimite_pornit():
				trimite_pe_fir()
		except Exception as error:
			print("[HdsSatbaseContributii] reluare: %s" % error)
	ceas.callback.append(tic)
	_STARE["ceas"] = ceas
	_actualizator_lista().pornit = True
	_STARE["reluare_la"] = time.monotonic() + 15
	ceas.start(1000, False)


def opreste():
	if _LISTA is not None:
		_LISTA.opreste()
	ceas = _STARE.pop("ceas", None)
	if ceas is not None:
		ceas.stop()


# ------------------------------------------------------------------ public list, independent of contributions
LISTA_PUBLICA = ADRESA_SATBASE + "satellites.xml"
MAX_LISTA = 8 * 1024 * 1024
TERMEN_LISTA = 30
PERIOADE_LISTA = {"zilnic": 86400, "saptamanal": 604800}
TEXT_LISTA = N_("Actualizez automat lista sateliților de pe SatBase")
TEXT_PERIOADA = N_("Perioada actualizării listei")
TEXT_ACTUALIZEAZA = N_("Actualizează lista sateliților de pe SatBase")
TEXT_LISTA_EXPLICATIE = N_("Descarci lista publică fără să trimiți date. Se adaugă numai noutățile, cu copie înainte; alegerile și ștergerile tale rămân.")
_LISTA = None


def valideaza_lista(octeti):
	"""Strict UTF-8 XML without DTD/entities; same data limits as the editor."""
	import xml.etree.ElementTree as ET
	from Components import HdsEditorSateliti as S
	if not octeti or len(octeti) > MAX_LISTA:
		raise ValueError("marime lista")
	text = octeti.decode("utf-8-sig")
	if "Suma listei" in text[:4096]:
		import hashlib
		stamp = re.search(r"Suma listei[^\r\n]*: ([0-9a-f]{64})", text[:4096])
		parts = octeti.split(b"\n-->\n", 1)
		if stamp is None or len(parts) != 2 or hashlib.sha256(parts[1]).hexdigest() != stamp.group(1):
			raise ValueError("sigiliu lista")
	if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", text, re.I) or "\x00" in text:
		raise ValueError("declaratie XML interzisa")
	# Rejects depth/nodes during parsing, before building a large tree.
	import io
	depth = nodes = 0
	for event, node in ET.iterparse(io.StringIO(text), events=("start", "end")):
		if event == "start":
			depth += 1
			nodes += 1
			if depth > 3 or nodes > 101001:
				raise ValueError("complexitate XML")
		else:
			depth -= 1
			if depth == 0:
				root = node
	if root.tag != "satellites" or not 1 <= len(root) <= 1000:
		raise ValueError("model lista")
	positions = set()
	count = 0
	for sat in root:
		if sat.tag != "sat" or set(sat.attrib) - {"name", "position", "flags"}:
			raise ValueError("satelit")
		if not re.match(r"^-?[0-9]+$", sat.attrib["position"]) or not -1800 <= int(sat.attrib["position"]) < 3600:
			raise ValueError("pozitie numerica")
		p = int(sat.attrib["position"]) % 3600
		if p in positions:
			raise ValueError("pozitie repetata")
		positions.add(p)
		S.Sateliti._verifica_nume(sat.attrib["name"])
		if not re.match(r"^[0-9]+$", sat.get("flags", "1")):
			raise ValueError("flags numerice")
		S.Sateliti._verifica_flags(sat.get("flags", "1"))
		for tp in sat:
			count += 1
			if tp.tag != "transponder" or len(tp) or count > 100000:
				raise ValueError("transponder")
			if any(k not in tp.attrib for k in S.OBLIGATORII):
				raise ValueError("transponder incomplet")
			for k, v in tp.attrib.items():
				if k in S.OBLIGATORII or k in S.INTERVALE or k == "system":
					if not re.match(r"^-?[0-9]+$", v):
						raise ValueError("parametru numeric")
				S.Sateliti._valoare_tp(k, v)
	if not count:
		raise ValueError("lista fara transpondere")
	model = S.Sateliti(octeti)
	if len(model.lista) != len(positions) or sum(len(s.transpondere) for s in model.lista) != count or \
		any(tp._identitate() is None for s in model.lista for tp in s.transpondere):
		raise ValueError("model incomplet")
	return model


def descarca_lista(url=None):
	"""Public GET, verified TLS, no redirect, bounded body and timeout. The
	caller bounds even the DNS with the task timeout on a separate thread.
	"""
	from urllib.request import build_opener, HTTPRedirectHandler, Request
	class FaraRedirect(HTTPRedirectHandler):
		def redirect_request(self, *args, **kwargs):
			return None
	start = time.monotonic()
	with build_opener(FaraRedirect()).open(Request(url or LISTA_PUBLICA, headers={
		"User-Agent": "hdsatelit-receptor/1", "Accept": "application/xml", "Accept-Encoding": "identity"}),
		timeout=TERMEN_LISTA) as response:
		if response.getcode() != 200 or response.headers.get("Content-Encoding", "identity") != "identity":
			raise ValueError("raspuns lista")
		length = response.headers.get("Content-Length")
		length = int(length) if length is not None else None
		if length is not None and not 0 < length <= MAX_LISTA:
			raise ValueError("marime anuntata")
		chunks, size = [], 0
		while True:
			if time.monotonic() - start >= TERMEN_LISTA:
				raise TimeoutError("termen lista")
			part = response.read(min(65536, MAX_LISTA + 1 - size))
			if not part:
				break
			size += len(part)
			if size > MAX_LISTA:
				raise ValueError("lista prea mare")
			chunks.append(part)
		if length is not None and length != size:
			raise ValueError("corp trunchiat")
		return b"".join(chunks)


class ActualizatorLista(object):
	"""A single worker and a single request even after timeout/stop/restart. The GUI
	reads only the state from memory; disk, parsing, and merging are on the thread.
	"""
	def __init__(self, cache=CACHE_LISTA, descarca=None, uneste=None):
		import queue
		self.cache = cache
		self.descarca = descarca or descarca_lista
		self.uneste = uneste
		self.pornit = True
		self.generatie = 0
		self.fir = self.retea = None
		self.urmatoarea = 0
		self.esecuri = 0
		self.lacat = threading.Lock()
		self.publicari = queue.Queue()
		self.reincarcat = None
		self.stare = {"in_curs": False, "mesaj": _t("Lista publică nu a fost verificată încă.")}

	def opreste(self):
		self.pornit = False
		self.generatie += 1
		self.stare = {"in_curs": False, "mesaj": _t("Actualizarea listei a fost oprită.")}

	def pas(self, activ, perioada, fortat=False):
		with self.lacat:
			if not self.pornit or (not activ and not fortat) or (self.fir and self.fir.is_alive()):
				return False
			if self.retea and self.retea.is_alive():
				return False
			if not fortat and time.monotonic() < self.urmatoarea:
				return False
			g = self.generatie
			self.stare = {"in_curs": True, "mesaj": _t("Se verifică lista publică SatBase...")}
			self.fir = threading.Thread(target=self._lucru, args=(g, perioada, fortat), name="hds-satbase-lista")
			self.fir.daemon = True
			self.fir.start()
			return True

	def _viu(self, generatie):
		return self.pornit and generatie == self.generatie

	def proceseaza(self):
		"""GUI only: short publication, no Python parsing, transfer, or copies."""
		import queue
		try:
			publish = self.publicari.get_nowait()
		except queue.Empty:
			return
		publish()

	def _publica(self, model, cale, g):
		"""Prepares on thread; compares and replaces on GUI, serial with the editor."""
		import stat
		import tempfile
		from Components import HdsEditorSateliti as S
		def semn():
			s = os.stat(cale)
			return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
		original = model._original
		before = semn()
		with open(cale, "rb") as stream:
			if stream.read() != original:
				raise RuntimeError("lista schimbata")
		fd, temporary = tempfile.mkstemp(prefix=".hds-satbase-", dir=os.path.dirname(os.path.abspath(cale)))
		os.close(fd)
		os.unlink(temporary)
		try:
			# Editor API validates/rereads and performs fsync on the prepared file.
			try:
				S.scrie(model, temporary)
			finally:
				model.cale, model._original = cale, original
			os.chmod(temporary, stat.S_IMODE(os.stat(cale).st_mode))
			backup = S._fa_copie(cale, S.dosar_copii(cale))
			if semn() != before:
				raise RuntimeError("lista schimbata in timpul copiei")
			done, result = threading.Event(), {}
			def publish():
				try:
					if not self._viu(g) or result.get("expirat"):
						raise RuntimeError("actualizare oprita")
					import sys
					editor = sys.modules.get("Components.HdsEditorCanale")
					if editor is not None and editor.sesiune() is not None:
						self.stare = {"in_curs": True, "mesaj": _t("Lista este pregătită. Se aplică după închiderea editorului de canale.")}
						self.publicari.put(publish)
						return
					if semn() != before:
						raise RuntimeError("lista schimbata inaintea publicarii")
					# No TV/web editor can intervene between these two calls on the GUI.
					os.replace(temporary, cale)
					self.reincarcat = S.reincarca()
					result["ok"] = True
				except Exception as error:
					result["eroare"] = error
				finally:
					if "ok" in result or "eroare" in result:
						done.set()
			self.publicari.put(publish)
			deadline = time.monotonic() + 30
			while not done.wait(.05):
				if not self._viu(g) or time.monotonic() >= deadline:
					result["expirat"] = True
					raise RuntimeError("publicare amanata")
			if "eroare" in result:
				raise result["eroare"]
			S._fsync_dosar(os.path.dirname(os.path.abspath(cale)))
			return backup
		finally:
			try:
				os.unlink(temporary)
			except OSError:
				pass

	def _scrie(self, cale, date, generatie):
		from Components import HdsEditorSateliti as S
		if not self._viu(generatie):
			raise RuntimeError("actualizare oprita")
		os.makedirs(os.path.dirname(os.path.abspath(cale)), exist_ok=True)
		S._scrie_sigur(cale, date)

	def _lucru(self, g, perioada, fortat):
		import hashlib
		period = PERIOADE_LISTA.get(perioada, 604800)
		meta_cale = self.cache + ".json"
		try:
			try:
				with open(meta_cale, "rb") as stream:
					meta = json.loads(stream.read(8192))
			except (OSError, ValueError):
				meta = {}
			wall = time.time()
			last = float(meta.get("verificat", 0))
			wait = min(period, int(meta.get("pauza", period)))
			# Wrong/past clock does not postpone for years; one attempt, then monotonic time.
			if not fortat and 1577836800 <= last <= wall and wall - last < wait:
				self.urmatoarea = time.monotonic() + wait - (wall - last)
				return
			result, done = {}, threading.Event()
			def transfer():
				try:
					result["date"] = self.descarca()
				except Exception as error:
					result["eroare"] = error
				finally:
					done.set()
			self.retea = threading.Thread(target=transfer, name="hds-satbase-lista-http")
			self.retea.daemon = True
			self.retea.start()
			deadline = time.monotonic() + TERMEN_LISTA
			while not done.wait(min(.1, max(.001, deadline - time.monotonic()))):
				if not self._viu(g):
					return
				if time.monotonic() >= deadline:
					raise TimeoutError("termen lista inclusiv DNS")
			if not self._viu(g):
				return
			if time.monotonic() > deadline:
				raise TimeoutError("termen lista")
			if "eroare" in result:
				raise result["eroare"]
			data = result["date"]
			if not data or len(data) > MAX_LISTA:
				raise ValueError("marime lista")
			digest = hashlib.sha256(data).hexdigest()
			try:
				with open(self.cache, "rb") as stream:
					old = stream.read(MAX_LISTA + 1)
			except OSError:
				old = None
			identica = old == data and meta.get("aplicat") == digest
			if not identica:
				model = valideaza_lista(data)
				if not self._viu(g):
					return
				if old != data:
					self._scrie(self.cache, data, g)
				if self.uneste is None:
					from Components import HdsSatelitiImagine as M
					merge = M.uneste_lista_publica
				else:
					merge = self.uneste
				if not self._viu(g):
					return
				if self.uneste is None:
					merge(model, self.cache + ".unire.json", publica=lambda m, c: self._publica(m, c, g),
						anulat=lambda: not self._viu(g))
				else:
					merge(model, self.cache + ".unire.json")
			self._scrie(meta_cale, json.dumps({"verificat": wall, "pauza": period,
				"aplicat": digest}).encode("ascii"), g)
			self.esecuri = 0
			self.urmatoarea = time.monotonic() + period
			if self._viu(g):
				self.stare = {"in_curs": False, "identica": identica,
					"mesaj": _t("Lista SatBase este la zi. Alegerile și ștergerile tale au fost păstrate.")}
				if self.reincarcat is False:
					self.stare["mesaj"] += " " + _t("Sateliții noi sunt disponibili după repornirea interfeței.")
		except Exception as error:
			if self._viu(g):
				self.esecuri = min(7, self.esecuri + 1)
				pause = min(21600, 300 * 2 ** (self.esecuri - 1))
				self.urmatoarea = time.monotonic() + pause
				self.stare = {"in_curs": False, "mesaj": _t("Lista SatBase nu a putut fi actualizată. Se reîncearcă mai târziu.")}
				try:
					meta.update(verificat=time.time(), pauza=pause)
					self._scrie(meta_cale, json.dumps(meta).encode("ascii"), g)
				except Exception:
					pass
				print("[HdsSatbaseContributii] lista publica: %s" % type(error).__name__)
		finally:
			if self._viu(g) and self.stare.get("in_curs"):
				self.stare = {"in_curs": False, "mesaj": _t("Următoarea verificare a listei este programată.")}


def _actualizator_lista():
	global _LISTA
	if _LISTA is None:
		_LISTA = ActualizatorLista(cache=CACHE_LISTA)
	return _LISTA


def actualizeaza_lista(fortat=False, s=None):
	s = _s(s)
	return _actualizator_lista().pas(bool(s.actualizeaza_lista.value), s.perioada_lista.value, fortat)


def stare_lista(s=None):
	s = _s(s)
	return dict(_actualizator_lista().stare, automat=bool(s.actualizeaza_lista.value), perioada=s.perioada_lista.value)


def pune_lista(da, perioada, s=None):
	if perioada not in PERIOADE_LISTA:
		raise ValueError("perioada")
	s = _s(s)
	s.actualizeaza_lista.value = bool(da)
	s.perioada_lista.value = perioada
	s.actualizeaza_lista.save()
	s.perioada_lista.save()
	_salveaza()
	worker = _actualizator_lista()
	worker.generatie += 1
	worker.urmatoarea = 0
	worker.stare = {"in_curs": False, "mesaj": _t("Următoarea verificare a listei este programată.")}
	# Configuration is captured on the GUI, config is not read on the worker thread.
	if da:
		actualizeaza_lista(s=s)
