# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# scanare_web.py: channel scanning and antenna orientation in the web interface (HdsWebControl).
#
# At the MENU key, the first two entries are "Scan" and "Antenna orientation and settings"; every screen on the receiver has
# a counterpart in the web interface. Here are the same two sections and the same types of scan, with search initiation from
# the browser and its status (percentage, channels found, transponders, time remaining, result).
#
# SINGLE SOURCE OF TRUTH, NOTHING WRITTEN TWICE:
# - sections, groups and types (order and texts) are read from menu.xml, with the same rules as Menu.py
#   (weight, level). Entry position is written only in menu.xml. The web
#   recognizes an entry by its target (module, screen and type given as argument), not by its location, so a
#   move in menu.xml is seen here automatically;
# - what is requested from the kernel comes from prepare() of each scanner (Screens/ScanerSatelit.py,
#   ScanerCablu.py, ScanerTerestru.py), the same function used by the TV screen;
# - search runs on the TV, in the ServiceScan screen (Screens/ServiceScan.py), exactly as when started from the
#   remote control; web opens it and reads its state from its tags and from Components/ServiceScan.py. DVB-T2
#   and satellite DAB+: page shows the plan first (where the antenna rotates, how long it takes: plan_fluxuri
#   of ScanerSatelit.py) and requests confirmation, then opens the Screens/HdsScanareFluxuri.py screen
#   on the TV with search started; reads its state (stare_web) and sends the end choices (Listen to station,
#   Back to my channel, Search again), so the TV and page show the same thing;
# - angle calculator uses the formula from Screens/PositionerSetup.py;
# - the result of the last scan (GET /api/scan-latest: transponders and all services read from SDT) is held by
#   Components/HdsScanareUltima.py, written by Components/ServiceScan.py from the kernel; here it is only sent.
#
# THREAD ENIGMA2: everything that touches config, nimmanager, session, or screens runs on the main thread (the reactor
# is the enigma2 loop itself). The only long thing, reading large lists (cables.xml is ~800 KB, terrestrial.xml ~360 KB), is
# done on a separate thread, which only reads files; the response leaves after a eTimer, not after reactor.callLater
# (measured on receiver: 90 s with callLater, 1, 5 s with eTimer).
#
# GATEWAY: API resources inherit HdsJsonResource from plugin.py (local network, then ?token= or associated browser
# cookie; with cookie, anything that changes something requires POST, same origin, and panel CSRF header). The Host
# header is checked before, in _CerereHds.process. The page has the same gateway as /screens.
#
# TEXTS: the page and messages here are in Romanian, like the rest of the web interface. Texts coming from scanners (reasons,
# previews) and from menu.xml pass through _(), so they come in the language chosen on the receiver.
#
# The file imports nothing from enigma2 on load: plugin.py loads it only when building routes, and PC
# tests (tests/test_scanare_web.py) can load it without a receiver.

import ast
import json
import os
import threading
import time
import xml.etree.ElementTree as ET

CALE_MENIU = None           # probes put a menu.xml here; on receiver: resolveFilename(SCOPE_SKIN, "menu.xml")

# page key -> node key from menu.xml (Menu.py opens the node, at MENU key)
SECTIUNI = (("scanare", "scan"), ("antena", "hds_antena"))

SCANERE = ("satelit", "cablu", "terestru", "atsc")

# target from menu.xml (module, screen) -> scanner; type comes as argument (<screen ...>"type"</screen>)
TINTE_SCANARE = {
	("ScanerSatelit", "ScanerSatelit"): "satelit",
	("ScanerCablu", "ScanerCablu"): "cablu",
	("ScanerTerestru", "ScanerTerestru"): "terestru",
	("ScanerAtsc", "ScanerAtsc"): "atsc",       # ATS0312A: USB ATSC tuners, only with tuner in receiver
}
# „More satellites" and „Blind scan" have their own screen, without argument. Blind scan is done with a program
# (ScanerOarba + hds-blindscan), not with ServiceScan; it has its own page, /blind (oarba_web.py), to which the type button
# leads (web= from menu.xml).
TINTE_FEL_FIX = {("ScanerMaiMultiSateliti", "ScanerMaiMultiSateliti"): ("satelit", "mai_multi"),
                 ("ScanerOarba", "ScanerOarba"): ("satelit", "oarba")}

# target from menu.xml -> card in antenna section
TINTE_ANTENA = {
	("Satconfig", "NimSelection"): "tuner",
	("ConfigLNB", "ConfigLNB"): "lnb",
	("HdsDishMotor", "HdsDishMotorEcran"): "motor",
	("PositionerSetup", "HdsPositionerSetup"): "calculator",
	("Satfinder", "Satfinder"): "semnal",
	("HdsLocul", "HdsLoculEcran"): "locul",
}

# Stream (ISI) and PLS sequence are requested as on TV: rows come from ScanerSatelit.campuri_manual (with
# „Multistream” on Yes); PLP and PID appear only with T2-MI on Yes.


# LNB that the kernel puts in simple mode (Components/NimManager.py, addLNBSimple: 9750/10600/11700 MHz)
LNB_UNIVERSAL = {"lof_jos": 9750, "lof_sus": 10600, "prag": 11700}


def _t(text):
	"""Translation of enigma2 (_ function from builtins), or the text itself if it does not exist (on PC)."""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _jurnal(text):
	print("[HdsWebControl] scanare: %s" % text)


# ------------------------------------------------------------------ menu.xml
_MENIU = {"cale": None, "semn": None, "radacina": None}


def _caleMeniu():
	if CALE_MENIU:
		return CALE_MENIU
	try:
		from Tools.Directories import resolveFilename, SCOPE_SKIN
		return resolveFilename(SCOPE_SKIN, "menu.xml")
	except Exception:
		return "/usr/share/enigma2/menu.xml"


def _radacinaMeniu():
	"""Root of menu.xml, read once and re-read only when the file changes (~30 KB)."""
	cale = _caleMeniu()
	try:
		stare = os.stat(cale)
		semn = (stare.st_mtime_ns, stare.st_size)
	except OSError:
		semn = None
	if _MENIU["radacina"] is None or _MENIU["cale"] != cale or _MENIU["semn"] != semn:
		try:
			radacina = ET.parse(cale).getroot()
		except Exception as eroare:
			_jurnal("nu pot citi %s: %s" % (cale, eroare))
			radacina = None
		_MENIU.update(cale=cale, semn=semn, radacina=radacina)
	return _MENIU["radacina"]


def _nivelUtilizator():
	"""config.usage.setup_level.index, as in Menu.py (0 simple, 1 intermediate, 2 expert); 0 if it cannot be read."""
	try:
		from Components.config import config
		return int(config.usage.setup_level.index)
	except Exception:
		return 0


def _cerintaIndeplinita(nod):
	"""requires= attribute from menu.xml, with same rules as Menu.py (addItem/addMenu)."""
	cerinta = nod.get("requires")
	if not cerinta:
		return True
	try:
		from Components.SystemInfo import SystemInfo
	except Exception:
		return True
	if cerinta[0] == "!":
		return not SystemInfo.get(cerinta[1:], False)
	return bool(SystemInfo.get(cerinta, False))


def _greutate(nod):
	try:
		return int(nod.get("weight", 50))
	except (TypeError, ValueError):
		return 50


def _copiiVizibili(nod, nivel):
	"""Children of a <menu>, filtered and ordered as in Menu.__init__: <item> only with level
	<= user level, <menu> always, then stable sort by weight."""
	copii = []
	for x in nod:
		if x.get("copie"):
			try:
				from Components.HdsMeniuOrdine import copieAscunsa
			except ImportError:
				copieAscunsa = None
			if copieAscunsa is not None and copieAscunsa(x, _radacinaMeniu()):
				continue
		if x.tag == "item":
			try:
				nivel_intrare = int(x.get("level", 0))
			except (TypeError, ValueError):
				nivel_intrare = 0
			if nivel_intrare <= nivel and _cerintaIndeplinita(x):
				copii.append(x)
		elif x.tag == "menu" and _cerintaIndeplinita(x):
			copii.append(x)
	copii.sort(key=_greutate)
	return copii


def _tinta(intrare):
	"""What the entry opens on TV: {"type": "screen", "module", "screen", "arguments"} (arguments only if
	simple values, read with ast.literal_eval, never with eval), {"type": "code", "text"} or None."""
	for x in intrare:
		if x.tag == "screen":
			modul = x.get("module") or ""
			ecran = x.get("screen") or modul
			text = (x.text or "").strip()
			argumente = ()
			if text:
				try:
					argumente = ast.literal_eval("(" + text + ",)")
				except (ValueError, SyntaxError):
					argumente = None
			return {"fel": "ecran", "modul": modul, "ecran": ecran, "argumente": argumente}
		if x.tag == "code":
			return {"fel": "cod", "text": x.text or ""}
		if x.tag == "setup":
			return {"fel": "setup", "id": x.get("id") or ""}
	return None


def _recunoaste(tinta):
	"""(scanner, type) for a scan entry, ("antenna", key) for an antenna one, otherwise (None, None)."""
	if not tinta:
		return None, None
	if tinta["fel"] == "ecran":
		pereche = (tinta["modul"], tinta["ecran"])
		if pereche in TINTE_FEL_FIX:
			return TINTE_FEL_FIX[pereche]
		scaner = TINTE_SCANARE.get(pereche)
		argumente = tinta["argumente"]
		if scaner and argumente and isinstance(argumente[0], str):
			return scaner, argumente[0]
		if pereche in TINTE_ANTENA:
			return "antena", TINTE_ANTENA[pereche]
	elif tinta["fel"] == "cod" and "DiseqcTester" in tinta["text"]:
		return "antena", "diseqc"
	return None, None


def _seDeschidePeTelevizor(tinta):
	"""Web opens on TV only screens from Screens with simple arguments (no <code>, no eval)."""
	return bool(tinta and tinta["fel"] == "ecran" and tinta["argumente"] is not None
		and tinta["modul"].isidentifier() and tinta["ecran"].isidentifier())


def _cuSemn(nod):
	"""Translated node name, with the „(in progress)” / „(untested)” sign from the state= attribute,
	same as on TV (Screens/Menu.py and Components/HdsStareMeniu.py); without module, the simple name."""
	try:
		from Components import HdsStareMeniu
		return HdsStareMeniu.textNod(nod, _t)
	except ImportError:
		return _t(nod.get("text") or "??")


def _descriereIntrare(nod):
	tinta = _tinta(nod)
	scaner, fel = _recunoaste(tinta)
	return {
		"tip": "intrare",
		"id": nod.get("entryID") or "",
		"text": _cuSemn(nod),
		"web": nod.get("web") or "",
		"scaner": scaner if scaner in SCANERE else None,
		"antena": fel if scaner == "antena" else None,
		"fel": fel if scaner in SCANERE else None,
		"televizor": _seDeschidePeTelevizor(tinta),
	}


def _nodSectiune(radacina, cheie_meniu):
	if radacina is None:
		return None
	for nod in radacina.iter("menu"):
		if nod.get("key") == cheie_meniu:
			return nod
	return None


def structura():
	"""The two sections, as the TV shows them at MENU key: [{"key", "id", "title", "web", "children"}], with children
	in the order from Menu.py; a child is a group (submenu) with its entries or an entry. Extensions attached to
	a menu by code (e.g., channel import, attached to „scan") are not in menu.xml and do not appear here."""
	radacina = _radacinaMeniu()
	nivel = _nivelUtilizator()
	sectiuni = []
	for cheie, cheie_meniu in SECTIUNI:
		nod = _nodSectiune(radacina, cheie_meniu)
		if nod is None:
			continue
		copii = []
		for copil in _copiiVizibili(nod, nivel):
			if copil.tag == "item":
				copii.append(_descriereIntrare(copil))
				continue
			intrari = [_descriereIntrare(x) for x in _copiiVizibili(copil, nivel) if x.tag == "item"]
			scanere = set(x["scaner"] for x in intrari if x["scaner"])
			copii.append({
				"tip": "grup",
				"id": copil.get("entryID") or "",
				"cheie": scanere.pop() if len(scanere) == 1 else (copil.get("entryID") or ""),
				"titlu": _cuSemn(copil),
				"web": copil.get("web") or "",
				"copii": intrari,
			})
		sectiuni.append({"cheie": cheie, "id": nod.get("entryID") or "", "titlu": _cuSemn(nod),
			"web": nod.get("web") or "", "salveaza": bool(nod.get("flushConfigOnClose")), "copii": copii})
	return sectiuni


def _cautaVizibil(nod, id_intrare, nivel):
	"""Entry with the given entryID among those the TV shows (_visibleChildren, and in submenus)."""
	for copil in _copiiVizibili(nod, nivel):
		if copil.tag == "item" and copil.get("entryID") == id_intrare:
			return copil
		if copil.tag == "menu":
			gasit = _cautaVizibil(copil, id_intrare, nivel)
			if gasit is not None:
				return gasit
	return None


def _intrareDupaId(id_intrare, nivel=None):
	"""(entry node, its section) for a entryID from the two sections, otherwise (None, None). Only
	entries that the TV also shows: level= relative to user level and requires=, with same rules
	as Menu.py: /api/scan-tv does not open what the TV hides (e.g., „Default channel lists”,
	level 1, for a user on simple level). `nivel`: level other than user's (NIVEL_ORICE: without level
	filter, requires= remains)."""
	radacina = _radacinaMeniu()
	if nivel is None:
		nivel = _nivelUtilizator()
	for _cheie, cheie_meniu in SECTIUNI:
		sectiune = _nodSectiune(radacina, cheie_meniu)
		if sectiune is None:
			continue
		nod = _cautaVizibil(sectiune, id_intrare, nivel)
		if nod is not None:
			return nod, sectiune
	return None, None


# ------------------------------------------------------------------ scanners (imported only upon use)
def _modulScaner(scaner):
	if scaner == "satelit":
		import Screens.ScanerSatelit as modul
	elif scaner == "cablu":
		import Screens.ScanerCablu as modul
	elif scaner == "terestru":
		import Screens.ScanerTerestru as modul
	elif scaner == "atsc":
		import Screens.ScanerAtsc as modul
	else:
		return None
	return modul


_LACAT_CITIRE = threading.Lock()


def caiDeCitit(scaner):
	"""On the enigma2 thread, before the separate thread: data file paths. Finding them passes through enigma2
	(eEnv.resolve, resolveFilename), so it is not done on the other thread; only files are read there."""
	cai = {}
	try:
		if scaner == "satelit":
			from Components import HdsOperatoriSatelit
			cai["operatori"] = HdsOperatoriSatelit.cale_date()
		elif scaner == "terestru":
			import Components.HdsListeCabluTerestru as liste
			cai["romania"] = liste._cale_date(liste.FISIER_ROMANIA)
	except Exception as eroare:
		_jurnal("caile fisierelor de date: %s" % eroare)
	return cai


def incalzeste(scaner, cai=None):
	"""On the separate thread: reads large scanner lists once, so the response from the enigma2 thread finds them
	already in memory. Only files (cables.xml, terrestrial.xml, terestru-romania.json, operatori-satelit.json), with
	paths found before on the enigma2 thread (caiDeCitit): nothing from config, nimmanager or screens. Two requests
	at once do not read the same file twice (lock). Same paths as on the enigma2 thread, so same memory."""
	cai = cai or {}
	with _LACAT_CITIRE:
		if scaner == "satelit":
			from Components import HdsOperatoriSatelit
			HdsOperatoriSatelit.incarca(cai.get("operatori"))
		elif scaner in ("cablu", "terestru"):
			import Components.HdsListeCabluTerestru as liste
			if scaner == "cablu":
				liste.liste_cablu()
			else:
				liste.liste_terestre(cale_romania=cai.get("romania"))


def _optiuni(lista):
	return [{"cod": str(cod), "text": text} for cod, text in lista or []]


def _valoareInLista(camp, implicit_primul=True):
	"""Value of a list-type field that is no longer in its list passes to the first one, as in screen (_normalize)."""
	coduri = [o["cod"] for o in camp["optiuni"] if o.get("cod") is not None]
	if coduri and camp["valoare"] not in coduri and implicit_primul:
		camp["valoare"] = coduri[0]


def _camp(cheie, eticheta, tip, optiuni=None, valoare="", nota=""):
	return {"cheie": cheie, "eticheta": eticheta, "tip": tip, "optiuni": optiuni or [], "valoare": valoare,
		"nota": nota}


# ---- satellite
def _valoriSatelit(S, fel, cerere):
	"""Satellite screen values (last used, from its config file), over which those from the request come. The
	operator of each type stays in its field (CAMP_OPERATOR), but prepare() wants it under "operator"."""
	c = S._citeste_config()
	c.pop("tip", None)
	v = dict(c)
	if fel in S.CAMP_OPERATOR:
		v["operator"] = c.get(S.CAMP_OPERATOR[fel], "")
	for cheie, valoare in (cerere or {}).items():
		if cheie == "pozitii":
			continue
		if cheie in c or cheie == "operator":
			v[cheie] = valoare
	v["fel"] = fel
	# a position sent multiple times is searched once (and prepare() deduplicates them)
	pozitii = []
	if "pozitii" in (cerere or {}):
		alese = cerere["pozitii"] or []
	elif fel == "mai_multi":
		from Screens.ScanerCablu import citeste_config
		alese = citeste_config(S.CALE_CONFIG, {"pozitii": ""})["pozitii"].split(",")
	else:
		alese = []
	for p in alese:
		if str(p).lstrip("-").isdigit() and p not in pozitii:
			pozitii.append(p)
	v["pozitii"] = pozitii
	return v


def _antenaSatelit(S):
	"""(nimmanager, slot, [(position, name)], motor): first satellite tuner (slot, motor) and satellites of ALL satellite
	tuners (ScanerSatelit.sateliti_receptor, as on TV; tfrc, LinuxSat 164155: 39,0E on the second tuner); slot
	None without tuner."""
	nim = S._nimmanager()
	if nim is None:
		return None, None, [], False
	try:
		slot = S.slot_satelit(nim)
	except Exception as eroare:
		_jurnal("tunerele nu se pot citi: %s" % eroare)
		return nim, None, [], False
	if slot is None:
		return nim, None, [], False
	sateliti = S.sateliti_receptor(nim) if hasattr(S, "sateliti_receptor") else S.sateliti_tuner(nim, slot)
	return nim, slot, sateliti, S.are_motor(nim, slot)


def _alegeFluxul(S, nim, slot, pozitie, ales=None):
	"""Tuner that has satellite `pozitie` can choose the stream (ScanerSatelit.tuner_pentru, as on TV); `ales` =
	tuner in the "Tuner" row (type By operator), when it has it."""
	if nim is None or slot is None:
		return False
	try:
		if hasattr(S, "tuner_pentru"):
			if ales is not None:
				return bool(S.tuner_pentru(nim, pozitie, slot, ales, dupa_serviciu=True)[2])
			return bool(S.tuner_pentru(nim, pozitie, slot)[2])
		return bool(S.tuner_multistream(nim, slot))
	except Exception as eroare:
		_jurnal("tunerul pentru %s: %s" % (pozitie, eroare))
		return False


def _campTuner(S, nim, v, sloturi, implicit):
	""""Tuner" row (0.7.7, SCN): same tuners and same names as on TV (ScanerSatelit.tunere_alegere), only when there
	are two or more to choose from. The remembered choice remains when it is one of them, otherwise `implicit`. None
	without row."""
	if nim is None or not hasattr(S, "tunere_alegere") or len(sloturi or []) < 2:
		return None
	optiuni = [{"cod": cod, "text": text} for cod, text in S.tunere_alegere(nim, sloturi)]
	valoare = str(v.get("tuner", ""))
	if valoare not in [o["cod"] for o in optiuni]:
		valoare = "" if implicit is None else str(implicit)
	v["tuner"] = valoare
	return _camp("tuner", _t("Tuner"), "lista", optiuni, valoare)


def _campTunerSatelit(S, nim, v, orbpos):
	""""Tuner" row of types on a satellite: only when the satellite is on two or more tuners (dorinelu, forum 795 #2793:
	tuner A left on 19,2E from factory, without cable, and B with motor); default tuner of the started channel, when it has the
	satellite, otherwise the first one (ScanerSatelit.slot_pentru), as on TV."""
	if nim is None or orbpos is None or not hasattr(S, "tunere_pentru"):
		return None
	try:
		sloturi = S.tunere_pentru(nim, orbpos)
		implicit = S.slot_pentru(nim, orbpos, dupa_serviciu=True) if len(sloturi) > 1 else None
	except Exception as eroare:
		_jurnal("tunerele satelitului %s: %s" % (orbpos, eroare))
		return None
	return _campTuner(S, nim, v, sloturi, implicit)


def _campLibere(S, v, campuri):
	"""FTA6: "Channels to search" row (All / Only free ones), as ScanerSatelit._fields; no row on an older
	ScanerSatelit, which does not have it."""
	if not hasattr(S, "CANALE_DE_CAUTAT"):
		return
	camp = _camp("libere", _t("Canale de căutat"), "lista", _optiuni(S.CANALE_DE_CAUTAT), str(v.get("libere", "0")))
	_valoareInLista(camp)
	v["libere"] = camp["valoare"]
	campuri.append(camp)


