#!/bin/bash
# Dosarul de build separat pentru imaginea 0.1.6, in WSL (dupa modelul lui fa-dosar-build-015.sh).
# Face NUMAI conf-ul: nu porneste bitbake, nu atinge build-urile 0.1.3 (builds/openatv/release/u57), 0.1.4
# (builds/hds014/u57), 0.1.5 (builds/hds015/u57) si ale loturilor (hdslic, hdsocr, hdsecr, hdswpe), nu atinge straturile
# meta-local, meta-local-014, meta-local-015 si ale loturilor.
#   - conf copiat din builds/openatv/release/u57/conf;
#   - TMPDIR propriu: /oe/build-enviroment/builds/hds016/u57/tmp;
#   - DL_DIR si SSTATE_DIR comune: conf/site.conf e legatura spre ~/oe/build-enviroment/site.conf (4 niveluri, ca la
#     hds014 si hds015; cea din release/ are 5);
#   - bblayers.conf cu /oe/build-enviroment/meta-local-016 in locul lui /oe/build-enviroment/meta-local.
# Clasa hds-surse (sursele GPL/LGPL/MPL) vine acum din conf/distro/hdsatelit.conf al stratului, deci local.conf ramane
# ca la 0.1.5 (in hdslic era pusa de mana in local.conf).
# Caile din conf sunt cele din container (/oe = ~/oe din WSL, vezi oe-016.sh).
# Rulare, in WSL: bash $HDS_RADACINA/hdsatelit-unelte/receptor/imagine-hdsatelit/oe-build/fa-dosar-build-016.sh
set -eu
B=$HOME/oe/build-enviroment/builds
V=$B/openatv/release/u57
N=$B/hds016/u57
VC=/oe/build-enviroment/builds/openatv/release/u57
NC=/oe/build-enviroment/builds/hds016/u57

if [ -e "$B/hds016" ]; then echo "OPRIT: $B/hds016 exista deja, nu scriu peste el"; exit 1; fi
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
sed -i 's#/oe/build-enviroment/meta-local #/oe/build-enviroment/meta-local-016 #' "$N/conf/bblayers.conf"

echo "=== verificare"
echo "site.conf -> $(readlink "$N/conf/site.conf") = $(readlink -f "$N/conf/site.conf")"
test -e "$N/conf/site.conf" && echo "site.conf exista (DL_DIR si SSTATE_DIR comune):" && grep -E '^(DL_DIR|SSTATE_DIR)' "$N/conf/site.conf"
grep -c "$VC" "$N/conf/local.conf" "$N/conf/openatv.conf" | sed 's/^/ramase cai 0.1.3 (trebuie 0): /'
grep -cE 'hds01[45]|hdslic|hdsocr|hdsecr|hdswpe|meta-local-(01[45]|lic|ocr|ecr|wpe)' \
  "$N/conf/local.conf" "$N/conf/openatv.conf" "$N/conf/bblayers.conf" | sed 's/^/cai ale altor build-uri (trebuie 0): /'
grep -o '/oe/build-enviroment/meta-local[^ ]*' "$N/conf/bblayers.conf" | sort | uniq -c | sed 's/^/straturi meta-local in bblayers.conf: /'
echo "=== diff fata de conf-ul 0.1.3 (trebuie sa difere numai TOPDIR, require, TMPDIR si meta-local-016)"
diff -r "$V/conf" "$N/conf" | grep -E '^[<>]' | sed -E 's#(meta-local(-016)?) .*#\1 ...#' || true
diff "$V/env.source" "$N/env.source" && echo "env.source identic"
