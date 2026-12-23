# -*- coding: utf-8 -*-
# Copyright (C) 2026 HD Satelit. SPDX-License-Identifier: GPL-2.0-only
"""Temporary handover of the screen to the media center, in the same E2 session."""

import time

PROGRAM = "/usr/lib/kodi/hds-kodi-sesiune"
_activa = None


class CedareKodi:
	"""A single handover; any error only undoes the resources taken by us."""

	def __init__(self, mediu, loc, terminat, ceas=time.monotonic):
		self.m, self.loc, self.terminat, self.ceas = mediu, loc, terminat, ceas
		self.resurse = []
		self.activ = False
		self.incheiat = False
		self.inceput = None

	def porneste(self):
		if self.activ or self.incheiat:
			return False
		self.inceput = self.ceas()
		try:
			self.m.verifica()
			# We record the return before the operation: even a partial failure is recovered.
			self.resurse.append(self.m.reiaServiciul)
			self.m.opresteServiciul()
			for ia, da in ((self.m.iaFramebuffer, self.m.daFramebuffer),
				(self.m.iaTelecomanda, self.m.daTelecomanda),
				(self.m.iaAfisaj, self.m.daAfisaj)):
				ia()
				self.resurse.append(da)
			self.activ = True
			if self.m.executa(self.loc, self.sfarsit):
				self.sfarsit(127)
				return False
			return True
		except Exception as e:
			self.sfarsit(127, str(e))
			return False

	def sfarsit(self, cod, motiv=""):
		if self.incheiat:
			return
		self.incheiat = True
		self.activ = False
		erori = [motiv] if motiv else []
		while self.resurse:
			try:
				self.resurse.pop()()
			except Exception as e:
				erori.append(str(e))
		self.terminat(int(cod), erori, self.ceas() - self.inceput)


class MediuEnigma:
	def __init__(self, session):
		from enigma import fbClass, eRCInput, eDVBVolumecontrol, eConsoleAppContainer
		self.session = session
		self.fb = fbClass.getInstance()
		self.rc = eRCInput.getInstance()
		self.volum = eDVBVolumecontrol.getInstance()
		self.nivel = self.mut = self.serviciu = None
		self.proces = eConsoleAppContainer()
		self._gata_proces = self._callback_proces = None
		self.lcd = None
		self.reface_serviciu = False
		self.pip = None
		self.pip_ref = None
		self.pip_vizibil = False
		self.reface_pip = False

	def verifica(self):
		import os
		if not os.access(PROGRAM, os.X_OK):
			raise RuntimeError(_("Lipsește programul de pornire al centrului media."))
		if self.fb is not None and self.fb.islocked():
			raise RuntimeError(_("Ecranul este folosit de altă aplicație."))
		if self.rc is not None and self.rc.islocked():
			raise RuntimeError(_("Telecomanda este folosită de altă aplicație."))

	def opresteServiciul(self):
		self.session.nav.hdsKodiCedeaza = True
		# Status is taken at handover, after the guard, not cu100ms before in the constructor.
		self.pip = getattr(self.session, "pip", None)
		self.serviciu = self.session.nav.getCurrentlyPlayingServiceOrGroup()
		self.nivel = self.volum.getVolume()
		self.mut = self.volum.isMuted()
		self.reface_serviciu = True
		self.session.nav.stopService()
		if self.pip is not None and getattr(self.pip, "pipservice", None) is not None:
			self.pip_ref = self.pip.getCurrentService()
			if self.pip_ref is None:
				raise RuntimeError(_("Starea imaginii în imagine nu a putut fi păstrată."))
			self.pip_vizibil = bool(getattr(self.pip, "shown", False))
			self.reface_pip = True
			self.pip.hide()
			self.pip.pipservice = None
			self.pip.currentService = None

	def reiaServiciul(self):
		try:
			if self.nivel is not None and self.mut is not None:
				self.volum.setVolume(self.nivel, self.nivel)
				# isMuted is the memory of process E2; another process can be changed by the mixer.
				self.volum.volumeUnMute() if not self.mut else self.volum.volumeMute()
		finally:
			try:
				self.session.nav.hdsKodiCedeaza = False
				if self.reface_serviciu and self.serviciu is not None:
					self.session.nav.playService(self.serviciu)
			finally:
				self.reface_serviciu = False
				if self.reface_pip:
					self.reface_pip = False
					# A window explicitly closed in the meantime (web) remains closed.
					if getattr(self.session, "pip", None) is self.pip:
						if not self.pip.playService(self.pip_ref):
							raise RuntimeError(_("Imaginea în imagine nu a revenit după centrul media."))
						if self.pip_vizibil:
							self.pip.show()

	def iaFramebuffer(self):
		if self.fb is not None and self.fb.lock() < 0:
			raise RuntimeError(_("Ecranul nu a putut fi cedat centrului media."))

	def daFramebuffer(self):
		if self.fb is not None:
			self.fb.unlock()

	def iaTelecomanda(self):
		if self.rc is not None:
			self.rc.lock()

	def daTelecomanda(self):
		if self.rc is not None:
			self.rc.unlock()

	def iaAfisaj(self):
		try:
			from enigma import eDBoxLCD
			lcd = eDBoxLCD.getInstance()
			if lcd is not None and lcd.lock() >= 0:
				self.lcd = lcd
		except (ImportError, AttributeError):
			pass

	def daAfisaj(self):
		if self.lcd is not None:
			self.lcd.unlock()
			self.lcd = None

	def executa(self, loc, gata):
		self._gata_proces = gata
		self._callback_proces = self._procesInchis
		self.proces.appClosed.append(self._callback_proces)
		# API Dreambox: program, argv[0], argv[1]; no shell and no interpolation.
		try:
			cod = self.proces.execute(PROGRAM, PROGRAM, loc)
		except Exception:
			self._uitaProces()
			raise
		if cod:
			self._uitaProces()
		return cod

	def _uitaProces(self):
		callback = self._callback_proces
		self._callback_proces = self._gata_proces = None
		if callback is not None:
			try:
				self.proces.appClosed.remove(callback)
			except ValueError:
				pass

	def _procesInchis(self, cod):
		gata = self._gata_proces
		self._uitaProces()
		if gata is not None:
			gata(cod)


