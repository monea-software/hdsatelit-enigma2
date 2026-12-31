#!/bin/bash
# WIN1112A: make -k in copia de compilare, jurnal in $HDS_RADACINA/tools/win-build/make-N.log
N=${1:-2}
sed -i "/^CXXFLAGS = /s/ -Werror / -Wno-format /" ${HDS_WIN_BUILD:-/d/Programare/tools/win-build}/e2/Makefile
export SWIG_LIB=/ucrt64/share/swig/4.5.1
cd ${HDS_WIN_BUILD:-/d/Programare/tools/win-build}/e2
touch -c configure.ac aclocal.m4 configure; find . -name Makefile.in -exec touch {} +; touch -c config.status; touch -c Makefile
make -k -j10 -o Makefile -o config.status -o configure -o Makefile.in -o aclocal.m4 > ${HDS_WIN_BUILD:-/d/Programare/tools/win-build}/make$N.log 2>&1
grep -c "error" ${HDS_WIN_BUILD:-/d/Programare/tools/win-build}/make$N.log
