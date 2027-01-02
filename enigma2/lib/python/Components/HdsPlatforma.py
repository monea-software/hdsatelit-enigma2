# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPlatforma.py: on which board the image runs, for the behavior that differs between the first Amiko Viper 4K (V10, machine
# viper4k) and Viper 4K V20, V30, V40 (Dinobot machines u57 and u571). The only source of the "is V10?" question (0.6.3).
#
# Why: V10 has a different driver package (Amiko, not Dinobot), a different platform daemon (libreader instead of
# showiframe), a different partition layout (kernel in linuxkernel1, system in the linuxrootfs1 subfolder of the
# userdata partition), display brightness in /proc/stb/fp/oled_brightness, and different recovery (manufacturer archive).
# What changes on V10: decoder memory (Components/HdsMemorieDriver.py)
# restarts nothing, menu update accepts the system from the subfolder, display, VPN, recovery, and name.
#
# Sign: machinebuild=viper4k in model rules (/etc/hdsatelit-model, written at image build) or "viper4k"
# in /proc/stb/info/boxtype (V10's hi-dvb.ko driver; on V20, V30, V40 firedtv.ko says u57). When neither
# can be read (PC emulator, a corrupted state) the answer is "not V10": Viper 4K V20 behaves exactly as
# before. SystemInfo["machinebuild"] or /etc/hostname are not used: they fall back to "viper4k" and V20.
#
# Values do not change while the receiver is running, so they are read once (forget() is for PC tests). The file
# imports nothing from enigma2: PC tests use it directly, with `radacina` (a dummy receiver).

import os

MASINA_V10 = "viper4k"
# libreader family (same vendor SDK HiSilicon, libreader daemon, hi_* drivers): V10, Octagon and Uclan Ustym 4K
# PRO (meta-uclan layer is a copy of meta-octagon; same drivers except hi-dvb.ko, from same source), GigaBlue UHD
# TRIO 4K (rules say gbtrio4k, hi-dvb.ko driver says gbmv200; 93 of 105 driver files are Octagon ones or Uclan)
# Qviart OG 2S 4K (og2s4k,
# Hi3798MV300; OGS1712A): the same vendor SDK family with libreader (HAVE_HISILICON_LIBREADER, showiframe
# archive = the SF8008 one); hi-dvb.ko and the rules both say og2s4k
# Spider X 4K (spiderx4k, SPX1912A): MACHINEBUILD spiderx4k on the Octagon machine sx88v2 (libreader family)
# GigaBlue UHD TRIO 4K PRO (GBT0112A): same gbmv200 machine and libreader, but its rules and driver say gbtrio4kpro
# Uclan Ustym 4K S2 OTT X (ustym4ks2ottx, Hi3798MV300; MDD1912B): the same family (HAVE_HISILICON_LIBREADER, showiframe archive
# = the SF8008 one); hi-dvb.ko and the rules both say ustym4ks2ottx
MASINI_LIBREADER = ("viper4k", "sf8008", "sf8008m", "ustym4kpro", "gbtrio4k", "gbmv200", "og2s4k", "spiderx4k", "gbtrio4kpro", "ustym4ks2ottx",
	"ironplus")  # Icone Iron Plus (ICP2012A): MACHINEBUILD ironplus on the machine sf8008
# ZGEMMA H8.2H Plus (h8 machine, Hi3716MV430) and H8.2H SE (h8se machine, Hi3798MV200): Airdigital drivers, without Dinobot
# showiframe, so without the 34611200 o mapping (/proc/vmallocinfo does not have it on any); enigma2 is built there with
# HDS_FARA_MEMORIE_ES (enigma2-hdsatelit recipe), and decoder memory does not restart anything, like on V10
MASINI_ZGEMMA_H8 = ("zgemmah82hplus", "zgemmah8se")
# Zgemma H11.S / H11.2H (h11 machine, Hi3798MV310; MDL2412A): the same, four closed Airdigital modules, no Dinobot showiframe in the
# machine, enigma2 built with HDS_FARA_MEMORIE_ES
MASINI_ZGEMMA_H11 = ("zgemmah11s",)
# Novaler Multibox 4K, 4K SE, and 4K PRO (multibox, multiboxse, multiboxpro machines; Hi3798MV200, meta-maxytec): same, without
# Dinobot showiframe and without the 34611200 o mapping; enigma2 is built with HDS_FARA_MEMORIE_ES
MASINI_NOVALER = ("novaler4k", "novaler4kse", "novaler4kpro")
NUME_V10 = "Amiko Viper 4K V10"
FISIER_REGULI = "etc/hdsatelit-model"
FISIER_BOXTYPE = "proc/stb/info/boxtype"

_cache = {}


