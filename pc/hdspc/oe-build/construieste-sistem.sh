#!/bin/bash
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# construieste-sistem.sh: pachetele de sistem ale unei actualizari prin pachete (lotul securitate-0503). Il cheama
# construieste-pachete.sh cand primeste --sistem "<retete>"; se poate rula si singur (proba unei retete inainte de
# actualizare).
#
# O actualizare prin pachete se construieste cu stratul bazei (meta-local-<NR>, copia din WSL facuta la imagine), deci
# o reteta de sistem adusa la zi in strat (de pilda curl, pentru gaurile de securitate) ajungea pana acum numai cu
# imaginea urmatoare. Aici, numai pentru retetele date:
#   1. un strat de lucru = copia stratului bazei, in care dosarele recipes-local/<reteta> sunt inlocuite cu cele de la
#      comiterea uneltelor (--unelte; --arbore = arborele de lucru, numai pentru probe); restul stratului ramane al
#      bazei, deci nimic altceva nu se schimba fata de imagine;
#   2. un dosar de build separat (builds/hds<NR>/actualizari/sistem/u57): conf-ul lui hds<NR> (acelasi openatv.conf,
#      acelasi DL_DIR si SSTATE_DIR, deci tot ce nu s-a schimbat vine din sstate), stratul de lucru in locul lui
#      meta-local-<NR>, TMPDIR propriu (tmp-ul imaginii ramane neatins);
#   3. bitbake <retete> prin oe-<NR>.sh (pazele lui raman: cel mult doua builduri pe PC, skinul bazei montat);
#   4. lista pachetelor pentru feed (feed_actualizare.py sistem): pachetele retetelor date care sunt in imaginea bazei,
#      cu versiunea din pkgdata, scrisa in --lista (cate o cale pe rand, caile din WSL).
# Retetele trebuie sa fie de sistem si sa poata veni prin actualizare: numele care cer imagine noua (nucleul, driverele,
# glibc, openssl, busybox, opkg, python3 ...; TIPARE_IMAGINE_NOUA din feed_actualizare.py, aceeasi lista ca pe
# receptor) si retetele actualizarii obisnuite (enigma2-hdsatelit, hdsatelit-skin) sunt refuzate. Fiecare reteta are
# dosarul ei recipes-local/<reteta> in strat (la --unelte), cu reteta .bb sau numai cu .bbappend.
#
# Folosire (in WSL, cu `wsl -e sleep <secunde>` tinut deschis din Windows cat dureaza):
#   bash construieste-sistem.sh --baza 0.5.0 --retete "curl glib-2.0" (--unelte <sha> | --arbore) [--lista <fisier>]
#        [--anterioara <dosarul actualizarii N-1>] [--eticheta <nume>] [--uscat] [--asteapta]
#   --unelte     comiterea uneltelor din care se iau dosarele retetelor (trebuie sa vina dupa comiterea bazei)
#   --arbore     dosarele retetelor din arborele de lucru al uneltelor (necomis): numai pentru probe, nu pentru feed
#   --lista      unde se scriu caile pachetelor (implicit builds/hds<NR>/actualizari/sistem/pachete-<eticheta>.txt)
#   --anterioara pachetele cu aceeasi versiune ca in actualizarea de dinainte nu se mai dau (raman de acolo)
#   --eticheta   numele stratului de lucru (implicit primele 12 cifre ale comiterii, sau "arbore")
#   --uscat      numai verificarile si ce ar face; nu scrie nimic in ~/oe si nu porneste bitbake
#   --asteapta   daca ruleaza alt build, asteapta (verifica la un minut, cel mult 8 ore)
# Sfarsitul bun: randul "SISTEM GATA".
set -u
RU=$HDS_RADACINA/hdsatelit-unelte
O=$(cd "$(dirname "$0")" && pwd)
B=$HOME/oe/build-enviroment
BC=/oe/build-enviroment
PM=receptor/imagine-hdsatelit/oe-build/meta-local
GU=(git -c core.autocrlf=false -c safe.directory="$RU" -C "$RU")

BAZA=; RETETE=; SU=; ARBORE=0; LISTA=; ANT=; ET=; USCAT=0; ASTEAPTA=0
while [ $# -gt 0 ]; do
  case "$1" in
    --baza) BAZA=${2:-}; shift 2 ;;
    --retete) RETETE=${2:-}; shift 2 ;;
    --unelte) SU=${2:-}; shift 2 ;;
    --arbore) ARBORE=1; shift ;;
    --lista) LISTA=${2:-}; shift 2 ;;
    --anterioara) ANT=${2:-}; shift 2 ;;
    --eticheta) ET=${2:-}; shift 2 ;;
    --uscat) USCAT=1; shift ;;
    --asteapta) ASTEAPTA=1; shift ;;
    *) echo "argument necunoscut: $1"; exit 2 ;;
  esac
