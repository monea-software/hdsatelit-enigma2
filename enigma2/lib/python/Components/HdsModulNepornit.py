# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsModulNepornit.py: access module that fails to start (0.7.7, 16.11.2026). A module added from another author's package shows
# only their script's response in the module screen ("Script response (code 1): /usr/softcams/ncam is missing", or "...: line 9
# /usr/bin/oscam: ..." and "did not start"), and the user thinks the image is missing files. Here, two things:
#   - diagnostic(): why it does not start, in a phrase: the program written in the script is missing, lacks execution rights, is made
#     for another processor, or is missing the loader or a library. Read-only (script and ELF header of the program), nothing
#     started; shown in the module screen (Screens/CamSetup.py) and web page (HdsWebControl/acces_conditionat_web.py) under the
#     non-running module. Old libraries that the feed has are already added automatically (Components/HdsBibliotecaLipsa.py); then
#     the phrase says this.
#   - porneste(): upon user press (OK on the module row, first choice, or web page button), OUR package of the same module (same
#     module name; with "-emu" when the foreign module name has it) from HD Satelit feeds (HdsModuleLipsa.provenienta)
#     is installed (or reinstalled, when the broken script is actually theirs), then it is chosen instead of the broken one and
#     started (HdsModuleAcces.Operatie "choose", same as Green). The foreign package remains installed, user settings remain,
#     nothing is deleted; without --force-overwrite: if opkg refuses (a file from another package), the previous choice
#     remains and the user finds out why. Nothing is installed automatically, only at user request (second opinion, 16.11.2026).
#   - dinFeed() (0.7.7): modules from HD feeds Satelit that are NOT installed, shown in the module screen and web
#     page below installed ones, each with "Install <module> from HD feed Satelit"; OK installs, selects, and starts them
#     (start(..., package=<package from list>)), in one click, without going through Extensions. See the section at the
# end. The logic has no module names: type, script, and program come from the receiver, and our package is found by the
# name format (HdsReinstalare.rest_acces / familie_modul, like settings restore); names in comments are only examples of real
# cases. Does not
# import anything from enigma at load (PC tests); `rad` and `sistem` are provided for tests.
import os
import posixpath
import re
import subprocess
import time

try:
	from Components import HdsBibliotecaLipsa as B
	from Components import HdsReinstalare as R
	from Components.HdsInterfeteCam import DOSAR_SCRIPTURI, SCRIPT_MAXIM, SUFIX_GOL, _CALE_ABSOLUTA, _desface, \
		variabile_script
except ImportError:  # PC tests: module loaded from the Components folder
	import HdsBibliotecaLipsa as B
	import HdsReinstalare as R
	from HdsInterfeteCam import DOSAR_SCRIPTURI, SCRIPT_MAXIM, SUFIX_GOL, _CALE_ABSOLUTA, _desface, variabile_script

MOTIVE = ("program_lipsa", "program_stricat", "neexecutabil", "alt_procesor", "biblioteca_lipsa")
DOSARE_BIBLIOTECI = ("/lib", "/usr/lib")
# folders where module packages put their programs (besides /usr/<type>s, the type folder)
DOSARE_PROGRAME = ("/usr/bin", "/usr/sbin", "/usr/local/bin", "/var/bin", "/usr/camd", "/usr/emu", "/var/emu", "/usr/cam",
	"/usr/softcam")
# OE-A script variables that hold the program path (variable name, not any module)
_VAR_PROGRAM = re.compile(r"(?:^|_)(?:DAEMON|BINARY|BIN|BINARYFILE|EXEC|EXE|PROG|PROGRAM)$")
_CUVANT_MODUL = re.compile(r"cams?d?[0-9]*$")
_NUME_PROGRAM = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.+-]{0,63}$")
# e_machine -> processor name, for the user
PROCESOARE = {8: "MIPS", 40: "ARM", 183: "ARM 64-bit", 3: "x86", 62: "x86-64", 42: "SH4", 20: "PowerPC"}
TERMEN_UPDATE_S = 300
TERMEN_INSTALARE_S = 600
IESIRE_MAXIM = 600

_stare = {"lucrare": None, "fel": "", "sufix": "", "faza": "", "text": "", "ok": False, "cand": 0}
_ascultatori = []
_cache = {}


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def _jurnal(text):
	print("[HdsModulNepornit] %s" % text)


