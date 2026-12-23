# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Fragmentele se includ numai din Makefile.am de la radacina.
bin_SCRIPTS += \
	tools/enigma2.sh tools/hds-rezerva.sh tools/hds-rezerva-ecran.py tools/hds-raport.sh \
	tools/hds-actualizare-intrerupta.py tools/hds-wifi-reporneste.py tools/hds-proba-driver.py \
	tools/hds-migra-cai-fat.py tools/hds-proba-zap.py
lib_LTLIBRARIES += tools/libopen.la

tools_libopen_la_SOURCES = tools/libopen.c
tools_libopen_la_LIBADD = @LIBDL_LIBS@

# IPaudio+ starts and stops this player by its absolute path on every model.
sbin_PROGRAMS = tools/novalerffm
tools_novalerffm_SOURCES = tools/novalerffm.c
tools_novalerffm_CFLAGS = -std=gnu11 -Wall -Wextra -Werror=implicit-function-declaration

# hds-blindscan: cautarea oarba pe satelit, proces separat pornit la cerere de Components/HdsCautareOarba.py (ecranul
# Screens/ScanerOarba.py si pagina web /oarba). Sta in pachetul interfetei, ca t2mi_decap, ca sa ajunga pe receptor cu
# orice actualizare, pe orice masina, fara pachet separat in feed; pe placile pe care nu stie calea tunerului refuza
# singur (SONDA/EROARE) si nu atinge nimic. Biblioteca platformei o incarca la rulare (dlopen), deci legam numai libdl
# si firele.
bin_PROGRAMS += tools/hds-blindscan tools/hds-pornire-stick
tools_hds_pornire_stick_SOURCES = tools/hds-pornire-stick.c
tools_hds_pornire_stick_CFLAGS = -std=gnu11 -Wall -Wextra -Werror=implicit-function-declaration
tools_hds_blindscan_SOURCES = tools/hds-blindscan.c
tools_hds_blindscan_CFLAGS = -std=gnu11 -Wall -Wextra -Werror=implicit-function-declaration -pthread  -DHDS_BLINDSCAN_VERSIUNE='"$(VERSION)"'
tools_hds_blindscan_LDFLAGS = -pthread
tools_hds_blindscan_LDADD = @LIBDL_LIBS@

# NCI1812A: every start, stop and restart of an access module run by the image (HdsModuleAcces.argv_script, the short
# commands /usr/bin/oscam and /usr/bin/ncam, the rc links of softcam and cardserver moved by enigma2.sh --nivel3) goes
# through hds-cam-tranzitie: one module change at a time, for any module, and libhdsrezolvare in LD_PRELOAD of the module
# (its servers on IPv4 when IPv6 has no route). Both are in the interface package, so every model gets them with any update.
bin_PROGRAMS += tools/hds-cam-tranzitie
tools_hds_cam_tranzitie_SOURCES = tools/hds-cam-tranzitie.c
tools_hds_cam_tranzitie_CFLAGS = -std=gnu11 -Wall -Wextra -Werror=implicit-function-declaration \
	-DRESOLVER_LIB='"$(libdir)/libhdsrezolvare.so.0"'
lib_LTLIBRARIES += tools/libhdsrezolvare.la
tools_libhdsrezolvare_la_SOURCES = tools/hds-rezolvare-ipv4.c
tools_libhdsrezolvare_la_CFLAGS = -std=gnu11 -Wall -Wextra -Werror=implicit-function-declaration
tools_libhdsrezolvare_la_LIBADD = @LIBDL_LIBS@

# Aceste doua surse se instaleaza prin pachetul hdsatelit-nume-local.
# Pachetul detine deja initul; instalarea lui si aici ar dubla proprietarul.
EXTRA_DIST += \
	tools/enigma2.sh.in tools/hds-rezerva.sh.in tools/hds-raport.sh.in tools/hds-nume-local \
	tools/hds-nume-local.py
EXTRA_DIST += tools/verifica-copie-setari.py tools/copie-setari-exceptii.json
tools_libopen_la_CPPFLAGS = -I$(top_builddir)/tools -I$(top_srcdir)/tools $(hds_tools_AM_CPPFLAGS)
tools_libopen_la_CXXFLAGS = $(hds_tools_AM_CXXFLAGS)
tools_libopen_la_CFLAGS = $(hds_tools_AM_CFLAGS)
tools_hds_blindscan_CPPFLAGS = -I$(top_builddir)/tools -I$(top_srcdir)/tools $(hds_tools_AM_CPPFLAGS)
tools_hds_blindscan_CXXFLAGS = $(hds_tools_AM_CXXFLAGS)
tools_hds_pornire_stick_CPPFLAGS = -I$(top_builddir)/tools -I$(top_srcdir)/tools $(hds_tools_AM_CPPFLAGS)
tools_hds_pornire_stick_CXXFLAGS = $(hds_tools_AM_CXXFLAGS)
tools_hds_cam_tranzitie_CPPFLAGS = -I$(top_builddir)/tools -I$(top_srcdir)/tools $(hds_tools_AM_CPPFLAGS)
tools_libhdsrezolvare_la_CPPFLAGS = -I$(top_builddir)/tools -I$(top_srcdir)/tools $(hds_tools_AM_CPPFLAGS)
