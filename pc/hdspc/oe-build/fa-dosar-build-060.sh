#!/bin/bash
# Dosarul de build separat pentru imaginea 0.6.0, in WSL (dupa modelul lui fa-dosar-build-050.sh; acelasi fel).
# Face NUMAI conf-ul: nu porneste bitbake, nu atinge build-urile de dinainte (builds/openatv/release/u57, hds014 ...
# hds030, hds040, hds040p, hds050 cu actualizarile lui, cve0xx, hdsvid si ale loturilor) si nici straturile lor
# (meta-local, meta-local-014 ... meta-local-050, meta-local-040p, meta-local-vid si ale loturilor).
#   - conf copiat din builds/openatv/release/u57/conf (ca la 0.1.4-0.5.0);
#   - TMPDIR propriu: /oe/build-enviroment/builds/hds060/u57/tmp (pregateste-imagine-060.sh ia zip-ul de acolo);
#   - DL_DIR si SSTATE_DIR comune: conf/site.conf e legatura spre ~/oe/build-enviroment/site.conf (4 niveluri), deci tot
#     ce n-a schimbat 0.6.0 vine din sstate (si pachetele de sistem ale actualizarilor 0.5.x, facute cu aceleasi retete);
#   - bblayers.conf cu /oe/build-enviroment/meta-local-060 in locul lui /oe/build-enviroment/meta-local; stratul
#     meta-video (proba hbbtv-video-a, neprobata pe receptor) NU are voie in el: verificarea de la sfarsit opreste.
# Caile din conf sunt cele din container (/oe = ~/oe din WSL, vezi oe-060.sh).
# Alt model (HDS_MODEL, model-060.sh; implicit viper4kv20 = numele de mai sus): dosarul builds/hds060<sufix>/u57 cu
# TMPDIR propriu, stratul meta-local-060<sufix> si MACHINEBUILD=<model> in env.source; DL_DIR si SSTATE_DIR tot comune
# (aceeasi masina u57: ce nu depinde de MACHINEBUILD vine din sstate). Lantul V20 (hds060, meta-local-060) nu se atinge.
# Alta masina (V40: HDS_MASINA=u571): conf-ul se copiaza tot din openatv/release/u57 (acelasi distro, aceleasi straturi;
# masina e numai in env.source), in builds/hds060<sufix>/u571, cu TOPDIR si TMPDIR pe dosarul nou si MACHINE=u571 in
# env.source; ce nu depinde de masina (pachetele procesorului) vine tot din sstate-ul comun.
# Rulare, in WSL: bash $HDS_RADACINA/hdsatelit-unelte/receptor/imagine-hdsatelit/oe-build/fa-dosar-build-060.sh
set -eu
. "$(cd "$(dirname "$0")" && pwd)/model-060.sh"
B=$HOME/oe/build-enviroment/builds
V=$B/openatv/release/u57
N=$B/hds060$HDS_SUF/$HDS_MASINA
VC=/oe/build-enviroment/builds/openatv/release/u57
NC=/oe/build-enviroment/builds/hds060$HDS_SUF/$HDS_MASINA

if [ -e "$B/hds060$HDS_SUF" ]; then echo "OPRIT: $B/hds060$HDS_SUF exista deja, nu scriu peste el"; exit 1; fi
for f in conf/bblayers.conf conf/local.conf conf/openatv.conf env.source; do
  [ -f "$V/$f" ] || { echo "OPRIT: lipseste $V/$f"; exit 1; }
done
n=$(grep -o '/oe/build-enviroment/meta-local ' "$V/conf/bblayers.conf" | wc -l)
[ "$n" = 1 ] || { echo "OPRIT: /oe/build-enviroment/meta-local apare de $n ori in bblayers.conf (astept 1)"; exit 1; }
if grep -q 'meta-video' "$V/conf/bblayers.conf"; then
  echo "OPRIT: bblayers.conf din openatv/release cere stratul meta-video (nu intra in 0.6.0)"; exit 1
fi

