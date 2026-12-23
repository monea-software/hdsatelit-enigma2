# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# antena_web.py: "LNB configuration", "Signal finder" and commands from "Antenna rotation" in the web interface
# (HdsWebControl).
#
# The "Antenna orientation and settings" section with tuner, LNB, motor, calculator, signal finder and DiSEqC
# at hand; every screen on the TV also has its page in the web interface. Here are three of them.
#
# SINGLE LOGIC, NOTHING WRITTEN TWICE: everything that reads, plans, writes, tunes or moves comes from the same
# modules as the screens on the TV:
#   - LNB Configuration Components/HdsLnb.py (read, schedule, details) and Components/HdsLnbAplicare.py (apply,
#                      signal test, keep, return, motivOcupat, "What was before");
#   - Signal finder Components/HdsGasireSemnal.py (tuners, transponders, measure(): start, change,
#                      retune, stop, state, tine_viu), with who="web";
#   - Antenna Rotation Components/HdsMotorComenzi.py (commands(): step, continuous, positions, limits, go to satellite,
#                      stop, maintain, release), with master="web", and Components/HdsMotorStare.py for display;
#   - Antenna location Components/HdsLocul.py (unique location of USALS motor, country and city table, sets),
#                      same as Screens/HdsLocul.py screen; page /antenna/locul. Location via internet:
#                      Components/HdsLoculInternet.py (same search, SEARCH, as on TV). The
# web adds only what a screen doesn't have: choosing form values, verifying them and page texts.
#
# ADDRESSES: those from data/menu.xml (web="/antenna/lnb", "/motor", "/antenna/signal", rule from 19:13: web menu is built
# from menu.xml). /antenna remains the page from scanare_web.py; /antenna/lnb and /antenna/signal lead to the pages here
# (PaginaAntena chooses by the rest of the address).
#
# GATEWAY: API resources inherit HdsJsonResource from plugin.py (local network, then ?token= or associated
# browser cookie; Host header is checked before, in _CerereHds.process). Everything that moves the motor, starts a
# measurement (tuning can move the motor) or changes the LNB requires POST (GET = 405), only with the cookie of an
# associated browser (with ?token= = 403), from the receiver page (Origin equals Host) and with the page CSRF header. Reads
# go with GET, with cookie or token.
#
# THREAD ENIGMA2: everything runs on the main thread (the reactor is the loop enigma2 itself), but nothing
# waits: the modules above do their own waiting on eTimer (LNB test, tuner allocation, motor movement).
# There is no sleep, no wait loop and no reactor here.callLater.
#
# TEXTS: pages and messages written here are in Romanian, like the rest of the web interface. Texts coming from modules (plan,
# test, verdict, reasons) pass through _() there, so they come in the language chosen on the receiver. Where the page says the
# same thing as the screen, the same text (same msgid) is used, via _t().
#
# MOTOR TRACE: the kernel writes every command sent to the motor, with who
# requested it, in /home/root/logs/hds-motor.log (and .1), from lib/dvb/hdsurmamotor.cpp. Here: GET /api/motor-commands?urma=N
# reads it (only the file, newest rows first, with a sentence for humans), and before any command from the web (motor,
# Signal finder) the kernel finds out it comes from the web (eDVBSatelliteEquipmentControl.hdsMotorCerere), so the row
# says who requested it. Route is a parameter of /api/motor-commands: new routes would also link in plugin.py.
#
# The file imports nothing from enigma2 on load: plugin.py loads it at startup, and PC tests
# (teste/test_antena_web.py) can load it without a receiver.

import hashlib
import json
import os

TENSIUNI = ("polarization", "13V", "18V")
TONURI = ("band", "on", "off")
CAMPURI_MANUAL = ("frecventa", "sr", "pol", "sistem", "fec", "mod", "rolloff", "pilot",
	# multistream transponder stream (DVB-S2), like on TV: multistream 0/1, is_id (empty = PLS only), PLS
	"multistream", "is_id", "pls_mod", "pls_cod", "t2mi", "t2mi_plp", "t2mi_pid")
# GST7: terrestrial or cable frequency written by hand (name from request -> name from transponder_din_campuri_tc)
CAMPURI_MANUAL_TC = (("frecventa", "frecventa"), ("latime", "latime"), ("sistem_t", "sistem"), ("sr", "sr"),
	("mod_c", "mod"))
# until ANT0712A, commands here required "Yes" first (confirmed=1); now they execute directly, the name remains for testing
ACTIUNI_CU_INTREBARE = {"memoreaza": "memoreaza", "limita_est": "limita_est", "limita_vest": "limita_vest",
	"limite_oprite": "limite_oprite"}
ECRAN_MOTOR = "HdsDishMotorEcran"

