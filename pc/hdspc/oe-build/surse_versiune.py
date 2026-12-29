# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Arhiva sursei unei versiuni a imaginii HDSatelit, din ce a pastrat construirea (ruleaza in WSL, dupa bitbake).

Ce intra, in <iesire>/hdsatelit-<versiune>-sursa/:
  surse/<reteta>-<versiune>/   pentru fiecare reteta GPL, LGPL sau MPL din imagine: sursa originala, peticele, fisierul
                               series si reteta, asa cum le-a pus clasa hds-surse (archiver) in deploy/sources;
                               gcc-runtime si libgcc au sursa in gcc-source
  cod/hdsatelit-image-<versiune>.tar.xz   codul imaginii (enigma2) la comiterea construita (git archive, fara istorie)
  cod/meta-hdsatelit-<versiune>.tar.xz    stratul cu retetele noastre la comiterea construita (git archive); fisierele
                               retetelor declarate CLOSED raman pe dinafara, afara de --cu-inchise
  construire/                  local.conf, bblayers.conf si openatv.conf ale construirii, straturi.txt (adresa si
                               comiterea fiecarui strat OpenEmbedded); configurarea distributiei e in strat
  licente/                     license.manifest si lista licentelor din imagine (<imagine>.licente.json)
  extra/                       sursele date cu --extra (de exemplu arhiva originala FFmpeg 3.3.2)
  CITESTE.txt, SHA256SUMS, MARIME.txt

Probele care opresc (codul de iesire 2), afara de --doar-masoara:
  - o reteta GPL, LGPL sau MPL din imagine fara sursa in deploy/sources (in afara de codul nostru, luat din git);
  - un dosar de sursa fara nicio arhiva sau fisier de sursa;
  - o reteta inchisa (CLOSED, Proprietary, Commercial) ajunsa in surse/;
  - in partile noastre (cod/, construire/, retetele din surse/): un dosar .git, un model din fisierul --interzise
    (implicit surse-interzise.txt de langa acest script), cautat in toate fisierele, si in cele mari (pe bucati) si in
    sirurile din fisierele binare;
  - GPLv2 2(a) in codul imaginii: un fisier preluat din enigma2 (baza --baza-preluare) si schimbat de noi fara randul
    „Modificat de moneasoftware.com și hdsatelit.com”, sau lipsa listei fisierelor schimbate (FISIERE-MODIFICATE.txt)
    din radacina, ori un fisier schimbat care nu e in ea.

