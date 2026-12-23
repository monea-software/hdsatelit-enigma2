# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCheiPublice.py: user's public keys (SoftCam.Key file) brought in with one press, like for other module managers (0.7.7). In
# the access modules screen (Screens/CamSetup.py) a row at the end of the list and on the /conditional-access web page
# (HdsWebControl/acces_conditionat_web.py) a card: OK (or the button) downloads the file from the address in the setting, puts it
# where installed modules read it, and restarts the running module so it reads the new keys.
#
# Rules:
#   - nothing is brought automatically: only on user press; image packages and initial files have no keys;
#   - address is a user setting (TV: Yellow on row; web: field in card), empty = ADRESA_FABRICA; kept, with date and
#     result of the last fetch, in FISIER_STARE (no key in it: only address, date, number of keys, paths);
#   - downloaded file is verified only for format (size, text, not a web page, a few lines with key format) and
#     written unchanged; if it fails, no file is touched (an error page does not replace good keys);
#   - where: for each installed module (and the one started by another program), the order in which the module searches for its keys:
#     its configuration folder, then DOSARE_COMUNE (like modules from our feed; other authors' look in the configuration folder and in
#     /var/keys). The first SoftCam.Key found (name with any letters, as on disk; path without links) is replaced on the spot; only when
#     there is none, the file is created in the configuration folder (or in the first common folder). Modules whose program does not
#     have the word SoftCam.Key in it (do not read keys) are skipped;
#   - the user's file is not lost, no matter how many fetches follow: next to it remain numeCopie(name) = the one before the
#     FIRST fetch (made once, never overwritten) and numeCopie(name, "before") = the one before the current fetch, only when
#     it is not exactly what the previous fetch wrote (its sign, sha256, kept in FISIER_STARE): the user (or module) changed
#     it between fetches. Copies are made from the whole file, in pieces, and end in .key (remain closed for assistance, like
#     SoftCam.Key); files are written in one piece (new file next to it, then os.replace);
#   - the running module whose file changed is restarted via its script (HdsModuleAcces.Operatie, like Yellow); module
#     started by another program is not touched (text says user restarts it from that program);
#   - downloading, searching locations, and writing run on one thread (HdsImportSurse.Work); on thread enigma2 no
#     file is read during screen refresh: the state is read once and kept in memory. Imports
# nothing from enigma at load (tests on PC); `sistem`, `descarca`, `lucrare` and `operatie` are provided for tests.
import hashlib
import json
import os
import posixpath
import re
import shutil
import socket
import ssl
import time

try:
	from urllib.request import Request, build_opener, HTTPHandler, HTTPSHandler
	from urllib.error import HTTPError, URLError
except ImportError:  # pragma: no cover
	Request = build_opener = HTTPHandler = HTTPSHandler = HTTPError = URLError = None

NUME = "SoftCam.Key"
# public address used by others' module managers for the same thing; only the factory value of the setting
ADRESA_FABRICA = "https://raw.githubusercontent.com/MOHAMED19OS/SoftCam_Emu/main/SoftCam.Key"
FISIER_STARE = "/etc/enigma2/hdsatelit/chei-publice.json"
# after the config folder, like modules from our feed (softcam-key-locations patch of recipes)
DOSARE_COMUNE = ("/etc/tuxbox/config", "/usr/keys", "/var/keys")
ADRESA_MAXIM = 512
OCTETI_MAXIM = 4 * 1024 * 1024
TERMEN_S = 20
TERMEN_TOTAL_S = 60
MINIM_CHEI = 3
PROGRAM_MAXIM = 64 * 1024 * 1024
AGENT = "Enigma2 HD Satelit"

MOTIVE = ("adresa", "nu_raspunde", "certificat", "prea_mare", "nu_e_text", "fara_chei", "scriere")
# a key line: type (a letter), identifier (hex), key name, value (hex); comment after ; or # is allowed
_RAND_CHEIE = re.compile(r"^\s*[A-Za-z]\s+[0-9A-Fa-f]{1,16}\s+[A-Za-z0-9]{1,16}\s+[0-9A-Fa-f]{2,}(?:\s|;|#|$)")
_ADRESA = re.compile(r"^https?://[^\s/?#@]+(?::[0-9]{1,5})?(?:[/?#][^\s]*)?$", re.IGNORECASE)

_stare = {"lucrare": None, "incarcata": False, "adresa": "", "cand": 0, "chei": 0, "fisiere": [], "semn": "", "text": "",
	"ok": False, "mesaj_cand": 0}
