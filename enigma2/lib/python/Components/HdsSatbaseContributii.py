# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSatbaseContributii.py: ce gaseste receptorul (cautarea oarba si scanarea pe satelit) ajunge in SatBase, lista comuna de
# frecvente pentru toate receptoarele HD Satelit, iar ecranul "Contribuțiile mele la SatBase" arata ce a intrat (0.7.8).
#
# BIFA: config.hds_satbase.trimite, "Trimit ce găsesc la SatBase", Nu din fabrica: bifa separata, pentru oricine, cu textul ei
# pe acelasi ecran (cautarea oarba, pe televizor si in pagina web /oarba), fara pas in plus. Intra in copia setarilor ca orice
# setare din config.
# CE PLEACA: dupa o cautare oarba terminata sau oprita (Components/HdsCautareOarba, _dupa_schimbare) si dupa o scanare de
# canale pe satelit (Components/HdsScanareUltima, la "terminata" / "oprita"): pentru fiecare pozitie, transponderele CU SEMNAL
# (frecventa, rata, polarizarea; sistemul, modulatia si FEC-ul numai cand le da tunerul), ce s-a cautat (benzile), modelul,
# versiunea imaginii, ora (UTC, la minut) si numele satelitului din lista receptorului. Cablul si terestrul nu pleaca. Nimic
# despre om: identificatorul de contributii e un numar intamplator facut aici (config.hds_satbase.id), nu cel de beta tester.
# Tara o pune serverul (din adresa de la Cloudflare, numai tara); adresa IP nu se pastreaza nicaieri.
# NUMELE: numai beta testerul inscris (programul beta tester, cu numele lui public) care a vazut pe ecran randul despre nume
# (config.hds_satbase.nume_vazut) trimite si id-ul lui de tester; atunci SatBase arata numele lui la ce a trimis primul sau a
# corectat, iar daca receptorul e legat de un cont de pe hdsatelit.com, contul primeste 10 XP pe contributie acceptata.
# Altfel contributia e anonima ("Trimis de anonim").
# UNDE: POST https://stb.hdsatelit.com/api/testeri/satbase (serverul testerilor; el o trimite mai departe la SatBase), gzip,
# certificatul verificat; coada pe disc (COADA), cel mult RAPOARTE_COADA, trimisa pe un fir, cel mult RAPOARTE_PE_CERERE odata;
# ce nu pleaca (fara retea) ramane si pleaca la urmatoarea incercare.
#
# Nimic din enigma2 la incarcare: modulul se probeaza pe PC.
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


# ------------------------------------------------------------------ textele (televizor si web)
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


# ------------------------------------------------------------------ setarile
def initConfig(config=None):
	"""config.hds_satbase, facut la prima folosire."""
	if config is None:
		from Components.config import config
	if "hds_satbase" in config.content.items:
		return config.hds_satbase
	from Components.config import ConfigSubsection, ConfigYesNo, ConfigText
	s = ConfigSubsection()
	s.trimite = ConfigYesNo(default=False)
	s.id = ConfigText(default="", fixed_size=False)
	s.nume_vazut = ConfigYesNo(default=False)
	config.hds_satbase = s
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
	"""Identificatorul intamplator al contributiilor (32 de cifre hexa), facut si salvat la prima nevoie."""
	s = _s(s)
	if not id_valid(s.id.value):
		s.id.value = "%032x" % random.SystemRandom().getrandbits(128)
		s.id.save()
		_salveaza()
	return s.id.value


def nume_vazut(s=None):
	"""Omul a vazut randul despre nume (ecranul cautarii oarbe, pagina web): de acum id-ul de tester poate pleca."""
	s = _s(s)
	if not s.nume_vazut.value:
		s.nume_vazut.value = True
		s.nume_vazut.save()
		_salveaza()


def tester_id(s=None, beta=None):
	"""Id-ul de beta tester, numai daca omul e inscris si a vazut randul despre nume; altfel None (anonim)."""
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
	"""Ca TEXT_SCURT din SatBase: litere, cifre, spatii si . _ + / ( ) -, cel mult 40; altfel None."""
	text = (text or "").strip()[:40]
	return text if re.match(r"^[A-Za-z0-9][A-Za-z0-9 ._+/()-]{0,39}$", text) else None


def _nume_satelit(text):
	text = (text or "").strip()[:60]
	return text if re.match(r"^[A-Za-z0-9][A-Za-z0-9 ._+/()&',-]{0,59}$", text) else None


def ora_utc(secunde=None):
	return time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(time.time() if secunde is None else secunde))


def banda(f_khz):
	return "c" if int(f_khz) < PRAG_BANDA_C_KHZ else "ku"


