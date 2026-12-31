#!/bin/bash
# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Test nativ: motorul real, protocolul local real, modul de proba sintetic.
set -euo pipefail
W=${HDS_WIN_IMAGE:?}
B=${HDS_WIN_BUILD:?}
T=$(cd "$(dirname "$0")" && pwd)
cd "$B/e2"
g++ -std=gnu++17 -O2 -fpermissive -DDEBUG=1 -I. -Iinclude -I"$W/win/include" \
  -include "$W/win/include/hdswin.h" $(pkg-config --cflags sigc++-3.0) \
  "$W/lib/dvb/csaengine.cpp" "$W/lib/dvb/cwhandler.cpp" "$T/test_csa_windows.cpp" \
  hdswin.o dvb_*.o -Wl,--wrap=read -Wl,--wrap=write -Wl,--wrap=close -Wl,--wrap=open \
  -o "$B/test-csa.exe" -ldl -lpthread -lws2_32 -ladvapi32 -lsystre -liphlpapi -lole32 -luuid -lwinmm -lgdi32
cp "$B/csa-bin/libdvbcsa-1.dll" "$B/"
cd "$B"
/c/Users/adely/AppData/Local/Programs/Python/Python312/python.exe "$T/flux_csa_proba.py" "$(cygpath -w "$B/curat.ts")"
./test-csa.exe curat.ts
