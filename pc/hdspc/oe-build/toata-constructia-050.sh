#!/bin/bash
# Toata constructia imaginii 0.5.0 din comiterile fixate, cu oprire la primul esec (dupa toata-constructia-040.sh):
#   1. meta-local-050 (pregateste-meta-local-050.sh: intai --uscat, apoi de-adevaratelea); daca exista deja, numai
#      verifica SURSA-050.txt (aceleasi comiteri, acelasi fel: proba sau nu) si nu-l reface; --din-nou il sterge si il
#      face din nou (dosarul de build hds050 ramane, deci a doua constructie ia aproape totul din tmp si sstate);
#   2. skinul (exporta-skin-050.sh, la comiterea uneltelor);
#   3. dosarul hds050 (fa-dosar-build-050.sh), numai daca nu exista;
#   4. construieste-050.sh (bitbake enigma2-hdsatelit, hds-ocr + tiresias + hdsatelit-jurnal, hdsatelit-image);
#   5. verifica-pachete-050.sh;
#   5b. gaurile de securitate cunoscute (CVE) ale pachetelor imaginii: unelte/securitate/verifica_cve.py tot --baza 0.5.0,
#      raportul (raport-cve-<data>.md si .json, pachete.json, oe-cve-<data>.json) in <jurnale>/cve; NUMAI raporteaza:
#      orice cod de iesire se scrie in jurnal si constructia merge mai departe (unealta nu are prag de oprire; iese cu
#      cod diferit de 0 numai cand nu a putut face raportul); cel mult 90 de minute;
#   6. pregateste-imagine-050.sh --sha <imagine> (zip-ul, kernel.bin, rootfs.tar.bz2, imageversion, marcajul si
#      md5-pc.txt in $HDS_RADACINA/copii-receptor-161/imagine-050, numai daca totul trece);
#   7. verifica-rootfs-050.py pe rootfs.tar.bz2 de acolo;
#   8. cauta-nume-rootfs.py pe acelasi rootfs.tar.bz2 (numele altor imagini, ca la 0.4.0);
#   9. fa-stick-050.sh: dosarul stick/ cu fisierele exact cum stau pe stick (amiko/viper4kv20/...), md5 si PASI-EDUARD.txt.
# PROBA: --arbore (stratul din arborele de lucru, necomis) si/sau --petic <fisier> (peticul versiunii peste comiterea
# imaginii) merg mai departe la pregateste-meta-local-050.sh; atunci iesirea e in imagine-050-proba (alt dosar, pe care
# nu-l ia nicio unealta de urcare pe stick) si jurnalele in imagine-050-proba/jurnale. Constructia adevarata se face
# numai din comiteri, fara aceste optiuni, cu --din-nou dupa o proba.
# Lista termenilor interzisi NU e in niciun depozit: $HDS_RADACINA/copii-receptor-161/imagine-050-privat/termeni-kit.txt
# (in afara git-ului), altfel cea din imagine-040-privat, imagine-030-privat, apoi imagine-017-privat (HDS_TERMENI o schimba).
# Rulare, in WSL, desprinsa de terminal (uneltele agentilor opresc comenzile care trec de 2 ore):
#   bash toata-constructia-050.sh --unelte <sha-hdsatelit-unelte> --imagine <sha-hdsatelit-image> [--din-nou] --desprins
#   proba: ... --arbore --petic /mnt/d/.../versiune-050.patch --desprins
# Sfarsitul bun e randul "TOATE GATA" in jurnal (imagine-050[-proba]/jurnale/toata-constructia-050.log).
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
    *) echo "argument necunoscut: $1"; exit 2 ;;
  esac
done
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
if [ "$PROBA" = 1 ]; then IMG=$HDS_RADACINA/copii-receptor-161/imagine-050-proba
else IMG=$HDS_RADACINA/copii-receptor-161/imagine-050; fi
export HDS_JURNALE=$IMG/jurnale
if [ "$DESPRINS" = 1 ]; then
  mkdir -p "$HDS_JURNALE" || { echo "OPRIT: nu pot face $HDS_JURNALE"; exit 1; }
  JL=$HDS_JURNALE/toata-constructia-050.log
  ARG=(--unelte "$SU" --imagine "$SI"); [ "$DIN_NOU" = 1 ] && ARG+=(--din-nou)
  [ "$ARBORE" = 1 ] && ARG+=(--arbore); [ -n "$PETIC" ] && ARG+=(--petic "$PETIC")
  # setsid -f: procesul pleaca din sesiunea lui wsl.exe inainte ca acesta sa iasa (altfel wsl.exe il opreste la iesire)
  setsid -f nohup bash "$O/$(basename "$0")" "${ARG[@]}" > "$JL" 2>&1 < /dev/null
  sleep 2
  echo "pornita desprinsa (setsid -f nohup); jurnalul $JL (sfarsitul bun: TOATE GATA)"
  exit 0
