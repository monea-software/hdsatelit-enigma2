#!/usr/bin/env python3
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# hds-reparatie-restaurare (RSC2012A, 20.12.2026): one-time repair, from the feed, of what the settings copy restore of a
# full 0.8.1 image did not bring back, without rebuilding the image series:
#   1. plugins: the plugins listed by this receiver's newest copy made on an OLDER image version (the copy before the
#      version change) and the newest copy, not installed now, go into the reinstall queue of the image
#      (Components/HdsReinstalare, /home/root/hds-restaurare/de-reinstalat.json). The image processes that queue by
#      itself at the next interface start (HdsCopieSetari.porneste -> HdsReinstalare.porneste): opkg update, install,
#      plugin data from the copy, one short message. On the H8.2H Plus .107 the 16.12 restore lost 8 of 11 plugins
#      because the reinstall stalled and the next copy remembered only the 3 installed ones.
#   2. active conditional access module: when the newest copy of this receiver has a chosen link etc/init.d/<type> ->
#      <type>.<x>, the script exists, and the receiver is on the empty script (<type>.None) or has no link, without the
#      user's None sign (.hds-modul-niciunul.<type>), the link (and the owning package, already installed) go into the
#      same queue: the image puts the link and starts the module. Nothing is chosen when the copy has no link (it is
#      never guessed from file dates); that case stays for the user (Panel, module list).
# Only where the full 0.8.1 image was written (version= in /etc/hdsatelit-model: the image recipe writes it, no update changes it).
# The package comes to everybody who updates from the menu; elsewhere a plugin of an old copy that is not installed was removed by
# the person, and came back by itself (RCA2212A A1).
# Runs once (sign file below), from the package postinst, outside the interface: only reads the copies and writes the
# queue; no opkg call, no thread, nothing at interface start. Any error leaves the receiver as it was.
import os
import sys

SEMN = "/home/root/hds-restaurare/rsc2012a-reparat"
JURNAL = "/home/root/logs/hds-restaurare.log"
PYTHON_E2 = "/usr/lib/enigma2/python"
IMAGINE = "0.8.1"


def jurnal(text):
	try:
		os.makedirs(os.path.dirname(JURNAL), exist_ok=True)
		with open(JURNAL, "a", encoding="utf-8") as f:
			f.write("[hds-reparatie-restaurare] %s\n" % text)
	except OSError:
		pass


def imagine_scrisa(rad):
	try:
		with open(os.path.join(rad, "etc/hdsatelit-model"), "r", encoding="utf-8", errors="replace") as f:
			return next((r[8:].strip() for r in f if r.startswith("version=")), "")
	except OSError:
		return ""


def pachet_al_scriptului(rad, script):
	"""Installed package whose file list holds /etc/init.d/<script>; "" when none."""
	info = os.path.join(rad, "var/lib/opkg/info")
	cauta = "/etc/init.d/" + script
	try:
		nume = sorted(os.listdir(info))
	except OSError:
		return ""
	for n in nume:
		if not n.endswith(".list"):
			continue
		try:
			with open(os.path.join(info, n), "r", encoding="utf-8", errors="replace") as f:
				if any(r.split("\t", 1)[0].strip() == cauta for r in f):
					return n[:-5]
		except OSError:
			continue
	return ""


def pluginuri_de_pus(C, R, rad, ale_mele):
	"""Plugins of the copy before the version change and of the newest copy that are not installed now. The change is the one to
	IMAGINE: /etc/image-version can already be the one of the update that brings this package."""
	dinainte = [c for c in ale_mele if (C.versiune_tuplu(c.get("versiune")) or C.versiune_tuplu(IMAGINE)) < C.versiune_tuplu(IMAGINE)]
	alese = ([dinainte[0]] if dinainte else []) + ale_mele[:1]
	nume = set()
	for c in alese:
		d = C.citeste_descriere(c["id"]) or {}
		nume.update(d.get("pluginuri") or [])
	acum = R.instalate(rad)
	rez = sorted(n for n in nume if n.startswith(R.PREFIX_PLUGIN) and R.TIPAR_PACHET.match(n) and n not in acum
		and not C._nume_de_modul(n))
	return rez, [c["nume"] for c in alese]


