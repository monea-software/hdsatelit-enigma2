# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""RST0812A (08.12.2026), numai pe spark (Galaxy Innovations S 8120, radacina JFFS2 de 119 MiB): enigma2 cu mai putin Python pe flash.

Ruleaza in do_install DUPA hds-pyc-pornire.py, care pune langa fiecare X.py un X.pyc (TIMESTAMP, optimize=1, data = epoca).
Pe receptor Python e peticit de OE-Alliance (use-legacy-path-for-pycs.patch): cache-ul lui X.py este chiar X.pyc de langa el
(nu __pycache__); fara X.py, X.pyc se incarca singur (sourceless).

1. Modulele care nu sunt cerute dupa cale raman numai cu bytecode: X.py sters, X.pyc refacut cu optimize=2 (fara docstringuri;
   aserturile lipseau deja cu optimize=1) si UNCHECKED_HASH (nu mai are sursa de comparat).
2. Modulele cerute dupa cale isi pastreaza X.py; X.pyc se reface cu optimize=1 si CHECKED_HASH (suma sursei in antet), nu
   TIMESTAMP: imaginea spark se face cu mkfs.jffs2 --faketime, care pune data 0 la toate fisierele, deci un antet cu data
   epocii n-ar mai fi valid pe receptor, iar Python ar recompila si ar rescrie pe flash, la primul import, fiecare modul
   pastrat. Cu suma, cache-ul ramane bun oricare ar fi datele, iar o sursa schimbata pe receptor se vede si se recompileaza.
3. Totul se compileaza cu -X no_debug_ranges: fara coloanele din urmele erorilor (semnele ^^^^), restul codului identic;
   bytecode-ul enigma2 scade cu ~22% (masurat pe sursele 0.8.0: 19,33 -> 14,98 MiB comprimat).

Cine e „cerut dupa cale” se cauta in ce se INSTALEAZA (dosarul D), nu in surse: comentariile din .cpp/.h nu ajung in pachet.
  - in *.py: siruri "X.py"/'X.py' pe randuri care nu sunt comentarii, si _langa("X") (HdsImagineOnline incarca X.py dupa cale);
  - in programele ELF (enigma2): sirurile tiparibile care contin X.py (ex. mytest.py);
  - in scripturi (#! la inceput sau .sh: enigma2.sh, hds-raport.sh ...): randurile care nu incep cu #; nu in datele text
    (jurnal-versiuni.json, licentele), unde numele apar numai ca text;
  - modulele care isi intorc singure calea X.pyc in X.py (os.path.abspath(__file__) si endswith(".pyc") in acelasi fisier,
    ca HdsVpn._caleScript pentru scripturile lui openvpn/openconnect/ppp);
  - numele date in plus pe linia de comanda: din alte pachete (HdsLimbiFeed.py din pkg_postinst, HdsParteaDoua.py din
    hdsatelit-partea-doua).
Folosire: python3 -X no_debug_ranges hds-py-numai-pyc.py <D> <dosarul python, ex. /usr/lib/enigma2/python> <SOURCE_DATE_EPOCH> [nume.py ...]
"""
import os
import py_compile
import re
import sys

D, PYDIR, EPOCA = sys.argv[1], sys.argv[2], int(sys.argv[3])
pastrate = set(sys.argv[4:]) | {"mytest.py"}

# fara -X no_debug_ranges compilatele ar iesi cu ~22% mai mari si radacina n-ar mai incapea: se opreste aici, nu pe flash
_proba = compile("a = 1\n", "proba", "exec")
if any(p[2] is not None for p in _proba.co_positions()):
	sys.exit("hds-py-numai-pyc: ruleaza cu python3 -X no_debug_ranges")

RX_PY = re.compile(r"([A-Za-z0-9_]+\.py)[\"']")
RX_LANGA = re.compile(r"_langa\(\s*[\"']([A-Za-z0-9_]+)[\"']")
RX_ORICE = re.compile(rb"\b([A-Za-z0-9_]+\.py)\b")
RX_SIRURI = re.compile(rb"[\x20-\x7e]{4,}")
RX_PROPRIU = re.compile(r"abspath\(__file__\)")
RX_PYC = re.compile(r"endswith\(\(?[\"']\.pyc")
for rad, dosare, fisiere in os.walk(D):
	for f in fisiere:
		cale = os.path.join(rad, f)
		if os.path.islink(cale) or not os.path.isfile(cale) or f.endswith((".pyc", ".pyo")):
			continue
		if f.endswith(".py"):
			text = open(cale, encoding="utf-8", errors="replace").read()
			if RX_PROPRIU.search(text) and RX_PYC.search(text):
				pastrate.add(f)
			for rand in text.splitlines():
				if rand.lstrip().startswith("#"):
					continue
				pastrate.update(RX_PY.findall(rand))
				pastrate.update(n + ".py" for n in RX_LANGA.findall(rand))
			continue
		with open(cale, "rb") as fi:
			date = fi.read()
		if date[:4] == b"\x7fELF":
			for sir in RX_SIRURI.findall(date):
				pastrate.update(n.decode() for n in RX_ORICE.findall(sir))
		elif (date[:2] == b"#!" or f.endswith(".sh")) and b"\0" not in date[:8192]:
			for rand in date.splitlines():
				if not rand.lstrip().startswith(b"#"):
					pastrate.update(n.decode() for n in RX_ORICE.findall(rand))

radacina = os.path.join(D, PYDIR.lstrip("/"))
sterse = ramase = 0
for rad, dosare, fisiere in os.walk(radacina):
	for f in sorted(fisiere):
		if not f.endswith(".py"):
			continue
		sursa = os.path.join(rad, f)
		if not os.path.exists(sursa + "c"):
			continue
		tinta = "/" + os.path.relpath(sursa, D).replace(os.sep, "/")
		if f in pastrate:
			py_compile.compile(sursa, cfile=sursa + "c", dfile=tinta, doraise=True, optimize=1,
				invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH)
			os.utime(sursa + "c", (EPOCA, EPOCA))
			ramase += 1
			continue
		py_compile.compile(sursa, cfile=sursa + "c", dfile=tinta, doraise=True, optimize=2,
			invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
		os.utime(sursa + "c", (EPOCA, EPOCA))
		os.unlink(sursa)
		sterse += 1
print("hds-py-numai-pyc: %d module numai cu bytecode (optimize=2), %d raman cu sursa (cache CHECKED_HASH); %d nume cerute dupa cale; "
	"fara coloane (no_debug_ranges)" % (sterse, ramase, len(pastrate)))
print("hds-py-numai-pyc: cu sursa: " + " ".join(sorted(pastrate)))
