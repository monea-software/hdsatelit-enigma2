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


# ------------------------------------------------------------------ lista publica, independent de contributii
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
	"""XML strict UTF-8 fara DTD/entitati; aceleasi limite de date ca editorul."""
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
	# Respinge adancimea/nodurile in timpul parsarii, inaintea construirii unui arbore mare.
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
	"""GET public, TLS verificat, fara redirect, corp si termen marginite.
	Apelantul margineste inclusiv DNS-ul cu termenul lucrarii pe fir separat.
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
	"""Un singur lucrator si o singura cerere inclusiv dupa timeout/stop/restart.
	GUI-ul citeste numai starea din memorie; discul, parsarea si unirea sunt pe fir.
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
		"""Numai pe GUI: publicare scurta, fara parsare Python, transfer sau copii."""
		import queue
		try:
			publish = self.publicari.get_nowait()
		except queue.Empty:
			return
		publish()

	def _publica(self, model, cale, g):
		"""Pregateste pe fir; compara si inlocuieste pe GUI, serial cu editorul."""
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
			# API-ul editorului valideaza/reciteste si face fsync pe fisierul pregatit.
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
					# Niciun editor TV/web nu poate interveni intre aceste doua apeluri pe GUI.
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
			# Ceasul gresit/inapoi nu amana pentru ani; o incercare, apoi timp monoton.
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
	# Configuratia este capturata pe GUI, nu se citeste config pe firul de lucru.
	if da:
		actualizeaza_lista(s=s)
