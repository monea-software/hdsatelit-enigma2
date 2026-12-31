# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# feed_actualizare.py: dosarul de feed al unei actualizari prin pachete (lotul actualizari-pachete, 11.10.2026).
# Il cheama construieste-pachete.sh dupa bitbake (in WSL, python3); publica_feed.py (unelte/stb) il importa pentru
# verificare. Merge si pe PC (Windows), fara nimic din afara bibliotecii standard.
#
# Versiunile (lotul versiuni-simple, 11.10.2026): fiecare actualizare prin pachete primeste urmatorul numar de versiune
# (0.3.1, 0.3.2, ...), singurul pe care il vede omul (stare.json "versiune"; pachetul enigma2-hdsatelit
# <versiune>+git...). Baza (imaginea de pe stick, de pilda 0.3.0) ramane pentru feed: adresa, stare.json "baza".
# Numarul actualizarii (stare.json "actualizare", dosarul actualizare-<N>) e intern: creste cu 1 la fiecare publicare,
# iar receptoarele cu codul 0.3.0.1 si 0.3.0.2 il cer. Regulile versiunii (verifica_versiunea):
#   - x.y.z cu una sau doua cifre pe parte, fara 0 in fata (lotul versiuni-peste-9, 12.10.2026): /etc/image-version
#     are "0" + versiunea fara puncte + data (16 cifre) cand fiecare parte are o cifra, si "0" + fiecare parte pe doua
#     cifre + data (19 cifre) cand una are doua (0.3.10 -> 0000310...), scris de Makefile.am; "Despre"
#     (About.getImageVersionString), "Ce e nou" (HdsJurnalVersiuni) si ceilalti cititori le stiu pe amandoua numai de la
#     comiterea care scrie forma de 19 cifre, deci o versiune cu doua cifre cere ca imaginea data sa o aiba
#     (verifica_forma_imaginii, comanda "forma"); receptoarele cu codul vechi o primesc fara schimbari, fiindca ecranul
#     de actualizare compara versiunile cu puncte, ca opkg, iar /etc/image-version nou vine in acelasi pachet cu codul
#     care il citeste;
#   - x.y ale bazei: feedul si /etc/hdsatelit-model sunt ale bazei; un x.y nou e al unei imagini noi;
#   - mai mare decat baza si decat versiunea actualizarii de dinainte (feedul e cumulativ); vechile nume 0.3.0.N
#     (inainte de versiunile simple) se citesc ca 0.3.N, iar acelasi numar e primit o singura data, pentru redenumirea
#     lor (0.3.0.2 de pe .122 devine 0.3.2).
#
# Feedul e CUMULATIV: actualizarea N a bazei B tine toate pachetele schimbate fata de imaginea B (cele din N-1, cu
# versiunea veche scoasa cand pachetul s-a refacut, plus cele noi), ca un receptor ramas pe imaginea B sa ajunga dintr-o
# data la N. Dosarul:
#   <iesire>/<arh>/*.ipk, Packages, Packages.gz   (cate un dosar pentru fiecare arhitectura din manifestul imaginii,
#                                                  si gol: opkg update nu are voie sa dea 404)
#   <iesire>/stare.json                            (citit de receptor: baza, numarul, imagine noua si de ce, Ce e nou;
#                                                  "versiuni": noutatile fiecarei versiuni publicate pe baza aceasta,
#                                                  in romana si engleza, din jurnalul imaginii, vezi versiuni_din_jurnal)
#   <iesire>/md5-feed.txt                          (md5sum pentru fiecare fisier din feed, pentru verificari)
#   <iesire>/stare.json.sig                        (lotul semnare-actualizari, 13.10.2026: semnatura Ed25519 a lui
#                                                  stare.json, comanda "semneaza" si semnare_feed.py; stare.json are
#                                                  "indexuri": sha256 si marimea fiecarui <arh>/Packages, deci o singura
#                                                  semnatura acopera listele si, prin "pachete", fiecare .ipk; receptorul
#                                                  verifica totul inainte de opkg, Components/HdsActualizari.py)
#
# Comenzi:
#   python3 feed_actualizare.py aduna --baza 0.3.0 --versiune 0.3.2 --actualizare 3 --manifest <imagine.manifest>
#       --iesire <dosar> [--anterioara <dosarul actualizarii N-1>] [--index <opkg-make-index>] [--imagine <sha>]
#       [--unelte <sha>] [--ce-e-nou <fisier text>] [--jurnal <jurnal-versiuni.json>] [--imagine-minima 0.3.0]
#       [--imagine-noua <motiv>] [--masina viper4kv20] [--doar-drivere] <pachet.ipk> ...
#       (--manifest se poate da de mai multe ori: un feed al aceleiasi baze pentru mai multe masini, ca SF8008 si MINI;
#       arhitecturile si pachetele imaginii sunt atunci ale tuturor manifestelor)
#   python3 feed_actualizare.py versiune --baza 0.3.0 --versiune 0.3.2 [--anterioara <dosarul actualizarii N-1>]
#       (numai regulile versiunii; construieste-pachete.sh o cheama inainte de bitbake)
#   python3 feed_actualizare.py noutati --jurnal <jurnal-versiuni.json> --baza 0.3.0 --versiune 0.3.5
#       (noutatile pe versiuni care ar intra in stare.json; construieste-pachete.sh o cheama inainte de bitbake)
#   python3 feed_actualizare.py forma --versiune 0.3.10 --makefile <Makefile.am> [--cititor <HdsJurnalVersiuni.py>]
#       (imaginea data scrie si citeste version= de 19 cifre, cerut de o versiune cu o parte de doua cifre;
#       construieste-pachete.sh o cheama cu fisierele comiterii imaginii)
#   python3 feed_actualizare.py verifica <dosar>
#   python3 feed_actualizare.py nume-interne <dosar>
#       (niciun nume intern, ca numele uneltei de lucru sau al ramurii git de lucru, in continutul pachetelor .ipk de
#       sub dosar; construieste-pachete.sh o cheama dupa verifica)
#   python3 feed_actualizare.py strat --depozit <hdsatelit-unelte> --baza-unelte <sha> --unelte <sha> --manifest <m>
#       [--sistem "<retete>"]
#       (stratul fata de baza: ce schimbare se lasa si de ce, ce opreste; vezi judeca_stratul)
#   python3 feed_actualizare.py sistem-retete <reteta> ...
#       (retetele de sistem pot veni prin actualizare: nu cer imagine noua; construieste-sistem.sh, lotul securitate-0503)
#   python3 feed_actualizare.py sistem --pkgdata <tmp/pkgdata/u57> --deploy <tmp/deploy/ipk> --manifest <m>
#       [--anterioara <dosarul actualizarii N-1>] [--lista <fisier>] <reteta> ...
#       (pachetele retetelor date, din build-ul pachetelor de sistem, care sunt in imaginea bazei; vezi pachete_sistem)
#   python3 feed_actualizare.py cheie [--inel <HdsSemnatura.py>] [--privat <dosar>]
#       (cheile de semnare se incarca, iar cheia principala e in inelul de chei al imaginii date; construieste-pachete.sh
#       o cheama inainte de bitbake, si in --uscat)
#   python3 feed_actualizare.py semneaza <dosar> [--inel <HdsSemnatura.py>] [--privat <dosar>]
#       (stare.json.sig cu cheile care semneaza, md5-feed.txt din nou, verificat cu inelul imaginii)
#   python3 feed_actualizare.py semnatura <dosar> [--inel <HdsSemnatura.py>] [--privat <dosar>]
#       (numai verificarea semnaturii unui dosar)
# Semnarea cere biblioteca cryptography (semnare_feed.py); celelalte comenzi merg numai cu biblioteca standard.
# Fara --index, indexul il scrie functia de aici (acelasi format ca opkg-make-index: campurile din control, apoi
# Filename, Size, MD5Sum, SHA256sum).
#
# Ce opreste dosarul (iesire cu cod 1, nimic mutat in locul final de catre scriptul care cheama):
#   - o versiune care nu respecta regulile de mai sus;
#   - un pachet cu nume, arhitectura sau versiune rea, sau cu versiunea NU mai mare decat in imagine sau in N-1
#     (opkg nu l-ar instala: vezi cercetare.md, comparatia versiunilor); un pachet facut din git (<v>+git...) care nu
#     poarta chiar versiunea data;
#   - un pachet desfiintat (PACHETE_DESFIINTATE) dat ca pachet nou; din actualizarea de dinainte el se scoate singur;
#   - un pachet din lista celor care cer imagine noua (nucleu, drivere, biblioteci de baza): nu intra in feed, afara de
#     DRIVERELE NOI (lotul wifi-sf8008, 29.10.2026): un kernel-module-*, firmware-* sau linux-firmware-* care nu e in
#     imagine si, la kernel-module-*, cere chiar pachetul nucleului din imagine (kernel-<versiune>). Ele nu schimba nimic
#     din ce e instalat (receptorul actualizeaza numai pachetele instalate; driverele noi vin ca dependinte ale unui
#     pachet instalat, de pilda hdsatelit-base) si se incarca in nucleul de acum, ca driverele Wi-Fi puse din feed de
#     imaginile facute pentru aceeasi masina. Odata trimis, un driver nou nu se mai schimba prin actualizare (pe
#     receptor ar fi un driver instalat schimbat, deci imagine noua);
#   - --doar-drivere: actualizarea aduce numai drivere noi si pachetul care le cere, fara cod nou (fara
#     enigma2-hdsatelit), deci versiunea vazuta de om ramane a bazei (--versiune = --baza), cand e prima actualizare a
#     bazei sau cea de dinainte avea tot versiunea bazei;
#   - indexul care nu se potriveste cu fisierele.
# Ce face "imagine noua" in stare.json (receptorul refuza atunci instalarea si spune de ce): o dependinta care nu e in
# imagine si nici in feed, o dependinta cu versiune pe care imaginea nu o are, sau --imagine-noua dat de om.

import argparse
import datetime
import gzip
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
from functools import cmp_to_key

FORMAT = 1
NUME_STARE = "stare.json"
NUME_MD5 = "md5-feed.txt"
NUME_SEMNATURA = "stare.json.sig"
MAX_CE_E_NOU = 40          # randuri
MAX_RAND_CE_E_NOU = 300    # semne pe rand
# campul "versiuni" (aceleasi margini la receptor, Components/HdsActualizari.versiuni_stare)
MAX_VERSIUNI = 30
MAX_RANDURI_VERSIUNE = 60
MAX_SEMNE_NOUTATE = 400
MAX_DATA = 20
LIMBI_NOUTATI = ("ro", "en")
# receptorul citeste cel mult 256 KB din stare.json (Components/HdsActualizari.MARIME_STARE_MAX); aici, cu rezerva
MAX_STARE = 200 * 1024

_NUME = re.compile(r"^[a-z0-9][a-z0-9+.\-]{0,120}\Z")
_ARH = re.compile(r"^[a-z0-9][a-z0-9_\-]{0,63}\Z")
_VERSIUNE = re.compile(r"^(?:[0-9]+:)?[A-Za-z0-9.+~\-]{1,128}\Z")
_BAZA = re.compile(r"^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\Z")
# versiunea unei actualizari noi: una sau doua cifre pe fiecare parte, fara 0 in fata (vezi sus, /etc/image-version
# are 16 sau 19 cifre; Makefile.am opreste constructia pentru orice altceva)
_VERSIUNE_NOUA = re.compile(r"^(?:0|[1-9][0-9]?)\.(?:0|[1-9][0-9]?)\.(?:0|[1-9][0-9]?)\Z")
# o versiune care are nevoie de forma de 19 cifre a lui version=
_VERSIUNE_SCURTA = re.compile(r"^[0-9]\.[0-9]\.[0-9]\Z")
# semnul formei de 19 cifre: in install-data-hook din Makefile.am (fiecare parte pe doua cifre) si in cititorul
# imaginii (Components/HdsJurnalVersiuni.py)
SEMN_FORMA_MAKEFILE = "%02d%02d%02d"
SEMN_FORMA_CITITOR = "LUNGIME_BUILD_LUNG = 19"
# versiunea din stare.json: si vechile nume x.y.z.N (actualizare-1 si actualizare-2 ale bazei 0.3.0)
_VERSIUNE_STARE = re.compile(r"^[0-9]{1,3}(?:\.[0-9]{1,3}){2,3}\Z")
# versiunea unui pachet facut din git (PV = "<versiune>+git${SRCPV}")
_PV_GIT = re.compile(r"^(?:[0-9]+:)?([0-9.]+)\+git")
# Schema 1 foloseste octeti logici, inclusiv pentru fisierele rare.
MAX_IPK_OCTETI = 256 * 1024 * 1024
MAX_DATA_OCTETI = 2 * 1024 * 1024 * 1024
MAX_TAR_OCTETI = 512 * 1024 * 1024
MAX_DATA_INTRARI = 100000
_SHA = re.compile(r"^[0-9a-f]{40}\Z")
_SHA256 = re.compile(r"^[0-9a-f]{64}\Z")

