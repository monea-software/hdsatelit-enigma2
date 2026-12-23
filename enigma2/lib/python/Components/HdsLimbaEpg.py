# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsLimbaEpg.py: EPG language, as in OE-Alliance (0.7.4, forum 588 #1914).
#
# A channel can send the title and description of a program in multiple languages (Digi on Thor 0,8 degrees West: Romanian and
# Hungarian). The kernel (lib/service/event.cpp, eServiceEvent::parseFrom) chooses at each read from the remembered guide: guide
# language, then second language, then English, then the first language found. Until now the guide language was only the menu
# language (mytest.py); now:
# - "EPG language" (config.misc.hds_epg_limba): Automatic = menu language (as before), or a chosen language;
# - "Second EPG language" (config.misc.hds_epg_limba2): when the program has no text in the first; None = as before. Values
# are ISO 639 codes (both forms of the same language, e.g., "ron rum"), given to the kernel as is; Automatic gives the
# kernel the menu language ("ro_RO"), which it translates into codes (ISOtbl). The change is
# seen immediately in the guide, without a new scan: the kernel chooses the language at each read, from the received
# descriptions. The current program on the watched channel bar changes at the next update sent by the
# channel. Without translation: the text is the one sent by the channel. If a channel sends a program only in Hungarian, it
# remains in Hungarian (automatic EPG translation is in Components/HdsTraducereEpg.py,
# separate). In web: the same two rows, on the generic /settings?id=usage page (from
# data/setup.xml). The module imports nothing from enigma on load (PC probes: teste/test_limba_epg_sz_074.py).

# (ISO 639-2 codes, language name as in the menu language list, so already translated)
LIMBI = (
	("ron rum", "Romanian"),
	("hun", "Hungarian"),
	("eng", "English"),
	("deu ger", "German"),
	("fra fre", "French"),
	("ita", "Italian"),
	("spa esl", "Spanish"),
	("por", "Portuguese"),
	("nld dut", "Dutch"),
	("pol", "Polish"),
	("ces cze", "Czech"),
	("slk slo", "Slovakian"),
	("slv", "Slovenian"),
	("hrv scr", "Croatian"),
	("srp scc", "Serbian"),
	("bul", "Bulgarian"),
	("ell gre", "Greek"),
	("tur", "Turkish"),
	("rus", "Russian"),
	("ukr", "Ukrainian"),
	("ara", "Arabic"),
	("dan", "Danish"),
	("swe", "Swedish"),
	("nor", "Norwegian"),
	("fin", "Finnish"),
	("est", "Estonian"),
	("lav", "Latvian"),
	("lit", "Lithuanian"),
	("isl ice", "Icelandic"),
)
AUTOMAT = "auto"
NICIUNA = "---"  # as in OE-Alliance; the kernel takes it as "without second language"


def _t(text):
	try:
		import builtins
		return builtins._(text)
	except Exception:
		return text


def alegeri(prima=True):
	"""Setting rows: first language (with Automatic) or second (with None)."""
	limbi = [(cod, _t(nume)) for cod, nume in LIMBI]
	if prima:
		return [(AUTOMAT, _t("Automat (limba meniului)"))] + limbi
	return [(NICIUNA, _t("Niciuna"))] + limbi


def pentruNucleu(valoare, limba_meniului):
	"""What eServiceEvent.setEPGLanguage receives: menu language for Automatic (and for an unknown value), otherwise the codes."""
	if valoare == AUTOMAT or valoare not in [cod for cod, _n in LIMBI]:
		return limba_meniului
	return valoare


def initConfig():
	from Components.config import config, ConfigSelection
	if not hasattr(config.misc, "hds_epg_limba"):
		config.misc.hds_epg_limba = ConfigSelection(choices=alegeri(True), default=AUTOMAT)
		config.misc.hds_epg_limba2 = ConfigSelection(choices=alegeri(False), default=NICIUNA)
	return config.misc


def aplica(*_argumente):
	"""Setting languages, given to the kernel; called at startup, upon changing the menu language and settings."""
	from enigma import eServiceEvent
	from Components.Language import language
	s = initConfig()
	meniu = language.getLanguage()
	prima = pentruNucleu(s.hds_epg_limba.value, meniu)
	a_doua = s.hds_epg_limba2.value
	if not prima:
		# at startup, before the menu language is active (measured on the test receiver): the current kernel language remains until the
		# call from Language.addCallback
		return
	print("language set to", meniu, "- ghidul:", prima, "/", a_doua)
	eServiceEvent.setEPGLanguage(prima)
	# an enigma2 older than the image (library without second language): only the first
	if hasattr(eServiceEvent, "setEPGLanguageAlternative"):
		eServiceEvent.setEPGLanguageAlternative(a_doua)


def porneste():
	"""mytest.py: settings, applied now and at every change (of them and the menu language)."""
	from Components.Language import language
	s = initConfig()
	language.addCallback(aplica)
	s.hds_epg_limba.addNotifier(aplica, initial_call=False)
	s.hds_epg_limba2.addNotifier(aplica, initial_call=False)
	aplica()
