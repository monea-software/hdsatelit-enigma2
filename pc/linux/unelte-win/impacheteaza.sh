#!/bin/bash
# WIN1112A: aduna dosarul programului „HD Satelit Windows” (dist) din ce s-a compilat: enigma2.exe, lansator, DLL-uri (inchiderea
# dependentelor cu ldd), Python integrat (biblioteca standard + twisted etc.), radacina cu datele imaginii.
# Folosire (prin msys.sh): impacheteaza.sh [DOSAR_DIST]   (implicit $HDS_RADACINA/tools/win-build/dist)
W=${HDS_WIN_IMAGE:-/d/Programare/hdsatelit-image-win1112a}
T=$(cd "$(dirname "$0")/../.." && pwd)
B=${HDS_WIN_BUILD:-/d/Programare/tools/win-build}
[ -n "$FARA_SYNC" ] || HDS_WIN_IMAGE="$W" bash "$T/unelte/win/sync_python.sh" "$B/vroot"   # FARA_SYNC=1: nu atinge vroot
D=${1:-/d/Programare/tools/win-build/dist}
U=/ucrt64
# Python's optional Imath modules link Boost.Python; they are included below
# together with the other site-packages, so include their runtime too.
if [ -f "$U/lib/python3.14/site-packages/imath.pyd" ] && [ ! -f "$U/bin/libboost_python314-mt.dll" ]; then
  pacman -S --needed --noconfirm mingw-w64-ucrt-x86_64-boost-libs || exit 1
fi
# Each PE import closure is immutable during this packaging pass. Avoid loading
# the same DLL graph again in the six recursive dependency rounds below.
LDD_CACHE=$(mktemp -d "$B/ldd-XXXXXX")
trap 'rm -rf -- "$LDD_CACHE"' EXIT
ldd() {
  local key cache
  key=$(printf '%s' "$1" | sha256sum | cut -d' ' -f1)
  cache="$LDD_CACHE/$key"
  [ -f "$cache" ] || /c/Users/adely/AppData/Local/Programs/Python/Python312/python.exe \
    "$T/unelte/win/dependente_pe.py" "$(cygpath -w "$1")" "$(cygpath -w "$U")" > "$cache"
  cat "$cache"
}
rm -rf "$D"; mkdir -p "$D/bin" "$D/python/lib" "$D/radacina"
cp $B/vroot/usr/bin/enigma2.exe "$D/bin/"
bash "$T/unelte/win/compileaza_csa.sh" "$B" "$D/bin" || exit 1
# WIN1112H: iconita (litera HD din sigla) ca resursa a lansatorului
windres "$W/win/launcher/hdsatelit.rc" -O coff -o "$B/hdsatelit-rc.o" || exit 1
(cd "$W/win/launcher" && gcc -O1 -s -mwindows -o "$D/HDSatelit.exe" hdsatelit.c "$B/hdsatelit-rc.o") || exit 1
# Python: biblioteca standard fara teste, cache, documentatie
mkdir -p "$D/python/lib/python3.14"
( cd $U/lib/python3.14 && tar -c --exclude='test' --exclude='tests' --exclude='__pycache__' --exclude='idlelib' --exclude='tkinter' --exclude='turtledemo' --exclude='ensurepip' . ) | tar -x -C "$D/python/lib/python3.14"
# GStreamer (plugin-urile) pentru redare
mkdir -p "$D/lib"; cp -r $U/lib/gstreamer-1.0 "$D/lib/"
bash "$T/unelte/win/compileaza_dash.sh" "$B/gstreamer-dash" "$D/lib/gstreamer-1.0/libgstdash.dll" || exit 1
# HTTPS is provided by a dynamically loaded GIO module, not by gstsoup's
# import table. Include its complete DLL closure in the same pass as plugins.
mkdir -p "$D/lib/gio/modules"
cp "$U/lib/gio/modules/libgiognutls.dll" "$D/lib/gio/modules/" || exit 1

