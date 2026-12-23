# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# acces_conditionat_web.py: "Conditional Access" in the web interface (HdsWebControl), the pair of the "Conditional Access
# Modules" (Screens/CamSetup.py) and "Decryption Information" (Screens/CamInfo.py) screens from the Conditional Access menu.
#
# Installed modules (/etc/init.d/<type>.<x> scripts: first the regular modules, then card servers), which is chosen
# at receiver boot, which is running, the process working and its memory; choosing, starting, stopping and
# restarting. SINGLE LOGIC: reading and commands are Components/HdsModuleAcces.py (Operation: step by step,
# one command at a time for TV and web, only module scripts, no command interpreter); the process shown and result
# texts are those of the screen (CamSetup.pid_de_aratat, text_rezultat, text_pas). Rows from /tmp/ecm.info
# do not reach the page (they may have reader names and addresses): the page only says if the receiver is currently
# decrypting and opens the screen with all details on the TV. The page does not pass through to the module (no
# proxy): module web interfaces are on /interfaces-cam. 0.2.8
# (pair of the Blue button from the TV screen): "Open on TV" on the "Module web page" card
# opens the web interface of the module running ON THE TV, in the image browser, via the browser route (POST
# /api/browser-cam, navigator_web.py, same gate and same CSRF). For the button in an active module row, only
# the configured port and protocol are received; the host is the one from the browser. The interface
# user and password are not read here. New card texts are translated (TEXTE_CAM, 13 languages); the rest of
# the page is written in Romanian, as before.
#
# Routes (common gateway of HdsJsonResource: local network, then ?token= or associated browser cookie; what
# changes something requires, with cookie, POST, same origin and panel
#   CSRF header): GET /api/conditional-access module types, who is chosen, who is running, command in progress
#   / last GET /api/conditional-access-interfaces configured port and protocol of active modules, read on a 0.8.0
#                                          thread OSC0: and fara_panou [{type, suffix, label, path}] = modules running
#                                          without web panel because their configuration lacks it, and
#   port_panou POST /api/conditional-access-panel?type=<type>&suffix=<x> 0.8.0 OSC0: [webif] added in module
#                                          configuration (HdsModuleAcces.porneste_panou_web, on a thread); page then
#                                          restarts it with conditional-access-command
#   (request=restart) GET /api/conditional-access-folders settings folders of all modules, read on
#   a thread POST /api/conditional-access-command?request=choose|start|stop|restart&type=<type>[&suffix=<x>]
#                                          starts command and responds on the spot; result comes later via GET;
#                                          <type> is the type name as given by GET ("type" field), read from
#   receiver GET /conditional-access page "Open
# on TV" uses menu route: POST /api/menu-tv?id=cam_setup|cam_info (meniu_web.py). Routes did not
# change upon switching to neutral names; only the type value now comes from the receiver (same as
# before on the same receiver), so pages and applications that take it from GET continue without redirection.
#
# THREAD: render_GET / render_POST runs on the enigma2 thread. Reading is that of the screen (a few small files
# from /etc/init.d and /proc, HdsModuleAcces.read); link configurations are read separately on a thread; scripts
# run in eConsoleAppContainer, without being awaited. The file imports
# nothing from enigma2 at load: PC tests provide module H (Components.HdsModuleAcces) and screen E (Screens.CamSetup).
# 0.7.1: "Stream Relay" card (GET
# also gives stream_relay, from Components/HdsStreamRelay.state): how many channels the list has, where it is added from
# (channel list from TV, Channels page), if the relay responds and why not (chosen module stopped, no module, module
# without relay), with links to the Channels page and Stream Relay settings. 0.7.4 (11.11.2026): GET also gives
# icam, the row from the module screen (Components/HdsSoftCsa.randModul) when a module is running and SoftCSA is not
# ready with it (OSCam-smod does not decrypt ICAM): stays in the "Now" card; "" otherwise. 0.7.7 (16.11.2026;
# LinuxSat 164183 #970691 and #970816): for a module that is not running, GET also gives "not started" {reason, text, button}: why
# it cannot start (Components/HdsModulNepornit.diagnosticPeEcran, same phrase as on TV) and the "Put <module> from
# HD feed Satelit" button; "replacement" = progress of that job (HdsModulNepornit.stareWeb). POST
#   /api/conditional-access-replace?type=<type>&suffix=<x> our module package, installed, chosen and started (HdsModulNepornit.start,
#                                          on a thread; responds immediately, progress comes via GET; 0.7.7, MG4:
#                                          verification and state from the response come from reading modules on the thread)
# 0.7.7: GET also gives "din_feed": modules from HD Satelit feeds that are not installed (HdsModulNepornit.dinFeed),
# with {package, type, name, version, description, button}; on the page, one row under the installed modules of the type,
# with the "Put <module> from HD feed Satelit" button,
#   like on the TV. POST /api/conditional-access-replace?type=<type>&package=<package> module from feed (only one
#                                          package from "din_feed"), installed, chosen and started
# (HdsModulNepornit.start with the package) 0.7.7 (MGR/PLAN-078 point 3): card with readers, clients and log of the running
# module, same rows as on the TV in Decryption Information (Components/HdsJurnalModul.py, from the module web interface,
# on the receiver). Unlike ecm.info (above), these rows have reader names and module log (without reader addresses),
# so they are received ONLY by requests from the home network, like the module's own page, however the request enters.
#   GET /api/conditional-access-log {result, module, lines}: lines = screen texts (titles without spaces in front, rows
#                                          with two spaces in front), on a thread; one read at a time
import re
import time

ARGUMENTE = ("cerere", "fel", "sufix", "pachet", "tip", "semn")
MAX_VALOARE = 64
# same pattern as HdsModuleAcces._SUFIX_BUN (Operatie verifies it again against the list read right then)
_SUFIX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: table texts are translated upon use."""
	return text


# kind names, as in the TV menu: first kind shown (of regular modules, same msgid as screen
# title) and the others (card servers)
ETICHETA_PRINCIPAL = N_("Module de acces condiționat")
ETICHETA_ALTE = N_("Servere de carduri")

# command started from web: current step and last result (of any command started from here)
_STARE = {"pas": None, "ultima": None}
_STEAG_WEB = [False]
# 0.8.0: the person's own program (Components/HdsModulPropriu.py), one search or copy at a time, on a thread
#   GET  /api/conditional-access-custom            {result, candidati: [{cale, nume, marime, loc}], message}
#   POST /api/conditional-access-custom?cale=<one of candidati>   copied to /usr/<kind>s and given its start script
_STEAG_PROPRIU = [False]
CALE_MAXIM = 512
_STEAG_DOSARE = [False]
_STEAG_PANOU = [False]
_STEAG_LINIE = [False]
_FISIER_LINII = "/etc/CCcam.cfg"
_MAX_LINIE = 1024
_MAX_LISTA = 1048576  # READER_MAX in the startup importer


def _t(text):
	"""Translation of enigma2 (_ function from builtins), or the text itself if it does not exist (on PC)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _h(H=None):
	if H is not None:
		return H
	from Components import HdsModuleAcces
	return HdsModuleAcces


def _ecran(E=None):
	if E is not None:
		return E
	from Screens import CamSetup
	return CamSetup


def _jurnal(text):
	print("[HdsWebControl] acces conditionat: %s" % text)


def _memorie(H, sistem, pid, randuri=None):
	"""{"kb": VmRSS, "fire": Threads} from /proc/<pid>/status (HdsModuleAcces.memorie), without missing values; with
	`randuri` (0.7.7: read on thread, Screens/CamSetup.citesteEcranul), from them, without another read"""
	rez = {}
	for r in (H.memorie(sistem, pid) if randuri is None else randuri):
		parti = r.split()
		if len(parti) > 1 and parti[1].isdigit():
			if parti[0] == "VmRSS:":
				rez["kb"] = int(parti[1])
			elif parti[0] == "Threads:":
				rez["fire"] = int(parti[1])
	return rez


def _nepornit(N=None):
	"""Components.HdsModulNepornit (probes give one); None when it cannot be loaded."""
	if N is not None:
		return N
	try:
		from Components import HdsModulNepornit as N
		return N
	except Exception as eroare:
		_jurnal("HdsModulNepornit: %r" % (eroare,))
		return None


def _modul(H, E, sistem, e, N=None, citita=None):
	"""Module row; with `citita` (0.7.7: Screens/CamSetup.citesteEcranul, done on a thread) the shown process, memory and diagnostics
	come from it, without other reads on the enigma2 thread."""
	m = {"sufix": e.sufix, "descriere": e.descriere or "", "ales": bool(e.ales), "ruleaza": bool(e.pids),
		"versiune": getattr(e, "versiune", "") or ""}
	cheie = (getattr(e, "fel", ""), e.sufix)
	if citita is not None:
		m['acces_local'] = citita.get('acces_local', {}).get(cheie, '')
	elif hasattr(H, 'rand_acces_local'):
		m['acces_local'] = H.rand_acces_local(sistem, e, _t)
	if e.pids:
		if citita is not None and cheie in citita.get("pid", {}):
			pid = citita["pid"][cheie]
			m["memorie"] = _memorie(H, sistem, pid, citita["memorie"].get(cheie, [])) if pid is not None else {}
		else:
			pid = E.pid_de_aratat(sistem, e.pids)
			m["memorie"] = _memorie(H, sistem, pid) if pid is not None else {}
		m["pid"] = pid
		m["procese"] = len(e.pids)
	else:
		# 0.7.7: why it cannot start and the button from our feed (same texts as on the TV)
		N = _nepornit(N)
		try:
			if citita is not None and cheie in citita.get("nepornit", {}):
				d = citita["nepornit"][cheie]
			else:
				d = N.diagnosticPeEcran(sistem, cheie[0], e.sufix) if N is not None else None
			if d:
				m["nepornit"] = {"motiv": d.get("motiv") or "", "text": N.text(d), "buton": N.textOferta(e.sufix)}
		except Exception as eroare:
			_jurnal("modulul %s: %r" % (e.sufix, eroare))
	return m


def _comanda(H):
	o = H.in_curs()
	if o is not None:
		pas = _STARE["pas"] if _STARE["pas"] and _STARE["pas"].get("operatie") == id(o) else None
		return {"in_curs": True, "text": pas["text"] if pas else _t("Așteaptă să se termine comanda de acum.")}
	return {"in_curs": False, "ultima": _STARE["ultima"]}


def _cititoare_copie():
	from Components import HdsImportExtra
	return HdsImportExtra


def stare(H=None, E=None, SR=None, SC=None, N=None, citita=None):
	"""For GET /api/conditional-access. `SR` is Components.HdsStreamRelay, `SC` Components.HdsSoftCsa, `N`
	Components.HdsModulNepornit (probes give some false ones). `citita` (0.7.7): module reading done on a thread
	(Screens/CamSetup.citesteEcranul, see _stareDinFir); without it, reading is done here."""
	H = _h(H)
	E = _ecran(E)
	N = _nepornit(N)
	sistem = H.SistemAcces()
	feluri = []
	decripteaza = False
	ruleaza = False
	stari = citita["stari"] if citita is not None else H.feluri_de_aratat(sistem)
	for i, st in enumerate(stari):
		extern = {}
		if i == 0 and hasattr(E, "text_pornire_externa") and hasattr(H, "pornire_externa"):
			extern = citita.get("pornire_externa", {}) if citita is not None else H.pornire_externa(sistem, st)
		module = [_modul(H, E, sistem, e, N, citita) for e in st.emulatoare]
		if extern:
			for m in module:
				m["ales"] = m["sufix"] == extern["sufix"]
		feluri.append({
			"fel": st.fel,
			"eticheta": _t(ETICHETA_PRINCIPAL if i == 0 else ETICHETA_ALTE),
			"niciunul_ales": st.ales_emulator() is None and not extern,
			"pornire_externa": E.text_pornire_externa(extern) if extern else "",
			"legatura": st.legatura,
			"module": module,
			"fara_script": list(st.fara_script),
		})
		decripteaza = decripteaza or bool(st.ecm)
		ruleaza = ruleaza or any(e.pids for e in st.emulatoare)
	if citita is not None and hasattr(H, "ModuleCitite"):
		# 0.7.7: relay reason takes modules from the thread read (HdsModuleAcces.ModuleCitite), without another read
		SR = _ReleuCuModule(SR, H.ModuleCitite(stari))
	rez = {"result": True, "feluri": feluri, "sufix_gol": H.SUFIX_GOL, "decripteaza_acum": decripteaza,
		"comanda": _comanda(H), "stream_relay": _streamRelay(H, SR), "icam": _icam(ruleaza, SC)}
	rez.update(_inAfaraListei(H, E, sistem, stari, citita["alte"] if citita is not None else None))
	rez["din_feed"] = _dinFeed(N, [st.fel for st in stari])
	try:
		rez["inlocuire"] = N.stareWeb() if N is not None else None
	except Exception as eroare:
		_jurnal("inlocuire: %r" % (eroare,))
		rez["inlocuire"] = None
	rez["cititoare_copie"] = _cititoare_copie().stare_cititoare()
	return rez