def ocupat():
	return _activa is not None


def skinEcran(latime, inaltime):
	h = max(60, inaltime // 8)
	return '<screen name="HdsKodiSession" position="0,0" size="%d,%d" flags="wfNoBorder" backgroundColor="#00101823"><widget name="stare" position="40,%d" size="%d,%d" font="Regular;%d" halign="center" valign="center" /></screen>' % (
		latime, inaltime, (inaltime - h) // 2, latime - 80, h, max(18, inaltime * 30 // 1080))


def deschide(session, loc, terminat):
	"""Same entry for the TV card and the web one; parent remains on the stack."""
	global _activa
	if ocupat():
		return False
	from Screens.Screen import Screen
	from Components.Label import Label
	from enigma import eTimer, getDesktop

	class EcranKodi(Screen):
		def __init__(self, sesiune):
			d = getDesktop(0).size()
			self.skin = skinEcran(d.width(), d.height())
			Screen.__init__(self, sesiune)
			self["stare"] = Label(_("Se pornește centrul media..."))
			self.control = CedareKodi(MediuEnigma(sesiune), loc, self.gata)
			self.ceas = eTimer()
			self.ceas.callback.append(self.control.porneste)
			self.onFirstExecBegin.append(lambda: self.ceas.start(100, True))

		def gata(self, cod, erori, durata):
			self.ceas.stop()
			try:
				self.ceas.callback.remove(self.control.porneste)
			except ValueError:
				pass
			print("[HdsKodiSession] sfarsit cod=%s durata=%.3fs pid-pastrat erori=%r" % (cod, durata, erori))
			self.close(cod, erori)

	def inapoi(cod, erori):
		global _activa
		_activa = None
		terminat(cod, erori)

	# Reserve before open: the constructor or execBegin can call other actions.
	_activa = True
	try:
		_activa = session.openWithCallback(inapoi, EcranKodi)
		if _activa is None:
			raise RuntimeError(_("Ecranul centrului media nu a putut fi deschis."))
	except Exception:
		_activa = None
		raise
	return True
