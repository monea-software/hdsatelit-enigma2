# -*- coding: utf-8 -*-
# Copyright (C) 2026 أبو عمر (Abu Omar)
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Scris de أبو عمر (Abu Omar) pentru meniul pe coloane (trimis pe forum, 13.12.2026); adaugat in imagine de moneasoftware.com si
# hdsatelit.com, 2026 (UPC1312A: antetul, folosit in antetul ecranului MenuColoane din Components/HdsMeniuColoane.py).
# Tabelul lungimii lunilor Umm al-Qura e luat din datele publice ale pachetului hijri-converter (licenta MIT), verificat zi cu
# zi fata de el (35 761 de zile, 1979-11-20 ... 2077-10-16, 0 diferente).
#
# HDSatelit: data si ora in araba (ziua, luna, anul) si data hijri, pentru ecranele meniului.
# Se pune in: /usr/lib/enigma2/python/Components/Converter/HdsDataArabic.py
#
# In skin (sursa: global.CurrentTime, render: Label):
#   <convert type="HdsDataArabic">Gregorian</convert>   ->  الجمعة 11 ديسمبر 2026
#   <convert type="HdsDataArabic">Hijri</convert>       ->  2 رجب 1448 هـ
#   <convert type="HdsDataArabic">Zi</convert>          ->  الجمعة
#   <convert type="HdsDataArabic">Data</convert>        ->  11 ديسمبر 2026
#   <convert type="HdsDataArabic">Gregorian,Hijri</convert>  ->  ambele, pe doua randuri
# Corectarea zilei hijri (daca luna ta incepe cu o zi inaintea / dupa calendarul Umm al-Qura):
#   <convert type="HdsDataArabic">Hijri,-1</convert>    ->  scade o zi;   Hijri,+1 adauga o zi
# Cifre arabo-indice (٠١٢...) in loc de 0123...: pune CIFRE_ARABE = True mai jos.
#
# Calendarul hijri e cel Umm al-Qura (tabelul lungimii lunilor, 1400-1500 AH = 1979-2077); in afara lui se
# foloseste calendarul aritmetic. Dar al-Ifta din Egipt poate diferi cu o zi de Umm al-Qura: pentru asta e +1 / -1.
from datetime import date, timedelta
from time import localtime

from Components.Converter.Converter import Converter
from Components.Element import cached

CIFRE_ARABE = False

ZILE = ("الاثنين", "الثلاثاء",
	"الأربعاء", "الخميس",
	"الجمعة", "السبت", "الأحد")
LUNI = ("يناير", "فبراير", "مارس",
	"أبريل", "مايو", "يونيو",
	"يوليو", "أغسطس", "سبتمبر",
	"أكتوبر", "نوفمبر", "ديسمبر")
LUNI_HIJRI = ("محرم", "صفر", "ربيع الأول",
	"ربيع الآخر", "جمادى الأولى",
	"جمادى الآخرة", "رجب",
	"شعبان", "رمضان", "شوال",
	"ذو القعدة", "ذو الحجة")
SUFIX_HIJRI = "هـ"

# Umm al-Qura: lungimea fiecarei luni hijri din 1400-01 (= 1979-11-20) pana in 1500-12; 1 = 30 de zile, 0 = 29
_PRIMA_ZI = date(1979, 11, 20).toordinal()
_ANI = 1400
_LUNGIMI = (
	"110100101011010101001010111010100101011101010010011011101001001101101010101010101101010101010101"
	"101010100101101101010010101110101001010110110100100110111010010011011011001001011101010100101101"
	"101010100101101011010100101011101010010101101101010010111101001000111101100100011101101010010101"
	"101101001010101101011010010101101101001010110110100100111011010010011011011001010101011010101001"
	"011101010100101101101010010101101100101010101101010101010101101100101001101110010010101110101001"
	"010111010100101011011010010101011010101010101011010110010101011101001001011101100100101110101010"
	"010110110101001010110110101001010110110100101010111010010101011100101010011101010101001101011010"
	"100101011101010010011011101001001101110100100110110101010011010110101010101010101101010010110110"
	"101001010111010100100111101010010101101101001010101101010101001101101100100110101110010010110110"
	"101010010110101101001010110110100101010111010010010111011001001011011100100101101101010010101101"
	"011001010101011011010010101101101001001101110100100110110110010011010111001010101011010101001011"
	"011010100101011101010010101101101001010101101011001010101101100101001101110010010101110101001010"
	"111010100101011011001010101011010101010101010110110010010111"
)
_LUNGIMI = "".join(_LUNGIMI)
_CACHE = {}


