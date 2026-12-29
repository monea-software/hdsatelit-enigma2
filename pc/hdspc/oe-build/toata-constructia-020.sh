#!/bin/bash
# Toata constructia imaginii 0.2.0 din comiterile fixate, cu oprire la primul esec (dupa c2-refacere.sh de la 0.1.6):
#   1. meta-local-020 (pregateste-meta-local-020.sh: intai --uscat, apoi de-adevaratelea); daca exista deja, numai
#      verifica SURSA-020.txt (aceleasi comiteri) si nu-l reface; --din-nou il sterge si il face din nou;
#   2. skinul (exporta-skin-020.sh, la comiterea uneltelor);
#   3. dosarul hds020 (fa-dosar-build-020.sh), numai daca nu exista;
#   4. construieste-020.sh (bitbake enigma2-hdsatelit, hds-ocr + tiresias, hdsatelit-image);
#   5. verifica-pachete-020.sh;
#   6. pregateste-imagine-020.sh --sha <imagine> (zip-ul, kernel.bin, rootfs.tar.bz2, imageversion, marcajul si
#      md5-pc.txt in $HDS_RADACINA/copii-receptor-161/imagine-020, numai daca totul trece);
#   7. verifica-rootfs-020.py pe rootfs.tar.bz2 de acolo.
# Lista termenilor interzisi NU e in niciun depozit: $HDS_RADACINA/copii-receptor-161/imagine-020-privat/termeni-kit.txt
# (in afara git-ului), altfel cea din imagine-019-privat, apoi din imagine-018-privat, apoi din imagine-017-privat,
# langa ea (HDS_TERMENI o schimba).
# Comiterile se dau ca argumente, fara valori implicite: fara --unelte si --imagine scriptul se opreste.
# Rulare, in WSL, cu `wsl -e sleep <secunde>` tinut deschis din Windows cat dureaza:
#   bash toata-constructia-020.sh --unelte <sha-hdsatelit-unelte> --imagine <sha-hdsatelit-image> [--din-nou]
set -u
SU=
SI=
DIN_NOU=0
while [ $# -gt 0 ]; do
  case "$1" in
    --unelte) SU=${2:-}; shift 2 ;;
    --imagine) SI=${2:-}; shift 2 ;;
    --din-nou) DIN_NOU=1; shift ;;
    *) echo "argument necunoscut: $1"; exit 2 ;;
  esac
done
[ -n "$SU" ] && [ -n "$SI" ] || { echo "OPRIT: folosire: $0 --unelte <sha-hdsatelit-unelte> --imagine <sha-hdsatelit-image> [--din-nou] (comiterile nu au valori implicite)"; exit 2; }
# comiterile intregi (SURSA-020.txt le are intregi; un inceput de comitere nu s-ar potrivi la verificarea de mai jos)
SU=$(git -c safe.directory=$HDS_RADACINA/hdsatelit-unelte -C $HDS_RADACINA/hdsatelit-unelte rev-parse --verify --quiet "$SU^{commit}")   || { echo "OPRIT: comiterea data la --unelte nu exista in hdsatelit-unelte"; exit 1; }
SI=$(git -c safe.directory=$HDS_RADACINA/hdsatelit-image -C $HDS_RADACINA/hdsatelit-image rev-parse --verify --quiet "$SI^{commit}")   || { echo "OPRIT: comiterea data la --imagine nu exista in hdsatelit-image"; exit 1; }
O=$(cd "$(dirname "$0")" && pwd)
S=$(cd "$O/../scripturi" && pwd)
IMG=$HDS_RADACINA/copii-receptor-161/imagine-020
ML=$HOME/oe/build-enviroment/meta-local-020
TERMENI=${HDS_TERMENI:-$HDS_RADACINA/copii-receptor-161/imagine-020-privat/termeni-kit.txt}
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-019-privat/termeni-kit.txt
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-018-privat/termeni-kit.txt
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/copii-receptor-161/imagine-017-privat/termeni-kit.txt
[ -f "$TERMENI" ] || { echo "OPRIT: lipseste lista termenilor interzisi (HDS_TERMENI)"; exit 1; }
pas() { echo "=== $(date '+%H:%M:%S') $1"; shift; "$@"; local c=$?; echo "=== cod $c"; [ $c -eq 0 ] || { echo "OPRIT"; exit $c; }; }
echo "unelte $SU, imagine $SI"
if [ -e "$ML" ] && [ "$DIN_NOU" = 1 ]; then
  pas "sterg meta-local-020 (--din-nou)" rm -rf "$ML"
fi
if [ -e "$ML" ]; then
  grep -q "^hdsatelit-unelte: $SU " "$ML/SURSA-020.txt" && grep -q "): $SI\$" "$ML/SURSA-020.txt" \
    || { echo "OPRIT: $ML exista, dar SURSA-020.txt nu e din aceste comiteri (--din-nou il face din nou)"; exit 1; }
  echo "=== meta-local-020 exista deja, din aceleasi comiteri (SURSA-020.txt)"
else
  pas "meta-local-020 uscat" bash "$O/pregateste-meta-local-020.sh" --unelte "$SU" --imagine "$SI" --uscat
  pas "meta-local-020" bash "$O/pregateste-meta-local-020.sh" --unelte "$SU" --imagine "$SI"
fi
pas "skin" bash "$O/exporta-skin-020.sh" "$SU"
if [ -e "$HOME/oe/build-enviroment/builds/hds020" ]; then echo "=== dosarul hds020 exista deja"
else pas "dosarul hds020" bash "$O/fa-dosar-build-020.sh"; fi
pas "constructia" bash "$O/construieste-020.sh"
pas "verifica-pachete" bash "$O/verifica-pachete-020.sh"
pas "pregateste-imagine" bash "$S/pregateste-imagine-020.sh" --sha "$SI" --termeni-kit "$TERMENI"
pas "verifica-rootfs" python3 "$O/verifica-rootfs-020.py" "$IMG/rootfs.tar.bz2" --sha "$SI" --termeni-kit "$TERMENI"
echo "=== $(date '+%H:%M:%S') TOATE GATA: imaginea si md5-pc.txt in $IMG"