# ---------------------------------------------------------------- diagnostics (read-only)

def _cuvinte(text):
	return [c for c in re.split(r"[^a-z0-9]+", (text or "").lower()) if c]


def _familie(*nume):
	"""module name (last word ending in cam/cams/camd) from script suffix or package name; "" otherwise"""
	for n in nume:
		f = R.familie_modul(n or "")
		if f:
			return f
	return ""


def programe(sistem, fel, sufix):
	"""Program paths written in the <type>.<suffix> script, existing or not: those from DAEMON type variables, those from
	the type folder (/usr/<type>s) and, from program folders, those with the module name. Without system tools."""
	try:
		text = sistem.citeste(DOSAR_SCRIPTURI + "/" + fel + "." + sufix, SCRIPT_MAXIM)
	except (OSError, IOError):
		return []
	text = "\n".join(r for r in text.splitlines() if not r.lstrip().startswith("#"))
	valori = variabile_script(text, sufix)
	rez = []

	def adauga(p):
		p = (p or "").rstrip("/")
		d, n = posixpath.split(p)
		if p.startswith("/") and _NUME_PROGRAM.match(n) and p not in rez and not n.endswith((".pid", ".log", ".conf", ".cfg",
				".key", ".sh", ".txt", ".info", ".json", ".xml", ".list", ".lock", ".server", ".user")):
			rez.append(p)
	for k, v in sorted(valori.items()):
		if _VAR_PROGRAM.search(k) and v.startswith("/") and " " not in v:
			adauga(v)
	dosar_fel = "/usr/" + fel + "s"
	# CAM0612A (forum 789 #6239, NovaCam Pro): a module program without "cam" at the end of the name (novacampro) is also
	# recognized by the script name: in program folders, a name containing the suffix root (letters and digits, at least 4)
	radacina = re.sub(r"[^a-z0-9]+", "", (sufix or "").lower())
	for m in _CALE_ABSOLUTA.finditer(_desface(text, valori)):
		p = m.group(1).rstrip("/")
		d, n = posixpath.split(p)
		dupa_nume = len(radacina) >= 4 and radacina in re.sub(r"[^a-z0-9]+", "", n.lower())
		if d == dosar_fel or (d in DOSARE_PROGRAME and (dupa_nume or any(_CUVANT_MODUL.search(c) for c in _cuvinte(n)))):
			adauga(p)
	return rez[:8]


def _format(sistem, p):
	"""Header only. A script with an interpreter is also a valid program."""
	cale = sistem.cale(sistem.tinta(p))
	if not os.path.isfile(cale):
		return None
	try:
		with open(cale, "rb", buffering=0) as f:
			antet = f.read(4)
			if antet == b"\x7fELF":
				clasa = f.read(1)
				if clasa in (b"\x01", b"\x02") and os.fstat(f.fileno()).st_size >= (52 if clasa == b"\x01" else 64):
					return "elf"
	except OSError:
		return None
	return "script" if antet.startswith(b"#!") else "date"


def _date_in_loc_de_program(sistem, fel, p):
	dosar = "/usr/" + fel + "s"
	if posixpath.dirname(p) == dosar or posixpath.dirname(sistem.tinta(p)) == dosar:
		if _format(sistem, p) == "date":
			return {"motiv": "program_stricat", "program": p, "detaliu": "", "din_feed": False}
	return None


def program_stricat(sistem, fel, sufix):
	"""Only programs from the type directory, not auxiliary tools from the script."""
	if getattr(sistem, "acces_nativ", lambda: False)():
		return None
	for p in programe(sistem, fel, sufix):
		d = _date_in_loc_de_program(sistem, fel, p)
		if d:
			return d
	return None


def repara_program(sistem, p):
	"""On the worker thread. Do not substitute another module after the script name."""
	try:
		from Components import HdsPazaScripturi as P
	except ImportError:
		import HdsPazaScripturi as P
	if P.opkg_lucreaza(sistem):
		_jurnal("%s: opkg ocupat" % p)
		return False
	real = sistem.tinta(p)
	pachet = proprietar(sistem.radacina, real)
	if not P.nume_valid(pachet) or not R.rest_acces(pachet):
		_jurnal("%s: fara pachet de modul identificat" % p)
		return False
	rezultat = P.reinstaleaza(sistem.radacina, [pachet])[0][1]
	ok = (rezultat == "gata" and sistem.executabil(p)
		and B.citesteElf(sistem.cale(sistem.tinta(p))) is not None)
	_jurnal("%s: %s, %s, ELF executabil=%s" % (p, pachet, rezultat.split(":", 1)[0], ok))
	return ok


