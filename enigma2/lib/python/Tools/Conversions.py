# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# The plugin requests speed in bytes per second; here it is formatted with Jedec
# units. The FileCommander file manager (written for other images) writes sizes with SI styles (k, M, G: powers of
# 1000) and Iec (Ki, Mi, Gi: powers of 1024): scale(size, style=None|"Si"|"Iec", maxNumLen=3, decimals=3). style=None
# means Si, and the first default unit is the second in the table (k, Ki), as with them; the number is rounded to the
# requested decimals and moves to the next unit when it has more than maxNumLen digits (at least 3).

_UNITATI = ("B", "KB", "MB", "GB", "TB", "PB", "EB")

_TABELE = {
	"Si": (("", 1), ("k", 10 ** 3), ("M", 10 ** 6), ("G", 10 ** 9), ("T", 10 ** 12), ("P", 10 ** 15), ("E", 10 ** 18)),
	"Iec": (("", 1), ("Ki", 1024), ("Mi", 1024 ** 2), ("Gi", 1024 ** 3), ("Ti", 1024 ** 4), ("Pi", 1024 ** 5), ("Ei", 1024 ** 6)),
}


class NumberScaler:
	def scale(self, number, style="Jedec", firstScaleIndex=None, maxNumLen=3, decimals=0, suffix="B"):
		if style is None:
			style = "Si"
		tabel = _TABELE.get(style.capitalize()) if isinstance(style, str) else None
		if tabel is not None:
			return self._scaleaza(tabel, number, 1 if firstScaleIndex is None else firstScaleIndex, maxNumLen, decimals, suffix)
		if firstScaleIndex is None:
			firstScaleIndex = 0
		# Proofs require only Jedec and an initial value expressed in bytes.
		if style != "Jedec" or firstScaleIndex != 0:
			raise ValueError("Conversia ceruta nu este disponibila")
		valoare = float(number)
		precizie = max(0, int(decimals))
		limita = 10 ** max(1, int(maxNumLen))
		indice = 0
		while abs(valoare) >= limita and indice < len(_UNITATI) - 1:
			valoare /= 1024.0
			indice += 1
		return "%.*f %s" % (precizie, valoare, _UNITATI[indice])

	@staticmethod
	def _scaleaza(tabel, number, index, maxNumLen, decimals, suffix):
		index = max(0, min(int(index), len(tabel) - 1))
		precizie = max(0, int(decimals))
		limita = 10 ** max(3, int(maxNumLen))
		valoare = float(number)
		negativ = valoare < 0
		valoare = abs(valoare)
		scalat = round(valoare / tabel[index][1], precizie)
		while scalat >= limita and index < len(tabel) - 1:
			index += 1
			scalat = round(valoare / tabel[index][1], precizie)
		if negativ:
			scalat = -scalat
		return "%.*f %s%s" % (precizie, scalat, tabel[index][0], suffix)


def scaleNumber(number, style="Si", suffix="B", format="%.3f"):
	"""Number with unit (Si: k, M, G powers of 1000; Iec: Ki, Mi powers of 1024; Jedec: K, M powers of 1024),
	as requested by plugins written for other images Enigma2: scaleNumber(1500) = "1.500 kB"."""
	unitati = ["", "K", "M", "G", "T", "P", "E", "Z", "Y"]
	style = (style or "Si").capitalize()
	if style not in ("Si", "Iec", "Jedec"):
		style = "Si"
	if style == "Si":
		unitati[1] = "k"
	negativ = number < 0
	number = -number if negativ else number
	treapta = int((len(str(int(number))) - 1) // 3)
	treapta = min(treapta, len(unitati) - 1)
	valoare = float(number) / (10 ** (treapta * 3) if style == "Si" else 1024 ** treapta)
	if negativ:
		valoare = -valoare
	return "%s %s%s%s" % (format % valoare, unitati[treapta], "i" if style == "Iec" and treapta else "", suffix)