# Pachetele care nu se schimba prin actualizare: nucleul, driverele placii,
# bibliotecile de baza si uneltele care pun pachetele. Daca o
# actualizare le-ar cere, trebuie imagine noua. Aceeasi lista sta in Components/HdsActualizari.py (receptorul).
TIPARE_IMAGINE_NOUA = (
	# driverele inaintea nucleului: kernel-module-* incepe si el cu kernel-
	("drivere", re.compile(r"^(kernel-module-|dinobot-|.*-dvb-modules|firmware-|v4l-dvb-)")),
	("nucleu", re.compile(r"^(kernel$|kernel-|linux-|uimage)")),
	("biblioteci", re.compile(r"^(libc6|libc-|glibc|ld-linux|libgcc|libstdc\+\+|busybox|opkg|update-alternatives|"
		r"python3-core|python3$|libpython3|openssl|libssl|libcrypto|base-files|base-passwd|sysvinit|initscripts|"
		r"eudev|udev|netbase|libz1|zlib)")),
)


# pachetele desfiintate: nu mai exista de la versiunea data (codul lor a trecut in alt pachet), deci nu se mai duc din
# actualizarea de dinainte in feedul cumulativ si nu se primesc nici ca pachete noi. Cine le are instalate le pastreaza
# pana le scoate (opkg remove); feedul nu i le mai ofera.
#   enigma2-plugin-extensions-hdssubtitledownloader: descarcarea subtitrarilor e in enigma2-hdsatelit din 0.3.2
#   (hotararea din 11.10.2026 11:12: ce se poate pune direct in imagine nu sta in lista de pluginuri)
PACHETE_DESFIINTATE = {
	"enigma2-plugin-extensions-hdssubtitledownloader": "0.3.2",
}

# De la baza 0.6.13 receptoarele aleg pachetele planului dupa nume SI arhitectura (Components/HdsActualizari.py,
# pachete_semnate cu arhitecturile receptorului, dependintele cu Provides): acelasi nume poate fi in feed pentru doua
# masini ale aceleiasi baze (enigma2-hdsatelit pentru sf8008 si pentru sf8008m). Pe bazele mai vechi receptorul cauta
# numai dupa nume, deci acolo un nume ramane pe o singura arhitectura.
BAZA_DUPA_ARHITECTURA = "0.6.13"


def dupa_arhitectura(baza):
	"""True cand receptoarele bazei aleg pachetele dupa nume si arhitectura (baza >= BAZA_DUPA_ARHITECTURA)."""
	try:
		return compara(baza, BAZA_DUPA_ARHITECTURA) >= 0
	except Exception:
		return False


def furnizari(text):
	"""{nume furnizat: {pachetele care il furnizeaza}} din campurile Provides ale unui fisier status sau Packages
	(paragrafe despartite de un rand gol); versiunea din Provides nu se tine (opkg o cere numai la dependinte cu
	versiune, pe care un nume furnizat nu le satisface aici)."""
	rez = {}
	for paragraf in re.split(r"\n\s*\n", text or ""):
		c = citeste_strofa(paragraf)[0]
		for alt in dependinte(c.get("Provides", "")):
			for nume, _o, _v in alt:
				rez.setdefault(nume, set()).add(c.get("Package", ""))
	return rez


def motiv_imagine_noua(nume):
	"""('nucleu' | 'drivere' | 'biblioteci') pentru un pachet care nu se schimba prin actualizare, altfel None"""
	for motiv, tipar in TIPARE_IMAGINE_NOUA:
		if tipar.match(nume or ""):
			return motiv
	return None


def desfiintat(nume, versiune):
	"""True cand pachetul `nume` nu mai exista in versiunea `versiune` (PACHETE_DESFIINTATE)"""
	de_la = PACHETE_DESFIINTATE.get(nume)
	return bool(de_la) and compara(versiune or "0", de_la) >= 0


def driver_nou(nume, versiune, depends, manifest, anterioare):
	"""None cand pachetul `nume` (pe lista celor care cer imagine noua) e un driver NOU care poate intra in feed (vezi
	sus): nu e in imagine, e kernel-module-*, firmware-* sau linux-firmware-*, un kernel-module-* cere pachetul nucleului
	din imagine, iar un driver deja trimis intr-o actualizare de dinainte a bazei are aceeasi versiune. Altfel motivul."""
	motiv = motiv_imagine_noua(nume)
	if motiv is None:
		return None
	standard = "%s: pachet de %s; nu se schimba prin actualizare (trebuie imagine noua)" % (nume, motiv)
	if not re.match(r"^(kernel-module-|firmware-|linux-firmware-)", nume):
		return standard
	if nume in manifest:
		return standard + "; e in imagine"
	if nume in anterioare and compara(versiune, anterioare[nume]) != 0:
		return "%s %s: driverul nou e deja in feed cu %s; pe receptor ar fi un driver schimbat (trebuie imagine noua)" % (
			nume, versiune, anterioare[nume])
	if nume.startswith("kernel-module-"):
		nuclee = [n for alt in dependinte(depends) for n, _o, _v in alt
			if n.startswith("kernel-") and not n.startswith("kernel-module-")]
		if not nuclee or not all(n in manifest for n in nuclee):
			return "%s: driverul nou nu cere pachetul nucleului din imagine (cere %s); trebuie imagine noua" % (nume,
				" ".join(nuclee) or "nimic")
	return None


# ---------------------------------------------------------------- versiuni (algoritmul opkg/dpkg, scris de noi)

def _ordine(c):
	if c.isdigit():
		return 0
	if c.isascii() and c.isalpha():
		return ord(c)
	if c == "~":
		return -1
	return ord(c) + 256


def _verrevcmp(a, b):
	i = j = 0
	while i < len(a) or j < len(b):
		while (i < len(a) and not a[i].isdigit()) or (j < len(b) and not b[j].isdigit()):
			ac = _ordine(a[i]) if i < len(a) and not a[i].isdigit() else 0
			bc = _ordine(b[j]) if j < len(b) and not b[j].isdigit() else 0
			if ac != bc:
				return -1 if ac < bc else 1
			if i < len(a) and not a[i].isdigit():
				i += 1
			if j < len(b) and not b[j].isdigit():
				j += 1
		while i < len(a) and a[i] == "0":
			i += 1
		while j < len(b) and b[j] == "0":
			j += 1
		dif = 0
		while i < len(a) and a[i].isdigit() and j < len(b) and b[j].isdigit():
			if not dif:
				dif = ord(a[i]) - ord(b[j])
			i += 1
			j += 1
		if i < len(a) and a[i].isdigit():
			return 1
		if j < len(b) and b[j].isdigit():
			return -1
		if dif:
			return -1 if dif < 0 else 1
	return 0


def _desparte(v):
	v = (v or "").strip()
	epoca = 0
	if ":" in v:
		e, v = v.split(":", 1)
		try:
			epoca = int(e)
		except ValueError:
			epoca = 0
	if "-" in v:
		v, rev = v.rsplit("-", 1)
	else:
		rev = ""
	return epoca, v, rev


def compara(a, b):
	"""-1, 0 sau 1, ca `opkg compare-versions`"""
	ea, va, ra = _desparte(a)
	eb, vb, rb = _desparte(b)
	if ea != eb:
		return -1 if ea < eb else 1
	return _verrevcmp(va, vb) or _verrevcmp(ra, rb)


def satisface(versiune, operator, ceruta):
	"""versiune OP ceruta, cu operatorii din campul Depends (<< <= = >= >>, si vechile < >)"""
	r = compara(versiune, ceruta)
	return {
		"<<": r < 0, "<=": r <= 0, "<": r <= 0, "=": r == 0, ">=": r >= 0, ">": r >= 0, ">>": r > 0,
	}.get(operator, False)


# ---------------------------------------------------------------- versiunea vazuta de om

def versiune_ca_noua(versiune):
	"""Vechiul nume x.y.z.N (actualizarea N a bazei x.y.z, inainte de versiunile simple) in numele nou x.y.(z+N):
	0.3.0.2 -> 0.3.2. Celelalte raman cum sunt."""
	parti = (versiune or "").split(".")
	if len(parti) == 4 and all(p.isdigit() for p in parti):
		return "%s.%s.%d" % (parti[0], parti[1], int(parti[2]) + int(parti[3]))
	return versiune or ""


def verifica_versiunea(versiune, baza, anterioara=None):
	"""Lista greselilor (goala = bun) pentru versiunea unei actualizari noi a bazei; `anterioara` = "versiune" din
	stare.json al actualizarii de dinainte (feedul e cumulativ), sau None la prima actualizare."""
	g = []
	if not _BAZA.match(baza or ""):
		return ["baza %r nu e x.y.z" % baza]
	if not _VERSIUNE_NOUA.match(versiune or ""):
		return ["versiunea %r: trebuie x.y.z cu una sau doua cifre pe parte, fara 0 in fata (/etc/image-version are 16 "
			"cifre, sau 19 cand o parte are doua cifre; peste 99 nu incape)" % versiune]
	if versiune.split(".")[:2] != baza.split(".")[:2]:
		g.append("versiunea %s are alt x.y decat baza %s: un x.y nou e al unei imagini noi (feedul si /etc/hdsatelit-model "
			"sunt ale bazei)" % (versiune, baza))
	if compara(versiune, baza) <= 0:
		g.append("versiunea %s nu e mai mare decat baza %s" % (versiune, baza))
	if anterioara is not None:
		ca_noua = versiune_ca_noua(anterioara)
		r = compara(versiune, ca_noua)
		# acelasi numar e primit numai pentru redenumirea unui nume vechi (0.3.0.2 -> 0.3.2), o singura data
		if r < 0 or (r == 0 and ca_noua == anterioara):
			g.append("versiunea %s nu e mai mare decat %s, a actualizarii de dinainte%s (feedul e cumulativ)" % (versiune,
				ca_noua, "" if ca_noua == anterioara else " (numita %s inainte de versiunile simple)" % anterioara))
	return g


def verifica_forma_imaginii(versiune, makefile_am, cititor=None):
	"""Lista greselilor (goala = bun): o versiune cu o parte de doua cifre (0.3.10) cere ca imaginea construita sa scrie
	version= de 19 cifre (install-data-hook din Makefile.am, `makefile_am` = textul lui la comiterea imaginii) si sa-l
	citeasca (`cititor` = textul lui Components/HdsJurnalVersiuni.py de la aceeasi comitere, cand e dat). Fara ele,
	Makefile.am vechi ar scrie 0 + 0310 + data (17 cifre), pe care nimeni nu-l citeste. O versiune cu o cifra pe
	parte nu cere nimic."""
	if _VERSIUNE_SCURTA.match(versiune or ""):
		return []
	g = []
	bucati = (makefile_am or "").split("\ninstall-data-hook:", 1)
	reteta = bucati[1].split("\n\n", 1)[0] if len(bucati) == 2 else ""
	if SEMN_FORMA_MAKEFILE not in reteta:
		g.append("versiunea %s are o parte de doua cifre, dar Makefile.am al imaginii date nu scrie version= de 19 cifre "
			"(install-data-hook fara %s): /etc/image-version ar iesi stricat" % (versiune, SEMN_FORMA_MAKEFILE))
	if cititor is not None and SEMN_FORMA_CITITOR not in cititor:
		g.append("versiunea %s are o parte de doua cifre, dar Components/HdsJurnalVersiuni.py al imaginii date nu citeste "
			"version= de 19 cifre (%s)" % (versiune, SEMN_FORMA_CITITOR))
	return g


