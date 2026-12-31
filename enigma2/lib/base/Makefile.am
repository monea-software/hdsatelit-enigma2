# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Fragmentele se includ numai din Makefile.am de la radacina.
# Modificat de moneasoftware.com si hdsatelit.com, 2026
hds_lib_base_AM_CPPFLAGS = -I$(top_srcdir)  -I$(top_srcdir)/include  -include Python.h  -include $(top_builddir)/enigma2_config.h

noinst_LIBRARIES += lib/base/libenigma_base.a

# Modulele native OE-Alliance refera RTTI-ul clasei eAutoInit.
# Destructorul virtual este definit in init.cpp; restul nucleului pastreaza optiunile lui.
init.$(OBJEXT): CXXFLAGS += -frtti

lib_base_libenigma_base_a_SOURCES = \
	lib/base/buffer.cpp lib/base/connection.cpp lib/base/console.cpp lib/base/ebase.cpp lib/base/eenv.cpp \
	lib/base/eerror.cpp lib/base/elock.cpp lib/base/encoding.cpp lib/base/estring.cpp lib/base/etpm.cpp \
	lib/base/filepush.cpp lib/base/hdsjurnal.cpp lib/base/init.cpp lib/base/ioprio.cpp lib/base/message.cpp \
	lib/base/nconfig.cpp lib/base/rawfile.cpp lib/base/smartptr.cpp lib/base/thread.cpp

EXTRA_DIST += lib/base/eenv.cpp.in

hds_lib_base_baseincludedir = $(pkgincludedir)/lib/base
hds_lib_base_baseinclude_HEADERS = \
	lib/base/xmltree.h lib/base/buffer.h lib/base/console.h lib/base/ebase.h lib/base/eenv.h \
	lib/base/eerror.h lib/base/elock.h lib/base/encoding.h lib/base/eptrlist.h lib/base/estring.h \
	lib/base/etpm.h lib/base/filepush.h lib/base/hdscalculator.h lib/base/hdsdm920.h lib/base/hdsfinalredare.h lib/base/hdsfir.h lib/base/hdsjurnal.h lib/base/hdsstiva.h \
	lib/base/i18n.h lib/base/itssource.h lib/base/init.h lib/base/init_num.h lib/base/ioprio.h \
	lib/base/message.h lib/base/nconfig.h lib/base/object.h lib/base/rawfile.h lib/base/ringbuffer.h \
	lib/base/smartptr.h lib/base/thread.h
lib_base_libenigma_base_a_CPPFLAGS = -I$(top_builddir)/lib/base -I$(top_srcdir)/lib/base $(hds_lib_base_AM_CPPFLAGS)
lib_base_libenigma_base_a_CXXFLAGS = $(hds_lib_base_AM_CXXFLAGS)
lib_base_libenigma_base_a_CFLAGS = $(hds_lib_base_AM_CFLAGS)
