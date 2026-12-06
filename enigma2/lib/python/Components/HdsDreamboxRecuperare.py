# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Cererea nativa Dreambox de recuperare, comuna meniului si interfetei web.

Driverul Dream accepta rescue in fp/boot_mode. Iesirea ramane repornirea
normala (2), deja tratata de enigma2.sh. Nu se scrie nicio imagine.
"""
import os

MODELE = ("dm900", "dm920", "dm820", "dm7080")
NOD = "/proc/stb/fp/boot_mode"


class Sistem:

	def model(self):
		try:
			with open("/proc/stb/info/model", "r") as f:
				return f.read(64).strip().lower()
		except (IOError, OSError):
			return ""

	def disponibil(self):
		return os.path.isfile(NOD) and os.access(NOD, os.W_OK)

	def cere(self):
		# Fara O_CREAT: un driver absent nu devine un fisier obisnuit.
		fd = os.open(NOD, os.O_WRONLY)
		try:
			if os.write(fd, b"rescue\n") != 7:
				raise OSError("boot_mode: short write")
		finally:
			os.close(fd)


_sistem = Sistem()
_cerere = None


def stare(sistem=None):
	io = sistem if sistem is not None else _sistem
	model = io.model()
	bun = model in MODELE and io.disponibil()
	return {"model": model, "disponibil": bool(bun), "ocupat": _cerere is not None}


def rezerva():
	global _cerere
	if _cerere is not None:
		raise ValueError(_("O cerere de recuperare așteaptă deja confirmarea sau repornirea."))
	s = stare()
	if not s["disponibil"]:
		raise ValueError(_("Modul de recuperare Dreambox nu este disponibil pe acest receptor."))
	_cerere = {"model": s["model"], "pregatit": False, "ceas": None}
	return _cerere


def elibereaza(cerere):
	global _cerere
	if cerere is not None and cerere is _cerere and not cerere["pregatit"]:
		if cerere["ceas"] is not None:
			cerere["ceas"].stop()
		_cerere = None


def pregateste(cerere):
	"""Numai dupa Da, chiar inainte de quitMainloop(2). False la apel repetat."""
	if cerere is None or cerere is not _cerere or cerere["pregatit"]:
		return False
	s = stare()
	if not s["disponibil"] or s["model"] != cerere["model"]:
		raise ValueError(_("Capabilitatea de recuperare s-a schimbat. Nu s-a cerut repornirea."))
	_sistem.cere()
	cerere["pregatit"] = True
	return True


def deschide(sesiune, dupa_ms=0, fabrica_ceas=None, confirmat=False):
	"""Aceeasi fereastra TV; webul lasa raspunsul sa plece inainte de deschidere."""
	if sesiune is None:
		raise ValueError(_("Interfața receptorului nu este încă pregătită."))
	from Screens.Standby import HdsRepornireRecuperare
	cerere = rezerva()

	def deschideAcum():
		if cerere is not _cerere:
			return
		if cerere["ceas"] is not None:
			cerere["ceas"].stop()
		try:
			sesiune.open(HdsRepornireRecuperare, cerere=cerere, confirmat=confirmat)
		except Exception as e:
			elibereaza(cerere)
			if not dupa_ms:
				raise
			print("[HdsDreamboxRecuperare] deschiderea ferestrei: %r" % e)
			from Tools import Notifications
			from Screens.MessageBox import MessageBox
			Notifications.AddPopup(_("Cererea de recuperare nu a pornit. Încearcă din nou."),
				MessageBox.TYPE_INFO, 10, "HdsDreamboxRecuperare")

	try:
		if dupa_ms:
			if fabrica_ceas is None:
				from enigma import eTimer as fabrica_ceas
			t = cerere["ceas"] = fabrica_ceas()
			try:
				t.callback.append(deschideAcum)
			except AttributeError:
				cerere["legatura"] = t.timeout.connect(deschideAcum)
			t.start(dupa_ms, True)
		else:
			deschideAcum()
	except Exception:
		elibereaza(cerere)
		raise
	return True
