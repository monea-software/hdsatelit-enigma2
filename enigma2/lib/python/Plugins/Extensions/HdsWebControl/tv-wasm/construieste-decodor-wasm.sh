#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
#
# construieste-decodor-wasm.sh: builds the wasm decoder for the "TV in browser" page (hdsdec.js + hdsdec.wasm, next to this
# file in the image). OpenEmbedded lacks emscripten, so files stay pre-built in the repository; the script rebuilds
# them anytime from the same sources:
#   - FFmpeg 8.1.3 (https://ffmpeg.org/releases/ffmpeg-8.1.3.tar.xz, sha256 verified below; .asc signature of
#     "FFmpeg release signing key", fingerprint FCF9 86EA 15E6 E293 A564 4F10 B432 2F04 D676 58D8), only libavcodec and
#     libavutil, LGPL-2.1-or-later: WITHOUT --enable-gpl, WITHOUT --enable-nonfree;
#   - decoders: mpeg1video, mpeg2video, mp2float, mp3float, ac3 (their patents have expired); without E-AC-3, H.264,
#     HEVC, AAC (only free variants);
#   - with HDS_DEC_EXTRA=h264,aac (default empty): and h264 and aac decoders, with their parsers, for browsers without
#     H.264 in MediaSource (Opera or Chromium on Linux without system codecs, browsers without MediaSource). Their code
#     is also LGPL-2.1-or-later (without --enable-gpl). THE DECODER IN THE IMAGE IS BUILT THIS WAY (decided on
#     15.11.2026, round-0013, WEB-STAGE): HDS_DEC_EXTRA=h264,aac bash construieste-decodor-wasm.sh. Page and receiver
#     work with both: finds what the decoder has from decodoare.txt (written here, next to hdsdec.wasm) and from dec_open;
#   - emscripten 6.0.9, official container emscripten/emsdk:6.0.9
#     (sha256:96617f27fe16421588241def73908fd348a7f9d260440ed0d00b36dcf7a063cc);
#   - our hdsdec.c bridge (next to this file). No
# threads (receiver page is http, so no SharedArrayBuffer), with wasm SIMD (-msimd128: Chrome 91+, Firefox
# 89+, Safari 16.4+). Building takes about a minute.
#
# Running (from WSL, with docker): bash construieste-decodor-wasm.sh [output folder]
#   with H.264 and AAC: HDS_DEC_EXTRA=h264,aac bash construieste-decodor-wasm.sh [output folder]
#   including LATM and E-AC-3: HDS_DEC_EXTRA=h264,aac,aac_latm,eac3 bash construieste-decodor-wasm.sh [output folder] FFmpeg
#   source: $WORK/ffmpeg-8.1.3.tar.xz (default WORK ~/mpeg2-wasm); downloads if the default output
#   is missing: $WORK/output At the
# end: sha256 of files and emscripten libraries linked in hdsdec.wasm (for the Licenses screen).
set -euo pipefail

AICI="$(cd "$(dirname "$0")" && pwd)"
LUCRU="${LUCRU:-$HOME/mpeg2-wasm}"
IESIRE="${1:-$LUCRU/iesire}"
FFV=8.1.3
FF_SHA256=7138d28c96d9d3e3af4ee3d8cad72741f8ffb40da90c1112235dea3ecd3178a3
IMAGINE=emscripten/emsdk:6.0.9@sha256:96617f27fe16421588241def73908fd348a7f9d260440ed0d00b36dcf7a063cc
DEC="mpeg1video,mpeg2video,mp2float,mp3float,ac3"
PAR="mpegvideo,mpegaudio,ac3"
# decoders requested additionally (above): only the full list below, anything else is refused
case "${HDS_DEC_EXTRA:-}" in
	"") ;;
	h264,aac) DEC="$DEC,$HDS_DEC_EXTRA"; PAR="$PAR,$HDS_DEC_EXTRA" ;;
	h264,aac,aac_latm,eac3) DEC="$DEC,$HDS_DEC_EXTRA"; PAR="$PAR,h264,aac,aac_latm" ;;
	*) echo "HDS_DEC_EXTRA: gol, h264,aac sau h264,aac,aac_latm,eac3 (acum: $HDS_DEC_EXTRA)" >&2; exit 1 ;;
