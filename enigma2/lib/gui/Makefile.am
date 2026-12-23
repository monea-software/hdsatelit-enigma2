# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Fragmentele se includ numai din Makefile.am de la radacina.
# Modificat de moneasoftware.com si hdsatelit.com, 2026
hds_lib_gui_AM_CPPFLAGS = -I$(top_srcdir)  -I$(top_srcdir)/include  -include Python.h  -include $(top_builddir)/enigma2_config.h

noinst_LIBRARIES += lib/gui/libenigma_gui.a

lib_gui_libenigma_gui_a_SOURCES = \
	lib/gui/ebutton.cpp lib/gui/ecanvas.cpp lib/gui/ehdsteletext.cpp lib/gui/einput.cpp \
	lib/gui/einputnumber.cpp lib/gui/einputstring.cpp lib/gui/elabel.cpp lib/gui/elistbox.cpp \
	lib/gui/elistboxcontent.cpp lib/gui/epixmap.cpp lib/gui/epositiongauge.cpp lib/gui/eslider.cpp \
	lib/gui/esubtitle.cpp lib/gui/evideo.cpp lib/gui/ewidget.cpp lib/gui/ewidgetanimation.cpp \
	lib/gui/ewidgetdesktop.cpp lib/gui/ewindow.cpp lib/gui/ewindowstyle.cpp lib/gui/ewindowstyleskinned.cpp

hds_lib_gui_guiincludedir = $(pkgincludedir)/lib/gui
hds_lib_gui_guiinclude_HEADERS = \
	lib/gui/ebutton.h lib/gui/ecanvas.h lib/gui/ehdsteletext.h lib/gui/einput.h lib/gui/einputnumber.h \
	lib/gui/einputstring.h lib/gui/elabel.h lib/gui/elistbox.h lib/gui/elistboxcontent.h lib/gui/epixmap.h \
	lib/gui/epositiongauge.h lib/gui/eslider.h lib/gui/esubtitle.h lib/gui/evideo.h lib/gui/ewidget.h \
	lib/gui/ewidgetanimation.h lib/gui/ewidgetdesktop.h lib/gui/ewindow.h lib/gui/ewindowstyle.h \
	lib/gui/ewindowstyleskinned.h
lib_gui_libenigma_gui_a_CPPFLAGS = -I$(top_builddir)/lib/gui -I$(top_srcdir)/lib/gui $(hds_lib_gui_AM_CPPFLAGS)
lib_gui_libenigma_gui_a_CXXFLAGS = $(hds_lib_gui_AM_CXXFLAGS) $(LIBSDL_CFLAGS)
lib_gui_libenigma_gui_a_CFLAGS = $(hds_lib_gui_AM_CFLAGS)
