#!/bin/bash
# PUB2112A (22.12.2026): copy for 0.8.2 of PCF1812A/construieste_windows.sh: the pair on pcu2112a / pcu2112a-strat, version 0.8.2, own logs. The rest unchanged.
# PCF1812A 18.12: copy of PCW1712A/construieste_windows.sh; only HDS_WIN_IMAGE (hdsatelit-image-pcf1812a), S/T (the sparse tree
# hdsatelit-unelte-pcf1812a: receptor/skin, receptor/tuner-retea, unelte/win) and the logs (PCF1812A/jurnale) differ. Letters: ae, af, ag, ah, ai.
# PCW1712A 17.12: copie din PCP1312A/construieste_windows.sh; schimbate numai HDS_WIN_IMAGE (hdsatelit-image-pcw1712a),
# S/T (hdsatelit-unelte-pcw1712a) si jurnalele (PCW1712A/jurnale), plus sincronizeaza_date.py rulat inainte (de la „ad”). Litere: ac, ad.
# PCP1312A: construieste HD Satelit Windows 0.8.1 (alfa) din arborele PC pcp1312a, ca WUN1312A/FWL1312A:
# compilare incrementala in copia proprie $HDS_RADACINA/tools/win-build/pcp1312a/e2, legare, strip in vroot,
# Python + tema + .mo, impacheteaza.sh (unelte pcp1312a-unelte), feedul local ACR/FWL, Inno Setup.
# Rulat prin msys: $HDS_RADACINA/tools/msys64/usr/bin/bash.exe -lc "bash .../construieste_windows.sh LITERA"
# (pregateste_build.py se ruleaza inainte, din Windows). LITERA = sufixul instalatorului (o, p, ...).
set -uo pipefail
L=${1:?litera instalatorului}
# windres fara consola (proces in fundal) cade la popen („Bad file descriptor”): invelis cu --use-temp-file
mkdir -p /d/Programare/tools/win-build/pcp1312a/bin-fix
printf '#!/bin/bash\nexec /ucrt64/bin/windres --use-temp-file "$@"\n' > /d/Programare/tools/win-build/pcp1312a/bin-fix/windres
chmod +x /d/Programare/tools/win-build/pcp1312a/bin-fix/windres
# compileaza.sh asks for 10 jobs; while the receivers are being built (22.12): HDS_WIN_J=4 nice -n 19 bash construieste_windows_082.sh aj
printf '#!/bin/bash\na=("$@"); for i in "${!a[@]}"; do [[ ${a[i]} =~ ^-j[0-9]+$ ]] && a[i]=-j${HDS_WIN_J:-10}; done\nexec /usr/bin/make "${a[@]}"\n' > /d/Programare/tools/win-build/pcp1312a/bin-fix/make
chmod +x /d/Programare/tools/win-build/pcp1312a/bin-fix/make
export PATH=/d/Programare/tools/win-build/pcp1312a/bin-fix:/ucrt64/bin:/usr/bin
export MSYSTEM=UCRT64
export HDS_WIN_IMAGE=/d/Programare/hdsatelit-image-pub2112a-pc
export HDS_WIN_BUILD=/d/Programare/tools/win-build/pcp1312a
# PCP1312A 16.12 (NOTA 03:12): editorul FIX din rularea CI 49433037829 (341c956 = sursa publica v0.1.0), nu cel mai nou din dist/ (impacheteaza.sh)
export HDS_EDITOR_EXE=/d/Programare/tools/win-build/pcp1312a/editor-341c956/windows/HDSatelitEditor-0.1.0-windows-x64.exe
S=/d/Programare/hdsatelit-unelte-pub2112a-pc           # stratul PC (tema din receptor/skin; are si unelte/win, tuner-retea: 969ee520a8)
T=$S                                                 # uneltele Windows din acelasi SU (sursa GPL = o singura pereche)
R=/d/Programare/hdsatelit-unelte/receptor/imagine-hdsatelit/lucru-sesiune/paralel-1111b/runda-0013
B=$HDS_WIN_BUILD; V=$B/vroot
J=$R/PUB2112A/pc/jurnale; mkdir -p $J
export VERSIUNE=0.8.2   # impacheteaza.sh; without it (22.12, 22:55) the whole package was laid out as 0.8.1, after two hours of checking libraries
if [ "${RELUARE:-}" = asezare ]; then
  # The package is whole, only what follows the check of the libraries is made again: back to the layout before versiuni/, then the same end of impacheteaza.sh
  D=$B/dist
  for v in $D/versiuni/0.8.*; do
    [ -d "$v" ] || continue
    rm -rf "$D/licente"
    for x in bin python lib libexec licente tuner; do [ -e "$v/$x" ] && { [ ! -e "$D/$x" ] && mv "$v/$x" "$D/$x" || { echo "OPRIT: $D/$x exista deja"; exit 1; }; }; done
    [ -e "$v/usr" ] && { rm -rf "$v/usr/share/hds-windows-feed" "$v/usr/share/hdsatelit/windows-build.json" "$v/usr/.hds-constructie"; mv "$v/usr" "$D/radacina/usr" || exit 1; }
  done
  rm -rf "$D/versiuni"
  for x in bin/enigma2.exe python/lib lib/gstreamer-1.0 licente/.pachete radacina/usr/lib/enigma2; do [ -e "$D/$x" ] || { echo "OPRIT: pachetul nu e intreg, lipseste $x"; exit 1; }; done
  # RELUARE_PROGRAM=1: also the compiled program and the launcher, made again before this (compileaza.sh, liga.sh). Only while the program asks for the
  # same libraries as the one in the package: a new one needs the whole way, which gathers and checks them
  if [ "${RELUARE_PROGRAM:-}" = 1 ]; then
    biblioteci() { objdump -p "$1" | sed -n 's/.*DLL Name: //p' | sort -u; }
    strip -o "$V/usr/bin/enigma2.exe" "$B/e2/main/enigma2.exe" || exit 1
    [ "$(biblioteci "$V/usr/bin/enigma2.exe")" = "$(biblioteci "$D/bin/enigma2.exe")" ] || { echo "OPRIT: programul nou cere alte biblioteci, drumul intreg"; exit 1; }
    cp "$V/usr/bin/enigma2.exe" "$D/bin/enigma2.exe" && cp "$B/e2/lib/python/enigma.py" "$V/usr/lib/enigma2/python/enigma.py" && cp "$B/e2/lib/python/enigma.py" "$D/radacina/usr/lib/enigma2/python/enigma.py" || exit 1
    windres "$HDS_WIN_IMAGE/win/launcher/hdsatelit.rc" -O coff -o "$B/hdsatelit-rc.o" || exit 1
    (cd "$HDS_WIN_IMAGE/win/launcher" && gcc -O1 -s -mwindows -o "$D/HDSatelit.exe" hdsatelit.c "$B/hdsatelit-rc.o") || exit 1
    echo "== programul si lansatorul noi puse in pachet"
  fi
  # the Python and data of the image as they are now (no C++ in this way): the same overlay as in a whole build
  bash "$T/unelte/win/sync_python.sh" "$V" && bash "$T/unelte/win/sync_python.sh" "$D/radacina" || exit 1
  for f in HdsCommon HdsInfo HdsSignal; do cp "$S/receptor/skin/src/usr/lib/enigma2/python/Components/Converter/$f.py" "$D/radacina/usr/lib/enigma2/python/Components/Converter/" || exit 1; done
  bash "$T/unelte/win/date_initiale.sh" "$HDS_WIN_IMAGE/win/instalator/settings-sablon" "$D/radacina" || exit 1
  export HDS_WIN_FEED="$R/ACR1212A/feed-local"
  { echo "W=$HDS_WIN_IMAGE; T=$T; B=$B; D=$D; U=/ucrt64"; sed -n '/^# WIN1112C: asezarea cu versiuni/,$p' "$T/unelte/win/impacheteaza.sh" | sed 's#"$(dirname "$0")/#"$T/unelte/win/#g'; } > $J/asezare-$L.sh
  echo "== asezare $(date +%T)"; bash $J/asezare-$L.sh > $J/impacheteaza-$L.log 2>&1 || { tail -20 $J/impacheteaza-$L.log; exit 1; }
  tail -3 $J/impacheteaza-$L.log
