#!/bin/bash
# HD Satelit Linux: proba AppImage: (a) in WSLg (fereastra pe desktop) 40 s, (b) in Xvfb din container cu captura.
# Folosire: bash proba_appimage.sh [captura.png]. Date portabile: dosarul HDSatelit.AppImage.home de langa fisier.
H=$HOME/lnx1112a; AI=$H/appimage/HDSatelit-0.8.0-x86_64.AppImage; OUT=${1:-$H/appimage-captura.png}
OFF=$(readelf -S -W "$AI" 2>/dev/null | grep -F .upd_info | head -1); echo "upd_info: $(dd if=$AI bs=1 skip=$((0xe3910)) count=120 status=none | tr -d '\0')"
rm -rf "$AI.home"; mkdir -p "$AI.home"
echo "--- WSLg"; APPIMAGE_EXTRACT_AND_RUN=1 timeout 40 "$AI" > "$H/appimage-wslg.log" 2>&1; echo "rc=$?"; grep -c "gSDLDC" "$H/appimage-wslg.log"; ls "$AI.home/root/etc/enigma2" | head -3
echo "--- Xvfb"; D=$(dirname "$OUT"); N=$(basename "$OUT"); rm -rf "$AI.home"; mkdir -p "$AI.home"
docker run --rm -v "$H/appimage:/a" -v "$D:/c" -e N=$N hdsatelit/lnx1112a:1 bash -c '
Xvfb :99 -screen 0 1920x1080x24 >/dev/null 2>&1 & sleep 2; export DISPLAY=:99 SDL_VIDEODRIVER=x11 APPIMAGE_EXTRACT_AND_RUN=1
mkdir -p /tmp/p; cp /a/HDSatelit-0.8.0-x86_64.AppImage /tmp/p/; mkdir /tmp/p/HDSatelit-0.8.0-x86_64.AppImage.home
/tmp/p/HDSatelit-0.8.0-x86_64.AppImage > /c/appimage-xvfb.log 2>&1 &
sleep 45; xdotool key Return; sleep 3; import -display :99 -window root /c/$N; ls /tmp/p/HDSatelit-0.8.0-x86_64.AppImage.home/root/etc/enigma2 | head -3; pkill -f usr/bin/enigma2'