# ------------------------------------------------------------------ rapoartele
def _gasit(f_khz, sr_sym, pol, sistem=None, modulatie=None, fec=None, calitate=None):
	g = {"f": int(f_khz), "sr": int(sr_sym), "pol": pol, "sys": SISTEME.get(sistem), "mod": MODULATII.get(modulatie),
		"fec": FEC.get(fec), "calitate": None}
	if calitate is not None:
		g["calitate"] = max(0, min(100, int(calitate)))
	# sistemul, modulatia si FEC-ul pleaca numai impreuna (SatBase le ia numai pe toate trei)
	if g["sys"] is None or g["mod"] is None or g["fec"] is None:
		g["sys"] = g["mod"] = g["fec"] = None
	return g


def _benzi_din(gasite):
	"""Ce s-a cautat la o scanare obisnuita: pe fiecare polarizare, de la cea mai mica la cea mai mare frecventa incercata."""
	pe_pol = {}
	for g in gasite:
		a, b = pe_pol.get(g["pol"], (g["f"], g["f"]))
		pe_pol[g["pol"]] = (min(a, g["f"]), max(b, g["f"]))
	return [{"pol": p, "de_la": max(2500000, a - MARGINE_KHZ), "pana_la": b + MARGINE_KHZ}
		for p, (a, b) in sorted(pe_pol.items())]


def raport_din_cautare(c, model=None, versiune=None, acum=None):
	"""Raportul unei cautari oarbe terminate (GATA) sau oprite (OPRIT) cu transpondere gasite; None altfel."""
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
	"""Rapoartele unei scanari de canale (Components/HdsScanareUltima, corpul): o pozitie de satelit si o banda = un raport,
	numai transponderele cu semnal. Fara negasite: o scanare obisnuita incearca lista receptorului, nu cauta banda."""
	if not corp or corp.get("stare") not in ("terminata", "oprita"):
		return []
	pe = {}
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
	rez = []
	for (poz, b), gasite in sorted(pe.items()):
		gasite = sorted(gasite, key=lambda g: (g["f"], g["pol"]))[:GASITE_MAXIM]
		rez.append({"pozitie": poz, "banda": b, "potrivite": None, "cautat": _benzi_din(gasite), "trepte": 1, "stare": "oprita",
			"durata_s": None, "model": model, "versiune": versiune, "tuner": None, "cand": ora_utc(acum), "gasite": gasite,
			"satelit": _nume_satelit((nume_sateliti or {}).get(poz)), "fel": "scanare"})
	return rez


# ------------------------------------------------------------------ coada si trimiterea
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
	"""Rapoartele intra in coada numai cu bifa pornita; coada pastreaza cele mai noi RAPOARTE_COADA."""
	if not rapoarte or not trimite_pornit(s):
		return 0
	with _LACAT:
		coada = (citeste_coada(cale) + list(rapoarte))[-RAPOARTE_COADA:]
		if not scrie_coada(coada, cale):
			return 0
	return len(rapoarte)