else
echo "== compilare $(date +%T)"
bash $T/unelte/win/compileaza.sh pcp-$L
grep -E "error:|Error [0-9]" $B/makepcp-$L.log | head -20
echo "== legare $(date +%T)"
bash $T/unelte/win/liga.sh
[ -f $B/e2/main/enigma2.exe ] || { echo "LEGARE CAZUTA"; exit 1; }
strip -o $V/usr/bin/enigma2.exe $B/e2/main/enigma2.exe || exit 1
echo "== pachet $(date +%T)"
bash "$T/unelte/win/sync_python.sh" "$V" || exit 1
# PCF1812A: the SWIG proxy enigma.py made by THIS compile (e2/lib/python, from enigma_python.i); sync_python.sh does not copy it, so
# until "af" the package carried the enigma.py of 12.12 (iTapServicePtr, hdsCheckCAPMTListener, hdsAlegeDmxCsa ... missing)
cp "$B/e2/lib/python/enigma.py" "$V/usr/lib/enigma2/python/enigma.py" || exit 1
# PCW1712A: datele ne-.py schimbate din 0.8.1 (pictogramele hds-aplicatii, keymap.xml) nu le copiaza sync_python.sh: INAINTE de acest
# script, din Windows: py -3.12 PCF1812A/sincronizeaza_date.py $HDS_RADACINA/hdsatelit-image-pcf1812a $HDS_RADACINA/tools/win-build/pcp1312a/vroot
# (in msys nu e py pe PATH); aici numai verificarea ca s-a facut
[ -f "$V/usr/share/enigma2/hds-aplicatii/youtube.png" ] || { echo "OPRIT: ruleaza intai PCW1712A/sincronizeaza_date.py"; exit 1; }
for f in HdsCommon HdsInfo HdsSignal; do
  cp "$S/receptor/skin/src/usr/lib/enigma2/python/Components/Converter/$f.py" "$V/usr/lib/enigma2/python/Components/Converter/" || exit 1