def modul_de_pus(C, rad, copie):
	"""(links, packages) for the chosen module of `copie` when the receiver lost the choice; ({}, []) otherwise."""
	cale = os.path.join(copie["id"], C.ARH_ACCES)
	if not os.path.isfile(cale):
		return {}, []
	feluri = C.feluri_acces(rad)
	membri, eroare = C._citeste_arhiva(cale, C._permis_acces(feluri))
	if eroare is not None or not membri:
		return {}, []
	legaturi, pachete = {}, []
	for rel, tinta in sorted(C._legaturi_alese(membri).items()):
		m = C.TIPAR_LEGATURA_ALEASA.match(rel)
		if not m:
			continue
		fel = m.group(1)
		tinta = tinta[len("/etc/init.d/"):] if tinta.startswith("/etc/init.d/") else tinta
		if fel not in feluri or not C._legatura_buna(rel, tinta, feluri) or tinta.endswith("." + C.SUFIX_GOL_ACCES):
			continue
		acum = C._citeste_legatura(os.path.join(rad, rel))
		if acum and not acum.endswith("." + C.SUFIX_GOL_ACCES):
			continue   # a module is chosen now: the user's current choice wins
		if os.path.lexists(os.path.join(rad, "etc/enigma2", C.SEMNE_ALEGERE_MODUL[0] + fel)):
			continue   # the user chose None after the restore
		script = os.path.join(rad, "etc/init.d", tinta)
		if not (os.path.isfile(script) and os.access(script, os.X_OK)):
			continue
		legaturi[rel] = tinta
		p = pachet_al_scriptului(rad, tinta)
		if p:
			pachete.append(p)
	return legaturi, pachete


def repara(rad="/", C=None, R=None, proba=False):
	"""-> short text of what was queued (also written in the restore log). `proba`: only says what it would queue,
	writes nothing (no queue, no sign)."""
	semn = os.path.join(rad, SEMN.lstrip("/"))
	if os.path.exists(semn) and not proba:
		return "deja facut"
	if imagine_scrisa(rad) != IMAGINE:
		return "imaginea scrisa nu e %s, nimic de reparat" % IMAGINE
	if C is None or R is None:
		for p in (PYTHON_E2, os.path.join(PYTHON_E2, "Components")):
			if p not in sys.path:
				sys.path.insert(0, p)
		try:
			from Components import HdsCopieSetari as C, HdsReinstalare as R
		except ImportError:
			import HdsCopieSetari as C
			import HdsReinstalare as R
	ale_mele = [c for c in C.copii(rad=rad) if c.get("acest")]
	pluginuri, din = pluginuri_de_pus(C, R, rad, ale_mele) if ale_mele else ([], [])
	legaturi, module = modul_de_pus(C, rad, ale_mele[0]) if ale_mele else ({}, [])
	de_pus = [(n, R.FEL_ACCES) for n in module] + [(n, R.FEL_PLUGIN) for n in pluginuri]
	if de_pus and not proba:
		R.adauga(rad, de_pus, legaturi)
	text = "copii %s; pluginuri in coada: %s; modulul ales din copie: %s" % (", ".join(din) or "-",
		", ".join(pluginuri) or "-", ", ".join("%s -> %s" % kv for kv in sorted(legaturi.items())) or "-")
	if proba:
		return "PROBA (nimic scris): " + text
	os.makedirs(os.path.dirname(semn), exist_ok=True)
	with open(semn, "w", encoding="ascii") as f:
		f.write("1\n")
	return text


if __name__ == "__main__":
	argumente = [a for a in sys.argv[1:] if a != "--proba"]
	proba = "--proba" in sys.argv[1:]
	try:
		text = repara(argumente[0] if argumente else "/", proba=proba)
		print(text) if proba else jurnal(text)
	except Exception as eroare:
		(print if proba else jurnal)("oprit: %s: %s" % (eroare.__class__.__name__, eroare))
