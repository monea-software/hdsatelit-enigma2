# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Fragmentele se includ numai din Makefile.am de la radacina.
hds_lib_dvb_ci_AM_CPPFLAGS = -I$(top_srcdir)  -I$(top_srcdir)/include  -include Python.h  -include $(top_builddir)/enigma2_config.h

noinst_LIBRARIES += lib/dvb_ci/libenigma_dvb_ci.a

# CI+ (aes_xcbc_mac, descrambler, dvbci_ccmgr*, host_ctrl, hlcmgr, cam_upgrade, app_mmi, operatorprofile): din
# sursele GPL enigma2 (OE-Alliance), commitul 29d951a6ec2e019680741efdad5ca7e7902b20e4; cer libcrypto (configure.ac)
lib_dvb_ci_libenigma_dvb_ci_a_SOURCES = \
	lib/dvb_ci/aes_xcbc_mac.cpp lib/dvb_ci/descrambler.cpp lib/dvb_ci/dvbci.cpp lib/dvb_ci/dvbci_app_mmi.cpp \
	lib/dvb_ci/dvbci_appmgr.cpp lib/dvb_ci/dvbci_cam_upgrade.cpp lib/dvb_ci/dvbci_camgr.cpp \
	lib/dvb_ci/dvbci_ccmgr.cpp lib/dvb_ci/dvbci_ccmgr_helper.cpp lib/dvb_ci/dvbci_datetimemgr.cpp \
	lib/dvb_ci/dvbci_hlcmgr.cpp lib/dvb_ci/dvbci_host_ctrl.cpp lib/dvb_ci/dvbci_mmi.cpp \
	lib/dvb_ci/dvbci_operatorprofile.cpp lib/dvb_ci/dvbci_resmgr.cpp lib/dvb_ci/dvbci_session.cpp \
	lib/dvb_ci/dvbci_ui.cpp

hds_lib_dvb_ci_dvbciincludedir = $(pkgincludedir)/lib/dvb_ci
hds_lib_dvb_ci_dvbciinclude_HEADERS = \
	lib/dvb_ci/aes_xcbc_mac.h lib/dvb_ci/descrambler.h lib/dvb_ci/dvbci.h lib/dvb_ci/dvbci_app_mmi.h \
	lib/dvb_ci/dvbci_appmgr.h lib/dvb_ci/dvbci_cam_upgrade.h lib/dvb_ci/dvbci_camgr.h \
	lib/dvb_ci/dvbci_ccmgr.h lib/dvb_ci/dvbci_ccmgr_helper.h lib/dvb_ci/dvbci_datetimemgr.h \
	lib/dvb_ci/dvbci_hds_compat.h lib/dvb_ci/dvbci_hlcmgr.h lib/dvb_ci/dvbci_host_ctrl.h \
	lib/dvb_ci/dvbci_mmi.h lib/dvb_ci/dvbci_operatorprofile.h lib/dvb_ci/dvbci_resmgr.h \
	lib/dvb_ci/dvbci_session.h lib/dvb_ci/dvbci_ui.h lib/dvb_ci/hdscica.h lib/dvb_ci/hdscicale.h \
	lib/dvb_ci/hdsdatetimeci.h lib/dvb_ci/hdstsmux.h
lib_dvb_ci_libenigma_dvb_ci_a_CPPFLAGS = -I$(top_builddir)/lib/dvb_ci -I$(top_srcdir)/lib/dvb_ci $(hds_lib_dvb_ci_AM_CPPFLAGS)
lib_dvb_ci_libenigma_dvb_ci_a_CXXFLAGS = $(hds_lib_dvb_ci_AM_CXXFLAGS)
lib_dvb_ci_libenigma_dvb_ci_a_CFLAGS = $(hds_lib_dvb_ci_AM_CFLAGS)