done
[ -n "$BAZA" ] && [ -n "$RETETE" ] || {
  echo "folosire: $0 --baza <x.y.z> --retete \"<r1 r2>\" (--unelte <sha> | --arbore) [--lista <fisier>] [--anterioara <dosar>] [--eticheta <nume>] [--uscat] [--asteapta]"; exit 2; }
echo "$BAZA" | grep -Eq '^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$' || { echo "OPRIT: baza trebuie sa fie x.y.z, nu $BAZA"; exit 2; }
# numele retetelor, inainte de orice folosire fara ghilimele (litere mici, cifre, . + -; despartite prin spatii)
RETETE=$(printf '%s' "$RETETE" | tr -s ' \t\n' '   ' | sed 's/^ //; s/ $//')
echo "$RETETE" | grep -Eq '^[a-z0-9][a-z0-9.+-]*( [a-z0-9][a-z0-9.+-]*)*$' || {
  echo "OPRIT: numele retetelor: litere mici, cifre, . + -, despartite prin spatii (nu: $RETETE)"; exit 2; }
if [ "$ARBORE" = 1 ]; then
  [ -z "$SU" ] || { echo "OPRIT: --unelte si --arbore nu merg impreuna"; exit 2; }
else
  [ -n "$SU" ] || { echo "OPRIT: lipseste --unelte <sha> (sau --arbore, numai pentru probe)"; exit 2; }
fi
NR=$(echo "$BAZA" | tr -d .)
ML=$B/meta-local-$NR
SURSA=$ML/SURSA-$NR.txt
BD=$B/builds/hds$NR/u57
BDC=$BC/builds/hds$NR/u57
SD=$B/builds/hds$NR/actualizari/sistem
SDC=$BC/builds/hds$NR/actualizari/sistem
OE=$O/oe-$NR.sh

echo "=== 1. baza $BAZA (strat meta-local-$NR, build hds$NR); retetele: $RETETE"
for f in "$OE" "$SURSA" "$O/feed_actualizare.py" "$BD/conf/bblayers.conf" "$BD/env.source"; do
  [ -f "$f" ] || { echo "OPRIT: lipseste $f"; exit 1; }
done
MAN=$(ls -t "$BD"/tmp/deploy/images/u57/hdsatelit-"$BAZA"-*.manifest 2>/dev/null | head -1)
[ -n "$MAN" ] || { echo "OPRIT: lipseste manifestul imaginii $BAZA in $BD/tmp/deploy/images/u57"; exit 1; }
SU0=$(sed -n 's/^hdsatelit-unelte: \([0-9a-f]\{40\}\) .*/\1/p' "$SURSA")
[ -n "$SU0" ] || { echo "OPRIT: $SURSA nu are comiterea uneltelor a bazei"; exit 1; }
# numele retetelor: fara cele care cer imagine noua si fara retetele actualizarii obisnuite
VER=$(python3 "$O/feed_actualizare.py" sistem-retete $RETETE 2>&1); COD=$?
echo "$VER" | sed 's/^/  /'
[ "$COD" = 0 ] || { echo "OPRIT: retete care nu pot veni prin actualizare"; exit 1; }
if [ "$ARBORE" = 1 ]; then
  [ -n "$ET" ] || ET=arbore
  echo "  PROBA: dosarele retetelor din ARBORELE DE LUCRU al uneltelor (necomis); pachetele NU sunt pentru feed"
else
  SU=$("${GU[@]}" rev-parse --verify --quiet "$SU^{commit}") || { echo "OPRIT: comiterea uneltelor $SU nu exista"; exit 1; }
  "${GU[@]}" merge-base --is-ancestor "$SU0" "$SU" || { echo "OPRIT: $SU nu vine dupa comiterea uneltelor a bazei $SU0"; exit 1; }
  [ -n "$ET" ] || ET=$(echo "$SU" | cut -c1-12)
fi
echo "$ET" | grep -Eq '^[a-z0-9][a-z0-9.-]{0,39}$' || { echo "OPRIT: eticheta $ET"; exit 2; }
ST=$SD/strat-$ET
STC=$SDC/strat-$ET
[ -n "$LISTA" ] || LISTA=$SD/pachete-$ET.txt
echo "  manifest: $MAN"
echo "  stratul de lucru: $ST (copia lui $ML + dosarele retetelor)"
echo "  build: $SD/u57 (TMPDIR propriu); lista pachetelor: $LISTA"

