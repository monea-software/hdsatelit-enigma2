#!/bin/bash
# HD Satelit Linux: proba canalelor prin tunerul unui receptor REAL (plugin HdsTunerRetea, deja imperecheat: cheia in <cheie.json>).
# Programul (container Xvfb) primeste lista de canale a receptorului (lamedb + buchete, fara date secrete), o configurare simpla a
# tunerului satelit pe pozitia in care sta antena receptorului, apoi se da zap pe canalele cerute (api web local) si se masoara:
# blocarea tunerului, semnalul, canalul pornit, EPG, inregistrarea si timeshift-ul.
# Folosire: bash proba_canale_receptor.sh <ip> <port> <cheie.json> <slot> <pozitie-orbitala-x10> <dosar-date-receptor> <dosar-iesire> <ref1> [ref2 ...]
#   <dosar-date-receptor> are lamedb, lamedb5, bouquets.* (copiate de pe receptor); refurile se dau cu ':' ca in enigma2.
IP=$1; PORT=$2; KEY=$3; SL=$4; POS=$5; LISTE=$6; OUT=$7; shift 7; REFS="$*"
mkdir -p "$OUT"; cp "$KEY" "$OUT/cheie.json"; chmod 600 "$OUT/cheie.json"
docker run --rm -v "$HOME/lnx1112a/out:/out:ro" -v "$OUT:/c" -v "$LISTE:/liste:ro" -e REFS="$REFS" -e POS=$POS hdsatelit/lnx1112a:1 bash -c '
Xvfb :99 -screen 0 1920x1080x24 >/dev/null 2>&1 & sleep 2; export DISPLAY=:99 SDL_VIDEODRIVER=x11
export HDS_DATA=/c/date HDS_TUNER='$IP':'$PORT' HDS_TUNER_CHEIE_FISIER=/c/cheie.json HDS_TUNER_SLOTURI='$SL' HDS_TUNER_JURNAL=/c/dvbfals.log
E=$HDS_DATA/root/etc/enigma2; mkdir -p $E; cp -a /out/opt/hdsatelit/usr/share/hdsatelit/seed/etc/. $HDS_DATA/root/etc/
cp -a /liste/. $E/
printf "config.Nims.0.configMode=simple\nconfig.Nims.0.diseqcMode=single\nconfig.Nims.0.diseqcA=$POS\nconfig.Nims.0.simpleSingleSendDiSEqC=false\nconfig.Nims.0.longitude=23.270\nconfig.Nims.0.latitude=45.300\n" >> $E/settings
/out/opt/hdsatelit/bin/hdsatelit > /c/enigma2.log 2>&1 &
sleep 45; xdotool key Return; sleep 3
for r in $REFS; do
	enc=$(python3 -c "import sys,urllib.parse;print(urllib.parse.quote(sys.argv[1],safe=\"\"))" "$r" 2>/dev/null || echo "$r")
	echo "== zap $r" >> /c/zap.log
	curl -s "http://127.0.0.1/web/zap?sRef=$r" >> /c/zap.log; sleep 12
	curl -s http://127.0.0.1/api/statusinfo | head -c 400 >> /c/zap.log; echo >> /c/zap.log
	curl -s http://127.0.0.1/api/signal 2>/dev/null | head -c 300 >> /c/zap.log; echo >> /c/zap.log
	import -display :99 -window root "/c/zap-$(echo $r | tr : _ | cut -c1-30).png"
done
sleep 20; curl -s "http://127.0.0.1/api/epgnow?bRef=1:7:1:0:0:0:0:0:0:0:FROM%20BOUQUET%20%22bouquets.tv%22%20ORDER%20BY%20bouquet" 2>/dev/null | head -c 600 > /c/epg.txt
pkill -x enigma2; sleep 1'
rm -f "$OUT/cheie.json"
grep -E "adapter|frontend|tune|lock|signal" "$OUT/enigma2.log" | head -20; tail -15 "$OUT/dvbfals.log"
