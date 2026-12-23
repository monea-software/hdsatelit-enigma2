# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCuratenie.py: disk cleanup (Menu > Settings > System & Devices > Cleanup & Reset Wizard), same for the TV
# screen (Screens/CleanupWizard.py) and for the web page /cleanup (HdsWebControl/resetare_web.py). The code is
# that of the screen, moved here without changes; the screen uses it, so it behaves the same.
#
# Only two categories, strictly regenerable: temporary files in /tmp and packages downloaded by opkg
# (/var/cache/opkg). Never settings, channels, recordings or timers (full reset is separate,
# Components/HdsResetareFabrica.py). In /tmp there can be live objects while the system runs: sockets and FIFOs (e.g.,
# /tmp/mmi.socket, dialog with the module in the CI slot, Components/Ci.py) and the flag hds-pornire-stick.ruleaza
# (porneste.sh, test via stick); ePastrat() leaves them in place.
#
# Sizes and clearing read the whole folder: on the receiver, the web page does it on one thread (meniu_comun_web.peFir).
# The file imports nothing from enigma2 on load; texts are translated upon use (N_ marks them for xgettext).

import os
import re
import stat

NUME_EXCLUSE_TMP = frozenset((
	"hds-pornire-stick.ruleaza",
))


def N_(text):
	"""Marker for xgettext (--keyword=N_), no effect: table texts are translated upon use."""
	return text


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself on PC."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


# (key, untranslated label, folder, kept names)
CATEGORII = (
	("tmp", N_("Fișiere temporare"), "/tmp", NUME_EXCLUSE_TMP),
	("opkg_cache", N_("Cache pachete descărcate (opkg)"), "/var/cache/opkg", frozenset()),
)


def categorii():
	"""CATEGORIES with translated labels: [(key, label, folder, kept names)]."""
	return [(cheie, _t(eticheta), cale, excluse) for cheie, eticheta, cale, excluse in CATEGORII]


def categorie(cheie):
	"""(key, translated label, folder, kept names) or None for an unknown key."""
	for c in categorii():
		if c[0] == cheie:
			return c
	return None


def marimeFolder(cale):
	"""Sum of bytes of all files in `cale` (recursively). Access errors (files being written or without read
	rights) are skipped, one by one."""
	total = 0
	try:
		for radacina, _dirs, fisiere in os.walk(cale):
			for nume in fisiere:
				try:
					total += os.path.getsize(os.path.join(radacina, nume))
				except OSError:
					pass
	except OSError:
		pass
	return total


def ePastrat(cale_fisier, nume_excluse):
	"""True for what is not deleted while the system runs: a name from `nume_excluse` (probe flag via stick), a
	socket or a FIFO (a process that keeps it open would remain with a broken link)."""
	nume = os.path.basename(cale_fisier)
	if nume in nume_excluse:
		return True
	try:
		mod = os.stat(cale_fisier).st_mode
	except OSError:
		return False  # already gone or inaccessible: os.remove below fails cleanly anyway
	return stat.S_ISSOCK(mod) or stat.S_ISFIFO(mod)


def curataFolder(cale, nume_excluse=frozenset()):
	"""Deletes the CONTENT of `cale` (files and emptied subfolders); keeps the folder itself and everything that ePastrat()
	keeps. Each error (file in use, missing rights) is skipped, the rest continues. Returns (fisiere_sterse,
	octeti_eliberati)."""
	sterse = 0
	eliberati = 0
	try:
		for radacina, dirs, fisiere in os.walk(cale, topdown=False):
			for nume in fisiere:
				fp = os.path.join(radacina, nume)
				if ePastrat(fp, nume_excluse):
					continue
				try:
					marime = os.path.getsize(fp)
					os.remove(fp)
					sterse += 1
					eliberati += marime
				except OSError:
					pass
			for nume in dirs:
				dp = os.path.join(radacina, nume)
				try:
					os.rmdir(dp)  # only if it remained empty: a folder with a kept file inside remains
				except OSError:
					pass
	except OSError:
		pass
	return sterse, eliberati


def formatMB(octeti):
	return "%.1f MB" % (octeti / (1024.0 * 1024.0))


def marimi():
	"""For the web page: [{key, label, path, exists, bytes, size}], like screen rows."""
	rez = []
	for cheie, eticheta, cale, _excluse in categorii():
		exista = os.path.isdir(cale)
		octeti = marimeFolder(cale) if exista else 0
		rez.append({"cheie": cheie, "eticheta": eticheta, "cale": cale, "exista": exista, "octeti": octeti,
			"marime": formatMB(octeti)})
	return rez


# 0.7.9 (BLD8, 23.11.2026; coordinator 14:20): opkg keeps in /var/cache/opkg the packages downloaded from a feed
# (opkg.conf has no cache option), and /var/cache is tmpfs, i.e., RAM, on all receivers: on ZGEMMA H8.2H Plus (~335 MB
# seen by Linux) the 37 MB enigma2-hdsatelit stayed there until reboot. After any installation, update, or actual removal
# (not --download-only and not --noaction, where downloaded packages are read afterwards) the packages are deleted from
# there; only when no opkg is running anymore (an installation with multiple packages opens them one by one). Feed
# lists (*_Packages.gz) and any other file remain. Nothing for the user: no window, no new text.
DOSAR_CACHE_OPKG = "/var/cache/opkg"


