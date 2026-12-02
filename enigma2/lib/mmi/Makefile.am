# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Fragmentele se includ numai din Makefile.am de la radacina.
hds_lib_mmi_AM_CPPFLAGS = -I$(top_srcdir)  -I$(top_srcdir)/include  -include Python.h  -include $(top_builddir)/enigma2_config.h

noinst_LIBRARIES += lib/mmi/libenigma_mmi.a

lib_mmi_libenigma_mmi_a_SOURCES = lib/mmi/mmi_ui.cpp

hds_lib_mmi_mmiincludedir = $(pkgincludedir)/lib/mmi
hds_lib_mmi_mmiinclude_HEADERS = lib/mmi/mmi_ui.h
lib_mmi_libenigma_mmi_a_CPPFLAGS = -I$(top_builddir)/lib/mmi -I$(top_srcdir)/lib/mmi $(hds_lib_mmi_AM_CPPFLAGS)
lib_mmi_libenigma_mmi_a_CXXFLAGS = $(hds_lib_mmi_AM_CXXFLAGS)
lib_mmi_libenigma_mmi_a_CFLAGS = $(hds_lib_mmi_AM_CFLAGS)
