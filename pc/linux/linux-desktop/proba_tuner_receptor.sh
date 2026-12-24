#!/bin/bash
# HD Satelit Linux: proba tunerului din retea pe un receptor REAL cu pluginul HdsTunerRetea (imperecheat cu imperechere_receptor.py).
# Folosire: bash proba_tuner_receptor.sh <ip> <port> <fisier-cheie.json> <slot(uri)> [dosar-iesire]  (slot 1 = tunerul B, fara motor)
IP=$1; PORT=$2; KEY=$3; SL=$4; OUT=${5:-$HOME/lnx1112a/tuner-receptor}
mkdir -p "$OUT"; cp "$KEY" "$OUT/cheie.json"; chmod 600 "$OUT/cheie.json"
docker run --rm -v "$HOME/lnx1112a/out:/out:ro" -v "$OUT:/c" hdsatelit/lnx1112a:1 bash -c '
Xvfb :99 -screen 0 1920x1080x24 >/dev/null 2>&1 & sleep 2; export DISPLAY=:99 SDL_VIDEODRIVER=x11
export HDS_DATA=/tmp/d HDS_TUNER='$IP':'$PORT' HDS_TUNER_CHEIE_FISIER=/c/cheie.json HDS_TUNER_SLOTURI='$SL' HDS_TUNER_JURNAL=/c/dvbfals.log
/out/opt/hdsatelit/bin/hdsatelit > /c/enigma2.log 2>&1 &
sleep 40; xdotool key Return; sleep 3; import -display :99 -window root /c/tuner.png; pkill -f usr/bin/enigma2; sleep 1'
rm -f "$OUT/cheie.json"
grep -E "adapter|frontend|NimManager" "$OUT/enigma2.log" | head -12; tail -8 "$OUT/dvbfals.log"
