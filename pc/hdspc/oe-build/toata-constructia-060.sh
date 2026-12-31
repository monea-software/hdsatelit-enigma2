#!/bin/bash
# Toata constructia imaginii 0.6.0 din comiterile fixate, cu oprire la primul esec (dupa toata-constructia-050.sh):
#   1. meta-local-060 (pregateste-meta-local-060.sh: intai --uscat, apoi de-adevaratelea; scoate din copia din WSL
#      schimbarile AMANATE: glibc si dosarul de recuperare upd_path); daca exista deja, numai verifica SURSA-060.txt
#      (aceleasi comiteri, acelasi fel: proba sau nu) si nu-l reface; --din-nou il sterge si il face din nou (dosarul
#      de build hds060 ramane, deci a doua constructie ia aproape totul din tmp si sstate);
#   2. skinul (exporta-skin-060.sh, la comiterea uneltelor);
#   3. dosarul hds060 (fa-dosar-build-060.sh), numai daca nu exista;
#   4. construieste-060.sh (bitbake enigma2-hdsatelit, hds-ocr + tiresias + hdsatelit-jurnal, hdsatelit-image);
#   5. verifica-pachete-060.sh;
#   5b. gaurile de securitate cunoscute (CVE) ale pachetelor imaginii: unelte/securitate/verifica_cve.py tot --baza 0.6.0,
#      raportul in <jurnale>/cve; NUMAI raporteaza (orice cod de iesire se scrie in jurnal, constructia merge mai
#      departe); cel mult 90 de minute; HDS_FARA_CVE=1 il sare;
#   6. pregateste-imagine-060.sh --sha <imagine> (zip-ul, kernel.bin, rootfs.tar.bz2, imageversion, marcajul si
#      md5-pc.txt in $HDS_RADACINA/copii-receptor-161/imagine-060, numai daca totul trece);
#   7. verifica-rootfs-060.py pe rootfs.tar.bz2 de acolo (cu imaginea CURATA: chei, jetoane, feedul de proba, adresele
#      de acasa, caile PC-ului, amprentele lui .122; raportul parolei root si al SSH-ului la prima pornire);
#   8. cauta-nume-rootfs.py pe acelasi rootfs.tar.bz2 (numele altor imagini, ca la 0.5.0);
#   8b. CRITERIUL: compara-pachete-060.py, pachetele din rootfs (nume si versiune, din var/lib/opkg/status) fata de
#      `opkg list-installed` de pe .122 (HDS_OPKG_122, implicit lista din 23.10 din dosarul lotului imagine-060);
#      orice diferenta neexplicata opreste aici, inainte de stick;
#   9. fa-stick-060.sh: arhiva PUBLICA (public/hdsatelit-0.6.0-viper4kv20-<data>.zip cu CITESTE.txt, SHA256SUMS,
#      info.json) si dosarul stick/ pentru .122 (amiko/viper4kv20, cheia PC-ului, md5, PASI-EDUARD.txt).
# PROBA: --arbore (stratul din arborele de lucru, necomis) si/sau --petic <fisier> (peticul versiunii peste comiterea
# imaginii) merg mai departe la pregateste-meta-local-060.sh; atunci iesirea e in imagine-060-proba (alt dosar, pe care
# nu-l ia nicio unealta de urcare pe stick) si jurnalele in imagine-060-proba/jurnale. Constructia adevarata se face
# numai din comiteri, fara aceste optiuni, cu --din-nou dupa o proba.
# Lista termenilor interzisi NU e in niciun depozit: $HDS_RADACINA/copii-receptor-161/imagine-060-privat/termeni-kit.txt
# (in afara git-ului), altfel cea din imagine-050-privat, imagine-040-privat, imagine-030-privat, apoi imagine-017-privat
# (HDS_TERMENI o schimba).
# Rulare, in WSL, desprinsa de terminal (uneltele agentilor opresc comenzile care trec de 2 ore):
#   bash toata-constructia-060.sh --unelte <sha-hdsatelit-unelte> --imagine <sha-hdsatelit-image> [--din-nou] --desprins
#   proba: ... --arbore --petic /mnt/d/.../versiune-060.patch --desprins
# Sfarsitul bun e randul "TOATE GATA" in jurnal (imagine-060[-proba]/jurnale/toata-constructia-060.log).
# Alt model: --model viper4kv30 (HDS_MODEL, oe-build/model-060.sh): totul cu sufixul -v30 (stratul meta-local-060-v30,
# dosarul builds/hds060-v30/u57 cu TMPDIR propriu, iesirea imagine-060-v30[-proba]); lantul V20 nu se atinge. In plus,
# dupa criteriu (aceleasi pachete si versiuni ca 0.6.0 V20, deci aceeasi lista de pe .122), pasul 8c: rootfs-ul fata de
# cel al imaginii 0.6.0 V20 (compara-rootfs-modele.py; numai fisierele de nume au voie sa difere). Arhiva publica
# hdsatelit-0.6.0-viper4kv30-<data>.zip, pentru testeri; fara stick/ (nu avem un V30).
# Alt model pe alta masina: --model viper4kv40 (lotul imagine-060-v40, masina u571): dosarul builds/hds060-v40/u571 cu
# TMPDIR propriu, stratul meta-local-060-v40, iesirea imagine-060-v40[-proba]; criteriul cu perechile pachetelor
# producatorului (dinobot-<x>-u571 / -u57 de pe .122, aceeasi versiune cu data arhivei u571); pasul 8c cu
# compara-rootfs-masina.py (fisierele producatorului = arhivele u571 din DL_DIR, pachetele masinii construite din nou).
# CVE pe model (TODO 34a): la alt model verifica_cve.py primeste dosarul de build al modelului (--build-model: manifestul,
# pkgdata, straturile, conf-ul si env.source de acolo) si un dosar de verificare separat, builds/cve060<sufix>.
# V10: --model viper4k (lotul imagine-060-v10, primul Amiko Viper 4K, masina viper4k din stratul meta-amiko): dosarul
# builds/hds060-v10/viper4k, stratul meta-local-060-v10, iesirea imagine-060-v10[-proba]; versiunea e cea a codului
# (model-060.sh: HDS_VERSIUNE 0.6.6, --imagine = comiterea actualizarii publicate 6, skinul acelasi; vezi
# pregateste-meta-local-060.sh), deci zip-ul e hdsatelit-0.6.6-viper4k-<data>; CVE cu manifestul acelei versiuni;
# criteriul si pasul 8c intr-un singur pas, compara-rootfs-v10.py: rootfs-ul fata de 0.6.0 V20 plus pachetele
# actualizarii 6, cu explicatiile pe pachete din explicatii-rootfs-v10.txt; arhiva publica cu amiko/viper4k si e2/update,
# plus arhiva de recuperare a constructiei verificata, nepublicata (fa-stick-060.sh).
# SF8008: --model sf8008 (lotul imagine-060-sf8008, Octagon SF8008, masina sf8008 din stratul meta-octagon): la fel ca
# V10 (versiunea 0.6.6 a actualizarii 6, dosarele hds060-sf8008/sf8008, meta-local-060-sf8008, imagine-060-sf8008[-proba]);
# criteriul si 8c cu compara-rootfs-sf8008.py (arhivele si stratul meta-octagon, explicatii-rootfs-sf8008.txt); arhiva
# publica cu octagon/sf8008 si e2/update, plus arhiva de recuperare a constructiei, nepublicata.
# SF8008 MINI: --model sf8008m (lotul imagine-060-sf8008m, Octagon SF8008 MINI 4K, masina sf8008m din acelasi strat): la
# fel ca SF8008 (0.6.7, actualizarea 7, dosarele hds060-sf8008m/sf8008m, meta-local-060-sf8008m,
# imagine-060-sf8008m[-proba]); criteriul si 8c cu compara-rootfs-sf8008.py --masina sf8008m (arhivele Mini,
# explicatii-rootfs-sf8008m.txt); arhiva publica cu octagon/sf8008m si e2/update, plus recuperarea, nepublicata.
set -u
export OE_MEM=${OE_MEM:-22g}
SU=
SI=
DIN_NOU=0
DESPRINS=0
ARBORE=0
PETIC=
while [ $# -gt 0 ]; do
  case "$1" in
    --unelte) SU=${2:-}; shift 2 ;;
    --imagine) SI=${2:-}; shift 2 ;;
    --din-nou) DIN_NOU=1; shift ;;
    --desprins) DESPRINS=1; shift ;;
    --arbore) ARBORE=1; shift ;;
    --petic) PETIC=${2:-}; shift 2 ;;
    --model) export HDS_MODEL=${2:-}; shift 2 ;;
    *) echo "argument necunoscut: $1"; exit 2 ;;
  esac
