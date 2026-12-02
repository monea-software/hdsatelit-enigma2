# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Fragmentele se includ numai din Makefile.am de la radacina.
# decapsulatorul T2-MI (C): releul T2 il cauta in t2/bin/t2mi_decap; fara el merge pe t2/motor/t2mi.py
hds_lib_python_Hds_DabT2_t2_bin_AM_CFLAGS = -std=c99 -O2 -Wall -Wextra

hds_lib_python_Hds_DabT2_t2_bin_t2bindir = $(pkglibdir)/python/Hds/DabT2/t2/bin
hds_lib_python_Hds_DabT2_t2_bin_t2bin_PROGRAMS = lib/python/Hds/DabT2/t2/bin/t2mi_decap
lib_python_Hds_DabT2_t2_bin_t2mi_decap_SOURCES = lib/python/Hds/DabT2/t2/bin/t2mi_decap.c
lib_python_Hds_DabT2_t2_bin_t2mi_decap_CPPFLAGS = -I$(top_builddir)/lib/python/Hds/DabT2/t2/bin -I$(top_srcdir)/lib/python/Hds/DabT2/t2/bin $(hds_lib_python_Hds_DabT2_t2_bin_AM_CPPFLAGS)
lib_python_Hds_DabT2_t2_bin_t2mi_decap_CXXFLAGS = $(hds_lib_python_Hds_DabT2_t2_bin_AM_CXXFLAGS)
lib_python_Hds_DabT2_t2_bin_t2mi_decap_CFLAGS = $(hds_lib_python_Hds_DabT2_t2_bin_AM_CFLAGS)
