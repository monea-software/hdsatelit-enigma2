#!/bin/bash
# WIN1112C: proba instalatorului HD Satelit Windows fara elevare: impacheteaza (asezarea versiuni/ + radacina/), compileaza cu ISCC, instaleaza TACUT
# pe utilizatorul curent intr-un dosar de proba, porneste lansatorul (fereastra in afara ecranului, HDS_TUNER_LOCAL=1 ca sa treaca prin serverul local de
# tunere), face o captura, verifica asezarea si dezinstaleaza. Folosire (git bash): proba_instalator.sh [VERSIUNE=0.8.1]
export MSYS_NO_PATHCONV=1   # git bash nu mai schimba /DVersiune=... si /VERYSILENT in cai
VER=${1:-0.8.1}; B=/d/Programare/tools/win-build; U=$HDS_RADACINA/hdsatelit-unelte-win1112a/unelte/win
D=$B/dist2; OUT=$B/R/instalator; INST=$B/inst-test; ISCC=/d/Programare/tools/innosetup/ISCC.exe; mkdir -p $OUT $B/R/inst-out
[ "$2" = "fara-pachet" ] || { rm -rf $D; "$U/msys.sh" "cd /d/Programare/tools/win-build && VERSIUNE=$VER bash $U/impacheteaza.sh /d/Programare/tools/win-build/dist2" > $OUT/impacheteaza.log 2>&1; tail -3 $OUT/impacheteaza.log; }
"$ISCC" "/DVersiune=$VER" "/DSursa=$(cygpath -w $D)" "/DIesire=$(cygpath -w $B/R/inst-out)" "$(cygpath -w /d/Programare/hdsatelit-image-win1112a/win/instalator/hdsatelit.iss)" > $OUT/iscc.log 2>&1; tail -4 $OUT/iscc.log
ls -la $B/R/inst-out/*.exe
rm -rf $INST
"$B/R/inst-out/HDSatelit-$VER-Windows-x64.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER "/DIR=$(cygpath -w $INST)" "/LOG=$(cygpath -w $OUT/instalare.log)"
echo "instalare cod=$?"
echo "--- asezarea instalata:"; ls $INST; ls $INST/versiuni; cat $INST/versiuni/curent.txt; ls $INST/versiuni/$VER | head; du -sh $INST
export HDS_FEREASTRA_POZITIE=-30000,-30000 HDS_TUNER_LOCAL=1
( cd $INST && ./HDSatelit.exe & )
sleep 40
powershell.exe -NoProfile -File "$(cygpath -w $U/captura_fereastra.ps1)" -Proces enigma2 -Iesire "$(cygpath -w $OUT)\\instalat-pornit.png" | tail -1
echo "--- procese:"; tasklist | grep -i "enigma2\|pythonw\|HDSatelit" | head
ls $INST/radacina $INST/radacina/etc/enigma2 2>/dev/null | head -20; ls $INST/radacina/tmp 2>/dev/null | head
cp $INST/radacina/home/root/logs/hds-interfata.log $OUT/ 2>/dev/null
powershell.exe -NoProfile -Command "Get-Process enigma2,HDSatelit,pythonw -ErrorAction SilentlyContinue | Stop-Process -Force" ; sleep 3
"$INST/unins000.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART; echo "dezinstalare cod=$?"; sleep 3; ls $INST 2>&1 | head -3
