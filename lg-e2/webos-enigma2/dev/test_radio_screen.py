# SPDX-License-Identifier: GPL-2.0-only
"""test_radio_screen.py: after a channel that the television plays by itself starts, the screen of the radio is told, whoever started it (webos.py, radio_screen); on the PC, with stand-ins.
Several channels in a row: only a radio station keeps that screen."""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import webos  # noqa: E402

timers, bad = [], 0


class eTimer:
	def __init__(self):
		self.callback, self.on = [], False
		timers.append(self)

	def start(self, ms, once=False):
		self.on = True


def later():
	for t in timers:
		if t.on:
			t.on = False
			for f in t.callback:
				f()


class Ref:
	def __init__(self, kind, path="tv://1"):
		self.kind, self.path = kind, path

	def getPath(self):
		return self.path


class Nav:
	service = None

	def _playService(self, ref):
		self.service = ref
		return 0

	def getCurrentService(self):
		return self.service


nav = Nav()


class Screen:
	shown = False

	def laStart(self):
		self.shown = nav.service.kind == 2


class Link:
	_leg = None

	def _revenire(self):
		if nav.service.kind == 2:
			self._leg = Screen()
			self._leg.laStart()


link = Link()
sys.modules.update({"enigma": types.SimpleNamespace(eTimer=eTimer), "Screens": types.ModuleType("Screens"), "Screens.InfoBar": types.SimpleNamespace(InfoBar=types.SimpleNamespace(instance=types.SimpleNamespace(hdsRadio=link)))})
webos.radio_screen(types.SimpleNamespace(nav=nav))
for n, kind in enumerate((25, 2, 25, 25, 2, 2, 1, 2, 25)):
	nav._playService(Ref(kind))
	later()
	is_ = bool(link._leg and link._leg.shown)
	bad += is_ != (kind == 2)
	print("ok    " if is_ == (kind == 2) else "NOT OK", n, "radio" if kind == 2 else "TV", "radio screen" if is_ else "picture")
nav._playService(None)
nav._playService(Ref(1, "/media/hdd/movie/a.ts"))
bad += any(t.on for t in timers)
print("not ok:", bad)
sys.exit(bool(bad))
