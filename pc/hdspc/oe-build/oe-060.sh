#!/bin/bash
# Ca oe-050.sh, pentru imaginea 0.6.0: ruleaza o comanda (de obicei bitbake) in containerul de build OE, in dosarul
# de build hds060. Diferentele fata de oe.sh:
#   - alt nume de container (hds-oe060-<pid>) si dosarul de lucru = dosarul de build hds060
#     (/oe/build-enviroment/builds/hds060/u57, facut de fa-dosar-build-060.sh; stratul lui e meta-local-060);
#   - skinul (/hds/skin) vine dintr-un export curat la o comitere fixata a uneltelor (exporta-skin-060.sh), nu din
#     checkout-ul de lucru al lui hdsatelit-unelte; comiterea se da in HDS_SKIN_SHA (intreaga sau inceputul ei) si
#     trebuie sa fie aceeasi cu randul hdsatelit-unelte din meta-local-060/SURSA-060.txt; un export *.partial nu se ia;
#   - refuza daca alt container lucreaza in acelasi dosar de build, daca ruleaza deja doua (paza-build-060.sh, din
#     26.10.2026; inainte un singur build pe PC) sau un bitbake fara container, si orice comanda care
#     pomeneste alt build (openatv/release, hds014 ... hds050, hds0110, hdsvid, hdslic, hdsocr, hdsecr, hdswpe, hdsnav,
#     cve030 ... cve050 cu cve050s si cve050u) sau alt strat (meta-local, meta-local-014 ... meta-local-050,
#     meta-local-vid, meta-video si ale loturilor).
# Restul e ca in oe.sh: arborele /oe e ~/oe din WSL; hdsatelit-image doar-citire in /hds/hdsatelit-image (reteta
# enigma2-hdsatelit ia de acolo comiterea fixata in SRCREV); limitele de procesor si prioritate la fel (nice 19,
# ionice 3). Memoria: implicit 22g (OE_MEM o schimba): WebKit s-a compilat la -j 8 in 22 GB.
# construieste-pachete.sh --baza 0.6.0 (actualizarile 0.6.x) foloseste acest script (oe-<NR>.sh).
# Alt model (HDS_MODEL, model-060.sh): dosarul builds/hds060<sufix>/<masina> (u57; la V40 u571) si stratul
# meta-local-060<sufix> (fa-dosar-build-060.sh si pregateste-meta-local-060.sh cu acelasi HDS_MODEL); comanda nu are
# voie sa pomeneasca dosarele lui V20.
# Exemple (in WSL):
#   HDS_SKIN_SHA=<sha> bash oe-060.sh ". ./env.source && bitbake enigma2-hdsatelit"
#   HDS_SKIN_SHA=<sha> bash oe-060.sh ". ./env.source && bitbake hdsatelit-image"
set -u
: "${HDS_SKIN_SHA:?lipseste HDS_SKIN_SHA: comiterea hdsatelit-unelte exportata cu exporta-skin-060.sh}"
[ $# -ge 1 ] || { echo "folosire: HDS_SKIN_SHA=<sha> $0 \"<comanda>\""; exit 2; }

. "$(cd "$(dirname "$0")" && pwd)/model-060.sh"
B=$HOME/oe/build-enviroment
D=hds060$HDS_SUF
ML=meta-local-060$HDS_SUF
BD=$B/builds/$D/$HDS_MASINA
[ -d "$BD/conf" ] || { echo "OPRIT: lipseste $BD/conf (fa-dosar-build-060.sh)"; exit 1; }
[ -f "$B/$ML/conf/layer.conf" ] || { echo "OPRIT: lipseste $B/$ML (pregateste-meta-local-060.sh)"; exit 1; }
grep -q "/oe/build-enviroment/$ML " "$BD/conf/bblayers.conf" \
  || { echo "OPRIT: bblayers.conf din $D nu cere $ML"; exit 1; }
if grep -q 'meta-video' "$BD/conf/bblayers.conf"; then
  echo "OPRIT: bblayers.conf din $D cere stratul meta-video (nu intra in 0.6.0)"; exit 1
fi
grep -qx "export MACHINE=$HDS_MASINA" "$BD/env.source" || { echo "OPRIT: env.source din $D nu are MACHINE=$HDS_MASINA"; exit 1; }
if [ -n "$HDS_SUF" ]; then
  grep -qx "export MACHINEBUILD=$HDS_MODEL" "$BD/env.source" || { echo "OPRIT: env.source din $D nu are MACHINEBUILD=$HDS_MODEL"; exit 1; }
  case "$*" in
    *hds060/*|*hds060\ *|*meta-local-060\ *|*meta-local-060/*) echo "OPRIT: comanda pomeneste dosarele lui V20 (hds060, meta-local-060)"; exit 1 ;;
  esac
fi
case "$*" in
  *openatv/release*|*hds01[0-9]*|*hds02[0-9]*|*hds03[0-9]*|*hds04[0-9]*|*hds050*|*hdsvid*|*cve0[3-5]0*|*hds0110*|*hdslic*|*hdsocr*|*hdsecr*|*hdswpe*|*hdsnav*|*meta-local\ *|*meta-local/*|*meta-local-01[0-9]*|*meta-local-02[0-9]*|*meta-local-03[0-9]*|*meta-local-04[0-9]*|*meta-local-050*|*meta-local-0110*|*meta-local-vid*|*meta-local-lic*|*meta-local-ocr*|*meta-local-ecr*|*meta-local-wpe*|*meta-local-nav*|*meta-video*)
    echo "OPRIT: comanda pomeneste alt build sau alt strat"; exit 1 ;;
esac

case "$HDS_SKIN_SHA" in *[!0-9a-f]*) echo "OPRIT: HDS_SKIN_SHA trebuie sa fie numai cifre hexazecimale mici"; exit 1 ;; esac
[ ${#HDS_SKIN_SHA} -ge 7 ] && [ ${#HDS_SKIN_SHA} -le 40 ] || { echo "OPRIT: HDS_SKIN_SHA trebuie sa aiba 7-40 caractere"; exit 1; }
# numai exporturi terminate: fara *.partial (export intrerupt), cu usr/, SHA.txt si md5.txt
M=()
for d in "$HOME"/hds/skin-060/"$HDS_SKIN_SHA"*; do
  case "$d" in *.partial) continue ;; esac
  [ -d "$d/usr" ] && [ -f "$d/SHA.txt" ] && [ -f "$d/md5.txt" ] && M+=("$d")
done
if [ ${#M[@]} -ne 1 ]; then
  echo "OPRIT: pentru HDS_SKIN_SHA=$HDS_SKIN_SHA trebuie exact un export terminat in ~/hds/skin-060 (exporta-skin-060.sh)"; exit 1
fi
SK=${M[0]}
( cd "$SK" && md5sum -c --quiet md5.txt ) || { echo "OPRIT: exportul $SK nu se mai potriveste cu md5.txt"; exit 1; }
SS=$(sed -n 's/^comiterea: \([0-9a-f]\{40\}\)$/\1/p' "$SK/SHA.txt")
# skinul si stratul din aceeasi comitere a uneltelor (randul scris de pregateste-meta-local-060.sh)
SU=$(sed -n 's/^hdsatelit-unelte: \([0-9a-f]\{40\}\) .*/\1/p' "$B/$ML/SURSA-060.txt" 2>/dev/null)
# lotul imagine-060-sf8008m: randul "skinul:" (skinul actualizarii unui model, cand cel de la unelte e altul) il inlocuieste
SKA=$(sed -n 's/^skinul: \([0-9a-f]\{40\}\) .*/\1/p' "$B/$ML/SURSA-060.txt" 2>/dev/null)
[ -n "$SKA" ] && SU=$SKA
if [ -z "$SS" ] || [ "$SS" != "$SU" ]; then
  echo "OPRIT: skinul e din ${SS:-?}, iar $ML din ${SU:-? (lipseste SURSA-060.txt)}; trebuie aceeasi comitere"; exit 1
fi
echo "skin: $SK ($SS, aceeasi comitere ca $ML)"

# cel mult doua constructii odata, niciodata in acelasi dosar (paza-build-060.sh, hotarat 26.10.2026)
. "$(cd "$(dirname "$0")" && pwd)/paza-build-060.sh"
if alt_build_in "/oe/build-enviroment/builds/$D/$HDS_MASINA"; then
  echo "OPRIT: ruleaza deja un build in builds/$D/$HDS_MASINA, sau doua builduri pe PC, sau un bitbake fara container"
  docker ps; pgrep -af 'bin/bitbake|bitbake-server|bitbake-worker' | head -3; exit 1
fi

docker run --rm --name "hds-oe060$HDS_SUF-$$" -u 1000:1000 \
  --cpus="${OE_CPUS:-16}" --memory="${OE_MEM:-22g}" --memory-swap="${OE_MEM:-22g}" \
  -e BB_NUMBER_THREADS="${BB_NUMBER_THREADS:-8}" -e PARALLEL_MAKE="${PARALLEL_MAKE:--j 8}" \
  -v "$HOME/oe":/oe -v $HDS_RADACINA/hdsatelit-image:/hds/hdsatelit-image:ro -v "$SK/usr":/hds/skin:ro \
  -w /oe/build-enviroment/builds/$D/$HDS_MASINA hdsatelit/oe-build:5.6 \
  nice -n 19 ionice -c 3 bash -lc "$*"
