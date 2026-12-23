# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsRadioSetari.py: radio screen settings (config.hds_radio) and the "radio screen is now visible" flag.
#
# The same choices and texts are used by the settings screen on the TV (Screens/HdsEcranRadio.py) and the web
# page (Plugins/Extensions/HdsWebControl/radio_web.py): the tables here are the only source.
#
# The file imports nothing from enigma2 on load: config.py is only retrieved in initConfig(), so that PC tests can provide
# their own config. The texts in the tables are marked with N_ (xgettext, --keyword=N_) and are translated upon use.
#
# ecran_radio_vizibil(): True while the radio window is shown on the TV. Other modules can read it (e.g., bar
# black screen messages) without importing the screen; only the radio window sets it. ecran_numai_sunet(): True
# while the radio window is shown on a TV channel that sends only audio (not on a radio station).
#
# Audio-only channels (0.7.5, a tester's request on IPTV): a TV channel (DVB or IPTV) without a video track, but with
# audio, is recognized by the black screen tracker (Components/HdsEcranNegru.py, verdict NUMAI_SUNET). The
# "numai_sunet" setting dictates what is seen then: radio screen, screen saver (Screens/ScreenSaver.py), or both (first
# radio screen, then, after the chosen time, the screen saver). The screen saver time is the OE-Alliance
# setting config.usage.screenSaverStartTimer (seconds; 0 = off), the same for all screen saver cases; here it
# appears as the "screen saver" row (element(): rows not in config.hds_radio).


def N_(text):
	"""Marker for xgettext, no effect: text is translated upon use."""
	return text


# (value, text); the order is the one on the screen.
VIZUALIZATOARE = (
	("oprit", N_("Oprit")),
	("bare", N_("Bare pe frecvențe")),
	("varfuri", N_("Bare cu vârfuri care cad încet")),
	("oglinda", N_("Spectru în oglindă")),
	("cerc", N_("Cerc")),
	("nivel", N_("Nivelul sunetului, stânga și dreapta")),
)
CULORI = (
	("skin", N_("Culorile ecranelor")),
	("clasic", N_("Clasice (verde, galben, roșu)")),
	("albastru", N_("Albastru")),
	("foc", N_("Foc")),
	("discret", N_("Discrete (gri)")),
)
# number of bars: at most as many bands of fs/64 as the audio has, on any format (27 to 20 kHz), so nothing invented.
BARE = (("12", "12"), ("16", "16"), ("24", "24"))
CADRE = (
	("10", N_("10 cadre pe secundă")),
	("15", N_("15 cadre pe secundă")),
	("20", N_("20 de cadre pe secundă")),
	("25", N_("25 de cadre pe secundă")),
)
ODIHNA = (
	("1", N_("După 1 minut fără taste")),       # 0.7.5 (ac.energ, forum 588 #2054)
	("5", N_("După 5 minute fără taste")),
	("10", N_("După 10 minute fără taste")),
	("15", N_("După 15 minute fără taste")),
	("30", N_("După 30 de minute fără taste")),
	("0", N_("Niciodată")),
)
EPG = (("1", "1"), ("2", "2"), ("3", "3"), ("4", "4"))
# what is seen on a TV channel that sends only audio.
NUMAI_SUNET = (
	("amandoua", N_("Ecranul radio, apoi protecția ecranului")),
	("radio", N_("Ecranul radio")),
	("protectie", N_("Protecția ecranului")),
)
# screen saver: after how many seconds without any key press (OE-Alliance setting values config.usage.screenSaverStartTimer).
PROTECTIE = (
	(0, N_("Niciodată")),
	(60, N_("După 1 minut fără taste")),
	(120, N_("După 2 minute fără taste")),
	(180, N_("După 3 minute fără taste")),
	(300, N_("După 5 minute fără taste")),
	(600, N_("După 10 minute fără taste")),
	(900, N_("După 15 minute fără taste")),
	(1200, N_("După 20 de minute fără taste")),
	(1800, N_("După 30 de minute fără taste")),
	(2700, N_("După 45 de minute fără taste")),
	(3600, N_("După o oră fără taste")),
)
PROTECTIE_IMPLICIT = 300
# what the screen saver shows (config.usage.screenSaverMode, OE-Alliance values: 0 black screen, 1 logo, 2 channel
# logo). Other types (e.g., clocks or images) are added here and in Screens/ScreenSaver.py (FELURI). 3
# (0.7.5, R075): the screensaver chosen in the Screensaver menu (Screens/HdsScreensaver.py, Components/HdsScreensavere.py:
# clock, weather, photos, sky...); choosing one from the menu or the /screensaver web page sets type 3, so
# the user performs a single step. Value above OE-Alliance ones, so plugins reading 0/1/2 are not confused.
PROTECTIE_FEL_ALES = 3
PROTECTIE_FEL = (
	(1, N_("Sigla HD Satelit")),
	(2, N_("Sigla canalului")),
	(0, N_("Ecran negru")),
	(PROTECTIE_FEL_ALES, N_("Screensaverul ales în meniul Screensaver")),
)
# rows not in config.hds_radio: (config section, OE-Alliance name).
EXTERNE = {"protectie": ("usage", "screenSaverStartTimer")}

