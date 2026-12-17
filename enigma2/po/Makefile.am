# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Fragmentele se includ numai din Makefile.am de la radacina.
# Modificat de moneasoftware.com si hdsatelit.com, 2026
dist_noinst_SCRIPTS += po/xml2po.py

LANGS = ar bg ca cs da de el en es et fi fr fy hr hu is it ka lt lv nl no pl pt ro ru sv sk sl sq sr tr uk uz zh
# po/fonturi/<limba>.ttf (TRL1312A, 13.12.2026): literele unei limbi pe care fonturile imaginii nu le au (zh: Noto Sans SC,
# ka: Noto Sans Georgian, OFL 1.1, subset, facute cu unelte/fa_font_limba.py); se instaleaza langa catalog, ca HdsLimba.ttf
# (Components/HdsLimbaFont.py), deci intra in pachetul limbii
LANGMO = $(addprefix po/,$(LANGS:=.mo))
LANGPO = $(addprefix po/,$(LANGS:=.po))

EXTRA_DIST += $(LANGPO)

if UPDATE_PO
# the TRANSLATORS: allows putting translation comments before the to-be-translated line.
# _t: functia de traducere a modulelor care merg si fara enigma2 (probele de pe PC);
# N_: marcaj fara efect pentru textele din tabele, traduse abia la afisare.
# TRP1312A (13.12.2026): si invelisurile care dau textul mai departe la _ (_tr, _tradus, tradu ...), altfel textele lor
# lipseau din sablon si un msgmerge le muta la #~.
# 0.3.2: si Components/HdsSubtitrariInternet (cu surse/), descarcarea subtitrarilor, mutata din dosarul de plugin.
# 0.7.5: si lib/python/*/*/*.py (Components/Converter, Renderer, Sources, Addons), ca in enigma2 OE-Alliance: textele
# date prin _() in convertoare si renderere ajung si ele in enigma2.pot.
po/enigma2-py.pot: $(top_srcdir)/*.py $(top_srcdir)/lib/python/*/*.py $(top_srcdir)/lib/python/*/*/*.py $(top_srcdir)/lib/python/Hds/*/*.py $(top_srcdir)/lib/python/Plugins/*/*/*.py $(top_srcdir)/lib/python/Plugins/*/*/*/*.py $(top_srcdir)/lib/python/Components/HdsSubtitrariInternet/*.py $(top_srcdir)/lib/python/Components/HdsSubtitrariInternet/surse/*.py $(top_srcdir)/pluginuri-feed/*/*.py
	$(AM_V_at)$(MKDIR_P) $(@D)
	$(XGETTEXT) -L Python --from-code=UTF-8 --add-comments="TRANSLATORS:" --keyword=_t --keyword=N_ --keyword=traduce --keyword=tr --keyword=_tr --keyword=_tradus --keyword=tradu --keyword=_tFilm --keyword=_tr_dvbapi --keyword=_t_lipsa --keyword=_traducere --keyword=_tlTradus --keyword=_gettext --keyword=trInceput -d @PACKAGE_NAME@ -s -o $@ $^

po/enigma2-xml.pot: $(top_srcdir)/po/xml2po.py $(wildcard $(top_srcdir)/data/*.xml $(top_srcdir)/lib/python/Plugins/SystemPlugins/*/*.xml)
	$(AM_V_at)$(MKDIR_P) $(@D)
	$(PYTHON) $^ > $@

# Textele native ale caderii se traduc fara Python, din acelasi catalog ca meniurile.
po/enigma2-cpp.pot: $(top_srcdir)/main/bsod.cpp
	$(AM_V_at)$(MKDIR_P) $(@D)
	$(XGETTEXT) -L C++ --from-code=UTF-8 --keyword=hdsCrashText:1 -d @PACKAGE_NAME@ -s -o $@ $^

po/enigma2.pot: po/enigma2-py.pot po/enigma2-xml.pot po/enigma2-cpp.pot
	$(AM_V_at)$(MKDIR_P) $(@D)
	cat $^ | $(MSGUNIQ) --no-location -o $@ -

po/%.po: po/enigma2.pot
	$(AM_V_at)$(MKDIR_P) $(@D)
	if [ -f $@ ]; then  $(MSGMERGE) --backup=none --no-location -s -N -U $@ $< && touch $@;  else  $(MSGINIT) -l $@ -o $@ -i $< --no-translator;  fi
endif

po/%.mo: po/%.po
	$(AM_V_at)$(MKDIR_P) $(@D)
	$(MSGFMT) -o $@ $<

BUILT_SOURCES += $(LANGMO)
CLEANFILES += $(LANGMO) po/enigma2-py.pot po/enigma2-xml.pot po/enigma2-cpp.pot po/enigma2.pot

hds_po_dist_hook: $(LANGPO)

hds_po_install_data_local: $(LANGMO)
	for lang in $(LANGS); do  $(mkinstalldirs) $(DESTDIR)$(pkgdatadir)/po/$$lang/LC_MESSAGES;  $(INSTALL_DATA) po/$$lang.mo $(DESTDIR)$(pkgdatadir)/po/$$lang/LC_MESSAGES/@PACKAGE_NAME@.mo;  done
	for lang in $(LANGS); do  if [ -f $(top_srcdir)/po/fonturi/$$lang.ttf ]; then  $(INSTALL_DATA) $(top_srcdir)/po/fonturi/$$lang.ttf $(DESTDIR)$(pkgdatadir)/po/$$lang/HdsLimba.ttf;  $(INSTALL_DATA) $(top_srcdir)/po/fonturi/$$lang-OFL.txt $(DESTDIR)$(pkgdatadir)/po/$$lang/HdsLimba-OFL.txt;  fi;  done

hds_po_uninstall_local:
	for lang in $(LANGS); do  $(RM) $(DESTDIR)$(pkgdatadir)/po/$$lang/LC_MESSAGES/@PACKAGE_NAME@.mo $(DESTDIR)$(pkgdatadir)/po/$$lang/HdsLimba.ttf $(DESTDIR)$(pkgdatadir)/po/$$lang/HdsLimba-OFL.txt;  done
