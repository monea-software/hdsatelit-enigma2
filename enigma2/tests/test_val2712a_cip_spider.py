# SPDX-License-Identifier: GPL-2.0-only
"""The Spider X 4K shows its own name and its own chip, although its closed driver says dm8000 and 3798mv300 (first tester, 29.12.2026). The
other receivers keep what their driver says.   python3 tests/test_val2712a_cip_spider.py"""
import ast, builtins, io, re, unittest
from pathlib import Path
from unittest import mock
R = Path(__file__).resolve().parents[1] / "lib/python"


def din(fisier, clasa, functii, spatiu):
	"""the named functions of a class, alone: the whole module needs the receiver"""
	arbore = ast.parse((R / fisier).read_text(encoding="utf-8")); c = next(x for x in arbore.body if isinstance(x, ast.ClassDef) and x.name == clasa)
	c.body = [f for f in c.body if isinstance(f, ast.FunctionDef) and f.name in functii]; assert len(c.body) == len(functii)
	exec(compile(ast.Module([c], []), fisier, "exec"), spatiu); return spatiu[clasa]


class Cip(unittest.TestCase):
	def test_chip(self):
		import sys, types
		for model, driver, arata in (("spiderx4k", "3798mv300", "HiSilicon Hi3798MV200 (15000 DMIPS)"), ("spiderx4k", "3798mv200", "HiSilicon Hi3798MV200 (15000 DMIPS)"),
			("og2s4k", "3798mv300", "HiSilicon Hi3798MV300"), ("sf8008m", "3798mv200", "HiSilicon Hi3798MV200 (15000 DMIPS)")):
			A = din("Components/About.py", "About", ("_cip", "getChipset"), {"numeHiSilicon": lambda c: "HiSilicon Hi" + re.sub("^hi", "", c).upper()}); a = A(); a._readFile = lambda f: driver
			with mock.patch.dict(sys.modules, {"Tools": types.ModuleType("Tools"), "Tools.HardwareInfo": types.SimpleNamespace(getModelName=lambda: model)}):
				self.assertEqual(a.getChipset(), arata, model)

	def test_model(self):
		for model, cutie, arata in (("spiderx4k", "sx88v2", "spiderx4k"), ("spiderx4k", "spider", "spiderx4k"), ("dm8000", "", "dm8000"), ("og2s4k", "sx88v2", "dm8000")):
			def deschide(f, *a, **k): return io.StringIO({"/proc/stb/info/model": "dm8000", "/proc/stb/info/boxtype": cutie}[f] + "\n")
			H = din("Tools/HardwareInfo.py", "HardwareInfo", ("__init__",), {"getModelName": lambda: model, "open": deschide}); H.device_name = None
			H.__init__(H.__new__(H)); self.assertEqual(H.device_name, arata, (model, cutie))


if __name__ == "__main__":
	unittest.main()