_SEMN = re.compile(r"^[0-9a-f]{64}$")
_ascultatori = []


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def ngettext(unu, multe, n):
	"""Translated plural (Components/HdsPlural: forms from language's Plural-Forms, form for 1 and without digit); name is the one
	known by xgettext."""
	try:
		try:
			from Components import HdsPlural as P
		except ImportError:
			import HdsPlural as P
		return P.ngettext(unu, multe, n)
	except Exception:
		return unu if n == 1 else multe


def _jurnal(text):
	print("[HdsCheiPublice] %s" % text)


class EroareChei(Exception):
	def __init__(self, motiv, cale=""):
		Exception.__init__(self, motiv)
		self.motiv = motiv
		self.cale = cale


# ---------------------------------------------------------------- address and status

def adresaBuna(adresa):
	"""Cleaned address (http:// or https://, no spaces, at most ADRESA_MAXIM), or None."""
	a = (adresa or "").strip()
	if not a or len(a) > ADRESA_MAXIM or not _ADRESA.match(a):
		return None
	return a


def _caleStare(sistem=None):
	return sistem.cale(FISIER_STARE) if sistem is not None else FISIER_STARE


def incarca(sistem=None, fortat=False):
	"""State from FISIER_STARE, read only once (or with `fortat`); without file, empty values."""
	if _stare["incarcata"] and not fortat:
		return _stare
	_stare["incarcata"] = True
	try:
		with open(_caleStare(sistem), "rb") as f:
			d = json.loads(f.read(65536).decode("utf-8"))
	except (OSError, IOError, ValueError):
		d = {}
	if not isinstance(d, dict):
		d = {}
	adresa = d.get("adresa") if isinstance(d.get("adresa"), str) else ""
	_stare["adresa"] = adresaBuna(adresa) or ""
	_stare["cand"] = int(d.get("cand") or 0) if isinstance(d.get("cand"), (int, float)) else 0
	_stare["chei"] = int(d.get("chei") or 0) if isinstance(d.get("chei"), (int, float)) else 0
	fisiere = d.get("fisiere") if isinstance(d.get("fisiere"), list) else []
	_stare["fisiere"] = [f for f in fisiere if isinstance(f, str) and f.startswith("/")][:16]
	semn = d.get("semn") if isinstance(d.get("semn"), str) else ""
	_stare["semn"] = semn if _SEMN.match(semn) else ""
	return _stare


def _salveaza(sistem=None):
	cale = _caleStare(sistem)
	d = {"adresa": _stare["adresa"], "cand": _stare["cand"], "chei": _stare["chei"], "fisiere": _stare["fisiere"],
		"semn": _stare["semn"]}
	try:
		os.makedirs(os.path.dirname(cale), exist_ok=True)
		nou = cale + ".nou"
		with open(nou, "w") as f:
			json.dump(d, f)
		os.replace(nou, cale)
	except (OSError, IOError) as e:
		_jurnal("starea nu s-a scris: %s" % e)


def adresa(sistem=None):
	"""Address from where keys are fetched: the one set by the user, otherwise ADRESA_FABRICA."""
	return incarca(sistem)["adresa"] or ADRESA_FABRICA


def puneAdresa(text, sistem=None):
	"""New user address; empty (or even ADRESA_FABRICA) = factory address. -> (good, message)."""
	incarca(sistem)
	t = (text or "").strip()
	if not t or t == ADRESA_FABRICA:
		_stare["adresa"] = ""
		_salveaza(sistem)
		return True, _("Adresa din fabrică e pusă la loc.")
	a = adresaBuna(t)
	if a is None:
		return False, _textAdresaRea()
	_stare["adresa"] = a
	_salveaza(sistem)
	return True, _("Adresa nouă e salvată.")


# ---------------------------------------------------------------- texts (same on TV and web)

def textChei(n):
	"""Number of keys with the language's plural form (in Romanian: o cheie, 5 chei, 22 chei)."""
	return ngettext("%d cheie", "%d chei", n) % n


def textData(cand):
	return time.strftime("%d.%m.%Y %H:%M", time.localtime(cand))


def textRand():
	"""Line from module screen, with date of last fetch (memory only)."""
	s = incarca()
	t = _("Adu cheile publice (SoftCam.Key)")
	if s["cand"]:
		return t + "  (" + _("ultima dată %s") % textData(s["cand"]) + ")"
	return t + "  (" + _("încă neaduse") + ")"


