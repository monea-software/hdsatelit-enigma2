# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Independent requests with term, for the verified external bridge."""
import hashlib
import threading

SHA_COMPAT = 'bb5ed26d5edb481ec86f88105e05b0ae00ee3e6e8c6c4c056f1a64b83ab048e2'
# The extension asks with its own timeout (5 s for the page of a film); this is only the upper limit.
TERMEN_S = 30.0


def adapteaza(modul):
	if modul.__name__ != 'Plugins.Extensions.YouTube.compat' or getattr(modul, '_hdsUrlTermen', False):
		return False
	try:
		cale = modul.__file__
		if cale.endswith('.pyc'):
			cale = cale[:-1]
		with open(cale, 'rb') as f:
			date = f.read(512 * 1024 + 1)
		if hashlib.sha256(date).hexdigest() != SHA_COMPAT:
			return False
		original, deschide = modul.compat_urlopen, modul.urlopen
	except (AttributeError, OSError, TypeError):
		return False
	lacat = threading.Lock()
	active = [0]
	principal = threading.get_ident()

	def cere(url, timeout=5):
		if threading.get_ident() != principal or not isinstance(timeout, (int, float)) or timeout < 0:
			return original(url, timeout=timeout)
		with lacat:
			if active[0] >= 2:
				return None
			active[0] += 1
		job = {'gata': threading.Event(), 'expirat': False}
		def lucru():
			raspuns, eroare = None, None
			try:
				raspuns = deschide(url, timeout=min(timeout, TERMEN_S))
			except Exception as e:
				eroare = e
			with lacat:
				expirat = job['expirat']
				if not expirat:
					job['raspuns'], job['eroare'] = raspuns, eroare
					job['gata'].set()
			try:
				if expirat and raspuns is not None:
					try:
						raspuns.close()
					except Exception:
						pass
			finally:
				with lacat:
					active[0] -= 1
		try:
			import _thread
			_thread.start_new_thread(lucru, ())
		except Exception:
			with lacat:
				active[0] -= 1
			return None
		job['gata'].wait(min(timeout + 1.0, TERMEN_S))
		with lacat:
			if not job['gata'].is_set():
				job['expirat'] = True
				return None
		if job['eroare'] is not None:
			raise job['eroare']
		return job['raspuns']

	modul.compat_urlopen = cere
	modul._hdsUrlTermen = True
	return True