def versiunea_starii(stare):
	"""Versiunea vazuta de om dintr-un stare.json (si din cele fara campul "versiune")"""
	v = stare.get("versiune")
	if isinstance(v, str) and _VERSIUNE_STARE.match(v):
		return v
	n = stare.get("actualizare") or 0
	return stare.get("baza", "") if not n else "%s.%d" % (stare.get("baza", ""), n)


# ---------------------------------------------------------------- pachetele .ipk

def _membri_ar(octeti):
	"""{nume: continut} dintr-o arhiva ar (formatul .ipk)"""
	if not octeti.startswith(b"!<arch>\n"):
		raise ValueError("nu e arhiva ar")
	poz = 8
	membri = {}
	if len(octeti) > MAX_IPK_OCTETI:
		raise ValueError("ipk prea mare")
	while poz < len(octeti):
		antet = octeti[poz:poz + 60]
		if len(antet) != 60 or antet[58:60] != b"`\n":
			raise ValueError("antet ar stricat")
		nume = antet[:16].decode("ascii", "replace").strip().rstrip("/")
		try:
			marime = int(antet[48:58].decode("ascii").strip())
		except ValueError:
			raise ValueError("antet ar stricat")
		poz += 60
		if marime < 0 or poz + marime + marime % 2 > len(octeti) or nume in membri or len(membri) >= 8:
			raise ValueError("membru ar stricat sau repetat")
		membri[nume] = octeti[poz:poz + marime]
		poz += marime + (marime % 2)
	return membri


def _citeste_ipk(cale):
	"""Limiteaza arhiva inainte sa aloce sau sa cerceteze membrii ei."""
	with open(cale, "rb") as f:
		date = f.read(MAX_IPK_OCTETI + 1)
	return _membri_ar(date)


class _XzCititor(object):
	"""Desface xz treptat, cu dictionar si tampoane de marime limitata."""
	def __init__(self, date):
		self.sursa = io.BytesIO(date)
		self.decoder = lzma.LZMADecompressor(memlimit=64 * 1024 * 1024)

	def read(self, n):
		rez = bytearray()
		while len(rez) < n:
			if self.decoder.eof:
				if self.decoder.unused_data or self.sursa.read(1):
					raise ValueError("date dupa xz")
				break
			b = self.sursa.read(65536) if self.decoder.needs_input else b''
			if self.decoder.needs_input and not b:
				raise ValueError("xz trunchiat")
			rez.extend(self.decoder.decompress(b, max_length=n - len(rez)))
		return bytes(rez)

	def __enter__(self):
		return self

	def __exit__(self, *args):
		self.sursa.close()


class _TarInfoLimitat(tarfile.TarInfo):
	"""Limiteaza antetele extinse inainte ca tarfile sa le aloce."""
	def _proc_pax(self, tarfile_obj):
		if self.size > 1024 * 1024:
			raise ValueError("antet pax prea mare")
		return super()._proc_pax(tarfile_obj)

	def _proc_gnulong(self, tarfile_obj):
		if self.size > 65536:
			raise ValueError("antet gnu prea mare")
		return super()._proc_gnulong(tarfile_obj)


class _TarLimitat(object):
	"""Flux dezarhivat cu limita; nu extrage in sistemul de fisiere."""
	def __init__(self, sursa, maxim):
		self.sursa, self.ramase = sursa, maxim

	def read(self, n):
		if n < 0 or n > self.ramase:
			n = self.ramase + 1
		date = self.sursa.read(n)
		self.ramase -= len(date)
		if self.ramase < 0:
			raise ValueError("tar depaseste limita")
		return date


class _ZstdCititor(object):
	"""Cititor zstd marginit de _TarLimitat, inclusiv pe gazde fara modul Python zstd."""
	def __init__(self, date):
		self.proces = None
		self.temporar = None
		try:
			from compression import zstd
			self.flux = zstd.ZstdFile(io.BytesIO(date), options={zstd.DecompressionParameter.window_log_max: 26})
			return
		except ImportError:
			pass
		prog = os.environ.get("HDS_ZSTD") or shutil.which("zstd")
		if not prog:
			raise ValueError("zstd lipseste (compression.zstd sau programul zstd/HDS_ZSTD)")
		import tempfile
		try:
			with tempfile.NamedTemporaryFile(suffix=".zst", delete=False) as f:
				self.temporar = f.name
				f.write(date)
			self.proces = subprocess.Popen([prog, "-M64MB", "-dc", "--", self.temporar],
				stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
			self.flux = self.proces.stdout
		except BaseException:
			if self.temporar and os.path.exists(self.temporar):
				os.unlink(self.temporar)
			raise

	def read(self, n):
		try:
			date = self.flux.read(n)
			if not date and self.proces and self.proces.wait(timeout=10) != 0:
				raise ValueError("zstd refuzat sau trunchiat")
			return date
		except Exception as e:
			raise ValueError("data.tar.zst nu se poate citi: %s" % e) from e

	def __enter__(self):
		return self

	def __exit__(self, *args):
		try:
			self.flux.close()
		finally:
			if self.proces and self.proces.poll() is None:
				self.proces.kill()
				self.proces.wait(timeout=2)
			if self.temporar:
				# Windows poate tine fisierul inca putin dupa semnalarea iesirii procesului.
				import time
				for incercare in range(6):
					try:
						os.unlink(self.temporar)
						break
					except PermissionError:
						if incercare == 5:
							raise
						time.sleep(0.05 * (incercare + 1))


def _flux_tar(nume, date, maxim):
	"""Pune limita de memorie si dictionarului xz."""
	if nume.endswith('.xz'):
		return _XzCititor(date)
	if nume.endswith('.gz'):
		return gzip.GzipFile(fileobj=io.BytesIO(date))
	if nume.endswith('.zst'):
		return _ZstdCititor(date)
	if nume.endswith('.tar'):
		return io.BytesIO(date)
	raise ValueError("format tar necunoscut")


def marime_instalata_ipk(cale):
	"""Schema 1: octeti logici si numar de intrari, separat de Size comprimat."""
	membri = _citeste_ipk(cale)
	date = [(n, b) for n, b in membri.items() if n.startswith('data.tar')]
	if len(date) != 1:
		raise ValueError("ipk fara un singur data.tar")
	nume, continut = date[0]
	total = intrari = 0
	vazute = {}
	with _flux_tar(nume, continut, MAX_TAR_OCTETI) as flux:
		limitat = _TarLimitat(flux, MAX_TAR_OCTETI)
		with tarfile.open(fileobj=limitat, mode='r|', ignore_zeros=False, tarinfo=_TarInfoLimitat) as t:
			for m in t:
				cale_rel = m.name
				while cale_rel.startswith('./'):
					cale_rel = cale_rel[2:]
				if cale_rel in ('', '.') and m.isdir():
					continue
				if not cale_rel or cale_rel.startswith('/') or '\\' in cale_rel or ':' in cale_rel or \
						'..' in cale_rel.split('/') or len(cale_rel) > 512 or cale_rel in vazute:
					raise ValueError("cale data.tar nepermisa")
				vazute[cale_rel] = m.size if m.isfile() else 0
				intrari += 1
				if intrari > MAX_DATA_INTRARI or m.size < 0:
					raise ValueError("prea multe intrari sau marime rea in data.tar")
				if m.isfile():
					total += m.size
				elif m.issym():
					total += len(m.linkname.encode('utf-8'))
				elif m.islnk():
					legatura = m.linkname
					while legatura.startswith('./'):
						legatura = legatura[2:]
					if legatura not in vazute or legatura == cale_rel:
						raise ValueError("legatura data.tar fara tinta anterioara")
					# Estimare prudenta inclusiv cand opkg pastreaza inode-ul comun.
					vazute[cale_rel] = vazute[legatura]
					total += vazute[legatura]
				elif not m.isdir():
					raise ValueError("tip data.tar nepermis")
				if total > MAX_DATA_OCTETI:
					raise ValueError("data.tar depaseste limita logica")
		# Citeste pana la capat: verifica sumele si prinde finalurile trunchiate.
		while limitat.read(65536):
			pass
	return {'format': 1, 'unitate': 'octeti', 'octeti': total, 'intrari': intrari}


def citeste_strofa(text):
	"""Un paragraf control/Packages: {Camp: valoare}, cu randurile de continuare lipite (ordinea pastrata)"""
	campuri = []
	for rand in text.splitlines():
		if not rand.strip():
			continue
		if rand[:1] in (" ", "\t") and campuri:
			campuri[-1][1] += "\n" + rand
			continue
		camp, sep, valoare = rand.partition(":")
		if sep:
			campuri.append([camp.strip(), valoare.strip()])
	return dict((c, v) for c, v in campuri), [c for c, _v in campuri]


def control_ipk(cale):
	"""(campurile control, ordinea lor, textul control) ale unui .ipk"""
	membri = _citeste_ipk(cale)
	ctar = None
	for nume in ("control.tar.gz", "control.tar.xz", "control.tar"):
		if nume in membri:
			ctar = membri[nume]
			break
	if ctar is None:
		raise ValueError("%s: fara control.tar" % os.path.basename(cale))
	if len(ctar) > 1024 * 1024:
		raise ValueError("control.tar prea mare")
	text = None
	with _flux_tar(nume, ctar, 4 * 1024 * 1024) as flux:
		limitat = _TarLimitat(flux, 4 * 1024 * 1024)
		with tarfile.open(fileobj=limitat, mode='r|', tarinfo=_TarInfoLimitat) as t:
			for m in t:
				if m.name in ("./control", "control") and m.isfile():
					if m.size > 65536 or text is not None:
						raise ValueError("control prea mare sau repetat")
					text = t.extractfile(m).read().decode("utf-8")
		while limitat.read(65536):
			pass
	if text is not None:
		campuri, ordine = citeste_strofa(text)
		return campuri, ordine, text
	raise ValueError("%s: fara fisierul control" % os.path.basename(cale))


# numele interne (unealta cu care se lucreaza, ramura git de lucru) nu au ce cauta in ce ajunge pe receptoare: se cauta
# in tot continutul pachetelor (numele fisierelor, tintele legaturilor, fisierele din control.tar si data.tar), fara
# deosebire de litere mari si mici; "nume-interne" opreste constructia daca gaseste ceva
NUME_INTERNE = re.compile(rb"claude|anthropic|ramanujan", re.I)
# fisierele straine in care cuvintele apar in codul lor (nu al nostru): WebKit are liste de domenii si de cookie-uri
# pentru ocolirile site-urilor ("quirks"), intre ele claude.ai; numai daca biblioteca ar intra vreodata intr-o
# actualizare prin pachete
NUME_INTERNE_STRAINE = (
	re.compile(r"^\.?/?usr/lib/libWPEWebKit-[0-9.]+\.so(\.[0-9]+)*\Z"),
)


def _zstd_desface(continut):
	"""continutul unui membru .zst (Python 3.14: compression.zstd; altfel modulul zstandard sau programul zstd, de
	pilda cel din sysroots-ul build-ului, dat in HDS_ZSTD)"""
	try:
		from compression import zstd as _z
		return _z.decompress(continut)
	except ImportError:
		pass
	try:
		import zstandard
		return zstandard.ZstdDecompressor().decompressobj().decompress(continut)
	except ImportError:
		pass
	prog = os.environ.get("HDS_ZSTD") or shutil.which("zstd")
	if not prog:
		raise ValueError("nu pot desface .zst (fara compression.zstd, zstandard sau programul zstd; HDS_ZSTD)")
	r = subprocess.run([prog, "-dc"], input=continut, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
	if r.returncode != 0:
		raise ValueError("zstd -dc a cazut: %s" % r.stderr.decode("utf-8", "replace").strip()[:200])
	return r.stdout


def _tar_membru(nume, continut):
	"""octetii tar ai unui membru control.tar.* sau data.tar.* al unui .ipk"""
	if nume.endswith(".gz"):
		return gzip.decompress(continut)
	if nume.endswith(".xz"):
		return lzma.decompress(continut)
	if nume.endswith(".zst"):
		return _zstd_desface(continut)
	if nume.endswith(".tar"):
		return continut
	raise ValueError("membru necunoscut %s" % nume)


def nume_interne_ipk(cale):
	"""[(locul, cuvantul)] pentru fiecare nume intern gasit intr-un .ipk (gol = curat); locul e "membru:fisier" """
	with open(cale, "rb") as f:
		membri = _membri_ar(f.read())
	gasite = []
	for nume in sorted(membri):
		if not nume.startswith(("control.tar", "data.tar")):
			continue
		with tarfile.open(fileobj=io.BytesIO(_tar_membru(nume, membri[nume]))) as t:
			for m in t.getmembers():
				if any(x.match(m.name) for x in NUME_INTERNE_STRAINE):
					continue
				for text in (m.name, m.linkname or ""):
					g = NUME_INTERNE.search(text.encode("utf-8", "replace"))
					if g:
						gasite.append(("%s:%s" % (nume, m.name), g.group(0).decode("ascii", "replace")))
				if m.isfile():
					g = NUME_INTERNE.search(t.extractfile(m).read())
					if g:
						gasite.append(("%s:%s" % (nume, m.name), g.group(0).decode("ascii", "replace")))
	return gasite


def nume_interne_dosar(dosar):
	"""Lista greselilor pentru toate pachetele .ipk de sub dosarul unei actualizari (gol = curat)."""
	greseli = []
	for rad, _dosare, fisiere in sorted(os.walk(dosar)):
		for f in sorted(fisiere):
			if not f.endswith(".ipk"):
				continue
			try:
				for loc, cuvant in nume_interne_ipk(os.path.join(rad, f)):
					greseli.append("%s: nume intern \"%s\" in %s" % (f, cuvant, loc))
			except (OSError, ValueError, tarfile.TarError, lzma.LZMAError, EOFError) as e:
				greseli.append("%s: nu se poate citi (%s)" % (f, e))
	return greseli


def sume(cale):
	md5 = hashlib.md5()
	sha = hashlib.sha256()
	n = 0
	with open(cale, "rb") as f:
		while True:
			bucata = f.read(1 << 20)
			if not bucata:
				break
			md5.update(bucata)
			sha.update(bucata)
			n += len(bucata)
	return n, md5.hexdigest(), sha.hexdigest()


def dependinte(text):
	"""[(nume, operator, versiune) sau alternative ca lista] din Depends/Recommends"""
	rez = []
	for parte in (text or "").split(","):
		parte = parte.strip()
		if not parte:
			continue
		alternative = []
		for alt in parte.split("|"):
			m = re.match(r"^\s*([A-Za-z0-9+.\-]+)\s*(?:\(\s*(<<|<=|>=|>>|=|<|>)\s*([^)\s]+)\s*\))?\s*$", alt)
			if m:
				alternative.append((m.group(1), m.group(2) or "", m.group(3) or ""))
		if alternative:
			rez.append(alternative)
	return rez


# ---------------------------------------------------------------- manifestul imaginii

def citeste_manifest(cale):
	"""{nume: (arhitectura, versiune)} din <imagine>.manifest (randuri "nume arhitectura versiune")"""
	rez = {}
	with open(cale, "r", encoding="utf-8") as f:
		for rand in f:
			parti = rand.split()
			if len(parti) == 3:
				rez[parti[0]] = (parti[1], parti[2])
	if not rez:
		raise ValueError("manifestul %s e gol" % cale)
	return rez


# ---------------------------------------------------------------- stratul (meta-local) fata de baza

# Bitbake construieste actualizarea cu copia stratului din WSL (meta-local-<NR>, facuta din comiterea uneltelor a
# bazei); comiterea uneltelor data cu --unelte aduce numai skinul. Proba stratului spune daca acea comitere cere alt
# strat (o reteta schimbata = strat nou = imagine noua, nu actualizare). Doua feluri de schimbari nu ating pachetele
# unei actualizari si se lasa, spuse cu motivul:
#   (a) o reteta NOUA (dosar nou in recipes-local, fara .bbappend), al carei pachet nu e in manifestul bazei si nu e
#       una dintre retetele actualizarii: nu e in imagine si nu se construieste aici (hdsatelit-feed, din lotul
#       actualizari-pachete, intra in imaginea urmatoare);
#   (b) files/hds-licente/ (datele listei licentelor): le citeste numai classes/hds-licente.bbclass, mostenita numai de
#       reteta imaginii; lista de pe receptor se face la constructia imaginii si ramane a bazei pana la imaginea
#       urmatoare. Se lasa numai daca, la comiterea noua, nimic altceva din strat nu mosteneste clasa si nu ii citeste
#       variabilele (altfel datele ar intra si in alte pachete).
# Orice alta schimbare (reteta existenta, .bbappend, clasa, conf/, fisier sters) opreste constructia.
RETETE_ACTUALIZARE = ("enigma2-hdsatelit", "hdsatelit-skin")
FOLOSESC_LICENTELE = ("recipes-local/images/hdsatelit-image.bb",)
CLASA_LICENTE = "classes/hds-licente.bbclass"


def _pachetul_retetei(nume_bb):
	"""numele retetei dintr-un fisier .bb (fara _<versiune>)"""
	return os.path.basename(nume_bb)[:-3].split("_")[0]


def judeca_stratul(schimbari, dosare_baza, pachete_imagine, folosesc_licentele, sistem=()):
	"""(lasate, rele) pentru schimbarile stratului fata de baza.
	schimbari: [(stare git A/M/D/T, cale relativa la strat)]; dosare_baza: dosarele din recipes-local la comiterea
	bazei; pachete_imagine: numele pachetelor din manifestul bazei; folosesc_licentele: caile din strat (la comiterea
	noua, in afara clasei) care mostenesc hds-licente sau ii citesc variabilele; sistem: retetele de sistem date cu
	--sistem (construieste-sistem.sh le construieste din stratul de la comiterea noua, deci schimbarile din dosarele
	lor intra in actualizare si nu opresc).
	lasate = [(cale, motiv)], rele = [(stare, cale)]."""
	lasate, rele = [], []
	noi = {}
	sistem = set(sistem or ())
	licente_doar_imaginea = sorted(set(folosesc_licentele)) == sorted(FOLOSESC_LICENTELE)
	for st, cale in schimbari:
		p = cale.split("/")
		if len(p) > 2 and p[0] == "recipes-local" and p[1] in sistem:
			lasate.append((cale, "reteta de sistem data cu --sistem (%s): construita din stratul nou de "
				"construieste-sistem.sh, pachetele ei din imagine intra in actualizare" % p[1]))
			continue
		if len(p) > 2 and p[0] == "files" and p[1] == "hds-licente" and st in ("A", "M") and licente_doar_imaginea:
			lasate.append((cale, "datele listei licentelor: le citeste numai %s, la constructia imaginii (%s); lista de pe "
				"receptor ramane a bazei pana la imaginea urmatoare" % (CLASA_LICENTE, ", ".join(FOLOSESC_LICENTELE))))
			continue
		if len(p) > 2 and p[0] == "recipes-local" and st == "A" and p[1] not in dosare_baza:
			noi.setdefault(p[1], []).append(cale)
			continue
		rele.append((st, cale))
	for dosar, cai in sorted(noi.items()):
		retete = set([dosar] + [_pachetul_retetei(c) for c in cai if c.endswith(".bb")])
		in_imagine = sorted(n for n in pachete_imagine for r in retete if n == r or n.startswith(r + "-"))
		if any(c.endswith(".bbappend") for c in cai) or in_imagine or retete & set(RETETE_ACTUALIZARE):
			rele.extend(("A", c) for c in cai)
			continue
		for c in cai:
			lasate.append((c, "reteta noua (%s): pachetul ei nu e in imaginea bazei si nu se construieste in actualizare; "
				"intra in imaginea urmatoare" % ", ".join(sorted(retete))))
	return lasate, rele


def _git(depozit, *argv):
	p = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "safe.directory=*", "-C", depozit] + list(argv),
		stdout=subprocess.PIPE, stderr=subprocess.PIPE)
	if p.returncode not in (0, 1):
		raise RuntimeError("git %s: %s" % (" ".join(argv), p.stderr.decode("utf-8", "replace").strip()))
	return p.stdout.decode("utf-8", "replace")


