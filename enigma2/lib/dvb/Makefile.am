# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Fragmentele se includ numai din Makefile.am de la radacina.
# Modificat de moneasoftware.com si hdsatelit.com, 2026

hds_lib_dvb_AM_CPPFLAGS = -I$(top_srcdir)  -I$(top_srcdir)/include  -include Python.h  -include $(top_builddir)/enigma2_config.h

noinst_LIBRARIES += lib/dvb/libenigma_dvb.a

lib_dvb_libenigma_dvb_a_SOURCES = \
	lib/dvb/cahandler.cpp lib/dvb/crc32.cpp lib/dvb/csaengine.cpp lib/dvb/csasession.cpp \
	lib/dvb/cwhandler.cpp lib/dvb/db.cpp lib/dvb/decoder.cpp lib/dvb/demux.cpp lib/dvb/dvb.cpp \
	lib/dvb/dvbtime.cpp lib/dvb/eit.cpp lib/dvb/epgcache.cpp lib/dvb/esection.cpp lib/dvb/frontend.cpp \
	lib/dvb/hdsait.cpp lib/dvb/hdsamlogicvideo.cpp lib/dvb/hdsfastscan.cpp lib/dvb/hdsfastscantabele.cpp lib/dvb/hdsjurnaldecodor.cpp \
	lib/dvb/hdsjurnaltuner.cpp lib/dvb/hdspazademux.cpp lib/dvb/hdsretea.cpp lib/dvb/hdsrotire.cpp \
	lib/dvb/hdsteletext.cpp lib/dvb/hdscoadasubtitrari.cpp lib/dvb/hdsspectru.cpp lib/dvb/hdsurmamotor.cpp lib/dvb/hdsvtuner.cpp \
	lib/dvb/metaparser.cpp lib/dvb/pesparse.cpp lib/dvb/pmt.cpp lib/dvb/pvrparse.cpp lib/dvb/radiotext.cpp \
	lib/dvb/rotor_calc.cpp lib/dvb/scan.cpp lib/dvb/sec.cpp lib/dvb/subtitle.cpp lib/dvb/teletext.cpp \
	lib/dvb/tstools.cpp lib/dvb/volume.cpp

hds_lib_dvb_dvbincludedir = $(pkgincludedir)/lib/dvb
hds_lib_dvb_dvbinclude_HEADERS = \
	lib/dvb/dvbapi_compat.h lib/dvb/cahandler.h lib/dvb/crc32.h lib/dvb/csaengine.h lib/dvb/csasession.h \
	lib/dvb/cwhandler.h lib/dvb/hdsdvbapistream.h lib/dvb/db.h lib/dvb/decoder.h lib/dvb/demux.h \
	lib/dvb/dvb.h lib/dvb/dvbtime.h lib/dvb/eit.h lib/dvb/epgcache.h lib/dvb/esection.h lib/dvb/frontend.h \
	lib/dvb/frontendparms.h lib/dvb/hdsait.h lib/dvb/hdshbbtvpermis.h lib/dvb/hdsatsc.h lib/dvb/hdsfastscan.h lib/dvb/hdsfastscantabele.h \
	lib/dvb/hdscalitate.h lib/dvb/hdscademux.h lib/dvb/hdscedare.h lib/dvb/hdscitirifrontend.h lib/dvb/hdsepgloc.h \
	lib/dvb/hdsepgpoarta.h lib/dvb/hdsfrecventaif.h lib/dvb/hdsgrad.h lib/dvb/hdslistetext.h lib/dvb/hdsjurnaldecodor.h \
	lib/dvb/hdsjurnaltuner.h lib/dvb/hdsmultistream.h lib/dvb/hdsmotorpozitie.h lib/dvb/hdst2mi.h \
	lib/dvb/hdspazademux.h lib/dvb/hdspazaphi.h lib/dvb/hdspazavideo.h lib/dvb/hdspozitiepauza.h lib/dvb/hdsretea.h \
	lib/dvb/hdsrotire.h lib/dvb/hdsscanreguli.h lib/dvb/hdsspectru.h lib/dvb/hdsspectru_tabele.h \
	lib/dvb/hdsstatdvb5.h lib/dvb/hdsteletext.h lib/dvb/hdsterestru.h lib/dvb/hdstipales.h \
	lib/dvb/hdsurmamotor.h lib/dvb/hdsunicable.h lib/dvb/hdsvct.h lib/dvb/hdsvideoevent.h lib/dvb/hdsvtuner.h lib/dvb/hdsvtunerflux.h lib/dvb/idemux.h \
	lib/dvb/idvb.h lib/dvb/isection.h lib/dvb/list.h lib/dvb/metaparser.h lib/dvb/pesparse.h lib/dvb/pmt.h \
	lib/dvb/pvrparse.h lib/dvb/radiotext.h lib/dvb/rotor_calc.h lib/dvb/scan.h lib/dvb/sec.h lib/dvb/specs.h \
	lib/dvb/subtitle.h lib/dvb/teletext.h lib/dvb/tstools.h lib/dvb/volume.h
if HDS_PCDEC
lib_dvb_libenigma_dvb_a_SOURCES += lib/dvb/hdspcsession.cpp lib/dvb/hdsdrmsink.cpp lib/dvb/hdsdrmsink.h
endif
lib_dvb_libenigma_dvb_a_CPPFLAGS = -I$(top_builddir)/lib/dvb -I$(top_srcdir)/lib/dvb $(hds_lib_dvb_AM_CPPFLAGS)
lib_dvb_libenigma_dvb_a_CXXFLAGS = $(hds_lib_dvb_AM_CXXFLAGS) $(LIBSDL_CFLAGS)
lib_dvb_libenigma_dvb_a_CFLAGS = $(hds_lib_dvb_AM_CFLAGS)

# Dreambox One si Two (HAVE_DREAMBOX_MESON): numerele si aritmetica decodorului meson64 (decoder.cpp, volume.cpp)
noinst_HEADERS += \
	lib/dvb/hdsdreammeson.h

# GT Media GT Combo si GTX Combo (HAVE_HDS_AMLOGIC): imaginea decodorului principal prin dispozitivul Amlogic de cadre
noinst_HEADERS += \
	lib/dvb/hdsamlogicframe.h lib/dvb/hdsamlogicvideo.h

hds_lib_dvb_dvbinclude_HEADERS += \
	lib/dvb/hdsfbclease.h lib/dvb/hdspcdecoder.h lib/dvb/hdspcsession.h

noinst_HEADERS += \
	lib/dvb/hdsdreamcadru.h lib/dvb/hdsvorbirets.h lib/dvb/hdscoadasubtitrari.h
