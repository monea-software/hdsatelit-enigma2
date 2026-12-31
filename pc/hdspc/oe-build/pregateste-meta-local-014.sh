#!/bin/bash
# Lotul 5 (pilotul din 26.09.2026): stratul meta-local-014 pentru build-ul 0.1.4 (dosarul builds/hds014).
# Nu atinge ~/oe/build-enviroment/meta-local (stratul build-ului 0.1.3) si nu porneste bitbake.
#   1. verifica comiterile: <sha-unelte> in hdsatelit-unelte si <sha-imagine> pe ramura claude/happy-ramanujan-83flww
#      din hdsatelit-image (bitbake cere ca SRCREV sa fie pe ramura data in SRC_URI);
#   2. verifica versiunea 0.1.4 la acele comiteri: AC_INIT (configure.ac), PV din enigma2-hdsatelit.bb si din
#      hdsatelit-image.bb, DISTRO_VERSION din conf/distro/hdsatelit.conf (fara ele imaginea iese tot „0.1.3”);
#   3. scoate receptor/imagine-hdsatelit/oe-build/meta-local de la <sha-unelte> cu git archive (autocrlf oprit);
#   4. in enigma2-hdsatelit.bb pune branch=claude/happy-ramanujan-83flww si SRCREV=<sha-imagine> (NU AUTOREV);
#      schimbarea ramane numai aici, in WSL, nu se comite;
#   5. adauga ce e numai in WSL: fisierele urmarite de depozitul openATV (conf/layer.conf si cele doua fisiere-semn);
#   6. tabelul md5 fata de meta-local-ul din WSL, cu verdict pe fiecare fisier; semnaleaza orice diferenta neasteptata
#      (bootlogo 0.4.0, tiresias, hds-ocr, tesseract, leptonica, netguard, watchdog, packagegroups, dinobot-*).
# Scrie intai in meta-local-014.partial si il muta in meta-local-014 numai daca nu e nicio nepotrivire.
# Folosire (in WSL):
#   bash pregateste-meta-local-014.sh --unelte <sha> --imagine <sha> --uscat   (numai arata; scrie doar in
#        $HDS_RADACINA/tools/tmp/meta-local-014-uscat, nimic in ~/oe)
#   bash pregateste-meta-local-014.sh --unelte <sha> --imagine <sha>           (scrie ~/oe/build-enviroment/meta-local-014)
#   --forteaza: muta stratul si cand sunt nepotriviri (numai dupa ce le-a citit un om).
set -u
RU=$HDS_RADACINA/hdsatelit-unelte
RI=$HDS_RADACINA/hdsatelit-image
RAMURA=claude/happy-ramanujan-83flww
PM=receptor/imagine-hdsatelit/oe-build/meta-local
VECHI=$HOME/oe/build-enviroment/meta-local
FINAL=$HOME/oe/build-enviroment/meta-local-014
GU=(git -c core.autocrlf=false -c safe.directory="$RU" -C "$RU")
GI=(git -c core.autocrlf=false -c safe.directory="$RI" -C "$RI")

SU=; SI=; USCAT=0; FORTEAZA=0
while [ $# -gt 0 ]; do
  case "$1" in
    --unelte) SU=${2:-}; shift 2 ;;
    --imagine) SI=${2:-}; shift 2 ;;
    --uscat) USCAT=1; shift ;;
    --forteaza) FORTEAZA=1; shift ;;
    *) echo "argument necunoscut: $1"; exit 2 ;;
  esac
done
[ -n "$SU" ] && [ -n "$SI" ] || { echo "folosire: $0 --unelte <sha> --imagine <sha> [--uscat] [--forteaza]"; exit 2; }

PROBLEME=()
problema() { PROBLEME+=("$*"); echo "  NEPOTRIVIRE: $*"; }

