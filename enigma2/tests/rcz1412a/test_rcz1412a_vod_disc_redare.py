# -*- coding: utf-8 -*-
"""RCZ1412A (14.12.2026): redarea unui film de pe disc nu mai cauta tot discul pe firul interfetei.

Dovada din rapoarte (rapoarte-cauze.json 14.12 05:30, 0.8.0): firul interfetei ocupat ~12 s in
Components/HdsVodDisc.py cauta (os.scandir) <- SursaDisc.index <- ActionMap.action, 4 receptoare. referinta() (OK pe
film) si inRedare() (playerul, la 30 s) ruleaza pe interfata si cer _cale() -> index(); cu indexul mai vechi de
INDEX_S (10 min) discul se cauta din nou acolo, pana la TERMEN_CAUTARE_S (25 s).

Proba: HdsVod inlocuit cu un modul mic, cauta() inlocuit cu un numarator. Indexul are 11 minute.
Inainte (ca7ef96cc): referinta si inRedare cauta discul. Dupa: folosesc indexul existent (0 cautari), referinta e
aceeasi; listele (categorii) refac indexul vechi ca inainte; fara niciun index, redarea cauta discul ca inainte.

Rulare: py -3.12 -X utf8 tests/rcz1412a/test_rcz1412a_vod_disc_redare.py   (HDS_MODUL=<alt HdsVodDisc.py>)
"""
import importlib.util
import os
import sys
import tempfile
import time
import types
import unittest

AICI = os.path.dirname(os.path.abspath(__file__))
MODUL = os.environ.get("HDS_MODUL") or os.path.join(AICI, "..", "..", "lib", "python", "Components", "HdsVodDisc.py")


def _incarca():
	comp = sys.modules.get("Components") or types.ModuleType("Components")
	comp.__path__ = []
	sys.modules["Components"] = comp
	vod = types.ModuleType("Components.HdsVod")

	class Sursa(object):
		def __init__(self, info):
			self.info = info
	vod.Sursa = Sursa
	vod._tradus = lambda t: t
	vod.FILME, vod.SERIALE = "filme", "seriale"
	sys.modules["Components.HdsVod"] = vod
	comp.HdsVod = vod
	spec = importlib.util.spec_from_file_location("Components.HdsVodDisc", MODUL)
	m = importlib.util.module_from_spec(spec)
	sys.modules["Components.HdsVodDisc"] = m
	spec.loader.exec_module(m)
	return m


M = _incarca()


class VodDisc(unittest.TestCase):
	def setUp(self):
		self.d = tempfile.mkdtemp(prefix="rcz1412a-vod-")
		self.film = os.path.join(self.d, "Film.2020.mkv")
		with open(self.film, "wb") as f:
			f.write(b"x")
		self.cautari = 0

		def cauta(*a, **k):
			self.cautari += 1
			return [(self.film, 1, 0, self.d)], [(self.d, "disc")]
		M.cauta = cauta
		M.grupeaza = lambda fisiere: ({"abc": {"cale": self.film, "titlu": "Film", "inregistrare": False, "id": "abc"}}, {})
		M.salveazaCadru = lambda *a: None
		self.s = M.SursaDisc()

	def _vechi(self):
		self.s._index = (time.monotonic() - M.INDEX_S - 60, {"abc": {"cale": self.film, "id": "abc", "titlu": "Film"}}, {},
			[(self.d, "disc")])

	def test_1_redarea_nu_cauta_discul(self):
		self._vechi()
		ref = self.s.referinta("vabc")
		self.s.inRedare("vabc", 10 ** 6, 2 * 10 ** 6)
		print("cautari pe disc la redare (indexul are 11 min): %d, referinta %s" % (self.cautari, ref))
		self.assertTrue(ref and ref.startswith("4097:"))
		self.assertEqual(self.cautari, 0, "redarea a cautat tot discul pe firul interfetei")

	def test_2_listele_refac_indexul_vechi(self):
		self._vechi()
		self.s.index()
		self.assertEqual(self.cautari, 1, "lista reface indexul vechi, ca inainte")

	def test_3_fara_index_redarea_cauta(self):
		self.s._index = None
		ref = self.s.referinta("vabc")
		self.assertEqual(self.cautari, 1)
		self.assertTrue(ref)


if __name__ == "__main__":
	print("modul:", os.path.abspath(MODUL))
	unittest.main(verbosity=2)
