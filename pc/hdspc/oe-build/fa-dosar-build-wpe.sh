#!/bin/bash
# Dosarul de build separat pentru navigator (WPE WebKit 2.54 si lansatorul), in WSL.
# Nu porneste bitbake, nu atinge hds014, openatv/release, meta-local sau meta-local-014.
#   - stratul meta-local-wpe = copia lui meta-local-014 (aceleasi retete ca imaginea 0.1.4) plus retetele
#     navigatorului din hdsatelit-unelte (wpewebkit, woff2, libepoxy, hds-navigator);
#   - conf copiat din builds/hds014/u57/conf; difera numai TOPDIR, TMPDIR, stratul (meta-local-wpe) si, la sfarsitul
#     lui local.conf, firele (-j 12) si RM_WORK_EXCLUDE (nu schimba semnaturile, deci sstate-ul ramane comun);
#   - DL_DIR si SSTATE_DIR comune (conf/site.conf e legatura spre ~/oe/build-enviroment/site.conf).
# Caile din conf sunt cele din container (/oe = ~/oe din WSL).
# Rulare, in WSL: bash $HDS_RADACINA/hdsatelit-unelte/receptor/imagine-hdsatelit/oe-build/fa-dosar-build-wpe.sh
# A doua rulare (cu dosarul facut) aduce numai retetele navigatorului la zi in meta-local-wpe.
set -eu
B=$HOME/oe/build-enviroment
V=$B/builds/hds014/u57
N=$B/builds/hdswpe/u57
VC=/oe/build-enviroment/builds/hds014/u57
NC=/oe/build-enviroment/builds/hdswpe/u57
SRC=$HDS_RADACINA/hdsatelit-unelte/receptor/imagine-hdsatelit/oe-build/meta-local/recipes-local
RETETE="wpewebkit woff2 libepoxy hds-navigator"

if [ ! -e "$B/meta-local-wpe" ]; then
  [ -f "$B/meta-local-014/conf/layer.conf" ] || { echo "OPRIT: lipseste meta-local-014"; exit 1; }
  cp -a "$B/meta-local-014" "$B/meta-local-wpe"
  echo "meta-local-wpe facut din meta-local-014 ($(date '+%F %T'))" > "$B/meta-local-wpe/SURSA-WPE.txt"
fi
for r in $RETETE; do
  [ -d "$SRC/$r" ] || continue
  rm -rf "$B/meta-local-wpe/recipes-local/$r"
  cp -r "$SRC/$r" "$B/meta-local-wpe/recipes-local/$r"
  echo "reteta adusa: $r"
done

if [ ! -e "$N/conf" ]; then
  for f in conf/bblayers.conf conf/local.conf conf/openatv.conf env.source; do
    [ -f "$V/$f" ] || { echo "OPRIT: lipseste $V/$f"; exit 1; }
  done
  mkdir -p "$N/conf"
  cp -p "$V/conf/bblayers.conf" "$V/conf/local.conf" "$V/conf/openatv.conf" "$N/conf/"
  cp -p "$V/env.source" "$N/"
  ln -s ../../../../site.conf "$N/conf/site.conf"
  sed -i "s#$VC#$NC#g" "$N/conf/local.conf" "$N/conf/openatv.conf"
  sed -i 's#/oe/build-enviroment/meta-local-014 #/oe/build-enviroment/meta-local-wpe #' "$N/conf/bblayers.conf"
  cat >> "$N/conf/local.conf" <<'EOC'
# navigatorul: fire si pastrarea dosarului de lucru (niciuna nu intra in semnaturile sstate)
BB_NUMBER_THREADS = "8"
PARALLEL_MAKE = "-j 12"
RM_WORK_EXCLUDE += "wpewebkit hds-navigator"
# WebCore/JSBindings: cc1plus omorat (OOM) la -j 12 in 22 GB; numai WebKit merge cu 8 lucrari
PARALLEL_MAKE:pn-wpewebkit = "-j 8"
EOC
fi

echo "=== verificare"
grep -c "$VC" "$N/conf/local.conf" "$N/conf/openatv.conf" | sed 's/^/ramase cai hds014 (trebuie 0): /'
grep -o '/oe/build-enviroment/meta-local[^ ]*' "$N/conf/bblayers.conf" | sort | uniq -c
echo "=== diff fata de conf-ul hds014"
diff -r "$V/conf" "$N/conf" || true
ls "$B/meta-local-wpe/recipes-local"