echo "=== 1. comiterile"
SU=$("${GU[@]}" rev-parse --verify --quiet "$SU^{commit}") || { echo "OPRIT: $SU nu exista in hdsatelit-unelte"; exit 1; }
SI=$("${GI[@]}" rev-parse --verify --quiet "$SI^{commit}") || { echo "OPRIT: $SI nu exista in hdsatelit-image"; exit 1; }
echo "  unelte:  $SU  $("${GU[@]}" show -s --format='%ci %s' "$SU" | cut -c1-110)"
echo "  imagine: $SI  $("${GI[@]}" show -s --format='%ci %s' "$SI" | cut -c1-110)"
if "${GI[@]}" merge-base --is-ancestor "$SI" "refs/heads/$RAMURA"; then
  echo "  imagine: pe ramura locala $RAMURA (varful ramurii: $("${GI[@]}" rev-parse --short "refs/heads/$RAMURA"))"
else
  echo "OPRIT: $SI nu e pe ramura locala $RAMURA din hdsatelit-image; bitbake ar cadea la fetch"; exit 1
fi

echo "=== 2. versiunea 0.1.4 la comiterile date"
AC=$("${GI[@]}" show "$SI:configure.ac" | grep -m1 '^AC_INIT')
echo "  hdsatelit-image configure.ac: $AC"
echo "$AC" | grep -q '\[0\.1\.4\]' || problema "AC_INIT nu e 0.1.4 (/etc/image-version ar iesi fara 0014)"
PVE=$("${GU[@]}" show "$SU:$PM/recipes-local/enigma2-hdsatelit/enigma2-hdsatelit.bb" | grep -m1 '^PV ')
PVI=$("${GU[@]}" show "$SU:$PM/recipes-local/images/hdsatelit-image.bb" | grep -m1 '^PV ')
DV=$("${GU[@]}" show "$SU:$PM/conf/distro/hdsatelit.conf" | grep -m1 '^DISTRO_VERSION ')
echo "  enigma2-hdsatelit.bb: $PVE"; echo "  hdsatelit-image.bb:   $PVI"; echo "  hdsatelit.conf:       $DV"
[ "$PVE" = 'PV = "0.1.4+git${SRCPV}"' ] || problema "PV din enigma2-hdsatelit.bb nu e 0.1.4+git\${SRCPV}"
[ "$PVI" = 'PV = "0.1.4"' ] || problema "PV din hdsatelit-image.bb nu e 0.1.4"
[ "$DV" = 'DISTRO_VERSION = "0.1.4"' ] || problema "DISTRO_VERSION nu e 0.1.4 (zip-ul si imageversion ar spune 0.1.3)"

echo "=== 3. stratul din git"
if [ "$USCAT" = 1 ]; then
  T=$HDS_RADACINA/tools/tmp/meta-local-014-uscat
  echo "  MOD USCAT: scriu numai in $T; nimic in ~/oe"
else
  [ -e "$FINAL" ] && { echo "OPRIT: $FINAL exista deja; nu scriu peste el"; exit 1; }
  T=$FINAL.partial
fi
rm -rf "$T"; mkdir -p "$T"
N=$("${GU[@]}" ls-tree -r --name-only "$SU" -- "$PM" | wc -l)
"${GU[@]}" archive --format=tar "$SU" -- "$PM" | tar -x -C "$T" --strip-components=4
F=$(find "$T" -type f | wc -l)
echo "  $N fisiere in git, $F scoase in $T"
[ "$F" -eq "$N" ] || problema "numarul de fisiere difera ($N in git, $F scoase)"

echo "=== 4. reteta enigma2-hdsatelit.bb: ramura si comiterea fixate"
RB=$T/recipes-local/enigma2-hdsatelit/enigma2-hdsatelit.bb
L1='SRC_URI = "git:///hds/hdsatelit-image;protocol=file;branch=main"'
L2='SRCREV = "${AUTOREV}"'
c1=$(grep -cxF "$L1" "$RB"); c2=$(grep -cxF "$L2" "$RB")
if [ "$c1" != 1 ] || [ "$c2" != 1 ]; then
  problema "in reteta, SRC_URI cu branch=main apare de $c1 ori si SRCREV=AUTOREV de $c2 ori (astept 1 si 1)"
