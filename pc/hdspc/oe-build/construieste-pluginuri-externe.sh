#!/bin/bash
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# construieste-pluginuri-externe.sh: pachetele feedului de pluginuri externe (programe ale altora, construite de noi
# din sursa lor publica): enigma2-plugin-softcams-oscam, enigma2-plugin-softcams-oscam-emu,
# enigma2-plugin-extensions-openwebif si python3-cheetah (de care are nevoie OpenWebif), pe arhitectura procesorului
# (TUNE_PKGARCH, cortexa15hf-neon-vfpv4 la Amiko Viper 4K V10/V20/V30/V40). Il cheama
# receptor/imagine-hdsatelit/unelte/oscam_actualizare.py; se poate rula si singur.
#
# Ce face, cu oprire la prima nepotrivire:
#   1. copiaza stratul oe-build/meta-pluginuri-externe din arborele de lucru al uneltelor in
#      ~/oe/build-enviroment/meta-pluginuri-externe (fara CR la capat de rand); stratul NU e al niciunei imagini;
#   2. dosarul de build separat builds/hds060/pluginuri/u57: conf-ul lui hds060 (acelasi openatv.conf, DL_DIR,
#      SSTATE_DIR, deci tot ce nu e al pluginurilor vine din sstate), bblayers.conf al lui hds060 plus stratul de la 1,
#      TMPDIR propriu (tmp-ul imaginii ramane neatins);
#   3. versiuni.conf (citit de bitbake cu -R): SRCREV, PV, PR si OSCAM_VERSIUNE ale retetelor OSCam, SRCREV, PV, PKGV
#      si PR ale celorlalte (--reteta), date pe linia de comanda (fara ele, cele scrise in retete);
#   4. bitbake prin oe-060.sh (pazele lui raman: un singur build pe PC); jurnalul in builds/hds060/pluginuri/jurnale;
#   5. lista pachetelor facute (caile din WSL) in --lista; sfarsitul bun e randul "PLUGINURI GATA".
#
# Folosire (in WSL):
#   bash construieste-pluginuri-externe.sh [--oscam <sha> <versiune> <pr>] [--emu <sha> <versiune> <pr>]
#        [--reteta <reteta> <sha|-> <pv|-> <pkgv|-> <pr>]... [--lista <fisier>] [--asteapta] [--uscat]
#   versiunea OSCam e cea tiparita de OSCam (2.26.09-11968, 2.26.07-11966-802); PV = aceeasi cu puncte.
#   --reteta: alta reteta a stratului, de ex. enigma2-plugin-extensions-openwebif <sha> 2.4.0+git364
#   2.4.0-git364+49eb4aa r1 sau python3-cheetah - - 3.2.6.post2 r1 ("-" = valoarea din reteta).
#   Fara nicio reteta pe linia de comanda: toate retetele de mai sus, cu valorile din retete.
set -u
RU=$HDS_RADACINA/hdsatelit-unelte
O=$(cd "$(dirname "$0")" && pwd)
B=$HOME/oe/build-enviroment
BC=/oe/build-enviroment
STRAT_SURSA=$O/meta-pluginuri-externe
STRAT=$B/meta-pluginuri-externe
STRATC=$BC/meta-pluginuri-externe
BD=$B/builds/hds060/u57
BDC=$BC/builds/hds060/u57
PD=$B/builds/hds060/pluginuri
PDC=$BC/builds/hds060/pluginuri
OE=$O/oe-060.sh
SURSA=$B/meta-local-060/SURSA-060.txt
ARH=cortexa15hf-neon-vfpv4

OSHA=; OVER=; OPR=; ESHA=; EVER=; EPR=; LISTA=; ASTEAPTA=0; USCAT=0; ALTE=
while [ $# -gt 0 ]; do
  case "$1" in
    --oscam) OSHA=${2:-}; OVER=${3:-}; OPR=${4:-}; shift 4 ;;
    --emu) ESHA=${2:-}; EVER=${3:-}; EPR=${4:-}; shift 4 ;;
    --reteta) [ $# -ge 6 ] || { echo "--reteta cere <reteta> <sha|-> <pv|-> <pkgv|-> <pr>"; exit 2; }
      ALTE="$ALTE $2|$3|$4|$5|$6"; shift 6 ;;
    --lista) LISTA=${2:-}; shift 2 ;;
    --asteapta) ASTEAPTA=1; shift ;;
    --uscat) USCAT=1; shift ;;
    *) echo "argument necunoscut: $1"; exit 2 ;;
  esac
