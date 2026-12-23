# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Optional archive of IPTV bouquets when installing a channel list."""
import os
import stat
import sys
import tempfile
from functools import wraps

MAX_FISIER = 2 * 1024 * 1024
MAX_TOTAL = 16 * 1024 * 1024
MAX_BUCHETE = 256


def _nume(nume):
	if not isinstance(nume, str) or len(nume) > 255 or not nume.startswith("userbouquet.") or not nume.endswith(".tv") \
			or any(c in nume for c in '/\\\r\n\0"') or any(ord(c) < 32 for c in nume):
		raise ValueError("Invalid IPTV bouquet name")
	return nume


def _citeste(cale, limita=MAX_FISIER):
	with open(cale, "rb") as f:
		date = f.read(limita + 1)
	if len(date) > limita:
		raise ValueError("IPTV bouquet archive exceeds its size limit")
	return date


def _atomic(cale, date, mod):
	fd, provizoriu = tempfile.mkstemp(prefix=".hds-iptv-", dir=os.path.dirname(cale))
	try:
		with os.fdopen(fd, "wb") as f:
			f.write(date)
			f.flush()
			os.fsync(f.fileno())
		os.chmod(provizoriu, mod)
		os.replace(provizoriu, cale)
	finally:
		try:
			os.unlink(provizoriu)
		except FileNotFoundError:
			pass


class ArhivaIptv:
	def __init__(self, selectie, radacina="/etc/enigma2"):
		self.selectie, self.radacina = selectie, os.path.realpath(radacina)
		self.dosar = None
		self.fisiere = []

	def pastreaza(self):
		lista = self.selectie()
		if lista is False or lista is None:
			lista = []
		if not isinstance(lista, (list, tuple)) or len(lista) > MAX_BUCHETE:
			raise ValueError("Invalid IPTV bouquet selection")
		nume = list(dict.fromkeys(_nume(n) for n in lista))
		if not nume:
			if self.dosar is not None:
				self.dosar.cleanup()
			self.dosar, self.fisiere = None, []
			return False
		nou = tempfile.TemporaryDirectory(prefix="hds-iptv-arhiva-")
		fisiere, total = [], 0
		try:
			for n in nume:
				cale = os.path.join(self.radacina, n)
				if os.path.dirname(os.path.realpath(cale)) != self.radacina or not stat.S_ISREG(os.stat(cale).st_mode):
					raise ValueError("IPTV bouquet is outside the settings directory")
				date = _citeste(cale)
				total += len(date)
				if total > MAX_TOTAL:
					raise ValueError("IPTV bouquet archive exceeds its total size limit")
				_atomic(os.path.join(nou.name, n), date, 0o600)
				fisiere.append((n, stat.S_IMODE(os.stat(cale).st_mode)))
		except Exception:
			nou.cleanup()
			raise
		vechi = self.dosar
		self.dosar, self.fisiere = nou, fisiere
		if vechi is not None:
			vechi.cleanup()
		return bool(fisiere)

	def restaureaza(self):
		if self.dosar is None or not self.fisiere:
			return None
		index = os.path.join(self.radacina, "bouquets.tv")
		try:
			date = _citeste(index)
		except FileNotFoundError:
			date = b"#NAME Bouquets (TV)\n"
		for n, mod in self.fisiere:
			payload = _citeste(os.path.join(self.dosar.name, n))
			_atomic(os.path.join(self.radacina, n), payload, mod)
			ref = ('FROM BOUQUET "%s" ORDER BY bouquet' % n).encode("utf-8")
			if not any(rand.startswith(b"#SERVICE ") and ref in rand for rand in date.splitlines()):
				if date and not date.endswith(b"\n"):
					date += b"\n"
				date += b"#SERVICE 1:7:1:0:0:0:0:0:0:0:" + ref + b"\n"
		# The list becomes visible only after restoring the real files.
		_atomic(index, date, 0o644)
		return None


def pregatesteModul(modul, radacina="/etc/enigma2"):
	if getattr(modul, "_hdsArhivaIptv", None) is not None:
		return False
	keep, restore, search = (getattr(modul, n, None) for n in ("keepiptv", "copy_files_to_enigma2", "SearchIPTV"))
	if not all(callable(f) for f in (keep, restore, search)):
		return False
	arhiva = ArhivaIptv(lambda: modul.SearchIPTV(), radacina)

	@wraps(keep)
	def pastreaza():
		return arhiva.pastreaza()

	@wraps(restore)
	def restaureaza():
		return arhiva.restaureaza()

	modul.keepiptv, modul.copy_files_to_enigma2 = pastreaza, restaureaza
	modul._hdsArhivaIptv = arhiva
	return True


def adapteaza(plugin):
	"""After normal import: names already imported in the plugin also point to the same archive."""
	modul = sys.modules.get("Plugins.Extensions.LinuxsatPanel.LCNScanner.Lcn")
	if modul is None:
		return False
	vechi = {n: getattr(modul, n, None) for n in ("keepiptv", "copy_files_to_enigma2")}
	if not pregatesteModul(modul):
		return False
	for nume, functie in vechi.items():
		if getattr(plugin, nume, None) is functie:
			setattr(plugin, nume, getattr(modul, nume))
	return True