def strat(depozit, baza_unelte, unelte, manifest, prefix, sistem=()):
	"""Proba stratului (prefix = calea stratului in depozitul uneltelor) intre comiterea bazei si cea data."""
	prefix = prefix.rstrip("/")
	schimbari = []
	for rand in _git(depozit, "diff", "--name-status", "--no-renames", baza_unelte, unelte, "--", prefix).splitlines():
		if "\t" in rand:
			st, cale = rand.split("\t", 1)
			schimbari.append((st[:1], cale[len(prefix) + 1:]))
	dosare = set()
	for rand in _git(depozit, "ls-tree", "--name-only", baza_unelte, "--", prefix + "/recipes-local/").splitlines():
		dosare.add(rand.rstrip("/").rsplit("/", 1)[-1])
	folosesc = []
	for rand in _git(depozit, "grep", "-lE", r"inherit[^#]*hds-licente|HDS_LICENTE_", unelte, "--", prefix).splitlines():
		cale = rand.split(":", 1)[1] if rand.startswith(unelte + ":") else rand
		cale = cale[len(prefix) + 1:] if cale.startswith(prefix + "/") else cale
		if cale != CLASA_LICENTE:
			folosesc.append(cale)
	return judeca_stratul(schimbari, dosare, set(citeste_manifest(manifest)), folosesc, sistem)


# ---------------------------------------------------------------- pachetele de sistem (lotul securitate-0503)

# Retetele de sistem aduse la zi in strat (de pilda pentru gaurile de securitate) pot veni prin actualizare, daca
# pachetele lor nu sunt pe lista celor care cer imagine noua (TIPARE_IMAGINE_NOUA, aceeasi pe receptor).
# construieste-sistem.sh le construieste intr-un build separat, cu stratul bazei in care numai dosarele lor sunt cele
# noi; comanda "sistem" alege din acel build pachetele care sunt in imaginea bazei, cu versiunea scrisa in pkgdata.
_RETETA = re.compile(r"^[a-z0-9][a-z0-9.+\-]{0,80}\Z")
NU_SUNT_DE_SISTEM = ("images", "packagegroups")


def verifica_retete_sistem(retete):
	"""Greselile pentru retetele date cu --sistem (lista goala = bune)."""
	g = []
	if not retete:
		g.append("nicio reteta de sistem data")
	vazute = set()
	for r in retete:
		if not _RETETA.match(r or ""):
			g.append("numele retetei %r" % r)
			continue
		if r in vazute:
			g.append("%s data de doua ori" % r)
		vazute.add(r)
		motiv = motiv_imagine_noua(r)
		if motiv:
			g.append("%s: reteta de %s; nu se schimba prin actualizare (trebuie imagine noua)" % (r, motiv))
		elif r in RETETE_ACTUALIZARE:
			g.append("%s e reteta actualizarii obisnuite (o face construieste-pachete.sh), nu una de sistem" % r)
		elif r in NU_SUNT_DE_SISTEM:
			g.append("%s nu e o reteta de pachete de sistem" % r)
	return g


def _camp_pkgdata(text, camp, pachet):
	"""Valoarea unui camp din pkgdata/runtime/<pachet>: intai cea a pachetului (CAMP:<pachet>:), apoi a retetei."""
	for cheie in ("%s:%s: " % (camp, pachet), "%s: " % camp):
		for rand in text.splitlines():
			if rand.startswith(cheie):
				return rand[len(cheie):].strip()
	return ""