done
verifica_versiune() {  # sha versiune pr
  echo "$1" | grep -Eq '^[0-9a-f]{40}$' || { echo "OPRIT: comiterea trebuie sa aiba 40 de cifre hexazecimale: $1"; exit 2; }
  echo "$2" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+-[0-9]+(-[0-9]+)?$' || { echo "OPRIT: versiunea OSCam $2 nu are forma 2.26.09-11968[-802]"; exit 2; }
  echo "$3" | grep -Eq '^r[0-9]{1,3}$' || { echo "OPRIT: PR trebuie sa fie r<numar>: $3"; exit 2; }
}
[ -z "$OSHA" ] || verifica_versiune "$OSHA" "$OVER" "$OPR"
[ -z "$ESHA" ] || verifica_versiune "$ESHA" "$EVER" "$EPR"
for a in $ALTE; do  # reteta|sha|pv|pkgv|pr
  IFS='|' read -r r sha pv pkgv pr <<< "$a"
  echo "$r" | grep -Eq '^[a-z0-9][a-z0-9.+-]*$' || { echo "OPRIT: nume de reteta rau: $r"; exit 2; }
  [ "$sha" = - ] || echo "$sha" | grep -Eq '^[0-9a-f]{40}$' \
    || { echo "OPRIT: $r: comiterea trebuie sa aiba 40 de cifre hexazecimale: $sha"; exit 2; }
  for v in "$pv" "$pkgv"; do
    [ "$v" = - ] || echo "$v" | grep -Eq '^[0-9][A-Za-z0-9.+~-]*$' || { echo "OPRIT: $r: versiune rea: $v"; exit 2; }
  done
  echo "$pr" | grep -Eq '^r[0-9]{1,3}$' || { echo "OPRIT: $r: PR trebuie sa fie r<numar>: $pr"; exit 2; }
done
[ -n "$LISTA" ] || LISTA=$PD/pachete.txt
TOATE="enigma2-plugin-softcams-oscam enigma2-plugin-softcams-oscam-emu enigma2-plugin-extensions-openwebif python3-cheetah"
RETETE=
[ -z "$OSHA" ] || RETETE="$RETETE enigma2-plugin-softcams-oscam"
[ -z "$ESHA" ] || RETETE="$RETETE enigma2-plugin-softcams-oscam-emu"
for a in $ALTE; do RETETE="$RETETE ${a%%|*}"; done
RETETE=${RETETE# }
[ -n "$RETETE" ] || RETETE=$TOATE

echo "=== 1. stratul $STRAT_SURSA"
for f in "$OE" "$SURSA" "$BD/conf/bblayers.conf" "$BD/conf/openatv.conf" "$BD/env.source" "$STRAT_SURSA/conf/layer.conf"; do
  [ -f "$f" ] || { echo "OPRIT: lipseste $f"; exit 1; }
done
SU0=$(sed -n 's/^hdsatelit-unelte: \([0-9a-f]\{40\}\) .*/\1/p' "$SURSA")
[ -n "$SU0" ] || { echo "OPRIT: $SURSA nu are comiterea uneltelor (HDS_SKIN_SHA pentru oe-060.sh)"; exit 1; }
CONF="# scris de construieste-pluginuri-externe.sh $(date '+%Y-%m-%d %H:%M:%S'); citit cu bitbake -R"
adauga() {  # reteta sha versiune pr
  local pv
  pv=$(echo "$3" | tr '-' '.')
  CONF="$CONF
SRCREV:pn-$1 = \"$2\"
OSCAM_VERSIUNE:pn-$1 = \"$3\"
PV:pn-$1 = \"$pv\"
PR:pn-$1 = \"$4\""
}
[ -z "$OSHA" ] || adauga enigma2-plugin-softcams-oscam "$OSHA" "$OVER" "$OPR"
[ -z "$ESHA" ] || adauga enigma2-plugin-softcams-oscam-emu "$ESHA" "$EVER" "$EPR"
for a in $ALTE; do
  IFS='|' read -r r sha pv pkgv pr <<< "$a"
  [ "$sha" = - ] || CONF="$CONF
SRCREV:pn-$r = \"$sha\""
  [ "$pv" = - ] || CONF="$CONF
PV:pn-$r = \"$pv\""
  [ "$pkgv" = - ] || CONF="$CONF
PKGV:pn-$r = \"$pkgv\""
  CONF="$CONF
PR:pn-$r = \"$pr\""
done
echo "  retete: $RETETE"
echo "$CONF" | sed 's/^/  | /'
if [ "$USCAT" = 1 ]; then
  echo "=== MOD USCAT: nimic scris, bitbake nepornit"; exit 0
fi

ocupat() {
  if [ "${OE##*/}" = oe-060.sh ]; then
    # cel mult doua constructii odata, niciodata in acelasi dosar (paza-build-060.sh, hotarat 26.10.2026)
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

rm -rf "$STRAT.partial"
mkdir -p "$STRAT.partial" || { echo "OPRIT: nu pot face $STRAT.partial"; exit 1; }
( cd "$STRAT_SURSA" && find . -type f ! -name '*.pyc' ! -path '*/__pycache__/*' -print0 ) | while IFS= read -r -d '' f; do
  mkdir -p "$STRAT.partial/$(dirname "$f")" || exit 1
  case "$f" in  # pozele neatinse; textul fara CR la capat de rand
    *.png|*.jpg) cp "$STRAT_SURSA/$f" "$STRAT.partial/$f" ;;
    *) sed 's/\r$//' "$STRAT_SURSA/$f" > "$STRAT.partial/$f" ;;
  esac && touch -r "$STRAT_SURSA/$f" "$STRAT.partial/$f" || exit 1
