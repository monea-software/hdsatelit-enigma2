#!/bin/bash
# construieste-netsurf.sh: pasii comuni de constructie ai navigatorului mic (netsurf-all 3.11, frontend-ul
# framebuffer cu suprafata noastra „linux”), chemati la fel din reteta OE (netsurf-fb_3.11.bb, do_compile si
# do_install) si din unealta fara bitbake (oe-build/netsurf-fb/fa-netsurf.sh). NSF0512A, 05.12.2026.
#
# Intrari (variabile de mediu):
#   S        arborele netsurf-all, cu peticele puse si hds-suprafata.c copiat in libnsfb/src/surface/
#   T        tripletul tintei (mipsel-oe-linux, arm-oe-linux-gnueabi, sh4-linux-musl, ...)
#   CCW      dosarul cu invelisul $T-gcc (compilatorul cu sysroot si steaguri, fara spatii in nume) si $T-ar, $T-strip
#   SR       sysroot-ul tintei (bibliotecile si fisierele .pc ale lui curl, openssl, png, jpeg, expat, freetype, webp)
#   LUCRU    dosar pentru jurnale si fisierele .pc rescrise
#   J        fire de compilare
#   BUILD_CC, BUILD_CFLAGS, BUILD_LDFLAGS   compilatorul gazdei (uneltele NetSurf: convert_image cere libpng, -lz)
#   OUT      (numai la pasul install) DESTDIR-ul
#   NSF_LDFLAGS_TINTA  (optional) obiecte/steaguri adaugate numai la legarea lui netsurf-fb
# Folosire: construieste-netsurf.sh compile | install
#
# De ce .pc-urile rescrise si nu PKG_CONFIG_SYSROOT_DIR: bibliotecile NetSurf se instaleaza intr-un prefix din arbore
# (inst-hds, cai absolute); cu sysroot-ul pus, pkg-config i-ar pune sysroot-ul in fata si lor. Asa, sysroot-ul apare
# o singura data, in fisierele copiate din $SR (prefix=/usr devine prefix=$SR/usr).
set -euo pipefail
PAS="${1:?compile sau install}"
: "${S:?}" "${T:?}" "${CCW:?}" "${SR:?}" "${LUCRU:?}"
J="${J:-4}"
BUILD_CC="${BUILD_CC:-gcc}"
TP="$S/inst-hds"
CC_T="$CCW/$T-gcc"

pas() { echo "=== $(date +%H:%M:%S) $*"; }

# optiunile NetSurf: frontend-ul framebuffer, suprafata „linux” (a noastra), fonturile din imagine prin freetype,
# fara video, rosprite, jpegxl si pdf; JavaScript (Duktape) construit, pornit din Choices sau de lansator
NSCFG=(TARGET=framebuffer PREFIX=/usr CC="$CC_T" BUILD_CC="$BUILD_CC"
  BUILD_CFLAGS="${BUILD_CFLAGS:-}" BUILD_LDFLAGS="${BUILD_LDFLAGS:-}" BUILD_LIBPNG_LDFLAGS="-lpng -lz -lm"
  NETSURF_FB_FRONTEND=linux NETSURF_FB_FONTLIB=freetype NETSURF_USE_ROSPRITE=NO NETSURF_USE_JPEGXL=NO
  NETSURF_USE_VIDEO=NO NETSURF_USE_HARU_PDF=NO NETSURF_USE_NSSVG=YES NETSURF_USE_DUKTAPE=YES
  NETSURF_FB_FONTPATH=/usr/share/fonts
  NETSURF_FB_FONT_SANS_SERIF=HdsRegular.ttf NETSURF_FB_FONT_SANS_SERIF_BOLD=HdsBold.ttf
  NETSURF_FB_FONT_SANS_SERIF_ITALIC=HdsRegular.ttf NETSURF_FB_FONT_SANS_SERIF_ITALIC_BOLD=HdsBold.ttf
  NETSURF_FB_FONT_SERIF=PT_Sans-Web-Regular.ttf NETSURF_FB_FONT_SERIF_BOLD=PT_Sans-Web-Bold.ttf
  NETSURF_FB_FONT_MONOSPACE=DejaVuSansMono-Bold.ttf NETSURF_FB_FONT_MONOSPACE_BOLD=DejaVuSansMono-Bold.ttf
  NETSURF_FB_FONT_CURSIVE=HdsRegular.ttf NETSURF_FB_FONT_FANTASY=HdsBold.ttf
  NETSURF_FB_RESPATH='$${HOME}/.netsurf/:/usr/share/netsurf'
  WARNFLAGS='-Wall -W -Wno-error' Q=)

