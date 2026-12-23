# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDreamboxIon.py: setting "Screen memory and acceleration (Dreambox)" (ION1, forum 529).
#
# Only on Dreambox DM7080, DM820, DM900, DM920 and DM520 (configure.ac: HAVE_DREAMBOX_ION). The C++ part
# (lib/gdi/fb.cpp) decides at interface startup, after file /etc/enigma2/hds-dreambox-ion:
#   - always, with or without file (FBD5): if the boot screen memory is smaller than two 1920x1080 pages,
#     C++ requests it from the driver before the single mapping (the first interface boot after receiver
#     boot does not stop anymore);
#   - without file (factory default): nothing else;
#   - with file: takes the 2D engine memory from /dev/ion and cleanly stops the interface if the driver moves the screen
#     memory; any failure leaves the behavior as without file;
#   - sign /etc/enigma2/hds-dreambox-ion.pornire is written at boot and deleted from here after 2
#     minutes of live interface (or by C++ at clean exit); found at next boot = boot with the option
#     did not live, and C++ deletes the setting file itself (no reboot loop on a receiver no one is
#     watching);
#   - startup status in /tmp/hds-dreambox-ion.stare: "on"/"off", a code and details (log and support). The row is
# shown only where C++ wrote the status (SystemInfo["HdsDreamboxIon"]), so only on these Dreamboxs. Web pair: the
# row is in the "usage" screen from setup.xml, so it appears by itself at /settings?id=usage (setari_web.py).
# The change is visible at the next interface startup.
#
# The file does not import anything from enigma2 on load: PC tests use it directly.

import os

FISIER_PORNIT = '/etc/enigma2/hds-dreambox-ion'
FISIER_SEMN = '/etc/enigma2/hds-dreambox-ion.pornire'
FISIER_STARE = '/tmp/hds-dreambox-ion.stare'
FEREASTRA_MS = 2 * 60 * 1000


def pornita_in_setari():
	"""True if the new path is allowed to boot at the next interface boot. Default: False."""
	return os.path.exists(FISIER_PORNIT)


def seteaza(pornita):
	"""Sets (started=True) or removes the setting file. Booting first removes the old flag (human choice starts
	over), then writes the file atomically: in a side file, flushed to disk, moved over the name; a failed write never
	leaves the setting file (for C++ its mere existence means Yes). Returns True only if exactly the requested
	choice remained on disk."""
	nou = FISIER_PORNIT + '.nou'
	try:
		if pornita:
			if os.path.exists(FISIER_SEMN):
				os.remove(FISIER_SEMN)
			if not os.path.exists(FISIER_PORNIT):
				with open(nou, 'w') as f:
					f.write('1\n')
					f.flush()
					os.fsync(f.fileno())
				os.rename(nou, FISIER_PORNIT)
		elif os.path.exists(FISIER_PORNIT):
			os.remove(FISIER_PORNIT)
	except Exception as eroare:
		print('[HdsDreamboxIon] nu pot schimba %s: %s' % (FISIER_PORNIT, eroare))
	try:
		if os.path.exists(nou):
			os.remove(nou)
	except Exception as eroare:
		print('[HdsDreamboxIon] nu pot sterge %s: %s' % (nou, eroare))
	return pornita_in_setari() == bool(pornita)


def stare(cale=None):
	"""What the interface decided at boot: {'status': 'started'|'stopped'|None, 'code', 'details'}."""
	try:
		with open(cale or FISIER_STARE) as f:
			randuri = f.read(1000).split('\n')
	except Exception:
		return {'stare': None, 'cod': '', 'detalii': ''}
	cuvant = randuri[0].strip() if randuri else ''
	cod = randuri[1].strip() if len(randuri) > 1 else ''
	detalii = randuri[2].strip() if len(randuri) > 2 else ''
	if cuvant not in ('pornit', 'oprit'):
		return {'stare': None, 'cod': cod, 'detalii': detalii}
	return {'stare': cuvant, 'cod': cod, 'detalii': detalii}


def disponibila(cale=None):
	"""True only where C++ (built with HAVE_DREAMBOX_ION) wrote the status at boot."""
	return stare(cale)['stare'] is not None


def inchideFereastra():
	"""Interface lived for 2 minutes with the option started: flag is deleted, boot worked."""
	try:
		if os.path.exists(FISIER_SEMN):
			os.remove(FISIER_SEMN)
		return True
	except Exception as eroare:
		print('[HdsDreamboxIon] nu pot sterge %s: %s' % (FISIER_SEMN, eroare))
		return False


_fereastra = []
TEXT_NESALVAT = 'Nu s-a putut salva setarea. Verifică spațiul liber și încearcă din nou.'


def _din_web():
	"""True when the save comes from the web settings page (setari_web.seteaza): there an OSError from save() is caught,
	the setting is put back and the page says it was not saved. On TV (ConfigListScreen.saveAll) an OSError would stop
	the interface, so a message is shown there."""
	import sys
	f = sys._getframe(1)
	while f is not None:
		if f.f_code.co_filename.replace('\\', '/').endswith('/setari_web.py'):
			return True
		f = f.f_back
	return False


def _esec():
	"""Disk save failed: in web OSError (response says it was not saved), otherwise a message on TV."""
	if _din_web():
		raise OSError(TEXT_NESALVAT)
	try:
		from Tools.Notifications import AddPopup
		from Screens.MessageBox import MessageBox
		AddPopup(_(TEXT_NESALVAT), MessageBox.TYPE_ERROR, 10, 'HdsDreamboxIon')  # noqa: F821
	except Exception as eroare:
		print('[HdsDreamboxIon] mesajul: %s' % eroare)


def salveaza(element, salveaza_valoarea):
	"""Setting's save(): the file on disk is the truth. If the chosen value differs from the file, the file is written; if the write
	fails, the value reverts to what is on disk (and is saved as such), then the failure reaches the user (_esec)."""
	ok = True
	if bool(element.value) != pornita_in_setari():
		ok = seteaza(bool(element.value))
		if not ok:
			element.value = pornita_in_setari()
	salveaza_valoarea()
	if not ok:
		_esec()


def pornesteFereastra():
	"""If C++ wrote the flag at this boot, it deletes it after 2 minutes (a main loop clock)."""
	del _fereastra[:]
	if not os.path.exists(FISIER_SEMN):
		return False
	try:
		from enigma import eTimer
		ceas = eTimer()
		ceas.callback.append(inchideFereastra)
		ceas.start(FEREASTRA_MS, True)
		_fereastra.append(ceas)
		return True
	except Exception as eroare:
		print('[HdsDreamboxIon] fereastra de 2 minute: %s' % eroare)
		return False


def initConfig():
	"""From InitUsageConfig: config.usage.hds_dreambox_ion follows the file (default No); saving from the settings
	screen or web puts or removes the file (saves). SystemInfo["HdsDreamboxIon"] shows the row only on Dreamboxes
	with this path."""
	from Components.config import config, ConfigYesNo

	class ConfigDreamboxIon(ConfigYesNo):
		def save(self):
			salveaza(self, lambda: ConfigYesNo.save(self))

	element = ConfigDreamboxIon(default=False)
	config.usage.hds_dreambox_ion = element
	element.value = pornita_in_setari()
	element.save()
	try:
		from Components.SystemInfo import SystemInfo
		SystemInfo["HdsDreamboxIon"] = disponibila()
	except Exception as eroare:
		print('[HdsDreamboxIon] SystemInfo: %s' % eroare)
	pornesteFereastra()
