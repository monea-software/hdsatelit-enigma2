#!/bin/bash
# Stratul meta-local-050 pentru build-ul 0.5.0 (dosarul builds/hds050), dupa modelul lui pregateste-meta-local-040.sh.
# Nu atinge ~/oe/build-enviroment/meta-local, meta-local-014 ... meta-local-030, meta-local-040, proba meta-local-040p si
# straturile loturilor si nu porneste bitbake.
#   1. verifica comiterile: <sha-unelte> in hdsatelit-unelte si <sha-imagine> pe ramura claude/happy-ramanujan-83flww
#      din hdsatelit-image (bitbake cere ca SRCREV sa fie pe ramura data in SRC_URI); <sha-imagine> trebuie sa contina
#      comiterea pachetului enigma2-hdsatelit de pe .122 (0.4.11, 0724f386; fara regresie; HDS_COMITERE_122 o schimba);
#   2. verifica versiunea 0.5.0: AC_INIT (configure.ac) la <sha-imagine>; dupa scoaterea stratului (3), PV din
#      enigma2-hdsatelit.bb si din hdsatelit-image.bb si DISTRO_VERSION din conf/distro/hdsatelit.conf;
#   3. scoate receptor/imagine-hdsatelit/oe-build/meta-local de la <sha-unelte> cu git archive (autocrlf oprit);
#   4. in enigma2-hdsatelit.bb pune branch=claude/happy-ramanujan-83flww si SRCREV=<sha-imagine> (NU AUTOREV);
#      schimbarea ramane numai aici, in WSL, nu se comite;
#   5. adauga fisierele urmarite de depozitul openATV (conf/layer.conf si cele doua fisiere-semn), luate din git-ul lui;
#   6. tabelul md5 fata de meta-local-040 (stratul 0.4.0): un fisier are voie sa difere numai daca s-a schimbat in git
#      intre comiterea uneltelor din meta-local-040/SURSA-040.txt si <sha-unelte>; orice alta diferenta e NEASTEPTAT;
#   7. verificarile tintite ale lui 0.4.0 (raman toate) plus cele noi ale lui 0.5.0 (lotul imagine-050): hdsatelit-base
#      fata de 0.4.0 adauga numai hdsatelit-jurnal, gstreamer1.0-plugins-bad-dash (lotul dash-050: dashdemux pentru
#      canalele DVB-I .mpd; fara bbappend, "dash" e in PACKAGECONFIG-ul implicit) si gstreamer1.0-plugins-bad-hls
#      (lotul hls-050: hlsdemux pentru .m3u8, la fel fara bbappend); reteta hdsatelit-jurnal
#      (hds-jurnal S38/S39, randul install din modprobe.d pentru rtl8188fu, hds-wifi-jurnal); busybox_%.bbappend cu PR
#      .hds2 si rotirea jurnalului 1024 x 4;
#      schimbarile stratului lasate pentru imaginea urmatoare la 0.4.x (avahi .hds2, procps .hds1, paznicul r6,
#      hds-fara-nume mostenita de aio-grab si tuxbox-common, volatile-media, wpa_supplicant.conf-sane, scriptul udhcpc);
#      lotul strat-050: paznicul repune ruta lui hds-netguard (nivelul 4), showiframe pornit fara variabilele de proxy
#      (tools/enigma2.sh.in la comiterea imaginii sau in petic), IPv6 oprit din fabrica (hdsatelit-ipv6, semnul
#      /etc/hds-ipv6-pornit, poarta lui odhcp6c), libdvbcsa (sursa fixata, randul din componente.json), nimic care sa
#      puna /usr/bin/hds-decodare, avahi si montarea NTFS neschimbate.
# Scrie intai in meta-local-050.partial si il muta in meta-local-050 numai daca nu e nicio nepotrivire.
# PROBA (numai pentru a incerca lantul inainte de comiteri; imaginea iesita NU se urca pe stick):
#   --arbore        stratul se ia din arborele de lucru al uneltelor (fisierele urmarite si cele noi neignorate), nu
#                   din git; <sha-unelte> ramane reperul (skinul si tabelul); SURSA-050.txt are randul PROBA;
#   --petic <fis>   peticul se pune in SRC_URI-ul lui enigma2-hdsatelit (numai in copia din WSL), de pilda versiunea
#                   0.5.0 (configure.ac + jurnalul de versiuni) inainte ca ea sa fie comisa; SURSA-050.txt are randul petic.
# Folosire (in WSL):
#   bash pregateste-meta-local-050.sh --unelte <sha> --imagine <sha> --uscat   (numai arata; scrie doar in
#        $HDS_RADACINA/tools/tmp/meta-local-050-uscat, nimic in ~/oe)
#   bash pregateste-meta-local-050.sh --unelte <sha> --imagine <sha>           (scrie ~/oe/build-enviroment/meta-local-050)
#   --forteaza: muta stratul si cand sunt nepotriviri (numai dupa ce le-a citit un om).
set -u
RU=$HDS_RADACINA/hdsatelit-unelte
RI=$HDS_RADACINA/hdsatelit-image
RAMURA=claude/happy-ramanujan-83flww
PM=receptor/imagine-hdsatelit/oe-build/meta-local
REF=$HOME/oe/build-enviroment/meta-local-040
FINAL=$HOME/oe/build-enviroment/meta-local-050
OA_GIT=$HOME/oe/build-enviroment
GU=(git -c core.autocrlf=false -c safe.directory="$RU" -C "$RU")
GI=(git -c core.autocrlf=false -c safe.directory="$RI" -C "$RI")

SU=; SI=; USCAT=0; FORTEAZA=0; ARBORE=0; PETIC=
while [ $# -gt 0 ]; do
  case "$1" in
    --unelte) SU=${2:-}; shift 2 ;;
    --imagine) SI=${2:-}; shift 2 ;;
    --uscat) USCAT=1; shift ;;
    --forteaza) FORTEAZA=1; shift ;;
    --arbore) ARBORE=1; shift ;;
    --petic) PETIC=${2:-}; shift 2 ;;
    *) echo "argument necunoscut: $1"; exit 2 ;;
  esac
done
[ -n "$SU" ] && [ -n "$SI" ] || { echo "folosire: $0 --unelte <sha> --imagine <sha> [--uscat] [--forteaza] [--arbore] [--petic <fisier>]"; exit 2; }
if [ -n "$PETIC" ]; then
  [ -f "$PETIC" ] || { echo "OPRIT: peticul $PETIC nu exista"; exit 1; }
  case "$(basename "$PETIC")" in *.patch) ;; *) echo "OPRIT: peticul trebuie sa se termine in .patch"; exit 1 ;; esac
fi

PROBLEME=()
problema() { PROBLEME+=("$*"); echo "  NEPOTRIVIRE: $*"; }

echo "=== 1. comiterile"
SU=$("${GU[@]}" rev-parse --verify --quiet "$SU^{commit}") || { echo "OPRIT: $SU nu exista in hdsatelit-unelte"; exit 1; }
SI=$("${GI[@]}" rev-parse --verify --quiet "$SI^{commit}") || { echo "OPRIT: $SI nu exista in hdsatelit-image"; exit 1; }
echo "  unelte:  $SU  $("${GU[@]}" show -s --format='%ci %s' "$SU" | cut -c1-110)"
echo "  imagine: $SI  $("${GI[@]}" show -s --format='%ci %s' "$SI" | cut -c1-110)"
[ "$ARBORE" = 1 ] && echo "  PROBA: stratul din ARBORELE DE LUCRU al uneltelor (necomis), nu din $SU"
[ -n "$PETIC" ] && echo "  PROBA: peticul $PETIC in SRC_URI-ul lui enigma2-hdsatelit"
if "${GI[@]}" merge-base --is-ancestor "$SI" "refs/heads/$RAMURA"; then
  echo "  imagine: pe ramura locala $RAMURA (varful ramurii: $("${GI[@]}" rev-parse --short "refs/heads/$RAMURA"))"
