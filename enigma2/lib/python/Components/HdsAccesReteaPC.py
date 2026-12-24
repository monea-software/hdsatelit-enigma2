# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAccesReteaPC (WIN1112G, 0.8.1): HD Satelit Windows asculta implicit numai pe 127.0.0.1 (nicio cerere Windows Firewall la prima pornire; vezi
# win/launcher/hdsatelit.c si win/python/HdsWindowsCompat.py). Setarea „Acces din retea” (Setari > Retea, numai pe calculator) o porneste:
#   - config.usage.hds_acces_retea_pc (Da/Nu, din fabrica Nu); lansatorul o citeste din settings la pornirea urmatoare;
#   - la prima salvare cu Da: o fereastra explica, apoi Windows cere O SINGURA DATA permisiunea de administrator pentru regula de firewall
#     (reguli-firewall.cmd din dosarul programului, profil orice retea); programul se reporneste ca sa asculte in retea.
import os, sys

CHEIE_SI = "HdsAccesReteaPC"


def pePC():
	return sys.platform == "win32" or os.environ.get("HDS_PROGRAM") == "windows"


def _marcaj():
	return os.path.join(os.environ.get("sysconfdir", "/etc"), "enigma2", "hds-acces-retea-regula")


def _scriptRegula():
	prog = os.environ.get("HDS_PROGRAM") or ""
	return os.path.join(prog, "reguli-firewall.cmd")


def adaugaRegula():
	"""Porneste reguli-firewall.cmd cu drepturi de administrator (cererea Windows apare o singura data). True daca s-a pornit."""
	try:
		import ctypes
		script = _scriptRegula()
		if not os.path.exists(script):
			return False
		r = ctypes.windll.shell32.ShellExecuteW(None, "runas", script, None, os.path.dirname(script), 0)
		return r > 32
	except Exception as eroare:
		print("[HdsAccesReteaPC] regula: %r" % (eroare,))
		return False


def _dupaMesaj(raspuns):
	from Components.config import config
	if raspuns:
		if adaugaRegula():
			try:
				open(_marcaj(), "w").write("1")
			except Exception:
				pass
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddNotification(MessageBox, _("Gata. Închide HD Satelit Windows și pornește-l din nou ca să asculte și în rețeaua de acasă."), MessageBox.TYPE_INFO, timeout=15)
	else:
		config.usage.hds_acces_retea_pc.value = False
		config.usage.hds_acces_retea_pc.save()


def _schimbat(element=None):
	try:
		if element is None or element.saved_value != "true" or os.path.exists(_marcaj()):
			return
		from Tools import Notifications
		from Screens.MessageBox import MessageBox
		Notifications.AddNotification(MessageBox, _(
			"Accesul din rețea lasă telefonul sau alt calculator din casă să deschidă interfața web a programului. "
			"Windows va cere acum o singură dată permisiunea de administrator pentru o regulă de firewall. Continui?"),
			MessageBox.TYPE_YESNO, callback=_dupaMesaj)
	except Exception as eroare:
		print("[HdsAccesReteaPC] %r" % (eroare,))


def initConfig():
	"""Din InitUsageConfig: config.usage.hds_acces_retea_pc si cheia SystemInfo care arata randul numai pe calculator."""
	from Components.config import config, ConfigYesNo
	from Components.SystemInfo import SystemInfo
	SystemInfo[CHEIE_SI] = pePC()
	config.usage.hds_acces_retea_pc = ConfigYesNo(default=False)
	config.usage.hds_acces_retea_pc.save_forced = True
	config.usage.hds_acces_retea_pc.callNotifiersOnSaveAndCancel = True
	config.usage.hds_acces_retea_pc.addNotifier(_schimbat, initial_call=False)
