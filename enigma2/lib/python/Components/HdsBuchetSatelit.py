# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Append saved single-transponder results to the user's satellite bouquets."""
import os
import tempfile

from Components import HdsBucheteOrfane as B, HdsEditorCanaleDate as D


def _read(path):
	if os.path.islink(path):
		raise OSError("Symlink in bouquet list")
	with open(path, "rb") as f:
		return f.read()


def _replace(path, before, after):
	# Keep unrelated bytes and permissions. Never replace a concurrent edit.
	fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".hds-sat-")
	try:
		with os.fdopen(fd, "wb") as f:
			f.write(after)
		os.chmod(tmp, os.stat(path, follow_symlinks=False).st_mode)
		if _read(path) != before:
			return False
		os.replace(tmp, path)
		return True
	finally:
		if os.path.exists(tmp):
			os.unlink(tmp)


def _members(data):
	for line in data.splitlines():
		if line.startswith((b"#SERVICE ", b"#SERVICE: ")):
			ref = D.Referinta(line.split(b" ", 1)[1].decode("utf-8", "replace"))
			if ref.fel() == "canal":
				yield tuple(ref.date[1:5])


def _find(directory, ext, orbital, slots, peer=None):
	# Ties keep the first bouquet in the user's list. Only linked files qualify.
	root = _read(os.path.join(directory, "bouquets." + ext))
	names = B.trimiteri(root.decode("utf-8", "replace"))
	best, score = None, 0
	for name in dict.fromkeys(names):
		if not name.endswith("." + ext) or not B._nume_sigur(name) or B.e_propriu(name, slots):
			continue
		try:
			data = _read(os.path.join(directory, name))
		except OSError:
			continue
		keys = {key for key in _members(data) if key[3] >> 16 == orbital}
		if len(keys) > score or (best is None and name == peer and not any(_members(data))):
			best, score = (name, data, keys), len(keys)
	return best, root


def _append(data, refs):
	return data.rstrip(b"\r\n") + b"\r\n" + b"".join(b"#SERVICE " + ref + b"\r\n" for ref in refs)


def _new_radio(directory, tv, root, refs):
	title = next((line for line in tv[1].splitlines() if line.startswith(b"#NAME ")), None)
	if not title:
		return False
	name = tv[0][:-3] + ".radio"
	if not B._nume_sigur(name) or os.path.lexists(os.path.join(directory, name)):
		name = D.id_buchet_nou(title[6:].decode("utf-8", "replace"), True, set(os.listdir(directory)))
	path = os.path.join(directory, name)
	link = ("#SERVICE " + D.ref_buchet(name) + "\r\n").encode()
	rows = root.splitlines(keepends=True)
	index = next((i for i, row in enumerate(rows) if row.startswith(b"#SERVICE ")
		and b'FROM BOUQUET "userbouquet.LastScanned.radio"' in row), len(rows))
	prefix = b"".join(rows[:index])
	if prefix and not prefix.endswith(b"\n"):
		prefix += b"\r\n"
	data = _append(title, refs)
	linked = False
	f = open(path, "xb")
	try:
		with f:
			f.write(data)
		linked = _replace(os.path.join(directory, "bouquets.radio"), root, prefix + link + b"".join(rows[index:]))
	finally:
		if not linked:
			os.unlink(path)
	return linked


def completeaza(services, directory, lock, current):
	# Group by orbital position, but keep the full namespace for service identity.
	groups = {}
	for sid, ns, tsid, onid, kind in services:
		orbital = ns >> 16
		if 0 <= orbital < 3600:
			tv, radio = groups.setdefault(orbital, ({}, {}))
			bucket = radio if kind in (2, 10) else tv
			bucket[sid, tsid, onid, ns] = D.ref_serviciu(sid, ns, tsid, onid, kind).encode("ascii")
	count = 0
	slots = B._locuri_extensii(directory)
	for orbital, (channels, stations) in groups.items():
		tv = None
		for ext, found in (("tv", channels), ("radio", stations)):
			if ext == "radio" and not found:
				continue
			try:
				target, root = _find(directory, ext, orbital, slots, tv[0][:-3] + ".radio" if tv else None)
				if ext == "tv":
					tv = target
				if not target and not tv:
					continue
				refs = [ref for key, ref in found.items() if not target or key not in target[2]]
				if not refs:
					continue
				with lock:
					if not current():
						return count
					if target:
						name, data, _ = target
						ok = _replace(os.path.join(directory, name), data, _append(data, refs))
					else:
						ok = _new_radio(directory, tv, root, refs)
					if ok:
						count += len(refs)
					else:
						print("[HdsBuchetSatelit] %s: bouquet changed or missing title" % ext)
			except OSError as error:
				print("[HdsBuchetSatelit] %s: %s" % (ext, error))
	return count
