# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# SwapManager.py: creating, activating and stopping a swap file on a mounted HDD/USB disk. Own code. The
# disk list comes from Components/Harddisk.py (harddiskmanager), without own detection.
#
# Logic (disks, /proc/swaps, fallocate/dd commands, mkswap, swapon, swapoff as argument lists, without shell) is
# in Components/HdsSwap.py, also used by the web page /swap (HdsWebControl/disc_web.py); the TV and page share the
# same state, so they do not start two tasks at once.
#
# 0.7.4 (Ozgur, chkroot on Solo SE): the list includes the USB drive from which the image runs and the active swap partitions
# (with their shutdown); the found swap starts automatically at every boot (Components/HdsSwap.start, from mytest.py).
#
# SPK0912S (09.12.2026): the zram row (compressed memory swap, set automatically at boot on receivers with low memory) and
# the "Automatic swap on stick" setting (Yes/No, blue button; same in the /swap page); see Components/HdsSwap.py.
#
# Note: No separate DeviceManager.py was written: disk initialization and verification already exist in
# Screens/HarddiskSetup.py ("Format Hard Drive" / "Check Disk Health").

from .Screen import Screen
from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.Label import Label
from Components.Button import Button
from Components import HdsSwap

CALE_SWAPFILE = HdsSwap.CALE_SWAPFILE
MARIME_MB_IMPLICITA = HdsSwap.MARIME_MB_IMPLICITA


def _swapuriActive():
	"""Files and swap partitions active now (Components/HdsSwap.swapuriActive)."""
	return HdsSwap.swapuriActive()


class SwapManager(Screen):
	# FUR (16.11.2026): the screen with the same name in OE-Alliance themes is a different screen (labels lab1..lab4, labplace, labsize,
	# active/inactive, without disk list): under a foreign theme the image's HDSatelit screen is taken, without fallback and without
	# message to the user (skin.readSkin; Wlad, forum 948 #2874, report 712654)
	hdsEcranPropriu = True

	skin = """
	<screen name="SwapManager" resolution="1920,1080" position="center,center" size="1000,600" title="Fișier de swap (memorie virtuală)">
		<widget name="lista" position="30,30" size="940,240" font="Regular;22" itemHeight="40" scrollbarMode="showOnDemand" />
		<widget name="stare" position="30,280" size="940,250" font="Regular;20" />
		<widget name="key_red" position="30,540" size="225,40" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#9f1313" transparent="0" />
		<widget name="key_green" position="265,540" size="225,40" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#1f771f" transparent="0" />
		<widget name="key_yellow" position="500,540" size="225,40" zPosition="1" font="Regular;20" halign="center" valign="center" backgroundColor="#a08000" transparent="0" />
		<widget name="key_blue" position="735,540" size="235,40" zPosition="1" font="Regular;18" halign="center" valign="center" backgroundColor="#18188b" transparent="0" />
	</screen>
	"""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.setTitle(_("Fișier de swap (memorie virtuală)"))
		self._inchis = False
		self._discuri = []
		self._semnal_medii = None
		self._recauta = False
		self._prima_citire = True
		from enigma import eTimer
		self._ceas = eTimer()
		try:
			self._legatura = self._ceas.timeout.connect(self._reincarcaLista)
		except AttributeError:
			self._ceas.callback.append(self._reincarcaLista)

		self["lista"] = MenuList([])
		self["stare"] = Label("")
		self["key_red"] = Button(_("Înapoi"))
		self["key_green"] = Button(_("Activează swap (512 MB)"))
		self["key_yellow"] = Button(_("Oprește swap pe disc"))
		# SPK0912S: "Automatic swap on stick" setting, changed on the spot (Yes/No)
		self["key_blue"] = Button(HdsSwap.textUsb())
		self["key_green"].hide()
		self["key_yellow"].hide()

		self["actiuni"] = ActionMap(
			["OkCancelActions", "ColorActions"],
			{
				"cancel": self.close,
				"red": self.close,
				"green": self._activeaza,
				"yellow": self._opreste,
				"blue": self._schimbaUsb,
			}, -2)

		self.onLayoutFinish.append(self._reincarcaLista)
		self.onClose.append(self._laInchidere)
		try:
			from Components.Harddisk import harddiskmanager
			self._semnal_medii = harddiskmanager.on_partition_list_change
			self._semnal_medii.append(self._mediiSchimbate)
		except (ImportError, AttributeError):
			pass

	def _laInchidere(self):
		self._inchis = True
		self._ceas.stop()
		if self._semnal_medii is not None and self._mediiSchimbate in self._semnal_medii:
			self._semnal_medii.remove(self._mediiSchimbate)

	def _mediiSchimbate(self, *args):
		if not self._inchis:
			self._recauta = True
			self._ceas.start(300, True)

	def _reincarcaLista(self):
		if self._inchis:
			return
		st = HdsSwap.cereInventar(reface=self._prima_citire)
		self._prima_citire = False
		if st["cauta"] or HdsSwap.inLucru():
			self._ceas.start(300, True)
			return
		self._recauta = False
		if st.get("eroare"):
			self["stare"].setText(_("Discurile nu pot fi citite. Încearcă din nou."))
			return
		ales = self._discSelectat()
		punct = ales["punct"] if ales else None
		self._discuri = list(st["discuri"])
		active = st["active"]
		randuri = [HdsSwap.textRand(d) for d in self._discuri]
		self["lista"].setList(randuri or [_("Niciun disc HDD/USB montat momentan.")])
		for i, d in enumerate(self._discuri):
			if d["punct"] == punct:
				self["lista"].moveToIndex(i)
				break
		# without disk, green and yellow have nothing to work on (_discSelected returns None): not shown
		for tasta in ("key_green", "key_yellow"):
			if self._discuri:
				self[tasta].show()
			else:
				self[tasta].hide()
		# 0.7.4: the found swap starts automatically at boot (HdsSwap.starts); same phrase as in the /swap SPK0912S
		# page: both zram and the "Automatic swap on stick" setting
		self["key_blue"].setText(HdsSwap.textUsb())
		self["stare"].setText("\n".join((HdsSwap.textActive(active), HdsSwap.textZram(active), HdsSwap.textPornire(),
			HdsSwap.textUsbExplicatie())))

	def _schimbaUsb(self):
		"""Blue: "Automatic swap on stick" Yes/No, saved on the spot (same setting as in the /swap page)."""
		el = HdsSwap.setareUsb()
		if el is None:
			return
		el.value = not el.value
		el.save()
		try:
			from Components.config import configfile
			configfile.save()
		except Exception as e:
			print("[SwapManager] salvarea setarii: %r" % (e,))
		self["key_blue"].setText(HdsSwap.textUsb())
		self._reincarcaLista()

	def _discSelectat(self):
		index = self["lista"].getSelectionIndex()
		if self._discuri and 0 <= index < len(self._discuri):
			return self._discuri[index]
		return None

	def _activeaza(self):
		disc = self._discSelectat()
		if disc is None:
			return
		pornit, text = HdsSwap.activeaza(disc["punct"], gata=self._dupaComanda)
		self["stare"].setText(text)

	def _opreste(self):
		disc = self._discSelectat()
		if disc is None:
			return
		pornit, text = HdsSwap.opreste(disc["punct"], gata=self._dupaComanda)
		self["stare"].setText(text)

	def _dupaComanda(self, lucru=None):
		if not self._inchis:
			self._reincarcaLista()