def _biblioteca_exista(sistem, nume):
	return any(sistem.exista(d + "/" + nume) for d in DOSARE_BIBLIOTECI)


def _harta_bibliotecilor():
	try:
		from Components.HdsModuleLipsa import BIBLIOTECI
	except ImportError:
		try:
			from HdsModuleLipsa import BIBLIOTECI
		except ImportError:
			return {}
	return BIBLIOTECI


def diagnostic(sistem, fel, sufix, masina=None, harta=None):
	"""None (reason for not booting unknown) or {"reason", "program", "detail", "din_feed"}: the first program of the script that
	cannot start and why. `masina` = e_machine of the receiver (default HdsBibliotecaLipsa.masinaNoastra())."""
	if harta is None:
		harta = _harta_bibliotecilor()
	noi = B.masinaNoastra() if masina is None else masina
	for p in programe(sistem, fel, sufix):
		if not sistem.exista(p):
			return {"motiv": "program_lipsa", "program": p, "detaliu": "", "din_feed": False}
		real = sistem.tinta(p)
		if not sistem.exista(real):
			return {"motiv": "program_lipsa", "program": p, "detaliu": "", "din_feed": False}
		d = _date_in_loc_de_program(sistem, fel, p)
		if d:
			return d
		if not sistem.executabil(p):
			return {"motiv": "neexecutabil", "program": p, "detaliu": "", "din_feed": False}
		elf = B.citesteElf(sistem.cale(real))
		if elf is None:
			continue   # a script or other file type: nothing more visible from here
		e_machine, interpretor, biblioteci = elf
		if noi is not None and e_machine != noi:
			return {"motiv": "alt_procesor", "program": p, "detaliu": PROCESOARE.get(e_machine, "e_machine %d" % e_machine),
				"din_feed": False}
		if interpretor.startswith("/") and not sistem.exista(interpretor):
			n = interpretor.rsplit("/", 1)[-1]
			return {"motiv": "biblioteca_lipsa", "program": p, "detaliu": interpretor, "din_feed": n in harta}
		for b in biblioteci:
			if "/" not in b and not _biblioteca_exista(sistem, b):
				return {"motiv": "biblioteca_lipsa", "program": p, "detaliu": b, "din_feed": b in harta}
	return None


def diagnosticPeEcran(sistem, fel, sufix):
	"""diagnostic() remembered by size and time of the script and its programs (screen requests it at every cursor
	move and every 5 s; ELF header is read once)."""
	try:
		semn = [sistem.radacina, fel, sufix]
		for p in [DOSAR_SCRIPTURI + "/" + fel + "." + sufix] + programe(sistem, fel, sufix):
			try:
				st = os.stat(sistem.cale(p))
				semn.append((p, st.st_ino, st.st_size, st.st_mtime_ns, st.st_mode))
			except OSError:
				semn.append((p, None))
		cheie = repr(semn)
		if cheie not in _cache:
			if len(_cache) > 32:
				_cache.clear()
			_cache[cheie] = diagnostic(sistem, fel, sufix)
		return _cache[cheie]
	except Exception as e:
		_jurnal("diagnostic %s.%s: %r" % (fel, sufix, e))
		return None


def text(d):
	"""Phrase for the user (screen and web page)."""
	if not d:
		return ""
	m, p, x = d.get("motiv"), d.get("program", ""), d.get("detaliu", "")
	if m == "program_lipsa":
		return _("Modulul nu este întreg: lipsește programul %s.") % p
	if m == "program_stricat":
		return _("Fișierul %s este deteriorat și nu poate porni.") % p
	if m == "neexecutabil":
		return _("Programul %s nu are drept de pornire.") % p
	if m == "alt_procesor":
		return _("Programul %s este făcut pentru alt procesor (%s) și nu poate porni pe acest receptor.") % (p, x)
	if m == "biblioteca_lipsa" and d.get("din_feed"):
		return _("Programului %s îi lipsește %s; fișierul vine singur din feedul HD Satelit.") % (p, x)
	if m == "biblioteca_lipsa":
		return _("Programului %s îi lipsește %s, care nu este în imagine.") % (p, x)
	return ""