IMPLICITE = {
	"ecran": True,
	"taste_colorate": False,
	"vizualizator": "varfuri",
	"culori": "skin",
	"bare": "24",
	"cadre": "20",
	"odihna": "10",
	"epg": "3",
	"imagini_dab": True,
	"bara_la_zap": False,
	"numai_sunet": "amandoua",
	"protectie": PROTECTIE_IMPLICIT,
}

ORDINE = ("ecran", "taste_colorate", "vizualizator", "culori", "bare", "cadre", "odihna", "epg", "imagini_dab",
	"bara_la_zap", "numai_sunet", "protectie")
DA_NU = ("ecran", "taste_colorate", "imagini_dab", "bara_la_zap")
ALEGERI = {
	"vizualizator": VIZUALIZATOARE,
	"culori": CULORI,
	"bare": BARE,
	"cadre": CADRE,
	"odihna": ODIHNA,
	"epg": EPG,
	"numai_sunet": NUMAI_SUNET,
	"protectie": PROTECTIE,
}

ETICHETE = {
	"ecran": N_("Ecranul radio pe tot ecranul"),
	"taste_colorate": N_("Coloured keys control the radio screen"),
	"vizualizator": N_("Vizualizatorul"),
	"culori": N_("Culorile"),
	"bare": N_("Numărul de bare"),
	"cadre": N_("Fluiditatea"),
	"odihna": N_("Ecranul de odihnă"),
	"epg": N_("Emisiunile următoare"),
	"imagini_dab": N_("Imaginile posturilor DAB"),
	"bara_la_zap": N_("Bara la schimbarea postului"),
	"numai_sunet": N_("La canalele numai cu sunet"),
	"protectie": N_("Protecția ecranului"),
}

