# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""LNX3112A, 31.12.2026: the tuners of a computer in the tuner list (Components/HdsTunerePC.textNimSockets), and which device has them.   py -3.12 teste/test_lnx3112a_calculator.py"""
import os, re, sys
IMG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(IMG, "lib", "python"))
from Components import HdsTunerePC as T

S2, TOATE = [5, 6], [1, 18, 3, 16, 5, 6]


def test_tipurile():
	assert T.tipuriTuner(S2) == ["DVB-S2"] and T.tipuriTuner([5]) == ["DVB-S"] and T.tipuriTuner([3, 16]) == ["DVB-T"] and T.tipuriTuner([1, 3]) == ["DVB-C/T"] and T.tipuriTuner([1]) == ["DVB-C"]
	assert T.tipuriTuner(TOATE) == ["DVB-S2", "DVB-C/T"] and T.tipuriTuner([11, 2]) == ["ATSC"] and T.tipuriTuner([8]) == []
	assert T.tipuriTuner([], T.FEL_S2) == ["DVB-S2"] and T.tipuriTuner([], T.FEL_T2) == ["DVB-T"] and T.tipuriTuner([]) == []


def test_randurile():
	"""Two cards (each with a frontend0), a stick on adapter 10 and a frontend that cannot be opened: numbered as eDVBAdapterLinux::scanDevices does."""
	vechi = T.tunereDvb
	T.tunereDvb = lambda rad="/": [(0, 0, "/sys/devices/pci0000:00/0000:00:1c.0/0000:03:00.0"), (0, 1, "/x"), (1, 0, "/sys/devices/pci0000:00/0000:00:1c.0/0000:04:00.0"), (10, 0, "/sys/devices/pci0000:00/0000:00:14.0/usb1/1-2")]
	try:
		sis, mul = {(0, 0): S2, (0, 1): [], (1, 0): TOATE, (10, 0): [3, 16]}, {(1, 0)}
		text = T.textNimSockets(sisteme=lambda f, a: sis[a, f], multistream=lambda f, a: (a, f) in mul, info=lambda a, f, rad: (("STV090x Multistandard", T.FEL_S2) if (a, f) != (0, 1) else ("", "")))
	finally:
		T.tunereDvb = vechi
	parti = re.split(r"NIM Socket \d+:\n", text)[1:]
	assert len(parti) == 4 and [int(x) for x in re.findall(r"NIM Socket (\d+)", text)] == [0, 1, 2, 3], text
	assert parti[0] == "\tType: DVB-S2\n\tName: STV090x Multistandard\n\tFrontend_Device: 0\n\tMultistream: no\n", parti[0]
	assert parti[1] == "\tempty\n"
	assert "Frontend_Device: 2" in parti[2] and "Mode 0: DVB-S2" in parti[2] and "Mode 1: DVB-C/T" in parti[2] and "Multistream: yes" in parti[2]
	assert "Type: DVB-T\n" in parti[3] and "(USB)" in parti[3] and "Frontend_Device: 3" in parti[3] and "Multistream" not in parti[3]


def test_puntile_nu_sunt_tunere():
	"""The report from LinuxSat, 30.12: one SAA7160 card, "4 tuners": the three PCIe bridges above it were counted too; the same with the USB controller above a stick."""
	punti = {"p/0000:00:01.3": ("pci", "1022", "1634"), "p/0000:00:01.3/0000:03:00.2": ("pci", "1022", "43c6"), "p/0000:00:01.3/0000:03:00.2/0000:04:00.0": ("pci", "1022", "43c7"),
		"p/0000:00:01.3/0000:03:00.2/0000:04:00.0/0000:05:00.0": ("pci", "1131", "7160"), "p/0000:00:14.0": ("pci", "8086", "a36d"), "p/0000:00:14.0/usb1/1-2": ("usb", "0b48", "300d")}
	dev = lambda bus: [{"magistrala": bus, "adresa": os.path.basename(c), "cale": c, "id": "%s:%s" % (v, d), "sub": "", "clasa": "", "driver": "x", "nume": "", "usbfs": False} for c, (b, v, d) in punti.items() if b == bus]
	vechi = T.placiPci, T.placiUsb, T.tunereDvb
	T.placiPci, T.placiUsb = lambda rad: dev("pci"), lambda rad: dev("usb")
	T.tunereDvb = lambda rad="/": [(0, 0, "p/0000:00:01.3/0000:03:00.2/0000:04:00.0/0000:05:00.0"), (1, 0, "p/0000:00:14.0/usb1/1-2/1-2:1.0")]
	try:
		rez = T.gaseste("/", info=lambda a, f, rad: ("STV090x", T.FEL_S2), jurnal="")
	finally:
		T.placiPci, T.placiUsb, T.tunereDvb = vechi
	assert [(p["id"], p["tunere"], p["stare"]) for p in rez] == [("1131:7160", ["adapter0/frontend0"], T.STARE_MERGE), ("0b48:300d", ["adapter1/frontend0"], T.STARE_MERGE)], rez


