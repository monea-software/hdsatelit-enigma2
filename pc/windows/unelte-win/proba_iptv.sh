#!/bin/bash
# WIN1112B: proba IPTV (canal 4097 http) in HD Satelit Windows: flux de proba (testsrc2 + sinus) servit pe 127.0.0.1:8099, buchet cu canalul si
# ultimul canal pus pe el, pornire (fereastra in afara ecranului), capturi la 8 s si 14 s. Folosire (git bash): proba_iptv.sh [DOSAR_CAPTURI]
B=/d/Programare/tools/win-build; OUT=${1:-$B/R}; mkdir -p $B/R/www "$OUT"
export PATH=/d/Programare/tools/msys64/ucrt64/bin:$PATH
[ -f $B/R/www/test.ts ] || ffmpeg -loglevel error -y -f lavfi -i testsrc2=size=1280x720:rate=25 -f lavfi -i sine=frequency=440:sample_rate=48000 -t 300 -af volume=0.05 -c:v libx264 -preset ultrafast -g 25 -b:v 2M -c:a aac -b:a 128k -f mpegts $B/R/www/test.ts
(cd $B/R/www && nohup py -3.12 -m http.server 8099 --bind 127.0.0.1 > ../http.log 2>&1 &)
sleep 1
E=$B/vroot/etc/enigma2
REF="4097:0:1:0:0:0:0:0:0:0:http%3a//127.0.0.1%3a8099/test.ts:Test PC"
printf '#NAME Win test\n#SERVICE %s\n#DESCRIPTION Test PC\n' "$REF" > "$E/userbouquet.win.tv"
grep -q userbouquet.win.tv "$E/bouquets.tv" || sed -i '1a #SERVICE 1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.win.tv" ORDER BY bouquet' "$E/bouquets.tv"
cp -n "$E/settings" "$E/settings.inainte-win"
grep -v '^config.tv.last' "$E/settings" > "$E/s2"; mv "$E/s2" "$E/settings"
echo "config.tv.lastservice=$REF" >> "$E/settings"
echo 'config.tv.lastroot=1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.win.tv" ORDER BY bouquet;' >> "$E/settings"
rm -f $B/vroot/usr/hdspc.log $B/vroot/tmp/hdspc.log
export GST_PLUGIN_FEATURE_RANK=d3d12av1dec:NONE,d3d12h264dec:NONE,d3d12h265dec:NONE,d3d12mpeg2dec:NONE,d3d12vp9dec:NONE,nvav1dec:NONE,nvh264dec:NONE,nvh265dec:NONE,nvmpeg2videodec:NONE,nvmpeg4videodec:NONE,nvmpegvideodec:NONE,nvvp8dec:NONE,nvvp9dec:NONE,vulkanav1dec:NONE,vulkanh264dec:NONE,vulkanh265dec:NONE,vulkanvp9dec:NONE
export HDS_PORNIRE_BMP=W:/usr/share/enigma2/pornire.bmp GST_DEBUG=${GST_DEBUG:-2} GST_DEBUG_FILE=$B/R/gst.log HDS_FEREASTRA_POZITIE=-30000,-30000
rm -f $B/R/gst.log
( $B/ruleaza-proba.sh 40 & ) 
for t in 10 4 5; do sleep $t; powershell.exe -NoProfile -File "$HDS_RADACINA/hdsatelit-unelte-win1112a/unelte/win/captura_fereastra.ps1" -Proces enigma2 -Iesire "$(cygpath -w $OUT)\\iptv-$t.png" | tail -1; done
sleep 20
powershell.exe -NoProfile -Command "Get-NetTCPConnection -LocalPort 8099 -State Listen | ForEach-Object { Stop-Process -Id \$_.OwningProcess -Force }"; cp "$E/settings.inainte-win" "$E/settings"
