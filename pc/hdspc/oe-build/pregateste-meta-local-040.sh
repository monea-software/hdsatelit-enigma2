#!/bin/bash
# Stratul meta-local-040 pentru build-ul 0.4.0 (dosarul builds/hds040), dupa modelul lui pregateste-meta-local-030.sh.
# Nu atinge ~/oe/build-enviroment/meta-local, meta-local-014, meta-local-015, meta-local-016, proba meta-local-016p,
# meta-local-017, meta-local-018, meta-local-019, meta-local-020, meta-local-021, meta-local-022, meta-local-023, meta-local-024, meta-local-025, meta-local-026, meta-local-027, meta-local-028, meta-local-029, meta-local-030 si
# straturile loturilor si nu porneste bitbake.
#   1. verifica comiterile: <sha-unelte> in hdsatelit-unelte si <sha-imagine> pe ramura claude/happy-ramanujan-83flww
#      din hdsatelit-image (bitbake cere ca SRCREV sa fie pe ramura data in SRC_URI); din 0.4.0 <sha-imagine> trebuie
#      sa contina comiterea pachetului enigma2-hdsatelit 0.3.40 de pe .122 (fara regresie; HDS_COMITERE_122 o schimba);
#   2. verifica versiunea 0.4.0 la acele comiteri: AC_INIT (configure.ac), PV din enigma2-hdsatelit.bb si din
#      hdsatelit-image.bb, DISTRO_VERSION din conf/distro/hdsatelit.conf;
#   3. scoate receptor/imagine-hdsatelit/oe-build/meta-local de la <sha-unelte> cu git archive (autocrlf oprit);
#   4. in enigma2-hdsatelit.bb pune branch=claude/happy-ramanujan-83flww si SRCREV=<sha-imagine> (NU AUTOREV);
#      schimbarea ramane numai aici, in WSL, nu se comite;
#   5. adauga fisierele urmarite de depozitul openATV (conf/layer.conf si cele doua fisiere-semn), luate din git-ul lui;
#   6. tabelul md5 fata de meta-local-030 (stratul 0.3.0): un fisier are voie sa difere numai daca s-a schimbat in git
#      intre comiterea uneltelor din meta-local-030/SURSA-030.txt si <sha-unelte>; orice alta diferenta e NEASTEPTAT;
#   7. verificari tintite: --with-boxtype=${MACHINE}, paza do_configure (HAVE_HISILICON), PACKAGE_ARCH pe masina, fara
#      pachetul separat al pluginului de descarcare a subtitrarilor (C9, din 0.4.0), imaginea (IMAGE_INSTALL cu
#      hdsatelit-ssh si
#      hdsatelit-nume-local, fara telnet si inetd, paza ssh, paza de model, lista licentelor), clasa surselor, bootlogo
#      0.5.0, modelele OCR din imagine (8 limbi), tiresias, hds-ocr, navigatorul web (cerut din 0.2.6: retetele,
#      hds-navigator cu utilizatorul hdsnav, patch-ul WPE 0007; din 0.2.7 hds-navigator 0.5.0 cu hds-hbbtv.js si
#      freetype; din 0.2.8 hds-navigator 0.6.0), drepturile nodurilor din /dev (hdsatelit-noduri, nou in 0.2.7; din
#      0.2.8 0.1.1, cu regula udev 90-hds-noduri.rules pentru /dev/mali), din 0.2.9 fonturile interfetei in lista
#      licentelor (Atkinson Hyperlegible, Barlow, PT Sans; OFL-1.1, cu textul licentei langa font), fara decodor AAC,
#      CR, oscam, jeton; 0.3.0 nu aduce nimic nou in strat; din 0.4.0 (lotul imagine-040): feedul public
#      (DISTRO_FEED_URI, reteta hdsatelit-feed), SKIP_RECIPE pentru libdvdcss, libaacs si libbluray, gstreamer1.0-libav
#      scos din BAD_RECOMMENDATIONS (intra prin hdsatelit-base, peste FFmpeg-ul nostru), python3-cryptography in
#      RDEPENDS-ul lui enigma2-hdsatelit, retetele FFmpeg si libdvdread in strat, hdsatelit-base cu cele 16 pachete
#      noi (ADD_ASTEPTAT);
#      de la 0.1.7 (raman in 0.4.0): FILES:${PN}-dbg cu Hds/DabT2/t2/bin/.debug (t2mi_decap compilat in enigma2),
#      hdsatelit-ssh PR r1 si
#      hds-ssh-parola cu `openssl rand -hex`, fara od (od din BusyBox-ul receptorului nu are -A si -t);
#      kernel.sysrq = 0 in /etc/sysctl.conf (recipes-local/procps/procps_%.bbappend, PR .hds1): tastele SysRq ale
#      unei tastaturi USB oprite.
# Scrie intai in meta-local-040.partial si il muta in meta-local-040 numai daca nu e nicio nepotrivire.
# Folosire (in WSL):
#   bash pregateste-meta-local-040.sh --unelte <sha> --imagine <sha> --uscat   (numai arata; scrie doar in
#        $HDS_RADACINA/tools/tmp/meta-local-040-uscat, nimic in ~/oe)
#   bash pregateste-meta-local-040.sh --unelte <sha> --imagine <sha>           (scrie ~/oe/build-enviroment/meta-local-040)
#   --forteaza: muta stratul si cand sunt nepotriviri (numai dupa ce le-a citit un om).
set -u
RU=$HDS_RADACINA/hdsatelit-unelte
RI=$HDS_RADACINA/hdsatelit-image
RAMURA=claude/happy-ramanujan-83flww
PM=receptor/imagine-hdsatelit/oe-build/meta-local
REF=$HOME/oe/build-enviroment/meta-local-030
FINAL=$HOME/oe/build-enviroment/meta-local-040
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
[ -f "$REF/SURSA-030.txt" ] || { echo "OPRIT: lipseste $REF/SURSA-030.txt (stratul 0.3.0, reperul tabelului)"; exit 1; }
SU30=$(sed -n 's/^hdsatelit-unelte: \([0-9a-f]\{40\}\) .*/\1/p' "$REF/SURSA-030.txt")
"${GU[@]}" rev-parse --verify --quiet "$SU30^{commit}" >/dev/null || { echo "OPRIT: comiterea 0.3.0 a uneltelor ($SU30) nu exista"; exit 1; }
echo "  reperul: meta-local-030, din unelte $SU30"
# fara regresie: imaginea 0.4.0 contine comiterea pachetului enigma2-hdsatelit 0.3.40 de pe .122 (feed-030,
# actualizare-41: enigma2-hdsatelit_0.3.40+git0+7cb923ce2f); o comitere mai noua pusa intre timp pe .122 se da in
# HDS_COMITERE_122
C122=${HDS_COMITERE_122:-7cb923ce2fe2c51c0967441e4b80ee4f604fd5ba}
if "${GI[@]}" merge-base --is-ancestor "$C122" "$SI" 2>/dev/null; then
  echo "  imagine: contine ${C122:0:10} (pachetul de pe .122)"
