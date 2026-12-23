# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Plugins written for other images (file manager, at the end of a copy; a TV guide, when it has a new version) show a short message that
# disappears on its own: Toast.instance.showToast(text, type, timeout); same for session.showInfo/showWarning/showError (mytest.py), as in
# OE-Alliance. The message is the image's message window, shown ON THE SPOT over the open screen (FastScan gives it from the search menu, PiconBrowser
# from its screen), without entering the screen stack: it does not take the keys, the screen underneath continues and can be closed at any time;
# it disappears on its own after timeout. A new message replaces the previous one. When it cannot be shown like this (before the channel
# bar, at boot), it goes through the notification queue (Notifications.AddPopup), as before.


class _Toast:
	TYPE_INFO = 0
	TYPE_WARNING = 1
	TYPE_ERROR = 2
	TYPE_SUCCESS = 3

	def __init__(self):
		self._mesaj = None  # (session, window) shown now
		self._ceas = None

	def showToast(self, text, toastType=TYPE_INFO, timeout=5, *args, **kwargs):
		try:
			from Screens.MessageBox import MessageBox
			fel = MessageBox.TYPE_ERROR if toastType == self.TYPE_ERROR else MessageBox.TYPE_WARNING if toastType == self.TYPE_WARNING else MessageBox.TYPE_INFO
			durata = int(timeout) if isinstance(timeout, (int, float)) and timeout > 0 else 5
			if self._arataPeLoc(str(text), fel, durata):
				return
			from Tools import Notifications
			Notifications.AddPopup(str(text), fel, durata, "HdsToast")
		except Exception as e:
			print("[Toast] %r" % (e,))

	def _arataPeLoc(self, text, fel, durata):
		"""Message window instantiated (not opened with session.open: it does not enter the screen stack, so a plugin that closes its
		screen immediately after the message does not overwrite another current screen), shown and deleted by its timer. -> False when
		there is no session yet (channel bar not built)."""
		try:
			from Screens.InfoBar import InfoBar
			sesiune = getattr(InfoBar.instance, "session", None)
		except Exception:
			sesiune = None
		if sesiune is None:
			return False
		from Screens.MessageBox import MessageBox
		from enigma import eTimer
		self._ascunde()
		# timeout=-1: the window timer would close it via session.close (it would require it to be the current screen); here our timer closes it.
		# zPosition over screens (themes put them between 0 and 10): otherwise the window would stay under the open screen (emulator, 12.11.2026)
		# enable_input=False: without "OK Close" bar (keys go to the screen underneath, message disappears on its own)
		fereastra = sesiune.instantiateDialog(MessageBox, text, fel, timeout=-1, close_on_any_key=False, enable_input=False, zPosition=100)
		fereastra.show()
		self._mesaj = (sesiune, fereastra)
		self._ceas = eTimer()
		self._ceas.callback.append(self._ascunde)
		self._ceas.start(durata * 1000, True)
		return True

	def _ascunde(self):
		mesaj, self._mesaj = self._mesaj, None
		if self._ceas is not None:
			self._ceas.stop()
			self._ceas = None
		if mesaj is not None:
			sesiune, fereastra = mesaj
			try:
				fereastra.hide()
				sesiune.deleteDialog(fereastra)
			except Exception as e:
				print("[Toast] inchiderea mesajului: %r" % (e,))


class Toast(_Toast):
	instance = None


Toast.instance = Toast()

__all__ = ["Toast"]
