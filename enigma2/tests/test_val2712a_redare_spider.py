# SPDX-License-Identifier: GPL-2.0-only
"""Spider X: a player that gave up is told once on the screen, and the automatic report brings what the player says about itself (VAL2712A, 28.12.2026).
   python3 -B tests/test_val2712a_redare_spider.py"""
import builtins
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib/python"))


class Mesaj(unittest.TestCase):
	def setUp(self):
		builtins._ = getattr(builtins, "_", lambda x: x)
		self.spuse = []
		cutie = types.ModuleType("Screens.MessageBox")
		cutie.MessageBox = types.SimpleNamespace(TYPE_INFO=1, TYPE_ERROR=3)
		anunt = types.ModuleType("Tools.Notifications")
		anunt.AddPopup = lambda *a: self.spuse.append(a)
		p = mock.patch.dict(sys.modules, {"Screens": types.ModuleType("Screens"), "Screens.MessageBox": cutie, "Tools": types.ModuleType("Tools"), "Tools.Notifications": anunt})
		p.start()
		self.addCleanup(p.stop)
		import importlib.util
		s = importlib.util.spec_from_file_location("redare_spider", ROOT / "lib/python/Components/HdsRedareSpider.py")
		self.m = importlib.util.module_from_spec(s)
		s.loader.exec_module(self.m)

	def test_one_message_for_one_stop(self):
		L = self.m.Legatura.__new__(self.m.Legatura)
		L.spus = {}
		L.trimite_cauza = lambda: None
		with tempfile.TemporaryDirectory() as d:
			f = Path(d) / "off"
			g = Path(d) / "picture"

			def spune():
				inainte = len(self.spuse)
				L.spune_oprit(str(f), str(g))
				return len(self.spuse) - inainte
			self.assertEqual(spune(), 0)
			f.write_text("player\n")
			self.assertEqual([spune() for _ in range(3)], [1, 0, 0])
			f.unlink()
			self.assertEqual(spune(), 0)
			f.write_text("adapter\n")
			os.utime(f, ns=(time.time_ns(), time.time_ns() + 5))
			self.assertEqual(spune(), 1)
			g.write_text("video 101 1 0: err 0x80120051\n")
			self.assertEqual([spune() for _ in range(2)], [1, 0])
			self.assertEqual(self.spuse[-1][:1] + self.spuse[-1][2:], ("Imaginea nu a pornit. Receptorul ne trimite singur cauza.", 15, "HdsRedareSpiderImagine"))
		self.assertEqual(len(self.spuse), 3)
		self.assertTrue(self.spuse[0][0] and self.spuse[0][3] == "HdsRedareSpider")

	def test_the_whole_timer_call(self):
		"""The object as the interface makes it, with every call of its timer: the message must never stop the state of the service."""
		import json

		class Ceas:
			def __init__(self):
				self.callback = []

			def start(self, *a):
				pass

			def stop(self):
				pass

		class Info:
			def getInfo(self, k):
				return {"sVideoPID": 2240, "sAudioPID": 2241, "sSID": 13224}.get(k, 1)
		volum = types.SimpleNamespace(getVolume=lambda: 60, isMuted=lambda: False)
		enigma = types.ModuleType("enigma")
		enigma.eTimer = Ceas
		enigma.iServiceInformation = types.SimpleNamespace(**{k: k for k in ("sNamespace", "sTSID", "sSID", "sPMTPID", "sVideoPID", "sAudioPID", "sVideoWidth", "sVideoHeight", "sAspect")})
		enigma.eDVBVolumecontrol = types.SimpleNamespace(getInstance=lambda: volum)
		repaus = types.ModuleType("Screens.Standby")
		repaus.inStandby = None
		sys.modules["Screens"].Standby = repaus
		nav = types.SimpleNamespace(getCurrentService=lambda: types.SimpleNamespace(info=Info))
		with mock.patch.dict(sys.modules, {"enigma": enigma, "Screens.Standby": repaus}), tempfile.TemporaryDirectory() as d:
			d = Path(d)
			with mock.patch.object(self.m.Stare.__init__, "__defaults__", (str(d / "stare"),)), mock.patch.object(self.m.Legatura.spune_oprit, "__defaults__", (str(d / "off"), str(d / "picture"))), mock.patch.object(self.m, "RAPORT", str(d / "raport.sh")):
				(d / "raport.sh").write_text('echo "$1 $2 $HDS_RAPORT_MOTIV $HDS_RAPORT_DECLANSARE" >> "' + str(d / "trimise") + '"\n')
				L = self.m.Legatura(nav)
				self.assertEqual(L.ceas.callback, [L.actualizeaza])
				L.ceas.callback[0]()
				self.assertEqual(json.loads((d / "stare").read_text())["getcurrent"]["info"]["vpid"], 2240)
				(d / "off").write_text("player\n")
				L.actualizeaza()			# not looked at again before 5 seconds
				self.assertEqual(self.spuse, [])
				for _ in range(2):
					L.urmatoarea = 0
					L.actualizeaza()
				self.assertEqual(len(self.spuse), 1)
				(d / "picture").write_text("video\n")
				L.urmatoarea = 0
				L.actualizeaza()
				self.assertEqual(len(self.spuse), 2)
				L.raport.wait(10)
				self.assertEqual((d / "trimise").read_text(), "raport fara-imagine redare automata\n")		# one report, not one for each message
				nav.getCurrentService = mock.Mock(side_effect=RuntimeError)
				L.urmatoarea = 0
				L.actualizeaza()
				self.assertFalse((d / "stare").exists())
				L.inchide()
				self.assertEqual(L.ceas.callback, [])

	def test_the_texts_are_translated(self):
		"""English is what is left where a language has nothing; the first receiver of this kind is in French."""
		sursa = (ROOT / "lib/python/Components/HdsRedareSpider.py").read_text(encoding="utf-8")
		for text in ("Programul de redare nu a pornit. Revino la imaginea din locul anterior.", "Imaginea nu a pornit. Receptorul ne trimite singur cauza."):
			self.assertIn('_("%s")' % text, sursa)
			for limba in ("en", "fr"):
				po = (ROOT / ("po/%s.po" % limba)).read_text(encoding="utf-8")
				self.assertEqual(po.count('msgid "%s"' % text), 1, limba)
				self.assertNotIn('msgid "%s"\nmsgstr ""' % text, po)