# motor command log written by the kernel (lib/dvb/hdsurmamotor.cpp; folder changes with HDS_URMA_MOTOR_DIR, same
# as there)
DOSAR_URMA_MOTOR = "/home/root/logs"
FISIER_URMA_MOTOR = "hds-motor.log"
URMA_IMPLICIT = 100
URMA_MAX = 500
URMA_CITIRE_MAX = 512 * 1024
# how long the request announced to the kernel remains valid before a web command (commands depart after tone off, 13
# V and 500 ms, or after the kernel sequence finishes: at most a few seconds)
CERERE_MOTOR_MS = 8000
_UNICABLE_LUCRU = None


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon use with _t."""
	return text


COMENZI_URMA = {"oprire": N_("oprire"), "limite_oprite": N_("limitele oprite"),
	"limita_est": N_("limita de est memorată"), "limita_vest": N_("limita de vest memorată"),
	"mers_est": N_("mers spre est"), "mers_vest": N_("mers spre vest"), "limite_pornite": N_("limitele pornite"),
	"memoreaza_pozitia": N_("poziția memorată"), "mergi_la_pozitia": N_("mergi la poziția memorată"),
	"mergi_la_unghi": N_("mergi la unghiul"), "recalculeaza_pozitiile": N_("pozițiile recalculate"),
	"alta_comanda": N_("altă comandă")}

MESAJ_DOAR_BROWSER = N_("Comenzile acestea se dau numai din pagina receptorului, dintr-un browser (nu cu cheia "
	"pentru scripturi).")


def _t(text):
	"""Translation of enigma2 (_ function from builtins), or the text itself if it does not exist (on PC)."""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _jurnal(text):
	print("[HdsWebControl] antena: %s" % text)


def _plugin():
	from . import plugin
	return plugin


def _sesiune():
	"""enigma2 session held by plugin.py (start(), at WHERE_SESSIONSTART)."""
	try:
		return getattr(_plugin(), "_sesiune", None)
	except Exception:
		return None


def _int(text, minim=None, maxim=None):
	try:
		n = int(str(text).strip())
	except (TypeError, ValueError):
		return None
	if (minim is not None and n < minim) or (maxim is not None and n > maxim):
		return None
	return n


def _dialoguri(sesiune):
	deschise = []
	if sesiune is None:
		return deschise
	curent = getattr(sesiune, "current_dialog", None)
	if curent is not None:
		deschise.append(curent)
	for x in getattr(sesiune, "dialog_stack", None) or []:
		deschise.append(x[0] if isinstance(x, tuple) else x)
	return deschise


def _ecranDeschis(nume_clasa):
	"""True if the screen with the given class is open on the TV (in front or behind other windows)."""
	for d in _dialoguri(_sesiune()):
		if d.__class__.__name__ == nume_clasa:
			return True
	return False


def argumente(request):
	"""Request arguments (address and form body): (dict key -> text, None). All fields, with integer value,
	without "token" (form token, not a field). RULE 0: until after 1.0 no limits as a
	precaution, so no refusal over a number of fields, no value truncation, and no filter on key names."""
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie == "token":
			continue
		v = (valori or [""])[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		rez[cheie] = str(v).strip()
	return rez, None


# ================================================================== LNB configuration
def _lnb():
	from Components import HdsLnb, HdsLnbAplicare
	return HdsLnb, HdsLnbAplicare


def _nm():
	from Components.NimManager import nimmanager
	return nimmanager


def _unicableLnbs():
	# Only advanced LNBs already selected on the tuner.
	from Components.config import ConfigNothing
	manager = _nm()
	result = []
	for tuner in manager.nim_slots:
		if not tuner.isCompatible("DVB-S"):
			continue
		cfg = manager.getNimConfig(tuner.slot)
		if cfg.configMode.value != "advanced" or isinstance(cfg.advanced, ConfigNothing):
			continue
		used = {int(sat.lnb.value) for sat in cfg.advanced.sat.values() if int(sat.lnb.value) > 0}
		for number in sorted(used):
			lnb = cfg.advanced.lnb[number]
			if not isinstance(lnb, ConfigNothing):
				result.append((tuner.slot, number, cfg, lnb))
	return result


def _unicableRowsWeb(rows):
	result = []
	for key, label, element, readonly in rows:
		row = {"key": key, "text": label, "value": element.value, "readonly": readonly}
		if isinstance(element.value, bool):
			row["choices"] = [[False, _t("No")], [True, _t("Yes")]]
		elif hasattr(element, "choices"):
			choices = element.choices.choices
			if isinstance(choices, dict):
				choices = list(choices.items())
			row["choices"] = [list(c) if isinstance(c, tuple) else [c, c] for c in choices]
		else:
			row["min"], row["max"] = element.limits[0]
		result.append(row)
	return result


def unicableDate(cerere=None):
	from Components.HdsUnicableConfig import unicableRows
	manager = _nm()
	entries = []
	for slot, number, cfg, lnb in _unicableLnbs():
		active = lnb.lof.value == "unicable"
		entries.append({"slot": slot, "lnb": number,
			"text": manager.getNimDescription(slot) + " / " + _t("LNB") + " " + str(number),
			"active": active,
			"rows": _unicableRowsWeb(unicableRows(lnb, cfg.advanced, manager, slot)) if active else []})
	return {"result": True, "entries": entries, "title": _t("Unicable I / II (JESS)"),
		"save": _t("Save"), "activate": _t("Configurează Unicable"),
		"unavailable": _t("Unicable nu este disponibil aici: niciun LNB nu este alocat în modul avansat. "
			"Pe televizor, deschide Setări tuner, alege modul avansat și alocă un LNB satelitului."),
		"setup": _t("Mergi la Setări tuner"),
		"note": _t("Alege produsul și banda de utilizator. Formatul și frecvențele se pun automat. "
			"În web, alegerile se aplică imediat; numerele se aplică la Salvează. Canalul se oprește "
			"pentru aplicare și se reia singur. Salvarea nu confirmă recepția semnalului.")}


def _unicablePlan(cerere):
	from Components.HdsUnicableConfig import unicableRows
	if set(cerere) != {"slot", "lnb", "camp", "valoare"}:
		return {"result": False, "message": _t("Cerere Unicable nevalidă.")}
	slot, number = _int(cerere.get("slot"), 0), _int(cerere.get("lnb"), 1, 64)
	entry = next((x for x in _unicableLnbs() if x[:2] == (slot, number)), None)
	if entry is None:
		return {"result": False, "message": _t("LNB-ul Unicable nu mai este configurat.")}
	manager, cfg, lnb = _nm(), entry[2], entry[3]
	rows = unicableRows(lnb, cfg.advanced, manager, slot) if lnb.lof.value == "unicable" else []
	if not rows and cerere["camp"] == "lof" and cerere["valoare"] == "unicable":
		rows = [("lof", _t("LOF"), lnb.lof, False)]
	row = next((r for r in rows if r[0] == cerere["camp"] and not r[3]), None)
	if row is None:
		return {"result": False, "message": _t("Alegere Unicable nevalidă.")}
	element = row[2]
	value = cerere["valoare"]
	if isinstance(element.value, bool):
		if value not in ("false", "true"):
			return {"result": False, "message": _t("Alegere Unicable nevalidă.")}
		value = value == "true"
	elif hasattr(element, "choices"):
		choices = element.choices.choices
		values = list(choices) if isinstance(choices, dict) else [c[0] if isinstance(c, tuple) else c for c in choices]
		valid = next((v for v in values if str(v) == value), None)
		if valid is None:
			return {"result": False, "message": _t("Alegere Unicable nevalidă.")}
		value = valid
	else:
		low, high = element.limits[0]
		value = _int(value, low, high)
		if value is None:
			return {"result": False, "message": _t("Alegere Unicable nevalidă.")}
	_L, apply = _lnb()
	session = _sesiune()
	busy = apply.motivOcupat(session)
	if busy:
		return {"result": False, "message": busy}
	return {"result": True, "cfg": cfg, "lnb": lnb, "element": element, "value": value,
		"manager": manager, "slot": slot, "apply": apply}


def unicableSeteaza(cerere, expected=None):
	from Components.HdsUnicableConfig import unicableSnapshot, unicableRestore
	from Components.NimManager import updateUnicablePositionChoices
	plan = _unicablePlan(cerere)
	if not plan["result"]:
		return plan
	cfg, lnb, apply = plan["cfg"], plan["lnb"], plan["apply"]
	if expected is not None and apply.instantaneu(cfg)[0] != expected:
		return {"result": False, "message": _t("Setările tunerului s-au schimbat. Alege din nou.")}
	manager, slot = plan["manager"], plan["slot"]
	# Validation is complete before the first change.
	from Components.config import config, configfile
	before = unicableSnapshot(cfg)
	try:
		plan["element"].value = plan["value"]
		updateUnicablePositionChoices(lnb)
		manager.sec.update()
		cfg.advanced.save()
		try:
			from Components import HdsTunerB
			HdsTunerB.ales_acum_de_om(slot)
		except Exception as error:
			_jurnal("Unicable, tuner: %s" % error)
		written = config.saveToFile(configfile.CONFIG_FILE)
		if written is None:
			raise IOError(_t("Setările Unicable nu au putut fi salvate."))
		configfile._scris = written
	except Exception:
		unicableRestore(cfg, before)
		manager.sec.update()
		raise
	result = unicableDate()
	result["message"] = _t("Saved")
	return result


def _unicableMartor(session):
	if session is None:
		return None
	nav = session.nav
	martor = {"nav": nav, "schimbat": False, "asculta": None}
	if nav is not None and hasattr(nav, "event"):
		def asculta(event):
			from enigma import iPlayableService
			if event == iPlayableService.evStart:
				martor["schimbat"] = True
		martor["asculta"] = asculta
		nav.event.append(asculta)
	return martor


def _unicableMartorValabil(session, martor):
	return martor is None or (session is not None and _sesiune() is session
		and session.nav is martor["nav"] and not martor["schimbat"])


def _unicableMartorOpreste(martor):
	if martor is None:
		return
	nav, asculta = martor["nav"], martor["asculta"]
	if nav is not None and asculta is not None and asculta in getattr(nav, "event", ()):
		nav.event.remove(asculta)
	martor["asculta"] = None


def _unicableResume(session, service, apply, martor=None):
	if martor is not None and not _unicableMartorValabil(session, martor):
		return
	if (session is None or service is None or getattr(session, "pipshown", False)
			or session.nav.getCurrentlyPlayingServiceOrGroup() is not None):
		return
	standby = apply._standby()
	if standby is not None:
		if getattr(standby, "prev_running_service", None) is None and getattr(standby, "paused_service", None) is None:
			standby.prev_running_service = service
	else:
		session.nav.playService(service, checkParentalControl=False, forceRestart=True)


def _voie(model, lnb):
	"""Use the same editing permissions as ConfigLNB."""
	if not model.get("editabil"):
		return {"tip": False, "rest": False, "port": False}
	simplu = model.get("mod") == "simple"
	return {"tip": bool(lnb.get("editabil_tip")), "rest": bool(lnb.get("editabil_rest")) and not simplu,
		"port": bool(lnb.get("editabil_port"))}


def _alegeriTensiune(L, lnb):
	valori = list(TENSIUNI) + ([L.DIFERA] if lnb.get("tensiune") == L.DIFERA else [])
	return [[v, L.textTensiune(v)] for v in valori]


def _alegeriTon(L, lnb):
	valori = list(TONURI) + ([L.DIFERA] if lnb.get("ton") == L.DIFERA else [])
	return [[v, L.textTon(v)] for v in valori]


def _alegeriPort(L, lnb):
	alegeri = [[v, t] for v, t in L.alegeriPort()]
	if lnb.get("comanda") not in [a[0] for a in alegeri]:
		alegeri.append([lnb.get("comanda"), L.textPort(lnb.get("comanda"))])
	return alegeri


def _ajutorLnb():
	"""Same help texts as on TV (Screens/ConfigLNB.py, _ajutor), therefore same translations."""
	L, _A = _lnb()
	return {
		"bandstacked": L.ajutorBandstacked(),
		"circular": L.ajutorCircular(),
		"tip": _t("Universal: aproape toate antenele Ku din România. Un oscilator: LNB vechi cu o singură frecvență. "
			"Banda C: antenele mari de bandă C. Personalizat: scrie valorile de pe eticheta LNB-ului."),
		"tip_simplu": _t("În modul simplu, receptorul lucrează numai cu LNB universal. Dacă alegi alt tip, tunerul "
			"trece în modul avansat, cu aceiași sateliți și același motor. Vezi tot ce se schimbă înainte de salvare."),
		"lof": _t("Frecvența oscilatorului local, scrisă pe LNB, în MHz."),
		"prag": _t("Peste această frecvență, receptorul folosește oscilatorul de sus și pornește tonul de 22 kHz."),
		"tensiune": _t("13 V alege polarizarea verticală, 18 V pe cea orizontală. Lasă „după polarizare”, în afară de "
			"cazul în care un comutator cere altceva."),
		"ton": _t("Tonul de 22 kHz alege banda de sus la LNB-ul universal sau ieșirea unui comutator de 22 kHz."),
		"tensiune_marita": _t("Ridică puțin tensiunea spre LNB, pentru cabluri lungi. Cât anume, hotărăște placa tunerului."),
		"port": L.ajutorPort(), "intrari": L.ajutorIntrari(),
		"diseqc13V": _t("Trimite comenzile DiSEqC la 13 V. Unele comutatoare și motoare o cer."),
		"proba": _t("Ce face receptorul pentru un transponder de pe acest satelit: frecvența intermediară, tensiunea "
			"și tonul."),
		"unicable": _t("Setările Unicable sunt mai jos."),
		"fix": _t("Comutatorul, sateliții și motorul se schimbă din Setări tuner."),
	}


def stareAplicare():
	"""Application status (HdsLnbAplicare.stare()) plus what the TV question shows: probe result and
	default choice (on "Yes" only with signal locked)."""
	_L, A = _lnb()
	st = dict(A.stare())
	faza = st.get("faza")
	st["text_proba"] = A.APLICARE.textProba() if faza != A.LIBER else ""
	st["da_implicit"] = bool(A.APLICARE.raspunsImplicit()) if faza == A.CONFIRMARE else False
	st["din_web"] = st.get("de_unde") == "web"
	slot = st.get("slot", -1)
	st["litera"] = chr(ord("A") + slot) if isinstance(slot, int) and slot >= 0 else ""
	return st


def lnbDate(slot=None):
	"""GET /api/lnb[?slot=N]: satellite tuners, LNBs of the chosen tuner with values, choices, and "Calculation probe"
	for each, plus application status. Read-only."""
	L, A = _lnb()
	rez = {"result": True, "tunere": [], "slot": -1, "model": None, "lnburi": [], "aplicare": stareAplicare(),
		"copie": False, "ocupat": "", "mesaj": "", "ajutor": _ajutorLnb(),
		"secunde_confirmare": A.SECUNDE_CONFIRMARE,
		"tipuri": {"personalizat": L.TIP_PERSONALIZAT, "universal": L.TIP_UNIVERSAL}}
	tunere = list(L.tunereSatelit())
	if not tunere:
		from Components.HdsPazaModel import avertizareTrioScanare
		rez["mesaj"] = avertizareTrioScanare() or _t("Receptorul nu are niciun tuner de satelit.")
		return rez
	ales = _int(slot)
	if ales not in tunere:
		st = rez["aplicare"]
		ales = st["slot"] if st.get("faza") != A.LIBER and st.get("slot") in tunere else tunere[0]
	model = L.citeste(ales)
	nm = _nm()
	serviciu = A.serviciulCurent()
	rez["slot"] = ales
	rez["tunere"] = [{"slot": s, "text": L.textMod(model) if s == ales else L.numeTuner(s)} for s in tunere]
	rez["model"] = {"slot": ales, "litera": model["litera"], "nume": model["nume"], "mod": model["mod"],
		"simplu": model["mod"] == "simple", "antena": model["antena"], "motiv": model["motiv"],
		"editabil": bool(model["editabil"]), "diseqc13V": bool(model["diseqc13V"]), "amprenta": model["amprenta"],
		"motor": bool(model.get("motor"))}
	rez["intrari"] = [(u, L.textPort(u)) for u in L.INTRARI_11]
	rez["pozitii11"] = L.satelitiIntrari(model, nm)
	rez["satelitiFix"] = L.alegeriSatelitFix(model, nm)
	if rez["satelitiFix"]:
		rez["etichetaFix"] = _t("Satelit (antenă fixă)")
	for lnb in model["lnburi"]:
		try:
			proba = L.probaDeCalcul(lnb, nm, serviciu, model)
		except Exception as eroare:
			_jurnal("proba de calcul: %s" % eroare)
			proba = ""
		rez["lnburi"].append({
			"id": lnb["id"], "cheie": str(lnb["id"]).lower(), "eticheta": lnb["eticheta"],
			"tip": lnb["tip"], "lofl": lnb["lofl"], "lofh": lnb["lofh"], "prag": lnb["prag"],
			"tensiune": lnb["tensiune"], "ton": lnb["ton"], "tensiune_marita": bool(lnb["tensiune_marita"]),
			"comanda": lnb["comanda"], "tip_text": L.textTip(lnb["tip"]), "tensiune_text": L.textTensiune(lnb["tensiune"]),
			"ton_text": L.textTon(lnb["ton"]), "port_text": L.textDiseqc(lnb), "voie": _voie(model, lnb),
			"alegeri": {"tip": [[t, L.textTip(t)] for t in L.TIPURI_DE_ALES], "tensiune": _alegeriTensiune(L, lnb),
				"ton": _alegeriTon(L, lnb), "comanda": _alegeriPort(L, lnb)},
			"proba": proba,
		})
	if rez["satelitiFix"]:
		rez["lnburi"][0]["satelit"] = str(model["lnburi"][0]["sateliti"][0])
	try:
		rez["copie"] = bool(A.areCopieDeDinainte(ales))
	except Exception as eroare:
		_jurnal("copia de dinainte: %s" % eroare)
	rez["ocupat"] = A.motivOcupat(_sesiune()) or ""
	return rez


def _alegeriDinCerere(L, model, cerere):
	"""Form draft: (choices, None) or (None, error text). The page sends only changed fields, with keys
	l_<id>_<field> (LNB id in lowercase). Each value is verified against screen choices; a field the
	screen does not allow to change cannot be changed from here either."""
	alegeri = L.alegeriDinModel(model)
	for lnb in model["lnburi"]:
		prefix = "l_%s_" % str(lnb["id"]).lower()
		voie = _voie(model, lnb)
		a = alegeri["lnb"][lnb["id"]]
		eticheta = lnb["eticheta"]
		if prefix + "satelit" in cerere:
			poz = cerere[prefix + "satelit"]
			if poz not in dict(L.alegeriSatelitFix(model, _nm())):
				return None, _t("Satelitul nu se poate alege pentru acest LNB.")
			alegeri["satelit"] = poz
		cheie = prefix + "tip"
		if cheie in cerere and cerere[cheie] != a["tip"]:
			if not voie["tip"] or cerere[cheie] not in L.TIPURI_DE_ALES:
				return None, _t("%s: tipul LNB-ului nu se poate schimba aici.") % eticheta
			a["tip"] = cerere[cheie]
		if a["tip"] == L.TIP_PERSONALIZAT:
			for camp in ("lofl", "lofh", "prag"):
				cheie = prefix + camp
				if cheie not in cerere:
					continue
				n = _int(cerere[cheie], 0, L.PRAG_MEREU_JOS)
				if n is None:
					return None, _t("%s: frecvențele se scriu în MHz, ca număr între 0 și %d.") % (eticheta,
						L.PRAG_MEREU_JOS)
				a[camp] = n
		for camp, permise in (("tensiune", [v for v, _x in _alegeriTensiune(L, lnb)]),
				("ton", [v for v, _x in _alegeriTon(L, lnb)]),
				("comanda", [v for v, _x in _alegeriPort(L, lnb)])):
			cheie = prefix + camp
			if cheie not in cerere or cerere[cheie] == a[camp]:
				continue
			if not voie["port" if camp == "comanda" else "rest"] or cerere[cheie] not in permise:
				return None, _t("%s: această valoare nu se poate schimba aici (%s).") % (eticheta, camp)
			a[camp] = cerere[cheie]
		cheie = prefix + "tensiune_marita"
		if cheie in cerere:
			valoare = cerere[cheie] in ("1", "da", "true", "on")
			if valoare != bool(a["tensiune_marita"]):
				if not voie["rest"]:
					return None, _t("%s: tensiunea mărită nu se poate schimba aici.") % eticheta
				a["tensiune_marita"] = valoare
	alegeri["intrari"] = {k[4:]: v for k, v in cerere.items() if k.startswith("sat_u") and v}
	if "diseqc13v" in cerere:
		alegeri["diseqc13V"] = cerere["diseqc13v"] in ("1", "da", "true", "on")
	return alegeri, None


def _semnPlan(plan):
	"""Plan sign seen in preview: application occurs only if the plan rebuilt on the server is the same."""
	date = {"slot": plan.get("slot"), "fel": plan.get("fel"), "amprenta": plan.get("amprenta"),
		"tinta": [list(x) for x in plan.get("tinta") or []]}
	return hashlib.sha1(json.dumps(date, sort_keys=True, ensure_ascii=True).encode("ascii")).hexdigest()


def _planDinCerere(cerere):
	"""(plan, None) or (None, reason). "type=before": plan of "What was before" (HdsLnbAplicare.planCeEraInainte);
	otherwise draft plan (HdsLnb.planifica), with the same checks as the screen (ConfigLNB._salveaza)."""
	L, A = _lnb()
	slot = _int(cerere.get("slot"))
	if slot not in list(L.tunereSatelit()):
		return None, _t("Tunerul ales nu mai este printre tunerele de satelit. Reîncarcă pagina.")
	if cerere.get("fel") == "inainte":
		plan = A.planCeEraInainte(slot)
		if plan is None:
			return None, _t("Nu am setări de dinainte pentru acest tuner.")
		return plan, None
	model = L.citeste(slot)
	if not model["editabil"]:
		return None, model["motiv"]
	alegeri, eroare = _alegeriDinCerere(L, model, cerere)
	if eroare:
		return None, eroare
	if not L.areSchimbari(model, alegeri):
		return None, _t("Nu ai schimbat nimic.")
	greseala = L.valideaza(model, alegeri)
	if greseala:
		return None, greseala
	return L.planifica(model, alegeri, _nm(), A.serviciulCurent()), None


def _planPentruWeb(plan):
	L, A = _lnb()
	oprire = plan.get("oprire") or ""
	return {"fel": plan.get("fel", "schimbare"), "slot": plan.get("slot"),
		"titlu": _t("Ce era înainte") if plan.get("fel") == "inainte" else _t("Ce se schimbă"),
		"rezumat": list(plan.get("rezumat") or []), "avertismente": list(plan.get("avertismente") or []),
		"oprire": oprire, "detalii": L.detalii(plan), "trece_in_avansat": bool(plan.get("trece_in_avansat")),
		"nota": "" if oprire else _t("După aplicare verific semnalul pe canalul care rulează, apoi te întreb dacă "
			"păstrezi setările. Dacă nu răspunzi în %d de secunde, revin singur la ce era.") % A.SECUNDE_CONFIRMARE,
		"semn": _semnPlan(plan)}


def lnbProba(cerere):
	""""Calculation probe" for the form draft, on each LNB (read-only, no plan)."""
	L, A = _lnb()
	slot = _int(cerere.get("slot"))
	if slot not in list(L.tunereSatelit()):
		return {"result": False, "message": _t("Tunerul ales nu mai este printre tunerele de satelit. Reîncarcă "
			"pagina.")}
	model = L.citeste(slot)
	alegeri, eroare = _alegeriDinCerere(L, model, cerere)
	if eroare:
		return {"result": False, "message": eroare}
	nm = _nm()
	serviciu = A.serviciulCurent()
	proba = {}
	for lnb in model["lnburi"]:
		dupa = L.lnbDupaAlegeri(model, alegeri, lnb["id"])
		if "satelit" in alegeri:
			dupa["sateliti"] = [int(alegeri["satelit"])]
			model = dict(model, lnburi=[dupa])
		try:
			proba[str(lnb["id"]).lower()] = L.probaDeCalcul(dupa, nm, serviciu, model)
		except Exception as e:
			_jurnal("proba de calcul: %s" % e)
			proba[str(lnb["id"]).lower()] = ""
	return {"result": True, "proba": proba, "greseala": L.valideaza(model, alegeri) or ""}


def lnbPlan(cerere):
	"""POST /api/lnb-plan: what would change (preview "What changes" or "What was before"). Writes
	nothing. Like on TV, preview does not open while tuner is busy (motivOcupat)."""
	if cerere.get("doar") == "proba":
		return lnbProba(cerere)
	_L, A = _lnb()
	ocupat = A.motivOcupat(_sesiune())
	if ocupat:
		return {"result": False, "message": ocupat}
	plan, eroare = _planDinCerere(cerere)
	if eroare:
		return {"result": False, "message": eroare}
	return {"result": True, "plan": _planPentruWeb(plan)}


def lnbAplica(cerere):
	"""POST /api/lnb-apply: the plan is rebuilt on the server and applied only if it is the same as the one in
	the preview (sign). Then HdsLnbAplicare does what it does for the TV: sec.update(), signal probe, 60s question."""
	_L, A = _lnb()
	ocupat = A.motivOcupat(_sesiune())
	if ocupat:
		return {"result": False, "message": ocupat, "aplicare": stareAplicare()}
	plan, eroare = _planDinCerere(cerere)
	if eroare:
		return {"result": False, "message": eroare, "aplicare": stareAplicare()}
	if plan.get("oprire"):
		return {"result": False, "message": plan["oprire"], "aplicare": stareAplicare()}
	if cerere.get("semn") != _semnPlan(plan):
		return {"result": False, "message": _t("Setările tunerului s-au schimbat între timp. Verifică din nou."),
			"aplicare": stareAplicare()}
	reusit, motiv = A.aplica(plan, "web")
	if reusit:
		_jurnal("schimbare de LNB aplicata din web pe tunerul %s" % chr(ord("A") + int(plan["slot"])))
	return {"result": bool(reusit), "message": motiv or "", "aplicare": stareAplicare()}


def lnbRaspuns(cerere):
	"""POST /api/lnb-response?response=keep|revert: response to "Keep new settings?" for a change started from
	the web. One started on the TV is answered there (the question is open there)."""
	_L, A = _lnb()
	st = A.stare()
	raspuns = cerere.get("raspuns")
	if st.get("faza") not in (A.PROBA, A.CONFIRMARE):
		return {"result": False, "message": st.get("mesaj") or _t("Nicio schimbare de LNB nu așteaptă răspuns."),
			"aplicare": stareAplicare()}
	if st.get("de_unde") != "web":
		return {"result": False, "message": _t("Schimbarea a fost pornită de pe televizor. Răspunde acolo."),
			"aplicare": stareAplicare()}
	if raspuns == "pastrez":
		if st.get("faza") != A.CONFIRMARE:
			return {"result": False, "message": _t("Verificarea semnalului nu s-a terminat. Așteaptă întrebarea."),
				"aplicare": stareAplicare()}
		rezultat = A.pastreaza()
	elif raspuns == "revin":
		rezultat = A.revino("om")
	else:
		return {"result": False, "message": _t("Răspuns necunoscut."), "aplicare": stareAplicare()}
	st = stareAplicare()
	return {"result": rezultat is not None, "message": st.get("mesaj") or "", "aplicare": st}


# ================================================================== Signal finder
def _gasire():
	from Components import HdsGasireSemnal
	return HdsGasireSemnal


def _serviciuCurent():
	try:
		import NavigationInstance
		nav = NavigationInstance.instance
		return nav.getCurrentService() if nav is not None else None
	except Exception:
		return None


def _tuneriSemnal(G):
	tunere = []
	for t in G.tunere():
		# GSW2 D: "far" = outside motor range, too low or below horizon (asked before command)
		sateliti = [{"poz": s["poz"], "nume": s["nume"], "vizibil": bool(s.get("vizibil", True)),
			"departe": s.get("departe") or "", "text": G.text_satelit(s)} for s in t["sateliti"]]
		tunere.append({"slot": t["slot"], "nume": t["nume"], "s2": bool(t["s2"]), "ms": bool(t.get("ms")),
			"t2mi": bool(t.get("t2mi")),
			"motor": bool(t["motor"]),
			"sateliti": sateliti, "fel": t.get("fel", "S")})
	return tunere


def _listaTC(G, tuner, tp=None):
	"""GST7: frequencies of a terrestrial or cable tuner (list from Tuner settings, like on TV), with the tp
	one chosen; same keys as _listaTranspondere, plus list name."""
	lista, nume = G.frecvente_tc(tuner["slot"], tuner["fel"])
	ales = G.potriveste_tc(tp, lista) if tp is not None else (0 if lista else -1)
	return {"transpondere": [{"text": e["text"], "tp": e["tp"], "tsid": -1, "onid": -1} for e in lista], "sarite": 0,
		"text_sarite": "", "ales": ales, "lista_nume": nume}


def _listaTranspondere(G, tuner, poz, tp=None):
	lista, sarite = G.transpondere(poz, tuner["s2"], tuner.get("ms", True))
	ales = G.potriveste(tp, lista) if tp is not None else (0 if lista else -1)
	text_sarite = ""
	if sarite:
		try:
			# same text as on TV (with "of" from 20 upwards), written once in the module
			text_sarite = G._text_sarite(sarite)
		except Exception as eroare:
			_jurnal("textul transponderelor sarite: %s" % eroare)
	return {"transpondere": [{"text": G.text_transponder(e["tp"]), "tp": e["tp"], "tsid": e["tsid"], "onid": e["onid"]}
		for e in lista], "sarite": sarite, "text_sarite": text_sarite, "ales": ales}


def _plsModuri():
	"""PLS sequences of the row on TV (Screens/ScanerSatelit.PLS_MODURI): Gold, Root, Combo."""
	try:
		from Screens.ScanerSatelit import PLS_MODURI
		return [[c, n] for c, n in PLS_MODURI]
	except Exception:
		return [[1, "Gold"], [0, "Root"], [2, "Combo"]]


def semnalInstrumente(cerere=None, cfg=None, fisier=None):
	if cfg is None:
		from Components.config import config as cfg, configfile as fisier
	chei = {"ac": "hds_finder_ac", "led": "hds_finder_led", "bip": "hds_finder_bip"}
	if cerere is not None:
		if set(cerere) != {"camp", "valoare"} or cerere["camp"] not in chei or cerere["valoare"] not in ("0", "1"):
			return {"result": False, "message": _t("Alegere nevalidă.")}
		el = getattr(cfg.usage, chei[cerere["camp"]])
		el.value = cerere["valoare"] == "1"
		el.save()
		fisier.save()
	return {"result": True, "instrumente": {k: bool(getattr(cfg.usage, v).value) for k, v in chei.items()}}


def semnalStare(tine_viu=True):
	"""Measurement state (Measure.state(), same dictionary as on TV). Page state request keeps web
	measurement running (tine_viu); without 30 s requests, module stops it itself and puts program back."""
	m = _gasire().masurare()
	if tine_viu and m.cine == "web" and not m.ecran_deschis:
		m.tine_viu()
	s = dict(m.stare())
	s["ecran_deschis"] = bool(m.ecran_deschis)
	s["result"] = True
	try:
		s.update(semnalInstrumente())
	except (ImportError, AttributeError, KeyError):
		pass
	return s


def semnalDate():
	"""GET /api/find-signal: satellite tuners with their satellites, the transponder from which the page starts
	(of the running measurement, otherwise the screen's program, like on TV), lists for the manually entered
	transponder, and measurement status. Read-only: opening the page stops nothing."""
	G = _gasire()
	m = G.masurare()
	tunere = _tuneriSemnal(G)
	initial = None
	if m.slot is not None and m.slot >= 0 and m.tp is not None and m.faza not in ("oprita", "fara_tuner", "fara_sateliti"):
		initial = {"slot": m.slot, "tp": dict(m.tp), "din": "masurare"}
	else:
		prog = _programAcum(G, tunere)
		if prog is not None:
			initial = {"slot": prog["slot"], "tp": prog["tp"], "din": "program"}
		if initial is None and m.slot is not None and m.slot >= 0 and m.tp is not None:
			initial = {"slot": m.slot, "tp": dict(m.tp), "din": "masurare"}
		if initial is None:
			# GSW2 D: the program is not on satellite (IPTV, file, nothing): the satellite the antenna is on, not the first in the list
			initial = _initialFaraProgram(G, tunere)
	if initial is not None:
		tuner = [t for t in tunere if t["slot"] == initial["slot"]]
		if tuner and tuner[0]["fel"] != "S":
			if G.fel_tp(initial["tp"]) == tuner[0]["fel"]:
				initial.update(_listaTC(G, tuner[0], initial["tp"]))
			else:
				initial = None
		elif initial.get("din") == "pozitie":
			pass
		elif tuner and initial["tp"].get("orbital_position") in [s["poz"] for s in tuner[0]["sateliti"]]:
			initial.update(_listaTranspondere(G, tuner[0], initial["tp"]["orbital_position"], initial["tp"]))
			initial["poz"] = initial["tp"]["orbital_position"]
		else:
			initial = None
	liste = {"polarizari": G.polarizari(), "sisteme": G.sisteme(True), "fec_dvbs": G.fec_dvbs(),
		"fec_dvbs2": G.fec_dvbs2(), "modulatii": G.modulatii_dvbs2(), "rolloffuri": G.rolloffuri(), "piloti": G.piloti(),
		"latimi": G.latimi(), "sisteme_t": G.sisteme_terestre(), "modulatii_c": G.modulatii_cablu(),
		"pls_moduri": _plsModuri(), "probe_lnb": G.probe_lnb() if hasattr(G, "probe_lnb") else []}
	return {"result": True, "tunere": tunere, "initial": initial, "liste": liste, "stare": semnalStare(False),
		"sistem_s2": G.SISTEM_DVB_S2}


def _programAcum(G, tunere=None):
	"""Current program and its transponder (HdsGasireSemnal.program_acum), with the program stopped by measurement if
	applicable (button "Current channel transponder" after a measurement on another transponder), or None."""
	m = G.masurare()
	oprit = getattr(m.tuner, "oldref", None) if getattr(m.tuner, "am_oprit_canalul", False) else None
	try:
		return G.program_acum(tunere if tunere is not None else G.tunere(), oprit=oprit,
			date_oprit=getattr(m.tuner, "date_oprit", None) if oprit is not None else None)
	except Exception as eroare:
		_jurnal("transponderul programului: %s" % eroare)
		return None


def _initialFaraProgram(G, tunere):
	"""First satellite tuner with satellites, on the satellite at HdsGasireSemnal.pozitie_implicita, with its first
	transponder chosen (page only shows it; measurement starts only on press)."""
	for t in tunere:
		if t["fel"] != "S" or not t["sateliti"]:
			continue
		poz = G.pozitie_implicita(t)
		if poz is None:
			return None
		rez = {"slot": t["slot"], "tp": None, "din": "pozitie", "poz": poz}
		rez.update(_listaTranspondere(G, t, poz))
		return rez
	return None


def _alegereProgram(G, prog):
	"""What must be shown on the page for the program's transponder: tuner, satellite, list, and the chosen one."""
	t = _tunerSemnal(G, prog["slot"])
	if t is None:
		return None
	rez = {"slot": prog["slot"], "tp": prog["tp"], "din": "program"}
	if t["fel"] != "S":
		rez.update(_listaTC(G, t, prog["tp"]))
	else:
		rez.update(_listaTranspondere(G, t, prog["tp"]["orbital_position"], prog["tp"]))
		rez["poz"] = prog["tp"]["orbital_position"]
	return rez


def semnalProgram(cerere):
	"""POST /api/find-signal-start with tp=program (button "Current channel transponder", GSW2 B): selects the
	tuner, satellite, and current program transponder and starts measurement; on its transponder, the measurement does
	not take the tuner and the program continues (mode A)."""
	G = _gasire()
	m = G.masurare()
	prog = _programAcum(G)
	if prog is None:
		return {"result": False, "message": _t("Programul de acum nu vine de pe un tuner (de exemplu IPTV sau o "
			"înregistrare), deci nu are transponder de măsurat."), "stare": semnalStare(False)}
	alegere = _alegereProgram(G, prog)
	t = _tunerSemnal(G, prog["slot"])
	extra = {"tsid": -1, "onid": -1, "sarite": 0, "fara_lista": False}
	if t is not None and t["fel"] == "S":
		_anuntaMotor("web: gasire semnal, transponderul canalului de acum")
		if alegere and alegere.get("ales", -1) >= 0:
			e = alegere["transpondere"][alegere["ales"]]
			extra = {"tsid": e["tsid"], "onid": e["onid"], "sarite": alegere.get("sarite", 0), "fara_lista": False}
	if (getattr(m, "din_program", False) and m.cine == "web" and m.slot == prog["slot"] and G.acelasi_transponder(m.tp, prog["tp"])
			and m.faza not in ("oprita", "refuzat")):
		return {"result": True, "message": "", "stare": semnalStare(), "alegere": alegere}
	reusit, text = m.porneste(prog["slot"], prog["tp"], "web", _sesiune(), extra, bool(t and t["s2"]))
	return {"result": bool(reusit), "message": text or "", "stare": semnalStare(), "alegere": alegere}


def _tunerSemnal(G, slot):
	for t in _tuneriSemnal(G):
		if t["slot"] == slot:
			return t
	return None


def semnalTranspondere(cerere):
	"""GET /api/find-signal-transponders?slot=&pos=: transponders the tuner can tune on the satellite."""
	G = _gasire()
	t = _tunerSemnal(G, _int(cerere.get("slot")))
	if t is None:
		return {"result": False, "message": _t("Tunerul ales nu mai este printre tunerele de satelit. Reîncarcă "
			"pagina.")}
	if t["fel"] != "S":
		rez = _listaTC(G, t)
		rez["result"] = True
		return rez
	poz = _int(cerere.get("poz"))
	if poz not in [s["poz"] for s in t["sateliti"]]:
		return {"result": False, "message": _t("Satelitul ales nu este în setările acestui tuner.")}
	rez = _listaTranspondere(G, t, poz)
	rez["result"] = True
	return rez


def semnalPorneste(cerere):
	"""POST /api/find-signal-start: measures the chosen transponder (tp=<number from list>) or the manually entered one
	(tp=manual, with its fields), exactly as chosen. If the web measurement is running on the same tuner, it changes
	the transponder (Masurare.schimba); otherwise it starts it (Masurare.porneste). While the screen is open on the TV, the
	module refuses with its reason."""
	if (cerere or {}).get("tp") == "program":
		return semnalProgram(cerere)
	G = _gasire()
	m = G.masurare()
	slot = _int(cerere.get("slot"))
	t = _tunerSemnal(G, slot)
	if t is not None and t["fel"] != "S":
		return _semnalPornesteTC(G, m, slot, t, cerere)
	# GSW2 D without question (ANT0712A, request: "Move whatever you want"): towards a distant satellite the command
	# departs directly, and the reason comes in the measurement details (Masurare.detalii), like on TV
	_anuntaMotor("web: gasire semnal")
	if t is None:
		return {"result": False, "message": _t("Tunerul ales nu mai este printre tunerele de satelit. Reîncarcă "
			"pagina."),
			"stare": semnalStare(False)}
	poz = _int(cerere.get("poz"))
	if poz not in [s["poz"] for s in t["sateliti"]]:
		return {"result": False, "message": _t("Satelitul ales nu este în setările acestui tuner."),
			"stare": semnalStare(False)}
	lista, sarite = G.transpondere(poz, t["s2"], t.get("ms", True))
	ales = cerere.get("tp", "")
	if ales not in ("", "manual"):
		i = _int(ales, 0, len(lista) - 1)
		if i is None:
			return {"result": False, "message": _t("Lista transponderelor s-a schimbat. Alege din nou."),
				"stare": semnalStare(False)}
		e = lista[i]
		tp = e["tp"]
		extra = {"tsid": e["tsid"], "onid": e["onid"], "sarite": sarite, "fara_lista": False}
	else:
		valori = dict((k, cerere.get(k)) for k in CAMPURI_MANUAL)
		tp, eroare = G.transponder_din_campuri(valori, poz, t["s2"], t.get("ms", True))
		if eroare:
			reusit, text = m.arata_refuz(eroare, slot, cine="web")
			return {"result": False, "message": eroare if reusit else text, "stare": semnalStare(False)}
		extra = {"tsid": -1, "onid": -1, "sarite": sarite, "fara_lista": not lista}
	probe = cerere.get("proba_lnb", "")
	if probe:
		if probe not in getattr(G, "PROBE_LNB", {}):
			return {"result": False, "message": _t("Alege o comandă validă pentru proba LNB."), "stare": semnalStare(False)}
		extra["proba_lnb"] = probe
	# same tuner = the tuner held on the requested slot, not just the slot shown (after a refusal on another slot, m.slot
	# is the new one, and the tuner may still be the old one's; final check, Medium 1)
	if m.cine == "web" and m.slot == slot and getattr(m, "din_program", False) and not probe and m.tp == tp and m.faza not in ("oprita", "refuzat"):
		# GSW2 A: same program transponder, already measured from its tuner
		return {"result": True, "message": "", "stare": semnalStare()}
	if m.cine == "web" and m.slot == slot and m.tuner.slot == slot and (m.tuner.are_tuner() or m.tuner.asteapta()):
		same = m.aceeasi_masurare(tp, extra) if hasattr(m, "aceeasi_masurare") else m.tp == tp and not probe
		if same and m.faza not in ("oprita", "refuzat"):
			return {"result": True, "message": "", "stare": semnalStare()}
		reusit, text = m.schimba(tp, extra, cine="web")
	else:
		reusit, text = m.porneste(slot, tp, "web", _sesiune(), extra, t["s2"])
	return {"result": bool(reusit), "message": text or "", "stare": semnalStare()}


def _semnalPornesteTC(G, m, slot, t, cerere):
	"""GST7: like semnalPorneste, on a terrestrial or cable tuner: frequency from list (tp=<number>) or written by hand
	(tp=manual: frequency, width, sistem_t / sr, mod_c). Without motor, so without motor announcement."""
	lista, _nume = G.frecvente_tc(slot, t["fel"])
	extra = {"tsid": -1, "onid": -1, "sarite": 0, "fara_lista": False}
	ales = cerere.get("tp", "")
	if ales not in ("", "manual"):
		i = _int(ales, 0, len(lista) - 1)
		if i is None:
			return {"result": False, "message": _t("Lista frecvențelor s-a schimbat. Alege din nou."),
				"stare": semnalStare(False)}
		tp = lista[i]["tp"]
	else:
		valori = dict((nou, cerere.get(vechi)) for vechi, nou in CAMPURI_MANUAL_TC)
		tp, eroare = G.transponder_din_campuri_tc(valori, t["fel"])
		if eroare:
			reusit, text = m.arata_refuz(eroare, slot, cine="web")
			return {"result": False, "message": eroare if reusit else text, "stare": semnalStare(False)}
	if m.cine == "web" and m.slot == slot and m.tuner.slot == slot and (m.tuner.are_tuner() or m.tuner.asteapta()):
		if m.tp == tp and m.faza not in ("oprita", "refuzat"):
			return {"result": True, "message": "", "stare": semnalStare()}
		reusit, text = m.schimba(tp, extra, cine="web")
	else:
		reusit, text = m.porneste(slot, tp, "web", _sesiune(), extra, False)
	return {"result": bool(reusit), "message": text or "", "stare": semnalStare()}


def semnalReacordeaza(cerere):
	"""POST /api/find-signal-retune: same transponder, again (yellow key on TV); with what=channels,
	channels from transponder (semnalCanale, TRL6)."""
	if (cerere or {}).get("ce") == "canale":
		return semnalCanale(cerere)
	if _gasire().fel_tp(_gasire().masurare().tp) == "S":
		_anuntaMotor("web: gasire semnal, reacordare")
	reusit, text = _gasire().masurare().reacordeaza(cine="web")
	return {"result": bool(reusit), "message": text or "", "stare": semnalStare()}


def semnalCanale(cerere):
	"""POST /api/find-signal-retune with what=channels: reads channels from caught transponder (PAT and SDT),
	without scanning and without saving (blue key on TV, TRL6). List comes in state: channels, canale_stare,
	canale_rezumat. On retune route, so it doesn't ask for a new route in plugin.py."""
	reusit, text = _gasire().masurare().cere_canale(cine="web")
	return {"result": bool(reusit), "message": text or "", "stare": semnalStare()}


def semnalOpreste(cerere):
	"""POST /api/find-signal-stop: gives the tuner back and starts the program stopped by measurement.
	Only for web measurement: the one on TV stops from there."""
	m = _gasire().masurare()
	if m.cine != "web":
		return {"result": True, "message": "", "stare": semnalStare(False)}
	reusit, text = m.opreste(True, cine="web")
	return {"result": bool(reusit), "message": text or "", "stare": semnalStare(False)}


# ================================================================== Antenna rotation: commands
def _motor():
	from Components import HdsMotorComenzi, HdsMotorTuner
	return HdsMotorComenzi, HdsMotorTuner


def motorDate(cerere=None):
	"""GET /api/motor-commands[?slot=N]: what the page needs to issue commands: why it cannot (if applicable),
	tuners with motor, satellites for "Go to satellite" (like list on TV), USALS location, command status."""
	C, T = _motor()
	c = C.comenzi()
	slot = _int((cerere or {}).get("slot"))
	if slot is not None and c.tuner is None:
		c.alegeSlot(slot)
	d = C.stareComenzi()
	slot = d.get("slot", -1)
	rez = {"result": True, "motiv": c.motivIndisponibil() or "", "tunere": [], "slot": slot, "sateliti": [], "memorate": [],
		"curent": None, "usals": "", "pasi": list(C.PASI), "comenzi": d, "ecran_deschis": _ecranDeschis(ECRAN_MOTOR)}
	rez["tunere"] = [{"slot": s, "nume": _t("Tunerul %s") % n} for s, n in T.tunereCuMotor()]
	if slot is not None and slot >= 0:
		from Components.HdsMotorStare import gradeText
		from Components.DishMath import orbitalToDegrees
		# like list on TV: only satellites the kernel has (those USALS below horizon would be refused, d45ed988b;
		# support 457322, 15.11.2026)
		rez["sateliti"] = [{"orbital": o, "text": "%s (%s)" % (nume, gradeText(orbitalToDegrees(o)))}
			for o, nume in T.satelitiPrimiti(slot)]
		if (cerere or {}).get("aliniere") == "1":
			sats, best = C.satelitiAliniere(slot)
			rez["aliniere"] = {"sateliti": [o for o, name in sats], "propus": best}
		L = _locul()
		if L.stabilit():
			rez["usals"] = _t("Locul antenei: %s") % L.textLoc()
		# "Go to satellite" requires antenna location on this tuner (USALS) and the location is not set
		rez["loc_nestabilit"] = bool(L.refuzUsals(slot))
		toti = T.sateliti(slot)
		if hasattr(T, "pozitiiMemorate"):
			rez["memorate"] = [{"numar": n, "orbital": o, "text": "%03d   |   %s" % (n, nume or C.satelitText(o))}
				for n, o, nume in T.pozitiiMemorate(slot, toti)]
		if toti and not rez["sateliti"] and not rez["loc_nestabilit"]:
			# all below horizon from the written location: same reason as in the TV band
			rez["sub_orizont"] = T.refuzFaraLoc(slot, toti[0][0]) or ""
	rez["locul"] = _locul().stare()
	poz_tp = _int((cerere or {}).get("tp_orbital"))
	if poz_tp is None:
		poz_tp = getattr(c, "orbitalCurent", lambda: None)()
	rez["transponder_orbital"] = poz_tp
	ascultare = getattr(c, "satelitiAscultare", lambda: [])()
	rez["transpondere"] = ([{"id": str(i), "text": T.transponderText(tp)}
		for i, tp in enumerate(T.transpondereBune(poz_tp, slot))]
		if poz_tp is not None and poz_tp in [o for o, _n in ascultare] else [])
	rez["unghi_manual"] = getattr(C, "unghiManualPermis", lambda: False)()
	# where the antenna is now (row chosen from lists, like on TV; MOT0612A)
	curent = getattr(c, "orbitalCurent", None)
	if curent is not None:
		rez["curent"] = curent()
	elif c.referinta:
		rez["curent"] = c.referinta.get("orbital_position")
	elif c.pozitie_stiuta is not None:
		rez["curent"] = c.pozitie_stiuta
	# "Keep position here for satellite" (request AS535, 06.12.2026): satellite listened to, proposed number or reason,
	# like on TV (Yellow, first row)
	pastrare = getattr(c, "pastrarePropusa", None)
	if pastrare is not None:
		try:
			orbital, pozitie, motiv = pastrare()
			rez["pastrare"] = {"orbital": orbital, "pozitie": pozitie, "motiv": motiv or "",
				"text": (_t("Păstrează aici poziția pentru %s...") % C.satelitText(orbital)).rstrip(".") if orbital is not None else ""}
		except Exception as e:
			_jurnal("pastrarea pozitiei: %r" % (e,))
	return rez


def motorComanda(cerere):
	"""POST /api/motor-command?action=...: a motor command, through same functions as screen keys, with
	owner="web". While motor is moving, any command just stops it (module rule). ANT0712A (request: "Move
	what you want"): all commands leave directly, as on TV; `confirmat` is no longer needed, and "question"
	always remains empty (for old pages in cache)."""
	C, _T = _motor()
	c = C.comenzi()
	actiune = cerere.get("actiune", "")
	_anuntaMotor("web: motor %s" % actiune[:30])
	slot = _int(cerere.get("slot"))
	if slot is not None and c.tuner is None:
		c.alegeSlot(slot)
	rez = {"result": False, "message": "", "intrebare": "", "actiune": actiune}
	if actiune == "mentine":
		ok, text = c.mentine("web")
	elif actiune == "opreste":
		ok, text = c.opreste("web")
	elif actiune == "elibereaza":
		ok, text = c.elibereaza("web")
		if not ok and c.stapan == "ecran":
			text = _t("Tunerul e ținut de ecranul „Rotirea antenei” de pe televizor. Se dă înapoi când ieși de acolo.")
	elif actiune == "marime":
		ok, text = c.marimePas(1 if cerere.get("delta") == "1" else -1)
	else:
		motiv = c.motivIndisponibil()
		if motiv:
			ok, text = False, motiv
		elif actiune in ("pas", "continuu"):
			est = cerere.get("est") == "1"
			ok, text = c.pas(est, "web") if actiune == "pas" else c.continuu(est, "web")
		elif actiune == "la_pozitie":
			ok, text = c.laPozitie(cerere.get("pozitie"), "web")
		elif actiune == "la_referinta":
			ok, text = c.laReferinta("web")
		elif actiune == "la_satelit":
			ok, text = c.laSatelit(cerere.get("orbital"), "web")
		elif actiune == "aliniere":
			ok, text = c.laSatelit(cerere.get("orbital"), "web", aliniere=True)
		elif actiune == "reper_satelit":
			ok, text = c.reperApoiSatelit(cerere.get("orbital"), "web")
		elif actiune == "la_unghi":
			ok, text = c.laUnghi(cerere.get("grade"), "web")
		elif actiune == "asculta":
			# satellite on which signal is measured, antenna does not move (TV: key 2)
			if "tp" in cerere:
				tp, text = C.transponderAscultare(cerere.get("orbital"), c._slotAles(), cerere)
				ok, text = c.asculta(cerere.get("orbital"), "web", transponder=tp) if tp is not None else (False, text)
			else:
				ok, text = c.asculta(cerere.get("orbital"), "web")
		elif actiune == "reglaj_fin":
			# automatic fine-tuning on the measured satellite (TV: key 5); stopping is "stop", like for any movement
			ok, text = c.reglajFin("web")
		elif actiune == "memoreaza_reglaj":
			ok, text = c.confirmaReglaj(cerere.get("pozitie"), cerere.get("id"), "web")
		elif actiune == "pastreaza":
			# position stored in the motor and linked to the satellite listened to in Tuner settings (TV: Yellow, first row)
			ok, text = c.pastreaza(cerere.get("pozitie"), True, "web")
		elif actiune == "limite_pornite":
			ok, text = c.limitePornite("web")
		elif actiune == "memoreaza":
			if "orbital_memorat" in cerere and (slot is None or slot != c._slotAles() or
					_int(cerere["orbital_memorat"]) != _T.pozitieLegata(slot, cerere.get("pozitie"))):
				ok, text = False, _t("Setările tunerului s-au schimbat. Alege din nou.")
			else:
				ok, text = c.memoreaza(cerere.get("pozitie"), True, "web")
		elif actiune == "limita_est":
			ok, text = c.limitaEst(True, "web")
		elif actiune == "limita_vest":
			ok, text = c.limitaVest(True, "web")
		elif actiune == "limite_oprite":
			# warning (stopper, cable) comes in the message at the end, like on TV
			ok, text = c.limiteOprite(True, "web")
		else:
			ok, text = False, _t("Comandă necunoscută.")
	rez["result"] = bool(ok)
	rez["message"] = text or ""
	rez["comenzi"] = C.stareComenzi()
	return rez


def _anuntaMotor(text):
	"""Tells kernel who requests next motor commands (enters trace, hds-motor.log), valid CERERE_MOTOR_MS. On
	PC or image without trace it does nothing."""
	try:
		from enigma import eDVBSatelliteEquipmentControl
		sec = eDVBSatelliteEquipmentControl.getInstance()
		anunta = getattr(sec, "hdsMotorCerere", None) if sec is not None else None
		if anunta is not None:
			anunta(str(text)[:90], CERERE_MOTOR_MS)
	except Exception:
		pass


def _dosarUrma():
	return os.environ.get("HDS_URMA_MOTOR_DIR") or DOSAR_URMA_MOTOR


def _pozitieUrma(orbital):
	"""position from log (tenths of a degree, 3600 - x for west, -1 unknown) as text, e.g., 19.2 degrees East"""
	try:
		o = int(orbital)
	except (TypeError, ValueError):
		return ""
	if o < 0:
		return _t("necunoscută")
	v = o % 3600
	est = v <= 1800
	grade = v / 10.0 if est else (3600 - v) / 10.0
	return _t("%s grade %s") % (("%.1f" % grade).replace(".", ","), _t("Est") if est else _t("Vest"))


def _textUrma(r):
	"""a human-readable sentence from a log row"""
	ev = r.get("eveniment")
	ora = str(r.get("ora", ""))
	cine = str(r.get("motiv") or "")
	if r.get("cerere"):
		cine += "; cerere: %s" % r.get("cerere")
	if ev == "comanda":
		ce = _t(COMENZI_URMA[r.get("comanda")]) if r.get("comanda") in COMENZI_URMA else str(r.get("comanda", ""))
		if "unghi" in r:
			try:
				u = float(r["unghi"])
				ce += " %s" % (_t("%s grade %s") % (("%.1f" % abs(u)).replace(".", ","), _t("Est") if u >= 0 else _t("Vest")))
			except (TypeError, ValueError):
				pass
		if "pozitia" in r:
			ce += " %s" % r["pozitia"]
		if "pasi" in r:
			ce += _t(", %s pași") % r["pasi"]
		elif "secunde" in r:
			ce += _t(", cel mult %s s") % r["secunde"]
		elif r.get("fara_oprire"):
			ce += _t(", fără oprire")
		cale = "din acordare" if r.get("cale") == "acordare" else _t("comandă directă")
		text = "%s, tunerul %s: %s (%s; %s)" % (ora, r.get("tuner"), ce, cale, cine)
		if r.get("rezultat"):
			text += "; driverul a refuzat-o (%s)" % r.get("rezultat")
		if "sat" in r and r.get("cale") == "acordare":
			text += "; spre %s" % _pozitieUrma(r.get("sat"))
		text += _t("; antena crezută pe %s") % _pozitieUrma(r.get("crezuta", -1))
		if "tensiune_rotire" in r:
			text += _textTensiuneComanda(r)
	elif ev == "tensiune_rotire":
		text = _textTensiuneRotire(r, ora, cine)
	elif ev == "proba_semnal":
		text = _textProbaSemnal(r, ora, cine)
	elif ev == "goto_omis":
		text = _t("%s, tunerul %s: acordare pe %s fără nicio comandă spre motor, nucleul credea antena deja acolo "
			"(%s)") % (
			ora, r.get("tuner"), _pozitieUrma(r.get("sat", -1)), cine)
		if r.get("omise"):
			text += _t("; încă %s la fel nescrise") % r.get("omise")
	elif ev == "pozitie_crezuta":
		text = _t("%s, tunerul %s: poziția crezută de nucleu schimbată din %s în %s (%s)") % (ora, r.get("tuner"),
			_pozitieUrma(r.get("crezuta", -1)), _pozitieUrma(r.get("spre", -1)), cine)
	elif ev == "readucere":
		text = _textReaducere(r, ora, cine)
	else:
		text = "%s: %s" % (ora, ev)
	if r.get("tp"):
		text += "; transponderul %s" % r.get("tp")
	if r.get("pierdute"):
		text += _t("; %s rânduri pierdute înainte") % r.get("pierdute")
	return text


def _durataUrma(ms):
	"""milliseconds from log as short text: 12.4 s, 1 min 5 s"""
	try:
		ms = int(ms)
	except (TypeError, ValueError):
		return "?"
	if ms < 60000:
		return ("%.1f s" % (ms / 1000.0)).replace(".", ",")
	s = int(round(ms / 1000.0))
	return "%d min %d s" % (s // 60, s % 60)


_PLECARE_URMA = {"stiuta": N_("de la poziția știută"), "zona": N_("de undeva de pe drumul mutării oprite înainte"),
	"necunoscuta": N_("de la o poziție necunoscută, deci cel mai lung drum posibil")}


def _textTensiuneComanda(r):
	"""18 V rotation fields from the motor command row (lib/dvb/hdsrotire.h)"""
	try:
		grade = ("%.1f" % float(r.get("rotire_grade", 0))).replace(".", ",")
	except (TypeError, ValueError):
		grade = "?"
	plecare = _t(_PLECARE_URMA.get(r.get("plecare"), ""))
	if r.get("tensiune_rotire") != 18:
		return _t("; motorul pe 13 V (mutare de 0 grade)")
	text = _t("; motorul pe 18 V, %s grade %s") % (grade, plecare)
	if r.get("tensiune_tinta") == 18:
		return text + _t("; transponderul e tot pe 18 V")
	text += _t("; 18 V ținut %s, apoi 13 V pentru transponder") % _durataUrma(r.get("rotire_plan_ms"))
	return text + _t(_PROBA_URMA.get(r.get("proba"), ""))


# signal probe before the command (lib/dvb/hdsrotire.h), in the motor command row
_PROBA_URMA = {"fara_semnal": N_("; înainte, cu antena pe loc, transponderul nu a dat semnal"),
	"geaman": N_("; fără încercarea cu antena pe loc: transponderul are un geamăn pe alt satelit al motorului"),
	"fara_lista": N_("; fără încercarea cu antena pe loc: lista transponderelor nu era încă în receptor")}


def _textProbaSemnal(r, ora, cine):
	"""row "proba_semnal": target signal tried with antenna in place, before motor command"""
	inceput = "%s, tunerul %s: " % (ora, r.get("tuner"))
	unde = _pozitieUrma(r.get("sat", -1))
	if r.get("faza") == "prinsa":
		return inceput + _t("semnal prins cu antena pe loc în %s, deci fără nicio comandă spre motor: antena era deja "
			"pe %s (%s)") % (
			_durataUrma(r.get("durata_ms")), unde, cine)
	if r.get("faza") == "fara_semnal":
		return inceput + _t("cu antena pe loc nu a venit semnal în %s, urmează comanda spre %s (%s)") % (
			_durataUrma(r.get("durata_ms")), unde, cine)
	return inceput + _t("încercarea semnalului cu antena pe loc: %s") % r.get("faza")


def _textTensiuneRotire(r, ora, cine):
	"""row "tensiune_rotire": end of holding on 18 V or movement stopped during it"""
	inceput = "%s, tunerul %s: " % (ora, r.get("tuner"))
	unde = _pozitieUrma(r.get("sat", -1))
	if r.get("faza") == "gata":
		return inceput + "motorul a mers pe 18 V %s spre %s (estimat %s), acum tensiunea transponderului (%s)" % (
			_durataUrma(r.get("tinut_ms")), unde, _durataUrma(r.get("plan_ms")), cine)
	if r.get("faza") == "intrerupta":
		return inceput + _t("mersul spre %s oprit după %s pe 18 V din %s estimate (%s)") % (unde,
			_durataUrma(r.get("tinut_ms")), _durataUrma(r.get("plan_ms")), cine)
	return inceput + "tensiunea motorului: %s" % r.get("faza")


def _textReaducere(r, ora, cine):
	"""row "re-bring" (Components/HdsMotorPozitie.py)"""
	faza = r.get("faza")
	inc = r.get("incercare")
	unde = _pozitieUrma(r.get("sat", -1))
	inceput = "%s, tunerul %s: " % (ora, r.get("tuner"))
	if faza == "pornita":
		text = _t("readucerea antenei spre %s, încercarea %s, după %s fără semnal (%s)") % (unde, inc,
			_durataUrma(r.get("fara_semnal_ms")), cine)
	elif faza == "semnal_revenit":
		text = _t("semnalul a revenit pe %s la %s după readucere (încercarea %s)") % (unde,
			_durataUrma(r.get("dupa_ms")), inc)
		if r.get("mers_ms") is not None:
			text += "; motorul a mers %s" % _durataUrma(r.get("mers_ms"))
	elif faza == "fara_semnal":
		text = _t("tot fără semnal pe %s după readucere (încercarea %s, %s)") % (unde, inc,
			_durataUrma(r.get("dupa_ms")))
		if r.get("mers_ms") is not None:
			text += "; motorul a mers %s" % _durataUrma(r.get("mers_ms"))
		if r.get("urmatoarea_s") is not None:
			text += _t("; următoarea încercare peste %s") % _durataUrma(int(r.get("urmatoarea_s")) * 1000)
	elif faza == "incheiata":
		cate = _t("o încercare") if inc == 1 else _t("%s încercări") % inc
		text = _t("readucerea spre %s s-a încheiat fără semnal, după %s (alt satelit, standby sau tunerul luat)") % (
			unde, cate)
	elif faza == "refuzata":
		text = "readucerea spre %s nu a pornit (codul nucleului %s)" % (unde, r.get("cod", 0))
	elif faza == "oprita":
		cate = _t("o încercare") if inc == 1 else _t("%s încercări") % inc
		text = _t("readucerea spre %s s-a oprit după %s fără semnal (%s fără semnal); pornește din nou la alt "
			"satelit sau din Găsire semnal") % (unde, cate, _durataUrma(r.get("fara_semnal_ms")))
	elif faza == "ocolire":
		text = _t("readucerea antenei spre %s prin altă poziție, încercarea %s, după %s fără semnal (%s)") % (unde, inc,
			_durataUrma(r.get("fara_semnal_ms")), cine)
	elif faza in ("ocolire_semnal", "ocolire_fara_semnal"):
		acolo = _t("semnal pe poziția ocolirii") if faza == "ocolire_semnal" else _t("drumul ocolirii s-a încheiat "
			"fără semnal acolo")
		text = _t("%s după %s; acum înapoi spre %s (încercarea %s; %s)") % (acolo, _durataUrma(r.get("dupa_ms")), unde,
			inc,
			cine)
		if r.get("mers_ms") is not None:
			text += "; motorul a mers %s" % _durataUrma(r.get("mers_ms"))
	elif faza == "ocolire_refuzata":
		text = _t("ocolirea pentru %s nu a pornit (codul %s); încercarea %s merge direct (%s)") % (unde, r.get("cod",
			0), inc,
			cine)
	elif faza == "ocolire_oprita":
		text = _t("ocolirea pentru %s s-a oprit după %s (încercarea %s; %s)") % (unde, _durataUrma(r.get("dupa_ms")),
			inc,
			cine)
	elif faza == "verificare":
		text = (_t("verificarea %s pe alt transponder al satelitului %s, fără comandă spre motor, după %s fără semnal "
			"(%s)")
			% (inc, unde, _durataUrma(r.get("fara_semnal_ms")), cine))
	elif faza == "verificare_prins":
		text = (_t("verificarea %s a recepționat alt transponder al satelitului %s după %s: antena e la locul ei, "
			"nicio rotire; "
			"transponderul canalului nu emite acum (%s)") % (inc, unde, _durataUrma(r.get("dupa_ms")), cine))
	elif faza == "verificare_fara_semnal":
		text = (_t("verificarea %s: niciun transponder al satelitului %s nu se recepționează după %s, deci antena nu e "
			"acolo; "
			"urmează comanda spre motor (%s)") % (inc, unde, _durataUrma(r.get("dupa_ms")), cine))
	elif faza == "verificare_refuzata":
		text = _t("verificarea %s pentru %s nu a pornit (codul %s); readucerea merge ca înainte (%s)") % (inc, unde,
			r.get("cod", 0), cine)
	elif faza == "verificare_oprita":
		text = _t("verificarea %s pentru %s s-a oprit după %s (%s)") % (inc, unde, _durataUrma(r.get("dupa_ms")), cine)
	elif faza == "verificare_zap":
		text = (_t("verificarea %s pentru %s merge mai departe după un zap pe același satelit, la %s de la pornire; "
			"canalul ales pornește la capătul ei (%s)") % (inc, unde, _durataUrma(r.get("dupa_ms")), cine))
	else:
		text = "readucerea antenei: %s" % faza
	return inceput + text


def motorUrma(cerere=None):
	"""GET /api/motor-commands?trace=N: last N rows (default URMA_IMPLICIT, at most URMA_MAX) from motor
	command trace, newest first, each with a sentence for human in "text". File read only, at most
	URMA_CITIRE_MAX bytes from end of each; a broken row is counted in "invalid" and skipped."""
	n = _int((cerere or {}).get("urma"), 1, URMA_MAX) or URMA_IMPLICIT
	cale = os.path.join(_dosarUrma(), FISIER_URMA_MOTOR)
	lista, nevalide, exista = [], 0, False
	for c in (cale + ".1", cale):
		try:
			with open(c, "rb") as f:
				f.seek(0, 2)
				marime = f.tell()
				f.seek(max(0, marime - URMA_CITIRE_MAX))
				date = f.read()
		except (IOError, OSError):
			continue
		exista = True
		linii = date.split(b"\n")
		if marime > URMA_CITIRE_MAX:
			linii = linii[1:]    # first row can be truncated by reading from the end
		for linie in linii:
			linie = linie.strip()
			if not linie:
				continue
			try:
				r = json.loads(linie.decode("utf-8", "replace"))
			except ValueError:
				r = None
			if isinstance(r, dict) and "eveniment" in r:
				lista.append(r)
			else:
				nevalide += 1
	lista = lista[-n:]
	lista.reverse()
	for r in lista:
		r["text"] = _textUrma(r)
	return {"result": True, "fisier": cale, "exista": exista, "randuri": lista, "nevalide": nevalide,
		"pierdute": sum(_int(r.get("pierdute"), 0) or 0 for r in lista)}


def _intrebareMotor(c, actiune, pozitie):
	try:
		return c.confirmare(ACTIUNI_CU_INTREBARE[actiune], int(pozitie) if actiune == "memoreaza" else None)
	except (TypeError, ValueError):
		return None


# ================================================================== Antenna position
def _locul():
	from Components import HdsLocul
	return HdsLocul


def _grade(text, maxim):
	""""44.426" or "-8.61" -> float in [-maximum, maximum], otherwise None"""
	try:
		x = float(str(text).strip().replace(",", "."))
	except (TypeError, ValueError):
		return None
	if x != x or not -maxim <= x <= maxim:
		return None
	return x


MESAJ_COORDONATE = N_("Latitudinea se scrie între -90 și 90, longitudinea între -180 și 180 (grade, cu virgulă sau "
	"punct).")


def _loculInternet():
	from Components import HdsLoculInternet
	return HdsLoculInternet


def _stareInternet():
	"""internet search status (same as on TV) and if the receiver has a route to the internet (read locally,
	without any connection)"""
	I = _loculInternet()
	L = _locul()
	st = I.CAUTARE.stare()
	st["retea"] = bool(I.retea())
	# LOC2: location via internet is the default; "automatic" = page finds it itself on opening (and with VPN on receiver:
	# request goes out directly, LOC3), "type" = text
	st["automat"] = bool(L.automat())
	st["fel"] = I.textFel()
	if st["stare"] == I.GASIT and st.get("scris"):
		st["mesaj_scris"] = _t("Locul antenei este acum: %s") % L.textLoc()
	return st


def loculDate(cerere=None):
	"""GET /api/location[?country=RO]: current location, countries and (with country=) cities of the country, from the table in
	the image (no internet request), plus internet search status (internet.network says if the page shows the option)"""
	L = _locul()
	# everyone (LOC1, 0.8.0): country names in menu language, in their order; "default" = country chosen last time or
	# country of menu language (page no longer starts on Romania for everyone)
	tari = L.tariAfisate()
	rez = {"result": True, "locul": L.stare(), "tari": [[cod, nume] for cod, nume in tari], "sursa_date": L.ATRIBUIRE,
		"implicita": L.taraImplicita()}
	rez["sursa_text"] = _t(_loculInternet().NOTA_SURSA) % L.ATRIBUIRE
	rez["internet"] = _stareInternet()
	tara = (cerere or {}).get("tara", "")
	if tara:
		if tara not in dict(tari):
			return {"result": False, "message": _t("Țara nu e în tabel.")}
		rez["tara"] = tara
		# fourth field: coordinates written as on TV (city list from Screens/HdsLocul.py), in menu language; page
		# no longer writes them itself LOC2:
		# thousands of cities in a large country, so coordinate language is found only once (textCoordonateLista)
		orase = L.orase(tara)
		rez["orase"] = [[nume, lat / 1000.0, lon / 1000.0, text]
			for (nume, lat, lon), text in zip(orase, L.textCoordonateLista(orase))]
	return rez


def loculInternetPorneste(cerere=None):
	"""POST /api/location-internet: starts search; found location is written automatically, with or without motor (ANT0712A, like
	on TV). Without route to internet, no request departs (status says why). With alone=1 (page just opened) only
	while location is the one via internet (with VPN on receiver request goes out directly); without it (button) location
	reverts to the one via internet."""
	I = _loculInternet()
	L = _locul()
	if (cerere or {}).get("singur"):
		if L.automat():
			I.CAUTARE.porneste(scrie=True)
	else:
		L.alegeInternet()
		I.CAUTARE.porneste(scrie=True, la_cerere=True)
	return {"result": True, "internet": _stareInternet(), "locul": L.stare()}


def loculInternetStare(cerere=None):
	"""GET /api/location-internet-state: search status (page asks it while searching) and current location"""
	return {"result": True, "internet": _stareInternet(), "locul": _locul().stare()}


def loculSeteaza(cerere):
	"""POST /api/location-set: country= and city= (from table), lat= and lon= (degrees, north and east positive)
	or internet= (sign of location found via internet; pages up to 0.8.0). Same HdsLocul.set as on TV: unique location,
	copies in Tuner settings, settings, kernel."""
	L = _locul()
	info = ""
	if cerere.get("renunta_internet"):
		ok = _loculInternet().CAUTARE.renunta(str(cerere["renunta_internet"]))
		return {"result": ok, "message": "", "locul": L.stare()}
	elif cerere.get("internet"):
		# Only the location shown on the page (its marker), as long as it is still valid.
		ok, text = _loculInternet().CAUTARE.foloseste(str(cerere.get("internet")))
	elif cerere.get("tara") or cerere.get("oras"):
		tara, oras = cerere.get("tara", ""), cerere.get("oras", "")
		loc = L.gasesteOras(tara, oras)
		if loc is None:
			return {"result": False, "message": _t(L.MESAJ_ORAS), "locul": L.stare()}
		ok, text = L.seteaza(loc[0], loc[1], tara, oras, L.SURSA_TABEL)
	else:
		lat, lon = _grade(cerere.get("lat"), 90), _grade(cerere.get("lon"), 180)
		if lat is None or lon is None:
			return {"result": False, "message": _t(MESAJ_COORDONATE), "locul": L.stare()}
		lat_mii, lon_mii = int(round(lat * 1000)), int(round(lon * 1000))
		# as on TV (Screens/HdsLocul.py, ANT0712A): far from country, with a close variant, without question;
		# variant saves itself only when proven (HdsLocul.locScris), and info row comes after "Antenna position
		# is now". variant=written (old pages from cache, after "No") writes what was written, without row.
		if cerere.get("varianta", "") == "scris":
			info = ""
		else:
			lat_mii, lon_mii, info = L.locScris(lat_mii, lon_mii)
		ok, text = L.seteaza(lat_mii, lon_mii, "", "", L.SURSA_MANA)
	if ok:
		text = _t("Locul antenei este acum: %s") % L.textLoc()
		if info:
			text = "%s %s" % (text, info)
	return {"result": bool(ok), "message": text or "", "locul": L.stare()}


# ================================================================== routes
def _restulCaii(request):
	"""The first segment after /antenna/ ("lnb", "signal") or "". On an isLeaf resource, Twisted leaves the rest of the address in
	request.postpath; request.path remains the fallback."""
	rest = getattr(request, "postpath", None)
	if rest:
		primul = rest[0]
		return primul.decode("utf-8", "replace") if isinstance(primul, bytes) else str(primul)
	cale = getattr(request, "path", None)
	if isinstance(cale, bytes):
		cale = cale.decode("utf-8", "replace")
	if isinstance(cale, str) and cale.startswith("/antenna/"):
		return cale[len("/antenna/"):].split("/")[0]
	return ""


def rute(baza, resource, NOT_DONE_YET, pagina_antena=None):
	"""Resources: (routes under /api, page resource /antenna). `baza` is HdsJsonResource from plugin.py: each request passes through
	the same gate as the rest of the interface. `pagina_antena` is the /antenna page resource from scanare_web.py, which receives
	everything that is not /antenna/lnb or /antenna/semnal. /motor page remains resource from plugin.py, which calls
	paginaMotor() from here."""

	class _Citire(baza):
		"""GET, read-only: with cookie or token. `lucru(cerere)` returns JSON body."""

		def render_GET(self, request):
			cerere, eroare = argumente(request)
			if eroare:
				return self._eroare(request, eroare)
			try:
				corp = self.lucru(cerere)
			except Exception as e:
				_jurnal("%s: %s" % (self.__class__.__name__, e))
				return self._eroare(request, _t("Eroare pe receptor: %s") % e, 500)
			return self._raspunde(request, corp)

	class _Comanda(baza):
		"""POST, changes something (moves motor, tunes tuner, writes settings): only from receiver page, with
		associated browser cookie, same origin and CSRF header (_checkAccess with schimbaCeva). With ?token=,
		refuse: these commands need the page, with its questions and guard. GET = 405."""
		schimbaCeva = True

		def render_POST(self, request):
			cerere, eroare = argumente(request)
			if eroare:
				return self._eroare(request, eroare)
			try:
				corp = self.lucru(cerere)
			except Exception as e:
				_jurnal("%s: %s" % (self.__class__.__name__, e))
				return self._eroare(request, _t("Eroare pe receptor: %s") % e, 500)
			return self._raspunde(request, corp)

		def render_GET(self, request):
			request.setHeader(b"allow", b"POST")
			return self._eroare(request, _t("Comanda se trimite cu POST, din pagina receptorului."), 405)

	class _CitireCuFormular(baza):
		"""POST without any changes (LNB plan, with all draft fields in body): same gate, no CSRF."""

		def render_POST(self, request):
			cerere, eroare = argumente(request)
			if eroare:
				return self._eroare(request, eroare)
			try:
				corp = self.lucru(cerere)
			except Exception as e:
				_jurnal("%s: %s" % (self.__class__.__name__, e))
				return self._eroare(request, _t("Eroare pe receptor: %s") % e, 500)
			return self._raspunde(request, corp)

	# ---- LNB configuration
	class LnbResource(_Citire):
		"""GET /api/lnb[?slot=N]: the tuner, LNBs, selections, and application status."""
		def lucru(self, cerere):
			return lnbDate(cerere.get("slot"))

	class UnicableResource(_Citire):
		def lucru(self, cerere):
			return unicableDate(cerere)

	class UnicableSeteazaResource(_Comanda):
		def lucru(self, cerere):
			return unicableSeteaza(cerere)

		def render_POST(self, request):
			global _UNICABLE_LUCRU
			session, service, stopped, martor = None, None, False, None
			cerere, error = argumente(request)
			if error:
				return self._eroare(request, error)
			if _UNICABLE_LUCRU is not None:
				return self._eroare(request, _t("Se aplică setările Unicable. Încearcă din nou."))
			try:
				plan = _unicablePlan(cerere)
				if not plan["result"]:
					return self._raspunde(request, plan)
				session = _sesiune()
				service = session.nav.getCurrentlyPlayingServiceOrGroup() if session is not None else None
				martor = _unicableMartor(session)
				expected = plan["apply"].instantaneu(plan["cfg"])[0]
				from enigma import eTimer
				timer = eTimer()
				def finish():
					global _UNICABLE_LUCRU
					code = 200
					try:
						if (not _unicableMartorValabil(session, martor)
								or (session is not None and session.nav.getCurrentlyPlayingServiceOrGroup() is not None)):
							body = {"result": False, "message": _t("Canalul s-a schimbat. Alege din nou.")}
						else:
							body = unicableSeteaza(cerere, expected)
					except Exception as error:
						_jurnal("Unicable: %s" % error)
						body = {"result": False, "message": _t("Eroare pe receptor: %s") % error}
						code = 500
					finally:
						try:
							_unicableResume(session, service, plan["apply"], martor)
						except Exception as error:
							_jurnal("Unicable, pornirea canalului: %s" % error)
						finally:
							_unicableMartorOpreste(martor)
							_UNICABLE_LUCRU = None
					try:
						if not getattr(request, "finished", False) and not getattr(request, "_disconnected", False):
							payload = self._raspunde(request, body, code)
							request.write(payload)
							request.finish()
					except Exception as error:
						_jurnal("Unicable, raspunsul paginii: %s" % error)
				try:
					timer.callback.append(finish)
					connection = None
				except AttributeError:
					connection = timer.timeout.connect(finish)
				_UNICABLE_LUCRU = (timer, connection)
				if service is not None:
					stopped = True
					session.nav.stopService()
				timer.start(plan["apply"].MS_ELIBERARE_CANAL, True)
				return NOT_DONE_YET
			except Exception as error:
				_UNICABLE_LUCRU = None
				if stopped:
					try:
						_unicableResume(session, service, plan["apply"], martor)
					except Exception as resume_error:
						_jurnal("Unicable, pornirea canalului: %s" % resume_error)
				_unicableMartorOpreste(martor)
				_jurnal("Unicable: %s" % error)
				return self._eroare(request, _t("Eroare pe receptor: %s") % error, 500)

	class LnbPlanResource(_CitireCuFormular):
		"""POST /api/lnb-plan: what would change (or, with just=test, "Calculation test" for the draft). Writes nothing."""
		def lucru(self, cerere):
			return lnbPlan(cerere)

	class LnbAplicaResource(_Comanda):
		"""POST /api/lnb-apply: applies the plan seen in preview (marker=), with test and 60s prompt."""
		def lucru(self, cerere):
			return lnbAplica(cerere)

	class LnbRaspunsResource(_Comanda):
		"""POST /api/lnb-response?raspuns=pastrez|revin."""
		def lucru(self, cerere):
			return lnbRaspuns(cerere)

	class LnbStareResource(_Citire):
		"""GET /api/lnb-state: test, prompt, and remaining seconds."""
		def lucru(self, cerere):
			st = stareAplicare()
			st["result"] = True
			return st

	# ---- Signal finder
	class SemnalResource(_Citire):
		"""GET /api/find-signal: tuners, satellites, start transponder, lists, and measurement status."""
		def lucru(self, cerere):
			return semnalDate()

	class SemnalTranspondereResource(_Citire):
		"""GET /api/find-signal-transponders?slot=&pos=: satellite transponders."""
		def lucru(self, cerere):
			return semnalTranspondere(cerere)

	class SemnalStareResource(_Citire):
		"""GET /api/find-signal-state: level, quality, BER, lock, verdict (and keeps measurement running)."""
		def lucru(self, cerere):
			return semnalStare()

	class SemnalInstrumenteResource(_Comanda):
		def lucru(self, cerere):
			return semnalInstrumente(cerere)

	class SemnalPornesteResource(_Comanda):
		"""POST /api/find-signal-start: measures the chosen transponder."""
		def lucru(self, cerere):
			return semnalPorneste(cerere)

	class SemnalReacordeazaResource(_Comanda):
		"""POST /api/find-signal-retune."""
		def lucru(self, cerere):
			return semnalReacordeaza(cerere)

	class SemnalOpresteResource(_Comanda):
		"""POST /api/find-signal-stop."""
		def lucru(self, cerere):
			return semnalOpreste(cerere)

	# ---- Antenna rotation: commands (display remains /api/motor, in plugin.py)
	class MotorComenziResource(_Citire):
		"""GET /api/motor-commands: tuners with motor, satellites, USALS position, command state; with ?trace=N, last
		N rows from motor command trace (motorUrma)."""
		def lucru(self, cerere):
			if cerere.get("urma") is not None:
				return motorUrma(cerere)
			return motorDate(cerere)

	class MotorComandaResource(_Comanda):
		"""POST /api/motor-command?action=...: a motor command."""
		def lucru(self, cerere):
			return motorComanda(cerere)

	# ---- Antenna position
	class LoculResource(_Citire):
		"""GET /api/location[?country=RO]: antenna location, countries, and cities of a country."""
		def lucru(self, cerere):
			return loculDate(cerere)

	class LoculSeteazaResource(_Comanda):
		"""POST /api/location-set: location from table (country, city), written (lat, lon), or found via internet (internet)."""
		def lucru(self, cerere):
			return loculSeteaza(cerere)

	class LoculInternetResource(_Comanda):
		"""POST /api/location-internet: starts location search via internet (only from connected browser: no request
		to the internet leaves with ?token=)."""
		def lucru(self, cerere):
			return loculInternetPorneste(cerere)

	class LoculInternetStareResource(_Citire):
		"""GET /api/location-internet-state: status of location search via internet."""
		def lucru(self, cerere):
			return loculInternetStare(cerere)

	# ---- pages
	class PaginaAntena(resource.Resource):
		"""GET /antenna[/...]: /antenna/lnb, /antenna/signal, and /antenna/location are the pages from here; the rest is the page from
		scanare_web.py."""
		isLeaf = True

		def render_GET(self, request):
			cale = _restulCaii(request)
			if cale == "lnb":
				return paginaLnb(request)
			if cale == "signal":
				return paginaSemnal(request)
			if cale == "location":
				return paginaLocul(request)
			if cale in ("semnal", "locul"):
				request.setResponseCode(404)
				return b""
			if pagina_antena is not None:
				return pagina_antena.render(request)
			return paginaLnb(request)

	api = {
		b"lnb": LnbResource(),
		b"unicable": UnicableResource(),
		b"unicable-set": UnicableSeteazaResource(),
		b"lnb-plan": LnbPlanResource(),
		b"lnb-apply": LnbAplicaResource(),
		b"lnb-response": LnbRaspunsResource(),
		b"lnb-state": LnbStareResource(),
		b"find-signal": SemnalResource(),
		b"find-signal-transponders": SemnalTranspondereResource(),
		b"find-signal-state": SemnalStareResource(),
		b"find-signal-display": SemnalInstrumenteResource(),
		b"find-signal-start": SemnalPornesteResource(),
		b"find-signal-retune": SemnalReacordeazaResource(),
		b"find-signal-stop": SemnalOpresteResource(),
		b"motor-commands": MotorComenziResource(),
		b"motor-command": MotorComandaResource(),
		b"location": LoculResource(),
		b"location-set": LoculSeteazaResource(),
		b"location-internet": LoculInternetResource(),
		b"location-internet-state": LoculInternetStareResource(),
	}
	return api, PaginaAntena()


# ================================================================== pages
def _pagina(request, sablon):
	"""Same gate as /antenna and /screens: local network, then ?token= or associated browser cookie; an unconnected browser
	receives the pairing page. Pages issue commands, so with cookie they receive the CSRF token; with ?token= the page
	only displays (commands require connected browser)."""
	P = _plugin()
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
	return sablon.replace("__STIL_COMUN__", P._STIL_COMUN).replace("__CONFIG__", config_pagina).replace(
		"__MENIU_ANTENA__", subsolMeniu()).encode("utf-8", "replace")


def paginaLnb(request):
	return _pagina(request, _traducePagina(PAGINA_LNB))


def paginaSemnal(request):
	return _pagina(request, _traducePagina(PAGINA_SEMNAL))


def paginaMotor(request):
	return _pagina(request, _traducePagina(PAGINA_MOTOR))


def paginaLocul(request):
	return _pagina(request, _traducePagina(PAGINA_LOCUL))


# ------------------------------------------------------------------ what the three pages have in
# common General style (_COMMON_STYLE) comes from plugin.py on request (__COMMON_STYLE__), like scanare_web.py; here
# is only what belongs to these pages. Everything fits on phone (375 px): one column, buttons that move to next
# row, no element wider than screen.
_STIL_PAGINI = """
  main{max-width:760px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 4px;}
  h3{font-size:.95rem;margin:18px 0 6px;color:var(--text-slab);}
  .subtitlu{color:var(--text-slab);font-size:.85rem;margin:0 0 14px;min-height:1.2em;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  .card h2{font-size:1rem;margin:0 0 10px;}
  label.eticheta{display:block;margin:12px 0 4px;color:var(--text-slab);font-size:.9rem;}
  select,input.text{width:100%;min-height:44px;padding:8px 10px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font-size:16px;}
  .bifa{display:flex;gap:10px;align-items:center;min-height:44px;margin-top:8px;cursor:pointer;}
  .bifa input{width:22px;height:22px;flex:none;}
  .nota{color:var(--text-slab);font-size:.85rem;margin:6px 0 0;line-height:1.45;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;}
  .eroare{color:#ffb4a8;}
  .avert{color:#ffd88a;}
  .butoane{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px;}
  .butoane .buton{flex:1 1 140px;}
  .buton{min-height:44px;padding:10px 16px;border-radius:8px;border:none;background:var(--accent);color:#fff;font:inherit;cursor:pointer;}
  .buton.secundar{background:transparent;border:1px solid var(--bordura);color:var(--text);}
  .buton.rosu{background:var(--rosu);}
  .buton[disabled]{opacity:.5;cursor:default;}
  .linie{display:flex;justify-content:space-between;gap:12px;padding:6px 0;border-bottom:1px solid var(--bordura);font-size:.92rem;}
  .linie:last-child{border-bottom:none;}
  .linie span:first-child{color:var(--text-slab);flex:none;}
  .linie span:last-child{text-align:right;overflow-wrap:anywhere;min-width:0;}
  .intrebare{margin:12px 0 0;padding:12px;border:1px solid var(--galben);border-radius:8px;line-height:1.45;white-space:pre-line;}
  .ascuns{display:none !important;}
  ul.lista{margin:8px 0 0;padding-left:20px;line-height:1.5;}
  ul.cod{margin:8px 0 0;padding-left:0;list-style:none;font-family:ui-monospace,Consolas,monospace;font-size:.8rem;line-height:1.5;overflow-wrap:anywhere;}
  details{margin-top:10px;} summary{cursor:pointer;color:var(--text-slab);min-height:32px;}
  .doua{display:grid;grid-template-columns:1fr 1fr;gap:8px;}
  .doua > div{min-width:0;}
  footer{margin:16px 0 0;color:var(--text-slab);font-size:.85rem;display:flex;flex-wrap:wrap;gap:8px 18px;}
"""

# Links in the footer of the three pages: same locations as in the panel footer.
_SUBSOL = "<footer>__MENIU_ANTENA__</footer>"


def subsolMeniu():
	"""Antenna links in TV order, without a separate list."""
	from html import escape
	try:
		from .meniu_web import sectiune
	except ImportError:
		return ""
	g = sectiune("hds_antena") or {}
	noduri = [g] + g.get("copii", [])
	return "\n".join('<a href="%s">%s</a>' % (escape(c["web"], quote=True), escape(c["text"]))
		for c in noduri if c.get("web"))

# JavaScript helpers for pages (same as in /antenna page): address with token in token mode, request with CSRF
# header and keepalive on page close, elements created only with textContent (no text coming from the receiver
# enters as HTML).
_JS_COMUN = """
var CFG = __CONFIG__;
function $(id){ return document.getElementById(id); }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
function cerere(cale, metoda, date, laInchidere){
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  if(date){
    optiuni.headers["Content-Type"] = "application/x-www-form-urlencoded";
    optiuni.body = date.toString();
  }
  if(laInchidere){ optiuni.keepalive = true; }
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
function optiuni(select, lista, ales){
  goleste(select);
  lista.forEach(function(x){
    var o = el("option", "", x[1]);
    o.value = String(x[0]);
    if(String(x[0]) === String(ales)){ o.selected = true; }
    select.appendChild(o);
  });
}
function buton(text, clasa, apasare){
  var b = el("button", "buton" + (clasa ? " " + clasa : ""), text);
  b.type = "button";
  b.addEventListener("click", apasare);
  return b;
}
function secunde(s){
  s = Math.max(0, Math.round(s));
  return s < 60 ? s + " s" : Math.floor(s / 60) + " min " + (s % 60) + " s";
}
// o intrebare in pagina (pe telefon, fara ferestre ale browserului): „Nu” e alegerea pregatita
function intreaba(cutie, text, textDa, textNu, laDa, laNu){
  goleste(cutie);
  cutie.appendChild(el("div", "", text));
  var nu = buton(textNu || "Nu", "secundar", function(){ arata(cutie, false); if(laNu){ laNu(); } });
  var da = buton(textDa || "Da", "", function(){ arata(cutie, false); laDa(); });
  var rand = el("div", "butoane");
  rand.appendChild(nu);
  rand.appendChild(da);
  cutie.appendChild(rand);
  arata(cutie, true);
  cutie.scrollIntoView({block: "nearest"});
  nu.focus();
}
Array.prototype.forEach.call(document.querySelectorAll("footer a"), function(a){
  a.href = adresa(a.getAttribute("href"));
});
"""


# ------------------------------------------------------------------ Antenna position
# Same table and same save function as the screen on TV (Screens/HdsLocul.py): Components/HdsLocul.py.
PAGINA_LOCUL = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Locul antenei</title>
<style>__STIL_COMUN__""" + _STIL_PAGINI + """
  #acum{font-size:1.05rem;}
</style>
</head>
<body>
<main>
<h1>Locul antenei</h1>
<p class="subtitlu">Motorul USALS calculează unghiul spre fiecare satelit din locul tău. Același loc ca pe televizor.</p>
<div class="card">
  <h2>Acum</h2>
  <p class="mesaj" id="acum">Se încarcă...</p>
</div>
<div class="card ascuns" id="cardInternet">
  <h2>Află locul după internet</h2>
  <p class="nota" id="felInternet"></p>
  <div class="butoane"><button type="button" class="buton" id="cautaInternet">Află locul după internet</button></div>
  <p class="mesaj" id="mesajInternet" role="status"></p>
  <div class="intrebare ascuns" id="intrebareInternet"></div>
  <p class="nota">Orașul după adresa de internet: <a href="https://db-ip.com" target="_blank" rel="noopener noreferrer">IP Geolocation by DB-IP</a>, licența CC BY 4.0. Serverul nu păstrează adresa de internet.</p>
</div>
<p class="nota avert ascuns" id="faraInternet">Receptorul nu are internet acum: alege țara și orașul din listă.</p>
<div class="card" id="cardOras">
  <h2>Țara și orașul</h2>
  <label class="eticheta" for="cautaTara">Caută țara</label>
  <input class="text" id="cautaTara" autocomplete="off" placeholder="Scrie primele litere">
  <label class="eticheta" for="tara">Țara</label>
  <select id="tara"></select>
  <label class="eticheta" for="cautaOras">Caută orașul</label>
  <input class="text" id="cautaOras" autocomplete="off" placeholder="Scrie primele litere">
  <label class="eticheta" for="oras">Orașul</label>
  <select id="oras"></select>
  <p class="nota">Alege orașul cel mai apropiat: câțiva kilometri nu contează pentru unghiul antenei.</p>
  <div class="butoane"><button type="button" class="buton" id="salveazaOras">Salvează locul</button></div>
</div>
<div class="card">
  <h2>Coordonatele scrise de mână</h2>
  <div class="doua">
    <div><label class="eticheta" for="lon">Longitudinea (grade, est +)</label><input class="text" id="lon" inputmode="decimal"></div>
    <div><label class="eticheta" for="lat">Latitudinea (grade, nord +)</label><input class="text" id="lat" inputmode="decimal"></div>
  </div>
  <p class="nota">Cu virgulă sau punct, de exemplu 26,103 și 44,426 (ordinea din Setările tunerului: întâi longitudinea). Vestul și sudul se scriu cu minus.</p>
  <div class="butoane"><button type="button" class="buton secundar" id="salveazaMana">Salvează coordonatele</button></div>
  <div class="intrebare ascuns" id="intrebareMana"></div>
</div>
<p class="mesaj" id="mesaj" role="status"></p>
<p class="nota" id="sursa"></p>
""" + _SUBSOL + """
</main>
<script>""" + _JS_COMUN + """
var S = {tari: [], orase: [], ultim: null, propunere: null};
var IMPLICIT = {RO: "București", MD: "Chișinău"};
// cautarea dupa litere (LOC1, 0.8.0: toata lumea, ~245 de tari): fara semne si fara spatii, ca "sao" sa gaseasca "São Paulo"
// literele fara descompunere (ø, ł, đ, ı, æ, œ, þ, ð, ß) trec in literele de baza, ca in HdsLocul.faraSemne
var LIGATURI = {"ß": "ss", "æ": "ae", "œ": "oe", "ø": "o", "ł": "l", "đ": "d", "ð": "d", "ı": "i", "þ": "th"};
function faraSemne(t){
  return String(t || "").toLowerCase().replace(/[ßæœøłđðıþ]/g, function(c){ return LIGATURI[c]; }).normalize("NFD")
    .replace(/[\\u0300-\\u036f]/g, "").replace(/[^0-9a-z\\u0370-\\u03ff\\u0400-\\u04ff\\u0590-\\u06ff]/g, "");
}
// ca pe televizor (HdsLocul.filtreaza): intai numele care incep cu literele (sau au un cuvant care incepe cu ele), apoi restul;
// `i` = coloana numelui (tarile: 1, numele aratat; orasele: 0, numele fara coordonate)
function filtru(lista, text, i){
  const c = faraSemne(text);
  if (!c) return lista;
  // intai numele care incep cu literele, apoi cele cu un cuvant care incepe cu ele, apoi restul (LOC2: mii de locuri pe tara)
  const intai = [], cuvinte = [], apoi = [];
  lista.forEach(function(x){
    const n = String(x[i]), f = faraSemne(n);
    if (f.indexOf(c) < 0) return;
    if (f.indexOf(c) === 0){ intai.push(x); return; }
    const cuvant = n.replace(/-/g, " ").split(/\\s+/).some(function(w){ return faraSemne(w).indexOf(c) === 0; });
    (cuvant ? cuvinte : apoi).push(x);
  });
  return intai.concat(cuvinte, apoi);
}
function arataTari(ales){
  const lista = filtru(S.tari, $("cautaTara").value, 1);
  optiuni($("tara"), lista, ales);
  return lista;
}
function arataOrase(ales){
  const lista = filtru(S.orase, $("cautaOras").value, 0);
  optiuni($("oras"), lista, ales);
  // cu literele scrise, primul oras potrivit e cel ales (Salvează locul ia orasul vazut)
  if (lista.length && !lista.some(function(o){ return o[0] === $("oras").value; })) $("oras").value = lista[0][0];
}
function arataLocul(l){
  const acum = $("acum");
  S.ultim = l.stabilit + "|" + l.text;
  acum.textContent = l.stabilit ? l.text : "Nestabilit. Până îl alegi, motorul USALS nu rotește antena spre niciun satelit; pașii, pozițiile memorate și limitele merg.";
  acum.classList.toggle("avert", !l.stabilit);
  // cifrele pe care omul le scrie acum in campuri nu se schimba sub degete
  const a = document.activeElement;
  if (l.stabilit && a !== $("lat") && a !== $("lon")){ $("lat").value = String(l.lat).replace(".", ","); $("lon").value = String(l.lon).replace(".", ","); }
}
function incarcaOrase(tara, ales){
  return cerere("/api/location?tara=" + encodeURIComponent(tara)).then(function(d){
    if (!d.result){ mesaj($("mesaj"), d.message, true); return; }
    // coordonatele vin scrise de receptor, ca pe televizor (literele si separatorul limbii meniului)
    S.orase = d.orase.map(o => [o[0], o[0] + "  (" + (o[3] || "") + ")"]);
    $("cautaOras").value = "";
    arataOrase(ales);
  }).catch(function(){ mesaj($("mesaj"), "Receptorul nu răspunde.", true); });
}
function trimite(p){
  mesaj($("mesaj"), "Se salvează...");
  cerere("/api/location-set", "POST", p).then(function(d){
    // ANT0712A: coordonatele departe de tara nu mai intreaba; randul de informatie vine in d.message, ca pe televizor
    mesaj($("mesaj"), d.message, !d.result);
    if (d.locul) arataLocul(d.locul);
  }).catch(function(){ mesaj($("mesaj"), "Receptorul nu răspunde.", true); });
}
// locul dupa internet: cardul apare numai cand receptorul are ruta spre internet; fara ea, lista ca pana acum
function arataInternet(i){
  const are = !!(i && i.retea);
  arata($("cardInternet"), are);
  arata($("faraInternet"), !are);
  // felul locului (LOC2): se afla singur dupa internet sau l-a ales omul; textul vine tradus de la receptor
  if (i && i.fel) $("felInternet").textContent = i.fel;
}
function cautareCazuta(){
  $("cautaInternet").disabled = false;
  mesaj($("mesajInternet"), "Receptorul nu răspunde.", true);
}
function urmaresteInternet(d){
  if (!d.result){ $("cautaInternet").disabled = false; mesaj($("mesajInternet"), d.message, true); return; }
  const i = d.internet;
  if (i.stare === "lucreaza"){
    mesaj($("mesajInternet"), i.mesaj);
    setTimeout(function(){ cerere("/api/location-internet-state").then(urmaresteInternet).catch(cautareCazuta); }, 700);
    return;
  }
  $("cautaInternet").disabled = !CFG.csrf;
  arataInternet(i);
  if (i.stare === "gasit" && i.gasit){
    // Locul gasit e deja scris, cu sau fara motor (ANT0712A: fara intrebare).
    // scris null: omul a ales intre timp singur locul, care ramane al lui (fara mesaj)
    mesaj($("mesajInternet"), i.scris ? (i.mesaj_scris || "") : (i.mesaj_scris || ""), i.scris === false);
    if (d.locul) locSchimbat(d.locul);
    return;
  }
  if (d.locul) arataLocul(d.locul);
  // fara internet, serverul nu raspunde, raspuns stricat: mesajul; locul ramane cel de pana acum
  if (i.stare === "nimic") return;
  mesaj($("mesajInternet"), i.mesaj, true);
  if (i.stare === "fara_retea"){ mesaj($("mesaj"), i.mesaj, true); }
}
function cautaInternet(singur){
  $("cautaInternet").disabled = true;
  mesaj($("mesajInternet"), "Se caută...");
  const p = new URLSearchParams();
  if (singur) p.set("singur", "1");
  cerere("/api/location-internet", "POST", p).then(urmaresteInternet).catch(cautareCazuta);
}
$("cautaInternet").addEventListener("click", function(){ cautaInternet(false); });
$("tara").addEventListener("change", function(){ incarcaOrase(this.value, IMPLICIT[this.value] || ""); });
// literele scrise strang lista; cand tara aleasa iese din lista, se trece pe prima potrivita si i se incarca orasele
$("cautaTara").addEventListener("input", function(){
  const inainte = $("tara").value;
  const lista = arataTari(inainte);
  if (lista.length && !lista.some(function(t){ return t[0] === inainte; })){
    $("tara").value = lista[0][0];
    incarcaOrase(lista[0][0], IMPLICIT[lista[0][0]] || "");
  }
});
$("cautaOras").addEventListener("input", function(){ arataOrase($("oras").value); });
$("salveazaOras").addEventListener("click", function(){
  if (!$("oras").value) return;
  const p = new URLSearchParams();
  p.set("tara", $("tara").value);
  p.set("oras", $("oras").value);
  trimite(p);
});
$("salveazaMana").addEventListener("click", function(){
  const p = new URLSearchParams();
  p.set("lat", $("lat").value.trim());
  p.set("lon", $("lon").value.trim());
  trimite(p);
});
// locul schimbat din alta parte (televizorul, alt browser): "Acum" si listele se refac singure, fara sa re-incarci pagina
function locSchimbat(l){
  arataLocul(l);
  const a = document.activeElement;
  if (l.tara && a !== $("tara") && a !== $("oras") && a !== $("cautaTara") && a !== $("cautaOras")
      && S.tari.some(function(t){ return t[0] === l.tara; })){
    $("cautaTara").value = "";
    arataTari(l.tara);
    incarcaOrase(l.tara, l.oras || IMPLICIT[l.tara] || "");
  }
}
function urmaresteLocul(){
  setTimeout(function(){
    if (document.hidden){ urmaresteLocul(); return; }
    cerere("/api/location").then(function(d){
      if (d.result && d.locul && S.ultim !== d.locul.stabilit + "|" + d.locul.text) locSchimbat(d.locul);
    }).catch(function(){}).then(urmaresteLocul);
  }, 3000);
}
cerere("/api/location").then(function(d){
  if (!d.result){ mesaj($("mesaj"), d.message, true); return; }
  S.tari = d.tari;
  arataLocul(d.locul);
  $("sursa").textContent = d.sursa_text || ("Coordonatele orașelor: " + d.sursa_date + ".");
  arataInternet(d.internet);
  // tara de data trecuta, altfel tara limbii meniului (d.implicita), altfel prima din lista
  const tara = d.locul.tara || d.implicita || (d.tari[0] || [""])[0];
  arataTari(tara);
  incarcaOrase(tara, d.locul.oras || IMPLICIT[tara] || "");
  if (!CFG.csrf){
    $("salveazaOras").disabled = $("salveazaMana").disabled = $("cautaInternet").disabled = true;
    mesaj($("mesaj"), "Locul se schimbă numai dintr-un browser (nu cu cheia pentru scripturi). Aici se vede numai locul de acum.");
  } else if (d.internet && d.internet.automat && d.internet.retea){
    // locul dupa internet e cel implicit (LOC2): pagina abia deschisa il afla din nou, ca ecranul de pe televizor
    cautaInternet(true);
  }
  urmaresteLocul();
}).catch(function(){ mesaj($("acum"), "Receptorul nu răspunde.", true); });
</script>
</body>
</html>
"""


# ------------------------------------------------------------------ LNB configuration
PAGINA_LNB = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Configurare LNB</title>
<style>__STIL_COMUN__""" + _STIL_PAGINI + """
  @media(max-width:520px){ .card{padding:14px;} }
</style>
</head>
<body>
<main>
<h1>Configurare LNB</h1>
<p class="subtitlu" id="subtitlu">Se citesc setările tunerului...</p>

<div class="card ascuns" id="cardSetari">
  <div id="randTuner">
    <label class="eticheta" for="tuner">Tuner</label>
    <select id="tuner"></select>
  </div>
  <div class="linie"><span>Antena</span><span id="antena"></span></div>
  <div id="randLnb">
    <label class="eticheta" for="lnb">LNB</label>
    <select id="lnb"></select>
  </div>
  <div id="campuri"></div>
  <label class="bifa"><input type="checkbox" id="d13v"> Comenzi DiSEqC la 13 V</label>
  <p class="nota" id="ajutor13v"></p>
  <div class="linie"><span>Probă de calcul</span><span id="proba"></span></div>
  <p class="nota" id="ajutorProba"></p>
  <div class="butoane">
    <button type="button" class="buton" id="salveaza">Vezi ce se schimbă</button>
    <button type="button" class="buton secundar" id="renunta">Renunță la schimbări</button>
    <button type="button" class="buton secundar ascuns" id="inainte">Ce era înainte</button>
  </div>
  <div class="intrebare ascuns" id="intrebareLnb"></div>
  <div class="mesaj" id="mesaj" role="status"></div>
</div>

<div class="card ascuns" id="cardPlan">
  <h2 id="titluPlan">Ce se schimbă</h2>
  <p class="mesaj eroare" id="oprire"></p>
  <ul class="lista" id="rezumat"></ul>
  <ul class="lista avert" id="avertismente"></ul>
  <p class="nota" id="notaPlan"></p>
  <details id="cutieDetalii"><summary>Detalii</summary><ul class="cod" id="detalii"></ul></details>
  <div class="butoane">
    <button type="button" class="buton" id="aplica">Aplică</button>
    <button type="button" class="buton secundar" id="inapoiPlan">Înapoi</button>
  </div>
  <div class="mesaj" id="mesajPlan" role="status"></div>
</div>

<div class="card ascuns" id="cardProba">
  <h2 id="titluProba">Verificarea semnalului</h2>
  <p class="mesaj" id="textProba" role="status"></p>
  <div class="intrebare ascuns" id="intrebare"></div>
  <div class="butoane" id="randRevin">
    <button type="button" class="buton rosu" id="revin">Revin la ce era</button>
  </div>
  <div class="mesaj" id="mesajProba" role="status"></div>
</div>

<div class="card ascuns" id="cardUnicable">
  <h2 id="titluUnicable"></h2>
  <p class="nota" id="notaUnicable"></p>
  <div id="campuriUnicable"></div>
  <p class="mesaj" id="mesajUnicable" role="status"></p>
</div>

""" + _SUBSOL + """
</main>
<script>""" + _JS_COMUN + """
var S = {date: null, lnb: "", ciorna: {}, d13v: null, proba: {}, plan: null, ceasProba: null, ceasStare: null,
  fazaVazuta: "", intrebareFacuta: false};

function arataUnicable(d){
  if(!d.result){ mesaj($("mesajUnicable"), d.message, true); return; }
  var card = $("cardUnicable"), fields = $("campuriUnicable");
  arata(card, true);
  $("titluUnicable").textContent = d.title;
  $("notaUnicable").textContent = d.note;
  goleste(fields);
  if(!d.entries.length){
    fields.appendChild(el("p", "nota", d.unavailable));
    var setup = el("a", "buton secundar", d.setup);
    setup.href = "/antenna/tuner";
    fields.appendChild(setup);
  }
  d.entries.forEach(function(entry){
    fields.appendChild(el("h3", "", entry.text));
    if(!entry.active){
      var activate = buton(d.activate, "", function(){ salveazaUnicable(entry, "lof", "unicable"); });
      activate.disabled = !CFG.csrf;
      fields.appendChild(activate);
      return;
    }
    entry.rows.forEach(function(row){
      var choices = row.choices || [];
      if(row.readonly){
        var chosen = choices.filter(function(c){ return String(c[0]) === String(row.value); });
        linie(fields, row.text, chosen.length ? chosen[0][1] : row.value);
        return;
      }
      var label = el("label", "eticheta", row.text);
      var input = el(choices.length ? "select" : "input", choices.length ? "" : "text");
      label.htmlFor = input.id = "unicable-" + entry.slot + "-" + entry.lnb + "-" + row.key;
      fields.appendChild(label);
      if(choices.length){
        optiuni(input, choices, row.value);
        input.onchange = function(){ salveazaUnicable(entry, row.key, input.value); };
      } else {
        input.type = "number";
        input.min = row.min;
        input.max = row.max;
        input.step = 1;
        input.value = row.value;
        var save = buton(d.save, "secundar", function(){
          if(input.reportValidity()){ salveazaUnicable(entry, row.key, input.value); }
        });
        save.disabled = !CFG.csrf;
        fields.appendChild(input);
        fields.appendChild(save);
      }
      input.disabled = !CFG.csrf;
      if(choices.length){ fields.appendChild(input); }
    });
  });
}
function salveazaUnicable(entry, key, value){
  if(areCiorna()){
    mesaj($("mesajUnicable"), "Aplică sau renunță întâi la schimbările LNB-ului.", true);
    incarcaUnicable();
    return;
  }
  var p = new URLSearchParams();
  p.set("slot", entry.slot);
  p.set("lnb", entry.lnb);
  p.set("camp", key);
  p.set("valoare", value);
  Array.prototype.forEach.call($("campuriUnicable").querySelectorAll("input,select,button"), function(x){ x.disabled = true; });
  cerere("/api/unicable-set", "POST", p).then(function(d){
    mesaj($("mesajUnicable"), d.message, !d.result);
    if(d.result){ arataUnicable(d); incarca(); }
    else { incarcaUnicable(); }
  }).catch(function(){
    mesaj($("mesajUnicable"), "Receptorul nu răspunde.", true);
    incarcaUnicable();
  });
}
function incarcaUnicable(){
  return cerere("/api/unicable").then(arataUnicable).catch(function(){
    mesaj($("mesajUnicable"), "Receptorul nu răspunde.", true);
  });
}
incarcaUnicable();

function lnbCurent(){
  var l = (S.date && S.date.lnburi) || [];
  for(var i = 0; i < l.length; i++){ if(l[i].id === S.lnb){ return l[i]; } }
  return l.length ? l[0] : null;
}
function valoare(l, camp){
  var c = S.ciorna[l.id];
  return (c && Object.prototype.hasOwnProperty.call(c, camp)) ? c[camp] : l[camp];
}
function areCiorna(){
  return Object.keys(S.ciorna).length > 0 || (S.d13v !== null && S.d13v !== S.date.model.diseqc13V);
}
function puneCiorna(l, camp, v){
  var c = S.ciorna[l.id] || {};
  if(String(v) === String(l[camp])){ delete c[camp]; } else { c[camp] = v; }
  if(Object.keys(c).length){ S.ciorna[l.id] = c; } else { delete S.ciorna[l.id]; }
  schimbat();
}
function parametri(){
  var p = new URLSearchParams();
  p.set("slot", String(S.date.slot));
  (S.date.lnburi || []).forEach(function(l){
    var c = S.ciorna[l.id];
    if(!c){ return; }
    Object.keys(c).forEach(function(camp){
      var v = c[camp];
      p.set("l_" + l.cheie + "_" + camp, v === true ? "1" : (v === false ? "0" : String(v)));
    });
  });
  Object.keys(S.ciorna.intrari || {}).forEach(function(u){ p.set("sat_" + u, S.ciorna.intrari[u]); });
  if(S.d13v !== null && S.d13v !== S.date.model.diseqc13V){ p.set("diseqc13v", S.d13v ? "1" : "0"); }
  return p;
}

function camp(parinte, eticheta, control, ajutor){
  var id = "c" + Math.random().toString(36).slice(2);
  var l = el("label", "eticheta", eticheta);
  l.htmlFor = id;
  control.id = id;
  parinte.appendChild(l);
  parinte.appendChild(control);
  if(ajutor){ parinte.appendChild(el("p", "nota", ajutor)); }
}
function citit(parinte, eticheta, text){
  linie(parinte, eticheta, text || "-");
}
function alegere(parinte, eticheta, l, nume, lista, ajutor){
  var s = el("select");
  optiuni(s, lista, valoare(l, nume));
  s.addEventListener("change", function(){ puneCiorna(l, nume, s.value); deseneazaCampuri(); });
  camp(parinte, eticheta, s, ajutor);
}
function numar(parinte, eticheta, l, nume, ajutor){
  var i = el("input", "text");
  i.inputMode = "numeric";
  i.value = String(valoare(l, nume));
  i.addEventListener("input", function(){
    var t = i.value.trim();
    puneCiorna(l, nume, /^[0-9]+$/.test(t) ? parseInt(t, 10) : t);
  });
  camp(parinte, eticheta, i, ajutor);
}
function deseneazaCampuri(){
  var c = $("campuri");
  goleste(c);
  var l = lnbCurent();
  if(!l){ return; }
  var a = S.date.ajutor, v = l.voie;
  if(v.tip){
    var tip = valoare(l, "tip");
    var ajutorTip = (S.date.model.simplu && tip !== S.date.tipuri.universal) ? a.tip_simplu : a.tip;
    alegere(c, "Tipul LNB-ului", l, "tip", l.alegeri.tip, ajutorTip);
    if(tip === "banda_c_bandstacked"){ c.appendChild(el("p", "nota", a.bandstacked)); }
    if(tip === "banda_c_5150_5750"){ c.appendChild(el("p", "nota", a.circular)); }
    if(tip === S.date.tipuri.personalizat){
      var d = el("div", "doua");
      var j = el("div"), s = el("div");
      numar(j, "Oscilator jos (MHz)", l, "lofl");
      numar(s, "Oscilator sus (MHz)", l, "lofh");
      d.appendChild(j); d.appendChild(s);
      c.appendChild(d);
      c.appendChild(el("p", "nota", a.lof));
      numar(c, "Prag de bandă (MHz)", l, "prag", a.prag);
    }
  } else {
    citit(c, "Tipul LNB-ului", l.tip_text);
    c.appendChild(el("p", "nota", l.tip === "unicable" ? a.unicable : a.fix));
  }
  if(v.rest){
    alegere(c, "Tensiune", l, "tensiune", l.alegeri.tensiune, a.tensiune);
    alegere(c, "Ton 22 kHz", l, "ton", l.alegeri.ton, a.ton);
    var b = el("label", "bifa");
    var x = el("input");
    x.type = "checkbox";
    x.checked = !!valoare(l, "tensiune_marita");
    x.addEventListener("change", function(){ puneCiorna(l, "tensiune_marita", x.checked); });
    b.appendChild(x);
    b.appendChild(document.createTextNode(" Tensiune mărită (cablu lung)"));
    c.appendChild(b);
    c.appendChild(el("p", "nota", a.tensiune_marita));
  } else {
    citit(c, "Tensiune", l.tensiune_text);
    citit(c, "Ton 22 kHz", l.ton_text);
  }
  if(v.port){
    alegere(c, "Port DiSEqC", l, "comanda", l.alegeri.comanda, a.port);
  } else {
    citit(c, "Port DiSEqC", l.port_text);
    if(v.tip){ c.appendChild(el("p", "nota", a.fix)); }
  }
  if(S.date.satelitiFix.length){
    alegere(c, S.date.etichetaFix, l, "satelit", S.date.satelitiFix);
  }
  var ports = S.date.lnburi.map(function(x){ return valoare(x, "comanda"); });
  var extra = {id: "intrari"};
  if(S.date.pozitii11.length > 1 && (S.ciorna.intrari || ports.some(function(p){ return /^u[0-9]+$/.test(p); }))){
    c.appendChild(el("p", "nota", a.intrari));
    S.date.intrari.forEach(function(pair){
      var u = pair[0];
      extra[u] = "";
      if(ports.indexOf(u) === -1 || valoare(extra, u)){
        alegere(c, pair[1], extra, u, S.date.pozitii11);
      }
    });
  }
  $("proba").textContent = S.proba[l.cheie] !== undefined ? S.proba[l.cheie] : l.proba;
}
function schimbat(){
  S.plan = null;
  arata($("cardPlan"), false);
  $("renunta").disabled = !areCiorna();
  arata($("inainte"), !!S.date.copie && !areCiorna());
  mesaj($("mesaj"), "");
  if(S.ceasProba){ clearTimeout(S.ceasProba); }
  S.ceasProba = setTimeout(cereProba, 350);
}
function cereProba(){
  S.ceasProba = null;
  var p = parametri();
  p.set("doar", "proba");
  cerere("/api/lnb-plan", "POST", p).then(function(d){
    if(!d.result){ mesaj($("mesaj"), d.message, true); return; }
    S.proba = d.proba || {};
    var l = lnbCurent();
    if(l){ $("proba").textContent = S.proba[l.cheie] !== undefined ? S.proba[l.cheie] : l.proba; }
    if(d.greseala){ mesaj($("mesaj"), d.greseala, true); }
  }).catch(function(){});
}

function deseneaza(){
  var d = S.date;
  arata($("cardSetari"), !!d.model);
  if(!d.model){
    $("subtitlu").textContent = d.mesaj || "Receptorul nu are niciun tuner de satelit.";
    return;
  }
  var m = d.model;
  $("subtitlu").textContent = m.motiv || (m.simplu ? "Tunerul " + m.litera + " e în modul simplu." : "Tunerul " + m.litera + " e în modul avansat.");
  arata($("randTuner"), d.tunere.length > 1);
  optiuni($("tuner"), d.tunere.map(function(t){ return [t.slot, t.text]; }), d.slot);
  $("antena").textContent = m.antena || "-";
  var lnburi = d.lnburi || [];
  if(!lnburi.some(function(l){ return l.id === S.lnb; })){ S.lnb = lnburi.length ? lnburi[0].id : ""; }
  arata($("randLnb"), lnburi.length > 1);
  optiuni($("lnb"), lnburi.map(function(l){ return [l.id, l.eticheta]; }), S.lnb);
  var bifa = $("d13v");
  bifa.checked = S.d13v !== null ? S.d13v : m.diseqc13V;
  bifa.disabled = !m.editabil;
  $("ajutor13v").textContent = d.ajutor.diseqc13V;
  $("ajutorProba").textContent = d.ajutor.proba;
  deseneazaCampuri();
  arata($("salveaza"), m.editabil && !!CFG.csrf);
  $("renunta").disabled = !areCiorna();
  arata($("renunta"), m.editabil && !!CFG.csrf);
  arata($("inainte"), !!d.copie && !areCiorna() && !!CFG.csrf);
  if(!CFG.csrf){ mesaj($("mesaj"), "Setările se schimbă numai dintr-un browser (nu cu cheia pentru scripturi)."); }
  else if(d.ocupat && d.aplicare.faza === "liber"){ mesaj($("mesaj"), d.ocupat); }
}
function incarca(slot, pastreazaMesaj){
  var cale = "/api/lnb" + (slot !== undefined && slot !== null ? "?slot=" + encodeURIComponent(slot) : "");
  return cerere(cale).then(function(d){
    if(!d.result){ $("subtitlu").textContent = d.message || "Setările tunerului nu se pot citi."; return; }
    S.date = d;
    S.proba = {};
    deseneaza();
    if(!pastreazaMesaj){ mesaj($("mesaj"), ""); }
    deseneazaAplicarea(d.aplicare);
  }).catch(function(){ $("subtitlu").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."; });
}

$("tuner").addEventListener("change", function(){
  var nou = $("tuner").value;
  if(areCiorna()){
    intreaba($("intrebareLnb"), "Ai schimbări nesalvate pe tunerul " + S.date.model.litera + ". Le lași?", "Da, le las", "Nu",
      function(){ S.ciorna = {}; S.d13v = null; incarca(nou); },
      function(){ $("tuner").value = String(S.date.slot); });
    return;
  }
  incarca(nou);
});
$("lnb").addEventListener("change", function(){ S.lnb = $("lnb").value; deseneazaCampuri(); });
$("d13v").addEventListener("change", function(){ S.d13v = $("d13v").checked; schimbat(); });
$("renunta").addEventListener("click", function(){ S.ciorna = {}; S.d13v = null; S.proba = {}; deseneaza(); schimbat(); });

// ---- previzualizarea: ce se schimba (sau ce era inainte), apoi Aplica
function arataPlanul(plan){
  S.plan = plan;
  $("titluPlan").textContent = plan.titlu;
  mesaj($("oprire"), plan.oprire, true);
  arata($("oprire"), !!plan.oprire);
  var r = $("rezumat"); goleste(r);
  plan.rezumat.forEach(function(x){ r.appendChild(el("li", "", x)); });
  var a = $("avertismente"); goleste(a);
  plan.avertismente.forEach(function(x){ a.appendChild(el("li", "", x)); });
  $("notaPlan").textContent = plan.nota || "";
  var det = $("detalii"); goleste(det);
  plan.detalii.forEach(function(x){ det.appendChild(el("li", "", x)); });
  arata($("cutieDetalii"), plan.detalii.length > 0);
  $("aplica").disabled = !!plan.oprire;
  arata($("aplica"), !plan.oprire);
  mesaj($("mesajPlan"), "");
  arata($("cardPlan"), true);
  $("cardPlan").scrollIntoView({block: "start"});
}
function cerePlanul(p){
  $("salveaza").disabled = true;
  mesaj($("mesaj"), "Se pregătește lista schimbărilor...");
  cerere("/api/lnb-plan", "POST", p).then(function(d){
    $("salveaza").disabled = false;
    if(!d.result){ mesaj($("mesaj"), d.message, true); return; }
    mesaj($("mesaj"), "");
    arataPlanul(d.plan);
  }).catch(function(){ $("salveaza").disabled = false; mesaj($("mesaj"), "Receptorul nu răspunde.", true); });
}
$("salveaza").addEventListener("click", function(){
  if(!areCiorna()){ mesaj($("mesaj"), "Nu ai schimbat nimic."); return; }
  cerePlanul(parametri());
});
$("inainte").addEventListener("click", function(){
  if(areCiorna()){ mesaj($("mesaj"), "Salvează sau renunță întâi la schimbările de pe tunerul " + S.date.model.litera + ".", true); return; }
  var p = new URLSearchParams();
  p.set("slot", String(S.date.slot));
  p.set("fel", "inainte");
  cerePlanul(p);
});
$("inapoiPlan").addEventListener("click", function(){ arata($("cardPlan"), false); S.plan = null; });
$("aplica").addEventListener("click", function(){
  if(!S.plan){ return; }
  var p = S.plan.fel === "inainte" ? new URLSearchParams() : parametri();
  p.set("slot", String(S.date.slot));
  if(S.plan.fel === "inainte"){ p.set("fel", "inainte"); }
  p.set("semn", S.plan.semn);
  $("aplica").disabled = true;
  mesaj($("mesajPlan"), "Se aplică...");
  cerere("/api/lnb-apply", "POST", p).then(function(d){
    $("aplica").disabled = false;
    if(!d.result){ mesaj($("mesajPlan"), d.message, true); if(d.aplicare){ deseneazaAplicarea(d.aplicare); } return; }
    arata($("cardPlan"), false);
    S.intrebareFacuta = false;
    deseneazaAplicarea(d.aplicare);
  }).catch(function(){ $("aplica").disabled = false; mesaj($("mesajPlan"), "Receptorul nu răspunde.", true); });
});

// ---- proba, intrebarea „Păstrezi noile setări?” si numaratoarea (ceasul e al receptorului)
function deseneazaAplicarea(st){
  if(!st){ return; }
  var faza = st.faza, card = $("cardProba"), q = $("intrebare");
  if(faza === "liber"){
    if(S.fazaVazuta && S.fazaVazuta !== "liber"){
      arata(card, true);
      $("textProba").textContent = st.text_proba || "";
      mesaj($("mesajProba"), st.mesaj);
      arata(q, false);
      arata($("randRevin"), false);
      S.fazaVazuta = "liber";
      S.ciorna = {}; S.d13v = null;
      incarca(S.date ? S.date.slot : null, true);
    }
    S.fazaVazuta = "liber";
    return;
  }
  S.fazaVazuta = faza;
  arata(card, true);
  arata($("cardPlan"), false);
  $("titluProba").textContent = "Verificarea semnalului, tunerul " + st.litera;
  $("textProba").textContent = st.text_proba || "";
  mesaj($("mesajProba"), "");
  if(!st.din_web){
    arata(q, false);
    arata($("randRevin"), false);
    mesaj($("mesajProba"), "Schimbarea a fost pornită de pe televizor și așteaptă răspunsul acolo.");
  } else if(faza === "confirmare"){
    arata($("randRevin"), false);
    if(!S.intrebareFacuta || !q.firstChild){
      S.intrebareFacuta = true;
      goleste(q);
      q.appendChild(el("div", "", "Păstrezi noile setări? Dacă nu răspunzi, revin singur la ce era."));
      var da = buton("Da, păstrez noile setări", "", function(){ raspunde("pastrez"); });
      var nu = buton("", "rosu", function(){ raspunde("revin"); });
      nu.id = "nu";
      var rand = el("div", "butoane");
      if(st.da_implicit){ rand.appendChild(da); rand.appendChild(nu); } else { rand.appendChild(nu); rand.appendChild(da); }
      q.appendChild(rand);
      arata(q, true);
      (st.da_implicit ? da : nu).focus();
    }
    $("nu").textContent = "Nu, revin la ce era (" + Math.max(0, st.secunde) + " s)";
  } else if(faza === "proba"){
    arata(q, false);
    arata($("randRevin"), true);
  } else {
    arata(q, false);
    arata($("randRevin"), false);
    mesaj($("mesajProba"), st.mesaj || "Receptorul pornește din nou programul.");
  }
  planificaStarea(1000);
}
function planificaStarea(ms){
  if(S.ceasStare){ clearTimeout(S.ceasStare); }
  S.ceasStare = setTimeout(citesteStarea, ms);
}
function citesteStarea(){
  S.ceasStare = null;
  cerere("/api/lnb-state").then(deseneazaAplicarea).catch(function(){ planificaStarea(3000); });
}
function raspunde(r){
  var p = new URLSearchParams();
  p.set("raspuns", r);
  arata($("intrebare"), false);
  cerere("/api/lnb-response", "POST", p).then(function(d){
    mesaj($("mesajProba"), d.message, !d.result);
    deseneazaAplicarea(d.aplicare);
  }).catch(function(){ mesaj($("mesajProba"), "Receptorul nu răspunde.", true); planificaStarea(2000); });
}
$("revin").addEventListener("click", function(){ raspunde("revin"); });
window.addEventListener("beforeunload", function(e){
  if(S.date && S.date.model && areCiorna()){ e.preventDefault(); e.returnValue = ""; }
});
incarca(null);
</script>
</body>
</html>
"""


# ------------------------------------------------------------------ Signal finder
PAGINA_SEMNAL = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Găsire semnal</title>
<style>__STIL_COMUN__""" + _STIL_PAGINI + """
  .verdict{font-size:1.6rem;font-weight:600;margin:0 0 6px;}
  .verdict.prins{color:#6fdc9a;} .verdict.rau{color:#ff8f7f;} .verdict.asteapta{color:#ffd88a;}
  .masura{display:grid;grid-template-columns:5.5em 1fr 3.2em;gap:10px;align-items:center;margin:10px 0;}
  .masura .nume{color:var(--text-slab);font-size:.9rem;}
  .masura .cifra{text-align:right;font-size:1.25rem;font-variant-numeric:tabular-nums;}
  .bara{height:18px;border-radius:9px;background:#0f1216;border:1px solid var(--bordura);overflow:hidden;min-width:0;}
  .bara div{height:100%;width:0;background:var(--albastru);transition:width .2s linear;}
  .bara.calitate div{background:var(--accent);}
</style>
</head>
<body>
<main>
<h1>Găsire semnal</h1>
<p class="subtitlu" id="subtitlu">Se citesc tunerele...</p>

<div class="card ascuns" id="cardAlegere">
  <div id="randTuner">
    <label class="eticheta" for="tuner">Tuner</label>
    <select id="tuner"></select>
  </div>
  <div id="randSatelit">
    <label class="eticheta" for="satelit">Satelit</label>
    <select id="satelit"></select>
  </div>
  <label class="eticheta" for="transponder" id="etichetaTransponder">Transponder</label>
  <select id="transponder"></select>
  <div id="randProbaLnb">
    <label class="eticheta" for="probaLnb">Probă LNB</label>
    <select id="probaLnb"></select>
  </div>
  <p class="nota" id="sarite"></p>
  <div id="manual" class="ascuns">
    <div class="doua">
      <div><label class="eticheta" for="frecventa">Frecvența (MHz)</label><input class="text" id="frecventa" inputmode="numeric"></div>
      <div><label class="eticheta" for="sr">Rata de simbol (kSymb/s)</label><input class="text" id="sr" inputmode="numeric"></div>
    </div>
    <div class="doua">
      <div><label class="eticheta" for="pol">Polarizare</label><select id="pol"></select></div>
      <div><label class="eticheta" for="sistem">Sistem</label><select id="sistem"></select></div>
    </div>
    <div id="randS2" class="doua">
      <div><label class="eticheta" for="mod">Modulație</label><select id="mod"></select></div>
      <div><label class="eticheta" for="fec2">FEC</label><select id="fec2"></select></div>
      <div><label class="eticheta" for="rolloff">Roll-off</label><select id="rolloff"></select></div>
      <div><label class="eticheta" for="pilot">Pilot</label><select id="pilot"></select></div>
    </div>
    <div id="randFlux" class="ascuns">
      <label class="eticheta" for="multistream">Multistream</label><select id="multistream"></select>
      <div id="randFluxDate" class="doua ascuns">
        <div><label class="eticheta" for="isId">Fluxul (ISI, 0-255)</label><input class="text" id="isId" inputmode="numeric"></div>
        <div><label class="eticheta" for="plsMod">Secvența PLS</label><select id="plsMod"></select></div>
        <div><label class="eticheta" for="plsCod">Codul PLS</label><input class="text" id="plsCod" inputmode="numeric"></div>
      </div>
    </div>
    <div id="randT2mi" class="ascuns">
      <label class="eticheta" for="t2mi">T2-MI</label><select id="t2mi"></select>
      <div id="randT2miDate" class="doua ascuns">
        <div><label class="eticheta" for="t2miPlp">T2-MI PLP (0-255)</label><input class="text" id="t2miPlp" inputmode="numeric"></div>
        <div><label class="eticheta" for="t2miPid">T2-MI PID (32-8190)</label><input class="text" id="t2miPid" inputmode="numeric"></div>
      </div>
    </div>
    <div id="randS1"><label class="eticheta" for="fec1">FEC</label><select id="fec1"></select></div>
  </div>
  <div id="manualTC" class="ascuns">
    <label class="eticheta" for="frecventaTC">Frecvența (MHz)</label><input class="text" id="frecventaTC" inputmode="decimal">
    <div id="randT" class="doua">
      <div><label class="eticheta" for="latime">Lățimea de bandă</label><select id="latime"></select></div>
      <div><label class="eticheta" for="sistemT">Sistem</label><select id="sistemT"></select></div>
    </div>
    <div id="randC" class="doua">
      <div><label class="eticheta" for="srC">Rata de simbol (kSymb/s)</label><input class="text" id="srC" inputmode="numeric"></div>
      <div><label class="eticheta" for="modC">Modulație</label><select id="modC"></select></div>
    </div>
  </div>
  <div class="butoane">
    <button type="button" class="buton" id="masoara">Pornește măsurarea</button>
    <button type="button" class="buton secundar" id="programAcum">Transponderul canalului de acum</button>
    <button type="button" class="buton secundar" id="reacord">Acordează din nou</button>
    <button type="button" class="buton secundar" id="canale">Televiziunile de pe această frecvență</button>
    <button type="button" class="buton secundar" id="opreste">Oprește măsurarea</button>
    <button type="button" class="buton secundar" id="bip" aria-pressed="false">Sunet: oprit</button>
    <a class="buton secundar ascuns" id="rotireSemnal" href="/motor">Rotirea antenei</a>
  </div>
  <div class="intrebare ascuns" id="intrebare"></div>
  <p class="nota" id="notaPornire">Pe transponderul programului de acum măsurarea citește tunerul lui, iar programul merge mai departe. Pe alt transponder măsurarea ia tunerul: programul se oprește dacă folosește același tuner și pornește la loc când oprești măsurarea sau închizi pagina.</p>
  <div class="mesaj" id="mesaj" role="status"></div>
</div>

<div class="card ascuns" id="cardSemnal">
  <div class="doua"><label><input type="checkbox" id="acFinder">Instrument cu ac</label><label><input type="checkbox" id="ledFinder">Bare cu LED-uri</label></div>
  <svg id="instrumentFinder" viewBox="0 0 600 260" style="width:100%;max-height:260px;display:none" role="img" aria-label="Nivel și calitate">
    <g id="acDesen"><path d="M 100 180 A 200 150 0 0 1 500 180" fill="none" stroke="#667088" stroke-width="6"/><line id="acLinie" x1="300" y1="180" stroke="#5dde96" stroke-width="6"/><circle cx="300" cy="180" r="8" fill="#fff"/></g><g id="ledDesen"></g>
  </svg>
  <div class="verdict" id="verdict" role="status"></div>
  <p class="nota" id="modMasurare"></p>
  <div class="masura"><span class="nume">Nivel</span><div class="bara"><div id="baraNivel"></div></div><span class="cifra" id="nivel">-</span></div>
  <div class="masura"><span class="nume">Calitate</span><div class="bara calitate"><div id="baraCalitate"></div></div><span class="cifra" id="calitate">-</span></div>
  <div id="linii"></div>
  <ul class="lista" id="detalii"></ul>
  <p class="mesaj avert" id="eveniment"></p>
  <div id="cutieCanale" class="ascuns">
    <h2>Televiziunile de pe această frecvență</h2>
    <p class="nota" id="canaleRezumat"></p>
    <ul class="lista" id="canaleLista"></ul>
    <p class="nota">Nimic nu s-a salvat în lista de canale. Ca să le adaugi, folosește Scanare.</p>
  </div>
</div>

""" + _SUBSOL + """
</main>
<script>""" + _JS_COMUN + """
var S = {date: null, lista: null, ceas: null, ceasAcord: null, stare: null, curent: null};
var ASTEPTARE = {alocare: 1, acord: 1, motor: 1}, RAU = {fara_semnal: 1, pierdut: 1, refuzat: 1, ocupat: 1,
  inregistrare: 1, inregistrare_programata: 1, fara_tuner: 1, fara_sateliti: 1};

function tunerAles(){
  var t = S.date.tunere;
  for(var i = 0; i < t.length; i++){ if(String(t[i].slot) === $("tuner").value){ return t[i]; } }
  return t[0];
}
// GST7: S satelit, T terestru (DVB-T/T2), C cablu (DVB-C)
function felAles(){ return tunerAles().fel || "S"; }
function arataManual(){
  var man = $("transponder").value === "manual", tc = felAles() !== "S";
  arata($("manual"), man && !tc);
  arata($("manualTC"), man && tc);
}
function puneFelul(){
  var fel = felAles();
  arata($("rotireSemnal"), fel === "S" && !!tunerAles().motor);
  arata($("randSatelit"), fel === "S");
  arata($("randProbaLnb"), fel === "S" && !!S.date.liste.probe_lnb.length);
  $("etichetaTransponder").textContent = fel === "S" ? "Transponder" : "Frecvența";
  arata($("randT"), fel === "T");
  arata($("randC"), fel === "C");
  arataManual();
}
function umpleManualTC(tp){
  if(tp.bandwidth !== undefined){
    $("frecventaTC").value = String(Math.round(tp.frequency / 100000) / 10).replace(".", ",");
    $("latime").value = String(tp.bandwidth);
    $("sistemT").value = (tp.system === 0 || tp.system === 1) ? String(tp.system) : "1";
  } else if(tp.fec_inner !== undefined){
    $("frecventaTC").value = String(Math.round(tp.frequency / 100) / 10).replace(".", ",");
    $("srC").value = String(Math.round(tp.symbol_rate / 1000));
    $("modC").value = String(tp.modulation);
  }
}
function aWebului(){
  var s = S.stare;
  return !!s && s.detinator === "web" && !s.ecran_deschis && ["oprita", "standby", "fara_tuner", "fara_sateliti"].indexOf(s.faza) === -1;
}
function puneListe(){
  var L = S.date.liste;
  optiuni($("probaLnb"), L.probe_lnb, S.date.stare.proba_lnb || "");
  optiuni($("pol"), L.polarizari, "0");
  optiuni($("mod"), L.modulatii, "2");
  optiuni($("fec2"), L.fec_dvbs2, "3");
  optiuni($("rolloff"), L.rolloffuri, "0");
  optiuni($("pilot"), L.piloti, "2");
  optiuni($("fec1"), L.fec_dvbs, "0");
  optiuni($("latime"), L.latimi || [], "0");
  optiuni($("sistemT"), L.sisteme_t || [], "1");
  optiuni($("modC"), L.modulatii_c || [], "0");
  optiuni($("multistream"), [["0", "Nu"], ["1", "Da"]], "0");
  optiuni($("plsMod"), L.pls_moduri || [], "1");
  $("plsCod").value = "0";
  optiuni($("t2mi"), [["0", "Nu"], ["1", "Da"]], "0");
  $("t2miPlp").value = "0";
  $("t2miPid").value = "4096";
  $("frecventaTC").value = "474";
  $("srC").value = "6900";
}
function puneSistemele(){
  var t = tunerAles();
  optiuni($("sistem"), t.s2 ? S.date.liste.sisteme : S.date.liste.sisteme.slice(0, 1), $("sistem").value || "0");
  arataSistemul();
}
function arataSistemul(){
  var s2 = $("sistem").value === String(S.date.sistem_s2);
  arata($("randS2"), s2);
  arata($("randS1"), !s2);
  // fluxul unui transponder multistream: numai la DVB-S2, pe un tuner care il poate alege (ca pe televizor)
  arata($("randFlux"), s2 && !!tunerAles().ms);
  arata($("randFluxDate"), s2 && !!tunerAles().ms && $("multistream").value === "1");
  arata($("randT2mi"), s2);
  arata($("randT2miDate"), s2 && $("t2mi").value === "1");
}
function umpleManual(tp){
  $("frecventa").value = String(Math.round(tp.frequency / 1000));
  $("sr").value = String(Math.round(tp.symbol_rate / 1000));
  $("pol").value = String(tp.polarisation);
  $("sistem").value = String(tp.system);
  if(tp.system === S.date.sistem_s2){
    $("mod").value = String(tp.modulation); $("fec2").value = String(tp.fec);
    $("rolloff").value = String(tp.rolloff); $("pilot").value = String(tp.pilot);
  } else { $("fec1").value = String(tp.fec); }
  var flux = tp.is_id !== undefined || tp.pls_mode !== undefined;
  $("multistream").value = flux ? "1" : "0";
  $("isId").value = flux && tp.is_id >= 0 && tp.is_id <= 255 ? String(tp.is_id) : "";
  $("plsMod").value = flux && tp.pls_mode !== undefined ? String(tp.pls_mode) : "1";
  $("plsCod").value = flux && tp.pls_code !== undefined ? String(tp.pls_code) : "0";
  var t2 = tp.t2mi_plp_id !== undefined && tp.t2mi_plp_id >= 0;
  $("t2mi").value = t2 ? "1" : "0";
  $("t2miPlp").value = t2 ? String(tp.t2mi_plp_id) : "0";
  $("t2miPid").value = tp.t2mi_pid !== undefined ? String(tp.t2mi_pid) : "4096";
  arataSistemul();
}
function puneSatelitii(pozitie){
  var t = tunerAles();
  if(felAles() !== "S"){ goleste($("satelit")); return; }
  optiuni($("satelit"), t.sateliti.map(function(s){ return [s.poz, s.text]; }), pozitie);
  if(!t.sateliti.length){ mesaj($("mesaj"), "Tunerul nu are niciun satelit configurat. Configurează antena în „Setări tuner”, apoi revino aici."); }
}
function puneTranspondere(d, tp){
  S.lista = d.transpondere;
  var lista = d.transpondere.map(function(e, i){ return [i, e.text]; });
  lista.push(["manual", "Introdus de mână"]);
  optiuni($("transponder"), lista, d.ales >= 0 ? d.ales : "manual");
  $("sarite").textContent = d.text_sarite || (d.lista_nume ? "Lista: " + d.lista_nume : "");
  if(felAles() !== "S"){ if(d.ales < 0 && tp){ umpleManualTC(tp); } }
  else if(d.ales < 0 && tp){ umpleManual(tp); }
  else if(!d.transpondere.length){ mesaj($("mesaj"), "Satelitul nu are transpondere în lista lui: scrie valorile de mână."); }
  arataManual();
}
function incarcaTranspondere(){
  var t = tunerAles();
  if(felAles() === "S" && !t.sateliti.length){ S.lista = []; optiuni($("transponder"), [["manual", "Introdus de mână"]], "manual"); arataManual(); return Promise.resolve(); }
  var cale = "/api/find-signal-transponders?slot=" + t.slot + "&poz=" + encodeURIComponent($("satelit").value);
  return cerere(cale).then(function(d){
    if(!d.result){ mesaj($("mesaj"), d.message, true); return; }
    puneTranspondere(d, null);
  });
}
function parametri(){
  var p = new URLSearchParams();
  p.set("slot", String(tunerAles().slot));
  var ales = $("transponder").value;
  if(felAles() !== "S"){
    p.set("tp", ales);
    if(ales === "manual"){
      p.set("frecventa", $("frecventaTC").value.trim());
      p.set("latime", $("latime").value);
      p.set("sistem_t", $("sistemT").value);
      p.set("sr", $("srC").value.trim());
      p.set("mod_c", $("modC").value);
    }
    return p;
  }
  p.set("poz", $("satelit").value);
  if($("probaLnb").value){ p.set("proba_lnb", $("probaLnb").value); }
  p.set("tp", ales);
  if(ales === "manual"){
    var s2 = $("sistem").value === String(S.date.sistem_s2);
    p.set("frecventa", $("frecventa").value.trim());
    p.set("sr", $("sr").value.trim());
    p.set("pol", $("pol").value);
    p.set("sistem", $("sistem").value);
    p.set("fec", s2 ? $("fec2").value : $("fec1").value);
    p.set("mod", $("mod").value);
    p.set("rolloff", $("rolloff").value);
    p.set("pilot", $("pilot").value);
    if(s2 && tunerAles().ms){
      p.set("multistream", $("multistream").value);
      p.set("is_id", $("isId").value.trim());
      p.set("pls_mod", $("plsMod").value);
      p.set("pls_cod", $("plsCod").value.trim());
    }
    if(s2){
      p.set("t2mi", $("t2mi").value);
      p.set("t2mi_plp", $("t2miPlp").value.trim());
      p.set("t2mi_pid", $("t2miPid").value.trim());
    }
  }
  return p;
}
function trimite(cale, p){
  p = p || new URLSearchParams();
  return cerere(cale, "POST", p).then(function(d){
    // GSW2 D (ANT0712A): spre un satelit departat comanda pleaca direct; motivul vine in detaliile masurarii
    mesaj($("mesaj"), d.message, !d.result);
    if(d.alegere){ puneAlegerea(d.alegere); }
    if(d.stare){ deseneazaStarea(d.stare); }
    planifica(500);
    return d;
  }).catch(function(){ mesaj($("mesaj"), "Receptorul nu răspunde.", true); });
}
function masoara(){ return trimite("/api/find-signal-start", parametri()); }
// GSW2 B: tunerul, satelitul si transponderul programului de acum, alese dintr-o apasare
function puneAlegerea(a){
  $("probaLnb").value = "";
  if(S.ceasAcord){ clearTimeout(S.ceasAcord); S.ceasAcord = null; }
  if(String(a.slot) !== $("tuner").value){ $("tuner").value = String(a.slot); puneSistemele(); puneFelul(); }
  puneSatelitii(a.poz !== undefined ? a.poz : (a.tp ? a.tp.orbital_position : null));
  puneTranspondere(a, a.tp);
}
function masoaraProgramul(){ return trimite("/api/find-signal-start", new URLSearchParams({tp: "program"})); }
// ca pe televizor: cat merge masurarea, alta alegere se acordeaza singura (dupa o mica pauza, nu la fiecare tasta)
function laSchimbare(){
  if(S.ceasAcord){ clearTimeout(S.ceasAcord); S.ceasAcord = null; }
  if(aWebului()){ S.ceasAcord = setTimeout(function(){ S.ceasAcord = null; masoara(); }, 400); }
}

function procent(e, bara, v){
  $(e).textContent = v === null || v === undefined ? "-" : v + "%";
  $(bara).style.width = (v === null || v === undefined ? 0 : Math.max(0, Math.min(100, v))) + "%";
}
function deseneazaInstrumente(s){
  var mod = s.instrumente || {}, ac = $("acFinder"), led = $("ledFinder");
  ac.checked = !!mod.ac; led.checked = !!mod.led;
  ac.disabled = led.disabled = !CFG.csrf;
  $("instrumentFinder").style.display = mod.ac || mod.led ? "block" : "none";
  $("acDesen").style.display = mod.ac ? "block" : "none";
  var q = Math.max(0, Math.min(100, Number(s.calitate_la_suta) || 0));
  var a = Math.PI + Math.PI * q / 100;
  $("acLinie").setAttribute("x2", 300 + 175 * Math.cos(a));
  $("acLinie").setAttribute("y2", 180 + 130 * Math.sin(a));
  var g = $("ledDesen"); g.textContent = "";
  if(mod.led){ [s.nivel_la_suta, q].forEach(function(v,row){
    for(var i=0;i<20;i++){
      var r = document.createElementNS("http://www.w3.org/2000/svg","rect");
      r.setAttribute("x",i*30); r.setAttribute("y",205+row*25); r.setAttribute("width",25); r.setAttribute("height",15);
      r.setAttribute("fill",i < Math.floor((Number(v)||0)/5) ? (i<14 ? "#5dde96" : i<18 ? "#eec209" : "#ff6b5e") : "#263048"); g.appendChild(r);
    }
  }); }
}
["ac", "led"].forEach(function(k){
  $(k+"Finder").addEventListener("change",function(){
    cerere("/api/find-signal-display","POST",new URLSearchParams({camp:k,valoare:this.checked ? "1":"0"})).then(function(d){
      if(d.result && S.stare){ S.stare.instrumente = d.instrumente; deseneazaInstrumente(S.stare); }
      else if(!d.result){ mesaj($("mesaj"),d.message,true); }
    }).catch(function(){ mesaj($("mesaj"),"Receptorul nu răspunde.",true); });
  });
});
function deseneazaStarea(s){
  deseneazaInstrumente(s);
  S.stare = s;
  arata($("cardSemnal"), true);
  var v = $("verdict");
  v.textContent = s.verdict;
  $("modMasurare").textContent = s.mod_text || "";
  v.className = "verdict" + (s.faza === "prins" ? " prins" : (RAU[s.faza] ? " rau" : (ASTEPTARE[s.faza] ? " asteapta" : "")));
  procent("nivel", "baraNivel", s.nivel_la_suta);
  procent("calitate", "baraCalitate", s.calitate_la_suta);
  var l = $("linii"); goleste(l);
  if(s.blocat !== undefined && s.faza !== "oprita"){ linie(l, "Blocat", s.blocat ? "da" : "nu"); }
  // GST7: la terestru si cablu, calitatea in dB cand tunerul o da, si alimentarea antenei terestre din Setari tuner
  if(s.calitate_db_tc !== null && s.calitate_db_tc !== undefined){ linie(l, "Calitate în dB", String(s.calitate_db_tc).replace(".", ",") + " dB"); }
  else if(s.calitate_db !== null && s.calitate_db !== undefined){ linie(l, "Calitate în dB", String(s.calitate_db).replace(".", ",") + " dB"); }
  linie(l, "BER", s.ber);
  linie(l, "Antena", s.pozitie_text);
  if(s.alimentare_5v === true || s.alimentare_5v === false){ linie(l, "Alimentare antenă 5 V", s.alimentare_5v ? "pornită" : "oprită (din Setări tuner)"); }
  linie(l, s.fel === "T" || s.fel === "C" ? "Frecvența" : "Transponder", s.tp_text);
  if(s.tsid_text){ linie(l, "TS ID", s.tsid_text); }
  if(s.onid_text){ linie(l, "ON ID", s.onid_text); }
  if(s.varf_calitate_10s !== null && s.varf_calitate_10s !== undefined){ linie(l, "Cea mai bună calitate (10 s)", s.varf_calitate_10s + "%"); }
  if(s.incercari > 1){ linie(l, "Încercări", s.incercari); }
  var d = $("detalii"); goleste(d);
  (s.detalii || []).forEach(function(x){ d.appendChild(el("li", "", x)); });
  $("eveniment").textContent = s.eveniment || "";
  deseneazaCanalele(s);
  var web = aWebului();
  var comenzi = !!CFG.csrf && !s.ecran_deschis;
  $("masoara").textContent = web ? "Măsoară acest transponder" : "Pornește măsurarea";
  $("masoara").disabled = !comenzi;
  $("programAcum").disabled = !comenzi;
  $("reacord").disabled = !comenzi || !web;
  $("opreste").disabled = !comenzi || !web;
  $("canale").disabled = !comenzi || !web || !s.canale_se_pot_citi || s.canale_stare === "se_citeste";
  if(s.ecran_deschis){ mesaj($("mesaj"), "Găsirea semnalului e deschisă pe televizor. De aici se vede măsurarea de acolo."); }
}
// TRL6: canalele de pe transponder, citite la cerere (PAT si SDT), ca fereastra albastra de pe televizor
function textCanal(c){
  var semne = [];
  if(c.fel === "tv"){ semne.push("TV"); } else if(c.fel === "radio"){ semne.push("radio"); } else if(c.fel === "date"){ semne.push("date"); }
  if(c.codat === true){ semne.push("codat"); } else if(c.codat === false){ semne.push("liber"); }
  var nume = c.nume || ("Serviciul %d").replace("%d", c.sid);
  return semne.length ? nume + " (" + semne.join(", ") + ")" : nume;
}
function deseneazaCanalele(s){
  var cs = s.canale_stare || "";
  arata($("cutieCanale"), cs !== "");
  if(cs === ""){ return; }
  if(S.duLaCanale){
    // coboara la lista (sub antetul fix al paginii); ramane pana cand lista e gata, ca sa nu fuga de sub ochi
    if(cs !== "se_citeste"){ S.duLaCanale = false; }
    var antet = document.querySelector("header");
    var sus = $("cutieCanale").getBoundingClientRect().top + window.scrollY - (antet ? antet.getBoundingClientRect().height : 0) - 12;
    window.scrollTo({top: Math.max(0, sus), behavior: "smooth"});
  }
  var l = $("canaleLista"); goleste(l);
  if(cs === "se_citeste"){ $("canaleRezumat").textContent = "Se citesc canalele de pe transponder..."; return; }
  if(cs === "necitit"){ $("canaleRezumat").textContent = s.canale_mesaj || "Canalele nu s-au putut citi."; return; }
  $("canaleRezumat").textContent = s.canale_rezumat || "";
  (s.canale || []).forEach(function(c){ l.appendChild(el("li", "", textCanal(c))); });
}
// BIP1 (Eduard 27.11.2026 16:28 si 16:33): sunetul pentru reglarea antenei, ca la un aparat de reglat. Bip: cu semnal
// prins e mai ascutit si mai des cu cat calitatea e mai mare, la 100% continuu; fara semnal, un tic rar si jos. Voce: spune
// „calitate 70, semnal 74” (vocea romaneasca a telefonului) cand se schimba cifrele, cel mult o data la ~2,5 s. Butonul
// trece prin Bip / Voce / Bip si voce / Oprit (tinut minte in telefon); din fabrica: Bip. Sunetul porneste dupa prima
// apasare pe pagina (regula navigatoarelor).
var MODURI_SUNET = [["bip", "Sunet: bip"], ["voce", "Sunet: voce"], ["bip_voce", "Sunet: bip și voce"], ["oprit", "Sunet: oprit"]];
var BIP = {mod: "oprit", ctx: null, ceas: null, ultima: null, rostit: "", laRostit: 0};
try { var m0 = localStorage.getItem("hdsSunetSemnal"); if(m0 && MODURI_SUNET.some(function(m){ return m[0] === m0; })){ BIP.mod = m0; } } catch(e){}
function areBip(){ return BIP.mod === "bip" || BIP.mod === "bip_voce"; }
function areVoce(){ return BIP.mod === "voce" || BIP.mod === "bip_voce"; }
function bipButon(){
  var b = $("bip"); if(!b){ return; }
  b.textContent = MODURI_SUNET.filter(function(m){ return m[0] === BIP.mod; })[0][1];
  b.setAttribute("aria-pressed", BIP.mod === "oprit" ? "false" : "true");
}
function bipContext(){
  if(!BIP.ctx){
    var C = window.AudioContext || window.webkitAudioContext;
    if(!C){ return null; }
    try { BIP.ctx = new C(); } catch(e){ return null; }
  }
  if(BIP.ctx.state === "suspended"){ BIP.ctx.resume(); }
  return BIP.ctx;
}
function activ(s){ return s && ["oprita", "fara_tuner"].indexOf(s.faza) < 0 && !document.hidden; }
// Eduard 16:36: „sunetul nu-mi place, e stresant; un sunet gen jocurile cu Mario”: note scurte de joc video (unda
// triunghi, doua note care urca), nu bipul ascutit de aparat. Mai sus si mai des cu calitatea; la 100% o mica melodie
// care urca, in bucla. Sunete facute aici, nu luate din vreun joc.
function bipNota(frecventa, cand, durata, volum){
  var c = bipContext(); if(!c){ return; }
  var o = c.createOscillator(), g = c.createGain(), t = c.currentTime + cand;
  o.type = "triangle"; o.frequency.setValueAtTime(frecventa, t);
  g.gain.setValueAtTime(0.0001, t);
  g.gain.exponentialRampToValueAtTime(volum || 0.28, t + 0.008);
  g.gain.exponentialRampToValueAtTime(0.0001, t + durata);
  o.connect(g); g.connect(c.destination); o.start(t); o.stop(t + durata + 0.02);
}
// treptele unei game majore (do, re, mi, sol, la), urcand cu calitatea: suna placut la orice pas
var GAMA = [262, 294, 330, 392, 440, 523, 587, 659, 784, 880, 1047, 1175, 1319, 1568];
function notaPentru(q){ return GAMA[Math.min(GAMA.length - 2, Math.floor(q / 100 * (GAMA.length - 2)))]; }
function bipPas(){
  BIP.ceas = null;
  var s = BIP.ultima;
  if(!areBip() || !activ(s)){ return; }
  var q = s.blocat ? (s.calitate_la_suta || 0) : 0;
  if(s.blocat && q >= 100){
    [784, 988, 1175, 1568].forEach(function(f, i){ bipNota(f, i * 0.09, 0.12); });
    BIP.ceas = setTimeout(bipPas, 420);
  } else if(s.blocat){
    var i = GAMA.indexOf(notaPentru(q));
    bipNota(GAMA[i], 0, 0.07); bipNota(GAMA[i + 1], 0.07, 0.1);
    BIP.ceas = setTimeout(bipPas, Math.max(220, 1000 - q * 7.5));
  } else {
    bipNota(196, 0, 0.09, 0.15);
    BIP.ceas = setTimeout(bipPas, 1500);
  }
}
var VOCE_RO = null;
function voceRomana(){
  if(VOCE_RO || !window.speechSynthesis){ return VOCE_RO; }
  VOCE_RO = (speechSynthesis.getVoices() || []).filter(function(v){ return /^ro/i.test(v.lang); })[0] || null;
  return VOCE_RO;
}
if(window.speechSynthesis){ speechSynthesis.onvoiceschanged = function(){ VOCE_RO = null; voceRomana(); }; }
function voceSpune(s){
  if(!areVoce() || !activ(s) || !window.speechSynthesis){ return; }
  var text = s.blocat ? ("calitate " + (s.calitate_la_suta || 0) + ", semnal " + (s.nivel_la_suta || 0)) : "fără semnal";
  var acum = Date.now();
  if(speechSynthesis.speaking || acum - BIP.laRostit < 2500){ return; }
  if(text === BIP.rostit && acum - BIP.laRostit < 6000){ return; }
  var u = new SpeechSynthesisUtterance(text);
  u.lang = "ro-RO"; var v = voceRomana(); if(v){ u.voice = v; }
  u.rate = 1.15;
  BIP.rostit = text; BIP.laRostit = acum;
  speechSynthesis.speak(u);
}
function bipStare(s){
  BIP.ultima = s;
  if(areBip() && !BIP.ceas){ bipPas(); }
  voceSpune(s);
}
$("bip").addEventListener("click", function(){
  var i = MODURI_SUNET.map(function(m){ return m[0]; }).indexOf(BIP.mod);
  BIP.mod = MODURI_SUNET[(i + 1) % MODURI_SUNET.length][0];
  try { localStorage.setItem("hdsSunetSemnal", BIP.mod); } catch(e){}
  bipButon();
  if(areBip()){ bipContext(); if(!BIP.ceas){ bipPas(); } }
  else if(BIP.ceas){ clearTimeout(BIP.ceas); BIP.ceas = null; }
  if(!areVoce() && window.speechSynthesis){ speechSynthesis.cancel(); }
  BIP.rostit = ""; BIP.laRostit = 0;
});
$("masoara").addEventListener("click", function(){ bipContext(); });
document.addEventListener("click", function(){ if(BIP.mod !== "oprit"){ bipContext(); } }, {once: true});
bipButon();
function planifica(ms){
  if(S.ceas){ clearTimeout(S.ceas); }
  S.ceas = setTimeout(citeste, ms);
}
function citeste(){
  S.ceas = null;
  var jeton = S.jeton = (S.jeton || 0) + 1;
  // o cerere care nu se mai intoarce (Wi-Fi schimbat, interfata repornita) nu mai tine pagina pe starea veche
  var paza = setTimeout(function(){
    if(jeton !== S.jeton){ return; }
    S.jeton++;
    $("verdict").textContent = "Receptorul nu răspunde";
    $("verdict").className = "verdict rau";
    planifica(1000);
  }, 6000);
  cerere("/api/find-signal-state").then(function(s){
    clearTimeout(paza);
    if(jeton !== S.jeton){ return; }
    if(s.result){ deseneazaStarea(s); bipStare(s); }
    planifica(document.hidden ? 5000 : 500);
  }).catch(function(){ clearTimeout(paza); if(jeton === S.jeton){ planifica(3000); } });
}

$("tuner").addEventListener("change", function(){ puneSistemele(); puneFelul(); puneSatelitii(null); incarcaTranspondere().then(laSchimbare); });
$("satelit").addEventListener("change", function(){ incarcaTranspondere().then(laSchimbare); });
$("probaLnb").addEventListener("change", laSchimbare);
["tuner", "satelit", "transponder"].forEach(function(id){
  $(id).addEventListener("change", function(){ $("probaLnb").value = ""; });
});
$("transponder").addEventListener("change", function(){
  arataManual();
  if($("transponder").value === "manual" && S.lista && S.lista.length && S.stare && S.stare.tp){
    if(felAles() !== "S"){ umpleManualTC(S.stare.tp); }
    else if(S.stare.tp.orbital_position !== undefined){ umpleManual(S.stare.tp); }
  }
  laSchimbare();
});
["frecventaTC", "srC"].forEach(function(id){ $(id).addEventListener("input", laSchimbare); });
["latime", "sistemT", "modC"].forEach(function(id){ $(id).addEventListener("change", laSchimbare); });
["frecventa", "sr", "isId", "plsCod", "t2miPlp", "t2miPid"].forEach(function(id){ $(id).addEventListener("input", laSchimbare); });
["pol", "mod", "fec1", "fec2", "rolloff", "pilot", "plsMod"].forEach(function(id){ $(id).addEventListener("change", laSchimbare); });
$("multistream").addEventListener("change", function(){ arataSistemul(); laSchimbare(); });
$("t2mi").addEventListener("change", function(){ arataSistemul(); laSchimbare(); });
$("sistem").addEventListener("change", function(){ arataSistemul(); laSchimbare(); });
$("masoara").addEventListener("click", masoara);
$("programAcum").addEventListener("click", masoaraProgramul);
$("reacord").addEventListener("click", function(){ trimite("/api/find-signal-retune"); });
// Eduard 27.11 17:51: lista apare jos, neintuitiv; dupa apasare pagina coboara singura la ea
$("canale").addEventListener("click", function(){ S.duLaCanale = true; trimite("/api/find-signal-retune", new URLSearchParams({ce: "canale"})); });
$("opreste").addEventListener("click", function(){
  // ANT0712A: oprirea pleaca direct; cu antena in drum, un rand spune ce se intampla cu ea (ca pe televizor)
  clearTimeout(S.ceasAcord);
  $("probaLnb").value = "";
  var inDrum = !!(S.stare && S.stare.iesirea_opreste_antena);
  trimite("/api/find-signal-stop").then(function(d){
    if(inDrum && d && d.result !== false){ mesaj($("mesaj"), "Antena s-a oprit din drum; merge unde trebuie la următorul canal de satelit."); }
  });
});
$("rotireSemnal").addEventListener("click", function(e){
  e.preventDefault();
  if(!tunerAles().motor){ return; }
  clearTimeout(S.ceasAcord);
  if(!aWebului()){ location.href = "/motor"; return; }
  trimite("/api/find-signal-stop").then(function(d){
    if(d && d.result){ location.href = "/motor"; }
  });
});
// la inchiderea paginii masurarea se opreste si programul porneste la loc (altfel ar ramane oprit pana la 30 s)
window.addEventListener("pagehide", function(){
  if(CFG.csrf && aWebului()){ cerere("/api/find-signal-stop", "POST", new URLSearchParams(), true).catch(function(){}); }
});
document.addEventListener("visibilitychange", function(){ if(!document.hidden){ planifica(0); } });

function porneste(){
  cerere("/api/find-signal").then(function(d){
    if(!d.result){ $("subtitlu").textContent = d.message || "Tunerele nu se pot citi."; return; }
    S.date = d;
    if(!d.tunere.length){
      $("subtitlu").textContent = "Receptorul nu are niciun tuner de satelit, deci aici nu se poate măsura semnalul.";
      return;
    }
    $("subtitlu").textContent = d.initial && d.initial.din === "program" ? "Pornește de la transponderul programului de acum." :
      (d.initial && d.initial.din === "pozitie" ? "Programul de acum nu e de pe satelit: pornește de la satelitul pe care stă antena." : "");
    arata($("cardAlegere"), true);
    arata($("randTuner"), d.tunere.length > 1);
    var slot = d.initial ? d.initial.slot : d.tunere[0].slot;
    optiuni($("tuner"), d.tunere.map(function(t){ return [t.slot, t.nume]; }), slot);
    puneListe();
    puneSistemele();
    puneFelul();
    if(d.initial){
      puneSatelitii(d.initial.poz !== undefined ? d.initial.poz : (d.initial.tp ? d.initial.tp.orbital_position : null));
      puneTranspondere(d.initial, d.initial.tp);
    } else {
      puneSatelitii(null);
      incarcaTranspondere();
    }
    if(!CFG.csrf){ mesaj($("mesaj"), "Măsurarea se pornește numai dintr-un browser (nu cu cheia pentru scripturi). Aici se vede starea."); }
    deseneazaStarea(d.stare);
    planifica(500);
  }).catch(function(){ $("subtitlu").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."; });
}
porneste();
</script>
</body>
</html>
"""


# ------------------------------------------------------------------ Antenna rotation.
# The display is the same as before (moved here from plugin.py, drawing unchanged), with three fixes: when
# the position is unknown (after manual movement or a stop during transit), the antenna is no
# longer drawn at the departure or target point, and the "Now" cell explains why; the card does not turn green when the motor
# has stopped (only upon a true arrival); "Stop alone in" while a command with a ceiling is running. Below the display are the
# commands, in the same order and with the same rules as the TV screen band.
# Drawing: same as on the TV (Screens/HdsDishMotor.py), with the same digits; satellites
# come from `sateliti` of the status (orbital and degrees only), and the degrees next to the points are written as digits.
PAGINA_MOTOR = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Rotirea antenei</title>
<style>__STIL_COMUN__""" + _STIL_PAGINI + """
  svg{width:100%;height:auto;display:block;}
  .randuri{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-top:14px;}
  @media(max-width:520px){.randuri{grid-template-columns:1fr;}}
  .celula{text-align:center;min-width:0;}
  .eticheta-mica{color:var(--text-slab);font-size:.75rem;text-transform:uppercase;letter-spacing:.04em;}
  .valoare{font-size:1.05rem;margin-top:3px;overflow-wrap:anywhere;}
  .sat{color:var(--text-slab);font-size:.85rem;}
  .celula.plecare .valoare{color:#b99cff;} .celula.acum .valoare{color:#38b6ff;} .celula.tinta .valoare{color:#ffc250;}
  .bara{height:14px;border-radius:7px;background:#1b2836;overflow:hidden;margin-top:14px;}
  .bara span{display:block;height:100%;width:0;background:#2f6fa8;transition:width .25s linear;}
  .ajuns .bara span{background:var(--verde);}
  .ramas{text-align:center;margin-top:10px;font-size:.95rem;}
  .detaliu{text-align:center;margin-top:6px;color:var(--text-slab);font-size:.78rem;overflow-wrap:anywhere;}
  .gol{color:var(--text-slab);font-size:.9rem;margin:0;}
  #titlu{color:var(--text-slab);text-transform:uppercase;letter-spacing:.04em;font-size:.95rem;}
  .oprire{width:100%;min-height:56px;font-size:1.1rem;font-weight:600;}
  .oprire.misca{box-shadow:0 0 0 3px #ffb4a8;}
  .pasi{display:grid;grid-template-columns:1fr auto 1fr;gap:8px;align-items:center;margin-top:12px;}
  .marime{display:flex;align-items:center;gap:6px;}
  .marime .buton{min-width:44px;padding:10px 0;}
  .marime span{min-width:4.5em;text-align:center;font-size:.9rem;}
  @media(max-width:420px){.pasi{grid-template-columns:1fr 1fr;} .marime{grid-column:1 / span 2;grid-row:2;justify-content:center;}}
  .stare-comenzi{font-size:.9rem;line-height:1.5;}
  .limite-oprite{color:#ff8f7f;font-weight:600;}
  .limite-stare{font-size:.9rem;line-height:1.5;margin:4px 0 8px;padding:8px 10px;border-left:3px solid #38b6ff;background:rgba(56,182,255,.06);}
  .limite-stare.oprite{border-left-color:#ff8f7f;}
  .limite-stare p{margin:0;}
  .limite-stare .nota{margin-top:4px;}
</style>
</head>
<body>
<main>
<h1>Rotirea antenei</h1>
<p class="subtitlu" id="subtitlu"></p>
<div class="card" id="cutie">
  <h2 id="titlu">Se încarcă...</h2>
  <div id="continut"><p class="gol">Se citește starea motorului...</p></div>
  <div id="bareMotor" hidden>
    <label for="calitateMotor" id="calitateMotorText">Calitate</label>
    <progress id="calitateMotor" max="100" value="0" style="display:block;width:100%;height:38px;margin:12px 0 24px"></progress>
    <label for="putereMotor" id="putereMotorText">Putere</label>
    <progress id="putereMotor" max="100" value="0" style="display:block;width:100%;height:38px;margin:12px 0 24px"></progress>
  </div>
</div>

<div class="card" id="cardComenzi">
  <h2>Comenzi</h2>
  <p class="mesaj" id="motivMotor"></p>
  <div id="comenzi" class="ascuns">
    <div id="randTunerMotor">
      <label class="eticheta" for="tunerMotor">Tunerul cu motor</label>
      <select id="tunerMotor"></select>
    </div>
    <div class="stare-comenzi" id="stareComenzi"></div>
    <p class="nota"><a href="/settings?id=usage">Păstrează programul la reglajul fin al antenei: Da / Nu</a></p>
    <div class="stare-comenzi" id="limite"></div>
    <div class="mesaj avert" id="mesajMotor" role="status"></div>
    <div class="stare-comenzi" id="semnalMotor"></div>
    <a id="salveazaMotor" href="#pozitie" hidden>Poziții memorate</a>
    <button type="button" class="buton secundar" id="motorTone" aria-pressed="false"></button>
    <div class="butoane"><button type="button" class="buton rosu oprire" id="oprire">Oprește motorul</button></div>
    <div class="pasi">
      <button type="button" class="buton secundar" id="pasVest">Pas spre vest</button>
      <div class="marime">
        <button type="button" class="buton secundar" id="pasMic" aria-label="Pas mai mic">-</button>
        <span id="pas">Pas: 1</span>
        <button type="button" class="buton secundar" id="pasMare" aria-label="Pas mai mare">+</button>
      </div>
      <button type="button" class="buton secundar" id="pasEst">Pas spre est</button>
    </div>
    <div class="butoane">
      <button type="button" class="buton secundar" id="contVest">Mișcare spre vest</button>
      <button type="button" class="buton secundar" id="contEst">Mișcare spre est</button>
    </div>
    <p class="nota">Mișcarea fără oprire merge până la a doua apăsare, până la Oprește motorul sau până la oprirea singură. Cât se mișcă motorul, orice comandă doar îl oprește.</p>
    <div class="butoane"><button type="button" class="buton secundar" id="reglajFin">Reglaj fin automat</button>
      <button type="button" class="buton" id="memoreazaReglaj" hidden></button></div>
    <p class="nota"><a href="/settings?id=hds_osd_semnal&amp;setare=config.usage.hds_motor_confirma_reglaj">Confirmarea numărului după reglajul fin</a></p>
    <p class="nota">Receptorul caută singur, cu pași mici spre vest și spre est, locul cu semnalul cel mai bun pe satelitul măsurat și oprește antena acolo. Durează 1-5 minute; orice comandă îl oprește.</p>

    <h3>Mergi la satelit</h3>
    <select id="satelitMotor" aria-label="Satelitul"></select>
    <p class="nota" id="usals"></p>
    <p class="nota"><a id="legaturaLoc" href="/antenna/location">Schimbă locul antenei</a></p>
    <div class="butoane"><button type="button" class="buton" id="mergiSatelit">Mergi la satelit</button><button type="button" class="buton" id="reperSatelit">Reperul 0, apoi satelitul ales</button></div>
    <details id="ghidMotor">
      <summary>Am mutat antena. Realiniere USALS</summary>
      <p class="nota">Verifică locul antenei, verticalitatea stâlpului și elevația motorului.</p>
      <label id="alegeReper" for="reperMotor">Alege un satelit puternic. Bip la LOCK.</label>
      <select id="reperMotor"></select>
      <p class="nota" id="sfatMotor"></p>
      <button type="button" class="buton" id="aliniaza" disabled>Realiniere USALS</button>
    </details>
    <div id="unghiManual" hidden>
      <label for="unghiMotor">Manual motor angle</label>
      <input class="text" id="unghiMotor" inputmode="decimal" value="0.00">
      <p class="nota">Enter a motor angle from -90 to 90 degrees (east +, west -).</p>
      <button type="button" class="buton" id="mergiUnghi">Move to motor angle</button>
    </div>

    <h3>Măsoară semnalul pe</h3>
    <select id="satelitAscultat" aria-label="Măsoară semnalul pe"></select>
    <label for="transponderMotor">Transponder / frecvență</label>
    <select id="transponderMotor"></select>
    <div id="manualMotor" hidden>
      <label for="tpFrecventa">Frecvență (MHz)</label><input id="tpFrecventa" class="text" inputmode="numeric" value="11000">
      <label for="tpSr">Rata de simbol (kSymb/s)</label><input id="tpSr" class="text" inputmode="numeric" value="27500">
      <label for="tpPol">Polarizare</label><select id="tpPol"><option value="0">H</option><option value="1">V</option><option value="2">L</option><option value="3">R</option></select>
      <label for="tpSistem">Sistem</label><select id="tpSistem"><option value="0">DVB-S</option><option value="1">DVB-S2</option></select>
      <label for="tpMod">Modulație</label><select id="tpMod"><option value="1">QPSK</option><option value="2">8PSK</option></select>
    </div>
    <p class="nota">Antena nu se mișcă. După poziția 0 sau după pași vezi aici dacă antena a ajuns pe satelitul căutat.</p>
    <div class="butoane"><button type="button" class="buton secundar" id="asculta">Măsoară semnalul pe acest satelit</button></div>

    <h3>Poziții memorate</h3>
    <select id="pozitieMemorata" aria-label="Poziții memorate" hidden></select>
    <label class="eticheta" for="pozitie">Numărul poziției (1-255)</label>
    <input class="text" id="pozitie" inputmode="numeric" value="1">
    <div class="butoane">
      <button type="button" class="buton" id="pastreaza" hidden></button>
      <button type="button" class="buton secundar" id="laPozitie">Mergi la poziția memorată</button>
      <button type="button" class="buton secundar" id="memoreaza">Memorează aici poziția</button>
      <button type="button" class="buton secundar" id="laZero">Mergi la poziția 0 (referința motorului)</button>
    </div>
    <p class="nota" id="pastrareMotiv"></p>

    <h3>Limite</h3>
    <div class="limite-stare" id="limiteStare" role="status"></div>
    <p class="nota">Comenzile de mai jos se trimit motorului; starea de deasupra se schimbă după ce pleacă.</p>
    <div class="butoane">
      <button type="button" class="buton secundar" id="limitaEst">Limita de est este aici</button>
      <button type="button" class="buton secundar" id="limitaVest">Limita de vest este aici</button>
      <button type="button" class="buton secundar" id="limitePornite">Pornește limitele</button>
      <button type="button" class="buton rosu" id="limiteOprite">Oprește limitele (periculos)</button>
    </div>
    <div class="intrebare ascuns" id="intrebareMotor"></div>

    <div class="butoane"><button type="button" class="buton secundar" id="termina">Termină și dă tunerul înapoi</button></div>
    <p class="nota" id="notaProgram"></p>
  </div>
</div>

""" + _SUBSOL + """
</main>
<script>""" + _JS_COMUN + """
// Acelasi desen ca pe televizor (Screens/HdsDishMotor.py: deseneazaRotirea si deseneazaFaraTinta), in SVG, cu aceleasi
// cifre: satelitii sunt puncte pe bolta, plecarea (violet) si tinta (aurie) mai mari si cu gradele langa ele, antena
// lata sta in centru si se roteste, raza semnalului e un con ascutit la satelit si lat la antena. Unghiurile ca in
// eCanvas si ca in SVG: grade, 0 = dreapta, pozitiv = in sensul acelor de ceas pe ecran (180 = vest/stanga, 270 = sus,
// 360 = est/dreapta). In SVG intra numai cifre si etichetele gradelor scrise de receptor (scapate): niciun nume.
const CX = 430, CY = 192, RAZA = 156, MARGINE = 4;
const TALER_DEPARTE = 16, TALER_RAZA = 40, TALER_DESCHIDERE = 50, TALER_GROS = 8, ETICHETA_L = 86, ETICHETA_I = 24;
const C = {fond: "#101820", arc: "#2d4356", facut: "#38b6ff", satelit: "#6f8ba3", plecare: "#b99cff", tinta: "#ffc250",
  antena: "#f2f6fa", brat: "#bfd4e6"};
// raza semnalului, doua straturi: [culoare, opacitate]; pe televizor octetul de sus e transparenta (C0 = 0,25 opac)
const CON_MERS = [["#38b6ff", 0.25], ["#38b6ff", 0.44]], CON_SOSIT = [["#ffc250", 0.28], ["#ffc250", 0.5]];
const z = v => v.toFixed(2);
function pe(unghi, raza, cx, cy){
  const a = unghi * Math.PI / 180;
  return [(cx === undefined ? CX : cx) + raza * Math.cos(a), (cy === undefined ? CY : cy) + raza * Math.sin(a)];
}
function drumArc(cx, cy, raza, de_la, pana_la){
  const [x0, y0] = pe(de_la, raza, cx, cy), [x1, y1] = pe(pana_la, raza, cx, cy);
  return `M ${z(x0)} ${z(y0)} A ${z(raza)} ${z(raza)} 0 ${pana_la - de_la > 180 ? 1 : 0} 1 ${z(x1)} ${z(y1)}`;
}
function arcSvg(cx, cy, raza, de_la, pana_la, culoare, gros){
  return `<path d="${drumArc(cx, cy, raza, de_la, pana_la)}" fill="none" stroke="${culoare}" stroke-width="${gros}" stroke-linecap="round"/>`;
}
function linieSvg(a, b, culoare, gros){
  return `<line x1="${z(a[0])}" y1="${z(a[1])}" x2="${z(b[0])}" y2="${z(b[1])}" stroke="${culoare}" stroke-width="${gros}" stroke-linecap="round"/>`;
}
function cercSvg(p, r, culoare){ return `<circle cx="${z(p[0])}" cy="${z(p[1])}" r="${r}" fill="${culoare}"/>`; }
function poligonSvg(puncte, culoare, opac){
  const o = opac === undefined ? "" : ` fill-opacity="${opac}"`;
  return `<polygon points="${puncte.map(q => z(q[0]) + "," + z(q[1])).join(" ")}" fill="${culoare}"${o}/>`;
}
// etichetele gradelor vin de la receptor (HdsMotorStare.stareJson: la_scurt, de_la_scurt), aceleasi ca pe televizor
// (Screens/HdsDishMotor.py, gradeScurt), in limba meniului: „19,2°E”, „5.0°W”; pagina nu le mai scrie singura
function scapat(t){
  return String(t === undefined || t === null ? "" : t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
// eticheta punctului de la `unghi`: lipita de bolta pe dinafara, spre stanga la vest, spre dreapta la est, centrata sus
function cutieEticheta(unghi){
  const [x, y] = pe(unghi, RAZA + 13), c = Math.cos(unghi * Math.PI / 180), s = Math.sin(unghi * Math.PI / 180);
  const stanga = Math.min(Math.max(0, x + c * ETICHETA_L / 2 - ETICHETA_L / 2), 860 - ETICHETA_L);
  const sus = Math.min(Math.max(0, y + s * ETICHETA_I / 2 - ETICHETA_I / 2), 250 - ETICHETA_I);
  return [stanga, sus, c < -0.3 ? "end" : (c > 0.3 ? "start" : "middle")];
}
function seSuprapun(a, b){
  return !(a[0] + ETICHETA_L + 4 <= b[0] || b[0] + ETICHETA_L + 4 <= a[0] || a[1] + ETICHETA_I + 4 <= b[1] || b[1] + ETICHETA_I + 4 <= a[1]);
}
function etichetaSvg(cutie, culoare, text){
  const x = cutie[2] === "end" ? cutie[0] + ETICHETA_L : (cutie[2] === "start" ? cutie[0] : cutie[0] + ETICHETA_L / 2);
  return `<text x="${z(x)}" y="${z(cutie[1] + ETICHETA_I / 2)}" fill="${culoare}" font-size="19" text-anchor="${cutie[2]}" dominant-baseline="central">${text}</text>`;
}
// antena rotita spre `unghi`: stalpul si talpa (fixe), bratul, talerul lat, bratul LNB-ului si sarmele, LNB-ul, butucul
function antenaSvg(unghi){
  const a = unghi * Math.PI / 180, ux = Math.cos(a), uy = Math.sin(a), nx = -uy, ny = ux;
  let s = linieSvg([CX, CY], [CX, CY + 26], C.brat, 6);
  s += poligonSvg([[CX - 20, CY + 32], [CX + 20, CY + 32], [CX + 9, CY + 22], [CX - 9, CY + 22]], C.brat);
  const v = [CX + TALER_DEPARTE * ux, CY + TALER_DEPARTE * uy], f = [v[0] + TALER_RAZA * ux, v[1] + TALER_RAZA * uy];
  s += linieSvg([CX, CY], v, C.brat, 6);
  s += arcSvg(f[0], f[1], TALER_RAZA, unghi + 180 - TALER_DESCHIDERE, unghi + 180 + TALER_DESCHIDERE, C.antena, TALER_GROS);
  const focar = [v[0] + TALER_RAZA / 2 * ux, v[1] + TALER_RAZA / 2 * uy];
  s += linieSvg(v, focar, C.brat, 2.5);
  for (const semn of [-1, 1])
    s += linieSvg(pe(unghi + 180 + semn * (TALER_DESCHIDERE - 5), TALER_RAZA, f[0], f[1]), focar, C.brat, 1.4);
  s += poligonSvg([[-4, -5], [3, -5], [5, -3], [5, 3], [3, 5], [-4, 5]]
    .map(([l, t]) => [focar[0] + l * ux + t * nx, focar[1] + l * uy + t * ny]), C.tinta);
  s += cercSvg([CX, CY], 8, C.antena) + `<circle cx="${CX}" cy="${CY}" r="11.5" fill="none" stroke="${C.facut}" stroke-width="2"/>`;
  return s;
}
// capetele boltii in grade; vazut din spatele antenei (setarea config.usage.hds_motor_din_spate) cu locul stiut, simetric
// fata de sud (longitudinea locului), ca sudul sa fie in varful curbei: aceeasi regula ca pe televizor (HdsDishMotor.capeteBolta)
function capeteBolta(de_la, la, dinSpate, sud){
  let jos = Math.min(de_la, la) - MARGINE, sus = Math.max(de_la, la) + MARGINE;
  if (dinSpate && sud !== null && sud !== undefined){
    const dd = Math.max(Math.abs(jos - sud), Math.abs(sus - sud));
    jos = sud - dd; sus = sud + dd;
  }
  return [jos, sus];
}
// bolta intreaga (locul stabilit, d.bolta din HdsMotorStare.boltaJson): unghiul motorului 0 (sudul) sus, orizontul din vest in
// stanga si cel din est in dreapta (oglindit vazut din spate); satelitii din afara sub linia orizontului, ca pe televizor
// (HdsDishMotor.unghiEcranBolta si unghiEcranAfara)
function unghiBolta(unghi, a, dinSpate){
  const p = a ? Math.max(-1, Math.min(1, unghi / a)) : 0;
  return 270 + 90 * (dinSpate ? -p : p);
}
function unghiAfara(unghi, a, dinSpate){
  if (Math.abs(unghi) <= a) return unghiBolta(unghi, a, dinSpate);
  const jos = Math.min(8, 2 + (Math.abs(unghi) - a) * 0.5);
  return ((unghi > 0) !== !!dinSpate) ? 360 + jos : 180 - jos;
}
function deseneaza(d){
  const repaus = !!d.repaus;
  if (repaus) {
    const r = d.repaus, angle = r.bolta.acum === null ? 0 : r.bolta.acum;
    d = Object.assign({}, r, {de_la_grade: null, la_grade: r.pozitie_grade,
      bolta: Object.assign({}, r.bolta, {de_la: angle, la: angle})});
  }
  const view = typeof matchMedia === "function" && matchMedia("(max-width:520px)").matches ? "160 0 540 250" : "0 0 860 250";
  let s = `<rect width="860" height="250" fill="${C.fond}"/>`;
  if (!repaus && d.la_grade === null) {
    // Manual steps have a direction but no reliable position or destination.
    s += arcSvg(CX, CY, RAZA, 180, 360, C.arc, 4) + antenaSvg(270);
    if (d.directie === "est" || d.directie === "vest") {
      // estul in dreapta, ca pe bolta; in stanga cand desenul e vazut din spatele antenei
      const semn = (d.directie === "est" ? 1 : -1) * (d.din_spate ? -1 : 1), r = RAZA * 0.62, inceput = 270 - semn * 32, capat = 270 + semn * 32;
      s += arcSvg(CX, CY, r, Math.min(inceput, capat), Math.max(inceput, capat), C.facut, 7);
      s += poligonSvg([pe(capat + semn * 9, r), pe(capat - semn, r - 12), pe(capat - semn, r + 12)], C.facut);
    }
    return `<svg viewBox="${view}" role="img" aria-label="Antena și drumul ei">${s}</svg>`;
  }
  // plecarea nestiuta, estimata din ultima pozitie prinsa cu semnal (MOT1): antena se misca pe arc dupa viteza motorului
  if (d.de_la_grade === null && d.pozitie_grade === null && d.plecare_estimata_grade !== null && d.plecare_estimata_grade !== undefined &&
      d.pozitie_estimata_grade !== null && d.pozitie_estimata_grade !== undefined)
    d = Object.assign({}, d, {de_la_grade: d.plecare_estimata_grade, pozitie_grade: d.pozitie_estimata_grade,
      de_la_scurt: d.plecare_estimata_scurt, de_la_orbital: d.plecare_estimata_orbital,
      bolta: d.bolta ? Object.assign({}, d.bolta, {de_la: d.bolta.de_la_estimat, acum: d.bolta.acum_estimat}) : null});
  const plecare = d.de_la_grade !== null, de_la = plecare ? d.de_la_grade : d.la_grade, la = d.la_grade;
  const [jos, sus] = capeteBolta(de_la, la, d.din_spate, d.sud_grade);
  // 180 = stanga, 360 = dreapta; vazut din spate, oglinda (estul in stanga), ca HdsDishMotor._unghi
  const u = g => { const p = Math.min(1, Math.max(0, sus <= jos ? 0.5 : (g - jos) / (sus - jos))); return 180 + 180 * (d.din_spate ? 1 - p : p); };
  const B = (d.bolta && d.bolta.la !== null && d.bolta.de_la !== null) ? d.bolta : null;
  // Keep the neutral dish but omit the beam when only the destination is known.
  const stiuta = d.pozitie_grade !== null;
  const uDeLa = B ? unghiBolta(B.de_la, B.a, d.din_spate) : u(de_la), uLa = B ? unghiBolta(B.la, B.a, d.din_spate) : u(la);
  const uAcum = !stiuta ? uDeLa : (B && B.acum !== null ? unghiBolta(B.acum, B.a, d.din_spate) : u(d.pozitie_grade));
  if (stiuta) {
    // raza semnalului: varful pe bolta, unde e indreptata antena, baza pe gura talerului; aurie cand a ajuns pe tinta
    const f = pe(uAcum, TALER_DEPARTE + TALER_RAZA), varf = pe(uAcum, RAZA);
    const straturi = repaus || (d.a_ajuns && d.pozitie_confirmata && !d.manual && !d.fara_semnal_la_sosire) ? CON_SOSIT : CON_MERS;
    [TALER_DESCHIDERE, TALER_DESCHIDERE * 0.45].forEach((deschidere, i) => {
      s += poligonSvg([varf, pe(uAcum + 180 - deschidere, TALER_RAZA, f[0], f[1]), pe(uAcum + 180 + deschidere, TALER_RAZA, f[0], f[1])],
        straturi[i][0], straturi[i][1]);
    });
  }
  // bolta: tot drumul subtire, apoi bucata facuta, mai groasa si aprinsa
  s += arcSvg(CX, CY, RAZA, 180, 360, C.arc, 4);
  const mic = Math.min(uDeLa, uAcum), mare = Math.max(uDeLa, uAcum);
  if (stiuta && plecare && mare - mic > 0.05) s += arcSvg(CX, CY, RAZA, mic, mare, C.facut, 6);
  // ceilalti sateliti ai tunerului: puncte de alta culoare decat bolta, putin mai groase decat ea
  if (B) {
    // sudul (unghiul motorului 0) si limitele motorului: semne scurte pe dinafara boltii; satelitii cu canale: pe bolta sau,
    // din afara, inele rosii (sub orizont: sub linia orizontului)
    [[0, C.arc], [B.limita_vest, "#ffa040"], [B.limita_est, "#ffa040"]].forEach(function(x){
      if (x[0] === null || x[0] === undefined) return;
      const ua = unghiBolta(x[0], B.a, d.din_spate), p0 = pe(ua, RAZA + 4), p1 = pe(ua, RAZA + 13);
      s += `<line x1="${z(p0[0])}" y1="${z(p0[1])}" x2="${z(p1[0])}" y2="${z(p1[1])}" stroke="${x[1]}" stroke-width="2.5" stroke-linecap="round"/>`;
    });
    for (const sat of (B.sateliti || [])) {
      if (sat.afara) {
        const p = pe(unghiAfara(sat.unghi, B.a, d.din_spate), RAZA);
        s += `<circle cx="${z(p[0])}" cy="${z(p[1])}" r="5.5" fill="none" stroke="#ff6b6b" stroke-width="1.8"/>`;
      } else s += cercSvg(pe(unghiBolta(sat.unghi, B.a, d.din_spate), RAZA), 4.5, C.satelit);
    }
  } else for (const sat of (d.sateliti || []))
    if (sat.orbital !== d.de_la_orbital && sat.orbital !== d.la_orbital && sat.grade >= jos && sat.grade <= sus)
      s += cercSvg(pe(u(sat.grade), RAZA), 4.5, C.satelit);
  // plecarea (violet) si tinta (aurie, cu un inel in jur), mai mari decat punctele obisnuite
  if (plecare) s += cercSvg(pe(uDeLa, RAZA), 6.5, C.plecare);
  const cutieLa = cutieEticheta(uLa), puse = [];
  if (la !== null) {
    const t = pe(uLa, RAZA);
    s += `<circle cx="${z(t[0])}" cy="${z(t[1])}" r="11" fill="none" stroke="${C.tinta}" stroke-opacity="0.5" stroke-width="1.6"/>` + cercSvg(t, 7, C.tinta);
    s += etichetaSvg(cutieLa, C.tinta, scapat(d.la_scurt));
    puse.push(cutieLa);
  }
  s += antenaSvg(stiuta ? uAcum : 270);
  if (plecare) {
    const cutieDeLa = cutieEticheta(uDeLa);
    if (!seSuprapun(cutieDeLa, cutieLa)) { s += etichetaSvg(cutieDeLa, C.plecare, scapat(d.de_la_scurt)); puse.push(cutieDeLa); }
  }
  if (B) {
    // Current position and target take precedence over limit labels.
    for (const side of ["vest", "est"]) {
      const label = B["limita_" + side + "_scurt"];
      if (!label) continue;
      const box = cutieEticheta(unghiBolta(B["limita_" + side], B.a, d.din_spate));
      if (!puse.some(c => seSuprapun(box, c))) {
        s += etichetaSvg(box, "#ffa040", scapat(label));
        puse.push(box);
      }
    }
    [[-B.a, B.vest_scurt], [B.a, B.est_scurt], [0, B.sud_scurt]].forEach(function(x){
      const cutie = cutieEticheta(unghiBolta(x[0], B.a, d.din_spate));
      if (x[1] && !puse.some(function(c){ return seSuprapun(cutie, c); })) { s += etichetaSvg(cutie, "#8aa2b8", scapat(x[1])); puse.push(cutie); }
    });
  }
  return `<svg viewBox="${view}" role="img" aria-label="Antena și drumul ei">${s}</svg>`;
}
// o zecimala mereu, ca pe televizor („%.1f”): „17,0 grade”, nu „17 grade”
function nr(x){ return (Math.round(x * 10) / 10).toFixed(1).replace(".", ","); }
function celula(eticheta, valoare, sat, fel){
  const c = el("div", "celula" + (fel ? " " + fel : ""));
  c.appendChild(el("div", "eticheta-mica", eticheta));
  c.appendChild(el("div", "valoare", valoare));
  c.appendChild(el("div", "sat", sat || ""));
  return c;
}
// readucerea antenei dupa pierderea semnalului (HdsMotorPozitie.stareReaducere, in /api/motor): numai aici, nu pe televizor
function notaReaducere(d){
  const r = d.readucere || {};
  if (!r.activa) return "";
  const unde = r.sat_text || "satelitul canalului";
  // verificarea pe alt transponder al aceluiasi satelit, inaintea oricarei rotiri (fara comanda spre motor)
  if (r.verificare) return "Fără semnal pe " + unde + ": se verifică alt transponder al satelitului (" + r.verificare.tp_text + ", " + r.verificare.referinta + " din " + r.verificare.referinte + "), fără rotirea antenei.";
  if (r.la_loc) {
    let t = "Antena e la locul ei pe " + unde + ": se recepționează " + r.la_loc.tp_text + ". Transponderul canalului nu emite acum, deci antena nu se rotește";
    if (r.urmatoarea_s !== null && r.urmatoarea_s !== undefined) t += "; următoarea verificare peste " + secunde(r.urmatoarea_s);
    return t + ".";
  }
  if (r.in_curs && r.ocolire) {
    // ocolirea: prin alt satelit, apoi inapoi (HdsMotorPozitie, stareReaducere)
    const prin = r.ocolire.prin_text || "altă poziție";
    if (r.ocolire.faza === "inapoi") return "Readucerea antenei pe " + unde + " după pierderea semnalului: încercarea " + r.incercari + ", prin " + prin + "; antena se întoarce pe " + unde + ".";
    return "Readucerea antenei pe " + unde + " după pierderea semnalului: încercarea " + r.incercari + ", prin " + prin + ", în curs.";
  }
  if (r.in_curs) return "Readucerea antenei pe " + unde + " după pierderea semnalului: încercarea " + r.incercari + ", în curs.";
  // oprita dupa 3 incercari fara semnal (HdsMotorPozitie, READUCERE_INCERCARI_MAX): antena nu se mai misca singura
  if (r.oprita) return "Antena nu prinde semnal pe " + unde + " nici după " + r.incercari + " încercări de readucere, așa că receptorul nu o mai mișcă. Verifică antena, LNB-ul și cablul. Pentru o nouă încercare, deschide Găsire semnal sau Rotirea antenei. În Rotirea antenei, la Poziții memorate, poți alege reperul 0, apoi satelitul.";
  const u = r.ultima || {};
  if (r.semnal_revenit) {
    let t = "Semnalul a revenit pe " + unde + " după readucerea antenei (încercarea " + r.incercari + ")";
    if (u.dupa_ms !== undefined && u.dupa_ms >= 0) t += ", la " + secunde(Math.round(u.dupa_ms / 1000));
    return t + ".";
  }
  let t = "Fără semnal pe " + unde + " de " + secunde(r.fara_semnal_s) + "; încercări de readucere a antenei: " + r.incercari;
  if (r.urmatoarea_s !== null && r.urmatoarea_s !== undefined) t += ", următoarea peste " + secunde(r.urmatoarea_s);
  return t + ".";
}
function afiseaza(d){
  const titlu = $("titlu"), continut = $("continut");
  const frame = d.repaus ? JSON.stringify([d.repaus, notaReaducere(d), matchMedia("(max-width:520px)").matches]) : null;
  if (frame && frame === S.frame && !$("subtitlu").textContent) return;
  S.frame = frame;
  // verde numai la o sosire adevarata; dupa o oprire (manual) miscarea s-a terminat, dar antena nu a ajuns nicaieri stiut;
  // dupa timpul maxim fara semnal (fara_semnal_la_sosire) nu se stie nici ca a ajuns
  $("cutie").className = "card" + (d.a_ajuns && d.pozitie_confirmata && !d.manual && !d.fara_semnal_la_sosire ? " ajuns" : "");
  goleste(continut);
  continut.insertAdjacentHTML("beforeend", deseneaza(d));
  if (d.incarcare) return;
  if (!d.activ){
    titlu.textContent = "Antena nu se rotește";
    if (d.repaus && d.repaus.sat_text) continut.appendChild(el("p", "nota", d.repaus.sat_text));
    if (notaReaducere(d)) continut.appendChild(el("p", "nota", notaReaducere(d)));
    $("subtitlu").textContent = "";
    return;
  }
  // textul vine de la receptor (HdsMotorStare._textStare); cand lipseste nu se spune nimic despre miscare
  titlu.textContent = d.stare_text || "Rotirea antenei";
  const randuri = el("div", "randuri");
  // plecarea nestiuta (MOT1): fara "necunoscut"; plecarea estimata, cand e
  if (d.plecare_nestiuta) randuri.appendChild(celula(d.plecare_estimata_text ? "De la (estimat)" : "", d.plecare_estimata_text || "", "", "plecare"));
  else randuri.appendChild(celula("De la", d.de_la_text, d.de_la_nume, "plecare"));
  randuri.appendChild(celula("Acum (estimat)", d.pozitie_grade === null ? (d.pozitie_estimata_text || d.curent_text ||
    (d.plecare_nestiuta ? "" : d.pozitie_text)) : d.pozitie_text, "", "acum"));
  randuri.appendChild(celula("Până la", d.la_text, d.la_nume, "tinta"));
  continut.appendChild(randuri);
  // plecarea nestiuta: bara estimata (din drumul estimat sau din timp, MOT1)
  const proc = d.procent >= 0 ? d.procent : (d.procent_estimat >= 0 ? d.procent_estimat : 0);
  const bara = el("div", "bara"), plin = el("span");
  plin.style.width = proc + "%";
  bara.appendChild(plin);
  continut.appendChild(bara);
  // plecarea nestiuta sau timpul maxim trecut fara semnal: randul vine gata de la receptor, ca pe televizor
  if (d.ramas_text && !d.manual) continut.appendChild(el("div", "ramas", d.ramas_text));
  else if (d.a_ajuns) continut.appendChild(el("div", "ramas", d.stare_text));
  else if (d.grade_ramase === null) continut.appendChild(el("div", "ramas", "Motorul merge, timpul nu se poate estima"));
  // timpul prezis a trecut: nici „0 s”, nici un timp inventat (acelasi text ca pe televizor)
  else if (d.intarziat || d.secunde_ramase === null || d.secunde_ramase === undefined)
    continut.appendChild(el("div", "ramas", "Aproape gata, se așteaptă semnalul pe satelitul nou"));
  else continut.appendChild(el("div", "ramas", `Mai are de mers ${nr(d.grade_ramase)} grade, aproximativ ${secunde(d.secunde_ramase)}`));
  if (d.oprire_automata_s !== null && d.oprire_automata_s !== undefined && !d.a_ajuns)
    continut.appendChild(el("div", "ramas", "Oprire singură în " + secunde(d.oprire_automata_s)));
  const det = [];
  if (d.comanda_text) det.push("comanda " + d.comanda_text);
  // unghiul motorului explicat (MOT1): 0 = sudul locului
  if (d.unghi_motor !== null) det.push("antena la " + nr(Math.abs(d.unghi_motor)) + (d.unghi_motor >= 0 ? "° spre est de sud" : "° spre vest de sud"));
  // gradele de motor (unghiul orar USALS) cand se stiu coordonatele, altfel diferenta pozitiilor orbitale
  if (d.grade_total !== null) det.push((d.unghi_real ? "rotire " : "drum total ") + nr(d.grade_total) + " grade");
  det.push("tuner " + (d.slot + 1));
  continut.appendChild(el("div", "detaliu", det.join("   |   ")));
  // viteza motorului: presupusa pana la prima mutare masurata, apoi invatata din mutarile lui (acelasi text ca pe televizor)
  if (d.viteza_text) continut.appendChild(el("div", "detaliu viteza", d.viteza_text));
  // ultimul semnal prins de acest receptor pe pozitia tinta (istoricul semnalului), acelasi rand ca pe televizor
  if (d.istoric_text) continut.appendChild(el("div", "detaliu", d.istoric_text));
  if (notaReaducere(d)) continut.appendChild(el("div", "detaliu", notaReaducere(d)));
  $("subtitlu").textContent = "Poziția din timpul mersului este estimată: motorul nu o raportează.";
}

// ---- comenzile: aceleasi functii ca tastele ecranului de pe televizor (Components/HdsMotorComenzi.py)
var S = {info: null, comenzi: {}, frame: null, bataie: 0, trimis: false};
const MISCARE = ["misca_manual", "misca_nucleu", "trimite", "oprire"];

function slotAles(){ return $("tunerMotor").value || (S.info ? String(S.info.slot) : ""); }
let motorInfoGeneration = 0;
function pozitiiMemorate(d){
  const list = $("pozitieMemorata"), input = $("pozitie"), rows = d.memorate || [];
  if (S.slotPozitie !== d.slot) S.pozitieScrisa = false;
  S.slotPozitie = d.slot;
  const current = rows.find(row => row.orbital === d.curent);
  if (!S.pozitieScrisa) input.value = String(current ? current.numar : (d.pastrare || {}).pozitie || (rows.length ? "" : 1));
  // A refresh must not silently reassign a number the user already picked.
  const selected = rows.find(row => row.numar === Number(input.value));
  if (S.pozitieScrisa && S.orbitalScris !== (selected ? selected.orbital : -1)){
    input.value = "";
    S.orbitalScris = -1;
    mesaj($("mesajMotor"), "Setările tunerului s-au schimbat. Alege din nou.", true);
  }
  list.hidden = !rows.length;
  optiuni(list, [["", "Introducere manuală"]].concat(rows.map(row => [row.numar, row.text])),
    input.value && selected ? selected.numar : "");
}
function scriePozitie(){
  S.pozitieScrisa = true;
  const row = ((S.info || {}).memorate || []).find(r => r.numar === Number($("pozitie").value));
  S.orbitalScris = row ? row.orbital : -1;
  $("pozitieMemorata").value = row ? String(row.numar) : "";
}
$("pozitieMemorata").addEventListener("change", function(){
  $("pozitie").value = this.value;
  scriePozitie();
});
$("pozitie").addEventListener("input", scriePozitie);
function incarcaInfo(){
  const slot = slotAles();
  const generation = ++motorInfoGeneration;
  const args = new URLSearchParams();
  if(slot !== "") args.set("slot", slot);
  if($("ghidMotor").open) args.set("aliniere", "1");
  if($("satelitAscultat").value !== "") args.set("tp_orbital", $("satelitAscultat").value);
  return cerere("/api/motor-commands?" + args).then(function(d){
    if(generation !== motorInfoGeneration) return;
    if (!d.result) return;
    S.info = d;
    optiuni($("tunerMotor"), d.tunere.map(t => [t.slot, t.nume]), d.slot);
    arata($("randTunerMotor"), d.tunere.length > 1);
    const ales = $("satelitMotor").value;
    optiuni($("satelitMotor"), d.sateliti.map(s => [s.orbital, s.text]), ales !== "" ? ales : (d.curent !== null ? d.curent : ""));
    if(d.aliniere){
      const select = $("reperMotor"), best = d.aliniere.propus;
      const sats = d.sateliti.filter(s => d.aliniere.sateliti.includes(s.orbital));
      const keep = select.dataset.slot === String(d.slot) && select.value !== "";
      optiuni(select, sats.map(s => [s.orbital, s.text]), keep ? select.value : (best == null ? d.curent : best));
      select.dataset.slot = String(d.slot);
      select.dataset.best = best == null ? "" : String(best);
      $("aliniaza").disabled = !sats.length;
    }
    // satelitul pe care se masoara semnalul (antena nu se misca) si pozitia pastrata pentru el (cererea AS535)
    const ascultat = $("satelitAscultat").value;
    optiuni($("satelitAscultat"), d.sateliti.map(s => [s.orbital, s.text]), ascultat !== "" ? ascultat : (d.curent !== null ? d.curent : ""));
    const tp = $("transponderMotor");
    const old = tp.dataset.orbital === String(d.transponder_orbital) ? tp.value : "";
    optiuni(tp, (d.transpondere || []).map(t => [t.id, t.text]).concat([["manual", "Introducere manuală"]]), old);
    tp.dataset.orbital = String(d.transponder_orbital);
    $("manualMotor").hidden = tp.value !== "manual";
    const p = d.pastrare || {};
    $("pastreaza").hidden = !p.text || !!p.motiv;
    $("pastreaza").textContent = p.text || "";
    $("pastrareMotiv").textContent = p.motiv || "";
    pozitiiMemorate(d);
    // fara locul antenei „Mergi la satelit” nu porneste (motorul USALS calculeaza unghiul din el)
    $("usals").textContent = d.loc_nestabilit ? "Locul antenei nu e stabilit, deci „Mergi la satelit” nu pornește. Alege-l mai întâi." : (d.usals || "");
    $("unghiManual").hidden = !d.unghi_manual;
    // toti satelitii sub orizont din locul scris (lista goala): motivul, ca in banda televizorului
    if (!d.loc_nestabilit && d.sub_orizont) $("usals").textContent = d.sub_orizont;
    $("usals").classList.toggle("eroare", !!(d.loc_nestabilit || d.sub_orizont));
    deseneazaComenzile(d.comenzi || {});
  }).catch(function(){});
}
function deseneazaComenzile(c){
  S.comenzi = c;
  const bare = !!c.bare_semnal;
  $("bareMotor").hidden = !bare;
  $("continut").hidden = bare;
  [["calitate", "Calitate"], ["putere", "Putere"]].forEach(function(pair){
    const s = c.semnal || {}, v = s.citit ? s[pair[0]] : null;
    const n = typeof v === "number" && Number.isFinite(v) ? Math.max(0, Math.min(100, v)) : null;
    $(pair[0] + "Motor").value = n === null ? 0 : n;
    $(pair[0] + "MotorText").textContent = pair[1] + ": " + (n === null ? "?" : n + "%");
  });
  const info = S.info;
  if (!info) return;
  if (info.motiv){
    mesaj($("motivMotor"), info.motiv);
    arata($("comenzi"), false);
    return;
  }
  if (!CFG.csrf){
    mesaj($("motivMotor"), "Comenzile motorului se dau numai dintr-un browser (nu cu cheia pentru scripturi). Aici se vede numai rotirea.");
    arata($("comenzi"), false);
    return;
  }
  mesaj($("motivMotor"), info.ecran_deschis || c.stapan === "ecran" ? "Ecranul „Rotirea antenei” e deschis și pe televizor: comenzile de acolo și de aici merg la același motor." : "");
  arata($("comenzi"), true);
  // oprirea singura se vede in afisajul de sus, langa drum
  $("stareComenzi").textContent = "Tunerul " + c.tuner + " are motor   |   Pas: " + c.pas;
  $("pas").textContent = "Pas: " + c.pas;
  // starea limitelor: ce a trimis acest receptor (motorul nu o raporteaza), aceleasi texte ca pe televizor
  const lt = c.limite_texte || {};
  const oprite = (c.limite_stare || c.limite) === "oprite";
  const lim = $("limite");
  lim.className = "stare-comenzi" + (oprite ? " limite-oprite" : "");
  lim.textContent = lt.stare || (oprite ? "Limitele sunt oprite. Pornesc singure la ieșire." :
    (c.limite === "pornite" ? "Limite: pornite" : "Limite: nu se știe"));
  const ls = $("limiteStare");
  ls.className = "limite-stare" + (oprite ? " oprite" : "");
  ls.textContent = "";
  // numai randul starii e rosu cand limitele sunt oprite; est, vest si nota raman obisnuite
  [lt.stare, lt.est, lt.vest].forEach(function(t, i){ if (t) ls.appendChild(el("p", i === 0 && oprite ? "limite-oprite" : "", t)); });
  if (lt.nota) ls.appendChild(el("p", "nota", lt.nota));
  let text = c.motiv || "", greseala = !!c.eroare;
  if (text && !c.eroare && c.motiv_de_acum_s !== null && c.motiv_de_acum_s > 8 && c.stare !== "misca_nucleu") text = "";
  // reglajul fin automat: progresul sau rezultatul, pana la comanda urmatoare (o eroare a motorului are intaietate)
  if (c.reglaj_text && !(c.eroare && text)) { text = c.reglaj_text; greseala = !!c.reglaj_eroare; }
  if (c.lacat_proba) text = "Mod de probă: se pot trimite numai oprirea și pornirea limitelor.";
  const guide = c.aliniere;
  if(guide && !c.eroare) text = guide.text;
  const select = $("reperMotor");
  const check = guide && guide.reper != null;
  if(check && select.dataset.checked !== String(guide.tinta)){
    const next = Array.from(select.options).find(o => +o.value !== guide.reper && +o.value !== guide.tinta);
    if(next) select.value = next.value;
    select.dataset.checked = String(guide.tinta);
  } else if(!check) delete select.dataset.checked;
  $("alegeReper").textContent = check ? "Verifică alt satelit fără să miști suportul" : "Alege un satelit puternic. Bip la LOCK.";
  $("aliniaza").textContent = check ? "Verificare USALS" : "Realiniere USALS";
  $("sfatMotor").textContent = guide ? guide.text : (!select.options.length ? "Alege un satelit cu USALS disponibil din locul antenei." :
    (select.value === select.dataset.best ? "Propunere după semnalul din istoric" : ""));
  const m = $("mesajMotor");
  m.textContent = text;
  m.className = "mesaj " + (greseala ? "eroare" : "avert");
  $("reglajFin").textContent = c.reglaj ? "Oprește reglajul fin" : "Reglaj fin automat";
  $("reglajFin").classList.toggle("misca", !!c.reglaj);
  const oferta = c.reglaj_propune, salveaza = $("memoreazaReglaj");
  salveaza.hidden = !oferta || oferta.stapan !== "web" || !!c.lacat_proba;
  salveaza.textContent = salveaza.hidden ? "" : oferta.text;
  salveaza.onclick = salveaza.hidden ? null : () => comanda("memoreaza_reglaj", {pozitie: oferta.pozitie, id: oferta.id});
  $("semnalMotor").textContent = [c.satelit_curent_text, textSemnal(c),
    (c.semnal || {}).varf_text].filter(Boolean).join("\\n");
  $("salveazaMotor").hidden = !(c.semnal && c.semnal.citit && c.semnal.prins) || !!c.reglaj || !!c.lacat_proba;
  const misca = MISCARE.indexOf(c.stare) !== -1;
  $("oprire").classList.toggle("misca", misca);
  $("termina").disabled = !c.tuner_luat || c.stapan !== "web";
  $("notaProgram").textContent = c.tuner_luat ? "" : "La prima comandă programul de pe televizor se oprește; pornește la loc când apeși Termină sau închizi pagina.";
}
var MOTOR_AUDIO = {enabled: false, context: null, timer: null, state: null};
try { MOTOR_AUDIO.enabled = localStorage.getItem("hdsMotorTone") === "yes"; } catch(e){}
function motorAudioStop(){
  if(MOTOR_AUDIO.timer){ clearTimeout(MOTOR_AUDIO.timer); MOTOR_AUDIO.timer = null; }
}
function motorAudioEnabled(c){
  return c && c.aliniere ? MOTOR_AUDIO.guide && c.stapan === "web" && c.aliniere.lock : MOTOR_AUDIO.enabled;
}
function motorAudioTick(){
  MOTOR_AUDIO.timer = null;
  var c = MOTOR_AUDIO.state, s = c && c.semnal;
  if(!motorAudioEnabled(c) || !s || !c.tuner_luat || document.hidden){ return; }
  var context = MOTOR_AUDIO.context;
  if(context && context.state === "running"){
    var q = s.prins ? (s.calitate || 0) : 0;
    var oscillator = context.createOscillator(), gain = context.createGain(), now = context.currentTime;
    oscillator.type = "sine"; oscillator.frequency.value = 220 + q * 9;
    gain.gain.setValueAtTime(0, now);
    gain.gain.linearRampToValueAtTime(0.02 + q * 0.0006, now + 0.01);
    gain.gain.linearRampToValueAtTime(0, now + 0.10);
    oscillator.connect(gain); gain.connect(context.destination);
    oscillator.start(now); oscillator.stop(now + 0.11);
    oscillator.onended = function(){ oscillator.disconnect(); gain.disconnect(); };
  }
  MOTOR_AUDIO.timer = setTimeout(motorAudioTick, Math.max(220, 1200 - (s.calitate || 0) * 9));
}
function motorAudioStart(){
  try {
    var Audio = window.AudioContext || window.webkitAudioContext;
    if(Audio && !MOTOR_AUDIO.context) MOTOR_AUDIO.context = new Audio();
    if(MOTOR_AUDIO.context) MOTOR_AUDIO.context.resume().catch(function(){});
  } catch(e){}
}
$("motorTone").addEventListener("click", function(){
  if(MOTOR_AUDIO.state && MOTOR_AUDIO.state.aliniere){
    MOTOR_AUDIO.guide = !MOTOR_AUDIO.guide;
    if(MOTOR_AUDIO.guide) motorAudioStart();
  } else {
    MOTOR_AUDIO.enabled = !MOTOR_AUDIO.enabled;
    try { localStorage.setItem("hdsMotorTone", MOTOR_AUDIO.enabled ? "yes" : "no"); } catch(e){}
    if(MOTOR_AUDIO.enabled) motorAudioStart();
  }
  motorAudioStop();
  textSemnal(MOTOR_AUDIO.state || {});
});
function textSemnal(c){
  MOTOR_AUDIO.state = c;
  const enabled = c.aliniere ? MOTOR_AUDIO.guide : MOTOR_AUDIO.enabled;
  $("motorTone").textContent = enabled ? (c.tone_yes || "") : (c.tone_no || "");
  $("motorTone").setAttribute("aria-pressed", enabled ? "true" : "false");
  if(!motorAudioEnabled(c) || !c.tuner_luat){ motorAudioStop(); }
  else if(!MOTOR_AUDIO.timer){ motorAudioTick(); }
  if (!c.tuner_luat) return "";
  // pe scurt („7,0°V 11680 H”) si cu SNR-ul si puterea (AGC) scrise de receptor, ca pe televizor (cererea AS535)
  const s = c.semnal, loc = c.referinta_scurt || ((c.referinta_satelit || "") + "  " + (c.referinta || "")).trim();
  if (!s) return "";
  if (!s.citit) return "Semnalul nu se poate citi pe acest tuner.";
  // in sursa Python backslash-ul e dublat: cu unul singur ajungea un rand nou in mijlocul sirului JS si tot scriptul
  // paginii cadea la citire, deci nicio comanda din /motor nu mergea (gasit cu node --check, MOT0612A)
  const coada = (s.detalii_text || "") + (s.istoric_text ? "\\n" + s.istoric_text : "");
  if (s.prins) return (s.calitate !== null && s.calitate !== undefined ? "Semnal pe " + loc + ": recepționat, calitate " + s.calitate + " %" : "Semnal pe " + loc + ": recepționat") + coada;
  return "Semnal pe " + loc + ": fără semnal" + coada;
}
function comanda(actiune, extra, laInchidere){
  const p = new URLSearchParams();
  p.set("actiune", actiune);
  const slot = slotAles();
  if (slot !== "") p.set("slot", slot);
  Object.keys(extra || {}).forEach(k => p.set(k, String(extra[k])));
  return cerere("/api/motor-command", "POST", p, laInchidere).then(function(d){
    if (laInchidere) return d;
    // ANT0712A: comenzile pleaca direct, fara intrebare (receptorul nu mai intoarce niciuna)
    if (d.message) { const m = $("mesajMotor"); m.textContent = d.message; m.className = "mesaj " + (d.result ? "avert" : "eroare"); }
    if (d.comenzi) deseneazaComenzile(d.comenzi);
    // satelitul ascultat s-a schimbat: randul „Păstrează aici poziția pentru ...” se scrie din nou
    if (["asculta", "la_satelit", "la_pozitie", "pastreaza"].indexOf(actiune) !== -1) incarcaInfo();
    return d;
  }).catch(function(){ if (!laInchidere) mesaj($("mesajMotor"), "Receptorul nu răspunde.", true); });
}
function pozitieScrisa(){
  const t = $("pozitie").value.trim();
  const n = /^[0-9]+$/.test(t) ? parseInt(t, 10) : 0;
  if (n < 1 || n > 255){ mesaj($("mesajMotor"), "Poziția trebuie să fie un număr între 1 și 255.", true); return null; }
  return n;
}
// Arrows only change focus. Native Enter and clicks activate the selected control.
$("comenzi").addEventListener("keydown", function(e){
  if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
  const horizontal = e.key === "ArrowLeft" || e.key === "ArrowRight";
  // Keep the text cursor and native option selection available.
  if ((horizontal && e.target.tagName === "INPUT") || (!horizontal && e.target.tagName === "SELECT")) return;
  const step = {ArrowLeft:-1, ArrowUp:-1, ArrowRight:1, ArrowDown:1}[e.key];
  if (!step) return;
  const controls = Array.from(this.querySelectorAll("button:enabled, select:enabled, input:enabled, a[href]"))
    .filter(node => node.getClientRects().length);
  const next = controls[controls.indexOf(e.target) + step];
  if (next) { e.preventDefault(); next.focus(); }
});
$("oprire").addEventListener("click", () => comanda("opreste"));
$("pasVest").addEventListener("click", () => comanda("pas", {est: 0}));
$("pasEst").addEventListener("click", () => comanda("pas", {est: 1}));
$("pasMic").addEventListener("click", () => comanda("marime", {delta: -1}));
$("pasMare").addEventListener("click", () => comanda("marime", {delta: 1}));
$("contVest").addEventListener("click", () => comanda("continuu", {est: 0}));
$("contEst").addEventListener("click", () => comanda("continuu", {est: 1}));
$("mergiSatelit").addEventListener("click", () => { if ($("satelitMotor").value !== "") comanda("la_satelit", {orbital: $("satelitMotor").value}); });
$("ghidMotor").addEventListener("toggle", () => { if($("ghidMotor").open) incarcaInfo(); });
$("reperMotor").addEventListener("change", () => deseneazaComenzile(S.comenzi));
$("aliniaza").addEventListener("click", () => {
  if($("reperMotor").value === "") return;
  MOTOR_AUDIO.guide = true;
  motorAudioStart();
  comanda("aliniere", {orbital: $("reperMotor").value});
});
$("reperSatelit").addEventListener("click", () => { if ($("satelitMotor").value !== "") comanda("reper_satelit", {orbital: $("satelitMotor").value}); });
$("mergiUnghi").addEventListener("click", () => comanda("la_unghi", {grade: $("unghiMotor").value}));
$("laPozitie").addEventListener("click", () => { const n = pozitieScrisa(); if (n) comanda("la_pozitie", {pozitie: n}); });
$("memoreaza").addEventListener("click", () => {
  const n = pozitieScrisa();
  if (!n || !S.info || String(S.info.slot) !== slotAles()) return;
  const row = (S.info.memorate || []).find(r => r.numar === n);
  comanda("memoreaza", {pozitie: n, orbital_memorat: row ? row.orbital : -1});
});
$("laZero").addEventListener("click", () => comanda("la_referinta"));
$("satelitAscultat").addEventListener("change", () => incarcaInfo());
$("transponderMotor").addEventListener("change", () => { $("manualMotor").hidden = $("transponderMotor").value !== "manual"; });
$("asculta").addEventListener("click", () => {
  if ($("satelitAscultat").value !== "") comanda("asculta", {orbital: $("satelitAscultat").value,
    tp: $("transponderMotor").value, frecventa: $("tpFrecventa").value, sr: $("tpSr").value,
    pol: $("tpPol").value, sistem: $("tpSistem").value, mod: $("tpMod").value, fec: 0, rolloff: 0, pilot: 2});
});
$("reglajFin").addEventListener("click", () => comanda(S.comenzi.reglaj ? "opreste" : "reglaj_fin"));
$("pastreaza").addEventListener("click", () => { const n = pozitieScrisa(); if (n) comanda("pastreaza", {pozitie: n}); });
$("limitaEst").addEventListener("click", () => comanda("limita_est"));
$("limitaVest").addEventListener("click", () => comanda("limita_vest"));
$("limitePornite").addEventListener("click", () => comanda("limite_pornite"));
$("limiteOprite").addEventListener("click", () => comanda("limite_oprite"));
$("termina").addEventListener("click", () => comanda("elibereaza"));
$("tunerMotor").addEventListener("change", incarcaInfo);
// A first manual step can acquire a reference before the next periodic refresh.
$("salveazaMotor").addEventListener("click", incarcaInfo);
$("legaturaLoc").href = adresa("/antenna/location");
function aWebului(){ return !!CFG.csrf && S.comenzi.tuner_luat && S.comenzi.stapan === "web"; }
// pagina ascunsa (pe telefon si cand ecranul se stinge singur, dupa ~30 s fara atingere, sau alta aplicatie): se
// opreste numai miscarea fara capat („continuu”; fara „mentine”, modulul o opreste oricum dupa 5 s). Pasii si
// drumurile spre o pozitie memorata sau spre un satelit merg pana la capat, cu plafonul lor; cu motorul oprit,
// modulul da tunerul si programul inapoi dupa 2 minute fara nicio cerere (verificarea finala, Mediu 3)
document.addEventListener("visibilitychange", function(){
  if (document.hidden){
    if (aWebului() && S.comenzi.actiune === "continuu" && MISCARE.indexOf(S.comenzi.stare) !== -1) comanda("opreste", {}, true);
  } else { incarcaInfo(); programeaza(0); }
});
// pagina inchisa: oprirea, limitele la loc, tunerul si programul inapoi (acelasi lant ca EXIT pe televizor)
window.addEventListener("pagehide", function(){ if (aWebului()) comanda("elibereaza", {}, true); });
document.addEventListener("visibilitychange", function(){
  motorAudioStop();
  if(!document.hidden){ motorAudioTick(); }
});
window.addEventListener("pagehide", function(){ motorAudioStop(); if(MOTOR_AUDIO.context){ MOTOR_AUDIO.context.close(); MOTOR_AUDIO.context = null; } });

async function citeste(){
  let d;
  try { d = await cerere("/api/motor"); }
  catch(e){ motorAudioStop(); $("subtitlu").textContent = "Receptorul nu răspunde."; programeaza(); return; }
  if (d.result === false && d.message){ $("subtitlu").textContent = d.message; programeaza(); return; }
  afiseaza(d);
  if (d.comenzi) deseneazaComenzile(d.comenzi);
  // la 2 s: pagina e inca deschisa (fara asta, miscarea fara oprire se opreste dupa 5 s, iar tunerul se da
  // inapoi dupa 2 minute de tacere)
  S.bataie += 1;
  if (S.bataie % 4 === 0 && !document.hidden && aWebului()) comanda("mentine", {}, false);
  if (S.bataie % 60 === 0) incarcaInfo();
  // dupa sosire bara si antena ajung lin la capat in ~1,2 s: atunci mai des, ca pe televizor
  programeaza(d.alunecare ? 200 : undefined);
}
function programeaza(ms){ clearTimeout(S.ceas); S.ceas = setTimeout(citeste, ms === undefined ? 500 : ms); }
// Render the neutral dish immediately, even while the tuner list is still loading.
afiseaza({incarcare: true, repaus: {pozitie_grade: null, bolta: {a: 180, acum: null}}});
incarcaInfo();
citeste();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- page translation
# Template texts above, translated on request into the receiver's language (traducere_pagini.py). A new or
# changed text in the template is written here too (web page text test requests it).
TEXTE_PAGINA = {
	"html": (
		N_("Sunet: oprit"),
		N_("Instrument cu ac"), N_("Bare cu LED-uri"), N_("Nivel și calitate"),
		N_("Locul antenei"),
		N_("Nimic nu s-a salvat în lista de canale. Ca să le adaugi, folosește Scanare."),
		N_("Motorul USALS calculează unghiul spre fiecare satelit din locul tău. Același loc ca pe "
			"televizor."),
		N_("Acum"),
		N_("Se încarcă..."),
		N_("Află locul după internet"),
		N_("Orașul după adresa de internet: <a href=\"https://db-ip.com\" target=\"_blank\" rel=\"noopener "
			"noreferrer\">IP Geolocation by DB-IP</a>, licența CC BY 4.0. Serverul nu păstrează adresa de "
			"internet."),
		N_("Receptorul nu are internet acum: alege țara și orașul din listă."),
		N_("Țara și orașul"),
		N_("Caută țara"),
		N_("Caută orașul"),
		N_("Scrie primele litere"),
		N_("Țara"),
		N_("Orașul"),
		N_("Alege orașul cel mai apropiat: câțiva kilometri nu contează pentru unghiul antenei."),
		N_("Salvează locul"),
		N_("Coordonatele scrise de mână"),
		N_("Latitudinea (grade, nord +)"),
		N_("Longitudinea (grade, est +)"),
		N_("Cu virgulă sau punct, de exemplu 26,103 și 44,426 (ordinea din Setările tunerului: întâi longitudinea). "
			"Vestul și sudul se scriu cu minus."),
		N_("Salvează coordonatele"),
		N_("Configurare LNB"),
		N_("Rotirea antenei"),
		N_("Găsire semnal"),
		N_("Se citesc setările tunerului..."),
		N_("Tuner"),
		N_("Antena"),
		N_("Comenzi DiSEqC la 13 V"),
		N_("Probă de calcul"),
		N_("Vezi ce se schimbă"),
		N_("Renunță la schimbări"),
		N_("Ce era înainte"),
		N_("Ce se schimbă"),
		N_("Detalii"),
		N_("Aplică"),
		N_("Înapoi"),
		N_("Verificarea semnalului"),
		N_("Revin la ce era"),
		N_("Se citesc tunerele..."),
		N_("Satelit"),
		N_("Transponder"),
		N_("Frecvența (MHz)"),
		N_("Rata de simbol (kSymb/s)"),
		N_("Polarizare"),
		N_("Sistem"),
		N_("Modulație"),
		N_("Lățimea de bandă"),
		N_("Roll-off"),
		N_("Pilot"),
		# multistream stream (same texts as rows on the TV, Screens/ScanerSatelit.py)
		N_("Multistream"),
		N_("Fluxul (ISI, 0-255)"),
		N_("Secvența PLS"),
		N_("Codul PLS"),
		N_("T2-MI"),
		N_("T2-MI PLP (0-255)"),
		N_("T2-MI PID (32-8190)"),
		N_("Pornește măsurarea"),
		N_("Acordează din nou"),
		N_("Oprește măsurarea"),
		N_("Măsurarea ia tunerul: programul de pe televizor se oprește dacă folosește același tuner și "
			"pornește la loc când oprești măsurarea sau închizi pagina."),
		N_("Nivel"),
		N_("Calitate"),
		N_("Putere"),
		N_("Se citește starea motorului..."),
		N_("Comenzi"),
		N_("Tunerul cu motor"),
		N_("Oprește motorul"),
		N_("Pas spre vest"),
		N_("Pas: 1"),
		N_("Pas spre est"),
		N_("Mișcare spre vest"),
		N_("Mișcare spre est"),
		N_("Mișcarea fără oprire merge până la a doua apăsare, până la Oprește motorul sau până la oprirea "
			"singură. Cât se mișcă motorul, orice comandă doar îl oprește."),
		# automatic fine-tuning (TV: key 5; forum request 829)
		N_("Reglaj fin automat"),
		N_("Confirmarea numărului după reglajul fin"),
		N_("Receptorul caută singur, cu pași mici spre vest și spre est, locul cu semnalul cel mai bun pe satelitul "
			"măsurat și oprește antena acolo. Durează 1-5 minute; orice comandă îl oprește."),
		N_("Mergi la satelit"),
		N_("Reperul 0, apoi satelitul ales"),
		N_("Am mutat antena. Realiniere USALS"),
		N_("Verifică locul antenei, verticalitatea stâlpului și elevația motorului."),
		N_("Alege un satelit puternic. Bip la LOCK."),
		N_("Realiniere USALS"),
		N_("Manual motor angle"),
		N_("Move to motor angle"),
		N_("Enter a motor angle from -90 to 90 degrees (east +, west -)."),
		N_("Schimbă locul antenei"),
		N_("Poziții memorate"),
		N_("Numărul poziției (1-255)"),
		N_("Mergi la poziția memorată"),
		N_("Memorează aici poziția"),
		N_("Mergi la poziția 0 (referința motorului)"),
		# satellite on which the signal is measured, antenna does not move (request AS535, 06.12.2026)
		N_("Măsoară semnalul pe"),
		N_("Transponder / frecvență"),
		N_("Introducere manuală"),
		N_("Frecvență (MHz)"),
		N_("Rata de simbol (kSymb/s)"),
		N_("Polarizare"),
		N_("Sistem"),
		N_("Modulație"),
		N_("Antena nu se mișcă. După poziția 0 sau după pași vezi aici dacă antena a ajuns pe satelitul căutat."),
		N_("Măsoară semnalul pe acest satelit"),
		N_("Limite"),
		N_("Comenzile de mai jos se trimit motorului; starea de deasupra se schimbă după ce pleacă."),
		N_("Limita de est este aici"),
		N_("Limita de vest este aici"),
		N_("Pornește limitele"),
		N_("Oprește limitele (periculos)"),
		N_("Termină și dă tunerul înapoi"),
		N_("Pas mai mic"),
		N_("Pas mai mare"),
		N_("Satelitul"),
		# Signal finding: channels on the transponder (same texts as on the TV, Components/HdsGasireSemnal.py)
		N_("Canalele de aici"),
		N_("Televiziunile de pe această frecvență"),
		# GSW2: transponder of the current program
		N_("Transponderul canalului de acum"),
		N_("Pe transponderul programului de acum măsurarea citește tunerul lui, iar programul merge mai departe. Pe alt "
			"transponder măsurarea ia tunerul: programul se oprește dacă folosește același tuner și pornește la loc când "
			"oprești măsurarea sau închizi pagina."),
	),
	"js": (
		N_("Sunet: bip"), N_("Sunet: voce"), N_("Sunet: bip și voce"), N_("Sunet: oprit"),
		# GSW2: Signal Finder
		N_("Receptorul nu răspunde"),
		N_("Pornește de la transponderul programului de acum."),
		N_("Programul de acum nu e de pe satelit: pornește de la satelitul pe care stă antena."),
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("Nu"),
		N_("Da"),
		N_("Nestabilit. Până îl alegi, motorul USALS nu rotește antena spre niciun satelit; pașii, "
			"pozițiile memorate și limitele merg."),
		N_("Receptorul nu răspunde."),
		N_("Aplică sau renunță întâi la schimbările LNB-ului."),
		N_("Se salvează..."),
		N_("Se caută..."),
		N_("Coordonatele orașelor:"),
		N_("Locul se schimbă numai dintr-un browser (nu cu cheia pentru scripturi). Aici se vede numai locul de "
			"acum."),
		N_("Tipul LNB-ului"),
		N_("Oscilator jos (MHz)"),
		N_("Oscilator sus (MHz)"),
		N_("Prag de bandă (MHz)"),
		N_("Tensiune"),
		N_("Ton 22 kHz"),
		N_("Tensiune mărită (cablu lung)"),
		N_("Port DiSEqC"),
		N_("Receptorul nu are niciun tuner de satelit."),
		N_("Tunerul"),
		N_("e în modul simplu."),
		N_("e în modul avansat."),
		N_("Setările se schimbă numai dintr-un browser (nu cu cheia pentru scripturi)."),
		N_("Setările tunerului nu se pot citi."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
		N_("Ai schimbări nesalvate pe tunerul"),
		N_(". Le lași?"),
		N_("Da, le las"),
		N_("Se pregătește lista schimbărilor..."),
		N_("Nu ai schimbat nimic."),
		N_("Salvează sau renunță întâi la schimbările de pe tunerul"),
		N_("Se aplică..."),
		N_("Verificarea semnalului, tunerul"),
		N_("Schimbarea a fost pornită de pe televizor și așteaptă răspunsul acolo."),
		N_("Păstrezi noile setări? Dacă nu răspunzi, revin singur la ce era."),
		N_("Da, păstrez noile setări"),
		N_("Nu, revin la ce era ("),
		N_("Receptorul pornește din nou programul."),
		N_("Tunerul nu are niciun satelit configurat. Configurează antena în „Setări tuner”, apoi revino "
			"aici."),
		N_("Introdus de mână"),
		N_("Satelitul nu are transpondere în lista lui: scrie valorile de mână."),
		N_("Frecvența"),
		N_("Lista:"),
		N_("Calitate în dB"),
		N_("Alimentare antenă 5 V"),
		N_("pornită"),
		N_("oprită (din Setări tuner)"),
		N_("Blocat"),
		N_("Antena"),
		N_("Transponder"),
		N_("Cea mai bună calitate (10 s)"),
		N_("Încercări"),
		N_("Probă LNB"),
		N_("Măsoară acest transponder"),
		N_("Pornește măsurarea"),
		N_("Găsirea semnalului e deschisă pe televizor. De aici se vede măsurarea de acolo."),
		N_("Antena s-a oprit din drum; merge unde trebuie la următorul canal de satelit."),
		N_("Tunerele nu se pot citi."),
		N_("Receptorul nu are niciun tuner de satelit, deci aici nu se poate măsura semnalul."),
		N_("Pornește de la transponderul programului de pe televizor."),
		N_("Măsurarea se pornește numai dintr-un browser (nu cu cheia pentru scripturi). Aici se vede starea."),
		N_("satelitul canalului"),
		N_("Fără semnal pe"),
		N_("Antena nu prinde semnal pe"),
		N_("nici după"),
		N_("încercări de readucere, așa că receptorul nu o mai mișcă. Verifică antena, LNB-ul și cablul. Pentru o nouă "
			"încercare, deschide Găsire semnal sau Rotirea antenei. În Rotirea antenei, la Poziții memorate, poți alege "
			"reperul 0, apoi satelitul."),
		N_(": se verifică alt transponder al satelitului ("),
		N_("din"),
		N_("), fără rotirea antenei."),
		N_("Antena e la locul ei pe"),
		N_(": se recepționează"),
		N_(". Transponderul canalului nu emite acum, deci antena nu se rotește"),
		N_("; următoarea verificare peste"),
		N_("altă poziție"),
		N_("Readucerea antenei pe"),
		N_("după pierderea semnalului: încercarea"),
		N_(", prin"),
		N_("; antena se întoarce pe"),
		N_(", în curs."),
		N_("Semnalul a revenit pe"),
		N_("după readucerea antenei (încercarea"),
		N_(", la"),
		N_("de"),
		N_("; încercări de readucere a antenei:"),
		N_(", următoarea peste"),
		N_("Antena nu se rotește"),
		N_("Când receptorul mută antena spre alt satelit, aici se vede drumul ei, gradele și cât mai are de "
			"mers."),
		N_("Antena e pe"),
		N_("Rotirea antenei"),
		N_("De la"),
		N_("Acum (estimat)"),
		N_("Până la"),
		N_("Motorul merge, timpul nu se poate estima"),
		N_("Aproape gata, se așteaptă semnalul pe satelitul nou"),
		N_("Oprire singură în"),
		N_("unghi motor"),
		N_("antena la"),
		N_("° spre est de sud"),
		N_("° spre vest de sud"),
		N_("De la (estimat)"),
		N_("grade"),
		N_("Est"),
		N_("Vest"),
		N_("Poziția din timpul mersului este estimată: motorul nu o raportează."),
		N_("Locul antenei nu e stabilit, deci „Mergi la satelit” nu pornește. Alege-l mai întâi."),
		N_("Comenzile motorului se dau numai dintr-un browser (nu cu cheia pentru scripturi). Aici se vede numai"
			" rotirea."),
		N_("Ecranul „Rotirea antenei” e deschis și pe televizor: comenzile de acolo și de aici merg la "
			"același motor."),
		N_("are motor   |   Pas:"),
		N_("Pas:"),
		N_("Limitele sunt oprite. Pornesc singure la ieșire."),
		N_("Limite: pornite"),
		N_("Limite: nu se știe"),
		N_("Mod de probă: se pot trimite numai oprirea și pornirea limitelor."),
		N_("La prima comandă programul de pe televizor se oprește; pornește la loc când apeși Termină sau "
			"închizi pagina."),
		N_("Semnalul nu se poate citi pe acest tuner."),
		N_("Semnal pe"),
		N_(": recepționat, calitate"),
		N_(": recepționat"),
		N_(": fără semnal"),
		N_("Poziția trebuie să fie un număr între 1 și 255."),
		# automatic fine-tuning button, based on its status
		N_("Oprește reglajul fin"),
		N_("Alege un satelit cu USALS disponibil din locul antenei."),
		N_("Verifică alt satelit fără să miști suportul"),
		N_("Propunere după semnalul din istoric"),
		N_("Alege un satelit puternic. Bip la LOCK."),
		N_("Verificare USALS"),
		N_("Realiniere USALS"),
		N_("Reglaj fin automat"),
		N_("Serviciul %d"),
		N_("Se citesc canalele de pe transponder..."),
		N_("Canalele nu s-au putut citi."),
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
