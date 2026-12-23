# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Preparations without graphic objects for verified external contracts."""
import hashlib
import os
import time

AMPRENTE = {
	'Plugins.Extensions.TiviMateE2.ui_preload': '92007c7b1cf4a2f6a89e9864a73b6097149c27a3690aad1da19aaabe37c18a65',
	'Plugins.Extensions.TiviMateE2.storage': 'e743f90b6160a50c499566f501e480f84911d40adab2ddeab41fb89fa5e4b412',
	'Plugins.Extensions.UltraStalker.log': '114ce839caf2fb65123e25671cf3c9e399af25b0520ca6a5a7fb7d4e5391672e',
}


def adapteaza(modul):
	nume = getattr(modul, '__name__', '')
	if nume not in AMPRENTE or getattr(modul, '_hdsCachePregatit', False):
		return False
	try:
		with open(modul.__file__, 'rb') as f:
			date = f.read(65537).replace(b'\r\n', b'\n')
		if len(date) > 65536 or hashlib.sha256(date).hexdigest() != AMPRENTE[nume]:
			return False
	except (OSError, TypeError):
		return False
	if nume.endswith('UltraStalker.log'):
		original = modul.redact
		def mascheaza(valoare):
			if type(valoare) is str and len(valoare) > 65536:
				return '[diagnostic prea lung, mascat integral]'
			return original(valoare)
		modul.redact = mascheaza
		modul._hdsCachePregatit = True
		return True
	from Tools.HdsFirScurt import FirScurt
	if nume.endswith('.ui_preload'):
		dosar = os.path.join(os.path.dirname(modul.__file__), '_ui_parts')
		def pregateste():
			try:
				with os.scandir(dosar) as d:
					cuprins = sorted(d, key=lambda e: e.name)
				octeti = 0
				for intrare in cuprins[:64]:
					if not intrare.name.endswith('.py') or not intrare.is_file(follow_symlinks=False):
						continue
					marime = intrare.stat(follow_symlinks=False).st_size
					if not 0 < marime <= 2*1024*1024 or octeti + marime > 8*1024*1024:
						continue
					if getattr(modul, '_RELEASED', True):
						return
					octeti += marime
					cale = os.path.abspath(intrare.path)
					semn = modul._signature(cale)
					cod = modul._load_disk_code(cale)
					if cod is None:
						with open(cale, 'rb') as f:
							date = f.read(2*1024*1024+1)
						if len(date) > 2*1024*1024:
							continue
						cod = compile(date, cale, 'exec')
					if modul._signature(cale) == semn:
						with modul._LOCK:
							if not modul._RELEASED:
								modul._CODE.setdefault(cale, (semn, cod))
					# External cache writing remains with the author; we do not compete with their temporary.
					time.sleep(.001)
			except (OSError, ValueError, SyntaxError):
				pass
		modul._hdsCachePregatit = True
		try:
			modul._hdsCacheFir = FirScurt(pregateste, nume='hds-fragmente-ui')
		except Exception:
			modul._hdsCachePregatit = False
			return False
		return True
	functie = modul._mounted_paths
	stare = [None]
	def citeste():
		rez = functie()
		stare[0] = time.monotonic(), frozenset(rez)
		return rez
	def montari():
		tinut = stare[0]
		if tinut is not None and 0 <= time.monotonic()-tinut[0] < .5:
			return set(tinut[1])
		return citeste()
	modul._mounted_paths = montari
	modul._hdsCachePregatit = True
	try:
		modul._hdsCacheFir = FirScurt(citeste, nume='hds-montari-extensie')
	except Exception:
		pass
	return True
