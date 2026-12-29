#!/bin/bash
# Toata constructia imaginii 0.3.0 din comiterile fixate, cu oprire la primul esec (dupa c2-refacere.sh de la 0.1.6):
#   1. meta-local-030 (pregateste-meta-local-030.sh: intai --uscat, apoi de-adevaratelea); daca exista deja, numai
#      verifica SURSA-030.txt (aceleasi comiteri) si nu-l reface; --din-nou il sterge si il face din nou;
#   2. skinul (exporta-skin-030.sh, la comiterea uneltelor);
#   3. dosarul hds030 (fa-dosar-build-030.sh), numai daca nu exista;
#   4. construieste-030.sh (bitbake enigma2-hdsatelit, hds-ocr + tiresias, hdsatelit-image);
#   5. verifica-pachete-030.sh;
#   6. pregateste-imagine-030.sh --sha <imagine> (zip-ul, kernel.bin, rootfs.tar.bz2, imageversion, marcajul si
#      md5-pc.txt in $HDS_RADACINA/copii-receptor-161/imagine-030, numai daca totul trece);
#   7. verifica-rootfs-030.py pe rootfs.tar.bz2 de acolo (arhiva citita o data in memorie: ~1 minut, nu ~50 ca la
#      0.1.8-0.2.0, cand un pas de peste 2 ore era oprit de uneltele agentilor).
# Lista termenilor interzisi NU e in niciun depozit: $HDS_RADACINA/copii-receptor-161/imagine-030-privat/termeni-kit.txt
# (in afara git-ului), altfel cea din imagine-029-privat, imagine-028-privat, imagine-027-privat, imagine-026-privat,
# imagine-025-privat, imagine-024-privat, imagine-023-privat, imagine-022-privat, imagine-021-privat,
# imagine-020-privat, imagine-019-privat, imagine-018-privat, apoi din imagine-017-privat, langa ea (HDS_TERMENI o
# schimba).
# Comiterile se dau ca argumente, fara valori implicite: fara --unelte si --imagine scriptul se opreste.
# Rulare, in WSL, cu WSL tinut pornit din Windows cat dureaza (un `wsl -e sleep` pornit ca proces Windows desprins,
# de pilda in PowerShell: Start-Process -WindowStyle Hidden wsl -ArgumentList '-e','sleep','28800'):
#   bash toata-constructia-030.sh --unelte <sha-hdsatelit-unelte> --imagine <sha-hdsatelit-image> [--din-nou] [--desprins]
# --desprins: dupa verificarea comiterilor scriptul se porneste din nou desprins de terminal (setsid nohup), cu iesirea
# in $HDS_RADACINA/copii-receptor-161/imagine-030/jurnale/toata-constructia-030.log, si iese pe loc: uneltele
# agentilor opresc comenzile care trec de 2 ore, iar la 0.2.0 asa s-a oprit constructia in pasul 7. Sfarsitul bun e
# randul „TOATE GATA” in jurnal.
set -u
# WebKit (navigatorul web, din 0.2.6) se compileaza din nou in orice dosar nou de build, deci si in hds030: fontconfig
# isi pune calea dosarului in semnatura (la 0.2.6, in hds026, wpewebkit:do_compile a rulat din nou, desi reteta lui
# era aceeasi; ~65 min la -j 8, etapa N1); containerul cere cel putin 22 GB. oe-030.sh are acelasi implicit; aici
# se da mai departe si unui OE_MEM pus de mana.
export OE_MEM=${OE_MEM:-22g}
SU=
SI=
DIN_NOU=0
DESPRINS=0
while [ $# -gt 0 ]; do
  case "$1" in
    --unelte) SU=${2:-}; shift 2 ;;
    --imagine) SI=${2:-}; shift 2 ;;
    --din-nou) DIN_NOU=1; shift ;;
    --desprins) DESPRINS=1; shift ;;
    *) echo "argument necunoscut: $1"; exit 2 ;;
  esac
