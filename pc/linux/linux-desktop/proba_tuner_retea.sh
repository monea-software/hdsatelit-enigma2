#!/bin/bash
# LNX1112A: proba tunerului din retea (dvbfals) cu receptorul FALS (server_fals.py, TS sintetizat), pachetul in Xvfb.
# NU atinge niciun receptor adevarat (.122/.132 cer plugin instalat + PIN pe ecran: proba lor ramane pentru Eduard/coordonator).
# Iesire: captura + jurnale in D. Folosire: bash proba_tuner_retea.sh [dosar-iesire]
OUT=${1:-$HOME/lnx1112a/tuner}; R=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$OUT"
docker run --rm -v "$HOME/lnx1112a/out:/out:ro" -v "$R:/r:ro" -v "$OUT:/c" hdsatelit/lnx1112a:1 bash -c '
mkdir -p /tmp/hds /tmp/w; cd /tmp/w
ffmpeg -loglevel error -f lavfi -i testsrc=size=1280x720:rate=25 -f lavfi -i sine=frequency=440 -t 120 -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a mp2 -f mpegts test.ts
python3.13 /r/tuner-retea/pc/proba/server_fals.py --port 39815 --ts /tmp/w/test.ts --clienti /tmp/hds/clienti.json --pin-fisier /tmp/hds/pin > /c/server-fals.log 2>&1 &
sleep 3
python3.13 /r/emulator/receptoare/client_hdstr.py 127.0.0.1 39815 /tmp/hds/pin /tmp/hds/cheie.json > /c/imperechere.log 2>&1 || { echo imperechere esuata; cat /c/imperechere.log; }
chmod 600 /tmp/hds/cheie.json
Xvfb :99 -screen 0 1920x1080x24 >/dev/null 2>&1 & sleep 2; export DISPLAY=:99 SDL_VIDEODRIVER=x11
export HDS_DATA=/tmp/d HDS_TUNER=127.0.0.1:39815 HDS_TUNER_CHEIE_FISIER=/tmp/hds/cheie.json HDS_TUNER_SLOTURI=0,1 HDS_TUNER_JURNAL=/c/dvbfals.log
/out/opt/hdsatelit/bin/hdsatelit > /c/enigma2.log 2>&1 &
sleep 40; xdotool key Return; sleep 3
import -display :99 -window root /c/tuner.png; pkill -f usr/bin/enigma2; sleep 1'
grep -E "adapter|NimManager|frontend" "$OUT/enigma2.log" | head; tail -5 "$OUT/dvbfals.log" 2>/dev/null
