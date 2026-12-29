#!/bin/bash
# Constructia 0.6.0 (dupa construieste-050.sh): trei pasi bitbake in dosarul hds060/u57, oprire la primul esec.
#   1. bitbake enigma2-hdsatelit; apoi se citeste jurnalul configure: fara "checking whether boxtype u57 ... yes" nu se
#      trece mai departe (paza do_configure din reteta opreste si ea constructia, aici se vede si randul);
#   2. bitbake hds-ocr hdsatelit-fonturi-tiresias hdsatelit-jurnal (hdsatelit-jurnal din 0.5.0, ramane);
#   3. bitbake hdsatelit-image (zip-ul in hds060/u57/tmp/deploy/images/u57, de unde il ia pregateste-imagine-060.sh).
# Comiterea uneltelor (pentru skin) = randul hdsatelit-unelte din meta-local-060/SURSA-060.txt, aceeasi pe care o cere
# oe-060.sh; nu se ia din variabile (wsl.exe nu trimite variabilele din Git Bash).
# Ca la 0.5.0: inainte de fiecare pas se asteapta (cel mult HDS_ASTEAPTA_MIN minute, implicit 240) sa se termine
# alt build pornit pe PC (un container hdsatelit/oe-build:5.6 sau un bitbake in WSL, de pilda construieste-pachete.sh
# al coordonatorului), in loc sa cada: oe-060.sh refuza oricum un al doilea build deodata.
# Jurnalele: $HDS_RADACINA/copii-receptor-161/imagine-060/jurnale/build-<pas>.log (langa imagine, in afara git-ului;
# HDS_JURNALE le muta, de pilda la proba).
# Rulare, in WSL, cu `wsl -e sleep <secunde>` tinut deschis din Windows cat dureaza (sau prin toata-constructia-060.sh
# --desprins):
#   bash $HDS_RADACINA/hdsatelit-unelte/receptor/imagine-hdsatelit/oe-build/construieste-060.sh
# Alt model (HDS_MODEL, model-060.sh): dosarul hds060<sufix>/<masina>, stratul meta-local-060<sufix>, jurnalele implicite
# in imagine-060<sufix>/jurnale; oe-060.sh primeste acelasi HDS_MODEL din mediu. Pe alta masina (V40: u571) randul cerut
# din jurnalul configure e "boxtype u571 ... yes" (configure.ac din imagine are u571 in lista HiSilicon).
set -u
. "$(cd "$(dirname "$0")" && pwd)/model-060.sh"
SURSA=$HOME/oe/build-enviroment/meta-local-060$HDS_SUF/SURSA-060.txt
SU=$(sed -n 's/^hdsatelit-unelte: \([0-9a-f]\{40\}\) .*/\1/p' "$SURSA" 2>/dev/null)
[ -n "$SU" ] || { echo "OPRIT: lipseste meta-local-060$HDS_SUF/SURSA-060.txt (pregateste-meta-local-060.sh)"; exit 1; }
# lotul imagine-060-sf8008m: la un model legat de o actualizare, skinul e al actualizarii cand SURSA-060.txt are randul
# "skinul:" (skinul de la unelte e altul, mai nou); altfel skinul de la unelte, ca pana acum
SK=$(sed -n 's/^skinul: \([0-9a-f]\{40\}\) .*/\1/p' "$SURSA" 2>/dev/null); SK=${SK:-$SU}
[ "$SK" = "$SU" ] || echo "=== skinul: $SK (al actualizarii, din SURSA-060.txt)"
echo "=== model: $HDS_MODEL ($HDS_NUME); unelte (din SURSA-060.txt): $SU"
grep '^hdsatelit-image' "$SURSA"
grep -E '^(PROBA|petic)' "$SURSA"
O=$(cd "$(dirname "$0")" && pwd)
J=${HDS_JURNALE:-$HDS_RADACINA/copii-receptor-161/imagine-060$HDS_SUF/jurnale}
mkdir -p "$J"
W=$HOME/oe/build-enviroment/builds/hds060$HDS_SUF/$HDS_MASINA/tmp/work
ASTEAPTA_MIN=${HDS_ASTEAPTA_MIN:-240}
# cel mult doua constructii odata, niciodata in acelasi dosar (paza-build-060.sh, hotarat 26.10.2026)
. "$O/paza-build-060.sh"
alt_build() { alt_build_in "/oe/build-enviroment/builds/hds060$HDS_SUF/$HDS_MASINA"; }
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
  HDS_SKIN_SHA=$SK bash "$O/oe-060.sh" "$@" > "$J/build-$nume.log" 2>&1
  local cod=$?
  echo "=== $(date '+%H:%M:%S') gata: $nume, cod $cod"
  tail -5 "$J/build-$nume.log"
  grep -E '^(WARNING|ERROR)' "$J/build-$nume.log" | cut -c1-220 | sed 's/^/   /'
  [ $cod -eq 0 ] || { echo "OPRIT la $nume"; exit $cod; }
}
pas 1-enigma2 ". ./env.source && bitbake enigma2-hdsatelit"
L=$(ls -t "$W"/$HDS_MASINA-oe-linux-gnueabi/enigma2-hdsatelit/*/temp/log.do_configure 2>/dev/null | head -1)
echo "=== jurnalul configure: ${L:-LIPSESTE}"
if [ -z "$L" ] || ! grep -q "checking whether boxtype $HDS_MASINA uses the HiSilicon still picture path\.\.\. yes" "$L"; then
  echo "OPRIT: in jurnalul configure nu apare boxtype $HDS_MASINA ... yes"; exit 4
fi
grep 'checking whether boxtype' "$L"
cp -p "$L" "$J/enigma2-log.do_configure.txt"
# lotul imagine-060-v10: paza memoriei video (lib/dvb/hdspazavideo.h) se lasa numai pe viper4k, prin
# -DHDS_FARA_MEMORIE_ES=1 din reteta (CXXFLAGS:append:viper4k): in jurnalul do_compile al lui enigma2-hdsatelit trebuie
# sa apara la compilarea lui decoder.cpp si servicemp3.cpp pe viper4k si sa nu apara deloc pe celelalte masini.
# Lotul imagine-060-sf8008: la fel pe sf8008 (Octagon SF8008, aceeasi platforma libreader; CXXFLAGS:append:sf8008).
# Lotul imagine-060-sf8008m: la fel pe sf8008m (Octagon SF8008 MINI 4K; CXXFLAGS:append:sf8008m).
LC=$(dirname "$L")/log.do_compile
if [ ! -f "$LC" ]; then
  echo "OPRIT: lipseste $LC (jurnalul compilarii enigma2-hdsatelit)"; exit 4
fi
nmac=$(grep -E '(decoder|servicemp3)\.cpp' "$LC" | grep -c -- '-DHDS_FARA_MEMORIE_ES=1')
ntot=$(grep -c -- 'HDS_FARA_MEMORIE_ES' "$LC")
if [ "$HDS_MASINA" = viper4k ] || [ "$HDS_MASINA" = sf8008 ] || [ "$HDS_MASINA" = sf8008m ]; then
  [ "$nmac" -ge 2 ] || { echo "OPRIT: pe $HDS_MASINA -DHDS_FARA_MEMORIE_ES=1 nu apare la decoder.cpp si servicemp3.cpp ($nmac)"; exit 4; }
  echo "=== $HDS_MASINA: -DHDS_FARA_MEMORIE_ES=1 la compilarea lui decoder.cpp si servicemp3.cpp ($nmac randuri)"
else
  [ "$ntot" = 0 ] || { echo "OPRIT: pe $HDS_MASINA HDS_FARA_MEMORIE_ES apare in compilare ($ntot randuri); paza memoriei video ar fi oprita"; exit 4; }
  echo "=== $HDS_MASINA: fara HDS_FARA_MEMORIE_ES la compilare (paza memoriei video neschimbata)"
fi
cp -p "$LC" "$J/enigma2-log.do_compile.txt"
pas 2-ocr-fonturi-jurnal ". ./env.source && bitbake hds-ocr hdsatelit-fonturi-tiresias hdsatelit-jurnal"
pas 3-imagine ". ./env.source && bitbake hdsatelit-image"
echo "=== $(date '+%H:%M:%S') TOATE GATA"
ls -la "$HOME"/oe/build-enviroment/builds/hds060$HDS_SUF/$HDS_MASINA/tmp/deploy/images/$HDS_MASINA/hdsatelit-$HDS_VERSIUNE-$HDS_MODEL-* 2>/dev/null
