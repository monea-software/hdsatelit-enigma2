#!/bin/bash
# LNX1112A: porneste pachetul intr-un Xvfb (container hdsatelit/lnx1112a:1), face o captura dupa $1 secunde in $2 (png)
# Taste optionale: $3 = "tasta:sec ..." (xdotool). Folosire: bash captura_xvfb.sh 30 /dosar/c.png "m:5 Down:2"
T=${1:-30}; OUT=${2:-$HOME/lnx1112a/captura.png}; TASTE=${3:-}
mkdir -p "$(dirname "$OUT")"; D=$(dirname "$OUT"); N=$(basename "$OUT")
docker run --rm -v "$HOME/lnx1112a/${OUTD:-out}:/out:ro" -v "$D:/c" -e T=$T -e N=$N -e TASTE="$TASTE" -e HDS_DATA=/tmp/d hdsatelit/lnx1112a:1 bash -c '
Xvfb :99 -screen 0 1920x1080x24 >/dev/null 2>&1 & sleep 2; export DISPLAY=:99 SDL_VIDEODRIVER=x11
/out/opt/hdsatelit/bin/hdsatelit > /c/run-xvfb.log 2>&1 &
sleep $T
for t in $TASTE; do k=${t%%:*}; s=${t##*:}; xdotool key $k; sleep $s; done
import -display :99 -window root /c/$N; pkill -f usr/bin/enigma2; sleep 1' 
