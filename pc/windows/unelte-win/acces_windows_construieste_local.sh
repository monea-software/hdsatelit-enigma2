#!/bin/bash
# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Folosire (MSYS2, mediul MSYS, nu UCRT64): MSYSTEM=MSYS bash -lc "bash acces_windows_construieste_local.sh [module]"
# FWL1312A: aceleasi optiuni ca ACR1212A/compileaza-module.sh, alt dosar de constructie si compat.h nou.
set -euo pipefail
export PATH=/usr/bin:$PATH
A=/d/Programare/hdsatelit-unelte/receptor/imagine-hdsatelit/lucru-sesiune/paralel-1111b/runda-0013/ACR1212A
B=/d/Programare/tools/win-build/fwl1312a
cp /d/Programare/hdsatelit-unelte-fwl1312a/unelte/win/acces_windows_compat.h $B/compat.h
cd $B
for cam in ${*:-oscam oscam-emu oscam-retuned oscam-smod ncam}; do
  src="$A/surse/$cam"
  cmake -S "$src" -B "build-$cam" -U FOUND_LIBDVBCSA -DCYGWIN=1 -DWITH_SSL=1 -DHAVE_PCSC=1 -DHAVE_LIBUSB=0 -DCS_CONFDIR=./config \
    -DHAVE_LIBDVBCSA=1 -DSTATIC_LIBDVBCSA=1 "-DLIBDVBCSADIR=$A/dependente" \
    "-DCMAKE_C_FLAGS=-Wno-error -I$A/dependente/include -include $B/compat.h -include $A/cs-version-$cam.h" > "configure-$cam.log" 2>&1
  cmake --build "build-$cam" -j 8 > "build-$cam.log" 2>&1 && echo "BUN $cam" || { echo "CAZUT $cam"; tail -20 "build-$cam.log"; }
done