echo "=== 2. dosarele retetelor"
for r in $RETETE; do
  if [ "$ARBORE" = 1 ]; then
    [ -d "$RU/$PM/recipes-local/$r" ] || { echo "OPRIT: lipseste $PM/recipes-local/$r in arborele de lucru"; exit 1; }
    n=$(find "$RU/$PM/recipes-local/$r" -type f ! -name '*.pyc' | wc -l)
  else
    n=$("${GU[@]}" ls-tree -r --name-only "$SU" -- "$PM/recipes-local/$r" | wc -l)
    [ "$n" -gt 0 ] || { echo "OPRIT: la $SU lipseste $PM/recipes-local/$r"; exit 1; }
  fi
  if [ -d "$ML/recipes-local/$r" ]; then d="inlocuieste dosarul bazei"; else d="dosar nou fata de baza"; fi
  echo "  $r: $n fisiere ($d)"
done
if [ "$USCAT" = 1 ]; then
  echo "=== MOD USCAT: nimic scris, bitbake nepornit"; exit 0
fi

ocupat() {
  if [ "${OE##*/}" = oe-060.sh ]; then
    # cel mult doua constructii odata, niciodata in acelasi dosar (paza-build-060.sh, hotarat 26.10.2026), ca in
    # construieste-pachete.sh; oe-060.sh lucreaza in dosarul modelului implicit (builds/hds060/u57)
    . "$O/paza-build-060.sh"
    alt_build_in "$(dosar_build_060)"
    return
  fi
  [ -n "$(docker ps -q --filter ancestor=hdsatelit/oe-build:5.6)" ] && return 0
  pgrep -f 'bin/bitbake|bitbake-server|bitbake-worker' > /dev/null 2>&1
}
if ocupat; then
  if [ "$ASTEAPTA" = 1 ]; then
    T0=$(date +%s)
    while ocupat; do
      [ $(( $(date +%s) - T0 )) -lt 28800 ] || { echo "OPRIT: alt build ruleaza de peste 8 ore"; exit 1; }
      echo "  $(date '+%H:%M:%S') ruleaza alt build; astept"
      sleep 60
    done
  else
    echo "OPRIT: ruleaza deja un build in acelasi dosar sau doua pe PC; --asteapta asteapta sa se termine"; exit 1
  fi
fi

