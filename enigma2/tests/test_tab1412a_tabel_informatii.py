# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""TAB1412A (Eduard 14.12.2026): ecranele de informatii clare. Proba pe PC, fara enigma2:
- randurile de tabel ("  |# cap", "  | rand", "  |! problema", "  |? de urmarit") din Components/HdsInformatiiTabel;
- Memorie > diagnosticul memoriei flash ca TABEL (un rand pe mtd, cu numele partitiei), nu ca titluri;
- niciun titlu de sectiune fara randuri in textul flash (greseala din poza: fiecare rand era titlu);
- pe_pagini: o sectiune mica nu se rupe intre pagini, capul tabelului se repeta pe pagina urmatoare.
Rulare: py -3 -m pytest -q tests/test_tab1412a_tabel_informatii.py"""
import builtins
import importlib.util
import os
import sys
import tempfile
import unittest

AICI = os.path.dirname(os.path.abspath(__file__))
PY = os.path.join(os.path.dirname(AICI), "lib", "python")
if not hasattr(builtins, "_"):
	builtins._ = lambda t: t


def _incarca(nume, cale):
	spec = importlib.util.spec_from_file_location(nume, cale)
	m = importlib.util.module_from_spec(spec)
	sys.modules[nume] = m
	spec.loader.exec_module(m)
	return m


# Components ca pachet fals, ca `from Components import HdsInformatiiTabel` sa mearga si pe PC
if "Components" not in sys.modules:
	import types
	pachet = types.ModuleType("Components")
	pachet.__path__ = [os.path.join(PY, "Components")]
	sys.modules["Components"] = pachet
T = _incarca("Components.HdsInformatiiTabel", os.path.join(PY, "Components", "HdsInformatiiTabel.py"))
sys.modules["Components"].HdsInformatiiTabel = T
F = _incarca("Components.HdsFlashDiagnostic", os.path.join(PY, "Components", "HdsFlashDiagnostic.py"))

# Zgemma H8.2H Plus din poza lui Eduard: 9 partitii mtd (numele ca pe un receptor HiSilicon cu NAND)
PARTITII = [("mtd0", "boot", 4, 0, 0, 0), ("mtd1", "bootargs", 4, 0, 0, 0), ("mtd2", "baseparam", 4, 0, 0, 0),
	("mtd3", "pqparam", 4, 0, 0, 0), ("mtd4", "logo", 4, 0, 0, 0), ("mtd5", "deviceinfo", 4, 0, 0, 0),
	("mtd6", "softwareinfo", 12, 0, 0, 0), ("mtd7", "kernel", 96, 1, 0, 3), ("mtd8", "rootfs", 48, 0, 2, 0)]


def _sys(radacina, partitii=PARTITII, ubi=True):
	for nod, nume, blocuri, bad, ecc, corectati in partitii:
		d = os.path.join(radacina, "sys", "class", "mtd", nod)
		os.makedirs(d)
		for k, v in (("bad_blocks", bad), ("ecc_failures", ecc), ("corrected_bits", corectati),
				("size", blocuri * 131072), ("erasesize", 131072), ("numeraseregions", 0), ("name", nume)):
			with open(os.path.join(d, k), "w") as f:
				f.write("%s\n" % v)
	if ubi:
		d = os.path.join(radacina, "sys", "class", "ubi", "ubi0")
		os.makedirs(d)
		for k, v in (("bad_peb_count", 0), ("total_eraseblocks", 47), ("mtd_num", 8)):    # fara max_ec: lipseste
			with open(os.path.join(d, k), "w") as f:
				f.write("%s\n" % v)


class Formatul(unittest.TestCase):
	def test_randurile_de_tabel(self):
		text = "Titlu:\n" + "\n".join(T.aliniaza_tabel([T.rand_tabel(["Nume", "A", "B"], "cap"),
			T.rand_tabel(["x", "1", "2"]), T.rand_tabel(["y", "3", "4"], "rau"), T.rand_tabel(["z", "5", "6"], "atentie")]))
		s = T.sectiuni(text)
		self.assertEqual(len(s), 1)
		r = s[0]["randuri"]
		self.assertEqual([x["tabel"] for x in r], [["Nume", "A", "B"], ["x", "1", "2"], ["y", "3", "4"], ["z", "5", "6"]])
		self.assertEqual([x["fel"] for x in r], ["cap", "", "rau", "atentie"])
		# API-ul web pastreaza eticheta si valoarea
		self.assertEqual((r[1]["eticheta"], r[1]["valoare"]), ("x", "1 · 2"))
		self.assertEqual([x[0] for x in T.randuri(s)], ["titlu", "cap", "tr", "tr", "tr"])

	def test_latimile_acopera_randul(self):
		for n in (1, 2, 4, 5):
			self.assertEqual(sum(T.latimi_tabel(812, n)), 812)

	def test_linii_numai_intre_randuri(self):
		col = [("titlu", "T"), ("cap", ("a", "b"), "cap", 0, 1), ("tr", ("1", "2"), "", 0, 0),
			("tr", ("3", "4"), "", 0, 0), ("tr", ("", "5"), "", 1, 0)]
		self.assertEqual(T.linii_caseta(col), {3})


	def test_linie_deasupra_subtitlului_dupa_grup(self):
		col = [("titlu", "Discuri"), ("subtitlu", "WD"), ("rand", "Montat", "/a"), ("subtitlu", "SanDisk"),
			("rand", "Montat", "/b")]
		self.assertEqual(T.linii_caseta(col), {3})

class MemoriaFlash(unittest.TestCase):
	def setUp(self):
		self.dir = tempfile.mkdtemp(prefix="tab1412a-")
		_sys(self.dir)
		self.text = "\n".join(F.randuri(radacina=self.dir))

	def test_o_singura_sectiune_cu_tabel(self):
		s = T.sectiuni(self.text)
		self.assertEqual([x["titlu"] for x in s], ["Flash memory diagnostics"])
		tab = [r for r in s[0]["randuri"] if "tabel" in r]
		self.assertEqual(len(tab), 2 + len(PARTITII) + 1)      # doua capete, 9 mtd, un ubi
		self.assertEqual(tab[0]["fel"], "cap")
		self.assertEqual(tab[0]["tabel"], ["Partiții", "Bad blocks", "Uncorrectable ECC errors", "Bits corrected by ECC"])

	def test_randul_mtd_cu_nume_si_contoare(self):
		tab = [r for r in T.sectiuni(self.text)[0]["randuri"] if "tabel" in r]
		self.assertEqual(tab[1]["tabel"], ["mtd0 · boot", "0 / 4", "0", "0"])
		kernel = [r for r in tab if r["tabel"][0].startswith("mtd7")][0]
		self.assertEqual((kernel["tabel"], kernel["fel"]), (["mtd7 · kernel", "1 / 96", "0", "3"], "atentie"))
		rootfs = [r for r in tab if r["tabel"][0].startswith("mtd8")][0]
		self.assertEqual(rootfs["fel"], "rau")

	def test_ubi_contorul_lipsa_nu_e_zero(self):
		tab = [r for r in T.sectiuni(self.text)[0]["randuri"] if "tabel" in r]
		self.assertEqual(tab[-1]["tabel"], ["ubi0 · mtd8", "0", "47", "–"])

	def test_niciun_titlu_gol(self):
		for s in T.sectiuni(self.text):
			self.assertTrue(s["randuri"], s["titlu"])

	def test_fara_contoare(self):
		gol = tempfile.mkdtemp(prefix="tab1412a-gol-")
		s = T.sectiuni("\n".join(F.randuri(radacina=gol)))
		self.assertEqual(len(s), 1)
		self.assertEqual(len(s[0]["randuri"]), 1)

	def test_textul_brut_aliniat(self):
		cap = [l for l in self.text.split("\n") if l.startswith("  |")]
		# coloanele aliniate: al doilea "|" la acelasi loc pe toate randurile primului tabel
		poz = {l[4:].index("|") for l in cap[:1 + len(PARTITII)]}
		self.assertEqual(len(poz), 1, cap)


class Pagini(unittest.TestCase):
	def test_sectiunea_mica_nu_se_rupe(self):
		n = 10
		col = [("titlu", "A")] + [("rand", "e%d" % i, "v") for i in range(6)] + [("gol",), ("titlu", "B")] + \
			[("rand", "f%d" % i, "v") for i in range(4)]
		p = T.pe_pagini(col, n)
		# B (5 randuri) nu mai incape dupa A (8 randuri cu golul): trece intreaga pe pagina a doua
		self.assertEqual(p.index(("titlu", "B")), n)
		self.assertEqual(len(p), n + 5)

	def test_mutarea_nu_adauga_pagini(self):
		# 3 sectiuni mici care, mutate intregi, ar cere o pagina in plus: raman rupte, cu titlul repetat
		n = 9
		col = []
		for t in "ABC":
			col += [("titlu", t)] + [("rand", t + str(i), "v") for i in range(4)] + [("gol",)]
		col.pop()
		p = T.pe_pagini(col, n)
		self.assertEqual((len(p) + n - 1) // n, 2)

	def test_sectiunea_mare_continua_cu_titlul(self):
		n = 10
		col = [("titlu", "A")] + [("rand", "e%d" % i, "v") for i in range(3)] + [("gol",), ("titlu", "B")] + \
			[("rand", "f%d" % i, "v") for i in range(12)]
		p = T.pe_pagini(col, n)
		self.assertEqual(p.index(("titlu", "B")), 5)
		self.assertEqual(p[n], ("titlu", "B"))

	def test_capul_tabelului_se_repeta(self):
		n = 8
		cap = ("cap", ("Nume", "A"), "cap", 0, 1)
		col = [("titlu", "Flash")] + [cap] + [("tr", ("mtd%d" % i, "0"), "", 0, 0) for i in range(12)]
		p = T.pe_pagini(col, n)
		self.assertEqual(p[n:n + 2], [("titlu", "Flash"), cap])
		self.assertEqual(sum(1 for r in p if r[0] == "tr"), 12)

	def test_capul_nu_ramane_singur_jos(self):
		n = 8
		cap = ("cap", ("Nume", "A"), "cap", 0, 1)
		col = [("titlu", "Flash")] + [("rand", "e%d" % i, "v") for i in range(6)] + [cap] + \
			[("tr", ("mtd%d" % i, "0"), "", 0, 0) for i in range(3)]
		p = T.pe_pagini(col, n)
		self.assertNotEqual(p[n - 1], cap)
		self.assertIn(cap, p[n:])


class Coloane(unittest.TestCase):
	def test_variantele_nu_rup_sectiuni(self):
		text = "A:\n  x:  1\n\nB:\n  y:  2\n  z:  3\n\nC:\n  w:  4\n"
		v = T.variante_coloane(T.sectiuni(text))
		self.assertEqual(v[0], T.coloane(T.sectiuni(text), 2))
		for c1, c2 in v:
			self.assertEqual(c2[0][0], "titlu")
			self.assertNotEqual(c1[-1][0], "gol")
		self.assertEqual(len(v), 2)


if __name__ == "__main__":
	unittest.main()
