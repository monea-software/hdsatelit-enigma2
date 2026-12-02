# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Fragmentele se includ numai din Makefile.am de la radacina.
# Modificat de moneasoftware.com si hdsatelit.com, 2026
hds_main_AM_CPPFLAGS = -I$(top_srcdir)  -I$(top_srcdir)/include  -include Python.h  -include $(top_builddir)/enigma2_config.h

hds_main_AM_CXXFLAGS = $(LIBSDL_CFLAGS)

bin_PROGRAMS += main/enigma2

main_enigma2_SOURCES = \
	main/bsod.cpp main/bsod.h main/enigma.cpp main/xmlgenerator.cpp main/xmlgenerator.h \
	main/version_info.cpp main/version_info.h main/version.h

EXTRA_DIST += \
	main/enigma-dvbtest.cpp main/enigma-gdi.cpp main/enigma-gui.cpp main/enigma-playlist.cpp \
	main/enigma-scan.cpp

main_enigma2_LDADD_WHOLE = $(top_builddir)/lib/actions/libenigma_actions.a  $(top_builddir)/lib/base/libenigma_base.a  $(top_builddir)/lib/components/libenigma_components.a  $(top_builddir)/lib/driver/libenigma_driver.a  $(top_builddir)/lib/mmi/libenigma_mmi.a  $(top_builddir)/lib/dvb/libenigma_dvb.a  $(top_builddir)/lib/dvb_ci/libenigma_dvb_ci.a  $(top_builddir)/lib/gdi/libenigma_gdi.a  $(top_builddir)/lib/gui/libenigma_gui.a  $(top_builddir)/lib/python/libenigma_python.a  $(top_builddir)/lib/nav/libenigma_nav.a  $(top_builddir)/lib/service/libenigma_service.a

main_enigma2_LDADD = @BASE_LIBS@  @LIBGIF_LIBS@  @LIBJPEG_LIBS@  @LIBSDL_LIBS@  @GSTREAMER_LIBS@  @PTHREAD_LIBS@  @LIBDL_LIBS@  @PYTHON_LDFLAGS@

main_enigma2_LDFLAGS = -Wl,--export-dynamic

if HAVE_GIT_DIR
hds_main_GIT_DIR = $(top_srcdir)/.git
hds_main_GIT = git --git-dir=$(hds_main_GIT_DIR)

# In executabil intra numai data comiterii si identificatorul ei scurt (versiunea aratata si jurnalul unei caderi).
# Numele ramurii git si etichetele depozitului nu intra: sunt nume interne ale depozitului, nu ale versiunii.
if HAVE_FAKE_GIT_DIR
ENIGMA2_COMMIT_DATE = `grep '^CommitDate:' $(hds_main_GIT_DIR)/last_commit_info | cut -d' ' -f2`
else
ENIGMA2_COMMIT_DATE = `$(hds_main_GIT) log --no-color -n 1 --pretty=format:%cd --date=short`
ENIGMA2_REV = `$(hds_main_GIT) rev-parse --short=10 HEAD`
endif
endif

BUILT_SOURCES += main/version-intermediate.h
.INTERMEDIATE: main/version-intermediate.h
.PHONY: main/version-intermediate.h
main/version-intermediate.h:
	$(AM_V_GEN)touch $@
	-$(AM_V_at)[ -n "$(ENIGMA2_COMMIT_DATE)" ] && echo "#define ENIGMA2_COMMIT_DATE \"$(ENIGMA2_COMMIT_DATE)\"" >> $@
	-$(AM_V_at)[ -n "$(ENIGMA2_REV)" ] && echo "#define ENIGMA2_REV \"$(ENIGMA2_REV)\"" >> $@
	$(AM_V_at)([ -f main/version.h ] && diff -q main/version.h $@ >/dev/null) || $(INSTALL_HEADER) $@ main/version.h

main/enigma2$(EXEEXT): $(main_enigma2_OBJECTS) $(main_enigma2_DEPENDENCIES) $(main_enigma2_LDADD_WHOLE)
	$(AM_V_CXXLD)$(CXXLD) $(hds_main_AM_CXXFLAGS) $(CXXFLAGS) $(AM_LDFLAGS) $(LDFLAGS) -o $@ $(main_enigma2_LDFLAGS) $(main_enigma2_OBJECTS)  -Wl,--whole-archive $(main_enigma2_LDADD_WHOLE) -Wl,--no-whole-archive $(main_enigma2_LDADD) $(LIBS)
main_enigma2_CPPFLAGS = -I$(top_builddir)/main -I$(top_srcdir)/main $(hds_main_AM_CPPFLAGS)
main_enigma2_CXXFLAGS = $(hds_main_AM_CXXFLAGS)
main_enigma2_CFLAGS = $(hds_main_AM_CFLAGS)
