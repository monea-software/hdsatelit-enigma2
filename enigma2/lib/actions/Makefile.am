# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Fragmentele se includ numai din Makefile.am de la radacina.
hds_lib_actions_AM_CPPFLAGS = -I$(top_builddir)  -I$(top_srcdir)  -I$(top_srcdir)/include  -include Python.h  -include $(top_builddir)/enigma2_config.h

EXTRA_DIST += lib/actions/parseactions.py

noinst_LIBRARIES += lib/actions/libenigma_actions.a

lib_actions_libenigma_actions_a_SOURCES = lib/actions/action.cpp

hds_lib_actions_actionsincludedir = $(pkgincludedir)/lib/actions
hds_lib_actions_actionsinclude_HEADERS = lib/actions/action.h

nodist_hds_lib_actions_actionsinclude_HEADERS = lib/actions/actionids.h

BUILT_SOURCES += lib/actions/actionids.h
CLEANFILES += lib/actions/actionids.h

lib/actions/actionids.h: $(top_srcdir)/lib/actions/parseactions.py $(top_srcdir)/lib/gui/*.h
	$(AM_V_GEN)$(PYTHON) $(top_srcdir)/lib/actions/parseactions.py include $(top_srcdir)/lib/gui/*.h > $@
	$(AM_V_at)$(PYTHON) $(top_srcdir)/lib/actions/parseactions.py parse $(top_srcdir)/lib/gui/*.h >> $@
lib_actions_libenigma_actions_a_CPPFLAGS = -I$(top_builddir)/lib/actions -I$(top_srcdir)/lib/actions $(hds_lib_actions_AM_CPPFLAGS)
lib_actions_libenigma_actions_a_CXXFLAGS = $(hds_lib_actions_AM_CXXFLAGS)
lib_actions_libenigma_actions_a_CFLAGS = $(hds_lib_actions_AM_CFLAGS)
