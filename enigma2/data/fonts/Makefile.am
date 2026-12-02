# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Fragmentele se includ numai din Makefile.am de la radacina.
# Modificat de moneasoftware.com si hdsatelit.com, 2026
hds_data_fonts_installdir = $(datadir)/fonts

# licentele stau langa fonturi (Atkinson Hyperlegible, Barlow, PT Sans: neschimbate, din google/fonts, OFL 1.1); „Console” e DejaVu Sans Mono Bold (are ă ș ț),
# tuxtxt.ttf (Bitstream Vera Sans Mono Bold 1.10, neschimbat) ramane pentru teletext, cu licenta Vera langa el
# enigma2icons.ttf: fontul nostru de pictograme cu codurile asteptate de temele si pluginurile OE-Alliance (alias "enigma2icons",
# inregistrat in skin_default.xml); desenele din Material Symbols (Apache 2.0), licenta langa el; refacut de
# unealta noastra font_pictograme/fa_font.py
dist_hds_data_fonts_install_DATA = \
	data/fonts/ae_AlMateen.ttf data/fonts/AtkinsonHyperlegible-Regular.ttf \
	data/fonts/AtkinsonHyperlegible-Bold.ttf data/fonts/AtkinsonHyperlegible-OFL.txt \
	data/fonts/Barlow-Regular.ttf data/fonts/Barlow-Bold.ttf data/fonts/BarlowSemiCondensed-Regular.ttf \
	data/fonts/Barlow-OFL.txt data/fonts/ae_AlMateen.license data/fonts/DejaVuSansMono-Bold.ttf \
	data/fonts/DejaVuSansMono-Bold.license data/fonts/enigma2icons.ttf data/fonts/enigma2icons.license \
	data/fonts/HdsRegular.ttf data/fonts/HdsBold.ttf data/fonts/HdsCond.ttf data/fonts/OFL.txt \
	data/fonts/PT_Sans-Web-Regular.ttf data/fonts/PT_Sans-Web-Bold.ttf \
	data/fonts/PT_Sans-Narrow-Web-Regular.ttf data/fonts/PT_Sans-OFL.txt data/fonts/tuxtxt.ttf \
	data/fonts/tuxtxt.license

# fallback.font: fontul de rezerva (al treilea, dupa fontul textului si Replacement), numai pentru simbolurile cerute de
# pluginuri (sageti, buline, barele de nivel U+2581-2587, chenare). Legatura spre DejaVu Sans Mono Bold, care le are (licenta langa el,
# DejaVuSansMono-Bold.license): niciun octet in plus. lib/gdi/font.cpp il incarca singur; pluginurile il cer pe nume.
# nmsbd.ttf: fontul implicit al pluginului LCD4linux (il au si imaginile OE-Alliance); fara el pluginul cade la primul
# desen si afisajul color ramane negru (Vu+ Duo2, asistenta din 24.11). Legatura spre PT Sans Bold, al nostru.
# (Comentariile stau inaintea regulii: un rand cu tab si # in regula opreste automake, "comment at start of rule is unportable".)
hds_data_fonts_install_data_hook:
	cd $(DESTDIR)$(hds_data_fonts_installdir) && rm -f fallback.font && ln -s DejaVuSansMono-Bold.ttf fallback.font
	cd $(DESTDIR)$(hds_data_fonts_installdir) && rm -f nmsbd.ttf && ln -s PT_Sans-Web-Bold.ttf nmsbd.ttf
