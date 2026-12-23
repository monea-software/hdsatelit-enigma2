# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Explicit choices about optional image plugins; no forced package removal."""
import json
import os
import re
import shutil

OPTIONAL = {
	'enigma2-plugin-systemplugins-diseqctester': 'SystemPlugins/DiseqcTester',
	'enigma2-plugin-extensions-mediascanner': 'Extensions/MediaScanner',
	'enigma2-plugin-extensions-hdscutlisteditor': 'Extensions/HdsCutListEditor',
}
DIRECTORY = '/usr/lib/enigma2/python/Plugins/'
REGISTRY = '/etc/enigma2/hds-pluginuri-eliminate.json'
# AS540: the web browser removed by the user stays removed (NAV10 marker; the hds-navigator postinst deletes it)
NAVIGATOR = 'hds-navigator'
NAVIGATOR_REMOVED = '/etc/enigma2/hds-navigator-scos'
NAME = re.compile(r'^enigma2-plugin-(?:extensions|systemplugins|skins|picons|settings|drivers|display)-[a-z0-9][a-z0-9+.\-]{0,100}\Z')
PROTECTED = frozenset(('enigma2-plugin-extensions-pictureplayer', 'enigma2-plugin-systemplugins-hotplug', 'enigma2-plugin-systemplugins-videomode',
	'enigma2-plugin-systemplugins-skinselector', 'enigma2-plugin-extensions-hdswebcontrol',
	'enigma2-plugin-extensions-hdsatelit-comun'))


def path(rad, p):
	return os.path.join(rad or '/', p.lstrip('/'))


def extensionConfig(cfg=None):
	try:
		from Components.config import ConfigSubsection, ConfigText
		if cfg is None:
			from Components.config import config as cfg
		if not hasattr(cfg.plugins, 'hdsextensii'):
			cfg.plugins.hdsextensii = ConfigSubsection()
		c = cfg.plugins.hdsextensii
		for key in ('ordine', 'ascunse'):
			if not hasattr(c, key):
				setattr(c, key, ConfigText(default='', fixed_size=False))
		return c
	except (ImportError, AttributeError):
		return None


def hiddenPluginPaths():
	c = extensionConfig()
	return frozenset(x.strip() for x in c.ascunse.value.split('|') if x.strip()) if c is not None else frozenset()


def option(name, rad='/'):
	if rad in ('', '/', None):
		try:
			from Components.config import config
			return bool(getattr(config.usage, name).value)
		except (AttributeError, ImportError, KeyError):
			# AS540: ConfigSubsection.__getattr__ raises KeyError for a missing key (the update now reads it from "/").
			pass
	try:
		with open(path(rad, '/etc/enigma2/settings'), encoding='utf-8') as f:
			return ('config.usage.' + name + '=true') in f.read(1024 * 1024).splitlines()
	except (OSError, UnicodeError):
		return False


def removable(name):
	return bool(isinstance(name, str) and NAME.fullmatch(name) and name not in PROTECTED)


def removed(rad='/'):
	try:
		with open(path(rad, REGISTRY), encoding='utf-8') as f:
			d = json.loads(f.read(8192))
		return set(n for n in d if n in OPTIONAL) if isinstance(d, list) else set()
	except (OSError, ValueError):
		return set()


def _save(names, rad):
	p = path(rad, REGISTRY)
	os.makedirs(os.path.dirname(p), exist_ok=True)
	with open(p + '.new', 'w', encoding='utf-8') as f:
		json.dump(sorted(set(names) & set(OPTIONAL)), f)
		f.flush()
		os.fsync(f.fileno())
	os.replace(p + '.new', p)


def present(rad, rel):
	return any(os.path.isfile(path(rad, DIRECTORY + rel + '/plugin' + suffix)) for suffix in ('.py', '.pyc', '.pyo', '.so'))


def navigatorRemoved(rad='/'):
	"""AS540: the user removed hds-navigator (NAVIGATOR_REMOVED, written by the package postrm and by the extension
	manager); HdsLimbaRestaurare.navigatorAutomat reads the same file"""
	return os.path.isfile(path(rad, NAVIGATOR_REMOVED))


def rememberNavigatorRemoved(rad='/'):
	"""AS540: hds-navigator removed from the extension manager (TV or web). The postrm of 0.7.0-r50..r52 stopped at
	"install -d" (no install command on the receiver, set -e) before writing the marker, so NAV10 put the browser back
	at the next GUI start or zap. True when written now."""
	p = path(rad, NAVIGATOR_REMOVED)
	os.makedirs(os.path.dirname(p), exist_ok=True)
	try:
		with open(p, 'x'):
			pass
	except FileExistsError:
		if not os.path.isfile(p):
			raise
		return False
	return True


def recommendationOptions(rad='/'):
	# AS540: the browser the user removed is not brought back as a recommendation of an updated package (hdsatelit-base
	# recommends hds-navigator); an explicit choice, so without the hds_pluginuri_pastreaza option
	names = {NAVIGATOR} if navigatorRemoved(rad) else set()
	if option('hds_pluginuri_pastreaza', rad):
		names |= removed(rad) | {n for n, rel in OPTIONAL.items() if not present(rad, rel)}
	return ['--add-ignore-recommends=' + n for n in sorted(names)]


def remember(rad='/'):
	if option('hds_pluginuri_pastreaza', rad):
		names = removed(rad)
		names.update(n for n, rel in OPTIONAL.items() if not present(rad, rel))
		_save(names, rad)


def clear(names, rad='/'):
	old = removed(rad)
	new = old - set(names)
	if new != old:
		_save(new, rad)


def ignoredPaths(rad='/'):
	return tuple(DIRECTORY + OPTIONAL[n] + '/' for n in removed(rad)) if option('hds_pluginuri_pastreaza', rad) else ()


def ignored(file, rad='/'):
	return file.startswith(ignoredPaths(rad))


def apply(rad='/'):
	if not option('hds_pluginuri_pastreaza', rad):
		return []
	base = os.path.realpath(rad or '/')
	done = []
	for name in sorted(removed(rad)):
		p = path(rad, DIRECTORY + OPTIONAL[name])
		if os.path.commonpath((base, os.path.realpath(p))) != base:
			raise ValueError('optional plugin path escapes the image')
		if os.path.islink(p):
			os.unlink(p)
		elif os.path.isdir(p):
			shutil.rmtree(p)
		done.append(name)
	return done


def snapshot(rad, installed):
	if not option('hds_pluginuri_exacte', rad):
		return None
	names = set(n for n in installed if removable(n))
	# Old images kept these directories in the main package rather than separate packages.
	for name, rel in OPTIONAL.items():
		if present(rad, rel):
			names.add(name)
		else:
			names.discard(name)
	if len(names) > 200:
		raise ValueError('too many plugins for an exact snapshot')
	return sorted(names)


def extras(wanted, installed):
	return sorted(n for n in set(installed) - set(wanted) if removable(n))
