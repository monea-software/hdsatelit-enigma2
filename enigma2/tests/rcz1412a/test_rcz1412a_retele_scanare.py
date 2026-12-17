# -*- coding: utf-8 -*-
"""RCZ1412A (14.12.2026): sfarsitul cautarii nu mai desface cheia fiecarui serviciu pentru fiecare retea din NIT.

Dovada din rapoarte (rapoarte-cauze.json 14.12 05:30, 0.8.0): firul interfetei ocupat la sfarsitul cautarii
(ServiceScan.scanStatusChanged -> finishPass -> hdsUltimaTrecere), 45 de receptoare, 83 de evenimente, mediana 6,9 s,
pana la 27,7 s; cel mai des in Components/HdsRetele.py <genexpr> (parti_cheie), din_scanare si loc_din_ns.
din_scanare facea retele x servicii desfaceri de chei (si retele x transpondere), de doua ori (rezumat, actualizeaza).

Proba: o cautare sintetica mare (80 de retele, 8000 de servicii, 400 de transpondere, cablu + doi sateliti), plus
cazurile mici. Rezultatul din_scanare si rezumat IDENTIC cu codul vechi (ca7ef96cc, HDS_BAZA); parti_cheie chemata
cel mult o data pe serviciu. Pe codul vechi (HDS_MODUL=<vechiul HdsRetele.py>) proba numarului de chemari pica.

Rulare: py -3.12 -X utf8 tests/rcz1412a/test_rcz1412a_retele_scanare.py
        HDS_BAZA=<HdsRetele.py din ca7ef96cc> pentru compararea rezultatului (implicit arborele ..-baza, daca exista)
"""
import importlib.util
import os
import random
import sys
import time
import types
import unittest

AICI = os.path.dirname(os.path.abspath(__file__))
MODUL = os.environ.get("HDS_MODUL") or os.path.join(AICI, "..", "..", "lib", "python", "Components", "HdsRetele.py")
REV_BAZA = "ca7ef96cc"


def _baza():
	"""Codul vechi: HDS_BAZA, altfel `git show ca7ef96cc:...` din depozitul arborelui (fisier temporar)."""
	if os.environ.get("HDS_BAZA"):
		return os.environ["HDS_BAZA"]
	import subprocess
	import tempfile
	try:
		text = subprocess.run(["git", "-C", AICI, "show", REV_BAZA + ":lib/python/Components/HdsRetele.py"],
			capture_output=True, check=True).stdout
	except (OSError, subprocess.CalledProcessError):
		return ""
	f = tempfile.NamedTemporaryFile(prefix="HdsRetele-baza-", suffix=".py", delete=False)
	f.write(text)
	f.close()
	return f.name


BAZA = _baza()


def _incarca(cale, nume):
	for n in ("Components", "Components.HdsScanareUltima"):
		if n not in sys.modules:
			m = types.ModuleType(n)
			m.__path__ = []
			sys.modules[n] = m
	spec = importlib.util.spec_from_file_location(nume, cale)
	m = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(m)
	return m


def _corp(retele=80, servicii=8000, transpondere=400, seed=7):
	rnd = random.Random(seed)
	locuri = [(0xFFFF0000, "cablu"), (192 << 16, 192), (130 << 16, 130)]
	tps = []
	for i in range(transpondere):
		ns, _l = locuri[i % 3]
		tps.append({"tp": "%x:%x:%x" % (ns | i, 100 + i, 1 + i % 5), "nid": 1 + i % retele})
	tps.append({"tp": "", "nid": 3})
	tps.append({"tp": "zz:1:1", "nid": 4})
	srv = []
	for i in range(servicii):
		t = tps[rnd.randrange(transpondere)]
		ns, tsid, onid = (int(x, 16) for x in t["tp"].split(":"))
		s = {"cheie": "%x:%x:%x:%x" % (1 + i, ns, tsid, onid), "nume": " Canal %d " % i, "tip": rnd.choice((1, 2, 25))}
		if rnd.random() < 0.6:
			s["lcn"] = rnd.randrange(1, 999)
			if rnd.random() < 0.1:
				s["lcn_vizibil"] = False
		srv.append(s)
	srv.append({"cheie": "nu-e-cheie"})
	ret = []
	for n in range(1, retele + 1):
		lcn = [{"sid": int(s["cheie"].split(":")[0], 16), "tsid": int(s["cheie"].split(":")[2], 16),
			"onid": int(s["cheie"].split(":")[3], 16)} for s in rnd.sample(srv[:-1], min(60, len(srv) - 1))]
		mux = [{"tsid": 100 + j, "onid": 1 + j % 5, "sistem": rnd.choice(("satelit", "cablu")), "poz": 192}
			for j in rnd.sample(range(transpondere), min(10, transpondere))]
		ret.append({"nid": n, "nume": " Retea %d " % n, "lcn": lcn, "multiplexuri": mux, "pds": [40, 40, 2]})
	ret.append({"nid": 999, "nume": "fara transpondere", "multiplexuri": [{"sistem": "terestru"}]})
	ret.append({"nid": None})
	return {"retele": ret, "servicii": srv, "transpondere": tps, "sfarsit": "2026-12-14T23:00:00"}


class ReteleScanare(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.m = _incarca(MODUL, "HdsRetele_rcz1412a")
		cls.corp = _corp()

	def test_1_parti_cheie_o_data_pe_serviciu(self):
		original = self.m.parti_cheie
		chemari = [0]

		def numara(c):
			chemari[0] += 1
			return original(c)
		self.m.parti_cheie = numara
		try:
			inceput = time.monotonic()
			rez = self.m.din_scanare(self.corp)
			durata = time.monotonic() - inceput
		finally:
			self.m.parti_cheie = original
		n = len(self.corp["servicii"])
		print("din_scanare: %d retele pastrate, parti_cheie de %d ori pentru %d servicii, %.3f s pe PC" % (
			len(rez), chemari[0], n, durata))
		self.assertTrue(rez)
		self.assertLessEqual(chemari[0], n, "cheile se desfac din nou pentru fiecare retea")

	@unittest.skipUnless(os.path.isfile(BAZA), "fara codul vechi (HDS_BAZA)")
	def test_2_acelasi_rezultat_ca_inainte(self):
		vechi = _incarca(BAZA, "HdsRetele_rcz1412a_baza")
		for corp in (self.corp, _corp(5, 300, 30, 1), _corp(1, 10, 3, 2), {"retele": [], "servicii": [], "transpondere": []}, {}):
			t0 = time.monotonic()
			a = vechi.din_scanare(corp)
			t1 = time.monotonic()
			b = self.m.din_scanare(corp)
			t2 = time.monotonic()
			self.assertEqual(a, b)
			self.assertEqual(vechi.rezumat(corp), self.m.rezumat(corp))
			if corp is self.corp:
				print("acelasi rezultat; vechi %.3f s, nou %.3f s pe PC" % (t1 - t0, t2 - t1))


if __name__ == "__main__":
	print("modul:", os.path.abspath(MODUL))
	unittest.main(verbosity=2)
