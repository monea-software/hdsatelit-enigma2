# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Fragmentele se includ numai din Makefile.am de la radacina.
# Modificat de moneasoftware.com si hdsatelit.com, 2026
hds_lib_driver_AM_CPPFLAGS = -I$(top_srcdir)  -I$(top_srcdir)/include  -include Python.h  -include $(top_builddir)/enigma2_config.h

hds_lib_driver_AM_CXXFLAGS = $(LIBSDL_CFLAGS)

noinst_LIBRARIES += lib/driver/libenigma_driver.a

lib_driver_libenigma_driver_a_SOURCES = \
	lib/driver/avswitch.cpp lib/driver/etimezone.cpp lib/driver/misc_options.cpp lib/driver/rc.cpp \
	lib/driver/rcconsole.cpp lib/driver/rcinput.cpp lib/driver/rcmapper.cpp lib/driver/rfmod.cpp

hds_lib_driver_driverincludedir = $(pkgincludedir)/lib/driver
hds_lib_driver_driverinclude_HEADERS = \
	lib/driver/avswitch.h lib/driver/etimezone.h lib/driver/hdsconsolacitire.h lib/driver/input_fake.h \
	lib/driver/misc_options.h lib/driver/rc.h lib/driver/rcconsole.h lib/driver/rcdbox.h \
	lib/driver/rcdreambox2.h lib/driver/rcinput.h lib/driver/rcmapper.h lib/driver/rfmod.h

if HAVE_LIBSDL
lib_driver_libenigma_driver_a_SOURCES += lib/driver/rcsdl.cpp lib/driver/rcsdl.h
endif
lib_driver_libenigma_driver_a_CPPFLAGS = -I$(top_builddir)/lib/driver -I$(top_srcdir)/lib/driver $(hds_lib_driver_AM_CPPFLAGS)
lib_driver_libenigma_driver_a_CXXFLAGS = $(hds_lib_driver_AM_CXXFLAGS)
lib_driver_libenigma_driver_a_CFLAGS = $(hds_lib_driver_AM_CFLAGS)

noinst_HEADERS += lib/driver/hdsentrari.h
noinst_HEADERS += lib/driver/hdstaste.h
