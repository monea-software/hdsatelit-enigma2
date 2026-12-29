#!/bin/bash
# Stratul meta-local-015 pentru build-ul 0.1.5 (dosarul builds/hds015), dupa modelul lui pregateste-meta-local-014.sh.
# Nu atinge ~/oe/build-enviroment/meta-local si meta-local-014 (straturile build-urilor 0.1.3 si 0.1.4) si nu porneste bitbake.
#   1. verifica comiterile: <sha-unelte> in hdsatelit-unelte si <sha-imagine> pe ramura claude/happy-ramanujan-83flww
#      din hdsatelit-image (bitbake cere ca SRCREV sa fie pe ramura data in SRC_URI);
#   2. verifica versiunea 0.1.5 la acele comiteri: AC_INIT (configure.ac), PV din enigma2-hdsatelit.bb si din
#      hdsatelit-image.bb, DISTRO_VERSION din conf/distro/hdsatelit.conf;
#   3. scoate receptor/imagine-hdsatelit/oe-build/meta-local de la <sha-unelte> cu git archive (autocrlf oprit);
#   4. in enigma2-hdsatelit.bb pune branch=claude/happy-ramanujan-83flww si SRCREV=<sha-imagine> (NU AUTOREV);
#      schimbarea ramane numai aici, in WSL, nu se comite;
#   5. adauga fisierele urmarite de depozitul openATV (conf/layer.conf si cele doua fisiere-semn), luate din git-ul lui;
#   6. tabelul md5 fata de meta-local-014 (stratul 0.1.4): un fisier are voie sa difere numai daca s-a schimbat in git
#      intre comiterea uneltelor din meta-local-014/SURSA-014.txt si <sha-unelte>; orice alta diferenta e NEASTEPTAT;
#   7. verificari tintite: --with-boxtype=${MACHINE}, paza do_configure (HAVE_HISILICON), PACKAGE_ARCH pe masina, pachetul
#      separat al pluginului de descarcare a subtitrarilor, modulele glibc-gconv, bootlogo, tiresias, hds-ocr, CR, oscam.
# Scrie intai in meta-local-015.partial si il muta in meta-local-015 numai daca nu e nicio nepotrivire.
# Folosire (in WSL):
#   bash pregateste-meta-local-015.sh --unelte <sha> --imagine <sha> --uscat   (numai arata; scrie doar in
#        $HDS_RADACINA/tools/tmp/meta-local-015-uscat, nimic in ~/oe)
#   bash pregateste-meta-local-015.sh --unelte <sha> --imagine <sha>           (scrie ~/oe/build-enviroment/meta-local-015)
#   --forteaza: muta stratul si cand sunt nepotriviri (numai dupa ce le-a citit un om).
set -u
RU=$HDS_RADACINA/hdsatelit-unelte
RI=$HDS_RADACINA/hdsatelit-image
RAMURA=claude/happy-ramanujan-83flww
PM=receptor/imagine-hdsatelit/oe-build/meta-local
REF=$HOME/oe/build-enviroment/meta-local-014
FINAL=$HOME/oe/build-enviroment/meta-local-015
OA_GIT=$HOME/oe/build-enviroment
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
[ -f "$REF/SURSA-014.txt" ] || { echo "OPRIT: lipseste $REF/SURSA-014.txt (stratul 0.1.4, reperul tabelului)"; exit 1; }
SU14=$(sed -n 's/^hdsatelit-unelte: \([0-9a-f]\{40\}\) .*/\1/p' "$REF/SURSA-014.txt")
"${GU[@]}" rev-parse --verify --quiet "$SU14^{commit}" >/dev/null || { echo "OPRIT: comiterea 0.1.4 a uneltelor ($SU14) nu exista"; exit 1; }
echo "  reperul: meta-local-014, din unelte $SU14"