def pachete_sistem(pkgdata, deploy, manifest, retete, anterioara=None):
	"""(cai, randuri, greseli): pachetele retetelor `retete` care sunt in imaginea bazei, din build-ul sistem.
	pkgdata = <tmp>/pkgdata/<masina>, deploy = <tmp>/deploy/ipk. Pentru fiecare pachet din manifest a carui reteta
	(runtime-reverse -> PN) e data: versiunea din pkgdata (PKGE:PKGV-PKGR), fisierul <deploy>/<arh>/<pachet>_<PKGV>-<PKGR>
	_<arh>.ipk, controlul lui citit (nume, versiune, arhitectura) si versiunea mai noua decat in imagine. Cu
	`anterioara` (dosarul actualizarii N-1): un pachet cu aceeasi versiune ca acolo nu se mai da (feedul il ia de
	acolo), unul mai vechi e greseala."""
	cai, randuri, greseli = [], [], []
	g = verifica_retete_sistem(retete)
	if g:
		return [], [], g
	man = citeste_manifest(manifest)
	# OCR: modelele optionale nu sunt in manifest, dar trebuie sa ramana instalabile din feed.
	if set(retete) & {"hds-ocr", "hds-ocr-modele"}:
		import glob
		for cale in sorted(glob.glob(os.path.join(deploy, "*", "hds-ocr*_*.ipk"))):
			campuri = control_ipk(cale)[0]
			nume = campuri.get("Package", "")
			if nume == "hds-ocr" and "hds-ocr" in retete or (
				"hds-ocr-modele" in retete and re.fullmatch(r"hds-ocr-modele(?:-[a-z]{3}(?:-[a-z]{3,4}){0,2}|-lista)?", nume)):
				man.setdefault(nume, (campuri["Architecture"], "0"))
	vechi = {}
	if anterioara:
		with open(os.path.join(anterioara, NUME_STARE), "r", encoding="utf-8") as f:
			for p in json.load(f).get("pachete") or []:
				vechi[p["nume"]] = p["versiune"]
	gasite = dict((r, 0) for r in retete)
	for nume in sorted(man):
		arh, ver_imagine = man[nume]
		rr = os.path.join(pkgdata, "runtime-reverse", nume)
		if not os.path.exists(rr):
			continue
		with open(rr, "r", encoding="utf-8", errors="replace") as f:
			text = f.read()
		pn = _camp_pkgdata(text, "PN", "")
		if pn not in gasite:
			continue
		gasite[pn] += 1
		intern = os.path.basename(os.path.realpath(rr))
		pkge = _camp_pkgdata(text, "PKGE", intern)
		pkgv = _camp_pkgdata(text, "PKGV", intern)
		pkgr = _camp_pkgdata(text, "PKGR", intern)
		if not pkgv or not pkgr:
			greseli.append("%s: pkgdata fara PKGV/PKGR" % nume)
			continue
		versiune = ("%s:" % pkge if pkge and pkge != "0" else "") + "%s-%s" % (pkgv, pkgr)
		fisier = os.path.join(deploy, arh, "%s_%s-%s_%s.ipk" % (nume, pkgv, pkgr, arh))
		if not os.path.isfile(fisier):
			greseli.append("%s %s: lipseste %s" % (nume, versiune, fisier))
			continue
		try:
			campuri = control_ipk(fisier)[0]
		except (OSError, ValueError, tarfile.TarError) as e:
			greseli.append("%s: %s" % (fisier, e))
			continue
		if (campuri.get("Package"), campuri.get("Version"), campuri.get("Architecture")) != (nume, versiune, arh):
			greseli.append("%s: controlul spune %s %s %s, astept %s %s %s" % (os.path.basename(fisier),
				campuri.get("Package"), campuri.get("Version"), campuri.get("Architecture"), nume, versiune, arh))
			continue
		if motiv_imagine_noua(nume):
			greseli.append("%s: pachet de %s; nu se schimba prin actualizare" % (nume, motiv_imagine_noua(nume)))
			continue
		if compara(versiune, ver_imagine) <= 0:
			greseli.append("%s %s nu e mai nou decat %s din imagine (reteta neschimbata?)" % (nume, versiune, ver_imagine))
			continue
		if nume in vechi:
			c = compara(versiune, vechi[nume])
			if c == 0:
				randuri.append("%s %s %s: acelasi ca in actualizarea de dinainte, ramane de acolo" % (pn, nume, versiune))
				continue
			if c < 0:
				greseli.append("%s %s e mai vechi decat %s din actualizarea de dinainte" % (nume, versiune, vechi[nume]))
				continue
		cai.append(fisier)
		randuri.append("%s %s %s -> %s (%s)" % (pn, nume, ver_imagine, versiune, os.path.basename(fisier)))
	for r, n in sorted(gasite.items()):
		if not n:
			greseli.append("reteta %s nu are niciun pachet in imaginea bazei (sau pkgdata nu o are)" % r)
	return cai, randuri, greseli


# ---------------------------------------------------------------- indexul

def scrie_index(dosar, index=None):
	"""Packages si Packages.gz in `dosar`. Cu `index` (calea lui opkg-make-index) il face acela, altfel functia de aici;
	in ambele cazuri un dosar fara pachete primeste un index gol."""
	ipk = sorted(f for f in os.listdir(dosar) if f.endswith(".ipk"))
	pk = os.path.join(dosar, "Packages")
	if not ipk:
		with open(pk, "wb"):
			pass
	elif index:
		if os.path.exists(pk):
			os.remove(pk)
		r = subprocess.run([sys.executable, index, "--checksum", "md5", "--checksum", "sha256", "-p", pk, dosar],
			stdout=subprocess.PIPE, stderr=subprocess.PIPE)
		if r.returncode:
			raise RuntimeError("opkg-make-index a cazut in %s: %s" % (dosar, r.stderr.decode("utf-8", "replace")[-400:]))
		for rest in ("Packages.stamps", "Packages.filelist"):
			p = os.path.join(dosar, rest)
			if os.path.exists(p):
				os.remove(p)
	else:
		strofe = []
		for f in ipk:
			cale = os.path.join(dosar, f)
			campuri, ordine, text = control_ipk(cale)
			marime, md5, sha = sume(cale)
			corp = text.rstrip("\n")
			corp += "\nFilename: %s\nSize: %d\nMD5Sum: %s\nSHA256sum: %s" % (f, marime, md5, sha)
			strofe.append(corp)
		with open(pk, "w", encoding="utf-8", newline="\n") as fh:
			fh.write("\n\n".join(strofe) + "\n\n")
	# Packages.gz facut aici in ambele cazuri (opkg-make-index il face cu gzip -9; aici fara ora in antet, ca suma sa
	# nu depinda de clipa)
	with open(pk, "rb") as f:
		date = f.read()
	with open(pk + ".gz", "wb") as f:
		with gzip.GzipFile(filename="", mode="wb", fileobj=f, compresslevel=9, mtime=0) as g:
			g.write(date)


def citeste_index(dosar):
	"""[{camp: valoare}] din Packages"""
	pk = os.path.join(dosar, "Packages")
	with open(pk, "r", encoding="utf-8") as f:
		text = f.read()
	rez = []
	for paragraf in re.split(r"\n\s*\n", text):
		if paragraf.strip():
			rez.append(citeste_strofa(paragraf)[0])
	return rez


# ---------------------------------------------------------------- verificarea unui dosar de feed

def verifica_dosar(dosar):
	"""Lista greselilor (goala = bun): fiecare arhitectura are Packages si Packages.gz la fel; fiecare intrare are
	fisierul ei, cu marimea, MD5Sum si SHA256sum; nimic .ipk in afara indexului; stare.json se potriveste."""
	greseli = []
	cale_stare = os.path.join(dosar, NUME_STARE)
	try:
		with open(cale_stare, "r", encoding="utf-8") as f:
			stare = json.load(f)
	except (OSError, ValueError) as e:
		return ["stare.json: %s" % e]
	marime = os.path.getsize(cale_stare)
	if marime > MAX_STARE:
		greseli.append("stare.json prea mare: %d o (cel mult %d; receptorul citeste cel mult 256 KB)" % (marime, MAX_STARE))
	greseli += verifica_stare(stare)
	greseli += verifica_noutati_limbi(dosar, stare)
	# dupa nume si arhitectura (de la baza 0.6.13 acelasi nume poate fi pe doua masini); pe bazele vechi un nume e pe
	# o singura arhitectura (receptorul lor cauta dupa nume)
	din_stare = dict(((p.get("nume"), p.get("arhitectura")), p) for p in stare.get("pachete") or [])
	if not dupa_arhitectura(str(stare.get("baza") or "0")):
		arh_nume = {}
		for nume, arh in din_stare:
			arh_nume.setdefault(nume, set()).add(arh)
		for nume, arhs in sorted(arh_nume.items()):
			if len(arhs) > 1:
				greseli.append("%s: pe %s deodata; baza %s il cauta numai dupa nume" % (nume, " si ".join(sorted(arhs)),
					stare.get("baza")))
	vazute = {}
	for arh in stare.get("arhitecturi") or []:
		d = os.path.join(dosar, arh)
		if not os.path.isdir(d):
			greseli.append("lipseste dosarul %s" % arh)
			continue
		try:
			with open(os.path.join(d, "Packages"), "rb") as f:
				simplu = f.read()
			with gzip.open(os.path.join(d, "Packages.gz"), "rb") as f:
				comprimat = f.read()
		except OSError as e:
			greseli.append("%s: indexul nu se citeste (%s)" % (arh, e))
			continue
		if simplu != comprimat:
			greseli.append("%s: Packages.gz difera de Packages" % arh)
		# lotul semnare-actualizari: indexul semnat din stare.json (receptorul compara listele lui opkg cu el)
		if "indexuri" in stare:
			ix = (stare.get("indexuri") or {}).get(arh) if isinstance(stare.get("indexuri"), dict) else None
			if not isinstance(ix, dict) or ix.get("sha256") != hashlib.sha256(simplu).hexdigest() or \
					ix.get("marime") != len(simplu):
				greseli.append("%s: Packages nu se potriveste cu indexul din stare.json" % arh)
		intrari = citeste_index(d)
		in_index = set()
		for p in intrari:
			fisier = p.get("Filename", "")
			nume = p.get("Package", "")
			in_index.add(fisier)
			cale = os.path.join(d, fisier)
			if "/" in fisier or "\\" in fisier or not os.path.isfile(cale):
				greseli.append("%s: %s fara fisier" % (arh, nume))
				continue
			marime, md5, sha = sume(cale)
			if str(marime) != p.get("Size") or md5 != p.get("MD5Sum") or sha != p.get("SHA256sum"):
				greseli.append("%s: %s nu se potriveste cu indexul (marime sau sume)" % (arh, fisier))
			if p.get("Architecture") != arh:
				greseli.append("%s: %s are arhitectura %s" % (arh, nume, p.get("Architecture")))
			s = din_stare.get((nume, arh))
			if s is None:
				greseli.append("%s: %s lipseste din stare.json" % (arh, nume))
			elif s.get("versiune") != p.get("Version") or s.get("sha256") != sha or s.get("arhitectura") != arh:
				greseli.append("%s: %s altfel in stare.json decat in index" % (arh, nume))
			if s is not None and 'instalare' in s:
				try:
					dim = s['instalare']
					if not isinstance(dim, dict) or any(type(dim.get(c)) is not int for c in ('format', 'octeti', 'intrari')) or \
							dim != marime_instalata_ipk(cale):
						greseli.append('%s: dimensiuni de instalare nepotrivite' % nume)
				except (OSError, ValueError, EOFError, lzma.LZMAError, tarfile.TarError) as e:
					greseli.append('%s: data.tar nu se verifica (%s)' % (nume, e))
			vazute[(nume, arh)] = vazute.get((nume, arh), 0) + 1
		for f in os.listdir(d):
			if f.endswith(".ipk") and f not in in_index:
				greseli.append("%s: %s nu e in index" % (arh, f))
	for nume, arh in din_stare:
		if vazute.get((nume, arh)) != 1:
			greseli.append("%s: apare de %d ori in indexuri (trebuie o data)" % (nume, vazute.get((nume, arh), 0)))
	return greseli


def verifica_stare(stare):
	"""Forma lui stare.json (aceleasi reguli ca la receptor, Components/HdsActualizari.valideaza_stare)"""
	g = []
	if stare.get("format") != FORMAT:
		g.append("format %r (astept %d)" % (stare.get("format"), FORMAT))
	if not _BAZA.match(str(stare.get("baza", ""))):
		g.append("baza %r" % stare.get("baza"))
	n = stare.get("actualizare")
	if not isinstance(n, int) or isinstance(n, bool) or n < 0 or n > 999:
		g.append("actualizare %r" % n)
	if not _BAZA.match(str(stare.get("imagine_minima", ""))):
		g.append("imagine_minima %r" % stare.get("imagine_minima"))
	if not isinstance(stare.get("imagine_noua"), bool):
		g.append("imagine_noua nu e true/false")
	if not _VERSIUNE_STARE.match(str(stare.get("versiune", ""))):
		g.append("versiune %r" % stare.get("versiune"))
	if not isinstance(stare.get("motive"), list):
		g.append("motive nu e lista")
	if not isinstance(stare.get("ce_e_nou"), list) or len(stare.get("ce_e_nou")) > MAX_CE_E_NOU:
		g.append("ce_e_nou")
	for p in stare.get("pachete") or []:
		if not _NUME.match(str(p.get("nume", ""))) or not _VERSIUNE.match(str(p.get("versiune", ""))):
			g.append("pachet %r" % p.get("nume"))
	if "indexuri" in stare:
		ix = stare.get("indexuri")
		if not isinstance(ix, dict) or sorted(ix) != sorted(stare.get("arhitecturi") or []) or not all(
				isinstance(x, dict) and _SHA256.match(str(x.get("sha256", ""))) and isinstance(x.get("marime"), int)
				for x in ix.values()):
			g.append("indexuri (sha256 si marimea fiecarui Packages, pentru fiecare arhitectura)")
	# testeri (lotul canal-testeri, 26.10.2026): versiunile noi intai la beta testeri, dupa proba si inainte de public
	if "canal" in stare and stare.get("canal") not in ("proba", "testeri", "public"):
		g.append("canal %r" % stare.get("canal"))
	if "versiuni" in stare:
		g += verifica_versiuni(stare)
	return g