def numeModul(sufix, pachet=""):
	"""Module name for the user, as written by the script (NCam from NCam_15.8), with "-emu" when the name has it."""
	f = _familie(sufix, pachet)
	if not f:
		return sufix
	i = (sufix or "").lower().find(f)
	nume = sufix[i:i + len(f)] if i >= 0 else f
	if "emu" in _cuvinte(sufix) + _cuvinte(pachet) and "emu" not in _cuvinte(nume):
		nume += "-emu"
	return nume


def textOferta(sufix, pachet=""):
	return _("Pune %s din feedul HD Satelit") % numeModul(sufix, pachet)


def randOk(sufix):
	"""Row from module screen details: what OK does on a module that cannot start."""
	return _("Apasă OK: %s.") % textOferta(sufix)


# ---------------------------------------------------------------- our package of the same module

def proprietar(rad, cale):
	"""The package that installed file `cale` (from /var/lib/opkg/info/*.list), or ""."""
	d = R._c(rad, "var/lib/opkg/info")
	try:
		nume = sorted(os.listdir(d))
	except OSError:
		return ""
	for n in nume:
		if not n.endswith(".list"):
			continue
		try:
			with open(os.path.join(d, n), "r", encoding="utf-8", errors="replace") as f:
				for rand in f.read(512 * 1024).splitlines():
					if rand.split("\t", 1)[0].strip() == cale:
						return n[:-5]
		except (OSError, IOError):
			continue
	return ""


def inlocuitor(fel, sufix, pachet_strain, disponibile):
	"""(our package, reinstall) for module <type>.<suffix>, from `disponibile` (name from feed lists), or
	(None, False). Corrupt script of our package = same package, reinstalled."""
	if pachet_strain and pachet_strain in disponibile and R.rest_acces(pachet_strain):
		return pachet_strain, True
	ale_noastre = {}
	for n in disponibile:
		r = R.rest_acces(n)
		if r:
			ale_noastre.setdefault(r, []).append(n)
	f = _familie(sufix, pachet_strain)
	if f:
		emu = "emu" in _cuvinte(sufix) + _cuvinte(pachet_strain)
		for rest in ((f + "-emu", f) if emu else (f,)):
			if rest in ale_noastre:
				p = sorted(ale_noastre[rest])[0]
				return p, p == pachet_strain
	p = R.pachet_din_feed(pachet_strain or sufix, disponibile) if (pachet_strain or sufix) else None
	return (p, p == pachet_strain) if p else (None, False)


TIPAR_SCRIPT = re.compile(r"^/?etc/init\.d/([A-Za-z][A-Za-z0-9_-]{0,31})\.([A-Za-z0-9][A-Za-z0-9._+-]{0,63})$")


def scriptulPachetului(rad, pachet, fel):
	"""Suffix of the script <type>.<x> placed by `pachet` (from its .list), or ""."""
	try:
		with open(R._c(rad, "var/lib/opkg/info/%s.list" % pachet), "r", encoding="utf-8", errors="replace") as f:
			randuri = f.read(256 * 1024).splitlines()
	except (OSError, IOError):
		return ""
	for rand in randuri:
		m = TIPAR_SCRIPT.match(rand.split("\t", 1)[0].strip())
		if m and m.group(1) == fel and m.group(2) != SUFIX_GOL and os.path.isfile(R._c(rad, "etc/init.d/%s.%s" % m.groups())):
			return m.group(2)
	return ""


def _al_nostru(pachet):
	"""True when the newest version of the package is in an HD Satelit feed (HdsModuleLipsa.provenienta)."""
	try:
		try:
			from Components import HdsModuleLipsa as M
		except ImportError:
			import HdsModuleLipsa as M
		versiune, _motiv = M.provenienta(pachet)
		return versiune is not None
	except Exception as e:
		_jurnal("provenienta %s: %r" % (pachet, e))
		return False


def _scurt(iesire):
	"""last rows of opkg, without addresses with name and password"""
	randuri = [re.sub(r"(https?://)[^/@\s]*@", r"\1", r.strip()) for r in (iesire or "").splitlines() if r.strip()]
	return " / ".join(randuri[-2:])[:IESIRE_MAXIM]