echo "=== 2. versiunea 0.1.5 la comiterile date"
AC=$("${GI[@]}" show "$SI:configure.ac" | grep -m1 '^AC_INIT')
echo "  hdsatelit-image configure.ac: $AC"
echo "$AC" | grep -q '\[0\.1\.5\]' || problema "AC_INIT nu e 0.1.5 (/etc/image-version ar iesi fara 0015)"
PVE=$("${GU[@]}" show "$SU:$PM/recipes-local/enigma2-hdsatelit/enigma2-hdsatelit.bb" | grep -m1 '^PV ')
PVI=$("${GU[@]}" show "$SU:$PM/recipes-local/images/hdsatelit-image.bb" | grep -m1 '^PV ')
DV=$("${GU[@]}" show "$SU:$PM/conf/distro/hdsatelit.conf" | grep -m1 '^DISTRO_VERSION ')
echo "  enigma2-hdsatelit.bb: $PVE"; echo "  hdsatelit-image.bb:   $PVI"; echo "  hdsatelit.conf:       $DV"
[ "$PVE" = 'PV = "0.1.5+git${SRCPV}"' ] || problema "PV din enigma2-hdsatelit.bb nu e 0.1.5+git\${SRCPV}"
[ "$PVI" = 'PV = "0.1.5"' ] || problema "PV din hdsatelit-image.bb nu e 0.1.5"
[ "$DV" = 'DISTRO_VERSION = "0.1.5"' ] || problema "DISTRO_VERSION nu e 0.1.5 (zip-ul si imageversion ar spune alta versiune)"

echo "=== 3. stratul din git"
if [ "$USCAT" = 1 ]; then
  T=$HDS_RADACINA/tools/tmp/meta-local-015-uscat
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
    $0 == l1 { print "# meta-local-015 (constructia 0.1.5): ramura si comiterea FIXATE, numai in WSL, nu se comite;"
               print "# stratul vine din hdsatelit-unelte " su
               print "SRC_URI = \"git:///hds/hdsatelit-image;protocol=file;branch=" r "\""; next }
    $0 == l2 { print "SRCREV = \"" s "\""; next }
    { print }' "$RB" > "$RB.nou" && mv "$RB.nou" "$RB"
fi
grep -nE '^(SRC_URI|SRCREV|PV) ' "$RB" | sed 's/^/  /'
grep -q 'AUTOREV' "$RB" && problema "AUTOREV a ramas in reteta"
grep -q 'branch=main' "$RB" && problema "branch=main a ramas in reteta"
[ "$(grep -cxF "SRCREV = \"$SI\"" "$RB")" = 1 ] || problema "SRCREV = $SI nu apare exact o data in reteta"

