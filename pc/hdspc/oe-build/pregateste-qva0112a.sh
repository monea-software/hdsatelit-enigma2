#!/bin/bash
# Pregateste numai straturile si conf-urile. Nu porneste compilarea.
set -euo pipefail
[ "$#" = 2 ] || { echo "folosire: $0 SHA-STRAT SHA-IMAGINE"; exit 2; }
SU=$1; SI=$2
RU=$HDS_RADACINA/hdsatelit-unelte
RI=$HDS_RADACINA/hdsatelit-image
P=receptor/imagine-hdsatelit/oe-build
OB=$HOME/oe/qva0112a-ob082
# Uneltele comune sunt fixate separat de stratul UNI2.
COMUN=e3cc04c30b53e84ebcc7270f8fa215fc09f67e7a
[ ! -e "$OB" ] || { echo "OPRIT: copia uneltelor exista deja: $OB"; exit 1; }
mkdir -p "$OB"
for f in pregateste-strat-60.sh fa-dosar-build-60.sh oe-60.sh paza-build-060.sh analiza_strat_60.py exporta-skin-060.sh; do
 git -c safe.directory='*' -C "$RU" show "$COMUN:$P/$f" > "$OB/$f"
done
git -c safe.directory='*' -C "$RU" show "$SU:$P/qva0112a-model-60.sh" > "$OB/model-60.sh"
bash "$OB/exporta-skin-060.sh" "$SU"
export HDS_IMAGINE_REPO=$RI
VER=$(git -c safe.directory='*' -C "$RI" show "$SI:configure.ac" | sed -n 's/^AC_INIT(\[enigma2\],\[\([^]]*\)\].*/\1/p')
[ -n "$VER" ] || { echo "OPRIT: versiunea imaginii nu a fost citita"; exit 1; }
for model in dagsmv200 pulse4k pulse4kmini; do
 HDS_MASINA_60=$model bash "$OB/pregateste-strat-60.sh" --unelte "$SU" --imagine "$SI" --ramura qva0112a-modele --versiune "$VER"
 HDS_MASINA_60=$model bash "$OB/fa-dosar-build-60.sh"
done
printf 'strat %s\nimagine %s\nunelte-comune %s\n' "$SU" "$SI" "$COMUN" > "$OB/QVA0112A-SURSA.txt"
echo "GATA: trei straturi si configuratii, fara constructie"
