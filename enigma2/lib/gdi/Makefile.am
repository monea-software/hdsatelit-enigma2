# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Fragmentele se includ numai din Makefile.am de la radacina.
# Modificat de moneasoftware.com si hdsatelit.com, 2026
hds_lib_gdi_AM_CPPFLAGS = -I$(top_srcdir)  -I$(top_srcdir)/include  -include Python.h  -include $(top_builddir)/enigma2_config.h

hds_lib_gdi_AM_CXXFLAGS = $(LIBSDL_CFLAGS)

noinst_LIBRARIES += lib/gdi/libenigma_gdi.a

lib_gdi_libenigma_gdi_a_SOURCES = \
	lib/gdi/accel.cpp lib/gdi/bcm.cpp lib/gdi/compositing.cpp lib/gdi/desennetezit.cpp lib/gdi/emvi.cpp \
	lib/gdi/ecranpornire.cpp lib/gdi/epng.cpp lib/gdi/erect.cpp lib/gdi/fb.cpp lib/gdi/font.cpp \
	lib/gdi/font_arabic.cpp lib/gdi/gfont.cpp lib/gdi/glcddc.cpp lib/gdi/gmaindc.cpp lib/gdi/gpixmap.cpp \
	lib/gdi/grc.cpp lib/gdi/hdsanimatie.cpp lib/gdi/hdsgpu.cpp lib/gdi/lcd.cpp lib/gdi/mpeg2intra.cpp \
	lib/gdi/picexif.cpp lib/gdi/picload.cpp lib/gdi/region.cpp

hds_lib_gdi_gdiincludedir = $(pkgincludedir)/lib/gdi
hds_lib_gdi_gdiinclude_HEADERS = \
	lib/gdi/accel.h lib/gdi/compositing.h lib/gdi/desennetezit.h lib/gdi/emvi.h lib/gdi/ecranpornire.h \
	lib/gdi/epng.h lib/gdi/epoint.h lib/gdi/erect.h lib/gdi/esize.h lib/gdi/fb.h lib/gdi/font.h \
	lib/gdi/gfont.h lib/gdi/glcddc.h lib/gdi/gpixmap.h lib/gdi/grc.h lib/gdi/hdsanimatie.h lib/gdi/hdsgpu.h \
	lib/gdi/lcd.h lib/gdi/mpeg2intra.h lib/gdi/picexif.h lib/gdi/picload.h lib/gdi/region.h

if HAVE_LIBSDL
lib_gdi_libenigma_gdi_a_SOURCES += lib/gdi/sdl.cpp lib/gdi/sdl.h lib/gdi/hdsfereastrapc.h lib/gdi/hdsrectvideo.h
else
lib_gdi_libenigma_gdi_a_SOURCES += lib/gdi/gfbdc.cpp lib/gdi/gfbdc.h
endif
lib_gdi_libenigma_gdi_a_CPPFLAGS = -I$(top_builddir)/lib/gdi -I$(top_srcdir)/lib/gdi $(hds_lib_gdi_AM_CPPFLAGS)
lib_gdi_libenigma_gdi_a_CXXFLAGS = $(hds_lib_gdi_AM_CXXFLAGS)
lib_gdi_libenigma_gdi_a_CFLAGS = $(hds_lib_gdi_AM_CFLAGS)

hds_lib_gdi_gdiinclude_HEADERS += \
	lib/gdi/hdsfontbitmap.h