def tasteRand():
	"""(Green, Yellow) on the keys line in the module screen"""
	return _("Adu cheile"), _("Schimbă adresa")


def tastatura():
	"""(title, start text) of the TV keyboard (Yellow on keys line)"""
	return _("Adresa cheilor publice (gol = adresa din fabrică)"), adresa()


def dinTastatura(text):
	"""Text written by user with TV keyboard: new address (empty = factory one). -> (good, message)"""
	return puneAdresa(text)


def textUltima():
	s = incarca()
	if not s["cand"]:
		return _("Cheile publice nu au fost aduse încă.")
	return _("Ultima aducere: %s, %s.") % (textData(s["cand"]), textChei(s["chei"]))


def _textCe():
	return _("Se aduce fișierul SoftCam.Key de la adresa de mai jos și se pune unde îl citesc modulele instalate; modulul "
		"care rulează e repornit, ca să citească cheile noi.")


def _textAdresaRea():
	return _("Adresa nu e bună: trebuie să înceapă cu http:// sau https:// și să nu aibă spații.")


def randuriDetalii():
	"""Details of the line in the module screen."""
	s = incarca()
	r = ["OK: " + _textCe(), _("Adresa: %s") % adresa(), _("Galben") + ": " + tasteRand()[1], "", textUltima()]
	if s["cand"] and s["fisiere"]:
		r.append(_("În: %s") % ", ".join(s["fisiere"]))
		r.append(_("Fișierul de dinainte de prima aducere rămâne lângă el, ca %s; cel schimbat între aduceri, ca %s.") % (
			numeCopie(NUME), numeCopie(NUME, "inainte")))
	return r


def texteWeb():
	"""Texts of the card on the web page, translated on the receiver (same msgid as on TV, where possible)."""
	return {"titlu": _("Cheile publice (SoftCam.Key)"), "buton": _("Adu cheile publice (SoftCam.Key)"),
		"nota": _textCe() + " " + _("Nimic nu se aduce singur, numai când apeși."),
		"eticheta_adresa": (_("Adresa: %s") % "").strip(), "salveaza": _("Salvează"), "nota_adresa": tastatura()[0]}


def textMotiv(motiv, cale=""):
	if motiv == "adresa":
		return _textAdresaRea()
	t = {
		"nu_raspunde": _("adresa nu răspunde (internetul receptorului sau adresa)"),
		"certificat": _("certificatul site-ului nu e bun"),
		"scriere": _("nu s-a putut scrie %s") % cale,
	}.get(motiv) or _("la adresă nu e un fișier de chei (poate adresa e greșită)")
	return _("Cheile publice nu s-au putut aduce: %s.") % t


# ---------------------------------------------------------------- download and verification

def descarca(adr, maxim=OCTETI_MAXIM, termen=TERMEN_S, total=TERMEN_TOTAL_S):
	"""GET with size and time limit -> bytes. Raise EroareChei."""
	if adresaBuna(adr) is None:
		raise EroareChei("adresa")
	cerere = Request(adr, headers={"User-Agent": AGENT, "Accept": "*/*", "Accept-Encoding": "identity"})
	deschizator = build_opener(HTTPHandler(), HTTPSHandler(context=ssl.create_default_context()))
	inceput = time.time()
	try:
		raspuns = deschizator.open(cerere, timeout=termen)
		try:
			bucati, n = [], 0
			while True:
				b = raspuns.read(65536)
				if not b:
					break
				n += len(b)
				if n > maxim:
					raise EroareChei("prea_mare")
				if time.time() - inceput > total:
					raise EroareChei("nu_raspunde")
				bucati.append(b)
			return b"".join(bucati)
		finally:
			raspuns.close()
	except EroareChei:
		raise
	except HTTPError as e:
		_jurnal("raspunsul %d" % e.code)
		e.close()
		raise EroareChei("nu_raspunde")
	except URLError as e:
		motiv = getattr(e, "reason", None)
		_jurnal("legatura: %s" % type(motiv).__name__)
		raise EroareChei("certificat" if isinstance(motiv, ssl.SSLError) else "nu_raspunde")
	except (socket.timeout, socket.error, ssl.SSLError, ValueError, OSError) as e:
		_jurnal("legatura: %s" % type(e).__name__)
		raise EroareChei("nu_raspunde")


