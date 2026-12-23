# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Cooling of persistent readers (CPU1412A, 14.12.2026).

Separate readers (HdsModuleProces, HdsDiagnosticAcces, HdsVarianteProces) start a new python3 when the
previous child died or was killed on schedule. A start costs ~0,4 s CPU just for the interpreter and
0,8-1,1 s with imports, on Zgemma H8.2H (2 cores). On .133 (14.12, 21:33) a child dying at startup (code
in memory different from disk, after an update without interface restart) was started again every few
seconds: 34 starts in 120 s, 40 s CPU, processor at 98%. After receiver boot, under load, the child killed
on schedule and started again from scratch lost its imports.

Cooling: after a failure, the next start waits 10, 20, 40, 80, 120 s (the first restart of a child that already
responded is immediate, like resuming until now); a good response clears it. While cooling, the request exits
immediately with RuntimeError, just like any other reader error; callers already have it as a standard failure.
"""
import threading
import time

PRIMA_PAUZA_S = 10.0
PAUZA_MAXIMA_S = 120.0


class Racita(RuntimeError):
	pass


class Racire(object):
	def __init__(self, nume, ceas=time.monotonic, jurnal=None):
		self.nume = nume
		self._ceas = ceas
		self._jurnal = jurnal
		self._lacat = threading.Lock()
		self.esecuri = 0
		self.permis_la = 0.0
		self.porniri = 0
		self._pornit_la = None
		self._raspunsuri = 0

	def inainte_de_pornire(self):
		"""Before a Popen: throws Cooled as long as the pause after the last failure has not passed."""
		with self._lacat:
			ramas = self.permis_la - self._ceas()
			if ramas > 0:
				# Constant message: callers that write only on error change do not fill the log.
				raise Racita('Cititorul separat %s se raceste' % self.nume)
			self.porniri += 1
			self._pornit_la = self._ceas()
			self._raspunsuri = 0

	def raspuns(self):
		with self._lacat:
			self._raspunsuri += 1
			self.esecuri = 0
			self.permis_la = 0.0

	def esec(self, proces=None, motiv=None):
		"""The child died, was killed on schedule, or responded incorrectly."""
		with self._lacat:
			if self._pornit_la is None:
				return
			acum = self._ceas()
			viata = acum - self._pornit_la
			raspunsuri, self._pornit_la = self._raspunsuri, None
			self.esecuri += 1
			if self.esecuri == 1 and raspunsuri:
				pauza = 0.0
			else:
				pauza = min(PAUZA_MAXIMA_S, PRIMA_PAUZA_S * 2 ** min(self.esecuri - 1, 6))
			self.permis_la = acum + pauza
			esecuri = self.esecuri
		cod = None
		try:
			cod = proces.poll() if proces is not None else None
		except Exception:
			pass
		mesaj = '[HdsRacireProces] %s: copilul a cazut (%s, cod %s, %.1f s, %d raspunsuri); urmatoarea pornire peste %.0f s (esecul %d)' % (
			self.nume, motiv if motiv is not None else '?', cod, viata, raspunsuri, pauza, esecuri)
		try:
			(self._jurnal or print)(mesaj)
		except Exception:
			pass


_RACIRI = {}
_LACAT_RACIRI = threading.Lock()


def racire(nume):
	"""One per reader type and process: a new reader object (other screen, other sign) keeps the cooling."""
	with _LACAT_RACIRI:
		r = _RACIRI.get(nume)
		if r is None:
			r = _RACIRI[nume] = Racire(nume)
		return r
