# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Fragmentele se includ numai din Makefile.am de la radacina.
# Modificat de moneasoftware.com si hdsatelit.com, 2026
hds_lib_python_Plugins_SystemPlugins_installdir = $(pkglibdir)/python/Plugins/SystemPlugins

# 0.2.6: EmulatorMouse scos din imagine: e numai pentru emulatorul de pe PC, care isi
# pune copia lui; pe receptor nu face nimic.
# 0.7.5: Satfinder = ecranul cautat de pluginurile de feeduri scrise pentru OE-Alliance (FuryBiss, LiveFeed etc.),
# fara rand in meniu; Gasire semnal al imaginii ramane Screens/Satfinder.py.

hds_lib_python_Plugins_SystemPlugins_install_PYTHON = lib/python/Plugins/SystemPlugins/__init__.py

# 0.7.1: pachetul subtire Videomode (numele cerute de pluginurile altor imagini: VideoHardware, video_hw, VideoSetup), FARA plugin.py.
# Nu e un plugin al imaginii, deci nu sta in SUBDIRS (lista pluginurilor imaginii); fisierele lui se pun de aici.
hds_lib_python_Plugins_SystemPlugins_videomodedir = $(pkglibdir)/python/Plugins/SystemPlugins/Videomode
hds_lib_python_Plugins_SystemPlugins_videomode_PYTHON = \
	lib/python/Plugins/SystemPlugins/Videomode/__init__.py \
	lib/python/Plugins/SystemPlugins/Videomode/VideoHardware.py \
	lib/python/Plugins/SystemPlugins/Videomode/VideoSetup.py