echo "=== 3. stratul de lucru"
mkdir -p "$SD" || { echo "OPRIT: nu pot face $SD"; exit 1; }
rm -rf "$ST.partial"
cp -a "$ML" "$ST.partial" || { echo "OPRIT: copia stratului bazei a cazut"; exit 1; }
for r in $RETETE; do
  rm -rf "$ST.partial/recipes-local/$r"
  if [ "$ARBORE" = 1 ]; then
    # fisierele urmarite si cele noi neignorate, cu sfarsiturile de rand puse cum le-ar comite git-ul de Windows
    GW=(git -c core.autocrlf=true -c safe.directory="$RU" -C "$RU")
    while IFS= read -r -d '' f; do
      case "$f" in *.pyc|*/__pycache__/*) continue ;; esac
      [ -f "$RU/$f" ] || continue
      t=$ST.partial/${f#"$PM"/}
      mkdir -p "$(dirname "$t")" && cp -p "$RU/$f" "$t" || { echo "OPRIT: copia $f a cazut"; exit 1; }
      grep -Iq . "$t" && sed -i 's/\r$//' "$t"
    done < <("${GW[@]}" ls-files -z -c -o --exclude-standard -- "$PM/recipes-local/$r" | sort -zu)
  else
    "${GU[@]}" archive --format=tar "$SU" -- "$PM/recipes-local/$r" | tar -x -C "$ST.partial" --strip-components=4 \
      || { echo "OPRIT: git archive pentru $r a cazut"; exit 1; }
  fi
  [ -d "$ST.partial/recipes-local/$r" ] || { echo "OPRIT: dosarul $r nu a iesit in stratul de lucru"; exit 1; }
done
# stratul de lucru difera de al bazei numai in dosarele retetelor
RX=$(echo $RETETE | sed 's/[.+]/\\&/g; s/ /|/g')
DIF=$(diff -rq "$ML" "$ST.partial" 2>&1 | grep -v -E "recipes-local/($RX)([/: ]|\$)|recipes-local: ($RX)\$")
[ -z "$DIF" ] || { echo "$DIF" | sed 's/^/  /'; echo "OPRIT: stratul de lucru difera de al bazei si in afara dosarelor retetelor"; exit 1; }
CR=$(grep -rlI $'\r' "$ST.partial/recipes-local" 2>/dev/null | head -5)
[ -z "$CR" ] || { echo "$CR" | sed 's/^/  /'; echo "OPRIT: fisiere text cu CR in stratul de lucru"; exit 1; }
{
  echo "strat de lucru pentru pachetele de sistem ale unei actualizari pe baza $BAZA, facut de construieste-sistem.sh"
  echo "data: $(date '+%Y-%m-%d %H:%M:%S %z')"
  echo "stratul bazei: $ML ($(sed -n 's/^hdsatelit-unelte: //p' "$SURSA"))"
  if [ "$ARBORE" = 1 ]; then echo "retetele: PROBA, din arborele de lucru al uneltelor"; else echo "retetele: hdsatelit-unelte $SU"; fi
  echo "dosarele inlocuite: $RETETE"
} > "$ST.partial/SURSA-sistem.txt"
rm -rf "$ST"
mv "$ST.partial" "$ST" || { echo "OPRIT: nu pot muta stratul de lucru"; exit 1; }
echo "  gata: $ST"

echo "=== 4. dosarul de build"
mkdir -p "$SD/u57/conf" || { echo "OPRIT: nu pot face $SD/u57/conf"; exit 1; }
n=$(grep -o "$BC/meta-local-$NR " "$BD/conf/bblayers.conf" | wc -l)
[ "$n" = 1 ] || { echo "OPRIT: $BC/meta-local-$NR apare de $n ori in bblayers.conf din hds$NR (astept 1)"; exit 1; }
sed "s#$BC/meta-local-$NR #$STC #" "$BD/conf/bblayers.conf" > "$SD/u57/conf/bblayers.conf.nou" \
  && mv "$SD/u57/conf/bblayers.conf.nou" "$SD/u57/conf/bblayers.conf" || { echo "OPRIT: bblayers.conf"; exit 1; }
grep -q "$STC " "$SD/u57/conf/bblayers.conf" || { echo "OPRIT: stratul de lucru nu e in bblayers.conf"; exit 1; }
if [ -e "$BD/conf/site.conf" ]; then
  cat "$BD/conf/site.conf" > "$SD/u57/conf/site.conf" || { echo "OPRIT: site.conf"; exit 1; }
fi
printf '%s\n' "# construieste-sistem.sh: build separat pentru pachetele de sistem ale actualizarilor bazei $BAZA" \
  "# (acelasi conf ca hds$NR, alt strat in bblayers.conf, alt TMPDIR)" \
  "TOPDIR = \"$SDC/u57\"" "require $BDC/conf/openatv.conf" "TMPDIR = \"$SDC/u57/tmp\"" > "$SD/u57/conf/local.conf"
echo "  $SD/u57/conf: bblayers.conf (stratul de lucru in locul lui meta-local-$NR), site.conf, local.conf"

echo "=== 5. $(date '+%H:%M:%S') bitbake $RETETE (jurnalul $SD/bitbake-$ET.log)"
TINTE=
for r in $RETETE; do
  # reteta se cheama ca dosarul ei; un dosar numai cu .bbappend construieste reteta pe care o schimba
  TINTE="$TINTE $r"
done
HDS_SKIN_SHA=$SU0 bash "$OE" "cd $SDC/u57 && . $BDC/env.source && bitbake$TINTE" > "$SD/bitbake-$ET.log" 2>&1
COD=$?
echo "=== $(date '+%H:%M:%S') bitbake gata, cod $COD"
tail -5 "$SD/bitbake-$ET.log"
grep -E '^(WARNING|ERROR)' "$SD/bitbake-$ET.log" | cut -c1-220 | sed 's/^/   /'
[ $COD -eq 0 ] || { echo "OPRIT la bitbake (vezi $SD/bitbake-$ET.log)"; exit $COD; }

echo "=== 6. pachetele pentru feed"
ARGS=(sistem --pkgdata "$SD/u57/tmp/pkgdata/u57" --deploy "$SD/u57/tmp/deploy/ipk" --manifest "$MAN" --lista "$LISTA")
[ -n "$ANT" ] && ARGS+=(--anterioara "$ANT")
python3 "$O/feed_actualizare.py" "${ARGS[@]}" $RETETE || { echo "OPRIT: lista pachetelor de sistem"; exit 1; }
echo "=== $(date '+%H:%M:%S') SISTEM GATA: $(wc -l < "$LISTA") pachete in $LISTA$([ "$ARBORE" = 1 ] && echo ' (PROBA din arborele de lucru, nu pentru feed)')"
