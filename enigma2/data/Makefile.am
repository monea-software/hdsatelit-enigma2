# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Fragmentele se includ numai din Makefile.am de la radacina.
# Modificat de moneasoftware.com si hdsatelit.com, 2026

# SoftCSA (lib/dvb/cahandler.h): semnul ca enigma2 serveste /tmp/.listen.camd.socket si ia cuvintele de control prin
# protocolul 3. Scriptul de pornire al modulelor de acces trece atunci singur pe pmt_mode = 6 si extended_cw_api = 1
# (si inapoi cand semnul lipseste); vine numai cu acest cod, deci pleaca singur cu o imagine fara SoftCSA.
# Pe toate receptoarele (HDS_SOFTCSA din configure.ac: orice masina, HiSilicon pe drumul lui, celelalte pe cel obisnuit);
# numai constructia de PC (nobox) ramane fara semn, deci acolo modulele raman pe drumul vechi (pmt_mode 0, /tmp/camd.socket).
hds_data_softcsadir = $(datadir)/hdsatelit
if HDS_SOFTCSA
dist_hds_data_softcsa_DATA = data/softcsa
else
EXTRA_DIST += data/softcsa
endif

# Afisajul propriu se instaleaza impreuna cu alegerea lui din skin.py.
hds_data_hdsdisplaydir = $(pkgdatadir)/HDSatelit/display
dist_hds_data_hdsdisplay_DATA = \
	$(top_srcdir)/HDSatelit/display/skin_display.xml $(top_srcdir)/HDSatelit/display/skin_display128.xml \
	$(top_srcdir)/HDSatelit/display/skin_display_dm7080.xml

hds_data_displaydir = $(pkgdatadir)/display
dist_hds_data_display_DATA = data/display/skin_display_hds_duo4k.xml

hds_data_notatesteridir = $(pkgdatadir)/nota-testeri
dist_hds_data_notatesteri_DATA = $(addprefix data/nota-testeri/,$(LANGS:=.json))

hds_data_pkgdatadir = $(pkgdatadir)
dist_hds_data_pkgdata_DATA = \
	data/black.mvi data/cablu-romania.json data/contributori.json data/defaultsatlists.xml \
	data/defaultwizard.xml data/dreampackagewizard.xml data/encoding.conf data/hds-baza-pornire.jsonl.gz \
	data/hds-cursor-mouse.png data/hds-protectie-sigla.png data/hds-drivere-pachete.json data/hds-intrari-profiluri.json \
	data/hds-hisi-s16.conf data/hds-locuri.tsv.gz data/hds-module-pachete.json data/hds-producatori-mac.txt.gz \
	data/hbbtv-aplicatii.json data/jurnal-versiuni.json data/keymap.xml data/menu.xml \
	data/multumiri-producatori.json data/multumiri-testeri.json data/nota-testeri.json \
	data/operatori-satelit.json data/prev.png data/radio.mvi data/rcpositions.xml data/setup.xml \
	data/skin_default.xml data/skin_rezerva.xml data/skin.xml data/telecomanda-viper.json data/telecomanda-viper.png \
	data/telecomanda-viper.svg data/terestru-romania.json data/tutorialwizard.xml data/unicable.xml

# catalogul Asistentei de la distanta (data/asistenta/catalog.json -> ${datadir}/enigma2/asistenta/catalog.json);
# nobase pastreaza subdosarul (Components/HdsAsistentaCatalog.py il citeste de acolo); pozele cardurilor din meniul
# „Aplicații” (Components/HdsAplicatii.DOSAR_POSTERE, pkgdatadir/hds-aplicatii/<id>.png)
hds_data_nested1dir = $(hds_data_pkgdatadir)/asistenta
dist_hds_data_nested1_DATA = data/asistenta/catalog.json
hds_data_nested2dir = $(hds_data_pkgdatadir)/vremea
dist_hds_data_nested2_DATA = \
	data/vremea/soare.png data/vremea/nori.png data/vremea/ploaie.png data/vremea/zapada.png \
	data/vremea/ceata.png data/vremea/furtuna.png data/vremea/noapte.png data/vremea/surse.json
hds_data_nested3dir = $(hds_data_pkgdatadir)/hds-aplicatii
dist_hds_data_nested3_DATA = \
	data/hds-aplicatii/dab.png data/hds-aplicatii/disney-plus.png data/hds-aplicatii/dvbi.png \
	data/hds-aplicatii/extensii.png data/hds-aplicatii/filme-seriale.png data/hds-aplicatii/fisiere.png \
	data/hds-aplicatii/foto.png data/hds-aplicatii/hbo-max.png data/hds-aplicatii/hdsatelit-browser.png \
	data/hds-aplicatii/hdsatelit.png data/hds-aplicatii/import.png data/hds-aplicatii/iptv.png \
	data/hds-aplicatii/legal-online-tv.png data/hds-aplicatii/media-center.png data/hds-aplicatii/muzica.png \
	data/hds-aplicatii/navigator-mic.png data/hds-aplicatii/navigator.png data/hds-aplicatii/netflix.png \
	data/hds-aplicatii/plugin.png data/hds-aplicatii/radio-online.png data/hds-aplicatii/satbase.png \
	data/hds-aplicatii/skyshowtime.png data/hds-aplicatii/stb.png data/hds-aplicatii/youtube.png

# Copia din pachet ramane disponibila pentru revenirea din galerie.
hds_data_sigleoriginaledir = $(pkgdatadir)/sigle-pornire
dist_hds_data_sigleoriginale_DATA = data/sigle-pornire/radio.mvi

# Dosarul temelor de afisaj (/usr/share/enigma2/display) pe orice receptor, si pe cele fara afisaj: pluginurile de teme
# (UserSkin, generateLCDskin) scriu acolo skin_LCD_<tema>.xml fara sa-l faca singure si cadeau la OK in setari (Vu+ Uno
# 4K SE, 0.7.7). FILES ${datadir}/enigma2 din reteta il ia; SystemInfo["LCDSKIN"] il vede.
hds_data_install_data_hook:
	python3 -I -B $(srcdir)/lib/python/Components/HdsJurnalVersiuniProces.py --index "$(DESTDIR)$(pkgdatadir)/jurnal-versiuni.json"
	$(MKDIR_P) $(DESTDIR)$(pkgdatadir)/display
if !HDS_ZGEMMA
	sed '/<map context="HdsZgemmaActions">/,/<\/map>/d' $(DESTDIR)$(pkgdatadir)/keymap.xml > $(DESTDIR)$(pkgdatadir)/keymap.xml.tmp
	mv $(DESTDIR)$(pkgdatadir)/keymap.xml.tmp $(DESTDIR)$(pkgdatadir)/keymap.xml
endif
# Keep the model-specific map in the same package for automatic recovery.
	$(MKDIR_P) $(DESTDIR)$(pkgdatadir)/keymap-original
	cp $(DESTDIR)$(pkgdatadir)/keymap.xml $(DESTDIR)$(pkgdatadir)/keymap-original/keymap.xml

dist_hds_data_pkgdata_DATA += \
	data/LICENSE.Unicode-3.0
