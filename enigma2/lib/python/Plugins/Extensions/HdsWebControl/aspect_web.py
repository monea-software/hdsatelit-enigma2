# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# aspect_web.py: paginile web ale ecranelor de aspect si de informatii, adunate intr-un singur loc, ca plugin.py sa le
# lege cu doua bucle (rutele de sub /api si paginile de la radacina):
#   marime_text_web     /size-text        Meniu > Interfata si aspect > Marimea textului (Screens/FontSetup.py)
#   margini_web         /screen-margins      Meniu > Interfata si aspect > Marginile ecranului (Screens/OSDCalibration.py)
#   font_interfata_web  /font-interface     Meniu > Interfata si aspect > Fontul interfetei (Screens/HdsFontInterfata.py)
#   culori_web          /colours-skin        Setari skin > Culori pe roluri (pluginul skinului, HdsSkinSetari)
#   informatii_tabel_web /information        Informatii despre sistem ca tabele (inlocuieste ruta din informatii_web.py)
#   tema_tv_web         /theme-tv            Meniu > Interfata si aspect > Tema interfetei (Clasic / Pro, numai pe TV;
#                                           Screens/HdsTemaInterfata.py)
#   meniu_pagini_web    paginile intrarilor de meniu care se deschideau numai pe televizor (alimentarea, discurile,
#                                           jurnalele, reteaua, media, extensiile si celelalte; lista in modulul lui)
#   playlisturi_web     /playlists        listele de canale gata facute pentru playerele din casa (numai in web;
#                                           butonul din /channels)
#
# Fiecare modul are rute(baza, resource) -> ({nume: resursa /api}, {nume: resursa pagina}). Un modul care nu se poate
# incarca nu strica restul: se scrie in jurnal si paginile lui lipsesc.

MODULE = ("marime_text_web", "margini_web", "font_interfata_web", "culori_web", "informatii_tabel_web", "tema_tv_web",
	"meniu_pagini_web", "playlisturi_web", "vremea_web", "ci_web")


# Adresele se leaga fara importul paginilor la pornire.
AMANATE = {
	'marime_text_web': ((b'size-text', b'size-text-set'), (b'size-text',)),
	'margini_web': ((b'screen-margins', b'screen-margins-set'), (b'screen-margins',)),
	'font_interfata_web': ((b'font-interface', b'font-interface-set', b'font-interface-file'), (b'font-interface',)),
	'culori_web': ((b'colours-skin', b'colours-skin-set', b'colours-skin-custom', b'colours-skin-palette', b'colours-skin-restart'), (b'colours-skin',)),
	'informatii_tabel_web': ((b'information',), (b'information',)),
	'tema_tv_web': ((b'theme-tv', b'theme-tv-set', b'theme-tv-restart', b'theme-tv-photo', b'theme-tv-reload', b'theme-tv-resolution', b'theme-tv-background', b'theme-tv-background-select', b'theme-tv-background-photo'), (b'theme-tv',)),
	'playlisturi_web': ((b'playlists', b'playlists-m3u'), (b'playlists',)),
	'vremea_web': ((b'weather', b'weather-set', b'weather-cities'), (b'weather',)),
	'ci_web': ((b'ci', b'ci-command', b'ci-allocation', b'ci-choices'), (b'common-interface',)),
}


def rute(baza, resource):
	try:
		from .rute_amanate import rute as amanate
	except ImportError:
		from rute_amanate import rute as amanate
	api, pagini = {}, {}
	for nume in MODULE:
		try:
			if nume in AMANATE:
				chei, pag = AMANATE[nume]
				a, p = amanate(nume, chei, lambda m: m.rute(baza, resource), resource, pagini=pag)
			else:
				modul = __import__(__name__.rsplit(".", 1)[0] + "." + nume, fromlist=[nume]) if "." in __name__ else __import__(nume)
				a, p = modul.rute(baza, resource)
		except Exception as eroare:
			print("[HdsWebControl] %s nu s-a incarcat: %r" % (nume, eroare))
			continue
		api.update(a)
		pagini.update(p)
	return api, pagini