else
  problema "comiterea $SI nu contine ${C122:0:10} (pachetul enigma2-hdsatelit de pe .122): imaginea ar fi mai veche decat receptorul"
fi

echo "=== 2. versiunea 0.4.0 la comiterile date"
AC=$("${GI[@]}" show "$SI:configure.ac" | grep -m1 '^AC_INIT')
echo "  hdsatelit-image configure.ac: $AC"
echo "$AC" | grep -q '\[0\.4\.0\]' || problema "AC_INIT nu e 0.4.0 (/etc/image-version ar iesi fara 0040)"
PVE=$("${GU[@]}" show "$SU:$PM/recipes-local/enigma2-hdsatelit/enigma2-hdsatelit.bb" | grep -m1 '^PV ')
PVI=$("${GU[@]}" show "$SU:$PM/recipes-local/images/hdsatelit-image.bb" | grep -m1 '^PV ')
DV=$("${GU[@]}" show "$SU:$PM/conf/distro/hdsatelit.conf" | grep -m1 '^DISTRO_VERSION ')
echo "  enigma2-hdsatelit.bb: $PVE"; echo "  hdsatelit-image.bb:   $PVI"; echo "  hdsatelit.conf:       $DV"
[ "$PVE" = 'PV = "0.4.0+git${SRCPV}"' ] || problema "PV din enigma2-hdsatelit.bb nu e 0.4.0+git\${SRCPV}"
[ "$PVI" = 'PV = "0.4.0"' ] || problema "PV din hdsatelit-image.bb nu e 0.4.0"
[ "$DV" = 'DISTRO_VERSION = "0.4.0"' ] || problema "DISTRO_VERSION nu e 0.4.0 (zip-ul si imageversion ar spune alta versiune)"