esac
B=b-imagine

mkdir -p "$LUCRU" "$IESIRE"
if [ ! -f "$LUCRU/ffmpeg-$FFV.tar.xz" ]; then
	curl -fL -o "$LUCRU/ffmpeg-$FFV.tar.xz" "https://ffmpeg.org/releases/ffmpeg-$FFV.tar.xz"
fi
echo "$FF_SHA256  $LUCRU/ffmpeg-$FFV.tar.xz" | sha256sum -c -
cp "$AICI/hdsdec.c" "$LUCRU/hdsdec.c"
rm -rf "$LUCRU/ffmpeg-$FFV"
tar -C "$LUCRU" -xf "$LUCRU/ffmpeg-$FFV.tar.xz"

cat > "$LUCRU/in-container-imagine.sh" <<EOF
set -euo pipefail
cd /w
rm -rf $B && mkdir $B && cd $B
emconfigure ../ffmpeg-$FFV/configure --target-os=none --arch=emscripten --enable-cross-compile \\
  --cc=emcc --cxx=em++ --ar=emar --ranlib=emranlib --nm=emnm \\
  --disable-x86asm --disable-inline-asm --disable-asm --disable-runtime-cpudetect --disable-autodetect \\
  --disable-doc --disable-stripping --disable-programs --disable-network --disable-pthreads --disable-debug \\
  --disable-everything --disable-avformat --disable-avfilter --disable-avdevice --disable-swscale --disable-swresample \\
  --enable-decoder=$DEC --enable-parser=$PAR \\
  --optflags="-O3" --extra-cflags="-msimd128" --extra-ldflags="-msimd128" > configure.log 2>&1
grep -E "^License:" configure.log || true
emmake make -j8 > make.log 2>&1
emcc -O3 -msimd128 -I. -I../ffmpeg-$FFV ../hdsdec.c libavcodec/libavcodec.a libavutil/libavutil.a -o hdsdec.js \\
  -sMODULARIZE=1 -sEXPORT_NAME=HdsDec -sENVIRONMENT=web,worker -sFILESYSTEM=0 \\
  -sALLOW_MEMORY_GROWTH=1 -sINITIAL_MEMORY=33554432 -sSTACK_SIZE=1048576 \\
  -sEXPORTED_FUNCTIONS=_dec_open,_dec_push,_dec_reset,_dec_close,_dec_erori,_malloc,_free \\
  -sEXPORTED_RUNTIME_METHODS=ccall,HEAPU8,HEAPU32,HEAPF32 -v > link.log 2>&1
grep wasm-ld link.log | tr ' ' '\n' | grep -E '^-l' | sort -u > biblioteci.txt
ls -la hdsdec.js hdsdec.wasm
EOF
docker run --rm -u "$(id -u):$(id -g)" -v "$LUCRU:/w" "$IMAGINE" nice -n 10 bash /w/in-container-imagine.sh
cp "$LUCRU/$B/hdsdec.js" "$LUCRU/$B/hdsdec.wasm" "$IESIRE/"
cp "$LUCRU/$B/biblioteci.txt" "$IESIRE/biblioteci-emscripten.txt"
# list of decoders from hdsdec.wasm, next to it in the image (receiver reads it: which channels work on the wasm player)
{ echo "# decodoarele din hdsdec.wasm (construieste-decodor-wasm.sh, FFmpeg $FFV)"; echo "$DEC" | tr ',' '\n'; } > "$IESIRE/decodoare.txt"
grep -E "^License:" "$LUCRU/$B/configure.log" > "$IESIRE/licenta-configure.txt" || true
echo "== iesirea: $IESIRE"
cat "$IESIRE/licenta-configure.txt"
echo "== bibliotecile emscripten legate:"
cat "$IESIRE/biblioteci-emscripten.txt"
echo "== decodoarele:"
cat "$IESIRE/decodoare.txt"
sha256sum "$IESIRE/hdsdec.js" "$IESIRE/hdsdec.wasm"
ls -la "$IESIRE"