Rulare (in WSL):
  python3 surse_versiune.py --build ~/oe/build-enviroment/builds/hdslic/u57 --imagine hdsatelit-0.1.5-viper4kv20-20260928
      --sursa ~/oe/build-enviroment/meta-local-lic/SURSA-015.txt --iesire ~/hds/surse-versiuni [--doar-masoara]
      [--extra fisier ...] [--cu-inchise] [--interzise surse-interzise.txt] [--baza-preluare <comitere>]"""
import argparse
import fnmatch
import hashlib
import io
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import tarfile

DEPOZIT_UNELTE = "$HDS_RADACINA/hdsatelit-unelte"
DEPOZIT_IMAGINE = "$HDS_RADACINA/hdsatelit-image"
STRAT = "receptor/imagine-hdsatelit/oe-build/meta-local"
CLASE_CU_SURSA = ("copyleft", "copyleft-slab")
# retete a caror sursa e intr-un alt dosar al lui archiver
SURSA_IN_ALTA = {"gcc-runtime": "gcc-source", "libgcc": "gcc-source", "libgcc-initial": "gcc-source",
	"gcc-sanitizers": "gcc-source", "glibc-locale": "glibc", "glibc-mtrace": "glibc"}
# codul nostru: vine din git, nu din archiver (hds-surse.bbclass, COPYLEFT_PN_EXCLUDE)
DIN_GIT = ("enigma2-hdsatelit",)
AICI = os.path.dirname(os.path.abspath(__file__))
INTERZISE_IMPLICIT = os.path.join(AICI, "surse-interzise.txt")
# comiterea enigma2 de la care porneste codul imaginii (14.09.2011, LICENSE.original-2011); fisierele ei schimbate de noi
# poarta randul RAND_MODIFICAT si stau in LISTA_MODIFICATE, in radacina (GPLv2 2(a))
BAZA_PRELUARE = "75d5fba59f4e575eab24d1a6397a5904abed1101"
LISTA_MODIFICATE = "FISIERE-MODIFICATE.txt"
RAND_MODIFICAT = re.compile(r"Modificat de moneasoftware\.com (și|si) hdsatelit\.com")
# randul din antet cautat in primele atatea randuri ale fisierului
RANDURI_ANTET = 60
# fisiere fara loc pentru un rand de antet (textele licentelor si listele): numai in LISTA_MODIFICATE
FARA_RAND = ("LICENSE", "COPYING", "AUTHORS", ".gitignore", ".gitattributes")
# bucata citita odata dintr-un fisier al arhivei, si cat se pastreaza din bucata dinainte (un model taiat la granita)
BUCATA = 1024 * 1024
PESTE = 512
EXTENSII_SURSA = (".tar", ".tar.gz", ".tar.bz2", ".tar.xz", ".tar.zst", ".tar.lz", ".tgz", ".tbz2", ".txz", ".zip",
	".patch", ".diff", ".c", ".h", ".cpp", ".py", ".sh", ".cfg", ".conf", ".xml", ".ttf", ".txt")


def _jurnal(text):
	sys.stdout.write(text + "\n")
	sys.stdout.flush()


def citeste_sursa(cale):
	"""(sha unelte, sha imagine) din SURSA-xxx.txt scris de pregateste-meta-local-xxx.sh"""
	unelte = imagine = None
	with io.open(cale, "r", encoding="utf-8") as f:
		for rand in f:
			m = re.match(r"hdsatelit-unelte: ([0-9a-f]{40})", rand)
			if m:
				unelte = m.group(1)
			m = re.match(r"hdsatelit-image\b.*: ([0-9a-f]{40})\s*$", rand)
			if m:
				imagine = m.group(1)
	return unelte, imagine


def citeste_license_manifest(cale):
	rez = {}
	with io.open(cale, "r", encoding="utf-8") as f:
		text = f.read()
	for bloc in re.split(r"\n\s*\n", text):
		c = {}
		for rand in bloc.strip().split("\n"):
			if ":" in rand:
				k, v = rand.split(":", 1)
				c[k.strip()] = v.strip()
		if "RECIPE NAME" in c and "PACKAGE NAME" in c:
			rez.setdefault(c["RECIPE NAME"], c.get("LICENSE", ""))
	return rez


def reteta_din_dosar(dosar):
	"""numele retetei (PN) din arhiva retetei pusa de archiver (<PF>-recipe.tar.xz: fisierul .bb), sau None"""
	for nume in os.listdir(dosar):
		if not nume.endswith("-recipe.tar.xz"):
			continue
		try:
			with tarfile.open(os.path.join(dosar, nume), "r:xz") as t:
				for m in t.getnames():
					baza = os.path.basename(m)
					if baza.endswith(".bb"):
						return baza[:-3].split("_", 1)[0]
		except (tarfile.TarError, lzma.LZMAError, OSError):
			return None
	return None


def indexeaza_surse(dosar_surse, retete):
	"""{reteta: cale dosar} pentru dosarele din deploy/sources/<arhitectura>/"""
	rez = {}
	nerecunoscute = []
	for arh in sorted(os.listdir(dosar_surse)):
		cale_arh = os.path.join(dosar_surse, arh)
		if not os.path.isdir(cale_arh) or arh == "mirror":
			continue
		for d in sorted(os.listdir(cale_arh)):
			cale = os.path.join(cale_arh, d)
			if not os.path.isdir(cale):
				continue
			pn = reteta_din_dosar(cale)
			if pn is None:
				# fara arhiva retetei: cel mai lung nume de reteta care e inceputul dosarului, urmat de versiune
				potrivite = [r for r in retete if d.startswith(r + "-") and re.match(r"(\d+_)?[0-9a-zA-Z]", d[len(r) + 1:])]
				pn = max(potrivite, key=len) if potrivite else None
			if pn is None and d.startswith("gcc-source-"):
				pn = "gcc-source"
			if pn is None:
				nerecunoscute.append(cale)
				continue
			if pn.startswith("gcc-source"):
				pn = "gcc-source"
			rez[pn] = cale
	return rez, nerecunoscute


def are_sursa(dosar):
	fisiere = [f for f in os.listdir(dosar) if not f.endswith("-recipe.tar.xz") and f != "series"]
	return any(f.endswith(EXTENSII_SURSA) or "." not in f for f in fisiere) and bool(fisiere)


def copiaza_dosar(sursa, tinta):
	"""legaturi tari cand se poate (acelasi disc), altfel copie"""
	os.makedirs(tinta)
	for nume in sorted(os.listdir(sursa)):
		a = os.path.join(sursa, nume)
		b = os.path.join(tinta, nume)
		if os.path.isdir(a):
			copiaza_dosar(a, b)
			continue
		try:
			os.link(a, b)
		except OSError:
			shutil.copy2(a, b)


def git_archive(depozit, sha, cale, iesire, excluse=()):
	"""arhiva tar.xz a <cale> din <depozit> la <sha>, fara istorie; <excluse> = modele de cai scoase"""
	cmd = ["git", "-c", "core.autocrlf=false", "-c", "safe.directory=%s" % depozit, "-C", depozit, "archive",
		"--format=tar", sha]
	if cale:
		cmd += ["--", cale]
	date = subprocess.check_output(cmd)
	intrare = tarfile.open(fileobj=io.BytesIO(date), mode="r:")
	tampon = io.BytesIO()
	with tarfile.open(fileobj=tampon, mode="w:", format=tarfile.PAX_FORMAT) as tout:
		for m in intrare.getmembers():
			nume = m.name
			if cale:
				if not (nume == cale or nume.startswith(cale.rstrip("/") + "/")):
					continue
				nume = nume[len(cale.rstrip("/")) + 1:]
				if not nume:
					continue
			if any(fnmatch.fnmatch(nume, e) for e in excluse):
				continue
			m.name = nume
			m.uid = m.gid = 0
			m.uname = m.gname = "root"
			m.mtime = 0
			tout.addfile(m, intrare.extractfile(m) if m.isfile() else None)
	with lzma.open(iesire, "wb", preset=9) as f:
		f.write(tampon.getvalue())


def retete_inchise_din_strat(depozit, sha):
	"""dosarele retetelor din strat cu LICENSE = "CLOSED" (la <sha>)"""
	lista = subprocess.check_output(["git", "-c", "safe.directory=%s" % depozit, "-C", depozit, "ls-tree", "-r",
		"--name-only", sha, "--", STRAT]).decode("utf-8").split("\n")
	rez = []
	for cale in lista:
		if not cale.endswith(".bb"):
			continue
		text = subprocess.check_output(["git", "-c", "safe.directory=%s" % depozit, "-C", depozit, "show",
			"%s:%s" % (sha, cale)]).decode("utf-8", "replace")
		if re.search(r'^LICENSE\s*=\s*"(CLOSED|Proprietary)"', text, re.M):
			rez.append(os.path.dirname(cale)[len(STRAT) + 1:])
	return sorted(rez)


# fisierul cu setarile construirii facut de mediul OE-Alliance poarta numele distributiei cu care a fost pornit;
# in arhiva are un nume neutru, iar local.conf il cere cu numele nou
CONF_SETARI = ("openatv.conf", "setari-construire.conf")


def copiaza_configurarea(conf, tinta):
	"""local.conf, bblayers.conf si fisierul cu setarile construirii, cu numele neutru din CONF_SETARI"""
	vechi, nou = CONF_SETARI
	for f in ("local.conf", "bblayers.conf", vechi):
		c = os.path.join(conf, f)
		if not os.path.isfile(c):
			continue
		with io.open(c, "r", encoding="utf-8") as g:
			text = g.read()
		if f == "local.conf":
			text = text.replace("/" + vechi, "/" + nou)
		with io.open(os.path.join(tinta, nou if f == vechi else f), "w", encoding="utf-8", newline="\n") as g:
			g.write(text)


def excluse_inchise(inchise):
	"""modelele caii fisierelor retetelor inchise (dosarele relative la strat), scoase din arhiva stratului"""
	return ["%s/files/*" % d for d in inchise] + ["%s/files" % d for d in inchise]


def citeste_interzise(cale):
	"""modelele din fisier: un text cautat ca atare, re:<expresie> sau permis:<expresie> (scoasa din rand inainte de
	cautare, de exemplu numele din randul de antet)"""
	modele = []
	if not cale:
		return modele
	with io.open(cale, "r", encoding="utf-8") as f:
		for rand in f:
			rand = rand.strip()
			if rand and not rand.startswith("#"):
				modele.append(rand)
	return modele


def _potriveste(model, rand):
	"""un model e un text cautat ca atare, sau o expresie regulata daca incepe cu re:"""
	if model.startswith("re:"):
		return re.search(model[3:], rand) is not None
	return model in rand


def _gaseste_in_text(text, modele):
	permise = [re.compile(m[7:]) for m in modele if m.startswith("permis:")]
	cautate = [m for m in modele if not m.startswith("permis:")]
	rez = []
	for rand in text.split("\n"):
		curat = rand
		for p in permise:
			curat = p.sub(" ", curat)
		for m in cautate:
			if _potriveste(m, curat):
				rez.append((m, rand.strip()[:160]))
	return rez


def _gaseste_in_fisier(fisier, modele):
	"""[(model, rand)] intr-un fisier deschis (octeti), citit pe bucati; intr-un fisier binar se cauta in sirurile lui
	(octetii 0 si caracterele de control despart randurile)"""
	gasite = []
	vazute = set()
	rest = ""
	while True:
		bucata = fisier.read(BUCATA)
		if not bucata:
			break
		text = rest + bucata.decode("utf-8", "replace")
		text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "\n", text)
		for model, rand in _gaseste_in_text(text, modele):
			if (model, rand) not in vazute:
				vazute.add((model, rand))
				gasite.append((model, rand))
		rest = text[-PESTE:]
	return gasite


def verifica_arhiva(cale, modele):
	"""(.git gasite, [(model, fisier, rand)]) in arhiva tar <cale>: toate fisierele, si cele mari si cele binare"""
	gituri = []
	gasite = []
	with tarfile.open(cale, "r:*") as t:
		for m in t.getmembers():
			if "/.git/" in "/" + m.name + "/" or m.name.endswith("/.git") or m.name == ".git":
				gituri.append(m.name)
				continue
			if not m.isfile() or not modele:
				continue
			for model, rand in _gaseste_in_fisier(t.extractfile(m), modele):
				gasite.append((model, m.name, rand))
	return gituri, gasite


def _git(depozit, *argumente, **kw):
	return subprocess.check_output(["git", "-c", "safe.directory=%s" % depozit, "-C", depozit] + list(argumente), **kw)


def modificate_din_baza(depozit, baza, sha):
	"""caile fisierelor preluate din <baza> si schimbate pana la <sha> (M si R din git diff), in ordine"""
	iesire = _git(depozit, "diff", "--name-status", "-M", baza, sha).decode("utf-8",
		"replace")
	cai = []
	for rand in iesire.split("\n"):
		parti = rand.split("\t")
		if len(parti) >= 2 and parti[0] == "M":
			cai.append(parti[1])
		elif len(parti) >= 3 and parti[0].startswith("R") and parti[0] != "R100":
			cai.append(parti[2])
	return sorted(cai)


def _continut(depozit, sha, cai):
	"""{cale: octeti} pentru <cai> la <sha>, printr-un singur git cat-file --batch"""
	intrare = "".join("%s:%s\n" % (sha, c) for c in cai).encode("utf-8")
	iesire = _git(depozit, "cat-file", "--batch", input=intrare)
	rez = {}
	poz = 0
	for c in cai:
		cap_sfarsit = iesire.index(b"\n", poz)
		cap = iesire[poz:cap_sfarsit].split()
		poz = cap_sfarsit + 1
		if len(cap) == 2 and cap[1] == b"missing":
			rez[c] = None
			continue
		marime = int(cap[2])
		rez[c] = iesire[poz:poz + marime]
		poz += marime + 1
	return rez


def verifica_modificate(depozit, baza, sha):
	"""GPLv2 2(a): [probleme] pentru fisierele preluate din <baza> si schimbate pana la <sha>: fiecare fisier text poarta
	randul RAND_MODIFICAT in primele RANDURI_ANTET randuri, iar LISTA_MODIFICATE din radacina le numeste pe toate"""
	probleme = []
	cai = modificate_din_baza(depozit, baza, sha)
	continut = _continut(depozit, sha, cai + [LISTA_MODIFICATE])
	lista = continut.pop(LISTA_MODIFICATE)
	if lista is None:
		probleme.append("lipseste %s din radacina codului (lista celor %d fisiere preluate si schimbate)" % (
			LISTA_MODIFICATE, len(cai)))
		in_lista = set()
	else:
		in_lista = set(r.strip() for r in lista.decode("utf-8", "replace").split("\n") if r.strip())
	fara_rand = []
	nelistate = []
	for c in cai:
		octeti = continut.get(c) or b""
		if c not in in_lista and lista is not None:
			nelistate.append(c)
		if b"\0" in octeti[:8192] or os.path.basename(c).startswith(FARA_RAND):
			continue
		antet = "\n".join(octeti.decode("utf-8", "replace").split("\n")[:RANDURI_ANTET])
		if not RAND_MODIFICAT.search(antet):
			fara_rand.append(c)
	if fara_rand:
		probleme.append("%d fisiere preluate si schimbate fara randul „Modificat de moneasoftware.com și hdsatelit.com” "
			"(de exemplu %s)" % (len(fara_rand), ", ".join(fara_rand[:5])))
	if nelistate:
		probleme.append("%d fisiere preluate si schimbate lipsesc din %s (de exemplu %s)" % (len(nelistate),
			LISTA_MODIFICATE, ", ".join(nelistate[:5])))
	return probleme


def marime(cale):
	if os.path.isfile(cale):
		return os.path.getsize(cale)
	total = 0
	for radacina, _d, fisiere in os.walk(cale):
		for f in fisiere:
			total += os.path.getsize(os.path.join(radacina, f))
	return total


def mb(octeti):
	return "%.1f MB" % (octeti / 1048576.0)


def sha256(cale):
	h = hashlib.sha256()
	with open(cale, "rb") as f:
		for bucata in iter(lambda: f.read(1 << 20), b""):
			h.update(bucata)
	return h.hexdigest()


RAND_PAGINA = """<tr><td>%(versiune)s</td><td><a href="https://hdsatelit.com/descarcari/sursa/%(fisier)s">%(fisier)s</a></td><td>%(marime)s</td><td><code>%(sha)s</code></td></tr>\n"""


def faTar(dosar, iesire):
	"""un singur fisier .tar (necomprimat: arhivele dinauntru sunt deja comprimate), cu numele in ordine, proprietar 0
	si data 0, ca aceeasi versiune sa dea aceiasi octeti"""
	baza = os.path.dirname(dosar)
	cai = []
	for rad, dosare, fisiere in os.walk(dosar):
		dosare.sort()
		cai.append(rad)
		cai.extend(os.path.join(rad, f) for f in sorted(fisiere))
	with tarfile.open(iesire + ".nou", "w", format=tarfile.PAX_FORMAT) as t:
		for c in cai:
			info = t.gettarinfo(c, os.path.relpath(c, baza))
			info.uid = info.gid = 0
			info.uname = info.gname = "root"
			info.mtime = 0
			if info.isfile():
				with open(c, "rb") as f:
					t.addfile(info, f)
			else:
				t.addfile(info)
	os.replace(iesire + ".nou", iesire)
	return iesire


CITESTE = """Codul sursă al imaginii {titlu}
Source code of the {titlu} image

