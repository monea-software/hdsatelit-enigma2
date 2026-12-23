# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# CleanupWizard.py: Disk cleanup (temporary files, opkg package cache). Own
# 100% code, written from scratch.
#
# DELIBERATELY NARROW SCOPE, per explicit decision: STRICT cleanup of renewable
# cache/temporary files, NEVER settings, channels, recordings or timers. COMPLETE reset to
# factory defaults already exists, separately ("Reset to Factory Defaults", `Screens/FactoryReset.py`,
# `data/menu.xml`) -- this screen DOES NOT duplicate or replace it.
#
# Why only these two categories, verified directly on the receiver (SSH, read-only):
# `/tmp` and `/var/cache/opkg` both exist on the image, are STRICTLY renewable by
# design (opkg re-downloads packages as needed, `/tmp` empties anyway at every reboot) — unlike
# logs in `/home/root/logs/`, already managed separately by `Screens/LogManager.py` (NOT
# DUPLICATED here, so there aren't two screens doing the same thing).
#
# "It empties anyway at reboot" is true for `/tmp` ONLY at boot, not LIVE, while the system is
# running: `/tmp` can contain active objects — sockets
# (`/tmp/mmi.socket`, MMI dialog with the CAM module) and its own flag `hds-pornire-stick.ruleaza`
# (`porneste.sh`). `_ePastrat()` protects them automatically, not just warns.

import os

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.Label import Label
from Components.Pixmap import Pixmap
from Components.Sources.StaticText import StaticText
from Components.Sources.Boolean import Boolean
from Screens.MessageBox import MessageBox
# logic (categories, sizes, what is kept, emptying) is in Components/HdsCuratenie.py, also used by the web page
# /cleanup; names here remain for those who used them.
from Components import HdsCuratenie

_marimeFolder = HdsCuratenie.marimeFolder
_ePastrat = HdsCuratenie.ePastrat
_curataFolder = HdsCuratenie.curataFolder
_formatMB = HdsCuratenie.formatMB
NUME_EXCLUSE_TMP = HdsCuratenie.NUME_EXCLUSE_TMP
CATEGORII = HdsCuratenie.categorii()


class CleanupWizard(Screen):
	skin = """
	<screen name="CleanupWizard" resolution="1920,1080" position="center,center" size="900,420" title="Curățenia discului">
		<widget name="lista" position="30,30" size="840,220" scrollbarMode="showOnDemand" font="Regular;22" itemHeight="42" />
		<widget name="ghid" position="30,260" size="840,100" zPosition="1" font="Regular;18" halign="left" />
		<widget source="key_red" render="Label" position="30,368" size="410,42" zPosition="1" backgroundColor="#9f1313" font="Regular;20" halign="center" valign="center" />
		<widget source="key_green" render="Label" position="460,368" size="410,42" zPosition="1" backgroundColor="#1f771f" font="Regular;20" halign="center" valign="center" />
	</screen>
	"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_("Curățenia discului"))

		self["ghid"] = Label(_(
			"Șterge doar fișiere temporare și pachete descărcate; nu atinge niciodată canale, înregistrări, "
			"programări sau setări. Fișierele folosite acum de programe și steagul probei prin stick rămân."))
		self["key_red"] = StaticText(_("Înapoi"))
		self["key_green"] = StaticText(_("Curăță selecția"))
		self["key_yellow"] = StaticText("")
		self["key_blue"] = StaticText("")
		self["languagetext"] = Label(_("Curățenia discului"))
		self["VKeyIcon"] = Boolean(fixed=False)
		# Assistant decorations come from XML; they are not extra actions or categories.
		for nume in ("wizard", "rc", "arrowdown", "arrowdown2", "arrowup", "arrowup2"):
			self[nume] = Pixmap()

		self["actiuni"] = ActionMap(
			["OkCancelActions", "ColorActions", "DirectionActions"],
			{
				"cancel": self.close,
				"red": self.close,
				"green": self._confirmaCuratare,
				"ok": self._confirmaCuratare,
				"up": self._sus,
				"down": self._jos,
			}, -2)

		self["lista"] = MenuList([])
		self._reincarcaListaSiMarimi()

	def _randCategorie(self, cheie, eticheta, cale):
		marime = _marimeFolder(cale) if os.path.isdir(cale) else 0
		return "%-38s %10s" % (eticheta, _formatMB(marime))

	def _reincarcaListaSiMarimi(self):
		randuri = [self._randCategorie(cheie, eticheta, cale) for cheie, eticheta, cale, _nume_excluse in CATEGORII]
		from Components import HdsCuratenieAutomata as A
		randuri.append(_("Curățare automată") + ": " + (_("Da") if A.stare() else _("Nu")))
		self["lista"].setList(randuri)

	def _sus(self):
		self["lista"].up()

	def _jos(self):
		self["lista"].down()

	def _confirmaCuratare(self):
		index = self["lista"].getSelectionIndex()
		if index == len(CATEGORII):
			from Components import HdsCuratenieAutomata as A
			from Screens.ChoiceBox import ChoiceBox
			self.session.openWithCallback(self._alegeAutomat, ChoiceBox, title=_(A.DESCRIERE),
				list=[(_("Nu"), False), (_("Da"), True)], selection=int(A.stare()))
			return
		if not (0 <= index < len(CATEGORII)):
			return
		cheie, eticheta, cale, nume_excluse = CATEGORII[index]
		self.session.openWithCallback(
			lambda raspuns: self._dupaConfirmare(raspuns, eticheta, cale, nume_excluse),
			MessageBox,
			_("Ștergi conținutul: %s?\nCale: %s\nAcțiunea nu poate fi anulată.\n"
				"Fișierele folosite acum de programe și steagul de probă prin stick "
				"sunt păstrate automat.") % (eticheta, cale),
			MessageBox.TYPE_YESNO,
			default=False,
		)

	def _dupaConfirmare(self, raspuns, eticheta, cale, nume_excluse):
		if not raspuns:
			return
		if not os.path.isdir(cale):
			self._reincarcaListaSiMarimi()
			self["ghid"].setText(_("Dosarul %s nu există pe acest receptor.") % cale)
			return
		sterse, eliberati = _curataFolder(cale, nume_excluse)
		self._reincarcaListaSiMarimi()
		self["ghid"].setText(_("%s: %d fișiere șterse, %s eliberați.") %
			(eticheta, sterse, _formatMB(eliberati)))

	def _alegeAutomat(self, raspuns):
		if raspuns is not None:
			from Components import HdsCuratenieAutomata as A
			A.alege(bool(raspuns[1]))
			self._reincarcaListaSiMarimi()
