# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""HbbTV window requested by extensions, over the image browser and controller."""
from enigma import eTimer
from Screens.Screen import Screen
from Components import HdsHbbtvPornire as H


class _MediuFereastra(H.Mediu):
	def __init__(self, ecran):
		H.Mediu.__init__(self, ecran.session)
		self.ecran = ecran

	def bara_libera(self):
		return not self.ecran.closing and self.session.current_dialog is self.ecran

	def ascunde_bara(self):
		if not self.ecran.closing:
			self.ecran.hide()

	def lasa(self):
		# Recording monitor belongs to this window, not the global session.
		self._inregistrari_generatie = None
		if self._inregistrari_ceas is not None:
			self._inregistrari_ceas.stop()
			self._inregistrari_ceas = None
		if self._inregistrari_callback is not None:
			try:
				self._inregistrari_nav.record_event.remove(self._inregistrari_callback)
			except (AttributeError, ValueError):
				pass
			self._inregistrari_callback = None


class _ControlorFereastra(H.Controlor):
	def _gol(self):
		H.Controlor._gol(self)
		self.legata = False

	def laOprit(self, motiv):
		try:
			H.Controlor.laOprit(self, motiv)
		finally:
			self.m.lasa()
			if not self.m.ecran.closing:
				self.m.ecran.close()


class HbbTVWindow(Screen):
	"""session.openWithCallback(callback, HbbTVWindow, url, app): callback without arguments on exit."""
	skin = '<screen position="0,0" size="1,1" flags="wfNoBorder" backgroundColor="#ff000000" />'

	def __init__(self, session, url, app=None):
		Screen.__init__(self, session)
		self._url = url
		self._controlor = _ControlorFereastra(_MediuFereastra(self))
		self._ceas = eTimer()
		self._ceas.callback.append(self._urmareste)
		self.onFirstExecBegin.append(self._porneste)
		self.onClose.append(self._inchide)

	def _porneste(self):
		from urllib.parse import urlsplit
		c, url = self._controlor, self._url
		try:
			adresa = urlsplit(url)
			if adresa.scheme not in ("http", "https") or not adresa.hostname:
				raise ValueError("HbbTV URL")
			c._porneste(url, {"autostart": False}, c._din_mediu("ref_curent", ""))
			if not self.closing:
				self._ceas.start(250, False)
		except Exception:
			if not self.closing:
				self._inchide()
			raise

	def _urmareste(self):
		"""The browser starts later, after its files are prepared on a thread; without it the window has nothing to show."""
		if not self.closing and self._controlor.nav is None and not self._controlor.inPregatire():
			self._ceas.stop()
			self.close()

	def _inchide(self):
		self._ceas.stop()
		c = self._controlor
		c.inchide(motiv="fereastra inchisa")
		if c.nav is None:
			c.m.lasa()
