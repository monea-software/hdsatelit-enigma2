# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Mouse in File Commander (the two-panel navigator on the TV), without changing the plugin.

WHY (Eduard, 14.11.2026 18:56): with the mouse connected to the receiver, in File Commander, click, double-click, wheel, and
colored buttons were already working (Components/HdsMouseEcran.py), but:
- clicking in the other panel only moved the selection there; the plugin's active panel (SOURCELIST / TARGETLIST) remained the
  old one until left / right key, so the yellow key copied everything from the old panel;
- dragging between panels did not copy (MouseEcran.tras only knows the scrollbar).
As in the /files web page: simple drag copies, Shift + drag moves, and the question is that of the plugin keys.

HOW: MouseEcran.gest gives the gesture first to the screen that has hdsGestMouse; for plugin screens (FileCommanderScreen
and FileCommanderScreenFileSelect) the adapter here takes the place of that method. It uses only what the plugin has
in its public source (OE-Alliance, oe-alliance-plugins/FileCommander, src/FileCommander/ui.py): list_left /
list_right components, SOURCELIST attribute, listLeft() / listRight() methods (changes active panel, like left /
right keys) and goYellow() / goGreen() (copies / moves the chosen element from the active panel to the other, with their
question). If a plugin version lacks any of these, the adapter returns None and the gesture proceeds as before.
- click (single click) on a row in the inactive panel: panel becomes active and the row is selected (not opened); second
  click or double-click opens it, via MouseEcran, as in any list;
- drag from a row of one panel and dropped in the other panel: the panel from which it left becomes active, the dragged row is
  selected and yellow is pressed (copy) or, with Shift held, green (move). Dropped in the same panel or outside: nothing;
