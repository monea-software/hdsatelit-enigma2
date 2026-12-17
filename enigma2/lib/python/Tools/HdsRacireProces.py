# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Racirea cititorilor persistenti (CPU1412A, 14.12.2026).

Cititorii separati (HdsModuleProces, HdsDiagnosticAcces, HdsVarianteProces) pornesc un python3 nou cand copilul
de dinainte a murit sau a fost omorat la termen. O pornire costa ~0,4 s CPU numai interpretorul si 0,8-1,1 s cu
importurile, pe Zgemma H8.2H (2 nuclee). Pe .133 (14.12, 21:33) un copil care murea la pornire (cod din memorie
diferit de cel de pe disc, dupa o actualizare fara repornirea interfetei) era pornit din nou la cateva secunde:
34 de porniri in 120 s, 40 s CPU, procesorul la 98%. Dupa pornirea receptorului, sub incarcare, copilul omorat la
termen si pornit iar de la zero isi pierdea importurile facute.

Racirea: dupa un esec, urmatoarea pornire asteapta 10, 20, 40, 80, 120 s (prima repornire a unui copil care a
raspuns deja e imediata, ca reluarea de pana acum); un raspuns bun o sterge. Cat se raceste, cererea iese pe loc
cu RuntimeError, la fel ca orice alta eroare a cititorului; chematorii o au deja ca pe un esec obisnuit.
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
		"""Inaintea unui Popen: arunca Racita cat timp pauza dupa ultimul esec nu a trecut."""
		with self._lacat:
			ramas = self.permis_la - self._ceas()
			if ramas > 0:
				# Mesaj constant: chematorii care scriu numai la schimbarea erorii nu umplu jurnalul.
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
		"""Copilul a murit, a fost omorat la termen sau a raspuns gresit."""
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
	"""Una pe fel de cititor si pe proces: un obiect cititor nou (alt ecran, alt semn) pastreaza racirea."""
	with _LACAT_RACIRI:
		r = _RACIRI.get(nume)
		if r is None:
			r = _RACIRI[nume] = Racire(nume)
		return r