def verifica_versiuni(stare):
	"""Campul "versiuni" (optional): cel mult MAX_VERSIUNI versiuni, fiecare o singura data, mai noua decat baza si nu
	mai noua decat versiunea lui stare.json, cu "data" scurta si randurile "ro" si "en" (text, cel mult
	MAX_RANDURI_VERSIUNE de cel mult MAX_SEMNE_NOUTATE semne). Aceleasi reguli la receptor
	(Components/HdsActualizari.versiuni_stare), care altfel il lasa deoparte si arata "ce_e_nou"."""
	v = stare.get("versiuni")
	if not isinstance(v, list) or len(v) > MAX_VERSIUNI:
		return ["versiuni nu e lista de cel mult %d" % MAX_VERSIUNI]
	g = []
	baza = str(stare.get("baza", ""))
	pe_server = versiunea_starii(stare)
	vazute = set()
	for x in v:
		if not isinstance(x, dict):
			g.append("versiuni: %r nu e obiect" % (x,))
			continue
		nume = x.get("versiune")
		if not isinstance(nume, str) or not _VERSIUNE_STARE.match(nume):
			g.append("versiuni: versiunea %r" % (nume,))
			continue
		if nume in vazute:
			g.append("versiuni: %s de doua ori" % nume)
		vazute.add(nume)
		if compara(nume, baza) <= 0 or compara(nume, pe_server) > 0:
			g.append("versiuni: %s nu e intre baza %s si versiunea %s" % (nume, baza, pe_server))
		data = x.get("data", "")
		if not isinstance(data, str) or len(data) > MAX_DATA:
			g.append("versiuni: %s are data %r" % (nume, data))
		for limba in LIMBI_NOUTATI:
			r = x.get(limba, [])
			if not isinstance(r, list) or len(r) > MAX_RANDURI_VERSIUNE or \
					not all(isinstance(t, str) and len(t) <= MAX_SEMNE_NOUTATE for t in r):
				g.append("versiuni: %s are randurile %s rele (lista de cel mult %d texte de cel mult %d semne)" % (
					nume, limba, MAX_RANDURI_VERSIUNE, MAX_SEMNE_NOUTATE))
	return g


def versiuni_din_jurnal(cale, baza, versiune, limba=None):
	"""Noutatile versiunilor publicate pe baza aceasta, din jurnalul imaginii (data/jurnal-versiuni.json al comiterii
	construite: {"versiuni": [{"versiune", "data", "intrari": [{"fel", "ro", "en"}]}]}): versiunile mai noi decat baza,
	pana la versiunea actualizarii inclusiv, de la cea mai noua, ca [{versiune, data, ro: [...], en: [...]}], cel mult
	MAX_VERSIUNI (cele mai noi: receptorul lasa deoparte o lista mai lunga, iar de la 0.3.32 pe baza 0.3.0 ar fi mai
	multe). O intrare fara text in amandoua limbile e sarita (ca la receptor, Components/HdsJurnalVersiuni). ValueError
	cand jurnalul nu se citeste, nu are chiar versiunea actualizarii sau are o versiune de doua ori."""
	try:
		with open(cale, "r", encoding="utf-8") as f:
			d = json.load(f)
	except (OSError, ValueError) as e:
		raise ValueError("jurnalul versiunilor %s nu se citeste: %s" % (cale, e))
	brute = d.get("versiuni") if isinstance(d, dict) else None
	if not isinstance(brute, list):
		raise ValueError("jurnalul versiunilor %s nu are lista versiuni" % cale)
	rez = []
	vazute = set()
	for v in brute:
		nume = v.get("versiune") if isinstance(v, dict) else None
		if not isinstance(nume, str) or not _VERSIUNE_STARE.match(nume):
			continue
		if compara(nume, baza) <= 0 or compara(nume, versiune) > 0:
			continue
		if nume in vazute:
			raise ValueError("jurnalul versiunilor are versiunea %s de doua ori" % nume)
		vazute.add(nume)
		ro, en, traduse = [], [], []
		for x in v.get("intrari") or []:
			if not isinstance(x, dict):
				continue
			a, b = x.get("ro"), x.get("en")
			if isinstance(a, str) and a.strip() and isinstance(b, str) and b.strip():
				ro.append(a.strip())
				en.append(b.strip())
				text = x.get(limba) if limba else None
				traduse.append(text.strip() if isinstance(text, str) and text.strip() else b.strip())
		data = v.get("data") if isinstance(v.get("data"), str) else ""
		rez.append({"versiune": nume, "data": data, "ro": ro, "en": en})
		if limba:
			rez[-1][limba] = traduse
	rez.sort(key=cmp_to_key(lambda a, b: compara(b["versiune"], a["versiune"])))
	if not rez or rez[0]["versiune"] != versiune:
		raise ValueError("jurnalul versiunilor nu are versiunea %s (are %s)" % (versiune,
			", ".join(x["versiune"] for x in rez) or "numai versiuni de pana la baza %s" % baza))
	return rez[:MAX_VERSIUNI]


def scrie_noutati_limbi(dosar, jurnal, baza, versiune):
	"""Write content-addressed translations, with hashes carried in the signed state."""
	with open(jurnal, encoding='utf-8') as f:
		date = json.load(f)
	limbi = {k for v in date.get('versiuni', []) if isinstance(v, dict)
		for x in v.get('intrari', []) if isinstance(x, dict) for k in x
		if re.fullmatch(r'[a-z]{2,3}', k) and k not in ('ro', 'en', 'fel')}
	rez = {}
	for limba in sorted(limbi):
		versiuni = versiuni_din_jurnal(jurnal, baza, versiune, limba)
		corp = json.dumps({v['versiune']: v[limba] for v in versiuni},
			ensure_ascii=False, separators=(',', ':')).encode('utf-8')
		if len(corp) > 256 * 1024:
			raise ValueError('release notes too large: %s' % limba)
		sha = hashlib.sha256(corp).hexdigest()
		nume = 'noutati-%s.json' % sha
		with open(os.path.join(dosar, nume), 'wb') as f:
			f.write(corp)
		rez[limba] = {'fisier': nume, 'sha256': sha, 'marime': len(corp)}
	return rez


def verifica_noutati_limbi(dosar, stare):
	"""Verify every translation before signing or publishing the feed."""
	meta = stare.get('noutati_limbi', {})
	if not isinstance(meta, dict) or len(meta) > 100:
		return ['noutati_limbi: invalid language index']
	g = []
	for limba, x in meta.items():
		if not re.fullmatch(r'[a-z]{2,3}', limba) or not isinstance(x, dict):
			g.append('noutati_limbi: invalid entry')
			continue
		sha, marime = x.get('sha256'), x.get('marime')
		if not isinstance(sha, str) or not re.fullmatch(r'[0-9a-f]{64}', sha) or \
				not isinstance(marime, int) or isinstance(marime, bool) or not 0 < marime <= 256 * 1024 or \
				x.get('fisier') != 'noutati-%s.json' % sha:
			g.append('noutati_limbi: invalid metadata %s' % limba)
			continue
		try:
			with open(os.path.join(dosar, x['fisier']), 'rb') as f:
				corp = f.read(marime + 1)
			if len(corp) != marime or hashlib.sha256(corp).hexdigest() != sha:
				g.append('noutati_limbi: content mismatch %s' % limba)
		except OSError:
			g.append('noutati_limbi: missing file %s' % limba)
	return g


# ---------------------------------------------------------------- aduna

def _ce_e_nou(cale):
	if not cale:
		return []
	with open(cale, "r", encoding="utf-8") as f:
		randuri = [r.strip() for r in f.read().splitlines()]
	randuri = [r.lstrip("-*• ").strip() for r in randuri if r.strip()]
	if len(randuri) > MAX_CE_E_NOU:
		raise ValueError("Ce e nou are %d randuri (cel mult %d)" % (len(randuri), MAX_CE_E_NOU))
	for r in randuri:
		if len(r) > MAX_RAND_CE_E_NOU:
			raise ValueError("un rand din Ce e nou are %d semne (cel mult %d)" % (len(r), MAX_RAND_CE_E_NOU))
	return randuri


