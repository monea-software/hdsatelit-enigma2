# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDeschidereAmanata.py: a foreign plugin that opens a screen just when the TV is between two windows no longer crashes; the
# screen opens after a moment, when there is again a modal screen on top.
#
# Why (TODO 15.11 08:15, Vu+ Solo 4K, NeoBoot v10, NBM agent, round-0013): NeoBoot shows a "BOOTING" window when the user chooses
# an image and starts the change; when the change exits with an error, the plugin closes the window and, in the same call, opens
# the message with the error. Session.close does execEnd on the spot (the screen underneath returns only at processDelay,
# from the 0 ms clock), so Session.open crashed with "modal open are allowed only from a screen which is modal!": the user
# didn't see why the chosen image didn't start, and the plugin report left to us. The same crash occurs for a plugin that opens
# another screen from its screen constructor (then the plugin screen didn't open either).
#
# What it does: Session.open and Session.openWithCallback ask deAmanat() only when it would have thrown the error (dialog_stack
# full and in_exec false). If the call comes directly from a foreign plugin (first frame outside mytest.py, by
# boundFunction and by code run from text is in Plugins/Extensions or Plugins/SystemPlugins and is not the image's,
# HdsPluginExtern.pluginDinCale), the opening enters the
# queue and open returns None (like for a screen that could not be built). A clock opens it when the session again has a screen in
# execution and no closing pending (in_exec and delay_timer stopped), with the plugin callback, in the order of requests. After
# ATTEMPTS steps without a modal screen, the request moves to Notifications (shown when the channel bar returns), it is not lost.
#
# Image code does not pass through here by itself: it receives the error as before (e.g., the search web page catches it and
# tells the user to try again). Image code called by a key or by an event at any moment asks for it: deschide() below
# (LOT2212A: the POWER key, the calibration film without a decoder). The plugin does not change.

from __future__ import print_function

import os
import sys
from functools import partial
from traceback import print_exc

PAS_MS = 50
INCERCARI = 100		# 5 s
# frames through which it passes further: the session, this module and boundFunction (plugins often call
# boundFunction(self.session.open, Screen, ...), which just passes the call).
FISIERE_SESIUNE = ("mytest.py", "mytest.pyc", "StartEnigma.py", "StartEnigma.pyc", "HdsDeschidereAmanata.py",
	"HdsDeschidereAmanata.pyc", "BoundFunction.py", "BoundFunction.pyc")
# code run from text (exec): NeoBoot runs its plugin.py like this ("<string>" on the stack); it searches further for who
# called it, and if no plugin file is found, the error remains as before.
FARA_FISIER = ("<string>",)

_coada = []
_ceas = [None]


def _jurnal(text):
	print("[HdsDeschidereAmanata] %s" % text)


def pluginApelant(cadru):
	"""(type, name) of the foreign plugin from which the call comes (first frame outside the session), or None."""
	while cadru is not None:
		cale = cadru.f_code.co_filename or ""
		if cale not in FARA_FISIER and os.path.basename(cale.replace("\\", "/")) not in FISIERE_SESIUNE:
			try:
				from Components import HdsPluginExtern
				return HdsPluginExtern.pluginDinCale(cale)
			except Exception as e:
				_jurnal("pluginul apelant: %r" % (e,))
				return None
		cadru = cadru.f_back
	return None


def _pluginCallback(callback):
	"""Public owner of a compiled callback, without importing its module."""
	for _ in range(8):
		if not isinstance(callback, partial):
			break
		callback = callback.func
	module = [getattr(callback, "__module__", "")]
	legat = getattr(callback, "__self__", None)
	if legat is not None:
		module.append(getattr(type(legat), "__module__", ""))
	for modul in module:
		if not isinstance(modul, str):
			continue
		parti = modul.split(".")
		for i, parte in enumerate(parti[:-2]):
			if parte == "Plugins" and parti[i + 1] in ("Extensions", "SystemPlugins") and parti[i + 2] \
					and not any(c in parti[i + 2] for c in ("/", "\\", "\0", "\n", "\r")):
				from Components import HdsPluginExtern
				p = HdsPluginExtern.pluginDinCale("/Plugins/%s/%s/plugin.py" % (parti[i + 1], parti[i + 2]))
				if p is not None:
					return p
	return None


