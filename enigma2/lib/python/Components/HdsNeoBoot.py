# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsNeoBoot.py: the image gives the NeoBoot plugin (gutosie and its branches) what it expects from an OE-Alliance image, without
# changing anything in the plugin code. It does not touch startup (/sbin/init, neoinit) and installs nothing.
#
# What it fixes (TODO 14.11 18:37, Eduard: "well look for solutions, so what if the cause is NeoBoot"; NEO agent, round-0013):
#   1. Broken plugin translations no longer close the interface. NeoBoot gets its texts with gettext.dgettext("NeoBoot", ...) and, if
#      it doesn't find them, from the enigma2 domain. Its Arabic translation for "External Storage %s" is without %s, so
#      files/Harddisk.py does _("External Storage %s") % dev and crashes with TypeError "not all arguments converted" right at
#      module import: on a receiver with the interface in Arabic, NeoBoot and NeoReboot do not load at all (report 905961, Vu+ Uno 4K
#      SE, forum 1275). Now gettext.dgettext and gettext.dngettext return the original text (English) when the translation has different
#      %... placeholders than the original (number, order, type, or name). msgfmt -c does the same when building translations. Enigma2
#      texts (_ set by Language.py with gettext.install) do not pass through here; only those calling dgettext / dngettext.
#      Also here (0.7.5, MCX): a catalog with an unreadable Plural-Forms (e.g., "plural=EXPRESSION", left from template) no
#      longer stops the plugin import: its plural switches to the n != 1 rule, as in the C gettext library (_c2py).
#   2. files/mountpoint.sh left empty. NeoBoot writes it once, at the first opening, from the "/dev/sdXN
#      /media/hdd" rows of /proc/mounts. On 0.7.4 /media/hdd was a link, not a mount, so the file came out only with "#!/bin/sh"
#      and "exit 0"; without it, /media/sdXN is not mounted, neo.sh is not created ("chmod: neo.sh: No such file", JAKITAKI,
#      Vu+ Zero 4K) and image selection at OK does not work. Since 0.7.5 /media/hdd is a bind mount (Harddisk.bindName),
#      so an empty file is moved aside (mountpoint.sh.hds-gol, not deleted) and NeoBoot creates it again, good,
#      at the next opening. A file with at least one mount row remains untouched.
#   3. Sizes in the NeoBoot disk panel (0.7.7; idea and thanks: JAKITAKI, Satedu forum). The old copy files/Harddisk.py
#      from NeoBoot recognizes udev only after /dev/.udev. The image has eudev, which keeps its data in /run/udev
#      and does not do /dev/.udev, so NeoBoot set the type -1 and dev_path empty, and mountDevice() took the first row
#      from /proc/mounts (root): for each partition the panel shows the internal memory size. When NeoBoot is installed,
#      the image makes the link /dev/.udev -> /run/udev if missing (/dev is devtmpfs, so at each interface startup),
#      before plugin import. Our Harddisk.py already accepts both. With udev
#      type, NeoBoot sends on import (twice) "sdparm --set=SCT=0" to each USB disk. On a USB-SATA bridge after SAT-4
#      (140 and 142 tables), the read STANDBY_Z bit follows the disk (IDENTIFY DEVICE, word 49 bit 13); when it is 1,
#      writing it back with time 0 becomes ATA STANDBY IMMEDIATE: the disk would stop at each interface startup. The image stops the disk timer with hdparm
#      -S0 and puts it in standby with hdparm -y after the chosen time, so this command (only it, only without callback)
#      is left aside in Console.ePopen while NeoBoot is installed: the disk behaves as before the link.
#
# Link: PluginComponent.readPluginList calls prepare() before plugin import.

import gettext
import os
import re

NEOBOOT_DIRS = (
	"/usr/lib/enigma2/python/Plugins/Extensions/NeoBoot",
)
MOUNTPOINT_SH = "files/mountpoint.sh"
SUFIX_GOL = ".hds-gol"
SEMN_UDEV = "/dev/.udev"
DATE_UDEV = "/run/udev"
SDPARM_SCT_ZERO = "--set=SCT=0"

# a % format placeholder: %%, %s, %5.2f, %-10s, %(name)s, %*d
_LOC = re.compile(r"%(?:\(([^)]*)\))?[#0\- +]*(?:\*|\d+)?(?:\.(?:\*|\d+))?[hlL]?([diouxXeEfFgGcrsa%])")
# types that receive any value
_ORICE = frozenset("sra")
_NUMERE = frozenset("diouxXeEfFgGc")

_verdicte = {}
_original = {}
_console = {}


def locuri(text):
	"""% format placeholders in text, excluding %%: list of (name or None, type)"""
	if not text or "%" not in text:
		return []
	return [(m.group(1), m.group(2)) for m in _LOC.finditer(text) if m.group(2) != "%"]


