# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# conturi.py: accounts and keys of subtitle sources (username and password OpenSubtitles, application key, subs.ro
# keys and SubDL), kept in a separate file, encrypted with a key linked to the device.
#
# Why this way: /etc/enigma2/settings ends up in backups and on forums; this file is not in settings, has 0600 permissions, and is
# encrypted with a key made from the receiver's identity (network card address and /etc/machine-id), so a copy moved to another receiver
# or reached on the internet no longer provides the password. It does not protect against someone who already has root on the same
# receiver (they can recreate the key): that depends on the root password and the web interface with password.
#
# Encryption, only with standard modules (hmac, hashlib): encryption and verification keys are derived with HMAC-SHA256
# from the device key; text is mixed (XOR) with a string made from HMAC-SHA256(key, nonce || counter), and at the end HMAC-SHA256
# over the nonce and the encrypted text (encryption, then verification). The nonce is random (16 bytes) at each write.
# A changed, corrupted, or file from another device is read as empty (the user writes the data again).
#
# Nothing here writes values to the log: only what happened ("cannot read").

import base64
import hashlib
import hmac
import json
import os
import secrets

CALE = "/etc/enigma2/hdsatelit/subtitrari-conturi.bin"
VERSIUNE = 1
MAX_OCTETI = 64 * 1024
CAMPURI = ("os_utilizator", "os_parola", "os_cheie_aplicatie", "subsro_cheie", "subdl_cheie")
MAX_CAMP = 256
_SPUS = {}     # path -> (size, time) of the account file that the log already reported as unreadable


def _citesteText(cale):
	try:
		with open(cale, "r", encoding="utf-8") as f:
			return f.read(512).strip()
	except (OSError, IOError):
		return ""


def identitateAparat(retea="/sys/class/net", masina="/etc/machine-id"):
	"""MAC address via cable (eth0, otherwise the first interface with an address) and /etc/machine-id."""
	mac = _citesteText(os.path.join(retea, "eth0", "address"))
	if not mac:
		try:
			for n in sorted(os.listdir(retea)):
				if n != "lo":
					mac = _citesteText(os.path.join(retea, n, "address"))
					if mac and mac != "00:00:00:00:00:00":
						break
		except OSError:
			mac = ""
	return "%s|%s" % (mac.lower(), _citesteText(masina))


def _chei(identitate):
	baza = hmac.new(b"hds-subtitrari-conturi-v1", identitate.encode("utf-8"), hashlib.sha256).digest()
	return (hmac.new(baza, b"criptare", hashlib.sha256).digest(), hmac.new(baza, b"verificare", hashlib.sha256).digest())


def _sir(cheie, nonce, lungime):
	iesire = bytearray()
	contor = 0
	while len(iesire) < lungime:
		iesire += hmac.new(cheie, nonce + contor.to_bytes(8, "big"), hashlib.sha256).digest()
		contor += 1
	return bytes(iesire[:lungime])


def cripteaza(date, identitate, nonce=None):
	"""dict -> file bytes (JSON with nonce, encrypted text, and verification, in base64)."""
	k_c, k_v = _chei(identitate)
	nonce = nonce or secrets.token_bytes(16)
	text = json.dumps(date, ensure_ascii=False, sort_keys=True).encode("utf-8")
	criptat = bytes(a ^ b for a, b in zip(text, _sir(k_c, nonce, len(text))))
	semn = hmac.new(k_v, nonce + criptat, hashlib.sha256).digest()
	return json.dumps({"v": VERSIUNE, "n": base64.b64encode(nonce).decode("ascii"),
		"c": base64.b64encode(criptat).decode("ascii"), "s": base64.b64encode(semn).decode("ascii")}).encode("ascii")


def decripteaza(octeti, identitate):
	"""File bytes -> dict, or None (corrupted, changed, or from another device)."""
	try:
		plic = json.loads(octeti.decode("ascii"))
		if plic.get("v") != VERSIUNE:
			return None
		nonce = base64.b64decode(plic["n"])
		criptat = base64.b64decode(plic["c"])
		semn = base64.b64decode(plic["s"])
	except (ValueError, KeyError, TypeError, AttributeError, UnicodeDecodeError):
		return None
	k_c, k_v = _chei(identitate)
	if not hmac.compare_digest(semn, hmac.new(k_v, nonce + criptat, hashlib.sha256).digest()):
		return None
	text = bytes(a ^ b for a, b in zip(criptat, _sir(k_c, nonce, len(criptat))))
	try:
		date = json.loads(text.decode("utf-8"))
	except (ValueError, UnicodeDecodeError):
		return None
	return date if isinstance(date, dict) else None