echo "=== 5. fisierele urmarite de depozitul openATV (din git-ul lui, ca in 0.1.4)"
mapfile -t OA < <(git -C "$OA_GIT" ls-files meta-local | sed 's#^meta-local/##')
[ ${#OA[@]} -gt 0 ] || problema "depozitul openATV nu urmareste niciun fisier din meta-local"
for f in "${OA[@]}"; do
  if [ -e "$T/$f" ]; then echo "  exista deja in strat: $f"; continue; fi
  mkdir -p "$T/$(dirname "$f")"
  git -C "$OA_GIT" show "HEAD:meta-local/$f" > "$T/$f" || problema "nu pot lua $f din git-ul openATV"
  if cmp -s "$T/$f" "$REF/$f"; then echo "  din git-ul openATV: $f (= meta-local-014)"
  else problema "$f din git-ul openATV difera de copia din meta-local-014"; fi
done

echo "=== 6. tabelul md5 fata de $REF"
lista() { ( cd "$1" && find . -path '*/__pycache__' -prune -o -type f ! -name '*.pyc' -print | sed 's#^\./##' | sort ); }
declare -A MN MV GITSCH
while read -r m p; do MN[$p]=$m; done < <(cd "$T" && lista . | tr '\n' '\0' | xargs -0 md5sum)
while read -r m p; do MV[$p]=$m; done < <(cd "$REF" && lista . | tr '\n' '\0' | xargs -0 md5sum)
while IFS= read -r p; do GITSCH[${p#"$PM"/}]=1; done < <("${GU[@]}" diff --name-only "$SU14" "$SU" -- "$PM")
echo "  schimbate in git intre $SU14 si $SU: ${#GITSCH[@]}"
for p in "${!GITSCH[@]}"; do echo "    $p"; done
TAB=$T/TABEL-MD5-015.txt
declare -A NR
{
  printf '%-78s %-8s %-8s %-11s %s\n' "fisier" "015" "014" "stare" "verdict"
  while IFS= read -r p; do
    a=${MN[$p]:-}; b=${MV[$p]:-}
    if [ -n "$a" ] && [ -n "$b" ]; then [ "$a" = "$b" ] && s=egal || s=diferit
    elif [ -n "$a" ]; then s=numai-015; else s=numai-014; fi
    case "$s:$p" in
      egal:*) v=bun ;;
      numai-014:SURSA-014.txt|numai-014:TABEL-MD5-014.txt) v=bun ;;
      *) if [ -n "${GITSCH[$p]:-}" ]; then v=bun; else v=NEASTEPTAT; fi ;;
    esac
    NR[$v]=$(( ${NR[$v]:-0} + 1 ))
    printf '%-78s %-8s %-8s %-11s %s\n' "$p" "${a:0:8}" "${b:0:8}" "$s" "$v"
  done < <( (printf '%s\n' "${!MN[@]}"; printf '%s\n' "${!MV[@]}") | sort -u )
} > "$TAB"
grep -v ' egal  *bun$' "$TAB" | sed 's/^/  /'
echo "  (randurile cu stare egal sunt numai in $TAB)"
for v in "${!NR[@]}"; do echo "  $v: ${NR[$v]}"; done
grep -q ' NEASTEPTAT$' "$TAB" && problema "fisiere cu diferente neasteptate fata de meta-local-014 (vezi tabelul)"

echo "=== 7. verificari tintite"
ck() { local p=$1 m=$2 n=$3; local a=${MN[$p]:-lipsa}; if [ "${a:0:8}" = "$m" ]; then echo "  bun: $n ($m)"; else problema "$n: md5 ${a:0:8}, astept $m"; fi; }
are() { if grep -qE -- "$2" "$1"; then echo "  bun: $3"; else problema "$3: lipseste din $(basename "$1")"; fi; }
are "$RB" '^[[:space:]]*--with-boxtype=\$\{MACHINE\} \\$' "reteta enigma2: --with-boxtype=\${MACHINE} in EXTRA_OECONF"
are "$RB" '^do_configure:append\(\) \{' "reteta enigma2: paza do_configure:append"
are "$RB" 'HAVE_HISILICON 1.*enigma2_config\.h' "reteta enigma2: paza cere HAVE_HISILICON in enigma2_config.h"
are "$RB" 'bbfatal ' "reteta enigma2: paza opreste constructia (bbfatal)"
are "$RB" '^PACKAGE_ARCH = "\$\{MACHINE_ARCH\}"$' "reteta enigma2: PACKAGE_ARCH pe masina"
are "$RB" '^PACKAGES =\+ "enigma2-plugin-extensions-hdssubtitledownloader"$' "reteta enigma2: pachetul separat al pluginului de descarcare"
are "$RB" '^FILES:enigma2-plugin-extensions-hdssubtitledownloader = ".*/Plugins/Extensions/HdsSubtitleDownloader"$' "reteta enigma2: FILES al pluginului separat"
are "$RB" '"hiaccel", "--with-libhiaccel"' "reteta enigma2: --with-libhiaccel dupa hiaccel"
HB=$T/recipes-local/packagegroups/hdsatelit-base.bb
rdep() { awk '/^RDEPENDS:\$\{PN\} = "/{f=1; next} f && /^"/{f=0} f' "$1" | tr -d '\\' | tr -s ' \t' '\n' | sed '/^$/d' | sort -u; }
ADD=$(comm -23 <(rdep "$HB") <(rdep "$REF/recipes-local/packagegroups/hdsatelit-base.bb"))
DEL=$(comm -13 <(rdep "$HB") <(rdep "$REF/recipes-local/packagegroups/hdsatelit-base.bb"))
echo "  hdsatelit-base.bb fata de 0.1.4: adaugate: $(echo $ADD); scoase: $(echo $DEL)"
for p in glibc-gconv-cp1250 glibc-gconv-iso8859-2 glibc-gconv-iso8859-15 glibc-gconv-iso8859-16 glibc-gconv-utf-16; do
  echo "$ADD" | grep -qx "$p" || problema "hdsatelit-base.bb nu adauga $p"
done
ALTE=$(echo "$ADD" | grep -vxE 'glibc-gconv-(cp1250|iso8859-2|iso8859-15|iso8859-16|utf-16)' || true)
[ -n "$ALTE" ] && problema "hdsatelit-base.bb adauga in plus: $(echo $ALTE)"
[ -n "$DEL" ] && problema "hdsatelit-base.bb scoate pachete fata de 0.1.4: $(echo $DEL)"
rdep "$HB" | grep -qi 'subtitledownloader' && problema "hdsatelit-base.bb cere pluginul de descarcare (trebuie numai in feed)"
grep -rqi 'subtitledownloader' "$T/recipes-local/images" && problema "reteta imaginii pomeneste pluginul de descarcare"
ck recipes-local/hdsatelit-bootlogo/hdsatelit-bootlogo.bb 2eff5309 "bootlogo 0.4.0, reteta"
nm=$(find "$T/recipes-local/hdsatelit-bootlogo/files/mici" -name '*.jpg' 2>/dev/null | wc -l)
nv=$(find "$T/recipes-local/hdsatelit-bootlogo/files" -maxdepth 1 -name '*.mvi' | wc -l)
[ "$nm" = 50 ] && [ "$nv" = 51 ] && echo "  bun: bootlogo, 50 mici/*.jpg si 51 .mvi" || problema "bootlogo: $nm mici/*.jpg (astept 50), $nv .mvi (astept 51)"
ck recipes-local/hdsatelit-fonturi-tiresias/files/COPYING d32239bc "tiresias COPYING (LF, = LIC_FILES_CHKSUM)"
grep -q 'leptonica' "$T/recipes-local/hds-ocr/hds-ocr.bb" && echo "  bun: hds-ocr.bb cere leptonica" || problema "hds-ocr.bb nu cere leptonica"
nav=$(find "$T/recipes-local" -maxdepth 1 \( -name 'wpewebkit*' -o -name 'hds-navigator*' -o -name 'libepoxy*' -o -name 'woff2*' \) | wc -l)
[ "$nav" = 0 ] && echo "  bun: fara retetele navigatorului (nu intra in 0.1.5)" || problema "$nav retete ale navigatorului in strat"
echo "  diferentele fata de 0.1.4 (diff -u, numai randurile schimbate):"
for p in "${!GITSCH[@]}"; do
  [ -f "$REF/$p" ] && [ -f "$T/$p" ] || continue
  diff -u "$REF/$p" "$T/$p" | sed -n '3,$p' | grep -E '^[-+]' | cut -c1-150 | sed "s#^#    $(basename "$p"): #"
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
  echo "meta-local-015 pentru build-ul 0.1.5 (builds/hds015/u57), facut de pregateste-meta-local-015.sh"
  echo "data: $(date '+%Y-%m-%d %H:%M:%S %z')"
  echo "hdsatelit-unelte: $SU ($PM)"
  echo "hdsatelit-image (SRCREV, ramura $RAMURA): $SI"
  echo "reperul tabelului: meta-local-014 (unelte $SU14)"
  echo "nepotriviri acceptate cu --forteaza: ${#PROBLEME[@]}"
  [ ${#PROBLEME[@]} -eq 0 ] || printf '  - %s\n' "${PROBLEME[@]}"
} > "$T/SURSA-015.txt"
mv "$T" "$FINAL"
echo "  gata: $FINAL (SURSA-015.txt si TABEL-MD5-015.txt in el)"