done
cp "$HDS_WIN_IMAGE/HDSatelit/skin.xml" "$V/usr/share/enigma2/HDSatelit/skin.xml" || exit 1
for po in "$HDS_WIN_IMAGE"/po/*.po; do
  code=$(basename "$po" .po)
  mkdir -p "$V/usr/share/enigma2/po/$code/LC_MESSAGES"
  msgfmt --check -o "$V/usr/share/enigma2/po/$code/LC_MESSAGES/enigma2.mo" "$po" || exit 1
done
export HDS_WIN_FEED="$R/ACR1212A/feed-local"
FARA_SYNC=1 bash "$T/unelte/win/impacheteaza.sh" "$B/dist" > $J/impacheteaza-$L.log 2>&1 || { tail -20 $J/impacheteaza-$L.log; exit 1; }
tail -3 $J/impacheteaza-$L.log
fi
# PCP1312A 15.12 (NOTA 12:43): AVS3 si pe Windows: ffmpeg 9.1 al nostru cu libuavs3d (avs3_windows.sh) peste DLL-urile ffmpeg din MSYS2, plus libuavs3d.dll
AV=/d/Programare/tools/win-build/pcp1312a/avs3
if [ -f $AV/ffmpeg-inst/bin/avcodec-63.dll ] && [ -f $AV/avs3-inst/bin/libuavs3d.dll ]; then
  VB=$B/dist/versiuni/0.8.2
  for f in $AV/ffmpeg-inst/bin/*.dll $AV/avs3-inst/bin/libuavs3d.dll; do strip -o $VB/bin/$(basename $f) $f || exit 1; done
  mkdir -p $VB/licente/ffmpeg-avs3 $VB/licente/uavs3d
  cp $AV/ffmpeg-9.1/COPYING.GPLv3 $AV/ffmpeg-9.1/LICENSE.md $VB/licente/ffmpeg-avs3/ && cp $AV/uavs3d/COPYING $VB/licente/uavs3d/ || exit 1
  echo "  - FFmpeg 9.1 rebuilt with libuavs3d (GPL-3.0-or-later; https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz, MSYS2 options + --enable-libuavs3d; licente/ffmpeg-avs3/)" >> $B/dist/THIRD-PARTY.txt
  echo "  - uavs3d 1.2 (0e20d2c, BSD-3-Clause; https://github.com/uavs3/uavs3d; licente/uavs3d/)" >> $B/dist/THIRD-PARTY.txt
  # gst-libav cu peticul 0010-hds-ac4-avs3 (gstlibav_windows.sh): fara el avdec_libuavs3d nu exista in GStreamer
  G=$AV/gstlibav-inst/lib/gstreamer-1.0/libgstlibav.dll
  [ -f $G ] && strip -o $VB/lib/gstreamer-1.0/libgstlibav.dll $G && echo "  - gst-libav 1.28.9 with the HD Satelit patch 0010-hds-ac4-avs3 (LGPL-2.1-or-later; https://gstreamer.freedesktop.org/src/gst-libav/gst-libav-1.28.9.tar.xz)" >> $B/dist/THIRD-PARTY.txt
  echo "AVS3: ffmpeg cu libuavs3d pus in pachet"
else echo "AVERTISMENT: fara AVS3 (ruleaza intai avs3_windows.sh)"; fi
echo "== instalator $(date +%T)"
mkdir -p $B/inst-out
MSYS2_ARG_CONV_EXCL="*" /d/Programare/tools/innosetup/ISCC.exe "/DVersiune=0.8.2" "/DSursa=$(cygpath -w $B/dist)" "/DIesire=$(cygpath -w $B/inst-out)" \
  "$(cygpath -w $HDS_WIN_IMAGE/win/instalator/hdsatelit.iss)" > $J/iscc-$L.log 2>&1
tail -3 $J/iscc-$L.log
mv -f $B/inst-out/HDSatelit-0.8.2-Windows-x64.exe $B/inst-out/HDSatelit-0.8.2-Windows-x64-$L.exe || exit 1
ls -l $B/inst-out/
echo "== gata $(date +%T)"