def pune(rad, fel, sufix, opkg=None, al_nostru=None, ruleaza=None, pachet=None):
	"""On a separate thread: opkg update, our package of the installed (or reinstalled) module, its found script. Returns {"ok",
	"reason", "package", "sufix_nou", "error"}; reasons: done, fara_opkg, lipsa_din_feed, foreign, nu_s_a_instalat, fara_script.
	`opkg`, `al_nostru(pachet)` and `run(command, timeout) -> (code, output)` are provided for tests. With `pachet` (a module
	from the feed that is not installed, from dinFeed) that exact package is installed, without matching by module name."""
	al_nostru = al_nostru or _al_nostru
	ruleaza = ruleaza or _ruleaza
	rez = {"ok": False, "motiv": "", "pachet": "", "sufix_nou": "", "eroare": ""}
	comanda = R._opkg(rad, opkg)
	if comanda is None:
		rez["motiv"] = "fara_opkg"
		return rez
	cod, iesire = ruleaza(comanda + _argumenteUpdate(rad), TERMEN_UPDATE_S)
	if cod != 0:
		_jurnal("opkg update: cod %s (%s)" % (cod, _scurt(iesire)))
	if pachet:
		pachet, reinstalare = (pachet if pachet in R._in_liste(rad) else None), False
	else:
		strain = proprietar(rad, DOSAR_SCRIPTURI + "/" + fel + "." + sufix)
		pachet, reinstalare = inlocuitor(fel, sufix, strain, R._in_liste(rad))
	if not pachet:
		rez["motiv"] = "lipsa_din_feed"
		return rez
	rez["pachet"] = pachet
	if not al_nostru(pachet):
		rez["motiv"] = "strain"
		return rez
	argv = comanda + ["install"] + (["--force-reinstall"] if reinstalare else []) + [pachet]
	cod, iesire = ruleaza(argv, TERMEN_INSTALARE_S)
	_jurnal("%s: cod %s" % (" ".join(argv[1:]), cod))
	if cod and "not available from any configured src" in iesire:
		try:
			from Components import HdsOpkgOrfane as O
		except ImportError:
			import HdsOpkgOrfane as O
		if O.curata_cereri(rad, O.fara_sursa(iesire.splitlines(), (pachet,)), _jurnal):
			cod, iesire = ruleaza(argv, TERMEN_INSTALARE_S)
			_jurnal("reluare %s: cod %s" % (pachet, cod))
	if cod != 0:
		rez["motiv"] = "nu_s_a_instalat"
		rez["eroare"] = _scurt(iesire)
		return rez
	rez["sufix_nou"] = scriptulPachetului(rad, pachet, fel)
	if not rez["sufix_nou"]:
		rez["motiv"] = "fara_script"
		return rez
	rez["ok"], rez["motiv"] = True, "gata"
	return rez


def _ruleaza(comanda, termen):
	def ruleaza(comanda):
		try:
			r = subprocess.run(comanda, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=termen)
			return r.returncode, r.stdout.decode("utf-8", "replace")[-8192:]
		except Exception as e:
			return -1, str(e)
	return R._cu_lista(comanda, ruleaza)         # COR2412A


def textRezultat(r, nume):
	"""Phrase after installation (before choice), when it failed."""
	m = (r or {}).get("motiv")
	if m == "fara_opkg":
		return _("Pe receptor nu este opkg; modulul nu se poate pune.")
	if m == "lipsa_din_feed":
		return _("Feedul HD Satelit nu are modulul %s pentru acest receptor (sau receptorul nu are internet acum).") % nume
	if m == "strain":
		return _("%s are o versiune mai nouă în altă sursă; nu îl instalez singur.") % r.get("pachet", nume)
	if m == "nu_s_a_instalat":
		return _("%s nu s-a putut instala: %s") % (r.get("pachet", nume), r.get("eroare") or "-")
	if m == "fara_script":
		return _("%s s-a instalat, dar nu are script de pornire.") % r.get("pachet", nume)
	return ""


# ---------------------------------------------------------------- on receiver: work and selection

def inLucru():
	return _stare["lucrare"] is not None


def stareWeb():
	"""For the web page: {"in_lucru", "type", "suffix", "text", "ok", "when"}."""
	return {"in_lucru": inLucru(), "fel": _stare["fel"], "sufix": _stare["sufix"], "text": _stare["text"],
		"ok": bool(_stare["ok"]), "cand": _stare["cand"]}