- drag started on the scrollbar: works as before (MouseEcran). Shift:
comes from the web page with the gesture (mod); from the USB mouse it is read from the kernel from the keyboard connected
to the receiver (same reader as channel editor, Screens.HdsEditorCanale.TastaturiNucleu).
In the multi-select screen (FileCommanderScreenFileSelect) the plugin's goYellow / goGreen work with checked elements
(selectedFiles), not with the dragged row: dragging copies / moves what is checked, as in the web page.
"""

ECRANE = ("FileCommanderScreen", "FileCommanderScreenFileSelect")
LISTE = ("list_left", "list_right")
SHIFT = frozenset((42, 54))   # KEY_LEFTSHIFT, KEY_RIGHTSHIFT


def _jurnal(text):
	print("[HdsMouseFileCommander] %s" % text)


def _cititorShiftNucleu():
	"""Codes of Shift / Ctrl keys currently pressed on the receiver keyboards, or None."""
	try:
		from Screens.HdsEditorCanale import TastaturiNucleu
	except Exception:
		return None
	return TastaturiNucleu()


class AdaptorFileCommander(object):
	"""Mouse gestures on plugin screens. Remembers only the drag started in a row."""

	def __init__(self, citeste_taste=None):
		self._citeste = citeste_taste
		self._cititor_cautat = citeste_taste is not None
		self._tras = None

	@staticmethod
	def potrivit(ecran):
		if ecran is None or type(ecran).__name__ not in ECRANE:
			return False
		for nume in ("listLeft", "listRight", "goYellow", "goGreen"):
			if not callable(getattr(ecran, nume, None)):
				return False
		return all(_componenta(ecran, n) is not None for n in LISTE)

	def pentru(self, ecran):
		"""Function of the hdsGestMouse form for the screen, or None if the screen is not the plugin's."""
		if not self.potrivit(ecran):
			return None

		def gest(fel, x=None, y=None, clicuri=1, pasi=0, x0=None, y0=None, nou=False, text="", mod=None):
			return self.gest(ecran, fel, x, y, clicuri, x0, y0, nou, mod)
		return gest

	# ------------------------------------------------------------------ gestures
	def gest(self, ecran, fel, x, y, clicuri=1, x0=None, y0=None, nou=False, mod=None):
		if fel == "clic" and clicuri < 2:
			return self._clic(ecran, x, y)
		if fel in ("clic", "dublu"):
			# double-click directly in the inactive panel: first active panel, then OK via MouseEcran (opens in the correct panel)
			gasit = _listaSub(ecran, x, y)
			if gasit is not None and not gasit[1].peBara(x):
				_activeaza(ecran, gasit[0])
			return None
		if fel == "drag":
			return self._tragere(ecran, x0 if x0 is not None else x, y0 if y0 is not None else y, nou)
		if fel == "dragend":
			return self._lasare(ecran, x, y, mod)
		return None

	def _clic(self, ecran, x, y):
		gasit = _listaSub(ecran, x, y)
		if gasit is None:
			return None
		nume, lista = gasit
		if lista.peBara(x) or _componenta(ecran, nume) is getattr(ecran, "SOURCELIST", None):
			return None
		rand = lista.randSub(y)
		_activeaza(ecran, nume)
		if _componenta(ecran, nume) is not getattr(ecran, "SOURCELIST", None):
			return None   # the plugin has not changed the panel (still working): click works as before
		if rand < lista.total():
			lista.inst.moveSelectionTo(rand)
		return {"facut": "selectie", "ecran": type(ecran).__name__, "lista": nume, "rand": lista.inst.getCurrentIndex(),
			"panou": "activ"}

	def _tragere(self, ecran, x0, y0, nou):
		if nou or self._tras is None or self._tras[0] != id(ecran):
			self._tras = None
			gasit = _listaSub(ecran, x0, y0)
			if gasit is None or gasit[1].peBara(x0):
				return None   # drag on the bar or outside lists: MouseEcran
			nume, lista = gasit
			rand = lista.randSub(y0)
			self._tras = (id(ecran), nume, rand if rand < lista.total() else None)
		return {"facut": "nimic", "ecran": type(ecran).__name__, "tras": True, "lista": self._tras[1]}

	def _lasare(self, ecran, x, y, mod):
		tras, self._tras = self._tras, None
		if tras is None or tras[0] != id(ecran):
			return None   # the drag was not ours (scrollbar): MouseEcran
		rez = {"facut": "nimic", "ecran": type(ecran).__name__}
		sursa, rand = tras[1], tras[2]
		gasit = _listaSub(ecran, x, y)
		if rand is None or gasit is None or gasit[0] == sursa:
			return rez
		_activeaza(ecran, sursa)
		comp = _componenta(ecran, sursa)
		if comp is not getattr(ecran, "SOURCELIST", None):
			return rez
		try:
			comp.instance.moveSelectionTo(rand)
		except Exception as e:
			_jurnal("randul tras nu se alege: %r" % (e,))
			return rez
		muta = self._shift(mod)
		(ecran.goGreen if muta else ecran.goYellow)()
		rez.update(facut="mutare" if muta else "copiere", lista=sursa, rand=rand, tinta=gasit[0])
		return rez

	def _shift(self, mod):
		if mod is not None:
			return "shift" in mod
		if not self._cititor_cautat:
			self._cititor_cautat = True
			self._citeste = _cititorShiftNucleu()
		if self._citeste is None:
			return False
		try:
			apasate = self._citeste()
		except Exception:
			return False
		finally:
			inchide = getattr(self._citeste, "inchide", None)
			if callable(inchide):
				inchide()   # devices are reopened at the next release (we do not hold fds while enigma2 runs)
		return bool(apasate and set(apasate) & SHIFT)


def _componenta(ecran, nume):
	try:
		comp = ecran[nume]
	except (KeyError, TypeError, IndexError):
		return None
	return comp if getattr(comp, "instance", None) is not None else None


def _listaSub(ecran, x, y):
	"""(list name, List from HdsMouseEcran) for list_left / list_right under (x, y), or None."""
	if x is None or y is None:
		return None
	from Components.HdsMouseEcran import Lista, _dreptunghi
	for nume in LISTE:
		comp = _componenta(ecran, nume)
		if comp is None:
			continue
		try:
			if not comp.instance.isVisible():
				continue
			r = _dreptunghi(comp.instance)
		except Exception:
			continue
		if r[2] > 0 and r[3] > 0 and r[0] <= x < r[0] + r[2] and r[1] <= y < r[1] + r[3]:
			return nume, Lista(nume, comp, comp.instance, r)
	return None


def _activeaza(ecran, nume):
	"""The `nume` panel becomes active, like the left/right key of the plugin."""
	if _componenta(ecran, nume) is getattr(ecran, "SOURCELIST", None):
		return
	try:
		(ecran.listLeft if nume == "list_left" else ecran.listRight)()
	except Exception as e:
		_jurnal("panoul nu se schimba: %r" % (e,))
