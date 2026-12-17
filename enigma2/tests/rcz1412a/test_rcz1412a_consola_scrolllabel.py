# -*- coding: utf-8 -*-
"""RCZ1412A (14.12.2026): consola care pune la fiecare bucata tot textul nu mai reaseaza tot jurnalul de fiecare data.

Dovada din rapoarte (rapoarte-cauze.json 14.12 05:30, 0.8.0): firul interfetei ocupat 7-14 s (mediu 14 s) in
Components/ScrollLabel.py setText (asezarea: long_text.calculateSize) <- ElieSatPanel PanelConsole.dataAvail,
14 receptoare, 32 de evenimente, dupa aparitia interfetei. Consola pluginului face setText(getText() + bucata), deci
fiecare bucata reaseaza tot textul: costul creste cu patratul jurnalului. appendText avea deja amanarea de 150 ms.

Proba (fara receptor): eLabel fals care numara caracterele asezate (calculateSize), ceas si eTimer false.
300 de bucati de 200 de caractere, una la 20 ms, ca o consola (60 KB).
Inainte (ca7ef96cc): fiecare bucata reaseaza tot textul. Dupa: cel mult o asezare la 150 ms, de >= 5 ori mai putin
text asezat; la capat eticheta are tot textul; pozitia: sus fara lastPage, jos cu lastPage dupa fiecare bucata;
textul mic (sub PRAG_AMANARE) si textul inlocuit (nu crescut) se aseaza pe loc, ca inainte.

Rulare: py -3.12 -X utf8 tests/rcz1412a/test_rcz1412a_consola_scrolllabel.py   (HDS_MODUL=<alt ScrollLabel.py>)
"""
import importlib.util
import os
import sys
import time
import types
import unittest

AICI = os.path.dirname(os.path.abspath(__file__))
MODUL = os.environ.get("HDS_MODUL") or os.path.join(AICI, "..", "..", "lib", "python", "Components", "ScrollLabel.py")
INALTIME_RAND = 20
LATIME_RAND = 80


class Ceas:
	acum = 1000.0
	timere = []

	@classmethod
	def monotonic(cls):
		return cls.acum

	@classmethod
	def avanseaza(cls, s):
		cls.acum += s
		for t in list(cls.timere):
			if t.termen is not None and t.termen <= cls.acum:
				t.termen = None
				for f in list(t.callback):
					f()


class eTimer:
	def __init__(self):
		self.callback = []
		self.termen = None
		Ceas.timere.append(self)

	def start(self, ms, single=False):
		self.termen = Ceas.acum + ms / 1000.0

	def stop(self):
		self.termen = None

	def isActive(self):
		return self.termen is not None


class ePoint:
	def __init__(self, x, y):
		self._x, self._y = x, y

	def x(self):
		return self._x

	def y(self):
		return self._y


class eSize:
	def __init__(self, w, h):
		self._w, self._h = w, h

	def width(self):
		return self._w

	def height(self):
		return self._h