def potrivita(original, tradus):
	"""True if translated can receive the same % arguments as the original without crashing"""
	if tradus == original:
		return True
	cheie = (original, tradus)
	v = _verdicte.get(cheie)
	if v is not None:
		return v
	lo, lt = locuri(original), locuri(tradus)
	if not lo:
		# original is not formatted: a "%" in translation ("100% ready") is not a mistake
		return True
	numite_o = [n for n, t in lo if n is not None]
	numite_t = [n for n, t in lt if n is not None]
	if numite_o or numite_t:
		# with dictionary: a missing key from the original crashes (KeyError), one left aside does not
		v = bool(numite_o) and len(numite_t) == len(lt) and len(numite_o) == len(lo) and set(numite_t) <= set(numite_o)
		if v:
			tip_o = dict((n, t) for n, t in lo)
			v = all(t in _ORICE or t == tip_o[n] or (t in _NUMERE and tip_o[n] in _NUMERE) for n, t in lt)
	else:
		# with tuple or a single value: same number, in the same order; %s receives anything, a number requires a number
		v = len(lo) == len(lt) and all(tt in _ORICE or to == tt or (tt in _NUMERE and to in _NUMERE)
			for (n1, to), (n2, tt) in zip(lo, lt))
	if len(_verdicte) < 20000:
		_verdicte[cheie] = v
	if not v:
		print("[HdsNeoBoot] traducere cu alte locuri %%, se pastreaza originalul: %r -> %r" % (original, tradus))
	return v


# FRZ 0.7.7 (tester package 2459, Vu+ Uno 4K SE 0.7.6: interface thread 4.4 s in genericpath.exists <- _dgettext, and
# UserSkin 8.3 s in tr() at every file list row): gettext.dgettext searches the catalog (gettext.find: os.path.exists on every
# language in LANGUAGE/LC_ALL/LC_MESSAGES/LANG) at EVERY call, and plugins call it for every text. The result is remembered
# on (domain, text, environment language, folder bound with bindtextdomain): another language (plugins set LANGUAGE
# themselves) or another folder give another key. Python also remembers opened catalogs, so a .mo changed on disk
# was not visible even before until reboot; at every plugin list reading (prepare) the memory is cleared.
_raspunsuri = {}
_cataloage = {}
_catalogLipsa = object()
_dgettextStandard = gettext.dgettext
_dngettextStandard = gettext.dngettext
MAX_RASPUNSURI = 50000
_MEDIU_LIMBA = ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")


def _limbaMediu():
	"""languages requested from the environment, as in gettext.find (first variable with value)"""
	for v in _MEDIU_LIMBA:
		x = os.environ.get(v)
		if x:
			return x
	return ""


def _tine(cheie, raspuns):
	if len(_raspunsuri) < MAX_RASPUNSURI:
		_raspunsuri[cheie] = raspuns
	return raspuns


def _catalog(domain):
	"""Discovering the same catalog does not depend on the translated text."""
	cheie = (domain, _limbaMediu(), getattr(gettext, "_localedirs", {}).get(domain))
	gasit = _cataloage.get(cheie, _catalogLipsa)
	if gasit is _catalogLipsa:
		if len(_cataloage) >= 128:
			_cataloage.clear()
		try:
			catalog = gettext.translation(domain, cheie[2])
		except (OSError, UnicodeDecodeError):
			catalog = gettext.NullTranslations()
		_cataloage[cheie] = catalog
		return catalog
	return gasit


def _dgettext(domain, message):
	cheie = ("d", domain, message, _limbaMediu(), getattr(gettext, "_localedirs", {}).get(domain))
	r = _raspunsuri.get(cheie)
	if r is not None:
		return r
	if _original["dgettext"] is _dgettextStandard:
		tradus = _catalog(domain).gettext(message)
	else:
		tradus = _original["dgettext"](domain, message)
	return _tine(cheie, tradus if potrivita(message, tradus) else message)


def _dngettext(domain, msgid1, msgid2, n):
	cheie = ("n", domain, msgid1, msgid2, n, _limbaMediu(), getattr(gettext, "_localedirs", {}).get(domain))
	r = _raspunsuri.get(cheie)
	if r is not None:
		return r
	if _original["dngettext"] is _dngettextStandard:
		tradus = _catalog(domain).ngettext(msgid1, msgid2, n)
	else:
		tradus = _original["dngettext"](domain, msgid1, msgid2, n)
	original = msgid1 if n == 1 else msgid2
	return _tine(cheie, tradus if potrivita(original, tradus) else original)


def _pluralRezerva(n):
	"""n != 1 rule (singular, plural), the one the C gettext library also takes when Plural-Forms cannot be read"""
	return int(n != 1)