pkgconfig_absolut() {
  local d="$LUCRU/pkgconfig" f
  rm -rf "$d"; mkdir -p "$d"
  for f in "$SR"/usr/lib/pkgconfig/*.pc "$SR"/usr/share/pkgconfig/*.pc; do
    [ -f "$f" ] || continue
    sed -E "s#^(prefix|exec_prefix|libdir|includedir|sharedlibdir)=/usr#\1=$SR/usr#" "$f" > "$d/$(basename "$f")"
  done
  export PKG_CONFIG_SYSROOT_DIR="" PKG_CONFIG_LIBDIR="$d" PKG_CONFIG_PATH="$TP/lib/pkgconfig"
}

if [ "$PAS" = compile ]; then
  mkdir -p "$LUCRU" "$TP/bin" "$TP/lib" "$TP/include"
  pkgconfig_absolut
  export PATH="$TP/bin:$PATH"
  pas "buildsystem, nsgenbind (gazda)"
  make -C "$S/buildsystem" install PREFIX="$TP" Q= >/dev/null
  # unealta gazdei: CFLAGS/LDFLAGS ale gazdei, nu cele ale tintei exportate de OE
  CFLAGS="${BUILD_CFLAGS:-}" LDFLAGS="${BUILD_LDFLAGS:-}" \
  make -C "$S/nsgenbind" install PREFIX="$TP" HOST=x86_64-linux-gnu BUILD=x86_64-linux-gnu CC="$BUILD_CC" Q= DESTDIR= \
    >"$LUCRU/nsgenbind.log" 2>&1 || { tail -30 "$LUCRU/nsgenbind.log"; exit 1; }
  for L in libnslog libwapcaplet libparserutils libcss libhubbub libdom libnsbmp libnsgif libnsutils libutf8proc \
           libnspsl libsvgtiny libnsfb; do
    pas "$L"
    # libnsfb: numai suprafetele ram si „linux” (a noastra); fara SDL/X/VNC/Wayland chiar daca sysroot-ul le are
    # (sysroot-ul SF8008 are SDL 1.2: binarul cerea libSDL-1.2.so.0, care lipseste pe ZGEMMA H8, masurat 05.12)
    make -C "$S/$L" install PREFIX="$TP" HOST="$T" BUILD=x86_64-linux-gnu CC="$CC_T" Q= DESTDIR= \
      NSFB_SDL_AVAILABLE=no NSFB_XCB_AVAILABLE=no NSFB_VNC_AVAILABLE=no NSFB_WLD_AVAILABLE=no \
      WARNFLAGS='-Wall -W -Wno-error' -j"$J" >"$LUCRU/$L.log" 2>&1 || { tail -30 "$LUCRU/$L.log"; exit 1; }
  done
  pas "netsurf (framebuffer)"
  # NSF_LDFLAGS_TINTA: obiecte sau steaguri numai pentru legarea binarului tintei (nu si a uneltelor gazdei)
  LDFLAGS="${LDFLAGS:-} ${NSF_LDFLAGS_TINTA:-}" make -C "$S/netsurf" "${NSCFG[@]}" -j"$J" >"$LUCRU/netsurf.log" 2>&1 || {
    grep -n "error:\|undefined reference" "$LUCRU/netsurf.log" | tail -30 || true; tail -20 "$LUCRU/netsurf.log"; exit 1; }
elif [ "$PAS" = install ]; then
  : "${OUT:?}"
  pkgconfig_absolut
  make -C "$S/netsurf" "${NSCFG[@]}" install DESTDIR="$OUT" >"$LUCRU/netsurf-install.log" 2>&1 || {
    tail -20 "$LUCRU/netsurf-install.log"; exit 1; }
else
  echo "pas necunoscut: $PAS"; exit 2
fi
