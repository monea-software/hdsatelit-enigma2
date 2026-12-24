# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""One bounded worker for the TV/web IPK folder picker."""
import os
import threading
import time


def N_(text):
	return text


ERROR = N_("The folder could not be read. Check that the disk is connected.")
INVALID = N_("Invalid folder.")


def enabled():
	try:
		from Components.config import config
		return bool(config.usage.hds_ipk_dosare.value)
	except (AttributeError, ImportError):
		return False


class Browser:
	def __init__(self):
		self.lock = threading.Lock()
		self.busy = False
		self.path = None
		self.result = None
		self.files = {}
		self.when = 0

	def roots(self):
		from Components.HdsNavigator import readMountTable, NETWORK_FS
		from Components.HdsPachete import RADACINI_FISIERE, RADACINI_REALE
		r = []
		for path, (device, fs) in readMountTable().items():
			if device.startswith('/dev/') and fs not in NETWORK_FS and any(path == b or path.startswith(b + '/') for b in RADACINI_FISIERE + RADACINI_REALE):
				r.append(path)
		return sorted(set(r)) + ['/tmp']

	def _read(self, path):
		from Components import HdsPachete as P
		roots = [os.path.realpath(p) for p in self.roots()]
		if not path:
			return {'path': '', 'parent': None, 'rows': [('dir', p, p) for p in roots], 'truncated': False}, {}
		real = os.path.realpath(path)
		root = next((p for p in sorted(roots, key=len, reverse=True) if real == p or real.startswith(p + os.sep)), None)
		if root is None:
			raise ValueError('Choose a mounted disk or temporary storage.')
		# Never walk into an automounted network share nested below a local disk.
		from Components.HdsNavigator import readMountTable, NETWORK_FS
		network = [os.path.realpath(p) for p, (dev, fs) in readMountTable().items() if fs in NETWORK_FS or dev.startswith('//')]
		def allowed(p):
			return not any(p == n or p.startswith(n + os.sep) for n in network)
		if not allowed(real):
			raise ValueError('Choose a local disk. Network folders use the existing network search.')
		rows, files, count, truncated = [], {}, 0, False
		with os.scandir(real) as entries:
			for entry in entries:
				count += 1
				if count > 2000:
					truncated = True
					break
				if entry.name.startswith('.') or entry.is_symlink() or not P.e_utf8(entry.name) or not allowed(entry.path):
					continue
				if entry.is_dir(follow_symlinks=False):
					rows.append(('dir', entry.name, entry.path))
				elif entry.name.lower().endswith('.ipk') and len(files) < 300 and P.fisier_ipk_permis(entry.path):
					st = entry.stat(follow_symlinks=False)
					f = P.FisierIpk(entry.path, st.st_size, st.st_mtime)
					files[entry.path] = f
					rows.append(('file', entry.name, entry.path))
				elif entry.name.lower().endswith('.ipk'):
					truncated = True
		rows.sort(key=lambda r: (r[0] != 'dir', r[1].casefold()))
		return {'path': real, 'parent': '' if real == root else os.path.dirname(real), 'rows': rows, 'truncated': truncated}, files

	def request(self, path=''):
		if not isinstance(path, str) or len(path) > 4096 or any(ord(c) < 32 for c in path):
			return {'result': False, 'message': INVALID}
		with self.lock:
			if self.path == path and self.result is not None and time.monotonic() - self.when < 30:
				return self.result
			if self.busy:
				return {'result': True, 'pending': True}
			self.busy = True
		def run():
			try:
				result, files = self._read(path)
				result['result'] = True
			except Exception:
				result, files = {'result': False, 'message': ERROR}, {}
			with self.lock:
				self.path, self.result, self.files, self.when = path, result, files, time.monotonic()
				self.busy = False
		try:
			threading.Thread(target=run, name='hds-ipk-folders', daemon=True).start()
		except Exception:
			with self.lock:
				self.busy = False
			return {'result': False, 'message': ERROR}
		return {'result': True, 'pending': True}

	def file(self, path):
		with self.lock:
			return self.files.get(path)


browser = Browser()
