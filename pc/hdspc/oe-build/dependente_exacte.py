# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""dependente_exacte.py (Windows, py -3.12; agentul SAP, 14.11.2026): dependintele EXACTE `X (= V)` dintr-un feed opkg care
nu se mai pot implini, pentru ca feedul are pachetul X, dar in alta versiune decat V.

De ce: pe 14.11.2026 C74 a republicat enigma2-hdsatelit (0.7.4+git0+c56b96f3f5) pe toate cele 4 baze, iar
enigma2-plugin-systemplugins-serviceapp r7 din acelasi feed cerea inca `enigma2-hdsatelit (= 0.7.4+git0+a880dd4828-r0)`:
„nothing provides ...”, ServiceApp nu se mai instala la nimeni (asistenta 945555, AS13). Garda o foloseste
unelte/stb/publica_feed.py (pregateste): nicio publicare cu o astfel de dependinta.

Cum se socoteste „feedul vazut de un receptor”: opkg citeste dosarele all, arhitectura procesorului
(cortexa15hf-neon-vfpv4 sau mips32el) si dosarul masinii. Pentru un pachet din dosarul unei masini, X se cauta in dosarul
acelei masini si in dosarele comune (all si arhitecturile procesorului); pentru un pachet dintr-un dosar comun, X se cauta
in toate dosarele, iar dependinta e rupta numai daca exista dosare de masina cu X si niciunul nu are versiunea V.
Dependinta e RUPTA cand toate alternativele ei (`a | b`) sunt exacte si niciuna nu se gaseste, dar X exista in feed.
Cand X nu e deloc in feed (de pilda baza 0.7.4 inainte de C74: enigma2-hdsatelit venea numai din imagine), dependinta
nu se poate judeca de aici: se scrie ca „nejudecata” (fara --stricte nu opreste nimic).

Folosire:
    py -3.12 dependente_exacte.py dosar <dosarul feedului (cu stare.json si <arh>/Packages)> [--stricte]
    py -3.12 dependente_exacte.py https <adresa bazei, de pilda https://stb.hdsatelit.com/feed/public/0.7.4> [--stricte]
    py -3.12 dependente_exacte.py https-arh <adresa radacinii> <arh> [<arh> ...]   (feedul extern: fara stare.json)
