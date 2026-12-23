# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsFisierSigur - watchdog for a state JSON file from /etc/enigma2 (measurements, tracks, and channel access):
# a file that could not be read is never overwritten.
#
# Reading gives one of the
#   states: MISSING (ENOENT, ENOTDIR): empty memory, writes
#   normally; READ: writes
#   normally; UNREADABLE (any other read error: EIO, EACCES, EMFILE, ENOMEM): empty memory, read-only (no disk writes;
#     what is currently in memory remains); read again after REINCERCARE_S, at most REINCERCARI_MAX times,
#     and at the next boot; upon a successful read, memory merges over the file; CORRUPT (bad JSON,
#   truncated file, wrong shape, v smaller or missing): before the first write, the file is set aside as
#     <name>.corrupt-YYYYMMDD (hard link, otherwise rename; at most MAX_STRICATE remain), only then is it written; if
#     it cannot be set aside: DEGRADED; V_MAI_MARE (written
#   by a newer image version), PREA_MARE, DEGRADED: read-only until the next boot. Setting aside is done only at the first
# write, so those who only read do not touch the disk. If the file has changed since the last read or write (different
# fingerprint: size, mtime, inode; and a file appearing after a MISSING read), it is not written and nothing that wasn't
# read is set aside: it is read again, and memory merges over it. The copy just set aside is not deleted during cleanup
# (the day in the name comes from the receiver's clock, which may be behind); a copy that is already the same file as
# the live one (crash between setting aside and replacement) is reused. Writing remains the
# responsibility of each module (temporary + fsync + os.replace, then written()); here is only the gate before it.
#
# Clean module (no enigma): PC tests in test_fisier_sigur.py and
# in the tests of the three modules that use it.

from __future__ import absolute_import

import errno
import json
import os
import time

REINCERCARE_S = 600
REINCERCARI_MAX = 3
MAX_STRICATE = 2

LIPSESTE = "lipseste"
CITIT = "citit"
NECITIT = "necitit"
STRICAT = "stricat"
DEGRADAT = "degradat"
V_MAI_MARE = "v-mai-mare"
PREA_MARE = "prea-mare"

SE_SCRIE = (LIPSESTE, CITIT)
NUMAI_CITIRE = (NECITIT, DEGRADAT, V_MAI_MARE, PREA_MARE)
_LIPSA = (errno.ENOENT, errno.ENOTDIR)


def _monoton():
	return time.monotonic()


def _zi(t):
	return time.strftime("%Y%m%d", time.localtime(t))


def _jurnal_implicit(text):
	print("[HdsFisierSigur] %s" % text)


