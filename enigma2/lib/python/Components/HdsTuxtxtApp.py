# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Interfata publica a aplicatiei teletext, pe vizualizatorul propriu."""


class _Semnal:
	def __init__(self):
		self._apeluri = []

	def get(self):
		return self._apeluri


def _sesiune():
	from Screens.InfoBar import InfoBar
	bara = InfoBar.instance
	session = getattr(bara, "session", None)
	if session is None:
		raise RuntimeError("teletext session unavailable")
	return session


class Aplicatie:
	def __init__(self):
		self.appClosed = _Semnal()
		self._dialog = self._session = self._timer = None
		self._marire = 0

	def startUi(self):
		if self._dialog is not None or self._timer is not None:
			return
		import threading
		if threading.current_thread() is not threading.main_thread():
			raise RuntimeError("teletext UI requires main thread")
		from enigma import eTimer
		self._session = _sesiune()
		self._timer = eTimer()
		self._timer.callback.append(self._porneste)
		# Apelul poate veni din constructorul ferestrei pluginului. Aceasta
		# trebuie intai sa intre in executie, inainte sa deschidem vizualizatorul.
		self._timer.start(1, True)

	def _opresteCeas(self):
		ceas, self._timer = self._timer, None
		if ceas is not None:
			ceas.stop()
			if self._porneste in ceas.callback:
				ceas.callback.remove(self._porneste)

	def _porneste(self):
		self._opresteCeas()
		session = self._session
		if session is None:
			return
		try:
			from Screens.HdsTeletext import HdsTeletext
			self._marire = 0
			self._dialog = session.openWithCallback(self._inchis, HdsTeletext)
		except Exception as error:
			print("[HdsTuxtxtApp] pornire esuata: %s" % type(error).__name__)
			self._inchis()

	def _inchis(self, *result):
		self._opresteCeas()
		self._dialog = self._session = None
		self._marire = 0
		for callback in tuple(self.appClosed.get()):
			try:
				callback()
			except Exception as error:
				print("[HdsTuxtxtApp] callback esuat: %s" % type(error).__name__)

	def handleKey(self, key):
		if not isinstance(key, int) or isinstance(key, bool):
			return False
		dialog = self._dialog
		if key == 31 and self._timer is not None:
			self._inchis()
			return True
		if dialog is None:
			return False
		if 0 <= key <= 9:
			dialog.cifra(key)
		elif key in (10, 11):
			dialog.subpagina(1 if key == 10 else -1)
		elif key in (12, 13):
			dialog.pas(1 if key == 12 else -1)
		elif key == 14:
			dialog.tine()
		elif key in (15, 22):
			dialog.schimbaMod()
		elif key in (16, 31):
			dialog.close()
		elif key in (17, 18, 19, 20):
			dialog.culoare({17: 1, 18: 2, 19: 0, 20: 3}[key])
		elif key == 21:
			widget = dialog["pagina"].instance
			if widget is None or not hasattr(widget, "setMarire"):
				return False
			self._marire = (self._marire + 1) % 3
			widget.setMarire(self._marire)
		elif key == 23:
			dialog.schimbaAscuns()
		elif key == 24:
			dialog.meniu()
		else:
			return False
		return True


_instanta = None


def instanta():
	global _instanta
	if _instanta is None:
		_instanta = Aplicatie()
	return _instanta
