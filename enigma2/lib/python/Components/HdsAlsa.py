# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Restore the system ALSA library after an out-of-band postinst overwrite."""
import hashlib
import os
import re
import stat
import tempfile
import threading
import zlib

_PACHET = "libasound2"
_LIB = "usr/lib/libasound.so.2.0.0"
_ALIAS = "usr/lib/libasound.so.2"
_INFO = "var/lib/opkg/info/libasound2"
_INDEX = "etc/enigma2/hds-indexuri-semnate.json"
_LACAT = threading.Lock()
_copie = None
_ceas = None


def _semn(rad):
	# Only stat on the UI thread. A cache refresh can supply a missing checksum.
	semn = []
	for nume in (_LIB, _INFO + ".list", _INFO + ".md5sums", _ALIAS, _INDEX):
		try:
			s = os.lstat(os.path.join(rad, nume))
			semn.append((s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns))
		except FileNotFoundError:
			semn.append(None)
	return tuple(semn)


def _suma(rad, versiune, A):
	try:
		with open(os.path.join(rad, _INFO + ".md5sums"), "rb") as f:
			for linie in f:
				c = linie.split()
				if len(c) == 2 and c[1].lstrip(b"*./") == _LIB.encode() and re.fullmatch(b"[a-fA-F0-9]{32}", c[0]):
					return c[0].lower()
	except FileNotFoundError:
		pass
	# Never use a digest from another package revision or CPU.
	cache = A._amprente_tinute(rad)
	sume = cache.get("libasound_md5") if isinstance(cache, dict) else None
	if isinstance(sume, dict) and cache.get("canal") == "public":
		arh = A.P.citeste_configurarea(rad).arhitecturi
		potrivite = [v for a, v in sume.items() if a in arh and isinstance(v, list) and len(v) == 2
			and v[0] == versiune and isinstance(v[1], str) and re.fullmatch("[a-f0-9]{32}", v[1])]
		if len(potrivite) == 1:
			return potrivite[0][1].encode()
	return None


def _citeste(cale):
	try:
		if stat.S_ISREG(os.lstat(cale).st_mode):
			with open(cale, "rb") as f:
				limita = 8 * 1024 * 1024
				date = f.read(limita + 1)
				return date if len(date) <= limita else b""
	except FileNotFoundError:
		pass
	return b""


def _original(date, versiune, suma):
	if suma:
		return hashlib.md5(date).hexdigest().encode() == suma
	# Legacy feeds lack file digests. Check the ELF version until the next refresh.
	v = versiune.split(":")[-1].split("-r")[0]
	return bool(v and date.startswith(b"\x7fELF") and b"\0" + v.encode() + b"\0" in date)


def _legatura(rad, semn, A):
	alias = os.path.join(rad, _ALIAS)
	tinta = os.path.basename(_LIB)
	if os.path.islink(alias) and os.readlink(alias) == tinta:
		return semn
	with tempfile.TemporaryDirectory(dir=os.path.dirname(alias), prefix=".hds-alsa-") as dosar:
		tmp = os.path.join(dosar, "libasound.so.2")
		os.symlink(tinta, tmp)
		if _semn(rad) == semn and not A.opkg_ocupat(rad):
			os.replace(tmp, alias)
	return None


def _reface(rad, cale, date, mod, semn, A):
	# Do not truncate a mapped library or write through a symlink.
	fd, tmp = tempfile.mkstemp(dir=os.path.dirname(cale), prefix=".hds-alsa-")
	try:
		with os.fdopen(fd, "wb") as f:
			f.write(date)
		os.chmod(tmp, mod)
		if _semn(rad) != semn or A.opkg_ocupat(rad):
			return False
		os.replace(tmp, cale)
		return True
	finally:
		try:
			os.unlink(tmp)
		except FileNotFoundError:
			pass


def verifica(rad="/", feed=False):
	"""Return checked metadata or None to retry. Worker thread only."""
	global _copie
	if not _LACAT.acquire(False):
		return None
	try:
		semn = _semn(rad)
		if not semn[1]:
			_copie = None
			return semn
		from Components import HdsLimbaRestaurare as R
		A = R._actualizari()
		if A.opkg_ocupat(rad) or R._actualizare_in_lucru(A):
			return None
		with open(os.path.join(rad, _INFO + ".list"), "rb") as f:
			fisiere = {l.strip().lstrip(b"./") for l in f}
		if _LIB.encode() not in fisiere:
			return semn
		versiune = A.instalate(rad).get(_PACHET)
		if not versiune:
			return semn
		cale = os.path.join(rad, _LIB)
		suma = _suma(rad, versiune, A)
		cheie = (rad, versiune, semn[1])
		date = _citeste(cale)
		if _semn(rad) != semn or A.opkg_ocupat(rad):
			return None
		# A signed checksum may arrive while the library is being overwritten.
		# Revalidate the RAM copy against it before deciding to use the network.
		original = None
		if _copie and _copie[0] == cheie:
			try:
				original = zlib.decompress(_copie[1])
			except zlib.error:
				_copie = None
		if original and _original(original, versiune, suma):
			if date != original:
				if _reface(rad, cale, original, _copie[2], semn, A):
					print("[HdsAlsa] libasound2 %s refacuta local" % versiune)
				return None
		elif _original(date, versiune, suma):
			_copie = (cheie, zlib.compress(date, 1), os.stat(cale).st_mode & 0o777)
		else:
			_copie = None
		if _copie:
			return _legatura(rad, semn, A) if _ALIAS.encode() in fisiere else semn
		if feed:
			# The signed installer checks architecture and dependencies. Keep the installed version.
			def potrivit(index, instalate, actualizari):
				return (index.get(_PACHET, {}).get("version") == versiune
					and instalate.get(_PACHET) == versiune and _semn(rad) == semn)

			R._instaleaza(rad, [_PACHET], reinstaleaza=True, verifica_feed=potrivit)
			# Check the actual bytes even after a successful opkg exit.
			if _original(_citeste(cale), versiune, suma):
				print("[HdsAlsa] libasound2 %s refacuta din feed" % versiune)
				return None
			print("[HdsAlsa] libasound2 %s asteapta refacerea din feed" % versiune)
			return False
		return None
	finally:
		_LACAT.release()


class _Ceas:
	"""Also watch stores that invoke opkg directly."""
	def __init__(self):
		from enigma import eTimer
		self.semn = self.lucrare = None
		self.timer = eTimer()
		try:
			self.legatura = self.timer.timeout.connect(self.verifica)
		except AttributeError:
			self.timer.callback.append(self.verifica)
		self.timer.start(1000, True)

	def verifica(self):
		from Components.HdsImportSurse import Lucrare
		try:
			if self.semn != _semn("/"):
				self.lucrare = Lucrare(lambda: verifica(feed=True), self.gata)
				return
		except OSError:
			pass
		self.timer.start(5000, True)

	def gata(self, semn, eroare):
		self.lucrare = None
		self.semn = semn
		if eroare:
			print("[HdsAlsa] %s" % eroare)
		self.timer.start(300000 if eroare or semn is False else 5000, True)


def porneste():
	global _ceas
	if _ceas is None:
		_ceas = _Ceas()
