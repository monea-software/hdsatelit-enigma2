#!/bin/bash
# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Rebuild the native DASH plugin with a sliding-timeline seek correction.
# No changes to the shared MSYS2 installation. Run inside UCRT64.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
B=${1:?build directory required}
OUT=${2:?output DLL required}
VER=1.28.9
SHA=4a4e0b7bf84f868378c48f143a7ac3a98923b488a5b74f1a35ba46bc3c43f6b1
HOST_VER=$(pkg-config --modversion gstreamer-1.0)
BAD_PACKAGE=$(pacman -Q mingw-w64-ucrt-x86_64-gst-plugins-bad)
if [ "$HOST_VER" != "$VER" ] || [[ "$BAD_PACKAGE" != *" $VER-"* ]]; then
  echo "DASH build requires GStreamer and gst-plugins-bad $VER; found $HOST_VER / $BAD_PACKAGE" >&2
  exit 1
fi
mkdir -p "$B"
B=$(cd "$B" && pwd)
SIGN=$({ cat "$HERE/compileaza_dash.sh" "$HERE/gstreamer-dash-seek.patch" "$HERE/test_dash_seek.c";
  printf '%s\n' "$HOST_VER" "$BAD_PACKAGE"; gcc -dumpfullversion;
  sha256sum /ucrt64/bin/libgstadaptivedemux-1.0-0.dll /ucrt64/bin/libgsturidownloader-1.0-0.dll /ucrt64/bin/libgstisoff-1.0-0.dll;
} | sha256sum | cut -d' ' -f1)
if [ ! -f "$B/libgstdash.dll" ] || [ "$(cat "$B/semn.txt" 2>/dev/null || true)" != "$SIGN" ]; then
  ARCHIVE="$B/gst-plugins-bad-$VER.tar.xz"
  if [ ! -f "$ARCHIVE" ]; then
    curl --fail --location --retry 2 "https://gstreamer.freedesktop.org/src/gst-plugins-bad/gst-plugins-bad-$VER.tar.xz" -o "$ARCHIVE"
  fi
  echo "$SHA  $ARCHIVE" | sha256sum -c -
  tar -xf "$ARCHIVE" -C "$B"
  SRC="$B/gst-plugins-bad-$VER"
  patch --batch --forward -d "$SRC" -p1 < "$HERE/gstreamer-dash-seek.patch"
  (
    cd "$SRC"
    gcc -O0 -o "$B/test_dash_seek.exe" "$HERE/test_dash_seek.c" \
      $(find ext/dash -name '*.c' ! -name gstdashdemux.c ! -name gstdashsink.c ! -name gstplugin.c) \
      -Iext/dash -Igst-libs -I. -DGST_USE_UNSTABLE_API \
      $(pkg-config --cflags --libs gstreamer-1.0 gstreamer-base-1.0 gstreamer-tag-1.0 \
        gstreamer-net-1.0 gstreamer-pbutils-1.0 gio-2.0 libxml-2.0) -lgsturidownloader-1.0
    "$B/test_dash_seek.exe"
    gcc -O2 -shared -o "$B/libgstdash.dll" ext/dash/*.c -Igst-libs -I. \
      -DGST_USE_UNSTABLE_API -DVERSION=\"$VER\" -DPACKAGE=\"gst-plugins-bad\" \
      -DPACKAGE_NAME=\"GStreamer\" -DGST_PACKAGE_ORIGIN=\"https://gstreamer.freedesktop.org\" \
      -DGETTEXT_PACKAGE=\"gst-plugins-bad-1.0\" \
      $(pkg-config --cflags --libs gstreamer-1.0 gstreamer-base-1.0 gstreamer-tag-1.0 \
        gstreamer-net-1.0 gstreamer-pbutils-1.0 gio-2.0 libxml-2.0) \
      -lgstadaptivedemux-1.0 -lgsturidownloader-1.0 -lgstisoff-1.0
  )
  printf '%s\n' "$SIGN" > "$B/semn.txt"
fi
cp "$B/libgstdash.dll" "$OUT"