class Raport(unittest.TestCase):
	def test_the_filter_leaves_the_row_of_our_input(self):
		"""The mask for serial numbers took away the one row that mattered: the input of our tuner is of the kind SERIAL."""
		text = (ROOT / "tools/hds-raport.sh.in").read_text(encoding="utf-8")
		bucati = []
		for n in ("rp_filtru() {", "rp_adrese() {", "rp_spx() {"):
			t = text[text.index(n):]
			bucati.append(t[:t.index("\n}\n") + 3])
		with tempfile.TemporaryDirectory() as d:
			d = Path(d)
			for n, c in (("reguli", "machinebuild=spiderx4k\n"), ("proc/msp/demux_port", " 32    0x1a2b     0x0        5/1        0          D0       SERIAL\n"),
				("proc/msp/demux_chan", "DmxId ChnId PID Secure KeyId Acquire\n0 1 0x8c0 POST OPEN\n"), ("run/hds-spiderx4k.log", "serial=123456\n")):
				(d / n).parent.mkdir(parents=True, exist_ok=True)
				(d / n).write_text(c)
			p = subprocess.run(["sh", "-c", 'R=%s; REGULI=$R/reguli; rp_sectiune() { echo "== $1"; }\n%s\nrp_spx | rp_filtru' % (d, "\n".join(bucati))], capture_output=True, text=True, timeout=60)
			for x in ("0x1a2b", "SER-IAL", "K-Id", "0x8c0"):
				self.assertIn(x, p.stdout)
			self.assertNotIn("123456", p.stdout)

	def test_the_player_section(self):
		text = (ROOT / "tools/hds-raport.sh.in").read_text(encoding="utf-8")
		functie = text[text.index("rp_spx() {"):]
		functie = functie[:functie.index("\n}\n") + 3]
		with tempfile.TemporaryDirectory() as d:
			d = Path(d)
			for n, c in (("reguli", "machinebuild=spiderx4k\n"), ("run/hds-spiderx4k.off", "adapter\n"), ("run/hds-spiderx4k.log", "x" * 20000 + "\n12.0 service: adapter ended after 0.4 s, exit 1; no other start\n"),
				("run/hds-spider-service.json", '{"pid":1}'), ("sys/module/hds_gx1133/parameters/front_source", "Y\n"), ("dev/.hds-spx-s04", "SPX done\n"), ("proc/self/mountinfo", ""), ("proc/msp/demux_chan", "0 1 0x8c0 POST OPEN\n" + "y" * 9000)):
				(d / n).parent.mkdir(parents=True, exist_ok=True)
				(d / n).write_text(c)
			p = subprocess.run(["sh", "-c", 'R=%s; REGULI=$R/reguli; rp_sectiune() { echo "== $1"; }\n%s\nrp_spx' % (d, functie)], capture_output=True, text=True, timeout=60)
			for x in ("== Spider X, lectorul", "spx_player_off=adapter", "spx_player_socket=0", "/proc/msp/avplay00: -", "0 1 0x8c0 POST OPEN", '{"pid":1}', "no other start", "spx_front_source=Y", "== Spider X S04, pasii", "SPX done"):
				self.assertIn(x, p.stdout)
			self.assertLess(len(p.stdout), 23000)
			(d / "reguli").write_text("machinebuild=sf8008\n")
			p = subprocess.run(["sh", "-c", 'R=%s; REGULI=$R/reguli; rp_sectiune() { echo "== $1"; }\n%s\nrp_spx' % (d, functie)], capture_output=True, text=True, timeout=60)
			self.assertEqual(p.stdout, "")


class Cadre(unittest.TestCase):
	def test_the_frame_counter_of_this_board_is_one_folder_higher(self):
		"""Only on the Spider X, and only while the usual folder is not there."""
		import ast, os
		sursa = (Path(__file__).resolve().parents[1] / "lib/python/Components/HdsEcranNegru.py").read_text(encoding="utf-8")
		arbore = ast.parse(sursa); i = next(n for n, x in enumerate(arbore.body) if isinstance(x, ast.Assign) and getattr(x.targets[0], "id", "") == "HISI_DIR")
		cod = compile(ast.Module(arbore.body[i:i + 3], []), "HISI", "exec")
		for fisiere, dosar in (((), "/proc/hisi/msp"), (("/usr/bin/hds-spiderx4k",), "/proc/msp"), (("/usr/bin/hds-spiderx4k", "/proc/hisi/msp"), "/proc/hisi/msp"), (("/proc/msp",), "/proc/hisi/msp")):
			with mock.patch.object(os.path, "isfile", fisiere.__contains__), mock.patch.object(os.path, "isdir", fisiere.__contains__):
				d = {"os": os}; exec(cod, d); self.assertEqual((d["HISI_DIR"], d["HISI_VDEC"] % 0), (dosar, dosar + "/vdec00"))


if __name__ == "__main__":
	unittest.main()
