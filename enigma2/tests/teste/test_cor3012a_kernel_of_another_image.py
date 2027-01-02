# SPDX-License-Identifier: GPL-2.0-only
"""The image on the stick of an H8.2H SE started with the kernel of another image (reports 861172 and 491051, 30.12.2026): the fallback page said only "the drivers are missing",
because lib/modules had a folder with the name of that kernel, without the drivers of the board. Now it names the two kernels. No receiver is needed."""
import builtins
import importlib.util
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
PY = Path(os.environ.get("HDS_IMAGINE") or Path(__file__).resolve().parents[2]) / "lib/python/Components"
builtins._ = lambda text: text


def load(name):
	spec = importlib.util.spec_from_file_location("Components." + name, str(PY / (name + ".py")))
	m = importlib.util.module_from_spec(spec)
	sys.modules["Components." + name] = m
	spec.loader.exec_module(m)
	return m


package = types.ModuleType("Components")
package.__path__ = []
sys.modules["Components"] = package
for n in ("HdsPazaModel", "HdsPornireMultipla", "HdsDiagnostic"):
	setattr(package, n, load(n))
D = package.HdsDiagnostic
SE = {"4.4.176": ["extra/h8se_1.ko", "extra/mali.ko"], "4.4.35": ["extra/mali.ko"]}


class KernelOfAnotherImage(unittest.TestCase):
	def root(self, running, folders, conf="h8se_1\nh8se_2\n"):
		tmp = tempfile.TemporaryDirectory()
		self.addCleanup(tmp.cleanup)
		files = {"proc/sys/kernel/osrelease": running + "\n", "proc/cmdline": "root=ubi0:rootfs rw\n"}
		if conf is not None:
			files["etc/modules-load.d/_zgemmah8se.conf"] = conf
		files.update(("lib/modules/%s/%s" % (k, f), "") for k, names in folders.items() for f in names)
		for name, text in files.items():
			p = Path(tmp.name, name)
			p.parent.mkdir(parents=True, exist_ok=True)
			p.write_text(text)
		return tmp.name

	def test_the_report(self):
		pa = D.pornireAmestecata(self.root("4.4.35", SE))
		self.assertEqual((pa["pornit"], pa["imagine"]), ("4.4.35", "4.4.176"))
		self.assertEqual(D.textePornireAmestecata(pa, False), ["The running kernel (4.4.35) is not the one of this software (4.4.176), so the drivers do not load."])
		self.assertEqual(D.datePornireAmestecata(pa), ["nucleu_pornit=4.4.35 | module_imagine=4.4.176"])

	def test_its_own_kernel_says_nothing(self):
		self.assertIsNone(D.pornireAmestecata(self.root("4.4.176", SE)))

	def test_names_unknown_or_found_nowhere_as_before(self):
		for conf in (None, "", "# nothing\n", "other_board\n"):
			with self.subTest(conf=conf):
				self.assertIsNone(D.pornireAmestecata(self.root("4.4.35", SE, conf)))
				self.assertEqual(D.pornireAmestecata(self.root("4.9.1", SE, conf))["imagine"], "4.4.176 4.4.35")

	def test_compressed_and_dashes(self):
		folders = {"4.1.45": ["extra/vuplus-dvb-proxy.ko.xz"], "4.1.20": ["extra/x.ko"]}
		pa = D.pornireAmestecata(self.root("4.1.20", folders, "vuplus_dvb_proxy\n"))
		self.assertEqual(pa["imagine"], "4.1.45")

	def test_one_folder_as_before(self):
		self.assertIsNone(D.pornireAmestecata(self.root("4.4.35", {"4.4.35": ["extra/a.ko"]})))


if __name__ == "__main__":
	unittest.main()
