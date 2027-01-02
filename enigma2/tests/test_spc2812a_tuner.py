# SPDX-License-Identifier: GPL-2.0-only
"""Spider X 4K: a frontend that is registered without its RF tuner or without its transport stream does not pass for a working
tuner, neither in the list of tuners nor in the report. The guard of the model still needs the frontend (SPC2812A)."""
import ast
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
GUARD = (ROOT / "lib/python/Components/HdsPazaModel.py").read_text(encoding="utf-8")
NIM = (ROOT / "lib/python/Components/NimManager.py").read_text(encoding="utf-8")
REPORT = (ROOT / "tools/hds-raport.sh.in").read_text(encoding="utf-8")
RF = "missing -6: RDA5815M addr=0x0c, gate reg=0xfff4 value=0x82 err=0"


def functions(source, *names):
	"""only these functions, without the imports of the interface"""
	found = {n.name: n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef)}
	space = {"os": os, "re": re, "MARIME_MAXIMA_TEXT": 16384, "_procFundal": lambda read, *a: read(*a)}
	exec(compile(ast.Module([found[n] for n in names], []), "source", "exec"), space)
	return space


class Tuner(unittest.TestCase):
	def setUp(self):
		folder = tempfile.TemporaryDirectory()
		self.addCleanup(folder.cleanup)
		self.root = Path(folder.name)
		self.params = self.root / "sys/module/hds_gx1133/parameters"
		self.params.mkdir(parents=True)
		self.guard = functions(GUARD, "_cale", "_citesteOcteti_direct", "_citesteOcteti", "_citesteText", "tunerSpiderX", "lipsaTunerSpiderX", "numeTunerSpiderX")

	def say(self, **states):
		for key, value in states.items():
			(self.params / key).write_text(value + "\n")

	def test_what_is_missing(self):
		missing = lambda: self.guard["lipsaTunerSpiderX"](str(self.root))
		self.assertEqual(missing(), "")          # a driver from before the two parameters
		for rf, ts, expected in (("ok, bus 100000 Hz, repeater 0x07", "ok", ""), (RF, "ok", "no RF"),
				(RF, "failed -5: attaching demux 0 gave 0x80150007", "no RF"), ("ok", "failed -2: 5 functions of the demultiplexer missing, see the log", "no TS"),
				("ok", "off", "no TS")):
			self.say(rf_state=rf, ts_state=ts)
			self.assertEqual(missing(), expected, (rf, ts))

	def test_the_name_in_the_list(self):
		row = re.search(r"(?m)^\t\tif spider:\n((?:\t\t\t.*\n)+)", NIM)[1]
		for lipsa, name in (("", "GX1133"), ("no RF", "GX1133 (no RF)"), ("no TS", "GX1133 (no TS)")):
			space = {"entries": {}, "lipsaTunerSpiderX": lambda: lipsa}
			exec("if 1:\n" + row, space)
			self.assertEqual(space["entries"], {0: {"type": "DVB-S2", "name": name, "frontend_device": 0, "isempty": False}})
			self.assertTrue(self.guard["numeTunerSpiderX"]([name]))

	def test_the_guard_still_needs_the_frontend(self):
		self.say(adapter="0", rf_state=RF, ts_state="ok")
		self.assertFalse(self.guard["tunerSpiderX"](str(self.root)))
		(self.root / "sys/class/dvb/dvb0.frontend0").mkdir(parents=True)
		(self.root / "dev/dvb/adapter0").mkdir(parents=True)
		self.assertFalse(self.guard["tunerSpiderX"](str(self.root)))
		(self.root / "dev/dvb/adapter0/frontend0").touch()
		self.assertTrue(self.guard["tunerSpiderX"](str(self.root)))

	def test_the_report(self):
		body = re.search(r"(?ms)^rp_spx\(\) \{\n.*?^\}\n", REPORT)[0]
		(self.root / "model").write_text("machinebuild=spiderx4k\n")

		def report():
			return subprocess.run(["sh", "-s"], input="rp_sectiune() { :; }\nREGULI=model\nR=.\n" + body + "rp_spx\n", cwd=self.root,
				text=True, capture_output=True, check=True).stdout
		self.assertIn("spx_rf_state=-\nspx_ts_state=-\n", report())
		self.say(rf_state=RF, ts_state="ok")
		self.assertIn("spx_rf_state=" + RF + "\nspx_ts_state=ok\n", report())


if __name__ == "__main__":
	unittest.main()
