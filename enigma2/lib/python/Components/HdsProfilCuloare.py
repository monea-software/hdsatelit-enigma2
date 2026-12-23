# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsProfilCuloare.py: "Color profile" of "Picture quality" (Components/HdsCalitateImagine.py), HiSilicon boards.
#   Standard = the receiver exactly as from the factory; Mild and Improved = our own profile, a few steps on top of the
#   receiver's own quality table, which stays where it is. All the values below are ours, chosen by measuring known
#   test pictures on a TV, factory against profile.
#
# WHAT IT CHANGES, on SDR channels:
#   - adaptive contrast curves (up to 1920 wide; on 4K sources the driver uses straight lines whatever is written):
#     dark scenes keep the shadows of the factory (lower ones swallowed detail at night) and open the middle a little;
#     the other scenes get a gentle S. The strength row "Adaptive contrast" still works, on top of these curves;
#   - colour: steps of saturation on the video only, so menus keep their colours. The chip applies the setting
#     twice, once before and once after its colour module, so 57 means (57/50) x (57/50) = +30%;
#   - skin: the colour module is a net over the U/V plane (one node every 64 codes of 1024, straight passages between
#     them) of which four cells can be placed freely: three on skin, from orange to grey, bring faces back to their
#     factory strength, one keeps light green moderate, while everything else rises;
#   - sharpness: a few steps over the person's value;
#   - noise inside the frame, on HD sources: the driver keeps it off there until its switch allows it.
#   HDR10 / HLG channels stay as they are: there the driver does its own tone mapping.
#
# HOW. The text commands of /proc/msp/pq have no curves and no net, and change menus too, so this file uses the other
# door of the same driver, /dev/hi_pq (also there on boards whose driver has no /proc/msp at all). The driver keeps
# nothing over a restart. What the receiver had (curves, protection of greys) is read before ours is written for the
# first time and kept in /run, which lives exactly as long as the driver's state: a restart of the interface alone
# still finds it. Everything set by the person (brightness, contrast, hue, saturation) is read back and kept.
#
# The file imports nothing from enigma2 on load: PC tests load it without a receiver.

import os
import struct

CALE = "/dev/hi_pq"
CALE_CIP, CIP_PROBAT = "/proc/stb/info/chipset", "3798mv200"
# four numbers 0..100: brightness, contrast, hue, saturation
S_VIDEO, G_VIDEO, G_MENIURI = 0x4008296b, 0xc008296c, 0xc0082968
S_CURBE, G_CURBE = 0x40b42988, 0xc0b42989
S_REGISTRU, G_REGISTRU = 0x4010292c, 0xc010292d
ZGOMOT_PE_HD = 0xfffe1022      # switch of the driver: noise inside the frame allowed on HD sources
SATURATIE = 3
CELULA_U, CELULA_V = 0xf8cc6450, 0xf8cc6454      # first cell of the colour module; the next ones 8 bytes further
MODUL_CULOARE = 9
PROTECTIE = (CELULA_V, 22, 22)                   # on = the module leaves the cells next to grey alone, i.e. pale skin

PUNCTE = (0, 128, 256, 384, 512, 640, 768, 896, 1023)
# steps away from the straight line at the nine points; rows as in the driver: dark, middle, bright, middle-dark,
# middle-bright scenes
PASI = (
	(0, 7, 16, 26, 28, 18, 8, 2, 0),
	(0, -12, -16, -8, 10, 22, 20, 8, 0),
	(0, -10, -16, -20, -14, 0, 10, 4, 0),
	(0, -8, -8, 2, 18, 24, 18, 6, 0),
	(0, -12, -18, -16, -2, 14, 18, 8, 0),
)
TARIE_CURBE = 1.6
CLARITATE = 10                 # steps of sharpness over the person's own
# steps of saturation over the person's own; skin = the four cells of the net: node U, node V of the first corner, then the
# steps of the corners in U and in V (U up = less yellow, V down = less red). The node of grey (8, 8) stays at 0.
# Measured on the TV against the factory picture, patches and photos: faces within 6% of their strength; light green and
# pale yellow +8..19%; other colours +13..20% (mild) and +20..29% (improved); full yellow follows the saturation.
PROFILURI = {
	"discret": {"saturatie": 5, "piele": (
		(3, 7, (-1, 0, 0, 0), (0, 0, 0, 1)),
		(5, 8, (1, 2, 2, 1), (-1, -2, -2, 2)),
		(7, 8, (2, 3, 0, 0), (-1, -2, -3, 0)),
		(6, 10, (6, 0, 2, 4), (-2, -3, 2, -6)),
	)},
	"imbunatatit": {"saturatie": 7, "piele": (
		(3, 7, (5, 0, 1, 8), (2, 0, 0, 3)),
		(5, 8, (6, 4, 5, 2), (-1, -1, -3, -1)),
		(7, 8, (3, 3, -1, 0), (1, -2, -6, 0)),
		(6, 10, (7, 9, 1, 5), (-3, -16, -9, -7)),
	)},
}
FARA_PIELE = ()