def deAmanat(sesiune):
	"""Name of the foreign plugin that requested the opening, if it can be deferred; otherwise None (error remains)."""
	try:
		p = pluginApelant(sys._getframe(1))
		if p is None:
			# Compiled functions do not always have a Python frame. Our callers keep
			# the callback or class active; only these known places know the owner.
			cadru = sys._getframe(1)
			while cadru is not None:
				functie = cadru.f_code.co_name
				modul = cadru.f_globals.get("__name__")
				callback = None
				invocator = False
				if os.path.basename(cadru.f_code.co_filename.replace("\\", "/")) in FISIERE_SESIUNE:
					if functie in ("processDelayHds", "processDelay"):
						callback = cadru.f_locals.get("callback")
						invocator = True
					elif functie == "create":
						callback = cadru.f_locals.get("screen")
						invocator = True
				elif modul == "Components.ActionMap" and functie == "action":
					invocator = True
					harta = getattr(cadru.f_locals.get("self"), "actions", None)
					actiune = cadru.f_locals.get("action")
					if isinstance(harta, dict) and isinstance(actiune, str):
						callback = harta.get(actiune)
				elif isinstance(modul, str) and modul.startswith(("Screens.", "Components.", "Tools.", "Plugins.")):
					# An intermediate own frame is not covered by the owner of an action below.
					break
				p = _pluginCallback(callback) if callable(callback) else None
				if invocator:
					break
				cadru = cadru.f_back
	except Exception as e:
		_jurnal("deAmanat: %r" % (e,))
		return None
	return p[1] if p else None


def numeEcran(screen):
	return getattr(screen, "__name__", None) or str(screen)


def eMesaj(screen):
	"""True for MessageBox and screens made from it (only their text is written to the log: other screens receive in
	text= e.g., the current value of a field, which can be a password)."""
	return any(getattr(c, "__name__", "") == "MessageBox" for c in getattr(screen, "__mro__", ()))


def textCerut(screen, arguments, kwargs):
	"""Text of a requested MessageBox, on one line, full (RULE 0, ASI7: including passwords, addresses and user data);
	"" for another screen, without text or when cleaning cannot be done. HDSatelit 0.7.7 (NBT, TODO 15.11 10:30 NBM): NeoBoot v10
	puts here the last line written by switch_image.py when the image change exits with error; it doesn't remain elsewhere (script
	output stays only in plugin memory, doesn't enter /tmp/neoboot-aurora-sync.log), and with the deferral the plugin report
	no longer leaves either."""
	if not eMesaj(screen):
		return ""
	try:
		brut = _textFereastra(None, arguments, kwargs)
		if not brut:
			return ""
		# Full, including addresses and passwords (RULE 0, ASI7: in the image nothing is masked until after 1.0).
		return _unRand("%s" % (brut,))
	except Exception:
		return ""


def _laPaznic(text):
	"""Line in the watchdog log (leaves in every tester packet, no daily limit; interface log leaves at most 3
	times a day and only the last 64 KB). Do not discard."""
	try:
		from Components import HdsPaznic
		HdsPaznic.jurnalPaznic(text)
	except Exception as e:
		_jurnal("jurnalul paznicului: %r" % (e,))


def amana(sesiune, plugin, callback, screen, arguments, kwargs, dupa=None):
	"""Queues the opening; returns None (screen does not exist yet)."""
	text = textCerut(screen, arguments, kwargs)
	_coada.append({"sesiune": sesiune, "plugin": plugin, "callback": callback, "screen": screen,
		"arguments": tuple(arguments), "kwargs": dict(kwargs), "incercari": 0, "text": text, "dupa": dupa})
	_jurnal("%s: %s cerut cand nu era niciun ecran modal (o fereastra se inchidea sau se construia); se deschide indata ce "
		"este%s" % (plugin, numeEcran(screen), ("; textul: " + text) if text else ""))
	if text:
		_laPaznic("%s: %s deschis dupa o clipa (nu era niciun ecran modal); textul: %s" % (
			plugin if plugin == "HD Satelit" else "plugin extern %s" % plugin, numeEcran(screen), text))
	_pornesteCeas(0)
	return None


