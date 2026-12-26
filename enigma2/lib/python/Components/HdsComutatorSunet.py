# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""REP2512K (AS1165, AS1733, AS1774): which sound the Novaler Multibox 4K, 4K SE and 4K PRO let through.

Their driver has one switch, "ALL Playback Switch" of the HISI-AIAO card: on = what a program plays through ALSA (IPaudio, the dubbing voice, the
screen reader) is heard and the TV channels are silent; off = the TV channels are heard and ALSA is silent. Until 0.8.1 nobody turned it on, so
those programs were not heard; 0.8.2 turned it on at the start and after MUTE, so the channels were not (tested both ways with the user, AS1774).

Here it is on only while a program plays through ALSA and the sound is not muted: one that keeps the output open without playing (a paused IPaudio, a
voice kept ready) does not silence the channel. inotify says at once that the output was opened; the clock finds the rest: its end, a pause, another
program that moved the switch, a write refused because no sound was open yet (ENOENT at a cold start)."""
import os
import struct
import time

MODULE = ("multibox_4", "multiboxse_4", "multiboxpro_4")
CARD = "HISIAIAO"
NUME = b"ALL Playback Switch"
LINISTE_MS = 1000		# nobody has the output open
DESCHIS_MS = 250		# somebody has it
INCEPUT_S = 1.0			# just opened: the first words are not lost while the program fills its buffer
RECITESTE = 10			# with nothing changed the card itself is asked only every so many steps, for another program that moved the switch
# struct snd_ctl_elem_value: the id (64 bytes), indirect, the values on 8 bytes, long value[128], 128 bytes reserved
VALOARE = 72
MARIME = VALOARE + 128 * struct.calcsize("l") + 128
CITESTE, SCRIE = ((3 << 30) | (MARIME << 16) | (ord("U") << 8) | n for n in (0x12, 0x13))
IN_OPEN = 0x20


def are():
	"""a board with this switch"""
	return any(os.path.isdir("/sys/module/" + m) for m in MODULE)


class Comutator(object):
	def __init__(self, mutat, proc="/proc/asound", dev="/dev/snd", ioctl=None):
		self.mutat, self.proc, self.dev = mutat, proc, dev
		if ioctl is None:
			from fcntl import ioctl
		self.ioctl = ioctl
		self.card = None
		self.canta = self.deschis = False
		self.canta_la = 0.0		# until when a program that does not run is still taken as playing: just opened, or between two pieces
		self.pus, self.pasi, self.mut = None, 0, None
		self.eroare = None
		self.ceas = self.notificator = self.fd = None

	def _cauta(self):
		for i in range(8):
			try:
				with open("%s/card%d/id" % (self.proc, i)) as f:
					if f.read().strip() == CARD:
						return i
			except OSError:
				pass
		return None

	def _canta(self):
		"""the first line of the status: "closed", or "state: RUNNING" (also OPEN, SETUP, PREPARED, XRUN, DRAINING, PAUSED, SUSPENDED)"""
		with open("%s/card%d/pcm0p/sub0/status" % (self.proc, self.card)) as f:
			stare = f.readline()
		acum, era = time.monotonic(), self.deschis
		self.deschis = not stare.startswith("closed")
		if not self.deschis:
			return False
		if not era:
			self.canta_la = acum + INCEPUT_S
		if "RUNNING" in stare or "DRAINING" in stare:
			self.canta_la = max(self.canta_la, acum + 2 * DESCHIS_MS / 1000.0)
			return True
		return acum < self.canta_la

	def verifica(self):
		"""the switch where it has to be now; -> True while a program plays"""
		try:
			if self.card is None:
				self.card = self._cauta()
				if self.card is None:
					return False
			self.canta = self._canta()
			mut = bool(self.mutat())
			if mut != self.mut:
				self.mut, self.pus = mut, None		# standby and MUTE: the interface of 0.8.2 turns the switch on at their end
			vrea = int(self.canta and not mut)
			self.pasi += 1
			if vrea == self.pus and self.pasi < RECITESTE:
				return self.canta
			self.pasi, self.pus = 0, None
			fd = os.open("%s/controlC%d" % (self.dev, self.card), os.O_RDWR | getattr(os, "O_NONBLOCK", 0))
			try:
				b = bytearray(MARIME)
				struct.pack_into("=IiII44sI", b, 0, 0, 2, 0, 0, NUME, 0)
				self.ioctl(fd, CITESTE, b)
				if struct.unpack_from("l", b, VALOARE)[0] != vrea:
					struct.pack_into("l", b, VALOARE, vrea)
					self.ioctl(fd, SCRIE, b)
					print("[HdsComutatorSunet] %s" % ("a program plays through ALSA" if vrea else "the sound of the TV channels"))
			finally:
				os.close(fd)
			self.pus, self.eroare = vrea, None
		except OSError as e:
			# the card gone, or no sound opened yet: tried again by the clock, said once
			if e.errno != self.eroare:
				self.eroare = e.errno
				print("[HdsComutatorSunet] %s" % e)
			if not os.path.isdir("%s/card%s" % (self.proc, self.card)):
				self.card, self.canta, self.deschis = None, False, False
		return self.canta

	def _pas(self, *args):
		self.verifica()
		if self.card is not None and self.notificator is None:
			self._asculta()
		self.ceas.start(DESCHIS_MS if self.deschis else LINISTE_MS, True)

	def _asculta(self):
		"""a program opens the output: at once, not at the next step of the clock (the first word of a voice)"""
		self.notificator = False		# tried once; without it the clock is enough
		try:
			import ctypes
			from enigma import eSocketNotifier
			api = ctypes.CDLL(None, use_errno=True)
			fd = api.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
			if fd < 0:
				return
			if api.inotify_add_watch(fd, os.fsencode("%s/pcmC%dD0p" % (self.dev, self.card)), IN_OPEN) < 0:
				os.close(fd)
				return
			self.fd = fd
			self.notificator = eSocketNotifier(fd, 1)		# eSocketNotifier.Read
			self.notificator.callback.append(self._deschidere)
		except Exception as e:
			print("[HdsComutatorSunet] %s" % e)

	def _deschidere(self, *args):
		try:
			os.read(self.fd, 4096)
		except OSError:
			pass
		self._pas()

	def porneste(self):
		from enigma import eTimer
		self.ceas = eTimer()
		self.ceas.callback.append(self._pas)
		self._pas()


_comutator = None


def porneste(mutat):
	"""once, on the thread of the interface; mutat() -> the sound is muted now"""
	global _comutator
	if _comutator is None and are():
		_comutator = Comutator(mutat)
		_comutator.porneste()
	return _comutator


def verifica():
	"""after MUTE, without waiting for the clock; the card is asked too, the program of 0.8.2 has just turned it on"""
	if _comutator is not None:
		_comutator.pus = None
		_comutator.verifica()