def _curat(date):
	rez = {}
	for k in CAMPURI:
		v = date.get(k) if isinstance(date, dict) else None
		if isinstance(v, str) and v.strip():
			rez[k] = v.strip()[:MAX_CAMP]
	return rez


def _cheieDinImagine():
	"""True if the image has set the OpenSubtitles application key (surse/opensubtitles.FISIER_CHEIE, non-empty)."""
	try:
		from .surse.opensubtitles import FISIER_CHEIE
		return os.path.getsize(FISIER_CHEIE) > 0
	except (OSError, IOError, ImportError):
		return False


def _punteSubsSupport(cale):
	"""SSP0912A: after a successful write to the real path, the keys also end up in the SubsSupport settings (if installed)."""
	if cale != CALE:
		return
	try:
		from . import punte_subssupport
		punte_subssupport.sincronizeaza()
	except Exception:
		pass


class Conturi(object):
	"""File reading and writing; `identitate` and `cale` can change (tests)."""

	def __init__(self, cale=CALE, identitate=None):
		self.cale = cale
		self._identitate = identitate

	def identitate(self):
		return self._identitate if self._identitate is not None else identitateAparat()

	def citeste(self):
		"""dict with fields from CAMPURI that exist; {} if the file is missing or unreadable. An unreadable
		file is logged only once (for the same file size and time), not on every read: the web page
		requests the status every 1.5s."""
		try:
			st = os.stat(self.cale)
			if st.st_size > MAX_OCTETI:
				return {}
			with open(self.cale, "rb") as f:
				octeti = f.read()
		except (OSError, IOError):
			return {}
		date = decripteaza(octeti, self.identitate())
		if date is None:
			semn = (self.cale, st.st_size, int(st.st_mtime))
			if _SPUS.get(self.cale) != semn:
				_SPUS[self.cale] = semn
				print("[HdsSubtitrariInternet] conturile nu se pot citi (fisier schimbat sau de pe alt receptor)")
			return {}
		return _curat(date)

	def scrie(self, date):
		"""Writes the given fields (atomic, 0600). -> True/False."""
		octeti = cripteaza(_curat(date), self.identitate())
		nou = self.cale + ".nou"
		try:
			d = os.path.dirname(self.cale)
			if d and not os.path.isdir(d):
				os.makedirs(d)
			fd = os.open(nou, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
			try:
				if hasattr(os, "fchmod"):
					os.fchmod(fd, 0o600)
				rest = octeti
				while rest:
					rest = rest[os.write(fd, rest):]
				os.fsync(fd)
			finally:
				os.close(fd)
			os.replace(nou, self.cale)
			_punteSubsSupport(self.cale)
			return True
		except (OSError, IOError) as e:
			print("[HdsSubtitrariInternet] conturile nu s-au scris: %s" % (e.strerror or e.__class__.__name__))
			try:
				os.unlink(nou)
			except OSError:
				pass
			return False

	def schimba(self, **campuri):
		"""Changes some fields: an empty value or None deletes the field; the others remain. -> True/False."""
		date = self.citeste()
		for k, v in campuri.items():
			if k not in CAMPURI:
				continue
			if v is None or not str(v).strip():
				date.pop(k, None)
			else:
				date[k] = str(v).strip()[:MAX_CAMP]
		return self.scrie(date)

	def stare(self, date=None):
		"""For screens and web: field status and fully saved values.
		`date`: fields already read (a single file read)."""
		date = self.citeste() if date is None else date
		rez = dict((k, k in date) for k in CAMPURI)
		rez["os_utilizator_text"] = date.get("os_utilizator", "")
		rez["valori"] = {k: date.get(k, "") for k in CAMPURI}
		try:
			from .surse.opensubtitles import cheieAplicatie
			rez["valori"]["os_cheie_aplicatie"] = cheieAplicatie(date)
		except (ImportError, UnicodeError):
			pass
		# The key from the image remains indicated even when its file does not contain valid
		# text. deletion remains only for the user-written key (then it reverts to the one in the image)
		rez["os_cheie_aplicatie_imagine"] = _cheieDinImagine()
		return rez
