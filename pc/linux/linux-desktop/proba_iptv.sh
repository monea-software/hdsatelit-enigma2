#!/bin/bash
# LNX1112A: proba IPTV. Genereaza un flux MPEG-TS de proba (ffmpeg), il serveste pe 127.0.0.1:8000, pune in favorite un
# canal 4097 spre el, porneste pachetul in Xvfb, apasa OK si face captura. Jurnal: run-xvfb.log. Folosire: bash proba_iptv.sh [captura.png]
OUT=${1:-$HOME/lnx1112a/iptv.png}
mkdir -p "$(dirname "$OUT")"; D=$(dirname "$OUT"); N=$(basename "$OUT")
docker run --rm -v "$HOME/lnx1112a/out:/out:ro" -v "$D:/c" -e N=$N hdsatelit/lnx1112a:1 bash -c '
export HDS_DATA=/tmp/d; mkdir -p /tmp/w; cd /tmp/w
ffmpeg -loglevel error -f lavfi -i testsrc=size=1280x720:rate=25 -f lavfi -i sine=frequency=440 -t 60 -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a mp2 -f mpegts test.ts
python3.13 -m http.server 8000 --bind 127.0.0.1 >/dev/null 2>&1 &
Xvfb :99 -screen 0 1920x1080x24 >/dev/null 2>&1 & sleep 2; export DISPLAY=:99 SDL_VIDEODRIVER=x11
# favorite cu canalul IPTV
S=/out/opt/hdsatelit/usr/share/hdsatelit/seed/etc
mkdir -p $HDS_DATA/root/etc; cp -a $S/. $HDS_DATA/root/etc/
cat > $HDS_DATA/root/etc/enigma2/userbouquet.favourites.tv <<EOT
#NAME Favourites (TV)
#SERVICE 4097:0:1:1:0:0:0:0:0:0:http%3a//127.0.0.1%3a8000/test.ts:Proba IPTV
#DESCRIPTION Proba IPTV
EOT
/out/opt/hdsatelit/bin/hdsatelit > /c/run-iptv.log 2>&1 &
sleep 30; xdotool key Return; sleep 3
curl -s -i "http://127.0.0.1/web/zap?sRef=4097:0:1:1:0:0:0:0:0:0:http%253a//127.0.0.1%253a8000/test.ts:Test" | head -12 > /c/zap-resp.txt
sleep 15
import -display :99 -window root /c/$N; pkill -f usr/bin/enigma2; sleep 1'