def curbe(tarie=TARIE_CURBE):
	"""45 numbers for the driver: the straight line plus `tarie` x the steps above."""
	return [min(1023, max(0, int(round(x + tarie * pas)))) for rand in PASI for x, pas in zip(PUNCTE, rand)]


def registrePiele(piele):
	"""(address, first bit, last bit, value) for the four cells; FARA_PIELE = the module without effect, as from the
	factory. Corners of a cell, in the order of the chip: low U low V, low U high V, high U high V, high U low V."""
	rez = []
	for n in range(4):
		u, v, pasi_u, pasi_v = piele[n] if piele else (0, 0, (0,) * 4, (0,) * 4)
		rez.append((CELULA_U + 8 * n, 20, 23, u))
		rez.append((CELULA_U + 8 * n, 24, 27, v))
		for i in range(4):
			rez.append((CELULA_U + 8 * n, 5 * i, 5 * i + 4, pasi_u[i] & 31))
			rez.append((CELULA_V + 8 * n, 5 * i, 5 * i + 4, pasi_v[i] & 31))
	return rez


def curbeBune(valori):
	"""True for five rising rows between 0 and 1023: what a driver with these curves really answers."""
	if len(valori) != 45:
		return False
	for i in range(0, 45, 9):
		rand = valori[i:i + 9]
		if rand[0] < 0 or rand[-1] > 1023 or rand[-1] == 0 or any(a > b for a, b in zip(rand, rand[1:])):
			return False
	return True


def _jurnal(text):
	print("[HdsProfilCuloare] %s" % text)


class Placa(object):
	"""The second door of the quality driver. Every call returns None / False when the driver refuses, never raises."""

	def __init__(self, cale=CALE, ioctl=None):
		self.cale = cale
		self._ioctl = ioctl

	def cere(self, numar, date):
		try:
			if self._ioctl is not None:
				return self._ioctl(numar, date)
			from fcntl import ioctl
			fd = os.open(self.cale, os.O_RDWR | getattr(os, "O_CLOEXEC", 0))
			try:
				return ioctl(fd, numar, date)
			finally:
				os.close(fd)
		except (IOError, OSError, ImportError, ValueError):
			return None

	def curbe(self):
		r = self.cere(G_CURBE, bytes(180))
		if r is None:
			return None
		valori = list(struct.unpack("<45i", r))
		return valori if curbeBune(valori) else None

	def scrieCurbe(self, valori):
		return self.cere(S_CURBE, struct.pack("<45i", *valori)) is not None

	def _patru(self, numar):
		r = self.cere(numar, bytes(8))
		return list(struct.unpack("<4H", r)) if r is not None else None

	def adaugaSaturatie(self, pasi):
		"""Video saturation = the menus' one (what the person chose) + `pasi`; the other three stay as they are."""
		video, meniuri = self._patru(G_VIDEO), self._patru(G_MENIURI)
		if video is None or meniuri is None:
			return False
		dorit = max(0, min(100, meniuri[SATURATIE] + pasi))
		if video[SATURATIE] == dorit:
			return True
		video[SATURATIE] = dorit
		return self.cere(S_VIDEO, struct.pack("<4H", *video)) is not None

	def _registru(self, adresa, primul, ultimul, modul, valoare):
		return self.cere(S_REGISTRU, struct.pack("<IBBBBII", adresa, primul, ultimul, 0, 0, modul, valoare)) is not None

	def permiteZgomotPeHd(self, da):
		return self._registru(ZGOMOT_PE_HD, 0, 0, 0, 1 if da else 0)

	def protectie(self):
		"""The protection of greys as the driver has it now (0 / 1), None when it cannot be read."""
		a, p, u = PROTECTIE
		r = self.cere(G_REGISTRU, struct.pack("<IBBBBII", a, p, u, 0, 0, MODUL_CULOARE, 0))
		return struct.unpack("<IBBBBII", r)[6] & 1 if r is not None else None

	def tinePielea(self, piele, protectie):
		"""The four cells of the color module (registrePiele) and the protection of greys; True when all were taken."""
		toate = registrePiele(piele) + [PROTECTIE + (protectie,)]
		return all([self._registru(a, p, u, MODUL_CULOARE, v) for a, p, u, v in toate])


class PlacaSimulata(object):
	"""PC emulator: what was written is remembered, nothing reaches a board."""

	def __init__(self):
		self.scrise = curbe(0)
		self.pasi = 0
		self.zgomot = False
		self.piele = FARA_PIELE

	def curbe(self):
		return list(self.scrise)

	def scrieCurbe(self, valori):
		self.scrise = list(valori)
		return True

	def adaugaSaturatie(self, pasi):
		self.pasi = pasi
		return True

	def permiteZgomotPeHd(self, da):
		self.zgomot = bool(da)
		return True

	def protectie(self):
		return 0

	def tinePielea(self, piele, protectie):
		self.piele = piele
		return True


