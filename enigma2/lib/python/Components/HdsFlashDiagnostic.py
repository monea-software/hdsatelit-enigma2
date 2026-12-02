# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Contoarele NAND/UBI expuse de nucleu, numai citire; fara acces la /dev/mtd."""
import os
import re


def _numar(cale):
	try:
		with open(cale, "r", encoding="ascii") as f:
			text = f.read(128).strip()
		valoare = int(text, 16 if text.lower().startswith("0x") else 10)
		return valoare if valoare >= 0 else None
	except (OSError, ValueError, UnicodeError):
		return None


def citeste(radacina=""):
	"""Un rand pe dispozitiv; contoarele absente raman absente, nu devin zero."""
	rez = []
	for fel, model, campuri in (
		("mtd", r"mtd[0-9]+", ("bad_blocks", "ecc_failures", "corrected_bits", "size", "erasesize", "numeraseregions")),
		("ubi", r"ubi[0-9]+", ("bad_peb_count", "total_eraseblocks", "max_ec", "mtd_num"))):
		baza = os.path.join(radacina, "sys", "class", fel) if radacina else "/sys/class/" + fel
		try:
			nume = sorted(n for n in os.listdir(baza) if re.fullmatch(model, n))[:64]
		except OSError:
			continue
		for nume_nod in nume:
			date = {k: _numar(os.path.join(baza, nume_nod, k)) for k in campuri}
			date = {k: v for k, v in date.items() if v is not None}
			contoare = ("bad_blocks", "ecc_failures", "corrected_bits") if fel == "mtd" else ("bad_peb_count", "max_ec")
			if not any(k in date for k in contoare):
				continue
			date.update({"nod": nume_nod, "fel": fel})
			if fel == "mtd" and date.get("numeraseregions") == 0 and date.get("erasesize", 0) > 0 and "size" in date:
				date["blocuri"] = date["size"] // date["erasesize"]
			rez.append(date)
	return rez


def randuri(date=None):
	"""Aceeasi sectiune in Informatii > Memorie si in pagina web a memoriei."""
	date = citeste() if date is None else date
	l = [_("Flash memory diagnostics:")]
	if not date:
		return l + [_("The driver does not expose flash diagnostic counters.")]
	for d in date:
		l.append(d["nod"] + ":")
		bad = d.get("bad_blocks") if d["fel"] == "mtd" else d.get("bad_peb_count")
		total = d.get("blocuri") if d["fel"] == "mtd" else None
		if bad is not None:
			l.append(_("Bad blocks: %(bad)d of %(total)d") % {"bad": bad, "total": total}
				if total is not None else _("Bad blocks: %d") % bad)
		if "ecc_failures" in d:
			l.append(_("Uncorrectable ECC errors: %d") % d["ecc_failures"])
		if "corrected_bits" in d:
			l.append(_("Bits corrected by ECC: %d") % d["corrected_bits"])
		if "max_ec" in d:
			l.append(_("Highest erase count: %d") % d["max_ec"])
		if "total_eraseblocks" in d:
			l.append(_("Good eraseblocks: %d") % d["total_eraseblocks"])
	l.append(_("Bad blocks can be present from manufacture. The driver and UBI manage them automatically."))
	l.append(_("ECC corrects read errors. Uncorrectable errors need investigation; these counters do not measure remaining flash life."))
	return l
