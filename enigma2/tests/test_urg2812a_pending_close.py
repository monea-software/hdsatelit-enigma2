# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""URG2812A: a screen opened while another one is still closing (report 4360 of 28.12.2026, AS2214, AS2080).
Session.close leaves the work to processDelay, 0 ms later; a message of an extension that expired right before the channel bar opened was "current" until
then, so the late processDelay destroyed the bar, or the window opened by the first key, whose small screen stayed behind and ended the interface at the next key.
The real Session, Screen, Element and StaticText of the tree are run, cut from the sources, with optimize=1 as on the receiver (the .pyc of the image are made so):
with the asserts in place the interface ended earlier, in another way, and none of this could be seen.
	py -3.12 -B tests/test_urg2812a_pending_close.py        HDS_IMAGINE=<tree> for another tree"""
import ast
import contextlib
import io
import os
from pathlib import Path
import sys
import traceback
import types
import unittest

ROOT = Path(os.environ.get("HDS_IMAGINE") or Path(__file__).resolve().parents[1])
PY = ROOT / "lib/python"


def module(name, **fields):
	m = types.ModuleType(name)
	m.__dict__.update(fields)
	sys.modules[name] = m
	return m


def cut(path, names, scope, cls=None):
	"""The functions `names` of a file (or of its class `cls`; None = all of them), or the class itself over scope["BASE"]."""
	body = ast.parse((ROOT / path).read_text(encoding="utf-8-sig")).body
	if cls:
		node = next(n for n in body if isinstance(n, ast.ClassDef) and n.name == cls)
		body = node.body
		if names is None:
			node.bases, node.keywords = [ast.Name("BASE", ast.Load())], []
			node.body = [n for n in body if isinstance(n, ast.Assign) or isinstance(n, ast.FunctionDef) and not (cls == "Session" and n.name == "__init__")]
			body = [node]
	if names is not None:
		body = [n for n in body if isinstance(n, ast.FunctionDef) and n.name in names]
		assert len(body) == len(names), (path, names)
	exec(compile(ast.fix_missing_locations(ast.Module(body, [])), path, "exec", optimize=1), scope)
	return scope


class Clock:
	def __init__(self):
		self.callback, self.active = [], False

	def start(self, *a):
		self.active = True

	def stop(self):
		self.active = False

	def isActive(self):
		return self.active


for package in ("Components", "Components.Sources", "Screens", "Tools"):
	module(package, __path__=[str(PY / package.replace(".", "/"))])
module("enigma", eTimer=Clock)
module("Components.HdsMasuraTema", instaleazaMasuratori=lambda *a: None)
from Components.Element import Element
from Components.Sources.Source import Source
from Components.Sources.StaticText import StaticText
from Components import HdsDeschidereAmanata
from Tools.BoundFunction import boundFunction


class GUIComponent:
	pass


class Label(Element, GUIComponent):
	"""a renderer: linked to a source, asleep while hidden"""
	def onShow(self):
		self.suspended = False

	def onHide(self):
		self.suspended = True

	def execBegin(self):
		pass

	execEnd = execBegin

	def changed(self, *a):
		pass


class Skin(dict):
	def __init__(self, *a):
		nothing = lambda: None
		self.summaries, self.onLayoutFinish, self.instance = [], [], types.SimpleNamespace(show=nothing, hide=nothing)

	def close(self):
		pass


vars_skin = cut("lib/python/Components/GUISkin.py", ("addSummary", "removeSummary"), {}, "GUISkin")
Skin.addSummary, Skin.removeSummary = vars_skin["addSummary"], vars_skin["removeSummary"]
keyboard = types.SimpleNamespace(getKeyboardMode=lambda: 0, setKeyboardMode=lambda m: None)
RealScreen = cut("lib/python/Screens/Screen.py", None, dict(BASE=Skin, GUISkin=Skin, GUIComponent=GUIComponent, Source=Source, sys=sys, _=str,
	eRCInput=types.SimpleNamespace(getInstance=lambda: keyboard), _apelEcran=lambda f: f(), _verificareNovacam=lambda e: None), "Screen")["Screen"]


class Window(RealScreen):
	def __init__(self, session, parent=None):
		RealScreen.__init__(self, session, parent)
		self["Title"], self.shown = StaticText("title"), False

	def createSummary(self):
		return Small


class Small(Window):
	"""the small screen in front: it shows the title of its dialog"""
	def __init__(self, session, parent):
		Window.__init__(self, session, parent)
		label = Label()
		label.connect(parent["Title"])
		self.renderer, self.of = [label], parent


class Message(Window):
	def __init__(self, session, *a, **k):
		Window.__init__(self, session)


class Extensions(Window):
	fails = False

	def createSummary(self):
		if Extensions.fails:
			raise RuntimeError("the small screen cannot be made")
		return Small


class Bar(Window):
	hdsPornesteTastaLunga = cut("lib/python/Screens/InfoBar.py", ("hdsPornesteTastaLunga",), {"_": str,
		"hdsFaActiuneaLunga": lambda screen, action: screen.session.open(Extensions)}, "InfoBar")["hdsPornesteTastaLunga"]
	hdsTastaDisponibila = lambda self, key: True
	ButtonSetupGlobal = lambda self, key: 0
	LongButtonPressed = True


module("Screens.MessageBox", MessageBox=type("MessageBox", (Message,), {"TYPE_INFO": 1}))
module("Components.HdsPluginExtern", inchideEcranPeJumatate=cut("lib/python/Components/HdsPluginExtern.py", ("inchideEcranPeJumatate",),
	{"_jurnal": lambda text: None})["inchideEcranPeJumatate"])
silent = types.SimpleNamespace(ecranInceput=lambda *a: 0, ecranDeschis=lambda *a: None, ecranEroare=lambda *a: None, ecranInchis=lambda *a: None)
Session = cut("mytest.py", None, dict(BASE=object, Screen=RealScreen, eTimer=Clock, HdsAnimatiiFerestre=None, HdsDeschidereAmanata=HdsDeschidereAmanata,
	HdsBetaTester=None, HdsJurnal=silent, boundFunction=boundFunction, print_exc=traceback.print_exc, stdout=sys.stdout, SimpleSummary=Small, sys=sys, _=str),
	"Session")["Session"]
Session.instantiateDialog = lambda self, screen, *a, **k: screen(self, *a, **k)
Session.instantiateSummaryDialog = lambda self, screen, parent: screen(self, parent)


class PendingClose(unittest.TestCase):
	def setUp(self):
		Extensions.fails = False
		HdsDeschidereAmanata._infoBar["pornit"] = True
		self.out = contextlib.redirect_stdout(io.StringIO())
		self.out.__enter__()
		self.addCleanup(self.out.__exit__, None, None, None)
		s = self.s = object.__new__(Session)
		s.dialog_stack, s.summary_stack, s.current_dialog, s.summary, s.in_exec = [], [], None, None, False
		s.delay_timer, s.summary_desktop, s.nav = Clock(), object(), None

	def loop(self):
		"""the clocks of the main loop, until none is left: the one of the closing, then the one of the postponed windows"""
		for _i in range(20):
			postponed = HdsDeschidereAmanata._ceas[0]
			if self.s.delay_timer.active:
				self.s.delay_timer.active = False
				self.s.processDelay()
			elif postponed is not None and postponed.active:
				postponed.active = False
				postponed.callback[0]()
			else:
				return

	def close(self):
		self.s.current_dialog.close()
		self.loop()

	def on_top(self, screen, *below):
		"""`screen` runs, over exactly `below`, with a living small screen of its own"""
		s = self.s
		self.assertTrue(s.in_exec)
		self.assertIsInstance(s.current_dialog, screen)
		self.assertTrue(s.current_dialog.execing)
		self.assertEqual([type(d[0]) for d in s.dialog_stack], list(below))
		self.assertIs(s.summary.of, s.current_dialog)
		self.assertTrue(s.summary.shown)
		self.assertEqual(len(s.summary_stack), len(below) + 1)

	def start(self, expired=True):
		"""a message of an extension, expired or not, and right after it the channel bar -> what the bar returned"""
		results = []
		self.s.open(Message)
		if expired:
			self.s.current_dialog.close()
		self.s.openWithCallback(lambda *r: results.append(r), Bar)
		return results

	def test_message_expired_before_the_bar(self):
		results = self.start()
		self.loop()
		self.on_top(Bar)
		self.assertEqual(results, [])

	def test_first_key_before_the_clock(self):
		"""report 4360, frame by frame: the first key opens the extensions, the second one ended the interface"""
		results = self.start()
		bar = self.s.current_dialog
		bar.hdsPornesteTastaLunga("red", "plugins")
		self.loop()
		self.on_top(Extensions, Bar)
		self.close()
		self.on_top(Bar)
		bar.hdsPornesteTastaLunga("red", "plugins")
		self.on_top(Extensions, Bar)
		self.close()
		self.on_top(Bar)
		self.assertEqual(results, [])

	def test_message_still_open(self):
		"""not expired: it stays below the bar, nothing is closed early"""
		results = self.start(expired=False)
		self.loop()
		self.on_top(Bar, Message)
		self.assertEqual(results, [])

	def test_the_next_screen_from_the_answer(self):
		"""the wizards: each opens the next one from its answer, inside processDelay; one closing, one opening"""
		s, runs = self.s, []
		real = s.processDelay
		s.processDelay = lambda: (runs.append(1), real())
		s.openWithCallback(lambda *r: s.open(Bar), Message)
		self.close()
		self.on_top(Bar)
		self.assertEqual(len(runs), 1)

	def test_channel_list_while_a_message_closes(self):
		self.s.open(Bar)
		self.s.open(Message)
		self.s.current_dialog.close()
		self.s.execDialog(Extensions(self.s))
		self.loop()
		self.on_top(Extensions, Bar)
		self.close()
		self.on_top(Bar)

	def orphan(self, hidden=False):
		"""a small screen whose dialog was destroyed under it"""
		dialog = Message(self.s)
		small = Small(self.s, dialog)
		small.show()
		if hidden:
			small.hide()
		dialog.doClose()
		return small

	def test_orphan_small_screen(self):
		for where in ("open", "close", "below"):
			with self.subTest(where):
				self.setUp()
				self.s.open(Bar)
				if where == "open":
					self.s.summary = self.orphan()
				self.s.open(Extensions)
				if where == "close":
					self.s.summary = self.orphan()
				if where == "below":
					self.s.summary_stack[-1] = self.orphan(hidden=True)
				self.close()
				self.on_top(Bar)
				self.s.open(Extensions)
				self.on_top(Extensions, Bar)

	# test_window_that_did_not_start stands only in 0.8.3: it is about the long press of InfoBar.py, which correction 7 does not bring

	def test_message_over_a_window_that_did_not_start(self):
		"""the same fall, with a message opened over it by any other code"""
		self.s.open(Bar)
		Extensions.fails = True
		with self.assertRaises(RuntimeError):
			self.s.open(Extensions)
		self.s.open(Message)
		self.assertIsInstance(self.s.current_dialog, Message)
		self.close()
		self.close()
		self.on_top(Bar)


if __name__ == "__main__":
	unittest.main()
