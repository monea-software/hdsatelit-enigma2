#!/bin/bash
# WIN1112A/WIN1112C: compileaza stratul win/src/hdswin.cpp si portul dvbfals (win/src/dvb/*.c) si leaga enigma2.exe
# (cu --wrap pe read/write/close/open, ca sa mearga si pe socket-uri si pe dispozitivele DVB virtuale)
export SWIG_LIB=/ucrt64/share/swig/4.5.1
cd ${HDS_WIN_BUILD:-/d/Programare/tools/win-build}/e2
H=${HDS_WIN_IMAGE:-/d/Programare/hdsatelit-image-win1112a}/win
g++ -O1 -g0 -fpermissive -w -I$H/include -include $H/include/hdswin.h -c $H/src/hdswin.cpp -o hdswin.o || exit 1
D=$H/src/dvb; DVB_OBJ=""
for f in hdsdvb hdsdvb_comp decodor_gol legatura json sha256; do
  gcc -std=gnu11 -O1 -g0 -w -I$H/include -I$D -include $H/include/hdswin.h -include $D/hdsdvb_win.h -include $D/hdsdvb_sock.h -c $D/$f.c -o dvb_$f.o || exit 1
  DVB_OBJ="$DVB_OBJ $PWD/dvb_$f.o"
done
touch -c configure.ac aclocal.m4 configure; find . -name Makefile.in -exec touch {} +; touch -c config.status; touch -c Makefile
rm -f main/enigma2.exe
make -o Makefile -o config.status -o configure -o Makefile.in -o aclocal.m4 main/enigma2.exe LIBS="$(sed -n 's/^LIBS = //p' Makefile) -lgdi32" LDFLAGS="$PWD/hdswin.o $DVB_OBJ -Wl,--wrap=read -Wl,--wrap=write -Wl,--wrap=close -Wl,--wrap=open -Wl,--wrap=rename -ladvapi32" > ${HDS_WIN_BUILD:-/d/Programare/tools/win-build}/liga.log 2>&1
tail -3 ${HDS_WIN_BUILD:-/d/Programare/tools/win-build}/liga.log; grep -c "undefined reference" ${HDS_WIN_BUILD:-/d/Programare/tools/win-build}/liga.log