Română

Această arhivă conține codul sursă corespunzător imaginii {imagine} pentru receptorul {masina}, așa cum
cer licențele GPL, LGPL și MPL ale programelor din ea.

- surse/: pentru fiecare program cu licență GPL, LGPL sau MPL din imagine, sursa originală, peticele (în ordinea din
  fișierul series) și rețeta de construire OpenEmbedded.
- cod/hdsatelit-image-{versiune}.tar.xz: codul interfeței (enigma2), comiterea {sha_imagine}.
- cod/meta-hdsatelit-{versiune}.tar.xz: rețetele noastre, comiterea {sha_unelte}.
- construire/: configurarea folosită și straturile OpenEmbedded, cu adresa și comiterea fiecăruia (straturi.txt).
- licente/: lista pachetelor din imagine cu licențele lor.

Imaginea se construiește cu OpenEmbedded (straturile din construire/straturi.txt), stratul cu rețetele noastre și
configurarea din construire/. Pașii sunt în README.md din codul imaginii.

Nu sunt aici programele închise ale fabricantului plăcii (driverele și bibliotecile Dinobot pentru HiSilicon), care
nu au cod sursă public, și nici rețetele declarate închise.{nota_inchise}

English

This archive holds the source code for the {imagine} image for the {masina} receiver, as required by the
GPL, LGPL and MPL licenses of the programs in it: the original sources, patches and OpenEmbedded recipes (surse/), our
interface code and recipes (cod/), the build configuration and layer revisions (construire/) and the license list
(licente/). The closed programs of the board maker are not included.

