# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsResetareFabrica.py: return to factory settings (Menu > Settings > System & Devices > Reset to Factory
# Defaults), the same for the TV (entry code factory_reset from data/menu.xml, after Yes in
# Screens/FactoryReset.py) and for the web page /reset-factory (HdsWebControl/resetare_web.py).
#
# Steps, in the previous order, when they were written in menu.xml as shell commands:
#   1. channel database writes stop (Components.HdsCulegereCanale.Scrieri.opreste()); an error here does not stop
#      the reset;
#   2. /etc/enigma2 is deleted (was rm -R; what cannot be deleted remains, like with rm);
#   3. /usr/share/enigma2/defaults is copied to /etc/enigma2 (was cp -R: links remain links, files keep their
#      rights). If /etc/enigma2 did not disappear completely, cp -R would have put the copy in /etc/enigma2/defaults;
#      here its content is put over what remained, so the result is the same as a successful deletion;
#   4. immediate exit, os._exit(0), without saving settings from memory (clean exit would write /etc/enigma2/settings back);
#      enigma2.sh then starts the interface again (code 0 does not stop and does not restart the receiver).
# Without shell: os and shutil. File does not import anything from enigma2 on load (tests on PC provide their folders).

import os
import shutil

ETC = "/etc/enigma2"
IMPLICITE = "/usr/share/enigma2/defaults"


def _log(text):
	print("[HdsResetareFabrica] %s" % text)


def opresteScrierile():
	"""Step 1: channel database writes (HdsCulegereCanale) stop; an error is written to log and that's it."""
	try:
		from Components.HdsCulegereCanale import Scrieri
		Scrieri.opreste()
	except Exception as e:
		_log("baza canalelor: %s" % e)


def sterge(cale):
	"""Step 2, like rm -R: folder with everything in it; a link or file deletes itself; errors do not stop anything."""
	if os.path.islink(cale) or os.path.isfile(cale):
		try:
			os.remove(cale)
		except OSError as e:
			_log("stergerea %s: %s" % (cale, e))
		return
	shutil.rmtree(cale, ignore_errors=True)


def _legatura(sursa, tinta):
	if os.path.lexists(tinta) and not os.path.isdir(tinta):
		os.remove(tinta)
	os.symlink(os.readlink(sursa), tinta)


def copiaza(sursa, tinta):
	"""Step 3, like cp -R: folders, files (content and permissions) and links (as links). False when
	`sursa` is not a folder (then nothing is copied, like cp)."""
	if not os.path.isdir(sursa):
		_log("%s lipseste: nu se copiaza nimic" % sursa)
		return False
	for radacina, dosare, fisiere in os.walk(sursa):
		rel = os.path.relpath(radacina, sursa)
		dest = tinta if rel == os.curdir else os.path.join(tinta, rel)
		if not os.path.isdir(dest):
			try:
				os.makedirs(dest)
			except OSError as e:
				_log("dosarul %s: %s" % (dest, e))
				continue
		for nume in dosare + fisiere:
			s = os.path.join(radacina, nume)
			d = os.path.join(dest, nume)
			try:
				if os.path.islink(s):
					_legatura(s, d)
				elif os.path.isfile(s):
					shutil.copyfile(s, d)
					shutil.copymode(s, d)
			except (IOError, OSError) as e:
				_log("copia %s: %s" % (s, e))
	return True


def antenaCurenta():
	"""Only Nims branch, with current values including those equal to factory."""
	from Components.config import config, ConfigElement
	rez = {}
	def salvate(prefix, date):
		for nume, val in date.items():
			cheie = prefix + '.' + str(nume)
			if isinstance(val, dict):
				salvate(cheie, val)
			else:
				rez[cheie] = str(val[0] if isinstance(val, tuple) else val)
	def actuale(prefix, obj):
		if isinstance(obj, ConfigElement):
			if not obj.save_disabled:
				rez[prefix] = obj._hdsInText(obj.value)
		elif isinstance(obj, list):
			for i, copil in enumerate(obj):
				actuale(prefix + '.' + str(i), copil)
		elif isinstance(obj, dict):
			for nume, copil in obj.items():
				actuale(prefix + '.' + str(nume), copil)
		else:
			for nume, copil in obj.content.items.items():
				actuale(prefix + '.' + nume, copil)
	salvate('config.Nims', config.Nims.getSavedValue())
	actuale('config.Nims', config.Nims)
	return ''.join('%s=%s\n' % (k, rez[k]) for k in sorted(rez))


def reseteaza(etc=None, implicite=None, iesire=None, scrieri=None, pastreaza_antena=False, antena=None):
	"""All steps, in order. Default: ETC, DEFAULTS, os._exit (receives 0) and opresteScrierile (step 1)."""
	etc = etc or ETC
	pastrate = (antena or antenaCurenta)() if pastreaza_antena else None
	(scrieri or opresteScrierile)()
	sterge(etc)
	copiaza(implicite or IMPLICITE, etc)
	if pastrate is not None:
		os.makedirs(etc, exist_ok=True)
		cale = os.path.join(etc, 'settings')
		try:
			with open(cale, encoding='utf-8') as f:
				implicit = [r for r in f if not r.startswith('config.Nims.')]
		except FileNotFoundError:
			implicit = []
		with open(cale, 'w', encoding='utf-8') as f:
			f.write(''.join(implicit).rstrip('\n') + '\n' + pastrate)
		with open(os.path.join(etc, 'hds-antena-pastrata'), 'w', encoding='ascii') as f:
			f.write('1\n')
	(iesire or os._exit)(0)


def implicitele(implicite=None):
	"""True when the folder with factory values exists (otherwise, after reset, interface starts without settings)."""
	return os.path.isdir(implicite or IMPLICITE)
