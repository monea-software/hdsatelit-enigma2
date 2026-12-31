#!/bin/bash
# Toata constructia imaginii 0.4.0 din comiterile fixate, cu oprire la primul esec (dupa c2-refacere.sh de la 0.1.6):
#   1. meta-local-040 (pregateste-meta-local-040.sh: intai --uscat, apoi de-adevaratelea); daca exista deja, numai
#      verifica SURSA-040.txt (aceleasi comiteri) si nu-l reface; --din-nou il sterge si il face din nou;
#   2. skinul (exporta-skin-040.sh, la comiterea uneltelor);
#   3. dosarul hds040 (fa-dosar-build-040.sh), numai daca nu exista;
#   4. construieste-040.sh (bitbake enigma2-hdsatelit, hds-ocr + tiresias, hdsatelit-image);
#   5. verifica-pachete-040.sh;
#   6. pregateste-imagine-040.sh --sha <imagine> (zip-ul, kernel.bin, rootfs.tar.bz2, imageversion, marcajul si
#      md5-pc.txt in $HDS_RADACINA/copii-receptor-161/imagine-040, numai daca totul trece);
#   7. verifica-rootfs-040.py pe rootfs.tar.bz2 de acolo (arhiva citita o data in memorie: ~1 minut, nu ~50 ca la
#      0.1.8-0.2.0, cand un pas de peste 2 ore era oprit de uneltele agentilor);
#   8. cauta-nume-rootfs.py pe acelasi rootfs.tar.bz2: oprire la orice nume de imagine, interfata web, plugin sau
#      skin strain ramas in afara exceptiilor (teste/rootfs_nume_exceptii.txt; expresiile din
#      unelte/stb/verifica_fara_concurenti.py), ca pasul 3b din construieste-pachete.sh la actualizari.
# Lista termenilor interzisi NU e in niciun depozit: $HDS_RADACINA/copii-receptor-161/imagine-040-privat/termeni-kit.txt
# (in afara git-ului), altfel cea din imagine-030-privat, imagine-029-privat, imagine-028-privat, imagine-027-privat,
# imagine-026-privat, imagine-025-privat, imagine-024-privat, imagine-023-privat, imagine-022-privat,
# imagine-021-privat, imagine-020-privat, imagine-019-privat, imagine-018-privat, apoi din imagine-017-privat, langa
# ea (HDS_TERMENI o schimba).
# Comiterile se dau ca argumente, fara valori implicite: fara --unelte si --imagine scriptul se opreste.
# Rulare, in WSL, cu WSL tinut pornit din Windows cat dureaza (un `wsl -e sleep` pornit ca proces Windows desprins,
# de pilda in PowerShell: Start-Process -WindowStyle Hidden wsl -ArgumentList '-e','sleep','86400'; la 0.4.0
# constructia tine ore, nu 52 de minute ca la 0.3.0: openssl, expat, libpng si libsoup noi refac mult din sstate):
#   bash toata-constructia-040.sh --unelte <sha-hdsatelit-unelte> --imagine <sha-hdsatelit-image> [--din-nou] [--desprins]
# --desprins: dupa verificarea comiterilor scriptul se porneste din nou desprins de terminal (setsid nohup), cu iesirea
# in $HDS_RADACINA/copii-receptor-161/imagine-040/jurnale/toata-constructia-040.log, si iese pe loc: uneltele
# agentilor opresc comenzile care trec de 2 ore, iar la 0.2.0 asa s-a oprit constructia in pasul 7. Sfarsitul bun e
# randul „TOATE GATA” in jurnal.
set -u
# WebKit (navigatorul web, din 0.2.6) se compileaza din nou in orice dosar nou de build, deci si in hds040: fontconfig
# isi pune calea dosarului in semnatura (la 0.2.6, in hds026, wpewebkit:do_compile a rulat din nou, desi reteta lui
# era aceeasi; ~65 min la -j 8, etapa N1); containerul cere cel putin 22 GB. oe-040.sh are acelasi implicit; aici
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
# comiterile intregi (SURSA-040.txt le are intregi; un inceput de comitere nu s-ar potrivi la verificarea de mai jos)
SU=$(git -c safe.directory=$HDS_RADACINA/hdsatelit-unelte -C $HDS_RADACINA/hdsatelit-unelte rev-parse --verify --quiet "$SU^{commit}")   || { echo "OPRIT: comiterea data la --unelte nu exista in hdsatelit-unelte"; exit 1; }
SI=$(git -c safe.directory=$HDS_RADACINA/hdsatelit-image -C $HDS_RADACINA/hdsatelit-image rev-parse --verify --quiet "$SI^{commit}")   || { echo "OPRIT: comiterea data la --imagine nu exista in hdsatelit-image"; exit 1; }
O=$(cd "$(dirname "$0")" && pwd)
S=$(cd "$O/../scripturi" && pwd)
if [ "$DESPRINS" = 1 ]; then
  JD=$HDS_RADACINA/copii-receptor-161/imagine-040/jurnale
  mkdir -p "$JD" || { echo "OPRIT: nu pot face $JD"; exit 1; }
  JL=$JD/toata-constructia-040.log
  ARG=(--unelte "$SU" --imagine "$SI"); [ "$DIN_NOU" = 1 ] && ARG+=(--din-nou)
  # setsid -f: procesul pleaca din sesiunea lui wsl.exe inainte ca acesta sa iasa (altfel wsl.exe il opreste la iesire)
  setsid -f nohup bash "$O/$(basename "$0")" "${ARG[@]}" > "$JL" 2>&1 < /dev/null
  sleep 2
  echo "pornita desprinsa (setsid -f nohup); jurnalul $JL (sfarsitul bun: TOATE GATA)"
  exit 0
