#!/bin/bash
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# MSYS2 /usr/bin gcc (x86_64-pc-cygwin), not UCRT/MinGW: the modules need POSIX.
# Usage: bash acces_windows_compileaza.sh PATCHED_SOURCES BUILD LIBDVBCSA_SOURCE MANIFEST
# No download, publication, embedded keys, receiver or external service.
set -euo pipefail
export PATH=/usr/bin:$PATH
export PKG_CONFIG_LIBDIR=/usr/lib/pkgconfig:/usr/share/pkgconfig
export PKG_CONFIG_PATH=
sources=$(realpath "$1")
build=$(realpath -m "$2")
csa=$(realpath "$3")
manifest=$(realpath "$4")
mkdir -p "$build/dependente/csa-obj" "$build/dependente/lib" "$build/dependente/include/dvbcsa"
cp "$csa/src/dvbcsa/dvbcsa.h" "$build/dependente/include/dvbcsa/"
# Same pinned libdvbcsa source as the Windows playback engine. Build against
# this runtime's C ABI; UCRT object files must not be linked into MSYS modules.
for unit in algo block key stream bs_algo bs_block bs_key bs_stream bs_transpose_block bs_transpose_stream; do
  gcc -O2 -DHAVE_CONFIG_H -I"$csa" -I"$csa/src" -c "$csa/src/dvbcsa_$unit.c" -o "$build/dependente/csa-obj/dvbcsa_$unit.o"
done
ar rcs "$build/dependente/libdvbcsa.a" "$build"/dependente/csa-obj/*.o
cp "$build/dependente/libdvbcsa.a" "$build/dependente/lib/libdvbcsa.a"
cp "$(dirname "$0")/acces_windows_compat.h" "$build/compat.h"
cd "$build"
for cam in ${HDS_MODULES:-oscam oscam-emu oscam-retuned oscam-smod ncam}; do
  src="$sources/$cam"
  chmod +x "$src/config.sh"
  # Archive preserves config.h and generated version headers from the audited
  # source. The manifest supplies identity when .git is intentionally absent.
  python - "$manifest" "$cam" > "cs-version-$cam.h" <<'PY'
import json, sys
row = next(r for r in json.load(open(sys.argv[1])) if r['modul'] == sys.argv[2])
print('#define CS_VERSION ' + json.dumps(row['versiune'].split('@')[0]))
print('#undef CS_GIT_COMMIT\n#define CS_GIT_COMMIT ' + json.dumps(row['source_commit'][:8]))
PY
  cmake -S "$src" -B "build-$cam" -DCYGWIN=1 -DWITH_SSL=1 -DHAVE_PCSC=1 -DHAVE_LIBUSB=0 -DCS_CONFDIR=./config \
    -DOPENSSL_INCLUDE_DIR=/usr/include -DOPENSSL_CRYPTO_LIBRARY=/usr/lib/libcrypto.dll.a -DOPENSSL_SSL_LIBRARY=/usr/lib/libssl.dll.a \
    -DHAVE_LIBDVBCSA=1 -DSTATIC_LIBDVBCSA=1 "-DLIBDVBCSADIR=$build/dependente" \
    "-DCMAKE_C_FLAGS=-Wno-error -I$build/dependente/include -include $build/compat.h -include $build/cs-version-$cam.h"
  cmake --build "build-$cam" -j "${HDS_JOBS:-6}"
done
