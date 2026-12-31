#!/bin/bash
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# construieste-pluginuri-externe-60.sh: perechea pentru OE-Alliance 6.0 a lui construieste-pluginuri-externe.sh (5.6).
# Face pachetele feedului de pluginuri externe (OSCam, OSCam-emu, OSCam-smod, NCam, OpenWebif, python3-cheetah) pe
# arhitectura procesorului aleasa prin HDS_MASINA_60, in mediul ~/oe/build-enviroment-60, langa imaginea 0.7.0
# (builds/hds070/u57). Mediul 5.6 (~/oe/build-enviroment) si copia lui a stratului nu se ating: semnaturile sarcinilor
# de pe 5.6 raman aceleasi.
#
# Ce face, cu oprire la prima nepotrivire:
#   1. copiaza stratul oe-build/meta-pluginuri-externe din arborele de lucru in
#      ~/oe/build-enviroment-60/meta-pluginuri-externe (fara CR la capat de rand), adauga seria lui 6.0 (blacksail) la
#      LAYERSERIES_COMPAT NUMAI in copie, apoi pune peste copie suprapunerea pentru 6.0 (oe-build/strat-60-pluginuri,
#      daca exista: bbappend-uri si petice cerute de gcc 16, OpenSSL 4, Python 3.14, glibc 2.44);
#   2. dosarul de build builds/hds070/pluginuri/u57: bblayers.conf al lui hds070/u57 plus stratul de la 1, site.conf
#      comun, TMPDIR propriu (tmp-ul imaginii ramane neatins), env.source al imaginii;
#   3. versiuni.conf (citit cu bitbake -R), ca la 5.6: --oscam, --emu, --reteta;
#   4. bitbake prin oe-60.sh (paza celor doua constructii pe PC si pragul de 36 GB pe D:); jurnalul in
#      builds/hds070/pluginuri/jurnale. Paza discului (paza-disc-constructie.sh --container hds-oe60-hds070) o porneste
#      cine cheama scriptul, ca la imagine;
#   5. lista pachetelor facute in --lista; sfarsitul bun e randul "PLUGINURI 6.0 GATA".
#
# Folosire (in WSL), aceleasi argumente ca perechea de 5.6:
#   bash construieste-pluginuri-externe-60.sh [--oscam <sha> <versiune> <pr>] [--emu <sha> <versiune> <pr>]
#        [--reteta <reteta> <sha|-> <pv|-> <pkgv|-> <pr>]... [--lista <fisier>] [--uscat]
#   HDS_MASINA_60=zgemmah82hplus pentru ARM fara NEON; modelul si TUNE_PKGARCH au directoare separate.
set -u
O=$(cd "$(dirname "$0")" && pwd)
B=$HOME/oe/build-enviroment-60
BC=/oe/build-enviroment-60
STRAT_SURSA=$O/meta-pluginuri-externe
SUPRA=$O/strat-60-pluginuri
STRAT=$B/meta-pluginuri-externe
STRATC=$BC/meta-pluginuri-externe
BD=$B/builds/hds070/u57
BDC=$BC/builds/hds070/u57
PD=$B/builds/hds070/pluginuri
PDC=$BC/builds/hds070/pluginuri
OE=$O/oe-60.sh
export HDS_MASINA_60=${HDS_MASINA_60:-u57}
case "$HDS_MASINA_60" in
  zgemmah82hplus|zgemmah8se) ARH=cortexa7hf-vfp ;;
  vusolose|vuduo2|vusolo2) ARH=mips32el ;;
  u57|viper4kv30|viper4kv40|protek4kx2|viper4k|sf8008|sf8008m|ustym4kpro|gbtrio4k|gbtrio4kpro|vusolo4k|vuuno4kse|vuduo4k|vuduo4klite|gbquad4kpro|ax51|zgemmah9combo|zgemmah7|vuzero4k|vuduo4kse|dm900|dm920) ARH=cortexa15hf-neon-vfpv4 ;;
  *) echo 'OPRIT: modelul nu are arhitectura de feed verificata'; exit 2 ;;
esac
CHEIE=$HDS_MASINA_60
BD=$B/builds/hds070/$CHEIE
BDC=$BC/builds/hds070/$CHEIE
if [ "$CHEIE" != u57 ]; then
  PD=$B/builds/hds070/pluginuri-$ARH
  PDC=$BC/builds/hds070/pluginuri-$ARH
fi
SERIA=blacksail