mkdir -p "$N/conf"
cp -p "$V/conf/bblayers.conf" "$V/conf/local.conf" "$V/conf/openatv.conf" "$N/conf/"
cp -p "$V/env.source" "$N/"
ln -s ../../../../site.conf "$N/conf/site.conf"
sed -i "s#$VC#$NC#g" "$N/conf/local.conf" "$N/conf/openatv.conf"
sed -i "s#/oe/build-enviroment/meta-local #/oe/build-enviroment/meta-local-060$HDS_SUF #" "$N/conf/bblayers.conf"
if [ "$HDS_MODEL" != viper4kv20 ]; then
  grep -qx 'export MACHINEBUILD=viper4kv20' "$N/env.source" || { echo "OPRIT: env.source nu are exact export MACHINEBUILD=viper4kv20"; rm -rf "$B/hds060$HDS_SUF"; exit 1; }
  sed -i "s#^export MACHINEBUILD=viper4kv20\$#export MACHINEBUILD=$HDS_MODEL#" "$N/env.source"
fi
if [ "$HDS_MASINA" != u57 ]; then
  grep -qx 'export MACHINE=u57' "$N/env.source" || { echo "OPRIT: env.source nu are exact export MACHINE=u57"; rm -rf "$B/hds060$HDS_SUF"; exit 1; }
  sed -i "s#^export MACHINE=u57\$#export MACHINE=$HDS_MASINA#" "$N/env.source"
fi
grep -qx "export MACHINE=$HDS_MASINA" "$N/env.source" || { echo "OPRIT: env.source nu are MACHINE=$HDS_MASINA"; rm -rf "$B/hds060$HDS_SUF"; exit 1; }
echo "MACHINE in env.source: $(sed -n 's/^export MACHINE=//p' "$N/env.source")"
echo "MACHINEBUILD in env.source: $(sed -n 's/^export MACHINEBUILD=//p' "$N/env.source")"

echo "=== verificare"
echo "site.conf -> $(readlink "$N/conf/site.conf") = $(readlink -f "$N/conf/site.conf")"
test -e "$N/conf/site.conf" && echo "site.conf exista (DL_DIR si SSTATE_DIR comune):" && grep -E '^(DL_DIR|SSTATE_DIR)' "$N/conf/site.conf"
grep -c "$VC" "$N/conf/local.conf" "$N/conf/openatv.conf" | sed 's/^/ramase cai openatv-release (trebuie 0): /'
grep -cE 'hds01[456789]|hds02[0-9]|hds03[0-9]|hds04[0-9]|hds050|hds0110|hdsvid|hdslic|hdsocr|hdsecr|hdswpe|hdsnav|cve0[3456]0|meta-local-(01[456789]|02[0-9]|03[0-9]|040|040p|050|0110|vid|lic|ocr|ecr|wpe|nav)' \
  "$N/conf/local.conf" "$N/conf/openatv.conf" "$N/conf/bblayers.conf" | sed 's/^/cai ale altor build-uri (trebuie 0): /'
grep -o '/oe/build-enviroment/meta-local[^ ]*' "$N/conf/bblayers.conf" | sort | uniq -c | sed 's/^/straturi meta-local in bblayers.conf: /'
mv=$(grep -c 'meta-video' "$N/conf/bblayers.conf" || true)
echo "meta-video in bblayers.conf (trebuie 0): $mv"
[ "$mv" = 0 ] || { echo "OPRIT: meta-video in bblayers.conf"; rm -rf "$B/hds060$HDS_SUF"; exit 1; }
echo "=== diff fata de conf-ul openatv/release (trebuie sa difere numai TOPDIR, require, TMPDIR si meta-local-060$HDS_SUF)"
diff -r "$V/conf" "$N/conf" | grep -E '^[<>]' | sed -E 's#(meta-local(-060[-a-z0-9]*)?) .*#\1 ...#' || true
diff "$V/env.source" "$N/env.source" && echo "env.source identic" || echo "env.source: numai MACHINEBUILD=$HDS_MODEL$( [ "$HDS_MASINA" != u57 ] && echo " si MACHINE=$HDS_MASINA")"
