#!/bin/bash
# Ca oe-040.sh, pentru imaginea 0.5.0: ruleaza o comanda (de obicei bitbake) in containerul de build OE, in dosarul
# de build hds050. Diferentele fata de oe.sh:
#   - alt nume de container (hds-oe050-<pid>) si dosarul de lucru = dosarul de build hds050
#     (/oe/build-enviroment/builds/hds050/u57, facut de fa-dosar-build-050.sh; stratul lui e meta-local-050);
#   - skinul (/hds/skin) vine dintr-un export curat la o comitere fixata a uneltelor (exporta-skin-050.sh), nu din
#     checkout-ul de lucru al lui hdsatelit-unelte; comiterea se da in HDS_SKIN_SHA (intreaga sau inceputul ei) si
#     trebuie sa fie aceeasi cu randul hdsatelit-unelte din meta-local-050/SURSA-050.txt; un export *.partial nu se ia;
#   - refuza daca mai ruleaza un container de build (un singur build pe PC) sau un bitbake in WSL, si orice comanda care
#     pomeneste alt build (openatv/release, hds014, hds015, hds016, hds016p, hds017, hds018, hds019, hds020, hds021, hds022, hds023, hds024, hds025, hds026, hds027, hds028, hds029, hds030, hds040, hds0110, hdslic, hdsocr,
#     hdsecr, hdswpe, hdsnav, cve030, cve040, proba stratului 0.4.0 hds040p) sau
#     alt strat (si meta-local-030, meta-local-040, proba meta-local-040p).
# Restul e ca in oe.sh: arborele /oe e ~/oe din WSL; hdsatelit-image doar-citire in /hds/hdsatelit-image (reteta
# enigma2-hdsatelit ia de acolo comiterea fixata in SRCREV); limitele de procesor si prioritate la fel.
# Memoria: implicit 22g (era 20g; OE_MEM o schimba): WebKit, al navigatorului din 0.2.6, s-a compilat la -j 8 in 22 GB.
# Exemple (in WSL):
#   HDS_SKIN_SHA=<sha> bash oe-050.sh ". ./env.source && bitbake enigma2-hdsatelit"
#   HDS_SKIN_SHA=<sha> bash oe-050.sh ". ./env.source && bitbake hdsatelit-image"
set -u
: "${HDS_SKIN_SHA:?lipseste HDS_SKIN_SHA: comiterea hdsatelit-unelte exportata cu exporta-skin-050.sh}"
[ $# -ge 1 ] || { echo "folosire: HDS_SKIN_SHA=<sha> $0 \"<comanda>\""; exit 2; }

B=$HOME/oe/build-enviroment
[ -d "$B/builds/hds050/u57/conf" ] || { echo "OPRIT: lipseste $B/builds/hds050/u57/conf (fa-dosar-build-050.sh)"; exit 1; }
[ -f "$B/meta-local-050/conf/layer.conf" ] || { echo "OPRIT: lipseste $B/meta-local-050 (pregateste-meta-local-050.sh)"; exit 1; }
grep -q '/oe/build-enviroment/meta-local-050 ' "$B/builds/hds050/u57/conf/bblayers.conf" \
  || { echo "OPRIT: bblayers.conf din hds050 nu cere meta-local-050"; exit 1; }
case "$*" in
  *openatv/release*|*hds014*|*hds015*|*hds016*|*hds017*|*hds018*|*hds019*|*hds020*|*hds021*|*hds022*|*hds023*|*hds024*|*hds025*|*hds026*|*hds027*|*hds028*|*hds029*|*hds030*|*hds040*|*cve030*|*cve040*|*hds0110*|*hdslic*|*hdsocr*|*hdsecr*|*hdswpe*|*hdsnav*|*meta-local\ *|*meta-local/*|*meta-local-01[456789]*|*meta-local-020*|*meta-local-021*|*meta-local-022*|*meta-local-023*|*meta-local-024*|*meta-local-025*|*meta-local-026*|*meta-local-027*|*meta-local-028*|*meta-local-029*|*meta-local-030*|*meta-local-040*|*meta-local-0110*|*meta-local-lic*|*meta-local-ocr*|*meta-local-ecr*|*meta-local-wpe*|*meta-local-nav*)
    echo "OPRIT: comanda pomeneste alt build sau alt strat"; exit 1 ;;
esac

case "$HDS_SKIN_SHA" in *[!0-9a-f]*) echo "OPRIT: HDS_SKIN_SHA trebuie sa fie numai cifre hexazecimale mici"; exit 1 ;; esac
[ ${#HDS_SKIN_SHA} -ge 7 ] && [ ${#HDS_SKIN_SHA} -le 40 ] || { echo "OPRIT: HDS_SKIN_SHA trebuie sa aiba 7-40 caractere"; exit 1; }
# numai exporturi terminate: fara *.partial (export intrerupt), cu usr/, SHA.txt si md5.txt
M=()
for d in "$HOME"/hds/skin-050/"$HDS_SKIN_SHA"*; do
  case "$d" in *.partial) continue ;; esac
  [ -d "$d/usr" ] && [ -f "$d/SHA.txt" ] && [ -f "$d/md5.txt" ] && M+=("$d")
done
if [ ${#M[@]} -ne 1 ]; then
  echo "OPRIT: pentru HDS_SKIN_SHA=$HDS_SKIN_SHA trebuie exact un export terminat in ~/hds/skin-050 (exporta-skin-050.sh)"; exit 1
fi
SK=${M[0]}
( cd "$SK" && md5sum -c --quiet md5.txt ) || { echo "OPRIT: exportul $SK nu se mai potriveste cu md5.txt"; exit 1; }
SS=$(sed -n 's/^comiterea: \([0-9a-f]\{40\}\)$/\1/p' "$SK/SHA.txt")
# skinul si stratul din aceeasi comitere a uneltelor (randul scris de pregateste-meta-local-050.sh)
SU=$(sed -n 's/^hdsatelit-unelte: \([0-9a-f]\{40\}\) .*/\1/p' "$B/meta-local-050/SURSA-050.txt" 2>/dev/null)
if [ -z "$SS" ] || [ "$SS" != "$SU" ]; then
  echo "OPRIT: skinul e din ${SS:-?}, iar meta-local-050 din ${SU:-? (lipseste SURSA-050.txt)}; trebuie aceeasi comitere"; exit 1
fi
echo "skin: $SK ($SS, aceeasi comitere ca meta-local-050)"

if [ -n "$(docker ps -q --filter ancestor=hdsatelit/oe-build:5.6)" ]; then
  echo "OPRIT: ruleaza deja un container de build (hdsatelit/oe-build:5.6); un singur build pe PC"; docker ps; exit 1
fi
# bitbake pornit in afara containerului (comanda acestui script contine si ea cuvantul bitbake, deci se cauta procesele lui)
if pgrep -f 'bin/bitbake|bitbake-server|bitbake-worker' >/dev/null 2>&1; then
  echo "OPRIT: ruleaza deja un bitbake in WSL; un singur build pe PC"; pgrep -af 'bin/bitbake|bitbake-server|bitbake-worker'; exit 1
fi

docker run --rm --name "hds-oe050-$$" -u 1000:1000 \
  --cpus="${OE_CPUS:-16}" --memory="${OE_MEM:-22g}" --memory-swap="${OE_MEM:-22g}" \
  -e BB_NUMBER_THREADS="${BB_NUMBER_THREADS:-8}" -e PARALLEL_MAKE="${PARALLEL_MAKE:--j 8}" \
  -v "$HOME/oe":/oe -v $HDS_RADACINA/hdsatelit-image:/hds/hdsatelit-image:ro -v "$SK/usr":/hds/skin:ro \
  -w /oe/build-enviroment/builds/hds050/u57 hdsatelit/oe-build:5.6 \
  nice -n 19 ionice -c 3 bash -lc "$*"