def numarChei(octeti):
	"""How many lines with a key format the file has; raise EroareChei when it is not a key file. Values are not written anywhere
	(not even in the log)."""
	if not octeti or len(octeti) > OCTETI_MAXIM:
		raise EroareChei("prea_mare" if octeti else "fara_chei")
	if b"\x00" in octeti:
		raise EroareChei("nu_e_text")
	try:
		text = octeti.decode("utf-8-sig")
	except UnicodeDecodeError:
		text = octeti.decode("latin-1")
	mic = text.lower()
	if "<html" in mic or "<!doctype" in mic or "<body" in mic:
		raise EroareChei("nu_e_text")
	n = sum(1 for r in text.splitlines() if _RAND_CHEIE.match(r))
	if n < MINIM_CHEI:
		raise EroareChei("fara_chei")
	return n


# ---------------------------------------------------------------- where modules read them

def numeCopie(nume, fel="bak"):
	"""SoftCam.Key -> SoftCam.bak.Key (or SoftCam.<type>.Key): all .key at the end, so it remains closed for help."""
	baza, punct, ext = nume.rpartition(".")
	return (baza + "." + fel + "." + ext) if punct and baza else nume + "." + fel


def _h():
	try:
		from Components import HdsModuleAcces as H
	except ImportError:  # probes on PC
		import HdsModuleAcces as H
	return H


def _programe(sistem, fel, sufix):
	try:
		try:
			from Components import HdsModulNepornit as N
		except ImportError:  # probes on PC
			import HdsModulNepornit as N
		return N.programe(sistem, fel, sufix)
	except Exception as e:
		_jurnal("programele lui %s: %r" % (sufix, e))
		return []


def citesteChei(sistem, programe):
	"""True when the first existing program has the word SoftCam.Key in it (module reads keys), False when it doesn't,
	None when none can be read. Read-only, in pieces."""
	ac = NUME.encode("ascii")
	for p in programe:
		try:
			with open(sistem.cale(p), "rb") as f:
				rest, citit = b"", 0
				while citit < PROGRAM_MAXIM:
					b = f.read(1024 * 1024)
					if not b:
						return False
					citit += len(b)
					if ac in rest + b:
						return True
					rest = b[-len(ac):]
				return False
		except (OSError, IOError):
			continue
	return None


def _fisierInDosar(sistem, dosar):
	"""Path without links of SoftCam.Key (name with any letters) from `dosar` (already without links), or None."""
	try:
		nume = sistem.listeaza(dosar)
	except (OSError, IOError, ValueError):
		return None
	for n in sorted(nume):
		if n.lower() == NUME.lower():
			cale = sistem.tinta(posixpath.join(dosar, n))
			if os.path.isfile(sistem.cale(cale)):
				return cale
	return None


def tintaModul(sistem, dosar):
	"""The file that a module reads with configuration folder `dosar` ("" = unknown): the first SoftCam.Key in the folder and in
	DOSARE_COMUNE, path without links; otherwise the new one in the folder (or in the first common folder that exists). -> (path, exists)"""
	dosare = []
	for d in ([dosar.rstrip("/")] if dosar and dosar.startswith("/") else []) + list(DOSARE_COMUNE):
		d = sistem.tinta(d)
		if d not in dosare:
			dosare.append(d)
	for d in dosare:
		cale = _fisierInDosar(sistem, d)
		if cale:
			return cale, True
	for d in dosare:
		if os.path.isdir(sistem.cale(d)):
			return posixpath.join(d, NUME), False
	return posixpath.join(DOSARE_COMUNE[0], NUME), False


