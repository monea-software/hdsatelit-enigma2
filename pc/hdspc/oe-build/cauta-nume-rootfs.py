#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Numele altor imagini, interfete web, pluginuri sau skinuri in rootfs-ul unei imagini: oprire la orice loc ramas in
afara exceptiilor. Se ruleaza la fiecare imagine noua, dupa constructie (pe rootfs.tar.bz2 din dosarul imaginii).

    python3 cauta-nume-rootfs.py <rootfs.tar.bz2> [--exceptii FISIER] [--vfc FISIER] [--raport FISIER]

Arhiva se citeste o singura data, in ordine (tarfile "r|*"): nu se desface pe disc si nu se tine toata in memorie.
Expresiile sunt cele ale probei depozitelor (unelte/stb/verifica_fara_concurenti.py, LUNGI si SCURTE, date la --vfc):
  - numele lungi (LUNGI, fara deosebire de litere) in caile fisierelor, in tintele legaturilor si in continutul
    tuturor fisierelor; fisierele .gz se cauta despachetate; in fisierele binare numai potrivirile de cel putin
    MIN_BINAR caractere (cele de 3-4 litere apar intamplator in octeti: date comprimate, modele, tabele);
  - prescurtarile (SCURTE, forma exacta) numai in fisierele text, si nu in listele de canale (e_lista_canale).
Fiecare loc are pachetul din care vine (var/lib/opkg/info/<pachet>.list; fisierele din var/lib/opkg/info/ sunt ale
pachetului din numele lor).

Exceptiile (implicit ../teste/rootfs_nume_exceptii.txt, langa exceptiile probei depozitelor; numele sunt acolo in
clar, deci fisierul nu e in strat si nu iese cu imaginea sau cu oferta de sursa): un rand pe exceptie, cu TAB intre
campuri:
    cale<TAB>nume<TAB>fel<TAB>motiv
  cale   calea in rootfs, fara "./"; poate fi un tipar fnmatch (*, ?, [...]), de pilda pentru versiunea din numele
         unei biblioteci;
  nume   textul gasit, comparat fara deosebire de litere si fara spatii, "_" si "-";
  fel    legal: o notita de licenta, de copyright sau de autor pe care legea cere sa ramana (motivul spune care);
         tehnic: alt inteles al aceluiasi sir (un termen tehnic, un cuvant din alta limba, un identificator);
  motiv  de ce ramane.
