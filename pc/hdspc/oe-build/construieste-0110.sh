#!/bin/bash
# Constructia 0.1.10: trei pasi bitbake in dosarul hds0110/u57 (ca la 0.1.9), oprire la primul esec.
#   1. bitbake enigma2-hdsatelit; apoi se citeste jurnalul configure: fara „checking whether boxtype u57 ... yes” nu se
#      trece mai departe (paza do_configure din reteta opreste si ea constructia, aici se vede si randul);
#   2. bitbake hds-ocr hdsatelit-fonturi-tiresias;
#   3. bitbake hdsatelit-image (zip-ul in hds0110/u57/tmp/deploy/images/u57, de unde il ia pregateste-imagine-0110.sh).
# Comiterea uneltelor (pentru skin) = randul hdsatelit-unelte din meta-local-0110/SURSA-0110.txt, aceeasi pe care o cere
# oe-0110.sh; nu se ia din variabile (wsl.exe nu trimite variabilele din Git Bash).
# Jurnalele: $HDS_RADACINA/copii-receptor-161/imagine-0110/jurnale/build-<pas>.log (langa imagine, in afara git-ului;
# HDS_JURNALE le muta).
# Rulare, in WSL, cu `wsl -e sleep <secunde>` tinut deschis din Windows cat dureaza:
#   bash $HDS_RADACINA/hdsatelit-unelte/receptor/imagine-hdsatelit/oe-build/construieste-0110.sh
set -u
SURSA=$HOME/oe/build-enviroment/meta-local-0110/SURSA-0110.txt
SU=$(sed -n 's/^hdsatelit-unelte: \([0-9a-f]\{40\}\) .*/\1/p' "$SURSA" 2>/dev/null)
[ -n "$SU" ] || { echo "OPRIT: lipseste meta-local-0110/SURSA-0110.txt (pregateste-meta-local-0110.sh)"; exit 1; }
echo "=== unelte (din SURSA-0110.txt): $SU"
grep '^hdsatelit-image' "$SURSA"
O=$(cd "$(dirname "$0")" && pwd)
J=${HDS_JURNALE:-$HDS_RADACINA/copii-receptor-161/imagine-0110/jurnale}
mkdir -p "$J"
W=$HOME/oe/build-enviroment/builds/hds0110/u57/tmp/work
pas() {
  local nume="$1"; shift
  echo "=== $(date '+%H:%M:%S') incepe: $nume"
  HDS_SKIN_SHA=$SU bash "$O/oe-0110.sh" "$@" > "$J/build-$nume.log" 2>&1
  local cod=$?
  echo "=== $(date '+%H:%M:%S') gata: $nume, cod $cod"
  tail -5 "$J/build-$nume.log"
  grep -E '^(WARNING|ERROR)' "$J/build-$nume.log" | cut -c1-220 | sed 's/^/   /'
  [ $cod -eq 0 ] || { echo "OPRIT la $nume"; exit $cod; }
}
pas 1-enigma2 ". ./env.source && bitbake enigma2-hdsatelit"
L=$(ls -t "$W"/u57-oe-linux-gnueabi/enigma2-hdsatelit/*/temp/log.do_configure 2>/dev/null | head -1)
echo "=== jurnalul configure: ${L:-LIPSESTE}"
if [ -z "$L" ] || ! grep -q 'checking whether boxtype u57 uses the HiSilicon still picture path\.\.\. yes' "$L"; then
  echo "OPRIT: in jurnalul configure nu apare boxtype u57 ... yes"; exit 4
fi
grep 'checking whether boxtype' "$L"
cp -p "$L" "$J/enigma2-log.do_configure.txt"
pas 2-ocr-fonturi ". ./env.source && bitbake hds-ocr hdsatelit-fonturi-tiresias"
pas 3-imagine ". ./env.source && bitbake hdsatelit-image"
echo "=== $(date '+%H:%M:%S') TOATE GATA"
ls -la "$HOME"/oe/build-enviroment/builds/hds0110/u57/tmp/deploy/images/u57/hdsatelit-0.1.10-viper4kv20-* 2>/dev/null
