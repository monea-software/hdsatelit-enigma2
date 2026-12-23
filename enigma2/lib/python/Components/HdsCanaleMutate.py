# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com. GPL-2.0-only.
"""DVB references absent from PAT, rediscovered by scan with the same name and satellite."""
import os
import threading
import tempfile
import unicodedata

_lipsa = {}
_generatie = 0
_lock = threading.Lock()
# FAH1612Q (AS1030): zap generations in which each reference was seen missing from the PAT with the tuner locked,
# the references the user declined to remove (EXIT on the message) and the cached live twin of each reference
_zapuri = {}
_refuzate = set()
_gemeni = {}
MIN_ZAPURI = 2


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


def noteaza(ref, text, zap=None):
	cheie = identitate(ref)
	if cheie and nume(text):
		with _lock:
			_lipsa[cheie] = nume(text)
			if zap is not None:
				_zapuri.setdefault(cheie, set()).add(zap)


def zap_nou(nav, ref):
	"""False for the event that follows the guard's own restart of the same zap (Components/HdsReincercareAcordare.py,
	_reia: Navigation.playService raises hdsGeneratieZap too), which must not count as a second zap of the user. The
	same test as the guard's reset of its retries; called before the guard updates its ref and generation."""
	paza = getattr(nav, "hdsReincercareAcordare", None)
	if paza is None:
		return True
	return not getattr(paza, "in_reluare", False) and (ref != getattr(paza, "ref", None) or
		getattr(nav, "hdsGeneratieZap", 0) != getattr(paza, "generatie", None))


def dinServiciu(nav):
	"""Notes the channel playing now as missing from the PAT (tuner locked), with the zap generation when it is a
	new zap of the user (FAH1612Q)."""
	try:
		from enigma import eServiceCenter
		from Components.Converter import HdsCommon
		ref = nav.originalPlayingServiceReference
		service = nav.getCurrentService()
		d = HdsCommon.frontend_status(service, ref, ("lock",)) or {}
		if d.get("lock") != 1 or HdsCommon.tuner_state(service, ref) == "TUNING":
			return
		info = eServiceCenter.getInstance().info(ref)
		noteaza(ref.toString(), info.getName(ref), getattr(nav, "hdsGeneratieZap", None) if zap_nou(nav, ref) else None)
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


def _ref_linie(line):
	"""The service reference of a '#SERVICE ' bouquet line (bytes)."""
	return line[9:].strip().decode("ascii", errors="replace")


def _linii_intrare(lines, i):
	"""Indexes of the entry starting at line i: the #SERVICE line and the #DESCRIPTION right after it."""
	rez = [i]
	if i + 1 < len(lines) and lines[i + 1].startswith(b"#DESCRIPTION"):
		rez.append(i + 1)
	return rez


def _descriere(lines, i):
	if i + 1 < len(lines) and lines[i + 1].startswith(b"#DESCRIPTION"):
		return nume(lines[i + 1][12:].strip().decode("utf-8", errors="replace"))
	return u""


def _buchete(dosar):
	try:
		intrari = sorted(os.scandir(dosar), key=lambda e: e.name)
	except OSError:
		return
	for entry in intrari:
		if entry.name.startswith("userbouquet.") and entry.name.endswith((".tv", ".radio")) and entry.is_file(follow_symlinks=False):
			yield entry


def _semn(mort):
	"""Lower case bytes ':sid:tsid:onid:ns:' of a reference, to skip quickly the bouquet files without it."""
	sid, ns, tsid, onid = mort
	return (":%x:%x:%x:%x:" % (sid, tsid, onid, ns)).encode("ascii")