def aduna(a):
	"""Face dosarul feedului in a.iesire (care nu trebuie sa existe). Intoarce (stare, greseli)."""
	greseli = []
	if not _BAZA.match(a.baza):
		return None, ["baza %r" % a.baza]
	if a.actualizare < 1 or a.actualizare > 999:
		return None, ["actualizarea %r" % a.actualizare]
	if os.path.exists(a.iesire):
		return None, ["%s exista deja" % a.iesire]
	manifest = {}
	arhitecturi = set()
	for m in (a.manifest if isinstance(a.manifest, list) else [a.manifest]):
		for n, (arh, v) in citeste_manifest(m).items():
			arhitecturi.add(arh)
			if n not in manifest or compara(v, manifest[n][1]) < 0:
				manifest[n] = (arh, v)
	arhitecturi = sorted(arhitecturi)
	doar_drivere = bool(getattr(a, "doar_drivere", False))
	if doar_drivere and a.versiune != a.baza:
		return None, ["--doar-drivere: versiunea ramane a bazei (%s), nu %s" % (a.baza, a.versiune)]
	for sha, eticheta in ((a.imagine, "imagine"), (a.unelte, "unelte")):
		if sha and not _SHA.match(sha):
			greseli.append("comiterea %s %r" % (eticheta, sha))

	# pachetele actualizarii de dinainte (feed cumulativ), fara cele desfiintate; cheia e numele, iar de la baza 0.6.13
	# (nume, arhitectura): acelasi nume pentru mai multe masini ale bazei (vezi dupa_arhitectura)
	pe_arh = dupa_arhitectura(a.baza)
	revizie = bool(getattr(a, "revizie", False))
	if revizie and (a.anterioara or doar_drivere):
		return None, ["--revizie numai la prima actualizare a bazei, fara --doar-drivere"]

	def cheie(nume, arh):
		return (nume, arh) if pe_arh else nume

	pachete = {}
	scoase = []
	stare_veche = None
	if a.anterioara:
		with open(os.path.join(a.anterioara, NUME_STARE), "r", encoding="utf-8") as f:
			stare_veche = json.load(f)
		gv = verifica_dosar(a.anterioara)
		if gv:
			return None, ["actualizarea de dinainte: %s" % x for x in gv]
		if stare_veche.get("baza") != a.baza or stare_veche.get("actualizare") != a.actualizare - 1:
			return None, ["actualizarea de dinainte e %s/%s, astept %s/%d" % (stare_veche.get("baza"),
				stare_veche.get("actualizare"), a.baza, a.actualizare - 1)]
		if doar_drivere:
			gv = [] if versiunea_starii(stare_veche) == a.baza else ["--doar-drivere: actualizarea de dinainte are "
				"versiunea %s, nu pe a bazei" % versiunea_starii(stare_veche)]
		else:
			gv = verifica_versiunea(a.versiune, a.baza, versiunea_starii(stare_veche))
		if gv:
			return None, gv
		for p in stare_veche.get("pachete") or []:
			if desfiintat(p["nume"], a.versiune):
				scoase.append(p["nume"])
				continue
			pachete[cheie(p["nume"], p["arhitectura"])] = dict(p, cale=os.path.join(a.anterioara, p["arhitectura"],
				p["fisier"]))
	elif a.actualizare != 1:
		return None, ["actualizarea %d cere dosarul actualizarii %d (--anterioara): feedul e cumulativ" % (
			a.actualizare, a.actualizare - 1)]
	elif revizie:
		# --revizie: prima actualizare a unei baze >= 0.6.13 cu ACEEASI versiune (cod nou al aceleiasi versiuni, de pilda
		# actualizarea 13 pe SF8008/MINI 0.6.13); pachetele git trebuie oricum sa fie mai noi decat in imagine (mai jos)
		gv = [] if (a.versiune == a.baza and dupa_arhitectura(a.baza)) else [
			"--revizie: numai prima actualizare a unei baze de la %s, cu versiunea bazei (%s)" % (BAZA_DUPA_ARHITECTURA,
				a.baza)]
		if gv:
			return None, gv
	elif not doar_drivere:
		gv = verifica_versiunea(a.versiune, a.baza)
		if gv:
			return None, gv

	# noutatile pe versiuni, din jurnalul imaginii construite (construieste-pachete.sh il scoate din comiterea ei)
	versiuni = None
	if revizie and getattr(a, "jurnal", None):
		# --revizie: versiunea e a bazei, deci nu are noutati "de dupa baza"; ce e nou vine din --ce-e-nou
		return None, ["--revizie fara --jurnal: noutatile se dau cu --ce-e-nou"]
	if getattr(a, "jurnal", None):
		try:
			versiuni = versiuni_din_jurnal(a.jurnal, a.baza, a.versiune)
		except ValueError as e:
			return None, [str(e)]

	# pachetele noi
	for cale in a.ipk:
		try:
			campuri, _o, _t = control_ipk(cale)
		except (OSError, ValueError, EOFError, lzma.LZMAError, tarfile.TarError) as e:
			greseli.append("%s: %s" % (cale, e))
			continue
		nume, versiune, arh = campuri.get("Package", ""), campuri.get("Version", ""), campuri.get("Architecture", "")
		if not _NUME.match(nume) or not _VERSIUNE.match(versiune) or not _ARH.match(arh):
			greseli.append("%s: nume, versiune sau arhitectura rea" % os.path.basename(cale))
			continue
		if arh not in arhitecturi:
			greseli.append("%s: arhitectura %s nu e a imaginii (%s)" % (nume, arh, " ".join(arhitecturi)))
			continue
		motiv = driver_nou(nume, versiune, campuri.get("Depends", ""), manifest,
			dict((p["nume"], p["versiune"]) for p in pachete.values() if not pe_arh or p["arhitectura"] == arh))
		if motiv:
			greseli.append(motiv)
			continue
		al_imaginii = nume == 'enigma2' or nume.startswith('enigma2-hdsatelit') or \
			nume.startswith('hdsatelit-') or nume.startswith('enigma2-plugin-')
		if doar_drivere and _PV_GIT.match(versiune):
			greseli.append("%s %s: --doar-drivere nu primeste cod nou (pachet facut din git)" % (nume, versiune))
			continue
		if desfiintat(nume, a.versiune):
			greseli.append("%s: pachet desfiintat din %s (PACHETE_DESFIINTATE); nu mai intra in feed" % (nume,
				PACHETE_DESFIINTATE[nume]))
			continue
		m = _PV_GIT.match(versiune)
		# Only the packages built from this Enigma2 source carry the image version.
		# Other git recipes keep their upstream PV (for example tuxbox-common 1.0+git).
		if m and (nume == "enigma2-hdsatelit" or nume.startswith("enigma2-hdsatelit-")) and m.group(1) != a.versiune:
			greseli.append("%s %s nu poarta versiunea %s (PV = <versiune>+git...)" % (nume, versiune, a.versiune))
			continue
		if nume in manifest and compara(versiune, manifest[nume][1]) <= 0:
			greseli.append("%s %s nu e mai nou decat %s din imagine: opkg nu l-ar instala" % (nume, versiune,
				manifest[nume][1]))
			continue
		if not pe_arh and nume in pachete and pachete[nume]["arhitectura"] != arh:
			# pe bazele de dinainte de 0.6.13 receptorul alege pachetele planului din stare.json dupa nume
			# (HdsActualizari.pachete_semnate): acelasi nume pe doua masini ale aceleiasi baze (SF8008 si MINI) i-ar da
			# fisierul celeilalte masini
			greseli.append("%s: e deja in feed pentru %s, nu poate fi si pentru %s (receptorul il cauta dupa nume)" % (
				nume, pachete[nume]["arhitectura"], arh))
			continue
		k = cheie(nume, arh)
		if k in pachete and compara(versiune, pachete[k]["versiune"]) <= 0:
			greseli.append("%s %s nu e mai nou decat %s din actualizarea de dinainte" % (nume, versiune,
				pachete[k]["versiune"]))
			continue
		marime, md5, sha = sume(cale)
		pachete[k] = {"nume": nume, "versiune": versiune, "arhitectura": arh, "fisier": os.path.basename(cale),
			"marime": marime, "md5": md5, "sha256": sha, "in_imagine": nume in manifest,
			"depends": campuri.get("Depends", ""), "provides": campuri.get("Provides", ""), "cale": cale}
	if greseli:
		return None, greseli

	# Cititorii bazelor vechi au stare.json limitat la 256 KiB; pastreaza schema lor compacta.
	cu_dimensiuni = compara(a.baza, "0.7.4") >= 0
	# Recalculeaza inclusiv pachetele copiate dintr-un feed cumulativ fara metadate.
	for p in (pachete.values() if cu_dimensiuni else ()):
		try:
			p['instalare'] = marime_instalata_ipk(p['cale'])
			campuri = control_ipk(p['cale'])[0]
			p['depends'] = ', '.join(campuri[c] for c in ('Pre-Depends', 'Depends') if campuri.get(c))
			p['provides'] = campuri.get('Provides', '')
			p['recommends'] = campuri.get('Recommends', '')
		except (OSError, ValueError, EOFError, lzma.LZMAError, tarfile.TarError) as e:
			greseli.append('%s: data.tar nu se poate masura (%s)' % (p['nume'], e))
	if greseli:
		return None, greseli

	# dependintele: fiecare in imagine sau in feed, cu versiunea ceruta
	motive = []
	detalii = []
	disponibile = dict((n, v) for n, (_a, v) in manifest.items())
	# numele furnizate (Provides): ale imaginii, din status-ul ei (--furnizari, de la baza 0.6.13), si ale pachetelor din
	# feed; un nume furnizat satisface numai o dependinta fara versiune, ca la opkg
	furnizate = set()
	for cale_f in (getattr(a, "furnizari", None) or []):
		with open(cale_f, "r", encoding="utf-8", errors="replace") as f:
			furnizate.update(furnizari(f.read()))
	# de la baza 0.6.13, un pachet al unei masini (sf8008m) se sprijina numai pe pachetele din feed ale masinii lui sau
	# ale arhitecturilor comune tuturor manifestelor (all, procesorul); pe bazele vechi, dupa nume, ca pana acum
	comune = None
	for m in (a.manifest if isinstance(a.manifest, list) else [a.manifest]):
		arh_m = set(arh for arh, _v in citeste_manifest(m).values()) | {"all"}
		comune = arh_m if comune is None else comune & arh_m
	comune = comune or {"all"}

	def din_feed(p):
		rez = {}
		for q in pachete.values():
			if not pe_arh or q["arhitectura"] == p["arhitectura"] or q["arhitectura"] in comune or \
					p["arhitectura"] in comune:
				if q["nume"] not in rez or compara(q["versiune"], rez[q["nume"]]) > 0:
					rez[q["nume"]] = q["versiune"]
		return rez

	for q in pachete.values():
		prov = q.get("provides")
		if prov is None:
			prov = control_ipk(q["cale"])[0].get("Provides", "")
		furnizate.update(n for alt in dependinte(prov) for n, _o, _v in alt)
	for p in pachete.values():
		depends = p.get("depends")
		if depends is None:
			depends = control_ipk(p["cale"])[0].get("Depends", "")
		vazute = dict(disponibile)
		vazute.update(din_feed(p))
		for alternative in dependinte(depends):
			bun = False
			for nume, op, ver in alternative:
				if nume in vazute and (not op or satisface(vazute[nume], op, ver)):
					bun = True
					break
				if not op and nume in furnizate:
					bun = True
					break
			if not bun:
				text = " | ".join("%s%s" % (n, " (%s %s)" % (o, v) if o else "") for n, o, v in alternative)
				detalii.append("%s cere %s, care nu e in imaginea %s" % (p["nume"], text, a.baza))
	if detalii and "biblioteci" not in motive:
		motive.append("biblioteci")
	if a.imagine_noua:
		motive.append("alt-motiv")
		detalii.append(a.imagine_noua)

	# "ce_e_nou" ramane pentru receptoarele cu codul de dinainte de campul "versiuni": fisierul dat cu --ce-e-nou, altfel
	# randurile romanesti ale versiunii actualizarii din jurnal (aceleasi margini ca fisierul)
	ce_e_nou = _ce_e_nou(a.ce_e_nou)
	if not a.ce_e_nou and versiuni:
		ce_e_nou = list(versiuni[0]["ro"])
		if len(ce_e_nou) > MAX_CE_E_NOU or any(len(r) > MAX_RAND_CE_E_NOU for r in ce_e_nou):
			return None, ["Ce e nou din jurnal pentru %s trece de %d randuri sau de %d semne pe rand; da --ce-e-nou" % (
				a.versiune, MAX_CE_E_NOU, MAX_RAND_CE_E_NOU)]

	# dosarul
	parte = a.iesire + ".partial"
	if os.path.exists(parte):
		shutil.rmtree(parte)
	for arh in arhitecturi:
		os.makedirs(os.path.join(parte, arh))
	for p in pachete.values():
		shutil.copyfile(p["cale"], os.path.join(parte, p["arhitectura"], p["fisier"]))
	for arh in arhitecturi:
		scrie_index(os.path.join(parte, arh), a.index)

	acum = datetime.datetime.now(datetime.timezone.utc)
	stare = {
		"format": FORMAT,
		"baza": a.baza,
		"actualizare": a.actualizare,
		"versiune": a.versiune,
		"data": acum.strftime("%Y-%m-%d"),
		"masina": a.masina,
		"imagine_minima": a.imagine_minima or a.baza,
		"imagine_noua": bool(motive),
		"motive": motive,
		"detalii": detalii,
		"imagine_recomandata": "",
		"ce_e_nou": ce_e_nou,
		# pachetele care erau in actualizarea de dinainte si nu mai sunt (desfiintate); numai informatie
		"scoase": sorted(scoase),
		"arhitecturi": arhitecturi,
		"pachete": sorted(({"nume": p["nume"], "versiune": p["versiune"], "arhitectura": p["arhitectura"],
			"fisier": p["fisier"], "marime": p["marime"], "md5": p["md5"], "sha256": p["sha256"],
			"in_imagine": p["in_imagine"], **({"instalare": p['instalare'], 'depends': p['depends'],
			'provides': p['provides'], 'recommends': p['recommends']} if cu_dimensiuni else {})}
			for p in pachete.values()), key=lambda x: (x["nume"], x["arhitectura"])),
		"sursa": {"hdsatelit-image": a.imagine or "", "hdsatelit-unelte": a.unelte or "", "adresa": ""},
	}
	if versiuni is not None:
		# noutatile tuturor versiunilor de pe baza aceasta: receptorul arata pe cele mai noi decat a lui
		stare["versiuni"] = versiuni
		if getattr(a, "jurnal", None):
			stare["noutati_limbi"] = scrie_noutati_limbi(parte, a.jurnal, a.baza, a.versiune)
	# sha256 si marimea fiecarui Packages: semnatura lui stare.json le acopera si pe ele (lotul semnare-actualizari)
	stare["indexuri"] = indexuri(parte, arhitecturi)
	with open(os.path.join(parte, NUME_STARE), "w", encoding="utf-8", newline="\n") as f:
		json.dump(stare, f, ensure_ascii=False, indent=1, sort_keys=True)
		f.write("\n")
	g = verifica_dosar(parte)
	if g:
		return None, g
	scrie_md5(parte)
	os.rename(parte, a.iesire)
	return stare, []


