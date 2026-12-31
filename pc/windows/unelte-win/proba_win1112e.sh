#!/bin/bash
# WIN1112E (copie a probei WIN1112C cu ascultare pe 127.0.0.1 si inregistrare de proba): WIN1112C: proba tunerului virtual al HD Satelit Windows contra serverului HDS-TR FALS (server_fals.py: protocolul real, TS dintr-un fisier,
# lock doar pe frecventele din tabel). Dovedeste drumul enigma2 (eDVBFrontend/demux) -> dvbfals portat -> legatura HDS-TR -> server.
# Porneste enigma2.exe din vroot (W:), fereastra in afara ecranului, pe 127.0.0.1. Nu atinge niciun receptor. Folosire: proba_tuner_sim.sh [secunde]
B=/d/Programare/tools/win-build; OUT=$B/R/dvb; TR=/d/Programare/hdsatelit-unelte/receptor
export PATH=/d/Programare/tools/msys64/ucrt64/bin:$PATH
mkdir -p $OUT; cd $OUT; rm -f pin cheie.json clienti.json dvbfals.log server.log
[ -f test.ts ] || ffmpeg -loglevel error -y -f lavfi -i testsrc2=size=1280x720:rate=25 -f lavfi -i sine=frequency=440:sample_rate=48000 -t 120 -af volume=0.05 -c:v libx264 -preset ultrafast -g 25 -b:v 2M -c:a mp2 -f mpegts -mpegts_service_id 1 test.ts
powershell.exe -NoProfile -Command "Get-NetTCPConnection -LocalPort 39815 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id \$_.OwningProcess -Force }" 2>/dev/null
(nohup py -3.12 $TR/tuner-retea/pc/proba/server_fals.py --port 39815 --ts "$(cygpath -w $OUT/test.ts)" --clienti "$(cygpath -w $OUT/clienti.json)" --pin-fisier "$(cygpath -w $OUT/pin)" > server.log 2>&1 &)
sleep 4
py -3.12 $TR/emulator/receptoare/client_hdstr.py 127.0.0.1 39815 "$(cygpath -w $OUT/pin)" "$(cygpath -w $OUT/cheie.json)" > imperechere.log 2>&1 || { echo imperechere esuata; cat imperechere.log; exit 1; }
cat imperechere.log | tail -2
# lista de canale de proba: un canal pe 19.2E (11760 H, 27500) = frecventa din tabelul serverului fals
E=$B/vroot/etc/enigma2
[ -f $E/lamedb.inainte-sim ] || { cp $E/lamedb $E/lamedb.inainte-sim; cp $E/settings $E/settings.inainte-sim; cp $E/lamedb5 $E/lamedb5.inainte-sim 2>/dev/null; cp $E/userbouquet.win.tv $E/userbouquet.win.inainte-sim; }
cp $E/lamedb.inainte-sim $E/lamedb; rm -f $E/lamedb5
python - <<PY
p="$(cygpath -m $E)/lamedb"
s=open(p,encoding="utf-8",errors="replace").read()
s=s.replace("transponders\n","transponders\n00c00000:0001:0001\n\ts 11760000:27500000:0:3:192:2:0\n/\n",1)
i=s.index("\nservices\n")+len("\nservices\n")
s=s[:i]+"0001:00c00000:0001:0001:1:0\nProba HDS Sat\np:HDS\n"+s[i:]
open(p,"w",encoding="utf-8").write(s)
PY
REF="1:0:1:1:1:1:C00000:0:0:0:"
printf '#NAME Win test\n#SERVICE %s\n#DESCRIPTION Proba HDS Sat\n' "$REF" > $E/userbouquet.win.tv
cp $E/settings.inainte-sim $E/settings
grep -v '^config.tv.last\|^config.Nims.0' $E/settings > $E/s2; mv $E/s2 $E/settings
cat >> $E/settings <<S2
config.tv.lastservice=$REF
config.tv.lastroot=1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.win.tv" ORDER BY bouquet;
config.Nims.0.configMode=simple
config.Nims.0.diseqcMode=single
config.Nims.0.diseqcA=192
config.Nims.0.simpleDiSEqCOnlyOnSatChange=false
config.Nims.0.simpleDiSEqCSetVoltageTone=true
config.Nims.0.simpleSingleSendDiSEqC=false
S2
rm -f $B/vroot/proc/bus/nim_sockets
export prefix=W:/usr sysconfdir=W:/etc localstatedir=W:/var PYTHONHOME=$HDS_RADACINA/tools/msys64/ucrt64 PYTHONPATH="W:/usr/lib/enigma2/python" PYTHONUNBUFFERED=1 ENIGMA_DEBUG_LVL=4
export HDS_ASCULTA_ADRESA=127.0.0.1 HDS_FEREASTRA_POZITIE=-30000,-30000 HDS_DLL_DIR=$HDS_RADACINA/tools/msys64/ucrt64/bin
export HDS_TUNER=127.0.0.1:39815 HDS_TUNER_CHEIE_FISIER=W:/tmp/cheie.json HDS_TUNER_SLOTURI=0 HDS_TUNER_JURNAL=$(cygpath -w $OUT/dvbfals.log) HDS_TUNER_CACHE=W:/tmp/hdstunerretea-info.json
cp $OUT/cheie.json $B/vroot/tmp/cheie.json
cd /w
timeout ${1:-70} /d/Programare/tools/win-build/fara_dialoguri.exe W:/usr/bin/enigma2.exe > $B/out.txt 2>&1 &
EP=$!
sleep 40
curl -s -m 10 "http://127.0.0.1:80/web/recordnow" > $OUT/recordnow.txt; cat $OUT/recordnow.txt | head -5
sleep ${REC:-62}
powershell.exe -NoProfile -File "$HDS_RADACINA/hdsatelit-unelte-win1112a/unelte/win/captura_fereastra.ps1" -Proces enigma2 -Iesire "$(cygpath -w $OUT)\\sim-E.png" | tail -1
wait $EP 2>/dev/null
powershell.exe -NoProfile -Command "Get-NetTCPConnection -LocalPort 39815 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id \$_.OwningProcess -Force }" 2>/dev/null
cp $E/settings.inainte-sim $E/settings; cp $E/lamedb.inainte-sim $E/lamedb; cp $E/userbouquet.win.inainte-sim $E/userbouquet.win.tv; [ -f $E/lamedb5.inainte-sim ] && cp $E/lamedb5.inainte-sim $E/lamedb5
cp $B/out.txt $OUT/enigma2-sim.log; cp $B/vroot/home/root/logs/hds-zap.log $OUT/hds-zap.log 2>/dev/null; cp $B/vroot/home/root/logs/hds-tuner.log $OUT/hds-tuner.log 2>/dev/null
grep -h "PATready\|use pmtpid\|PMT" $B/vroot/home/root/logs/hds-zap.log 2>/dev/null | tail -5
echo "--- dvbfals.log:"; head -60 $OUT/dvbfals.log | cut -c1-200
