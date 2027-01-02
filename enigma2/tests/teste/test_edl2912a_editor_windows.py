"""The channel editor opens a window from a background answer only when the session can take one (S 8120, 0.8.2, 29.12.2026).

The list was being repaired, so the editor waited for it on a 100 ms clock. On a loaded receiver the clock was late and its answer arrived
while a window was closing, when Session.open refuses any other ("modal open are allowed only from a screen which is modal!"), and the
interface stopped. The report does not say which window it was: the editor itself (EXIT) or one above it; both are here.

In 0.8.2 the m3u is read on the key itself and no tool is asked for at opening, so those two answers of 0.8.3 are not here.

Real code: class Session (mytest.py), Screens/Screen.py, the editor screen, its link and the common part. The main loop is a clock moved by
hand: late() is the time in which the receiver was busy and no clock ran."""
import ast
import builtins
import contextlib
import importlib.util
import io
import sys
import types
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
PY = ROOT / "lib/python"
builtins._ = lambda text: text


class Loop:
	now, clocks = 0, []

	@classmethod
	def late(cls, ms):
		cls.now += ms

	@classmethod
	def run(cls, ms=0):
		"""Clocks in the order of their time, as in eMainloop."""
		end = cls.now + ms
		for _i in range(100000):
			due = [c for c in cls.clocks if c.at is not None and c.at <= max(end, cls.now)]
			if not due:
				cls.now = max(end, cls.now)
				return
			clock = min(due, key=lambda c: c.at)
			cls.now = max(cls.now, clock.at)
			clock.at = None if clock.single else cls.now + max(1, clock.ms)
			for f in list(clock.callback):
				f()
		raise AssertionError("the clocks never end")


class eTimer:
	def __init__(self):
		self.callback, self.at = [], None
		Loop.clocks.append(self)

	def start(self, ms, single=False):
		self.ms, self.single, self.at = ms, single, Loop.now + ms

	def stop(self):
		self.at = None

	def isActive(self):
		return self.at is not None


def module(name, **attributes):
	m = types.ModuleType(name)
	m.__path__ = []
	m.__dict__.update(attributes)
	sys.modules[name] = m
	if "." in name:
		parent, _dot, short = name.rpartition(".")
		setattr(sys.modules[parent], short, m)
	return m


def load(name, path):
	spec = importlib.util.spec_from_file_location(name, str(PY / path))
	m = importlib.util.module_from_spec(spec)
	sys.modules[name] = m
	spec.loader.exec_module(m)
	setattr(sys.modules[name.rpartition(".")[0]], name.rpartition(".")[2], m)
	return m


class Size:
	def width(self):
		return 836

	def height(self):
		return 648


class Instance:
	"""The native side: accepts anything."""
	def size(self):
		return Size()

	def __getattr__(self, name):
		return lambda *a, **k: None


class GUISkin:
	def __init__(self):
		self.instance, self.onLayoutFinish, self.summaries = Instance(), [], []

	def setTitle(self, title):
		self.windowTitle = title

	def createSummary(self):
		return None

	def addSummary(self, summary):
		pass

	def removeSummary(self, summary):
		pass

	def close(self):
		pass


class Component:
	def __init__(self, *a, **k):
		self.text, self.list, self.index, self.instance, self.l = "", [], 0, Instance(), Instance()

	def setText(self, text):
		self.text = text

	def setList(self, rows):
		self.list = rows

	def moveToIndex(self, i):
		self.index = i

	def getSelectionIndex(self):
		return self.index

	def getCurrent(self):
		return self.list[self.index] if self.list else None

	def nothing(self, *a, **k):
		pass

	execBegin = execEnd = destroy = onShow = onHide = show = hide = setEnabled = selectionEnabled = nothing


class Remote:
	kmNone, kmAscii = 0, 1

	@classmethod
	def getInstance(cls):
		return cls()

	def getKeyboardMode(self):
		return 0

	def setKeyboardMode(self, mode):
		pass


