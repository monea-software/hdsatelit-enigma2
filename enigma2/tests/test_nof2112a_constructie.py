# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""NOF2112A: "Construcție neoficială" for images built by someone else from the public source (Components/About.py).

- constructieOficiala: ours (True), someone else's (False), missing/unreadable image-version or no image rules (None);
- the About screen (Screens/Information.py, also the web page /information/about) and Screens/About.py, with and without it;
- the first row of the assistance "info"; the translations in every language.
Run: py -3 -m unittest tests.test_nof2112a_constructie   (PC, without enigma2)"""
import builtins
import glob
import importlib.util
import os
import re
import sys
import tempfile
import types
import unittest
from unittest import mock

RAD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = os.path.join(RAD, "lib", "python")
builtins.__dict__.setdefault("_", lambda t: t)

TITLU = "Construcție neoficială"
TEXT = "Făcută de altcineva din codul nostru public. Imaginea oficială e pe stb.hdsatelit.com"
IV = ("version=0082202612211200\ncreator=HD Satelit\nimagename=HD Satelit\nimageversion=0.8.2\nimagebuild=20261224\n"
	"date=20261224101010\ndistro=hdsatelit\nbox_type=h8\nurl=https://hdsatelit.com\n")


class _Orice(types.ModuleType):
	"""enigma2 modules missing on a PC: any name is a class that accepts anything"""
	__path__ = []

	def __getattr__(self, nume):
		if nume.startswith("__"):
			raise AttributeError(nume)
		clasa = type(nume, (object,), {"__init__": lambda self, *a, **k: None, "__call__": lambda self, *a, **k: None,
			"__getattr__": lambda self, n: (lambda *a, **k: None)})
		setattr(self, nume, clasa)
		return clasa


def _incarca(nume, cale):
	spec = importlib.util.spec_from_file_location(nume, os.path.join(PY, *cale.split("/")))
	m = importlib.util.module_from_spec(spec)
	sys.modules[nume] = m
	spec.loader.exec_module(m)
	return m


class Baza(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls._vechi = dict(sys.modules)
		componente = types.ModuleType("Components")
		componente.__path__ = [os.path.join(PY, "Components")]
		sys.modules["Components"] = componente
		cls.A = _incarca("Components.About", "Components/About.py")

	@classmethod
	def tearDownClass(cls):
		sys.modules.clear()
		sys.modules.update(cls._vechi)

	def setUp(self):
		t = tempfile.TemporaryDirectory()
		self.addCleanup(t.cleanup)
		self.d = t.name
		self.reguli = self.scrie("hdsatelit-model", "model=Test\n")
		self.noastra = self.scrie("oficiala", IV + "constructie=oficiala\n")
		self.straina = self.scrie("neoficiala", IV)

	def scrie(self, nume, text):
		cale = os.path.join(self.d, nume)
		with open(cale, "w", encoding="utf-8", newline="\n") as f:
			f.write(text)
		return cale

	def ca_pe_receptor(self, image_version):
		"""about as on a receiver whose /etc/image-version is this file"""
		orig = self.A.About.textConstructie
		return mock.patch.object(self.A.About, "textConstructie",
			lambda s, iv=None, reguli=None: orig(s, image_version, self.reguli))


class Functia(Baza):
	def test_cele_trei_cazuri(self):
		f = self.A.about.constructieOficiala
		self.assertIs(f(self.noastra, self.reguli), True)
		self.assertIs(f(self.straina, self.reguli), False)
		self.assertIs(f(os.path.join(self.d, "lipsa"), self.reguli), None)
		self.assertIs(f(self.d, self.reguli), None)
		self.assertIs(f(self.scrie("gol", ""), self.reguli), None)
		self.assertIs(f(self.scrie("stricat", "\x00\x01 version\n"), self.reguli), None)

	def test_fara_regulile_imaginii_nu_se_spune_nimic(self):
		"""HD Satelit Windows / Linux and the emulator: installed without the image recipe, so without the row and the rules"""
		self.assertIs(self.A.about.constructieOficiala(self.straina, os.path.join(self.d, "fara")), None)

	def test_textul(self):
		self.assertEqual(self.A.about.textConstructie(self.straina, self.reguli), (TITLU, TEXT))
		self.assertIsNone(self.A.about.textConstructie(self.noastra, self.reguli))
		self.assertIsNone(self.A.about.textConstructie(os.path.join(self.d, "lipsa"), self.reguli))

	def test_versiunea_se_citeste_la_fel(self):
		for cale in (self.noastra, self.straina):
			with mock.patch.object(self.A, "resolveFilename", lambda s, n, c=cale: c):
				self.assertEqual(self.A.about.getImageVersionString(), "0.8.2 2026-12-21")


class Ecranele(Baza):
	def setUp(self):
		super().setUp()
		vechi = dict(sys.modules)
		self.addCleanup(lambda: (sys.modules.clear(), sys.modules.update(vechi)))
		if not hasattr(os, "uname"):
			p = mock.patch.object(os, "uname", lambda: types.SimpleNamespace(machine="armv7l", release="4.4.35"), create=True)
			p.start()
			self.addCleanup(p.stop)

	def _falseaza(self, cale, fara=()):
		"""every enigma2 module imported at the top of the screen becomes a stand-in, except the ones under test; the imports
		inside populate() take the real module or fail there, where the screen handles it"""
		with open(os.path.join(PY, *cale.split("/")), encoding="utf-8") as f:
			text = f.read()
		for m in re.finditer(r"^(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))", text, re.M):
			nume = m.group(1) or m.group(2)
			if nume.startswith("."):
				nume = "Screens" + nume
			if nume.split(".")[0] in ("Components", "Screens", "Tools", "enigma", "skin", "ServiceReference", "Plugins") and nume not in fara:
				parti = nume.split(".")
				for i in range(1, len(parti) + 1):
					n = ".".join(parti[:i])
					if n not in ("Components",) and n not in fara:
						sys.modules.setdefault(n, _Orice(n))

	def despre(self, image_version):
		self._falseaza("Screens/Information.py", ("Components.About", "Components.HdsInformatiiTabel"))
		sys.modules["Components.HdsInformatiiTabel"] = T = _incarca("Components.HdsInformatiiTabel", "Components/HdsInformatiiTabel.py")
		sys.modules["Components"].HdsInformatiiTabel = T
		I = _incarca("Screens.Information", "Screens/Information.py")
		# the same way as the web page (HdsWebControl/informatii_web._textEcran)
		ecran = type("E", (dict,), {"WEB": True})()
		ecran["text"] = types.SimpleNamespace(text="")
		ecran["text"].setText = lambda t: setattr(ecran["text"], "text", t)
		with self.ca_pe_receptor(image_version):
			I.HdsAbout.populate(ecran)
		return ecran["text"].text, T

	def test_despre_tv_si_web(self):
		text, T = self.despre(self.straina)
		randuri = text.split("\n")
		i = [n for n, r in enumerate(randuri) if TITLU in r]
		self.assertEqual(len(i), 1)
		self.assertIn("Versiune HD Satelit", randuri[i[0] - 1])
		# in the table: label and value, the value broken into rows (never cut with "…") in a narrow column
		self.assertIn(("rand", TITLU, TEXT), T.randuri(T.sectiuni(text)))
		bucati = T.rupt_pereche(TITLU, TEXT, 260, 420, ("HdsCond", 28), ("HdsCond", 28))
		self.assertGreater(len(bucati), 1)
		self.assertEqual(" ".join(v.strip() for _e, v in bucati if v), TEXT)
		self.assertEqual(" ".join(e.strip() for e, _v in bucati if e), TITLU)

	def test_despre_la_ale_noastre_nimic_in_plus(self):
		noastra, _T = self.despre(self.noastra)
		straina, _T = self.despre(self.straina)
		self.assertNotIn(TITLU, noastra)
		# the first section only: the temperatures below are read again every time
		prima = [t.split("\n\n")[0].split("\n") for t in (noastra, straina)]
		self.assertEqual([r for r in prima[1] if TITLU not in r], prima[0])

	def test_ecranul_about(self):
		self._falseaza("Screens/About.py", ("Components.About",))
		sys.modules["Screens"].__path__ = [os.path.join(PY, "Screens")]
		E = _incarca("Screens.About", "Screens/About.py")
		vazut = {}

		class Ecran(E.About):
			def __setitem__(self, cheie, valoare):
				vazut[cheie] = valoare

			def __getitem__(self, cheie):
				return vazut[cheie]

			def setTitle(self, t):
				pass
		E.ScrollLabel = lambda text: types.SimpleNamespace(text=text, setText=lambda t: None)
		E.nimmanager = types.SimpleNamespace(nimList=lambda: [])
		E.harddiskmanager = types.SimpleNamespace(HDDList=lambda: [])
		E.getFPVersion = lambda: None
		rez = {}
		for nume, cale in (("noastra", self.noastra), ("straina", self.straina)):
			with self.ca_pe_receptor(cale), mock.patch.object(self.A.About, "getStorageInfo", lambda s, d: (3, 2, 1)):
				Ecran(None)
			rez[nume] = vazut["AboutScrollLabel"].text.split("\n")
		self.assertIn("  %s: %s" % (TITLU, TEXT), rez["straina"])
		self.assertEqual([r for r in rez["straina"] if TITLU not in r], rez["noastra"])

	def test_op_info(self):
		B = _incarca("Components.HdsAsistentaBroker", "Components/HdsAsistentaBroker.py")
		with mock.patch.object(B, "_ruleaza", lambda *a, **k: (0, "")), mock.patch.object(B, "_ceas", lambda c: ""), \
				mock.patch.object(B, "_temperaturi", lambda c: ""), mock.patch.object(B, "textActualizari", lambda: "Actualizari"):
			def info(cale):
				return B.op_info({"image_version": cale, "reguli_model": self.reguli}, []).text
			self.assertEqual(info(self.straina).split("\n")[0], "%s. %s" % (TITLU, TEXT))
			self.assertEqual(info(self.noastra).split("\n")[0], "Actualizari")
			self.assertIn("constructie=oficiala", info(self.noastra))
			self.assertNotIn(TITLU, info(os.path.join(self.d, "lipsa")))


class Traducerile(unittest.TestCase):
	def test_toate_limbile(self):
		cai = sorted(glob.glob(os.path.join(RAD, "po", "*.po")))
		self.assertEqual(len(cai), 35)
		for cale in cai:
			with open(cale, encoding="utf-8") as f:
				text = f.read()
			for t in (TITLU, TEXT):
				g = re.findall(r'^msgid "%s"\nmsgstr "(.+)"$' % re.escape(t), text, re.M)
				self.assertEqual(len(g), 1, (cale, t))
				self.assertEqual(g[0] == t, os.path.basename(cale) == "ro.po", cale)
				if t == TEXT:
					self.assertIn("stb.hdsatelit.com", g[0])


if __name__ == "__main__":
	unittest.main()