def _campuriSatelit(S, fel, v):
	"""Same rows as ScanerSatelit._fields, with same texts (so with their translations)."""
	nim, slot, sateliti, motor = _antenaSatelit(S)
	pozitii = [p for p, _n in sateliti]
	campuri = []
	if fel in ("transponder", "satelit", "manual"):
		camp = _camp("pozitie", _t("Satelit (poziție orbitală)"), "lista",
			[{"cod": str(p), "text": nume or S.text_pozitie(p)} for p, nume in sateliti], str(v.get("pozitie", "")))
		_valoareInLista(camp)
		v["pozitie"] = camp["valoare"]
		campuri.append(camp)
		camp = _campTunerSatelit(S, nim, v, S._int(v.get("pozitie"), None))
		if camp is not None:
			campuri.append(camp)
	if fel == "transponder":
		bune = []
		orbpos = S._int(v.get("pozitie"), None)
		if nim is not None and orbpos is not None:
			try:
				bune, _sarite = S.transpondere_satelit(orbpos, nim.getTransponders(orbpos))
			except Exception as eroare:
				_jurnal("transponderele satelitului %s: %s" % (orbpos, eroare))
		camp = _camp("transponder", _t("Transponder"), "lista",
			[{"cod": S.cheie_tp(t), "text": S._descriere_tp(t)} for t in bune], str(v.get("transponder", "")))
		_valoareInLista(camp)
		v["transponder"] = camp["valoare"]
		campuri.append(camp)
		camp = _camp("retea", _t("Căutare în rețea"), "lista", _optiuni(S.DA_NU), str(v.get("retea", "0")))
		_valoareInLista(camp)
		v["retea"] = camp["valoare"]
		campuri.append(camp)
		_campLibere(S, v, campuri)
	elif fel == "satelit":
		_campLibere(S, v, campuri)
	elif fel in S.CAMP_OPERATOR:
		optiuni, prima_buna, ids = [], None, []
		nota = ""
		for i, (titlu, lista) in enumerate(S.grupe(fel)):
			optiuni.append({"cod": None, "grupa": True, "text": titlu})
			if i == 0 and not lista:
				nota = _t("%s: niciun operator de acest fel. Operatorii din alte țări sunt în lista „Operator”.") \
					% titlu
			for op in lista:
				# like the selection list on the TV (ScanerSatelit.intrari_alegere): the row is under the country title, so without
				# the type prefix and without the country
				nume = S.nume_in_grupa(op) if hasattr(S, "nume_in_grupa") else op["nume"]
				text = "%s, %s" % (nume, S.text_pozitie(op["pozitie"]))
				vede = not pozitii or op["pozitie"] in pozitii
				# the tuner that has the satellite can choose the stream: multistream operators can be searched, like on the TV
				ales = v.get("tuner") if fel == "operator" else None
				if op["cere_multistream"] and not _alegeFluxul(S, nim, slot, op["pozitie"], ales):
					text += " " + _t("(tunerul nu alege fluxul)")
				elif not vede:
					text += " " + _t("(antena nu vede satelitul)")
				elif prima_buna is None:
					prima_buna = op["id"]
				optiuni.append({"cod": op["id"], "text": text})
				ids.append(op["id"])
		valoare = str(v.get("operator", ""))
		if valoare not in ids:
			valoare = prima_buna or (ids[0] if ids else "")
		v["operator"] = valoare
		campuri.append(_camp("operator", _t("Operator"), "lista", optiuni, valoare, nota))
		if fel == "operator" and hasattr(S, "operator_dupa_id"):
			# the "Tuner" row, like on the TV, when the operator's satellite is on two tuners (DVB-T2 and DAB+ no: their tuning
			# chooses the tuner itself)
			op = S.operator_dupa_id(valoare)
			camp = _campTunerSatelit(S, nim, v, op["pozitie"]) if op else None
			if camp is not None:
				campuri.append(camp)
	elif fel == "manual":
		for cheie, eticheta, tip, lista in S.ScanerSatelit.campuri_manual(v):
			valoare = str(v.get(cheie, ""))
			if tip != "lista":
				campuri.append(_camp(cheie, eticheta, "numeric", None, valoare))
				continue
			# only the values that the kernel receives for the chosen system, like left/right on the TV
			permise = [str(x) for x in S._coduri_permise(cheie, v, lista)]
			optiuni = [{"cod": str(c), "text": text} for c, text in lista if str(c) in permise]
			if valoare not in permise:
				if cheie in ("fec", "mod") and S._sistem_nucleu(v) == S.SISTEM_DVB_S2:
					text = _t("Alege din listă")
				else:
					text = S._nume_valoare(lista, S._int(valoare, valoare))
				optiuni.insert(0, {"cod": valoare, "text": text})
			campuri.append(_camp(cheie, eticheta, "lista", optiuni, valoare))
	if fel in ("satelit", "mai_multi"):
		camp = _camp("retea_satelit", _t("Căutare în rețea"), "lista", _optiuni(S.DA_NU), str(v.get("retea_satelit", "1")))
		_valoareInLista(camp)
		v["retea_satelit"] = camp["valoare"]
		campuri.append(camp)
	toti_permis = False
	bife = None
	if fel == "mai_multi":
		# the "Tuner" row, like on the TV (ScanSetup screen of the type): 0.7.7 (SCN, tfrc LinuxSat 164155), until now the
		# page always searched on the first tuner; only with two or more tuners, the choice is remembered
		if nim is not None and slot is not None and hasattr(S, "tunere_mai_multi"):
			try:
				sloturi = S.tunere_mai_multi(nim)
				slot = S.slot_mai_multi(nim, v.get("tuner"))
			except Exception as eroare:
				_jurnal("tunerele pentru mai multi sateliti: %s" % eroare)
				sloturi = []
			camp = _campTuner(S, nim, v, sloturi, slot)
			if camp is not None:
				campuri.append(camp)
			motor = S.are_motor(nim, slot)
			sateliti = S.sateliti_tuner(nim, slot)
		# the same list and the same "Check all" checkboxes as the screen (ScanerSatelit.sateliti_si_bife): with the motor
		# everywhere satellites.xml the list has the satellites above the horizon from the antenna location, and "Check all" checks
		# only those that already have channels in the list (DSP decision 14.11 20:49)
		if nim is not None and slot is not None and hasattr(S, "sateliti_si_bife"):
			sateliti, bife = S.sateliti_si_bife(nim, slot)
			toti_permis = bool(bife)
		elif nim is not None and slot is not None and hasattr(S, "sateliti_de_bifat"):
			sateliti, toti_permis = S.sateliti_de_bifat(nim, slot)
		else:
			toti_permis = bool(sateliti) and not motor
		pozitii = [p for p, _n in sateliti]
		alese = [str(p) for p in v.get("pozitii") or []]
		camp = _camp("pozitii", _t("Sateliți"), "bife",
			[{"cod": str(p), "text": nume or S.text_pozitie(p)} for p, nume in sateliti],
			[p for p in alese if p in [str(x) for x in pozitii]])
		campuri.append(camp)
	if fel in ("manual", "transponder"):
		camp = _camp("buchet_satelit", _t("Adaugă în lista satelitului"), "lista",
			_optiuni(S.DA_NU), str(v.get("buchet_satelit", "0")))
		_valoareInLista(camp)
		v["buchet_satelit"] = camp["valoare"]
		campuri.append(camp)
	if (fel in ("transponder", "satelit", "manual", "operator", "mai_multi") and hasattr(S, "GOLIRE")
			and S.permite_golire(fel, v.get("operator"))):
		camp = _camp("golire", _t("Golire înainte de căutare"), "lista", _optiuni(S.GOLIRE), str(v.get("golire", "no")))
		_valoareInLista(camp)
		v["golire"] = camp["valoare"]
		campuri.append(camp)
	info = {"motor": motor, "slot": slot, "are_tuner": slot is not None, "toti_permis": toti_permis}
	if bife is not None and toti_permis:
		# the positions checked by "Check all"; fewer than the list = only those with channels (USALS motor everywhere)
		info["bife"] = sorted(str(p) for p in bife)
		info["bife_cu_canale"] = len(bife) < len(sateliti)
		if info["bife_cu_canale"]:
			# the same text as on the TV (Screens/ScanerMaiMultiSateliti.py)
			info["nota_bife"] = _t("Bifați din oficiu: numai sateliții care au deja canale în listă (%d din %d); pe ceilalți îi poți bifa tu.") % (len(bife), len(sateliti))
	return campuri, info


def _valoriPregateste(S, fel, v):
	valori = dict(v)
	if fel == "mai_multi":
		valori["pozitii"] = [S._int(p, None) for p in v.get("pozitii") or []]
	return valori


# ---- cable, terrestrial and ATSC (same screen, EcranScaner)
def _clasaEcran(scaner, M):
	"""The TV screen class of the scanner (configuration file and potriveste_config)."""
	return getattr(M, {"cablu": "ScanerCablu", "terestru": "ScanerTerestru", "atsc": "ScanerAtsc"}[scaner])


def _valoriCabluTerestru(scaner, M, fel, cerere):
	import Screens.ScanerCablu as C
	clasa = _clasaEcran(scaner, M)
	c = C.citeste_config(clasa.CALE_CONFIG, M.config_implicit())
	try:
		# configuration written by an old version, like on the TV: for terrestrial the frequency in Hz becomes MHz, for cable an
		# operator from another country, saved before the user's choice was remembered, switches to the first one in its country
		c = clasa.potriveste_config(None, c)
	except Exception as eroare:
		_jurnal("configuratia veche (%s): %s" % (scaner, eroare))
	v = dict(c)
	for cheie, valoare in (cerere or {}).items():
		if cheie in c and cheie != "operator_ales":
			v[cheie] = valoare
	v["fel"] = fel
	return v


def _campuriCabluTerestru(M, fel, v):
	campuri = []
	for cheie, eticheta, tip, optiuni in M.campuri(fel):
		valoare = str(v.get(cheie, ""))
		if tip == "alegere":
			randuri, note = [], []
			for text, cod in M.alegeri(cheie):
				if cod is None and text[:1] == " ":
					# note row (no key, pulled to the right; HdsListeCabluTerestru.este_nota): under the list, like on
					# the TV, not a group title in the list
					note.append(text.strip())
				elif cod is not None and str(cod).startswith("fel:"):
					# the row that on the TV opens another type of scan (Orange -> "All band"): here a note, with the path
					nota_fel = getattr(M, "text_nota_web", None)
					note.append((nota_fel(str(cod)) if nota_fel else "") or text.strip())
				elif cod is None:
					randuri.append({"cod": None, "grupa": True, "text": text.strip()})
				else:
					randuri.append({"cod": str(cod), "text": text.strip()})
			campuri.append(_camp(cheie, eticheta, "lista", randuri, valoare, " ".join(note)))
		elif tip == "lista":
			camp = _camp(cheie, eticheta, "lista", _optiuni(optiuni), valoare)
			_valoareInLista(camp)
			v[cheie] = camp["valoare"]
			campuri.append(camp)
		else:
			campuri.append(_camp(cheie, eticheta, "numeric", None, valoare))
	return campuri


# ---- comun
def _previzualizare(rez):
	"""What will be searched, or why it cannot be: the same answer as at boot, without the transponder lists."""
	if rez.get("eroare"):
		return {"eroare": rez["eroare"]}
	p = {"text": rez.get("text", ""), "intrebare": rez.get("intrebare", "")}
	if rez.get("transpondere") is not None:
		p["transpondere"] = len(rez["transpondere"])
	if rez.get("de_ales"):
		p["de_ales"] = True
	return p


def _numeFel(scaner, fel):
	for sectiune in structura():
		for copil in sectiune["copii"]:
			for x in copil.get("copii", [copil]):
				if x.get("scaner") == scaner and x.get("fel") == fel:
					return x["text"]
	return fel


def campuri(scaner, fel, cerere=None):
	"""Type rows (same as on the TV), with the last used values over which the request ones come, plus the
	preview: what will be searched or why it cannot be. Read-only: it writes nothing and starts nothing."""
	M = _modulScaner(scaner)
	if M is None:
		return {"result": False, "message": _t("Scaner necunoscut: %s.") % scaner}
	feluri = [f for f, _n in M.FELURI] if scaner == "satelit" else list(M.FELURI)
	if fel not in feluri:
		return {"result": False, "message": _t("Felul de scanare „%s” nu există la %s.") % (fel, scaner)}
	info = {}
	if scaner == "satelit":
		v = _valoriSatelit(M, fel, cerere)
		randuri, info = _campuriSatelit(M, fel, v)
		try:
			rez = M.pregateste(fel, _valoriPregateste(M, fel, v))
		except Exception as eroare:
			_jurnal("previzualizarea %s/%s: %s" % (scaner, fel, eroare))
			rez = {"eroare": _t("Previzualizarea nu a mers: %s") % eroare}
	else:
		v = _valoriCabluTerestru(scaner, M, fel, cerere)
		randuri = _campuriCabluTerestru(M, fel, v)
		try:
			rez = M.pregateste(fel, v)
		except Exception as eroare:
			_jurnal("previzualizarea %s/%s: %s" % (scaner, fel, eroare))
			rez = {"eroare": _t("Previzualizarea nu a mers: %s") % eroare}
	raspuns = {"result": True, "scaner": scaner, "fel": fel, "titlu": _numeFel(scaner, fel), "campuri": randuri,
		"previzualizare": _previzualizare(rez), "motor": bool(info.get("motor")), "stare": stare(),
		"toti_permis": bool(info.get("toti_permis"))}
	if info.get("bife") is not None:
		raspuns["bife"] = info["bife"]
		raspuns["bife_cu_canale"] = bool(info.get("bife_cu_canale"))
		raspuns["nota_bife"] = info.get("nota_bife") or ""
	if scaner == "satelit" and "hdscomun" in rez:
		raspuns["plan"] = _planFluxuri(M, rez)
	# types with "(in progress)" in menu.xml: why (ScanerSatelit.text_in_lucru, same text as on the TV)
	if scaner == "satelit" and hasattr(M, "text_in_lucru"):
		try:
			raspuns["in_lucru"] = M.text_in_lucru(fel, _caleMeniu())
		except Exception as eroare:
			_jurnal("textul starii %s: %s" % (fel, eroare))
	return raspuns


def _planFluxuri(M, rez):
	"""DAB+ / DVB-T2 scan plan (ScanerSatelit.plan_fluxuri, same as on the TV): the rows (operator, satellite,
	transponder, antenna, duration) and the text with what happens at the end. None if it cannot be done."""
	try:
		plan = M.plan_fluxuri(rez, _sesiune())
	except Exception as eroare:
		_jurnal("planul scanarii: %s" % eroare)
		return None
	return {"randuri": [[str(e), str(v)] for e, v in plan.get("randuri") or []], "text": plan.get("text", "")}


# ------------------------------------------------------------------ TV search Status of the
# search started from the web. Only one at a time, either ServiceScan, or the DVB-T2 / DAB+ satellite scan screen
# (HdsScanareFluxuri); one started from the remote control is also visible (its screen open on the TV).
_LUCRU = {"dialog": None, "fluxuri": None, "final": None, "scaner": "", "fel": "", "titlu": "", "text": "",
	"pornit": None}


def _sesiune():
	"""enigma2 session held by plugin.py (start(), at WHERE_SESSIONSTART)."""
	try:
		from . import plugin
		return getattr(plugin, "_sesiune", None)
	except Exception:
		return None


def _inStandby():
	try:
		from Screens import Standby     # with from: it works even when the package does not yet have the submodule attribute
		return Standby.inStandby is not None
	except Exception:
		return False


def _dialoguri(sesiune):
	"""Windows open on the TV: the one in front, then those below it."""
	deschise = []
	curent = getattr(sesiune, "current_dialog", None)
	if curent is not None:
		deschise.append(curent)
	for x in getattr(sesiune, "dialog_stack", None) or []:
		deschise.append(x[0] if isinstance(x, tuple) else x)
	return deschise


def _dialogScanare(sesiune):
	"""(ServiceScan window open, started from the web?) or (None, False)."""
	if sesiune is None:
		return None, False
	deschise = _dialoguri(sesiune)
	al_nostru = _LUCRU["dialog"]
	if al_nostru is not None:
		if any(d is al_nostru for d in deschise):
			return al_nostru, True
		_LUCRU["dialog"] = None
	try:
		from Screens.ServiceScan import ServiceScan
	except Exception:
		return None, False
	for d in deschise:
		# OPS9: the search for a M7 operator via FastScan (ScanerSatelit.HdsScanareOperator) is seen as ServiceScan
		if isinstance(d, ServiceScan) or getattr(d, "hdsScanareOperator", False):
			_urmareste(d)
			return d, False
	return None, False


def _urmareste(dlg):
	"""When closing the window (Exit on the TV or Stop from the web) the last state is kept, so that the
	page shows the result even after that. onClose runs before the window clears its components (Screen.doClose)."""
	if getattr(dlg, "_hds_web_urmarit", False):
		return
	try:
		dlg._hds_web_urmarit = True

		def _laInchidere():
			try:
				final = _citesteDialog(dlg)
			except Exception as eroare:
				_jurnal("starea de la inchidere: %s" % eroare)
				final = {"fel_lucru": "dvb", "gata": True}
			final.update(inchisa=True, in_curs=False)
			if not final.get("gata"):
				final.pop("reluare", None)
				final["oprita"] = True       # closed before the end (Exit on the TV or Stop from the web)
			if _LUCRU["dialog"] is dlg:
				final.update(din_web=True, scaner=_LUCRU["scaner"], fel=_LUCRU["fel"], titlu=_LUCRU["titlu"],
					text=_LUCRU["text"])
				_LUCRU["dialog"] = None
			else:
				final["din_web"] = False
			_LUCRU["final"] = final

		dlg.onClose.append(_laInchidere)
	except Exception as eroare:
		_jurnal("nu pot urmari fereastra de scanare: %s" % eroare)


def _textEticheta(dlg, nume):
	try:
		eticheta = dlg.get(nume)
		if eticheta is None:
			return ""
		text = eticheta.getText()
		return text if isinstance(text, str) else str(text or "")
	except Exception:
		return ""


def _reteaGasita(cscan):
	"""The network read from NIT at the end of the scan, as in the box on the TV (Components/ServiceScan.hdsTexteRetea:
	title, name, data, hint, translated), plus the frequencies announced by it (Components/HdsRetele.py), or None."""
	try:
		texte = cscan.hdsTexteRetea()
	except Exception:
		return None
	if not texte:
		return None
	rez = dict(texte)
	try:
		from Components import HdsRetele
		r = HdsRetele.retea(cscan.hdsReteaPrincipala()["cheie"]) or {}
		muxuri = sorted(r.get("multiplexuri") or [], key=lambda m: (m.get("f_khz") or 0))
		rez["frecvente"] = [{"mhz": "%g" % ((m.get("f_khz") or 0) / 1000.0), "mod": m.get("mod") or "",
			"sr": m.get("sr"), "tsid": m.get("tsid")} for m in muxuri]
		rez["frecvente_titlu"] = _("Frecvențe anunțate: %d") % len(muxuri)
		# short table header (units), so the table fits on the phone too
		rez["frecvente_coloane"] = ["MHz", _("Modulație"), "kS/s", "TSID"]
	except Exception:
		rez["frecvente"] = []
	return rez


def _citesteDialog(dlg):
	"""Status of a ServiceScan window: the same texts that the TV shows (its labels) and the numbers from
	Components/ServiceScan.py. Read-only: it calls nothing that changes the state (e.g. etaSeconds)."""
	if hasattr(dlg, "hdsStareWeb"):
		return dlg.hdsStareWeb()            # OPS9: ScanerSatelit.HdsScanareOperator (FastScan), same keys
	st = {
		"fel_lucru": "dvb",
		"stare_text": _textEticheta(dlg, "scan_state"),
		"timp_ramas": _textEticheta(dlg, "scan_eta"),
		"transpondere_text": _textEticheta(dlg, "scan_transponders"),
		"retea": _textEticheta(dlg, "network"),
		"transponder": _textEticheta(dlg, "transponder"),
		"trecere": _textEticheta(dlg, "pass"),
		"procent": None, "canale": None, "transpondere": None, "gata": False, "eroare": False,
	}
	rezultat = _textEticheta(dlg, "scan_result")
	st["rezultat"] = [r for r in rezultat.split("\n") if r.strip()] if rezultat else []
	# the TV with boxes (HDSatelit skin) keeps in scan_result only the rest: all text and boxes come from the screen
	try:
		if hasattr(dlg, "hdsRezultatPentruWeb"):
			st["rezultat"] = dlg.hdsRezultatPentruWeb()
		st["casete"] = dlg.hdsCifrePentruWeb() if hasattr(dlg, "hdsCifrePentruWeb") else None
	except Exception:
		st["casete"] = None
	try:
		lista = dlg.get("servicelist")
		st["ultimele"] = [str(x) for x in (getattr(lista, "list", None) or [])][-10:]
	except Exception:
		st["ultimele"] = []
	cscan = None
	try:
		cscan = dlg.get("scan")
	except Exception:
		cscan = None
	if cscan is None:
		return st
	try:
		gata = bool(cscan.isDone())
	except AttributeError:
		gata = False                # the state is set only when starting the search (CScan.doRun)
	st["gata"] = gata
	if getattr(cscan, "hdsOperatorCriteriu", None) is not None:
		st["operator"] = cscan.hdsOperatorCriteriu.get("id", "")
		st["incompleta"] = bool(gata and not (getattr(cscan, "hdsOperatorStare", None) or {}).get("complet"))
	if getattr(cscan, "hdsReluare", False):
		st.update(reluare=True, incompleta=True, reia_label=_t("Continuă"), opreste_label=_t("Oprește"),
			intrebare=st["retea"], retea="", transponder="")
	st["confirm_result"] = bool(gata and getattr(cscan, "confirmResults", False) and not cscan.confirmResolved)
	# On manual save, screen text was prepared before save. Boxes
	# already read resultLines up to date, but simple result remains on page after close.
	mesaj = getattr(cscan, "hdsSchimbareLista", "")
	if mesaj and mesaj not in st["rezultat"]:
		st["rezultat"].insert(0, mesaj)
	st["keep_label"] = _t("Keep and play")
	st["dab_dupa_terestru"] = bool(gata and getattr(dlg, "hdsDabDupaTerestru", lambda: False)())
	if st["dab_dupa_terestru"]:
		st["keep_label"] = _t("Continuă cu DAB+")
	st["discard_label"] = _t("Discard")
	st["signal_text"] = cscan.signalText() if hasattr(cscan, "signalText") else ""
	# SCN1312A: the right panel of the TV (transponder signal, count by type), same texts
	try:
		st["panou"] = dlg.hdsTextePanou() if hasattr(dlg, "hdsTextePanou") else None
	except Exception:
		st["panou"] = None
	st["eroare"] = gata and getattr(cscan, "state", None) == getattr(cscan, "Error", 4)
	if gata:
		st["retea_gasita"] = _reteaGasita(cscan)
	nucleu = getattr(cscan, "scan", None)      # cleared between passes (execEnd), so with getattr
	try:
		canale = int(getattr(cscan, "foundServices", 0) or 0)
		if not gata and nucleu is not None and not getattr(cscan, "passFinished", False):
			canale += int(nucleu.getNumServices())
		st["canale"] = canale
	except Exception:
		pass
	try:
		if gata:
			st["procent"] = 100
		elif nucleu is not None:
			st["procent"] = max(0, min(100, int(nucleu.getProgress())))
	except Exception:
		pass
	try:
		if gata:
			facute = int(cscan.tpDoneBase)
			st["transpondere"] = [facute, max(int(cscan.tpTotalBase), facute)]
		else:
			facute, total = cscan.overallCounts()
			st["transpondere"] = [int(facute), int(total)]
	except Exception:
		pass
	try:
		st["secunde_ramase"] = None if gata else cscan.etaShown
	except Exception:
		st["secunde_ramase"] = None
	return st


def _dialogFluxuri(sesiune):
	"""(DVB-T2 / DAB+ scan screen open on the TV, started from the web?) or (None, False)."""
	if sesiune is None:
		return None, False
	deschise = _dialoguri(sesiune)
	al_nostru = _LUCRU["fluxuri"]
	if al_nostru is not None:
		if any(d is al_nostru for d in deschise):
			return al_nostru, True
		_LUCRU["fluxuri"] = None
	try:
		from Screens.HdsScanareFluxuri import HdsScanareFluxuri
	except Exception:
		return None, False
	for d in deschise:
		if isinstance(d, HdsScanareFluxuri):
			_urmaresteFluxuri(d)
			return d, False
	return None, False


def _stareFluxuri(dlg):
	"""Status of the DVB-T2 / DAB+ scan screen in page form: screen face (before, in progress, end), text from
	the TV, groups and stations found (no references: the page chooses by position in the list)."""
	w = dlg.stare_web()
	fata = w.get("fata")
	return {"fel_lucru": "fluxuri", "fluxuri": w, "titlu_ecran": w.get("titlu", ""),
		"stare_text": w.get("text") or (w.get("plan") or {}).get("text", ""),
		"gata": fata in ("sfarsit", "inchis"), "in_curs": fata == "in_curs", "eroare": w.get("faza") == "esuat",
		"canale": len(w.get("posturi") or []), "procent": None, "rezultat": [],
		"text_brut": _textBrutFluxuri(dlg, fata)}


def _textBrutFluxuri(dlg, fata):
	"""Raw scan text (detector response and notes, like BLUE on the TV), only at the end. It is done
	once on the screen (json.dumps on the enigma2 thread), then given from memory at each request."""
	if fata not in ("sfarsit", "inchis"):
		return ""
	gata = getattr(dlg, "_hds_web_text_brut", None)
	if gata is not None:
		return gata
	try:
		c = getattr(dlg, "cautare", None)
		text = c.text_brut() if c is not None else ""
	except Exception as eroare:
		_jurnal("textul brut al scanarii DAB+/DVB-T2: %s" % eroare)
		return ""
	text = text if isinstance(text, str) else str(text)
	try:
		dlg._hds_web_text_brut = text
	except Exception:
		pass
	return text


def _urmaresteFluxuri(dlg):
	"""When closing the screen (selection on the TV, from the page or EXIT) the last state remains, with the choice made."""
	if getattr(dlg, "_hds_web_urmarit", False):
		return
	try:
		dlg._hds_web_urmarit = True

		def _laInchidere():
			try:
				final = _stareFluxuri(dlg)
			except Exception as eroare:
				_jurnal("starea de la inchiderea scanarii DAB+/DVB-T2: %s" % eroare)
				final = {"fel_lucru": "fluxuri", "gata": True, "fluxuri": {}}
			alegere, text = (getattr(dlg, "rezultat", None) or (None, ""))
			final.update(inchisa=True, in_curs=False, gata=True, alegere=alegere,
				rezultat=[text] if text else [], oprita=alegere in ("oprit", "renuntat"))
			if _LUCRU["fluxuri"] is dlg:
				final.update(din_web=True, scaner=_LUCRU["scaner"], fel=_LUCRU["fel"], titlu=_LUCRU["titlu"],
					text=_LUCRU["text"])
				_LUCRU["fluxuri"] = None
			else:
				final["din_web"] = False
			_LUCRU["final"] = final

		dlg.onClose.append(_laInchidere)
	except Exception as eroare:
		_jurnal("nu pot urmari ecranul scanarii DAB+/DVB-T2: %s" % eroare)


