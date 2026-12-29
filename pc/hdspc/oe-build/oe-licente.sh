#!/bin/bash
# Ca oe-015.sh, pentru pachetele lotului „licente” (NTFS liber). Diferentele fata de oe-015.sh:
#   - containerul se numeste hds-oe-lic; dosarul de lucru = builds/hdslic/u57 (fa-dosar-build-licente.sh), stratul lui
#     e meta-local-lic;
#   - skinul (/hds/skin) si depozitul imaginii (/hds/hdsatelit-image) se monteaza doar-citire; skinul e exportul folosit
#     de meta-local-015 (aceeasi comitere ca in SURSA-015.txt), daca exista, ca o imagine de proba sa difere de 0.1.5
#     numai prin retetele lotului; fara el, copia de lucru din hdsatelit-unelte;
#   - refuza daca mai ruleaza un container de build sau un bitbake in WSL (un singur build pe PC) si orice comanda care
#     pomeneste alt dosar de build sau alt strat.
# Oprire fara pierderi: docker stop hds-oe-lic; reluarea cu aceeasi comanda porneste de unde a ramas.
# Exemplu (in WSL):
#   bash oe-licente.sh ". ./env.source && bitbake ntfs-3g-ntfsprogs dinobot-dvb-modules-u57"
#   bash oe-licente.sh ". ./env.source && bitbake hdsatelit-image"   (imagine de proba, numai pentru citirea radacinii;
#   poarta numele 0.1.5, deci nu se urca pe receptor)
set -u
[ $# -ge 1 ] || { echo "folosire: $0 \"<comanda>\""; exit 2; }

B=$HOME/oe/build-enviroment
[ -d "$B/builds/hdslic/u57/conf" ] || { echo "OPRIT: lipseste $B/builds/hdslic/u57/conf (fa-dosar-build-licente.sh)"; exit 1; }
grep -q '/oe/build-enviroment/meta-local-lic ' "$B/builds/hdslic/u57/conf/bblayers.conf" \
  || { echo "OPRIT: bblayers.conf din hdslic nu cere meta-local-lic"; exit 1; }
case "$*" in
  *openatv/release*|*hds014*|*hds015*|*hdswpe*|*meta-local\ *|*meta-local/*|*meta-local-01*|*meta-local-wpe*)
    echo "OPRIT: comanda pomeneste alt build sau alt strat"; exit 1 ;;
esac

if [ -n "$(docker ps -q --filter ancestor=hdsatelit/oe-build:5.6)" ]; then
  echo "OPRIT: ruleaza deja un container de build (hdsatelit/oe-build:5.6); un singur build pe PC"; docker ps; exit 1
fi
if pgrep -f 'bin/bitbake|bitbake-server|bitbake-worker' >/dev/null 2>&1; then
  echo "OPRIT: ruleaza deja un bitbake in WSL; un singur build pe PC"; pgrep -af 'bin/bitbake|bitbake-server|bitbake-worker'; exit 1
fi

SU=$(sed -n 's/^hdsatelit-unelte: \([0-9a-f]\{40\}\) .*/\1/p' "$B/meta-local-015/SURSA-015.txt" 2>/dev/null)
SK=$HDS_RADACINA/hdsatelit-unelte/receptor/skin/src/usr
if [ -n "$SU" ] && [ -d "$HOME/hds/skin-015/$SU/usr" ]; then SK=$HOME/hds/skin-015/$SU/usr; fi
echo "skin: $SK"

docker run --rm --name "hds-oe-lic" -u 1000:1000 \
  --cpus="${OE_CPUS:-16}" --memory="${OE_MEM:-20g}" --memory-swap="${OE_MEM:-20g}" \
  -e BB_NUMBER_THREADS="${BB_NUMBER_THREADS:-8}" -e PARALLEL_MAKE="${PARALLEL_MAKE:--j 8}" \
  -v "$HOME/oe":/oe -v $HDS_RADACINA/hdsatelit-image:/hds/hdsatelit-image:ro \
  -v "$SK":/hds/skin:ro \
  -w /oe/build-enviroment/builds/hdslic/u57 hdsatelit/oe-build:5.6 \
  nice -n 19 ionice -c 3 bash -lc "$*"
