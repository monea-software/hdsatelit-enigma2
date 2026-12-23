# -*- coding: utf-8 -*-
# Copyright (C) 2026 أبو عمر (Abu Omar)
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Written by أبو عمر (Abu Omar) for the column menu (sent on forum, 13.12.2026); added to the image by moneasoftware.com and
# hdsatelit.com, 2026 (UPC1312A: header, used in the MenuColoane screen header from Components/HdsMeniuColoane.py). The
# Umm al-Qura month length table is taken from the public data of the hijri-converter package (MIT license), verified day by day
# against it (35 761 of days, 1979-11-20 ... 2077-10-16, 0 differences).
#
# HDSatelit: date and time in Arabic (day, month, year) and hijri date, for menu screens.
# Put in: /usr/lib/enigma2/python/Components/Converter/HdsDataArabic.py
#
# In skin (source: global.CurrentTime, render: Label):
#   <convert type="HdsDataArabic">Gregorian</convert> -> الجمعة 11 December 2026
#   <convert type="HdsDataArabic">Hijri</convert> -> 2 Rajab 1448 AH
#   <convert type="HdsDataArabic">Day</convert> -> الجمعة <convert
#   type="HdsDataArabic">Date</convert> -> 11 December 2026 <convert
#   type="HdsDataArabic">Gregorian,Hijri</convert> -> both, on two lines Hijri day
# correction (if your month starts a day before / after the Umm al-Qura calendar): <convert
#   type="HdsDataArabic">Hijri,-1</convert> -> subtract one day; Hijri,+1 add one day
# Arabic-Indic digits (٠١٢...) instead of 0123...: set CIFRE_ARABE = True below.
#
# The hijri calendar is the Umm al-Qura one (month length table, 1400-1500 AH = 1979-2077); outside of it
# the arithmetic calendar is used. But al-Ifta in Egypt can differ by one day from Umm al-Qura: for this is +1 / -1.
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

# Umm al-Qura: length of each hijri month from 1400-01 (= 1979-11-20) to 1500-12; 1 = 30 days, 0 = 29.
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
	"""(year, month, day) hijri according to the Umm al-Qura table, or None outside it."""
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
	"""arithmetic hijri calendar (Kuwaiti algorithm), for dates outside the table."""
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
	"""(year, month, day) hijri for a datetime.date."""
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
