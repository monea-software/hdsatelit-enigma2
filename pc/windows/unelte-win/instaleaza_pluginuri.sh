#!/bin/bash
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Integrate the package bridge into an already assembled Windows distribution.
set -euo pipefail
if [ "$#" -lt 2 ]; then
  echo 'instaleaza_pluginuri.sh IMAGE DIST [VERSION]' >&2
  exit 2
fi
image=$1
dist=$2
version=${3:-0.8.1}
program="$dist/versiuni/$version"
gcc -O2 -s -municode "$image/win/opkg/opkg.c" -lshell32 -o "$program/bin/opkg.exe"
for module in HdsOpkgWindows HdsPachete HdsExtensiiLucru Ipkg; do
  cp "$image/lib/python/Components/$module.py" "$program/usr/lib/enigma2/python/Components/"
done
cp "$image/win/python/sitecustomize.py" "$program/usr/lib/enigma2/python/"
echo 'Windows package manager installed.'