def _posteaza(url, corp, timp=TIMP_CERERE_S):
	"""POST JSON comprimat; certificatul se verifica (contextul implicit). -> (cod HTTP, dictionarul raspunsului)."""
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
	"""Trimite coada (cel mult RAPOARTE_PE_CERERE pe cerere). Ce a primit serverul (200) si ce a refuzat (400, 413) iese din
	coada; fara retea sau 5xx/429/503 ramane. Intoarce cate au plecat."""
	posteaza = posteaza or _posteaza
	plecate = 0
	for _lot in range((RAPOARTE_COADA + RAPOARTE_PE_CERERE - 1) // RAPOARTE_PE_CERERE):
		with _LACAT:
			coada = citeste_coada(cale)
		if not coada or not trimite_pornit(s):
			return plecate
		lot = coada[:RAPOARTE_PE_CERERE]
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
			_STARE["contributii_la"] = 0          # ecranul "Contribuțiile mele" se reimprospateaza
		if not rest:
			return plecate
	return plecate


def instantaneu(s=None):
	s = _s(s)
	return SimpleNamespace(trimite=SimpleNamespace(value=trimite_pornit(s)),
		id=SimpleNamespace(value=id_contributii(s)), tester_capturat=tester_id(s),
		generatie=_STARE.get("generatie", 0))


def trimite_pe_fir(s=None):
	"""Trimiterea pe un fir, ca interfata sa nu astepte reteaua; un singur fir odata."""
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


# ------------------------------------------------------------------ legaturile din imagine
def dupa_cautarea_oarba(c):
	"""Chemat la sfarsitul unei cautari oarbe (HdsCautareOarba._dupa_schimbare). Nu ridica exceptii."""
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
	"""{pozitie: numele din lista receptorului} (NimManager), {} cand nu se poate."""
	try:
		from Components.NimManager import nimmanager
		return dict((int(p), n) for p, n, _f in nimmanager.satList)
	except Exception:
		return {}


def dupa_scanare(corp, s=None):
	"""Chemat cand o scanare de canale s-a incheiat (Components/ServiceScan, "terminata" / "oprita"). Bifa e pe ecranul
	cautarii oarbe (si in /oarba, in "Contribuțiile mele"), nu pe ecranele scanarii: de la scanarea obisnuita pleaca numai dupa
	ce omul a vazut acolo bifa si randul despre nume (nume_vazut). Nu ridica exceptii."""
	try:
		if not trimite_pornit(s) or not _s(s).nume_vazut.value:
			return
		model, versiune = model_si_versiune()
		r = rapoarte_din_scanare(corp, model, versiune, nume_sateliti=nume_sateliti())
		if r and pune_in_coada(r, s):
			trimite_pe_fir(s)
	except Exception as e:
		print("[HdsSatbaseContributii] dupa scanare: %s" % e)


# ------------------------------------------------------------------ "Contribuțiile mele"
def cere_contributii(s=None, posteaza=None):
	"""Contributiile acestui receptor (serverul testerilor -> SatBase). -> dictionarul raspunsului sau None (fara retea)."""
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
	"""Ultimele contributii stiute (din cache); daca sunt mai vechi de CACHE_CONTRIBUTII_S, le cere din nou pe un fir.
	-> (dictionarul sau None, se_incarca)."""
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
	"""Textul ecranului "Contribuțiile mele la SatBase" (televizor si web): lista de randuri."""
	rez = []
	in_coada = len(citeste_coada()) if in_coada is None else in_coada
	sb = (d or {}).get("satbase") or {}
	# ce a primit serverul testerilor (si cand SatBase nu raspunde) sau ce a intrat in SatBase, plus ce asteapta pe receptor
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


# ------------------------------------------------------------------ sursa listei de sateliti (Despre, actualizari)
# lista imaginii intai (copia pusa de tuxbox-common, pe care n-o atinge nicio lista de canale), apoi lista folosita
LISTE = ("/usr/share/tuxbox/satbase.xml", "/usr/share/hdsatelit/satellites-imagine.xml", "/etc/tuxbox/satellites.xml")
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
	"""Data listei SatBase (AAAA-LL-ZZ) din capul fisierului (randul 3), sau None cand fisierul nu e o lista SatBase."""
	try:
		with open(cale, "rb") as f:
			cap = f.read(1024).decode("utf-8", "replace").splitlines()
	except (IOError, OSError):
		return None
	m = _CAP.match(cap[2]) if len(cap) > 2 and cap[1] == "<!--" else None
	return "%s-%s-%s" % m.groups() if m else None


def sursa_listei(liste=LISTE):
	"""Textul "SatBase (satbase.hdsatelit.com), AAAA-LL-ZZ" cand lista de sateliti a imaginii e o lista SatBase; None altfel
	(atunci Despre spune sursa de dinainte: SatBase se scrie numai cand e adevarat)."""
	for cale in liste:
		if os.path.exists(cale):
			data = data_listei_satbase(cale)
			if data:
				return "SatBase (satbase.hdsatelit.com), %s" % data
			return None
	return None


def deschide_navigator(session):
	"""SatBase in navigatorul receptorului (aplicatia SatBase din HdsAplicatii); fara navigator: None si omul primeste codul QR
	cu adresa (Screens/HdsSatbaseContributii). -> None daca a pornit, altfel textul pentru om."""
	try:
		from Components import HdsAplicatii as A
		a = next((x for x in A.toate() if x.get("id") == "satbase"), None)
		if a is None:
			return _t(TEXT_FARA_RETEA)
		if A.stareMagazin(a) != A.INSTALAT:
			return "qr"             # fara navigator pe receptor (de pilda MIPS): adresa ca cod QR, pentru telefon
		return A.porneste(session, a)
	except Exception as e:
		print("[HdsSatbaseContributii] navigatorul: %s" % e)
		return "qr"


def porneste():
	"""Reia coada persistenta la cinci minute, fara acces la retea pe firul interfetei."""
	if _STARE.get("ceas") is not None:
		return
	from enigma import eTimer
	ceas = eTimer()
	def tic():
		try:
			if trimite_pornit():
				trimite_pe_fir()
		except Exception as error:
			print("[HdsSatbaseContributii] reluare: %s" % error)
	ceas.callback.append(tic)
	_STARE["ceas"] = ceas
	ceas.start(300000, False)


def opreste():
	ceas = _STARE.pop("ceas", None)
	if ceas is not None:
		ceas.stop()
