# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Fragmentele se includ numai din Makefile.am de la radacina.
# Modificat de moneasoftware.com si hdsatelit.com, 2026
hds_lib_service_AM_CPPFLAGS = -I$(top_srcdir)  -I$(top_srcdir)/include  -include Python.h  -include $(top_builddir)/enigma2_config.h

hds_lib_service_AM_CXXFLAGS = $(GSTREAMER_CFLAGS)

noinst_LIBRARIES += lib/service/libenigma_service.a

lib_service_libenigma_service_a_SOURCES = \
	lib/service/event.cpp lib/service/listboxservice.cpp lib/service/service.cpp lib/service/servicedvb.cpp lib/service/servicefcc.cpp \
	lib/service/hdsegalizator.cpp lib/service/hdsfluxhttp.cpp lib/service/hdsjurnalzap.cpp \
	lib/service/servicedvbrecord.cpp lib/service/servicedvbsoftdecoder.cpp lib/service/servicefs.cpp \
	lib/service/servicem2ts.cpp

hds_lib_service_serviceincludedir = $(pkgincludedir)/lib/service
hds_lib_service_serviceinclude_HEADERS = \
	lib/service/event.h lib/service/iservice.h lib/service/iservicescrambled.h lib/service/listboxservice.h \
	lib/service/service.h lib/service/servicedvb.h lib/service/servicefcc.h lib/service/hdsfccdriver.h lib/service/hdsegalizator.h \
	lib/service/hdssoftwarevideo.h lib/service/hdssoftwarevideomode.h lib/service/hdsfluxhttp.h \
	lib/service/hdsjurnalzap.h lib/service/hdsreleut2.h lib/service/hdssoftcsapornire.h \
	lib/service/hdsegalizator_dsp.h lib/service/hdsegalizator_flux.h lib/service/hdssubtitrareceas.h \
	lib/service/hdssubtitraresincron.h lib/service/servicedvbrecord.h lib/service/servicedvbsoftdecoder.h \
	lib/service/servicefs.h lib/service/servicem2ts.h

if HAVE_GSTREAMER
# Private plugin directory shared by playbin and the external GStreamer player.
hds_gstdir = $(libdir)/enigma2/gstreamer-1.0
hds_gst_LTLIBRARIES = lib/service/libgsthdshevc.la
lib_service_libgsthdshevc_la_SOURCES = lib/service/gsthdshevc.c
lib_service_libgsthdshevc_la_CFLAGS = $(GSTREAMER_CFLAGS)
lib_service_libgsthdshevc_la_LIBADD = $(GSTREAMER_LIBS)
lib_service_libgsthdshevc_la_LDFLAGS = -module -avoid-version

lib_service_libenigma_service_a_SOURCES += lib/service/hdssubimagini.cpp lib/service/servicemp3.cpp
hds_lib_service_serviceinclude_HEADERS += \
	lib/service/hdshttp.h lib/service/hdshttporigin.h lib/service/hdsnative.h lib/service/hdsradioonline.h lib/service/hdsfluxurma.h \
	lib/service/hdssubimagini.h lib/service/servicemp3.h lib/service/hdsvorbire.h
endif
lib_service_libenigma_service_a_CPPFLAGS = -I$(top_builddir)/lib/service -I$(top_srcdir)/lib/service $(hds_lib_service_AM_CPPFLAGS)
lib_service_libenigma_service_a_CXXFLAGS = $(hds_lib_service_AM_CXXFLAGS)
lib_service_libenigma_service_a_CFLAGS = $(hds_lib_service_AM_CFLAGS)