else
  echo "OPRIT: $SI nu e pe ramura locala $RAMURA din hdsatelit-image; bitbake ar cadea la fetch"; exit 1
fi
[ -f "$REF/SURSA-040.txt" ] || { echo "OPRIT: lipseste $REF/SURSA-040.txt (stratul 0.4.0, reperul tabelului)"; exit 1; }
SU40=$(sed -n 's/^hdsatelit-unelte: \([0-9a-f]\{40\}\) .*/\1/p' "$REF/SURSA-040.txt")
"${GU[@]}" rev-parse --verify --quiet "$SU40^{commit}" >/dev/null || { echo "OPRIT: comiterea 0.4.0 a uneltelor ($SU40) nu exista"; exit 1; }
echo "  reperul: meta-local-040, din unelte $SU40"
# fara regresie: imaginea 0.5.0 contine comiterea pachetului enigma2-hdsatelit de pe .122 (0.4.11 din fisier si din
# feedul de proba: 0724f386); o comitere mai noua pusa intre timp pe .122 se da in HDS_COMITERE_122
C122=${HDS_COMITERE_122:-0724f386ec5b241a014828187dd04f5ca0caa539}
if "${GI[@]}" merge-base --is-ancestor "$C122" "$SI" 2>/dev/null; then
  echo "  imagine: contine ${C122:0:10} (pachetul de pe .122)"
else
  problema "comiterea $SI nu contine ${C122:0:10} (pachetul enigma2-hdsatelit de pe .122): imaginea ar fi mai veche decat receptorul"
fi

echo "=== 2. versiunea 0.5.0 la comiterea imaginii"
AC=$("${GI[@]}" show "$SI:configure.ac" | grep -m1 '^AC_INIT')
echo "  hdsatelit-image configure.ac: $AC"
if echo "$AC" | grep -q '\[0\.5\.0\]'; then
  echo "  bun: AC_INIT 0.5.0"
elif [ -n "$PETIC" ] && grep -q '^+AC_INIT(\[enigma2\],\[0\.5\.0\],' "$PETIC"; then
  echo "  PROBA: AC_INIT 0.5.0 vine din petic ($(basename "$PETIC")), nu din comitere"
else
  problema "AC_INIT nu e 0.5.0 (/etc/image-version ar iesi fara 0050)"
fi

echo "=== 3. stratul"
if [ "$USCAT" = 1 ]; then
  T=$HDS_RADACINA/tools/tmp/meta-local-050-uscat
  echo "  MOD USCAT: scriu numai in $T; nimic in ~/oe"
else
  [ -e "$FINAL" ] && { echo "OPRIT: $FINAL exista deja; nu scriu peste el"; exit 1; }
  T=$FINAL.partial