else
  awk -v l1="$L1" -v l2="$L2" -v r="$RAMURA" -v s="$SI" -v su="$SU" '
    $0 == l1 { print "# meta-local-014 (lotul 5, 26.09.2026): ramura si comiterea FIXATE, numai in WSL, nu se comite;"
               print "# stratul vine din hdsatelit-unelte " su
               print "SRC_URI = \"git:///hds/hdsatelit-image;protocol=file;branch=" r "\""; next }
    $0 == l2 { print "SRCREV = \"" s "\""; next }
    { print }' "$RB" > "$RB.nou" && mv "$RB.nou" "$RB"
fi
grep -nE '^(SRC_URI|SRCREV|PV) ' "$RB" | sed 's/^/  /'
grep -q 'AUTOREV' "$RB" && problema "AUTOREV a ramas in reteta"
grep -q 'branch=main' "$RB" && problema "branch=main a ramas in reteta"

echo "=== 5. ce e numai in WSL (fisierele urmarite de depozitul openATV)"
mapfile -t OA < <(git -C "$HOME/oe/build-enviroment" ls-files meta-local | sed 's#^meta-local/##')
for f in "${OA[@]}"; do
  if [ -e "$T/$f" ]; then echo "  exista deja in strat: $f"; continue; fi
  mkdir -p "$T/$(dirname "$f")"; cp -p "$VECHI/$f" "$T/$f"; echo "  copiat din WSL: $f"
done