def tinte(sistem=None, H=None):
	"""[{path, exists, modules: [{type, suffix, pids, reads, other}]}]: files to write, with modules that read them. On thread."""
	H = H or _h()
	sistem = sistem or H.SistemAcces()
	stari = [H.citeste(sistem, fel) for fel in H.feluri(sistem)]
	dosare = dict(((d["fel"], d["sufix"]), d["dosar"]) for d in H.dosare_configurare(sistem, stari))
	module = []
	for st in stari:
		for e in st.emulatoare:
			programe = []
			for pid in e.pids:
				try:
					programe.append(sistem.legatura("/proc/%d/exe" % pid).replace(" (deleted)", ""))
				except (OSError, IOError, ValueError):
					pass
			programe += _programe(sistem, st.fel, e.sufix)
			module.append({"fel": st.fel, "sufix": e.sufix, "pids": list(e.pids), "alt": False,
				"dosar": dosare.get((st.fel, e.sufix)) or "", "citeste": citesteChei(sistem, programe)})
	try:
		for a in H.pornite_de_alt_program(sistem, stari, descriptori=False):
			dosar, programe = "", []
			for pid in a["pids"]:
				try:
					argumente = sistem.citeste("/proc/%d/cmdline" % pid, 8192).split("\0")[1:]
					dosar = dosar or (H.dosar_configurare_web(argumente) or "")
					programe.append(sistem.legatura("/proc/%d/exe" % pid).replace(" (deleted)", ""))
				except (OSError, IOError, ValueError):
					continue
			module.append({"fel": "", "sufix": a["nume"], "pids": list(a["pids"]), "alt": True, "dosar": dosar,
				"citeste": citesteChei(sistem, programe)})
	except Exception as e:
		_jurnal("modulele pornite de alt program: %r" % (e,))
	rez = []
	for m in module:
		if m["citeste"] is False:
			continue
		cale, exista = tintaModul(sistem, m.pop("dosar"))
		t = [x for x in rez if x["cale"] == cale]
		if t:
			t[0]["module"].append(m)
		else:
			rez.append({"cale": cale, "exista": exista, "module": [m]})
	if not rez:
		cale, exista = tintaModul(sistem, "")
		rez.append({"cale": cale, "exista": exista, "module": []})
	return rez


def _semnFisier(c):
	h = hashlib.sha256()
	with open(c, "rb") as f:
		for b in iter(lambda: f.read(1024 * 1024), b""):
			h.update(b)
	return h.hexdigest()


def _copiaza(sursa, tinta):
	"""The full copy of `sursa`, in one piece (hidden file next to `tinta`, also ending in .key, then os.replace)."""
	dosar, nume = os.path.split(tinta)
	nou = os.path.join(dosar, "." + nume)
	shutil.copyfile(sursa, nou)
	os.replace(nou, tinta)


def _scrie(sistem, cale, octeti, semn_vechi=""):
	"""File `cale` (on receiver) with new bytes, in one piece. Before: the copy from before the first fetch (only when it doesn't
	exist) or, when the file is not exactly what the previous fetch wrote (`semn_vechi`), its current copy. -> True when
	something changed. Raise EroareChei("write")."""
	c = sistem.cale(cale)
	dosar, nume = os.path.split(c)
	try:
		exista = os.path.isfile(c)
		semn = _semnFisier(c) if exista else ""
		if semn == hashlib.sha256(octeti).hexdigest():
			return False
		os.makedirs(dosar, exist_ok=True)
		mod = (os.stat(c).st_mode & 0o7777) if exista else 0o644
		if exista:
			inceput = os.path.join(dosar, numeCopie(nume))
			if not os.path.lexists(inceput):
				_copiaza(c, inceput)
			elif semn != semn_vechi:
				_copiaza(c, os.path.join(dosar, numeCopie(nume, "inainte")))
		nou = os.path.join(dosar, "." + numeCopie(nume, "nou"))
		with open(nou, "wb") as f:
			f.write(octeti)
			f.flush()
			os.fsync(f.fileno())
		os.chmod(nou, mod)
		os.replace(nou, c)
		return True
	except (OSError, IOError) as e:
		_jurnal("scrierea in %s: %s" % (cale, e))
		raise EroareChei("scriere", cale)


def aduce(adr, sistem=None, H=None, citire=None, semn_vechi=""):
	"""Thread work: download, verify, find where, write. -> {ok, keys, files, changed, reboots, other, reason, path}.
	`citire(adresa)` = download (tests provide a fake one)."""
	H = H or _h()
	sistem = sistem or H.SistemAcces()
	try:
		octeti = (citire or descarca)(adr)
		n = numarChei(octeti)
		lista = tinte(sistem, H)
		schimbate = []
		for t in lista:
			if _scrie(sistem, t["cale"], octeti, semn_vechi):
				schimbate.append(t["cale"])
	except EroareChei as e:
		return {"ok": False, "motiv": e.motiv, "cale": e.cale}
	reporniri, alte = [], []
	for t in lista:
		if t["cale"] not in schimbate:
			continue
		for m in t["module"]:
			if not m["pids"] or m["citeste"] is not True:
				continue
			if m["alt"]:
				alte.append(m["sufix"])
			elif (m["fel"], m["sufix"]) not in reporniri:
				reporniri.append((m["fel"], m["sufix"]))
	return {"ok": True, "chei": n, "fisiere": [t["cale"] for t in lista], "schimbate": schimbate, "reporniri": reporniri,
		"alte": alte, "semn": hashlib.sha256(octeti).hexdigest()}