class FisierJson(object):
	"""Read and write gate for a JSON file {"v": version, ...}. `monoton` measures the wait between retries (does
	not jump with the receiver clock), `ceas` provides the day in the .corrupt name."""

	def __init__(self, cale, max_octeti, versiune, jurnal=None, monoton=None, ceas=None):
		self.cale = cale
		self.max_octeti = max_octeti
		self.versiune = versiune
		self._jurnal = jurnal or _jurnal_implicit
		self._monoton = monoton or _monoton
		self._ceas = ceas or time.time
		self.stare = None
		self.detaliu = ""
		self.pus_deoparte = None
		self._amprenta = None
		self._reincercari = 0
		self._ultima = None
		self._anuntat = None

	# ------------------------------------------------ reading

	def citeste(self):
		"""-> the object (dict with "v" equal to the version) or None; state remains in self.state. Do not raise."""
		self._amprenta = None
		self.detaliu = ""
		try:
			with open(self.cale, "rb") as f:
				st = os.fstat(f.fileno())
				self._amprenta = (st.st_size, st.st_mtime_ns, st.st_ino)
				if st.st_size > self.max_octeti:
					return self._iese(PREA_MARE, "%d octeti" % st.st_size)
				date = f.read(self.max_octeti + 1)
			if len(date) > self.max_octeti:
				return self._iese(PREA_MARE, "peste %d octeti" % self.max_octeti)
			obiect = json.loads(date.decode("utf-8"))
		except (IOError, OSError) as e:
			if getattr(e, "errno", None) in _LIPSA:
				return self._iese(LIPSESTE)
			return self._iese(NECITIT, "%s: %s" % (type(e).__name__, e))
		except MemoryError as e:
			return self._iese(NECITIT, "MemoryError: %s" % e)
		except (ValueError, RecursionError) as e:
			return self._iese(STRICAT, "%s: %s" % (type(e).__name__, e))
		if not isinstance(obiect, dict):
			return self._iese(STRICAT, "nu e un obiect")
		v = obiect.get("v")
		if isinstance(v, int) and not isinstance(v, bool) and v > self.versiune:
			return self._iese(V_MAI_MARE, "v=%d" % v)
		if v != self.versiune or isinstance(v, bool):
			return self._iese(STRICAT, "v=%r" % (v,))
		self.stare = CITIT
		return obiect

	def _iese(self, stare, detaliu=""):
		self.stare = stare
		self.detaliu = detaliu
		if stare == NECITIT:
			self._ultima = self._monoton()
		if stare == STRICAT:
			self._jurnal("%s stricat (%s): se pune deoparte inaintea primei scrieri" % (self.cale, detaliu))
		elif stare in NUMAI_CITIRE:
			self._jurnal("%s: numai citire, %s (%s)" % (self.cale, stare, detaliu))
		return None

	def stricat(self, detaliu):
		"""For module: the file was read, but its shape is not the known one (e.g., "c" is not an object)."""
		self._iese(STRICAT, detaliu)

	def numai_citire(self):
		return self.stare in NUMAI_CITIRE

	# ------------------------------------------------ retry

	def la_timp(self):
		"""True (and one retry consumed) when, after an unsuccessful read, the time for a new read has come."""
		if self.stare != NECITIT or self._reincercari >= REINCERCARI_MAX:
			return False
		acum = self._monoton()
		if self._ultima is not None and acum - self._ultima < REINCERCARE_S:
			return False
		self._reincercari += 1
		self._ultima = acum
		return True

	# ------------------------------------------------ write gate

	def poate_scrie(self, reciteste):
		"""Before every write. `reciteste()` is the module's: reads again (via read()) and, only if the state becomes
		READ, merges memory over what is on disk. -> True if it can be written now."""
		if self.stare == NECITIT and self.la_timp():
			reciteste()
		if self.stare in (STRICAT, LIPSESTE, CITIT) and self._amprenta_acum() != self._amprenta:
			# the file has changed since the last read or write (appeared, replaced, put back, disappeared): what is now on
			# disk has not been read yet
			reciteste()
		if self.stare == STRICAT:
			if self._amprenta_acum() is None:
				self.stare, self.detaliu = LIPSESTE, ""
			elif self._pune_deoparte():
				self.stare, self.detaliu = CITIT, ""
			else:
				self.stare = DEGRADAT
		if self.stare in SE_SCRIE:
			self._anuntat = None
			return True
		if self._anuntat != (self.stare, self.detaliu):
			self._anuntat = (self.stare, self.detaliu)
			self._jurnal("%s nu se scrie: numai citire, %s (%s)" % (self.cale, self.stare, self.detaliu))
		return False

	def scris(self):
		"""After each successful module write (after os.replace): the file on disk is exactly the memory, so its fingerprint
		becomes the known one; without it, the next write would take its own file as one changed by someone else."""
		self._amprenta = self._amprenta_acum()

	def _amprenta_acum(self):
		try:
			st = os.stat(self.cale)
		except (IOError, OSError):
			return None
		return (st.st_size, st.st_mtime_ns, st.st_ino)

	def _pune_deoparte(self):
		"""The bad file also becomes <name>.corrupt-YYYYMMDD, without any write: first a hard link (the live file remains
		in place until the atomic write replaces it), only if the link is not possible, a rename."""
		cale = self.cale
		deja = self._copia_existenta()
		if deja is not None:
			# a previous setting aside, followed by a crash before replacement: the copy is the live file itself
			self.pus_deoparte = deja
			self._jurnal("%s e deja pus deoparte ca %s" % (cale, os.path.basename(deja)))
			return True
		nume = "%s.stricat-%s" % (cale, _zi(self._ceas()))
		tinta, n = nume, 1
		while os.path.lexists(tinta):
			n += 1
			tinta = "%s-%d" % (nume, n)
		try:
			os.link(cale, tinta)
		except (IOError, OSError, AttributeError, NotImplementedError) as e:
			self._jurnal("fara legatura pentru %s: %s; redenumesc" % (cale, e))
			try:
				os.rename(cale, tinta)
			except (IOError, OSError) as e2:
				self.detaliu = "nu s-a putut pune deoparte: %s" % e2
				self._jurnal("nu pot pune deoparte %s: %s" % (cale, e2))
				return False
			self._amprenta = None        # the live file is no longer in place
		self.pus_deoparte = tinta
		self._jurnal("%s pus deoparte ca %s" % (cale, os.path.basename(tinta)))
		self._curata_stricate(os.path.basename(tinta))
		return True

	def _stricate(self):
		"""-> (folder, names of .corrupt copies of the file); empty list if the folder cannot be read."""
		dosar = os.path.dirname(self.cale) or "."
		inceput = os.path.basename(self.cale) + ".stricat-"
		try:
			return dosar, [x for x in os.listdir(dosar) if x.startswith(inceput)]
		except (IOError, OSError):
			return dosar, []

	def _copia_existenta(self):
		"""Path of the .corrupt copy that is the same file (same device and inode) as the live file, or None."""
		try:
			viu = os.stat(self.cale)
		except (IOError, OSError):
			return None
		dosar, stricate = self._stricate()
		for x in sorted(stricate):
			p = os.path.join(dosar, x)
			try:
				st = os.stat(p)
			except (IOError, OSError):
				continue
			if st.st_ino and (st.st_dev, st.st_ino) == (viu.st_dev, viu.st_ino):
				return p
		return None

	def _curata_stricate(self, abia_facuta):
		"""At most MAX_STRICATE copies remain. The newly made copy is never deleted: the day in its name comes from the
		receiver clock, which may be behind, so the order by name does not guarantee it is the newest."""
		dosar, stricate = self._stricate()
		inceput = os.path.basename(self.cale) + ".stricat-"

		def ordine(x):
			parti = x[len(inceput):].split("-")
			return (parti[0], int(parti[1]) if len(parti) > 1 and parti[1].isdigit() else 1)
		celelalte = sorted((x for x in stricate if x != abia_facuta), key=ordine)
		de_pastrat = MAX_STRICATE - 1
		for x in celelalte[:-de_pastrat] if de_pastrat > 0 else celelalte:
			try:
				os.remove(os.path.join(dosar, x))
			except (IOError, OSError):
				pass


def uneste_peste(disc, memorie, maxim, uneste=None):
	"""After a good read that came late: entries from disk first, then those from memory (newer, so at the end and
	winning on the same key; `merge(old, new)` for a field-based merge). The oldest ones leave over the maximum."""
	rez = dict(disc)
	for k, v in memorie.items():
		vechi = rez.pop(k, None)
		rez[k] = uneste(vechi, v) if (uneste is not None and vechi is not None) else v
	while len(rez) > maxim:
		del rez[next(iter(rez))]
	return rez