done
. "$(cd "$(dirname "$0")" && pwd)/model-060.sh"
[ -n "$SU" ] && [ -n "$SI" ] || { echo "OPRIT: folosire: $0 --unelte <sha-hdsatelit-unelte> --imagine <sha-hdsatelit-image> [--din-nou] [--desprins] [--arbore] [--petic <fisier>] (comiterile nu au valori implicite)"; exit 2; }
SU=$(git -c safe.directory=$HDS_RADACINA/hdsatelit-unelte -C $HDS_RADACINA/hdsatelit-unelte rev-parse --verify --quiet "$SU^{commit}")   || { echo "OPRIT: comiterea data la --unelte nu exista in hdsatelit-unelte"; exit 1; }
SI=$(git -c safe.directory=$HDS_RADACINA/hdsatelit-image -C $HDS_RADACINA/hdsatelit-image rev-parse --verify --quiet "$SI^{commit}")   || { echo "OPRIT: comiterea data la --imagine nu exista in hdsatelit-image"; exit 1; }
if [ -n "$PETIC" ]; then
  [ -f "$PETIC" ] || { echo "OPRIT: peticul $PETIC nu exista"; exit 1; }
  PETIC=$(cd "$(dirname "$PETIC")" && pwd)/$(basename "$PETIC")