def _gemeni_in_fisier(lines, mort, text, nume_de):
	"""(indexes of the dead entry lines, first live twin reference) for one bouquet file. A twin is another plain DVB
	entry of the same satellite whose shown name (#DESCRIPTION or the name from the service list) is the name of the
	dead entry and which is not itself noted missing from the PAT. The name is compared first (cheap for entries with
	#DESCRIPTION) and the reference is parsed only for entries with the same name."""
	moarte = [i for i, line in enumerate(lines) if line.startswith(b"#SERVICE 1:0:") and identitate(_ref_linie(line)) == mort]
	if not moarte:
		return [], None
	nume_mort = set(n for n in [nume(text)] + [_descriere(lines, i) for i in moarte] if n)
	with _lock:
		lipsa = set(_lipsa)
	geaman = None
	for i, line in enumerate(lines):
		if not line.startswith(b"#SERVICE 1:0:") or i in moarte:
			continue
		ref = _ref_linie(line)
		# the shown name first (#DESCRIPTION); the service list is asked only for entries without one
		if (_descriere(lines, i) or nume(nume_de(ref) if nume_de else u"")) not in nume_mort:
			continue
		cheie = identitate(ref)
		if cheie is None or cheie == mort or cheie in lipsa or cheie[1] >> 16 != mort[1] >> 16:
			continue
		geaman = ref
		break
	if geaman is None:
		return [], None
	drop = []
	for i in moarte:
		drop.extend(_linii_intrare(lines, i))
	return drop, geaman


def geaman(ref, text, nume_de, dosar="/etc/enigma2"):
	"""A live entry with the same name as `ref` (missing from the PAT) in one of the user's bouquets, or None."""
	mort = identitate(ref)
	if mort is None:
		return None
	semn = _semn(mort)
	for entry in _buchete(dosar):
		try:
			with open(entry.path, "rb") as f:
				data = f.read()
		except OSError:
			continue
		if semn not in data.lower():
			continue
		_drop, gasit = _gemeni_in_fisier(data.splitlines(keepends=True), mort, text, nume_de)
		if gasit:
			return gasit
	return None


def repetat(ref):
	"""True when `ref` was seen missing from the PAT, with the tuner locked, on at least MIN_ZAPURI different zaps."""
	cheie = identitate(ref)
	with _lock:
		return cheie is not None and len(_zapuri.get(cheie, ())) >= MIN_ZAPURI


def propunere(ref, text, nume_de, dosar="/etc/enigma2"):
	"""The live twin to offer when the black screen message proposes removing the dead entry `ref`, or None: only for
	a reference missing from the PAT on MIN_ZAPURI zaps, not declined before, with a twin in the same bouquet.
	The bouquets are read once per reference (the answer is cached until a removal)."""
	cheie = identitate(ref)
	if cheie is None or not repetat(ref):
		return None
	with _lock:
		if cheie in _refuzate:
			return None
		if cheie in _gemeni:
			return _gemeni[cheie]
	gasit = geaman(ref, text, nume_de, dosar)
	with _lock:
		_gemeni[cheie] = gasit
	return gasit


def refuza(ref):
	"""The user hid the proposal (EXIT): it is not offered again for this reference until the next start."""
	cheie = identitate(ref)
	if cheie is not None:
		with _lock:
			_refuzate.add(cheie)


def _scrie_atomic(path, mode, before, data):
	"""Writes `data` over `path` only if the file still holds `before` (another editor did not change it meanwhile)."""
	dosar = os.path.dirname(path)
	fd, tmp = tempfile.mkstemp(prefix=".hds-mutare-", dir=dosar)
	try:
		with os.fdopen(fd, "wb") as f:
			f.write(data)
		os.chmod(tmp, mode)
		with open(path, "rb") as f:
			if f.read() != before:
				return False
		os.replace(tmp, path)
		return True
	finally:
		if os.path.exists(tmp):
			os.unlink(tmp)


