# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com. GPL-2.0-only.
"""Referinte DVB absente din PAT, regasite de scanare cu acelasi nume si satelit."""
import os
import threading
import tempfile
import unicodedata

_lipsa = {}
_generatie = 0
_lock = threading.Lock()


def identitate(ref):
	try:
		p = str(ref).split(":")
		if len(p) < 10 or int(p[0], 16) != 1 or int(p[1], 16) != 0:
			return None
		sid, tsid, onid, ns = (int(x, 16) for x in p[3:7])
		return (sid, ns, tsid, onid) if 0 <= ns >> 16 < 3600 else None
	except (TypeError, ValueError):
		return None


def nume(text):
	return " ".join(unicodedata.normalize("NFC", str(text or "")).casefold().split())


def noteaza(ref, text):
	cheie = identitate(ref)
	if cheie and nume(text):
		with _lock:
			_lipsa[cheie] = nume(text)


def dinServiciu(nav):
	try:
		from enigma import eServiceCenter
		from Components.Converter import HdsCommon
		ref = nav.originalPlayingServiceReference
		service = nav.getCurrentService()
		d = HdsCommon.frontend_status(service, ref, ("lock",)) or {}
		if d.get("lock") != 1 or HdsCommon.tuner_state(service, ref) == "TUNING":
			return
		info = eServiceCenter.getInstance().info(ref)
		noteaza(ref.toString(), info.getName(ref))
	except (AttributeError, TypeError, RuntimeError):
		return


def areNotate():
	with _lock:
		return bool(_lipsa)


def incepe():
	global _generatie
	with _lock:
		_generatie += 1
		return _generatie


def inlocuiri(corp, lipsa):
	if corp.get("stare") != "terminata":
		return {}
	servicii = {}
	for s in corp.get("servicii", ()):
		try:
			sid, ns, tsid, onid = (int(x, 16) for x in s["cheie"].split(":"))
			if not 0 <= ns >> 16 < 3600:
				continue
			servicii[(sid, ns, tsid, onid)] = (nume(s["nume"]), "1:0:%X:%X:%X:%X:%X:0:0:0:" % (int(s["tip"]), sid, tsid, onid, ns))
		except (KeyError, TypeError, ValueError):
			continue
	rez = {}
	for veche, text in lipsa.items():
		if veche in servicii:
			continue
		candidate = [ref for k, (n, ref) in servicii.items() if n == text and k[1] >> 16 == veche[1] >> 16]
		if len(candidate) == 1:
			rez[veche] = candidate[0]
	return rez


def repara(corp, generatie, dosar="/etc/enigma2"):
	with _lock:
		if generatie != _generatie:
			return 0
		mapping = inlocuiri(corp, dict(_lipsa))
	if not mapping:
		return 0
	count = 0
	for entry in os.scandir(dosar):
		if not entry.name.startswith("userbouquet.") or not entry.name.endswith((".tv", ".radio")) or not entry.is_file(follow_symlinks=False):
			continue
		with open(entry.path, "rb") as f:
			before = f.read()
		lines = before.splitlines(keepends=True)
		changed = 0
		for i, line in enumerate(lines):
			if line.startswith(b"#SERVICE "):
				new = mapping.get(identitate(line[9:].strip().decode("ascii", errors="replace")))
				if new:
					ending = b"\r\n" if line.endswith(b"\r\n") else b"\n" if line.endswith(b"\n") else b""
					lines[i] = b"#SERVICE " + new.encode("ascii") + ending
					changed += 1
		if not changed:
			continue
		fd, path = tempfile.mkstemp(prefix=".hds-mutare-", dir=dosar)
		try:
			with os.fdopen(fd, "wb") as f:
				f.write(b"".join(lines))
			os.chmod(path, entry.stat(follow_symlinks=False).st_mode)
			with _lock:
				if generatie != _generatie:
					return count
				with open(entry.path, "rb") as f:
					if f.read() != before:
						continue
				os.replace(path, entry.path)
				count += changed
		finally:
			if os.path.exists(path):
				os.unlink(path)
	return count


def dupaScanare(corp, generatie):
	from twisted.internet import threads
	def gata(count):
		if count:
			from enigma import eDVBDB
			eDVBDB.getInstance().reloadBouquets()
			print("[HdsCanaleMutate] referinte actualizate: %d" % count)
	def eroare(failure):
		print("[HdsCanaleMutate] actualizarea buchetelor: %s" % failure.getErrorMessage())
	threads.deferToThread(repara, corp, generatie).addCallbacks(gata, eroare)
