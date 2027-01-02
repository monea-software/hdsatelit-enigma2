# SPDX-License-Identifier: GPL-2.0-only
"""A plugin that follows the channel opens its screen before the channel bar (Novaler 4K PRO, 0.8.2, reports 4907 and 4909, 30.12.2026): the first event of the channel ended the
interface, five times in a row ("type object 'ServiceEventTracker' has no attribute 'oldRef'"). The real module, without a receiver."""
import importlib.util
import os
import sys
import types
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
FILE = Path(os.environ.get("HDS_IMAGINE") or Path(__file__).resolve().parents[2]) / "lib/python/Components/ServiceEventTracker.py"


class Service:
	def __init__(self, name):
		self.name = name

	def getPtrString(self):
		return self.name


class Nav:
	def __init__(self):
		self.event, self.ref, self.service = [], "TF1", Service("a")

	def getCurrentlyPlayingServiceReference(self):
		return self.ref

	def getCurrentService(self):
		return self.service


class EventBeforeTheBar(unittest.TestCase):
	def setUp(self):
		for name in ("Components", "Components.HdsMasuraZap", "Components.HdsPluginExtern"):
			sys.modules.pop(name, None)
		spec = importlib.util.spec_from_file_location("tracker", FILE)
		self.m = importlib.util.module_from_spec(spec)
		spec.loader.exec_module(self.m)
		self.nav, self.seen = Nav(), []

	def screen(self, name, bar=False, first=False):
		m, seen = self.m, self.seen
		base = (m.InfoBarBase,) if bar else ()
		s = type(name, base, {})()  if not bar else type(name, base, {"__init__": lambda self: None})()
		s.session, s.onClose = types.SimpleNamespace(nav=self.nav), []
		if bar and not first:
			m.InfoBarBase.__init__(s)
		m.ServiceEventTracker(s, {1: lambda: seen.append(name)})
		return s

	def send(self):
		del self.seen[:]
		for f in list(self.nav.event):
			f(1)
		return self.seen

	def test_the_report(self):
		self.screen("plugin")
		self.assertEqual(self.send(), ["plugin"])
		self.screen("bar", bar=True)
		self.nav.service = Service("b")
		self.assertEqual(self.send(), ["plugin", "bar"])

	def test_a_bar_that_registers_before_it_is_active(self):
		self.screen("early", bar=True, first=True)
		self.assertEqual(self.send(), [])

	def test_no_service_between_two_channels(self):
		self.screen("bar", bar=True)
		self.nav.service = None
		self.assertEqual(self.send(), ["bar"])

	def test_the_old_service_still_goes_to_the_screen_below(self):
		self.screen("bar", bar=True)
		self.nav.service = Service("b")
		self.send()
		player = self.screen("player", bar=True)
		self.assertEqual(self.send(), ["bar"])          # the channel that was running when the player opened
		self.nav.ref, self.nav.service = "film", Service("c")
		self.assertEqual(self.send(), ["player"])
		for f in player.onClose:
			f()
		self.assertEqual(self.send(), [])
		self.nav.ref, self.nav.service = "TF1", Service("d")
		self.assertEqual(self.send(), ["bar"])


if __name__ == "__main__":
	unittest.main()