def poateDeschide(sesiune):
	"""True when a screen is in execution and no closing is waiting (processDelay has passed)."""
	if not getattr(sesiune, "in_exec", False) or getattr(sesiune, "current_dialog", None) is None:
		return False
	ceas = getattr(sesiune, "delay_timer", None)
	try:
		return not (ceas is not None and ceas.isActive())
	except Exception:
		return True


def _pornesteCeas(ms):
	if _ceas[0] is None:
		from enigma import eTimer
		_ceas[0] = eTimer()
		_ceas[0].callback.append(pas)
	_ceas[0].start(ms, True)


def deschide(sesiune, screen, *arguments, callback=None, dupa=None, **kwargs):
	"""LOT2212A, for image code: opens now, or, when the session is between two windows, as soon as it can (returns None then).
	dupa(screen) is called with the opened screen in both cases."""
	if getattr(sesiune, "dialog_stack", None) and not getattr(sesiune, "in_exec", True):
		amana(sesiune, "HD Satelit", callback, screen, arguments, kwargs, dupa)
		return None
	dlg = sesiune.open(screen, *arguments, **kwargs) if callback is None else \
		sesiune.openWithCallback(callback, screen, *arguments, **kwargs)
	if dupa is not None and dlg is not None:
		dupa(dlg)
	return dlg


def _deschide(c):
	s = c["sesiune"]
	try:
		if c["callback"] is not None:
			dlg = s.openWithCallback(c["callback"], c["screen"], *c["arguments"], **c["kwargs"])
		else:
			dlg = s.open(c["screen"], *c["arguments"], **c["kwargs"])
		if c.get("dupa") is not None and dlg is not None:
			c["dupa"](dlg)
		_jurnal("%s: %s deschis" % (c["plugin"], numeEcran(c["screen"])))
	except Exception:
		_jurnal("%s: %s nu s-a deschis:" % (c["plugin"], numeEcran(c["screen"])))
		print_exc(file=sys.stdout)


def _laNotificari(c):
	try:
		from Tools import Notifications
		if c["callback"] is not None:
			Notifications.AddNotificationWithCallback(c["callback"], c["screen"], *c["arguments"], **c["kwargs"])
		else:
			Notifications.AddNotification(c["screen"], *c["arguments"], **c["kwargs"])
		_jurnal("%s: %s tot fara ecran modal dupa %d ms; se arata cand revine bara canalului%s" % (c["plugin"],
			numeEcran(c["screen"]), PAS_MS * INCERCARI, ("; textul: " + c["text"]) if c.get("text") else ""))
	except Exception:
		_jurnal("%s: %s nu s-a putut pune nici in notificari:" % (c["plugin"], numeEcran(c["screen"])))
		print_exc(file=sys.stdout)


def pas():
	"""Timer: opens in order what is possible; True if something remains in the queue."""
	while _coada:
		c = _coada[0]
		if poateDeschide(c["sesiune"]):
			_coada.pop(0)
			_deschide(c)
			continue
		c["incercari"] += 1
		if c["incercari"] >= INCERCARI:
			_coada.pop(0)
			_laNotificari(c)
			continue
		break
	if _coada:
		_pornesteCeas(PAS_MS)
		return True
	return False


# ------------------------------------------------------------------ windows opened before InfoBar's HDSatelit
# 0.7.6 (ASF, assistance 222923, Octagon SF8008 0.7.5, TODO 15.11 10:58): a plugin opens a window at session start (sessionstart),
# for example MessageBox "Error", when there is no screen yet. Opening succeeds, then InfoBar is placed over it, and the
# window remains under the channel bar at every startup: the user doesn't see it and can't close it, and the team saw
# only its name in assistance. Now: (1) every window
# opened before InfoBar enters the log with the screen, title, text and file (with row) from which it was opened (Session.open
#     calls laDeschidere); (2) after InfoBar has started and is
# the top screen, with no closing pending, shown windows remaining under it are brought to the front, in their order (the
#     one opened last on top), with the summary stack (front display) rearranged the same way (runNextScreen calls
#     dupaInfoBar). The user sees it and closes it with OK, like any window. Hidden windows
# (shown false) remain where they are: they weren't made to be seen, and on top they would take the bar's keys. The plugin
# doesn't change; open returns the screen as before (plugins that remember it and close it themselves continue to work).

