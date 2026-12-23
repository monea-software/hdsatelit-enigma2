# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCrashlogAutoSubmit.py: Crash logs (bsod.cpp, Dreambox upstream, UNTOUCHED here). Proprietary
# 100% code, written from scratch.
#
# WHY A NEW SCREEN: `main/bsod.cpp`, compiled, already writes a full XML log on a total crash of
# enigma2 (`bsodFatal()`) and already reads two configuration keys,
# `config.plugins.crashlogautosubmit.sendAnonCrashlog` and `.addNetwork`, directly
# from `/etc/enigma2/settings` (safely, from inside the signal handler, without Python) -- but
# NO Python code ever defined these keys, so the user had no way to change them, and NO screen
# showed the written logs. This file does NOT reimplement the C++ mechanism, just configures
# it and shows the result.
#
# EXACT NAME OF KEYS, must be identical to bsod.cpp (line ~190, ~194) -- if I had chosen another
# namespace, the C++ code would never have seen them, regardless of what the user saved here.
#
# REAL VOID (verified via SSH, read-only, on the test receiver, NOT an assumption): the
# FIXED path in bsod.cpp, "/media/hdd/enigma2_crash_<timestamp>.log", does NOT exist on this receiver
# -- `/media` is an empty tmpfs, the boot stick is mounted elsewhere
# ("/run/media/<label>-sda1"). `fopen()` fails silently if the directory is missing: the crash log
# is NOT written AT ALL, without any visible error. Repaired on two levels:
#   1. `hds-watchdog.py` (already running at every boot, root, respawn from inittab) now
#      creates `/media/hdd` if missing, right at its startup -- BEFORE enigma2 manages
#      to crash (see ensure_crash_log_dir() there, added).
#   2. This screen repeats the same creation, best-effort, at opening -- useful also in the emulator
#      (where hds-watchdog.py does not run at all, the init process being
# different). It was NOT a definitive fix: `/media` remains tmpfs (RAM) -- a log written there does not
# survive a reboot.
# bsod.cpp now writes to CRASH_LOG_DIR = /home/root/logs (internal
# memory, where other logs reside; fallback /tmp), mytest.py the same for crashed screens, and hds-watchdog.py
# creates the folder at boot and keeps only the last 5 logs. CALE_PRINCIPALA below is the same path (the test_paznic_sistem
# test compares it with bsod.cpp); /tmp and the old /media/hdd are still searched.
#
# SEARCH BROADER THAN JUST "/media/hdd", precisely because of the void above: this screen searches for
# logs in any other folder mounted under /media, /run/media, and in /home/root -- so that a log written
# sometime (another receiver, another mount configuration) can still be found.
#
# AUTOMATIC SENDING: only through the beta tester program (Components/HdsBetaTester.py, Settings > Beta tester), with the
# user's consent, cleaned before the queue. Outside of it, sending remains manual:
# `CRASH_EMAILADDR` from bsod.cpp is already "https://hdsatelit.com" (a web address, not an email, although
# the C++ comment says "email this crashlog to above address") -- there is no automatic network sending code
# anywhere in bsod.cpp, only disk writing. The screen shows this honestly to the user, it does not
# promise a sending that does not exist.

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.ConfigList import ConfigListScreen
from Components.config import config, configfile, getConfigListEntry
from Components.MenuList import MenuList
from Components.Label import Label
from Components.Button import Button
from Components.Sources.StaticText import StaticText
from Components import HdsJurnale
from Screens.MessageBox import MessageBox
from .LogManager import HdsLogManagerViewLog

# Logic (paths, search, config.plugins.crashlogautosubmit settings) is in Components/HdsJurnale.py, also used by the
# web page /crash-logs (HdsWebControl/jurnale_sistem_web.py). CALE_PRINCIPALA is the same path as in bsod.cpp.
CALE_PRINCIPALA = HdsJurnale.CALE_PRINCIPALA

