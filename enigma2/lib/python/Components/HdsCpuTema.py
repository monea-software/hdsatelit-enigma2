# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Procente CPU totale si pe nuclee, citite o data pe secunda pentru toate etichetele."""
import time

CALE = "/proc/stat"
_ultim = None
_procente = {}
_citit = -1000.0


def _citeste():
	try:
		with open(CALE, encoding="ascii") as stream:
			text = stream.read(65537)
		if len(text) > 65536:
			return {}
		rez = {}
		for line in text.splitlines():
			fields = line.split()
			if not fields or not (fields[0] == "cpu" or fields[0].startswith("cpu") and fields[0][3:].isdigit()):
				continue
			if len(fields) < 5 or len(rez) >= 257:
				return {}
			values = [int(x) for x in fields[1:9]]
			if min(values) < 0:
				return {}
			rez[fields[0]] = (sum(values), values[3] + (values[4] if len(values) > 4 else 0))
		return rez if "cpu" in rez else {}
	except (OSError, UnicodeError, ValueError):
		return {}


def procentaje():
	global _ultim, _procente, _citit
	acum = time.monotonic()
	if 0 <= acum - _citit < 1:
		return dict(_procente)
	curent = _citeste()
	rez = dict.fromkeys(curent)
	if _ultim is not None and 0 < acum - _citit <= 60:
		for nume, (total, idle) in curent.items():
			vechi = _ultim.get(nume)
			if vechi is None:
				continue
			delta, liber = total - vechi[0], idle - vechi[1]
			if delta > 0 and 0 <= liber <= delta:
				rez[nume] = int(round(100 * (delta - liber) / delta))
	_ultim, _procente, _citit = curent, rez, acum
	return dict(rez)