def _c2py(plural):
	# 0.7.5 (MCX, 15.11.2026; external plugin report 791532, File Commander, SF8008): a plugin translation with the
	# Plural-Forms header left as xgettext wrote it ("nplurals=INTEGER; plural=EXPRESSION;", File Commander's Croatian from
	# OE-Alliance) caused gettext.translation to throw ValueError "invalid token in plural form: EXPRESSION" right at catalog
	# loading, so the plugin did not import at all in that language. Now the catalog loads, and the plural switches to
	# the n != 1 rule; texts remain translated.
	try:
		return _original["c2py"](plural)
	except (ValueError, RecursionError, SyntaxError) as err:
		print("[HdsNeoBoot] Plural-Forms necitit (%r: %s): regula n != 1" % (plural[:80], err))
		return _pluralRezerva


def instaleazaTraduceriSigure():
	"""gettext.dgettext and gettext.dngettext with % placeholder verification, and gettext.c2py with n != 1 rule
	when Plural-Forms cannot be read; only once"""
	if _original:
		return False
	_original["dgettext"] = gettext.dgettext
	_original["dngettext"] = gettext.dngettext
	gettext.dgettext = _dgettext
	gettext.dngettext = _dngettext
	if callable(getattr(gettext, "c2py", None)):
		_original["c2py"] = gettext.c2py
		gettext.c2py = _c2py
	return True


def areMontare(text):
	"""True if the script has at least one mount command (not umount)"""
	for rand in (text or "").splitlines():
		cuvinte = rand.strip().split()
		if cuvinte and os.path.basename(cuvinte[0]) == "mount":
			return True
	return False


def reparaMountpointGol(dosar):
	"""moves aside files/mountpoint.sh without any mount, so NeoBoot can write it again; True if it moved it"""
	cale = os.path.join(dosar, MOUNTPOINT_SH)
	try:
		if not os.path.isfile(cale) or os.path.getsize(cale) > 65536:
			return False
		with open(cale, "r", errors="replace") as f:
			text = f.read()
		if areMontare(text):
			return False
		os.replace(cale, cale + SUFIX_GOL)
	except (IOError, OSError) as err:
		print("[HdsNeoBoot] %s: %s" % (cale, err))
		return False
	print("[HdsNeoBoot] %s fara nicio montare (facut cand /media/hdd era legatura), mutat in %s; NeoBoot il face din nou" % (cale, cale + SUFIX_GOL))
	return True


def semnUdev(semn=SEMN_UDEV, tinta=DATE_UDEV):
	"""symlink -> target (/dev/.udev -> /run/udev) when the link is missing and target is a directory; True if created.
	An existing link (symlink, even broken, directory or file) remains untouched."""
	try:
		if os.path.lexists(semn) or not os.path.isdir(tinta):
			return False
		os.symlink(tinta, semn)
	except OSError as err:
		print("[HdsNeoBoot] %s: %s" % (semn, err))
		return False
	print("[HdsNeoBoot] %s -> %s (pentru files/Harddisk.py din NeoBoot)" % (semn, tinta))
	return True


def comandaSctZero(cmd):
	"""True for the argument list (program, argv0, arguments...) of sdparm with --set=SCT=0"""
	if isinstance(cmd, str) or not isinstance(cmd, (list, tuple)) or len(cmd) < 3:
		return False
	return os.path.basename(str(cmd[0])) == "sdparm" and SDPARM_SCT_ZERO in cmd[2:]


def instaleazaOprireSct():
	"""Console.ePopen skips sdparm --set=SCT=0 sent without callback; once, separate from translations"""
	if _console:
		return False
	try:
		from Components.Console import Console
	except Exception as err:
		print("[HdsNeoBoot] Console: %s" % err)
		return False
	original = Console.ePopen

	def ePopen(self, cmd, callback=None, *args, **kwargs):
		if callback is None and comandaSctZero(cmd):
			print("[HdsNeoBoot] lasat deoparte (discul ramane cu cronometrul lui, repausul il face enigma2): %s" % " ".join(map(str, cmd[1:])))
			return None
		return original(self, cmd, callback, *args, **kwargs)

	Console.ePopen = ePopen
	_console["ePopen"] = original
	return True


def pregateste(dosare=NEOBOOT_DIRS, semn=SEMN_UDEV, tinta=DATE_UDEV):
	"""before plugin import"""
	instaleazaTraduceriSigure()
	# FRZ 0.7.7: on every plugin list read (startup, after opkg) cached responses are cleared: a .mo catalog added in the meantime
	# (a new extension, a new language for it) is now visible, as if without memory
	_raspunsuri.clear()
	_cataloage.clear()
	mutate = 0
	cuNeoBoot = False
	for dosar in dosare:
		if os.path.isdir(dosar):
			cuNeoBoot = True
			if reparaMountpointGol(dosar):
				mutate += 1
	if cuNeoBoot:
		# guard first, then the link: with the link, NeoBoot sends sdparm --set=SCT=0 right at import
		instaleazaOprireSct()
		semnUdev(semn, tinta)
	return mutate