def opkgRuleaza(proc="/proc"):
	"""True when an opkg process is running (comm = opkg), other than this one"""
	eu = str(os.getpid())
	try:
		intrari = os.listdir(proc)
	except OSError:
		return False
	for p in intrari:
		if not p.isdigit() or p == eu:
			continue
		try:
			with open(os.path.join(proc, p, "comm"), "rb") as f:
				if f.read().strip() == b"opkg":
					return True
		except OSError:
			pass
	return False


def schimbaPachete(argumente):
	"""True when opkg arguments (without program) install, update, or remove for real"""
	argumente = [a for a in (argumente or ()) if isinstance(a, str)]
	if argumente and argumente[0].endswith("opkg"):
		argumente = argumente[1:]
	comenzi = [a for a in argumente if not a.startswith("-")]
	return bool(comenzi) and comenzi[0] in ("install", "upgrade", "remove") and not any(
		a in argumente for a in ("--download-only", "--noaction"))


def ePachetInCache(nume):
	"""True for a package downloaded by opkg (<sum>_<package>.ipk); opkg cuts long names, so even without .ipk at the
	end (e.g., ..._streamlink_..._cortexa15hf-n). Feed lists (<sum>_Packages.gz and signatures) remain."""
	return not re.search(r"_Packages(\.gz|\.sig|\.asc)?$", nume)


def golesteCacheOpkg(dosar=DOSAR_CACHE_OPKG, proc="/proc"):
	"""Deletes packages from opkg cache after an installation: (fisiere_sterse, octeti_eliberati); (0, 0) while an opkg runs"""
	try:
		nume = [n for n in os.listdir(dosar) if ePachetInCache(n) and os.path.isfile(os.path.join(dosar, n))]
	except OSError:
		return 0, 0
	if not nume or opkgRuleaza(proc):
		return 0, 0
	sterse = 0
	eliberati = 0
	for n in nume:
		cale = os.path.join(dosar, n)
		try:
			marime = os.path.getsize(cale)
			os.remove(cale)
			sterse += 1
			eliberati += marime
		except OSError:
			pass
	if sterse:
		print("[HdsCuratenie] cache-ul opkg: %d pachete sterse, %s" % (sterse, formatMB(eliberati)))
	return sterse, eliberati


def golesteCacheOpkgDupa(argumente):
	"""golesteCacheOpkg() only after an opkg command that changes packages (schimbaPachete); any error is swallowed"""
	try:
		if schimbaPachete(argumente):
			return golesteCacheOpkg()
	except Exception as e:
		print("[HdsCuratenie] cache-ul opkg: %s" % e)
	return 0, 0


def goleste(cheie):
	"""Like Yes in the screen question: (exists, fisiere_sterse, octeti_eliberati); KeyError for an unknown key."""
	c = categorie(cheie)
	if c is None:
		raise KeyError(cheie)
	_cheie, _eticheta, cale, excluse = c
	if not os.path.isdir(cale):
		return False, 0, 0
	sterse, eliberati = curataFolder(cale, excluse)
	return True, sterse, eliberati


def curataSurseSiCache(limba, radacina="/"):
	"""Only unused gettext sources and completed package downloads on the running root.

	Keep every compiled catalogue, including fallback translations. Never recurse
	through arbitrary plugin data, other slots, symlinks or bind mounts.
	"""
	if opkgRuleaza():
		return None
	disc = os.stat(radacina).st_dev
	monturi = set()
	if radacina == "/":
		with open("/proc/self/mountinfo", encoding="utf-8", errors="replace") as f:
			for line in f:
				monturi.add(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), line.split()[4]))

	def local(cale, dosar):
		try:
			st = os.lstat(cale)
			if st.st_dev != disc or cale in monturi or os.path.ismount(cale):
				return False
			return stat.S_ISDIR(st.st_mode) if dosar else stat.S_ISREG(st.st_mode) and st.st_nlink == 1
		except OSError:
			return False

	def intrari(*parti):
		cale = radacina
		for parte in parti:
			cale = os.path.join(cale, parte)
			if not local(cale, True):
				return ()
		try:
			return os.listdir(cale)
		except OSError:
			return ()

	def cod(nume):
		m = re.fullmatch(r"([a-z]{2})(?:[_-][A-Za-z]{2})?", nume)
		return m[1] if m else None

	def candidati():
		cache = ("var", "cache", "opkg")
		for nume in intrari(*cache):
			if nume.endswith(".ipk"):
				yield os.path.join(radacina, *cache, nume)
		activa = cod(limba or "")
		if not activa:
			return
		for grupa in ("Extensions", "SystemPlugins"):
			baza = ("usr", "lib", "enigma2", "python", "Plugins", grupa)
			for plugin in intrari(*baza):
				loc = baza + (plugin, "locale")
				for nume in intrari(*loc):
					if cod(nume.removesuffix(".po")) in (None, activa, "en"):
						continue
					if nume.endswith(".po"):
						yield os.path.join(radacina, *loc, nume)
					else:
						mesaje = loc + (nume, "LC_MESSAGES")
						for fisier in intrari(*mesaje):
							if fisier.endswith(".po"):
								yield os.path.join(radacina, *mesaje, fisier)

	sterse = erori = 0
	for cale in candidati():
		if local(cale, False):
			try:
				os.unlink(cale)
				sterse += 1
			except OSError:
				erori += 1
	return sterse, erori