Cod 0 = nicio dependinta exacta rupta; 1 = rupte (tiparite); 2 = feedul nu se citeste."""
import gzip
import json
import os
import re
import sys
import time
import urllib.request

AICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AICI)
import feed_actualizare as F  # noqa: E402

# dosarele comune ale unui feed (nu sunt ale unei masini)
COMUNE = frozenset(("all", "noarch", "any", "cortexa15hf-neon-vfpv4", "cortexa7hf-neon-vfpv4", "cortexa9hf-neon",
	"armv7ahf-neon", "armv7vehf-neon", "aarch64", "mips32el", "mips32el-nf", "mipsel"))
UA_WGET = "Wget/1.25.0"


def strofe_din_text(text):
	"""[{camp: valoare}] dintr-un text Packages"""
	rez = []
	for paragraf in re.split(r"\n\s*\n", text or ""):
		if paragraf.strip():
			rez.append(F.citeste_strofa(paragraf)[0])
	return rez


def rupte(indexuri):
	"""indexuri = {dosar: [strofe Packages]}. Intoarce (rupte, nejudecate): liste de dict-uri cu dosar, pachet, versiune,
	dependinta (textul alternativei), ceruta (nume, versiune) si gasite (versiunile lui X vazute)."""
	# versiunile fiecarui nume in fiecare dosar
	ver = {}
	for d, strofe in indexuri.items():
		for s in strofe:
			n = s.get("Package", "")
			if n:
				ver.setdefault(d, {}).setdefault(n, set()).add(s.get("Version", ""))
	comune = [d for d in indexuri if d in COMUNE]
	masini = [d for d in indexuri if d not in COMUNE]

	def vazute(d, nume):
		"""[(dosar, set de versiuni)] in care un pachet din dosarul d gaseste numele"""
		locuri = comune + ([d] if d not in COMUNE else masini)
		return [(x, ver.get(x, {}).get(nume, set())) for x in locuri if ver.get(x, {}).get(nume)]

	r, nj = [], []
	for d, strofe in sorted(indexuri.items()):
		for s in strofe:
			for grup in F.dependinte(s.get("Depends", "")) + F.dependinte(s.get("Pre-Depends", "")):
				if not grup or any(op != "=" for _n, op, _v in grup):
					continue
				implinita, judecabila, gasite = False, False, {}
				for nume, _op, v in grup:
					loc = vazute(d, nume)
					if not loc:
						continue
					judecabila = True
					gasite[nume] = sorted(set().union(*[vv for _x, vv in loc]))
					if d in COMUNE:
						# un pachet comun: bun daca fiecare dosar de masina cu X are V (sau un dosar comun are V)
						if any(v in vv for x, vv in loc if x in COMUNE):
							implinita = True
						else:
							m = [vv for x, vv in loc if x not in COMUNE]
							if m and all(v in vv for vv in m):
								implinita = True
					elif any(v in vv for _x, vv in loc):
						implinita = True
				if implinita:
					continue
				intrare = {"dosar": d, "pachet": s.get("Package", ""), "versiune": s.get("Version", ""),
					"dependinta": " | ".join("%s (= %s)" % (n, v) for n, _o, v in grup),
					"ceruta": [(n, v) for n, _o, v in grup], "gasite": gasite}
				(r if judecabila else nj).append(intrare)
	return r, nj


def indexuri_din_dosar(dosar):
	"""{arh: [strofe]} dintr-un dosar de feed local (arhitecturile din stare.json, altfel toate subdosarele cu Packages)"""
	arh = None
	cale = os.path.join(dosar, F.NUME_STARE)
	if os.path.isfile(cale):
		with open(cale, encoding="utf-8") as f:
			arh = list(json.load(f).get("arhitecturi") or [])
	if arh is None:
		arh = sorted(x for x in os.listdir(dosar) if os.path.isfile(os.path.join(dosar, x, "Packages")))
	rez = {}
	for a in arh:
		pk = os.path.join(dosar, a, "Packages")
		if os.path.isfile(pk):
			with open(pk, encoding="utf-8") as f:
				rez[a] = strofe_din_text(f.read())
	return rez


def _cere(adresa, incercari=3):
	ultima = None
	for i in range(incercari):
		try:
			cerere = urllib.request.Request(adresa, headers={"User-Agent": UA_WGET, "Cache-Control": "no-cache"})
			with urllib.request.urlopen(cerere, timeout=60) as r:
				return r.read()
		except Exception as e:  # noqa: BLE001
			ultima = e
			time.sleep(2 * (i + 1))
	raise OSError("%s: %s" % (adresa, ultima))


def indexuri_din_https(radacina, arhitecturi=None):
	"""{arh: [strofe]} prin https (ca wget-ul lui opkg); fara arhitecturi: cele din stare.json"""
	radacina = radacina.rstrip("/")
	if not arhitecturi:
		arhitecturi = list(json.loads(_cere(radacina + "/stare.json")).get("arhitecturi") or [])
	rez = {}
	for a in arhitecturi:
		date = gzip.decompress(_cere("%s/%s/Packages.gz" % (radacina, a)))
		rez[a] = strofe_din_text(date.decode("utf-8", "replace"))
		time.sleep(0.2)
	return rez


def scrie(r, nj, unde=""):
	for x in r:
		print("RUPTA %s%s: %s %s cere %s; feedul are %s" % (unde, x["dosar"], x["pachet"], x["versiune"], x["dependinta"],
			"; ".join("%s %s" % (n, ", ".join(v)) for n, v in sorted(x["gasite"].items()))))
	for x in nj:
		print("nejudecata %s%s: %s %s cere %s (numele nu e in feed: vine din imagine)" % (unde, x["dosar"], x["pachet"],
			x["versiune"], x["dependinta"]))


def main(argv):
	stricte = "--stricte" in argv
	argv = [a for a in argv if a != "--stricte"]
	try:
		if len(argv) == 2 and argv[0] == "dosar":
			ix = indexuri_din_dosar(argv[1])
		elif len(argv) == 2 and argv[0] == "https":
			ix = indexuri_din_https(argv[1])
		elif len(argv) >= 3 and argv[0] == "https-arh":
			ix = indexuri_din_https(argv[1], argv[2:])
		else:
			print(__doc__)
			return 2
	except (OSError, ValueError) as e:
		print("feedul nu se citeste: %s" % e)
		return 2
	r, nj = rupte(ix)
	scrie(r, nj)
	print("%d dosare, %d pachete; dependinte exacte rupte: %d; nejudecate: %d" % (len(ix), sum(len(v) for v in ix.values()),
		len(r), len(nj)))
	return 1 if r or (stricte and nj) else 0


if __name__ == "__main__":
	sys.stdout.reconfigure(encoding="utf-8", errors="replace")
	sys.exit(main(sys.argv[1:]))
