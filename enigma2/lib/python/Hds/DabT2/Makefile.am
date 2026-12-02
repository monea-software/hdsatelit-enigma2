# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Fragmentele se includ numai din Makefile.am de la radacina.

hds_lib_python_Hds_DabT2_installdir = $(pkglibdir)/python/Hds/DabT2

# codul comun DAB+ / DVB-T2 (acelasi cu al pluginului pentru alte imagini) si imagine.py (pornirea din imagine)
hds_lib_python_Hds_DabT2_install_PYTHON = \
	lib/python/Hds/DabT2/__init__.py lib/python/Hds/DabT2/abertis.py lib/python/Hds/DabT2/aspect.py \
	lib/python/Hds/DabT2/bataie.py lib/python/Hds/DabT2/buchete.py lib/python/Hds/DabT2/captura.py \
	lib/python/Hds/DabT2/compat.py lib/python/Hds/DabT2/coordonator.py lib/python/Hds/DabT2/detector.py \
	lib/python/Hds/DabT2/ecrane.py lib/python/Hds/DabT2/fir.py lib/python/Hds/DabT2/fundal.py \
	lib/python/Hds/DabT2/imagine.py lib/python/Hds/DabT2/intrare.py lib/python/Hds/DabT2/jurnal.py \
	lib/python/Hds/DabT2/lamedb.py lib/python/Hds/DabT2/limba.py lib/python/Hds/DabT2/liste.py \
	lib/python/Hds/DabT2/marcaj.py lib/python/Hds/DabT2/nume.py lib/python/Hds/DabT2/pornire.py \
	lib/python/Hds/DabT2/proces.py lib/python/Hds/DabT2/profil.py lib/python/Hds/DabT2/receptie.py \
	lib/python/Hds/DabT2/releu_http.py lib/python/Hds/DabT2/radiouri30w.py lib/python/Hds/DabT2/scanare.py \
	lib/python/Hds/DabT2/server8001.py lib/python/Hds/DabT2/sesiuni8001.py lib/python/Hds/DabT2/straine.py \
	lib/python/Hds/DabT2/sunet_software.py lib/python/Hds/DabT2/surse.py lib/python/Hds/DabT2/text_dvb.py \
	lib/python/Hds/DabT2/tuner.py lib/python/Hds/DabT2/versiune.py

# releele (procese separate, pornite cu python3 <cale>) si listele de frecvente venite cu imaginea
hds_lib_python_Hds_DabT2_nested1dir = $(hds_lib_python_Hds_DabT2_installdir)/dab/motor
hds_lib_python_Hds_DabT2_nested1_PYTHON = \
	lib/python/Hds/DabT2/dab/motor/releu_dab.py lib/python/Hds/DabT2/dab/motor/dab_edi.py \
	lib/python/Hds/DabT2/dab/motor/eti.py lib/python/Hds/DabT2/dab/motor/pad.py
hds_lib_python_Hds_DabT2_nested2dir = $(hds_lib_python_Hds_DabT2_installdir)/t2/motor
hds_lib_python_Hds_DabT2_nested2_PYTHON = \
	lib/python/Hds/DabT2/t2/motor/releu_t2.py lib/python/Hds/DabT2/t2/motor/t2mi.py

hds_lib_python_Hds_DabT2_nested3dir = $(hds_lib_python_Hds_DabT2_installdir)/dab/date
dist_hds_lib_python_Hds_DabT2_nested3_DATA = lib/python/Hds/DabT2/dab/date/frecvente.json
hds_lib_python_Hds_DabT2_nested4dir = $(hds_lib_python_Hds_DabT2_installdir)/t2/date
dist_hds_lib_python_Hds_DabT2_nested4_DATA = \
	lib/python/Hds/DabT2/t2/date/frecvente.json lib/python/Hds/DabT2/t2/date/radio30w.json
