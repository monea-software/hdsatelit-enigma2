#!/bin/bash
# Dosarul de build separat pentru pachetele lotului „licente” (NTFS liber: ntfs-3g si driverele u57 fara tntfs), in WSL.
# Nu porneste bitbake si nu schimba hds015, hds014, openatv/release, meta-local, meta-local-014 sau meta-local-015.
#   - stratul meta-local-lic = copia lui meta-local-015 (aceleasi retete ca imaginea 0.1.5) plus retetele NTFS din
#     hdsatelit-unelte (dinobot-dvb-modules, ntfs-3g-ntfsprogs);
#   - conf copiat din builds/hds015/u57; difera numai TOPDIR, TMPDIR si stratul (meta-local-lic);
#     DL_DIR si SSTATE_DIR comune (conf/site.conf e aceeasi legatura spre ~/oe/build-enviroment/site.conf).
# Caile din conf sunt cele din container (/oe = ~/oe din WSL).
# Rulare, in WSL: bash $HDS_RADACINA/hdsatelit-unelte/receptor/imagine-hdsatelit/oe-build/fa-dosar-build-licente.sh
# A doua rulare (cu dosarul facut) aduce numai retetele lotului la zi in meta-local-lic.
set -eu
B=$HOME/oe/build-enviroment
V=$B/builds/hds015/u57
N=$B/builds/hdslic/u57
VC=/oe/build-enviroment/builds/hds015/u57
NC=/oe/build-enviroment/builds/hdslic/u57
SRC=$HDS_RADACINA/hdsatelit-unelte/receptor/imagine-hdsatelit/oe-build/meta-local/recipes-local
RETETE="dinobot-dvb-modules ntfs-3g-ntfsprogs"

if [ ! -e "$B/meta-local-lic" ]; then
  [ -f "$B/meta-local-015/conf/layer.conf" ] || { echo "OPRIT: lipseste meta-local-015"; exit 1; }
  cp -a "$B/meta-local-015" "$B/meta-local-lic"
  echo "meta-local-lic facut din meta-local-015 ($(date '+%F %T'))" > "$B/meta-local-lic/SURSA-LIC.txt"
fi
for r in $RETETE; do
  [ -d "$SRC/$r" ] || { echo "OPRIT: lipseste reteta $SRC/$r"; exit 1; }
  rm -rf "$B/meta-local-lic/recipes-local/$r"
  cp -r "$SRC/$r" "$B/meta-local-lic/recipes-local/$r"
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
  sed -i 's#/oe/build-enviroment/meta-local-015 #/oe/build-enviroment/meta-local-lic #' "$N/conf/bblayers.conf"
fi

echo "=== verificare"
grep -c "$VC" "$N/conf/local.conf" "$N/conf/openatv.conf" | sed 's/^/ramase cai hds015 (trebuie 0): /'
grep -o '/oe/build-enviroment/meta-local[^ ]*' "$N/conf/bblayers.conf" | sort | uniq -c
echo "=== diff fata de conf-ul hds015"
diff -r "$V/conf" "$N/conf" || true
echo "=== retetele lotului (md5, trebuie la fel ca in hdsatelit-unelte)"
( cd "$B/meta-local-lic/recipes-local" && find $RETETE -type f | sort | xargs md5sum )
( cd "$SRC" && find $RETETE -type f | sort | xargs md5sum )
