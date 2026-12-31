#!/bin/bash
# Dosarul de build separat pentru imaginea 0.5.0, in WSL (dupa modelul lui fa-dosar-build-040.sh).
# Face NUMAI conf-ul: nu porneste bitbake, nu atinge build-urile 0.1.3 (builds/openatv/release/u57), 0.1.4
# (builds/hds014/u57), 0.1.5 (builds/hds015/u57), 0.1.6 (builds/hds016/u57 si proba hds016p), 0.1.7 (builds/hds017/u57),
# 0.1.8 (builds/hds018/u57), 0.1.9 (builds/hds019/u57), 0.2.0 (builds/hds020/u57), 0.2.1 (builds/hds021/u57), 0.2.2 (builds/hds022/u57), 0.2.3 (builds/hds023/u57), 0.2.4 (builds/hds024/u57), 0.2.5 (builds/hds025/u57), 0.2.6 (builds/hds026/u57), 0.2.7 (builds/hds027/u57), 0.2.8 (builds/hds028/u57), 0.2.9 (builds/hds029/u57), 0.3.0 (builds/hds030/u57), 0.4.0 (builds/hds040/u57), proba stratului 0.4.0 (builds/hds040p/u57), cve030 si ale loturilor (hdslic, hdsocr, hdsecr, hdswpe, hdsnav), nu atinge
# straturile meta-local, meta-local-014/015/016/016p/017/018/019/020/021/022/023/024/025/026/027/028/029/030/040, proba meta-local-040p si ale loturilor.
#   - conf copiat din builds/openatv/release/u57/conf (ca la 0.1.4-0.3.0);
#   - TMPDIR propriu: /oe/build-enviroment/builds/hds050/u57/tmp (pregateste-imagine-050.sh ia zip-ul de acolo);
#   - DL_DIR si SSTATE_DIR comune: conf/site.conf e legatura spre ~/oe/build-enviroment/site.conf (4 niveluri, ca la
#     hds014-hds030; cea din release/ are 5), deci tot ce n-a schimbat 0.5.0 vine din sstate;
#   - bblayers.conf cu /oe/build-enviroment/meta-local-050 in locul lui /oe/build-enviroment/meta-local.
# Clasa hds-surse vine din conf/distro/hdsatelit.conf al stratului, deci local.conf ramane ca la 0.3.0.
# Caile din conf sunt cele din container (/oe = ~/oe din WSL, vezi oe-040.sh).
# Rulare, in WSL: bash $HDS_RADACINA/hdsatelit-unelte/receptor/imagine-hdsatelit/oe-build/fa-dosar-build-040.sh
set -eu
B=$HOME/oe/build-enviroment/builds
V=$B/openatv/release/u57
N=$B/hds050/u57
VC=/oe/build-enviroment/builds/openatv/release/u57
NC=/oe/build-enviroment/builds/hds050/u57

if [ -e "$B/hds050" ]; then echo "OPRIT: $B/hds050 exista deja, nu scriu peste el"; exit 1; fi
for f in conf/bblayers.conf conf/local.conf conf/openatv.conf env.source; do
  [ -f "$V/$f" ] || { echo "OPRIT: lipseste $V/$f"; exit 1; }
done
n=$(grep -o '/oe/build-enviroment/meta-local ' "$V/conf/bblayers.conf" | wc -l)
[ "$n" = 1 ] || { echo "OPRIT: /oe/build-enviroment/meta-local apare de $n ori in bblayers.conf (astept 1)"; exit 1; }

mkdir -p "$N/conf"
cp -p "$V/conf/bblayers.conf" "$V/conf/local.conf" "$V/conf/openatv.conf" "$N/conf/"
cp -p "$V/env.source" "$N/"
ln -s ../../../../site.conf "$N/conf/site.conf"
sed -i "s#$VC#$NC#g" "$N/conf/local.conf" "$N/conf/openatv.conf"
sed -i 's#/oe/build-enviroment/meta-local #/oe/build-enviroment/meta-local-050 #' "$N/conf/bblayers.conf"

echo "=== verificare"
echo "site.conf -> $(readlink "$N/conf/site.conf") = $(readlink -f "$N/conf/site.conf")"
test -e "$N/conf/site.conf" && echo "site.conf exista (DL_DIR si SSTATE_DIR comune):" && grep -E '^(DL_DIR|SSTATE_DIR)' "$N/conf/site.conf"
grep -c "$VC" "$N/conf/local.conf" "$N/conf/openatv.conf" | sed 's/^/ramase cai 0.1.3 (trebuie 0): /'
grep -cE 'hds01[456789]|hds02[0123456789]|hds03[0123456789]|hds040|hds0110|hdslic|hdsocr|hdsecr|hdswpe|hdsnav|cve0[34]0|meta-local-(01[456789]|02[0123456789]|03[0123456789]|040|040p|0110|lic|ocr|ecr|wpe|nav)' \
  "$N/conf/local.conf" "$N/conf/openatv.conf" "$N/conf/bblayers.conf" | sed 's/^/cai ale altor build-uri (trebuie 0): /'
grep -o '/oe/build-enviroment/meta-local[^ ]*' "$N/conf/bblayers.conf" | sort | uniq -c | sed 's/^/straturi meta-local in bblayers.conf: /'
echo "=== diff fata de conf-ul 0.1.3 (trebuie sa difere numai TOPDIR, require, TMPDIR si meta-local-050)"
diff -r "$V/conf" "$N/conf" | grep -E '^[<>]' | sed -E 's#(meta-local(-040)?) .*#\1 ...#' || true
diff "$V/env.source" "$N/env.source" && echo "env.source identic"
