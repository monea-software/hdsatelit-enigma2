# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Tools/MultiBoot.py: the name requested by plugins written for other Enigma2 images (`from Tools.MultiBoot import
# MultiBoot`; foreign web interfaces, multi-boot plugins, image copies) to find out if the receiver boots multiple images and from which location it is currently
# running (OEA4, 11.11.2026). READ ONLY: locations are known by Components/HdsPornireMultipla.py (the same thing
# is shown by our Standby and reboot > Other images screen); choosing and writing a location remains only in our screen,
# so there is no function here that writes to the boot partition.
import os
import sys
import threading
import time

STARTUP_FILE = "STARTUP"
STARTUP_RECOVERY = "STARTUP_RECOVERY"


class MultiBootClass:
	def __init__(self):
		self._zavor = threading.Condition()
		self._citire = False
		self._programat = False
		self._inventar = None
		self._cand = 0

	def _modul(self):
		from Components import HdsPornireMultipla
		return HdsPornireMultipla

	def canMultiBoot(self):
		# SystemInfo prepares the capacity; consulting it by extensions does not re-read the disk.
		modul = sys.modules.get("Components.SystemInfo")
		info = getattr(modul, "SystemInfo", {})
		if "HdsMultiboot" in info:
			return bool(info["HdsMultiboot"])
		try:
			return bool(self._modul().disponibil())
		except Exception as e:
			print("[MultiBoot] canMultiBoot: %r" % (e,))
			return False

	def getBootDevice(self):
		try:
			return self._modul().dosarBoot()
		except Exception:
			return None

	def _startupuri(self):
		inventar = self._fotografie()
		return None, (inventar or {}).get("lista")

	def _citesteInventar(self, dupa=0):
		"""Only on the worker: a common read, including for SystemInfo; None differs from the empty list."""
		with self._zavor:
			if self._citire:
				while self._citire:
					self._zavor.wait()
				return self._inventar
			if self._inventar is not None and self._cand > dupa and \
				(self._inventar["sloturi"] is not None or time.monotonic() - self._cand < 2):
				return self._inventar
			self._citire = True
		rez = {"lista": None, "sloturi": None, "loc": "", "mod": "", "recovery": False, "eroare": ""}
		try:
			modul = self._modul()
			lista = modul.startupuriCitite()
			if lista is None:
				rez["eroare"] = "OSError"
			else:
				rez["lista"], rez["sloturi"] = lista, {}
				cmd = modul.parametri(modul.linieComanda())
				# On chkroot, the command line remains that of the bootloader.
				montare = getattr(modul, "montareRadacina", None)
				if montare:
					dev, sub = montare()
					if dev and sub.startswith("/linuxrootfs"):
						cmd = dict(cmd, root=dev, rootsubdir=sub.lstrip("/"))
				potrivite = []
				for loc, nume, date in lista:
					st = modul.citesteStartup(date) or {}
					p = st.get("p") or {}
					rez["sloturi"][loc] = {"startupfile": nume, "device": p.get("root", ""),
						"rootsubdir": p.get("rootsubdir", "")}
					if not st.get("repetate") and cmd.get("root") and p.get("root") == cmd["root"] and \
						p.get("rootsubdir", "") == cmd.get("rootsubdir", "") and \
						(not cmd.get("kernel") or not p.get("kernel") or p["kernel"] == cmd["kernel"]):
						potrivite.append(loc)
				if len(potrivite) == 1:
					rez["loc"] = potrivite[0]
				rez["mod"] = modul.modPornire()
				# STARTUP and Recovery are not part of the startupuriCitite contract. They are
				# consulted only if they are already accessible, without another mount.
				dosar = self.getBootDevice()
				if dosar:
					rez["recovery"] = os.path.isfile(os.path.join(dosar, STARTUP_RECOVERY))
					try:
						with open(os.path.join(dosar, STARTUP_FILE), "rb") as f:
							ales = f.read(4096)
					except OSError:
						ales = None
					if not rez["loc"] and not cmd.get("root"):
						potrivite = [loc for loc, _nume, date in lista if date == ales]
						if len(potrivite) == 1:
							rez["loc"] = potrivite[0]
		except Exception as e:
			rez = dict(rez, lista=None, sloturi=None, loc="", eroare=type(e).__name__)
		finally:
			with self._zavor:
				self._inventar, self._cand = rez, time.monotonic()
				self._citire = False
				self._zavor.notify_all()
		return rez

	def _fotografie(self):
		"""Extension access does not wait for the disk; the first result is prepared in the background."""
		with self._zavor:
			rez = self._inventar
			if not self._citire and not self._programat and \
				(rez is None or (rez["sloturi"] is None and time.monotonic() - self._cand >= 2)):
				# Reserves the thread start so that neighboring calls do not start other threads.
				self._programat = True
				def citeste():
					try:
						self._citesteInventar()
					finally:
						with self._zavor:
							self._programat = False
				try:
					threading.Thread(target=citeste, name="HdsMultiboot-date", daemon=True).start()
				except RuntimeError:
					self._programat = False
			return rez

	def getBootSlots(self):
		"""Inventory prepared only by reading, with the same fields as SystemInfo."""
		sloturi = (self._fotografie() or {}).get("sloturi") or {}
		return dict((loc, dict(date)) for loc, date in sloturi.items())

	def getCurrentSlotCode(self):
		"""The booted location, from parameters and root mount; empty string when not proven."""
		return (self._fotografie() or {}).get("loc", "")

	def getCurrentSlotAndBootCodes(self):
		rez = self._fotografie() or {}
		return (rez.get("loc", ""), rez.get("mod", ""))

	def getCurrentBootMode(self):
		return (self._fotografie() or {}).get("mod", "")

	def hasRecovery(self):
		return bool((self._fotografie() or {}).get("recovery"))

	def getBootCodeDescription(self, bootCode=None):
		return ""

	def getStartupFile(self, slotCode=None):
		"""The real name of the location file (STARTUP_N or, on AX HD51, STARTUP_LINUX_N_BOXMODE_M)."""
		loc = str(self.getCurrentSlotCode() if slotCode in (None, "") else slotCode)
		dosar, lista = self._startupuri()
		for (n, nume, date) in lista or ():
			if n == loc:
				return nume
		return "STARTUP_%s" % loc

	def hasRootSubdir(self, slotCode=None):
		loc = str(self.getCurrentSlotCode() if slotCode in (None, "") else slotCode)
		return bool(self.getBootSlots().get(loc, {}).get("rootsubdir"))

	def getSlotImageList(self, callback):
		"""The list of images from locations is shown by our screen; here the response is the empty list, immediately."""
		if callback:
			callback({})


MultiBoot = MultiBootClass()