# simple phrase first; technical explanation, if useful, after it.
DESCRIERI = {
	"ecran": N_("Când asculți un post de radio, ecranul arată numele postului, emisiunile, piesa, sunetul și semnalul. Cu Nu rămâne ecranul obișnuit."),
	"taste_colorate": N_("Cu Da, verde deschide egalizatorul, galben schimbă vizualizatorul și albastru paleta. Cu Nu, culorile păstrează comenzile comune de vizionare. Ecranul radio poate rămâne vizibil."),
	"vizualizator": N_("Cum se arată muzica pe ecran. Galben trece la următoarea numai dacă ai activat comenzile colorate ale radioului. Barele urmăresc sunetul adevărat al postului."),
	"culori": N_("Culorile barelor. Albastru trece la următoarele numai dacă ai activat comenzile colorate ale radioului. Alegerea skin folosește culorile meniurilor."),
	"bare": N_("Câte bare are vizualizatorul. Fiecare bară arată o parte din frecvențele sunetului. Barele se întind numai pe frecvențele pe care postul le transmite, deci pot fi mai puține."),
	"cadre": N_("De câte ori pe secundă se mișcă barele. Mai puține cadre încarcă mai puțin receptorul."),
	"odihna": N_("După atâtea minute fără nicio tastă rămân pe ecran doar numele postului, piesa și ceasul, care se mută încet, ca ecranul televizorului să nu se ardă. Orice tastă aduce ecranul întreg."),
	"epg": N_("Câte emisiuni următoare se arată sub emisiunea de acum, când postul transmite programul."),
	"imagini_dab": N_("Multe posturi DAB trimit imagini: sigla, coperta discului, știri. Cu Da, imaginea apare lângă bare cât timp postul o trimite, iar barele se îngustează. Cu Nu, barele ocupă tot locul. Textul postului se vede oricum."),
	"bara_la_zap": N_("Cu Da, la schimbarea postului de radio apare și bara obișnuită de jos. Ecranul radio are deja toate datele."),
	"numai_sunet": N_("Unele canale TV, mai ales pe internet, trimit numai sunet. În locul ecranului negru se vede ecranul radio, protecția ecranului sau amândouă: întâi ecranul radio, apoi, după timpul ales mai jos, protecția. Tastele rămân cele de la televizor."),
	"protectie": N_("După atâtea minute fără nicio tastă, pe ecranul întunecat rămâne numai o siglă care se mută, ca televizorul să nu se ardă. Merge la canalele numai cu sunet, la pauză și la posturile de radio fără ecranul radio. Prima tastă închide protecția și nu face altceva."),
}

# colored keys on the radio screen (Screens/HdsEcranRadio.py) and web page buttons: which setting switches to the
# next choice and what it is called on screen ("Visualization: Circle").
TASTE_ALEGERI = ("vizualizator", "culori")
TITLURI_ALEGERE = {
	"vizualizator": N_("Vizualizarea: %s"),
	"culori": N_("Culorile: %s"),
}


def urmatoarea(nume, valoare=None):
	"""Choice after `valoare` (default current) of setting `nume` ("viewer", "colors"), in order on
	screen, with return to start after last."""
	valori = [v for v, t in ALEGERI[nume]]
	if valoare is None:
		valoare = valoare_setare(nume)
	try:
		i = valori.index(valoare)
	except ValueError:
		return valori[0]
	return valori[(i + 1) % len(valori)]


def text_alegere(nume, valoare):
	"""Name of choice `valoare` of setting `nume`, untranslated (translated on use)."""
	for v, t in ALEGERI.get(nume, ()):
		if v == valoare:
			return t
	return valoare


_VIZIBIL = [False, False]


def ecran_radio_vizibil():
	"""True while the radio window is shown on the TV (and on an audio-only channel)."""
	return _VIZIBIL[0]


def ecran_numai_sunet():
	"""True while the radio window is shown on a TV channel that sends only audio."""
	return _VIZIBIL[0] and _VIZIBIL[1]


def pune_vizibil(da, numai_sunet=False):
	_VIZIBIL[0] = bool(da)
	_VIZIBIL[1] = bool(da) and bool(numai_sunet)


def initProtectie(config=None):
	"""OE-Alliance screen saver settings (config.usage.screenSaverStartTimer, screenSaverMoveTimer,
	screenSaverMode), with the same names and values as in enigma2 OE-Alliance, so plugins can find them. Set
	once (UsageConfig and initConfig); what already exists is not touched."""
	if config is None:
		from Components.config import config
	from Components.config import ConfigSelection, ConfigSubsection
	if "usage" not in config.content.items:
		config.usage = ConfigSubsection()
	u = config.usage
	if "screenSaverStartTimer" not in u.content.items:
		u.screenSaverStartTimer = ConfigSelection(default=PROTECTIE_IMPLICIT,
			choices=[(v, _tr(t)) for v, t in PROTECTIE])
	if "screenSaverMoveTimer" not in u.content.items:
		u.screenSaverMoveTimer = ConfigSelection(default=10,
			choices=[(x, _tr(N_("%d secunde")) % x) for x in range(5, 61, 5)])
	if "screenSaverMode" not in u.content.items:
		u.screenSaverMode = ConfigSelection(default=PROTECTIE_FEL_ALES, choices=[(v, _tr(t)) for v, t in PROTECTIE_FEL])
	return u