def _dinFeed(N, feluri):
	"""0.7.7: modules from the feed that are not installed, only of the kinds shown, with button text; [] without them"""
	f = getattr(N, "dinFeed", None) if N is not None else None
	if f is None:
		return []
	try:
		return [dict(x, buton=N.textOfertaFeed(x)) for x in f() if x.get("fel") in feluri]
	except Exception as eroare:
		_jurnal("modulele din feed: %r" % (eroare,))
		return []


def inlocuieste(argumente, H=None, E=None, N=None, cu_stare=True, citita=None):
	"""POST /api/conditional-access-replace: "Install <module> from HD Satelit feed" for an installed module that is not running
	(Components/HdsModulNepornit.porneste, on a thread), or, with `pachet`, for a module from the feed that is not installed (only one
	package from the current "din_feed" list). Responds immediately; progress comes via GET ("inlocuire").
	0.7.7 (MG4): `citita` = module reading done on a thread (Screens/CamSetup.citesteEcranul, via _stareDinFir): kinds and module (if
	installed, if running) are taken from it, without another read on the enigma2 thread; without it they are read now, as before.
	`cu_stare`=False gives only result and message (status is set by _stareDinFir from the same read)."""
	H = _h(H)
	E = _ecran(E)
	N = _nepornit(N)
	st = (lambda: stare(H, E, N=N)) if cu_stare else dict
	sistem = H.SistemAcces()
	fel = argumente.get("fel") or ""
	sufix = argumente.get("sufix") or ""
	if N is None:
		return _cuMesaj(st(), False, _t("Comanda nu a pornit."))
	feluri = [s.fel for s in citita["stari"]] if citita is not None else H.feluri(sistem)
	pachet = argumente.get("pachet") or ""
	if pachet:
		x = [x for x in _dinFeed(N, feluri) if x["pachet"] == pachet and x["fel"] == fel]
		if not x:
			return _cuMesaj(st(), False, _t("Modulul ales nu există."))
		if not N.porneste(fel, x[0]["nume"], pachet=pachet):
			return _cuMesaj(st(), False, _t("Așteaptă să se termine comanda de acum."))
		_jurnal("pune din feed %s %s" % (fel, pachet))
		return _cuMesaj(st(), True, N.stareWeb().get("text") or _t("Comanda a pornit."))
	if fel not in feluri or not _SUFIX.match(sufix):
		return _cuMesaj(st(), False, _t("Modulul ales nu există."))
	e = _emulatorCitit(H, sistem, fel, sufix, citita)
	if e is None:
		return _cuMesaj(st(), False, _t("Modulul ales nu există."))
	if e.pids:
		return _cuMesaj(st(), False, E.text_rezultat({"ok": True, "motiv": "ruleaza_deja", "nume": sufix}))
	if not N.porneste(fel, sufix):
		return _cuMesaj(st(), False, _t("Așteaptă să se termine comanda de acum."))
	_jurnal("inlocuieste %s %s" % (fel, sufix))
	return _cuMesaj(st(), True, N.stareWeb().get("text") or _t("Comanda a pornit."))


def _emulatorCitit(H, sistem, fel, sufix, citita=None):
	"""0.7.7 (MG4): module <fel>.<sufix> from the thread read (`citita`, citesteEcranul), otherwise read now; None when it is not"""
	if citita is None:
		return H.citeste(sistem, fel).emulator(sufix)
	for s in citita["stari"]:
		if s.fel == fel:
			return s.emulator(sufix)
	return None


def _inAfaraListei(H, E, sistem, stari, alte=None):
	"""MDA (darog69, forum 479 #2447): what is running outside the list, with screen texts (Screens/CamSetup.text_alt,
	detalii_alt, text_ci): modules started by another program and the CI module in each slot. Read only. `alte` (0.7.7): modules
	started by another program, already read on a thread."""
	rez = {"alte": [], "ci": []}
	try:
		for a in (H.pornite_de_alt_program(sistem, stari) if alte is None else alte):
			rez["alte"].append({"text": E.text_alt(a), "detalii": E.detalii_alt(a), "pid": a["pids"][0]})
		for slot, cod, nume in H.sloturi_ci():
			rez["ci"].append({"slot": slot, "stare": cod, "text": E.text_ci(slot, cod, nume)})
	except Exception as e:
		_jurnal("in afara listei: %r" % (e,))
	return rez


def _icam(ruleaza, SC=None):
	"""ICAM row (Components/HdsSoftCsa.randModul): the running module does not decrypt ICAM channels, or "". `SC`
	is Components.HdsSoftCsa (probes give a false one)."""
	if not ruleaza:
		return ""
	try:
		if SC is None:
			from Components import HdsSoftCsa as SC
		return SC.randModul(_t, True)
	except Exception as eroare:
		_jurnal("ICAM: %r" % (eroare,))
		return ""


def _streamRelay(H, SR=None):
	"""Stream Relay card: how many channels the list has, where it is added from, if the relay responds and why not (same rows
	as Stream Relay settings screen, HdsStreamRelay.stare), or None when they cannot be read."""
	try:
		if SR is None:
			from Components import HdsStreamRelay as SR
		s = SR.stare(H=H)
		rez = {"canale": s["canale"], "asculta": s["asculta"], "linii": list(s["linii"])}
		for cheie in ("cauza", "pornire"):
			if cheie in s:
				rez[cheie] = s[cheie]
		return rez
	except Exception as eroare:
		_jurnal("Stream Relay: %r" % (eroare,))
		return None


class _ReleuCuModule(object):
	"""0.7.7: Components/HdsStreamRelay (or `SR`, at probes) with modules already read (HdsModuleAcces.ModuleCitite) as H."""

	def __init__(self, SR, H):
		self.SR = SR
		self.H = H

	def stare(self, H=None):
		SR = self.SR
		if SR is None:
			from Components import HdsStreamRelay as SR
		return SR.stare(H=self.H)


def _cuMesaj(rez, reusit, mesaj):
	rez = dict(rez)
	rez.update({"result": bool(reusit), "message": mesaj})
	return rez


def comanda(argumente, H=None, E=None, ceas=None, cu_stare=True, feluri_citite=None):
	"""POST /api/conditional-access-command. Verifies the request, starts HdsModuleAcces.Operatie and responds immediately;
	steps and result (text_pas, text_rezultat) are kept here for GET. Refuses when a command is already running (from
	TV or web). Kind must be one from the receiver (HdsModuleAcces.feluri); without kind, the first one. 0.7.7
	(IPE): `cu_stare`=False gives only result and message, without module status: ComandaResource adds it from the thread read
	(_stareDinFir), so that Green and Red on its page do not read all modules on the enigma2 thread. When the command has
	started, then a function is returned: result and message are calculated at response departure (_cuAdaos)."""
	H = _h(H)
	E = _ecran(E)
	ceas = ceas or time.time
	st = stare if cu_stare else (lambda H, E: {})
	cerere = argumente.get("cerere") or ""
	if cerere in ("cititoare-da", "cititoare-nu"):
		ok = _cititoare_copie().raspunde_cititoare(cerere == "cititoare-da", argumente.get("sufix", ""))
		return _cuMesaj(st(H, E), ok, "")
	feluri_receptor = H.feluri(H.SistemAcces()) if feluri_citite is None else feluri_citite
	fel = argumente.get("fel") or (feluri_receptor[0] if feluri_receptor else "")
	sufix = argumente.get("sufix") or None
	if cerere not in H.CERERI:
		return _cuMesaj(st(H, E), False, _t("Comanda „%s” nu există.") % cerere[:MAX_VALOARE])
	if fel not in feluri_receptor or (sufix is not None and not _SUFIX.match(sufix)):
		return _cuMesaj(st(H, E), False, _t("Modulul ales nu există."))
	if cerere == "alege" and sufix is None:
		return _cuMesaj(st(H, E), False, _t("Modulul ales nu există."))
	if H.in_curs() is not None:
		return _cuMesaj(st(H, E), False, _t("Așteaptă să se termine comanda de acum."))
	gata = []
	operatie = [None]

	def laPas(actiune, nume):
		_STARE["pas"] = {"operatie": id(operatie[0]), "text": E.text_pas(actiune, nume)}

	def laFinal(r):
		_STARE["pas"] = None
		_STARE["ultima"] = {"ok": bool(r.get("ok")), "motiv": r.get("motiv") or "", "text": E.text_rezultat(r),
			"cand": int(ceas())}
		_jurnal("%s %s %s: %s" % (cerere, fel, sufix or "-", r.get("motiv")))
		gata.append(r)

	o = H.Operatie(cerere, fel=fel, sufix=sufix, la_pas=laPas, la_final=laFinal)
	operatie[0] = o
	_STARE["pas"] = None
	if not o.porneste() or gata:
		# finished immediately (nothing to do, unknown, busy) or without any script to wait for
		r = gata[0] if gata else (o.rezultat or {})
		return _cuMesaj(st(H, E), bool(r.get("ok")), E.text_rezultat(r) if r else _t("Comanda nu a pornit."))

	def raspuns():
		# 0.7.7 (IPE): on the receiver the plan is read on a thread, so a refusal (nothing started, already running) or the first step come
		# after porneste(); without status (cu_stare=False) the response is calculated only when it leaves, with what happened until then
		if gata:
			r = gata[0]
			return _cuMesaj(st(H, E), bool(r.get("ok")), E.text_rezultat(r))
		pas = _STARE["pas"]
		return _cuMesaj(st(H, E), True, pas["text"] if pas else _t("Comanda a pornit."))
	return raspuns() if cu_stare else raspuns


def porneste_releu(argumente, citita=None, H=None, E=None):
	"""Start the still-selected module through the existing single-operation gate."""
	H = _h(H)
	stari = citita["stari"] if citita is not None else H.feluri_de_aratat(H.SistemAcces())
	alese = [(st.fel, e) for st in stari for e in st.emulatoare if e.ales]
	if len(alese) != 1 or (alese[0][0], alese[0][1].sufix) != (argumente.get("fel"), argumente.get("sufix")):
		return {"result": False, "message": _t("Modulul ales s-a schimbat. Starea Stream Relay se actualizează.")}
	a = dict(argumente, cerere="porneste")
	return comanda(a, H, E, cu_stare=False, feluri_citite=[st.fel for st in stari])


