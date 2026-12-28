# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-only
"""The channel that comes back after a film: MoviePlayer gives it back while it closes (its own onClose, set in __init__), and it must be played as a channel, by the television.
A channel of its tuner (tv://) that Enigma2 tried to play itself left a screen without picture (seen on the television, 28.12.2026)."""
import importlib.util
import sys
import types
from pathlib import Path

played = []


class MoviePlayer:
	def __init__(self, service, last):
		self.onClose, self.last = [], last
		played.append((service, webos.own(service)))
		self.onClose.append(self.given)

	def given(self):
		played.append((self.last, webos.own(self.last)))


sys.modules["Screens"] = types.ModuleType("Screens")
sys.modules["Screens.InfoBar"] = types.ModuleType("Screens.InfoBar")
sys.modules["Screens.InfoBar"].MoviePlayer = MoviePlayer
spec = importlib.util.spec_from_file_location("webos", Path(__file__).resolve().parents[1] / "webos.py")
webos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(webos)
webos.helped = lambda: False
webos.films()
for last in ("tv://7_114_41_0_1019_10302_1", "https://example.org/live/index.m3u8"):
	webos.film[0] = 0
	played.clear()
	screen = MoviePlayer("http://192.0.2.1:8096/Videos/1/stream", last)
	assert webos.film[0] == 1 and webos.own("http://192.0.2.1/x.mkv") and not webos.own("tv://1_2_3")
	for f in list(screen.onClose):
		f()
	assert played[-1] == (last, False), played
	assert webos.film[0] == 0
webos.helped = lambda: True		# the voice is on: a channel of the internet passes through Enigma2, one of the tuner never
assert webos.own("https://example.org/live/index.m3u8") and not webos.own("tv://1_2_3")
print("ok")