fi
ML=$HOME/oe/build-enviroment/meta-local-050
TERMENI=${HDS_TERMENI:-$HDS_RADACINA/copii-receptor-161/imagine-050-privat/termeni-kit.txt}
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-040-privat/termeni-kit.txt
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-030-privat/termeni-kit.txt
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-017-privat/termeni-kit.txt
[ -f "$TERMENI" ] || { echo "OPRIT: lipseste lista termenilor interzisi (HDS_TERMENI)"; exit 1; }
pas() { echo "=== $(date '+%H:%M:%S') $1"; shift; "$@"; local c=$?; echo "=== cod $c"; [ $c -eq 0 ] || { echo "OPRIT"; exit $c; }; }
# pas care numai raporteaza: codul ajunge in jurnal, constructia merge mai departe oricum
raport() { echo "=== $(date '+%H:%M:%S') $1 (numai raport, nu opreste constructia)"; shift; "$@"; local c=$?
  echo "=== cod $c$( [ $c -ne 0 ] && echo ' (ATENTIE: raportul n-a iesit intreg; constructia merge mai departe)')"; return 0; }
CVE_PY=$(cd "$O/../../.." && pwd)/unelte/securitate/verifica_cve.py
echo "unelte $SU, imagine $SI$( [ "$PROBA" = 1 ] && echo ", PROBA (arbore=$ARBORE, petic=${PETIC:-niciunul})")"
echo "iesirea: $IMG; prioritatea: nice 19, ionice 3 (oe-050.sh)"
ARGML=(--unelte "$SU" --imagine "$SI"); [ "$ARBORE" = 1 ] && ARGML+=(--arbore); [ -n "$PETIC" ] && ARGML+=(--petic "$PETIC")
if [ -e "$ML" ] && [ "$DIN_NOU" = 1 ]; then
  pas "sterg meta-local-050 (--din-nou; dosarul de build hds050 ramane)" rm -rf "$ML"
fi
if [ -e "$ML" ]; then
  grep -q "^hdsatelit-unelte: $SU " "$ML/SURSA-050.txt" && grep -q "): $SI\$" "$ML/SURSA-050.txt" \
    || { echo "OPRIT: $ML exista, dar SURSA-050.txt nu e din aceste comiteri (--din-nou il face din nou)"; exit 1; }
  if grep -q '^PROBA' "$ML/SURSA-050.txt"; then e_arbore=1; else e_arbore=0; fi
  if grep -q '^petic (PROBA)' "$ML/SURSA-050.txt"; then e_petic=1; else e_petic=0; fi
  [ "$e_arbore" = "$ARBORE" ] && [ "$e_petic" = "$([ -n "$PETIC" ] && echo 1 || echo 0)" ] \
    || { echo "OPRIT: $ML e de alt fel (proba sau nu) decat cererea de acum (--din-nou il face din nou)"; exit 1; }
  echo "=== meta-local-050 exista deja, din aceleasi comiteri si de acelasi fel (SURSA-050.txt)"
else
  pas "meta-local-050 uscat" bash "$O/pregateste-meta-local-050.sh" "${ARGML[@]}" --uscat
  pas "meta-local-050" bash "$O/pregateste-meta-local-050.sh" "${ARGML[@]}"
fi
pas "skin" bash "$O/exporta-skin-050.sh" "$SU"
if [ -e "$HOME/oe/build-enviroment/builds/hds050" ]; then echo "=== dosarul hds050 exista deja"
else pas "dosarul hds050" bash "$O/fa-dosar-build-050.sh"; fi
pas "constructia" bash "$O/construieste-050.sh"
pas "verifica-pachete" bash "$O/verifica-pachete-050.sh"
raport "gaurile de securitate cunoscute (CVE) ale pachetelor" timeout 5400 python3 "$CVE_PY" tot --baza 0.5.0 --iesire "$HDS_JURNALE/cve"
grep -h -m1 'CVE nepatchuite' "$HDS_JURNALE"/cve/raport-cve-*.md 2>/dev/null | tail -1 | sed 's/^/    CVE: /'
pas "pregateste-imagine" bash "$S/pregateste-imagine-050.sh" --sha "$SI" --termeni-kit "$TERMENI" --iesire "$IMG"
pas "verifica-rootfs" python3 "$O/verifica-rootfs-050.py" "$IMG/rootfs.tar.bz2" --sha "$SI" --termeni-kit "$TERMENI"
pas "fara nume straine in rootfs" python3 "$O/cauta-nume-rootfs.py" "$IMG/rootfs.tar.bz2" --exceptii "$O/../teste/rootfs_nume_exceptii.txt"
pas "dosarul stickului" bash "$S/fa-stick-050.sh" --imagine "$IMG"
echo "=== $(date '+%H:%M:%S') TOATE GATA: imaginea, md5-pc.txt si stick/ in $IMG$( [ "$PROBA" = 1 ] && echo ' (PROBA: nu se urca pe stick)')"
