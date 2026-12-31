#!/bin/bash
# HD Satelit Linux: probe AppImage pe masina CURATA (container gol): (1) varianta portabila de pe "stick" (date in
# HDSatelit.AppImage.home, pastrate intre doua porniri), (2) actualizare zsync de la 0.8.0 la 0.8.0-proba2 cu 0.8.0 ca sursa locala.
# Pregatire (o data): v1 = ~/lnx1112a/appimage-vechi/HDSatelit-0.8.0-x86_64.AppImage, noua = ~/lnx1112a/appimage/ (cu 0.8.0-proba2 + .zsync).
# Folosire: bash proba_appimage_curat.sh <imagine> <dosar-iesire>
IMG=${1:-ubuntu:24.04}; OUT=${2:-$HOME/lnx1112a/appimage-curat}; H=$HOME/lnx1112a; mkdir -p "$OUT"
docker run --rm -v "$H/appimage-vechi:/v1:ro" -v "$H/appimage:/v2:ro" -v "$OUT:/c" "$IMG" bash -c '
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq >/dev/null 2>&1; apt-get install -y -qq xvfb xdotool imagemagick zsync nginx-light libasound2t64 libx11-6 libxcb1 libwayland-client0 libwayland-cursor0 libwayland-egl1 libxkbcommon0 libgl1 libpulse0 libdrm2 libgbm1 libdbus-1-3 libudev1 >/dev/null 2>&1 || apt-get install -y -qq xvfb xdotool imagemagick zsync python3 libasound2 libx11-6 libxcb1 libwayland-client0 libwayland-cursor0 libwayland-egl1 libxkbcommon0 libgl1 libpulse0 libdrm2 libgbm1 libdbus-1-3 libudev1 >/dev/null 2>&1
echo "=== (1) portabil"
mkdir -p /stick; cp /v1/HDSatelit-0.8.0-x86_64.AppImage /stick/HDSatelit.AppImage; mkdir /stick/HDSatelit.AppImage.home
useradd -m u1; chown -R u1 /stick /c
su u1 -c "
Xvfb :99 -screen 0 1920x1080x24 >/dev/null 2>&1 & sleep 2; export DISPLAY=:99 SDL_VIDEODRIVER=x11 APPIMAGE_EXTRACT_AND_RUN=1
cd /stick; ./HDSatelit.AppImage > /c/portabil-1.log 2>&1 &
sleep 45; xdotool key Return; sleep 3; import -display :99 -window root /c/portabil-1.png
echo in-HOME: \$(ls ~/.local/share/hdsatelit 2>&1 | head -2)
echo pe-stick: \$(ls /stick/HDSatelit.AppImage.home/root/etc/enigma2 | head -3 | tr \"\n\" \" \")
touch /stick/HDSatelit.AppImage.home/root/etc/enigma2/marcaj-intre-porniri
sleep 1; pkill -x enigma2; sleep 3
./HDSatelit.AppImage > /c/portabil-2.log 2>&1 &
sleep 40; ls /stick/HDSatelit.AppImage.home/root/etc/enigma2/marcaj-intre-porniri && echo marcajul a ramas dupa a doua pornire
pkill -x enigma2"
echo "=== (2) zsync"
printf "events{}\nhttp{server{listen 8000; root /v2;}}\n" > /tmp/n.conf; nginx -c /tmp/n.conf -g "daemon on;" ; sleep 1; cd /tmp
cp /v1/HDSatelit-0.8.0-x86_64.AppImage /tmp/seed.AppImage
zsync -i /tmp/seed.AppImage -o /tmp/nou.AppImage http://127.0.0.1:8000/HDSatelit-latest-x86_64.AppImage.zsync 2>&1 | tail -6
sha256sum /tmp/nou.AppImage /v2/HDSatelit-latest-x86_64.AppImage | cut -c1-16,65-
ls -la /tmp/nou.AppImage /tmp/seed.AppImage | awk "{print \$5, \$9}"
' 2>&1 | tail -40
