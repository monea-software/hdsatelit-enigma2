# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""The way our voices (screen reader, dubbing, samples) reach the sound output: one aplay, which never gets a signal.

CONT2 (24.12.2026). Until now every sentence had its own aplay, stopped with SIGTERM when the next one came, so at every key of the
screen reader. On HiSilicon a signal that finds aplay opening the output leaves the driver unusable ("ASoC: can't open platform hisi-audio:
-4", that is EINTR), and one that finds it closing leaks a sound track (VPR1912A). After that no channel has picture or sound until the
receiver is restarted: a Novaler Multibox 4K at its first start (OK pressed twice on "Screen reader" in the setup wizard), an H8.2H SE after
352 quick keys (3 failed openings).

So aplay is opened once and reads from a pipe. A sentence that is cut is taken out of the pipe, not killed; between two sentences aplay gets
silence; after LINISTE_S without voice, or when the channel changes, the pipe is closed and aplay ends by itself. A new one starts only after
the one before is gone. Nothing here may send a signal, whatever happens."""
import os
import struct
import subprocess
import threading
import time

LINISTE_S = 3.0		# aplay stays open this long after the last voice
REZERVA_S = 0.3		# silence kept in the pipe between two sentences
TAMPON_S = 0.2		# what aplay holds itself: this much of a sentence is still heard after it is cut
PAS_S = 0.05


def _jurnal(text):
	print("[HdsSunetVoce] %s" % text)


class Conducta:
	"""The pipe towards aplay; our side never blocks, and what aplay has not read yet can be taken back."""
	def __init__(self):
		citire, self.scriere = os.pipe()
		self.pentru_aplay = citire
		os.set_blocking(self.scriere, False)
		# opened again: O_NONBLOCK set on `citire` itself would be seen by aplay too
		self.golire = os.open("/proc/self/fd/%d" % citire, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)

	def scrie(self, date):
		try:
			return os.write(self.scriere, date)
		except BlockingIOError:
			return 0

	def ramas(self):
		import fcntl
		import termios
		return struct.unpack("i", fcntl.ioctl(self.golire, termios.FIONREAD, b"\0\0\0\0"))[0]

	def arunca(self):
		n = 0
		try:
			while True:
				bucata = os.read(self.golire, 65536)
				if not bucata:
					break
				n += len(bucata)
		except BlockingIOError:
			pass
		return n

	def pornit(self):
		"""aplay has its own copy now"""
		if self.pentru_aplay is not None:
			os.close(self.pentru_aplay)
			self.pentru_aplay = None

	def inchide(self):
		self.pornit()
		os.close(self.scriere)
		os.close(self.golire)


class Iesire:
	def __init__(self, rata=48000):
		self.rata, self.pe_secunda = rata, 2 * rata		# S16 mono
		self.cond = threading.Condition()
		self.fir = self.proces = self.conducta = None		# fir: from before aplay starts until it is gone
		self.se_inchide = self.a_cantat = False
		self.esuate = 0
		self.al = self.auzita = None		# whose sentence is played; the last one heard to its end
		self.scris = 0		# bytes given to aplay, without those taken back
		self._uita()

	def _uita(self):
		self.date, self.poz, self.capat, self.sfarsit = b"", 0, None, None
		self.folosit = time.monotonic()

	# ------------------------------------------------------------ for the threads that have something to say
	def deschide(self, termen=4.0):
		"""the aplay that takes sentences now, a new one when there is none; None when it cannot be had in time"""
		pana = time.monotonic() + termen
		with self.cond:
			esuate = self.esuate
			while self.proces is None or self.se_inchide:
				if self.fir is None:
					if self.esuate != esuate:
						return None
					self.se_inchide = False
					self.fir = threading.Thread(target=self._lucreaza, name="HdsSunetVoce", daemon=True)
					self.fir.start()
				ramas = pana - time.monotonic()
				if ramas <= 0:
					return None
				self.cond.wait(ramas)
			self.folosit = time.monotonic()
			return self.proces

	def reda(self, pcm, al, termen, inca=lambda: True):
		"""play `pcm` for `al` and wait for its end; True only when it was heard whole. inca() is asked under the lock, so a sentence
		cancelled before this call (taie) does not start after it."""
		pana = time.monotonic() + termen
		with self.cond:
			if self.proces is None or self.se_inchide or not inca():
				return False
			self._arunca()
			self._uita()
			self.al, self.date, self.a_cantat = al, memoryview(pcm)[:len(pcm) & ~1], True
			self._umple()
			while self.al is al:
				ramas = pana - time.monotonic()
				if ramas <= 0:
					self._taie()
					return False
				self.cond.wait(ramas)
			return self.auzita is al

	# ------------------------------------------------------------ for anyone, also the main thread: nothing here waits
	def taie(self, al):
		"""the sentence of `al` is not heard any more (TAMPON_S of it still is); aplay stays open"""
		with self.cond:
			if al is not None and self.al is al:
				self._taie()

	def inchide(self):
		"""no more voice for now: aplay reads the end of its input and ends by itself"""
		with self.cond:
			if self.fir is not None:
				self._taie()
				self.se_inchide = True

	# ------------------------------------------------------------ under the lock
	def _taie(self):
		self.al = None
		self._arunca()
		self._uita()
		self._umple()
		self.cond.notify_all()

	def _arunca(self):
		if self.conducta is not None:
			self.scris -= self.conducta.arunca()

	def _umple(self):
		"""as much of the sentence as fits, then silence; called at every step"""
		c = self.conducta
		if c is None:
			return
		while self.poz < len(self.date):
			n = c.scrie(self.date[self.poz:self.poz + 16384])
			if not n:
				return
			self.poz += n
			self.scris += n
		acum = time.monotonic()
		if self.al is not None:
			if self.capat is None:
				self.capat = self.scris
			if self.sfarsit is None and self.scris - c.ramas() >= self.capat:
				self.sfarsit = acum + TAMPON_S
			if self.sfarsit is not None and acum >= self.sfarsit:
				self.auzita, self.al = self.al, None
				self._uita()
				self.cond.notify_all()
		if self.a_cantat:		# before the first sentence aplay only waits
			lipsa = int(REZERVA_S * self.pe_secunda) - c.ramas() & ~1
			if lipsa > 0:
				self.scris += c.scrie(bytes(lipsa))

	# ------------------------------------------------------------ its own thread
	def _porneste(self):
		conducta = Conducta()
		try:
			# a session of its own: a signal for the group of the interface (runlevel change) is not for aplay
			proces = subprocess.Popen(["aplay", "-q", "-t", "raw", "-f", "S16_LE", "-c", "1", "-r", str(self.rata),
				"--buffer-time=%d" % int(TAMPON_S * 1000000)], stdin=conducta.pentru_aplay, stdout=subprocess.DEVNULL,
				stderr=subprocess.DEVNULL, start_new_session=True)
		except BaseException:
			conducta.inchide()
			raise
		conducta.pornit()
		return proces, conducta

	def _lucreaza(self):
		inceput, proces, cod = time.monotonic(), None, "?"
		try:
			proces, conducta = self._porneste()
		except Exception as e:
			_jurnal("aplay did not start: %s" % e.__class__.__name__)
		if proces is None:
			with self.cond:
				self.fir, self.esuate = None, self.esuate + 1
				self.cond.notify_all()
			return
		with self.cond:
			self.proces, self.conducta, self.scris, self.a_cantat = proces, conducta, 0, False
			self._uita()
			self.cond.notify_all()
			try:
				while proces.poll() is None:
					self._umple()
					if self.al is None and (self.se_inchide or time.monotonic() - self.folosit > LINISTE_S):
						break
					self.cond.wait(PAS_S)
			except Exception as e:
				_jurnal("the pipe of aplay: %s" % e.__class__.__name__)
			self.al = None
			try:
				self._arunca()
				conducta.inchide()
			except OSError:
				pass
			self.proces = self.conducta = None
			self.cond.notify_all()
		cod = proces.wait()		# by itself, however long it takes: until then no other aplay is started
		_jurnal("aplay closed by itself (%s) after %.1f s" % (cod, time.monotonic() - inceput))
		with self.cond:
			self.fir, self.se_inchide = None, False
			self.cond.notify_all()


voce = Iesire()		# of Components/HdsDublaj.py


def laIesire():
	"""the interface ends: the voice stops and aplay closes the output itself, before enigma2.sh looks for players left behind"""
	voce.inchide()