OSHA=; OVER=; OPR=; ESHA=; EVER=; EPR=; LISTA=; USCAT=0; ALTE=
while [ $# -gt 0 ]; do
  case "$1" in
    --oscam) [ $# -ge 4 ] || exit 2; OSHA=$2; OVER=$3; OPR=$4; shift 4 ;;
    --emu) [ $# -ge 4 ] || exit 2; ESHA=$2; EVER=$3; EPR=$4; shift 4 ;;
    --reteta) [ $# -ge 6 ] || { echo "--reteta cere <reteta> <sha|-> <pv|-> <pkgv|-> <pr>"; exit 2; }
      ALTE="$ALTE $2|$3|$4|$5|$6"; shift 6 ;;
    --lista) [ $# -ge 2 ] && [ -n "$2" ] || exit 2; LISTA=$2; shift 2 ;;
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
RETETE=
[ -z "$OSHA" ] || RETETE="$RETETE enigma2-plugin-softcams-oscam"
[ -z "$ESHA" ] || RETETE="$RETETE enigma2-plugin-softcams-oscam-emu"
for a in $ALTE; do RETETE="$RETETE ${a%%|*}"; done
RETETE=${RETETE# }
# OpenWebif cere python3-pyopenssl, care in imaginea 0.7.0 nu mai e (pe 0.6.x era): vine in feedul extern, langa el,
# pentru ca ce cer numai pluginurile straine sta in dependentele lor, nu in imagine
case " $RETETE " in *" enigma2-plugin-extensions-openwebif "*) RETETE="$RETETE python3-pyopenssl" ;; esac
[ -n "$RETETE" ] || { echo "OPRIT: nicio reteta (--oscam, --emu, --reteta)"; exit 2; }

CONF="# scris de construieste-pluginuri-externe-60.sh $(date '+%Y-%m-%d %H:%M:%S'); citit cu bitbake -R"
adauga() {  # reteta sha versiune pr
  CONF="$CONF
SRCREV:pn-$1 = \"$2\"
OSCAM_VERSIUNE:pn-$1 = \"$3\"
PV:pn-$1 = \"$(echo "$3" | tr '-' '.')\"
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
echo "  model: $HDS_MASINA_60; arhitectura: $ARH; sursa: $BD; destinatie: $PD/$CHEIE"
echo "$CONF" | sed 's/^/  | /'
[ "$USCAT" = 1 ] && { echo "=== MOD USCAT: nimic scris, bitbake nepornit"; exit 0; }

echo "=== 1. stratul $STRAT_SURSA -> $STRAT"
for f in "$OE" "$BD/conf/bblayers.conf" "$BD/conf/openatv.conf" "$BD/env.source" "$STRAT_SURSA/conf/layer.conf"; do
  [ -f "$f" ] || { echo "OPRIT: lipseste $f"; exit 1; }
done
rm -rf "$STRAT.partial"
mkdir -p "$STRAT.partial" || { echo "OPRIT: nu pot face $STRAT.partial"; exit 1; }
copiaza() {  # sursa destinatie
  ( cd "$1" && find . -type f ! -name '*.pyc' ! -path '*/__pycache__/*' -print0 ) | while IFS= read -r -d '' f; do
    mkdir -p "$2/$(dirname "$f")" || exit 1
    case "$f" in  # pozele neatinse; textul fara CR la capat de rand
      *.png|*.jpg) cp "$1/$f" "$2/$f" ;;
      *) sed 's/\r$//' "$1/$f" > "$2/$f" ;;
    esac && touch -r "$1/$f" "$2/$f" || exit 1
    echo "$f"
  done
}
copiaza "$STRAT_SURSA" "$STRAT.partial" > /dev/null || { echo "OPRIT: copia stratului a cazut"; exit 1; }
L=$STRAT.partial/conf/layer.conf
[ "$(grep -c '^LAYERSERIES_COMPAT_pluginuri-externe = "' "$L")" = 1 ] || { echo "OPRIT: LAYERSERIES_COMPAT neasteptat in layer.conf"; exit 1; }
grep -q "^LAYERSERIES_COMPAT_pluginuri-externe = \".*\\b$SERIA\\b" "$L" \
  || sed -i "s/^\\(LAYERSERIES_COMPAT_pluginuri-externe = \"[^\"]*\\)\"/\\1 $SERIA\"/" "$L"
grep "^LAYERSERIES_COMPAT" "$L" | sed 's/^/  /'
if [ -d "$SUPRA" ]; then
  copiaza "$SUPRA" "$STRAT.partial" | sed 's#^\./#  peste: #' || { echo "OPRIT: suprapunerea a cazut"; exit 1; }
fi
rm -rf "$STRAT"
mv "$STRAT.partial" "$STRAT" || { echo "OPRIT: nu pot muta stratul"; exit 1; }
echo "  gata: $STRAT ($(find "$STRAT" -type f | wc -l) fisiere)"

echo "=== 2. dosarul de build $PD/$CHEIE"
mkdir -p "$PD/$CHEIE/conf" "$PD/jurnale" || { echo "OPRIT: nu pot face $PD"; exit 1; }
n=$(grep -c "^BBLAYERS = " "$BD/conf/bblayers.conf")
[ "$n" = 1 ] || { echo "OPRIT: bblayers.conf din hds070 are $n randuri BBLAYERS (astept 1)"; exit 1; }
sed "s#^BBLAYERS = \"\\(.*\\)\"\$#BBLAYERS = \"\\1 $STRATC\"#" "$BD/conf/bblayers.conf" > "$PD/$CHEIE/conf/bblayers.conf" \
  || { echo "OPRIT: bblayers.conf"; exit 1; }
grep -q " $STRATC\"\$" "$PD/$CHEIE/conf/bblayers.conf" || { echo "OPRIT: stratul nu e in bblayers.conf"; exit 1; }
cat "$BD/conf/site.conf" > "$PD/$CHEIE/conf/site.conf" || { echo "OPRIT: site.conf"; exit 1; }
cp "$BD/env.source" "$PD/$CHEIE/env.source" || { echo "OPRIT: env.source"; exit 1; }
printf '%s\n' "# construieste-pluginuri-externe-60.sh: build separat pentru feedul de pluginuri externe pe OE-Alliance 6.0" \
  "# (acelasi conf ca hds070, plus stratul meta-pluginuri-externe in bblayers.conf, alt TMPDIR)" \
  "TOPDIR = \"$PDC/$CHEIE\"" "require $BDC/conf/openatv.conf" "TMPDIR = \"$PDC/$CHEIE/tmp\"" > "$PD/$CHEIE/conf/local.conf"
printf '%s\n' "$CONF" > "$PD/versiuni.conf" || { echo "OPRIT: versiuni.conf"; exit 1; }

J=$PD/jurnale/bitbake-$(date +%Y%m%d-%H%M%S).log
ln -sfn "$J" "$PD/jurnale/ultimul.log"
# reperul de inceput: jurnalul se scrie pana la capat, deci e mai nou decat pachetele facute in aceasta rulare
INCEPUT=$J.inceput
touch "$INCEPUT"
echo "=== 3. $(date '+%H:%M:%S') bitbake $RETETE (jurnalul $J)"
bash "$OE" "cd $PDC/$CHEIE && . ./env.source && bitbake -k -R $PDC/versiuni.conf $RETETE" > "$J" 2>&1
COD=$?
echo "=== $(date '+%H:%M:%S') bitbake gata, cod $COD"
tail -3 "$J"
grep -E '^(WARNING|ERROR)' "$J" | grep -v 'LICENSE is using\|WSLv2' | cut -c1-220 | sed 's/^/   /'

echo "=== 4. pachetele"
D=$PD/$CHEIE/tmp/deploy/ipk/$ARH
: > "$LISTA.nou"
lipsa=0
for r in $RETETE; do
  f=$(ls -t "$D/${r}_"*"_$ARH.ipk" "$PD/$CHEIE/tmp/deploy/ipk/all/${r}_"*"_all.ipk" 2>/dev/null | head -1)
  if [ -n "$f" ] && [ "$f" -nt "$INCEPUT" ] 2>/dev/null || { [ -n "$f" ] && [ $COD -eq 0 ]; }; then
    echo "$f" >> "$LISTA.nou"; echo "  $(basename "$f") ($(stat -c %s "$f") o)"
  else
    echo "  LIPSESTE: $r"; lipsa=$((lipsa + 1))
  fi
done
mv "$LISTA.nou" "$LISTA"
rm -f "$INCEPUT"
[ $COD -eq 0 ] && [ $lipsa = 0 ] || { echo "OPRIT: bitbake cod $COD, $lipsa pachete lipsa (vezi $J)"; exit 1; }
echo "=== $(date '+%H:%M:%S') PLUGINURI 6.0 GATA: $(wc -l < "$LISTA") pachete in $LISTA"