done
[ -n "$SU" ] && [ -n "$SI" ] || { echo "OPRIT: folosire: $0 --unelte <sha-hdsatelit-unelte> --imagine <sha-hdsatelit-image> [--din-nou] [--desprins] (comiterile nu au valori implicite)"; exit 2; }
# comiterile intregi (SURSA-030.txt le are intregi; un inceput de comitere nu s-ar potrivi la verificarea de mai jos)
SU=$(git -c safe.directory=$HDS_RADACINA/hdsatelit-unelte -C $HDS_RADACINA/hdsatelit-unelte rev-parse --verify --quiet "$SU^{commit}")   || { echo "OPRIT: comiterea data la --unelte nu exista in hdsatelit-unelte"; exit 1; }
SI=$(git -c safe.directory=$HDS_RADACINA/hdsatelit-image -C $HDS_RADACINA/hdsatelit-image rev-parse --verify --quiet "$SI^{commit}")   || { echo "OPRIT: comiterea data la --imagine nu exista in hdsatelit-image"; exit 1; }
O=$(cd "$(dirname "$0")" && pwd)
S=$(cd "$O/../scripturi" && pwd)
if [ "$DESPRINS" = 1 ]; then
  JD=$HDS_RADACINA/copii-receptor-161/imagine-030/jurnale
  mkdir -p "$JD" || { echo "OPRIT: nu pot face $JD"; exit 1; }
  JL=$JD/toata-constructia-030.log
  ARG=(--unelte "$SU" --imagine "$SI"); [ "$DIN_NOU" = 1 ] && ARG+=(--din-nou)
  # setsid -f: procesul pleaca din sesiunea lui wsl.exe inainte ca acesta sa iasa (altfel wsl.exe il opreste la iesire)
  setsid -f nohup bash "$O/$(basename "$0")" "${ARG[@]}" > "$JL" 2>&1 < /dev/null
  sleep 2
  echo "pornita desprinsa (setsid -f nohup); jurnalul $JL (sfarsitul bun: TOATE GATA)"
  exit 0
fi
IMG=$HDS_RADACINA/copii-receptor-161/imagine-030
ML=$HOME/oe/build-enviroment/meta-local-030
TERMENI=${HDS_TERMENI:-$HDS_RADACINA/copii-receptor-161/imagine-030-privat/termeni-kit.txt}
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-029-privat/termeni-kit.txt
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-028-privat/termeni-kit.txt
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-027-privat/termeni-kit.txt
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-026-privat/termeni-kit.txt
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-025-privat/termeni-kit.txt
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-024-privat/termeni-kit.txt
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-023-privat/termeni-kit.txt
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-022-privat/termeni-kit.txt
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-021-privat/termeni-kit.txt
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-020-privat/termeni-kit.txt
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-019-privat/termeni-kit.txt
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-018-privat/termeni-kit.txt
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-017-privat/termeni-kit.txt
[ -f "$TERMENI" ] || { echo "OPRIT: lipseste lista termenilor interzisi (HDS_TERMENI)"; exit 1; }
pas() { echo "=== $(date '+%H:%M:%S') $1"; shift; "$@"; local c=$?; echo "=== cod $c"; [ $c -eq 0 ] || { echo "OPRIT"; exit $c; }; }
echo "unelte $SU, imagine $SI"
if [ -e "$ML" ] && [ "$DIN_NOU" = 1 ]; then
  pas "sterg meta-local-030 (--din-nou)" rm -rf "$ML"
fi
if [ -e "$ML" ]; then
  grep -q "^hdsatelit-unelte: $SU " "$ML/SURSA-030.txt" && grep -q "): $SI\$" "$ML/SURSA-030.txt" \
    || { echo "OPRIT: $ML exista, dar SURSA-030.txt nu e din aceste comiteri (--din-nou il face din nou)"; exit 1; }
  echo "=== meta-local-030 exista deja, din aceleasi comiteri (SURSA-030.txt)"
else
  pas "meta-local-030 uscat" bash "$O/pregateste-meta-local-030.sh" --unelte "$SU" --imagine "$SI" --uscat
  pas "meta-local-030" bash "$O/pregateste-meta-local-030.sh" --unelte "$SU" --imagine "$SI"
fi
pas "skin" bash "$O/exporta-skin-030.sh" "$SU"
if [ -e "$HOME/oe/build-enviroment/builds/hds030" ]; then echo "=== dosarul hds030 exista deja"
else pas "dosarul hds030" bash "$O/fa-dosar-build-030.sh"; fi
pas "constructia" bash "$O/construieste-030.sh"
pas "verifica-pachete" bash "$O/verifica-pachete-030.sh"
pas "pregateste-imagine" bash "$S/pregateste-imagine-030.sh" --sha "$SI" --termeni-kit "$TERMENI"
pas "verifica-rootfs" python3 "$O/verifica-rootfs-030.py" "$IMG/rootfs.tar.bz2" --sha "$SI" --termeni-kit "$TERMENI"
echo "=== $(date '+%H:%M:%S') TOATE GATA: imaginea si md5-pc.txt in $IMG"