echo "=== 6. tabelul md5 fata de $VECHI"
lista() { ( cd "$1" && find . -path '*/__pycache__' -prune -o -type f ! -name '*.pyc' -print | sed 's#^\./##' | sort ); }
declare -A MN MV
while read -r m p; do MN[$p]=$m; done < <(cd "$T" && lista . | tr '\n' '\0' | xargs -0 md5sum)
while read -r m p; do MV[$p]=$m; done < <(cd "$VECHI" && lista . | tr '\n' '\0' | xargs -0 md5sum)
IGN=$(cd "$VECHI" && find . \( -path '*/__pycache__*' -o -name '*.pyc' \) -type f | sed 's#^\./##')
[ -n "$IGN" ] && echo "  ignorate in WSL (resturi de proba, necopiate): $IGN"
fel() {
  case "$1" in
    recipes-local/enigma2-hdsatelit/enigma2-hdsatelit.bb|recipes-local/hds-ocr/hds-ocr.bb|\
    recipes-local/hds-ocr/files/hds-ocr.cpp|recipes-local/hds-ocr/files/hds_ocr_protocol.h|\
    recipes-local/packagegroups/hdsatelit-base.bb|conf/distro/hdsatelit.conf|recipes-local/images/hdsatelit-image.bb)
      echo POATE-DIFERI ;;
    recipes-local/hdsatelit-fonturi-tiresias/*) echo NOU-IN-014 ;;
    recipes-local/fake-hwclock/*) echo NOU-IN-014 ;;   # fara K25fake-hwclock la oprire
    recipes-local/hdsatelit-watchdog/*) echo DE-VERIFICAT ;;
    *) echo TREBUIE-EGAL ;;
  esac
}
TAB=$T/TABEL-MD5-014.txt
declare -A NR
{
  printf '%-78s %-8s %-8s %-11s %s\n' "fisier" "014" "WSL" "stare" "verdict"
  while IFS= read -r p; do
    a=${MN[$p]:-}; b=${MV[$p]:-}; k=$(fel "$p")
    if [ -n "$a" ] && [ -n "$b" ]; then [ "$a" = "$b" ] && s=egal || s=diferit
    elif [ -n "$a" ]; then s=numai-014; else s=numai-WSL; fi
    case "$k:$s" in
      *:egal|POATE-DIFERI:diferit|NOU-IN-014:numai-014) v=bun ;;
      DE-VERIFICAT:*) v="DE VERIFICAT (lotul 2b)" ;;
      *) v=NEASTEPTAT ;;
    esac
    NR[$v]=$(( ${NR[$v]:-0} + 1 ))
    printf '%-78s %-8s %-8s %-11s %s\n' "$p" "${a:0:8}" "${b:0:8}" "$s" "$v"
  done < <( (printf '%s\n' "${!MN[@]}"; printf '%s\n' "${!MV[@]}") | sort -u )
} > "$TAB"
grep -v ' bun$' "$TAB" | sed 's/^/  /'
echo "  (randurile „bun” sunt numai in $TAB)"
for v in "${!NR[@]}"; do echo "  $v: ${NR[$v]}"; done
grep -q ' NEASTEPTAT$' "$TAB" && problema "fisiere cu diferente neasteptate fata de meta-local-ul din WSL (vezi tabelul)"

echo "=== 7. verificari tintite"
ck() { local p=$1 m=$2 n=$3; local a=${MN[$p]:-lipsa}; if [ "${a:0:8}" = "$m" ]; then echo "  bun: $n ($m)"; else problema "$n: md5 ${a:0:8}, astept $m"; fi; }
ck recipes-local/hdsatelit-bootlogo/hdsatelit-bootlogo.bb 2eff5309 "bootlogo 0.4.0, reteta"
grep -q '^PV = "0.4.0"' "$T/recipes-local/hdsatelit-bootlogo/hdsatelit-bootlogo.bb" && echo "  bun: bootlogo PV 0.4.0" || problema "bootlogo nu e 0.4.0"
nm=$(find "$T/recipes-local/hdsatelit-bootlogo/files/mici" -name '*.jpg' 2>/dev/null | wc -l)
nv=$(find "$T/recipes-local/hdsatelit-bootlogo/files" -maxdepth 1 -name '*.mvi' | wc -l)
[ "$nm" = 50 ] && [ "$nv" = 51 ] && echo "  bun: bootlogo, 50 mici/*.jpg si 51 .mvi" || problema "bootlogo: $nm mici/*.jpg (astept 50), $nv .mvi (astept 51)"
ck recipes-local/tesseract/tesseract_%.bbappend 7bbf8ca0 "tesseract bbappend"
ck recipes-local/leptonica/leptonica_%.bbappend aab983dd "leptonica bbappend"
ck recipes-local/hdsatelit-fonturi-tiresias/files/COPYING d32239bc "tiresias COPYING (LF, = LIC_FILES_CHKSUM)"
grep -q 'd32239bc' "$T/recipes-local/hdsatelit-fonturi-tiresias/hdsatelit-fonturi-tiresias.bb" \
  && echo "  bun: LIC_FILES_CHKSUM din reteta tiresias cere d32239bc..." || problema "reteta tiresias nu cere md5 d32239bc pentru COPYING"
nt=$(find "$T/recipes-local/hdsatelit-fonturi-tiresias/files" -name '*.ttf' | wc -l)
[ "$nt" = 4 ] && echo "  bun: tiresias, 4 fonturi" || problema "tiresias: $nt fonturi (astept 4)"
grep -q 'leptonica' "$T/recipes-local/hds-ocr/hds-ocr.bb" && echo "  bun: hds-ocr.bb cere leptonica" || problema "hds-ocr.bb nu cere leptonica"
rdep() { awk '/^RDEPENDS:\$\{PN\} = "/{f=1; next} f && /^"/{f=0} f' "$1" | tr -d '\\' | tr -s ' \t' '\n' | sed '/^$/d' | sort -u; }
echo "  hdsatelit-base.bb, pachete fata de WSL:"
ADD=$(comm -23 <(rdep "$T/recipes-local/packagegroups/hdsatelit-base.bb") <(rdep "$VECHI/recipes-local/packagegroups/hdsatelit-base.bb"))
DEL=$(comm -13 <(rdep "$T/recipes-local/packagegroups/hdsatelit-base.bb") <(rdep "$VECHI/recipes-local/packagegroups/hdsatelit-base.bb"))
echo "    adaugate: $(echo $ADD)"; echo "    scoase:   $(echo $DEL)"
for p in hdsatelit-fonturi-tiresias hds-ocr hds-ocr-modele; do echo "$ADD" | grep -qx "$p" || problema "hdsatelit-base.bb nu adauga $p"; done
ALTE=$(echo "$ADD" | grep -vxE 'hdsatelit-fonturi-tiresias|hds-ocr|hds-ocr-modele' || true)
[ -n "$ALTE" ] && echo "    DE VERIFICAT, adaugate in plus (lotul 2?): $(echo $ALTE)"
[ -n "$DEL" ] && problema "hdsatelit-base.bb scoate pachete fata de 0.1.3: $(echo $DEL)"
echo "  diferentele din retetele mici care au voie sa difere (diff -u fata de WSL):"
for p in recipes-local/enigma2-hdsatelit/enigma2-hdsatelit.bb recipes-local/hds-ocr/hds-ocr.bb conf/distro/hdsatelit.conf recipes-local/images/hdsatelit-image.bb; do
  diff -u "$VECHI/$p" "$T/$p" | sed -n '3,$p' | grep -E '^[-+]' | sed "s#^#    $p: #"
done
for p in recipes-local/hds-ocr/files/hds-ocr.cpp recipes-local/hds-ocr/files/hds_ocr_protocol.h; do
  echo "    $p: $(diff "$VECHI/$p" "$T/$p" | grep -c '^[<>]') randuri schimbate fata de WSL"
done
cr=$(grep -rlI $'\r' "$T" | sed "s#^$T/##" || true)
[ -n "$cr" ] && problema "fisiere text cu CR: $cr"
os=$(find "$T" -iname '*oscam*' | wc -l); [ "$os" = 0 ] && echo "  bun: 0 fisiere oscam" || problema "$os fisiere oscam in strat"
grep -rqE 'hdswebcontrol\.token *=' "$T" && problema "un jeton hdswebcontrol in strat"

echo "=== 8. rezultat"
if [ ${#PROBLEME[@]} -eq 0 ]; then echo "  nicio nepotrivire"; else echo "  ${#PROBLEME[@]} nepotriviri:"; printf '    - %s\n' "${PROBLEME[@]}"; fi
if [ "$USCAT" = 1 ]; then
  echo "  MOD USCAT: nimic scris in ~/oe. Stratul probei: $T; tabelul: $TAB"
  [ ${#PROBLEME[@]} -eq 0 ] && exit 0 || exit 3
fi
if [ ${#PROBLEME[@]} -ne 0 ] && [ "$FORTEAZA" != 1 ]; then
  echo "  OPRIT: stratul ramane in $T (nu e folosit de niciun build); dupa lamurire: rm -rf $T si din nou"; exit 3
fi
{
  echo "meta-local-014 pentru build-ul 0.1.4 (builds/hds014/u57), facut de pregateste-meta-local-014.sh"
  echo "data: $(date '+%Y-%m-%d %H:%M:%S %z')"
  echo "hdsatelit-unelte: $SU ($PM)"
  echo "hdsatelit-image (SRCREV, ramura $RAMURA): $SI"
  echo "nepotriviri acceptate cu --forteaza: ${#PROBLEME[@]}"
  printf '  - %s\n' "${PROBLEME[@]}"
} > "$T/SURSA-014.txt"
mv "$T" "$FINAL"
echo "  gata: $FINAL (SURSA-014.txt si TABEL-MD5-014.txt in el)"
