# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Formatul orei afisate, separat de datele pentru programare si protocoale."""
import re
from time import strftime


def ora12():
	try:
		from Components.config import config
		return config.hds_time.ora_12.value is True
	except (ImportError, AttributeError, KeyError):
		return False


def formatOra(format, t, ales=None):
	"""Pastreaza formatele explicite 12h si %%H; AM/PM nu depind de limba sistemului."""
	if not (ora12() if ales is None else ales):
		return format
	schimbat = False
	def token(m):
		nonlocal schimbat
		if m.group() == '%%':
			return '%%'
		if m.group() in ('%H', '%R', '%T'):
			schimbat = True
			return {'%H': '%I', '%R': '%I:%M', '%T': '%I:%M:%S'}[m.group()]
		return m.group()
	rez = re.sub(r'%%|%[A-Za-z]', token, format)
	if schimbat and '%p' not in rez:
		rez += ' AM' if t.tm_hour < 12 else ' PM'
	return rez


def textOra(format, t):
	return strftime(formatOra(format, t), t)


_ORA_AMPM = re.compile(r"[0-9]{1,2}:[0-9]{2}(?::[0-9]{2})? (?:AM|PM)")


def eOraAmPm(text):
	return bool(_ORA_AMPM.fullmatch(text or ""))


def potrivesteEticheta(instanta, text, font, activ):
	"""Ora AM/PM incape in caseta temei; la 24h se pastreaza fontul ales."""
	instanta.setFont(font)
	if not activ or not eOraAmPm(text):
		return font
	from enigma import gFont
	limita = instanta.size()
	marime = font.pointSize
	for _pas in range(4):
		text_size = instanta.calculateSize()
		factor = min((limita.width() - 4) / max(1, text_size.width()), (limita.height() - 2) / max(1, text_size.height()), 1)
		if factor >= 1:
			break
		noua = max(10, min(marime - 1, int(marime * factor)))
		if noua >= marime:
			break
		marime = noua
		instanta.setFont(gFont(font.family, marime))
	return instanta.getFont()
