#!/bin/bash
# HD Satelit Linux: proba .deb pe o masina CURATA (container gol): instalare cu apt (dependentele vin de la distributie), pornire ca
# utilizator obisnuit in Xvfb, captura. Folosire: bash proba_deb_curat.sh <imagine: ubuntu:24.04|debian:trixie> <fisier.deb> <captura.png>
IMG=$1; DEB=$2; PNG=$3; mkdir -p "$(dirname "$PNG")"; D=$(dirname "$PNG"); N=$(basename "$PNG")
docker run --rm -v "$DEB:/pkg/hdsatelit.deb:ro" -v "$D:/c" -e N="$N" "$IMG" bash -c '
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq >/dev/null 2>&1
apt-get install -y -qq xvfb xdotool imagemagick >/dev/null 2>&1
apt-get install -y /pkg/hdsatelit.deb > /c/apt-install-$N.log 2>&1; echo "apt rc=$?"; tail -3 /c/apt-install-$N.log
which hdsatelit; ls /usr/share/applications/hdsatelit.desktop /usr/share/icons/hicolor/256x256/apps/hdsatelit.png
useradd -m u1; 
su u1 -c "
Xvfb :99 -screen 0 1920x1080x24 >/dev/null 2>&1 & sleep 2; export DISPLAY=:99 SDL_VIDEODRIVER=x11
hdsatelit > /c/run-$N.log 2>&1 &
sleep 45; xdotool key Return; sleep 3; import -display :99 -window root /c/$N; pkill -x enigma2
ls ~/.local/share/hdsatelit/root/etc/enigma2 | head -3"
grep -ciE "traceback|Fatal Python" /c/run-$N.log'