class eLabel:
	asezat = 0     # caractere asezate (costul din rapoarte)
	asezari = 0

	def __init__(self, *a):
		self.text = ""
		self.poz = ePoint(0, 0)
		self.marime = eSize(700, 32768)

	def setText(self, t):
		self.text = t

	def calculateSize(self):
		eLabel.asezat += len(self.text)
		eLabel.asezari += 1
		randuri = max(1, (len(self.text) + LATIME_RAND - 1) // LATIME_RAND)
		return eSize(700, randuri * INALTIME_RAND)

	def move(self, p):
		self.poz = p

	def position(self):
		return self.poz

	def resize(self, s):
		self.marime = s

	def size(self):
		return self.marime


class eSlider:
	def __getattr__(self, nume):
		return lambda *a, **k: None


def _incarca():
	enigma = types.ModuleType("enigma")
	for n, v in dict(eLabel=eLabel, eWidget=object, eSlider=eSlider, fontRenderClass=object, ePoint=ePoint, eSize=eSize,
			eTimer=eTimer).items():
		setattr(enigma, n, v)
	sys.modules["enigma"] = enigma
	sys.modules["skin"] = types.ModuleType("skin")
	comp = types.ModuleType("Components")
	comp.__path__ = []
	sys.modules["Components"] = comp
	html = types.ModuleType("Components.HTMLComponent")
	html.HTMLComponent = type("HTMLComponent", (), {})
	gui = types.ModuleType("Components.GUIComponent")

	class GUIComponent(object):
		def __init__(self):
			self.skinAttributes = None
	gui.GUIComponent = GUIComponent
	el = types.ModuleType("Components.Element")
	el.notifyChanged = lambda *a: None
	for m in (html, gui, el):
		sys.modules[m.__name__] = m
	spec = importlib.util.spec_from_file_location("Components.ScrollLabel", MODUL)
	m = importlib.util.module_from_spec(spec)
	sys.modules["Components.ScrollLabel"] = m
	spec.loader.exec_module(m)
	return m


M = _incarca()
time.monotonic = Ceas.monotonic   # ScrollLabel face „import time” in functie: vede ceasul fals


def _eticheta():
	s = M.ScrollLabel("")
	s.long_text = eLabel()
	s.scrollbar = eSlider()
	s.instance = object()
	s.pageHeight = 400
	return s


def _consola(cu_ultima_pagina, bucati=300):
	eLabel.asezat = eLabel.asezari = 0
	Ceas.avanseaza(10)
	s = _eticheta()
	for i in range(bucati):
		bucata = ("%05d " % i) + "x" * 193 + "\n"
		s.setText(s.getText() + bucata)
		if cu_ultima_pagina:
			s.lastPage()
		Ceas.avanseaza(0.02)
	Ceas.avanseaza(1.0)
	return s


class Consola(unittest.TestCase):
	def test_1_consola_fara_reasezarea_intregului_text(self):
		s = _consola(False)
		print("consola 300 x 200 car.: %d asezari, %.1f MB de text asezat" % (eLabel.asezari, eLabel.asezat / 1e6))
		total = 300 * 200
		self.assertEqual(s.getText(), s.long_text.text)
		self.assertEqual(len(s.long_text.text), total)
		# cu reasezare la fiecare bucata: ~300*total/2 = 9 MB
		self.assertLess(eLabel.asezat, 300 * total / 2 / 5, "fiecare bucata reaseaza tot textul")
		self.assertEqual(s.long_text.position().y(), 0, "setText lasa textul de la inceput, ca inainte")

	def test_2_consola_cu_ultima_pagina_ramane_jos(self):
		s = _consola(True)
		print("consola cu lastPage: %d asezari, %.1f MB" % (eLabel.asezari, eLabel.asezat / 1e6))
		self.assertEqual(len(s.long_text.text), 300 * 200)
		self.assertLess(eLabel.asezat, 300 * 300 * 200 / 2 / 5)
		self.assertTrue(s.isAtLastPage(), "dupa lastPage textul sta la ultima pagina")
		self.assertLess(s.long_text.position().y(), 0)

	def test_3_text_mic_si_text_inlocuit_pe_loc(self):
		Ceas.avanseaza(10)
		s = _eticheta()
		s.setText("a" * 100)
		s.setText("a" * 200)
		self.assertEqual(s.long_text.text, "a" * 200, "textul mic se aseaza pe loc")
		s.setText("b" * 5000)
		Ceas.avanseaza(0.01)
		s.setText("c" * 6000)
		self.assertEqual(s.long_text.text, "c" * 6000, "textul inlocuit (nu crescut) se aseaza pe loc")
		Ceas.avanseaza(0.01)
		s.setText("c" * 7000)
		self.assertEqual(s.getText(), "c" * 7000, "getText da textul nou pe loc")
		Ceas.avanseaza(0.2)
		self.assertEqual(s.long_text.text, "c" * 7000, "asezarea amanata vine dupa cel mult 150 ms")


if __name__ == "__main__":
	print("modul:", os.path.abspath(MODUL))
	unittest.main(verbosity=2)
