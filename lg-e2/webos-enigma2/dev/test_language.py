# SPDX-License-Identifier: GPL-2.0-only
"""test_language.py: the question of the language at the first start (webos.py, ask_language), on the PC, with stand-ins for the screen and the timer of Enigma2. Not the look of the screen."""
import importlib.util
import os
import sys
import tempfile
import types
from pathlib import Path

bad = 0


def check(what, is_, wanted):
	global bad
	bad += is_ != wanted
	print("ok    " if is_ == wanted else "NOT OK", what, "" if is_ == wanted else "\n   is     %r\n   wanted %r" % (is_, wanted))


def module(name, **more):
	m = sys.modules[name] = types.ModuleType(name)
	m.__dict__.update(more)
	return m


spec = importlib.util.spec_from_file_location("webos", Path(__file__).resolve().parent.parent / "webos.py")
W = importlib.util.module_from_spec(spec)
spec.loader.exec_module(W)
ALL = ["en_EN", "en_US", "de_DE", "ro_RO", "pt_PT", "pt_BR", "hu_HU"]
for wanted, found in (("ro-RO", "ro_RO"), ("ro", "ro_RO"), ("pt-BR", "pt_BR"), ("pt", "pt_PT"), ("de-AT", "de_DE"), ("en-US", "en_US"), ("ja-JP", None), ("", None), (None, None)):
	check("the television in %r" % (wanted,), W.nearest(wanted, ALL), found)


class Language(object):
	active = "en_EN"

	def getLanguageList(self, suplimentare=False):
		return [(x, (x, x[:2], x[3:])) for x in ALL]

	def getLanguage(self):
		return self.active
	getActiveLanguage = getLanguage


class List(object):
	index = None


class LanguageSelection(dict):		# the parts of Screens/LanguageSelection.py that are used (it sorts by the own names, after the first one)
	def __init__(self, session):
		self["languages"], self["key_blue"] = List(), types.SimpleNamespace(setText=lambda text: None)
		first = self.primaLimba()
		self.list = [(x[0], x[1][0], None) for x in sorted(language.getLanguageList(suplimentare=True), key=lambda x: x[0] != first)]
		self["languages"].index = [x[0] for x in self.list].index(first)

	def primaLimba(self):
		return language.getActiveLanguage()


class Timer(object):
	def __init__(self):
		self.callback = []

	def start(self, ms, once):
		waiting.append(self.callback[0])


class Session(object):
	def __init__(self):
		self.opened, self.current_dialog = [], None

	def openWithCallback(self, done, screen):
		self.opened.append((done, screen(self)))


waiting, order = [], []
language, bar = Language(), types.SimpleNamespace(instance=object())
module("enigma", eTimer=Timer)
module("Components")
module("Components.Language", language=language)
module("Screens")
module("Screens.InfoBar", InfoBar=bar)
module("Screens.LanguageSelection", LanguageSelection=LanguageSelection)
notifications = module("Tools.Notifications", notifications=[], current_notifications=[])
module("Tools", Notifications=notifications)
os.environ["HDS_TV_LANGUAGE"] = "ro-RO"
with tempfile.TemporaryDirectory() as d:
	W.ASKED = os.path.join(d, "asked")
	s = Session()
	W.ask_language(s, lambda: order.append("tuner"))
	waiting.pop()()
	check("the start is not over: nothing is asked", (s.opened, order, len(waiting)), ([], [], 1))
	W.visible[0], s.current_dialog = True, bar.instance
	notifications.notifications.append(1)
	waiting.pop()()
	check("another window waits: still nothing", (s.opened, len(waiting)), ([], 1))
	notifications.notifications.clear()
	waiting.pop()()
	done, screen = s.opened[0]
	check("the language of the television first and marked", ([x[0] for x in screen.list][:3], screen["languages"].index, screen.skinName), (["ro_RO", "en_EN", "en_US"], 0, "LanguageSelection"))
	check("the list of the settings is not changed", language.getLanguageList()[0][0], "en_EN")
	check("the tuner waits for the answer", (order, os.path.exists(W.ASKED)), ([], False))
	language.active = "ro_RO"
	done()
	check("answered", (order, Path(W.ASKED).read_text().strip()), (["tuner"], "ro_RO"))
	s = Session()
	W.ask_language(s, lambda: order.append("again"))
	check("the next start does not ask", (s.opened, waiting, order), ([], [], ["tuner", "again"]))
	os.remove(W.ASKED)
	language.active, os.environ["HDS_TV_LANGUAGE"] = "en_EN", "ja-JP"
	s.current_dialog = bar.instance
	W.ask_language(s, lambda: None)
	waiting.pop()()
	check("a television in another language: the usual list, English marked", ([x[0] for x in s.opened[0][1].list], s.opened[0][1]["languages"].index), (ALL, 0))
print("not ok:", bad)
sys.exit(bool(bad))