def _hijri_tabel(zi):
	"""(an, luna, zi) hijri dupa tabelul Umm al-Qura, sau None in afara lui."""
	n = zi.toordinal() - _PRIMA_ZI
	if n < 0:
		return None
	for i, c in enumerate(_LUNGIMI):
		lung = 30 if c == "1" else 29
		if n < lung:
			return _ANI + i // 12, i % 12 + 1, n + 1
		n -= lung
	return None


def _hijri_aritmetic(zi):
	"""calendarul hijri aritmetic (algoritmul kuweitian), pentru datele din afara tabelului."""
	y, m, d = zi.year, zi.month, zi.day
	jd = (1461 * (y + 4800 + (m - 14) // 12)) // 4 + (367 * (m - 2 - 12 * ((m - 14) // 12))) // 12 \
		- (3 * ((y + 4900 + (m - 14) // 12) // 100)) // 4 + d - 32075
	l = jd - 1948440 + 10632
	n = (l - 1) // 10631
	l = l - 10631 * n + 354
	j = ((10985 - l) // 5316) * ((50 * l) // 17719) + (l // 5670) * ((43 * l) // 15238)
	l = l - ((30 - j) // 15) * ((17719 * j) // 50) - (j // 16) * ((15238 * j) // 43) + 29
	m = (24 * l) // 709
	d = l - (709 * m) // 24
	y = 30 * n + j - 30
	return y, m, d


def hijri(zi):
	"""(an, luna, zi) hijri pentru un datetime.date."""
	return _hijri_tabel(zi) or _hijri_aritmetic(zi)


def _cifre(text):
	if CIFRE_ARABE:
		return text.translate({ord("0") + i: 0x0660 + i for i in range(10)})
	return text


def textGregorian(zi):
	return _cifre("%s %d %s %d" % (ZILE[zi.weekday()], zi.day, LUNI[zi.month - 1], zi.year))


def textZi(zi):
	return ZILE[zi.weekday()]


def textData(zi):
	return _cifre("%d %s %d" % (zi.day, LUNI[zi.month - 1], zi.year))


def textHijri(zi, deplasare=0):
	if deplasare:
		zi = zi + timedelta(days=deplasare)
	a, l, z = hijri(zi)
	return _cifre("%d %s %d %s" % (z, LUNI_HIJRI[l - 1], a, SUFIX_HIJRI))


class HdsDataArabic(Converter, object):
	def __init__(self, type):
		Converter.__init__(self, type)
		self.parti = [p.strip() for p in str(type).split(",") if p.strip()]
		self.deplasare = 0
		for p in self.parti:
			if p[0] in "+-" and p[1:].isdigit():
				self.deplasare = int(p)
		self.parti = [p for p in self.parti if p in ("Gregorian", "Hijri", "Zi", "Data")] or ["Gregorian"]

	@cached
	def getText(self):
		t = self.source.time
		if t is None:
			return ""
		lt = localtime(t)
		zi = date(lt.tm_year, lt.tm_mon, lt.tm_mday)
		cheie = (zi.toordinal(), tuple(self.parti), self.deplasare)
		rez = _CACHE.get(cheie)
		if rez is None:
			linii = []
			for p in self.parti:
				if p == "Hijri":
					linii.append(textHijri(zi, self.deplasare))
				elif p == "Zi":
					linii.append(textZi(zi))
				elif p == "Data":
					linii.append(textData(zi))
				else:
					linii.append(textGregorian(zi))
			rez = "\n".join(linii)
			if len(_CACHE) > 8:
				_CACHE.clear()
			_CACHE[cheie] = rez
		return rez

	text = property(getText)