def asculta(f):
	if f not in _ascultatori:
		_ascultatori.append(f)


def lasa(f):
	if f in _ascultatori:
		_ascultatori.remove(f)


def _anunta(textul, ok, gata):
	_stare["text"], _stare["ok"], _stare["cand"] = textul, ok, int(time.time())
	if gata:
		_stare["lucrare"] = None
		_jurnal("gata (%s): %s" % ("bun" if ok else "nu", textul))
	for f in list(_ascultatori):
		try:
			f(textul, ok, gata)
		except Exception as e:
			_jurnal("ascultator: %r" % (e,))
	if gata and textul and not _ascultatori:
		# module screen is not open (work started from web page, or screen closed in the meantime): message on TV
		try:
			from Tools import Notifications
			from Screens.MessageBox import MessageBox
			Notifications.AddPopup(textul, MessageBox.TYPE_INFO if ok else MessageBox.TYPE_ERROR, 15, "HdsModulNepornit")
		except Exception as e:
			_jurnal("mesajul: %r" % (e,))


def porneste(fel, sufix, rad="/", lucrare=None, operatie=None, pachet=None):
	"""At user request: installs our package of module <type>.<suffix> on a thread, then selects and starts it. False when a job
	or module command is already running. `lucrare` (HdsImportSurse.Job) and `operatie` (HdsModuleAcces.Operation)
	are provided for tests. With `pachet` (a row from dinFeed): that exact package, and the displayed name is the
	module from the package name."""
	try:
		from Components import HdsModuleAcces as H
	except ImportError:
		import HdsModuleAcces as H
	if inLucru() or H.in_curs() is not None:
		return False
	if lucrare is None:
		from Components.HdsImportSurse import Lucrare as lucrare
	operatie = operatie or H.Operatie
	nume = (R.rest_acces(pachet) or pachet) if pachet else numeModul(sufix)
	_stare.update({"fel": fel, "sufix": sufix, "faza": "instalare"})
	_anunta(_("Se pune %s din feedul HD Satelit...") % nume, False, False)

	def dupaAlegere(r):
		if r.get("ok"):
			_anunta(_("%s din feedul HD Satelit e pus și pornit.") % nume, True, True)
		else:
			try:
				from Screens.CamSetup import text_rezultat
				t = text_rezultat(r)
			except Exception:
				t = r.get("motiv") or ""
			_anunta(t, False, True)

	def gata(r, eroare):
		if eroare or not r:
			_anunta(_("%s nu s-a putut instala: %s") % (nume, eroare or "-"), False, True)
			return
		if not r.get("ok"):
			_anunta(textRezultat(r, nume), False, True)
			return
		_stare["faza"] = "alegere"
		_anunta(_("Se pornește %s...") % r["sufix_nou"], False, False)
		try:
			o = operatie("alege", fel=fel, sufix=r["sufix_nou"], la_final=dupaAlegere)
			o.porneste()
		except Exception as e:
			_anunta(_("%s nu a pornit.") % r["sufix_nou"] + " (%s)" % e, False, True)
	_stare["lucrare"] = True    # busy before thread: work that finishes on the spot releases itself
	if pachet:
		obiect = lucrare(lambda: pune(rad, fel, sufix, pachet=pachet), gata)
	else:
		obiect = lucrare(lambda: pune(rad, fel, sufix), gata)
	if _stare["lucrare"] is True:
		_stare["lucrare"] = obiect   # kept alive until the end (the work eTimer)
	return True


# ---------------------------------------------------------------- modules from our feeds that are not installed So the
# user doesn't have to search for the module in Extensions, then come back to Conditional Access to select it: below installed
# modules are modules from HD feeds Satelit that are not installed, each with "Install <module> from HD feed Satelit" (OK:
# installed, selected, started, with start(..., package=)). Packages are found by name format (enigma2-plugin-<module
# category>-<module>, HdsReinstalare.rest_acces; type = category in singular, like program folders /usr/<type>s), only those
# whose newest version, on receiver architectures, is in an HD feed Satelit (another feed with a newer version: row does not
# appear, and install() refuses it anyway). Opkg lists are read on a thread, once per change (size and time of each list),
# only module package blocks; on thread enigma2 remains only a look in the list folder and a status per row. When our source
# lists are missing (newly flashed receiver) or older than VARSTA_LISTE_S, the thread first performs opkg update, once at
# interface boot and only when opkg is not working. Without opkg (PC tests): nothing.
VARSTA_LISTE_S = 3 * 24 * 3600
_SFARSIT_NEMODUL = ("-dbg", "-dev", "-src", "-doc", "-staticdev", "-ptest")
_feed = {"semn": None, "lista": [], "in_lucru": False, "update_facut": False}