module("enigma", eTimer=eTimer, eRCInput=Remote, eListboxPythonMultiContent=object, getDesktop=lambda i: Instance(), gFont=lambda *a: a,
	gRGB=lambda c: c, getPrevAsciiCode=lambda: 0, RT_HALIGN_LEFT=0, RT_HALIGN_RIGHT=2, RT_HALIGN_CENTER=4, RT_VALIGN_CENTER=8)
for package in ("Tools", "Components", "Components.Sources", "Screens"):
	module(package)
module("Tools.Profile", profile=lambda *a: None)
module("Tools.NumericalTextInput", NumericalTextInput=lambda *a, **k: types.SimpleNamespace(nextKey=lambda: None))
module("Components.GUISkin", GUISkin=GUISkin)
module("Components.Sources.Source", Source=type("Source", (Component,), {}))
module("Components.GUIComponent", GUIComponent=Component)
module("Components.ActionMap", ActionMap=Component, HelpableActionMap=Component)
module("Components.Button", Button=Component)
module("Components.Label", Label=Component)
module("Components.MenuList", MenuList=Component)
module("Components.MultiContent", MultiContentEntryText=lambda **k: k)
boundFunction = load("Tools.BoundFunction", "Tools/BoundFunction.py").boundFunction
load("Tools.HdsRezultatDialog", "Tools/HdsRezultatDialog.py")
Screen = load("Screens.Screen", "Screens/Screen.py").Screen


class Window(Screen):
	"""Any window opened by the editor: what it was asked for is kept, the test answers for the user."""
	def __init__(self, session, *a, **k):
		Screen.__init__(self, session)
		self.asked = a
		session.opened.append((type(self).__name__, a[0] if a and isinstance(a[0], str) else k.get("title", "")))


class MessageBox(Window):
	TYPE_YESNO, TYPE_INFO, TYPE_WARNING, TYPE_ERROR = range(4)


class ChoiceBox(Window):
	pass


class HdsEditorCanaleAjutor(Window):
	pass


class HdsEditorCanaleFiltre(Window):
	pass


class HdsEditorCanaleBife(Window):
	pass


class Below(Screen):
	"""The channel list the editor was opened from."""


module("Screens.HelpMenu", HelpableScreen=type("HelpableScreen", (), {"__init__": lambda self: None}))
module("Screens.ChoiceBox", ChoiceBox=ChoiceBox)
module("Screens.MessageBox", MessageBox=MessageBox)
module("Screens.VirtualKeyBoard", VirtualKeyBoard=type("VirtualKeyBoard", (Window,), {}))
E = None
for name in ("HdsListeText", "HdsEditorCanaleDate", "HdsEditorCanaleUnelte", "HdsEditorCanale"):
	E = load("Components." + name, "Components/%s.py" % name)
G = None
for name in ("HdsEditorCanaleLogica", "HdsEditorCanaleLegatura"):
	G = load("Screens." + name, "Screens/%s.py" % name)
Editor = load("Screens.HdsEditorCanale", "Screens/HdsEditorCanale.py").HdsEditorCanale
module("Screens.HdsEditorCanaleUnelte", HdsEditorCanaleAjutor=HdsEditorCanaleAjutor, HdsEditorCanaleFiltre=HdsEditorCanaleFiltre,
	HdsEditorCanaleBife=HdsEditorCanaleBife, sfaturi_vazute=lambda: True)
Repair = module("Components.HdsReparaBuchete", works=False)
Repair.lucreaza = lambda: Repair.works
# the wait of the common part is counted on the same clock as the timers
E.time = types.SimpleNamespace(monotonic=lambda: Loop.now / 1000.0, time=lambda: Loop.now / 1000.0)


def real_session():
	tree = ast.parse((ROOT / "mytest.py").read_text(encoding="utf-8"))
	node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Session")
	place = {"Screen": Screen, "Screens": sys.modules["Screens"], "boundFunction": boundFunction, "eTimer": eTimer, "SimpleSummary": None,
		"HdsJurnal": Instance(), "HdsAnimatiiFerestre": None, "HdsDeschidereAmanata": None, "HdsBetaTester": None,
		"print_exc": __import__("traceback").print_exc, "stdout": sys.stdout}
	exec(compile(ast.Module([node], []), "mytest.py", "exec"), place)
	return place["Session"]