# ---------------------------------------------------------------- on receiver: the work

def inLucru():
	return _stare["lucrare"] is not None


def asculta(f):
	if f not in _ascultatori:
		_ascultatori.append(f)


def lasa(f):
	if f in _ascultatori:
		_ascultatori.remove(f)


def _anunta(text, ok, gata):
	_stare["text"], _stare["ok"], _stare["mesaj_cand"] = text, ok, int(time.time())
	if gata:
		_stare["lucrare"] = None
		_jurnal("gata (%s): %s" % ("bun" if ok else "nu", text))
	for f in list(_ascultatori):
		try:
			f(text, ok, gata)
		except Exception as e:
			_jurnal("ascultator: %r" % (e,))


def stareWeb():
	"""For web page: {in_lucru, ok, message, address, adresa_fabrica, last, files, texts}."""
	s = incarca()
	return {"in_lucru": inLucru(), "ok": bool(s["ok"]), "mesaj": s["text"], "adresa": adresa(),
		"adresa_fabrica": ADRESA_FABRICA, "ultima": textUltima() + ((" " + _("În: %s") % ", ".join(s["fisiere"])) if
			s["cand"] and s["fisiere"] else ""), "cand": s["cand"], "fisiere": list(s["fisiere"]),
		"texte": texteWeb()}


def _textGata(r):
	if r["schimbate"]:
		t = _("Cheile publice sunt aduse: %s.") % textChei(r["chei"])
	else:
		t = _("Cheile publice sunt deja la zi (%s).") % textChei(r["chei"])
	for nume in r["alte"]:
		t += " " + _("%s, pornit de alt program, citește cheile noi după ce îl repornești din programul acela.") % nume
	return t


def porneste(sistem=None, lucrare=None, operatie=None, citire=None, H=None):
	"""At user request (OK on row, Green, button from web): fetches keys on a thread, then restarts the modules that are running and
	whose file has changed. False when a fetch is already running. Progress goes to listeners and in stareWeb."""
	if inLucru():
		return False
	incarca(sistem)
	H = H or _h()
	if lucrare is None:
		from Components.HdsImportSurse import Lucrare as lucrare
	operatie = operatie or H.Operatie
	adr, semn_vechi = adresa(sistem), _stare["semn"]
	_stare["lucrare"] = True
	_anunta(_("Se aduc cheile publice..."), False, False)

	def reporneste(r, ramase, text):
		if not ramase:
			_anunta(text, True, True)
			return
		fel, sufix = ramase[0]
		if H.in_curs() is not None:
			_anunta(text + " " + _("Repornește %s, ca să citească cheile noi.") % sufix, True, True)
			return

		def dupa(rez):
			if rez.get("ok"):
				t = text + " " + _("%s a fost repornit, ca să citească cheile noi.") % sufix
			else:
				t = text + " " + _("Repornește %s, ca să citească cheile noi.") % sufix
			reporneste(r, ramase[1:], t)
		try:
			_anunta(text + " " + _("Se repornește %s...") % sufix, False, False)
			o = operatie("reporneste", fel=fel, sufix=sufix, la_final=dupa)
			_stare["operatie"] = o
			o.porneste()
		except Exception as e:
			_jurnal("repornirea lui %s: %r" % (sufix, e))
			reporneste(r, ramase[1:], text + " " + _("Repornește %s, ca să citească cheile noi.") % sufix)

	def gata(r, eroare):
		if eroare or not r:
			_anunta(textMotiv("nu_raspunde") if not eroare else _("Cheile publice nu s-au putut aduce: %s.") % eroare,
				False, True)
			return
		if not r.get("ok"):
			_anunta(textMotiv(r.get("motiv"), r.get("cale") or ""), False, True)
			return
		_stare["cand"], _stare["chei"], _stare["fisiere"] = int(time.time()), r["chei"], list(r["fisiere"])
		_stare["semn"] = r.get("semn") or ""
		_salveaza(sistem)
		reporneste(r, list(r["reporniri"]), _textGata(r))

	obiect = lucrare(lambda: aduce(adr, sistem, H, citire, semn_vechi), gata)
	if _stare["lucrare"] is True:
		_stare["lucrare"] = obiect   # kept alive until the end (the work eTimer)
	return True