def stare():
	"""Search status, for the page: {"active": False} when there is nothing, otherwise what the TV shows."""
	sesiune = _sesiune()
	dlgf, din_web = _dialogFluxuri(sesiune)
	if dlgf is not None:
		st = _stareFluxuri(dlgf)
		st.update(activ=True, din_web=din_web, poate_opri=getattr(sesiune, "current_dialog", None) is dlgf)
		if din_web:
			st.update(scaner=_LUCRU["scaner"], fel=_LUCRU["fel"], titlu=_LUCRU["titlu"], text=_LUCRU["text"])
		else:
			st["titlu"] = st["titlu_ecran"]
		return st
	dlg, din_web = _dialogScanare(sesiune)
	if dlg is not None:
		st = _citesteDialog(dlg)
		st.update(activ=True, din_web=din_web, in_curs=not st["gata"],
			poate_opri=getattr(sesiune, "current_dialog", None) is dlg)
		if din_web:
			st.update(scaner=_LUCRU["scaner"], fel=_LUCRU["fel"], titlu=_LUCRU["titlu"], text=_LUCRU["text"])
		return st
	if _LUCRU["final"] is not None:
		st = dict(_LUCRU["final"])
		st.update(activ=False, in_curs=False, poate_opri=False)
		return st
	return {"activ": False, "in_curs": False}


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon use with _t."""
	return text


MESAJ_FARA_SCANARE = N_("Nicio scanare de canale de la pornirea receptorului.")
# /api/scan-tv for an entry hidden by the menu level: its name, the required level (Intermediate
# or Expert), the row where the level is chosen (Setup Mode) and the menu path to it (deschidePeTelevizor)
TXT_NIVEL_ASCUNS = N_("„%s” se vede numai cu nivelul de meniu %s. Îl alegi la rândul „%s”, în %s.")
NIVEL_ORICE = 99            # _entryById without the level filter (menu levels are 0, 1, 2)


def ultima():
	"""The ready-made response (JSON bytes) of the last service scan, from Components/HdsScanareUltima.py (written
	by Components/ServiceScan.py), or None when there has been no scan since the receiver booted. Read-only."""
	try:
		from Components import HdsScanareUltima
	except ImportError as eroare:
		_jurnal("rezultatul ultimei scanari: %s" % eroare)
		return None
	return HdsScanareUltima.raspuns()


def _ocupat(sesiune):
	"""Refusal text when something new cannot be started on the TV, otherwise None."""
	if sesiune is None:
		return (_t("Interfața web nu are încă legătura cu ecranul receptorului. Așteaptă pornirea completă a "
			"receptorului sau repornește-l, apoi încearcă din nou."))
	if _inStandby():
		return _t("Receptorul este în standby. Pornește-l din telecomandă, apoi încearcă din nou.")
	dlgf, _din_web = _dialogFluxuri(sesiune)
	if dlgf is not None:
		if dlgf.fata == "sfarsit":
			return (_t("Pe televizor e deschis rezultatul scanării DAB+ sau DVB-T2. Alege acolo sau în pagină ce "
				"pornești sau întoarce-te la canalul tău, apoi pornește căutarea nouă."))
		return _t("O scanare DAB+ sau DVB-T2 e deschisă pe televizor. Așteaptă să se termine sau oprește-o.")
	dlg, _din_web = _dialogScanare(sesiune)
	if dlg is not None:
		gata = _gataDialog(dlg)
		if gata:
			return (_t("Pe televizor e încă deschis rezultatul căutării de dinainte. Închide-l (butonul din pagină sau "
				"tasta Exit), apoi pornește căutarea nouă."))
		return _t("O căutare e deja în curs pe receptor. Așteaptă să se termine sau oprește-o.")
	return None


def _gataDialog(dlg):
	"""The search from the window has finished (ServiceScan: CScan.isDone; FastScan: hdsStareWeb)."""
	try:
		if hasattr(dlg, "hdsStareWeb"):
			return bool(dlg.hdsStareWeb().get("gata"))
		return bool(dlg.get("scan") is not None and dlg["scan"].isDone())
	except Exception:
		return False


def _salveazaConfigSatelit(S, fel, v):
	"""Like the screen on the TV for Green (_write_config): the last values remain for next time, both on
	the TV and on the page."""
	c = S._citeste_config()
	c.pop("tip", None)
	for cheie in list(c.keys()):
		if cheie in v and cheie not in ("operator", "operator_dvbt2", "operator_dab", "pozitii"):
			c[cheie] = str(v[cheie])
	if fel in S.CAMP_OPERATOR and v.get("operator"):
		c[S.CAMP_OPERATOR[fel]] = str(v["operator"])
	c["fel"] = fel
	if fel == "mai_multi":
		c["pozitii"] = ",".join(str(p) for p in v.get("pozitii") or [])
	S._scrie_config(c)
	# The scanner also sees pending writes. The file alone may still contain the previous choice.
	current = S._citeste_config()
	return all(current.get(k) == str(x) for k, x in c.items())


def _salveazaConfigCabluTerestru(scaner, M, fel, v):
	import Screens.ScanerCablu as C
	clasa = _clasaEcran(scaner, M)
	c = C.citeste_config(clasa.CALE_CONFIG, M.config_implicit())
	for cheie in list(c.keys()):
		if cheie in v:
			c[cheie] = str(v[cheie])
	c["fel"] = fel
	# search started from the page with an operator = user's choice (like _on_change on the TV): it no longer moves
	if fel == "operator" and "operator_ales" in c:
		c["operator_ales"] = "1"
	C.scrie_config(clasa.CALE_CONFIG, c, clasa.ANTET_CONFIG)
	return C.citeste_config(clasa.CALE_CONFIG, dict.fromkeys(c)) == {k: str(x) for k, x in c.items()}


# The order of a tab's choices remains valid even when reading the lists ends in reverse.
# The identifier is only for ordering, with no authentication role.
_PARAMETRI_VERSIUNI = {}
MAX_FILE_PARAMETRI = 128


def _versiuneParametri(client, versiune):
	if not isinstance(client, str) or not 8 <= len(client) <= 64 or not client.isascii() or not client.isalnum():
		return False
	try:
		numar = int(versiune)
	except (ValueError, TypeError):
		return False
	if not 0 < numar <= 9007199254740991:
		return False
	if numar <= _PARAMETRI_VERSIUNI.get(client, 0):
		return None
	if client not in _PARAMETRI_VERSIUNI and len(_PARAMETRI_VERSIUNI) >= MAX_FILE_PARAMETRI:
		_PARAMETRI_VERSIUNI.pop(next(iter(_PARAMETRI_VERSIUNI)))
	_PARAMETRI_VERSIUNI[client] = numar
	return numar


def salveazaParametrii(scaner, fel, cerere, client=None, versiune=None):
	"""Keep only valid form values. Do not open the screen and do not take the tuner."""
	if client is not None and _PARAMETRI_VERSIUNI.get(client) != versiune:
		return {"result": True, "depasit": True}
	M = _modulScaner(scaner)
	if M is None:
		return {"result": False, "message": _t("Scaner necunoscut: %s.") % scaner}
	feluri = [f for f, _n in M.FELURI] if scaner == "satelit" else list(M.FELURI)
	if fel not in feluri:
		return {"result": False, "message": _t("Fel de scanare necunoscut: %s.") % fel}
	if scaner == "satelit":
		v = _valoriSatelit(M, fel, cerere)
		campuri, _info = _campuriSatelit(M, fel, v)
		rez = M.pregateste(fel, _valoriPregateste(M, fel, v))
	else:
		v = _valoriCabluTerestru(scaner, M, fel, cerere)
		campuri = _campuriCabluTerestru(M, fel, v)
		rez = M.pregateste(fel, v)
	if rez.get("eroare") or rez.get("de_ales"):
		return {"result": False, "message": rez.get("eroare") or rez.get("text", "")}
	if scaner == "satelit" and fel == "manual":
		# Keep the values that validation has normalized, not the old codes from the request.
		tp = rez["transpondere"][0]
		for camp, parametru in (("sistem", "system"), ("pol", "polarisation"), ("fec", "fec"),
			("mod", "modulation"), ("rolloff", "rolloff"), ("pilot", "pilot"), ("inversare", "inversion"),
			("pls_mod", "pls_mode"), ("pls_cod", "pls_code")):
			if parametru in tp:
				v[camp] = str(tp[parametru])
	# Hidden parameters of another type remain as the user left them, even if a request sends them.
	valori = {c["cheie"]: v[c["cheie"]] for c in campuri if c["cheie"] in v}
	if scaner == "satelit":
		pastrat = _salveazaConfigSatelit(M, fel, valori)
	else:
		pastrat = _salveazaConfigCabluTerestru(scaner, M, fel, valori)
	if not pastrat:
		return {"result": False, "message": _t("Nu se poate scrie fișierul cu parametri.")}
	return {"result": True}


def _pornesteFluxuri(S, sesiune, rez):
	"""DVB-T2 / DAB+ via satellite, after confirmation from the page: the scan screen opens on the TV with the search
	started ("in progress" face). -> None or the refusal text."""
	try:
		from Screens.HdsScanareFluxuri import HdsScanareFluxuri
		dlg = sesiune.open(HdsScanareFluxuri, rez, True)
	except Exception as eroare:
		_jurnal("ecranul scanarii DAB+/DVB-T2 nu s-a deschis: %s" % eroare)
		return _t("Ecranul scanării nu s-a deschis pe televizor (%s). Încearcă din nou.") % eroare
	if dlg is None:
		return _t("Ecranul scanării nu s-a deschis pe televizor. Detalii în jurnalul receptorului.")
	_LUCRU["fluxuri"] = dlg
	_urmaresteFluxuri(dlg)
	return None


def fluxuri(actiune, post=None):
	"""Choice from the page for the DVB-T2 / DAB+ scan screen on the TV: "listen" (station with number
	`post` from the found list; antenna remains on the scanned satellite), "back" (previous channel), "din_nou"
	(same scan again) or "start" ("before" face opened from the remote). Like the keys on the TV."""
	sesiune = _sesiune()
	dlg, _din_web = _dialogFluxuri(sesiune)
	if dlg is None:
		return {"result": False, "message": _t("Nicio scanare DAB+ sau DVB-T2 nu e deschisă pe televizor."),
			"stare": stare()}
	if getattr(sesiune, "current_dialog", None) is not dlg:
		return {"result": False, "message": (_t("Pe televizor e deschisă altă fereastră peste scanare. Închide-o întâi "
			"(tasta EXIT), apoi încearcă din nou.")), "stare": stare()}
	try:
		if actiune == "asculta" and dlg.fata == "sfarsit":
			try:
				index = int(post)
			except (TypeError, ValueError):
				index = -1
			ok, motiv = dlg.asculta(index)
			return {"result": bool(ok), "message": _t("Pornit pe televizor.") if ok else (motiv or ""),
				"stare": stare()}
		if actiune == "inapoi" and dlg.fata == "sfarsit":
			dlg.inapoi()
			return {"result": True, "message": _t("Canalul de dinainte pornește pe televizor."), "stare": stare()}
		if actiune == "din_nou" and dlg.fata == "sfarsit":
			dlg.din_nou()
			return {"result": True, "message": _t("Scanarea a pornit din nou pe televizor."), "stare": stare()}
		if actiune == "porneste" and dlg.fata == "inainte":
			dlg.porneste()
			return {"result": True, "message": _t("Scanarea a pornit pe televizor."), "stare": stare()}
	except Exception as eroare:
		_jurnal("alegerea %s la scanarea DAB+/DVB-T2: %s" % (actiune, eroare))
		return {"result": False, "message": _t("Pe receptor a apărut o eroare: %s") % eroare, "stare": stare()}
	return {"result": False, "message": _t("Acum nu se poate face asta: ecranul de pe televizor e la alt pas."),
		"stare": stare()}


def porneste(scaner, fel, cerere=None, confirmat=False):
	"""Starts the chosen scan type on the TV, with the given values. Same path as Green in the screen: prepare(), then
	ServiceScan (or CautareFluxuri for DVB-T2 and DAB+ via satellite). Two responses require another step from the page:
	"question" (DVB-T2 that the kernel does not know yet: it starts only with confirmed)
	and "de_ales" (DVB-S2 without FEC: modulation and FEC are chosen, then sent again)."""
	M = _modulScaner(scaner)
	if M is None:
		return {"result": False, "message": _t("Scaner necunoscut: %s.") % scaner}
	feluri = [f for f, _n in M.FELURI] if scaner == "satelit" else list(M.FELURI)
	if fel not in feluri:
		return {"result": False, "message": _t("Felul de scanare „%s” nu există la %s.") % (fel, scaner)}
	sesiune = _sesiune()
	refuz = _ocupat(sesiune)
	if refuz:
		return {"result": False, "message": refuz, "stare": stare()}
	if scaner == "satelit":
		v = _valoriSatelit(M, fel, cerere)
		_campuriSatelit(M, fel, v)          # same normalizations as in the screen (satellite, transponder, operator)
		rez = M.pregateste(fel, _valoriPregateste(M, fel, v))
	else:
		v = _valoriCabluTerestru(scaner, M, fel, cerere)
		_campuriCabluTerestru(M, fel, v)
		rez = M.pregateste(fel, v)
	if rez.get("eroare"):
		return {"result": False, "message": rez["eroare"]}
	if rez.get("de_ales"):
		return {"result": False, "message": rez.get("text", ""),
			"de_ales": [{"text": text, "mod": str(mf[0]), "fec": str(mf[1])} for text, mf in rez["de_ales"]]}
	if rez.get("intrebare") and not confirmat:
		return {"result": False, "message": rez.get("text", ""), "intrebare": rez["intrebare"]}
	if "hdscomun" in rez and not confirmat:
		# DVB-T2 / DAB+: first the plan (where the antenna rotates and how long it takes), like on the TV, then confirmation
		plan = _planFluxuri(M, rez) or {"randuri": [], "text": rez.get("text", "")}
		return {"result": False, "message": rez.get("text", ""), "intrebare": plan["text"], "plan": plan["randuri"],
			"buton_da": _t("Pornește scanarea")}
	_LUCRU.update(scaner=scaner, fel=fel, titlu=_numeFel(scaner, fel), text=rez.get("text", ""),
		pornit=time.time(), final=None, fluxuri=None)
	if "hdscomun" in rez:
		eroare = _pornesteFluxuri(M, sesiune, rez)
		if eroare:
			return {"result": False, "message": eroare}
		_salveazaConfigSatelit(M, fel, v)
		return {"result": True, "message": rez.get("text", ""), "stare": stare()}
	try:
		if scaner == "satelit":
			for tp in rez["transpondere"]:
				motiv = M.motiv_refuz(tp)      # final gate, like ScanerSatelit._starts
				if motiv:
					return {"result": False, "message": _t("Transponderul %s nu poate fi căutat: %s.") % (
						M._descriere_tp(tp), motiv)}
			from enigma import eDVBFrontendParametersSatellite
			lista = [{"transponders": [M.in_parametri(eDVBFrontendParametersSatellite, tp) for tp in rez["transpondere"]],
				"feid": rez["slot"], "flags": rez["flags"], "hds_fel": "satelit/%s" % fel}]   # the type, for /api/scan-latest
			if fel in ("manual", "transponder") and v.get("buchet_satelit") == "1":
				lista[0]["hds_buchet_satelit"] = True
			if "hds_operator" in rez:
				lista[0]["hds_operator"] = rez["hds_operator"]
			# with motor, multiple satellites in a row: one pass per satellite, like on the TV (ScanerMaiMultiSateliti)
			if fel == "mai_multi" and hasattr(M, "treceri_pe_satelit") and M.roteste(M._nimmanager(), rez["slot"]):
				treceri = M.treceri_pe_satelit(lista[0]["transponders"], rez["slot"], rez["flags"], lista[0]["hds_fel"])
				if len(treceri) > 1:
					lista = treceri
		else:
			lista = M.cerere_scanare(rez)
		if scaner == "satelit" and "fastscan" in rez:
			# OPS9: M7 operators via their FastScan tables, same screen as from the remote
			dlg = sesiune.open(M.HdsScanareOperator, rez)
		else:
			from Screens.ServiceScan import ServiceScan
			dlg = sesiune.open(ServiceScan, lista)
	except Exception as eroare:
		# Session.open fails if the TV is right between two windows (in_exec false); it can be tried again
		_jurnal("ServiceScan nu s-a deschis: %s" % eroare)
		return {"result": False, "message": _t("Ecranul de căutare nu s-a deschis pe televizor (%s). Încearcă din "
			"nou.") % eroare}
	if dlg is None:
		return {"result": False, "message": _t("Ecranul de căutare nu s-a deschis pe televizor. Detalii în jurnalul "
			"receptorului.")}
	_LUCRU["dialog"] = dlg
	_urmareste(dlg)
	try:
		if scaner == "satelit":
			_salveazaConfigSatelit(M, fel, v)
		else:
			_salveazaConfigCabluTerestru(scaner, M, fel, v)
	except Exception as eroare:
		_jurnal("ultimele valori nu s-au salvat: %s" % eroare)
	_jurnal("cautare pornita din web: %s/%s" % (scaner, fel))
	return {"result": True, "message": rez.get("text", ""), "stare": stare()}


def opreste(keep=False, alegere=""):
	"""Stops the search (or closes the result left on the TV), like the Exit key in ServiceScan. During
	DVB-T2 / DAB+ scan: it stops it, and at the end it means "Back to my channel" (same thing as EXIT on the
	TV, where it is written on the red key)."""
	sesiune = _sesiune()
	dlgf, _din_web = _dialogFluxuri(sesiune)
	if alegere and dlgf is not None:
		return {"result": False, "stare": stare()}
	if dlgf is not None:
		if getattr(sesiune, "current_dialog", None) is not dlgf:
			return {"result": False, "message": (_t("Pe televizor e deschisă altă fereastră peste scanare. Închide-o "
				"întâi (tasta EXIT), apoi încearcă din nou.")), "stare": stare()}
		fata = dlgf.fata
		try:
			dlgf.iesire()
		except Exception as eroare:
			_jurnal("oprirea scanarii DAB+/DVB-T2: %s" % eroare)
			return {"result": False, "message": _t("Scanarea nu s-a oprit (%s).") % eroare, "stare": stare()}
		if fata == "in_curs":
			text = _t("Scanarea s-a oprit. Canalul de dinainte pornește din nou.")
		elif fata == "sfarsit":
			text = _t("Canalul de dinainte pornește pe televizor.")
		else:
			text = _t("Scanarea nu a pornit.")
		return {"result": True, "message": text, "stare": stare()}
	dlg, _din_web = _dialogScanare(sesiune)
	if dlg is None:
		return {"result": False, "message": _t("Nicio căutare deschisă pe televizor."), "stare": stare()}
	if getattr(sesiune, "current_dialog", None) is not dlg:
		# Session.close requires the window to be the one in front; otherwise it would close only when the one above exits
		return {"result": False, "message": (_t("Pe televizor e deschisă altă fereastră peste căutare. Închide-o "
			"întâi (tasta Exit), apoi încearcă din nou.")), "stare": stare()}
	gata = _gataDialog(dlg)
	mesaj_lista = ""
	try:
		cscan = dlg.get("scan")
		if alegere:
			if not getattr(cscan, "hdsReluare", False) or alegere not in ("reia", "renunta"):
				return {"result": False, "stare": stare()}
			if alegere == "reia":
				dlg.ok()
				return {"result": True, "message": "", "stare": stare()}
			dlg.cancel()
		elif not gata and keep:
			return {"result": False, "message": _t("The scan is still running."), "stare": stare()}
		elif not gata and hasattr(cscan, "hdsIntrerupe"):
			if not cscan.hdsReluare:
				dlg.cancel()
			return {"result": True, "message": "", "stare": stare()}
		elif cscan is not None and getattr(cscan, "confirmResults", False):
			if keep:
				if dlg.ok() is False:
					return {"result": False, "message": _t("The scan results could not be saved. Please try again."), "stare": stare()}
				mesaj_lista = getattr(cscan, "hdsSchimbareLista", "")
			else:
				dlg.cancel()
		else:
			if keep and gata and hasattr(dlg, "hdsDabDupaTerestru"):
				dlg.ok()
			else:
				dlg.close()
	except Exception as eroare:
		_jurnal("inchiderea ferestrei de scanare: %s" % eroare)
		return {"result": False, "message": _t("Fereastra de căutare nu s-a închis (%s).") % eroare, "stare": stare()}
	return {"result": True, "message": mesaj_lista or (_t("Rezultatul s-a închis pe televizor.") if gata else _t("Căutarea s-a oprit.")),
		"stare": stare()}


def _nivelIntrare(nod):
	try:
		return int(nod.get("level", 0))
	except (TypeError, ValueError):
		return 0


def _mesajNivel(nod, nivel_cerut):
	"""The entry exists, but the user's menu level hides it (page opened with another level, a saved link): its name,
	the required level and where the level is chosen, with the name from the TV (Setup Mode row in the
	usage_setup screen, level names from Components/UsageConfig.py)."""
	nume = _t(nod.get("text") or "") or (nod.get("entryID") or "")
	nume_nivel = _t("Expert") if nivel_cerut >= 2 else _t("Intermediate")
	try:
		from .meniu_web import drumText
		drum = drumText("usage_setup")
	except Exception:
		drum = _t("Meniu")
	return _t(TXT_NIVEL_ASCUNS) % (nume, nume_nivel, _t("Setup Mode"), drum)


def deschidePeTelevizor(id_intrare):
	"""Opens the screen of an entry from the two sections on the TV (Tuner settings, LNB configuration, ...). Only entries
	from menu.xml, after entryID; the module, screen and arguments come from menu.xml, not from the request. An entry
	hidden by the user's menu level does not open, and the response tells the level and where it is chosen; one hidden by
	requires= (receiver does not have the function) or non-existent receives the response below."""
	nod, sectiune = _intrareDupaId(id_intrare, NIVEL_ORICE)
	if nod is None:
		return {"result": False, "message": _t("Intrarea „%s” nu e în secțiunile de scanare și antenă.") % id_intrare}
	nivel_cerut = _nivelIntrare(nod)
	if nivel_cerut > _nivelUtilizator():
		return {"result": False, "message": _mesajNivel(nod, nivel_cerut)}
	tinta = _tinta(nod)
	if not _seDeschidePeTelevizor(tinta):
		return {"result": False, "message": _t("Această intrare se deschide numai din telecomandă.")}
	sesiune = _sesiune()
	refuz = _ocupat(sesiune)
	if refuz:
		return {"result": False, "message": refuz}
	salveaza = bool(sectiune is not None and sectiune.get("flushConfigOnClose"))

	def _laIesire(*_rezultat):
		# the menu node saves settings on exit (flushConfigOnClose); opened from the web, the same
		if salveaza:
			try:
				from Components.config import configfile
				configfile.save()
			except Exception as eroare:
				_jurnal("salvarea setarilor dupa %s: %s" % (id_intrare, eroare))

	try:
		import importlib
		modul = importlib.import_module("Screens." + tinta["modul"])
		ecran = getattr(modul, tinta["ecran"])
		dlg = sesiune.openWithCallback(_laIesire, ecran, *tinta["argumente"])
	except Exception as eroare:
		_jurnal("deschiderea %s pe televizor: %s" % (id_intrare, eroare))
		return {"result": False, "message": _t("Ecranul nu s-a deschis pe televizor (%s).") % eroare}
	if dlg is None:
		return {"result": False, "message": _t("Ecranul nu s-a deschis pe televizor. Detalii în jurnalul "
			"receptorului.")}
	return {"result": True, "message": _t("S-a deschis pe televizor: %s.") % _t(nod.get("text") or "")}


# ------------------------------------------------------------------ antenna (read-only)
def _valoareConfig(sectiune, nume, implicit=None):
	try:
		return getattr(sectiune, nume).value
	except Exception:
		return implicit


# the type from Components/HdsLnb.py -> its value advanced.lnb[k].lof, as in the card
_FEL_DIN_TIP = {"universal": "universal_lnb", "banda_c": "c_band", "banda_c_5750": "c_band_5750",
	"unicable": "unicable"}


def _lnbDinModel(slot):
	"""LNBs of the tuner from Components/HdsLnb.py (same reading as "LNB Configuration"), with "all satellites"
	(sat[3601..3604] to LNB 33..36, grouping from updateAdvanced) included: after
	a pass in advanced mode with motor, satellites do not have a specific LNB, and the reading below found nothing."""
	from Components import HdsLnb
	rez = []
	for l in HdsLnb.citeste(slot)["lnburi"]:
		intrare = {"numar": l["numar"], "fel": _FEL_DIN_TIP.get(l["tip"], "user_defined"), "sateliti": list(l["sateliti"]),
			"toti": bool(l["toti"]), "lof_jos": l["lofl"], "lof_sus": l["lofh"], "prag": l["prag"]}
		if l["tip"] in ("banda_c", "banda_c_5750"):
			intrare["prag"] = None
		rez.append(intrare)
	return rez


def _lnbTuner(cfg, mod, pozitii, slot=None):
	"""The LNB as the kernel sees it: in simple mode it is always universal (NimManager.addLNBSimple); in advanced
	mode, the LNBs from Components/HdsLnb.py (with "all satellites"), otherwise the LNB of each satellite, from
	config.Nims[n].advanced."""
	if mod == "simple":
		return [dict(LNB_UNIVERSAL, fel="universal_lnb", sateliti=[])]
	if mod != "advanced":
		return []
	if slot is not None:
		try:
			din_model = _lnbDinModel(slot)
			if din_model:
				return din_model
		except Exception as eroare:
			_jurnal("LNB-urile tunerului %s: %s" % (slot, eroare))
	pe_lnb = {}
	for p in pozitii:
		try:
			numar = int(cfg.advanced.sat[p].lnb.value)
		except Exception:
			continue
		if numar:
			pe_lnb.setdefault(numar, []).append(p)
	rez = []
	for numar in sorted(pe_lnb):
		try:
			lnb = cfg.advanced.lnb[numar]
		except Exception:
			continue
		fel = _valoareConfig(lnb, "lof", "")
		intrare = {"numar": numar, "fel": fel, "sateliti": pe_lnb[numar]}
		if fel == "universal_lnb":
			intrare.update(LNB_UNIVERSAL)
		elif fel == "c_band":
			intrare.update(lof_jos=5150, lof_sus=5150, prag=None)
		elif fel == "c_band_5750":
			intrare.update(lof_jos=5750, lof_sus=5750, prag=None)
		elif fel == "user_defined":
			intrare.update(lof_jos=_valoareConfig(lnb, "lofl"), lof_sus=_valoareConfig(lnb, "lofh"),
				prag=_valoareConfig(lnb, "threshold"))
		rez.append(intrare)
	return rez


def _coordonateUsals(cfg):
	try:
		lat = float(cfg.latitude.float)
		lon = float(cfg.longitude.float)
	except Exception:
		return None
	if _valoareConfig(cfg, "latitudeOrientation", "north") != "north":
		lat = -lat
	if _valoareConfig(cfg, "longitudeOrientation", "east") != "east":
		lon = -lon
	return {"latitudine": round(lat, 3), "longitudine": round(lon, 3)}


def _tunere():
	from Components.NimManager import nimmanager
	try:
		from Components.config import config
		nims = config.Nims
	except Exception:
		nims = None
	from Screens.ScanerSatelit import text_pozitie
	tunere = []
	for n in getattr(nimmanager, "nim_slots", []) or []:
		t = {"slot": n.slot, "litera": chr(ord("A") + n.slot), "descriere": "", "mod": "",
			"satelit": False, "cablu": False, "terestru": False, "atsc": False}
		try:
			t["descriere"] = n.friendly_full_description
		except Exception:
			pass
		try:
			t["mod"] = n.config_mode
		except Exception:
			pass
		for cheie, tip in (("satelit", "DVB-S"), ("cablu", "DVB-C"), ("terestru", "DVB-T"), ("atsc", "ATSC")):
			try:
				t[cheie] = bool(n.isCompatible(tip))
			except Exception:
				pass
		# combined DVB-T2/C tuner: what is connected to it (Components/NimManager.py: hds_fel), chosen like on the TV
		if getattr(n, "isMultiType", lambda: False)():
			from Components.NimManager import hdsAjutorTipTuner
			element = n.config.multiType
			t["tip"] = element.value
			t["tip_alegeri"] = [{"valoare": v, "text": d} for v, d in element.choices.choices]
			ajutor = hdsAjutorTipTuner(nimmanager, n)
			if ajutor:
				t["ajutor_tip"] = ajutor
		if getattr(n, "isFBCLink", lambda: False)():
			from Components.NimManager import hdsAlegeriModTuner, hdsTinteleFbc, hdsEroareFbc
			t["mod_alegeri"] = [{"valoare": v, "text": d} for v, d in hdsAlegeriModTuner(nimmanager, n.slot).items()]
			t["intrari_fbc"] = [{"valoare": str(v), "text": nimmanager.getNimDescription(v)} for v in hdsTinteleFbc(nimmanager, n.slot)]
			t["intrare_fbc"] = n.config.connectedTo.value
			t["eroare_fbc"] = hdsEroareFbc(nimmanager, n.slot)
		elif t["satelit"] and "tip_alegeri" in t:
			modes = _moduriSatelitCombinat(n)
			if modes:
				t["mod_alegeri"] = [{"valoare": v, "text": d} for v, d in modes]
		fel = _felCombinat(nims, n.slot)
		if fel is not None:
			t["combinat"] = True
			t["legat"] = fel.value
			t["legat_text"] = fel.getText()
			t["legat_alegeri"] = [{"valoare": v, "text": d} for v, d in fel.choices.choices]
		if t["satelit"]:
			try:
				sateliti = [(x[0], x[1]) for x in nimmanager.getSatListForNim(n.slot) or []]
			except Exception:
				sateliti = []
			try:
				t["motor"] = bool(nimmanager.getRotorSatListForNim(n.slot))
			except Exception:
				t["motor"] = False
			t["sateliti"] = [{"pozitie": p, "text": text_pozitie(p), "nume": nume} for p, nume in sateliti]
			cfg = None
			try:
				cfg = nims[n.slot]
			except Exception:
				cfg = None
			if cfg is not None:
				t["diseqc"] = _valoareConfig(cfg, "diseqcMode", "") if t["mod"] == "simple" else ""
				try:
					from Screens.Satconfig import hdsDateAntenaSimpla
				except ImportError:
					t["simplu"] = None
				else:
					t["simplu"] = hdsDateAntenaSimpla(n)
				try:
					from Components import HdsProbaPorturi
					t['proba_porturi'] = HdsProbaPorturi.text(n.slot)
				except ImportError:
					pass
				if t["mod"] in ("equal", "loopthrough", "satposdepends"):
					# letter of the connected tuner, for any number of tuners (Vu+ Ultimo 4K: E..H), like Satconfig.literaTunerLegat
					try:
						spre = int(_valoareConfig(cfg, "connectedTo", ""))
					except Exception:
						spre = -1
					t["legat_de"] = chr(ord("A") + spre) if 0 <= spre < len(getattr(nimmanager, "nim_slots", []) or []) else "?"
				if t["mod"] == "simple" and t["diseqc"] == "positioner" and _locStabilit():
					t["usals"] = _coordonateUsals(cfg)
					if t["usals"]:
						# written by the receiver, like on the TV (Components/HdsGrade.py): "45,300 N, 23,270 E"
						from Components import HdsGrade
						t["usals_text"] = HdsGrade.coordonate(t["usals"]["latitudine"], t["usals"]["longitudine"], 3)
				if _cereLoculAcum(n.slot):
					# pair of the window from Tuner Settings (Satconfig.hdsCereLocul): USALS motor without antenna location
					t["loc_nestabilit"] = True
				t["lnb"] = _lnbTuner(cfg, t["mod"], [p for p, _n in sateliti], n.slot)
			try:
				from Components import HdsLnb
				m = HdsLnb.citeste(n.slot, nimmanager)
				t["satelit_fix_alegeri"] = HdsLnb.alegeriSatelitFix(m, nimmanager)
				if t["satelit_fix_alegeri"]:
					t["satelit_fix"] = str(m["lnburi"][0]["sateliti"][0])
			except Exception:
				pass
		tunere.append(t)
	# tuner B starts by itself if it has signal (Components/HdsTunerB.py): same state as the row from Tuner Settings
	try:
		from Components import HdsTunerB
		auto = HdsTunerB.stare()
	except Exception:
		auto = None
	for t in tunere:
		if auto and t["slot"] == auto["slot"]:
			t["auto"] = {"text": auto["text_web"], "proba": auto["ok"] == "proba" and not auto["acum"]}
	# Vu+ 4K with FBC (Components/HdsFbcMutare.py): its B settings moved by themselves to A after 0.7.4, or what to do when
	# the receiver could not prove which jack the antenna is in; same text as the message on the TV
	try:
		from Components import HdsFbcMutare
		fbc = HdsFbcMutare.stare_web()
	except Exception:
		fbc = {}
	for t in tunere:
		if t["slot"] in fbc:
			t["fbc"] = fbc[t["slot"]]
	return tunere


def probaTunerB():
	"""Queue the same standby check as the tuner setup screen."""
	from Components import HdsTunerB
	motiv = HdsTunerB.incearca_proba1(de_om=True)
	if motiv:
		return {"result": False, "message": motiv}
	return {"result": True}


def _moduriSatelitCombinat(n):
	"""Allow a secondary switchable input to enter simple dish setup from the web."""
	if (not getattr(n, "hds_usb_split", False) or not n.isCompatible("DVB-S") or n.isFBCLink()
			or n.config_mode not in ("nothing", "simple")):
		return []
	mode = n.config.configMode
	return [(v, mode.description[v]) for v in ("nothing", "simple") if v in mode.choices]


def _felCombinat(nims, slot):
	"""Only expose the stored antenna/cable preference while that input is active."""
	try:
		from Components.config import ConfigSelection
		fel = getattr(nims[slot], "hds_fel", None)
		if fel is not None and hasattr(nims[slot], "multiType"):
			from Components.NimManager import nimmanager
			nim = nimmanager.nim_slots[slot]
			if not (nim.isCompatible("DVB-C") and nim.isCompatible("DVB-T")):
				return None
	except Exception:
		return None
	return fel if isinstance(fel, ConfigSelection) else None


def _discContractTuner(cale, text):
	"""Worker: atomic settings write and readback, with no Enigma2 objects."""
	from Components.config import _scrieSigur, _octetiSetari, _canalDinBaza
	tinta = os.path.realpath(cale)
	try:
		with open(cale, "rb") as f:
			baza = f.read()
	except FileNotFoundError:
		baza = None
	text = _canalDinBaza(text, (baza or b"").decode("utf-8", "surrogateescape"))
	data = _octetiSetari(text)
	if not _scrieSigur(cale, data):
		raise OSError("Tuner settings write failed")
	try:
		with open(cale, "rb") as f:
			if f.read() != data:
				raise OSError("Tuner settings verification failed")
	except Exception:
		# Restore only our own bytes, never a file replaced by somebody else.
		with open(cale, "rb") as f:
			actual = f.read()
		if os.path.realpath(cale) == tinta and actual == data:
			if baza is None:
				os.unlink(tinta)
			elif not _scrieSigur(cale, baza):
				raise OSError("Tuner settings rollback failed")
		raise
	return text


def seteazaContractTuner(slot, cerere):
	"""Apply on main; return a Deferred for verified settings IO on a worker."""
	from Components import NimManager as N
	from Components import config as C
	from twisted.internet.defer import Deferred
	from twisted.internet.threads import deferToThread
	configfile = C.configfile
	if sum(k in cerere for k in ("preferat", "tip", "mod", "simplu")) != 1:
		return {"result": False, "message": _t("Alege o conectare valabilă a antenei.")}
	preferat = "preferat" in cerere
	if not preferat and hasattr(N, 'hdsFbcOcupat') and N.hdsFbcOcupat():
		return {"result": False, "message": _t('Oprește redarea și înregistrările FBC înainte de schimbarea tunerelor.')}
	try:
		if not preferat:
			slot = int(slot)
			if slot < 0:
				raise ValueError()
			n = N.nimmanager.nim_slots[slot]
	except (TypeError, ValueError, IndexError):
		return {"result": False, "message": _t("Tunerul nu e dat.")}
	# TV edits and web writes must not replace one another's pending choices.
	if any(type(d).__name__ == "NimSetup" for d in _dialoguri(_sesiune())):
		return {"result": False, "message": _t("Închide întâi setările tunerului de pe televizor.")}
	elements = []
	tip = cerere.get("tip")
	simplu = cerere.get("simplu")
	if preferat:
		element = N.hdsConfigTunerPreferat(N.nimmanager)
		elements = [element]
	elif tip is not None:
		if not n.isMultiType() or tip not in n.config.multiType.choices:
			return {"result": False, "message": _t("Tip de tuner necunoscut.")}
		elements = [n.config.multiType]
	elif simplu is not None:
		from Screens.Satconfig import NimSetup, hdsDateAntenaSimpla, hdsPorturiSimple
		date = hdsDateAntenaSimpla(n)
		if not date or simplu not in [x["valoare"] for x in date["alegeri"]]:
			return {"result": False, "message": _t("Alege o conectare valabilă a antenei.")}
		if cerere.get("anterior") != date["anterior"]:
			return {"result": False, "message": _t("Setarea tunerului s-a schimbat între timp. Reîncarcă pagina.")}
		elements = [n.config.diseqcMode]
		neighbors = {}
		for p in hdsPorturiSimple(simplu):
			element = getattr(n.config, "diseqc" + p)
			if cerere.get("port_" + p) not in element.choices:
				return {"result": False, "message": _t("Alege un satelit valabil pentru fiecare port.")}
			position = cerere["port_" + p]
			neighbor = N.hdsNeighbor(n.config, p)
			value = cerere.get("vecin_" + p, neighbor.value if position == element.value else "3601")
			if value != "3601" and value not in dict(N.hdsNeighborChoices(element, position)):
				return {"result": False, "message": _t("Alege un satelit valabil pentru fiecare port.")}
			neighbors[p] = value
			elements.extend((element, neighbor))
		mesaj = NimSetup.hdsAvertizarePorturi(simplu, {p: cerere["port_" + p] for p in hdsPorturiSimple(simplu)})
		if mesaj and cerere.get("confirma_porturi") != "1":
			return {"result": False, "confirma_porturi": True, "message": mesaj}
	elif not n.isFBCLink():
		if ("intrare" in cerere or "intrare_anterioara" in cerere
				or cerere.get("mod") not in dict(_moduriSatelitCombinat(n))):
			return {"result": False, "message": _t("Alege o conectare valabilă a antenei.")}
		elements = [n.config.configMode]
	else:
		if cerere.get("mod") not in N.hdsAlegeriModTuner(N.nimmanager, slot):
			return {"result": False, "message": _t("Alege un mod valabil pentru acest tuner FBC.")}
		elements = [n.config.configMode, n.config.connectedTo]
	if simplu is None and "anterior" in cerere and cerere["anterior"] != elements[0].value:
		return {"result": False, "message": _t("Setarea tunerului s-a schimbat între timp. Reîncarcă pagina.")}
	if not preferat and "intrare_anterioara" in cerere and cerere["intrare_anterioara"] != n.config.connectedTo.value:
		return {"result": False, "message": _t("Setarea tunerului s-a schimbat între timp. Reîncarcă pagina.")}
	old = [(e, e.value, e.saved_value) for e in elements]
	fortat = [None]  # Previous save_forced of the type (NimManager.hdsTipSalvatDeOm), for return
	try:
		tranzactie = C.TranzactieSetari()
	except RuntimeError:
		return {"result": False, "message": _t("Setările se salvează acum. Încearcă din nou după terminare.")}
	N.nimmanager.hdsContractTunerActiv = True
	rez = Deferred()
	def revenire(mesaj=None):
		try:
			for e, value, saved in old:
				e.saved_value = saved
				e.value = value
			if fortat[0] is not None:
				n.config.multiType.save_forced = fortat[0]
				if getattr(n, "hds_usb_split", False) and tip != old[0][1]:
					N.hdsSwapUsbModes(n)
			if preferat:
				pass  # The preference applies only after confirming the save.
			elif tip is not None:
				N.hdsAplicaTipTuner(N.nimmanager, slot, old[0][1])
			else:
				N.nimmanager.sec.update()
		except Exception:
			return {"result": False, "message": _t("Tipul tunerului nu s-a putut restabili. Verifică setările tunerului.")}
		return {"result": False, "message": mesaj or _t("Salvarea tunerului nu s-a putut verifica. Verifică setările tunerului.")}
	def termina(corp):
		# Drain other saved changes only after committing or rolling back our RAM.
		configfile._scris = None
		try:
			cereri = tranzactie.preia()
			if cereri:
				def esec(_f):
					termina({"result": False, "message": _t("Unele setări nu s-au putut scrie. Verifică setările tunerului.")})
				deferToThread(tranzactie.termina, cereri).addCallbacks(lambda _: termina(corp), esec)
				return
			tranzactie.inchide()
		except Exception:
			tranzactie.inchide(fortat=True)
			corp = {"result": False, "message": _t("Unele setări nu s-au putut scrie. Verifică setările tunerului.")}
		N.nimmanager.hdsContractTunerActiv = False
		# A TV form opened during the write has no editable stale objects.
		for d in _dialoguri(_sesiune()):
			if type(d).__name__ == "NimSetup":
				try:
					d.nim = N.nimmanager.nim_slots[d.slotid]
					d.nimConfig = d.nim.config
					d.createSetup()
				except Exception:
					pass
		rez.callback(corp)
	try:
		if preferat:
			element.value = cerere["preferat"]
		elif tip is not None:
			N.hdsAplicaTipTuner(N.nimmanager, slot, tip)
		elif simplu is not None:
			n.config.diseqcMode.value = simplu
			for p in hdsPorturiSimple(simplu):
				getattr(n.config, "diseqc" + p).value = cerere["port_" + p]
				getattr(n.config, "diseqcNeighbor" + p).value = neighbors[p]
			N.nimmanager.sec.update()
		else:
			n.config.configMode.value = cerere["mod"]
			if "intrare" in cerere:
				if cerere["intrare"] not in [str(v) for v in N.hdsTinteleFbc(N.nimmanager, slot)]:
					raise ValueError(_t("Alege o intrare cu mufă din același grup FBC."))
				n.config.connectedTo.value = cerere["intrare"]
			motiv = N.hdsEroareFbc(N.nimmanager, slot)
			if motiv:
				raise ValueError(motiv)
			N.nimmanager.sec.update()
		if not preferat and tip is not None:
			# save requested from the web: the type is written as when saving from the TV
			fortat[0] = N.hdsTipSalvatDeOm(N.nimmanager, slot)
		for e in elements:
			e.save()
		noi = [(e, e.saved_value) for e in elements]
		text = C.config.pickle()
		for e, value, saved in old:
			e.saved_value = saved
	except Exception as eroare:
		termina(revenire(str(eroare)))
		return rez
	def gata(_text):
		for e, saved in noi:
			e.saved_value = saved
		if preferat and noi[0][1] != old[0][2]:
			N.hdsAplicaTunerPreferat()
		if not preferat:
			try:
				from Components import HdsProbaPorturi
				HdsProbaPorturi.dupaSalvare(_sesiune(), slot)
			except Exception as eroare:
				print('[HdsWebControl] port check: %s' % type(eroare).__name__)
		termina({"result": True})
	def esec(_f):
		termina(revenire())
	try:
		deferToThread(tranzactie.ruleaza, _discContractTuner, configfile.CONFIG_FILE, text).addCallbacks(gata, esec)
	except Exception:
		esec(None)
	return rez


def seteazaLegat(slot, valoare):
	"""POST /api/tuner-linked?slot=&type=terrestrial|cable: what is connected to the combined tuner, like the "Linked to" row
	from the tuner screen on the TV (Screens/Satconfig.py). Only the choice changes: the tuner remains good for both."""
	try:
		slot = int(slot)
	except (TypeError, ValueError):
		slot = -1
	if slot < 0:
		return {"result": False, "message": _t("Tunerul nu e dat.")}
	try:
		from Components.config import config, configfile
		nims = config.Nims
	except Exception as eroare:
		return {"result": False, "message": _t("Setările tunerelor nu se pot citi: %s") % eroare}
	fel = _felCombinat(nims, slot)
	if fel is None:
		return {"result": False, "message": _t("Tunerul %s nu e combinat (terestru și cablu).") % chr(ord("A") + max(0, slot))}
	if valoare not in [v for v, _d in fel.choices.choices]:
		return {"result": False, "message": _t("Alegere necunoscută: %s.") % valoare}
	fel.value = valoare
	fel.save()
	configfile.save()
	return {"result": True, "legat": fel.value, "legat_text": fel.getText()}


def seteazaSatelitFix(slot, pozitie):
	"""Common LNB test; the existing LNB page confirms or returns to what it was."""
	from Components import HdsLnb as L, HdsLnbAplicare as A
	try:
		slot = int(slot)
	except (TypeError, ValueError):
		return {"result": False, "message": _t("Tunerul nu e dat.")}
	if slot not in L.tunereSatelit():
		return {"result": False, "message": _t("Tunerul nu e dat.")}
	motiv = A.motivOcupat(_sesiune())
	if motiv:
		return {"result": False, "message": motiv}
	model = L.citeste(slot)
	alegeri = L.alegeriDinModel(model)
	alegeri["satelit"] = str(pozitie)
	plan = L.planifica(model, alegeri)
	if plan.get("oprire"):
		return {"result": False, "message": plan["oprire"]}
	bun, mesaj = A.aplica(plan, "web")
	return {"result": bun, "message": mesaj, "pagina": "/antenna/lnb"}


def _semnal():
	"""Signal of the channel currently running (tuner, lock, quality, SNR, power), from the service's frontendInfo.
	For service getFrontendStatus() has no argument and returns the dictionary (lib/service/iservice.h)."""
	rez = {"are": False}
	try:
		import NavigationInstance
		nav = NavigationInstance.instance
		serviciu = nav.getCurrentService() if nav is not None else None
		info = serviciu.frontendInfo() if serviciu is not None else None
		if info is None:
			return rez
		st = info.getFrontendStatus() or {}
		date = info.getFrontendData() or {}
	except Exception as eroare:
		_jurnal("semnalul nu se poate citi: %s" % eroare)
		return rez
	rez["are"] = True
	try:
		from ServiceReference import ServiceReference
		rez["canal"] = ServiceReference(nav.getCurrentlyPlayingServiceReference()).getServiceName()
	except Exception:
		rez["canal"] = ""

	def procent(cheie):
		try:
			return max(0, min(100, int(st.get(cheie)) * 100 // 65536))
		except (TypeError, ValueError):
			return None

	rez["stare"] = str(st.get("tuner_state") or "")
	rez["prins"] = bool(st.get("tuner_locked"))
	rez["calitate"] = procent("tuner_signal_quality")
	rez["putere"] = procent("tuner_signal_power")
	try:
		db = st.get("tuner_signal_quality_db")
		rez["snr_db"] = None if db is None else round(int(db) / 100.0, 1)
	except (TypeError, ValueError):
		rez["snr_db"] = None
	try:
		rez["ber"] = int(st.get("tuner_bit_error_rate"))
	except (TypeError, ValueError):
		rez["ber"] = None
	try:
		rez["tuner"] = chr(ord("A") + int(date.get("tuner_number")))
	except (TypeError, ValueError):
		rez["tuner"] = ""
	return rez


def _numarDinText(text, minim, maxim):
	try:
		x = float(str(text).replace(",", "."))
	except (TypeError, ValueError):
		return None
	if x != x or not minim <= x <= maxim:
		return None
	return x


def _cereLoculAcum(slot):
	"""True when the tuner rotates the antenna with USALS (by location) and the antenna location is not set (like Satconfig.hdsCereLocul)."""
	try:
		from Components import HdsLocul
		return not HdsLocul.stabilit() and bool(HdsLocul.cereLoc(slot))
	except Exception:
		return False


def _locStabilit():
	"""antenna location (Components/HdsLocul.py): without it the copies from Tuner Settings are neutral and are not shown"""
	try:
		from Components import HdsLocul
		return HdsLocul.stabilit()
	except Exception:
		return False


def _calculator(lat=None, lon=None):
	"""Antenna angles towards each satellite from satellites.xml, with the TV calculator formula (Screens/PositionerSetup.py).
	Location: the one given in the request, otherwise the antenna location (Components/HdsLocul.py, same as on the TV
	and as for the USALS motor). Read-only: the location from the request is not saved."""
	from Screens.PositionerSetup import calculeazaUnghiuri, orbpozToGrade, initConfigPositioner, directieInCuvinte, \
		puncteCardinale, satelitiCalculator, satelitCalculator
	from Components.NimManager import nimmanager
	from Components.config import config
	from Screens.ScanerSatelit import text_pozitie
	from Components import HdsGrade
	initConfigPositioner()
	lat_cerut = _numarDinText(lat, -90, 90) if lat not in (None, "") else None
	lon_cerut = _numarDinText(lon, -180, 180) if lon not in (None, "") else None
	rez = {"sursa": "setari", "eroare": ""}
	if (lat not in (None, "") and lat_cerut is None) or (lon not in (None, "") and lon_cerut is None):
		rez["eroare"] = _t("Latitudinea se scrie între -90 și 90, longitudinea între -180 și 180 (grade, cu virgulă "
			"sau punct).")
	if lat_cerut is not None and lon_cerut is not None:
		rez.update(sursa="cerere", latitudine=lat_cerut, longitudine=lon_cerut)
	else:
		from Components import HdsLocul
		loc = HdsLocul.grade()
		if loc is None:
			rez.update(sursa="nestabilit", sateliti=[], eroare=_t("Locul antenei nu e stabilit. Alege-l în pagina "
				"Locul "
				"antenei (/antenna/location); aici se poate calcula și pentru un loc scris mai sus."), latitudine=0.0,
				longitudine=0.0)
			return rez
		rez["latitudine"], rez["longitudine"] = loc
	sateliti = []
	lista = satelitiCalculator((rez["latitudine"], rez["longitudine"]))
	for grade, nume in lista:
		pozitie = int(round(grade * 10)) % 3600
		az, el, skew = calculeazaUnghiuri(rez["latitudine"], rez["longitudine"], orbpozToGrade(pozitie))
		# angles also as text, with the menu language separator, like on the TV (Screens/PositionerSetup.py)
		sateliti.append({"pozitie": pozitie, "text": text_pozitie(pozitie), "nume": nume, "azimut": round(az, 1),
			"elevatie": round(el, 1), "skew": round(skew, 1), "vizibil": el > 0,
			"azimut_text": HdsGrade.numar(az, 1) + u"°", "elevatie_text": HdsGrade.numar(el, 1) + u"°",
			"skew_text": HdsGrade.numar(skew, 1) + u"°",
			# direction in words, same phrase as on the TV (Screens/PositionerSetup.directieInCuvinte)
			"directie_text": directieInCuvinte(az, el, HdsGrade.numar)})
	sateliti.sort(key=lambda s: orbpozToGrade(s["pozitie"]))
	rez["sateliti"] = sateliti
	rez["ales"] = sateliti[satelitCalculator(lista, (rez["latitudine"], rez["longitudine"]))]["pozitie"] if sateliti else None
	# compass letters on the page (N, E, S, W in menu language)
	rez["puncte"] = puncteCardinale()
	return rez


def antena(lat=None, lon=None, doar=""):
	"""Data of the "Antenna orientation and setting" section: tuners (mode, satellites, motor, LNB), current
	channel signal and antenna angles. Read-only; settings are changed from the screens on the TV."""
	rez = {"result": True}
	if doar == "semnal":
		rez["semnal"] = _semnal()
		return rez
	try:
		rez["tunere"] = _tunere()
	except Exception as eroare:
		_jurnal("tunerele: %s" % eroare)
		rez["tunere"] = []
	else:
		if not any(t["satelit"] for t in rez["tunere"]):
			from Components.HdsPazaModel import avertizareTrioScanare
			nota = avertizareTrioScanare()
			if nota:
				rez["avertizare_model"] = nota
	try:
		# full reboot offer for FBC tuners without synchronization (Components/HdsFbcFaraSincron.py), like on the TV
		from Components import HdsFbcFaraSincron
		oferta = HdsFbcFaraSincron.oferta_web()
		if oferta:
			rez["fbc_sincron"] = oferta
	except Exception as eroare:
		_jurnal("oferta FBC fara sincronizare: %s" % eroare)
	try:
		from Components import NimManager as N
		el = N.hdsConfigTunerPreferat(N.nimmanager)
		rez["preferat"] = {"valoare": el.value, "alegeri": [
			{"valoare": v, "text": text} for v, text in el.getSelectionList()]}
	except Exception as eroare:
		_jurnal("tunerul preferat: %s" % eroare)
	rez["semnal"] = _semnal()
	try:
		rez["calculator"] = _calculator(lat, lon)
	except Exception as eroare:
		_jurnal("calculatorul de unghiuri: %s" % eroare)
		rez["calculator"] = {"eroare": _t("Calculatorul nu a mers: %s") % eroare, "sateliti": []}
	try:
		from Components import HdsLocul
		rez["locul"] = HdsLocul.stare()
	except Exception as eroare:
		_jurnal("locul antenei: %s" % eroare)
		rez["locul"] = {"stabilit": False, "text": ""}
	# 0.7.7: the backup tuner from the network (Components/HdsTunerRezerva.py), under tuners; choice in /settings?id=hds_tuner_rezerva
	try:
		from Components import HdsTunerRezerva
		rez["rezerva"] = HdsTunerRezerva.stareWeb()
	except Exception as eroare:
		_jurnal("tunerul de rezerva: %s" % eroare)
	return rez


# ------------------------------------------------------------------ HTTP request
def argumente(request):
	"""Request arguments (address and form body), as text: {key: text}, and "positions" as a list. No token.
	RULE 0 (until after 1.0): all keys and all positions, with the integer value, without filter on key
	names."""
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie == "token":
			continue
		texte = []
		for v in (valori or []):
			if isinstance(v, bytes):
				v = v.decode("utf-8", "replace")
			texte.append(str(v).strip())
		if cheie == "pozitii":
			rez[cheie] = texte
		else:
			rez[cheie] = texte[0] if texte else ""
	return rez


def rute(baza, resource, NOT_DONE_YET):
	"""Resources: (routes under /api, page resource). `baza` is HdsJsonResource from plugin.py: each request passes through
	the same gate as the rest of the interface; `schimbaCeva = True` for what starts or stops something on the TV."""

	_ceasuri = []           # eTimers in progress; without a kept reference, the GC collects them and the response no longer comes
	_legaturi = []          # Old SWIG variants require keeping the connection object.

	class _PeFir(baza):
		"""Reading large lists on a separate thread, then the response on the enigma2 thread, after a eTimer (font
		pattern, without reactor.callLater). `citire` touches only files; `lucru` runs on the enigma2 thread."""

		TIMEOUT_S = 60

		def _peFir(self, request, citire, lucru):
			from enigma import eTimer
			rezultat_fir = {}
			pornit = time.time()

			def _fir():
				try:
					citire()
					rezultat_fir["gata"] = True
				except Exception as eroare:
					rezultat_fir["eroare"] = str(eroare)

			def _trimite(corp, cod=200):
				try:
					request.setResponseCode(cod)
					request.setHeader(b"content-type", b"application/json; charset=utf-8")
					request.setHeader(b"cache-control", b"no-store")
					request.write(json.dumps(corp, ensure_ascii=False).encode("utf-8", "replace"))
					request.finish()
				except Exception as eroare:
					_jurnal("nu am putut trimite raspunsul (client plecat?): %s" % eroare)

			ceas = eTimer()
			_ceasuri.append(ceas)

			def _opreste():
				try:
					ceas.stop()
				except Exception:
					pass
				try:
					_ceasuri.remove(ceas)
				except ValueError:
					pass

			def _verifica():
				if "gata" in rezultat_fir or "eroare" in rezultat_fir:
					_opreste()
					if "eroare" in rezultat_fir:
						# a list that cannot be read does not stop the request: the scanner says itself what is missing
						_jurnal("citirea listelor: %s" % rezultat_fir["eroare"])
					try:
						corp = lucru()
					except Exception as eroare:
						_jurnal("eroare: %s" % eroare)
						_trimite({"result": False, "message": _t("Eroare pe receptor: %s") % eroare}, 500)
						return
					_trimite(corp)
				elif time.time() - pornit > self.TIMEOUT_S:
					_opreste()
					_trimite({"result": False, "message": _t("Citirea listelor a durat prea mult.")}, 504)

			try:
				ceas.callback.append(_verifica)
			except AttributeError:
				_legaturi.append(ceas.timeout.connect(_verifica))
			try:
				threading.Thread(target=_fir, daemon=True).start()
			except Exception:
				_opreste()    # OSW2012A: no registered timer left behind when the thread cannot start
				raise
			ceas.start(100, False)
			return NOT_DONE_YET

	class ScanareResource(_PeFir):
		"""GET /api/scan: without `scaner`, the two sections from menu.xml and the search status; with `scaner`
		and `fel`, type rows, with given values and preview. Read-only."""

		def render_GET(self, request):
			cerere = argumente(request)
			scaner = cerere.pop("scaner", "")
			fel = cerere.pop("fel", "")
			if not scaner:
				return self._raspunde(request, {"result": True, "sectiuni": structura(), "stare": stare()})
			if scaner not in SCANERE:
				return self._eroare(request, _t("Scaner necunoscut: %s.") % scaner)
			cai = caiDeCitit(scaner)
			return self._peFir(request, lambda: incalzeste(scaner, cai), lambda: campuri(scaner, fel, cerere))

	class PornesteResource(_PeFir):
		"""POST /api/scan-start?scanner=&type=&...: starts the search on the TV. With `confirmed=1` after a
		question. `action=parameters` keeps only the choices, without starting. With cookie it requests POST, origin and CSRF."""
		schimbaCeva = True

		def render_POST(self, request):
			cerere = argumente(request)
			actiune = cerere.pop("actiune", "")
			if actiune == "parametri":
				return self._pastreaza(request, cerere)
			if actiune:
				return self._eroare(request, _t("Cererea nu este validă."))
			scaner = cerere.pop("scaner", "")
			fel = cerere.pop("fel", "")
			confirmat = cerere.pop("confirmat", "") in ("1", "da", "true")
			if scaner not in SCANERE:
				return self._eroare(request, _t("Scaner necunoscut: %s.") % scaner)
			client = cerere.pop("client", "")
			numar = cerere.pop("versiune", "")
			versiune = _versiuneParametri(client, numar) if client or numar else None
			if versiune is False:
				return self._eroare(request, _t("Cererea nu este validă."))
			def _porneste():
				if client and (versiune is None or _PARAMETRI_VERSIUNI.get(client) != versiune):
					return {"result": False, "message": _t("Alegerile s-au schimbat. Încearcă din nou.")}
				return porneste(scaner, fel, cerere, confirmat)
			cai = caiDeCitit(scaner)
			return self._peFir(request, lambda: incalzeste(scaner, cai), _porneste)

		def render_GET(self, request):
			if argumente(request).get("actiune") == "parametri":
				return self._eroare(request, _t("Cererea nu este validă."), 405)
			return self.render_POST(request)     # only with ?token= (scripts); from browser the gate requires POST

		def _pastreaza(self, request, cerere):
			scaner = cerere.pop("scaner", "")
			fel = cerere.pop("fel", "")
			client = cerere.pop("client", "")
			versiune = _versiuneParametri(client, cerere.pop("versiune", ""))
			if versiune is False:
				return self._eroare(request, _t("Cererea nu este validă."))
			if versiune is None:
				return self._raspunde(request, {"result": True, "depasit": True})
			if scaner not in SCANERE:
				return self._eroare(request, _t("Scaner necunoscut: %s.") % scaner)
			cai = caiDeCitit(scaner)
			return self._peFir(request, lambda: incalzeste(scaner, cai),
				lambda: salveazaParametrii(scaner, fel, cerere, client, versiune))

	class StareResource(baza):
		"""GET /api/scan-state: search status (percent, channels, transponders, time remaining, result)."""

		def render_GET(self, request):
			st = stare()
			st["result"] = True
			return self._raspunde(request, st)

	class UltimaResource(baza):
		"""GET /api/scan-latest: result of the last service scan (tried transponders and all services read
		from SDT, old and new), kept until the next scan. Read-only: channel list and lamedb are not
		touched. No scan since boot: 200 with result false (path exists, nothing to return)."""

		def render_GET(self, request):
			octeti = ultima()
			if octeti is None:
				return self._raspunde(request, {"result": False, "message": _t(MESAJ_FARA_SCANARE)})
			request.setResponseCode(200)
			request.setHeader(b"content-type", b"application/json; charset=utf-8")
			request.setHeader(b"cache-control", b"no-store")
			return octeti

	class OpresteResource(baza):
		"""POST /api/scan-stop: stops the search or closes the result remaining on the TV."""
		schimbaCeva = True

		def render_POST(self, request):
			act = argumente(request).get("actiune", "")
			return self._raspunde(request, opreste(keep=act == "keep", alegere="" if act == "keep" else act))

		def render_GET(self, request):
			return self.render_POST(request)

	class FluxuriResource(baza):
		"""POST /api/scan-streams?action=listen&post=<n> | back | din_nou | start: choice for the DVB-T2 / DAB+
		scan screen on the TV. Changes something on the receiver: with cookie requires POST and CSRF header."""
		schimbaCeva = True

		def render_POST(self, request):
			cerere = argumente(request)
			return self._raspunde(request, fluxuri(cerere.get("actiune", ""), cerere.get("post")))

		def render_GET(self, request):
			return self.render_POST(request)     # only with ?token= (scripts); from browser the gate requires POST

	class TelevizorResource(baza):
		"""POST /api/scan-tv?id=<entryID>: opens the screen of an entry from the two sections on the TV."""
		schimbaCeva = True

		def render_POST(self, request):
			return self._raspunde(request, deschidePeTelevizor(argumente(request).get("id", "")))

		def render_GET(self, request):
			return self.render_POST(request)

	class AntenaResource(baza):
		"""GET /api/antenna[?lat=&lon=][&only=signal]: tuners, LNB, signal and angles. Read-only."""

		def render_GET(self, request):
			cerere = argumente(request)
			return self._raspunde(request, antena(cerere.get("lat"), cerere.get("lon"), cerere.get("doar", "")))

	class CalculatorResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			from Screens.PositionerSetup import memoreazaSatelitCalculator
			try:
				ok = memoreazaSatelitCalculator(argumente(request).get("orbital"))
			except (TypeError, ValueError):
				ok = False
			return self._raspunde(request, {"result": ok})

	class TunerLegatResource(baza):
		"""POST /api/tuner-linked?slot=&type=terrestrial|cable: what is connected to the DVB-T2/C combo tuner. Changes a setting:
		with cookie requires POST, same origin and CSRF header."""
		schimbaCeva = True

		def render_POST(self, request):
			cerere = argumente(request)
			if "tip" in cerere or "mod" in cerere or "preferat" in cerere or "simplu" in cerere:
				rez = seteazaContractTuner(cerere.get("slot"), cerere)
				if isinstance(rez, dict):
					return self._raspunde(request, rez)
				def trimite(corp):
					try:
						date = self._raspunde(request, corp)
						request.write(date)
						request.finish()
					except Exception:
						pass
				rez.addCallback(trimite)
				return NOT_DONE_YET
			if cerere.get("fel") == "satelit":
				return self._raspunde(request, seteazaSatelitFix(cerere.get("slot"), cerere.get("pozitie")))
			return self._raspunde(request, seteazaLegat(cerere.get("slot"), cerere.get("fel", "")))

		def render_GET(self, request):
			return self.render_POST(request)     # only with ?token= (scripts); from browser the gate requires POST

	class TunerBProbaResource(baza):
		"""Queue the standby check via POST with the usual origin and CSRF checks."""
		schimbaCeva = True

		def render_POST(self, request):
			return self._raspunde(request, probaTunerB())

		def render_GET(self, request):
			return self.render_POST(request)     # only with ?token= (scripts); from browser the gate requires POST

	class PaginaResource(resource.Resource):
		"""GET /scan[/...] and /antenna[/...]: same page, with section and type taken from the address."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	api = {
		b"scan": ScanareResource(),
		b"scan-start": PornesteResource(),
		b"scan-state": StareResource(),
		b"scan-latest": UltimaResource(),
		b"scan-stop": OpresteResource(),
		b"scan-streams": FluxuriResource(),
		b"scan-tv": TelevizorResource(),
		b"antenna": AntenaResource(),
		b"antenna-calculator": CalculatorResource(),
		b"tuner-linked": TunerLegatResource(),
		b"tuner-b-test": TunerBProbaResource(),
	}
	return api, PaginaResource()