done || { echo "OPRIT: copia stratului a cazut"; exit 1; }
rm -rf "$STRAT"
mv "$STRAT.partial" "$STRAT" || { echo "OPRIT: nu pot muta stratul"; exit 1; }
echo "  gata: $STRAT ($(find "$STRAT" -type f | wc -l) fisiere)"

echo "=== 2. dosarul de build $PD/u57"
mkdir -p "$PD/u57/conf" "$PD/jurnale" || { echo "OPRIT: nu pot face $PD"; exit 1; }
n=$(grep -c "^BBLAYERS = " "$BD/conf/bblayers.conf")
[ "$n" = 1 ] || { echo "OPRIT: bblayers.conf din hds060 are $n randuri BBLAYERS (astept 1)"; exit 1; }
sed "s#^BBLAYERS = \"\\(.*\\)\"\$#BBLAYERS = \"\\1 $STRATC\"#" "$BD/conf/bblayers.conf" > "$PD/u57/conf/bblayers.conf.nou" \
  && mv "$PD/u57/conf/bblayers.conf.nou" "$PD/u57/conf/bblayers.conf" || { echo "OPRIT: bblayers.conf"; exit 1; }
grep -q " $STRATC\"\$" "$PD/u57/conf/bblayers.conf" || { echo "OPRIT: stratul nu e in bblayers.conf"; exit 1; }
[ ! -e "$BD/conf/site.conf" ] || cat "$BD/conf/site.conf" > "$PD/u57/conf/site.conf" || { echo "OPRIT: site.conf"; exit 1; }
printf '%s\n' "# construieste-pluginuri-externe.sh: build separat pentru feedul de pluginuri externe" \
  "# (acelasi conf ca hds060, plus stratul meta-pluginuri-externe in bblayers.conf, alt TMPDIR)" \
  "TOPDIR = \"$PDC/u57\"" "require $BDC/conf/openatv.conf" "TMPDIR = \"$PDC/u57/tmp\"" > "$PD/u57/conf/local.conf"
printf '%s\n' "$CONF" > "$PD/versiuni.conf.nou" && mv "$PD/versiuni.conf.nou" "$PD/versiuni.conf" \
  || { echo "OPRIT: versiuni.conf"; exit 1; }

J=$PD/jurnale/bitbake-$(date +%Y%m%d-%H%M%S).log
echo "=== 3. $(date '+%H:%M:%S') bitbake $RETETE (jurnalul $J)"
HDS_SKIN_SHA=$SU0 bash "$OE" "cd $PDC/u57 && . $BDC/env.source && bitbake -R $PDC/versiuni.conf $RETETE" > "$J" 2>&1
COD=$?
echo "=== $(date '+%H:%M:%S') bitbake gata, cod $COD"
tail -5 "$J"
grep -E '^(WARNING|ERROR)' "$J" | cut -c1-220 | sed 's/^/   /'
[ $COD -eq 0 ] || { echo "OPRIT la bitbake (vezi $J)"; exit $COD; }

echo "=== 4. pachetele"
D=$PD/u57/tmp/deploy/ipk/$ARH
: > "$LISTA.nou"
for r in $RETETE; do
  # versiunea din numele pachetului: PKGV cand e dat, altfel PV
  pv=$(sed -n "s/^PKGV:pn-$r = \"\\(.*\\)\"\$/\\1/p" "$PD/versiuni.conf")
  [ -n "$pv" ] || pv=$(sed -n "s/^PV:pn-$r = \"\\(.*\\)\"\$/\\1/p" "$PD/versiuni.conf")
  pr=$(sed -n "s/^PR:pn-$r = \"\\(.*\\)\"\$/\\1/p" "$PD/versiuni.conf")
  if [ -z "$pv" ] || [ -z "$pr" ]; then
    f=$(ls -t "$D/${r}_"*"_$ARH.ipk" 2>/dev/null | head -1)
  else
    f="$D/${r}_$pv-${pr}_$ARH.ipk"
  fi
  [ -n "$f" ] && [ -f "$f" ] || { echo "OPRIT: lipseste pachetul retetei $r ($f)"; exit 1; }
  echo "$f" >> "$LISTA.nou"
  echo "  $(basename "$f") ($(stat -c %s "$f") o)"
done
mv "$LISTA.nou" "$LISTA" || { echo "OPRIT: nu pot scrie $LISTA"; exit 1; }
echo "=== $(date '+%H:%M:%S') PLUGINURI GATA: $(wc -l < "$LISTA") pachete in $LISTA"
