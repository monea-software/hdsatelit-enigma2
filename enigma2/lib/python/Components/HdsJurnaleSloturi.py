# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsJurnaleSloturi.py: "Logs of other slots", without screen. Used by the receiver screen
# (Screens/HdsJurnaleSloturi.py) and the /logs-slots web page (Plugins/Extensions/HdsWebControl/sloturi_web.py), so
# both see the same thing and do the same thing.
#
# When an image from another slot does not start, its boot steps, failed boot reports and crash logs remain in its
# slot. Here: one job at a time, on a thread, via the tools/hds-raport.sh program (the same one that writes and sends
# the failed boot report, independent of enigma2): search()
#   found slots (hds-raport.sh slots search: multiboot linuxrootfsN folders, other roots on disks and internal memory,
#            mounted read-only); put() a single report
#   with everything the slots left, put on the stick and sent (hds-raport.sh slots put): a single press, no
#            choices; without network the report remains in the receiver and leaves by itself at the next boot. state()
# says what is happening and the result, with texts ready to show. The file imports nothing from enigma2
# on load: PC tests provide their program (PROGRAM).

import os
import subprocess
import threading
import time

PROGRAM = "/usr/bin/hds-raport.sh"
TERMEN_CAUTA_S = 120
TERMEN_PUNE_S = 300


def _(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


def N_(text):
	"""Marker for xgettext (--keyword=N_): text is translated at use."""
	return text


TITLU = N_("Jurnalele celorlalte sloturi")
DESCRIERE = N_("Dacă o imagine dintr-un alt slot nu pornește, aici iei pașii pornirilor ei, rapoartele și jurnalele "
	"de cădere rămase acolo. O apăsare le pune pe stick și le trimite, ca să aflăm de ce nu pornește.")
BUTON = N_("Pune pe stick și trimite")
CAUT = N_("Caut celelalte sloturi...")
NICIUN_SLOT = N_("Nu am găsit alte sloturi pe acest receptor.")
RAND_SLOT = N_("%(nume)s, %(imagine)s: porniri %(porniri)d, rapoarte %(rapoarte)d, jurnale de cădere %(caderi)d")
LUCREZ = N_("Pun jurnalele pe stick și le trimit...")
PE_STICK = N_("Pus pe stick, în dosarul hds-raport.")
FARA_STICK = N_("Nu e niciun stick pus: raportul a rămas în receptor.")
TRIMIS = N_("Trimis. Codul raportului: %s.")
NETRIMIS = N_("Nu am putut trimite acum: raportul pleacă singur la pornirea următoare, când receptorul are rețea.")
EROARE = N_("Nu am putut face raportul.")
LIPSA_PROGRAM = N_("Lipsește programul raportului din această imagine.")
ETICHETA_SLOTURI = N_("Ce am găsit în celelalte sloturi")
ETICHETA_COD = N_("Codul raportului")


class Lucrare(object):
	"""Single job at a time (find or put), on a thread; status is read anytime."""

	def __init__(self, program=None, ruleaza=None):
		self.program = program or PROGRAM
		self.ruleaza = ruleaza or self._ruleaza
		self.zavor = threading.Lock()
		self.fel = ""           # find / put: current or last job
		self.merge = False
		self.sloturi = None     # list of dictionaries, after last find
		self.rezultat = None    # dictionary of last put (file, stick, code, reason)
		self.cand = 0

	def _ruleaza(self, argumente, termen):
		p = subprocess.run(["/bin/sh", self.program] + argumente, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
			timeout=termen)
		return p.stdout.decode("utf-8", "replace")

	def porneste(self, fel):
		"""Starts find or put; False if another job is running now."""
		with self.zavor:
			if self.merge:
				return False
			self.merge = True
			self.fel = fel
		threading.Thread(target=self._fir, args=(fel,), name="hds-jurnale-sloturi", daemon=True).start()
		return True

	def _fir(self, fel):
		try:
			if not os.path.isfile(self.program):
				iesire = None
			elif fel == "cauta":
				iesire = self.ruleaza(["sloturi", "cauta"], TERMEN_CAUTA_S)
			else:
				iesire = self.ruleaza(["sloturi", "pune"], TERMEN_PUNE_S)
		except Exception:
			iesire = ""
		with self.zavor:
			if fel == "cauta":
				self.sloturi = citesteSloturi(iesire)
			else:
				self.rezultat = citesteRezultat(iesire)
				# after put, list remains the previous one (slots do not change)
			self.cand = time.time()
			self.merge = False

	def stare(self):
		with self.zavor:
			return {"fel": self.fel, "merge": self.merge, "sloturi": self.sloturi, "rezultat": self.rezultat}


def citesteSloturi(iesire):
	"""Rows "slot|name|image|starts|reports|crashes" -> list; None if program is missing."""
	if iesire is None:
		return None
	lista = []
	for rand in iesire.splitlines():
		parti = rand.split("|")
		if len(parti) != 6 or parti[0] != "slot":
			continue
		try:
			numere = [int(x) for x in parti[3:]]
		except ValueError:
			continue
		nume = parti[1].rstrip("/")
		lista.append({"nume": os.path.basename(nume) or nume, "cale": nume, "imagine": parti[2].strip() or "?",
			"porniri": numere[0], "rapoarte": numere[1], "caderi": numere[2]})
	return lista


def citesteRezultat(iesire):
	"""Key=value rows of "slots put" -> dictionary; {"reason": "program"} if program is missing."""
	if iesire is None:
		return {"motiv": "program"}
	d = {}
	for rand in iesire.splitlines():
		k, semn, v = rand.partition("=")
		if semn and k in ("fisier", "stick", "cod", "motiv") and k not in d:
			d[k] = v.strip()
	return d


def textSloturi(sloturi):
	"""List text, ready to show."""
	if sloturi is None:
		return _(LIPSA_PROGRAM)
	if not sloturi:
		return _(NICIUN_SLOT)
	return "\n".join(_(RAND_SLOT) % s for s in sloturi)


def textRezultat(r):
	"""Result text of put operation: where the report is and if it was sent."""
	if not r:
		return ""
	motiv = r.get("motiv", "")
	if motiv == "program":
		return _(LIPSA_PROGRAM)
	if motiv == "fara-sloturi":
		return _(NICIUN_SLOT)
	if not r.get("fisier"):
		return _(EROARE)
	randuri = [_(PE_STICK) if r.get("stick", "nu") not in ("", "nu") else _(FARA_STICK)]
	cod = r.get("cod", "nu")
	randuri.append(_(TRIMIS) % cod if cod.isdigit() else _(NETRIMIS))
	return "\n".join(randuri)


def codRezultat(r):
	"""Sent report code (6 digits), or "" if not sent."""
	cod = (r or {}).get("cod", "")
	return cod if cod.isdigit() else ""


_unic = [None]


def lucrare():
	if _unic[0] is None:
		_unic[0] = Lucrare()
	return _unic[0]
