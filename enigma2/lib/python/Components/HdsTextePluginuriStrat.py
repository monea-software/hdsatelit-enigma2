# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Texts of our plugins built from the build layer (not this repository) that translate with the image
catalog (enigma2 _ function), without their own catalog.

xgettext (po/Makefile.am) reads only image files, so their texts would be missing from enigma2.pot and remain
untranslated. They stay here once, marked with N_, to enter the template and po/*.po. When a plugin below changes
a text, change it here too (test: teste/test_trp1312a_texte_strat.py compares with layer files).

  - enigma2-plugin-extensions-hdsavioane (meta-pluginuri-externe/recipes-pluginuri/hdsavioane/files: plugin.py, web.py,
    date.py), texts in English;
  - enigma2-plugin-extensions-hdsmediacenter (meta-local/recipes-local/hdsatelit-media-center/files/plugin.py).
"""


def N_(text):
	return text


HDSAVIOANE = (
	N_("Nearby aircraft"),
	N_("Public aircraft positions around the antenna location, from adsb.lol"),
	N_("Web page: /avioane"),
	N_("Green: refresh (cached for five minutes)"),
	N_("Refresh (cached for five minutes)"),
	N_("Data age: %s seconds"),
	N_("Press Green to load aircraft around the antenna location."),
	N_("Press Refresh to load aircraft around the antenna location."),
	N_("Loading aircraft..."),
	N_("Set the antenna location to see nearby aircraft."),
	N_("No aircraft with a recent position were reported within 50 km. Coverage varies by location."),
	N_("The aircraft data service could not be reached. Try again later."),
	N_("The public data service has reached its request limit. Try again later."),
	N_("The aircraft data service returned an invalid response."),
	N_("The receiver could not complete this request."),
)

HDSMEDIACENTER = (
	N_("Filme, muzică și poze de pe stick, disc sau din rețea, pe tot ecranul."),
	N_("Centrul media nu e instalat. Îl găsești în meniul Aplicații."),
	N_("Nu e loc pentru datele centrului media pe niciun mediu disponibil."),
	N_("Pe stickul sau discul conectat nu se poate scrie. Pune alt stick sau verifică discul și pornește din nou."),
	N_("Centrul media s-a oprit neașteptat (codul %s). Dacă se repetă, trimite jurnalul din asistență."),
)
