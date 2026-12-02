# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Fragmentele se includ numai din Makefile.am de la radacina.
hds_lib_components_AM_CPPFLAGS = -I$(top_srcdir)  -I$(top_srcdir)/include  -include Python.h  -include $(top_builddir)/enigma2_config.h

noinst_LIBRARIES += lib/components/libenigma_components.a

lib_components_libenigma_components_a_SOURCES = lib/components/file_eraser.cpp lib/components/scan.cpp

hds_lib_components_componentsincludedir = $(pkgincludedir)/lib/components
hds_lib_components_componentsinclude_HEADERS = lib/components/file_eraser.h lib/components/scan.h
lib_components_libenigma_components_a_CPPFLAGS = -I$(top_builddir)/lib/components -I$(top_srcdir)/lib/components $(hds_lib_components_AM_CPPFLAGS)
lib_components_libenigma_components_a_CXXFLAGS = $(hds_lib_components_AM_CXXFLAGS)
lib_components_libenigma_components_a_CFLAGS = $(hds_lib_components_AM_CFLAGS)
