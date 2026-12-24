#!/bin/bash
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Run inside MSYS2 UCRT64. Sources remain outside the image tree, unchanged.
set -euo pipefail
if [ "$#" -ne 3 ]; then
  echo 'compileaza_pluginuri.sh IMAGE OUTPUT EPGIMPORT_SOURCE_DIRECTORY' >&2
  exit 2
fi
image=$1
output=$2
source_dir=$3
mkdir -p "$output"
gcc -O2 -s -municode "$image/win/opkg/opkg.c" -lshell32 -o "$output/opkg.exe"
gcc -O2 -s -shared $(pkg-config --cflags python-3.14-embed) "$source_dir/dreamcrc.c" \
  $(pkg-config --libs python-3.14-embed) -o "$output/dreamcrc.pyd"
PYTHONPATH="$output" /ucrt64/bin/python.exe -c 'import dreamcrc; assert isinstance(dreamcrc.crc32(b"123456789", 0), int); print("dreamcrc: modul Windows încărcat")'
