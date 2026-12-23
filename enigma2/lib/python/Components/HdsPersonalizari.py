# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Retain local assistance edits across online image upgrades.

On releases without the update hook, run this file with --pregateste before
the first upgrade. The new image consumes the pending record before imports.
"""
import os
from pathlib import Path
import tempfile
from threading import RLock

_lock = RLock()

_PY = "usr/lib/enigma2/python/"
_SKIN = "usr/share/enigma2/HDSatelit/"
_STILURI = {_SKIN + "skin.xml": "clasic", _SKIN + "skin_pro.xml": "pro", _SKIN + "skin_simplu.xml": "simplu"}
# The image owns these modules. Never collect edits to third-party plugins.
_ADAUGATE = tuple(_PY + "Screens/" + name for name in (
	"HdsBaraPostere.py", "HdsGhidPostere.py", "HdsDetaliiPostere.py"))
_FISIERE = tuple(_STILURI) + _ADAUGATE + tuple(_PY + name for name in (
	"Components/HdsPostere.py", "Components/Converter/HdsSignal.py",
	"Screens/HdsPoster.py", "Screens/HdsVremea.py", "Screens/InfoBar.py",
	"Screens/InfoBarGenerics.py", "Screens/ChannelSelection.py"))
_DOSAR = "home/root/hds-asistenta-copii"
_STARE = _DOSAR + "/personalizari.json.gz"
SEMN = _DOSAR + "/personalizari.in-curs"
AVIZ = _DOSAR + "/personalizari.aviz"


def _scrie(path, data, mode=0o600):
	path.parent.mkdir(parents=True, exist_ok=True)
	fd, tmp = tempfile.mkstemp(dir=path.parent)
	try:
		with os.fdopen(fd, "wb") as handle:
			handle.write(data)
			handle.flush()
			os.fsync(handle.fileno())
		os.chmod(tmp, mode)
		os.replace(tmp, path)
	finally:
		Path(tmp).unlink(missing_ok=True)


def _citeste(root):
	path = root / _STARE
	if not path.exists():
		return {}
	import gzip
	import json
	return json.loads(gzip.decompress(path.read_bytes()))


def _salveaza(root, state):
	import gzip
	import json
	_scrie(root / _STARE, gzip.compress(json.dumps(state, ensure_ascii=False).encode(), compresslevel=3))


def _diferente(base, changed):
	from difflib import SequenceMatcher
	return [(i, j, changed[k:l]) for op, i, j, k, l in SequenceMatcher(None, base, changed).get_opcodes()
		if op != "equal"]


def _imbina(base, local, incoming):
	"""Merge disjoint line edits against the same original, never guess at overlaps."""
	if incoming == base or incoming == local:
		return local
	if not base or not incoming:
		raise ValueError("missing or replaced file")
	lines = base.splitlines(True)
	upstream = _diferente(lines, incoming.splitlines(True))
	changes = list(upstream)
	for edit in _diferente(lines, local.splitlines(True)):
		if edit in upstream:
			continue
		i, j, _ = edit
		for a, b, _ in upstream:
			if max(i, a) < min(j, b) or (i == j and a <= i <= b) or (a == b and i <= a <= j):
				raise ValueError("overlapping edits")
		changes.append(edit)
	for i, j, block in sorted(changes, reverse=True):
		lines[i:j] = block
	return "".join(lines)


def _ecrane(data):
	import xml.etree.ElementTree as ET
	root = ET.fromstring(data)
	if root.tag != "skin":
		raise ValueError("invalid skin")
	screens = {}
	for el in root.findall("screen"):
		el.tail = None
		ET.indent(el)
		key = (el.attrib["name"], el.get("id"))
		screens[key] = ET.tostring(el, encoding="unicode")
	return screens


def _tema(root, name, base, local, incoming, previous=None):
	import xml.etree.ElementTree as ET
	path = root / ("etc/enigma2/skin_user_HDSatelit_%s.xml" % _STILURI[name])
	if path.exists() and ET.parse(path).getroot().get("hds_assistance") != "1":
		raise ValueError("existing user overlay")
	overlay = ET.Element("skin", hds_assistance="1")
	old = _ecrane(base)
	edited = _ecrane(local)
	new = _ecrane(incoming) if incoming != local else old
	# After opkg the package XML is pristine. A later edit to another screen
	# must not erase the earlier edits that live only in the overlay.
	if previous is not None and path.is_file():
		for key, text in _ecrane(path.read_bytes()).items():
			if edited.get(key) == old.get(key):
				edited[key] = text
			elif key in old and key in edited:
				edited[key] = _imbina(old[key], edited[key], text)
	failures = []
	for key in old.keys() - edited.keys():
		failures.append(key[0])
	for key, text in edited.items():
		if text == old.get(key):
			continue
		try:
			merged = _imbina(old.get(key), text, new.get(key))
			if merged != new.get(key):
				overlay.append(ET.fromstring(merged))
		except (ValueError, ET.ParseError):
			failures.append(key[0])
	if len(overlay):
		_scrie(path, ET.tostring(overlay, encoding="utf-8", xml_declaration=True), 0o644)
	else:
		path.unlink(missing_ok=True)
	if previous is not None:
		doc = ET.fromstring(local)
		for screen in list(doc.findall("screen")):
			key = (screen.get("name"), screen.get("id"))
			doc.remove(screen)
			doc.append(ET.fromstring(edited.pop(key)))
		for text in edited.values():
			doc.append(ET.fromstring(text))
		return ET.tostring(doc, encoding="unicode")
	return failures


def _cache(path):
	for cache in (path.parent / "__pycache__").glob(path.stem + ".*.pyc"):
		cache.unlink()
	path.with_suffix(".pyc").unlink(missing_ok=True)


def _stamp(path):
	try:
		st = path.stat()
		return st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns
	except FileNotFoundError:
		return None


def inainte(radacina, cale=None):
	"""Snapshot only the affected image files, including previously absent local modules."""
	root = Path(radacina)
	if cale is not None and cale.lstrip("/") not in _FISIERE:
		return None
	files = {}
	for name in _FISIERE:
		if cale is not None and cale != "/" + name:
			continue
		path = root / name
		if not path.is_symlink():
			stamp = _stamp(path)
			files[name] = (stamp, path.read_bytes() if stamp else None)
	return _stamp(root / "var/lib/opkg/status"), files


def dupa(radacina, snapshot):
	with _lock:
		_inregistreaza(Path(radacina), *snapshot)


def _inregistreaza(root, status, files):
	# A package installation via the support console is not a local edit.
	if status != _stamp(root / "var/lib/opkg/status") or (root / SEMN).exists():
		return
	state = None
	for name, (stamp, before) in files.items():
		path = root / name
		if _stamp(path) == stamp or not path.is_file() or path.is_symlink():
			continue
		data = path.read_bytes()
		if data == before:
			continue
		if state is None:
			state = _citeste(root)
		original = before.decode().replace("\r\n", "\n") if before is not None else None
		local = data.decode().replace("\r\n", "\n")
		base, prior = state.get(name) or (original, original)
		if original != prior:
			base = original
		if name in _STILURI:
			try:
				previous = prior if original != prior else None
				edited = _tema(root, name, base, local, local, previous)
				if previous is not None:
					local = edited
			except Exception as error:
				print("[HdsPersonalizari]", name, type(error).__name__)
		else:
			_cache(path)
		if base == local:
			state[name] = None
		else:
			state[name] = [base, local]
	if state is not None:
		_salveaza(root, state)


def _copie(folder, sessions, name):
	"""Recognize broker, per-session and older per-feature backups."""
	path = folder / name
	if path.is_file():
		return path
	for session in sessions:
		for relative in (name.removeprefix(_PY), Path(name).name + ".orig", Path(name).name):
			path = session / relative
			if path.is_file():
				return path
	return None


def _tineEvidenta(root):
	"""Is this module part of the installed image? Then every edit since that installation is in the state (inainte, dupa), and
	a backup that the state does not know is older: the file of a former version (RCA2212A A6: the assistance keeps its backups
	of 0.8.0 for ever, and all that 0.8.2 brought was taken for an edit of the user and merged over the next version). The
	list of opkg says it; the times of the files do not, a receiver without a clock starts in the past."""
	try:
		text = (root / "var/lib/opkg/info/enigma2-hdsatelit.list").read_text(encoding="utf-8", errors="replace")
	except OSError:
		return False
	return "/" + _PY + "Components/HdsPersonalizari.py" in text


def pregateste(radacina="/"):
	with _lock:
		_pregateste(Path(radacina))


def _pregateste(root):
	folder = root / _DOSAR
	state = _citeste(root)
	if not state.get("migrated") and not _tineEvidenta(root):
		sessions = [(int(p.name[2:]), p) for p in folder.glob("AS*") if p.name[2:].isdigit()]
		for p in folder.parent.glob("hds-as[0-9]*-*"):
			number = p.name.split("-")[1][2:]
			if number.isdigit():
				sessions.append((int(number), p))
		if not sessions and not folder.is_dir():
			return
		dirs = [p for _, p in sorted(sessions)]
		for name in _FISIERE:
			path = root / name
			if name in state or not path.is_file() or path.is_symlink():
				continue
			backup = _copie(folder, dirs, name)
			if name in _ADAUGATE and sessions:
				state[name] = [None, path.read_text(encoding="utf-8")]
			elif backup:
				base, local = backup.read_text(encoding="utf-8"), path.read_text(encoding="utf-8")
				if base != local:
					state[name] = [base, local]
		if not state:
			return
		state["migrated"] = True
		_salveaza(root, state)
	if any(state.get(name) for name in _FISIERE):
		_scrie(root / SEMN, b"1")


def aplica(radacina="/"):
	with _lock:
		_aplica(Path(radacina))


def _aplica(root):
	if not (root / SEMN).exists():
		return
	state = _citeste(root)
	failures = []
	for name in _FISIERE:
		if not state.get(name):
			continue
		base, local = state[name]
		path = root / name
		try:
			if path.is_symlink():
				raise ValueError("replaced by symlink")
			incoming = path.read_text(encoding="utf-8") if path.is_file() else None
			if name in _STILURI:
				failures.extend(path.name + " (" + key + ")" for key in _tema(root, name, base, local, incoming))
				continue
			result = _imbina(base, local, incoming)
			compile(result, str(path), "exec")
			if result != incoming:
				mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
				_cache(path)
				_scrie(path, result.encode(), mode)
				state[name] = [incoming, result]
			elif incoming != local:
				del state[name]
		except Exception as error:
			print("[HdsPersonalizari]", name, type(error).__name__)
			failures.append(path.name)
	_salveaza(root, state)
	(root / (AVIZ + ".vazut")).unlink(missing_ok=True)
	if failures:
		_scrie(root / AVIZ, ", ".join(failures).encode())
	else:
		(root / AVIZ).unlink(missing_ok=True)
	(root / SEMN).unlink()


if __name__ == "__main__":
	import sys
	if sys.argv[1:] == ["--pregateste"]:
		pregateste()
	else:
		raise SystemExit("usage: HdsPersonalizari.py --pregateste")
