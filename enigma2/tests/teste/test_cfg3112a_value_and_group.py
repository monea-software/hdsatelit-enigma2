# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-only
"""31.12.2026 (report 5149, novaler4kpro): a settings file with "config.a=1" and "config.a.b=2", or with a plain value where the image has a group (and the other
way round), must never stop the interface: it raised while Components.config was imported, at every start."""
import builtins
import importlib
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

LIB = Path(__file__).resolve().parents[2] / "lib/python"


def module(name, **what):
	m = ModuleType(name)
	m.__dict__.update(what)
	return m


class ValueAndGroup(unittest.TestCase):
	def load(self, text):
		root = tempfile.TemporaryDirectory()
		self.addCleanup(root.cleanup)
		Path(root.name, "settings").write_text(text)
		fakes = {"enigma": module("enigma", getPrevAsciiCode=lambda: 0),
			"Tools.NumericalTextInput": module("Tools.NumericalTextInput", NumericalTextInput=type("N", (), {"__init__": lambda self, *a, **k: None})),
			"Tools.Directories": module("Tools.Directories", resolveFilename=lambda scope, name="": str(Path(root.name, name)), SCOPE_CONFIG=1, fileExists=lambda p: Path(p).exists()),
			"Components.Harddisk": module("Components.Harddisk", harddiskmanager=SimpleNamespace(on_partition_list_change=[]))}
		with patch.object(sys, "path", [str(LIB)] + sys.path), patch.dict(sys.modules, fakes), patch.object(builtins, "_", lambda x: x, create=True):
			sys.modules.pop("Components.config", None)
			return importlib.import_module("Components.config")

	def test_both_in_the_file(self):
		"""the last line wins"""
		for text, b in (("config.a=1\nconfig.a.b=2\n", 2), ("config.a.b=2\nconfig.a=1\n", 7), ("config.a=1\nconfig.a.b.c=2\nconfig.a.b=3\n", 3)):
			with self.subTest(text=text):
				c = self.load(text)
				c.config.a = c.ConfigSubsection()
				c.config.a.b = c.ConfigInteger(default=7)
				self.assertEqual(c.config.a.b.value, b)

	def test_a_value_after_its_group_stays_as_it_was(self):
		c = self.load("config.a.b=2\nconfig.a=5\n")
		c.config.a = c.ConfigInteger(default=7)
		self.assertEqual(c.config.a.value, 5)

	def test_the_advanced_settings_of_a_tuner_in_simple_mode_are_kept(self):
		"""NimManager puts ConfigNothing in the place of the group until the mode is advanced; the file is written in the meantime"""
		text = "config.n.mode=simple\nconfig.n.advanced.sat.192.lnb=1\n"
		c = self.load(text)
		c.config.n = c.ConfigSubsection()
		c.config.n.advanced = c.ConfigNothing()
		c.config.n.mode = c.ConfigSelection(["simple", "advanced"], default="simple")
		self.assertIn("config.n.advanced.sat.192.lnb=1\n", c.config.pickle())
		c.config.n.advanced = c.ConfigSubsection()
		c.config.n.advanced.sat = c.ConfigSubDict()
		c.config.n.advanced.sat[192] = c.ConfigSubsection()
		c.config.n.advanced.sat[192].lnb = c.ConfigInteger(default=0)
		self.assertEqual(c.config.n.advanced.sat[192].lnb.value, 1)

	def test_a_line_without_a_key(self):
		for text in ("config\nconfig.a.b=2\n", "config.a.b=2\nconfig\n", "config.a.b=2\nsecond row of a text\nconfig=x\n", "config.a.b=2\nconfig.a", "=\n\nconfig.a.b=2\n"):
			with self.subTest(text=text):
				c = self.load(text)
				c.config.a = c.ConfigSubsection()
				c.config.a.b = c.ConfigInteger(default=7)
				self.assertEqual(c.config.a.b.value, 2)

	def test_value_where_the_image_has_a_group(self):
		c = self.load("config.a=1\nconfig.l=1\nconfig.d=1\nconfig.x=5\n")
		c.config.a = c.ConfigSubsection()
		c.config.a.b = c.ConfigInteger(default=7)
		c.config.l = c.ConfigSubList()
		c.config.d = c.ConfigSubDict()
		c.config.x = c.ConfigInteger(default=1)
		self.assertEqual((c.config.a.b.value, c.config.x.value), (7, 5))

	def test_group_where_the_image_has_a_value(self):
		c = self.load("config.a.b=2\nconfig.g.h.i=2\nconfig.x=5\n")
		for element in (c.ConfigInteger(default=7), c.ConfigText(default="t"), c.ConfigYesNo(default=True), c.ConfigSelection(["u", "v"], default="v")):
			value = element.value
			c.config.a = element
			self.assertEqual(c.config.a.value, value)
			c.config.pickle()
		c.config.g = c.ConfigSubsection()
		c.config.g.h = c.ConfigInteger(default=3)
		c.config.x = c.ConfigInteger(default=1)
		self.assertEqual((c.config.g.h.value, c.config.x.value), (3, 5))

	def test_loaded_again_over_living_elements(self):
		c = self.load("")
		c.config.a = c.ConfigSubsection()
		c.config.a.b = c.ConfigInteger(default=7)
		c.config.z = c.ConfigInteger(default=4)
		c.config.unpickle(["config.a=1\n", "config.z.q=9\n"], True)
		c.config.load()
		self.assertEqual((c.config.a.b.value, c.config.z.value), (7, 4))


if __name__ == "__main__":
	unittest.main()