def indexuri(dosar, arhitecturi):
	"""{arh: {"sha256", "marime"}} ale fiecarui <arh>/Packages din `dosar` (stare.json "indexuri"; receptorul compara
	cu ele listele descarcate de opkg update, Components/HdsActualizari.verifica_listele)"""
	rez = {}
	for arh in arhitecturi:
		marime, _md5, sha = sume(os.path.join(dosar, arh, "Packages"))
		rez[arh] = {"sha256": sha, "marime": marime}
	return rez


def scrie_md5(dosar):
	randuri = []
	for radacina, _d, fisiere in os.walk(dosar):
		for f in sorted(fisiere):
			if f == NUME_MD5:
				continue
			cale = os.path.join(radacina, f)
			rel = os.path.relpath(cale, dosar).replace(os.sep, "/")
			randuri.append("%s  %s" % (sume(cale)[1], rel))
	with open(os.path.join(dosar, NUME_MD5), "w", encoding="ascii", newline="\n") as f:
		f.write("\n".join(sorted(randuri, key=lambda r: r[34:])) + "\n")


def feed_gol(dosar, baza, arhitecturi, masina="viper4kv20"):
	"""Feedul gol al unei baze (canalul public inainte de lansare, canalul testerilor fara versiune de proba): index gol
	in fiecare arhitectura, stare.json cu actualizarea 0 si fara pachete. opkg update trece atunci fara eroare."""
	if not _BAZA.match(baza):
		raise ValueError("baza %r" % baza)
	for arh in arhitecturi:
		d = os.path.join(dosar, arh)
		os.makedirs(d, exist_ok=True)
		scrie_index(d)
	stare = {"format": FORMAT, "baza": baza, "actualizare": 0, "versiune": baza, "data": "", "masina": masina,
		"imagine_minima": baza, "imagine_noua": False, "motive": [], "detalii": [], "imagine_recomandata": "",
		"ce_e_nou": [], "scoase": [], "arhitecturi": sorted(arhitecturi), "pachete": [],
		"sursa": {"hdsatelit-image": "", "hdsatelit-unelte": "", "adresa": ""}}
	stare["indexuri"] = indexuri(dosar, sorted(arhitecturi))
	with open(os.path.join(dosar, NUME_STARE), "w", encoding="utf-8", newline="\n") as f:
		json.dump(stare, f, ensure_ascii=False, indent=1, sort_keys=True)
		f.write("\n")
	scrie_md5(dosar)
	return stare


def semnatura_cmd(args):
	"""comenzile cheie, semneaza si semnatura (semnare_feed.py, cer biblioteca cryptography)"""
	try:
		import semnare_feed as S
		inel = S.incarca_inel(args.inel) if args.inel else None
	except (ImportError, OSError, ValueError, SyntaxError) as e:
		print("GRESEALA: %s" % e)
		return 1
	if args.comanda == "cheie":
		mesaje, greseli = S.verifica_cheile(inel, args.privat)
		for x in mesaje:
			print(x)
		for x in greseli:
			print("GRESEALA: %s" % x)
		return 1 if greseli else 0
	g = verifica_dosar(args.dosar)
	if not g and args.comanda == "semneaza":
		try:
			ids, g = S.semneaza_dosar(args.dosar, args.privat, inel)
		except (ValueError, OSError) as e:
			g = [str(e)]
		else:
			print("semnat: %s cu %s; verificat cu %s" % (os.path.join(args.dosar, NUME_SEMNATURA), ", ".join(ids),
				"inelul de chei al imaginii" if inel is not None else "cheile publice din dosarul privat (imaginea nu are "
				"inel de chei)"))
			g += verifica_dosar(args.dosar)
	elif not g:
		g = S.verifica_dosar_semnat(args.dosar, inel, args.privat)
	for x in g:
		print("GRESEALA: %s" % x)
	if not g and args.comanda == "semnatura":
		print("semnatura buna (%s)" % ("inelul de chei al imaginii" if inel is not None else "cheile din dosarul privat"))
	return 1 if g else 0


def main(argv=None):
	p = argparse.ArgumentParser(description="dosarul de feed al unei actualizari prin pachete")
	sub = p.add_subparsers(dest="comanda")
	a = sub.add_parser("aduna")
	a.add_argument("--baza", required=True)
	a.add_argument("--versiune", required=True)
	a.add_argument("--actualizare", required=True, type=int)
	a.add_argument("--manifest", required=True, action="append")
	# status-ul opkg (sau un Packages) al imaginii bazei: numele furnizate (Provides), pe care manifestul nu le are
	a.add_argument("--furnizari", action="append", default=[])
	a.add_argument("--iesire", required=True)
	a.add_argument("--anterioara")
	a.add_argument("--index")
	a.add_argument("--imagine", default="")
	a.add_argument("--unelte", default="")
	a.add_argument("--ce-e-nou", dest="ce_e_nou")
	a.add_argument("--jurnal")
	a.add_argument("--imagine-minima", dest="imagine_minima", default="")
	a.add_argument("--imagine-noua", dest="imagine_noua", default="")
	a.add_argument("--masina", default="viper4kv20")
	a.add_argument("--doar-drivere", dest="doar_drivere", action="store_true")
	# prima actualizare a unei baze >= 0.6.13 cu versiunea bazei (cod nou al aceleiasi versiuni; PV git mai nou)
	a.add_argument("--revizie", action="store_true")
	a.add_argument("ipk", nargs="*")
	v = sub.add_parser("verifica")
	v.add_argument("dosar")
	ni = sub.add_parser("nume-interne")
	ni.add_argument("dosar")
	vv = sub.add_parser("versiune")
	vv.add_argument("--baza", required=True)
	vv.add_argument("--versiune", required=True)
	vv.add_argument("--anterioara")
	nn = sub.add_parser("noutati")
	nn.add_argument("--jurnal", required=True)
	nn.add_argument("--baza", required=True)
	nn.add_argument("--versiune", required=True)
	ff = sub.add_parser("forma")
	ff.add_argument("--versiune", required=True)
	ff.add_argument("--makefile", required=True)
	ff.add_argument("--cititor")
	s = sub.add_parser("strat")
	s.add_argument("--depozit", required=True)
	s.add_argument("--baza-unelte", dest="baza_unelte", required=True)
	s.add_argument("--unelte", required=True)
	s.add_argument("--manifest", required=True)
	s.add_argument("--strat", default="receptor/imagine-hdsatelit/oe-build/meta-local")
	s.add_argument("--sistem", default="", help="retetele de sistem ale actualizarii, despartite prin spatii")
	sr = sub.add_parser("sistem-retete")
	sr.add_argument("retete", nargs="*")
	si = sub.add_parser("sistem")
	si.add_argument("--pkgdata", required=True)
	si.add_argument("--deploy", required=True)
	si.add_argument("--manifest", required=True)
	si.add_argument("--anterioara")
	si.add_argument("--lista")
	si.add_argument("retete", nargs="+")
	for nume in ("cheie", "semneaza", "semnatura"):
		x = sub.add_parser(nume)
		if nume != "cheie":
			x.add_argument("dosar")
		x.add_argument("--inel")
		x.add_argument("--privat")
	args = p.parse_args(argv)
	if args.comanda in ("cheie", "semneaza", "semnatura"):
		return semnatura_cmd(args)
	if args.comanda == "sistem-retete":
		g = verifica_retete_sistem(args.retete)
		for x in g:
			print("GRESEALA: %s" % x)
		if not g:
			print("retetele de sistem pot veni prin actualizare: %s" % " ".join(args.retete))
		return 1 if g else 0
	if args.comanda == "sistem":
		try:
			cai, randuri, g = pachete_sistem(args.pkgdata, args.deploy, args.manifest, args.retete, args.anterioara)
		except (OSError, ValueError) as e:
			g = [str(e)]
			cai, randuri = [], []
		for x in randuri:
			print("  %s" % x)
		for x in g:
			print("GRESEALA: %s" % x)
		if g:
			return 1
		if args.lista:
			nou = args.lista + ".nou"
			with open(nou, "w", encoding="utf-8", newline="\n") as f:
				f.write("".join("%s\n" % c for c in cai))
			os.replace(nou, args.lista)
		print("%d pachete de sistem pentru feed%s" % (len(cai), " in %s" % args.lista if args.lista else ""))
		return 0
	if args.comanda == "strat":
		try:
			lasate, rele = strat(args.depozit, args.baza_unelte, args.unelte, args.manifest, args.strat,
				args.sistem.split())
		except (RuntimeError, OSError, ValueError) as e:
			print("GRESEALA: %s" % e)
			return 1
		for cale, motiv in lasate:
			if motiv.startswith("reteta de sistem"):
				print("schimbat in strat, intra in actualizare: %s (%s)" % (cale, motiv))
			else:
				print("ATENTIE: schimbat in strat, nu intra in actualizare: %s (%s)" % (cale, motiv))
		for st, cale in rele:
			print("GRESEALA: stratul s-a schimbat: %s %s" % (st, cale))
		if not rele:
			print("stratul bun pentru actualizare (%d schimbari lasate)" % len(lasate))
		return 1 if rele else 0
	if args.comanda == "aduna":
		stare, greseli = aduna(args)
		if greseli:
			for g in greseli:
				print("GRESEALA: %s" % g)
			return 1
		print("feed: %s (versiunea %s pe baza %s, actualizarea interna %d, %d pachete, imagine noua: %s)" % (args.iesire,
			stare["versiune"], stare["baza"], stare["actualizare"], len(stare["pachete"]), "da, " + ", ".join(stare["motive"])
			if stare["imagine_noua"] else "nu"))
		for d in stare["detalii"]:
			print("  %s" % d)
		for x in stare["pachete"]:
			print("  %s %s %s %d o md5 %s" % (x["arhitectura"], x["nume"], x["versiune"], x["marime"], x["md5"]))
		return 0
	if args.comanda == "versiune":
		anterioara = None
		if args.anterioara:
			with open(os.path.join(args.anterioara, NUME_STARE), "r", encoding="utf-8") as f:
				st = json.load(f)
			if st.get("baza") != args.baza:
				print("GRESEALA: actualizarea de dinainte e a bazei %s, nu %s" % (st.get("baza"), args.baza))
				return 1
			anterioara = versiunea_starii(st)
		g = verifica_versiunea(args.versiune, args.baza, anterioara)
		for x in g:
			print("GRESEALA: %s" % x)
		if not g:
			print("versiunea %s e buna pe baza %s%s" % (args.versiune, args.baza, "" if anterioara is None else
				" (dupa %s)" % anterioara))
		return 1 if g else 0
	if args.comanda == "noutati":
		try:
			v = versiuni_din_jurnal(args.jurnal, args.baza, args.versiune)
		except ValueError as e:
			print("GRESEALA: %s" % e)
			return 1
		g = verifica_versiuni({"baza": args.baza, "versiune": args.versiune, "versiuni": v})
		for x in g:
			print("GRESEALA: %s" % x)
		if g:
			return 1
		print("noutatile pe versiuni pentru stare.json (%d versiuni de dupa baza %s): %s" % (len(v), args.baza,
			", ".join("%s (%s, %d randuri)" % (x["versiune"], x["data"] or "?", len(x["ro"])) for x in v)))
		return 0
	if args.comanda == "forma":
		try:
			with open(args.makefile, "r", encoding="utf-8") as f:
				makefile_am = f.read()
			cititor = None
			if args.cititor:
				with open(args.cititor, "r", encoding="utf-8") as f:
					cititor = f.read()
		except (OSError, ValueError) as e:
			print("GRESEALA: %s" % e)
			return 1
		g = verifica_forma_imaginii(args.versiune, makefile_am, cititor)
		for x in g:
			print("GRESEALA: %s" % x)
		if not g:
			print("imaginea scrie si citeste /etc/image-version pentru versiunea %s (%d cifre)" % (args.versiune,
				16 if _VERSIUNE_SCURTA.match(args.versiune) else 19))
		return 1 if g else 0
	if args.comanda == "nume-interne":
		g = nume_interne_dosar(args.dosar)
		for x in g:
			print("GRESEALA: %s" % x)
		print("fara nume interne in pachete" if not g else "%d greseli" % len(g))
		return 1 if g else 0
	if args.comanda == "verifica":
		g = verifica_dosar(args.dosar)
		for x in g:
			print("GRESEALA: %s" % x)
		print("bun" if not g else "%d greseli" % len(g))
		return 1 if g else 0
	p.print_help()
	return 2


if __name__ == "__main__":
	sys.exit(main())
