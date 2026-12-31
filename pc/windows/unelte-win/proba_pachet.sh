#!/bin/bash
# WIN1112F: verificarea automata a pachetului HD Satelit Windows (dosarul dist dupa impacheteaza.sh), la fiecare impachetare:
#  1. fisierele pe care enigma2 le deschide la pornire cu cale fixa (${datadir}/..., ${sysconfdir}/... citite din SURSA: lib/**/*.cpp, main/*.cpp) exista in pachet;
#  2. gst-inspect-1.0 din pachet, cu calea curata (numai pachetul + Windows), nu da niciun „Failed to load plugin” si nu are dependente lipsa;
#  3. nicio DLL din bin/ sau din pluginurile GStreamer nu are dependente MSYS2 nerezolvate.
# Folosire (git bash): proba_pachet.sh DOSAR_DIST [VERSIUNE=0.8.1]; iese cu 1 daca ceva lipseste. Jurnal pe iesirea standard.
D=${1:?dosar dist}; V=${2:-0.8.1}; P=$D/versiuni/$V; S=${HDS_WIN_IMAGE:-/d/Programare/hdsatelit-image-win1112a}; esec=0
export PATH=/d/Programare/tools/msys64/ucrt64/bin:$PATH
echo "== 1. fisierele cu cale fixa din sursa"
grep -rhoE 'eEnv::resolve\("\$\{(datadir|sysconfdir|libdir)\}/[^"$%]+"\)' $S/lib $S/main --include=*.cpp 2>/dev/null | sed -E 's/eEnv::resolve\("//; s/"\)$//' | sort -u > /tmp/f_lista.txt
while read -r p; do
  rel=${p#*\}/}; base=${p%%\}*}; base=${base#\$\{}
  case $base in datadir) cale="$P/usr/share/$rel";; libdir) cale="$P/usr/lib/$rel";; sysconfdir) cale="$D/radacina/etc/$rel";; esac
  if [ -e "$cale" ]; then echo "  ok  $p"
  elif echo "$p" | grep -qE 'fonts/(fallback|emoji|emoji-color)\.font|fonts/arial\.ttf|scan_tp_valid_check\.py'; then echo "  optional, absent (codul verifica access() inainte): $p"
  else echo "  LIPSA $p ($cale)"; esec=1; fi
done < /tmp/f_lista.txt
echo "== 2. gst-inspect din pachet (cale curata)"
GI=$P/bin/gst-inspect-1.0.exe
if [ -x "$GI" ]; then
  out=$(env -i SystemRoot="C:\\Windows" PATH="$(cygpath -w $P/bin);C:\\Windows\\System32" GST_PLUGIN_PATH="$(cygpath -w $P/lib/gstreamer-1.0)" GST_PLUGIN_SYSTEM_PATH="$(cygpath -w $P/lib/gstreamer-1.0)" GST_PLUGIN_SCANNER="$(cygpath -w $P/libexec/gstreamer-1.0/gst-plugin-scanner.exe)" GST_REGISTRY="$(cygpath -w /tmp/gst-reg-f.bin)" "$GI" 2>&1)
  rm -f /tmp/gst-reg-f.bin
  echo "$out" | grep -ci 'failed to load\|WARNING\|CRITICAL' | sed 's/^/  avertismente: /'
  echo "$out" | grep -i 'failed to load\|WARNING\|CRITICAL' | head -10
  echo "$out" | tail -1 | sed 's/^/  total: /'
  echo "$out" | grep -qi 'failed to load' && esec=1
else echo "  gst-inspect-1.0.exe lipseste din pachet"; esec=1; fi
echo "== 3. dependente nerezolvate (ldd, cale = bin/ al pachetului)"
cnt=0
for f in $P/bin/enigma2.exe $P/lib/gstreamer-1.0/*.dll $P/lib/gio/modules/*.dll; do
  l=$(PATH="$P/bin:/c/Windows/System32" ldd "$f" 2>/dev/null | grep -i 'not found' | awk '{print $1}' | tr '\n' ' ')
  [ -n "$l" ] && { echo "  $(basename $f): $l"; cnt=$((cnt+1)); }
done
echo "  fisiere cu dependente lipsa: $cnt"; [ $cnt -gt 0 ] && esec=1
echo "== 4. backend TLS GIO (fara retea)"
HERE=$(cd "$(dirname "$0")" && pwd)
env -i SystemRoot="C:\\Windows" PATH="$(cygpath -w "$P/bin");C:\\Windows\\System32" \
  PYTHONHOME="$(cygpath -w "$P/python")" GIO_EXTRA_MODULES="$(cygpath -w "$P/lib/gio/modules")" \
  "$P/bin/python3.exe" "$(cygpath -w "$HERE/proba_tls.py")" "$(cygpath -w "$P")" || esec=1
[ $esec = 0 ] && echo "PACHET OK" || echo "PACHET CU LIPSURI"
exit $esec
