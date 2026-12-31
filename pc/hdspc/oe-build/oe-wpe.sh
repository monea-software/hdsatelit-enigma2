#!/bin/bash
# Ca oe-014.sh, pentru navigator (WPE WebKit 2.54 si lansatorul). Diferentele fata de oe-014.sh:
#   - containerul se numeste hds-oe-wpe; dosarul de lucru = builds/hdswpe/u57 (fa-dosar-build-wpe.sh), stratul lui
#     e meta-local-wpe;
#   - skinul (/hds/skin) si depozitul imaginii (/hds/hdsatelit-image) se monteaza doar-citire ca in oe.sh, numai ca
#     retetele imaginii din meta-local-wpe sa se poata citi; retetele navigatorului nu le folosesc;
#   - refuza daca mai ruleaza un container de build (un singur build pe PC) si orice comanda care pomeneste
#     alt dosar de build sau alt strat.
# Cat ruleaza hds-oe-wpe, oe-014.sh refuza. Oprire fara pierderi: docker stop hds-oe-wpe; reluarea cu aceeasi
# comanda porneste de unde a ramas (stamps, sstate, dosarul de build al lui wpewebkit ramane).
# Exemplu (in WSL):
#   bash oe-wpe.sh ". ./env.source && bitbake wpewebkit"
set -u
[ $# -ge 1 ] || { echo "folosire: $0 \"<comanda>\""; exit 2; }

B=$HOME/oe/build-enviroment
[ -d "$B/builds/hdswpe/u57/conf" ] || { echo "OPRIT: lipseste $B/builds/hdswpe/u57/conf (fa-dosar-build-wpe.sh)"; exit 1; }
grep -q '/oe/build-enviroment/meta-local-wpe ' "$B/builds/hdswpe/u57/conf/bblayers.conf" \
  || { echo "OPRIT: bblayers.conf din hdswpe nu cere meta-local-wpe"; exit 1; }
case "$*" in
  *openatv/release*|*hds014*|*meta-local\ *|*meta-local/*|*meta-local-014*) echo "OPRIT: comanda pomeneste alt build sau alt strat"; exit 1 ;;
esac

if [ -n "$(docker ps -q --filter ancestor=hdsatelit/oe-build:5.6)" ]; then
  echo "OPRIT: ruleaza deja un container de build (hdsatelit/oe-build:5.6); un singur build pe PC"; docker ps; exit 1
fi

docker run --rm --name "hds-oe-wpe" -u 1000:1000 \
  --cpus="${OE_CPUS:-16}" --memory="${OE_MEM:-22g}" --memory-swap="${OE_MEM:-22g}" \
  -v "$HOME/oe":/oe -v $HDS_RADACINA/hdsatelit-image:/hds/hdsatelit-image:ro \
  -v $HDS_RADACINA/hdsatelit-unelte/receptor/skin/src/usr:/hds/skin:ro \
  -w /oe/build-enviroment/builds/hdswpe/u57 hdsatelit/oe-build:5.6 \
  nice -n 19 ionice -c 3 bash -lc "$*"
