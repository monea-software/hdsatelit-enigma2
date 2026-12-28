# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""inchise.py on a small image made up here, spoiled in one way at a time: every check must be seen failing.   py -3.12 -B proba-inchise.py"""
import contextlib
import io
import json
import os
import struct
import sys
import tarfile
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import inchise as I

sys.stdout.reconfigure(encoding="utf-8")
rez = [0, 0]


def e(ce, cond, spus=""):
	rez[not cond] += 1
	print("%s %s %s" % ("   ok" if cond else "WRONG", ce, "" if cond else spus))


def elf(*cere):
	"""a 32 bit ARM file with nothing but the names of the libraries it asks for"""
	siruri = b"\0" + b"".join(c.encode() + b"\0" for c in cere)
	din, k = b"", 1
	for c in cere:
		din += struct.pack("<iI", 1, k)
		k += len(c) + 1
	din += struct.pack("<iI", 5, 200) + struct.pack("<iI", 0, 0)
	cap = b"\x7fELF\1\1\1".ljust(16, b"\0") + struct.pack("<HHIIIIIHHHHHH", 3, 40, 1, 0, 52, 0, 0, 52, 32, 2, 0, 0, 0)
	la = 200 + len(siruri)
	seg = struct.pack("<8I", 1, 0, 0, 0, la + len(din), la + len(din), 5, 4096) + struct.pack("<8I", 2, la, la, la, len(din), len(din), 4, 4)
	return (cap + seg).ljust(200, b"\0") + siruri + din


# name: (licence in the list, its kind, License line of the package, {file: content})
def pachete():
	return {
		"libbuna1": ["MIT", "permisiva", "MIT", {"usr/lib/libbuna.so.1": elf()}],
		"program": ["GPL-2.0-only", "copyleft", "GPL-2.0-only", {"usr/bin/program": elf("libbuna.so.1") + b"program" * 20}],
		"placa-libs": ["LicenseRef-Proprietary", "inchisa", "LicenseRef-Proprietary", {"usr/lib/libplaca.so": elf() + b"placa" * 40, "usr/bin/placa": elf("libplaca.so")}],
		"wifi-fw": ["Firmware-x", "permisiva", "Firmware-x", {"lib/firmware/wifi.bin": b"w" * 100}],		# only the package itself says it is firmware
		"hdsatelit-fw": ["GPL-2.0-only AND Firmware-y", "copyleft", "GPL-2.0-only & Firmware-y", {"usr/lib/hds-fw": b"f" * 100}],		# our name, the firmware of others
		"hdsatelit-poze": ["CLOSED", "inchisa", "CLOSED", {"usr/share/poza.mvi": b"p" * 100}]}


def arhiva(cale, pac, in_plus={}, stare=None):
	f = dict(in_plus)
	for p, (_l, _c, lic, fis) in pac.items():
		f.update(fis)
		f[I.INFO + p + ".list"] = "".join("/%s\t0100755\n" % x for x in fis).encode()
		f[I.INFO + p + ".control"] = ("Package: %s\n%sArchitecture: all\n" % (p, "License: %s\n" % lic if lic is not None else "")).encode()
	f[I.STARE] = "".join("Package: %s\nStatus: install ok installed\n\n" % p for p in (stare or pac)).encode()
	f.setdefault(I.LISTA, json.dumps({"instalate": list(pac), "redenumite": {}, "componente": [{"nume": "placa", "clasa": "inchisa", "pachet": "placa-libs"}],
		"retete": [{"nume": p, "licente": [v[0]], "clasa": v[1], "pachete": [p]} for p, v in pac.items() if v[1]]}).encode())
	with tarfile.open(cale, "w") as t:
		for n, c in f.items():
			x = tarfile.TarInfo(n)
			x.size = len(c)
			t.addfile(x, io.BytesIO(c))


def cu(cale):
	"""(what it printed, the exit code or the result)"""
	o = io.StringIO()
	with contextlib.redirect_stdout(o), tarfile.open(cale) as t:
		try:
			return o, I.Inchise(t), 0
		except SystemExit as x:
			return o, None, x.code


with tempfile.TemporaryDirectory() as D:
	A, B = D + "/imagine.tar", D + "/arhiva.tar"
	arhiva(A, pachete())
	o, i, cod = cu(A)
	e("a good image is taken", cod == 0, o.getvalue())
	e("the closed ones and the firmware go, ours stay", i.pachete == {"placa-libs", "wifi-fw", "hdsatelit-fw"}, i.pachete)
	e("with all their files", {"usr/lib/libplaca.so", "usr/bin/placa", "lib/firmware/wifi.bin", "usr/lib/hds-fw"} <= i.fisiere and "usr/share/poza.mvi" not in i.fisiere, i.fisiere)

	for ce, strica, nume in (
			("a package without a recipe", lambda p: p["program"].__setitem__(1, ""), "program"),
			("a licence of an unknown kind", lambda p: p["program"].__setitem__(1, "necunoscuta"), "program"),
			("an empty licence in the list", lambda p: p["libbuna1"].__setitem__(0, " "), "libbuna1"),
			("a package without a License line", lambda p: p["libbuna1"].__setitem__(2, None), "libbuna1")):
		p = pachete()
		strica(p)
		arhiva(A, p)
		o, i, cod = cu(A)
		e(ce + ": it stops and says which", cod == 1 and nume in o.getvalue() and "STOPPED" in o.getvalue(), o.getvalue())

	arhiva(A, pachete())
	_o, i, _c = cu(A)
	bune = {p: v for p, v in pachete().items() if p not in i.pachete}
	lista = {I.LISTA: i.schimbate[I.LISTA]}

	def verifica(in_plus={}, stare=None, pac=bune, fara=()):
		p = {k: [v[0], v[1], v[2], {f: c for f, c in v[3].items() if f not in fara}] for k, v in pac.items()}
		arhiva(B, p, {**lista, **in_plus}, stare)
		o = io.StringIO()
		with contextlib.redirect_stdout(o):
			I.verifica(A, B)
		return [l for l in o.getvalue().splitlines() if l.startswith("WRONG")]

	e("the good archive passes all", verifica() == [], verifica())
	placa = pachete()["placa-libs"][3]["usr/lib/libplaca.so"]
	for ce, k, cuvant in (
			("a closed file left at its place", dict(in_plus={"usr/bin/placa": b"x" * 100}), "at the place"),
			("a closed file under another name", dict(in_plus={"usr/lib/altceva.dat": placa}), "with the content"),
			("a closed package still installed", dict(stare=list(bune) + ["placa-libs"]), "among the installed"),
			("a closed licence in a package", dict(pac={**bune, "nou": ["MIT", "permisiva", "CLOSED", {}]}, stare=list(bune)+["nou"]), "in the packages"),
			("a closed one in the list a person reads", dict(in_plus={I.LISTA: json.dumps({**json.loads(i.schimbate[I.LISTA]), "componente": [{"nume": "placa", "clasa": "inchisa"}]}).encode()}), "a person reads"),
			("a package in only one of the lists", dict(stare=list(bune)[1:]), "both lists"),
			("a kernel module", dict(in_plus={"lib/modules/4.4/x.ko": b"k" * 100}), "kernel module"),
			("a firmware file", dict(in_plus={"usr/lib/firmware/x.bin": b"k" * 100}), "no firmware"),
			("a library that is missing", dict(fara=("usr/lib/libbuna.so.1",)), "asked for and missing")):
		w = verifica(**k)
		e(ce + " is seen", any(cuvant in l for l in w), w)
print("%d of %d" % (rez[0], sum(rez)))
sys.exit(rez[1] > 0)