def pagina(request):
	"""Same gate as /screens: local network, then ?token= or the associated browser cookie; an unconnected browser
	receives the association page. The page starts searches, so with cookie it receives the CSRF token."""
	from . import plugin as P
	if not P._esteAdresaLocala(P._adresaClient(request)):
		request.setResponseCode(403)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
	P._anteteHtml(request)
	if P.PARAM_JETON in request.args and P._jetonValid(request):
		config_pagina = P._configPanou("", P._jetonConfigurat(), "")   # the token from the SERVER, not the one received
	else:
		secret, browser = P._sesiuneDinCerere(request)
		if browser is None:
			return P._PAGINA_ASOCIERE.encode("utf-8")
		config_pagina = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
	return _traducePagina(PAGINA).replace("__STIL_COMUN__", P._STIL_COMUN).replace("__CONFIG__",
		config_pagina).encode("utf-8", "replace")


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Scanare și antenă</title>
<style>__STIL_COMUN__
  main{max-width:760px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  .file{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 12px;}
  .file button,.file>a{flex:1 1 90px;min-height:44px;padding:10px 12px;border-radius:8px;
    border:1px solid var(--bordura);background:#242a33;color:var(--text);font:inherit;cursor:pointer;}
  .file>a{display:flex;align-items:center;justify-content:center;text-decoration:none;}
  .file button[aria-selected="true"],.file button[aria-pressed="true"]{
    background:var(--accent);border-color:var(--accent);color:#fff;}
  .feluri{display:grid;grid-template-columns:1fr;gap:8px;margin:0 0 12px;}
  @media(min-width:560px){.feluri{grid-template-columns:1fr 1fr;}}
  .feluri button,.feluri>a{min-height:44px;padding:10px 12px;border-radius:8px;
    border:1px solid var(--bordura);background:var(--panou);color:var(--text);font:inherit;
    text-align:left;cursor:pointer;}
  .feluri button[aria-pressed="true"]{border-color:var(--accent);box-shadow:inset 4px 0 0 var(--accent);}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  .card h2{font-size:1rem;margin:0 0 10px;}
  .card.evidentiat{border-color:var(--accent);}
  label.eticheta{display:block;margin:12px 0 4px;color:var(--text-slab);font-size:.9rem;}
  label.eticheta[hidden]{display:none;}
  select,input.text{width:100%;min-height:44px;padding:8px 10px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font-size:16px;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:6px 0 0;line-height:1.45;}
  .bife{max-height:340px;overflow:auto;border:1px solid var(--bordura);border-radius:8px;padding:4px 10px;background:#0f1216;}
  .bife label{display:flex;gap:10px;align-items:center;min-height:38px;font-size:.95rem;cursor:pointer;}
  .bife input{width:20px;height:20px;flex:none;}
  .previz{margin:14px 0 0;padding:10px 12px;border-radius:8px;background:#0f1216;line-height:1.45;font-size:.92rem;min-height:1.4em;}
  .eroare{color:#ffb4a8;}
  .inlucru{margin:8px 0 4px;padding:10px 12px;border:1px solid var(--galben);border-radius:8px;line-height:1.45;font-size:.9rem;}
  .butoane{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px;}
  .buton{min-height:44px;padding:10px 18px;border-radius:8px;border:none;background:var(--accent);color:#fff;font:inherit;cursor:pointer;}
  .buton.secundar{background:transparent;border:1px solid var(--bordura);color:var(--text);}
  .buton[disabled]{opacity:.5;cursor:default;}
  a.buton{display:inline-flex;align-items:center;text-decoration:none;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;}
  .intrebare{margin:12px 0 0;padding:12px;border:1px solid var(--galben);border-radius:8px;line-height:1.45;}
  .intrebare label{display:flex;gap:10px;align-items:center;min-height:38px;cursor:pointer;}
  .bara{height:14px;border-radius:7px;background:#0f1216;border:1px solid var(--bordura);overflow:hidden;margin:4px 0 10px;}
  #scanColoane.cuPanou{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:18px;}
  #scanPanou{border-inline-start:1px solid var(--bordura);padding-inline-start:18px;overflow-wrap:anywhere;}
  #scanPanou .bara{margin:6px 0 15px;}
  #scanPanou .calitate div{background:#48bb93;}
  #scanPanou .linie{display:block;}
  #scanPanou .linie span{display:block;text-align:start;white-space:pre-line;}
  #scanPanou h3{margin:0 0 16px;}
  @media(max-width:740px){#scanColoane.cuPanou{display:block;}#scanPanou{border:0;padding:12px 0;}}
  .bara div{height:100%;width:0;background:var(--accent);transition:width .4s;}
  .linie{display:flex;justify-content:space-between;gap:12px;padding:6px 0;border-bottom:1px solid var(--bordura);font-size:.92rem;}
  .linie:last-child{border-bottom:none;}
  .linie span:first-child{color:var(--text-slab);flex:none;}
  .linie span:last-child{text-align:right;overflow-wrap:anywhere;}
  ul.rezultat{margin:8px 0 0;padding-left:20px;line-height:1.5;}
  .casete{display:grid;grid-template-columns:repeat(6,1fr);gap:10px;margin:12px 0 4px;}
  .caseta{grid-column:span 2;background:rgba(255,255,255,.06);border-radius:4px;padding:10px 14px;min-width:0;}
  .caseta.lata{grid-column:span 3;}
  .caseta small{display:block;color:#AEB9CC;font-size:.85em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
  .caseta b{display:block;font-size:2.2em;line-height:1.15;color:#9FB4FF;font-variant-numeric:tabular-nums;}
  .caseta span{display:block;color:#C9D2E3;font-size:.9em;}
  .caseta.canale span{color:#4FD18B;}
  .casete .loc{grid-column:1/-1;background:rgba(255,255,255,.06);border-radius:4px;padding:10px 14px;font-weight:600;}
  @media (max-width:560px){.caseta,.caseta.lata{grid-column:span 3;}}
  .retea{margin:12px 0 0;padding:12px 14px;border:1px solid var(--bordura);border-radius:10px;line-height:1.5;}
  .retea small{display:block;color:var(--text-slab);font-size:.8rem;letter-spacing:.04em;}
  .retea b{display:block;font-size:1.3rem;margin:2px 0 4px;overflow-wrap:anywhere;}
  .retea table{border-collapse:collapse;width:100%;font-size:.88rem;font-variant-numeric:tabular-nums;margin:6px 0 0;}
  .retea td,.retea th{padding:4px 6px;border-bottom:1px solid var(--bordura);text-align:right;}
  .retea th{color:var(--text-slab);font-weight:600;white-space:normal;overflow-wrap:normal;word-break:keep-all;font-size:.82rem;}
  html.hds-cadru .retea table th{text-transform:none;letter-spacing:0;}
  .retea .tabel{max-width:100%;overflow-x:auto;}
  .retea summary{cursor:pointer;min-height:44px;line-height:44px;}
  .plan{margin:10px 0 0;}
  .plan .nota{margin-top:8px;}
  .posturi{margin:10px 0 0;border-top:1px solid var(--bordura);}
  #textBrut{margin:10px 0 0;} #textBrut summary{cursor:pointer;min-height:44px;line-height:44px;}
  pre.brut{font-family:monospace;font-size:.78rem;line-height:1.4;white-space:pre-wrap;word-break:break-word;max-height:360px;overflow:auto;margin:0;}
  .post{display:flex;align-items:center;gap:10px;padding:8px 0;border-bottom:1px solid var(--bordura);}
  .post div{flex:1;min-width:0;}
  .post b{display:block;font-weight:600;overflow-wrap:anywhere;}
  .post small{color:var(--text-slab);}
  .post .buton{flex:none;min-height:40px;padding:8px 14px;}
  .grupaPosturi{display:flex;align-items:baseline;justify-content:space-between;gap:10px;padding:14px 0 6px;border-bottom:2px solid var(--bordura);}
  .grupaPosturi b{font-weight:700;overflow-wrap:anywhere;}
  .grupaPosturi small{color:var(--text-slab);flex:none;}
  .tabel{overflow-x:auto;}
  table{width:100%;border-collapse:collapse;font-size:.9rem;}
  td,th{padding:6px 4px;border-bottom:1px solid var(--bordura);text-align:left;vertical-align:top;}
  th{color:var(--text-slab);font-weight:normal;white-space:nowrap;}
  .subtitlu{margin:14px 0 2px;font-weight:600;}
  .subtitlu:first-of-type{margin-top:0;}
  .doua{display:grid;grid-template-columns:1fr 1fr;gap:8px;}
  .busola{width:220px;max-width:100%;display:block;margin:10px auto 0;color:var(--text);}
  .ascuns{display:none !important;}
  footer{margin:16px 0 0;color:var(--text-slab);font-size:.85rem;display:flex;flex-wrap:wrap;gap:8px 18px;}
</style>
</head>
<body>
<main>
<h1>Scanare și antenă</h1>
<p><a href="/settings?id=hds_tuner_aspect">Așezarea setărilor tunerului</a></p>
<div class="file" role="tablist" id="sectiuni"></div>
<div class="mesaj" id="incarcare" role="status">Se citește meniul receptorului...</div>

<section id="panouScanare" class="ascuns">
  <div class="file" id="grupuri"></div>
  <div class="feluri" id="feluri"></div>
  <div class="card ascuns" id="formular">
    <h2 id="titluFel"></h2>
    <p class="inlucru ascuns" id="inLucru" role="note"></p>
    <form id="campuri" autocomplete="off" onsubmit="return false"></form>
    <div class="previz" id="previz" role="status"></div>
    <div class="intrebare ascuns" id="intrebare">
      <div id="intrebareText"></div>
      <div id="deAles"></div>
      <div class="butoane">
        <button type="button" class="buton" id="intrebareDa">Caută totuși</button>
        <button type="button" class="buton secundar" id="intrebareNu">Renunță</button>
      </div>
    </div>
    <div class="butoane">
      <button type="button" class="buton" id="cauta">Caută acum</button>
    </div>
    <p class="nota" id="stareParametri" role="status">Alegerile valide se păstrează automat, fără pornirea căutării.</p>
    <div class="mesaj" id="mesajCautare" role="status"></div>
  </div>
</section>

<section id="panouAntena" class="ascuns"></section>

<div class="card ascuns" id="cardStare">
  <h2 id="titluStare">Căutarea de pe televizor</h2>
  <div class="bara"><div id="bara"></div></div>
  <div id="scanColoane">
    <div id="liniiStare"></div>
    <aside id="scanPanou" class="ascuns"></aside>
  </div>
  <p class="nota ascuns" id="scanSignal"></p>
  <div class="casete ascuns" id="casete"></div>
  <ul class="rezultat" id="rezultat"></ul>
  <div class="retea ascuns" id="reteaGasita"><small id="reteaTitlu"></small><b id="reteaNume"></b><div id="reteaDate"></div><p class="nota" id="reteaIndiciu"></p><details id="reteaFrecvente"><summary id="reteaFrecventeTitlu"></summary><div class="tabel"><table><thead><tr id="reteaFrecventeCap"></tr></thead><tbody id="reteaFrecventeRanduri"></tbody></table></div></details></div>
  <div class="posturi ascuns" id="posturiGasite"></div>
  <details class="ascuns" id="textBrut"><summary>Text brut</summary><p class="nota">Răspunsul detectorului și notele scanării, așa cum le arată televizorul pe tasta albastră.</p><pre class="brut" id="textBrutPre"></pre></details>
  <p class="nota ascuns" id="pisteDupa">Poți citi teletextul, subtitrările, limbile sunetului și HbbTV pentru canalele acestei scanări din <a href="/search?dupa_scanare=1">Căutare canale</a>, cu "Actualizează pistele". Citirea pornește numai dacă o alegi.</p>
  <div class="butoane">
    <button type="button" class="buton ascuns" id="dinNou">Caută din nou</button>
    <button type="button" class="buton secundar ascuns" id="opreste">Oprește căutarea</button>
    <button type="button" class="buton ascuns" id="keepResult"></button>
  </div>
  <div class="mesaj" id="mesajStare" role="status"></div>
</div>

<footer>
  <a href="/motor">Rotirea antenei</a>
  <a href="/developers">Pentru programatori</a>
</footer>
</main>
<script>
var CFG = __CONFIG__;
var S = {structura: null, sectiune: "scanare", grup: "", scaner: "", fel: "", valori: {}, campuri: null,
  asteptare: null, ceasStare: null, ceasSemnal: null, antena: null, tintaAntena: "", nrCampuri: 0,
  parametriModificati: false};
// Numai identitatea filei si ordinea cererilor, fara parametri sau date de acces in storage.
var PASTRARE = {client: "", versiune: 0, ceas: null};
try{
  PASTRARE.client = sessionStorage.getItem("hdsScanClient") || "";
  PASTRARE.versiune = Number(sessionStorage.getItem("hdsScanVersiune")) || 0;
}catch(e){}
if(!/^[a-z0-9]{8,64}$/.test(PASTRARE.client)){
  PASTRARE.client = Date.now().toString(36) + Math.random().toString(36).slice(2);
  PASTRARE.versiune = 0;
}

function $(id){ return document.getElementById(id); }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
function cerere(cale, metoda, date, laIesire){
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(laIesire){ optiuni.keepalive = true; }
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  if(date){
    optiuni.headers["Content-Type"] = "application/x-www-form-urlencoded";
    optiuni.body = date.toString();
  }
  return fetch(adresa(cale), optiuni).then(function(r){
    if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
    return r.json().catch(function(){
      return {result: false, message: "Receptorul a răspuns neașteptat (HTTP " + r.status + ")."};
    });
  });
}
function el(tag, clasa, text){
  var e = document.createElement(tag);
  if(clasa){ e.className = clasa; }
  if(text !== undefined && text !== null){ e.textContent = text; }
  return e;
}
function goleste(e){ while(e.firstChild){ e.removeChild(e.firstChild); } }
function arata(e, da){ e.classList.toggle("ascuns", !da); }
function mesaj(e, text, eroare){ e.textContent = text || ""; e.classList.toggle("eroare", !!eroare); }
function linie(parinte, stanga, dreapta){
  if(dreapta === undefined || dreapta === null || dreapta === ""){ return; }
  var r = el("div", "linie");
  r.appendChild(el("span", "", stanga));
  r.appendChild(el("span", "", String(dreapta)));
  parinte.appendChild(r);
}
function zecimal(x){ return (Math.round(x * 10) / 10).toFixed(1).replace(".", ","); }
function buton(text, secundar, apasare){
  var b = el("button", secundar ? "buton secundar" : "buton", text);
  b.type = "button";
  b.addEventListener("click", apasare);
  return b;
}

// ---- adresa paginii: /scan/<scaner>/<fel> si /antenna/<cartela>
function dinAdresa(){
  var p = location.pathname.split("/").filter(function(x){ return x; });
  return {sectiune: p[0] === "antena" ? "antena" : "scanare",
    a: (p[1] || "").replace(/-/g, "_"), b: (p[2] || "").replace(/-/g, "_")};
}
function scrieAdresa(){
  var cale = "/" + S.sectiune;
  if(S.sectiune === "scanare" && S.grup){
    cale += "/" + S.grup.replace(/_/g, "-");
    if(S.fel){ cale += "/" + S.fel.replace(/_/g, "-"); }
  }
  if(S.sectiune === "antena" && S.tintaAntena){ cale += "/" + S.tintaAntena.replace(/_/g, "-"); }
  try{ history.replaceState(null, "", cale + location.search); }catch(e){}
}

// ---- sectiunile si grupurile, din meniul receptorului
function sectiune(cheie){
  var lista = (S.structura && S.structura.sectiuni) || [];
  for(var i = 0; i < lista.length; i++){ if(lista[i].cheie === cheie){ return lista[i]; } }
  return null;
}
function intrariScanare(){
  var s = sectiune("scanare");
  return s ? s.copii : [];
}
function grupuriScanare(){
  return intrariScanare().filter(function(c){ return c.tip === "grup"; });
}
function legaturaScanare(x, clasa){
  var a = el("a", clasa, x.text);
  a.href = x.web ? adresa(x.web) : adresa("/menu") + "#i-" + encodeURIComponent(x.id || "");
  return a;
}
function grup(cheie){
  var g = grupuriScanare();
  for(var i = 0; i < g.length; i++){ if(g[i].cheie === cheie){ return g[i]; } }
  return null;
}
function deseneazaSectiuni(){
  var cutie = $("sectiuni");
  goleste(cutie);
  S.structura.sectiuni.forEach(function(s){
    var b = buton(s.titlu, false, function(){ alegeSectiunea(s.cheie); });
    b.className = "";
    b.setAttribute("role", "tab");
    b.setAttribute("aria-selected", s.cheie === S.sectiune ? "true" : "false");
    cutie.appendChild(b);
  });
}
function alegeSectiunea(cheie){
  S.sectiune = cheie;
  deseneazaSectiuni();
  arata($("panouScanare"), cheie === "scanare");
  arata($("panouAntena"), cheie === "antena");
  if(cheie === "antena"){ incarcaAntena(); } else { opresteSemnalul(); }
  scrieAdresa();
}
function deseneazaGrupuri(){
  var cutie = $("grupuri");
  goleste(cutie);
  // Aceeasi ordine ca in XML: intrarile directe raman langa submeniuri.
  intrariScanare().forEach(function(g){
    if(g.tip === "intrare"){
      cutie.appendChild(legaturaScanare(g, ""));
      return;
    }
    var b = buton(g.titlu, false, function(){ alegeGrupul(g.cheie, ""); });
    b.className = "";
    b.setAttribute("aria-pressed", g.cheie === S.grup ? "true" : "false");
    cutie.appendChild(b);
  });
}
function alegeGrupul(cheie, fel){
  var g = grup(cheie);
  if(!g){ return; }
  S.grup = cheie;
  deseneazaGrupuri();
  var cutie = $("feluri");
  goleste(cutie);
  var ales = null;
  g.copii.forEach(function(x){
    if(x.scaner && x.fel){
      var b = buton(x.text, false, function(){ alegeFelul(x, true); });
      b.className = "";
      b.setAttribute("aria-pressed", "false");
      b.dataset.fel = x.scaner + "/" + x.fel;
      cutie.appendChild(b);
      if(fel && x.fel === fel){ ales = x; }
    } else {
      cutie.appendChild(cartelaTelevizor(x));
    }
  });
  if(ales){ alegeFelul(ales); } else { S.fel = ""; arata($("formular"), false); scrieAdresa(); }
}
function alegeFelul(x, modificat){
  // felul cu pagina lui (web= din menu.xml, in afara lui /scan: Căutare oarbă -> /blind) se deschide acolo
  if(x.web && x.web.indexOf("/scan") !== 0){ location.href = x.web; return; }
  S.scaner = x.scaner;
  S.fel = x.fel;
  S.valori = {};
  goleste($("campuri"));
  if(modificat){ S.parametriModificati = true; pastreazaParametrii(); }
  Array.prototype.forEach.call($("feluri").children, function(b){
    if(b.dataset && b.dataset.fel){ b.setAttribute("aria-pressed", b.dataset.fel === x.scaner + "/" + x.fel ? "true" : "false"); }
  });
  $("titluFel").textContent = x.text;
  arata($("formular"), true);
  arata($("intrebare"), false);
  mesaj($("mesajCautare"), "");
  scrieAdresa();
  incarcaCampuri();
}
function cartelaTelevizor(x){
  if(x.web){ return legaturaScanare(x, "buton"); }
  var c = el("div", "card");
  c.appendChild(el("h2", "", x.text));
  c.appendChild(el("p", "nota", "Acest ecran se folosește pe televizor."));
  var m = el("div", "mesaj");
  if(x.televizor){ c.appendChild(butoane([buton("Deschide pe televizor", true, function(){ deschidePeTelevizor(x.id, m); })])); }
  c.appendChild(m);
  return c;
}
function butoane(lista){
  var d = el("div", "butoane");
  lista.forEach(function(b){ d.appendChild(b); });
  return d;
}

// ---- campurile felului (aceleasi randuri ca pe televizor) si previzualizarea
function parametri(){
  var p = new URLSearchParams();
  p.set("scaner", S.scaner);
  p.set("fel", S.fel);
  Object.keys(S.valori).forEach(function(k){
    var v = S.valori[k];
    if(Array.isArray(v)){ v.forEach(function(x){ p.append(k, x); }); } else { p.set(k, v); }
  });
  return p;
}
function pastreazaParametrii(){
  if(PASTRARE.ceas){ clearTimeout(PASTRARE.ceas); PASTRARE.ceas = null; }
  if(!S.parametriModificati || !S.scaner || !S.fel){ return; }
  var p = parametri(), semn = p.toString(), nr = versiuneParametri(p);
  p.set("actiune", "parametri");
  mesaj($("stareParametri"), "Se păstrează alegerile...");
  cerere("/api/scan-start", "POST", p, true).then(function(d){
    if(nr !== PASTRARE.versiune || semn !== parametri().toString() || d.depasit){ return; }
    mesaj($("stareParametri"), d.result ? "Alegerile au fost păstrate." :
      "Alegerile nu s-au păstrat: " + (d.message || ""), !d.result);
  }).catch(function(){
    if(nr === PASTRARE.versiune && semn === parametri().toString()){
      mesaj($("stareParametri"), "Alegerile nu s-au păstrat. Receptorul nu răspunde.", true);
    }
  });
}
function versiuneParametri(p){
  var nr = ++PASTRARE.versiune;
  try{
    sessionStorage.setItem("hdsScanClient", PASTRARE.client);
    sessionStorage.setItem("hdsScanVersiune", String(nr));
  }catch(e){}
  p.set("client", PASTRARE.client); p.set("versiune", String(nr));
  return nr;
}
function schimbaParametrii(){
  S.parametriModificati = true;
  citesteCampurile();
  pastreazaParametrii();
  incarcaCampuri();
}
window.addEventListener("pagehide", function(){
  if(S.parametriModificati){ citesteCampurile(); pastreazaParametrii(); }
});
function incarcaCampuri(){
  var nr = ++S.nrCampuri;
  mesaj($("previz"), "Se pregătește...");
  cerere("/api/scan?" + parametri().toString()).then(function(d){
    if(nr !== S.nrCampuri){ return; }
    if(!d.result){ goleste($("campuri")); mesaj($("previz"), d.message, true); return; }
    S.campuri = d;
    deseneazaCampuri(d);
    var il = $("inLucru"); il.textContent = d.in_lucru || ""; il.classList.toggle("ascuns", !d.in_lucru);
    deseneazaPrevizualizarea(d.previzualizare || {}, d.plan);
    if(d.stare){ deseneazaStarea(d.stare); }
  }).catch(function(){
    if(nr === S.nrCampuri){ mesaj($("previz"), "Receptorul nu răspunde.", true); }
  });
}
function deseneazaCampuri(d){
  var f = $("campuri");
  var focus = document.activeElement && document.activeElement.id;
  var derulari = {};
  Array.prototype.forEach.call(f.querySelectorAll(".bife"), function(b){ derulari[b.id] = b.scrollTop; });
  goleste(f);
  S.valori = {};
  d.campuri.forEach(function(c){
    var id = "c_" + c.cheie;
    var l = el("label", "eticheta", c.eticheta);
    l.htmlFor = id;
    f.appendChild(l);
    if(c.tip === "lista"){
      var s = el("select");
      s.id = id;
      var grupa = null, gasit = false;
      c.optiuni.forEach(function(o){
        if(o.grupa){ grupa = el("optgroup"); grupa.label = o.text; s.appendChild(grupa); return; }
        var op = el("option", "", o.text);
        op.value = o.cod;
        if(o.cod === c.valoare){ op.selected = true; gasit = true; }
        (grupa || s).appendChild(op);
      });
      if(!gasit){
        var gol = el("option", "", c.optiuni.length ? "Alege din listă" : "Lista e goală");
        gol.value = "";
        gol.disabled = true;
        gol.selected = true;
        s.insertBefore(gol, s.firstChild);
      }
      s.addEventListener("change", function(){ S.valori[c.cheie] = s.value; schimbaParametrii(); });
      f.appendChild(s);
      S.valori[c.cheie] = c.valoare;
    } else if(c.tip === "bife"){
      var cutie = el("div", "bife");
      cutie.id = id;
      var alese = c.valoare || [];
      c.optiuni.forEach(function(o){
        var r = el("label");
        var b = el("input");
        b.type = "checkbox";
        b.value = o.cod;
        b.checked = alese.indexOf(o.cod) !== -1;
        b.addEventListener("change", function(){ S.valori[c.cheie] = bifate(cutie); schimbaParametrii(); });
        r.appendChild(b);
        r.appendChild(el("span", "", o.text));
        cutie.appendChild(r);
      });
      f.appendChild(cutie);
      var lista = [];
      if(d.toti_permis){ lista.push(buton(d.bife_cu_canale ? "Bifează pe cei cu canale" : "Bifează toți", true, function(){ bifeaza(cutie, true, c.cheie, d.bife); })); }
      lista.push(buton("Niciunul", true, function(){ bifeaza(cutie, false, c.cheie); }));
      f.appendChild(butoane(lista));
      if(d.motor && d.toti_permis){ f.appendChild(el("p", "nota", "Antena are motor: sateliții bifați se caută pe rând, antena se rotește spre fiecare și îl termină înainte de următorul.")); }
      if(d.nota_bife){ f.appendChild(el("p", "nota", d.nota_bife)); }
      else if(d.motor){ f.appendChild(el("p", "nota", "Antena are motor: bifează numai sateliții pe care vrei să îi cauți, antena se rotește spre fiecare.")); }
      if(derulari[id]){ cutie.scrollTop = derulari[id]; }
      S.valori[c.cheie] = alese.slice();
    } else {
      var i = el("input", "text");
      i.id = id;
      i.type = "text";
      i.inputMode = "decimal";
      i.value = c.valoare || "";
      i.addEventListener("input", function(){
        S.valori[c.cheie] = i.value.trim(); S.parametriModificati = true;
        ++S.nrCampuri; // un raspuns de previzualizare mai vechi nu inlocuieste textul nou
        if(PASTRARE.ceas){ clearTimeout(PASTRARE.ceas); }
        PASTRARE.ceas = setTimeout(pastreazaParametrii, 300);
      });
      i.addEventListener("change", function(){ S.valori[c.cheie] = i.value.trim(); schimbaParametrii(); });
      f.appendChild(i);
      S.valori[c.cheie] = c.valoare || "";
    }
    if(c.nota){ f.appendChild(el("p", "nota", c.nota)); }
  });
  if(focus){ var e = $(focus); if(e){ e.focus(); } }
}
function bifate(cutie){
  return Array.prototype.filter.call(cutie.querySelectorAll("input"), function(b){ return b.checked; })
    .map(function(b){ return b.value; });
}
function bifeaza(cutie, da, cheie, numai){
  // numai: pozitiile de bifat (motorul USALS peste tot: cele cu canale); fara ea, toate
  Array.prototype.forEach.call(cutie.querySelectorAll("input"), function(b){ b.checked = da && (!numai || numai.indexOf(b.value) !== -1); });
  S.valori[cheie] = bifate(cutie);
  schimbaParametrii();
}
function deseneazaPrevizualizarea(p, plan){
  if(p.eroare){ mesaj($("previz"), p.eroare, true); return; }
  var text = p.text || "";
  if(p.intrebare){ text += (text ? " " : "") + p.intrebare; }
  mesaj($("previz"), text || "Gata de căutare.");
  // DVB-T2 / DAB+ prin satelit: planul de pe televizor (unde se roteste antena, cat dureaza, ce urmeaza)
  if(plan && plan.randuri && plan.randuri.length){
    var cutie = el("div", "plan");
    plan.randuri.forEach(function(r){ linie(cutie, r[0], r[1]); });
    if(plan.text){ cutie.appendChild(el("p", "nota", plan.text)); }
    // perechea randului „Fluxuri și setări” din ecranul scanarii de pe televizor: pagina /dabt2 (dabt2_web.py)
    var caleP = location.pathname.replace(/[/]+$/, ""), felFlux = caleP.slice(-6) === "/dvbt2" ? "t2" : (caleP.slice(-4) === "/dab" ? "dab" : "");
    if(felFlux){
      var pf = el("p", "nota", "Lista fluxurilor, adăugarea de mână și setările: ");
      var af = el("a", "", "Fluxuri și setări"); af.href = "/dabt2?fel=" + felFlux;
      pf.appendChild(af); cutie.appendChild(pf);
    }
    $("previz").appendChild(cutie);
  }
}
function plural(n, unu, multe){
  // regula romaneasca: singularul cu litere (unu = "un post", "o secundă"), pluralul fara "de": 2 posturi, 20 posturi
  if(n === 1){ return unu; }
  return n + " " + multe;
}
function durata(s){
  s = Math.max(0, parseInt(s, 10) || 0);
  if(s < 60){ return plural(s, "o secundă", "secunde"); }
  return Math.floor(s / 60) + " min " + ("0" + (s % 60)).slice(-2) + " s";
}
function citesteCampurile(){
  Array.prototype.forEach.call($("campuri").querySelectorAll("input.text"), function(i){
    S.valori[i.id.slice(2)] = i.value.trim();
  });
}

// ---- pornirea: acordul DVB-T2 sau al motorului si alegerea FEC-ului la DVB-S2, apoi se trimite iar
function cauta(confirmat, alegere){
  citesteCampurile();
  if(PASTRARE.ceas){ clearTimeout(PASTRARE.ceas); PASTRARE.ceas = null; }
  var p = parametri();
  versiuneParametri(p); // pornirea invalideaza autosalvarile mai vechi ale filei
  S.parametriModificati = false; // pagehide nu retrimite o autosalvare peste pornirea in asteptare
  if(confirmat){ p.set("confirmat", "1"); }
  if(alegere){ p.set("mod", alegere.mod); p.set("fec", alegere.fec); }
  $("cauta").disabled = true;
  mesaj($("mesajCautare"), "Se pornește căutarea pe televizor...");
  cerere("/api/scan-start", "POST", p).then(function(d){
    $("cauta").disabled = false;
    if(d.result){
      arata($("intrebare"), false);
      mesaj($("mesajCautare"), d.message || "Căutarea a pornit pe televizor.");
      mesaj($("mesajStare"), "");
      if(d.stare){ deseneazaStarea(d.stare); }
      try{ $("cardStare").scrollIntoView({block: "nearest", behavior: "smooth"}); }catch(e){}
      if(alegere){ S.valori.mod = alegere.mod; S.valori.fec = alegere.fec; incarcaCampuri(); }
      planificaStarea(1000);
      return;
    }
    if(d.intrebare){
      S.parametriModificati = true; pastreazaParametrii();
      arataIntrebarea(d.intrebare, null, d.plan, d.buton_da); mesaj($("mesajCautare"), ""); return;
    }
    if(d.de_ales){ arataIntrebarea(d.message, d.de_ales); mesaj($("mesajCautare"), ""); return; }
    mesaj($("mesajCautare"), d.message || "Căutarea nu a pornit.", true);
    if(d.stare){ deseneazaStarea(d.stare); }
  }).catch(function(){
    $("cauta").disabled = false;
    mesaj($("mesajCautare"), "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea.", true);
  });
}
function arataIntrebarea(text, deAles, plan, butonDa){
  // planul (DVB-T2 / DAB+) e deja in previzualizarea de deasupra: aici numai textul si butoanele
  S.asteptare = deAles;
  $("intrebareText").textContent = text || "";
  var cutie = $("deAles");
  goleste(cutie);
  if(deAles){
    deAles.forEach(function(x, i){
      var r = el("label");
      var b = el("input");
      b.type = "radio";
      b.name = "deAles";
      b.value = String(i);
      b.checked = i === 0;
      r.appendChild(b);
      r.appendChild(el("span", "", x.text));
      cutie.appendChild(r);
    });
    $("intrebareDa").textContent = "Caută cu aceasta";
  } else {
    $("intrebareDa").textContent = butonDa || "Caută totuși";
  }
  arata($("intrebare"), true);
}
$("intrebareDa").addEventListener("click", function(){
  if(S.asteptare){
    var ales = $("deAles").querySelector("input:checked");
    var x = S.asteptare[ales ? parseInt(ales.value, 10) : 0];
    S.asteptare = null;
    cauta(false, x);
  } else {
    cauta(true, null);
  }
});
$("intrebareNu").addEventListener("click", function(){
  S.asteptare = null;
  arata($("intrebare"), false);
  mesaj($("mesajCautare"), "Căutarea nu a pornit.");
});
$("cauta").addEventListener("click", function(){ arata($("intrebare"), false); cauta(false, null); });

// ---- starea cautarii de pe televizor (se cere din nou abia dupa raspuns, niciodata pe un cronometru fix)
function planificaStarea(ms){
  if(S.ceasStare){ clearTimeout(S.ceasStare); }
  S.ceasStare = setTimeout(incarcaStarea, ms);
}
function incarcaStarea(){
  S.ceasStare = null;
  cerere("/api/scan-state").then(function(d){
    deseneazaStarea(d);
    if(d.activ){ planificaStarea(document.hidden ? 5000 : (d.in_curs ? 1500 : 4000)); }
  }).catch(function(){ planificaStarea(5000); });
}
// reteaua citita la sfarsitul scanarii (aceleasi texte ca pe televizor, deja traduse) si frecventele ei
function deseneazaReteaua(r){
  var cutie = $("reteaGasita");
  arata(cutie, !!(r && r.nume));
  if(!r || !r.nume){ return; }
  $("reteaTitlu").textContent = r.titlu || "";
  $("reteaNume").textContent = r.nume;
  var date = $("reteaDate");
  goleste(date);
  (r.date || "").split("\\n").forEach(function(x){ if(x){ date.appendChild(el("div", "", x)); } });
  $("reteaIndiciu").textContent = r.indiciu || "";
  arata($("reteaIndiciu"), !!r.indiciu);
  var fr = r.frecvente || [];
  arata($("reteaFrecvente"), fr.length > 0);
  $("reteaFrecventeTitlu").textContent = r.frecvente_titlu || "";
  var cap = $("reteaFrecventeCap");
  goleste(cap);
  (r.frecvente_coloane || []).forEach(function(x){ cap.appendChild(el("th", "", x)); });
  var corp = $("reteaFrecventeRanduri");
  goleste(corp);
  fr.forEach(function(m){
    var tr = el("tr", "", "");
    [m.mhz, m.mod, m.sr, m.tsid].forEach(function(v){ tr.appendChild(el("td", "", v === null || v === undefined ? "" : String(v))); });
    corp.appendChild(tr);
  });
}
function deseneazaStarea(d){
  var card = $("cardStare");
  if(!d || (!d.activ && !d.inchisa)){ arata(card, false); return; }
  arata(card, true);
  $("scanSignal").textContent = d.signal_text || "";
  arata($("scanSignal"), !!d.signal_text && !d.panou);
  var titlu = d.titlu ? "Căutarea: " + d.titlu : "Căutarea de pe televizor";
  if(d.activ && d.din_web === false){ titlu += " (pornită din telecomandă)"; }
  $("titluStare").textContent = titlu;
  $("bara").style.width = (d.procent === null || d.procent === undefined ? 0 : d.procent) + "%";
  var linii = $("liniiStare");
  goleste(linii);
  var panel = $("scanPanou"), p = d.fel_lucru !== "fluxuri" && !d.oprita && d.panou;
  goleste(panel);
  arata(panel, !!p);
  $("scanColoane").classList.toggle("cuPanou", !!p);
  var fel = d.in_curs ? "în curs" : (d.oprita ? "oprită" : (d.eroare ? "terminată cu eroare" : "terminată"));
  var f = d.fel_lucru === "fluxuri" ? (d.fluxuri || {}) : null;
  arata($("bara").parentNode, !f);          // scanarea DAB+ / DVB-T2 nu are procent: pasii sunt in randuri
  if(f && f.fata === "inainte"){ fel = "așteaptă pornirea pe televizor"; }
  if(f && f.fata === "sfarsit"){
    fel = d.eroare ? "nu a mers" : ((f.posturi || []).length ? "terminată, alege ce pornești" : "terminată, nimic găsit");
  }
  if(f && d.alegere === "asculta"){ fel = "terminată, postul ales merge pe televizor"; }
  if(f && d.alegere === "inapoi"){ fel = "terminată, canalul de dinainte merge pe televizor"; }
  linie(linii, "Starea", d.reluare ? d.stare_text : fel);
  if(f){
    var unu = f.fel === "dab" ? "un post" : "un program", multe = f.fel === "dab" ? "posturi" : "programe";
    linie(linii, "Satelitul", f.satelit);
    linie(linii, "Transponderul", f.transponder);
    linie(linii, "Pe televizor", d.stare_text);
    linie(linii, "Detaliul tehnic", f.detaliu);
    if(f.fata === "sfarsit" && f.fara_sunet && (f.posturi || []).length){
      linie(linii, "Ascultarea", "nu merge încă pe acest receptor (în lucru)");
    }
    if(f.fata === "in_curs"){ linie(linii, "Timp scurs", durata(f.secunde)); }
    (f.grupe || []).forEach(function(g){
      linie(linii, g.nume, g.stare === "invat" ? "citesc lista..." : plural(g.numar || 0, unu, multe));
    });
    if(f.fata === "sfarsit" && f.pozitie_inainte && f.are_canal){ linie(linii, "Canalul tău era pe", f.pozitie_inainte); }
  } else {
    linie(linii, "Pe televizor", d.reluare ? d.intrebare : d.stare_text);
    linie(linii, "Canale găsite", d.canale);
    if(d.transpondere){ linie(linii, "Transpondere", d.transpondere[0] + " din " + d.transpondere[1]); }
    if(d.in_curs){ linie(linii, "Timp rămas", d.timp_ramas); }
    linie(linii, "Recepție", d.retea);
    linie(linii, "Transponder", d.in_curs ? d.transponder : "");
    linie(linii, "Trecerea", d.trecere);
    if(d.in_curs && d.ultimele && d.ultimele.length){ linie(linii, "Ultimele canale", d.ultimele.slice(-5).join(", ")); }
    if(p){
      panel.appendChild(el("h3", "", p.titlu));
      function meter(label, value, kind){
        panel.appendChild(el("div", "", label));
        var track = el("div", "bara " + kind), fill = el("div");
        fill.style.width = Math.max(0, Math.min(100, value || 0)) + "%";
        track.appendChild(fill);
        panel.appendChild(track);
      }
      meter(p.text_nivel, d.in_curs ? p.nivel : p.bara_nivel, "nivel");
      meter(p.text_calitate, d.in_curs ? p.calitate : p.bara_calitate, "calitate");
      if(p.stare){ panel.appendChild(el("p", "nota", p.stare)); }
      linie(panel, "Pe tipuri", [p.tipuri, p.acces, p.nou].filter(function(x){ return x; }).join("\\n"));
      if(p.video){ linie(panel, "Video (tipul declarat)", p.video); }
      if(p.date){ linie(panel, "Ascunse", p.date); }
    }
  }
  var rez = $("rezultat");
  goleste(rez);
  // casetele cifrelor, ca pe televizor; atunci lista are numai restul randurilor
  var cs = d.casete, cutie = $("casete");
  goleste(cutie);
  arata(cutie, !!(cs && cs.casete && cs.casete.length));
  if(cs && cs.casete && cs.casete.length){
    cs.casete.forEach(function(c){
      var k = el("div", "caseta " + c.cheie + (c.cheie === "transp" || c.cheie === "durata" ? " lata" : ""), "");
      k.appendChild(el("small", "", c.eticheta));
      k.appendChild(el("b", "", c.cifra));
      if(c.sub){ k.appendChild(el("span", "", c.sub)); }
      cutie.appendChild(k);
    });
    if(cs.loc){ cutie.appendChild(el("div", "loc", cs.loc)); }
  }
  ((cs && cs.casete && cs.casete.length) ? (cs.rest || []) : (d.rezultat || [])).forEach(function(r){ rez.appendChild(el("li", "", r)); });
  deseneazaReteaua(d.retea_gasita);
  // Oferta sta in rezultat, ca pe televizor; nu porneste citirea pistelor.
  arata($("pisteDupa"), !!(d.gata && d.canale > 0 && d.fel_lucru !== "fluxuri"));
  deseneazaPosturile(d, f);
  var brut = (f && d.text_brut) ? d.text_brut : "";
  arata($("textBrut"), !!brut);
  if($("textBrutPre").textContent !== brut){ $("textBrutPre").textContent = brut; }
  var b = $("opreste");
  arata(b, !!d.activ);
  b.textContent = d.in_curs ? "Oprește căutarea" : "Închide rezultatul pe televizor";
  arata($("keepResult"), !!(d.reluare || d.confirm_result || d.dab_dupa_terestru));
  $("keepResult").textContent = d.reia_label || d.keep_label || "";
  $("keepResult").dataset.actiune = d.reluare ? "reia" : "keep";
  b.dataset.actiune = d.reluare ? "renunta" : "";
  if(d.reluare){ b.textContent = d.opreste_label; }
  if(d.confirm_result){ b.textContent = d.discard_label || ""; }
  if(f){
    if(f.fata === "sfarsit"){ b.textContent = f.text_inapoi || "Înapoi la canalul meu"; }
    else if(f.fata === "inainte"){ b.textContent = "Renunță"; }
    else if(f.fata === "in_curs"){ b.textContent = "Oprește scanarea"; }
  }
  // al doilea buton: „Pornește scanarea" cand ecranul de pe televizor asteapta pornirea (deschis din telecomanda),
  // „Caută din nou" cand scanarea s-a terminat fara rezultat
  var dn = $("dinNou");
  var inainte = !!(f && d.activ && f.fata === "inainte");
  arata(dn, inainte || !!(f && d.activ && f.fata === "sfarsit" && !(f.posturi || []).length));
  dn.textContent = inainte ? "Pornește scanarea" : "Caută din nou";
  dn.setAttribute("data-actiune", inainte ? "porneste" : "din_nou");
}
// ---- DVB-T2 / DAB+ prin satelit: posturile gasite pe ansambluri (multiplexuri), ca pe televizor: capul grupei cu
// numarul posturilor, apoi posturile ei, fiecare cu butonul lui (ca OK pe randul lui la televizor)
function deseneazaPosturile(d, f){
  var cutie = $("posturiGasite");
  var posturi = f && d.activ && f.fata === "sfarsit" ? (f.posturi || []) : [];
  // ca tasta verde de pe televizor: „Pornește” si la DAB+ cat ascultarea e „(în lucru)”
  var textButon = f && f.fel === "dab" && !f.fara_sunet ? "Ascultă" : "Pornește";
  // lista se reface numai cand s-a schimbat: altfel starea citita din nou ar inlocui butoanele sub degetul omului
  var semn = JSON.stringify([posturi, textButon]);
  if(semn === S.posturiSemn){ return; }
  S.posturiSemn = semn;
  goleste(cutie);
  arata(cutie, posturi.length > 0);
  var unu = f && f.fel === "dab" ? "post" : "program", multe = f && f.fel === "dab" ? "posturi" : "programe";
  var numar = {};
  posturi.forEach(function(p){ numar[p.grup] = (numar[p.grup] || 0) + 1; });
  var grupa = null;
  // numarul trimis la „asculta” e locul postului in lista intreaga (posturi() pe receptor), nu in grupa
  posturi.forEach(function(p, i){
    if(p.grup !== grupa){
      grupa = p.grup;
      var g = el("div", "grupaPosturi");
      g.appendChild(el("b", "", p.grup));
      g.appendChild(el("small", "", plural(numar[p.grup], unu, multe)));
      cutie.appendChild(g);
    }
    var r = el("div", "post");
    var t = el("div");
    t.appendChild(el("b", "", p.nume));
    if(f.fel !== "dab" && p.fel){ t.appendChild(el("small", "", p.fel)); }
    r.appendChild(t);
    r.appendChild(buton(textButon, false, function(){ alegeFlux("asculta", i, this); }));
    cutie.appendChild(r);
  });
}
function alegeFlux(actiune, post, b){
  var p = new URLSearchParams();
  p.set("actiune", actiune);
  if(post !== null && post !== undefined){ p.set("post", String(post)); }
  if(b){ b.disabled = true; }
  cerere("/api/scan-streams", "POST", p).then(function(d){
    if(b){ b.disabled = false; }
    mesaj($("mesajStare"), d.message, !d.result);
    if(d.stare){ deseneazaStarea(d.stare); }
    planificaStarea(1000);
  }).catch(function(){
    if(b){ b.disabled = false; }
    mesaj($("mesajStare"), "Receptorul nu răspunde.", true);
  });
}
$("dinNou").addEventListener("click", function(){ alegeFlux(this.getAttribute("data-actiune") || "din_nou", null, this); });
$("keepResult").addEventListener("click", function(){
  const b = this; b.disabled = true;
  cerere("/api/scan-stop", "POST", new URLSearchParams({actiune: b.dataset.actiune})).then(function(d){
    b.disabled = false;
    mesaj($("mesajStare"), d.message, !d.result);
    if(d.stare){ deseneazaStarea(d.stare); }
    planificaStarea(1000);
  }).catch(function(){ b.disabled = false; });
});
$("opreste").addEventListener("click", function(){
  var b = $("opreste");
  b.disabled = true;
  cerere("/api/scan-stop", "POST", new URLSearchParams({actiune: b.dataset.actiune})).then(function(d){
    b.disabled = false;
    mesaj($("mesajStare"), d.message, !d.result);
    if(d.stare){ deseneazaStarea(d.stare); }
    planificaStarea(1000);
  }).catch(function(){
    b.disabled = false;
    mesaj($("mesajStare"), "Receptorul nu răspunde.", true);
  });
});

// ---- orientarea si setarea antenei (numai citire; ecranele de setari se deschid pe televizor)
var MODURI = {simple: "simplu", advanced: "avansat", nothing: "oprit (nimic conectat)", loopthrough: "legat prin alt tuner",
  satposdepends: "depinde de alt tuner", equal: "la fel ca alt tuner", enabled: "pornit"};
var DISEQC = {single: "un singur satelit", toneburst_a_b: "Toneburst A/B", diseqc_a_b: "DiSEqC A/B",
  diseqc_a_b_c_d: "DiSEqC A/B/C/D", positioner: "motor (USALS)", positioner_select: "motor, sateliți aleși"};
var LNB = {universal_lnb: "universal", c_band: "banda C", c_band_5750: "Banda C (5750)", user_defined: "definit de utilizator", unicable: "Unicable",
  jess: "JESS"};

function incarcaAntena(lat, lon){
  var cale = "/api/antenna";
  if(lat !== undefined){ cale += "?lat=" + encodeURIComponent(lat) + "&lon=" + encodeURIComponent(lon); }
  cerere(cale).then(function(d){
    if(!d.result){ mesaj($("incarcare"), d.message, true); arata($("incarcare"), true); return; }
    var calculator = S.antena && S.antena.calculator;
    S.antena = d;
    deseneazaAntena(calculator && lat !== undefined ? calculator.ales : null);
    planificaSemnalul(2000);
  }).catch(function(){ mesaj($("incarcare"), "Receptorul nu răspunde.", true); arata($("incarcare"), true); });
}
function intrariAntena(){
  var s = sectiune("antena");
  if(!s){ return []; }
  var lista = [];
  s.copii.forEach(function(c){ if(c.tip === "grup"){ lista = lista.concat(c.copii); } else { lista.push(c); } });
  return lista;
}
function deseneazaAntena(satelitAles){
  var panou = $("panouAntena");
  goleste(panou);
  intrariAntena().forEach(function(x){
    var c = el("div", "card");
    var cheie = x.antena || x.id;
    c.id = "antena-" + cheie;
    c.appendChild(el("h2", "", x.text));
    var m = el("div", "mesaj");
    if(x.antena === "tuner"){ cartelaTunere(c); }
    else if(x.antena === "lnb"){ cartelaLnb(c); legaturaPagina(c, x, "Schimbă LNB-ul"); }
    else if(x.antena === "motor"){
      c.appendChild(el("p", "nota", "Unde se află antena și cât mai are de mers, pe pagina rotirii."));
      var a = el("a", "buton", "Deschide pagina rotirii");
      a.href = x.web || "/motor";
      c.appendChild(butoane([a]));
    }
    else if(x.antena === "calculator"){ cartelaCalculator(c, satelitAles); }
    else if(x.antena === "locul"){
      var loc = (S.antena && S.antena.locul) || {};
      c.appendChild(el("p", "mesaj" + (loc.stabilit ? "" : " avert"), loc.stabilit ? loc.text :
        "Nestabilit: motorul USALS nu rotește antena spre niciun satelit până nu alegi locul."));
      legaturaPagina(c, x, "Schimbă locul antenei");
    }
    else if(x.antena === "semnal"){ cartelaSemnal(c); legaturaPagina(c, x, "Deschide Găsire semnal"); }
    else if(x.antena === "diseqc"){
      c.appendChild(el("p", "nota", "Proba trimite comenzi la comutator sau la motor și arată pe televizor ce răspunde fiecare intrare. Se pornește din telecomandă."));
    }
    else { c.appendChild(el("p", "nota", "Acest ecran se folosește pe televizor.")); }
    if(x.televizor && x.antena !== "motor"){
      c.appendChild(butoane([buton("Deschide pe televizor", true, function(){ deschidePeTelevizor(x.id, m); })]));
    }
    c.appendChild(m);
    panou.appendChild(c);
  });
  if(S.tintaAntena){
    var tinta = $("antena-" + S.tintaAntena);
    if(tinta){ tinta.classList.add("evidentiat"); tinta.scrollIntoView({block: "start"}); }
  }
}
// pagina web a unei intrari (web= din menu.xml), cand intrarea are una: /antenna/lnb si /antenna/signal (antena_web.py)
function legaturaPagina(c, x, text){
  if(!x.web){ return; }
  var a = el("a", "buton", text);
  a.href = adresa(x.web);
  c.appendChild(butoane([a]));
}
function tunereSatelit(){
  return ((S.antena && S.antena.tunere) || []).filter(function(t){ return t.satelit; });
}
function cartelaTunere(c){
  if(S.antena && S.antena.avertizare_model){ c.appendChild(el("p", "nota", S.antena.avertizare_model)); }
  if(S.antena && S.antena.fbc_sincron){
    c.appendChild(el("p", "nota", S.antena.fbc_sincron.text));
    var ar = el("a", "buton", S.antena.fbc_sincron.buton); ar.href = S.antena.fbc_sincron.web;
    c.appendChild(butoane([ar]));
  }
  if(S.antena && S.antena.preferat){ randTunerPreferat(c, S.antena.preferat); }
  var tunere = (S.antena && S.antena.tunere) || [];
  if(!tunere.length){
    c.appendChild(el("p", "nota", "Receptorul nu arată niciun tuner."));
    if(S.antena && S.antena.rezerva){ randRezerva(c, S.antena.rezerva); }
    return;
  }
  tunere.forEach(function(t){
    c.appendChild(el("p", "subtitlu", t.descriere || ("Tuner " + t.litera)));
    var tipuri = [];
    if(t.satelit){ tipuri.push("satelit"); }
    if(t.cablu){ tipuri.push("cablu"); }
    if(t.terestru){ tipuri.push("terestru"); }
    if(t.atsc){ tipuri.push("ATSC"); }
    linie(c, "Recepție", tipuri.join(", "));
    linie(c, "Mod", MODURI[t.mod] || t.mod);
    if(t.tip_alegeri){ randContractTuner(c, t, true); }
    if(t.mod_alegeri){ randContractTuner(c, t, false); }
    if(t.combinat){ randLegat(c, t); }
    if(t.auto){ randAuto(c, t); }
    if(t.fbc){ c.appendChild(el("p", "nota", t.fbc)); }
    if(t.satelit){
      if(t.simplu){ randAntenaSimpla(c, t); }
      if(t.diseqc){ linie(c, "Comutare", DISEQC[t.diseqc] || t.diseqc); }
      if(t.proba_porturi){ linie(c, "DiSEqC", t.proba_porturi); }
      linie(c, "Motor", t.motor ? "da" : "nu");
      if(t.motor){
        var rotire = el("a", "buton", "Rotirea antenei" + " (DiSEqC 1.2)");
        rotire.href = adresa("/motor");
        c.appendChild(rotire);
      }
      if(t.usals){ linie(c, "Locul pentru USALS", t.usals_text); }
      if(t.loc_nestabilit){
        var fara = el("p", "nota eroare", "Motorul USALS are nevoie de locul antenei ca să știe încotro să rotească antena. Alege țara și orașul sau scrie coordonatele.");
        c.appendChild(fara);
        var alege = el("a", "buton", "Alege locul antenei");
        alege.href = adresa("/antenna/location");
        c.appendChild(alege);
      }
      if(t.sateliti && t.sateliti.length){
        linie(c, "Sateliți", t.motor ? t.sateliti.length + " (toți din lista motorului)" :
          t.sateliti.map(function(s){ return s.text; }).join(", "));
      }
      if(t.satelit_fix_alegeri && t.satelit_fix_alegeri.length){
        var select = el("select", "");
        select.setAttribute("aria-label", "Satelit (antenă fixă)");
        t.satelit_fix_alegeri.forEach(function(s){
          var option = el("option", "", s[1]); option.value = s[0]; select.appendChild(option);
        });
        select.value = t.satelit_fix;
        var aplica = el("button", "buton", "Alege satelitul");
        var stare = el("p", "nota");
        aplica.type = "button";
        aplica.onclick = function(){
          aplica.disabled = true;
          var p = new URLSearchParams({slot: t.slot, fel: "satelit", pozitie: select.value});
          cerere("/api/tuner-linked", "POST", p).then(function(d){
            if(d.result){ location.href = adresa(d.pagina); return; }
            mesaj(stare, d.message, true); aplica.disabled = false;
          }).catch(function(){ mesaj(stare, "Receptorul nu răspunde.", true); aplica.disabled = false; });
        };
        c.appendChild(select); c.appendChild(aplica); c.appendChild(stare);
      }
    }
  });
  if(S.antena.rezerva){ randRezerva(c, S.antena.rezerva); }
  c.appendChild(el("p", "nota", "Configurarea completă a tunerului se face pe televizor, în Setări tuner. Dacă LNB-ul este deja configurat, poți schimba Unicable I / II (JESS) din legătura de mai jos."));
  var unicable = el("a", "buton", "Unicable I / II (JESS)");
  unicable.href = adresa("/antenna/lnb") + "#cardUnicable";
  c.appendChild(butoane([unicable]));
}
function randAntenaSimpla(c, t){
  var d = t.simplu, mod = el("select", ""), porturi = [], stare = el("p", "nota");
  var legenda = el("label", "eticheta", "Conectarea antenei");
  d.alegeri.forEach(function(a){ var o = el("option", "", a.text); o.value = a.valoare; mod.appendChild(o); });
  mod.value = d.mod; legenda.appendChild(mod); c.appendChild(legenda);
  c.appendChild(el("p", "nota", "A/B: două porturi. A/B/C/D: patru porturi. Alege satelitul fiecărui port; salvează la final."));
  d.porturi.forEach(function(p){
    var rand = el("label", "eticheta", "Port " + p.port), select = el("select", "");
    p.alegeri.forEach(function(a){ var o = el("option", "", a.text); o.value = a.valoare; select.appendChild(o); });
    select.value = p.valoare; rand.appendChild(select); c.appendChild(rand);
    porturi.push({port: p.port, rand: rand, select: select});
  });
  porturi.forEach(function(p, i){
    p.extra = el("label", "eticheta", d.etichetaVecin.replace("%s", p.port));
    p.neighbor = el("select", "");
    p.extra.appendChild(p.neighbor); c.appendChild(p.extra);
    p.refresh = function(value){
      p.neighbor.textContent = "";
      p.neighbor.add(new Option(d.faraVecin, "3601"));
      var first = Number(p.select.value);
      if(first < 3600){
        d.porturi[i].alegeri.forEach(function(a){
          var other = Number(a.valoare), delta = Math.abs(first - other);
          if(other < 3600 && delta && Math.min(delta, 3600 - delta) <= 10){
            p.neighbor.add(new Option(a.text, a.valoare));
          }
        });
      }
      p.neighbor.value = value;
    };
    p.select.onchange = function(){ p.refresh("3601"); vizibile(); };
    p.refresh(d.porturi[i].vecin);
  });
  function vizibile(){
    var active = {single: "A", toneburst_a_b: "AB", diseqc_a_b: "AB", diseqc_a_b_c_d: "ABCD"}[mod.value] || "";
    porturi.forEach(function(p){
      p.rand.hidden = active.indexOf(p.port) < 0;
      p.extra.hidden = p.rand.hidden || p.neighbor.options.length < 2;
    });
  }
  mod.onchange = vizibile; vizibile();
  var salva = el("button", "buton", "Salvează"), inapoi = el("button", "buton", "Renunță");
  salva.type = inapoi.type = "button";
  inapoi.onclick = function(){
    mod.value = d.mod;
    porturi.forEach(function(p, i){ p.select.value = d.porturi[i].valoare; p.refresh(d.porturi[i].vecin); });
    vizibile(); mesaj(stare, "", false);
  };
  salva.onclick = function(){
    salva.disabled = inapoi.disabled = true;
    var p = new URLSearchParams({slot: t.slot, simplu: mod.value, anterior: d.anterior});
    porturi.forEach(function(x){
      if(!x.rand.hidden){ p.set("port_" + x.port, x.select.value); p.set("vecin_" + x.port, x.neighbor.value); }
    });
    cerere("/api/tuner-linked", "POST", p).then(function(r){
      if(r.confirma_porturi && window.confirm(r.message)){
        p.set("confirma_porturi", "1");
        return cerere("/api/tuner-linked", "POST", p);
      }
      return r;
    }).then(function(r){
      if(r.result){ location.reload(); return; }
      mesaj(stare, r.message, true); salva.disabled = inapoi.disabled = false;
    }).catch(function(){ mesaj(stare, "Receptorul nu răspunde.", true); salva.disabled = inapoi.disabled = false; });
  };
  c.appendChild(butoane([salva, inapoi])); c.appendChild(stare);
}
var PREFERAT = {generatie: 0, activ: true};
window.addEventListener("pagehide", function(){ PREFERAT.activ = false; PREFERAT.generatie++; });
window.addEventListener("pageshow", function(e){
  PREFERAT.activ = true;
  if(e.persisted && S.sectiune === "antena" && S.antena && S.antena.preferat){ incarcaAntena(); }
});
function randTunerPreferat(c, p){
  c.appendChild(el("p", "subtitlu", "Tuner preferat"));
  var select = el("select", ""); select.setAttribute("aria-label", "Tuner preferat");
  (p.alegeri || []).forEach(function(a){
    var o = el("option", "", a.text); o.value = a.valoare; select.appendChild(o);
  });
  select.value = p.valoare;
  var salvare = el("button", "buton", "Păstrează alegerea"); salvare.type = "button";
  var anulare = el("button", "buton", "Anulează"); anulare.type = "button";
  var stare = el("p", "nota");
  anulare.onclick = function(){ select.value = p.valoare; mesaj(stare, ""); };
  salvare.onclick = function(){
    var generatie = PREFERAT.generatie;
    function actual(){ return PREFERAT.activ && generatie === PREFERAT.generatie && c.isConnected && S.sectiune === "antena"; }
    salvare.disabled = anulare.disabled = select.disabled = true;
    cerere("/api/tuner-linked", "POST", new URLSearchParams({preferat: select.value, anterior: p.valoare})).then(function(d){
      if(!actual()){ return; }
      if(d.result){ incarcaAntena(); } else { mesaj(stare, d.message, true); }
    }).catch(function(){ if(actual()){ mesaj(stare, "Receptorul nu răspunde.", true); } }).finally(function(){
      if(actual()){ salvare.disabled = anulare.disabled = select.disabled = false; }
    });
  };
  c.appendChild(select); c.appendChild(butoane([salvare, anulare])); c.appendChild(stare);
}
// tunerul de rezerva din retea (ca ultimul rand din Setari tuner): receptorul ales, starea si legatura spre alegere
function randRezerva(c, r){
  c.appendChild(el("p", "subtitlu", "Tuner de rezervă din rețea"));
  linie(c, "Receptorul din casă", r.text);
  (r.linii || []).forEach(function(t){ c.appendChild(el("p", "nota", t)); });
  var a = el("a", "buton", "Alege receptorul");
  a.href = adresa(r.adresa);
  c.appendChild(butoane([a]));
}
// tunerul B porneste singur daca are semnal: starea probei automate, ca randul din Setari tuner, si "Încearcă din nou"
function randAuto(c, t){
  linie(c, "Pornire automată", t.auto.text);
  if(!t.auto.proba){ return; }
  var stare = el("p", "nota");
  var b = el("button", "buton", "Încearcă din nou");
  b.type = "button";
  b.onclick = function(){
    b.disabled = true;
    cerere("/api/tuner-b-test", "POST", new URLSearchParams()).then(function(d){
      if(!d.result){ mesaj(stare, d.message, true); b.disabled = false; return; }
      incarcaAntena();
    }).catch(function(){ mesaj(stare, "Receptorul nu răspunde.", true); b.disabled = false; });
  };
  c.appendChild(b);
  c.appendChild(stare);
}
// tunerul combinat DVB-T2/C: "Legat la" (antena terestra sau cablu), aceeasi alegere ca pe televizor
function randContractTuner(c, t, tip){
  var titlu = tip ? "Tipul tunerului" : (t.intrari_fbc ? "Configurare FBC" : "Mod");
  var select = el("select", ""); select.setAttribute("aria-label", titlu);
  (tip ? t.tip_alegeri : t.mod_alegeri).forEach(function(a){
    var o = el("option", "", a.text); o.value = a.valoare; select.appendChild(o);
  });
  select.value = tip ? t.tip : t.mod;
  var intrare = el("select", ""); intrare.setAttribute("aria-label", "Intrare FBC cu mufă");
  (t.intrari_fbc || []).forEach(function(a){
    var o = el("option", "", a.text); o.value = a.valoare; intrare.appendChild(o);
  });
  intrare.value = t.intrare_fbc || "";
  function arataIntrare(){ intrare.hidden = tip || ["equal", "loopthrough"].indexOf(select.value) < 0; }
  select.onchange = arataIntrare; arataIntrare();
  var b = el("button", "buton", "Păstrează alegerea"), stare = el("p", "nota");
  b.type = "button";
  b.onclick = function(){
    b.disabled = true;
    var p = new URLSearchParams({slot: t.slot});
    p.set(tip ? "tip" : "mod", select.value);
    p.set("anterior", tip ? t.tip : t.mod);
    if(!tip && t.intrari_fbc){ p.set("intrare_anterioara", t.intrare_fbc); }
    if(!intrare.hidden){ p.set("intrare", intrare.value); }
    cerere("/api/tuner-linked", "POST", p).then(function(d){
      if(d.result){ incarcaAntena(); return; }
      mesaj(stare, d.message, true); b.disabled = false;
    }).catch(function(){ mesaj(stare, "Receptorul nu răspunde.", true); b.disabled = false; });
  };
  var eticheta = el("label", "", titlu); eticheta.appendChild(select);
  c.appendChild(eticheta); c.appendChild(intrare); c.appendChild(b); c.appendChild(stare);
  if(tip && t.ajutor_tip){ c.appendChild(el("p", "nota", t.ajutor_tip)); }
  if(t.eroare_fbc){ c.appendChild(el("p", "nota eroare", t.eroare_fbc)); }
}
function randLegat(c, t){
  linie(c, "Legat la", t.legat_text);
  var stare = el("p", "nota");
  var lista = (t.legat_alegeri || []).map(function(a){
    var b = el("button", "buton", a.text);
    b.type = "button";
    b.disabled = a.valoare === t.legat;
    b.onclick = function(){
      var p = new URLSearchParams();
      p.set("slot", t.slot);
      p.set("fel", a.valoare);
      mesaj(stare, "Se salvează...");
      cerere("/api/tuner-linked", "POST", p).then(function(d){
        if(!d.result){ mesaj(stare, d.message, true); return; }
        incarcaAntena();
      }).catch(function(){ mesaj(stare, "Receptorul nu răspunde.", true); });
    };
    return b;
  });
  if(lista.length){ c.appendChild(butoane(lista)); }
  c.appendChild(stare);
}
function cartelaLnb(c){
  var tunere = tunereSatelit();
  if(!tunere.length){ c.appendChild(el("p", "nota", (S.antena && S.antena.avertizare_model) || "Receptorul nu are tuner de satelit.")); return; }
  tunere.forEach(function(t){
    var lnb = t.lnb || [];
    if(!lnb.length){
      linie(c, "Tuner " + t.litera, (MODURI[t.mod] || t.mod || "-") + (t.legat_de ? " (Tuner " + t.legat_de + ")" : ""));
      return;
    }
    lnb.forEach(function(l){
      var nume = "Tuner " + t.litera + (l.numar ? ", LNB " + l.numar : "");
      var text = LNB[l.fel] || l.fel || "-";
      if(l.lof_jos){
        text += ": " + l.lof_jos + (l.lof_sus && l.lof_sus !== l.lof_jos ? " / " + l.lof_sus : "") + " MHz";
        if(l.prag){ text += ", prag " + l.prag + " MHz"; }
      }
      linie(c, nume, text);
    });
    if(t.mod === "simple"){ c.appendChild(el("p", "nota", "În modul simplu receptorul folosește LNB-ul universal de mai sus.")); }
  });
  c.appendChild(el("p", "nota", "Tipul, oscilatoarele, tensiunea, tonul și portul se schimbă pe pagina Configurare LNB, cu verificarea semnalului înainte de păstrare."));
}
function busola(az, puncte, eticheta){
  var NS = "http://www.w3.org/2000/svg", s = document.createElementNS(NS, "svg");
  s.setAttribute("viewBox", "0 0 220 220"); s.setAttribute("class", "busola"); s.setAttribute("role", "img");
  s.setAttribute("aria-label", eticheta || "");
  function n(tip, a){ var e = document.createElementNS(NS, tip); Object.keys(a).forEach(function(k){ e.setAttribute(k, a[k]); }); s.appendChild(e); return e; }
  function x(u, r){ return 110 + Math.sin(u * Math.PI / 180) * r; }
  function y(u, r){ return 110 - Math.cos(u * Math.PI / 180) * r; }
  n("circle", {cx: 110, cy: 110, r: 96, fill: "none", stroke: "currentColor", "stroke-opacity": ".35", "stroke-width": 2});
  for(var i = 0; i < 16; i++){
    var l = i % 4 ? 6 : 12;
    n("line", {x1: x(i * 22.5, 96 - l), y1: y(i * 22.5, 96 - l), x2: x(i * 22.5, 96), y2: y(i * 22.5, 96), stroke: "currentColor", "stroke-opacity": ".5"});
  }
  (puncte && puncte.length === 4 ? puncte : ["N", "E", "S", "V"]).forEach(function(t, i){
    var e = n("text", {x: x(i * 90, 76), y: y(i * 90, 76) + 6, "text-anchor": "middle", "font-size": 18, "font-weight": i ? 400 : 700, fill: "currentColor"});
    e.textContent = t;
  });
  n("line", {x1: 110, y1: 110, x2: x(az, 66), y2: y(az, 66), stroke: "#2e8bff", "stroke-width": 5, "stroke-linecap": "round"});
  n("circle", {cx: x(az, 66), cy: y(az, 66), r: 8, fill: "#2e8bff"});
  n("circle", {cx: 110, cy: 110, r: 5, fill: "currentColor"});
  return s;
}
function cartelaCalculator(c, satelitAles){
  var k = (S.antena && S.antena.calculator) || {sateliti: []};
  if(k.eroare && !k.sateliti.length && k.sursa !== "nestabilit"){ c.appendChild(el("p", "nota eroare", k.eroare)); return; }
  var doua = el("div", "doua");
  var cLat = el("div"), cLon = el("div");
  var lLat = el("label", "eticheta", "Latitudine (grade, nord +)"), lLon = el("label", "eticheta", "Longitudine (grade, est +)");
  var iLat = el("input", "text"), iLon = el("input", "text");
  iLat.id = "calcLat"; iLon.id = "calcLon"; lLat.htmlFor = "calcLat"; lLon.htmlFor = "calcLon";
  iLat.inputMode = iLon.inputMode = "decimal";
  iLat.value = zecimal(k.latitudine || 0); iLon.value = zecimal(k.longitudine || 0);
  cLat.appendChild(lLat); cLat.appendChild(iLat); cLon.appendChild(lLon); cLon.appendChild(iLon);
  doua.appendChild(cLat); doua.appendChild(cLon);
  c.appendChild(doua);
  var lSat = el("label", "eticheta", "Satelitul");
  lSat.htmlFor = "calcSat";
  var s = el("select");
  s.id = "calcSat";
  var peTuner = [];
  tunereSatelit().forEach(function(t){ if(!t.motor){ (t.sateliti || []).forEach(function(x){ peTuner.push(x.pozitie); }); } });
  var implicit = satelitAles !== null && satelitAles !== undefined ? satelitAles : k.ales;
  var grupaAntenei = null, grupaToti = s;
  if(peTuner.length){
    grupaAntenei = el("optgroup"); grupaAntenei.label = "Pe antena ta"; s.appendChild(grupaAntenei);
    grupaToti = el("optgroup"); grupaToti.label = "Toți sateliții"; s.appendChild(grupaToti);
  }
  function optiune(x, ales){
    var o = el("option", "", x.nume || x.text);
    o.value = String(x.pozitie);
    if(ales){ o.selected = true; }
    return o;
  }
  k.sateliti.forEach(function(x){
    var peAntena = peTuner.indexOf(x.pozitie) !== -1;
    if(grupaAntenei && peAntena){ grupaAntenei.appendChild(optiune(x, x.pozitie === implicit)); }
    grupaToti.appendChild(optiune(x, x.pozitie === implicit && !(grupaAntenei && peAntena)));
  });
  c.appendChild(lSat);
  c.appendChild(s);
  var rez = el("div");
  c.appendChild(rez);
  function arataUnghiurile(){
    goleste(rez);
    var poz = parseInt(s.value, 10);
    k.ales = poz;
    k.sateliti.forEach(function(x){
      if(x.pozitie !== poz){ return; }
      // scrise de receptor, cu separatorul limbii meniului, ca pe televizor
      linie(rez, "Azimut", x.azimut_text);
      linie(rez, "Elevație", x.elevatie_text);
      linie(rez, "Rotirea LNB-ului (skew)", x.skew_text);
      if(!x.vizibil){ rez.appendChild(el("p", "nota eroare", "Satelitul e sub orizont din locul acesta.")); }
      else if(x.directie_text){
        // directia in cuvinte (aceeasi fraza ca pe televizor) si busola: sageata spre satelit, nordul sus
        rez.appendChild(el("p", "mesaj", x.directie_text));
        rez.appendChild(busola(x.azimut, k.puncte, x.directie_text));
      }
    });
  }
  s.addEventListener("change", function(){
    arataUnghiurile();
    cerere("/api/antenna-calculator", "POST", new URLSearchParams({orbital:s.value})).catch(function(){});
  });
  arataUnghiurile();
  if(k.eroare){ c.appendChild(el("p", "nota eroare", k.eroare)); }
  c.appendChild(el("p", "nota", k.sursa === "cerere" ? "Calculat pentru locul scris mai sus. Locul salvat pe receptor nu s-a schimbat." :
    (k.sursa === "nestabilit" ? "" : "Locul e locul antenei, același ca pe televizor și ca la motor (pagina Locul antenei).")));
  // a doua usa spre Rotirea antenei, ca pe televizor (randul doi al calculatorului; cererea AS535, 06.12.2026)
  c.appendChild(butoane([buton("Calculează", false, function(){
    incarcaAntena(iLat.value.trim().replace(",", "."), iLon.value.trim().replace(",", "."));
  }), buton("Rotirea antenei", true, function(){ location.href = "/motor"; })]));
}
function cartelaSemnal(c){
  var cutie = el("div");
  cutie.id = "semnal";
  c.appendChild(cutie);
  deseneazaSemnalul(S.antena && S.antena.semnal);
  c.appendChild(el("p", "nota", "Semnalul canalului care rulează acum, citit din 2 în 2 secunde. Pentru un transponder anume, cu nivelul și calitatea citite des, deschide Găsire semnal."));
}
function deseneazaSemnalul(s){
  var cutie = $("semnal");
  if(!cutie){ return; }
  goleste(cutie);
  if(!s || !s.are){ cutie.appendChild(el("p", "nota", "Niciun canal nu rulează acum pe receptor.")); return; }
  linie(cutie, "Canal", s.canal);
  linie(cutie, "Tuner", s.tuner);
  linie(cutie, "Semnal recepționat", s.prins ? "da" : "nu");
  if(s.calitate !== null){ linie(cutie, "Calitate", s.calitate + "%"); }
  if(s.snr_db !== null){ linie(cutie, "SNR", zecimal(s.snr_db) + " dB"); }
  if(s.putere !== null){ linie(cutie, "Putere", s.putere + "%"); }
  if(s.ber !== null){ linie(cutie, "BER", s.ber); }
}
function planificaSemnalul(ms){
  opresteSemnalul();
  if(S.sectiune !== "antena" || !$("semnal")){ return; }
  S.ceasSemnal = setTimeout(incarcaSemnalul, ms);
}
function opresteSemnalul(){
  if(S.ceasSemnal){ clearTimeout(S.ceasSemnal); S.ceasSemnal = null; }
}
function incarcaSemnalul(){
  S.ceasSemnal = null;
  if(S.sectiune !== "antena"){ return; }
  if(document.hidden){ planificaSemnalul(5000); return; }
  cerere("/api/antenna?doar=semnal").then(function(d){
    if(d.result){ deseneazaSemnalul(d.semnal); }
    planificaSemnalul(2000);
  }).catch(function(){ planificaSemnalul(5000); });
}
function deschidePeTelevizor(id, m){
  var p = new URLSearchParams();
  p.set("id", id);
  mesaj(m, "Se deschide pe televizor...");
  cerere("/api/scan-tv", "POST", p).then(function(d){
    mesaj(m, d.message, !d.result);
  }).catch(function(){ mesaj(m, "Receptorul nu răspunde.", true); });
}

// ---- pornirea paginii
function pornestePagina(){
  cerere("/api/scan").then(function(d){
    if(!d.result){ mesaj($("incarcare"), d.message || "Meniul receptorului nu se poate citi.", true); return; }
    if(!d.sectiuni || !d.sectiuni.length){
      mesaj($("incarcare"), "Meniul receptorului nu se poate citi, deci nu am ce arăta. Detalii în jurnalul receptorului.", true);
      return;
    }
    S.structura = d;
    arata($("incarcare"), false);
    var a = dinAdresa();
    S.sectiune = sectiune(a.sectiune) ? a.sectiune : d.sectiuni[0].cheie;
    var grupuri = grupuriScanare();
    var cheie = a.sectiune === "scanare" && grup(a.a) ? a.a : (grupuri.length ? grupuri[0].cheie : "");
    if(cheie){ alegeGrupul(cheie, a.sectiune === "scanare" ? a.b : ""); }
    else { deseneazaGrupuri(); }
    if(a.sectiune === "antena"){ S.tintaAntena = a.a; }
    alegeSectiunea(S.sectiune);
    deseneazaStarea(d.stare);
    if(d.stare && d.stare.activ){ planificaStarea(1500); }
  }).catch(function(){
    mesaj($("incarcare"), "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea.", true);
  });
}
pornestePagina();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- page translation
# Template texts above, translated on request into the receiver's language (traducere_pagini.py). A new or
# changed text in the template is written here too (web page text test requests it).
TEXTE_PAGINA = {
	"html": (
		N_("Așezarea setărilor tunerului"),
		N_("Conectarea antenei"),
		N_("Salvează"),
		N_("Port "),
		N_("A/B: două porturi. A/B/C/D: patru porturi. Alege satelitul fiecărui port; salvează la final."),
		N_("Scanare și antenă"),
		N_("Se citește meniul receptorului..."),
		N_("Caută totuși"),
		N_("Renunță"),
		N_("Caută acum"),
		N_("Alegerile valide se păstrează automat, fără pornirea căutării."),
		N_("Căutarea de pe televizor"),
		N_("Text brut"),
		N_("Răspunsul detectorului și notele scanării, așa cum le arată televizorul pe tasta albastră."),
		N_('Poți citi teletextul, subtitrările, limbile sunetului și HbbTV pentru canalele acestei scanări din '
			'<a href="/search?dupa_scanare=1">Căutare canale</a>, cu "Actualizează pistele". '
			'Citirea pornește numai dacă o alegi.'),
		N_("Caută din nou"),
		N_("Oprește căutarea"),
		N_("Rotirea antenei"),
		N_("Pentru programatori"),
	),
	"js": (
		N_("Rotirea antenei"),
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("Acest ecran se folosește pe televizor."),
		N_("Deschide pe televizor"),
		N_("Se pregătește..."),
		N_("Se păstrează alegerile..."),
		N_("Alegerile au fost păstrate."),
		N_("Alegerile nu s-au păstrat:"),
		N_("Alegerile nu s-au păstrat. Receptorul nu răspunde."),
		N_("Receptorul nu răspunde."),
		N_("Alege din listă"),
		N_("Lista e goală"),
		N_("Bifează toți"),
		N_("Bifează pe cei cu canale"),
		N_("Motorul USALS are nevoie de locul antenei ca să știe încotro să rotească antena. Alege țara și orașul sau "
			"scrie coordonatele."),
		N_("Alege locul antenei"),
		N_("Niciunul"),
		N_("Antena are motor: bifează numai sateliții pe care vrei să îi cauți, antena se rotește spre "
			"fiecare."),
		N_("Antena are motor: sateliții bifați se caută pe rând, antena se rotește spre fiecare și îl termină "
			"înainte de următorul."),
		N_("Gata de căutare."),
		N_("Lista fluxurilor, adăugarea de mână și setările:"),
		N_("Fluxuri și setări"),
		N_("o secundă"),
		N_("un post"),
		N_("un program"),
		N_("Se pornește căutarea pe televizor..."),
		N_("Căutarea a pornit pe televizor."),
		N_("Căutarea nu a pornit."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
		N_("Caută cu aceasta"),
		N_("Caută totuși"),
		N_("Căutarea:"),
		N_("Căutarea de pe televizor"),
		N_("(pornită din telecomandă)"),
		N_("în curs"),
		N_("oprită"),
		N_("terminată cu eroare"),
		N_("terminată"),
		N_("așteaptă pornirea pe televizor"),
		N_("nu a mers"),
		N_("terminată, alege ce pornești"),
		N_("terminată, nimic găsit"),
		N_("terminată, postul ales merge pe televizor"),
		N_("terminată, canalul de dinainte merge pe televizor"),
		N_("Starea"),
		N_("Satelitul"),
		N_("Transponderul"),
		N_("Pe televizor"),
		N_("Detaliul tehnic"),
		N_("Ascultarea"),
		N_("nu merge încă pe acest receptor (în lucru)"),
		N_("Timp scurs"),
		N_("citesc lista..."),
		N_("Canalul tău era pe"),
		N_("Canale găsite"),
		N_("Transpondere"),
		N_("din"),
		N_("Timp rămas"),
		N_("Recepție"),
		N_("Transponder"),
		N_("Trecerea"),
		N_("Ultimele canale"),
		N_("Oprește căutarea"),
		N_("Închide rezultatul pe televizor"),
		N_("Înapoi la canalul meu"),
		N_("Renunță"),
		N_("Oprește scanarea"),
		N_("Pornește scanarea"),
		N_("Caută din nou"),
		N_("Ascultă"),
		N_("Pornește"),
		N_("oprit (nimic conectat)"),
		N_("legat prin alt tuner"),
		N_("depinde de alt tuner"),
		N_("la fel ca alt tuner"),
		N_("un singur satelit"),
		N_("Toneburst A/B"),
		N_("motor (USALS)"),
		N_("motor, sateliți aleși"),
		N_("banda C"),
		N_("definit de utilizator"),
		N_("Schimbă LNB-ul"),
		N_("Unde se află antena și cât mai are de mers, pe pagina rotirii."),
		N_("Deschide pagina rotirii"),
		N_("Nestabilit: motorul USALS nu rotește antena spre niciun satelit până nu alegi locul."),
		N_("Schimbă locul antenei"),
		N_("Deschide Găsire semnal"),
		N_("Proba trimite comenzi la comutator sau la motor și arată pe televizor ce răspunde fiecare "
			"intrare. Se pornește din telecomandă."),
		N_("Receptorul nu arată niciun tuner."),
		N_("Tuner"),
		N_("Mod"),
		N_("Comutare"),
		N_("Motor"),
		N_("Locul pentru USALS"),
		N_("Sateliți"),
		N_("(toți din lista motorului)"),
		N_("Configurarea completă a tunerului se face pe televizor, în Setări tuner. Dacă LNB-ul este deja "
			"configurat, poți schimba Unicable I / II (JESS) din legătura de mai jos."),
		N_("Unicable I / II (JESS)"),
		N_("Receptorul nu are tuner de satelit."),
		N_(", prag"),
		N_("În modul simplu receptorul folosește LNB-ul universal de mai sus."),
		N_("Tipul, oscilatoarele, tensiunea, tonul și portul se schimbă pe pagina Configurare LNB, cu "
			"verificarea semnalului înainte de păstrare."),
		N_("Banda C (5750)"),
		N_("Satelit (antenă fixă)"),
		N_("Alege satelitul"),
		N_("Latitudine (grade, nord +)"),
		N_("Longitudine (grade, est +)"),
		N_("Pe antena ta"),
		N_("Toți sateliții"),
		N_("Azimut"),
		N_("Elevație"),
		N_("Rotirea LNB-ului (skew)"),
		N_("Satelitul e sub orizont din locul acesta."),
		N_("Calculat pentru locul scris mai sus. Locul salvat pe receptor nu s-a schimbat."),
		N_("Locul e locul antenei, același ca pe televizor și ca la motor (pagina Locul antenei)."),
		N_("Calculează"),
		N_("Semnalul canalului care rulează acum, citit din 2 în 2 secunde. Pentru un transponder anume, cu "
			"nivelul și calitatea citite des, deschide Găsire semnal."),
		N_("Niciun canal nu rulează acum pe receptor."),
		N_("Canal"),
		N_("Semnal recepționat"),
		N_("Calitate"),
		N_("Putere"),
		N_("Se deschide pe televizor..."),
		N_("Meniul receptorului nu se poate citi."),
		N_("Meniul receptorului nu se poate citi, deci nu am ce arăta. Detalii în jurnalul receptorului."),
		# DVB-T2/C combo tuner (tuner card): "Connected to" row and saving the choice
		N_("Tuner preferat"),
		N_("Anulează"),
		N_("Legat la"),
		N_("Tipul tunerului"),
		N_("Configurare FBC"),
		N_("Intrare FBC cu mufă"),
		N_("Păstrează alegerea"),
		N_("Se salvează..."),
		# 0.7.4 (h2 batch of translations): template texts missing from the list
		N_("Pornire automată"),
		N_("Încearcă din nou"),
		N_("Se probează..."),
		# 0.7.7: the backup tuner in the network, in the tuner card
		N_("Tuner de rezervă din rețea"),
		N_("Receptorul din casă"),
		N_("Alege receptorul"),
	),
}


def _traducePagina(sablon, fel="pagina"):
	"""Template in the receiver's language; without HdsWebControl package (PC tests), the template as is."""
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon
	return traduce(sablon, TEXTE_PAGINA, fel)
# ---------------------------------------------------------------- end of page translation