INAINTE_MAX = 20		# How many windows before the InfoBar are remembered (without InfoBar, e.g., for model watch).
RIDICA_PAS_MS = 500
RIDICA_INCERCARI = 1200	# 10 minutes: at the first boot after an update InfoBar has "What's new" and other announcements above it, which
						# the user can read for a long time; the wait costs a 500 ms timer.
TEXT_MAX = 300

_inainteInfoBar = []	# [(screen, description)]
_infoBar = {"pornit": False, "ecran": None, "sesiune": None, "incercari": 0}
_ceasRidica = [None]


def _scurt(cale):
	cale = cale.replace("\\", "/")
	i = cale.find("/python/")
	return cale[i + len("/python/"):] if i >= 0 else cale


def apelant(cadru):
	"""File and line from which the opening comes (first frame outside the session), or None when the session itself does
	it (InfoBar, wizards, safe mode, from runNextScreen)."""
	while cadru is not None:
		cale = cadru.f_code.co_filename or ""
		if cale not in FARA_FISIER and os.path.basename(cale.replace("\\", "/")) not in FISIERE_SESIUNE:
			return "%s:%d" % (_scurt(cale), cadru.f_lineno or 0)
		cadru = cadru.f_back
	return None


def _unRand(text):
	text = " ".join(("%s" % (text,)).split())
	return text if len(text) <= TEXT_MAX else text[:TEXT_MAX] + "..."


def _componenta(dlg, nume):
	try:
		comp = dlg[nume]
	except Exception:
		return None
	try:
		return comp.getText()
	except Exception:
		return getattr(comp, "text", None)


def _titlu(dlg, kwargs):
	for cheie in ("title", "windowTitle"):
		if kwargs.get(cheie):
			return kwargs[cheie]
	try:
		t = dlg.getTitle()
		if t:
			return t
	except Exception:
		pass
	return _componenta(dlg, "Title") or getattr(dlg, "screenTitle", None) or ""


def _textFereastra(dlg, arguments, kwargs):
	"""Window text: text argument (MessageBox), otherwise the "text" component of the screen."""
	text = kwargs.get("text")
	if text is None and arguments and isinstance(arguments[0], str):
		text = arguments[0]
	if text is None:
		for nume in ("text", "Text"):
			text = _componenta(dlg, nume)
			if text:
				break
	return text or ""


def descriere(dlg, screen, arguments, kwargs, de_unde):
	"""MessageBox "Error": the text (opened from Plugins/Extensions/X/plugin.py:12)."""
	s = numeEcran(screen)
	try:
		titlu = _unRand(_titlu(dlg, kwargs))
		text = _unRand(_textFereastra(dlg, arguments, kwargs))
	except Exception as e:
		titlu, text = "", "(textul nu s-a putut citi: %r)" % (e,)
	if titlu:
		s += ' "%s"' % titlu
	if text:
		s += ": " + text
	return s + " (deschisa din %s)" % de_unde


def laDeschidere(sesiune, dlg, screen, arguments, kwargs):
	"""Called by Session.open after the screen has started: before the InfoBar it remembers the window and who opened it, with a
	line in the log; after the InfoBar it does nothing."""
	if _infoBar["pornit"] or numeEcran(screen) == "InfoBar":
		return
	try:
		# Opened over InfoBar just as it was starting (What's new from its execBegin): it is not underneath.
		if any(type(el[0] if isinstance(el, tuple) else el).__name__ == "InfoBar" for el in sesiune.dialog_stack):
			return
		de_unde = apelant(sys._getframe(1))
		if de_unde is None:
			return
		d = descriere(dlg, screen, arguments, kwargs, de_unde)
		if len(_inainteInfoBar) < INAINTE_MAX:
			_inainteInfoBar.append((dlg, d))
		_jurnal("inaintea InfoBar-ului: %s" % d)
	except Exception as e:
		_jurnal("inaintea InfoBar-ului: %r" % (e,))