class Session(real_session()):
	def __init__(self):
		self.delay_timer = eTimer()
		self.delay_timer.callback.append(self.processDelay)
		self.current_dialog = self.summary = None
		self.dialog_stack, self.summary_stack, self.opened, self.in_exec = [], [], [], False

	def instantiateDialog(self, screen, *a, **k):
		dialog = screen(self, *a, **k)
		for f in dialog.onLayoutFinish:
			f()
		return dialog

	def instantiateSummaryDialog(self, *a, **k):
		return types.SimpleNamespace(show=lambda: None, hide=lambda: None, doClose=lambda: None)

	def handleScreenCrash(self, screen, error, tb):
		raise error


class LostList:
	"""An editing session taken over by the web page: the common part refuses every operation."""
	def __init__(self):
		self.valid, self.refused = True, 0

	def valida(self):
		return self.valid

	def nesalvate(self):
		return 0

	def lucreaza(self):
		return False

	def inchide(self):
		pass

	def sterge_nelegat(self, *a):
		self.refused += 1
		raise E.Preluat("web")


class EditorWindows(unittest.TestCase):
	def setUp(self):
		Loop.now, Loop.clocks = 0, []
		self.out = io.StringIO()
		quiet = contextlib.redirect_stdout(self.out)
		quiet.__enter__()
		self.addCleanup(quiet.__exit__, None, None, None)
		E._DESCHIDERI.clear()
		E._ZAVOR["s"] = None
		del E._ASCULTATORI[:]
		Repair.works = True
		self.session = Session()
		self.below = self.session.open(Below)
		self.results = []

	def editor(self, **k):
		e = self.session.openWithCallback(lambda *r: self.results.append(r), Editor, **k)
		self.assertIsInstance(e, Editor)
		Loop.run(40)          # the editor asks for the list and starts to wait for the repair
		return e

	def with_list(self, **k):
		"""The editor with its list already read."""
		e = self.editor(**k)
		E.anuleaza_deschidere("tv")
		e.lucru, e.s = "", G.Sesiune(LostList())
		for name in ("_incarcaSursa", "_incarcaBuchet", "_pozitieInitiala", "_arata", "_legaTastatura"):
			setattr(e, name, lambda *a, **k: None)
		return e

	def titles(self, kind="MessageBox"):
		return [text for name, text in self.session.opened if name == kind]

	def in_front(self, screen):
		self.assertIs(self.session.current_dialog, screen)
		self.assertTrue(self.session.in_exec)
		self.assertTrue(screen.shown, "in front, but hidden")

	REPAIR = "Lista de canale se repară acum. Încearcă din nou peste câteva secunde."

	# ---- the report: the wait for the repair ends late, between two windows

	def test_exit_before_the_answer(self):
		e = self.editor()
		Loop.run(29900)
		Loop.late(500)
		e.keyExit()
		Loop.run(60000)
		self.assertEqual(self.session.opened, [], "a closed editor opened a window")
		self.assertEqual(self.results, [(False,)])
		self.in_front(self.below)

	def test_window_above_closing_when_the_answer_comes(self):
		e = self.editor()
		e.keyAjutor()
		help_window = self.session.current_dialog
		Loop.run(29900)
		Loop.late(500)
		help_window.close(False)
		Loop.run()
		self.assertEqual(self.titles(), [self.REPAIR])
		self.session.current_dialog.close()
		Loop.run(60000)
		self.assertEqual(self.titles(), [self.REPAIR], "said once")
		self.in_front(self.below)

	def test_window_above_stays_open(self):
		e = self.editor()
		e.keyAjutor()
		help_window = self.session.current_dialog
		Loop.run(60000)
		self.assertEqual(self.titles(), [])
		self.in_front(help_window)
		help_window.close(False)
		Loop.run()
		self.assertEqual(self.titles(), [self.REPAIR])

	def test_exit_after_the_window_above(self):
		"""The answer waited under the help; the editor is closed before the message has its turn."""
		e = self.editor()
		e.keyAjutor()
		Loop.run(60000)
		self.session.current_dialog.close(False)
		self.session.processDelay()
		self.session.delay_timer.stop()
		e.keyExit()
		Loop.run(60000)
		self.assertEqual(self.titles(), [])
		self.in_front(self.below)

	def test_answer_with_the_editor_in_front(self):
		self.editor()
		Loop.run(31000)
		self.assertEqual(self.titles(), [self.REPAIR])

	# ---- two errors in a row

	def test_two_errors_one_message(self):
		e = self.editor()
		e.keyAjutor()
		help_window = self.session.current_dialog
		Loop.run(29900)
		Loop.late(500)
		help_window.close(False)
		e._sesiuneEroare(G.Eroare("first"))
		e._sesiuneEroare(G.Eroare("second"))
		E.anuleaza_deschidere("tv")
		Loop.run()
		self.assertEqual(self.titles(), ["second"])
		e._sesiuneEroare(G.Eroare("third"))          # with the message on the screen
		self.session.current_dialog.close()
		Loop.run(60000)
		self.assertEqual(self.titles(), ["second"])
		self.in_front(self.below)

	def test_a_new_attempt_has_its_own_message(self):
		"""Editing is moved here from the web page, and the list is under repair again: that error is told too."""
		Repair.works = False
		E._ZAVOR["s"] = types.SimpleNamespace(cine="web", nume="", de_la=0, id_client="x", nesalvate=lambda: 0, lucreaza=lambda: False,
			_expirata=lambda: False, _elibereaza=lambda why: E._ZAVOR.update(s=None))
		e = self.editor()
		self.assertEqual(len(self.titles()), 1)
		Repair.works = True
		self.session.current_dialog.close(True)
		Loop.run(1000)
		self.in_front(e)
		self.assertEqual(len(self.titles()), 1)
		Loop.run(31000)
		self.assertEqual(self.titles()[1:], [self.REPAIR])

	# ---- the other background answers of the editor

	def test_editing_moved_to_the_web_page(self):
		moved = "Editarea a trecut în interfața web. Editorul de aici se închide."
		for closing in (True, False):
			with self.subTest(closing=closing):
				self.setUp()
				e = self.with_list()
				lost = e.s.s
				question = self.session.openWithCallback(boundFunction(e._raspunsNelegat, "b"), ChoiceBox)
				# a list from the stick was on its way too: its question must not take the place of the message
				e.fir.la, e.fir.rez = (lambda r: e._listaCitita("a.zip", r), None), ("gata", ("/tmp/x", {"servicii": 1}))
				e.fir.ceas.start(100, False)
				if closing:
					question.close(True)
				lost.valid = False
				e._eveniment("preluat")
				e._eveniment("preluat")
				Loop.run(1000)
				self.assertEqual(self.titles(), [moved])
				self.assertEqual(lost.refused, 1 if closing else 0)
				self.session.current_dialog.close()
				Loop.run()
				if not closing:
					self.in_front(question)
					question.close(True)          # the editor under it has closed: nobody takes the answer
					Loop.run()
				self.assertEqual(self.titles(), [moved])
				self.assertEqual(self.titles("ChoiceBox"), [""])
				self.in_front(self.below)

	def test_windows_asked_for_by_other_answers(self):
		answers = {
			"list from the stick": lambda e: e._listaCitita("/media/usb/a.zip", ("/tmp/x", {"servicii": 1})),
			"filters of a new bouquet": lambda e: e._buchetNouFiltre(),
		}
		for name, answer in answers.items():
			for leaves in (False, True):
				with self.subTest(name, leaves=leaves):
					self.setUp()
					e = self.with_list()
					e._index = lambda: object()
					e.keyAjutor()
					self.session.opened.clear()
					self.session.current_dialog.close(False)
					if leaves:
						Loop.run()
						e.close(False)
					answer(e)
					self.assertEqual(self.session.opened, [])
					Loop.run()
					self.assertEqual(len(self.session.opened), 0 if leaves else 1)
					if leaves:
						self.in_front(self.below)
					else:
						self.session.current_dialog.close(None)
						Loop.run()
						self.in_front(e)


if __name__ == "__main__":
	unittest.main()
