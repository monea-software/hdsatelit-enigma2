# Modified by moneasoftware.com and hdsatelit.com, 2026
#
# Arguments: the previous ones provide the same text (Default "21:05", WithSeconds, InMinutes "%d min", Date, AsLength,
# Timestamp, Format:...). Additionally, all words used by themes and plugins written for OE-Alliance images: Time, TimeShort,
# Mixed, AsLengthHours, AsLengthSeconds, LongDate, FullDate, ShortDate, ShortFullDate, LongFullDate, Full, DateNoDay..., DateShortDay...,
# DateTime, Display*, VFD*; multiple words separated by "," or ";" (or "Parse<c>" at the beginning, with separator
# <c>), "Separator:<text>" between the two times of an interval (the source provides a pair: start, end), and "NoSpace"
# and "Proportional" are ignored. The clock is 24 hours; days and months in the menu language (dataText). An
# unknown word provides the time, as before.
import re
import time as _time
from functools import lru_cache
from .Converter import Converter
from time import localtime, strftime
from Components.Element import cached
from Tools.HdsFormatOra import formatOra, ora12, textOra

# Day and month names (%A %a %B %b %c) in the menu language, from our catalogs: strftime gives them in English in any
# language (the image does not have glibc language data). On any error, strftime as before.
_dataText = None


def dataText(format, t):
	global _dataText
	format = formatOra(format, t)
	if _dataText is None:
		try:
			from Tools.HdsNumeData import dataText as _dataText
		except Exception:
			return strftime(format, t)
	if _dataText is not None:
		try:
			return _dataText(format, t)
		except Exception:
			pass
	return strftime(format, t)


def _ora(t):
	if ora12():
		return textOra("%H:%M", t)
	return "%02d:%02d" % (t.tm_hour, t.tm_min)


def _oraSecunde(t):
	if ora12():
		return textOra("%H:%M:%S", t)
	return "%2d:%02d:%02d" % (t.tm_hour, t.tm_min, t.tm_sec)


