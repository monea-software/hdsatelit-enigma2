# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""NAND/UBI counters exposed by the kernel, read-only; no access to /dev/mtd."""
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
	"""One line per device; missing counters remain missing, they do not become zero."""
	rez = []
	for fel, model, campuri in (
		("mtd", r"mtd[0-9]+", ("bad_blocks", "ecc_failures", "corrected_bits", "size", "erasesize", "numeraseregions")),
		("ubi", r"ubi[0-9]+", ("bad_peb_count", "total_eraseblocks", "max_ec", "mtd_num", "reserved_for_bad", "avail_eraseblocks"))):
		baza = os.path.join(radacina, "sys", "class", fel) if radacina else "/sys/class/" + fel
		try:
			# after number (mtd2 before mtd10), TAB1412A: in the table the order is visible
			nume = sorted((n for n in os.listdir(baza) if re.fullmatch(model, n)), key=lambda n: int(n[3:]))[:64]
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


def _nume(cale):
	"""Partition name from /sys/class/mtd/mtdN/name (its role: boot, kernel, rootfs...), "" if missing."""
	try:
		with open(cale, "r", encoding="utf-8", errors="replace") as f:
			return f.read(64).strip()
	except OSError:
		return ""


def _cap(text):
	"""Header of a column from the translated text of the old line ("Uncorrectable ECC errors: %d" -> "Uncorrectable
	ECC errors"), so the table does not require new translations in the 33 languages."""
	t = text.split("%", 1)[0].rstrip()
	return t.rstrip(":：").rstrip() or text


def _celula(d, cheie):
	"""Counter as text; one that the driver does not provide remains "–" (not 0)."""
	return "%d" % d[cheie] if cheie in d else "–"


def _tabel():
	"""Components.HdsInformatiiTabel; on PC, without the Components package, the file next to it."""
	try:
		from Components import HdsInformatiiTabel as T
	except ImportError:
		import importlib.util
		cale = os.path.join(os.path.dirname(os.path.abspath(__file__)), "HdsInformatiiTabel.py")
		spec = importlib.util.spec_from_file_location("HdsInformatiiTabel", cale)
		T = importlib.util.module_from_spec(spec)
		spec.loader.exec_module(T)
	return T


def randuri(date=None, radacina=""):
	"""Same section in Information > Memory and on the memory web page: a TABLE (Components/HdsInformatiiTabel,
	rows "|"), one row per partition, with its name (role), bad blocks out of total, uncorrectable ECC errors, and
	corrected bits; header once. TAB1412A (Eduard 14.12.2026): before, each row was written without leading spaces,
	so the table took it as a section title, and mtds and counters looked the same. Red: uncorrectable errors;
	yellow: bad blocks."""
	T = _tabel()
	date = citeste(radacina) if date is None else date
	l = [_("Flash memory diagnostics:")]
	if not date:
		return l + ["  • " + _("The driver does not expose flash diagnostic counters.")]
	baza = os.path.join(radacina, "sys", "class", "mtd") if radacina else "/sys/class/mtd"
	mtd = [d for d in date if d["fel"] == "mtd"]
	ubi = [d for d in date if d["fel"] == "ubi"]
	if mtd:
		tabel = [T.rand_tabel([_("Partiții"), _cap(_("Bad blocks: %(bad)d of %(total)d")),
			_cap(_("Uncorrectable ECC errors: %d")), _cap(_("Bits corrected by ECC: %d"))], "cap")]
		for d in mtd:
			nume = _nume(os.path.join(baza, d["nod"], "name"))
			bad = d.get("bad_blocks")
			if bad is None:
				defecte = "–"
			elif d.get("blocuri") is not None:
				defecte = "%d / %d" % (bad, d["blocuri"])
			else:
				defecte = "%d" % bad
			fel = "rau" if d.get("ecc_failures") else ("atentie" if bad else "")
			tabel.append(T.rand_tabel([d["nod"] + (" · " + nume if nume else ""), defecte, _celula(d, "ecc_failures"),
				_celula(d, "corrected_bits")], fel))
		l.extend(T.aliniaza_tabel(tabel))
	if ubi:
		tabel = [T.rand_tabel(["UBI", _cap(_("Bad blocks: %(bad)d of %(total)d")), _cap(_("Good eraseblocks: %d")),
			_cap(_("Highest erase count: %d"))], "cap")]
		for d in ubi:
			unde = (" · mtd%d" % d["mtd_num"]) if "mtd_num" in d else ""
			tabel.append(T.rand_tabel([d["nod"] + unde, _celula(d, "bad_peb_count"), _celula(d, "total_eraseblocks"),
				_celula(d, "max_ec")], "atentie" if d.get("bad_peb_count") else ""))
		l.extend(T.aliniaza_tabel(tabel))
	for d in ubi:
		if "mtd_num" not in d:
			continue
		nod = "mtd%d" % d["mtd_num"]
		raw = next((row.get("bad_blocks") for row in mtd if row["nod"] == nod), None)
		if raw is not None and d.get("bad_peb_count", 0) > raw:
			l.append("  • " + _("%s și UBI verifică aceeași partiție. UBI vede %d blocuri defecte. Contoarele nu se adună.") % (nod, d["bad_peb_count"]))
		if "reserved_for_bad" in d:
			l.append("  • " + _("%s are %d blocuri de rezervă pentru defecte noi.") % (d["nod"], d["reserved_for_bad"]))
	l.append("  • " + _("Bad blocks can be present from manufacture. The driver and UBI manage them automatically."))
	l.append("  • " + _("ECC corrects read errors. Uncorrectable errors need investigation; these counters do not measure remaining flash life."))
	return l