class DriverNod(object):
	"""The text commands of the quality driver (HdsCalitateImagine.comandaPermisa) taken through /dev/hi_pq, for the
	boards whose driver has no /proc/msp/pq (ZGEMMA H8.2H SE, same chip): scrie(command) and citeste() like the text
	driver, same format on read. The driver's own debug mode exists only in the text driver, so noise on HD stays as
	from the factory there."""

	CULORI = {"bright": 0x40042954, "contrast": 0x40042956, "satu": 0x40042958, "hue": 0x4004295a}
	# command: (module number, section shown, write strength, read strength); acm has no strength in the driver
	MODULE = {"tnr": (1, "tnr", 0x4004290b, 0xc004290c), "snr": (2, "snr", 0x40042970, 0xc0042971),
		"db": (3, "db", 0x4004290f, 0xc0042910), "dm": (5, "dm", 0x40042980, 0xc0042981),
		"sharp": (7, "sharp", 0x4004290d, 0xc004290e), "dci": (8, "acc", 0x4004295c, 0xc004295d),
		"acm": (9, "acm", None, None)}
	TOATE = 0x18
	S_MODUL, G_MODUL, S_DEMO, S_FEL_DEMO = 0x4008291b, 0xc008291c, 0x4008291d, 0x40042963

	def __init__(self, placa):
		self.placa = placa

	def _numar(self, cerere, valoare):
		return self.placa.cere(cerere, struct.pack("<I", valoare)) is not None

	def scrie(self, comanda):
		cuv = comanda.split()
		if len(cuv) != 2:
			return False
		cine, ce = cuv
		if cine in self.CULORI:
			return self._numar(self.CULORI[cine], int(ce))
		if cine == "demomode":
			return self._numar(self.S_FEL_DEMO, 0 if ce == "fixr" else 1)
		if cine not in self.MODULE and cine != "all":
			return False
		modul = self.MODULE[cine][0] if cine in self.MODULE else self.TOATE
		if ce in ("demoon", "demooff"):
			return self.placa.cere(self.S_DEMO, struct.pack("<II", modul, 1 if ce == "demoon" else 0)) is not None
		if ce in ("enable", "disable"):
			return self.placa.cere(self.S_MODUL, struct.pack("<II", modul, 1 if ce == "enable" else 0)) is not None
		if cine == "all" or self.MODULE[cine][2] is None:
			return cine != "all"
		return self._numar(self.MODULE[cine][2], int(ce))

	def citeste(self):
		"""Text in the format of /proc/msp/pq, only with what this door tells."""
		r = self.placa.cere(G_VIDEO, bytes(8))
		if r is None:
			return None
		rand = ["=== Picture Information ==="]
		for nume, v in zip(("brightness", "contrast", "hue", "saturation"), struct.unpack("<4H", r)):
			rand.append("HD %-16s: %d" % (nume, v))
		rand.append("=== Algorithm Information ===")
		for modul, sectiune, scrie, citeste in self.MODULE.values():
			rand.append("------------------------------------ %s ------------------------------------" % sectiune)
			r = self.placa.cere(self.G_MODUL, struct.pack("<II", modul, 0))
			if r is not None:
				rand.append("module              : %s" % ("on" if struct.unpack("<II", r)[1] else "off"))
			r = self.placa.cere(citeste, bytes(4)) if citeste is not None else None
			if r is not None:
				rand.append("strength            : %d" % struct.unpack("<I", r)[0])
		rand.append("=" * 40)
		return "\n".join(rand) + "\n"


def cipProbat(cale=CALE_CIP):
	"""The addresses of the colour module and all the measured values belong to this chip; on any other one the profile is
	not offered, even when its driver answers."""
	try:
		with open(cale) as f:
			cip = f.read(64).strip().lower()
	except (IOError, OSError):
		return False
	return (cip[2:] if cip.startswith("hi") else cip) == CIP_PROBAT


def numaiNodul(cale_pq):
	"""True on a board whose quality driver answers only at /dev/hi_pq, without the text file."""
	return not os.path.exists(cale_pq) and os.path.exists(CALE) and Placa().curbe() is not None


def caleFabrica():
	return os.path.join("/run" if os.path.isdir("/run") else "/tmp", "hds-profil-culoare")