def _durata(fel, secunde):
	# AsLength, InMinutes and Timestamp as before (and with negative numbers); the new ones, empty on negative.
	if fel in ("AsLengthHours", "AsLengthSeconds") and secunde < 0:
		return ""
	if fel == "AsLength":
		return "%d:%02d" % (secunde // 60, secunde % 60)
	if fel == "AsLengthHours":
		return "%d:%02d" % (secunde // 3600, secunde // 60 % 60)
	if fel == "AsLengthSeconds":
		return "%d:%02d:%02d" % (secunde // 3600, secunde // 60 % 60, secunde % 60)
	if fel == "InMinutes":
		return "%d min" % (secunde // 60)
	return str(secunde)  # Timestamp


# words with date: strftime format (days and months translated by dataText).
FORMATE_DATA = {
	"Date": "%A %B %d, %Y",
	"DateNoDay": "%d %B %Y",
	"DateNoDayNoYear": "%d %B",
	"DateNoDayShortMonth": "%d %b %Y",
	"DateNoDayShortMonthNoYear": "%d %b",
	"DateNoYear": "%A %d %B",
	"DateShortDay": "%a %d %B %Y",
	"DateShortDayNoMonthNoYear": "%a %d",
	"DateShortDayShortMonth": "%a %d %b %Y",
	"DateShortDayShortMonthNoYear": "%a %d %b",
	"DateTime": "%A %d %B %Y %H:%M:%S",
	"DateTimeShortDayShortMonthNoSeconds": "%a %d %b %Y %H:%M",
	"DisplayDate": "%d %b",
	"DisplayDayDate": "%a %d %b",
	"Full": "%a %d %b %H:%M",
	"FullDate": "%a %d %B %Y",
	"LongDate": "%A %d %B",
	"LongFullDate": "%a %d %b %Y %H:%M",
	"ShortDate": "%a %d %b",
	"ShortFullDate": "%a %d %b %Y",
	"VFD": "%d.%m %H:%M",
	"VFD08": "%H:%M:%S",
	"VFD12": "%d.%m %H:%M",
	"VFD14": "%d.%m. %H:%M",
	"VFD18": "%a %d.%m %H:%M",
}
ORE = frozenset(("", "Default", "Display", "DisplayTime", "TimeShort", "TimeShortNoMeridiem"))
ORE_SECUNDE = frozenset(("WithSeconds", "Time", "TimeLong", "TimeNoMeridiem", "Mixed", "TimeMixed"))
DURATE = frozenset(("InMinutes", "AsLength", "AsLengthHours", "AsLengthSeconds", "Timestamp"))
IGNORATE = ("NoSpace", "Proportional", "Parse")

# PRF0212C: strftime codes that show seconds (or can show them: %c, %X, %r, %T, %s, %+); %E and %O are modifiers.
_CU_SECUNDE = re.compile(r"%[-_0^#]*[0-9]*[EO]?[SsTXcr+f]")


def _faraSecunde(cuvant):
	"""True when the word text depends only on the minute (times without seconds, dates, formats without second codes)."""
	fel, sir = cuvant
	if fel in DURATE or fel in ORE_SECUNDE:
		return False
	if fel == "Format":
		sir = sir or ""
	else:
		sir = FORMATE_DATA.get(fel, "")
	return not _CU_SECUNDE.search(sir)


def _analizeazaCeas(text):
	"""Plan without instance state, language, time zone or source."""
	separator = " - "
	cuvinte = []
	if text.startswith("Parse") and len(text) > 5:
		parti = text[6:].split(text[5])
	elif text.startswith("Format"):
		# The comma belongs to the format; only the semicolon separates formats.
		parti = text.split(";")
	else:
		parti = text.replace(",", ";").split(";")
	for p in (x.lstrip() for x in parti):
		if p.startswith("Format"):
			cuvinte.append(("Format", p[7:]))
		elif p.startswith("Separator"):
			separator = p[10:]
		elif p.strip() and not p.startswith(IGNORATE):
			cuvinte.append((p.strip(), None))
	if not cuvinte:
		cuvinte.append(("Default", None))
	return (tuple(cuvinte), separator, all(_faraSecunde(c) for c in cuvinte))


@lru_cache(maxsize=128)
def _planCeas(text):
	return _analizeazaCeas(text)


def _fus():
	return (_time.timezone, _time.altzone, _time.daylight)


_limba_ob = []


def _limba():
	"""menu language (day and month names): chosen language and current translation function (a catalog loaded again or changed
	without Components.Language, as in probes, changes the _ function); without Components.Language only the function."""
	try:
		import builtins
		traducere = getattr(builtins, "_", None)
	except Exception:
		traducere = None
	return (_limbaAleasa(), traducere)


def _limbaAleasa():
	# only if Components.Language is already loaded (in the interface it is, from startup): importing it from here would choose a language and
	# change the _ function (in probes, the catalog set by the probe).
	if not _limba_ob:
		import sys
		modul = sys.modules.get("Components.Language")
		if modul is None:
			return None
		_limba_ob.append(getattr(modul, "language", None))
	language = _limba_ob[0]
	if language is None:
		return None
	try:
		return language.getLanguage()
	except Exception:
		return None


class ClockToText(Converter, object):
	DEFAULT = 0
	WITH_SECONDS = 1
	IN_MINUTES = 2
	DATE = 3
	FORMAT = 4
	AS_LENGTH = 5
	TIMESTAMP = 6

	TIPURI = {"WithSeconds": WITH_SECONDS, "InMinutes": IN_MINUTES, "Date": DATE, "AsLength": AS_LENGTH, "Timestamp": TIMESTAMP}

	def __init__(self, type):
		Converter.__init__(self, type)
		self.fmt_string = ""
		text = (type or "").lstrip()
		# Double limit: at most 128 arguments of at most 512 characters.
		# Longer formats remain accepted, without being cached.
		cuvinte, self.separator, self._hdsLaMinut = _planCeas(text) if len(text) <= 512 else _analizeazaCeas(text)
		# The public list remains specific to each instance; only immutable tuples are common.
		self.cuvinte = list(cuvinte)
		primul, sir = self.cuvinte[0]
		if primul == "Format":
			self.type = self.FORMAT
			self.fmt_string = sir
		else:
			self.type = self.TIPURI.get(primul, self.DEFAULT)
		# PRF0212C: the text of a time without seconds changes only at the minute; it is redone only at another minute,
		# another time zone, another language or another 12-hour clock choice (TDN8, config.hds_time.ora_12; UNI0212C)
		# (on .129 three front display clocks did it every second: Clock.poll, HdsNumeData.dataText, a translated
		# day or month name and one strftime per code).
		self._hdsCheie = None
		self._hdsText = ""

	def _text(self, cuvant, time):
		fel, sir = cuvant
		if fel in DURATE:
			return _durata(fel, time)
		t = localtime(time)
		if fel == "Format":
			spos = sir.find('%')
			if spos > 0:
				return str(sir[:spos] + dataText(sir[spos:], t))
			return dataText(sir, t)
		if fel in ORE_SECUNDE:
			return _oraSecunde(t)
		format = FORMATE_DATA.get(fel)
		if format is not None:
			return dataText(format, t)
		return _ora(t)

	@cached
	def getText(self):
		time = self.source.time
		if time is None:
			return ""
		if isinstance(time, tuple):
			# interval (start, end): each time with its word, the last word for the rest.
			n = len(self.cuvinte) - 1
			return self.separator.join(self._text(self.cuvinte[min(i, n)], x) for i, x in enumerate(time) if x is not None)
		if self._hdsLaMinut and isinstance(time, (int, float)):
			cheie = (int(time // 60), _fus(), _limba(), ora12())
			if cheie != self._hdsCheie:
				self._hdsText = self._text(self.cuvinte[0], time)
				self._hdsCheie = cheie
			return self._hdsText
		return self._text(self.cuvinte[0], time)

	text = property(getText)