# EXACT names required by bsod.cpp, made at load, as before (HdsJurnale.initConfigCadere checks in
# config.plugins.content.items: a missing key gives KeyError, not AttributeError).
HdsJurnale.initConfigCadere()


def _asiguraDirectorPrincipal():
	"""Best-effort, at screen opening (see explanation at the top of the file)."""
	HdsJurnale.asiguraDirectorPrincipal()


def _foldereCandidate():
	return HdsJurnale.foldereCandidate()


def _cautaJurnale():
	"""'enigma2_crash_*.log' logs from all candidate folders: (path, name, size, mtime), newest first."""
	return HdsJurnale.cautaJurnaleCadere()


class HdsCrashlogAutoSubmit(Screen):
	skin = """
	<screen name="HdsCrashlogAutoSubmit" resolution="1920,1080" position="center,center" size="1300,760" title="Jurnalele de cădere">
		<widget name="text" position="30,20" size="1240,110" font="Regular;20" />
		<widget name="lista" position="30,140" size="1240,520" font="Regular;22" itemHeight="40" scrollbarMode="showOnDemand" />
		<widget name="key_red" position="30,700" size="290,40" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
		<widget name="key_green" position="340,700" size="290,40" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#1f771f" transparent="0" />
		<widget name="key_yellow" position="650,700" size="290,40" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#a08000" transparent="0" />
		<widget name="key_blue" position="960,700" size="290,40" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#185090" transparent="0" />
	</screen>
	"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_("Jurnalele de cădere"))

		self["key_red"] = Button(_("Înapoi"))
		self["key_green"] = Button(_("Vizualizează"))
		self["key_yellow"] = Button(_("Șterge"))
		self["key_blue"] = Button(_("Setări"))

		self["actiuni"] = ActionMap(
			["OkCancelActions", "ColorActions", "DirectionActions"],
			{
				"cancel": self.close,
				"red": self.close,
				"ok": self._vizualizeaza,
				"green": self._vizualizeaza,
				"yellow": self._sterge,
				"blue": self._setari,
				"up": self._sus,
				"down": self._jos,
			}, -2)

		_asiguraDirectorPrincipal()

		self["text"] = Label("")
		self["lista"] = MenuList([])
		self._jurnale = []
		self._reincarca()
		getattr(self, "onLayoutFinish", []).append(self._textMarit)

	def _textMarit(self):
		"""Enlarged text (Text size over 100 %, Components/HdsMarireText): the top text grows as requested, and
		the log list moves down and shortens (at 130 % the last row was lost). At 100 % nothing changes."""
		try:
			from Components import HdsMarireText as MT
			if not MT.marit():
				return
			a = MT.Asezare(self)
			lista, text = a.dinSkin(self["lista"].instance), self["text"].instance
			if lista and text is not None:
				a.creste(text, MT.inaltimeText(text), lista[1] + lista[3], maxim=lista[3] // 3)
		except Exception as e:
			print("[HdsCrashlogAutoSubmit] textul marit: %s" % e)

	def _reincarca(self):
		self._jurnale = _cautaJurnale()
		if self._jurnale:
			randuri = [HdsJurnale.textRand(nume, marime, mtime) for _cale, nume, marime, mtime in self._jurnale]
		else:
			randuri = [_("Niciun jurnal de cădere găsit.")]
		self["lista"].setList(randuri)
		self["text"].setText(
			_(
				"Găsite: %d. Ca beta tester (Setări > Beta tester), jurnalele noi pleacă singure, numai cu "
				"acordul tău. Altfel, un jurnal găsit aici se poate trimite prin formularul de contact de pe "
				"hdsatelit.com.\nSe caută în „%s”, în /tmp și în orice alt folder montat sub /media, /run/media, /home/root."
			) % (len(self._jurnale), CALE_PRINCIPALA)
		)

	def _sus(self):
		self["lista"].up()

	def _jos(self):
		self["lista"].down()

	def _selectat(self):
		index = self["lista"].getSelectionIndex()
		if self._jurnale and 0 <= index < len(self._jurnale):
			return self._jurnale[index]
		return None

	def _vizualizeaza(self):
		sel = self._selectat()
		if sel:
			self.session.open(HdsLogManagerViewLog, sel[0])

	def _sterge(self):
		sel = self._selectat()
		if not sel:
			return
		cale, nume = sel[0], sel[1]
		self.session.openWithCallback(
			lambda raspuns: self._dupaConfirmareStergere(raspuns, cale),
			MessageBox,
			_("Ștergi jurnalul „%s”?") % nume,
			MessageBox.TYPE_YESNO,
			default=False,
		)

	def _dupaConfirmareStergere(self, raspuns, cale):
		if not raspuns:
			return
		HdsJurnale.stergeFisier(cale)
		self._reincarca()

	def _setari(self):
		self.session.open(HdsCrashlogSetari)


class HdsCrashlogSetari(Screen, ConfigListScreen):
	skin = """
	<screen name="HdsCrashlogSetari" resolution="1920,1080" position="center,center" size="1100,600" title="Setări pentru jurnalele de cădere">
		<widget name="config" position="20,20" size="1060,140" scrollbarMode="showOnDemand" />
		<widget name="text" position="20,180" size="1060,360" font="Regular;20" />
		<widget name="key_red" position="20,540" size="510,40" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
		<widget name="key_green" position="570,540" size="510,40" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#1f771f" transparent="0" />
	</screen>
	"""

	def __init__(self, session):
		Screen.__init__(self, session)
		ConfigListScreen.__init__(self, [], session=session)
		self.setTitle(_("Setări pentru jurnalele de cădere"))

		self["key_red"] = StaticText(_("Cancel"))
		self["key_green"] = StaticText(_("Save"))

		cfg = config.plugins.crashlogautosubmit
		self._campuri = [cfg.sendAnonCrashlog, cfg.addNetwork]
		self._initiale = [c.value for c in self._campuri]

		self.list = [
			getConfigListEntry(_("Păstrează jurnalul anonim (fără cartelă CA, fără setările contului)"), cfg.sendAnonCrashlog),
			getConfigListEntry(_("Include informații de rețea în jurnal (interfețe, DNS, ruta implicită)"), cfg.addNetwork),
		]
		self["config"].list = self.list

		self["text"] = Label(
			_(
				"Aceste două opțiuni sunt citite direct de codul C++ care scrie jurnalul de cădere "
				"(bsod.cpp), inclusiv la o prăbușire completă. Parola Wi-Fi nu e inclusă NICIODATĂ, "
				"indiferent de setări.\n\n"
				"„Anonim” = DA (implicit): jurnalul nu identifică receptorul sau contul.\n"
				"„Anonim” = NU: jurnalul include și cartela CA și setările (fără parole); folosește doar "
				"dacă trimiți jurnalul manual cuiva care chiar are nevoie de acele detalii.\n\n"
				"„Informații de rețea” = NU (implicit): jurnalul nu include nimic despre rețea.\n"
				"„Informații de rețea” = DA: jurnalul include interfețele, DNS și ruta implicită (util la "
				"probleme legate de rețea, dar arată adrese interne)."
			)
		)

		self["actiuni"] = ActionMap(["OkCancelActions", "ColorActions"], {
			"cancel": self.anuleaza,
			"red": self.anuleaza,
			"green": self.salveaza,
		}, -2)

	def salveaza(self):
		for c in self._campuri:
			c.save()
		# bsod.cpp reads settings directly from /etc/enigma2/settings, even during a crash: the file is written now, not
		# just at interface shutdown (the web page does the same).
		configfile.save()
		self.close(True)

	def anuleaza(self):
		for c, valoare in zip(self._campuri, self._initiale):
			c.value = valoare
		self.close(False)