def _cale(radacina, rel):
	return os.path.join(radacina or os.environ.get("HDS_PAZA_RADACINA") or "/", rel)


def _primulRand(cale, maxim=16384):
	try:
		with open(cale, "rb") as f:
			return f.read(maxim).decode("utf-8", "replace")
	except (IOError, OSError, ValueError):
		return ""


def masinaDinReguli(radacina=None):
	"""machinebuild= from model rules ("viper4kv20", "viper4k"); "" without file or without key"""
	for rand in _primulRand(_cale(radacina, FISIER_REGULI)).splitlines():
		rand = rand.strip()
		if rand.startswith("#") or "=" not in rand:
			continue
		k, _s, v = rand.partition("=")
		if k.strip() == "machinebuild":
			return v.strip()
	return ""


def dreamOaspete(radacina=None):
	"""Only One/Two guests reuse the host video driver across GUI restarts."""
	root = _cale(radacina, "")
	key = "dream-guest:" + root
	if key not in _cache:
		guest = False
		if masinaDinReguli(radacina) in ("dreamone", "dreamtwo"):
			# Missing partition names in sysfs alone do not prove a guest boot.
			cmd = _primulRand(_cale(radacina, "proc/cmdline")).split()
			mounts = _primulRand(_cale(radacina, "proc/mounts"), 65536).splitlines()
			state = _primulRand(_cale(radacina, "tmp/hds-nucleu-dream.stare")).splitlines()
			guest = (any(arg.startswith("moh_image=") and arg != "moh_image=" for arg in cmd)
				or any(line.split()[1:2] == ["/oldroot"] for line in mounts)
				or ("verdict=oaspete" in state and "module_legate=True" in state))
		_cache[key] = guest
	return _cache[key]


def tipPlaca(radacina=None):
	"""first row from /proc/stb/info/boxtype (u57, viper4k), or """""
	text = _primulRand(_cale(radacina, FISIER_BOXTYPE), 256)
	return text.splitlines()[0].strip() if text.strip() else ""


def esteV10(radacina=None):
	"""True on the first Amiko Viper 4K (V10): image rules or driver say viper4k"""
	cheie = radacina or ""
	if cheie not in _cache:
		_cache[cheie] = masinaDinReguli(radacina) == MASINA_V10 or tipPlaca(radacina) == MASINA_V10
	return _cache[cheie]


def familiaLibreader(radacina=None):
	"""True on libreader family boards (first Amiko Viper 4K V10, Octagon SF8008, SF8008 MINI, Uclan Ustym 4K PRO): image rules
	(machinebuild=) or driver (/proc/stb/info/boxtype) indicate one of the MASINI_LIBREADER."""
	cheie = "libreader:" + (radacina or "")
	if cheie not in _cache:
		_cache[cheie] = masinaDinReguli(radacina) in MASINI_LIBREADER or tipPlaca(radacina) in MASINI_LIBREADER
	return _cache[cheie]


def zgemmaH8(radacina=None):
	"""True on ZGEMMA H8.2H Plus and H8.2H SE: image rules (machinebuild=) indicate one of the MASINI_ZGEMMA_H8."""
	cheie = "zgemmah8:" + (radacina or "")
	if cheie not in _cache:
		_cache[cheie] = masinaDinReguli(radacina) in MASINI_ZGEMMA_H8
	return _cache[cheie]


def zgemmaH11(radacina=None):
	"""True on Zgemma H11.S and H11.2H: image rules (machinebuild=) indicate one of the MASINI_ZGEMMA_H11."""
	cheie = "zgemmah11:" + (radacina or "")
	if cheie not in _cache:
		_cache[cheie] = masinaDinReguli(radacina) in MASINI_ZGEMMA_H11
	return _cache[cheie]


def novaler(radacina=None):
	"""True on Novaler Multibox 4K, 4K SE and 4K PRO: image rules (machinebuild=) indicate one of the MASINI_NOVALER."""
	cheie = "novaler:" + (radacina or "")
	if cheie not in _cache:
		_cache[cheie] = masinaDinReguli(radacina) in MASINI_NOVALER
	return _cache[cheie]


def cuMemorieEs(radacina=None):
	"""True when the platform daemon is showiframe Dinobot, which maps the 34611200 memory through which the video driver
	receives pictures and movies (lib/dvb/hdspazavideo.h, Components/HdsMemorieDriver.py). On V10, ZGEMMA H8 and H11 and Novaler it does not
	exist: there, the decoder memory does not restart anything (and enigma2 is built without guard, HDS_FARA_MEMORIE_ES)."""
	return not esteV10(radacina) and not zgemmaH8(radacina) and not zgemmaH11(radacina) and not novaler(radacina)


def uita():
	"""Forget read values (only for PC tests)."""
	_cache.clear()

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['_primulRand'])
