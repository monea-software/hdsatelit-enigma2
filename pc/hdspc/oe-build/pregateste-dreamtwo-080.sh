#!/bin/bash
# Pregatire izolata Dreambox Two, fara sarcini de compilare si fara publicare.
# Argumente: comitere-unelte comitere-imagine ramura-imagine dosar-instrumente-nou.
# Metadatele masinii sunt cele OE-Alliance meta-dream, nu o copie redenumita DM920.
set -euo pipefail
[ "$#" = 4 ] || { echo "folosire: $0 unelte imagine ramura dosar-nou"; exit 2; }
SU=$1; SI=$2; RAMURA=$3; INSTRUMENTE=$4
OB=${HDS_OB_UNELTE:-$HDS_RADACINA/hdsatelit-unelte/receptor/imagine-hdsatelit/oe-build}
BE=$HOME/oe/build-enviroment-60
case "$INSTRUMENTE" in /*) ;; *) echo 'OPRIT: dosarul trebuie sa fie absolut'; exit 2 ;; esac
[ ! -e "$INSTRUMENTE" ] || { echo 'OPRIT: dosarul de instrumente exista deja'; exit 1; }
[ ! -e "$BE/meta-local-hds-dmt0312a-dreamtwo" ] || { echo 'OPRIT: stratul propriu exista deja'; exit 1; }
[ ! -e "$BE/builds/hds070/dmt0312a-dreamtwo" ] || { echo 'OPRIT: constructia proprie exista deja'; exit 1; }
test -f "$BE/meta-hds-mediacenter/conf/layer.conf"
mkdir -p "$INSTRUMENTE"
for nume in pregateste-strat-60.sh fa-dosar-build-60.sh analiza_strat_60.py oe-60.sh paza-build-060.sh; do
    cp "$OB/$nume" "$INSTRUMENTE/$nume"
done
# Statfs trebuie sa vada si discul fizic E, nu doar ext4-ul virtual WSL.
test -d /mnt/e
sed -i 's#-v "$HOME/oe":/oe #-v /mnt/e:/hds-disc-e:ro -v "$HOME/oe":/oe #' "$INSTRUMENTE/oe-60.sh"
grep -q -- '-v /mnt/e:/hds-disc-e:ro' "$INSTRUMENTE/oe-60.sh"
cp "$OB/model-60.sh" "$INSTRUMENTE/model-60.sh"
cat >> "$INSTRUMENTE/model-60.sh" <<'MODEL'

# Aceste nume sunt numai pentru proba DMT0312A; pregatirea DRM ramane neatinsa.
[ "$HDS_60_MASINA" = dreamtwo ] || { echo 'OPRIT: numai Dreambox Two'; exit 1; }
HDS_60_STRAT=meta-local-hds-dmt0312a-dreamtwo
HDS_60_CHEIE=dmt0312a-dreamtwo
MODEL
export HDS_MASINA_60=dreamtwo HDS_VARIANTA=nand
export HDS_IMAGINE_REPO=${HDS_IMAGINE_REPO:-$HDS_RADACINA/hdsatelit-image}
bash "$INSTRUMENTE/pregateste-strat-60.sh" --unelte "$SU" --imagine "$SI" --ramura "$RAMURA" --versiune 0.8.0
bash "$INSTRUMENTE/fa-dosar-build-60.sh"
cat >> "$BE/builds/hds070/dmt0312a-dreamtwo/conf/bblayers.conf" <<'STRAT'

BBLAYERS += "/oe/build-enviroment-60/meta-hds-mediacenter"
STRAT
cat >> "$BE/builds/hds070/dmt0312a-dreamtwo/conf/local.conf" <<'CONF'

# Lucrul intermediar si pachetele de proba sunt separate de seriile comune.
TMPDIR = "${TOPDIR}/tmp"
DEPLOY_DIR = "${TMPDIR}/deploy"
DEPLOY_DIR_IPK = "${DEPLOY_DIR}/ipk"
INHERIT += "rm_work"
BB_DISKMON_DIRS = "HALT,${TMPDIR},12G,100K HALT,/hds-disc-e,12G,"
CONF
printf 'GATA: masina dreamtwo, strat meta-local-hds-dmt0312a-dreamtwo, constructie dmt0312a-dreamtwo\n'