def argumente(request):
	"""Request arguments as text: {key: text}, only known keys, without token."""
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie not in ARGUMENTE:
			continue
		v = (valori or [b""])[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		rez[cheie] = str(v).strip()
	return rez


# ---------------------------------------------------------------- public keys (0.7.7)
# "Public keys (SoftCam.Key)" card, pair of the row from module screen: same work and same texts, translated on receiver
# (Components/HdsCheiPublice.py). Nothing is brought automatically, only at user button. GET
#   /api/conditional-access-keys {in_lucru, ok, message, address, adresa_fabrica, last, files, texts}, from memory POST
#   /api/conditional-access-keys-request?request=fetch|address[&address=<address>] fetch:
#                                          download now, on a thread (responds on the spot; progress comes via GET);
#                                          address: user's new address (empty = factory default)
# Address does not pass through arguments(), which cuts at MAX_VALOARE: it is read here, at most HdsCheiPublice.ADRESA_MAXIM.
def _chei(K=None):
	if K is not None:
		return K
	from Components import HdsCheiPublice as K
	return K


def stare_chei(K=None):
	return dict(_chei(K).stareWeb(), result=True)


def argument_lung(request, nume, maxim):
	"""A request argument (also from a form POST body), integer (RULE 0, WEB8: `maxim`
	no longer cuts); "" when missing."""
	args = getattr(request, "args", None) or {}
	valori = args.get(nume.encode("ascii")) or args.get(nume) or []
	v = valori[0] if valori else b""
	if isinstance(v, bytes):
		v = v.decode("utf-8", "replace")
	return str(v).strip()


def cerere_chei(cerere, adresa="", K=None):
	"""POST /api/conditional-access-keys-request."""
	K = _chei(K)
	if cerere == "adu":
		if not K.porneste():
			return _cuMesaj(stare_chei(K), False, _t("Așteaptă să se termine comanda de acum."))
		_jurnal("cheile publice: aducere pornita")
		return _cuMesaj(stare_chei(K), True, K.stareWeb().get("mesaj") or _t("Comanda a pornit."))
	if cerere == "adresa":
		ok, mesaj = K.puneAdresa(adresa)
		return _cuMesaj(stare_chei(K), ok, mesaj)
	return _cuMesaj(stare_chei(K), False, _t("Comanda nu a pornit."))


def _propriu(MP=None):
	if MP is not None:
		return MP
	from Components import HdsModulPropriu
	return HdsModulPropriu


def propriu_web(cale="", MP=None):
	"""GET (cale empty): the program files that can be added; POST with cale: the copy and the start script. Runs on a
	thread (peFir); the same functions as the last row of the TV screen."""
	MP = _propriu(MP)
	if not cale:
		lista = MP.candidati()
		return {"result": True, "candidati": lista, "message": "" if lista else _t(MP.TEXT_NIMIC)}
	r = MP.adauga(cale)
	return {"result": bool(r.get("ok")), "message": MP.textRezultat(r), "fel": r.get("fel", ""), "sufix": r.get("sufix", "")}


def _stari_o_data(M):
	"""(sistem, stari) read ONCE, without preparing the scripts (OSW2012A), or (None, None) when M has no such reader
	(PC fakes). Before, interfete_web, fara_dvbapi and fara_panou_web each called feluri_de_aratat(pregateste=True):
	three HdsPazaScripturi.sincronizeaza runs per request, each spawning a Python process; on a loaded 334 MB
	receiver (H8.2H Plus, load 8) that took more than 10 s, the request timed out and the module button vanished.
	Scripts are prepared by the enigma2 thread (pregateste_la_schimbare, the screen), never by thread reads."""
	citeste, Sistem = getattr(M, "feluri_de_aratat", None), getattr(M, "SistemAcces", None)
	if citeste is None or Sistem is None:
		return None, None
	sistem = Sistem()
	return sistem, citeste(sistem, pregateste=False)


def interfete_web(H=None):
	"""Public data limited to module, port and protocol; without probing the module page."""
	try:
		M = _h(H)
		sistem, stari = _stari_o_data(M)
		lista = M.interfete_web() if stari is None else M.interfete_web(sistem, stari)
	except Exception:
		return {"result": False, "interfete": [], "message": _t("Adresele interfețelor web nu s-au putut citi.")}
	rez = {"result": True, "interfete": lista}
	try:
		from Components import HdsAccesLocal
		rez["recuperari"] = HdsAccesLocal.recuperari(M, _t, stari)
	except Exception:
		rez["recuperari"] = []
	try:
		rez["fara_dvbapi"] = M.fara_dvbapi() if stari is None else M.fara_dvbapi(sistem, stari)
	except Exception:
		rez["fara_dvbapi"] = []
	# 0.8.0 OSC0: modules running without web panel in configuration (an error here does not break addresses)
	try:
		rez["fara_panou"] = M.fara_panou_web(interfete=lista) if stari is None else \
			M.fara_panou_web(sistem, stari, interfete=lista)
		# OSP0412A: port that the button will set (not the one held by OpenWebif)
		rez["port_panou"] = (rez["fara_panou"][0].get("port") if rez["fara_panou"] else None) or M.PANOU_PORT
	except Exception:
		rez["fara_panou"] = []
	return rez


# OSW2012A: last good answer of GET /api/conditional-access-interfaces, kept in the process with its time and the
# module generation (HdsModuleAcces.generatie, bumped by every start/stop/choose). While a read runs, or when the
# answer is older than INTERFETE_PROASPAT_S, the request gets this answer at once (din_memorie, vechime_s) and a
# new read starts in the background, so a slow receiver never hides the module button. A failed read is never kept.
INTERFETE_PROASPAT_S = 15
_ULTIMA_INTERFETE = {"rez": None, "ora": 0.0, "generatie": None}


def _generatie_module(M):
	try:
		return M.generatie()
	except Exception:
		return None


def memoreaza_interfete(rez, M, acum=None, generatie=False):
	"""Keeps `rez` as the last good answer (only result true). `generatie` = the module generation taken BEFORE the
	read (a read that straddles a start/stop stays tagged with the old one, so it is not served as current).
	Returns `rez`."""
	if isinstance(rez, dict) and rez.get("result"):
		_ULTIMA_INTERFETE.update(rez=dict(rez), ora=time.time() if acum is None else acum,
			generatie=_generatie_module(M) if generatie is False else generatie)
	return rez


def uita_interfete():
	"""Drops the remembered answer (after a change made from the page: panel added, DVB API, readers recovered)."""
	_ULTIMA_INTERFETE.update(rez=None, ora=0.0, generatie=None)


def ultima_interfete(M, acum=None):
	"""Last good answer with din_memorie and vechime_s, or None (none yet, or the modules changed since)."""
	rez = _ULTIMA_INTERFETE["rez"]
	if rez is None or _ULTIMA_INTERFETE["generatie"] != _generatie_module(M):
		return None
	vechime = max(0, int((time.time() if acum is None else acum) - _ULTIMA_INTERFETE["ora"]))
	return dict(rez, din_memorie=True, vechime_s=vechime)


def interfete_web_memorat(H=None):
	"""interfete_web, remembered when good (runs on a thread)."""
	M = _h(H)
	inainte = _generatie_module(M)
	return memoreaza_interfete(interfete_web(M), M, generatie=inainte)


def reimprospateaza_interfete(H=None, steag=None, fabrica_fir=None):
	"""Starts one background read of the interfaces (no request waits for it). False when one already runs or the
	thread cannot start (the flag is put back, so later requests are not refused forever)."""
	steag = _STEAG_WEB if steag is None else steag
	if steag[0]:
		return False
	if fabrica_fir is None:
		import threading
		fabrica_fir = threading.Thread

	def fir():
		try:
			interfete_web_memorat(H)
		except Exception as eroare:
			_jurnal("interfetele web: %s" % eroare)
		finally:
			steag[0] = False

	steag[0] = True
	try:
		t = fabrica_fir(target=fir, name="HdsWebInterfeteCam")
		t.daemon = True
		t.start()
	except Exception as eroare:
		steag[0] = False
		_jurnal("interfetele web: firul nu a pornit: %s" % eroare)
		return False
	return True


def raspuns_interfete(H=None, steag=None, acum=None, fabrica_fir=None):
	"""Immediate answer of GET /api/conditional-access-interfaces, or None when the request has to wait for the first
	read (nothing remembered yet and no read running)."""
	steag = _STEAG_WEB if steag is None else steag
	M = _h(H)
	vechi = ultima_interfete(M, acum)
	if steag[0]:
		if vechi is not None:
			vechi["in_curs"] = True
			return vechi
		return {"result": False, "interfete": [], "in_curs": True}
	if vechi is None:
		return None
	if vechi["vechime_s"] >= INTERFETE_PROASPAT_S:
		vechi["in_curs"] = reimprospateaza_interfete(H, steag, fabrica_fir)
	return vechi


def panou_web(a, H=None):
	"""POST /api/conditional-access-panel (0.8.0 OSC0): web panel added to the configuration of the module (kind, suffix)
	running without it. On a thread (reads /proc and configuration)."""
	M = _h(H)
	fel, sufix = a.get("fel") or "", a.get("sufix") or ""
	if a.get("tip") == "recuperare":
		from Components import HdsAccesLocal
		ok = HdsAccesLocal.recupereaza(M, a)
		return {"result": ok, "message": HdsAccesLocal.rezultat_recuperare(ok, _t)}
	if a.get("tip") == "dvbapi":
		for x in M.fara_dvbapi():
			if (x.get("fel"), x.get("sufix")) == (fel, sufix):
				ok = M.completeaza_dvbapi(x["cale"])
				return {"result": ok, "message": _t("DVB API enabled. Restart the module to read the settings.") if ok else
					_t("DVB API could not be enabled in %s.") % x["cale"]}
		return {"result": False, "message": _t("Module configuration changed. Refresh the page.")}
	x = None
	for y in M.fara_panou_web():
		if y.get("fel") == fel and y.get("sufix") == sufix:
			x = y
			break
	if x is None:
		return {"result": False, "message": _t("Modulul nu rulează sau are deja panoul web.")}
	port = M.porneste_panou_web(x["cale"])
	if not port:
		return {"result": False, "message": _t("Panoul web nu a putut fi pornit în %s.") % x["cale"]}
	# OSP0412A: port set in file (porneste_panou_web returns it)
	port = port if type(port) is int else (x.get("port") or M.PANOU_PORT)
	return {"result": True, "fel": fel, "sufix": sufix, "port": port,
		"message": _t("Panoul web e pornit pe portul %d; modulul repornește.") % port}


def dosare_configurare(H=None):
	"""Expose editable paths and format only, without configuration contents."""
	try:
		M = _h(H)
		sistem, stari = _stari_o_data(M)    # OSW2012A: no script preparation on this thread
		surse = () if stari is None else (sistem, stari)
		if hasattr(M, "configurare_plugin"):
			dosare = M.dosare_configurare(*surse, pentru_pluginuri=True)
			for d in dosare:
				if d.get("plugin"):
					d["plugin"]["text"] = M.text_configurare_plugin(d["plugin"])
		else:
			dosare = M.dosare_configurare(*surse)
		return {"result": True, "dosare": dosare}
	except Exception:
		return {"result": False, "dosare": []}


# 0.7.7: GET /api/conditional-access reads modules on a thread (Screens/CamSetup.citesteEcranul,
# Components/HdsModuleAcces.CitirePeFir) and responds from the enigma2 thread. The page asks every 5 s, and the reading done on the enigma2
# thread held it for 0.3-0.4 s, and 4.8-7.4 s while another Python thread calculated (measured on the probe receiver; HdsModuleAcces, reading on a thread).
# Requests arriving while a read is running receive the same read.
_CITIRE_WEB = {"cititor": None, "cereri": []}


def _cuAdaos(rez, adaos):
	if callable(adaos):
		adaos = adaos()      # command started: current result and message (command(cu_stare=False))
	if adaos:
		rez = dict(rez)
		rez.update(adaos)
	return rez


def _pentruCerere(H, E, citita, adaos=None, inainte=None):
	"""Response of a request from the `citita` read (None: status is read now): first before(citita) (0.7.7, MG4: command decided
	and started from the same read, on the enigma2 thread), then status, then its fields (addition)."""
	if inainte is not None:
		adaos = inainte(citita)
	return _cuAdaos(stare(H, E, citita=citita), adaos)


def _stareDinFir(resursa, request, H=None, E=None, adaos=None, inainte=None):
	"""GET response with thread read; returns NOT_DONE_YET. On a test system (HdsModuleAcces.citire_pe_fir: a root in a
	folder) the response is given immediately, as before. A read started before the end of a command (HdsModuleAcces.generatie)
	is old: then status is read again, immediately. `adaos` (0.7.7, IPE): fields placed over status in this request's response
	(result and message of a command, POST). `inainte(citita)` (0.7.7, MG4): on the enigma2 thread, after reading and before
	status, gives this request's fields (POST Install <module> from feed: verification and starting from the same read, so
	that the status in the response already shows the work started); an error of it gives 500 only to its request."""
	Hm = _h(H)
	sistem = Hm.SistemAcces()
	if not hasattr(Hm, "CitirePeFir") or not Hm.citire_pe_fir(sistem):
		return resursa._raspunde(request, _pentruCerere(H, E, None, adaos, inainte))
	Em = _ecran(E)
	Hm.pregateste_la_schimbare(sistem)    # on the enigma2 thread, only when something has changed (thread read does not prepare)
	cerere = (request, adaos, inainte)
	_CITIRE_WEB["cereri"].append(cerere)
	c = _CITIRE_WEB["cititor"]
	if c is None:
		c = _CITIRE_WEB["cititor"] = Hm.CitirePeFir()
	if not c.in_curs():
		generatie = Hm.generatie()

		def gata(rezultat, eroare):
			cereri, _CITIRE_WEB["cereri"] = _CITIRE_WEB["cereri"], []
			if eroare is not None:
				_jurnal("citirea pe fir: %r" % (eroare,))
			elif rezultat is not None and rezultat[0] != Hm.generatie():
				# A stale snapshot must be read again in the worker, including POST targets.
				for r, adaos_r, inainte_r in cereri:
					if not getattr(r, "_disconnected", False):
						_stareDinFir(resursa, r, H, E, adaos_r, inainte_r)
				return
			citita = rezultat[1] if rezultat is not None and rezultat[0] == Hm.generatie() else None
			for r, adaos_r, inainte_r in cereri:
				if getattr(r, "_disconnected", False):
					continue
				try:
					if citita is None:
						corp = resursa._eroare(r, _t("Nu s-a putut citi starea modulelor."), 500)
					else:
						corp = resursa._raspunde(r, _pentruCerere(H, E, citita, adaos_r, inainte_r))
				except Exception as e:
					corp = resursa._eroare(r, _t("Eroare pe receptor: %s") % e, 500)
				try:
					r.write(corp)
					r.finish()
				except Exception as e:
					_jurnal("raspunsul nu a plecat (client plecat?): %r" % (e,))
		try:
			c.porneste(lambda: (generatie, Em.citesteEcranul(sistem)), gata)
		except Exception:
			_CITIRE_WEB["cereri"].remove(cerere)
			raise
	from twisted.web.server import NOT_DONE_YET
	return NOT_DONE_YET


# ---------------------------------------------------------------- readers, clients and module log (0.7.7)
_STEAG_JURNAL = [False]
# port of the shown module interface (held JURNAL_INTERFATA_S) and pause after a password that does not work (failban)
_JURNAL = {"cheie": None, "interfata": None, "cand": 0.0, "oprit_pana": 0.0}
JURNAL_INTERFATA_S = 60.0
JURNAL_PAROLA_S = 600.0


def _jurnalModul(J=None):
	if J is not None:
		return J
	from Components import HdsJurnalModul
	return HdsJurnalModul


def modul_aratat(H, E):
	"""(name, pid, label) of the module as in Decryption Information: first the chosen one that is running, then the first
	started (kinds in their order), then one started by another program; (None, None, "") when none is running"""
	sistem = H.SistemAcces()
	stari = H.feluri_de_aratat(sistem)
	for st in stari:
		pornite = st.pornite()
		ales = st.ales_emulator()
		if ales is not None and ales.pids:
			pornite = [ales] + [e for e in pornite if e is not ales]
		if pornite:
			e = pornite[0]
			return e.sufix, E.pid_de_aratat(sistem, e.pids), H.eticheta_modul(e)
	for a in H.pornite_de_alt_program(sistem, stari):
		return a["nume"], E.pid_de_aratat(sistem, a["pids"]), a["nume"]
	return None, None, ""


def jurnal_modul(H=None, E=None, J=None, ceas=None):
	"""GET /api/conditional-access-log, on a thread: reader, client and running module log rows
	(HdsJurnalModul.randuri_text, same as on TV); linii [] when no module is running or the module does not have a
	web interface of its family. An error (a process disappeared during reading) gives {"result": False}."""
	try:
		return _jurnal_modul(H, E, J, ceas)
	except Exception as eroare:
		_jurnal("jurnalul modulului: %s" % eroare.__class__.__name__)
		return {"result": False, "modul": "", "linii": []}


def _jurnal_modul(H, E, J, ceas):
	H, E, J = _h(H), _ecran(E), _jurnalModul(J)
	acum = (ceas or time.time)()
	nume, pid, eticheta = modul_aratat(H, E)
	if nume is None:
		return {"result": True, "modul": "", "linii": []}
	cheie = (nume, pid)
	if _JURNAL["cheie"] != cheie:
		_JURNAL.update(cheie=cheie, interfata=None, cand=0.0, oprit_pana=0.0)
	if not _JURNAL["cand"] or acum - _JURNAL["cand"] > JURNAL_INTERFATA_S:
		i = J.interfata_pentru(nume, pid, H)
		if nume.lower().startswith("oscam_"):
			i = J.sursa_adaptor(i, nume, pid, H)
		_JURNAL.update(interfata=i, cand=acum)
	i = _JURNAL["interfata"]
	if not i:
		return {"result": True, "modul": eticheta, "linii": []}
	if acum < _JURNAL["oprit_pana"]:
		rez = {"ok": False, "eroare": J.PAROLA}
	else:
		rez = J.citeste_adaptor(i, nume) if i.get("adaptor") else J.citeste(i["port"], i.get("protocol") or "http", nume)
		if rez.get("eroare") == J.PAROLA:
			_JURNAL["oprit_pana"] = acum + JURNAL_PAROLA_S
	if rez.get("eroare") == J.PAROLA and hasattr(J, "completeaza_401"):
		J.completeaza_401(rez, nume, pid)
	data = {"result": True, "modul": eticheta, "linii": J.randuri_text(rez, _t)}
	if "servere" in rez:
		data.update(servere=J.randuri_servere(rez, _t), servere_direct=J.servere_direct())
	return data


def din_casa(request, P=None):
	"""True only for a request from the home network (same verification as page)"""
	try:
		if P is None:
			from . import plugin as P
		return bool(P._esteAdresaLocala(P._adresaClient(request)))
	except Exception:
		return False


def _campuri_linie(text):
	"""Match one entry accepted by the image's existing startup importer."""
	if not text or not text.isprintable() or text[:2].upper() not in ("C:", "N:"):
		return None
	campuri = text[2:].split()
	if len(campuri) < 4 or any(c.startswith("#") for c in campuri):
		return None
	gazda, port, user, parola = campuri[:4]
	if not re.fullmatch(r"[a-zA-Z0-9_.:%\[\]-]+", gazda):
		return None
	if not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
		return None
	tip = text[0].upper()
	extra = campuri[4:]
	if tip == "C" and extra:
		if not re.fullmatch(r"(?:yes |no )?\{ *0:0:(?:[0-9]|10) *\}|yes|no", " ".join(extra), re.I):
			return None
	if tip == "N" and extra:
		cheie = extra[:-1] if extra[-1] in ("0", "1") else extra
		if not (len(cheie) == 1 and re.fullmatch(r"[0-9a-fA-F]{28}", cheie[0]) or
				len(cheie) == 14 and all(re.fullmatch(r"[0-9a-fA-F]{2}", x) for x in cheie)):
			return None
	return (tip, gazda.lower(), int(port), user), parola, extra


def _adauga_linie(date, importa):
	"""Keep the original bytes intact. Never include submitted data in errors or command history."""
	import os
	import stat
	import tempfile
	invalid = {"result": False, "message": _t("Lipește o singură linie C: sau N: completă.")}
	if len(date) > _MAX_LINIE:
		return invalid
	try:
		text = date.decode("utf-8").strip(" \t\r\n").replace("\t", " ")
	except UnicodeError:
		return invalid
	nou = _campuri_linie(text)
	if not nou:
		return invalid
	cale = _FISIER_LINII
	eroare = {"result": False, "message": _t("Linia nu a putut fi salvată pe receptor.")}
	def salvat(mesaj):
		if not importa:
			mesaj = _t("Linia este salvată. Pentru import, activează „Serverele din toate locurile”.")
		return {"result": True, "message": mesaj}

	tmp = None
	try:
		try:
			st = os.lstat(cale)
		except FileNotFoundError:
			st = None
		if st and (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1):
			return eroare
		plin = {"result": False, "message": _t("Lista ar depăși limita de 1 MiB a modulului.")}
		if st and st.st_size > _MAX_LISTA:
			return plin
		with tempfile.NamedTemporaryFile(dir=os.path.dirname(cale), delete=False) as iesire:
			tmp = iesire.name
			if st:
				rand = b""
				with open(cale, "rb") as sursa:
					for rand in sursa:
						vechi = _campuri_linie(rand.decode("utf-8", "replace").strip().replace("\t", " ").split(" #", 1)[0])
						if vechi and vechi[0] == nou[0]:
							if vechi == nou:
								return salvat(_t("Linia este deja salvată."))
							return {"result": False, "message": _t("Contul există deja cu alte date. Verifică fișierul CCcam.cfg.")}
						iesire.write(rand)
				if rand and not rand.endswith(b"\n"):
					iesire.write(b"\n")
			iesire.write(text.encode("utf-8") + b"\n")
			if iesire.tell() > _MAX_LISTA:
				return plin
			iesire.flush()
			os.fsync(iesire.fileno())
		if st:
			acum = os.lstat(cale)
			if (st.st_ino, st.st_size, st.st_mtime_ns) != (acum.st_ino, acum.st_size, acum.st_mtime_ns):
				return eroare
		elif os.path.lexists(cale):
			return eroare
		os.replace(tmp, cale)
		tmp = None
	except OSError:
		return eroare
	finally:
		if tmp:
			try:
				os.unlink(tmp)
			except OSError:
				pass
	return salvat(_t("Linia a fost salvată. Repornește modulul ca să o citească."))


def rute(baza, resource, H=None, E=None, pe_fir=None):
	"""Resources: ({name: resource under /api}, page resource). `baza` is HdsJsonResource from plugin.py."""

	class StareResource(baza):
		"""GET /api/conditional-access: read only (0.7.7: on a thread, _stareDinFir)."""

		def render_GET(self, request):
			try:
				return _stareDinFir(self, request, H, E)
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class ComandaResource(baza):
		schimbaCeva = True

		def _linie(self, request):
			if request.method != b"POST" or not din_casa(request):
				return self._raspunde(request, {"result": False}, 403)
			if request.getHeader("content-type") != "application/octet-stream":
				return self._raspunde(request, {"result": False}, 415)
			if _STEAG_LINIE[0]:
				return self._raspunde(request, {"result": False, "message": _t("Așteaptă să se termine comanda de acum.")})
			lucru = pe_fir
			if lucru is None:
				from .meniu_comun_web import peFir
				lucru = peFir
			# Only read the body, never an argument from the URL.
			date = request.content.read(_MAX_LINIE + 1)
			try:
				from Components.config import config
				importa = config.misc.hds_acces_cititoare_toate.value
			except (ImportError, AttributeError):
				importa = True
			return lucru(request, lambda: _adauga_linie(date, importa), _STEAG_LINIE, 10)

		def render_POST(self, request):
			try:
				a = argumente(request)
				if a.get("cerere") == "adauga_linie":
					return self._linie(request)
				# Start immediately, then read the module state on a worker.
				if a.get("cerere") == "porneste_releu":
					return _stareDinFir(self, request, H, E,
						inainte=lambda citita: porneste_releu(a, citita, H, E))
				return _stareDinFir(self, request, H, E, adaos=comanda(a, H, E, cu_stare=False))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class InlocuiesteResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				# 0.7.7 (MG4): verification, starting and status in response from the same thread read, not from the enigma2 thread
				a = argumente(request)
				return _stareDinFir(self, request, H, E,
					inainte=lambda citita: inlocuieste(a, H, E, cu_stare=False, citita=citita))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class CheiResource(baza):
		"""GET /api/conditional-access-keys: public key status, from memory."""

		def render_GET(self, request):
			try:
				return self._raspunde(request, stare_chei())
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class CheiCerereResource(baza):
		schimbaCeva = True

		def render_POST(self, request):
			try:
				return self._raspunde(request, cerere_chei(argumente(request).get("cerere") or "",
					argument_lung(request, "adresa", _chei().ADRESA_MAXIM)))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class InterfeteWebResource(baza):
		def render_GET(self, request):
			# OSW2012A: last good list at once while a read runs or when it is old; only the first read waits
			imediat = raspuns_interfete(H)
			if imediat is not None:
				return self._raspunde(request, imediat)
			lucru = pe_fir
			if lucru is None:
				from .meniu_comun_web import peFir
				lucru = peFir
			return lucru(request, lambda: interfete_web_memorat(H), _STEAG_WEB, 10)

	class PanouResource(baza):
		"""POST /api/conditional-access-panel (0.8.0 OSC0)."""
		schimbaCeva = True

		def render_POST(self, request):
			if _STEAG_PANOU[0]:
				return self._raspunde(request, {"result": False, "message": _t("Așteaptă să se termine comanda de acum.")})
			a = argumente(request)
			lucru = pe_fir
			if lucru is None:
				from .meniu_comun_web import peFir
				lucru = peFir
			def schimba():
				rez = panou_web(a, H)
				if isinstance(rez, dict) and rez.get("result"):
					uita_interfete()     # OSW2012A: the offer just accepted must not come back from memory
				return rez
			return lucru(request, schimba, _STEAG_PANOU, 10)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class PropriuResource(baza):
		"""GET / POST /api/conditional-access-custom (0.8.0): the person's own OSCam or NCam program."""

		def _lucreaza(self, request, cale):
			if _STEAG_PROPRIU[0]:
				return self._raspunde(request, {"result": False, "candidati": [],
					"message": _t("Așteaptă să se termine comanda de acum.")})
			lucru = pe_fir
			if lucru is None:
				from .meniu_comun_web import peFir
				lucru = peFir
			return lucru(request, lambda: propriu_web(cale), _STEAG_PROPRIU, 120)

		def render_GET(self, request):
			return self._lucreaza(request, "")

	class PropriuAdaugaResource(PropriuResource):
		schimbaCeva = True

		def render_POST(self, request):
			cale = argument_lung(request, "cale", CALE_MAXIM)
			if not cale:
				return self._raspunde(request, {"result": False, "message": _t("Nu s-a trimis nicio setare.")})
			return self._lucreaza(request, cale)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class DosareResource(baza):
		def render_GET(self, request):
			if _STEAG_DOSARE[0]:
				return self._raspunde(request, {"result": False, "dosare": [], "ocupat": True})
			lucru = pe_fir
			if lucru is None:
				from .meniu_comun_web import peFir
				lucru = peFir
			return lucru(request, lambda: dosare_configurare(H), _STEAG_DOSARE, 10)

	class JurnalResource(baza):
		"""GET /api/conditional-access-log (0.7.7): only from home network, on a thread, one read at a time."""

		def render_GET(self, request):
			if not din_casa(request):
				return self._eroare(request, _t("Acces permis doar din rețeaua locală."), 403)
			if _STEAG_JURNAL[0]:
				return self._raspunde(request, {"result": False, "ocupat": True, "linii": []})
			lucru = pe_fir
			if lucru is None:
				from .meniu_comun_web import peFir
				lucru = peFir
			return lucru(request, lambda: jurnal_modul(H, E), _STEAG_JURNAL, 15)

	class PaginaResource(resource.Resource):
		"""GET /conditional-access: "Conditional Access" page."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	api = {
		b"conditional-access-keys": CheiResource(),
		b"conditional-access-keys-request": CheiCerereResource(),
		b"conditional-access": StareResource(),
		b"conditional-access-command": ComandaResource(),
		b"conditional-access-replace": InlocuiesteResource(),
		b"conditional-access-interfaces": InterfeteWebResource(),
		b"conditional-access-panel": PanouResource(),
		b"conditional-access-folders": DosareResource(),
		b"conditional-access-log": JurnalResource(),
		b"conditional-access-custom": PropriuResource(),
		b"conditional-access-custom-add": PropriuAdaugaResource(),
	}
	return api, PaginaResource()


def pagina(request):
	"""Same gate as /clock, /languages, /video and /audio."""
	from . import plugin as P
	if not P._esteAdresaLocala(P._adresaClient(request)):
		request.setResponseCode(403)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
	P._anteteHtml(request)
	if P.PARAM_JETON in request.args and P._jetonValid(request):
		config_pagina = P._configPanou("", P._jetonConfigurat(), "")
	else:
		secret, browser = P._sesiuneDinCerere(request)
		if browser is None:
			return P._PAGINA_ASOCIERE.encode("utf-8")
		config_pagina = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
	return pagina_text(P._STIL_COMUN, config_pagina).encode("utf-8", "replace")


def _drumMeniu(id_intrare):
	"""Path from TV to screen (meniu_web.drumHtml); module loaded alone, without package (tests from PC),
	has no menu, so it remains "Menu"."""
	try:
		from .meniu_web import drumHtml
	except ImportError:
		return "Meniu"
	return drumHtml(id_intrare)


# "Module web page" card texts (0.2.8), translated on display
TEXTE_CAM = {
	"__T_CICLU__": N_("Verifică cheile (CW Cycle Check)"),
	"__T_CCCAM__": N_("NCam și OSCam pot citi CCcam.cfg din dosarul lor de configurare."),
	"__T_CAM_NOTA__": N_("Pagina web a modulului care rulează se deschide pe televizor, neschimbată, cu toate comenzile ei. Dacă cere utilizator și parolă, receptorul le dă singur, din setările modulului; dacă nu le găsește, le scrii cu telecomanda."),
	"__T_CAM_TV__": N_("Deschide pe televizor"),
	"__T_CAM_FARA__": N_("Niciun modul nu rulează acum, deci nu e nicio pagină web de deschis."),
	"__T_CAM_TELEFON__": N_("Din telefon sau calculator, pagina se deschide din lista interfețelor web:"),
}


def pagina_text(stil, config_pagina):
	import html
	text = _traducePagina(PAGINA)
	for cheie, sablon in TEXTE_CAM.items():
		text = text.replace(cheie, html.escape(_t(sablon), quote=False))
	return text.replace("__STIL_COMUN__", stil).replace("__CONFIG__", config_pagina).replace("__DRUM_MENIU__",
		_drumMeniu("cam_setup"))


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Acces condiționat</title>
<style>__STIL_COMUN__
  main{max-width:760px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  h2{font-size:1rem;margin:0 0 8px;color:var(--text-slab);font-weight:normal;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  .modul{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px 12px;padding:12px 0;border-top:1px solid var(--bordura);}
  .modul:first-of-type{border-top:0;padding-top:4px;}
  .modul .stanga{min-width:0;flex:1 1 260px;}
  .modul .nume{font-size:1rem;overflow-wrap:anywhere;}
  .modul .detaliu{color:var(--text-slab);font-size:.875rem;margin-top:3px;overflow-wrap:anywhere;line-height:1.4;}
  .modul .dosar{min-width:0;max-width:100%;}
  .dosar .cale-dosar{display:block;max-width:100%;color:var(--text);}
  .semn{display:inline-block;font-size:.8rem;border-radius:999px;padding:3px 10px;margin-left:6px;white-space:nowrap;background:#242a33;color:var(--text-slab);vertical-align:middle;}
  .semn.pornit{background:var(--verde);color:#fff;}
  .semn.ales{background:#2d3b66;color:#dfe6ff;}
  .adresa-chei{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-top:10px;}
  .adresa-chei input{flex:1 1 260px;min-width:0;min-height:44px;box-sizing:border-box;padding:6px 8px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;}
  .butoane{display:flex;gap:8px;flex-wrap:wrap;}
  button{min-height:44px;padding:10px 14px;border-radius:8px;border:1px solid var(--bordura);background:#242a33;color:var(--text);font:inherit;cursor:pointer;}
  button.verde{background:var(--verde);border-color:var(--verde);color:#fff;}
  button:disabled{opacity:.5;cursor:default;}
  .buton-web{display:inline-flex;align-items:center;min-height:44px;min-width:0;max-width:100%;box-sizing:border-box;padding:10px 14px;border-radius:8px;border:1px solid var(--bordura);color:var(--text);text-decoration:none;}
  .acum{font-size:1.02rem;line-height:1.45;margin:0;}
  .nota{color:var(--text-slab);font-size:.875rem;margin:6px 0 0;line-height:1.45;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .eroare{color:#ffb4a8;}
  .ascuns{display:none;}
  .legaturi{display:flex;flex-wrap:wrap;gap:8px 18px;font-size:.9rem;}
  .legaturi a{color:var(--text);}
  .rand-jurnal{font-family:monospace;font-size:.82rem;margin:2px 0 0;overflow-wrap:anywhere;}
  @media (max-width:560px){ .butoane button{flex:1 1 auto;} }
</style>
</head>
<body>
<main>
<h1>Acces condiționat</h1>
<details class="card" id="linie">
  <summary>Adaugă o linie pentru NCam sau OSCam</summary>
  <div class="adresa-chei">
    <label for="linieText">Lipește linia C: sau N:</label>
    <input id="linieText" type="password" dir="ltr" spellcheck="false" autocomplete="off" autocapitalize="off">
    <button type="button" class="verde" id="linieSalveaza">Salvează</button>
    <button type="button" id="linieAnuleaza">Anulează</button>
  </div>
  <p class="mesaj" id="linieMesaj" role="status"></p>
  <p class="nota">Linia se salvează în /etc/CCcam.cfg. Modulul o citește la pornire dacă este activată opțiunea de mai jos.</p>
  <a id="linieSetari" href="/settings?id=hds_acces_ordine">Serverele din toate locurile</a>
</details>
<p class="mesaj" id="incarcare">Se citesc modulele de pe receptor...</p>
<div id="continut" class="ascuns">
  <section class="card">
    <h2>Acum</h2>
    <p class="acum" id="decriptare"></p>
    <p class="nota" id="comanda"></p>
    <p class="nota ascuns" id="icam"></p>
    <div class="legaturi"><a id="csaSetari" href="/settings?id=hds_softcsa">Descifrare CSA-ALT</a></div>
    <div id="inafara"></div>
  </section>
  <div id="feluri"></div>
  <section class="card ascuns" id="cititoareCopie"><p id="cititoareText"></p><div id="cititoareButoane" class="butoane"></div></section>
  <section class="card ascuns" id="chei">
    <h2 id="cheiTitlu"></h2>
    <p class="acum" id="cheiUltima"></p>
    <div class="butoane"><button type="button" class="verde" id="cheiAdu"></button></div>
    <p class="nota" id="cheiNota"></p>
    <p class="mesaj" id="cheiMesaj"></p>
    <div class="adresa-chei"><label for="cheiAdresa" id="cheiEticheta"></label><input id="cheiAdresa" type="url" maxlength="512" spellcheck="false" autocomplete="off"><button type="button" id="cheiSalveaza"></button></div>
    <p class="nota" id="cheiNotaAdresa"></p>
  </section>
  <section class="card" id="propriu">
    <h2>Adaugă programul tău (OSCam sau NCam)</h2>
    <p class="nota">Pune fișierul programului (oscam sau ncam, făcut pentru procesorul acestui receptor) pe stick, pe disc, în /tmp sau în /usr/softcam. OK îl caută, îl copiază în lista modulelor și îi face scriptul de pornire. Configurarea ta rămâne unde e.</p>
    <div class="butoane"><button type="button" id="propriuCauta">Caută</button></div>
    <div id="propriuLista"></div>
    <p class="mesaj" id="propriuMesaj"></p>
  </section>
  <section class="card ascuns" id="releu">
    <h2>Stream Relay</h2>
    <div id="releuStare"></div>
    <div class="legaturi"><a id="releuCanale" href="/channels">Lista de canale</a><a id="releuSetari" href="/settings?id=hds_stream_relay">Setările Stream Relay</a></div>
  </section>
  <section class="card ascuns" id="jurnalCard">
    <h2>Starea serverelor</h2>
    <h2 id="jurnalTitlu"></h2>
    <div class="butoane" id="fileJurnal">
      <button type="button" id="filaJurnal" aria-controls="jurnalLinii">Detalii</button>
      <button type="button" id="filaServere" aria-controls="jurnalLinii">Servere</button>
    </div>
    <div id="jurnalLinii"></div>
  </section>
  <section class="card">
    <h2>Pe televizor</h2>
    <div class="butoane">
      <button type="button" data-televizor="cam_setup">Deschide pe televizor: Module de acces condiționat</button>
      <button type="button" data-televizor="cam_info">Starea serverelor</button>
    </div>
    <div class="legaturi"><a id="ciclu" href="/settings?id=hds_acces_ordine&amp;setare=config.misc.hds_acces_ciclu_0b00">__T_CICLU__</a></div>
    <p class="nota">Ce decriptează acum modulul (canalul, timpul de răspuns) se vede pe televizor, în Informații despre decriptare.</p>
  </section>
  <section class="card">
    <h2>Pagina web a modulului</h2>
    <p class="nota">Unele module au o pagină web proprie (setările, cititoarele, liniile).</p>
    <p class="nota">__T_CAM_NOTA__</p>
    <div class="butoane"><button type="button" id="camTv">__T_CAM_TV__</button></div>
    <p class="nota ascuns" id="camFara">__T_CAM_FARA__</p>
    <p class="nota">__T_CAM_TELEFON__</p>
    <p class="nota">__T_CCCAM__</p>
    <div class="legaturi"><a id="interfete" href="/interfaces-cam">Interfețele web ale modulelor</a></div>
  </section>
  <p class="nota">Aceleași comenzi sunt pe televizor, în __DRUM_MENIU__.</p>
  <p class="mesaj" id="mesaj"></p>
</div>
</main>
<script>
var CFG = __CONFIG__;
var D = null;
var INTERFETE = [];
var FARA_PANOU = [];   // 0.8.0 OSC0: modulele care ruleaza fara panou web in configurare
var FARA_DVBAPI = [];
var RECUPERARI = [], refuzate = new Set();
var PORT_PANOU = 8888;
var interfeteInLucru = false;
var DOSARE = null;
var dosareInLucru = false;
var dosareEroare = false;
var semnaturaLista = null;
var randuriProcese = [];
var ocupat = false;
var astept = false;     // o comanda trimisa de aici merge inca: la sfarsit, rezultatul ei ia locul mesajului
var trimitereInCurs = false, paginaInchisa = false;
var paginaGeneratie = 0, ceasBucla = null;
window.addEventListener("pagehide", function(){
  paginaInchisa = true;
  paginaGeneratie++;
  clearTimeout(ceasBucla); ceasBucla = null;
});
window.addEventListener("pageshow", function(){
  if(!paginaInchisa){ return; }
  paginaInchisa = false;
  bucla();
});
function $(id){ return document.getElementById(id); }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
$("ciclu").href = adresa("/settings?id=hds_acces_ordine&setare=config.misc.hds_acces_ciclu_0b00");
$("interfete").href = adresa("/interfaces-cam");
$("releuCanale").href = adresa("/channels");
$("releuSetari").href = adresa("/settings?id=hds_stream_relay");
$("csaSetari").href = adresa("/settings?id=hds_softcsa");
$("linieSetari").href = adresa("/settings?id=hds_acces_ordine");
if(location.hash === "#linie"){ $("linie").open = true; }
function inchideLinie(){
  $("linieText").value = "";
  $("linieMesaj").textContent = "";
  $("linie").open = false;
}
window.addEventListener("pagehide", inchideLinie);
$("linieAnuleaza").addEventListener("click", inchideLinie);
$("linie").addEventListener("toggle", function(){ if(!this.open){ inchideLinie(); } });
$("linieText").addEventListener("keydown", function(e){
  if(e.key === "Escape"){ inchideLinie(); }
  if(e.key === "Enter"){ $("linieSalveaza").click(); }
});
$("linieText").addEventListener("paste", function(e){
  // Single-line inputs silently join multiple pasted lines.
  if(e.clipboardData && /[\\r\\n]/.test(e.clipboardData.getData("text/plain").trim())){
    e.preventDefault();
    this.value = "";
    $("linieMesaj").textContent = "Lipește o singură linie C: sau N: completă.";
  }
});
$("linieSalveaza").addEventListener("click", function(){
  var input = $("linieText"), status = $("linieMesaj"), button = this;
  if(!input.value.trim()){ input.focus(); return; }
  button.disabled = input.disabled = $("linieAnuleaza").disabled = true;
  status.textContent = "Se trimite...";
  cerere("/api/conditional-access-command?cerere=adauga_linie", "POST", input.value).then(function(d){
    if(d.result){ input.value = ""; }
    status.textContent = d.message || "Receptorul nu răspunde.";
  }).catch(function(){ status.textContent = "Receptorul nu răspunde."; })
    .then(function(){ button.disabled = input.disabled = $("linieAnuleaza").disabled = false; });
});
function cerere(cale, metoda, date){
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  if(date){
    optiuni.headers["Content-Type"] = typeof date === "string" ? "application/octet-stream" : "application/x-www-form-urlencoded";
    optiuni.body = date.toString();
  }
  return fetch(adresa(cale), optiuni).then(function(r){
    if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
    return r.json().catch(function(){ return {result: false, message: "Receptorul a răspuns neașteptat (HTTP " + r.status + ")."}; });
  });
}
function mesaj(text, eroare){ var m = $("mesaj"); m.textContent = text || ""; m.classList.toggle("eroare", !!eroare); }
function el(tip, clasa, text){
  var e = document.createElement(tip);
  if(clasa){ e.className = clasa; }
  if(text !== undefined && text !== null){ e.textContent = String(text); }
  return e;
}
function mb(kb){ return (kb / 1024).toFixed(1).replace(".", ",") + " MB"; }
function adresaInterfataModul(interfata){
  if(!interfata || (interfata.protocol !== "http" && interfata.protocol !== "https")){ return null; }
  var port = Number(interfata.port);
  if(!Number.isInteger(port) || port < 1 || port > 65535){ return null; }
  var gazda = location.hostname;
  if(gazda.indexOf(":") !== -1 && gazda.charAt(0) !== "["){ gazda = "[" + gazda + "]"; }
  return interfata.protocol + "://" + gazda + ":" + port + "/";
}
function detaliiProces(m){
  if(!m.ruleaza){ return "Nu rulează."; }
  var t = "Rulează, procesul " + m.pid;
  var mem = m.memorie || {};
  if(mem.kb !== undefined){ t += ", memorie " + mb(mem.kb); }
  if(mem.fire !== undefined){ t += ", " + mem.fire + (mem.fire === 1 ? " fir" : (mem.fire < 20 ? " fire" : " de fire")); }
  if(m.procese > 1){ t += " (" + m.procese + " procese)"; }
  return t + ".";
}
function buton(text, clasa, fel, cerereNume, sufix, intrebare){
  var b = el("button", clasa || "", text);
  b.type = "button";
  b.addEventListener("click", function(){
    if(intrebare && !window.confirm(intrebare)){ return; }
    trimite(cerereNume, fel, sufix);
  });
  return b;
}
function detaliuDosar(f, m){
  var loc = el("div", "detaliu dosar");
  loc.appendChild(el("div", "hds-derulant", "Dosar de setări:"));
  var d = (DOSARE || []).find(function(d){ return d.fel === f.fel && d.sufix === m.sufix; });
  if(d && d.dosar){
    var cale = el(d.exista ? "a" : "span", "cale-dosar hds-derulant", d.dosar);
    cale.title = d.dosar;
    // Exploratorul merge din browser, fara jetonul panoului; din casa fara autentificare.
    if(d.exista){ cale.href = "/files?cale=" + encodeURIComponent(d.dosar); }
    loc.appendChild(cale);
    if(m.ruleaza && d.plugin){ loc.appendChild(el("div", "detaliu", d.plugin.text)); }
    if(!d.exista){ loc.appendChild(el("div", "hds-derulant", "Dosarul nu există încă.")); }
  } else {
    loc.appendChild(el("div", "hds-derulant", DOSARE === null && !dosareEroare
      ? "Se citește dosarul de setări..." : "Dosarul de setări nu a putut fi determinat."));
  }
  return loc;
}
function textProces(f, m){
  return detaliiProces(m) + (m.ales ? " " + (f.pornire_externa || "Pornește la fiecare pornire a receptorului.") : "");
}
function randModul(f, m){
  var rand = el("div", "modul");
  var stanga = el("div", "stanga");
  var nume = el("div", "nume", m.sufix + (m.versiune ? " " + m.versiune : ""));
  if(m.ales){ nume.appendChild(el("span", "semn ales", "ales")); }
  // CAM0612A (AS545): modulul care nu poate porni (programul lipsa, fara drept, alt procesor) se vede din lista
  nume.appendChild(el("span", "semn" + (m.ruleaza ? " pornit" : ""), m.ruleaza ? "rulează" : (m.nepornit ? "nu poate porni" : "oprit")));
  stanga.appendChild(nume);
  if(m.descriere){ stanga.appendChild(el("div", "detaliu", m.descriere)); }
  if(m.acces_local){ stanga.appendChild(el("div", "detaliu", m.acces_local)); }
  var proces = el("div", "detaliu", textProces(f, m));
  stanga.appendChild(proces);
  randuriProcese.push({fel: f.fel, sufix: m.sufix, element: proces});
  // 0.7.7: de ce nu poate porni (textul vine tradus de pe receptor)
  if(m.nepornit && m.nepornit.text){ stanga.appendChild(el("div", "detaliu", m.nepornit.text)); }
  stanga.appendChild(detaliuDosar(f, m));
  rand.appendChild(stanga);
  var b = el("div", "butoane");
  if(m.nepornit && m.nepornit.buton){
    // 0.7.7: pachetul nostru al aceluiasi modul, instalat, ales si pornit
    var bi = el("button", "verde", m.nepornit.buton);
    bi.type = "button";
    bi.addEventListener("click", function(){ inlocuieste(f.fel, m.sufix); });
    b.appendChild(bi);
  }
  if(!m.ales){
    b.appendChild(buton("Alege", m.nepornit ? "" : "verde", f.fel, "alege", m.sufix,
      "Se alege " + m.sufix + ": modulul de acum se oprește, iar " + m.sufix + " pornește acum și la fiecare pornire a receptorului. Continui?"));
  } else if(!m.ruleaza){
    b.appendChild(buton("Pornește", "verde", f.fel, "porneste", m.sufix));
  }
  RECUPERARI.forEach(function(x){
    if(x.fel !== f.fel || x.sufix !== m.sufix || refuzate.has(x.semn)){ return; }
    var grup = el("div", "detaliu", x.text);
    [false, true].forEach(function(da){
      var raspuns = el("button", "", da ? x.da : x.nu);
      raspuns.type = "button";
      raspuns.addEventListener("click", function(){
        grup.remove();
        if(!da){ refuzate.add(x.semn); return; }
        var q = new URLSearchParams({tip:"recuperare", fel:x.fel, sufix:x.sufix, semn:x.semn});
        cerere("/api/conditional-access-panel", "POST", q).then(function(d){
          mesaj(d.message, !d.result);
          citesteInterfete();
        }).catch(function(){ mesaj("Receptorul nu răspunde.", true); });
      });
      grup.appendChild(raspuns);
    });
    stanga.appendChild(grup);
  });
  if(m.ruleaza){
    FARA_DVBAPI.forEach(function(x){
      if(x.fel !== f.fel || x.sufix !== m.sufix){ return; }
      stanga.appendChild(el("div", "detaliu", x.mesaj));
      var bd = el("button", "verde", "Enable DVB API");
      bd.type = "button";
      bd.addEventListener("click", function(){ pornestePanoul(f.fel, m.sufix, "dvbapi"); });
      b.appendChild(bd);
    });
    INTERFETE.forEach(function(i){
      if(i.fel !== f.fel || i.sufix !== m.sufix){ return; }
      var adresaWeb = adresaInterfataModul(i);
      if(!adresaWeb){ return; }
      var a = el("a", "buton-web hds-derulant", "Interfața web");
      a.href = adresaWeb; a.target = "_blank"; a.rel = "noopener noreferrer";
      b.appendChild(a);
      stanga.appendChild(el("div", "detaliu", [i.utilizator, i.parola].filter(Boolean).join(" / ")));
    });
    FARA_PANOU.forEach(function(x){
      if(x.fel !== f.fel || x.sufix !== m.sufix){ return; }
      stanga.appendChild(el("div", "detaliu", "Panoul web e oprit în configurarea modulului (" + x.cale + "), de aceea adresa lui nu se deschide."));
      var bp = el("button", "verde", "Pornește panoul web (portul " + (x.port || PORT_PANOU) + ")");
      bp.type = "button";
      bp.addEventListener("click", function(){ pornestePanoul(f.fel, m.sufix); });
      b.appendChild(bp);
    });
    b.appendChild(buton("Oprește", "", f.fel, "opreste", m.sufix,
      "Se oprește " + m.sufix + ": canalele criptate nu se mai văd până îl pornești din nou. Continui?"));
  }
  if(m.ales || m.ruleaza){
    b.appendChild(buton("Repornește", "", f.fel, "reporneste", m.sufix));
  }
  rand.appendChild(b);
  return rand;
}
function randFeed(f, x){
  // 0.7.7: un modul din feedul HD Satelit care nu e instalat (textele vin traduse de pe receptor)
  var rand = el("div", "modul");
  var stanga = el("div", "stanga");
  stanga.appendChild(el("div", "nume", x.nume + (x.versiune ? " " + x.versiune : "")));
  if(x.descriere){ stanga.appendChild(el("div", "detaliu", x.descriere)); }
  rand.appendChild(stanga);
  var b = el("div", "butoane");
  var bi = el("button", "verde", x.buton);
  bi.type = "button";
  bi.addEventListener("click", function(){ inlocuieste(f.fel, "", x.pachet); });
  b.appendChild(bi);
  rand.appendChild(b);
  return rand;
}
function randNiciunul(f){
  var rand = el("div", "modul");
  var stanga = el("div", "stanga");
  var nume = el("div", "nume", "Niciunul");
  if(f.niciunul_ales){ nume.appendChild(el("span", "semn ales", "ales")); }
  stanga.appendChild(nume);
  stanga.appendChild(el("div", "detaliu", f.pornire_externa || "La pornirea receptorului nu pornește niciun modul."));
  rand.appendChild(stanga);
  if(!f.niciunul_ales && !f.pornire_externa){
    var b = el("div", "butoane");
    b.appendChild(buton("Alege", "", f.fel, "alege", D.sufix_gol,
      "La pornirea receptorului nu va mai porni niciun modul, iar cel de acum se oprește. Continui?"));
    rand.appendChild(b);
  }
  return rand;
}
function arata(d){
  D = d;
  var cc = d.cititoare_copie || {}, cb = $("cititoareButoane");
  $("cititoareCopie").classList.toggle("ascuns", !cc.text);
  $("cititoareText").textContent = cc.text || "";
  cb.textContent = "";
  if(cc.oferta){
    cb.appendChild(buton(cc.da, "verde", "", "cititoare-da", cc.generatie));
    cb.appendChild(buton(cc.nu, "", "", "cititoare-nu", cc.generatie));
  }
  $("decriptare").textContent = d.decripteaza_acum
    ? "Receptorul decriptează acum un canal."
    : "Receptorul nu decriptează acum niciun canal (canalul de acum nu este criptat sau niciun modul nu îl decriptează).";
  // modulul pornit nu descifreaza canalele ICAM (textul vine tradus, "" cand nu e cazul)
  $("icam").textContent = d.icam || "";
  $("icam").classList.toggle("ascuns", !d.icam);
  // MDA: modulul pornit de alt program si modulul CI din slot (textele vin traduse), cu legatura spre pagina CI
  var afara = $("inafara"); afara.textContent = "";
  (d.alte || []).forEach(function(a){
    afara.appendChild(el("p", "acum", a.text));
    (a.detalii || []).forEach(function(t){ afara.appendChild(el("p", "nota", t)); });
    // interfata web a modulului pornit de alt program (fel gol, pid = al randului lui)
    INTERFETE.forEach(function(i){
      if(i.fel || !i.pid || i.pid !== a.pid){ return; }
      var adresaWeb = adresaInterfataModul(i);
      if(!adresaWeb){ return; }
      var p = el("p", "acum"), w = el("a", "buton-web hds-derulant", "Interfața web");
      w.href = adresaWeb; w.target = "_blank"; w.rel = "noopener noreferrer";
      p.appendChild(w); afara.appendChild(p);
    });
  });
  (d.ci || []).forEach(function(c){
    var p = el("p", "acum"), a = el("a", "", c.text);
    a.href = adresa("/common-interface"); p.appendChild(a); afara.appendChild(p);
  });
  var c = d.comanda || {};
  ocupat = trimitereInCurs || !!c.in_curs;
  if(c.in_curs){ $("comanda").textContent = c.text || ""; }
  else if(c.ultima){ $("comanda").textContent = "Ultima comandă din pagină: " + c.ultima.text; }
  else { $("comanda").textContent = ""; }
  // 0.7.7: lucrarea „Pune <modul> din feedul HD Satelit” (textele vin traduse de pe receptor)
  var inl = d.inlocuire;
  if(inl && inl.in_lucru){ ocupat = true; $("comanda").textContent = inl.text || ""; }
  if(asteptInlocuire && inl && !inl.in_lucru){
    asteptInlocuire = false;
    if(inl.text){ mesaj(inl.text, !inl.ok); }
  }
  if(astept && !c.in_curs){
    astept = false;
    if(c.ultima){ mesaj(c.ultima.text, !c.ultima.ok); }
  }
  // Pastreaza nodurile si derularea cailor cand se schimba numai cifrele proceselor.
  var semnatura = JSON.stringify(d.feluri || [], function(k, v){
    return k === "pid" || k === "procese" || k === "memorie" ? undefined : v;
  }) + JSON.stringify([INTERFETE, DOSARE, DOSARE === null && dosareEroare, d.din_feed || []]);
  if(semnaturaLista !== semnatura){
    semnaturaLista = semnatura;
    randuriProcese = [];
    var loc = $("feluri"); loc.textContent = "";
    (d.feluri || []).forEach(function(f){
      var card = el("section", "card");
      card.appendChild(el("h2", "", f.eticheta));
      if(!f.module.length){
        card.appendChild(el("p", "nota", "Nu este instalat niciun modul de acces condiționat. După ce se instalează pachetul unui modul, acesta apare aici."));
      } else {
        card.appendChild(randNiciunul(f));
        f.module.forEach(function(m){ card.appendChild(randModul(f, m)); });
      }
      (d.din_feed || []).forEach(function(x){ if(x.fel === f.fel){ card.appendChild(randFeed(f, x)); } });
      if(f.fara_script && f.fara_script.length){
        card.appendChild(el("p", "nota", "Programe fără script de pornire, care nu se pot porni de aici: " + f.fara_script.join(", ")));
      }
      loc.appendChild(card);
    });
  } else {
    randuriProcese.forEach(function(r){
      var f = (d.feluri || []).find(function(f){ return f.fel === r.fel; });
      var m = f && (f.module || []).find(function(m){ return m.sufix === r.sufix; });
      if(m){
        var text = textProces(f, m);
        if(r.element.textContent !== text){ r.element.textContent = text; }
      }
    });
  }
  Array.prototype.forEach.call(document.querySelectorAll("#feluri button"), function(b){ b.disabled = ocupat; });
  // pagina web a modulului pe televizor: numai cand ruleaza un modul
  var ruleaza = (d.feluri || []).some(function(f){ return (f.module || []).some(function(m){ return m.ruleaza; }); })
    || !!(d.alte && d.alte.length);
  $("camTv").disabled = !ruleaza;
  $("camFara").classList.toggle("ascuns", ruleaza);
  // Stream Relay: cate canale are lista, de unde se adauga, daca releul raspunde si de ce nu (textele vin traduse)
  var sr = d.stream_relay, loc2 = $("releuStare");
  loc2.textContent = "";
  (sr && sr.linii || []).forEach(function(t, i){ loc2.appendChild(el("p", i ? "nota" : "acum", t)); });
  if(sr && sr.pornire){
    var pornire = sr.pornire;
    var releuPorneste = el("button", "verde", pornire.text);
    releuPorneste.type = "button";
    releuPorneste.disabled = ocupat;
    releuPorneste.addEventListener("click", function(){
      if(ocupat || releuPorneste.disabled){ return; }
      releuPorneste.disabled = true;
      trimite("porneste_releu", pornire.fel, pornire.sufix);
    });
    loc2.appendChild(releuPorneste);
  }
  $("releu").classList.toggle("ascuns", !sr);
}
$("camTv").addEventListener("click", function(){
  mesaj("Se deschide pe televizor...");
  cerere("/api/browser-cam", "POST", new URLSearchParams()).then(function(d){ mesaj(d.message, !d.result); })
    .catch(function(){ mesaj("Receptorul nu răspunde.", true); });
});
var jurnalInLucru = false, jurnalCitit = 0;
var jurnalDate = {}, doarServere = null;
function arataJurnal(d){
  jurnalDate = d;
  if(doarServere === null && d.servere){ doarServere = !!d.servere_direct; }
  var servere = !!(doarServere && d.servere);
  var linii = d.result ? (servere ? d.servere : d.linii || []) : [];
  $("jurnalCard").classList.toggle("ascuns", !linii.length);
  $("jurnalTitlu").textContent = d.modul || "";
  $("fileJurnal").classList.toggle("ascuns", !d.servere);
  $("filaServere").setAttribute("aria-pressed", String(servere));
  $("filaJurnal").setAttribute("aria-pressed", String(!servere));
  $("filaServere").classList.toggle("verde", servere);
  $("filaJurnal").classList.toggle("verde", !servere);
  var loc = $("jurnalLinii");
  loc.textContent = "";
  linii.forEach(function(t, i){
    var rand = servere ? i > 0 : t.indexOf("  ") === 0;
    loc.appendChild(el("p", rand ? "nota rand-jurnal" : "acum", rand && !servere ? t.slice(2) : t));
  });
}
$("filaServere").addEventListener("click", function(){ doarServere = true; arataJurnal(jurnalDate); });
$("filaJurnal").addEventListener("click", function(){ doarServere = false; arataJurnal(jurnalDate); });
function citesteJurnal(){
  // Reuse a single translated snapshot for both tabs, at most once every 10 seconds.
  if(paginaInchisa || jurnalInLucru || Date.now() - jurnalCitit < 10000){ return; }
  var generatie = paginaGeneratie;
  jurnalInLucru = true;
  jurnalCitit = Date.now();
  // A lost reply invalidates the previous reader counts just like a failed status response.
  cerere("/api/conditional-access-log").catch(function(){ return {result:false}; }).then(function(d){
    if(paginaInchisa || generatie !== paginaGeneratie){ return; }
    if(!d){ d = {result:false}; }
    if(d.ocupat){ return; }
    arataJurnal(d);
  }).catch(function(){
    if(!paginaInchisa && generatie === paginaGeneratie){ arataJurnal({}); }
  }).then(function(){ jurnalInLucru = false; });
}
function citeste(){
  if(paginaInchisa){ return Promise.resolve(); }
  var generatie = paginaGeneratie;
  citesteInterfete();
  citesteDosare();
  citesteJurnal();
  return cerere("/api/conditional-access").then(function(d){
    if(paginaInchisa || generatie !== paginaGeneratie){ return; }
    if(!d.result){ $("incarcare").textContent = d.message || "Receptorul nu a putut citi modulele."; return; }
    $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
    arata(d);
  }).catch(function(){
    if(!paginaInchisa && generatie === paginaGeneratie){
      $("incarcare").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea.";
    }
  });
}
function citesteInterfete(){
  if(paginaInchisa || interfeteInLucru){ return; }
  var generatie = paginaGeneratie;
  interfeteInLucru = true;
  cerere("/api/conditional-access-interfaces").then(function(d){
    if(paginaInchisa || generatie !== paginaGeneratie){ return; }
    if(d.result){
      INTERFETE = d.interfete || [];
      FARA_PANOU = d.fara_panou || [];
      FARA_DVBAPI = d.fara_dvbapi || [];
      RECUPERARI = d.recuperari || [];
      if(d.port_panou){ PORT_PANOU = d.port_panou; }
      if(D){ arata(D); }
    }
  }).catch(function(){}).then(function(){ interfeteInLucru = false; });
}
function citesteDosare(){
  if(paginaInchisa || dosareInLucru){ return; }
  var generatie = paginaGeneratie;
  dosareInLucru = true;
  return cerere("/api/conditional-access-folders").then(function(d){
    if(paginaInchisa || generatie !== paginaGeneratie){ return; }
    if(d.result){ DOSARE = d.dosare || []; dosareEroare = false; }
    else if(!d.ocupat){ dosareEroare = true; }
  }).catch(function(){
    if(!paginaInchisa && generatie === paginaGeneratie){ dosareEroare = true; }
  }).then(function(){
    dosareInLucru = false;
    if(paginaInchisa || generatie !== paginaGeneratie){ return; }
    if(D){ arata(D); }
  });
}
function pornestePanoul(fel, sufix, tip){
  // 0.8.0 OSC0: [webif] adaugat in configurare, apoi modulul repornit (aceeasi comanda ca butonul Repornește)
  var q = new URLSearchParams();
  q.set("fel", fel); q.set("sufix", sufix);
  if(tip){ q.set("tip", tip); }
  mesaj("Se trimite...");
  cerere("/api/conditional-access-panel", "POST", q).then(function(d){
    mesaj(d.message, !d.result);
    if(d.result){
      if(tip === "dvbapi"){
        FARA_DVBAPI = FARA_DVBAPI.filter(function(x){ return x.fel !== fel || x.sufix !== sufix; });
      } else {
        FARA_PANOU = FARA_PANOU.filter(function(x){ return x.fel !== fel || x.sufix !== sufix; });
      }
      if(trimitereInCurs){
        mesaj(tip === "dvbapi" ? d.message : "Panoul web e pornit pe portul " + (d.port || PORT_PANOU) + ". Apasă Repornește ca modulul să-l citească.");
      } else {
        trimite("reporneste", fel, sufix);
      }
      setTimeout(citesteInterfete, 6000);
    }
  }).catch(function(){ mesaj("Receptorul nu răspunde.", true); });
}
var asteptInlocuire = false;
function inlocuieste(fel, sufix, pachet){
  var q = new URLSearchParams();
  q.set("fel", fel);
  if(pachet){ q.set("pachet", pachet); } else { q.set("sufix", sufix); }
  mesaj("Se trimite...");
  cerere("/api/conditional-access-replace", "POST", q).then(function(d){
    mesaj(d.message, !d.result);
    asteptInlocuire = !!d.result;
    if(d.feluri){ arata(d); }
    setTimeout(citeste, 1500);
  }).catch(function(){ mesaj("Receptorul nu răspunde.", true); });
}
function trimite(cerereNume, fel, sufix){
  if(trimitereInCurs || paginaInchisa){ return; }
  var generatie = paginaGeneratie;
  trimitereInCurs = true;
  ocupat = true;
  var q = new URLSearchParams();
  q.set("cerere", cerereNume); q.set("fel", fel);
  if(sufix){ q.set("sufix", sufix); }
  mesaj("Se trimite...");
  cerere("/api/conditional-access-command", "POST", q).then(function(d){
    trimitereInCurs = false;
    if(paginaInchisa || generatie !== paginaGeneratie){ return; }
    mesaj(d.message, !d.result);
    astept = !!(d.result && d.comanda && d.comanda.in_curs);
    if(d.feluri){ arata(d); }
    if(ocupat){ setTimeout(function(){
      if(generatie === paginaGeneratie){ citeste(); }
    }, 1500); }
  }).catch(function(){
    trimitereInCurs = false;
    if(paginaInchisa || generatie !== paginaGeneratie){ return; }
    ocupat = false;
    mesaj("Receptorul nu răspunde.", true);
    citeste();
  });
}
Array.prototype.forEach.call(document.querySelectorAll("[data-televizor]"), function(b){
  b.addEventListener("click", function(){
    var q = new URLSearchParams(); q.set("id", b.getAttribute("data-televizor"));
    mesaj("Se deschide pe televizor...");
    cerere("/api/menu-tv", "POST", q).then(function(d){ mesaj(d.message, !d.result); })
      .catch(function(){ mesaj("Receptorul nu răspunde.", true); });
  });
});
function bucla(){
  if(paginaInchisa){ return; }
  var generatie = paginaGeneratie;
  var pas = ocupat ? 1500 : 5000;
  (document.hidden ? Promise.resolve() : citeste()).then(function(){
    if(paginaInchisa || generatie !== paginaGeneratie){ return; }
    ceasBucla = setTimeout(bucla, ocupat ? 1500 : pas);
  });
}
bucla();
// cheile publice (SoftCam.Key): textele vin traduse de pe receptor; campul adresei nu se rescrie cat il schimba omul
var cheiAdresaAtinsa = false;
var cheiAstept = false;
function arataChei(d){
  if(!d || !d.texte){ return; }
  var t = d.texte;
  $("cheiTitlu").textContent = t.titlu; $("cheiAdu").textContent = t.buton; $("cheiNota").textContent = t.nota;
  $("cheiEticheta").textContent = t.eticheta_adresa; $("cheiSalveaza").textContent = t.salveaza;
  $("cheiNotaAdresa").textContent = t.nota_adresa;
  $("cheiUltima").textContent = d.ultima || "";
  $("cheiMesaj").textContent = d.message || d.mesaj || "";
  $("cheiMesaj").classList.toggle("eroare", d.result === false || (!!d.mesaj && !d.ok && !d.in_lucru));
  if(!cheiAdresaAtinsa){ $("cheiAdresa").value = d.adresa || ""; }
  $("cheiAdu").disabled = !!d.in_lucru;
  $("chei").classList.remove("ascuns");
  if(d.in_lucru && !cheiAstept){ cheiAstept = true; setTimeout(citesteChei, 1000); }
}
function citesteChei(){
  cheiAstept = false;
  cerere("/api/conditional-access-keys").then(arataChei).catch(function(){});
}
function cerereChei(q){
  cerere("/api/conditional-access-keys-request", "POST", q).then(function(d){
    // adresa salvata: campul ia adresa de pe receptor; adresa refuzata ramane in camp, cu mesajul
    if(q.get("cerere") === "adresa" && d.result){ cheiAdresaAtinsa = false; }
    arataChei(d);
  }).catch(function(){ $("cheiMesaj").textContent = "Receptorul nu răspunde."; $("cheiMesaj").classList.add("eroare"); });
}
$("cheiAdu").addEventListener("click", function(){
  var q = new URLSearchParams(); q.set("cerere", "adu"); cerereChei(q);
});
$("cheiAdresa").addEventListener("input", function(){ cheiAdresaAtinsa = true; });
$("cheiSalveaza").addEventListener("click", function(){
  var q = new URLSearchParams(); q.set("cerere", "adresa"); q.set("adresa", $("cheiAdresa").value); cerereChei(q);
});
citesteChei();
// 0.8.0: the person's own OSCam or NCam program (the same search and copy as the last row on the TV)
function propriuMesaj(text, eroare){ var m = $("propriuMesaj"); m.textContent = text || ""; m.classList.toggle("eroare", !!eroare); }
function arataPropriu(d){
  var l = $("propriuLista"); l.textContent = "";
  $("propriuCauta").disabled = false;
  if(!d || !d.result){ propriuMesaj((d && d.message) || "Receptorul nu răspunde.", true); return; }
  propriuMesaj(d.message || "", false);
  (d.candidati || []).forEach(function(x){
    var r = el("div", "modul"), s = el("div", "stanga");
    s.appendChild(el("div", "nume", x.cale));
    s.appendChild(el("div", "detaliu", mb(x.marime / 1024)));
    var b = el("button", "verde", "Adaugă"); b.type = "button";
    b.addEventListener("click", function(){
      b.disabled = true; propriuMesaj("Se trimite...", false);
      var q = new URLSearchParams(); q.set("cale", x.cale);
      cerere("/api/conditional-access-custom-add", "POST", q).then(function(r2){
        propriuMesaj(r2.message, !r2.result);
        if(r2.result){ l.textContent = ""; citeste(); } else { b.disabled = false; }
      }).catch(function(){ b.disabled = false; propriuMesaj("Receptorul nu răspunde.", true); });
    });
    r.appendChild(s); r.appendChild(b); l.appendChild(r);
  });
}
$("propriuCauta").addEventListener("click", function(){
  $("propriuCauta").disabled = true; propriuMesaj("Se trimite...", false);
  cerere("/api/conditional-access-custom").then(arataPropriu).catch(function(){ arataPropriu(null); });
});
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- page translation
# Template texts above, translated on request into the receiver's language (traducere_pagini.py). A new or
# changed text in the template is written here too (web page text test requests it).
TEXTE_PAGINA = {
	"html": (
		N_("Adaugă o linie pentru NCam sau OSCam"),
		N_("Lipește linia C: sau N:"),
		N_("Salvează"),
		N_("Anulează"),
		N_("Linia se salvează în /etc/CCcam.cfg. Modulul o citește la pornire dacă este activată opțiunea de mai jos."),
		N_("Serverele din toate locurile"),
		N_("Acces condiționat"),
		N_("Starea serverelor"),
		N_("Detalii"),
		N_("Servere"),
		N_("Se citesc modulele de pe receptor..."),
		N_("Acum"),
		N_("Pe televizor"),
		N_("Deschide pe televizor: Module de acces condiționat"),
		N_("Ce decriptează acum modulul (canalul, timpul de răspuns) se vede pe televizor, în Informații "
			"despre decriptare."),
		N_("Pagina web a modulului"),
		N_("Unele module au o pagină web proprie (setările, cititoarele, liniile)."),
		N_("Interfețele web ale modulelor"),
		N_("Aceleași comenzi sunt pe televizor, în __DRUM_MENIU__."),
		N_("Stream Relay"),
		N_("Lista de canale"),
		N_("Setările Stream Relay"),
		N_("Descifrare CSA-ALT"),
		N_("Adaugă programul tău (OSCam sau NCam)"),
		N_("Pune fișierul programului (oscam sau ncam, făcut pentru procesorul acestui receptor) pe stick, pe disc, în /tmp "
			"sau în /usr/softcam. OK îl caută, îl copiază în lista modulelor și îi face scriptul de pornire. Configurarea ta "
			"rămâne unde e."),
		N_("Caută"),
	),
	"js": (
		N_("Lipește o singură linie C: sau N: completă."),
		N_("Enable DVB API"),
		N_("Panoul web e oprit în configurarea modulului ("),
		N_("), de aceea adresa lui nu se deschide."),
		N_("Pornește panoul web (portul"),
		N_("Panoul web e pornit pe portul"),
		N_(". Apasă Repornește ca modulul să-l citească."),
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_("Nu rulează."),
		N_("Rulează, procesul"),
		N_(", memorie"),
		N_("fir"),
		N_("fire"),
		N_("de fire"),
		N_("rulează"),
		N_("nu poate porni"),
		N_("Pornește la fiecare pornire a receptorului."),
		N_("Alege"),
		N_("Se alege"),
		N_(": modulul de acum se oprește, iar"),
		N_("pornește acum și la fiecare pornire a receptorului. Continui?"),
		N_("Pornește"),
		N_("Oprește"),
		N_("Se oprește"),
		N_(": canalele criptate nu se mai văd până îl pornești din nou. Continui?"),
		N_("Repornește"),
		N_("Interfața web"),
		N_("Dosar de setări:"),
		N_("Dosarul nu există încă."),
		N_("Se citește dosarul de setări..."),
		N_("Dosarul de setări nu a putut fi determinat."),
		N_("Niciunul"),
		N_("La pornirea receptorului nu pornește niciun modul."),
		N_("La pornirea receptorului nu va mai porni niciun modul, iar cel de acum se oprește. Continui?"),
		N_("Receptorul decriptează acum un canal."),
		N_("Receptorul nu decriptează acum niciun canal (canalul de acum nu este criptat sau niciun modul "
			"nu îl decriptează)."),
		N_("Ultima comandă din pagină:"),
		N_("Nu este instalat niciun modul de acces condiționat. După ce se instalează pachetul unui modul, "
			"acesta apare aici."),
		N_("Programe fără script de pornire, care nu se pot porni de aici:"),
		N_("Se deschide pe televizor..."),
		N_("Receptorul nu răspunde."),
		N_("Receptorul nu a putut citi modulele."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
		N_("Se trimite..."),
		N_("Adaugă"),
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
