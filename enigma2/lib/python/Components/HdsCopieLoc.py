# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Read an inactive multiboot source without changing its startup selection or files."""
from contextlib import contextmanager
import os
import re
import threading
import time


def N_(text):
	return text


def enabled():
	try:
		from Components.config import config
		return bool(config.usage.hds_copie_alte_locuri.value)
	except (ImportError, AttributeError):
		return False


def multiboot():
	from Components import HdsPornireMultipla
	return HdsPornireMultipla


@contextmanager
def source(slot, radacina=None, module=None, mount=None):
	if not isinstance(slot, str) or not re.fullmatch(r'[0-9]{1,3}', slot):
		raise ValueError(N_('Invalid source slot.'))
	M = module or multiboot()
	l = next((l for l in M.locuri(radacina, numai=slot)['locuri'] if str(l['loc']) == slot), None)
	if not l or l.get('acum') or not l.get('alegere') or l.get('strica'):
		raise ValueError(N_('The source slot is unavailable or is running now. Choose it again.'))
	st = M.citesteStartup(l['date'])
	cmd = M.parametri(M.linieComanda(radacina))
	native = M._verificaNativ(st, cmd, radacina)
	kexec = M._parametriKexec(st, radacina)
	if native:
		_n, kernel, _size, device, sub = native
		kernel_file = False
	elif kexec:
		device, sub = kexec
		kernel = M._nucleuRelativ(st)
		kernel_file = True
	else:
		disc = M.verificaDisc(st, cmd, radacina)
		if not disc:
			raise ValueError(N_('The source slot layout could not be verified.'))
		kernel, device = disc
		sub = st['p'].get('rootsubdir', '')
		kernel_file = False
	if not re.fullmatch(r'/dev/(?:mmcblk[0-9]+p[0-9]+|sd[a-z]+[0-9]+)', device):
		raise ValueError(N_('The source partition could not be verified.'))
	# A shared partition is already writable for the running slot. Mounting it again does not write any files;
	# a separate inactive partition is opened read-only with journal replay disabled.
	options = None if device in M._dispozitiveMontate(radacina) else M.OPTIUNI_CITIRE
	root, close = (mount or M._monteazaReal)(M._cale(radacina, device), 'ext4', options)
	if not root:
		raise ValueError(N_('The source partition could not be read.'))
	try:
		selected = os.path.join(root, sub)
		if os.path.islink(selected) or not M._inPartitie(root, selected) or not M.radacinaValida(selected):
			raise ValueError(N_('The source filesystem could not be verified.'))
		if kernel_file:
			kernel = os.path.join(root, kernel)
			if not M._inPartitie(root, kernel) or not M._nucleuKexec(kernel):
				raise ValueError(N_('The source kernel could not be verified.'))
		else:
			if not re.fullmatch(r'/dev/(?:mmcblk[0-9]+p[0-9]+|sd[a-z]+[0-9]+)', kernel):
				raise ValueError(N_('The source kernel could not be verified.'))
			kernel = M._cale(radacina, kernel)
		name = ''.join(c for c in M.numeImagine(selected) if c.isprintable())[:160]
		yield {'root': selected, 'kernel': kernel, 'kernel_file': kernel_file, 'slot': slot, 'name': name,
			'kexec': bool(kexec), 'cmdline': ' '.join(k + '=' + v for k, v in st['p'].items())}
	finally:
		if close:
			close()


class Slots:
	def __init__(self):
		self.lock = threading.Lock()
		self.busy = False
		self.when = 0
		self.result = {'pending': True, 'rows': []}

	def read(self):
		if not enabled():
			return {'pending': False, 'rows': []}
		with self.lock:
			if time.monotonic() - self.when < 30:
				return self.result
			if self.busy:
				return {'pending': True, 'rows': []}
			self.busy = True
		def work():
			try:
				rows = [{'id': str(l['loc']), 'name': l['imagine']} for l in multiboot().locuri()['locuri']
					if not l.get('acum') and l.get('alegere') and not l.get('strica')]
				result = {'pending': False, 'rows': rows}
			except Exception:
				result = {'pending': False, 'rows': [], 'error': True}
			with self.lock:
				self.result, self.when, self.busy = result, time.monotonic(), False
		try:
			threading.Thread(target=work, daemon=True, name='hds-backup-slots').start()
		except Exception:
			with self.lock:
				self.busy = False
		return {'pending': True, 'rows': []}


slots = Slots()