fi
PROBA=0; { [ "$ARBORE" = 1 ] || [ -n "$PETIC" ]; } && PROBA=1
O=$(cd "$(dirname "$0")" && pwd)
S=$(cd "$O/../scripturi" && pwd)
if [ "$PROBA" = 1 ]; then IMG=$HDS_RADACINA/copii-receptor-161/imagine-060$HDS_SUF-proba
else IMG=$HDS_RADACINA/copii-receptor-161/imagine-060$HDS_SUF; fi
export HDS_JURNALE=$IMG/jurnale
if [ "$DESPRINS" = 1 ]; then
  mkdir -p "$HDS_JURNALE" || { echo "OPRIT: nu pot face $HDS_JURNALE"; exit 1; }
  JL=$HDS_JURNALE/toata-constructia-060.log
  ARG=(--unelte "$SU" --imagine "$SI" --model "$HDS_MODEL"); [ "$DIN_NOU" = 1 ] && ARG+=(--din-nou)
  [ "$ARBORE" = 1 ] && ARG+=(--arbore); [ -n "$PETIC" ] && ARG+=(--petic "$PETIC")
  # setsid -f: procesul pleaca din sesiunea lui wsl.exe inainte ca acesta sa iasa (altfel wsl.exe il opreste la iesire)
  setsid -f nohup bash "$O/$(basename "$0")" "${ARG[@]}" > "$JL" 2>&1 < /dev/null
  sleep 2
  echo "pornita desprinsa (setsid -f nohup); jurnalul $JL (sfarsitul bun: TOATE GATA)"
  exit 0