HD Satelit, https://hdsatelit.com
"""


def main(argv=None):
	ap = argparse.ArgumentParser(description="Arhiva sursei unei versiuni HDSatelit")
	ap.add_argument("--build", required=True, help="dosarul de construire (builds/<nume>/u57)")
	ap.add_argument("--deploy", help="DEPLOY_DIR, implicit <build>/tmp/deploy")
	ap.add_argument("--imagine", required=True, help="IMAGE_NAME, de exemplu hdsatelit-0.1.5-viper4kv20-20260928")
	ap.add_argument("--sursa", required=True, help="SURSA-xxx.txt al stratului construit")
	ap.add_argument("--iesire", required=True)
	ap.add_argument("--unelte", default=DEPOZIT_UNELTE)
	ap.add_argument("--depozit-imagine", default=DEPOZIT_IMAGINE)
	ap.add_argument("--straturi-radacina", default=os.path.expanduser("~/oe/build-enviroment"))
	ap.add_argument("--extra", action="append", default=[])
	ap.add_argument("--cu-inchise", action="store_true")
	ap.add_argument("--interzise", default=INTERZISE_IMPLICIT, help="modelele cautate in partile noastre (implicit "
		"surse-interzise.txt de langa script)")
	ap.add_argument("--baza-preluare", default=BAZA_PRELUARE, help="comiterea enigma2 de la care porneste codul imaginii")
	ap.add_argument("--doar-masoara", action="store_true", help="scrie si masoara, dar nu cade la probe")
	ap.add_argument("--tar", action="store_true", help="si arhiva de descarcat hdsatelit-<versiune>-sursa.tar, cu "
		"randul paginii Codul sursa (rand-pagina-<versiune>.html); numai cand probele trec")
	a = ap.parse_args(argv)

	deploy = a.deploy or os.path.join(a.build, "tmp", "deploy")
	probleme = []

	def problema(text):
		probleme.append(text)
		_jurnal("PROBLEMA: " + text)

	manifeste = [os.path.join(deploy, "licenses", m, a.imagine, "license.manifest")
		for m in os.listdir(os.path.join(deploy, "licenses"))]
	manifeste = [m for m in manifeste if os.path.isfile(m)]
	if len(manifeste) != 1:
		_jurnal("OPRIT: license.manifest pentru %s: %d gasite" % (a.imagine, len(manifeste)))
		return 1
	lista_json = None
	for m in os.listdir(os.path.join(deploy, "images")):
		c = os.path.join(deploy, "images", m, a.imagine + ".licente.json")
		if os.path.isfile(c):
			lista_json = c
	if not lista_json:
		_jurnal("OPRIT: lipseste %s.licente.json (imaginea nu a fost construita cu clasa hds-licente)" % a.imagine)
		return 1
	with io.open(lista_json, "r", encoding="utf-8") as f:
		lista = json.load(f)
	versiune = lista.get("versiune") or "?"
	sha_unelte, sha_imagine = citeste_sursa(a.sursa)
	if not sha_unelte or not sha_imagine:
		_jurnal("OPRIT: %s nu are comiterile uneltelor si ale imaginii" % a.sursa)
		return 1

	radacina = os.path.join(a.iesire, "hdsatelit-%s-sursa" % versiune)
	if os.path.exists(radacina):
		shutil.rmtree(radacina)
	for d in ("surse", "cod", "construire", "licente", "extra"):
		os.makedirs(os.path.join(radacina, d))

	# 1. sursele retetelor din imagine
	retete = dict((r["nume"], r) for r in lista.get("retete", []))
	index, nerecunoscute = indexeaza_surse(os.path.join(deploy, "sources"), list(retete) + ["gcc-source"])
	for cale in nerecunoscute:
		_jurnal("nota: dosar de sursa fara reteta cunoscuta, lasat pe dinafara: %s" % cale)
	puse = {}
	for nume in sorted(retete):
		r = retete[nume]
		dosar = index.get(SURSA_IN_ALTA.get(nume, nume))
		if r["clasa"] not in CLASE_CU_SURSA:
			if dosar and r["clasa"] == "inchisa":
				problema("reteta inchisa %s are dosar de sursa (%s); nu se pune" % (nume, dosar))
			continue
		if nume in DIN_GIT:
			continue
		if not dosar:
			problema("reteta %s (%s) e in imagine, dar nu are sursa in %s/sources" % (nume, r["clasa"], deploy))
			continue
		baza = os.path.basename(dosar)
		if baza in puse.values():
			continue
		if not are_sursa(dosar) and os.listdir(dosar):
			_jurnal("nota: %s are numai reteta si fisierele ei (fara arhiva de sursa)" % baza)
		elif not os.listdir(dosar):
			_jurnal("nota: %s nu are niciun fisier de sursa (reteta fara SRC_URI)" % baza)
		copiaza_dosar(dosar, os.path.join(radacina, "surse", baza))
		puse[nume] = baza
	_jurnal("surse: %d dosare pentru %d retete GPL/LGPL/MPL din imagine" % (len(set(puse.values())),
		sum(1 for r in retete.values() if r["clasa"] in CLASE_CU_SURSA)))

	# 2. codul nostru, din git, la comiterile construite
	cod_imagine = os.path.join(radacina, "cod", "hdsatelit-image-%s.tar.xz" % versiune)
	git_archive(a.depozit_imagine, sha_imagine, "", cod_imagine)
	inchise = [] if a.cu_inchise else retete_inchise_din_strat(a.unelte, sha_unelte)
	cod_strat = os.path.join(radacina, "cod", "meta-hdsatelit-%s.tar.xz" % versiune)
	git_archive(a.unelte, sha_unelte, STRAT, cod_strat, excluse_inchise(inchise))
	if inchise:
		_jurnal("strat: fara fisierele retetelor inchise: %s" % ", ".join(inchise))

	# 3. configurarea si straturile
	copiaza_configurarea(os.path.join(a.build, "conf"), os.path.join(radacina, "construire"))
	randuri = []
	for nume_strat in ("bitbake", "openembedded-core", "meta-openembedded", "meta-oe-alliance", "meta-python2",
			"meta-qt5.15", "."):
		cale = os.path.join(a.straturi_radacina, nume_strat)
		try:
			sha = subprocess.check_output(["git", "-C", cale, "rev-parse", "HEAD"]).decode().strip()
			url = subprocess.check_output(["git", "-C", cale, "remote", "get-url", "origin"]).decode().strip()
		except (subprocess.CalledProcessError, OSError):
			problema("stratul %s nu e un depozit git" % cale)
			continue
		if "@" in url.split("//", 1)[-1].split("/", 1)[0]:
			problema("adresa stratului %s are nume sau parola; nu se scrie" % nume_strat)
			continue
		randuri.append("%s %s %s" % ("build-enviroment" if nume_strat == "." else nume_strat, url, sha))
	randuri.append("meta-hdsatelit cod/meta-hdsatelit-%s.tar.xz (hdsatelit-unelte %s)" % (versiune, sha_unelte))
	with io.open(os.path.join(radacina, "construire", "straturi.txt"), "w", encoding="utf-8", newline="\n") as f:
		f.write("\n".join(randuri) + "\n")

	# 4. licentele
	shutil.copy2(manifeste[0], os.path.join(radacina, "licente", "license.manifest"))
	shutil.copy2(lista_json, os.path.join(radacina, "licente", os.path.basename(lista_json)))

	# 5. extra (de exemplu sursa originala FFmpeg 3.3.2)
	for e in a.extra:
		shutil.copy2(e, os.path.join(radacina, "extra", os.path.basename(e)))

	nota = ""
	if inchise:
		nota = "\nRețetele noastre declarate închise, fără fișierele lor: %s." % ", ".join(inchise)
	with io.open(os.path.join(radacina, "CITESTE.txt"), "w", encoding="utf-8", newline="\n") as f:
		f.write(CITESTE.format(titlu="HDSatelit %s" % versiune, imagine=a.imagine, masina=lista.get("masina") or "",
			versiune=versiune, sha_imagine=sha_imagine, sha_unelte=sha_unelte, nota_inchise=nota))

	# 6. probele pe partile noastre
	modele = citeste_interzise(a.interzise)
	de_verificat = [cod_imagine, cod_strat]
	for baza in sorted(set(puse.values())):
		for f in os.listdir(os.path.join(radacina, "surse", baza)):
			if f.endswith("-recipe.tar.xz"):
				de_verificat.append(os.path.join(radacina, "surse", baza, f))
	for cale in de_verificat:
		gituri, gasite = verifica_arhiva(cale, modele)
		rel = os.path.relpath(cale, radacina)
		if gituri:
			problema("%s are %d intrari .git (de exemplu %s)" % (rel, len(gituri), gituri[0]))
		for model, fisier, rand in gasite[:5]:
			problema("%s: „%s” in %s: %s" % (rel, model, fisier, rand))
		if len(gasite) > 5:
			problema("%s: inca %d potriviri" % (rel, len(gasite) - 5))
	for f in os.listdir(os.path.join(radacina, "construire")):
		with io.open(os.path.join(radacina, "construire", f), "r", encoding="utf-8", errors="replace") as g:
			for model, rand in _gaseste_in_text(g.read(), modele):
				problema("construire/%s: „%s”: %s" % (f, model, rand))
	if not modele:
		problema("nicio regula de curatenie (%s lipseste sau e gol)" % a.interzise)
	for p in verifica_modificate(a.depozit_imagine, a.baza_preluare, sha_imagine):
		problema("cod/hdsatelit-image-%s: %s" % (versiune, p))

	# 7. sumele si marimea
	sume = []
	for rad, _d, fisiere in os.walk(radacina):
		for f in sorted(fisiere):
			cale = os.path.join(rad, f)
			sume.append("%s  %s" % (sha256(cale), os.path.relpath(cale, radacina)))
	with io.open(os.path.join(radacina, "SHA256SUMS"), "w", encoding="utf-8", newline="\n") as f:
		f.write("\n".join(sorted(sume, key=lambda s: s[66:])) + "\n")
	parti = [(d, marime(os.path.join(radacina, d))) for d in ("surse", "cod", "construire", "licente", "extra")]
	mari = sorted(((marime(os.path.join(radacina, "surse", b)), b) for b in set(puse.values())), reverse=True)[:12]
	total = marime(radacina)
	text = ["Arhiva sursei %s (%s)" % (versiune, a.imagine), "total: %s (%d octeti)" % (mb(total), total)]
	text += ["  %s: %s" % (d, mb(m)) for d, m in parti]
	text.append("cele mai mari surse:")
	text += ["  %s %s" % (mb(m), b) for m, b in mari]
	text.append("probleme: %d" % len(probleme))
	with io.open(os.path.join(radacina, "MARIME.txt"), "w", encoding="utf-8", newline="\n") as f:
		f.write("\n".join(text) + "\n")
	_jurnal("\n".join(text))
	if probleme and not a.doar_masoara:
		return 2
	if a.tar:
		if probleme:
			_jurnal("fara arhiva de descarcat: probele nu trec")
			return 2
		arhiva = faTar(radacina, os.path.join(a.iesire, os.path.basename(radacina) + ".tar"))
		suma = sha256(arhiva)
		rand = RAND_PAGINA % {"versiune": versiune, "fisier": os.path.basename(arhiva),
			"marime": mb(os.path.getsize(arhiva)).replace(".", ","), "sha": suma}
		with io.open(os.path.join(a.iesire, "rand-pagina-%s.html" % versiune), "w", encoding="utf-8", newline="\n") as f:
			f.write(rand)
		_jurnal("arhiva: %s (%s), sha256 %s" % (arhiva, mb(os.path.getsize(arhiva)), suma))
	return 0


if __name__ == "__main__":
	sys.exit(main())