def scoate(ref, text, nume_de, dosar="/etc/enigma2"):
	"""Removes the dead entry `ref` from the user's bouquets that already hold a live twin with the same name and, in
	the bouquets without one (Favourites made from the old entry), puts the twin in its place, keeping #DESCRIPTION,
	so every bouquet ends with the live channel once. The service list (lamedb) is not touched, so a later scan can
	bring the channel back. -> (entries changed, twin reference)."""
	mort = identitate(ref)
	gasit_peste_tot = geaman(ref, text, nume_de, dosar) if mort is not None else None
	if gasit_peste_tot is None:
		return 0, None
	count = 0
	for entry in _buchete(dosar):
		try:
			with open(entry.path, "rb") as f:
				before = f.read()
		except OSError:
			continue
		if _semn(mort) not in before.lower():
			continue
		lines = before.splitlines(keepends=True)
		moarte = [i for i, line in enumerate(lines) if line.startswith(b"#SERVICE 1:0:") and identitate(_ref_linie(line)) == mort]
		if not moarte:
			continue
		drop, gasit = _gemeni_in_fisier(lines, mort, text, nume_de)
		if not drop and any(line.startswith(b"#SERVICE 1:0:") and identitate(_ref_linie(line)) == identitate(gasit_peste_tot) for line in lines):
			# the twin is already here under another #DESCRIPTION: drop the dead entry, no second copy
			for i in moarte:
				drop.extend(_linii_intrare(lines, i))
		if drop:
			drop = set(drop)
			data = b"".join(line for i, line in enumerate(lines) if i not in drop)
		else:
			for i in moarte:
				line = lines[i]
				ending = b"\r\n" if line.endswith(b"\r\n") else b"\n" if line.endswith(b"\n") else b""
				lines[i] = b"#SERVICE " + gasit_peste_tot.encode("ascii") + ending
			data = b"".join(lines)
		if _scrie_atomic(entry.path, entry.stat(follow_symlinks=False).st_mode, before, data):
			count += len(moarte)
	with _lock:
		_gemeni.pop(mort, None)
		_zapuri.pop(mort, None)
	return count, gasit_peste_tot if count else None


def nume_din_lista(ref):
	"""The service list name of a reference string (enigma2 only)."""
	try:
		from enigma import eServiceCenter, eServiceReference
		r = eServiceReference(ref)
		info = eServiceCenter.getInstance().info(r)
		return info.getName(r) if info is not None else u""
	except Exception:
		return u""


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
		# FAH1612Q (AS1030): when the new reference is already in this bouquet, the old line is dropped (with its
		# #DESCRIPTION) instead of being rewritten into a second copy of the same channel
		present = set(identitate(_ref_linie(line)) for line in lines if line.startswith(b"#SERVICE "))
		changed = 0
		drop = set()
		for i, line in enumerate(lines):
			if line.startswith(b"#SERVICE "):
				new = mapping.get(identitate(_ref_linie(line)))
				if new and identitate(new) in present:
					drop.update(_linii_intrare(lines, i))
					changed += 1
				elif new:
					ending = b"\r\n" if line.endswith(b"\r\n") else b"\n" if line.endswith(b"\n") else b""
					lines[i] = b"#SERVICE " + new.encode("ascii") + ending
					changed += 1
		if not changed:
			continue
		lines = [line for i, line in enumerate(lines) if i not in drop]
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


def _actualizeaza(corp, generatie, servicii, dosar="/etc/enigma2"):
	count = repara(corp, generatie, dosar)
	if servicii:
		from Components import HdsBuchetSatelit
		count += HdsBuchetSatelit.completeaza(servicii, dosar, _lock, lambda: generatie == _generatie)
	return count


def dupaScanare(corp, generatie, servicii=()):
	from twisted.internet import threads
	def gata(count):
		if count:
			from enigma import eDVBDB
			eDVBDB.getInstance().reloadBouquets()
			print("[HdsCanaleMutate] referinte actualizate: %d" % count)
	def eroare(failure):
		print("[HdsCanaleMutate] actualizarea buchetelor: %s" % failure.getErrorMessage())
	threads.deferToThread(_actualizeaza, corp, generatie, servicii).addCallbacks(gata, eroare)