echo "=== 3. stratul din git"
if [ "$USCAT" = 1 ]; then
  T=$HDS_RADACINA/tools/tmp/meta-local-040-uscat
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
    $0 == l1 { print "# meta-local-040 (constructia 0.4.0): ramura si comiterea FIXATE, numai in WSL, nu se comite;"
               print "# stratul vine din hdsatelit-unelte " su
               print "SRC_URI = \"git:///hds/hdsatelit-image;protocol=file;branch=" r "\""; next }
    $0 == l2 { print "SRCREV = \"" s "\""; next }
    { print }' "$RB" > "$RB.nou" && mv "$RB.nou" "$RB"
fi
grep -nE '^(SRC_URI|SRCREV|PV) ' "$RB" | sed 's/^/  /'
# numai in afara comentariilor: reteta spune intr-un comentariu ca in depozit raman main si ${AUTOREV}
grep -q '^[^#]*AUTOREV' "$RB" && problema "AUTOREV a ramas in reteta"
grep -q '^[^#]*branch=main' "$RB" && problema "branch=main a ramas in reteta"
[ "$(grep -cxF "SRCREV = \"$SI\"" "$RB")" = 1 ] || problema "SRCREV = $SI nu apare exact o data in reteta"

echo "=== 5. fisierele urmarite de depozitul openATV (din git-ul lui, ca in 0.1.4-0.3.0)"
mapfile -t OA < <(git -C "$OA_GIT" ls-files meta-local | sed 's#^meta-local/##')
[ ${#OA[@]} -gt 0 ] || problema "depozitul openATV nu urmareste niciun fisier din meta-local"
for f in "${OA[@]}"; do
  if [ -e "$T/$f" ]; then echo "  exista deja in strat: $f"; continue; fi
  mkdir -p "$T/$(dirname "$f")"
  git -C "$OA_GIT" show "HEAD:meta-local/$f" > "$T/$f" || problema "nu pot lua $f din git-ul openATV"
  if cmp -s "$T/$f" "$REF/$f"; then echo "  din git-ul openATV: $f (= meta-local-030)"
  else problema "$f din git-ul openATV difera de copia din meta-local-030"; fi
done

echo "=== 6. tabelul md5 fata de $REF"
lista() { ( cd "$1" && find . -path '*/__pycache__' -prune -o -type f ! -name '*.pyc' -print | sed 's#^\./##' | sort ); }
# tablourile pornesc goale: fara nicio schimbare in git intre reper si <sha-unelte>, ${#GITSCH[@]} al unui tablou
# declarat fara valori ar cadea cu set -u
declare -A MN=() MV=() GITSCH=()
while read -r m p; do MN[$p]=$m; done < <(cd "$T" && lista . | tr '\n' '\0' | xargs -0 md5sum)
while read -r m p; do MV[$p]=$m; done < <(cd "$REF" && lista . | tr '\n' '\0' | xargs -0 md5sum)
while IFS= read -r p; do GITSCH[${p#"$PM"/}]=1; done < <("${GU[@]}" diff --name-only "$SU30" "$SU" -- "$PM")
echo "  schimbate in git intre $SU30 si $SU: ${#GITSCH[@]}"
printf '%s\n' "${!GITSCH[@]}" | sort | sed 's/^/    /'
TAB=$T/TABEL-MD5-040.txt
declare -A NR
{
  printf '%-78s %-8s %-8s %-11s %s\n' "fisier" "040" "030" "stare" "verdict"
  while IFS= read -r p; do
    a=${MN[$p]:-}; b=${MV[$p]:-}
    if [ -n "$a" ] && [ -n "$b" ]; then [ "$a" = "$b" ] && s=egal || s=diferit
    elif [ -n "$a" ]; then s=numai-040; else s=numai-030; fi
    case "$s:$p" in
      egal:*) v=bun ;;
      numai-030:SURSA-030.txt|numai-030:TABEL-MD5-030.txt) v=bun ;;
      *) if [ -n "${GITSCH[$p]:-}" ]; then v=bun; else v=NEASTEPTAT; fi ;;
    esac
    NR[$v]=$(( ${NR[$v]:-0} + 1 ))
    printf '%-78s %-8s %-8s %-11s %s\n' "$p" "${a:0:8}" "${b:0:8}" "$s" "$v"
  done < <( (printf '%s\n' "${!MN[@]}"; printf '%s\n' "${!MV[@]}") | sort -u )
} > "$TAB"
for s in egal diferit numai-040 numai-030; do
  echo "  $s: $(awk -v s="$s" 'NR>1 && $(NF-1)==s' "$TAB" | wc -l)"
done
grep ' NEASTEPTAT$' "$TAB" | sed 's/^/  /'
echo "  (tot tabelul: $TAB)"
for v in "${!NR[@]}"; do echo "  $v: ${NR[$v]}"; done
grep -q ' NEASTEPTAT$' "$TAB" && problema "fisiere cu diferente neasteptate fata de meta-local-030 (vezi tabelul)"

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
# 0.3.0: niciun pachet nou in hdsatelit-base. 0.4.0 (lotul imagine-040; stratul de proba meta-local-040p al
# coordonatorului): feedul public, pluginurile GStreamer alese (fara umbrele) si gstreamer1.0-libav peste FFmpeg-ul
# nostru, DVD fara decriptare, exFAT si VPN. Lista de lucru: o confirma stratul comis (se schimba usor aici; ordinea
# nu conteaza)
ADD_ASTEPTAT="exfatprogs fuse-exfat gstreamer1.0-libav gstreamer1.0-plugins-bad-mpegpsdemux gstreamer1.0-plugins-bad-mpegtsdemux gstreamer1.0-plugins-bad-opusparse gstreamer1.0-plugins-bad-videoparsersbad gstreamer1.0-plugins-ugly-asf gstreamer1.0-plugins-ugly-dvdsub hdsatelit-feed kernel-module-tun libdreamdvd libdvdnav libdvdread openvpn wireguard-tools"
echo "  hdsatelit-base.bb fata de 0.3.0: adaugate: [$(echo $ADD)] (asteptat: [$ADD_ASTEPTAT]); scoase: [$(echo $DEL)] (orice alta schimbare opreste stratul; trece numai cu --forteaza, dupa ce o citeste un om)"
[ "$(printf '%s\n' $ADD | LC_ALL=C sort | tr '\n' ' ')" = "$(printf '%s\n' $ADD_ASTEPTAT | LC_ALL=C sort | tr '\n' ' ')" ] || problema "hdsatelit-base.bb adauga fata de 0.3.0 altceva decat [$ADD_ASTEPTAT]: [$(echo $ADD)]"
[ -n "$DEL" ] && problema "hdsatelit-base.bb scoate pachete fata de 0.3.0: $(echo $DEL)"
for p in enigma2-hdsatelit hdsatelit-skin hdsatelit-bootlogo hdsatelit-watchdog hdsatelit-netguard hds-ocr hds-ocr-modele \
         hdsatelit-fonturi-tiresias glibc-gconv-cp1250 glibc-gconv-iso8859-2 glibc-gconv-iso8859-15 glibc-gconv-iso8859-16 \
         glibc-gconv-utf-16 hds-navigator hdsatelit-noduri; do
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
# 0.4.0: PV 0.6.0 sau 0.7.0 (B7: traducerea HbbTV pe https si schema dvb:// a caruselului, daca lotul intra pana la
# constructie)
are "$NB" '^PV = "0\.[67]\.0"$' "hds-navigator: PV 0.6.0 (fereastra video, culorile, desenul HbbTV marit, h4-h6) sau 0.7.0 (B7)"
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
echo "  diferentele fata de 0.3.0 in retete si conf (diff -u, numai randurile schimbate, cel mult 30 pe fisier):"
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
  echo "meta-local-040 pentru build-ul 0.4.0 (builds/hds040/u57), facut de pregateste-meta-local-040.sh"
  echo "data: $(date '+%Y-%m-%d %H:%M:%S %z')"
  echo "hdsatelit-unelte: $SU ($PM)"
  echo "hdsatelit-image (SRCREV, ramura $RAMURA): $SI"
  echo "reperul tabelului: meta-local-030 (unelte $SU30)"
  echo "nepotriviri acceptate cu --forteaza: ${#PROBLEME[@]}"
  [ ${#PROBLEME[@]} -eq 0 ] || printf '  - %s\n' "${PROBLEME[@]}"
} > "$T/SURSA-040.txt"
mv "$T" "$FINAL"
echo "  gata: $FINAL (SURSA-040.txt si TABEL-MD5-040.txt in el)"