def _pachetDeModul(nume):
	"""(type, module) for enigma2-plugin-<module_category>-<module>, or (None, None)"""
	rest = R.rest_acces(nume)
	if not rest or rest.endswith(_SFARSIT_NEMODUL) or "-locale-" in rest:
		return None, None
	return nume.split("-")[2][:-1], rest


def strofeModule(text):
	"""Module package stanzas from an opkg list (Packages): only their blocks are unpacked."""
	try:
		from Components import HdsPachete as P
	except ImportError:
		import HdsPachete as P
	rez = []
	for bloc in text.split("\n\n"):
		bloc = bloc.strip("\n")
		if not bloc.startswith("Package:"):
			continue
		if _pachetDeModul(bloc.split("\n", 1)[0][8:].strip())[0] is None:
			continue
		rez += P.strofe_din_text(bloc)
	return rez


_DATA_DESCRIERE = re.compile(r"\(([0-9]{2}\.[0-9]{2}\.[0-9]{4})\)")


def _cuDataDinDescriere(versiune, descriere):
	"""FAL1612L (AS1031): the date of the author's commit that our module packages put in the first line of their
	description ("NCam 15.8+ (10.12.2026) softcam ...") goes next to the version in the feed row of the module screen
	and of the web page: "1:15.8+git11018+6e955fc-r1 (10.12.2026)". Display only (the field is not used to install);
	unchanged without such a date, when the version already has it or when it would pass 64 characters."""
	m = _DATA_DESCRIERE.search(descriere or "")
	if not m or not versiune or m.group(1) in versiune:
		return versiune
	rez = "%s (%s)" % (versiune, m.group(1))
	return rez if len(rez) <= 64 else versiune


def moduleDinListe(surse, arhitecturi):
	"""[{"package", "type", "name", "version", "description"}] from `surse` = [(a_noastra, [stanzas])], by name: module
	packages whose newest version on receiver architectures is in one of our sources (for equal versions ours wins, like
	at HdsModuleLipsa.provenance)."""
	try:
		from Components import HdsPachete as P
	except ImportError:
		import HdsPachete as P
	cele_mai_noi = {}
	for a_noastra, strofe in surse:
		for s in strofe:
			p = s.get("package", "")
			if _pachetDeModul(p)[0] is None or not P.nume_valid(p):
				continue
			if not P._arhitectura_buna(s.get("architecture", ""), arhitecturi):
				continue
			v = s.get("version", "")
			b = cele_mai_noi.get(p)
			if b is not None:
				c = P.compara_versiuni(v, b[0])
				if c < 0 or (c == 0 and (b[1] or not a_noastra)):
					continue
			cele_mai_noi[p] = (v, bool(a_noastra), s)
	rez = []
	for p, (v, a_noastra, s) in cele_mai_noi.items():
		if not a_noastra:
			continue
		fel, nume = _pachetDeModul(p)
		descriere = (s.get("description", "") or "").split("\n", 1)[0].strip()[:120]
		rez.append({"pachet": p, "fel": fel, "nume": nume, "versiune": _cuDataDinDescriere(v[:64], descriere),
			"descriere": descriere})
	rez.sort(key=lambda x: (x["fel"], x["nume"]))
	return rez


def _surseNoastre(conf, nume, adresa):
	try:
		from Components import HdsModuleLipsa as M
	except ImportError:
		import HdsModuleLipsa as M
	return M._sursaNoastra(conf, nume, adresa)


def _conf(rad):
	try:
		from Components import HdsPachete as P
	except ImportError:
		import HdsPachete as P
	return P.citeste_configurarea(rad)


def semnListe(rad, conf):
	"""size and time of each opkg list: changes on any opkg update"""
	d = R._c(rad, conf.lists_dir.lstrip("/"))
	try:
		return tuple(sorted((n, st.st_size, int(st.st_mtime)) for n, st in
			((n, os.stat(os.path.join(d, n))) for n in os.listdir(d))))
	except OSError:
		return ()