# WIN1112F: pluginurile GStreamer ale caror dependente nu exista in MSYS2 (ldd „not found”) nu se pot incarca niciodata pe calculatorul omului
# („Failed to load plugin ... The specified module could not be found”): se scot (si dependentele fiecarui plugin raman rezolvate recursiv mai jos);
# libgstcodec2json e o unealta de depanare. Lista celor scoase: lib/gstreamer-1.0/scoase.txt
: > "$D/lib/gstreamer-1.0/scoase.txt"
rm -f "$D/lib/gstreamer-1.0/libgstcodec2json.dll"
for f in "$D"/lib/gstreamer-1.0/*.dll; do
  lipsa=$(PATH=/ucrt64/bin:$PATH ldd "$f" 2>/dev/null | grep -i 'not found' | awk '{print $1}' | tr '\n' ' ')
  if [ -n "$lipsa" ]; then echo "$(basename $f): lipsesc $lipsa" >> "$D/lib/gstreamer-1.0/scoase.txt"; rm -f "$f"; fi
done
# inchiderea DLL-urilor
# HTTPS din GStreamer foloseste GIO, separat de modulul SSL al Python-ului.
# Numai backendul TLS: modulele de proxy desktop cer scheme GSettings care nu fac parte din program.
mkdir -p "$D/lib/gio/modules"
cp "$U/lib/gio/modules/libgioopenssl.dll" "$D/lib/gio/modules/" || exit 1
"$U/bin/gio-querymodules.exe" "$D/lib/gio/modules" || exit 1
tmp=$(mktemp)
for f in "$D/bin/enigma2.exe" $(find "$D/python/lib" -name '*.pyd') $(find "$D/lib/gstreamer-1.0" "$D/lib/gio/modules" -name '*.dll'); do
  ldd "$f" 2>/dev/null | grep -i '/ucrt64/' | awk '{print $3}' >> $tmp
done
sort -u $tmp > $tmp.u
# iterativ: dependentele DLL-urilor adunate
for i in 1 2 3 4 5 6; do
  before=$(sha256sum "$tmp.u")
  for f in $(cat $tmp.u); do ldd "$f" 2>/dev/null | grep -i '/ucrt64/' | awk '{print $3}' >> $tmp; done
  sort -u $tmp > $tmp.u
  [ "$before" = "$(sha256sum "$tmp.u")" ] && break
done
for f in $(cat $tmp.u); do cp -n "$f" "$D/bin/"; done
cp -n $U/bin/libpython3.14.dll "$D/bin/"
# WIN1112F: gst-inspect-1.0 (si gst-plugin-scanner) in pachet: verificarea „niciun Failed to load” (proba_pachet.sh) se face cu ele
cp -n $U/bin/gst-inspect-1.0.exe $U/bin/gst-launch-1.0.exe "$D/bin/"; mkdir -p "$D/libexec/gstreamer-1.0"; cp -n $U/libexec/gstreamer-1.0/gst-plugin-scanner.exe "$D/libexec/gstreamer-1.0/" 2>/dev/null
for f in "$D/bin/gst-inspect-1.0.exe" "$D/bin/gst-launch-1.0.exe" "$D/libexec/gstreamer-1.0/gst-plugin-scanner.exe"; do [ -f "$f" ] && ldd "$f" | grep -i '/ucrt64/' | awk '{print $3}' | while read d; do cp -n "$d" "$D/bin/"; done; done
# radacina (datele imaginii)
R="$D/radacina"
mkdir -p $R/usr $R/etc $R/tmp $R/home/root/logs $R/media/hdd/movie $R/var/lib/opkg/info $R/proc $R/dev $R/sys/class/net
cp -a $B/vroot/usr/lib $B/vroot/usr/share $R/usr/ 2>/dev/null
bash "$T/unelte/win/date_initiale.sh" "$W/win/instalator/settings-sablon" "$R" || exit 1
cp $W/win/python/*.py $R/usr/lib/enigma2/python/
# WIN1112B: sh.exe (busybox-w32, GPLv2) pentru eConsoleAppContainer („/bin/sh -c”), ecranul de pornire (BMP) si mouse-ul
cp /d/Programare/tools/win-src/busybox/busybox64.exe "$D/bin/sh.exe"
# WIN1112C: uneltele pe care le cheama asistenta si jurnalele (df, ps, ls, cat...) = acelasi busybox sub numele lor (busybox-w32 alege apletul dupa nume)
for a in df ps ls cat free uname uptime head tail grep du find id; do cp "$D/bin/sh.exe" "$D/bin/$a.exe"; done
mkdir -p "$D/licente/busybox"; echo "busybox-w32 (https://frippery.org/busybox/), GPLv2; sursa la cerere si pe pagina proiectului" > "$D/licente/busybox/LICENTA.txt"
/c/Users/adely/AppData/Local/Programs/Python/Python312/python.exe $T/unelte/win/fa_pornire_bmp.py $W/win/instalator/poze/pornire-windows.png $R/usr/share/enigma2/pornire.bmp
# PCP1312A (Eduard 13.12 18:22): sigla de pornire si fundalul (cand nu ruleaza video) = PNG din sursa siglei, 1080p si 4K,
# aceleasi ca in HD Satelit OS/Linux (reteta hdspc-ecran); sdl.cpp le alege dupa ecran si umple fereastra. pornire.bmp = rezerva.
rm -f "$R/usr/share/enigma2/fundal-pc.bmp"
for p in pornire-pc.png pornire-pc-4k.png; do
  cp "$T/unelte/win/poze/$p" "$R/usr/share/enigma2/$p" || exit 1   # aceleasi ca hdspc-ecran/files (sursa publicata: unelte/win)
done
mkdir -p $R/usr/lib/enigma2/python/Plugins/Extensions/EmulatorMouse
cp $W/win/plugin-mouse/EmulatorMouse/*.py $R/usr/lib/enigma2/python/Plugins/Extensions/EmulatorMouse/
# WIN1112C: stratul BDA (hdsbda.dll), Python fara consola (serverul de tunere local), serverul HDS-TR local si placeholderele /dev/dvb
HW=$W/win
g++ -std=gnu++17 -O1 -s -w -fpermissive -shared -I$HW/bda $HW/bda/hdsbda.cpp -o "$D/bin/hdsbda.dll" -lole32 -loleaut32 -luuid -lstrmiids -static || exit 1
gcc -O1 -s -static -o "$D/bin/grab.exe" $HW/tools/grab.c -ljpeg || exit 1   # captura ecranului pentru asistenta/panou web (cere cadrul logic de la program)
# procesele pe care programul le porneste in Python separat (culegerea de canale etc.) cauta python3 pe cale: bin/ e pe PATH, PYTHONHOME e pus de lansator
cp -n $U/bin/python.exe "$D/bin/python3.exe"; cp -n $U/bin/python.exe "$D/bin/python.exe"
mkdir -p "$D/python"; cp -n $U/bin/pythonw.exe "$D/python/pythonw.exe" 2>/dev/null; cp -n $U/bin/python.exe "$D/python/python.exe" 2>/dev/null
TR=$T/receptor/tuner-retea
mkdir -p "$D/tuner/pc/bda" "$D/tuner/pc/proba" "$D/tuner/receptor/usr/lib/enigma2/python/Plugins/Extensions/HdsTunerRetea"
cp $TR/pc/bda/*.py $TR/pc/bda/tunere-pc.json "$D/tuner/pc/bda/"
cp $TR/pc/proba/server_fals.py "$D/tuner/pc/proba/"
cp $TR/receptor/usr/lib/enigma2/python/Plugins/Extensions/HdsTunerRetea/*.py "$D/tuner/receptor/usr/lib/enigma2/python/Plugins/Extensions/HdsTunerRetea/" 2>/dev/null
mkdir -p $R/dev/dvb/adapter0 $R/proc/bus; for n in frontend0 frontend1 demux0 demux1 demux2 dvr0 dvr1 dvr2; do : > $R/dev/dvb/adapter0/$n; done
# licentele TUTUROR bibliotecilor din bin/ si din pluginurile GStreamer (pachetul MSYS2 care le-a adus), plus textul GPLv2 al programului
mkdir -p "$D/licente"
mkdir -p "$D/licente/gstreamer-dash"
cp "$B/gstreamer-dash/gst-plugins-bad-1.28.9/COPYING" "$D/licente/gstreamer-dash/"
cp "$T/unelte/win/gstreamer-dash-seek.patch" "$T/unelte/win/compileaza_dash.sh" "$T/unelte/win/test_dash_seek.c" "$D/licente/gstreamer-dash/"
printf '%s\n' 'GStreamer gst-plugins-bad 1.28.9 (LGPL). Source:' \
  'https://gstreamer.freedesktop.org/src/gst-plugins-bad/gst-plugins-bad-1.28.9.tar.xz' \
  'SHA256: 4a4e0b7bf84f868378c48f143a7ac3a98923b488a5b74f1a35ba46bc3c43f6b1' \
  'Local patch and build instructions accompany this file.' > "$D/licente/gstreamer-dash/SOURCE.txt"
rm -f "$D/licente/.pachete"
# o singura interogare pacman: nume de fisier .dll -> pachet (bin/ si pluginurile GStreamer)
pacman -Ql 2>/dev/null | awk '$2 ~ /\/(bin|lib\/gstreamer-1\.0|lib\/gio\/modules)\/[^\/]+\.dll$/ { n=$2; sub(".*/","",n); print n, $1 }' > "$D/licente/.dll-pachet"
for f in "$D"/bin/*.dll "$D"/lib/gstreamer-1.0/*.dll "$D"/lib/gio/modules/*.dll; do
  b=$(basename "$f"); pk=$(awk -v n="$b" '$1==n {print $2; exit}' "$D/licente/.dll-pachet")
  [ -n "$pk" ] && echo "$pk" >> "$D/licente/.pachete"
done
rm -f "$D/licente/.dll-pachet"
sort -u "$D/licente/.pachete" -o "$D/licente/.pachete"
for pk in $(cat "$D/licente/.pachete"); do
  for dd in $U/share/licenses/$pk $U/share/licenses/${pk#mingw-w64-ucrt-x86_64-}; do [ -d "$dd" ] && cp -r "$dd" "$D/licente/" && break; done
done
cp $W/LICENSE.GPLv2 "$D/licente/GPLv2-HD-Satelit.txt" 2>/dev/null
echo "Lista pachetelor MSYS2 ale caror licente sunt in acest dosar: .pachete. Sursa programului: https://github.com/monea-software/hdsatelit-enigma2 (GPLv2)" > "$D/licente/LEGEAM.txt"
# fisierele de licenta ale bibliotecilor (GPL/LGPL etc.)
mkdir -p "$D/licente"
for p in python gstreamer sdl2 freetype libpng libxml2 libsigc++-3.0 openssl libwebp fribidi giflib expat zlib; do
  [ -d $U/share/licenses/$p ] && cp -r $U/share/licenses/$p "$D/licente/"
done
# HSE1312A: HD Satelit Editor (programul nostru de liste de canale, C++20/Qt 6 static, un singur .exe), langa HDSatelit.exe.
# Sursa: HDS_EDITOR_EXE sau cel mai nou dist/HDSatelitEditor-*-windows-x64.exe din $HDS_RADACINA/hdsatelit-editor; lipsa = avertisment.
HSE_SRC=${HDS_EDITOR_SURSA:-/d/Programare/hdsatelit-editor}
HSE_EXE=${HDS_EDITOR_EXE:-$(ls -1 "$HSE_SRC"/dist/HDSatelitEditor-*-windows-x64.exe 2>/dev/null | sort -V | tail -1)}
if [ -n "$HSE_EXE" ] && [ -f "$HSE_EXE" ]; then
  cp "$HSE_EXE" "$D/HDSatelitEditor.exe" || exit 1
  mkdir -p "$D/licente/hdsatelit-editor"
  cp "$HSE_SRC/LICENSE" "$HSE_SRC/COPYING" "$HSE_SRC/COPYING.GPL3" "$D/licente/hdsatelit-editor/" || exit 1
  [ -d "$HSE_SRC/licente" ] && cp -r "$HSE_SRC/licente/." "$D/licente/hdsatelit-editor/"
  echo "HD Satelit Editor: $(basename "$HSE_EXE") $(sha256sum "$D/HDSatelitEditor.exe" | cut -d' ' -f1)"
else
  echo "AVERTISMENT: HD Satelit Editor lipseste (HDS_EDITOR_EXE); instalatorul iese fara el"
fi
du -sh "$D"
# WIN1112C: asezarea cu versiuni/ (actualizarea singura, „Versiunile programului”, intoarcerea la precedent): codul programului in versiuni/<v>/, datele omului in radacina/
VER=${VERSIUNE:-0.8.2}
mkdir -p "$D/versiuni/$VER"
for x in bin python lib libexec licente tuner; do [ -e "$D/$x" ] && mv "$D/$x" "$D/versiuni/$VER/$x"; done
mv "$D/radacina/usr" "$D/versiuni/$VER/usr"
/c/Users/adely/AppData/Local/Programs/Python/Python312/python.exe \
  "$T/unelte/win/metadata_constructie.py" "$(cygpath -w "$W")" \
  "$(cygpath -w "$D/versiuni/$VER/usr/share/hdsatelit/windows-build.json")" --versiune "$VER" || exit 1
echo "$VER" > "$D/versiuni/curent.txt"
echo "asezare: versiuni/$VER + radacina (setari)"
# WIN1112H: THIRD-PARTY.txt in dosarul programului: bibliotecile terte din pachet, cu licentele lor (versiuni/<v>/licente/)
{
echo "HD Satelit Windows: software liber sub GNU GPL v2 (text: versiuni/$VER/licente/GPLv2-HD-Satelit.txt)."
echo "Sursa: https://github.com/monea-software/hdsatelit-enigma2"
echo
echo "Third-party libraries and their licences (the licence texts are in versiuni/$VER/licente/<package>/):"
sed 's/^mingw-w64-ucrt-x86_64-/  - /' "$D/versiuni/$VER/licente/.pachete"
echo "  - busybox-w32 (GPLv2; https://frippery.org/busybox/)"
echo "  - libdvbcsa 1.2.0 (GPL-2.0-or-later; licente/libdvbcsa/)"
[ -f "$D/HDSatelitEditor.exe" ] && echo "  - HD Satelit Editor (HDSatelitEditor.exe; GPL-2.0-or-later, binary with static Qt 6 under GPL-3.0; licente/hdsatelit-editor/; source: https://github.com/dragonlexus/hdsatelit-editor-sursa (tag v0.1.0))"
} > "$D/THIRD-PARTY.txt"

# The PC package manager shares Extensii with the receiver and web interface.
bash "$(dirname "$0")/instaleaza_pluginuri.sh" "$W" "$D" "$VER" || exit 1

# A frozen local feed makes the same verified Windows plugins available before publication.
if [ -n "${HDS_WIN_FEED:-}" ]; then
  mkdir -p "$D/versiuni/$VER/usr/share/hds-windows-feed"
  cp -a "$HDS_WIN_FEED/." "$D/versiuni/$VER/usr/share/hds-windows-feed/" || exit 1
fi
# All image languages are local, removable IPK packages, including before publication.
mkdir -p "$D/versiuni/$VER/usr/share/fonts" "$D/licente"
cp "$T/unelte/win/resurse/fonturi/unifont-16.0.04.otf" \
  "$D/versiuni/$VER/usr/share/fonts/fallback.font" || exit 1
cp "$T/unelte/win/resurse/fonturi/COPYING" "$D/licente/GNU-Unifont-COPYING.txt" || exit 1
/c/Users/adely/AppData/Local/Programs/Python/Python312/python.exe \
  "$T/unelte/win/limbi_feed_windows.py" --image "$(cygpath -w "$W")" \
  --feed "$(cygpath -w "$D/versiuni/$VER/usr/share/hds-windows-feed")" \
  --msgfmt "$(cygpath -w /ucrt64/bin/msgfmt.exe)" --versiune "$VER" || exit 1

# Refresh a hardlink mirror even when an installer keeps the same product version.
PAYLOAD="$D/versiuni/$VER/usr"
(cd "$PAYLOAD" && find . -type f ! -name '.hds-constructie' -print0 | sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1) > "$PAYLOAD/.hds-constructie"