def element(nume, c=None):
	"""Config item of row `nume`: from config.hds_radio or, for EXTERNAL rows, from another section (screen
	protection is config.usage.screenSaverStartTimer, OE-Alliance name)."""
	if c is None:
		c = initConfig()
	if nume in EXTERNE:
		sectiune, cheie = EXTERNE[nume]
		radacina = _RADACINA[0]
		if radacina is None:
			from Components.config import config as radacina
		initProtectie(radacina)
		return getattr(getattr(radacina, sectiune), cheie)
	return getattr(c, nume)


# config root used by initConfig (PC tests provide a different one than Components.config.config).
_RADACINA = [None]


def initConfig(config=None):
	"""config.hds_radio; can be called any number of times. `config` is provided by PC tests."""
	if config is None:
		from Components.config import config
	_RADACINA[0] = config
	if "hds_radio" in config.content.items:
		return config.hds_radio
	from Components.config import ConfigSubsection, ConfigSelection, ConfigYesNo
	c = ConfigSubsection()
	config.hds_radio = c
	initProtectie(config)
	for nume in ORDINE:
		if nume in EXTERNE:
			continue
		if nume in DA_NU:
			setattr(c, nume, ConfigYesNo(default=IMPLICITE[nume]))
		else:
			# UsageConfig runs before language selection. Translate labels at display time.
			setattr(c, nume, ConfigSelection(choices=list(ALEGERI[nume]), default=IMPLICITE[nume]))
	try:
		c.imagini_dab.addNotifier(_semn_imagini_dab, initial_call=True, immediate_feedback=False)
	except Exception:
		pass
	return c


# satellite DAB relay (separate process, no config): with "DAB station images" set to No, it no longer collects images (MOT).
# Same name as releu_dab.FARA_IMAGINI and pad.FARA_IMAGINI.
FARA_IMAGINI_DAB = "/tmp/hds-dab-fara-imagini"


def _semn_imagini_dab(element):
	try:
		if element.value:
			import os
			if os.path.exists(FARA_IMAGINI_DAB):
				os.unlink(FARA_IMAGINI_DAB)
		else:
			open(FARA_IMAGINI_DAB, "wb").close()
	except (IOError, OSError):
		pass


def _tr(text):
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def valoare(nume):
	"""The value of a setting (with the default, if settings cannot be read)."""
	try:
		return element(nume).value
	except Exception:
		return IMPLICITE[nume]


valoare_setare = valoare


def ecran_pornit():
	return bool(valoare("ecran"))


def numar_cadre():
	try:
		return max(5, min(30, int(valoare("cadre"))))
	except (TypeError, ValueError):
		return 20


def numar_bare():
	try:
		n = int(valoare("bare"))
	except (TypeError, ValueError):
		n = 24
	return n if n in (12, 16, 24) else 24


def minute_odihna():
	"""0 = never."""
	try:
		return max(0, int(valoare("odihna")))
	except (TypeError, ValueError):
		return 10


def numar_epg():
	try:
		return max(1, min(4, int(valoare("epg"))))
	except (TypeError, ValueError):
		return 3


def numai_sunet_radio():
	"""On an audio-only channel, the radio screen is shown ("Radio screen" or "both" choice)."""
	return valoare("numai_sunet") in ("radio", "amandoua")


def numai_sunet_protectie():
	"""On an audio-only channel, the screen saver starts ("Screen saver" or "both" choice)."""
	return valoare("numai_sunet") in ("protectie", "amandoua")


def secunde_protectie():
	"""After how many seconds without keys the screen saver starts; 0 = never."""
	try:
		return max(0, int(valoare("protectie")))
	except (TypeError, ValueError):
		return PROTECTIE_IMPLICIT
