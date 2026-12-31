#!/bin/bash
# PUB2112A 23.12.2026: HD Satelit Windows, a change in one or two C++ files: ~90 seconds instead of the whole make (30 minutes with the PC full). First
# pregateste_build_082.py, then, from PowerShell:  bash compileaza_rapid_windows.sh lib/dvb/libenigma_dvb_a-hdspcsession.o lib/dvb/libenigma_dvb.a
# only the objects given, their library, then the link: the whole make takes 30 minutes with the PC full
export PATH=/d/Programare/tools/win-build/pcp1312a/bin-fix:/ucrt64/bin:/usr/bin MSYSTEM=UCRT64
export HDS_WIN_IMAGE=/d/Programare/hdsatelit-image-pub2112a-pc HDS_WIN_BUILD=/d/Programare/tools/win-build/pcp1312a SWIG_LIB=/ucrt64/share/swig/4.5.1
cd $HDS_WIN_BUILD/e2; touch -c configure.ac aclocal.m4 configure; find . -name Makefile.in -exec touch {} +; touch -c config.status; touch -c Makefile
date +%T; nice make -o Makefile -o config.status -o configure -o Makefile.in -o aclocal.m4 "$@" 2>&1 | grep -E "error|CXX|AR" ; date +%T
nice bash /d/Programare/hdsatelit-unelte-pub2112a-pc/unelte/win/liga.sh; strip -o main/enigma2-strip.exe main/enigma2.exe; ls -la main/enigma2-strip.exe; date +%T
