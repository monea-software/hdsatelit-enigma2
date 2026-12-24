#!/bin/bash
# LNX1112A: face hdsatelit_<versiune>_amd64.deb din ~/lnx1112a/out/opt/hdsatelit (versiunea = imageversion din pachet, 0.8.x).
# Instalat in /opt/hdsatelit, comanda /usr/bin/hdsatelit, intrare de meniu. Date in ~/.local/share/hdsatelit (nu in /opt).
set -eu
H=$HOME/lnx1112a; A=$H/${OUTD:-out}/opt/hdsatelit
VER=${1:-$(sed -n 's/^imageversion=//p' "$A/usr/share/hdsatelit/seed/etc/image-version")}
VER=${VER:-0.8.0}
D=$H/deb/hdsatelit_${VER}_amd64
rm -rf "$H/deb"; mkdir -p "$D/DEBIAN" "$D/opt" "$D/usr/bin" "$D/usr/share/applications"
cp -al "$A" "$D/opt/hdsatelit"
ln -s /opt/hdsatelit/bin/hdsatelit "$D/usr/bin/hdsatelit"
cp "$A/hdsatelit.desktop" "$D/usr/share/applications/hdsatelit.desktop"
# HSE1312A: HD Satelit Editor, cand adauga_editor.sh l-a pus in pachet (cere libOpenGL.so.0: libopengl0; si libEGL.so.1: libegl1, PCL2412A)
if [ -x "$A/bin/hdsatelit-editor" ]; then
  ln -s /opt/hdsatelit/bin/hdsatelit-editor "$D/usr/bin/hdsatelit-editor"
  cp "$A/hdsatelit-editor.desktop" "$D/usr/share/applications/hdsatelit-editor.desktop"
fi
mkdir -p "$D/usr/share/icons/hicolor/256x256/apps"; cp "$H/appimage/hdsatelit-256.png" "$D/usr/share/icons/hicolor/256x256/apps/hdsatelit.png" 2>/dev/null || true
DEPS=$(tr "\n" "," < "$A/usr/share/hdsatelit/deps.txt" | sed "s/,$//; s/,/, /g"); DEPS=${DEPS:-libc6}
[ -x "$A/bin/hdsatelit-editor" ] && DEPS="$DEPS, libopengl0, libegl1"
SZ=$(du -sk "$D" | cut -f1)
cat > "$D/DEBIAN/control" <<EOT
Package: hdsatelit
Version: $VER
Architecture: amd64
Maintainer: HD Satelit <contact@hdsatelit.com>
Installed-Size: $SZ
Depends: $DEPS
Recommends: pulseaudio | pipewire-pulse
Section: video
Priority: optional
Homepage: https://hdsatelit.com
Description: HD Satelit Linux
 Receptorul HD Satelit (Enigma2) ca program nativ pentru Linux de birou: meniuri, teme, pluginuri, IPTV, tunere DVB.
 Poarta cu ea Python-ul si bibliotecile; datele omului stau in ~/.local/share/hdsatelit.
EOT
cd "$H/deb" && fakeroot dpkg-deb -Zzstd -z3 --build "hdsatelit_${VER}_amd64" > /dev/null
ls -la "$H/deb"/*.deb
