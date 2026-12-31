#!/bin/bash
# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# MSYS2 UCRT64: libdvbcsa 1.2.0, SSE2 (cerut de orice Windows x64).
set -euo pipefail
B=${1:?dosar constructie}
OUT=${2:?dosar DLL}
REV=6c459854e737f3149666b3f842fbbe6eca9551eb
mkdir -p "$B" "$OUT"
if [ ! -d "$B/libdvbcsa/.git" ]; then
  git clone https://github.com/oe-mirrors/libdvbcsa.git "$B/libdvbcsa"
fi
cd "$B/libdvbcsa"
test "$(git rev-parse HEAD)" = "$REV" || git checkout --detach "$REV"
if [ ! -f config.h ]; then
  autoreconf -fi
  ./configure --host=x86_64-w64-mingw32 --enable-sse2 --disable-static --enable-shared CFLAGS=-O2
fi
make -j8 libtool_flags=-no-undefined
# Version drawn from the library's generated header, exposed for the About screen.
cat > "$B/hds-csa-version.c" <<'EOF'
#include "config.h"
__declspec(dllexport) const char *hds_dvbcsa_version(void) { return PACKAGE_VERSION; }
EOF
gcc -shared -O2 -s -I. "$B/hds-csa-version.c" src/.libs/*.o -o "$OUT/libdvbcsa-1.dll" -static-libgcc -Wl,--export-all-symbols
make -C test check
mkdir -p "$OUT/../licente/libdvbcsa"
cp COPYING "$OUT/../licente/libdvbcsa/"
printf '%s\n' "libdvbcsa 1.2.0 (GPL-2.0-or-later)" \
  "https://github.com/oe-mirrors/libdvbcsa/tree/$REV" \
  "Windows x64: MSYS2 UCRT64, SSE2; compileaza_csa.sh" > "$OUT/../licente/libdvbcsa/SOURCE.txt"
cp "${BASH_SOURCE[0]}" "$OUT/../licente/libdvbcsa/compileaza_csa.sh"