fi
IMG=$HDS_RADACINA/copii-receptor-161/imagine-040
ML=$HOME/oe/build-enviroment/meta-local-040
TERMENI=${HDS_TERMENI:-$HDS_RADACINA/copii-receptor-161/imagine-040-privat/termeni-kit.txt}
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-030-privat/termeni-kit.txt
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
  pas "sterg meta-local-040 (--din-nou)" rm -rf "$ML"
fi
if [ -e "$ML" ]; then
  grep -q "^hdsatelit-unelte: $SU " "$ML/SURSA-040.txt" && grep -q "): $SI\$" "$ML/SURSA-040.txt" \
    || { echo "OPRIT: $ML exista, dar SURSA-040.txt nu e din aceste comiteri (--din-nou il face din nou)"; exit 1; }
  echo "=== meta-local-040 exista deja, din aceleasi comiteri (SURSA-040.txt)"
else
  pas "meta-local-040 uscat" bash "$O/pregateste-meta-local-040.sh" --unelte "$SU" --imagine "$SI" --uscat
  pas "meta-local-040" bash "$O/pregateste-meta-local-040.sh" --unelte "$SU" --imagine "$SI"
fi
pas "skin" bash "$O/exporta-skin-040.sh" "$SU"
if [ -e "$HOME/oe/build-enviroment/builds/hds040" ]; then echo "=== dosarul hds040 exista deja"
else pas "dosarul hds040" bash "$O/fa-dosar-build-040.sh"; fi
pas "constructia" bash "$O/construieste-040.sh"
pas "verifica-pachete" bash "$O/verifica-pachete-040.sh"
pas "pregateste-imagine" bash "$S/pregateste-imagine-040.sh" --sha "$SI" --termeni-kit "$TERMENI"
pas "verifica-rootfs" python3 "$O/verifica-rootfs-040.py" "$IMG/rootfs.tar.bz2" --sha "$SI" --termeni-kit "$TERMENI"
pas "fara nume straine in rootfs" python3 "$O/cauta-nume-rootfs.py" "$IMG/rootfs.tar.bz2" --exceptii "$O/../teste/rootfs_nume_exceptii.txt"
echo "=== $(date '+%H:%M:%S') TOATE GATA: imaginea si md5-pc.txt in $IMG"
