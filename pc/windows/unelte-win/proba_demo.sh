#!/bin/bash
# WIN1112F: capturile DEMO ale instalatorului (engleza, 1920x1080 logic): porneste HD Satelit Windows cu un video IPTV de fundal (degrade albastru,
# generat de ffmpeg) si un buchet "Demo" cu canale, trimite taste si face capturi logice. Folosire: proba_demo.sh DOSAR_IESIRE
# Fereastra ramane in afara ecranului. Comenzile de taste: taste_fereastra.ps1; captura: /tmp/hds-captura-cere (sdl.cpp).
B=/d/Programare/tools/win-build; OUT=${1:-$B/R/WIN1112F/demo}; mkdir -p $OUT $B/R/www; U=$HDS_RADACINA/hdsatelit-unelte-win1112a/unelte/win
export PATH=/d/Programare/tools/msys64/ucrt64/bin:$PATH
[ -f $B/R/www/demo.ts ] || ffmpeg -loglevel error -y -f lavfi -i "gradients=s=1920x1080:r=25:n=5:speed=0.012:seed=7" -f lavfi -i sine=frequency=440:sample_rate=48000 -t 200 -af volume=0.02 -c:v libx264 -preset ultrafast -g 25 -b:v 3M -pix_fmt yuv420p -c:a aac -b:a 96k -f mpegts $B/R/www/demo.ts
(cd $B/R/www && nohup py -3.12 -m http.server 8099 --bind 127.0.0.1 > ../http.log 2>&1 &)
sleep 1
E=$B/vroot/etc/enigma2
cp -n "$E/settings" "$E/settings.inainte-demo"; cp -n "$E/userbouquet.win.tv" "$E/userbouquet.win.tv.inainte-demo" 2>/dev/null
{ echo '#NAME HD Satelit Demo'
i=0; for n in "Demo News HD" "Demo Sport HD" "Demo Movies HD" "Demo Music HD" "Demo Nature HD" "Demo Kids HD" "Demo Documentary HD" "Demo Cinema HD" "Demo World HD" "Demo Weather HD" "Demo Travel HD" "Demo Science HD"; do i=$((i+1))
 echo "#SERVICE 4097:0:1:$i:0:0:0:0:0:0:http%3a//127.0.0.1%3a8099/demo.ts:$n"; echo "#DESCRIPTION $n"; done; } > "$E/userbouquet.win.tv"
REF="4097:0:1:1:0:0:0:0:0:0:http%3a//127.0.0.1%3a8099/demo.ts:Demo News HD"
grep -v '^config.tv.last\|^config.skin.rezolutie_tv\|^config.osd.language' "$E/settings.inainte-demo" > "$E/settings"
printf 'config.tv.lastservice=%s\nconfig.tv.lastroot=1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.win.tv" ORDER BY bouquet;\nconfig.osd.language=en_EN\n' "$REF" >> "$E/settings"
rm -f $B/vroot/tmp/hds-captura-cere
export HDS_PC=1 HDS_PORNIRE_BMP=W:/usr/share/enigma2/pornire.bmp HDS_FEREASTRA_POZITIE=-30000,-30000
export GST_PLUGIN_FEATURE_RANK=d3d12av1dec:NONE,d3d12h264dec:NONE,d3d12h265dec:NONE,d3d12mpeg2dec:NONE,d3d12vp9dec:NONE,nvav1dec:NONE,nvh264dec:NONE,nvh265dec:NONE,nvmpeg2videodec:NONE,nvmpeg4videodec:NONE,nvmpegvideodec:NONE,nvvp8dec:NONE,nvvp9dec:NONE,vulkanav1dec:NONE,vulkanh265dec:NONE,vulkanh264dec:NONE
( $B/ruleaza-proba.sh ${2:-420} & )
sleep 75
