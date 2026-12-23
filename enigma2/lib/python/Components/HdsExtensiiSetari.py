# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Keep generated extension data across opkg remove/install, outside the package tree."""
import os
import re
import shutil
import stat
import tempfile


def _aliases(package):
	match = re.fullmatch(r'enigma2-plugin-(?:extensions|systemplugins)-([a-z0-9][a-z0-9+._-]*)', package)
	if not match:
		return ()
	name = match[1]
	return (name, 'hybridiptv') if name == 'myhybridiptv' else (name,)


def _belongs(name, aliases, directory):
	name = name.lower()
	if directory:
		return name in aliases
	stem, _, suffix = name.rpartition('.')
	if suffix in ('json', 'conf', 'cfg', 'db', 'ini', 'txt'):
		return stem in aliases
	if suffix in ('tv', 'radio') and stem.startswith('userbouquet.'):
		label = stem[len('userbouquet.'):]
		return any(label == key or label.startswith((key + '_', key + '-', key + '.')) for key in aliases)
	return False


def _entries(folder, aliases):
	if not aliases:
		return
	try:
		with os.scandir(folder) as entries:
			for entry in entries:
				if _belongs(entry.name, aliases, entry.is_dir(follow_symlinks=False) or entry.is_symlink()):
					yield entry.name
	except FileNotFoundError:
		return


def affected(root, package):
	# The confirmation screen only needs names, never the contents of user files.
	try:
		return any(_entries(os.path.join(root, 'etc', 'enigma2'), _aliases(package)))
	except OSError:
		return True  # Recheck on the worker before allowing removal.


def _check(path, directory=False):
	info = os.lstat(path)
	if not (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode):
		raise ValueError('unexpected settings file type')


def _files(folder, name):
	# Links (a folder moved to a disk), sockets and pipes stay where they are; opkg does not own them.
	path = os.path.join(folder, name)
	mode = os.lstat(path).st_mode
	if stat.S_ISDIR(mode):
		for child in os.listdir(path):
			yield from _files(folder, name + '/' + child)
	elif stat.S_ISREG(mode):
		yield name


def _settings(path):
	try:
		_check(path)
	except FileNotFoundError:
		return b''
	with open(path, 'rb') as stream:
		return stream.read()


def _lines(data, aliases):
	for line in data.splitlines():
		key, sep, value = line.partition(b'=')
		parts = key.split(b'.')
		if sep and len(parts) >= 4 and parts[:2] == [b'config', b'plugins'] and parts[2].lower() in aliases:
			yield key, value


def _atomic(path, write):
	parent = os.path.dirname(path)
	fd, tmp = tempfile.mkstemp(dir=parent)
	try:
		with os.fdopen(fd, 'w+b') as out:
			write(out)
			out.flush()
			os.fsync(out.fileno())
		os.replace(tmp, path)
	finally:
		if os.path.exists(tmp):
			os.unlink(tmp)


class Snapshot:
	def __init__(self, root, package):
		self.folder = os.path.join(root, 'etc', 'enigma2')
		self.settings = os.path.join(self.folder, 'settings')
		self.aliases = _aliases(package)
		self.keys = tuple(key.encode() for key in self.aliases)
		self.store = os.path.join(root, 'etc', 'hds-extensii-setari')
		self.path = os.path.join(self.store, package + '.zip')
		self.restored = False

	def save(self):
		if not self.aliases:
			return
		names = list(_entries(self.folder, self.aliases))
		values = dict(_lines(_settings(self.settings), self.keys))
		if not names and not values:
			return
		import zipfile
		os.makedirs(self.store, mode=0o700, exist_ok=True)
		_check(self.store, True)

		def write(out):
			# Some receivers write files before their clock has been set.
			with zipfile.ZipFile(out, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=1, strict_timestamps=False) as archive:
				for name in names:
					for rel in _files(self.folder, name):
						path = os.path.join(self.folder, rel)
						before = os.lstat(path)
						archive.write(path, rel)
						after = os.lstat(path)
						if (before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_ino, after.st_size, after.st_mtime_ns):
							raise ValueError('extension settings changed during backup')
				if values:
					archive.writestr('settings', b''.join(k + b'=' + v + b'\n' for k, v in values.items()))
			with zipfile.ZipFile(out) as archive:
				if archive.testzip() is not None:
					raise ValueError('incomplete extension backup')
		_atomic(self.path, write)

	def pending(self):
		if not self.aliases or not os.path.lexists(self.path):
			return False
		_check(self.store, True)
		_check(self.path)
		# Distinguish files the user already replaced from defaults written by postinst.
		self.existing = {rel for name in _entries(self.folder, self.aliases) for rel in _files(self.folder, name)}
		self.before = dict(_lines(_settings(self.settings), self.keys))
		return True

	def restore(self):
		import zipfile
		added = {}
		with zipfile.ZipFile(self.path) as archive:
			if archive.testzip() is not None:
				raise ValueError('damaged extension backup')
			for rel in archive.namelist():
				if rel == 'settings':
					data = _settings(self.settings)
					current = dict(_lines(data, self.keys))
					# Keep user changes, replace defaults generated during this install.
					added = {k: self.before.get(k, v) for k, v in _lines(archive.read(rel), self.keys)}
					if any(current.get(key) != value for key, value in added.items()):
						data = b''.join(line for line in data.splitlines(True) if line.partition(b'=')[0] not in added)
						if data and not data.endswith(b'\n'):
							data += b'\n'
						data += b''.join(k + b'=' + v + b'\n' for k, v in added.items())
						_atomic(self.settings, lambda out: out.write(data))
					continue
				parts = rel.split('/')
				if (not _belongs(parts[0], self.aliases, len(parts) > 1)
						or any(part in ('', '.', '..') for part in parts)):
					raise ValueError('invalid extension backup path')
				parent = self.folder
				for part in parts[:-1]:
					parent = os.path.join(parent, part)
					if not os.path.lexists(parent):
						os.mkdir(parent, 0o700)
					_check(parent, True)
				target = os.path.join(parent, parts[-1])
				if os.path.lexists(target):
					_check(target)
					if rel in self.existing:
						continue
				with archive.open(rel) as src:
					_atomic(target, lambda out: shutil.copyfileobj(src, out))
		self.restored = True
		return added


def remember(added):
	"""Prime the plugin's own saved values before the plugin list is reloaded."""
	from Components.config import config, ConfigElement
	ConfigElement._hdsGeneratieSalvate += 1
	for key, value in added.items():
		path = key.decode('utf-8', 'replace').split('.')[2:]
		node = config.plugins
		section = node.content.stored_values
		for part in path[:-1]:
			node = node.content.items.get(part) if node is not None and hasattr(node, 'content') else None
			section = node.content.stored_values if node is not None and hasattr(node, 'content') else section.setdefault(part, {})
			if not isinstance(section, dict):
				raise ValueError('incompatible plugin settings')
		text = value.decode('utf-8', 'replace')
		section.setdefault(path[-1], text)
		if node is not None and hasattr(node, 'content'):
			element = node.content.items.get(path[-1])
			if isinstance(element, ConfigElement) and element.saved_value is None:
				element.saved_value = text
				element.load()
