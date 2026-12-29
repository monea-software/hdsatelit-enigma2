#!/bin/bash
# Constructia 0.5.0 (dupa construieste-040.sh): trei pasi bitbake in dosarul hds050/u57, oprire la primul esec.
#   1. bitbake enigma2-hdsatelit; apoi se citeste jurnalul configure: fara "checking whether boxtype u57 ... yes" nu se
#      trece mai departe (paza do_configure din reteta opreste si ea constructia, aici se vede si randul);
#   2. bitbake hds-ocr hdsatelit-fonturi-tiresias hdsatelit-jurnal (hdsatelit-jurnal e nou in 0.5.0);
#   3. bitbake hdsatelit-image (zip-ul in hds050/u57/tmp/deploy/images/u57, de unde il ia pregateste-imagine-050.sh).
# Comiterea uneltelor (pentru skin) = randul hdsatelit-unelte din meta-local-050/SURSA-050.txt, aceeasi pe care o cere
# oe-050.sh; nu se ia din variabile (wsl.exe nu trimite variabilele din Git Bash).
# Nou fata de 0.4.0: inainte de fiecare pas se asteapta (cel mult HDS_ASTEAPTA_MIN minute, implicit 240) sa se termine
# alt build pornit pe PC (un container hdsatelit/oe-build:5.6 sau un bitbake in WSL, de pilda construieste-pachete.sh
# al coordonatorului), in loc sa cada: oe-050.sh refuza oricum un al doilea build deodata.
# Jurnalele: $HDS_RADACINA/copii-receptor-161/imagine-050/jurnale/build-<pas>.log (langa imagine, in afara git-ului;
# HDS_JURNALE le muta, de pilda la proba).
# Rulare, in WSL, cu `wsl -e sleep <secunde>` tinut deschis din Windows cat dureaza (sau prin toata-constructia-050.sh
# --desprins):
#   bash $HDS_RADACINA/hdsatelit-unelte/receptor/imagine-hdsatelit/oe-build/construieste-050.sh
set -u
SURSA=$HOME/oe/build-enviroment/meta-local-050/SURSA-050.txt
SU=$(sed -n 's/^hdsatelit-unelte: \([0-9a-f]\{40\}\) .*/\1/p' "$SURSA" 2>/dev/null)
[ -n "$SU" ] || { echo "OPRIT: lipseste meta-local-050/SURSA-050.txt (pregateste-meta-local-050.sh)"; exit 1; }
echo "=== unelte (din SURSA-050.txt): $SU"
grep '^hdsatelit-image' "$SURSA"
grep -E '^(PROBA|petic)' "$SURSA"
O=$(cd "$(dirname "$0")" && pwd)
J=${HDS_JURNALE:-$HDS_RADACINA/copii-receptor-161/imagine-050/jurnale}
mkdir -p "$J"
W=$HOME/oe/build-enviroment/builds/hds050/u57/tmp/work
ASTEAPTA_MIN=${HDS_ASTEAPTA_MIN:-240}
alt_build() {
  [ -n "$(docker ps -q --filter ancestor=hdsatelit/oe-build:5.6 2>/dev/null)" ] && return 0
  pgrep -f 'bin/bitbake|bitbake-server|bitbake-worker' > /dev/null 2>&1 && return 0
  return 1
}
asteapta() {
  local m=0
  while alt_build; do
    [ $m = 0 ] && { echo "=== $(date '+%H:%M:%S') ruleaza alt build pe PC; astept (cel mult $ASTEAPTA_MIN min)"; docker ps --filter ancestor=hdsatelit/oe-build:5.6 --format '   {{.Names}} {{.Status}}'; }
    [ $m -ge "$ASTEAPTA_MIN" ] && { echo "OPRIT: alt build ruleaza de peste $ASTEAPTA_MIN min"; exit 5; }
    sleep 60; m=$((m + 1))
  done
  [ $m -gt 0 ] && echo "=== $(date '+%H:%M:%S') celalalt build s-a terminat dupa ~$m min"
  return 0
}
pas() {
  local nume="$1"; shift
  asteapta
  echo "=== $(date '+%H:%M:%S') incepe: $nume"
  HDS_SKIN_SHA=$SU bash "$O/oe-050.sh" "$@" > "$J/build-$nume.log" 2>&1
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
pas 2-ocr-fonturi-jurnal ". ./env.source && bitbake hds-ocr hdsatelit-fonturi-tiresias hdsatelit-jurnal"
pas 3-imagine ". ./env.source && bitbake hdsatelit-image"
echo "=== $(date '+%H:%M:%S') TOATE GATA"
ls -la "$HOME"/oe/build-enviroment/builds/hds050/u57/tmp/deploy/images/u57/hdsatelit-0.5.0-viper4kv20-* 2>/dev/null
