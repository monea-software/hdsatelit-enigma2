#!/bin/bash
# WIN1112C: proba 4K nativ in HD Satelit Windows: interfata la 3840x2160 (config.skin.rezolutie_tv=2160, ScaraEcran), cu IPTV (video + meniu), captura la
# rezolutia LOGICA ceruta prin /tmp/hds-captura-cere (sdl.cpp) + marimea ferestrei de pe ecran. Fereastra in afara ecranului, nimic pe ecranul omului.
# Folosire: proba_4k.sh [REZOLUTIE_TV=2160] [DOSAR=R/4k]
RTV=${1:-2160}; B=/d/Programare/tools/win-build; OUT=${2:-$B/R/4k}; mkdir -p $OUT $B/R/www
export PATH=/d/Programare/tools/msys64/ucrt64/bin:$PATH
[ -f $B/R/www/test.ts ] || ffmpeg -loglevel error -y -f lavfi -i testsrc2=size=1920x1080:rate=25 -f lavfi -i sine=frequency=440:sample_rate=48000 -t 300 -af volume=0.05 -c:v libx264 -preset ultrafast -g 25 -b:v 3M -c:a aac -b:a 128k -f mpegts $B/R/www/test.ts
(cd $B/R/www && nohup py -3.12 -m http.server 8099 --bind 127.0.0.1 > ../http.log 2>&1 &)
sleep 1
E=$B/vroot/etc/enigma2
REF="4097:0:1:0:0:0:0:0:0:0:http%3a//127.0.0.1%3a8099/test.ts:Test PC"
printf '#NAME Win test\n#SERVICE %s\n#DESCRIPTION Test PC\n' "$REF" > "$E/userbouquet.win.tv"
cp -n "$E/settings" "$E/settings.inainte-4k"
grep -v '^config.tv.last\|^config.skin.rezolutie_tv' "$E/settings.inainte-4k" > "$E/settings"
printf 'config.tv.lastservice=%s\nconfig.tv.lastroot=1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.win.tv" ORDER BY bouquet;\nconfig.skin.rezolutie_tv=%s\n' "$REF" "$RTV" >> "$E/settings"
rm -f $B/vroot/tmp/hds-captura-cere $B/vroot/tmp/hds-ecran-fizic
export HDS_PC=1 HDS_PORNIRE_BMP=W:/usr/share/enigma2/pornire.bmp HDS_FEREASTRA_POZITIE=-30000,-30000
export GST_PLUGIN_FEATURE_RANK=d3d12av1dec:NONE,d3d12h264dec:NONE,d3d12h265dec:NONE,d3d12mpeg2dec:NONE,d3d12vp9dec:NONE,nvav1dec:NONE,nvh264dec:NONE,nvh265dec:NONE,nvmpeg2videodec:NONE,nvmpeg4videodec:NONE,nvmpegvideodec:NONE,nvvp8dec:NONE,nvvp9dec:NONE,vulkanav1dec:NONE,vulkanh264dec:NONE,vulkanh265dec:NONE,vulkanvp9dec:NONE
( $B/ruleaza-proba.sh 75 & )
sleep 30
cygpath -m "$OUT/logica-video.bmp" > $B/vroot/tmp/hds-captura-cere; sleep 3
powershell.exe -NoProfile -File "$HDS_RADACINA/hdsatelit-unelte-win1112a/unelte/win/captura_fereastra.ps1" -Proces enigma2 -Iesire "$(cygpath -w $OUT)\\fereastra-video.png" | tail -1
# meniu deasupra: tasta Meniu in fereastra, apoi captura logica
powershell.exe -NoProfile -File "$HDS_RADACINA/hdsatelit-unelte-win1112a/unelte/win/taste_fereastra.ps1" -Proces enigma2 -Taste 0x4D 2>&1 | tail -1
sleep 4; cygpath -m "$OUT/logica-meniu.bmp" > $B/vroot/tmp/hds-captura-cere; sleep 3
powershell.exe -NoProfile -File "$HDS_RADACINA/hdsatelit-unelte-win1112a/unelte/win/captura_fereastra.ps1" -Proces enigma2 -Iesire "$(cygpath -w $OUT)\\fereastra-meniu.png" | tail -1
sleep 35
powershell.exe -NoProfile -Command "Get-NetTCPConnection -LocalPort 8099 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id \$_.OwningProcess -Force }"
cp "$E/settings.inainte-4k" "$E/settings"; rm -f "$E/settings.inainte-4k"
cp $B/vroot/tmp/hds-ecran-fizic $OUT/ 2>/dev/null; cp $B/out.txt $OUT/enigma2.log
py -3.12 - <<PY
import sys
try:
    from PIL import Image
except Exception:
    import subprocess; subprocess.run([sys.executable,'-m','pip','install','-q','pillow']); from PIL import Image
for n in ('logica-video','logica-meniu'):
    try:
        im=Image.open('$(cygpath -m $OUT)/'+n+'.bmp'); print(n, im.size); im.save('$(cygpath -m $OUT)/'+n+'.png')
    except Exception as e: print(n,'lipsa',e)
PY