fi
ML=$HOME/oe/build-enviroment/meta-local-060$HDS_SUF
TERMENI=${HDS_TERMENI:-$HDS_RADACINA/copii-receptor-161/imagine-060-privat/termeni-kit.txt}
for v in 050 040 030 017; do
  [ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-$v-privat/termeni-kit.txt
done
[ -f "$TERMENI" ] || { echo "OPRIT: lipseste lista termenilor interzisi (HDS_TERMENI)"; exit 1; }
# lista pachetelor de pe .122 (opkg list-installed, numai citire), pentru criteriu
OPKG122=${HDS_OPKG_122:-$(cd "$O/.." && pwd)/lucru-sesiune/pilot-26-09/imagine-060/opkg-122-20261023.txt}
[ -f "$OPKG122" ] || { echo "OPRIT: lipseste lista pachetelor de pe .122 ($OPKG122; HDS_OPKG_122 o schimba)"; exit 1; }
pas() { echo "=== $(date '+%H:%M:%S') $1"; shift; "$@"; local c=$?; echo "=== cod $c"; [ $c -eq 0 ] || { echo "OPRIT"; exit $c; }; }
# pas care numai raporteaza: codul ajunge in jurnal, constructia merge mai departe oricum
raport() { echo "=== $(date '+%H:%M:%S') $1 (numai raport, nu opreste constructia)"; shift; "$@"; local c=$?
  echo "=== cod $c$( [ $c -ne 0 ] && echo ' (ATENTIE: raportul n-a iesit intreg; constructia merge mai departe)')"; return 0; }
CVE_PY=$(cd "$O/../../.." && pwd)/unelte/securitate/verifica_cve.py
echo "model $HDS_MODEL ($HDS_NUME), unelte $SU, imagine $SI$( [ "$PROBA" = 1 ] && echo ", PROBA (arbore=$ARBORE, petic=${PETIC:-niciunul})")"
echo "iesirea: $IMG; prioritatea: nice 19, ionice 3 (oe-060.sh); lista .122: $OPKG122"
ARGML=(--unelte "$SU" --imagine "$SI"); [ "$ARBORE" = 1 ] && ARGML+=(--arbore); [ -n "$PETIC" ] && ARGML+=(--petic "$PETIC")
if [ -e "$ML" ] && [ "$DIN_NOU" = 1 ]; then
  pas "sterg meta-local-060$HDS_SUF (--din-nou; dosarul de build hds060$HDS_SUF ramane)" rm -rf "$ML"
fi
if [ -e "$ML" ]; then
  grep -q "^hdsatelit-unelte: $SU " "$ML/SURSA-060.txt" && grep -q "): $SI\$" "$ML/SURSA-060.txt" \
    || { echo "OPRIT: $ML exista, dar SURSA-060.txt nu e din aceste comiteri (--din-nou il face din nou)"; exit 1; }
  if grep -q '^PROBA' "$ML/SURSA-060.txt"; then e_arbore=1; else e_arbore=0; fi
  if grep -q '^petic (PROBA)' "$ML/SURSA-060.txt"; then e_petic=1; else e_petic=0; fi
  [ "$e_arbore" = "$ARBORE" ] && [ "$e_petic" = "$([ -n "$PETIC" ] && echo 1 || echo 0)" ] \
    || { echo "OPRIT: $ML e de alt fel (proba sau nu) decat cererea de acum (--din-nou il face din nou)"; exit 1; }
  echo "=== meta-local-060$HDS_SUF exista deja, din aceleasi comiteri si de acelasi fel (SURSA-060.txt)"
else
  pas "meta-local-060$HDS_SUF uscat" bash "$O/pregateste-meta-local-060.sh" "${ARGML[@]}" --uscat
  pas "meta-local-060$HDS_SUF" bash "$O/pregateste-meta-local-060.sh" "${ARGML[@]}"
fi
# lotul imagine-060-sf8008m: skinul actualizarii, cand SURSA-060.txt are randul "skinul:" (skinul de la unelte e altul)
SKS=$(sed -n 's/^skinul: \([0-9a-f]\{40\}\) .*/\1/p' "$ML/SURSA-060.txt" 2>/dev/null)
pas "skin" bash "$O/exporta-skin-060.sh" "${SKS:-$SU}"
if [ -e "$HOME/oe/build-enviroment/builds/hds060$HDS_SUF" ]; then echo "=== dosarul hds060$HDS_SUF exista deja"
else pas "dosarul hds060$HDS_SUF" bash "$O/fa-dosar-build-060.sh"; fi
pas "constructia" bash "$O/construieste-060.sh"
pas "verifica-pachete" bash "$O/verifica-pachete-060.sh"
if [ "${HDS_FARA_CVE:-0}" = 1 ]; then
  echo "=== CVE: sarit (HDS_FARA_CVE=1)"
else
  if [ -n "$HDS_SUF" ]; then
    # alt model: manifestul, pkgdata, straturile si env.source din dosarul lui; verificarea in builds/cve060<sufix>
    CVE_MODEL=(--build-model "$HOME/oe/build-enviroment/builds/hds060$HDS_SUF/$HDS_MASINA" --build-cve "cve060$HDS_SUF")
    if [ "$HDS_VERSIUNE" != 0.6.0 ]; then
      # V10: imaginea are versiunea codului (0.6.6), stratul ramane cel al lui 0.6.0 (--baza 0.6.0); manifestul dat de mana
      MV=$(ls -t "$HOME/oe/build-enviroment/builds/hds060$HDS_SUF/$HDS_MASINA/tmp/deploy/images/$HDS_MASINA"/hdsatelit-$HDS_VERSIUNE-$HDS_MODEL-*.manifest 2>/dev/null | head -1)
      [ -n "$MV" ] && CVE_MODEL+=(--manifest "$MV")
    fi
  else
    CVE_MODEL=()
  fi
  raport "gaurile de securitate cunoscute (CVE) ale pachetelor" timeout 5400 python3 "$CVE_PY" tot --baza 0.6.0 "${CVE_MODEL[@]}" --iesire "$HDS_JURNALE/cve"
  grep -h -m1 'CVE nepatchuite' "$HDS_JURNALE"/cve/raport-cve-*.md 2>/dev/null | tail -1 | sed 's/^/    CVE: /'
fi
pas "pregateste-imagine" bash "$S/pregateste-imagine-060.sh" --sha "$SI" --termeni-kit "$TERMENI" --iesire "$IMG"
pas "verifica-rootfs" python3 "$O/verifica-rootfs-060.py" "$IMG/rootfs.tar.bz2" --sha "$SI" --termeni-kit "$TERMENI" --raport "$IMG/raport-curat-060.txt" --model "$HDS_MODEL" --reguli-model "$ML/recipes-local/images/hdsatelit-modele/$HDS_MODEL"
pas "fara nume straine in rootfs" python3 "$O/cauta-nume-rootfs.py" "$IMG/rootfs.tar.bz2" --exceptii "$O/../teste/rootfs_nume_exceptii.txt"
# HDS_REVIZIE (model-060.sh, echipa octagon-r1): la 8c, fisierele lui enigma2-hdsatelit schimbate de comiterile reviziei
# (de la comiterea actualizarii pana la --imagine, randul "revizia:" din SURSA-060.txt) sunt primite ca REVIZIE, numai daca
# sursa lor e schimbata in git intre cele doua comiteri; cand --imagine e chiar comiterea actualizarii, nimic in plus
REV_ARG=()
if [ -n "${HDS_REVIZIE:-}" ]; then
  AIR=$(sed -n 's/^revizia: [^ ]* (codul actualizarii [0-9]*, \([0-9a-f]\{40\}\),.*/\1/p' "$ML/SURSA-060.txt")
  [ -n "$AIR" ] || { echo "OPRIT: $ML/SURSA-060.txt fara randul revizia: (HDS_REVIZIE=$HDS_REVIZIE)"; exit 1; }
  [ "$AIR" = "$SI" ] || REV_ARG=(--revizie "$AIR..$SI" --git-imagine $HDS_RADACINA/hdsatelit-image)
  echo "=== revizia $HDS_REVIZIE: codul actualizarii $HDS_ACTUALIZARE ${AIR:0:10}$( [ "$AIR" = "$SI" ] && echo ' (incalzire, fara comiterile reviziei)' || echo " + comiterile pana la ${SI:0:10}")"
fi
if [ "$HDS_MODEL" = sf8008 ]; then
  # SF8008: ca la V10, criteriul si 8c intr-un singur pas, fata de ce ruleaza azi un V20 (0.6.0 + actualizarea a carei
  # versiune e SF8008)
  R20=${HDS_ROOTFS_V20:-$HDS_RADACINA/copii-receptor-161/imagine-060/rootfs.tar.bz2}
  pas "criteriul si 8c: rootfs-ul SF8008 fata de 0.6.0 V20 si actualizarea $HDS_ACTUALIZARE" python3 "$O/compara-rootfs-sf8008.py" "$R20" "$IMG/rootfs.tar.bz2" \
    --actualizare "${HDS_FEED_060:-$HDS_RADACINA/copii-receptor-161/feed-060}/actualizare-$HDS_ACTUALIZARE" \
    --reguli "$ML/recipes-local/images/hdsatelit-modele/$HDS_MODEL" --arhive "$HOME/oe/build-enviroment/sources" \
    --meta-octagon "$HOME/oe/build-enviroment/meta-oe-alliance/meta-brands/meta-octagon" --explicatii "$O/explicatii-rootfs-sf8008.txt" \
    --versiune "$HDS_VERSIUNE" "${REV_ARG[@]}" --iesire "$IMG/fata-de-v20-060.txt"
  K20=$(dirname "$R20")/kernel.bin
  echo "=== nucleul: kernel.bin md5 $(md5sum < "$IMG/kernel.bin" | cut -c1-32) (linux-octagon, alt nucleu decat al lui V20: $(md5sum < "$K20" | cut -c1-32))"
elif [ "$HDS_MODEL" = sf8008m ]; then
  # SF8008 MINI (lotul imagine-060-sf8008m): ca la SF8008, cu constantele masinii sf8008m (arhivele Mini, numele)
  R20=${HDS_ROOTFS_V20:-$HDS_RADACINA/copii-receptor-161/imagine-060/rootfs.tar.bz2}
  pas "criteriul si 8c: rootfs-ul SF8008 MINI fata de 0.6.0 V20 si actualizarea $HDS_ACTUALIZARE" python3 "$O/compara-rootfs-sf8008.py" "$R20" "$IMG/rootfs.tar.bz2" \
    --masina sf8008m --actualizare "${HDS_FEED_060:-$HDS_RADACINA/copii-receptor-161/feed-060}/actualizare-$HDS_ACTUALIZARE" \
    --reguli "$ML/recipes-local/images/hdsatelit-modele/$HDS_MODEL" --arhive "$HOME/oe/build-enviroment/sources" \
    --meta-octagon "$HOME/oe/build-enviroment/meta-oe-alliance/meta-brands/meta-octagon" --explicatii "$O/explicatii-rootfs-sf8008m.txt" \
    --versiune "$HDS_VERSIUNE" "${REV_ARG[@]}" --iesire "$IMG/fata-de-v20-060.txt"
  K20=$(dirname "$R20")/kernel.bin
  echo "=== nucleul: kernel.bin md5 $(md5sum < "$IMG/kernel.bin" | cut -c1-32) (linux-octagon sf8008m, alt nucleu decat al lui V20: $(md5sum < "$K20" | cut -c1-32))"
elif [ "$HDS_MODEL" = viper4k ]; then
  # V10: criteriul si 8c intr-un singur pas, fata de ce ruleaza azi un V20 (0.6.0 + actualizarea a carei versiune e V10)
  R20=${HDS_ROOTFS_V20:-$HDS_RADACINA/copii-receptor-161/imagine-060/rootfs.tar.bz2}
  pas "criteriul si 8c: rootfs-ul V10 fata de 0.6.0 V20 si actualizarea $HDS_ACTUALIZARE" python3 "$O/compara-rootfs-v10.py" "$R20" "$IMG/rootfs.tar.bz2" \
    --actualizare "${HDS_FEED_060:-$HDS_RADACINA/copii-receptor-161/feed-060}/actualizare-$HDS_ACTUALIZARE" \
    --reguli "$ML/recipes-local/images/hdsatelit-modele/$HDS_MODEL" --arhive "$HOME/oe/build-enviroment/sources" \
    --meta-amiko "$HOME/oe/build-enviroment/meta-oe-alliance/meta-brands/meta-amiko" --explicatii "$O/explicatii-rootfs-v10.txt" \
    --versiune "$HDS_VERSIUNE" "${REV_ARG[@]}" --iesire "$IMG/fata-de-v20-060.txt"
  K20=$(dirname "$R20")/kernel.bin
  echo "=== nucleul: kernel.bin md5 $(md5sum < "$IMG/kernel.bin" | cut -c1-32) (linux-amiko, alt nucleu decat al lui V20: $(md5sum < "$K20" | cut -c1-32))"
else
pas "criteriul: pachetele fata de .122" python3 "$O/compara-pachete-060.py" "$IMG/rootfs.tar.bz2" --opkg-122 "$OPKG122" --sha "$SI" --sursa "$ML/SURSA-060.txt" --masina "$HDS_MASINA" --iesire "$IMG/criteriu-pachete-060.txt"
if [ -n "$HDS_SUF" ]; then
  R20=${HDS_ROOTFS_V20:-$HDS_RADACINA/copii-receptor-161/imagine-060/rootfs.tar.bz2}
  if [ "$HDS_MASINA" = u57 ]; then
    # 8c: aceeasi imagine ca 0.6.0 V20, cu alt nume (ca la imaginile publice: numai fisierele de nume difera)
    pas "rootfs-ul fata de 0.6.0 V20" python3 "$O/compara-rootfs-modele.py" "$R20" "$IMG/rootfs.tar.bz2" --model "$HDS_MODEL" --iesire "$IMG/fata-de-v20-060.txt"
  else
    # 8c pe alta masina: numele, regulile, fisierele producatorului (= arhivele masinii din DL_DIR, cu schimbarile
    # noastre) si pachetele masinii construite din nou; orice alta diferenta opreste
    pas "rootfs-ul fata de 0.6.0 V20 (alta masina: $HDS_MASINA)" python3 "$O/compara-rootfs-masina.py" "$R20" "$IMG/rootfs.tar.bz2" \
      --model "$HDS_MODEL" --masina "$HDS_MASINA" --reguli "$ML/recipes-local/images/hdsatelit-modele/$HDS_MODEL" \
      --arhive "$HOME/oe/build-enviroment/sources" --iesire "$IMG/fata-de-v20-060.txt"
  fi
  # nucleul: acelasi cu al lui 0.6.0 V20? (numai raport; pe alta masina se construieste din nou, din aceeasi arhiva si
  # acelasi defconfig)
  K20=$(dirname "$R20")/kernel.bin
  echo "=== nucleul: kernel.bin md5 $(md5sum < "$IMG/kernel.bin" | cut -c1-32), la 0.6.0 V20 $( [ -f "$K20" ] && md5sum < "$K20" | cut -c1-32 || echo '?')$( [ -f "$K20" ] && cmp -s "$K20" "$IMG/kernel.bin" && echo ' (IDENTIC)' || echo ' (diferit sau necitit)')"
fi
fi
pas "arhiva publica si dosarul stickului" bash "$S/fa-stick-060.sh" --imagine "$IMG"
echo "=== $(date '+%H:%M:%S') TOATE GATA ($HDS_MODEL): imaginea, md5-pc.txt, public/$( [ "$HDS_MODEL" = viper4kv20 ] && echo ' si stick/') in $IMG$( [ "$PROBA" = 1 ] && echo ' (PROBA: nu se urca pe stick si nu se publica)')"