def test_ordinea_numerica():
	"""dvb10 comes after dvb2, as enigma2 counts them."""
	vechi = os.listdir, os.path.isdir
	os.listdir, os.path.isdir = lambda c: ["dvb10.frontend0", "dvb2.frontend0", "dvb0.demux0", "dvb0.frontend1", "dvb0.frontend0"], lambda c: True
	try:
		assert [(a, f) for a, f, _c in T.tunereDvb()] == [(0, 0), (0, 1), (2, 0), (10, 0)]
	finally:
		os.listdir, os.path.isdir = vechi


def test_numarul_cu_patru_parti():
	"""HD Satelit Linux 0.8.2.3 called itself 0.8.2 (the row version= has three digits) on the screen, on the web page and in reports."""
	import tempfile
	from Components import HdsResursePC as P
	vechi = os.environ.get("HDS_PC")
	try:
		with tempfile.TemporaryDirectory() as t:
			c = t + "/image-version"
			for text, pc, asteptat in (("version=0082202612311130\nimageversion=0.8.2.3\n", "1", "0.8.2.3"), ("imageversion=0.8.2\n", "1", ""), ("imageversion=0.8.2.3\n", "", ""), ("imageversion=0.8.2.x\n", "1", "")):
				open(c, "w").write(text); os.environ["HDS_PC"] = pc
				assert P.versiunePC(c) == asteptat, (text, pc)
			os.environ["HDS_PC"] = "1"; assert P.versiunePC(t + "/nu-e") == ""
	finally:
		os.environ.pop("HDS_PC") if vechi is None else os.environ.__setitem__("HDS_PC", vechi)


def test_lista_din_web():
	"""The web page, the report and the assistance read /proc/bus/nim_sockets on their own and showed no tuner on a computer; a receiver keeps exactly its text."""
	from Components import HdsTunerePC as T
	vechi = T.sistemPC, T.textNimSockets
	try:
		T.textNimSockets = lambda rad="/": "NIM Socket 0:\n\tType: DVB-S2\n"
		T.sistemPC = lambda *a: "linux"
		assert T.nimSocketsSauPC("").startswith("NIM Socket 0:") and T.nimSocketsSauPC("abc") == "abc"
		T.sistemPC = lambda *a: ""
		assert T.nimSocketsSauPC("") == ""
	finally:
		T.sistemPC, T.textNimSockets = vechi


def test_ecranul_de_pornire():
	"""Before the language was chosen the start screen of HD Satelit OS wrote "Enigma2 pornește..." and 0.8.2; a receiver keeps what it had."""
	from Components import HdsResursePC as P, HdsSemnaturaPornire as S
	vechi = P.pePC, P.versiunePC, S.limbaSetari, S.versiuneImagine
	try:
		S.limbaSetari, S.versiuneImagine = (lambda cale=None: ""), (lambda cale=None: "0.8.2")
		P.pePC, P.versiunePC = (lambda: True), (lambda *a: "0.8.2.3")
		assert S.textColt(dosar="/nu-e") == "Enigma2 is starting..." and S.textSemnatura().startswith("HD Satelit 0.8.2.3 ")
		P.pePC, P.versiunePC = (lambda: False), (lambda *a: "")
		assert S.textColt(dosar="/nu-e") == S.TEXT_COLT and S.textSemnatura().startswith("HD Satelit 0.8.2 ")
	finally:
		P.pePC, P.versiunePC, S.limbaSetari, S.versiuneImagine = vechi


if __name__ == "__main__":
	cazute = 0
	for nume, f in [(n, f) for n, f in list(globals().items()) if n.startswith("test_") and callable(f)]:
		try:
			f(); print("BUN  ", nume)
		except BaseException as e:
			cazute += 1; print("CADE ", nume, "%s: %s" % (type(e).__name__, str(e)[:400]))
	print("%d cazute" % cazute); sys.exit(1 if cazute else 0)
