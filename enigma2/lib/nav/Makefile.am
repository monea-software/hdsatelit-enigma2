# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Fragmentele se includ numai din Makefile.am de la radacina.
hds_lib_nav_AM_CPPFLAGS = -I$(top_srcdir)  -I$(top_srcdir)/include  -include Python.h  -include $(top_builddir)/enigma2_config.h

noinst_LIBRARIES += lib/nav/libenigma_nav.a

lib_nav_libenigma_nav_a_SOURCES = lib/nav/core.cpp lib/nav/pcore.cpp

hds_lib_nav_navincludedir = $(pkgincludedir)/lib/nav
hds_lib_nav_navinclude_HEADERS = lib/nav/core.h lib/nav/pcore.h
lib_nav_libenigma_nav_a_CPPFLAGS = -I$(top_builddir)/lib/nav -I$(top_srcdir)/lib/nav $(hds_lib_nav_AM_CPPFLAGS)
lib_nav_libenigma_nav_a_CXXFLAGS = $(hds_lib_nav_AM_CXXFLAGS)
lib_nav_libenigma_nav_a_CFLAGS = $(hds_lib_nav_AM_CFLAGS)
