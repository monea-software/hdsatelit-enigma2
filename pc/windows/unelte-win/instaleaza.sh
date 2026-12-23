#!/bin/bash
# WIN1112A: make install in dosarul de proba $HDS_RADACINA/tools/win-build/root (fara tinte C care nu sunt pentru Windows)
export SWIG_LIB=/ucrt64/share/swig/4.5.1
cd /d/Programare/tools/win-build/e2
touch -c configure.ac aclocal.m4 configure; find . -name Makefile.in -exec touch {} +; touch -c config.status; touch -c Makefile
rm -rf /d/Programare/tools/win-build/root
make -k -o Makefile -o config.status -o configure -o Makefile.in -o aclocal.m4 -o all-am -o all install-exec-am install-data-am DESTDIR=/d/Programare/tools/win-build/root LDFLAGS="$PWD/hdswin.o -Wl,--wrap=read -Wl,--wrap=write -Wl,--wrap=close -Wl,--wrap=open -ladvapi32" > /d/Programare/tools/win-build/install.log 2>&1
tail -3 /d/Programare/tools/win-build/install.log
