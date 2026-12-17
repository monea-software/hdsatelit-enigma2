# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Independent page-process memory ceiling; proc reads stay on a single worker."""
import os
from Components.HdsResursePC import pePC
import threading

NUME_PAGINA = ('WPEWebProcess', 'WebKitWebProcess', 'WebKitWebProces')


class Paza:
	def __init__(self, pid, limita_mb, proc='/proc'):
		self.pid = int(pid)
		self.limita_kib = int(limita_mb) * 1024
		self.proc = proc
		self.depasire = None
		self._citiri = {}
		self._oprit = threading.Event()
		self._fir = None

	def _citeste(self, pid, nume):
		try:
			with open(os.path.join(self.proc, str(pid), nume), encoding='ascii', errors='replace') as f:
				return f.read(8192)
		except OSError:
			return ''

	def pas(self):
		if pePC():
			return
		if self.pid < 1 or self.limita_kib < 1 or self._oprit.is_set():
			return
		coada, vazute, peste = [self.pid], set(), {}
		buget_fire = 256
		while coada and len(vazute) < 32:
			pid = coada.pop(0)
			if pid in vazute:
				continue
			vazute.add(pid)
			# children belongs to a task, not the whole process. Page processes
			# can be spawned by a worker rather than the launcher's main thread.
			try:
				fire = os.listdir(os.path.join(self.proc, str(pid), 'task'))
				fire = sorted(int(t) for t in fire if t.isdigit() and int(t) != pid)
			except OSError:
				fire = []
			for tid in ([pid] + fire)[:min(128, buget_fire)]:
				buget_fire -= 1
				copii = self._citeste(pid, 'task/%d/children' % tid).split()
				for p in copii:
					if p.isdigit() and int(p) > 0 and int(p) not in vazute and len(coada) < 64:
						coada.append(int(p))
			if self._citeste(pid, 'comm').strip() not in NUME_PAGINA:
				continue
			campuri = {}
			for rand in self._citeste(pid, 'status').splitlines():
				parti = rand.split()
				if len(parti) >= 2 and parti[0] in ('VmRSS:', 'VmSwap:') and parti[1].isdigit():
					campuri[parti[0]] = int(parti[1])
			memorie = campuri.get('VmRSS:', 0) + campuri.get('VmSwap:', 0)
			if memorie > self.limita_kib:
				peste[pid] = self._citiri.get(pid, 0) + 1
				if peste[pid] >= 3:
					self.depasire = (pid, memorie, self.limita_kib)
					break
		self._citiri = peste

	def porneste(self):
		if pePC():
			return False
		if self.pid < 1 or self.limita_kib < 1 or not os.path.isdir(self.proc):
			return False
		if self._fir is not None:
			return True
		def ruleaza():
			while not self._oprit.wait(1):
				self.pas()
				if self.depasire is not None:
					return
		self._fir = threading.Thread(target=ruleaza, name='hds-nav-memory', daemon=True)
		self._fir.start()
		return True

	def opreste(self):
		self._oprit.set()