class ProfilCuloare(object):
	"""Takes the driver to one of the two profiles. comanda = writes text commands of the quality driver; peste = runs a
	function after some seconds (None: at once)."""

	def __init__(self, placa, comanda, peste=None, fisier=None, cip=cipProbat):
		self.placa = placa
		self.comanda = comanda
		self.peste = peste
		self.fisier = fisier or caleFabrica()
		self.fabrica = None        # the receiver's own curves
		self.protectie = 1         # and its protection of greys
		self.curbeScrise = None    # True = ours are in the driver, False = the receiver's own
		self.cip = cip
		self.zgomot = None         # True = the driver may clean noise on HD, as asked last time
		self.cadru = None          # strength of that cleaning on the picture of now, 0 = off, None = not ours to decide
		self.piele = None          # the skin nodes written last time
		self._oferit = None

	def oferit(self):
		"""The driver knows the curves (found once)."""
		if self._oferit is None:
			acum = self.placa.curbe() if self.cip() else None
			self._oferit = acum is not None
			if acum is not None:
				self.curbeScrise = acum == curbe()
				if not self._citesteFabrica() and not self.curbeScrise:
					self.fabrica = acum
					protectie = self.placa.protectie()
					self.protectie = 1 if protectie is None else protectie
				if not self.curbeScrise and self.fabrica != acum:
					self.curbeScrise = None      # curves of an older version of the profile
		return self._oferit

	def _citesteFabrica(self):
		"""What the receiver had, kept by an earlier start of the interface."""
		try:
			with open(self.fisier, "rb") as f:
				valori = struct.unpack("<46i", f.read(184))
		except (IOError, OSError, struct.error):
			return False
		if not curbeBune(list(valori[:45])):
			return False
		self.fabrica, self.protectie = list(valori[:45]), valori[45] & 1
		return True

	def _pastreazaFabrica(self):
		if os.path.exists(self.fisier):
			return
		try:
			with open(self.fisier, "wb") as f:
				f.write(struct.pack("<46i", *(self.fabrica + [self.protectie])))
		except (IOError, OSError) as e:
			_jurnal("curbele receptorului nu s-au putut pastra: %s" % e)

	def claritate(self, ales, valoare):
		"""Sharpness for the driver; 0 = off stays off."""
		return min(100, valoare + CLARITATE) if ales in PROFILURI and valoare > 0 else valoare

	def pasiSaturatie(self, ales):
		return PROFILURI[ales]["saturatie"] if ales in PROFILURI else 0

	def uita(self):
		"""The driver may have lost what was written (standby): everything is written again with the next picture."""
		if self._oferit and self.curbeScrise is not None:
			self.curbeScrise = self.piele = self.zgomot = None

	def aplica(self, ales, cadru=None):
		"""ales = key of PROFILURI on this channel, None = as from the factory. Called at every new kind of picture and
		after any colour command (which puts the video saturation back to the person's value); only what differs is
		written. Standard on a receiver where the profile was never used since the restart does not touch the driver.
		cadru = strength of the noise cleaning inside the frame that the profile adds here; None on SD, where that row
		belongs to the person and stays as chosen."""
		if not ales and self._oferit is None and not os.path.exists(self.fisier):
			return True
		if not self.oferit():
			return False
		if ales and self.curbeScrise is not True:
			if self.fabrica is not None:
				self._pastreazaFabrica()
			self.curbeScrise = True if self.placa.scrieCurbe(curbe()) else None
		elif not ales and self.curbeScrise is not False:
			if self.fabrica is None:
				_jurnal("curbele receptorului nu se stiu: revin la repornirea receptorului")
				self.curbeScrise = False
			else:
				self.curbeScrise = False if self.placa.scrieCurbe(self.fabrica) else None
		bun = self.placa.adaugaSaturatie(self.pasiSaturatie(ales))
		piele = PROFILURI[ales]["piele"] if ales else FARA_PIELE
		if piele != self.piele:
			self.piele = piele if self.placa.tinePielea(piele, 0 if piele else self.protectie) else None
		self.cadru = cadru if ales or cadru is None else 0
		if ales and self.cadru is not None and not self.zgomot:
			self._zgomotPeHd(True)          # stays allowed on SD too, where it changes nothing
		elif not ales and self.zgomot:
			self._zgomotPeHd(False)
		elif ales:
			self._scrieCadru()
		return bun and self.curbeScrise is not None and self.piele is not None

	def _scrieCadru(self):
		if self.cadru:
			self.comanda("snr %d" % self.cadru)
			self.comanda("snr enable")
		elif self.cadru == 0:
			self.comanda("snr disable")

	def _zgomotPeHd(self, da):
		"""The driver reads its switches again only in debug mode, at the next picture: hence the short wait."""
		self.zgomot = da
		self.comanda("mode debug")
		self.placa.permiteZgomotPeHd(da)

		def gata():
			self._scrieCadru()              # what is wanted now, the channel may have changed meanwhile
			self.comanda("mode normal")
		if self.peste is None:
			gata()
		else:
			self.peste(0.5, gata)
