#!/usr/bin/env python3
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Poarta sursei: fiecare cale de stare are loc in copie sau o exceptie motivata.

Ruleaza pe calculatorul construirii, numai citeste surse, fara acces la receptor.
Folosire: python3 verifica-copie-setari.py [arborele-imaginii]
"""
import ast
import importlib.util
import json
import os
import re
import sys
import tokenize
from pathlib import Path

sys.dont_write_bytecode = True
IMAGINE = os.environ.get("HDS_IMAGINE", str(Path(__file__).resolve().parent.parent))
FELURI_PROBA = ["softcam", "cardserver"]
EXCEPTII = json.loads(Path(__file__).with_name("copie-setari-exceptii.json").read_text(encoding="utf-8"))

def incarca_copia(radacina):
    spec = importlib.util.spec_from_file_location("HdsCopieSetariPoarta", Path(radacina) / "lib/python/Components/HdsCopieSetari.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul

C = incarca_copia(IMAGINE)

def acoperire(cale):
	"""Ce fisier al copiei acopera calea (si o pune la loc pe acelasi receptor), sau None."""
	if cale in ("/etc/enigma2", "/etc/enigma2/"):
		return "setari.tar.gz (tot dosarul)"
	if cale.startswith("/etc/enigma2/"):
		rel = cale[len("/etc/enigma2/"):].rstrip("/")
		if rel == "settings":
			return "setari.tar.gz: settings-fara-token, unit la punere"
		# o cale facuta la rulare (%d, %s, {}): cu o valoare de proba
		rel = re.sub(r"\{[^}]*\}", "x", re.sub(r"%[-0-9.]*[dius]", "0", rel))
		if "%" in rel or "{" in rel or C._exclus_setari(rel) or rel.split("/")[-1] in C.FISIERE_NEPUSE:
			return None
		propriu = rel in C.FISIERE_PROPRII or getattr(C, "semn_alegere_modul", lambda _r: False)(rel)
		return "setari.tar.gz" + (" (numai pe acest receptor)" if propriu else "")
	if cale[1:] in C.FISIERE_RETEA:
		return "retea.tar.gz"
	if cale == "/etc/machine-id":
		return "machine-id"
	if cale in ("/home/root/.ssh", "/home/root/.ssh/authorized_keys"):
		return "authorized_keys"
	if cale.rstrip("/") == "/etc/dropbear" or cale[1:] in C.CHEI_GAZDA:
		return "chei-gazda-dropbear.tar.gz (numai pe acest receptor)"
	# certificatele CI+ ale aparatului (CIP1, 0.8.0): arhiva lor, numai pe acelasi receptor; ci_auth_slot_N.bin (refacut de
	# modul) ramane in EXCEPTII
	if cale[1:] in getattr(C, "FISIERE_CIPLUS", ()) or (hasattr(C, "DOSAR_CIPLUS") and cale.rstrip("/") == "/" + C.DOSAR_CIPLUS):
		return "ciplus.tar.gz (numai pe acest receptor)"
	# guide sources made on the receiver and the cron table (LOT2212H)
	if cale[1:] == getattr(C, "FIS_CRON", None) or (hasattr(C, "TIPAR_GHID") and C.TIPAR_GHID.match(cale[1:])):
		return "ghid-cron.tar.gz"
	if cale.rstrip("/") == "/etc/tuxbox":
		return "setari.tar.gz (etc/tuxbox/*.xml) si acces-conditionat.tar.gz (etc/tuxbox/config)"
	if cale[1:] in (C.FIS_REGULA_SSH, C.FIS_SURSE, C.FIS_POARTA):
		return "sistem.json"
	# cheile modulelor din dosarele comune (/usr/keys, /var/keys): arhiva lor, numai pe acelasi receptor
	if any(cale.rstrip("/") == "/" + d or cale.startswith("/" + d + "/") for d in getattr(C, "DOSARE_CHEI_MODULE", ())):
		return "chei-module.tar.gz (numai pe acest receptor)"
	# felurile modulelor se afla pe receptor dupa forma (C.feluri_acces); aici, felurile folosite la verificare ca date de proba
	aleasa = C.TIPAR_LEGATURA_ALEASA.match(cale[1:])
	if cale.startswith("/etc/tuxbox/config") or cale[1:] in getattr(C, "FISIERE_CONFIG_ACCES", ()) or (aleasa and aleasa.group(1) in FELURI_PROBA) \
			or (C.TIPAR_SCRIPT_ACCES.match(cale[1:]) and C._e_fisier_de_acces(cale[1:], FELURI_PROBA)):
		return "acces-conditionat.tar.gz"
	return None

def exceptie(cale):
	if cale in EXCEPTII:
		return EXCEPTII[cale]
	for k, motiv in EXCEPTII.items():
		if k.endswith("/") and cale.startswith(k) and k not in ("/etc/", "/home/root/"):
			return motiv
	baza = re.split(r"[%{]", cale, 1)[0].rstrip("/")
	if baza != cale and (baza in EXCEPTII or baza + "/" in EXCEPTII):
		return EXCEPTII.get(baza) or EXCEPTII.get(baza + "/")
	return None

TIPAR_CALE = re.compile(r"(?<![A-Za-z0-9_.$])(/etc(?:/[A-Za-z0-9_.%-]*)*/?|/home/root(?:/[A-Za-z0-9_.%-]*)*/?"
	r"|/var/lib(?:/[A-Za-z0-9_.%-]*)*/?|/var/keys(?:/[A-Za-z0-9_.%-]*)*/?|/usr/keys(?:/[A-Za-z0-9_.%-]*)*/?)")

RADACINI = ("/etc", "/home/root", "/var/lib", "/var/keys", "/usr/keys")

def _valoare_sir(s):
	"""Valoarea unui sir Python simplu din cod (fara f-string), sau None."""
	try:
		v = ast.literal_eval(s)
	except (ValueError, SyntaxError, MemoryError):
		return None
	return v if isinstance(v, str) else None

def _siruri_py(cale):
	with open(cale, "rb") as f:
		try:
			return [t.string for t in tokenize.tokenize(f.readline) if t.type == tokenize.STRING]
		except (tokenize.TokenError, SyntaxError, IndentationError):
			return []

def _text(cale):
	with open(cale, "r", encoding="utf-8", errors="replace") as f:
		return f.read()

def _siruri_c(cale):
	text = re.sub(r"/\*.*?\*/", "", _text(cale), flags=re.S)
	text = re.sub(r"//[^\n]*", "", text)
	return re.findall(r'"((?:[^"\\\n]|\\.)*)"', text)

def _randuri_sh(cale):
	return [r for r in _text(cale).splitlines() if not r.lstrip().startswith("#")]

def cai_din_cod():
	"""{cale: set(fisierele care o folosesc)} din sirurile codului (fara comentarii), din SCOPE_CONFIG si ${sysconfdir}."""
	cai = {}

	def adauga(c, fisier):
		c = c.rstrip(".")          # sfarsitul unei fraze din documentatie
		if any(c == r or c.startswith(r + "/") for r in RADACINI):
			cai.setdefault(c, set()).add(os.path.relpath(fisier, IMAGINE).replace("\\", "/"))

	fisiere = [os.path.join(IMAGINE, "mytest.py")]
	for dosar, dosare, nume in os.walk(os.path.join(IMAGINE, "lib")):
		dosare[:] = [d for d in dosare if d != "__pycache__"]
		fisiere += [os.path.join(dosar, n) for n in nume if n.endswith((".py", ".cpp", ".c", ".h"))]
	tools = os.path.join(IMAGINE, "tools")
	fisiere += [os.path.join(tools, n) for n in os.listdir(tools) if n.endswith((".in", ".sh"))]
	for f in fisiere:
		if f.endswith(".py"):
			siruri = _siruri_py(f)
			text = _text(f)
			for n in re.findall(r"resolveFilename\(\s*SCOPE_CONFIG\s*,\s*[\"']([^\"']+)", text):
				adauga("/etc/enigma2/" + n, f)
		elif f.endswith((".cpp", ".c", ".h")):
			siruri = _siruri_c(f)
			text = "\n".join(siruri)
		else:
			siruri = _randuri_sh(f)
			text = "\n".join(siruri)
		for s in siruri:
			for c in TIPAR_CALE.findall(s):
				adauga(c, f)
			# un sir intreg care e o cale terminata in punct = un prefix completat la rulare (SEMN_NICIUNUL + fel): se
			# verifica cu felurile modulelor, fiindca acolo regula numelor de module poate scoate calea din copie
			v = _valoare_sir(s) if f.endswith(".py") else None
			if v and v.endswith(".") and not v.endswith("..") and TIPAR_CALE.fullmatch(v):
				for fel in FELURI_PROBA:
					adauga(v + fel, f)
		for c in re.findall(r"\$\{sysconfdir\}(/[A-Za-z0-9_./-]*)", text):
			adauga("/etc" + c, f)
	return cai

def verifica(radacina=None):
    global IMAGINE, C
    if radacina is not None:
        IMAGINE = os.path.abspath(radacina)
        C = incarca_copia(IMAGINE)
    if any(not isinstance(motiv, str) or len(motiv) <= 10 for motiv in EXCEPTII.values()):
        raise ValueError("exceptie fara motiv")
    cai = cai_din_cod()
    return {c: sorted(f) for c, f in sorted(cai.items()) if acoperire(c) is None and exceptie(c) is None}

if __name__ == "__main__":
    lipsa = verifica(sys.argv[1] if len(sys.argv) > 1 else None)
    for cale, fisiere in lipsa.items():
        print("OPRIT: cale fara hotarare de copie: %s <- %s" % (cale, ", ".join(fisiere)))
    if not lipsa:
        print("BUN: inventarul copiei setarilor")
    raise SystemExit(1 if lipsa else 0)