def dupaInfoBar(sesiune, infobar):
	"""Called by runNextScreen after InfoBar opening: shown windows remaining under it are brought to the top,
	when InfoBar is the top screen and no closing is waiting (timer lifts)."""
	_infoBar.update(pornit=True, ecran=infobar, sesiune=sesiune, incercari=0)
	if infobar is None or sesiune is None:
		return
	try:
		if _ceasRidica[0] is None:
			from enigma import eTimer
			_ceasRidica[0] = eTimer()
			_ceasRidica[0].callback.append(ridica)
		_ceasRidica[0].start(0, True)
	except Exception as e:
		_jurnal("dupa InfoBar: %r" % (e,))


def _descriereDin(dlg):
	for d, text in _inainteInfoBar:
		if d is dlg:
			return text
	return "%s (deschisa inaintea InfoBar-ului)" % type(dlg).__name__


def _gata():
	del _inainteInfoBar[:]
	_infoBar.update(ecran=None, sesiune=None)


def _aratata(el):
	return isinstance(el, tuple) and len(el) > 1 and bool(el[1])


def ridica():
	"""Timer: windows shown under InfoBar brought to the top; True if still waiting."""
	s, infobar = _infoBar["sesiune"], _infoBar["ecran"]
	if s is None or infobar is None:
		return False
	try:
		if s.current_dialog is not infobar or not poateDeschide(s):
			_infoBar["incercari"] += 1
			if _infoBar["incercari"] >= RIDICA_INCERCARI:
				for el in list(s.dialog_stack):
					if el[0] is not infobar and _aratata(el):
						_jurnal("InfoBar n-a ajuns ecranul de sus in %d s; ramane dedesubt: %s" % (
							RIDICA_PAS_MS * RIDICA_INCERCARI // 1000, _descriereDin(el[0])))
				_gata()
				return False
			_ceasRidica[0].start(RIDICA_PAS_MS, True)
			return True
		stiva = list(s.dialog_stack)
		sus = [i for i, el in enumerate(stiva) if _aratata(el)]
		for el in stiva:
			if not _aratata(el):
				_jurnal("sub InfoBar ramane fereastra ascunsa: %s" % _descriereDin(el[0]))
		if sus:
			if len(s.summary_stack) != len(stiva) + 1:
				_jurnal("stiva rezumatelor nu se potriveste (%d, ecrane %d); raman sub InfoBar: %s" % (len(s.summary_stack),
					len(stiva), "; ".join(_descriereDin(stiva[i][0]) for i in sus)))
			else:
				_aduDeasupra(s, infobar, stiva, sus)
	except Exception:
		_jurnal("aducerea deasupra InfoBar-ului:")
		print_exc(file=sys.stdout)
	_gata()
	return False


def _aduDeasupra(s, infobar, stiva, sus):
	"""Rearranges stack: hidden ones, InfoBar, then shown ones (last opened becomes top screen); summaries the same
	(summary_stack[i + 1] is the summary of dialog_stack[i], session.summary of the top screen)."""
	rezumate = list(s.summary_stack[1:])
	raman = [i for i in range(len(stiva)) if i not in sus]
	ecrane = [stiva[i] for i in raman] + [(infobar, bool(getattr(infobar, "shown", True)))] + [stiva[i] for i in sus]
	rez = [rezumate[i] for i in raman] + [s.summary] + [rezumate[i] for i in sus]
	# InfoBar leaves the top as when opening a screen over it (Session.pushCurrent: keys, hiding).
	s.execEnd(last=False)
	if s.summary is not None:
		s.summary.hide()
	s.dialog_stack[:] = ecrane[:-1]
	s.summary_stack[:] = s.summary_stack[:1] + rez[:-1]
	s.current_dialog = ecrane[-1][0]
	s.summary = rez[-1]
	if s.summary is not None:
		s.summary.show()
	for i in sus:
		_jurnal("adusa deasupra InfoBar-ului: %s" % _descriereDin(stiva[i][0]))
	s.execBegin(first=False, do_show=True)