def listeVechi(rad, conf, a_noastra=None, acum=None):
	"""True when one of our sources has no downloaded list or the list is older than VARSTA_LISTE_S (or there is no source
	of ours)"""
	a_noastra = a_noastra or _surseNoastre
	acum = time.time() if acum is None else acum
	noastre = [n for n, a in conf.surse if a_noastra(conf, n, a)]
	if not noastre:
		return True
	for n in noastre:
		try:
			if acum - os.path.getmtime(os.path.join(R._c(rad, conf.lists_dir.lstrip("/")), n)) > VARSTA_LISTE_S:
				return True
		except OSError:
			return True
	return False


def _opkgOcupat(rad):
	try:
		try:
			from Components.HdsActualizari import opkg_ocupat
		except ImportError:
			from HdsActualizari import opkg_ocupat
		return bool(opkg_ocupat(rad))
	except Exception as e:
		_jurnal("lacatul opkg: %r" % (e,))
		return False


def reface(rad, comanda, a_noastra=None, ruleaza=None, ocupat=None):
	"""On thread: opkg update when needed (once on interface startup), then module list from feed, kept in _feed."""
	a_noastra = a_noastra or _surseNoastre
	ruleaza = ruleaza or _ruleaza
	ocupat = ocupat or _opkgOcupat
	try:
		conf = _conf(rad)
		if not _feed["update_facut"] and listeVechi(rad, conf, a_noastra) and not ocupat(rad):
			_feed["update_facut"] = True
			cod, iesire = ruleaza(comanda + _argumenteUpdate(rad), TERMEN_UPDATE_S)
			_jurnal("modulele din feed: opkg update, cod %s%s" % (cod, (" (%s)" % _scurt(iesire)) if cod else ""))
			conf = _conf(rad)
		semn = semnListe(rad, conf)
		surse = []
		d = R._c(rad, conf.lists_dir.lstrip("/"))
		for n, a in conf.surse:
			f = os.path.join(d, n)
			if not os.path.isfile(f):
				continue
			try:
				with open(f, "r", encoding="utf-8", errors="replace") as fh:
					text = fh.read()
			except (OSError, IOError):
				continue
			surse.append((a_noastra(conf, n, a), strofeModule(text)))
		_feed["lista"] = moduleDinListe(surse, conf.arhitecturi)
		_feed["semn"] = semn
	except Exception as e:
		_jurnal("modulele din feed: %r" % (e,))
	finally:
		_feed["in_lucru"] = False


def _peFir(functie):
	import threading
	fir = threading.Thread(target=functie, name="hds-module-feed")
	fir.daemon = True
	fir.start()


def dinFeed(rad="/", opkg=None, a_noastra=None, pe_fir=None):
	"""For the module screen and web page, on thread enigma2: [{"package", "type", "name", "version", "description"}], modules
	from our feeds that are not installed, from the last list read (those installed in the meantime no longer appear). When
	lists have changed since the last read, starts reading again on a thread; rows appear at the next refresh. `opkg`,
	`a_noastra(conf, name, address)` and `pe_fir(functie)` are provided for tests."""
	comanda = R._opkg(rad, opkg)
	if comanda is None:
		return []
	try:
		conf = _conf(rad)
		semn = semnListe(rad, conf)
		if semn != _feed["semn"] and not _feed["in_lucru"]:
			_feed["in_lucru"] = True
			try:
				(pe_fir or _peFir)(lambda: reface(rad, comanda, a_noastra))
			except Exception as e:
				_feed["in_lucru"] = False
				_jurnal("modulele din feed: firul %r" % (e,))
		info = R._c(rad, conf.info_dir.lstrip("/"))
		return [dict(x) for x in _feed["lista"] if not os.path.exists(os.path.join(info, x["pachet"] + ".control"))]
	except Exception as e:
		_jurnal("modulele din feed: %r" % (e,))
		return []


def textOfertaFeed(x):
	"""Row of a module from feed (dinFeed) in the list: Install <module> from HD Satelit feed"""
	nume = x["nume"]
	if x.get("versiune"):
		nume += " " + x["versiune"]
	return _("Pune %s din feedul HD Satelit") % nume


def randOkFeed(x):
	return _("Apasă OK: %s.") % textOfertaFeed(x)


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