fi
rm -rf "$T"; mkdir -p "$T"
N=$("${GU[@]}" ls-tree -r --name-only "$SU" -- "$PM" | wc -l)
"${GU[@]}" archive --format=tar "$SU" -- "$PM" | tar -x -C "$T" --strip-components=4
echo "  din git, la $SU"
if [ "$ARBORE" = 1 ]; then
  # peste comiterea data: fisierele schimbate, noi (neignorate) si sterse din arborele de lucru, cu sfarsiturile de rand
  # puse cum le-ar comite git-ul de Windows (core.autocrlf=true: CRLF -> LF in fisierele text)
  GW=(git -c core.autocrlf=true -c safe.directory="$RU" -C "$RU")
  ns=0; nn=0; nd=0
  while IFS= read -r -d '' f; do
    case "$f" in *.pyc|*/__pycache__/*) continue ;; esac
    r=${f#"$PM"/}
    if [ -f "$RU/$f" ]; then
      mkdir -p "$T/$(dirname "$r")"
      cp -p "$RU/$f" "$T/$r"
      grep -Iq . "$T/$r" && sed -i 's/\r$//' "$T/$r"
      if "${GU[@]}" cat-file -e "$SU:$f" 2>/dev/null; then ns=$((ns + 1)); else nn=$((nn + 1)); N=$((N + 1)); fi
      echo "    arbore: $r"
    else
      rm -f "$T/$r"; nd=$((nd + 1)); N=$((N - 1))
      echo "    arbore, sters: $r"
    fi
  done < <("${GW[@]}" ls-files -z -m -o -d --exclude-standard -- "$PM" | sort -zu)
  echo "  PROBA: din arborele de lucru $ns schimbate, $nn noi, $nd sterse (peste $SU)"
fi
F=$(find "$T" -type f | wc -l)
echo "  $N fisiere in sursa, $F scoase in $T"
[ "$F" -eq "$N" ] || problema "numarul de fisiere difera ($N in sursa, $F scoase)"
PVE=$(grep -m1 '^PV ' "$T/recipes-local/enigma2-hdsatelit/enigma2-hdsatelit.bb")
PVI=$(grep -m1 '^PV ' "$T/recipes-local/images/hdsatelit-image.bb")
DV=$(grep -m1 '^DISTRO_VERSION ' "$T/conf/distro/hdsatelit.conf")
echo "  enigma2-hdsatelit.bb: $PVE"; echo "  hdsatelit-image.bb:   $PVI"; echo "  hdsatelit.conf:       $DV"
[ "$PVE" = 'PV = "0.5.0+git${SRCPV}"' ] || problema "PV din enigma2-hdsatelit.bb nu e 0.5.0+git\${SRCPV}"
[ "$PVI" = 'PV = "0.5.0"' ] || problema "PV din hdsatelit-image.bb nu e 0.5.0"
[ "$DV" = 'DISTRO_VERSION = "0.5.0"' ] || problema "DISTRO_VERSION nu e 0.5.0 (zip-ul si imageversion ar spune alta versiune)"

echo "=== 4. reteta enigma2-hdsatelit.bb: ramura si comiterea fixate"
RB=$T/recipes-local/enigma2-hdsatelit/enigma2-hdsatelit.bb
L1='SRC_URI = "git:///hds/hdsatelit-image;protocol=file;branch=main"'
L2='SRCREV = "${AUTOREV}"'
c1=$(grep -cxF "$L1" "$RB"); c2=$(grep -cxF "$L2" "$RB")
if [ "$c1" != 1 ] || [ "$c2" != 1 ]; then
  problema "in reteta, SRC_URI cu branch=main apare de $c1 ori si SRCREV=AUTOREV de $c2 ori (astept 1 si 1)"
else
  awk -v l1="$L1" -v l2="$L2" -v r="$RAMURA" -v s="$SI" -v su="$SU" '
    $0 == l1 { print "# meta-local-050 (constructia 0.5.0): ramura si comiterea FIXATE, numai in WSL, nu se comite;"
               print "# stratul vine din hdsatelit-unelte " su
               print "SRC_URI = \"git:///hds/hdsatelit-image;protocol=file;branch=" r "\""; next }
    $0 == l2 { print "SRCREV = \"" s "\""; next }
    { print }' "$RB" > "$RB.nou" && mv "$RB.nou" "$RB"
fi
if [ -n "$PETIC" ]; then
  PN_=$(basename "$PETIC")
  mkdir -p "$T/recipes-local/enigma2-hdsatelit/files"
  cp "$PETIC" "$T/recipes-local/enigma2-hdsatelit/files/$PN_"
  {
    echo ""
    echo "# PROBA (pregateste-meta-local-050.sh --petic, numai in copia din WSL, nu se comite): peticul de mai jos se pune"
    echo "# peste comiterea fixata in SRCREV"
    echo 'FILESEXTRAPATHS:prepend := "${THISDIR}/files:"'
    echo "SRC_URI += \"file://$PN_\""
  } >> "$RB"
  echo "  PROBA: peticul $PN_ adaugat in SRC_URI"
fi
grep -nE '^(SRC_URI|SRCREV|PV) ' "$RB" | sed 's/^/  /'
# numai in afara comentariilor: reteta spune intr-un comentariu ca in depozit raman main si ${AUTOREV}
grep -q '^[^#]*AUTOREV' "$RB" && problema "AUTOREV a ramas in reteta"
grep -q '^[^#]*branch=main' "$RB" && problema "branch=main a ramas in reteta"
[ "$(grep -cxF "SRCREV = \"$SI\"" "$RB")" = 1 ] || problema "SRCREV = $SI nu apare exact o data in reteta"

echo "=== 5. fisierele urmarite de depozitul openATV (din git-ul lui, ca in 0.1.4-0.4.0)"
mapfile -t OA < <(git -C "$OA_GIT" ls-files meta-local | sed 's#^meta-local/##')
[ ${#OA[@]} -gt 0 ] || problema "depozitul openATV nu urmareste niciun fisier din meta-local"
for f in "${OA[@]}"; do
  if [ -e "$T/$f" ]; then echo "  exista deja in strat: $f"; continue; fi
  mkdir -p "$T/$(dirname "$f")"
  git -C "$OA_GIT" show "HEAD:meta-local/$f" > "$T/$f" || problema "nu pot lua $f din git-ul openATV"
  if cmp -s "$T/$f" "$REF/$f"; then echo "  din git-ul openATV: $f (= meta-local-040)"
  else problema "$f din git-ul openATV difera de copia din meta-local-040"; fi
done

echo "=== 6. tabelul md5 fata de $REF"
lista() { ( cd "$1" && find . -path '*/__pycache__' -prune -o -type f ! -name '*.pyc' -print | sed 's#^\./##' | sort ); }
declare -A MN=() MV=() GITSCH=()
while read -r m p; do MN[$p]=$m; done < <(cd "$T" && lista . | tr '\n' '\0' | xargs -0 md5sum)
while read -r m p; do MV[$p]=$m; done < <(cd "$REF" && lista . | tr '\n' '\0' | xargs -0 md5sum)
if [ "$ARBORE" = 1 ]; then
  # arborele de lucru fata de comiterea 0.4.0: cele schimbate (urmarite) si cele noi neignorate
  GW=(git -c core.autocrlf=true -c safe.directory="$RU" -C "$RU")
  while IFS= read -r p; do GITSCH[${p#"$PM"/}]=1; done < <("${GW[@]}" diff --name-only "$SU40" -- "$PM"; "${GW[@]}" ls-files -o --exclude-standard -- "$PM")
  echo "  schimbate intre $SU40 si arborele de lucru: ${#GITSCH[@]}"
else
  while IFS= read -r p; do GITSCH[${p#"$PM"/}]=1; done < <("${GU[@]}" diff --name-only "$SU40" "$SU" -- "$PM")
  echo "  schimbate in git intre $SU40 si $SU: ${#GITSCH[@]}"
fi
# peticul de proba sta numai in copia din WSL
[ -n "$PETIC" ] && GITSCH[recipes-local/enigma2-hdsatelit/files/$(basename "$PETIC")]=1
printf '%s\n' "${!GITSCH[@]}" | sort | sed 's/^/    /'
TAB=$T/TABEL-MD5-050.txt
declare -A NR
{
  printf '%-78s %-8s %-8s %-11s %s\n' "fisier" "050" "040" "stare" "verdict"
  while IFS= read -r p; do
    a=${MN[$p]:-}; b=${MV[$p]:-}
    if [ -n "$a" ] && [ -n "$b" ]; then [ "$a" = "$b" ] && s=egal || s=diferit
    elif [ -n "$a" ]; then s=numai-050; else s=numai-040; fi
    case "$s:$p" in
      egal:*) v=bun ;;
      numai-040:SURSA-040.txt|numai-040:TABEL-MD5-040.txt) v=bun ;;
      *) if [ -n "${GITSCH[$p]:-}" ]; then v=bun; else v=NEASTEPTAT; fi ;;
    esac
    NR[$v]=$(( ${NR[$v]:-0} + 1 ))
    printf '%-78s %-8s %-8s %-11s %s\n' "$p" "${a:0:8}" "${b:0:8}" "$s" "$v"
  done < <( (printf '%s\n' "${!MN[@]}"; printf '%s\n' "${!MV[@]}") | sort -u )
} > "$TAB"
for s in egal diferit numai-050 numai-040; do
  echo "  $s: $(awk -v s="$s" 'NR>1 && $(NF-1)==s' "$TAB" | wc -l)"
done
grep ' NEASTEPTAT$' "$TAB" | sed 's/^/  /'
echo "  (tot tabelul: $TAB)"
for v in "${!NR[@]}"; do echo "  $v: ${NR[$v]}"; done
grep -q ' NEASTEPTAT$' "$TAB" && problema "fisiere cu diferente neasteptate fata de meta-local-040 (vezi tabelul)"

echo "=== 7. verificari tintite"
ck() { local p=$1 m=$2 n=$3; local a=${MN[$p]:-lipsa}; if [ "${a:0:8}" = "$m" ]; then echo "  bun: $n ($m)"; else problema "$n: md5 ${a:0:8}, astept $m"; fi; }
are() { if grep -qE -- "$2" "$1"; then echo "  bun: $3"; else problema "$3: lipseste din $(basename "$1")"; fi; }
nuare() { if grep -qE -- "$2" "$1"; then problema "$3: gasit in $(basename "$1")"; else echo "  bun: $3"; fi; }
are "$RB" '^[[:space:]]*--with-boxtype=\$\{MACHINE\} \\$' "reteta enigma2: --with-boxtype=\${MACHINE} in EXTRA_OECONF"
are "$RB" '^do_configure:append\(\) \{' "reteta enigma2: paza do_configure:append"
are "$RB" 'HAVE_HISILICON 1.*enigma2_config\.h' "reteta enigma2: paza cere HAVE_HISILICON in enigma2_config.h"
are "$RB" 'bbfatal ' "reteta enigma2: paza opreste constructia (bbfatal)"
are "$RB" '^PACKAGE_ARCH = "\$\{MACHINE_ARCH\}"$' "reteta enigma2: PACKAGE_ARCH pe masina"
# C9 (0.4.0): pluginul de descarcare nu mai are pachet separat (din 0.3.2 codul lui e in Components/HdsSubtitrariInternet,
# in enigma2-hdsatelit)
nuare "$RB" '^[^#]*hdssubtitledownloader' "reteta enigma2: fara pachetul separat al pluginului de descarcare (C9)"
# A3 (0.4.0): python3-cryptography in RDEPENDS (semnatura actualizarilor; fara ea nicio actualizare semnata nu se instaleaza)
are "$RB" '^[[:space:]]+python3-cryptography([[:space:]]|$)' "reteta enigma2: python3-cryptography in RDEPENDS (A3)"
are "$RB" '"hiaccel", "--with-libhiaccel"' "reteta enigma2: --with-libhiaccel dupa hiaccel"
# de la 0.1.7: t2mi_decap (Hds/DabT2/t2/bin) e compilat in enigma2; fara .debug-ul lui in -dbg cade QA debug-files
are "$RB" '\$\{libdir\}/enigma2/python/Hds/DabT2/t2/bin/\.debug' "reteta enigma2: FILES dbg cu Hds/DabT2/t2/bin/.debug (t2mi_decap)"
SB=$T/recipes-local/hdsatelit-ssh/hdsatelit-ssh.bb
SP=$T/recipes-local/hdsatelit-ssh/files/hds-ssh-parola
are "$SB" '^PR = "r1"$' "hdsatelit-ssh: PR r1 (hds-ssh-parola schimbat la 0.1.7)"
are "$SP" 'openssl rand -hex 16' "hds-ssh-parola: octetii din openssl rand -hex"
nuare "$SP" '^[^#]*\| *od ' "hds-ssh-parola: fara od (BusyBox-ul receptorului nu are od -A/-t)"
HB=$T/recipes-local/packagegroups/hdsatelit-base.bb
rdep() { awk '/^RDEPENDS:\$\{PN\} = "/{f=1; next} f && /^"/{f=0} f' "$1" | tr -d '\\' | tr -s ' \t' '\n' | sed '/^$/d' | sort -u; }
ADD=$(comm -23 <(rdep "$HB") <(rdep "$REF/recipes-local/packagegroups/hdsatelit-base.bb"))
DEL=$(comm -13 <(rdep "$HB") <(rdep "$REF/recipes-local/packagegroups/hdsatelit-base.bb"))
# 0.5.0 (lotul imagine-050): fata de stratul 0.4.0 hdsatelit-base adauga numai hdsatelit-jurnal (jurnalul pastrat dupa o
# oprire necurata, placa Wi-Fi mai tacuta). Orice alta schimbare opreste stratul (trece numai cu --forteaza, dupa ce o
# citeste un om).
# 0.5.0 (lotul dash-050): si gstreamer1.0-plugins-bad-dash (dashdemux clasic: playbin v2 din servicemp3 nu poate folosi
# dashdemux2, care cere parinte "streams-aware"; fara el canalele DVB-I .mpd nu pornesc). Bibliotecile lui
# (libgstadaptivedemux, libgsturidownloader, libgstisoff) vin prin dependintele pachetului, nu se scriu aici.
# 0.5.0 (lotul hls-050): si gstreamer1.0-plugins-bad-hls (hlsdemux clasic, acelasi motiv: hlsdemux2 cere parinte
# "streams-aware"; fara el canalele DVB-I si fluxurile IPTV .m3u8 nu pornesc). Bibliotecile lui sunt aceleasi ca la dash
# (libgstadaptivedemux, libgsturidownloader) plus libcrypto3, deja in imagine; nu se scriu aici.
# 0.5.0 (lotul strat-050): si hdsatelit-ipv6 (IPv6 oprit din fabrica, rcS S40) si libdvbcsa (biblioteca CSA pentru
# programul care descifreaza mai tarziu inregistrarile; programul nu e in imagine).
ADD_ASTEPTAT="hdsatelit-jurnal gstreamer1.0-plugins-bad-dash gstreamer1.0-plugins-bad-hls hdsatelit-ipv6 libdvbcsa"
echo "  hdsatelit-base.bb fata de 0.4.0: adaugate: [$(echo $ADD)] (asteptat: [$ADD_ASTEPTAT]); scoase: [$(echo $DEL)]"
[ "$(printf '%s
' $ADD | LC_ALL=C sort | tr '
' ' ')" = "$(printf '%s
' $ADD_ASTEPTAT | LC_ALL=C sort | tr '
' ' ')" ] || problema "hdsatelit-base.bb adauga fata de 0.4.0 altceva decat [$ADD_ASTEPTAT]: [$(echo $ADD)]"
[ -n "$DEL" ] && problema "hdsatelit-base.bb scoate pachete fata de 0.4.0: $(echo $DEL)"
for p in enigma2-hdsatelit hdsatelit-skin hdsatelit-bootlogo hdsatelit-watchdog hdsatelit-netguard hds-ocr hds-ocr-modele \
         hdsatelit-fonturi-tiresias glibc-gconv-cp1250 glibc-gconv-iso8859-2 glibc-gconv-iso8859-15 glibc-gconv-iso8859-16 \
         glibc-gconv-utf-16 hds-navigator hdsatelit-noduri hdsatelit-jurnal gstreamer1.0-plugins-bad-dash \
         gstreamer1.0-plugins-bad-hls hdsatelit-ipv6 libdvbcsa; do
  rdep "$HB" | grep -qx "$p" || problema "hdsatelit-base.bb nu cere $p"
done
# navigatorul web are voie din 0.2.6 (hds-navigator, cerut mai sus)
# din 0.4.0 gstreamer1.0-libav are voie (peste FFmpeg-ul nostru, LGPL); bibliotecile de decriptare a discurilor nu
rdep "$HB" | grep -qiE 'subtitledownloader|faad|fdk|libdvdcss|libaacs|libbluray' && problema "hdsatelit-base.bb cere un pachet care nu are voie in imagine"
IB=$T/recipes-local/images/hdsatelit-image.bb
are "$IB" '^IMAGE_INSTALL = "hdsatelit-base hdsatelit-ssh hdsatelit-nume-local"$' "imaginea: IMAGE_INSTALL cu hdsatelit-ssh si hdsatelit-nume-local"
are "$IB" '^BAD_RECOMMENDATIONS \+= "busybox-telnetd busybox-inetd"$' "imaginea: fara telnetd si inetd (BAD_RECOMMENDATIONS)"
# paza ssh cu :append: rootfs-postcommands (zap_empty_root_password) vine prin inherit_defer din image.bbclass, deci
# un „+=” in reteta pune paza INAINTEA lui zap si constructia cade la do_rootfs cu „root are parola goala”
are "$IB" '^ROOTFS_POSTPROCESS_COMMAND:append = " hds_paza_ssh_rootfs"$' "imaginea: paza ssh la rootfs, cu :append (dupa zap_empty_root_password)"
nuare "$IB" '^ROOTFS_POSTPROCESS_COMMAND \+= "hds_paza_ssh_rootfs' "imaginea: paza ssh fara += (ar rula inaintea lui zap_empty_root_password)"
are "$IB" 'bbfatal "paza ssh: root are parola goala' "imaginea: paza ssh opreste o parola goala pentru root"
are "$IB" '^ROOTFS_POSTPROCESS_COMMAND \+= "hds_marcaj_model_rootfs "$' "imaginea: marcajul de model in rootfs"
are "$IB" '^IMAGE_CMD:dinobotemmcmultiboot:append = " hds_marcaj_model_zip; "$' "imaginea: marcajul de model in zip"
are "$IB" '^inherit hds-licente$' "imaginea: lista licentelor (hds-licente)"
nuare "$IB" '^[^#]*(allow-empty-password|empty-root-password|debug-tweaks)' "imaginea: fara allow-empty-password, empty-root-password, debug-tweaks"
grep -rqi 'subtitledownloader' "$T/recipes-local/images" && problema "reteta imaginii pomeneste pluginul de descarcare"
DC=$T/conf/distro/hdsatelit.conf
are "$DC" '^INHERIT \+= "hds-surse"$' "hdsatelit.conf: clasa surselor (hds-surse)"
# 0.4.0: gstreamer1.0-libav intra prin hdsatelit-base; ramas in BAD_RECOMMENDATIONS, opkg l-ar tine "deinstall hold"
nuare "$DC" '^BAD_RECOMMENDATIONS.*gstreamer1\.0-libav' "hdsatelit.conf: gstreamer1.0-libav nu mai e in BAD_RECOMMENDATIONS (0.4.0)"
# 0.4.0: feedul public (A2), fara bibliotecile de decriptare a discurilor (A4), FFmpeg-ul nostru (B2) si libdvdread fara
# incarcarea bibliotecii de decriptare (B5), cu retetele lor in strat
are "$DC" '^DISTRO_FEED_URI = "https://stb\.hdsatelit\.com/feed/public/\$\{DISTRO_VERSION\}"$' "hdsatelit.conf: feedul public al imaginii (A2)"
for r in libdvdcss libaacs libbluray; do
  are "$DC" "^SKIP_RECIPE\\[$r\\] = " "hdsatelit.conf: SKIP_RECIPE[$r] (A4)"
done
for f in recipes-local/hdsatelit-feed/hdsatelit-feed.bb recipes-local/ffmpeg/ffmpeg_8.%.bbappend \
         recipes-local/libdvdread/libdvdread_%.bbappend; do
  [ -f "$T/$f" ] && echo "  bun: exista $f" || problema "lipseste $f (0.4.0)"
done
# kernel.sysrq = 0 in /etc/sysctl.conf (procps-sysctl): nucleul porneste cu SysRq deschis, iar o tastatura USB nu e
# apucata de enigma2 (Alt+PrintScreen+B ar reporni receptorul); bootmisc.sh (S55 in rcS) aplica /etc/sysctl.conf la
# fiecare pornire. Ajunge numai cu o imagine noua: o actualizare prin pachete construieste numai enigma2-hdsatelit si
# skinul (construieste-pachete.sh).
PB=$T/recipes-local/procps/procps_%.bbappend
if [ -f "$PB" ]; then
  echo "  bun: exista recipes-local/procps/procps_%.bbappend"
  are "$PB" '^PR:append = "\.hds1"$' "procps: PR .hds1 (sysctl.conf schimbat la aceeasi versiune)"
  are "$PB" '^[[:space:]]+printf .\\n%s\\n%s\\n. "\$c" .kernel\.sysrq = 0. >> "\$f"$' \
    "procps: kernel.sysrq = 0 adaugat la sfarsitul lui sysctl.conf, dupa un sfarsit de rand"
  are "$PB" 'bbfatal "procps: sysctl\.conf are deja un rand kernel\.sysrq activ' "procps: paza randului kernel.sysrq de dinainte"
  are "$PB" 'cmp -s -n "\$n"' "procps: paza continutului de dinainte al lui sysctl.conf"
  are "$PB" 'tail -n 1 "\$f"' "procps: paza randului kernel.sysrq = 0 ultimul"
  nuare "$PB" '^[^#]*CONFFILES' "procps: CONFFILES neatins (procps-sysctl fara conffiles: o actualizare rescrie fisierul)"
else
  problema "lipseste recipes-local/procps/procps_%.bbappend (kernel.sysrq = 0 in /etc/sysctl.conf)"
fi
for f in classes/hds-licente.bbclass classes/hds-surse.bbclass files/hds-licente/componente.json files/hds-licente/lista_licente.py \
         recipes-local/hdsatelit-nume-local/hdsatelit-nume-local.bb recipes-local/hdsatelit-nume-local/files/hds-nume-local \
         recipes-local/hdsatelit-nume-local/files/60hds-nume-local recipes-local/hdsatelit-nume-local/files/hds-nume-local.if-up \
         recipes-local/hdsatelit-ssh/hdsatelit-ssh.bb recipes-local/hdsatelit-ssh/files/hds-ssh recipes-local/hdsatelit-ssh/files/hds-ssh-parola \
         recipes-local/hdsatelit-ssh/files/hds-ssh-stick recipes-local/dropbear/dropbear_%.bbappend; do
  [ -f "$T/$f" ] && echo "  bun: exista $f" || problema "lipseste $f"
done
ck recipes-local/hdsatelit-bootlogo/hdsatelit-bootlogo.bb c1b0593c "bootlogo 0.5.0, reteta"
are "$T/recipes-local/hdsatelit-bootlogo/hdsatelit-bootlogo.bb" '^PV = "0\.5\.0"$' "bootlogo PV 0.5.0"
nm=$(find "$T/recipes-local/hdsatelit-bootlogo/files/mici" -name '*.jpg' 2>/dev/null | wc -l)
nv=$(find "$T/recipes-local/hdsatelit-bootlogo/files" -maxdepth 1 -name '*.mvi' | wc -l)
ns=$(grep -c 'file://ecran-.*\.mvi' "$T/recipes-local/hdsatelit-bootlogo/hdsatelit-bootlogo.bb")
if [ "$nm" = 34 ] && [ "$nv" = 35 ] && [ "$ns" = 34 ]; then
  echo "  bun: bootlogo, 34 mici/*.jpg, 35 .mvi (backdrop + 34 ecrane), 34 ecrane in SRC_URI"
else
  problema "bootlogo: $nm mici/*.jpg (astept 34), $nv .mvi (astept 35), $ns ecrane in SRC_URI (astept 34)"
fi
ck recipes-local/hdsatelit-fonturi-tiresias/files/COPYING d32239bc "tiresias COPYING (LF, = LIC_FILES_CHKSUM)"
grep -q 'leptonica' "$T/recipes-local/hds-ocr/hds-ocr.bb" && echo "  bun: hds-ocr.bb cere leptonica" || problema "hds-ocr.bb nu cere leptonica"
OM=$T/recipes-local/hds-ocr/hds-ocr-modele.bb
are "$OM" '^HDS_OCR_IMAGINE = "ron fra pol deu ces hun spa ita"$' "hds-ocr-modele: in imagine numai cele 8 limbi"
nav=$(find "$T/recipes-local" -maxdepth 1 \( -iname 'wpewebkit*' -o -iname 'hds-navigator*' -o -iname 'libepoxy*' -o -iname 'woff2*' \) | wc -l)
# navigatorul web e in imagine din 0.2.6 (etapele N1 si H2): cele 4 dosare de retete, ICU filtrat, lansatorul cu
# utilizatorul de sistem hdsnav (fara shell) si patch-ul WPE 0007 (tipul MIME al aplicatiilor HbbTV); 0.2.7: lansatorul
# 0.5.0 (navigator-3: chenarul, scrisul, indicatorul, textele desenate cu freetype; H3: obiectele HbbTV din
# hds-hbbtv.js, pus de reteta in /usr/share/hds-navigator); 0.2.8: lansatorul 0.6.0 (h4-h6: fereastra video, culorile
# pentru stratul grafic, desenul HbbTV la 1280x720 marit la copiere, comanda vizibil)
[ "$nav" = 4 ] && echo "  bun: cele 4 dosare ale navigatorului (wpewebkit, hds-navigator, libepoxy, woff2)" || problema "$nav dosare ale navigatorului in strat (astept 4: wpewebkit, hds-navigator, libepoxy, woff2)"
for f in recipes-local/wpewebkit/wpewebkit_2.54.0.bb recipes-local/wpewebkit/files/0007-WebCore-treat-application-vnd.hbbtv.xhtml-xml-as-XHTML.patch \
         recipes-local/hds-navigator/hds-navigator.bb recipes-local/hds-navigator/files/hds-navigator.c \
         recipes-local/hds-navigator/files/hds-hbbtv.js \
         recipes-local/libepoxy/libepoxy_1.5.10.bbappend recipes-local/woff2/woff2_1.0.2.bb \
         recipes-local/icu/icu_77-1.bbappend recipes-local/icu/files/hds-icu-filtru.json; do
  [ -f "$T/$f" ] && echo "  bun: exista $f" || problema "lipseste $f (navigatorul web, 0.2.6)"
done
NB=$T/recipes-local/hds-navigator/hds-navigator.bb
# 0.4.0 si 0.5.0: PV 0.7.0 (B7: traducerea HbbTV pe https si schema dvb:// a caruselului)
are "$NB" '^PV = "0\.7\.0"$' "hds-navigator: PV 0.7.0 (B7, ca in 0.4.0)"
are "$NB" '^SRC_URI = ".*file://hds-hbbtv\.js' "hds-navigator: hds-hbbtv.js in SRC_URI (H3)"
are "$NB" '^DEPENDS = ".*freetype' "hds-navigator: DEPENDS cu freetype (textele de ajutor ale lansatorului, navigator-3)"
are "$NB" '^USERADD_PARAM:\$\{PN\} = ".*--shell /bin/false.* hdsnav"$' "hds-navigator: utilizatorul de sistem hdsnav, fara shell"
are "$T/recipes-local/wpewebkit/wpewebkit_2.54.0.bb" 'file://0007-WebCore-treat-application-vnd\.hbbtv\.xhtml-xml-as-XHTML\.patch' "wpewebkit: patch-ul 0007 in SRC_URI"
# 0.2.7 (lotul hbbtv-receptor-027): pachetul hdsatelit-noduri, scriptul rcS S42 care asteapta sa se termine
# `mdev -s` (S06hotplug.sh) si pune la loc drepturile nodurilor null, zero, full, random, urandom, tty, ptmx, fb0, mali
for f in recipes-local/hdsatelit-noduri/hdsatelit-noduri.bb recipes-local/hdsatelit-noduri/files/hds-noduri; do
  [ -f "$T/$f" ] && echo "  bun: exista $f" || problema "lipseste $f (drepturile nodurilor, 0.2.7)"
done
NOD=$T/recipes-local/hdsatelit-noduri/hdsatelit-noduri.bb
NS=$T/recipes-local/hdsatelit-noduri/files/hds-noduri
are "$NOD" '^PV = "0\.1\.1"$' "hdsatelit-noduri: PV 0.1.1 (regula udev pentru /dev/mali, marunte-028)"
for f in recipes-local/hdsatelit-noduri/files/90-hds-noduri.rules; do
  [ -f "$T/$f" ] && echo "  bun: exista $f" || problema "lipseste $f (regula udev pentru /dev/mali, 0.2.8)"
done
are "$NOD" '^SRC_URI = "file://hds-noduri file://90-hds-noduri\.rules"$' "hdsatelit-noduri: regula udev in SRC_URI"
are "$NOD" 'install -m 0644 \$\{S\}/90-hds-noduri\.rules \$\{D\}\$\{sysconfdir\}/udev/rules\.d/90-hds-noduri\.rules' "hdsatelit-noduri: regula instalata in /etc/udev/rules.d"
are "$NOD" '^FILES:\$\{PN\} = ".*/udev/rules\.d/90-hds-noduri\.rules"$' "hdsatelit-noduri: regula in FILES"
are "$T/recipes-local/hdsatelit-noduri/files/90-hds-noduri.rules" '^KERNEL=="mali", GROUP="video", MODE="0660"$' "90-hds-noduri.rules: regula pentru /dev/mali (root:video 0660)"
nuare "$T/recipes-local/hdsatelit-noduri/files/90-hds-noduri.rules" $'\r' "90-hds-noduri.rules: fara CR"
# 0.2.8 (lotul h4-h6): lansatorul 0.6.0 (comanda vizibil, marirea la copiere); (lotul marunte-028): GeoNames in lista licentelor
are "$T/recipes-local/hds-navigator/files/hds-navigator.c" 'MARIRE-LA-COPIERE 1\.5' "hds-navigator.c: marirea la copiere (h4-h6)"
are "$T/recipes-local/hds-navigator/files/hds-navigator.c" 'VIZIBIL %d' "hds-navigator.c: comanda vizibil (h4-h6)"
are "$T/files/hds-licente/componente.json" 'GeoNames' "componente.json: GeoNames in lista licentelor (marunte-028)"
# 0.2.9 (lotul ecrane-vechi-2): fonturile interfetei in lista licentelor (OFL-1.1, cu textul licentei in imagine,
# langa font, in /usr/share/fonts)
for fam in 'Atkinson Hyperlegible' 'Barlow, Barlow Semi Condensed' 'PT Sans, PT Sans Narrow'; do
  are "$T/files/hds-licente/componente.json" "\"nume\": \"$fam\"" "componente.json: $fam in lista licentelor (ecrane-vechi-2)"
done
for f in AtkinsonHyperlegible-OFL Barlow-OFL PT_Sans-OFL; do
  are "$T/files/hds-licente/componente.json" "\"/usr/share/fonts/$f\\.txt\"" "componente.json: textul licentei $f.txt in imagine (ecrane-vechi-2)"
done
are "$T/files/hds-licente/componente.json" '"licenta": "OFL-1\.1"' "componente.json: licenta OFL-1.1 a fonturilor (ecrane-vechi-2)"
are "$NOD" '^inherit allarch update-rc\.d$' "hdsatelit-noduri: allarch si update-rc.d"
are "$NOD" '^INITSCRIPT_PARAMS = "start 42 S \."$' "hdsatelit-noduri: S42 in rcS (dupa S06hotplug.sh)"
are "$NS" 'pidof mdev' "hds-noduri: asteapta sa se termine mdev -s"
are "$NS" '^NODURI_TOTI="null zero full random urandom"$' "hds-noduri: null zero full random urandom (0666 root:root)"
are "$NS" '^NODURI_TTY="tty ptmx"$' "hds-noduri: tty ptmx (0666 root:tty)"
are "$NS" '^NODURI_VIDEO="fb0 mali"$' "hds-noduri: fb0 mali (0660 root:video)"
faad=$(find "$T" -iname '*faad*' | wc -l)
fr=$(grep -rliE 'faad|fdk-aac' "$T" --include='*.bb' --include='*.bbappend' --include='*.conf' --include='*.inc' | wc -l)
if [ "$faad" = 0 ] && [ "$fr" = 0 ]; then echo "  bun: fara decodor AAC (faad, fdk-aac)"
else problema "decodor AAC in strat: $faad fisiere, $fr retete"; fi
# ---- 0.5.0 (lotul imagine-050): jurnalul sistemului si schimbarile lasate la 0.4.x pentru imaginea urmatoare
JB=$T/recipes-local/hdsatelit-jurnal/hdsatelit-jurnal.bb
JS=$T/recipes-local/hdsatelit-jurnal/files/hds-jurnal
JW=$T/recipes-local/hdsatelit-jurnal/files/hds-wifi-jurnal
JM=$T/recipes-local/hdsatelit-jurnal/files/hds-rtl8188fu.conf
for f in "$JB" "$JS" "$JW" "$JM"; do
  [ -f "$f" ] && echo "  bun: exista ${f#$T/}" || problema "lipseste ${f#$T/} (jurnalul sistemului, 0.5.0)"
done
if [ -f "$JB" ] && [ -f "$JS" ] && [ -f "$JW" ] && [ -f "$JM" ]; then
  are "$JB" '^INITSCRIPT_PARAMS = "start 38 S \. start 39 0 6 \."$' "hdsatelit-jurnal: S38 in rcS, S39 in rc0 si rc6"
  are "$JB" '^inherit allarch update-rc\.d$' "hdsatelit-jurnal: allarch si update-rc.d"
  are "$JB" '^RDEPENDS:\$\{PN\} = "kmod"$' "hdsatelit-jurnal: RDEPENDS kmod (/sbin/modprobe --ignore-install)"
  are "$JS" '^SEMN=\$D/\.oprire-curata$' "hds-jurnal: semnul opririi curate"
  are "$JS" 'for f in messages\.0 messages; do' "hds-jurnal: copia messages.0 si messages"
  are "$JS" 'mv -f "\$CADERE" "\$CADERE\.1"' "hds-jurnal: copia de dinainte pastrata in messages.cadere.1"
  are "$JW" '^F=/proc/net/rtl8188fu/log_level$' "hds-wifi-jurnal: /proc/net/rtl8188fu/log_level"
  are "$JW" '^NIVEL=\$\{HDS_WIFI_NIVEL:-2\}$' "hds-wifi-jurnal: nivelul 2 (erori)"
  are "$JM" '^install rtl8188fu /sbin/modprobe --ignore-install rtl8188fu \$CMDLINE_OPTS && /usr/sbin/hds-wifi-jurnal$' "hds-rtl8188fu.conf: randul install"
  sh -n "$JS" && echo "  bun: hds-jurnal e sh valid" || problema "hds-jurnal nu e sh valid"
  sh -n "$JW" && echo "  bun: hds-wifi-jurnal e sh valid" || problema "hds-wifi-jurnal nu e sh valid"
fi
BB=$T/recipes-local/busybox/busybox_%.bbappend
are "$BB" '^PR:append = "\.hds2"$' "busybox: PR .hds2 (syslog-startup.conf schimbat, 0.5.0)"
are "$BB" "s/\\^ROTATESIZE=256" "busybox: ROTATESIZE 256 -> 1024"
are "$BB" "s/\\^ROTATEGENS=1" "busybox: ROTATEGENS 1 -> 4"
are "$BB" 'ROTATESIZE=1024' "busybox: valoarea 1024"
are "$BB" 'ROTATEGENS=4' "busybox: valoarea 4"
are "$BB" 'file://hds-udhcpc-50default' "busybox: scriptul udhcpc al nostru (retea-049)"
are "$T/recipes-local/avahi/avahi_0.%.bbappend" '^PR:append = "\.hds2"$' "avahi: PR .hds2 (configurarea stransa)"
# r5: maparea esuata a lui showiframe; r6 (lotul cod-0425): firul de redare care se trezeste nu mai e socotit blocat
are "$T/recipes-local/hdsatelit-watchdog/hdsatelit-watchdog.bb" '^PR = "r6"$' "paznicul: r6 (r5 maparea esuata a lui showiframe, r6 firul de redare)"
for f in recipes-local/aio-grab/aio-grab.bbappend recipes-local/tuxbox-common/tuxbox-common_%.bbappend; do
  are "$T/$f" '^inherit hds-fara-nume$' "$(basename "$f"): paza numelor straine (hds-fara-nume)"
done
[ -f "$T/classes/hds-fara-nume.bbclass" ] && echo "  bun: exista classes/hds-fara-nume.bbclass" || problema "lipseste classes/hds-fara-nume.bbclass"
[ -f "$T/recipes-local/volatile-media/volatile-media.bbappend" ] && echo "  bun: exista volatile-media.bbappend" || problema "lipseste volatile-media.bbappend"
[ -f "$T/recipes-local/busybox/files/hds-udhcpc-50default" ] && echo "  bun: exista hds-udhcpc-50default" || problema "lipseste hds-udhcpc-50default"
are "$T/files/hds-licente/componente.json" 'mpegts\.js' "componente.json: mpegts.js in lista licentelor"
# sursa dvbmediasink fixata la comiterea din 0.4.0: varful din amonte muta locul peticului DTS -> AC3 (fuzz 2 la 0.5.0)
are "$T/recipes-local/hds-dts-ac3/gstreamer1.0-plugin-dvbmediasink.bbappend" '^SRCREV:pn-gstreamer1\.0-plugin-dvbmediasink = "66ff8288dabe07aa52866544f101138defaff3d1"$' "dvbmediasink: sursa fixata la comiterea din 0.4.0 (peticul DTS -> AC3 fara fuzz)"
# modulul de recuperare a memoriei decodorului (memorie-r) NU e in imaginea 0.5.0 (regula lui Eduard: intra numai dupa
# proba cu el de fata)
[ -e "$T/recipes-local/hdsatelit-recupereaza" ] && problema "reteta modulului de recuperare in strat (nu intra in 0.5.0 fara proba)"
grep -rqE '^[^#]*hds_recupereaza|^[^#]*hdsatelit-recupereaza' "$T/recipes-local/images" "$T/recipes-local/packagegroups" && \
  problema "modulul de recuperare cerut de imagine"
# ---- 0.5.0 (lotul strat-050)
# 1. paznicul repune ruta blackhole a lui hds-netguard (nivelul 4 din hds-watchdog.py, de la r1): la 3 minute, un rand in
#    jurnal numai la repunere si la schimbarea starii
WD=$T/recipes-local/hdsatelit-watchdog/files/hds-watchdog.py
are "$WD" '^NETGUARD_IP = "117\.78\.33\.205"$' "paznicul: adresa pazita 117.78.33.205"
are "$WD" '^NETGUARD_INTERVAL_S = 180 ' "paznicul: ruta verificata la 3 minute"
are "$WD" '^def verifica_netguard\(acum\):$' "paznicul: verifica_netguard"
are "$WD" '^def pas_netguard\(\):$' "paznicul: pas_netguard"
are "$WD" 'pune = \[ip, "-4", "route", "replace", "blackhole", ruta\]' "paznicul: repunerea cu ip -4 route replace blackhole"
are "$WD" 'log\("netguard: ruta blackhole spre %s pusa la loc' "paznicul: randul din jurnal la repunere"
are "$WD" '^        pas_netguard\(\)$' "paznicul: pas_netguard chemat din bucla"
are "$T/recipes-local/hdsatelit-netguard/files/hds-netguard" '\$IP -4 route replace blackhole "\$a"/32' "hds-netguard: regula pusa la pornire (route replace blackhole)"
are "$T/recipes-local/hdsatelit-netguard/hdsatelit-netguard.bb" '^INITSCRIPT_PARAMS = "start 41 S \."$' "hds-netguard: rcS S41"
# 2. showiframe pornit fara variabilele de proxy: in tools/enigma2.sh.in din imagine (comiterea sau, la proba, peticul);
#    bbappend-ul lui dinobot-showiframe ramane dezactivat
E2SH_UNSET='unset http_proxy HTTP_PROXY https_proxy HTTPS_PROXY all_proxy ALL_PROXY no_proxy NO_PROXY'
if "${GI[@]}" show "$SI:tools/enigma2.sh.in" | grep -qxF "		$E2SH_UNSET"; then
  echo "  bun: enigma2.sh.in la $SI porneste showiframe fara variabilele de proxy"
elif [ -n "$PETIC" ] && grep -qxF "+		$E2SH_UNSET" "$PETIC"; then
  echo "  PROBA: showiframe fara variabilele de proxy vine din petic ($(basename "$PETIC")), nu din comitere"
else
  problema "tools/enigma2.sh.in (comiterea $SI$( [ -n "$PETIC" ] && echo ' si peticul')) nu scoate variabilele de proxy din mediul lui showiframe"
fi
ls "$T/recipes-local/dinobot-showiframe/"*.bbappend >/dev/null 2>&1 && problema "bbappend activ in dinobot-showiframe (peticul pe binar trebuie sa ramana dezactivat)"
# 3. IPv6 oprit din fabrica: hds-ipv6 (rcS S40) si poarta lui odhcp6c, amandoua dupa semnul /etc/hds-ipv6-pornit
IB6=$T/recipes-local/hdsatelit-ipv6/hdsatelit-ipv6.bb
IS6=$T/recipes-local/hdsatelit-ipv6/files/hds-ipv6
OB=$T/recipes-local/odhcp6c/odhcp6c.bbappend
OP=$T/recipes-local/odhcp6c/files/hds-odhcp6c
OU=$T/recipes-local/odhcp6c/files/ifup
for f in "$IB6" "$IS6" "$OB" "$OP" "$OU"; do
  [ -f "$f" ] && echo "  bun: exista ${f#$T/}" || problema "lipseste ${f#$T/} (IPv6 oprit din fabrica)"
done
if [ -f "$IB6" ] && [ -f "$IS6" ] && [ -f "$OB" ] && [ -f "$OP" ] && [ -f "$OU" ]; then
  are "$IB6" '^INITSCRIPT_PARAMS = "start 40 S \."$' "hdsatelit-ipv6: rcS S40 (inainte de retea si de enigma2)"
  are "$IB6" '^inherit allarch update-rc\.d$' "hdsatelit-ipv6: allarch si update-rc.d"
  are "$IS6" '^SEMN=\$\{HDS_IPV6_SEMN:-/etc/hds-ipv6-pornit\}$' "hds-ipv6: semnul /etc/hds-ipv6-pornit"
  are "$IS6" '^P=\$\{HDS_IPV6_PROC:-/proc/sys/net/ipv6/conf\}$' "hds-ipv6: /proc/sys/net/ipv6/conf"
  are "$IS6" '^	if \[ -e "\$SEMN" \]; then v=0; else v=1; fi$' "hds-ipv6: 1 fara semn, 0 cu semn"
  are "$IS6" '^	for c in all default; do$' "hds-ipv6: all si default"
  nuare "$IS6" '^[^#]*ipv4' "hds-ipv6: nu atinge IPv4"
  sh -n "$IS6" && echo "  bun: hds-ipv6 e sh valid" || problema "hds-ipv6 nu e sh valid"
  are "$OB" '^PR:append = "\.hds1"$' "odhcp6c: PR .hds1 (poarta noua la aceeasi versiune)"
  are "$OB" '^SRC_URI \+= "file://hds-odhcp6c"$' "odhcp6c: poarta in SRC_URI"
  are "$OB" 'install -m 755 \$\{B\}/odhcp6c \$\{D\}\$\{libexecdir\}/hds-odhcp6c/odhcp6c' "odhcp6c: programul in /usr/libexec/hds-odhcp6c"
  are "$OB" 'install -m 755 \$\{UNPACKDIR\}/hds-odhcp6c \$\{D\}\$\{bindir\}/odhcp6c' "odhcp6c: poarta in /usr/bin/odhcp6c"
  are "$OP" '^\[ -e "\$\{HDS_IPV6_SEMN:-/etc/hds-ipv6-pornit\}" \] \|\| exit 0$' "poarta odhcp6c: fara semn iese cu 0"
  are "$OP" '^exec /usr/libexec/hds-odhcp6c/odhcp6c "\$@"$' "poarta odhcp6c: porneste programul"
  are "$OU" '^\[ -e /etc/hds-ipv6-pornit \] \|\| exit 0$' "ifup odhcp6c: poarta semnului"
  are "$OU" '^odhcp6c -s /usr/sbin/odhcp6c-update ' "ifup odhcp6c: -s /usr/sbin/odhcp6c-update (neschimbat)"
  sh -n "$OP" && echo "  bun: poarta odhcp6c e sh valid" || problema "poarta odhcp6c nu e sh valid"
fi
# semnul nu vine din imagine (din fabrica lipseste = IPv6 oprit)
[ -n "$(find "$T" -name 'hds-ipv6-pornit*')" ] && problema "fisierul-semn hds-ipv6-pornit in strat"
grep -rqE '^[^#]*(touch|install|cp|>) *[^ ]*hds-ipv6-pornit' "$T/recipes-local" "$T/classes" "$T/conf" && \
  problema "o reteta pune fisierul-semn /etc/hds-ipv6-pornit"
# 5. libdvbcsa: sursa fixata la comiterea citita (licenta GPL-2.0-or-later), randul din componente.json in 13 limbi
DV=$T/recipes-local/libdvbcsa/libdvbcsa_git.bbappend
[ -f "$DV" ] && echo "  bun: exista recipes-local/libdvbcsa/libdvbcsa_git.bbappend" || problema "lipseste recipes-local/libdvbcsa/libdvbcsa_git.bbappend"
[ -f "$DV" ] && are "$DV" '^SRCREV = "b84e790a9473d09c3c25d3f8d657abe8469f8837"$' "libdvbcsa: sursa fixata la b84e790a (licenta citita acolo)"
if python3 - "$T/files/hds-licente/componente.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
c = [x for x in d["componente"] if x["nume"] == "libdvbcsa 1.1.0"]
ok = len(c) == 1 and c[0]["pachet"] == "libdvbcsa" and c[0]["licenta"] == "GPL-2.0-or-later" \
    and c[0]["cai"] == ["/usr/lib/libdvbcsa.so.1*"] \
    and sorted(c[0]["ce"]) == sorted("ro en cs de es fr hu it nl pl pt ru tr".split()) and all(c[0]["ce"].values()) \
    and not any("decod" in v.lower() for v in c[0]["ce"].values())
sys.exit(0 if ok else 1)
PY
then echo "  bun: componente.json: libdvbcsa 1.1.0, GPL-2.0-or-later, 13 limbi, fara decodarea ascunsa"
else problema "componente.json: randul libdvbcsa 1.1.0 lipseste sau nu e cum trebuie (pachet, licenta, cai, 13 limbi)"; fi
# nimic din strat nu pune /usr/bin/hds-decodare: alegerea de decodare mai tarziu ramane ascunsa pana la programul ei
[ -n "$(find "$T" -name 'hds-decodare*')" ] && problema "un fisier hds-decodare in strat"
grep -rlE '^[^#]*hds-decodare' "$T" >/dev/null && problema "hds-decodare pomenit in afara comentariilor in strat: $(grep -rlE '^[^#]*hds-decodare' "$T" | sed "s#^$T/##" | tr '\n' ' ')"
# 6. neschimbate: avahi strans si montarea automata a stickurilor NTFS (sumele de la comiterea uneltelor de dinainte de lot)
ck recipes-local/avahi/avahi_0.%.bbappend a5591a9a "avahi: configurarea stransa neschimbata"
ck recipes-local/ntfs-3g-ntfsprogs/ntfs-3g-ntfsprogs_%.bbappend 48a435d6 "ntfs-3g: bbappend neschimbat"
ck recipes-local/ntfs-3g-ntfsprogs/ntfs-3g-ntfsprogs_2026.9.28.bb 4bc38dca "ntfs-3g: reteta neschimbata"
ck recipes-local/ntfs-3g-ntfsprogs/files/mount.ntfs-3g 59625ff8 "ntfs-3g: mount.ntfs-3g neschimbat (montarea automata)"
echo "  diferentele fata de 0.4.0 in retete si conf (diff -u, numai randurile schimbate, cel mult 30 pe fisier):"
for p in $(printf '%s\n' "${!GITSCH[@]}" | sort); do
  case "$p" in *.bb|*.bbappend|*.conf|*.bbclass|*.inc) ;; *) continue ;; esac
  if [ ! -f "$REF/$p" ] || [ ! -f "$T/$p" ]; then echo "    $(basename "$p"): numai intr-unul din straturi (nou sau scos)"; continue; fi
  diff -u "$REF/$p" "$T/$p" | sed -n '3,$p' | grep -E '^[-+]' | head -n 30 | cut -c1-150 | sed "s#^#    $(basename "$p"): #"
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
  echo "meta-local-050 pentru build-ul 0.5.0 (builds/hds050/u57), facut de pregateste-meta-local-050.sh"
  echo "data: $(date '+%Y-%m-%d %H:%M:%S %z')"
  echo "hdsatelit-unelte: $SU ($PM)"
  echo "hdsatelit-image (SRCREV, ramura $RAMURA): $SI"
  echo "reperul tabelului: meta-local-040 (unelte $SU40)"
  [ "$ARBORE" = 1 ] && echo "PROBA: stratul din arborele de lucru al uneltelor (necomis); imaginea nu se urca pe stick"
  [ -n "$PETIC" ] && echo "petic (PROBA): $(basename "$PETIC") md5 $(md5sum < "$PETIC" | cut -c1-32)"
  echo "nepotriviri acceptate cu --forteaza: ${#PROBLEME[@]}"
  [ ${#PROBLEME[@]} -eq 0 ] || printf '  - %s\n' "${PROBLEME[@]}"
} > "$T/SURSA-050.txt"
mv "$T" "$FINAL"
echo "  gata: $FINAL (SURSA-050.txt si TABEL-MD5-050.txt in el)"
