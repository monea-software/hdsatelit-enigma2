#!/bin/bash
# WIN1112A: configure enigma2 pentru Windows in MSYS2 UCRT64 (rulat prin msys.sh). Copia de lucru: $HDS_RADACINA/tools/win-build/e2
I=${HDS_WIN_IMAGE:-/d/Programare/hdsatelit-image-win1112a}/win/include
export SWIG_LIB=/ucrt64/share/swig/4.5.1
cd ${HDS_WIN_BUILD:-/d/Programare/tools/win-build}/e2 && LIBSDL_LIBS="-lSDL2" LIBS="-lws2_32 -lsystre -liphlpapi -lole32 -luuid -lwinmm -lgdi32" ./configure CPPFLAGS="-I$I -include $I/hdswin.h -I/ucrt64/include/SDL2 -DSDL_MAIN_HANDLED" CXXFLAGS="-O1 -g0 -fpermissive -Wno-error" --with-libsdl=yes --with-boxtype=hdspc --with-gstreamer=yes
