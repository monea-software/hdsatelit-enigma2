# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Synchronization requested from extension, via its existing work dialog."""
import _thread
import hashlib
import threading
import weakref

AMPRENTE = (
	'e8a72e80df0f7b20a36a8a92f56e1cbcb91a785546ae507208aeee6ab6e73c27',
	'b0256f1eac9f570cab3cccc9870e68cfd93c8b0770b2dfa709fee686ff000976',
	'b582bce419bb354b8d327c33b55ace7bcbb00cae83077bf9e5e0bf83cbc7b96b',
)


class _Job:
	def __init__(self, citeste):
		self.citeste = citeste
		self.finished = self.started = False
		self.result = self.error = None
		self.percent = 0

	def start(self):
		if self.started:
			return
		self.started = True
		def lucru():
			try:
				self.result = self.citeste()
			except Exception as e:
				self.error = e
			finally:
				self.citeste = None
				self.finished = True
		try:
			_thread.start_new_thread(lucru, ())
		except Exception as e:
			self.error, self.finished = e, True


def adapteaza(modul):
	if modul.__name__ != 'Plugins.Extensions.MOHBoot.ui':
		return False
	cls = getattr(modul, 'MohBoot', None)
	if cls is None or getattr(cls, '_hdsSincronizare', False):
		return False
	try:
		for m, semn in zip((modul, modul.store, modul.pycompat), AMPRENTE):
			cale = m.__file__
			if cale.endswith('.pyc'):
				cale = cale[:-1]
			with open(cale, 'rb') as f:
				date = f.read(512 * 1024 + 1)
			if hashlib.sha256(date).hexdigest() != semn:
				return False
		original = cls.on_green
	except (AttributeError, OSError, TypeError):
		return False
	principal = threading.get_ident()
	activ = [None]
	def sincronizeaza(self):
		if threading.get_ident() != principal or self.index() != 3:
			return original(self)
		precedent = getattr(self, '_hdsSync', None)
		if precedent is not None and not precedent.finished:
			return None
		def citeste():
			root = modul.store.find_store()
			return modul.store.sync_all(root) if root else 0
		job = activ[0]
		if job is None or job.finished:
			job = activ[0] = _Job(citeste)
		self._hdsSync = job
		ref = weakref.ref(self)
		inchis = [False]
		self.onClose.append(lambda: inchis.__setitem__(0, True))
		def gata(rezultat):
			owner = ref()
			if owner is None or inchis[0] or rezultat is None:
				return
			if rezultat.error is not None:
				owner.fail('Sincronizarea nu s-a terminat (%s).' % type(rezultat.error).__name__)
			else:
				owner.info(modul.tr('synced', rezultat.result))
		modul.PLAYER.play('select')
		self.session.openWithCallback(gata, modul.MohBusy, modul.tr('bt_sync'), modul.tr('please_wait'), job, False)
		return None
	cls.on_green = sincronizeaza
	cls._hdsSincronizare = True
	return True
