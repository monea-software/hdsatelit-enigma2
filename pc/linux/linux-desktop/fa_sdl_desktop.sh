#!/bin/bash
# PCP1312A 15.12: SDL pentru HD Satelit Linux din rootfs-ul HD Satelit OS. SDL-ul din rootfs (hdspc) are numai directfb/dummy/offscreen,
# deci pe un desktop enigma2 cadea („Could not initialize SDL: x11 not available”). Aici: SDL2 2.32.10 (aceeasi sursa ca in OE,
# ~/oe/arhiva-f/surse) construit in containerul hdsatelit/lnx1112a:1 (Ubuntu 24.04) cu x11 si wayland incarcate la nevoie (dlopen),
# fara kmsdrm/opengl/audio, cu joystick/haptic/hidapi pentru gamepaduri (enigma2 deseneaza cu randarea software, sunetul merge prin GStreamer), plus bibliotecile X11/xcb/wayland/
# xkbcommon din container (numai libc ramane a rootfs-ului). Iesirea: <dosar>/lib/*.so* si <dosar>/LICENTE.txt.
# Folosire (WSL): bash fa_sdl_desktop.sh <dosar-iesire>
set -euo pipefail
OUT=${1:?dosar}; SRC=${SDL_SRC:-$HOME/oe/arhiva-f/surse/SDL2-2.32.10.tar.gz}
rm -rf "$OUT"; mkdir -p "$OUT/lib" "$OUT/build"
cp "$SRC" "$OUT/build/sdl.tar.gz"
docker run --rm -u "$(id -u):$(id -g)" -v "$OUT:/o" -w /o/build hdsatelit/lnx1112a:1 bash -ec '
tar xf sdl.tar.gz; cd SDL2-2.32.10
CC=gcc-14 ./configure --prefix=/o/build/inst --disable-static --enable-video-x11 --enable-x11-shared --enable-video-wayland \
  --enable-wayland-shared --disable-libdecor --disable-video-kmsdrm --disable-video-opengl --disable-video-opengles --disable-video-vulkan \
  --disable-audio --disable-pulseaudio --disable-alsa --disable-pipewire --disable-jack --disable-sndio --disable-dbus --disable-ime \
  --disable-ibus --disable-fcitx --disable-sensor --disable-video-directfb >/o/build/configure.log 2>&1
make -j8 >/o/build/make.log 2>&1; make install >/o/build/install.log 2>&1
cp -P /o/build/inst/lib/libSDL2-2.0.so* /o/lib/
grep -E "X11|Wayland|KMSDRM" /o/build/SDL2-2.32.10/include/SDL_config.h > /o/build/sdl-config.txt || true
for b in libX11.so.6 libX11-xcb.so.1 libxcb.so.1 libXau.so.6 libXdmcp.so.6 libXext.so.6 libXcursor.so.1 libXrender.so.1 libXfixes.so.3 \
         libXi.so.6 libXrandr.so.2 libXss.so.1 libxkbcommon.so.0 libwayland-client.so.0 libwayland-cursor.so.0 libwayland-egl.so.1 libffi.so.8 \
         libbsd.so.0 libmd.so.0; do cp -L /usr/lib/x86_64-linux-gnu/$b /o/lib/ 2>/dev/null || cp -L /lib/x86_64-linux-gnu/$b /o/lib/; done
for f in /o/lib/*.so*; do ldd "$f" | grep "not found" && echo "LIPSA in $f"; done
dpkg -S /usr/lib/x86_64-linux-gnu/libX11.so.6 /usr/lib/x86_64-linux-gnu/libxcb.so.1 /usr/lib/x86_64-linux-gnu/libxkbcommon.so.0 /usr/lib/x86_64-linux-gnu/libwayland-client.so.0 2>/dev/null | sed "s/:.*//" | sort -u > /o/build/pachete-ubuntu.txt || true
'
{ echo "HD Satelit Linux: SDL pentru desktop (usr/lib/hds/desktop)"; echo "- SDL2 2.32.10 (zlib), sursa: https://github.com/libsdl-org/SDL/releases/tag/release-2.32.10, construit cu: x11/wayland la nevoie, fara kmsdrm/opengl/audio";
  echo "- din Ubuntu 24.04 (sursele: https://packages.ubuntu.com/source/noble/<pachet>): libX11, libX11-xcb, libxcb, libXau, libXdmcp, libXext, libXcursor, libXrender, libXfixes, libXi, libXrandr, libXss (MIT/X11), libxkbcommon (MIT), libwayland-client/cursor/egl (MIT), libffi (MIT), libbsd (BSD/ISC), libmd (BSD/ISC)"; } > "$OUT/LICENTE.txt"
cat "$OUT/build/sdl-config.txt"; ls -la "$OUT/lib"
