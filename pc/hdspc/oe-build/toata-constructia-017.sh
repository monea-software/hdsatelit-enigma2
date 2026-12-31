#!/bin/bash
# Toata constructia imaginii 0.1.7 din comiterile fixate, cu oprire la primul esec (dupa c2-refacere.sh de la 0.1.6):
#   1. meta-local-017 (pregateste-meta-local-017.sh: intai --uscat, apoi de-adevaratelea); daca exista deja, numai
#      verifica SURSA-017.txt (aceleasi comiteri) si nu-l reface; --din-nou il sterge si il face din nou;
#   2. skinul (exporta-skin-017.sh, la comiterea uneltelor);
#   3. dosarul hds017 (fa-dosar-build-017.sh), numai daca nu exista;
#   4. construieste-017.sh (bitbake enigma2-hdsatelit, hds-ocr + tiresias, hdsatelit-image);
#   5. verifica-pachete-017.sh;
#   6. pregateste-imagine-017.sh --sha <imagine> (zip-ul, kernel.bin, rootfs.tar.bz2, imageversion, marcajul si
#      md5-pc.txt in $HDS_RADACINA/copii-receptor-161/imagine-017, numai daca totul trece);
#   7. verifica-rootfs-017.py pe rootfs.tar.bz2 de acolo.
# Lista termenilor kitului NU e in niciun depozit: $HDS_RADACINA/copii-receptor-161/imagine-017-privat/termeni-kit.txt
# (in afara git-ului), altfel cea din tools/tmp/imagine-016-privat (HDS_TERMENI o schimba).
# Rulare, in WSL, cu `wsl -e sleep <secunde>` tinut deschis din Windows cat dureaza:
#   bash toata-constructia-017.sh [--unelte <sha>] [--imagine <sha>] [--din-nou]
#   (implicit: comiterile constructiei 0.1.7 din 02.10.2026)
set -u
SU=0c072773925b0f1f85ee1eb2e39ad5e8b2963d11
SI=fcf92162c5974f6eb2b5c8436f8e91b43cd87039
DIN_NOU=0
while [ $# -gt 0 ]; do
  case "$1" in
    --unelte) SU=${2:-}; shift 2 ;;
    --imagine) SI=${2:-}; shift 2 ;;
    --din-nou) DIN_NOU=1; shift ;;
    *) echo "argument necunoscut: $1"; exit 2 ;;
  esac
done
O=$(cd "$(dirname "$0")" && pwd)
S=$(cd "$O/../scripturi" && pwd)
IMG=$HDS_RADACINA/copii-receptor-161/imagine-017
ML=$HOME/oe/build-enviroment/meta-local-017
TERMENI=${HDS_TERMENI:-$HDS_RADACINA/copii-receptor-161/imagine-017-privat/termeni-kit.txt}
[ -f "$TERMENI" ] || TERMENI=$HDS_RADACINA/tools/tmp/imagine-016-privat/termeni-kit.txt
[ -f "$TERMENI" ] || { echo "OPRIT: lipseste lista termenilor kitului (HDS_TERMENI)"; exit 1; }
pas() { echo "=== $(date '+%H:%M:%S') $1"; shift; "$@"; local c=$?; echo "=== cod $c"; [ $c -eq 0 ] || { echo "OPRIT"; exit $c; }; }
echo "unelte $SU, imagine $SI"
if [ -e "$ML" ] && [ "$DIN_NOU" = 1 ]; then
  pas "sterg meta-local-017 (--din-nou)" rm -rf "$ML"
fi
if [ -e "$ML" ]; then
  grep -q "^hdsatelit-unelte: $SU " "$ML/SURSA-017.txt" && grep -q "): $SI\$" "$ML/SURSA-017.txt" \
    || { echo "OPRIT: $ML exista, dar SURSA-017.txt nu e din aceste comiteri (--din-nou il face din nou)"; exit 1; }
  echo "=== meta-local-017 exista deja, din aceleasi comiteri (SURSA-017.txt)"
else
  pas "meta-local-017 uscat" bash "$O/pregateste-meta-local-017.sh" --unelte "$SU" --imagine "$SI" --uscat
  pas "meta-local-017" bash "$O/pregateste-meta-local-017.sh" --unelte "$SU" --imagine "$SI"
fi
pas "skin" bash "$O/exporta-skin-017.sh" "$SU"
if [ -e "$HOME/oe/build-enviroment/builds/hds017" ]; then echo "=== dosarul hds017 exista deja"
else pas "dosarul hds017" bash "$O/fa-dosar-build-017.sh"; fi
pas "constructia" bash "$O/construieste-017.sh"
pas "verifica-pachete" bash "$O/verifica-pachete-017.sh"
pas "pregateste-imagine" bash "$S/pregateste-imagine-017.sh" --sha "$SI" --termeni-kit "$TERMENI"
pas "verifica-rootfs" python3 "$O/verifica-rootfs-017.py" "$IMG/rootfs.tar.bz2" --sha "$SI" --termeni-kit "$TERMENI"
echo "=== $(date '+%H:%M:%S') TOATE GATA: imaginea si md5-pc.txt in $IMG"