Iese cu 0 daca nu ramane nimic in afara exceptiilor, cu 1 daca ramane ceva (fiecare loc pe un rand, cu pachetul si un
context scurt), cu 2 la o eroare (arhiva, unealta de verificare, exceptiile). Exceptiile care nu se mai potrivesc se
arata ("atentie"), fara oprire: se scot cand pachetul lor nu le mai cere.
"""
import argparse
import collections
import fnmatch
import gzip
import importlib.util
import io
import os
import re
import sys
import tarfile

sys.dont_write_bytecode = True

AICI = os.path.dirname(os.path.abspath(__file__))
UNELTE = os.path.normpath(os.path.join(AICI, "..", "..", ".."))
VFC_IMPLICIT = os.path.join(UNELTE, "unelte", "stb", "verifica_fara_concurenti.py")
EXCEPTII_IMPLICIT = os.path.normpath(os.path.join(AICI, "..", "teste", "rootfs_nume_exceptii.txt"))
MIN_BINAR = 5
FELURI = ("legal", "tehnic")
MOTIV_LEGAL = re.compile(r"(?i)licen|copyright|autor|atribuir")
INFO = "var/lib/opkg/info/"


def incarca_vfc(cale):
	spec = importlib.util.spec_from_file_location("verifica_fara_concurenti_rootfs", cale)
	if spec is None or spec.loader is None:
		raise OSError("nu pot incarca %s" % cale)
	mod = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(mod)
	for n in ("LUNGI", "SCURTE", "e_lista_canale"):
		if not hasattr(mod, n):
			raise OSError("%s nu are %s" % (cale, n))
	return mod


def norm(nume):
	return re.sub(r"[\s_-]", "", nume.lower())


def citeste_exceptii(text):
	"""[(randul, tiparul caii, numele normalizat, fel, motiv)]; ValueError la un rand gresit."""
	rez = []
	for nr, rand in enumerate(text.splitlines(), 1):
		if not rand.strip() or rand.lstrip().startswith("#"):
			continue
		parti = [p.strip() for p in rand.split("\t")]
		if len(parti) != 4 or not all(parti):
			raise ValueError("exceptia de la randul %d nu are forma cale<TAB>nume<TAB>fel<TAB>motiv" % nr)
		cale, nume, fel, motiv = parti
		if fel not in FELURI:
			raise ValueError("exceptia de la randul %d: felul trebuie sa fie %s, nu %r" % (nr, " sau ".join(FELURI), fel))
		if fel == "legal" and not MOTIV_LEGAL.search(motiv):
			raise ValueError("exceptia legala de la randul %d nu spune ce notita de licenta, copyright sau autor "
				"pastreaza" % nr)
		rez.append((nr, cale, norm(nume), fel, motiv))
	return rez


def exceptia(exceptii, cale, nume):
	n = norm(nume)
	for e in exceptii:
		if e[2] == n and fnmatch.fnmatchcase(cale, e[1]):
			return e
	return None


def _context(s, a, z):
	return re.sub(r"[^\x20-\x7e]", ".", s[max(0, a - 40):min(len(s), z + 40)])


def cauta(arhiva, vfc):
	"""Citeste arhiva o data. -> (locuri [(cale, nume, detaliu)], pachetul(cale), intrari, fisiere)."""
	locuri = []
	liste = {}
	intrari = fisiere = 0
	with tarfile.open(arhiva, "r|*") as t:
		for m in t:
			intrari += 1
			cale = m.name[2:] if m.name.startswith("./") else m.name
			cale = cale.rstrip("/")
			if not cale or cale == ".":
				continue
			for mm in vfc.LUNGI.finditer(cale):
				locuri.append((cale, mm.group(0), "in numele fisierului"))
			if m.issym() or m.islnk():
				for mm in vfc.LUNGI.finditer(m.linkname):
					locuri.append((cale, mm.group(0), "in tinta legaturii: " + m.linkname))
				continue
			if not m.isfile():
				continue
			fisiere += 1
			b = t.extractfile(m).read()
			if cale.startswith(INFO) and cale.endswith(".list"):
				liste[cale[len(INFO):-len(".list")]] = b.decode("utf-8", "replace")
			if cale.endswith(".gz"):
				try:
					b = gzip.decompress(b)
				except (OSError, EOFError, ValueError):
					pass
			text = b"\0" not in b[:8192]
			s = b.decode("latin-1")
			for mm in vfc.LUNGI.finditer(s):
				if text or len(mm.group(0)) >= MIN_BINAR:
					locuri.append((cale, mm.group(0), "..." + _context(s, mm.start(), mm.end()) + "..."))
			if text and not vfc.e_lista_canale(cale):
				for mm in vfc.SCURTE.finditer(s):
					locuri.append((cale, mm.group(0), "..." + _context(s, mm.start(), mm.end()) + "..."))
	pachet = {}
	for pk, lista in liste.items():
		for r in lista.splitlines():
			c = r.split("\t", 1)[0].strip().lstrip("/")
			if c:
				pachet[c] = pk

	def pachetul(cale):
		if cale in pachet:
			return pachet[cale]
		if cale.startswith(INFO) and "." in cale[len(INFO):]:
			return cale[len(INFO):].rsplit(".", 1)[0]
		return "?"
	return locuri, pachetul, intrari, fisiere


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
	ap.add_argument("rootfs", help="rootfs.tar.bz2 (sau alta arhiva tar) a imaginii")
	ap.add_argument("--exceptii", default=EXCEPTII_IMPLICIT)
	ap.add_argument("--vfc", default=VFC_IMPLICIT, help="unelte/stb/verifica_fara_concurenti.py")
	ap.add_argument("--raport", help="scrie si aici tot ce se afiseaza")
	a = ap.parse_args(argv)
	randuri = []

	def p(s=""):
		print(s)
		randuri.append(s)

	try:
		vfc = incarca_vfc(a.vfc)
		with io.open(a.exceptii, encoding="utf-8") as f:
			exceptii = citeste_exceptii(f.read())
		locuri, pachetul, intrari, fisiere = cauta(a.rootfs, vfc)
	except (OSError, ValueError, tarfile.TarError, EOFError) as e:
		print("EROARE: %s" % e, file=sys.stderr)
		return 2
	ramase = collections.OrderedDict()
	folosite = collections.Counter()
	for cale, nume, detaliu in locuri:
		e = exceptia(exceptii, cale, nume)
		if e:
			folosite[e[0]] += 1
			continue
		ramase.setdefault((pachetul(cale), cale), []).append((nume, detaliu))
	p("rootfs: %s (%d intrari, %d fisiere); exceptii: %s (%d)" % (a.rootfs, intrari, fisiere, a.exceptii, len(exceptii)))
	for (pk, cale), v in ramase.items():
		p("LOC [%s] %s: %s" % (pk, cale, ", ".join(sorted(set(n for n, _d in v)))))
		for n, d in v[:3]:
			p("      %s: %s" % (n, d[:200]))
	for nr, cale, _n, fel, _m in exceptii:
		if not folosite[nr]:
			p("atentie: exceptia de la randul %d (%s, %s) nu se mai potriveste" % (nr, cale, fel))
	pe_fel = collections.Counter()
	for nr, _c, _n, fel, _m in exceptii:
		pe_fel[fel] += folosite[nr]
	p("locuri gasite: %d; lasate prin exceptii: %d (legal %d, tehnic %d); ramase: %d in %d fisiere" % (
		len(locuri), sum(folosite.values()), pe_fel["legal"], pe_fel["tehnic"],
		sum(len(v) for v in ramase.values()), len(ramase)))
	p("REZULTAT: %s" % ("OPRIT: nume straine in rootfs (vezi LOC)" if ramase else "fara nume straine in afara exceptiilor"))
	if a.raport:
		with io.open(a.raport, "w", encoding="utf-8", newline="\n") as f:
			f.write("\n".join(randuri) + "\n")
	return 1 if ramase else 0


if __name__ == "__main__":
	sys.exit(main())
