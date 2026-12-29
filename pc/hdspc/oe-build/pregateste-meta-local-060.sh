#!/bin/bash
# Stratul meta-local-060 pentru build-ul 0.6.0 (dosarul builds/hds060), dupa modelul lui pregateste-meta-local-050.sh.
# Nu atinge ~/oe/build-enviroment/meta-local, meta-local-014 ... meta-local-050, proba meta-local-040p, meta-local-vid si
# straturile loturilor si nu porneste bitbake.
# Continutul 0.6.0 (HOTARAT de coordonator, 23.10.2026): ce ruleaza pe .122 (0.5.9 = imaginea 0.5.0 + actualizarile
# 1-9 din feed-050) plus numai versiunea 0.6.0. Stratul de la <sha-unelte> are in plus doua schimbari care NU intra (le
# scoate pasul 3b, numai in copia din WSL, lista AMANATE de mai jos, cu verificare care cade daca raman):
#   - glibc (ab5e7b74): recipes-local/glibc/ si randurile SRCREV_glibc din conf/distro/hdsatelit.conf; ar reface toate
#     retetele si e neprobat pe receptor; merge in imaginea urmatoare (bibliotecile la ultima versiune, OE-A 6.0);
#   - dosarul de recuperare upd_path (e7a14a8c): HDS_MODEL_UPD_PATH si randul upd_path= din marcajul de model
#     (recipes-local/images/hdsatelit-image.bb); enigma2.sh il scrie la pornire in /proc/stb/info/upd_path inainte de
#     showiframe, o cale de cod noua, neprobata pe .122 (0.5.0/0.5.9 nu au randul). Regulile V30/V40 din
#     hdsatelit-modele/ raman (date pe care nu le citeste nicio reteta).
#     De la lotul imagine-060-v30 (23.10.2026) reteta citeste regulile din hdsatelit-modele/<MACHINEBUILD>: atunci
#     amanarea upd_path pe V20 sta in date (hdsatelit-modele/viper4kv20 fara rand upd_path=), reteta nu se mai intoarce
#     la 0.5.0, iar pasul 3b verifica numai ca regulile V20 sunt fara upd_path; la V30 randul ramane (fara el eticheta
#     ar avea UPD_PATH gol si recuperarea ar cauta in dinobot/u57/).
# Modelul: HDS_MODEL (model-060.sh, implicit viper4kv20) da numai numele copiei: meta-local-060 pentru V20,
# meta-local-060-v30 pentru V30 (stratul e acelasi; MACHINEBUILD vine din dosarul de build).
#   1. verifica comiterile: <sha-unelte> in hdsatelit-unelte si <sha-imagine> pe ramura claude/happy-ramanujan-83flww
#      din hdsatelit-image (bitbake cere ca SRCREV sa fie pe ramura data in SRC_URI); <sha-imagine> trebuie sa contina
#      comiterea pachetului enigma2-hdsatelit de pe .122 (0.5.9, f78a148c; fara regresie; HDS_COMITERE_122 o schimba);
#   2. verifica versiunea 0.6.0: AC_INIT (configure.ac) la <sha-imagine> (sau din petic, la proba); dupa scoaterea
#      stratului (3), PV din enigma2-hdsatelit.bb si din hdsatelit-image.bb si DISTRO_VERSION din conf/distro/hdsatelit.conf;
#   3. scoate receptor/imagine-hdsatelit/oe-build/meta-local de la <sha-unelte> cu git archive (autocrlf oprit);
#   3b. AMANATE: scoate schimbarile de mai sus din copie: fisierele lor iau continutul de la comiterea uneltelor 0.5.0
#      (randul hdsatelit-unelte din meta-local-050/SURSA-050.txt, 7e51001b), cu versiunea 0.6.0 pusa la loc, sau se sterg
#      daca atunci nu existau; verifica apoi ca randurile scoase sunt exact cele aduse de comiterea amanata si ca nimic
#      din ele nu mai e in copie;
#   4. in enigma2-hdsatelit.bb pune branch=claude/happy-ramanujan-83flww si SRCREV=<sha-imagine> (NU AUTOREV);
#      schimbarea ramane numai aici, in WSL, nu se comite;
#   5. adauga fisierele urmarite de depozitul openATV (conf/layer.conf si cele doua fisiere-semn), luate din git-ul lui;
#   6. tabelul md5 fata de meta-local-050 (stratul 0.5.0): un fisier are voie sa difere numai daca s-a schimbat in git
#      intre comiterea uneltelor din meta-local-050/SURSA-050.txt si <sha-unelte>; orice alta diferenta e NEASTEPTAT;
#   7. verificarile tintite ale lui 0.4.0 si 0.5.0 (raman toate) plus cele ale lui 0.6.0: hdsatelit-base neschimbat fata
#      de 0.5.0; retetele de sistem venite pe .122 prin actualizarile 0.5.3-0.5.9 (curl 8.23.0, glib 2.88.4, gnutls
#      3.8.13, libtasn1 4.21.0, ffmpeg 8.0.3, openssh 10.6p1, hds-navigator PR r2, paznicul PR r7), libsoup cu CVE_STATUS;
#      fara glibc_2.42.bbappend, SRCREV_glibc si upd_path. Cele ale lui 0.5.0, pentru istorie:
#      hdsatelit-base fata de 0.4.0 adauga numai hdsatelit-jurnal, gstreamer1.0-plugins-bad-dash (lotul dash-050: dashdemux pentru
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
# Scrie intai in meta-local-060.partial si il muta in meta-local-060 numai daca nu e nicio nepotrivire.
# PROBA (numai pentru a incerca lantul inainte de comiteri; imaginea iesita NU se urca pe stick):
#   --arbore        stratul se ia din arborele de lucru al uneltelor (fisierele urmarite si cele noi neignorate), nu
#                   din git; <sha-unelte> ramane reperul (skinul si tabelul); SURSA-060.txt are randul PROBA;
#   --petic <fis>   peticul se pune in SRC_URI-ul lui enigma2-hdsatelit (numai in copia din WSL), de pilda versiunea
#                   0.6.0 (configure.ac + jurnalul de versiuni) inainte ca ea sa fie comisa; SURSA-060.txt are randul petic.
# SURSA-060.txt are si lista AMANATE (construieste-pachete.sh --baza 0.6.0 o vede ca schimbare a stratului fata de
# git: actualizarile 0.6.x se fac cu --strat-imagine-urmatoare cat timp glibc si upd_path stau in strat).
# Folosire (in WSL):
#   bash pregateste-meta-local-060.sh --unelte <sha> --imagine <sha> --uscat   (numai arata; scrie doar in
#        $HDS_RADACINA/tools/tmp/meta-local-060-uscat, nimic in ~/oe)
#   bash pregateste-meta-local-060.sh --unelte <sha> --imagine <sha>           (scrie ~/oe/build-enviroment/meta-local-060)
#   --forteaza: muta stratul si cand sunt nepotriviri (numai dupa ce le-a citit un om).
set -u
RU=$HDS_RADACINA/hdsatelit-unelte
RI=$HDS_RADACINA/hdsatelit-image
RAMURA=claude/happy-ramanujan-83flww
PM=receptor/imagine-hdsatelit/oe-build/meta-local
REF=$HOME/oe/build-enviroment/meta-local-050
. "$(cd "$(dirname "$0")" && pwd)/model-060.sh"
# HDS_REVIZIE (model-060.sh, echipa octagon-r1): imaginea se ia de pe ramura reviziei (alfa-r1), nu de pe cea principala
RAMURA=${HDS_RAMURA_IMAGINE:-$RAMURA}
FINAL=$HOME/oe/build-enviroment/meta-local-060$HDS_SUF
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
[ -f "$REF/SURSA-050.txt" ] || { echo "OPRIT: lipseste $REF/SURSA-050.txt (stratul 0.5.0, reperul tabelului)"; exit 1; }
SU50=$(sed -n 's/^hdsatelit-unelte: \([0-9a-f]\{40\}\) .*/\1/p' "$REF/SURSA-050.txt")
"${GU[@]}" rev-parse --verify --quiet "$SU50^{commit}" >/dev/null || { echo "OPRIT: comiterea 0.5.0 a uneltelor ($SU50) nu exista"; exit 1; }
echo "  reperul: meta-local-050, din unelte $SU50"
# fara regresie: imaginea 0.6.0 contine comiterea pachetului enigma2-hdsatelit de pe .122 (0.5.9, din opkg
# list-installed pe .122 si din feed-050/actualizare-9: f78a148c); o comitere mai noua pusa intre timp pe .122 se da in
# HDS_COMITERE_122
C122=${HDS_COMITERE_122:-f78a148c8d681b5af9128081881ea52256a0d1be}
if "${GI[@]}" merge-base --is-ancestor "$C122" "$SI" 2>/dev/null; then
  echo "  imagine: contine ${C122:0:10} (pachetul de pe .122)"
else
  problema "comiterea $SI nu contine ${C122:0:10} (pachetul enigma2-hdsatelit de pe .122): imaginea ar fi mai veche decat receptorul"
fi

echo "=== 2. versiunea $HDS_VERSIUNE la comiterea imaginii"
AC=$("${GI[@]}" show "$SI:configure.ac" | grep -m1 '^AC_INIT')
echo "  hdsatelit-image configure.ac: $AC"
if echo "$AC" | grep -qF "[$HDS_VERSIUNE]"; then
  echo "  bun: AC_INIT $HDS_VERSIUNE"
elif [ "$HDS_VERSIUNE" = 0.6.0 ] && [ -n "$PETIC" ] && grep -q '^+AC_INIT(\[enigma2\],\[0\.6\.0\],' "$PETIC"; then
  echo "  PROBA: AC_INIT 0.6.0 vine din petic ($(basename "$PETIC")), nu din comitere"
else
  problema "AC_INIT nu e $HDS_VERSIUNE (/etc/image-version ar iesi cu alta versiune)"
fi
# lotul imagine-060-v10: la V10 (model-060.sh: HDS_ACTUALIZARE) codul si skinul sunt chiar cele ale unei actualizari
# publicate (feed-060/actualizare-<N>/stare.json): --imagine = sursa.hdsatelit-image a ei, iar skinul de la --unelte
# acelasi, fisier cu fisier, cu cel de la sursa.hdsatelit-unelte a ei (altfel un skin mai nou, comis intre timp, ar intra
# cu codul vechi). Fara petic (petic = cod necomis).
declare -A ACT_PR=()
# lotul imagine-060-sf8008m: SKIN_ACT = comiterea al carei skin intra in imagine cand skinul de la --unelte e altul decat
# al actualizarii (o comitere a lotului facuta dupa o schimbare de skin a lotului urmator); gol = skinul de la --unelte
SKIN_ACT=
if [ -n "$HDS_ACTUALIZARE" ]; then
  [ -z "$PETIC" ] || problema "la $HDS_MODEL nu se pune petic: codul e al actualizarii $HDS_ACTUALIZARE"
  STA=${HDS_FEED_060:-$HDS_RADACINA/copii-receptor-161/feed-060}/actualizare-$HDS_ACTUALIZARE/stare.json
  if [ ! -f "$STA" ]; then
    problema "lipseste $STA (actualizarea $HDS_ACTUALIZARE a versiunii $HDS_VERSIUNE)"
  else
    read -r AV AI AU < <(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); s=d.get("sursa") or {}; print(d.get("versiune",""), s.get("hdsatelit-image",""), s.get("hdsatelit-unelte",""))' "$STA")
    echo "  actualizarea $HDS_ACTUALIZARE: versiunea $AV, imaginea ${AI:0:10}, uneltele ${AU:0:10} ($STA)"
    # lotul imagine-060-sf8008: pachetele de sistem ale actualizarii (altele decat enigma2-hdsatelit si skinul; 0.6.7:
    # hds-navigator 0.7.0-r3, hdsatelit-watchdog 0.1.0-r8), cu PR-ul lor: retetele lor vin din stratul actualizarii
    # ($AU) si au acolo versiunea pachetului publicat, nu pe cea a lui 0.6.0 de pe .122 (verificarile de mai jos)
    while read -r ap apr; do
      [ -n "$ap" ] && ACT_PR[$ap]=$apr && echo "  pachetul de sistem al actualizarii $HDS_ACTUALIZARE: $ap PR $apr"
    done < <(python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))
for p in d.get("pachete") or []:
    if p.get("nume") not in ("enigma2-hdsatelit", "hdsatelit-skin") and "-r" in p.get("versiune", ""):
        print(p["nume"], "r" + p["versiune"].rsplit("-r", 1)[1].split(".")[0])' "$STA")
    # o13 (model-060.sh): stratul actualizarii 12 (0.6.12) sub codul 0.6.13; altfel actualizarea e chiar versiunea imaginii
    [ "$AV" = "${HDS_VERSIUNE_ACTUALIZARE:-$HDS_VERSIUNE}" ] || problema "actualizarea $HDS_ACTUALIZARE e $AV, nu ${HDS_VERSIUNE_ACTUALIZARE:-$HDS_VERSIUNE}"
    if [ -n "${HDS_REVIZIE:-}" ]; then
      # HDS_REVIZIE (r1): codul actualizarii plus comiterile reviziei (--imagine e urmasul comiterii actualizarii); chiar
      # comiterea actualizarii e primita numai ca o constructie de incalzire a dosarelor reviziei, fara reparatii
      if [ "$AI" = "$SI" ]; then
        echo "  revizia $HDS_REVIZIE: --imagine e chiar comiterea actualizarii $HDS_ACTUALIZARE (incalzire: fara reparatiile reviziei)"
      elif "${GI[@]}" merge-base --is-ancestor "$AI" "$SI" 2>/dev/null; then
        echo "  revizia $HDS_REVIZIE: --imagine vine dupa comiterea actualizarii $HDS_ACTUALIZARE (${AI:0:10}), $("${GI[@]}" rev-list --count "$AI..$SI") comiteri in plus"
      else
        problema "--imagine $SI nu vine dupa comiterea actualizarii $HDS_ACTUALIZARE ($AI) (revizia $HDS_REVIZIE)"
      fi
    else
      [ "$AI" = "$SI" ] || problema "--imagine $SI nu e comiterea actualizarii $HDS_ACTUALIZARE ($AI)"
    fi
    if "${GU[@]}" rev-parse --verify --quiet "$AU^{commit}" >/dev/null; then
      if "${GU[@]}" diff --quiet "$AU" "$SU" -- receptor/skin/src/usr; then
        echo "  bun: skinul de la $SU = cel al actualizarii (${AU:0:10})"
      else
        # lotul imagine-060-sf8008m: skinul de la $SU e mai nou (alt lot l-a schimbat dupa actualizare); imaginea modelului
        # ia skinul actualizarii, de la $AU (randul "skinul:" din SURSA-060.txt, citit de toata-constructia-060.sh,
        # construieste-060.sh, oe-060.sh, pregateste-imagine-060.sh si verifica_cve.py), nu pe cel de la $SU
        SKIN_ACT=$("${GU[@]}" rev-parse "$AU^{commit}")
        echo "  skinul de la $SU difera de cel al actualizarii $HDS_ACTUALIZARE ($("${GU[@]}" diff --name-only "$AU" "$SU" -- receptor/skin/src/usr | head -5 | tr '\n' ' ')): intra skinul actualizarii, de la ${SKIN_ACT:0:10}"
      fi
    else
      problema "comiterea uneltelor actualizarii ($AU) nu exista"
    fi
  fi
fi

echo "=== 3. stratul"
if [ "$USCAT" = 1 ]; then
  T=$HDS_RADACINA/tools/tmp/meta-local-060$HDS_SUF-uscat
  echo "  MOD USCAT: scriu numai in $T; nimic in ~/oe"
else
  [ -e "$FINAL" ] && { echo "OPRIT: $FINAL exista deja; nu scriu peste el"; exit 1; }
  T=$FINAL.partial
fi
rm -rf "$T"; mkdir -p "$T"
# lotul imagine-060-v10: la un model legat de o actualizare publicata (V10: HDS_ACTUALIZARE), stratul e cel al
# actualizarii (comiterea uneltelor din stare.json-ul ei, $AU: aceleasi retete de sistem ca pe un V20 la acea versiune),
# iar peste el vin NUMAI fisierele modelului, din lista oe-build/strat-<model>.txt (de la <sha-unelte>; la proba, din
# arborele de lucru). Asa schimbarile de strat ale versiunilor urmatoare (de pilda retetele de sistem ale lui 0.6.7)
# nu intra in imaginea modelului inainte de vreme, iar fisierele modelului vin din comiterea data.
SB=$SU; LISTA_REL=
if [ -n "$HDS_ACTUALIZARE" ] && [ -n "${AU:-}" ]; then
  SB=$AU; LISTA_REL=receptor/imagine-hdsatelit/oe-build/strat-$HDS_MODEL.txt
  # lotul bluetooth: HDS_STRAT_LISTA (numai la PROBA, cu --arbore) = alta lista de fisiere ale modelului, de la radacina
  # depozitului (de pilda lucru-sesiune/.../bluetooth/cai-strat-bt.txt: lista modelului + fisierele lotului), ca o
  # proba a unui lot sa nu schimbe lista comuna a modelului (strat-<model>.txt e comparata de testele altor modele)
  if [ -n "${HDS_STRAT_LISTA:-}" ]; then
    [ "$ARBORE" = 1 ] || { echo "OPRIT: HDS_STRAT_LISTA merge numai cu --arbore (proba)"; exit 2; }
    LISTA_REL=$HDS_STRAT_LISTA
  fi
fi
N=$("${GU[@]}" ls-tree -r --name-only "$SB" -- "$PM" | wc -l)
"${GU[@]}" archive --format=tar "$SB" -- "$PM" | tar -x -C "$T" --strip-components=4
echo "  din git, la $SB"
if [ -n "$LISTA_REL" ]; then
  if [ "$ARBORE" = 1 ]; then LISTA_TXT=$(cat "$RU/$LISTA_REL" 2>/dev/null)
  else LISTA_TXT=$("${GU[@]}" show "$SU:$LISTA_REL" 2>/dev/null); fi
  [ -n "$LISTA_TXT" ] || problema "lipseste lista fisierelor modelului $LISTA_REL ($( [ "$ARBORE" = 1 ] && echo arborele || echo "$SU"))"
  ns=0; nn=0; nd=0
  while IFS= read -r f; do
    case "$f" in ''|'#'*) continue ;; "$PM"/*) ;; *) problema "lista $LISTA_REL: $f nu e in strat"; continue ;; esac
    r=${f#"$PM"/}
    era=0; [ -f "$T/$r" ] && era=1
    if [ "$ARBORE" = 1 ]; then
      if [ -f "$RU/$f" ]; then
        mkdir -p "$T/$(dirname "$r")"; cp -p "$RU/$f" "$T/$r"; grep -Iq . "$T/$r" && sed -i 's/\r$//' "$T/$r"; are_f=1
      else are_f=0; fi
    elif "${GU[@]}" cat-file -e "$SU:$f" 2>/dev/null; then
      mkdir -p "$T/$(dirname "$r")"; "${GU[@]}" show "$SU:$f" > "$T/$r"; are_f=1
    else are_f=0; fi
    if [ "$are_f" = 1 ]; then
      if [ "$era" = 1 ]; then ns=$((ns + 1)); else nn=$((nn + 1)); N=$((N + 1)); fi
      echo "    $HDS_MODEL: $r$( [ "$ARBORE" = 1 ] && echo ' (arbore)')"
    else
      [ "$era" = 1 ] && { rm -f "$T/$r"; nd=$((nd + 1)); N=$((N - 1)); }
      echo "    $HDS_MODEL, sters: $r"
    fi
  done <<< "$LISTA_TXT"
  echo "  $HDS_MODEL: stratul actualizarii $HDS_ACTUALIZARE (${SB:0:10}) + $ns schimbate, $nn noi, $nd sterse din $( [ "$ARBORE" = 1 ] && echo 'arborele de lucru (PROBA)' || echo "${SU:0:10}") ($LISTA_REL)"
elif [ "$ARBORE" = 1 ]; then
  # peste comiterea data: fisierele schimbate, noi (neignorate) si sterse din arborele de lucru, cu sfarsiturile de rand
  # puse cum le-ar comite git-ul de Windows (core.autocrlf=true: CRLF -> LF in fisierele text)
  GW=(git -c core.autocrlf=true -c safe.directory="$RU" -C "$RU")
  # HDS_ARBORE_NUMAI (lotul imagine-060-v10): un fisier cu caile (de la radacina depozitului, cate una pe rand) care se
  # iau din arborele de lucru; celelalte fisiere schimbate raman ca la <sha-unelte> (alte sesiuni lucreaza in acelasi
  # arbore, iar schimbarile lor necomise nu au voie in proba altui lot)
  NUMAI=${HDS_ARBORE_NUMAI:-}
  # lotul imagine-060-sf8008: cu HDS_ARBORE_NUMAI se iau din arbore EXACT caile din lista (si cand sunt deja comise si
  # neschimbate fata de HEAD-ul arborelui: o proba cu o comitere mai veche, de pilda stratul constructiilor 0.6.0,
  # trebuie sa primeasca si fisierele loturilor comise intre timp); fara lista, fisierele schimbate, noi si sterse
  cai_arbore() {
    if [ -n "$NUMAI" ]; then grep "^$PM/" "$NUMAI" | sed 's/\r$//' | tr '\n' '\0'
    else "${GW[@]}" ls-files -z -m -o -d --exclude-standard -- "$PM"; fi
  }
  [ -z "$NUMAI" ] || [ -f "$NUMAI" ] || { echo "OPRIT: HDS_ARBORE_NUMAI=$NUMAI nu exista"; exit 1; }
  [ -n "$NUMAI" ] && echo "  PROBA: din arborele de lucru numai caile din $NUMAI ($(grep -c . "$NUMAI"))"
  ns=0; nn=0; nd=0
  while IFS= read -r -d '' f; do
    case "$f" in *.pyc|*/__pycache__/*) continue ;; esac
    if [ -n "$NUMAI" ] && ! grep -qxF "$f" "$NUMAI"; then echo "    arbore, lasat (alt lot): ${f#"$PM"/}"; continue; fi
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
  done < <(cai_arbore | sort -zu)
  echo "  PROBA: din arborele de lucru $ns schimbate, $nn noi, $nd sterse (peste $SU)"
fi
# revizia r4: retetele noi ale stratului actualizarii 11 pe care imaginea nu le instaleaza (hds-blindscan,
# hdsatelit-ajutor, hdsatelit-probe: nicio alta reteta a stratului nu le numeste) nu intra in stratul modelului;
# hdsatelit-probe nu are in git datele (files/index.json), deci bitbake s-ar opri chiar la citirea retetelor
if [[ "${HDS_REVIZIE:-}" =~ ^(r[45]|o13|diag)$ ]]; then
  for r_ in hds-blindscan hdsatelit-ajutor hdsatelit-probe; do
    [ -d "$T/recipes-local/$r_" ] || continue
    if grep -rlw --exclude-dir="$r_" -- "$r_" "$T/recipes-local" "$T/conf" "$T/classes" 2>/dev/null | grep -q .; then
      problema "revizia r4: reteta $r_ e numita de alt fisier al stratului; nu o scot"; continue
    fi
    n_=$(find "$T/recipes-local/$r_" -type f | wc -l)
    rm -rf "$T/recipes-local/$r_"; N=$((N - n_))
    echo "  revizia r4: scoasa recipes-local/$r_ ($n_ fisiere): reteta nefolosita de imagine"
  done
fi
F=$(find "$T" -type f | wc -l)
echo "  $N fisiere in sursa, $F scoase in $T"
[ "$F" -eq "$N" ] || problema "numarul de fisiere difera ($N in sursa, $F scoase)"

echo "=== 3b. AMANATE: schimbarile stratului care nu intra in 0.6.0 (scoase numai din copia din WSL)"
# un rand: comiterea amanata|fisierul din strat|motivul. Fisierul ia continutul de la comiterea uneltelor 0.5.0 ($SU50),
# cu versiunea 0.6.0 pusa la loc (DISTRO_VERSION, PV ale imaginii), sau se sterge daca atunci nu exista. Randurile
# scoase trebuie sa fie exact dintre cele aduse de comiterea amanata, iar cele puse inapoi dintre cele scoase de ea.
AMANATE=(
  "ab5e7b74b578751ca6c4e755d6c032d18dffa8b3|recipes-local/glibc/glibc_2.42.bbappend|glibc 2.42 la 8a2ca6bb cu lista CVE: ar reface toate retetele la constructie si e neprobat pe receptor; intra in imaginea urmatoare (bibliotecile la ultima versiune, OE-A 6.0)"
  "ab5e7b74b578751ca6c4e755d6c032d18dffa8b3|conf/distro/hdsatelit.conf|SRCREV_glibc (acelasi lot glibc; fara el bbappend-ul nu are sens, iar singur ar schimba glibc)"
  "e7a14a8ce5192d429900b17901fc139d5e2a9920|recipes-local/images/hdsatelit-image.bb|HDS_MODEL_UPD_PATH, paza caii si randul upd_path= din marcajul de model: enigma2.sh il scrie la pornire in /proc/stb/info/upd_path inainte de showiframe (cale de cod noua, neprobata pe .122)"
)
NAMANAT=0; NSTERSE=0
for a in "${AMANATE[@]}"; do
  ca=${a%%|*}; rest=${a#*|}; fa=${rest%%|*}; ma=${rest#*|}
  ca=$("${GU[@]}" rev-parse --verify --quiet "$ca^{commit}") || { problema "AMANAT: comiterea ${ca:0:8} nu exista"; continue; }
  if ! "${GU[@]}" merge-base --is-ancestor "$ca" "$SU"; then
    echo "  ${ca:0:8} nu e in $SU: nimic de amanat pentru $fa"; continue
  fi
  if [ "$fa" = recipes-local/images/hdsatelit-image.bb ] && grep -q 'hdsatelit-modele' "$T/$fa"      && ! grep -q '^HDS_MODEL_UPD_PATH = ' "$T/$fa"; then
    echo "  ${ca:0:8} $fa: reteta citeste regulile din hdsatelit-modele/ (lotul imagine-060-v30); upd_path pe V20 e amanat in date (pasul de mai jos)"
    continue
  fi
  NAMANAT=$((NAMANAT + 1))
  BAZA_T=$(mktemp); CA_P=$(mktemp)
  if "${GU[@]}" cat-file -e "$SU50:$PM/$fa" 2>/dev/null; then
    "${GU[@]}" show "$SU50:$PM/$fa" | sed -e 's/^DISTRO_VERSION = "0\.5\.0"$/DISTRO_VERSION = "0.6.0"/' -e 's/^PV = "0\.5\.0"$/PV = "0.6.0"/' > "$BAZA_T"
    e_baza=1
  else
    e_baza=0
  fi
  "${GU[@]}" show --format= "$ca" -- "$PM/$fa" > "$CA_P"
  # randurile scoase din copie (in copie, nu in baza) trebuie sa fie aduse de comiterea amanata; cele puse inapoi (in
  # baza, nu in copie) scoase de ea; fiecare rand o singura data (numarate)
  if python3 - "$T/$fa" "$BAZA_T" "$CA_P" "$e_baza" <<'PY'
import sys, collections, difflib
copie, baza, petic, e_baza = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] == '1'
c = open(copie, encoding='utf-8', errors='replace').read().splitlines()
b = open(baza, encoding='utf-8', errors='replace').read().splitlines() if e_baza else []
adus = collections.Counter(); scos = collections.Counter()
for l in open(petic, encoding='utf-8', errors='replace').read().splitlines():
    if l.startswith('+') and not l.startswith('+++'):
        adus[l[1:]] += 1
    elif l.startswith('-') and not l.startswith('---'):
        scos[l[1:]] += 1
plec = collections.Counter(); vin = collections.Counter()
for l in difflib.ndiff(c, b):
    if l.startswith('- '):
        plec[l[2:]] += 1
    elif l.startswith('+ '):
        vin[l[2:]] += 1
rau = 0
for l, k in plec.items():
    if adus[l] < k:
        print('    NEASTEPTAT, ar pleca un rand pe care comiterea amanata nu l-a adus: %r' % l[:150]); rau += 1
for l, k in vin.items():
    if scos[l] < k:
        print('    NEASTEPTAT, ar veni inapoi un rand pe care comiterea amanata nu l-a scos: %r' % l[:150]); rau += 1
print('    %d randuri scoase, %d puse inapoi%s' % (sum(plec.values()), sum(vin.values()), '' if rau else ', toate ale comiterii amanate'))
sys.exit(1 if rau else 0)
PY
  then
    if [ "$e_baza" = 1 ]; then
      cp "$BAZA_T" "$T/$fa"; echo "  AMANAT ${ca:0:8} $fa: continutul de la ${SU50:0:8} (cu versiunea 0.6.0); $ma"
    else
      rm -f "$T/$fa"; rmdir -p "$(dirname "$T/$fa")" 2>/dev/null; NSTERSE=$((NSTERSE + 1))
      echo "  AMANAT ${ca:0:8} $fa: scos (nu exista la ${SU50:0:8}); $ma"
    fi
  else
    problema "AMANAT ${ca:0:8} $fa: copia are si alte schimbari decat cele ale comiterii amanate (vezi mai sus)"
  fi
  rm -f "$BAZA_T" "$CA_P"
done
N=$((N - NSTERSE))
# verificarea care cade daca schimbarile amanate raman in copie
[ -e "$T/recipes-local/glibc" ] && problema "AMANAT: recipes-local/glibc a ramas in copie"
grep -q 'SRCREV_glibc' "$T/conf/distro/hdsatelit.conf" && problema "AMANAT: SRCREV_glibc a ramas in conf/distro/hdsatelit.conf"
grep -rqE 'SRCREV_glibc|CVE_STATUS_STABLE_BACKPORTS' "$T/conf" "$T/recipes-local" "$T/classes" && problema "AMANAT: SRCREV_glibc sau lista CVE a lui glibc a ramas in copie"
if grep -q 'hdsatelit-modele' "$T/recipes-local/images/hdsatelit-image.bb" && ! grep -q '^HDS_MODEL_UPD_PATH = ' "$T/recipes-local/images/hdsatelit-image.bb"; then
  # reteta pe model: V20 fara upd_path (amanat in date), fara confirmat=nu; V30 cu upd_path si confirmat=nu
  RM=$T/recipes-local/images/hdsatelit-modele
  [ -f "$RM/viper4kv20" ] || problema "hdsatelit-modele/viper4kv20 lipseste (reteta nu ar avea reguli pentru V20)"
  grep -q '^upd_path=' "$RM/viper4kv20" 2>/dev/null && problema "AMANAT: upd_path= a ramas in hdsatelit-modele/viper4kv20"
  grep -q '^confirmat=' "$RM/viper4kv20" 2>/dev/null && problema "hdsatelit-modele/viper4kv20 are confirmat= (V20 e confirmat)"
  if [ "$HDS_MODEL" != viper4kv20 ]; then
    [ -f "$RM/$HDS_MODEL" ] || problema "hdsatelit-modele/$HDS_MODEL lipseste"
    grep -qx 'confirmat=nu' "$RM/$HDS_MODEL" 2>/dev/null || problema "hdsatelit-modele/$HDS_MODEL fara confirmat=nu (model neprobat pe aparat)"
    if [ "$HDS_MODEL" = viper4k ] || [ "$HDS_MODEL" = sf8008 ] || [ "$HDS_MODEL" = sf8008m ]; then
      # V10, SF8008 si SF8008 MINI (loturile imagine-060-sf8008 si -sf8008m): driverul nu are /proc/stb/info/upd_path si recuperarea nu e
      # Maintenance Mode: fara upd_path; nucleul si sistemul in linuxkernel1 si userdata (garda de la 0.6.3 citeste numele
      # din reguli)
      grep -q '^upd_path=' "$RM/$HDS_MODEL" 2>/dev/null && problema "hdsatelit-modele/$HDS_MODEL are upd_path= (driverul nu are nodul)"
      grep -qx 'kernel_name=linuxkernel1' "$RM/$HDS_MODEL" 2>/dev/null || problema "hdsatelit-modele/$HDS_MODEL fara kernel_name=linuxkernel1"
      grep -qx 'rootfs_name=userdata' "$RM/$HDS_MODEL" 2>/dev/null || problema "hdsatelit-modele/$HDS_MODEL fara rootfs_name=userdata"
    else
      grep -q '^upd_path=/' "$RM/$HDS_MODEL" 2>/dev/null || problema "hdsatelit-modele/$HDS_MODEL fara upd_path= (eticheta ar ramane cu UPD_PATH gol)"
    fi
  fi
  echo "  reguli pe model: $(cd "$RM" && ls | tr '
' ' ')(V20 fara upd_path: amanat in date)"
else
  grep -qiE 'upd_path' "$T/recipes-local/images/hdsatelit-image.bb" && problema "AMANAT: upd_path a ramas in hdsatelit-image.bb"
fi
echo "  amanate: $NAMANAT fisiere ($NSTERSE scoase)"
F=$(find "$T" -type f | wc -l)
[ "$F" -eq "$N" ] || problema "dupa AMANATE numarul de fisiere difera ($N asteptate, $F in copie)"
PVE=$(grep -m1 '^PV ' "$T/recipes-local/enigma2-hdsatelit/enigma2-hdsatelit.bb")
PVI=$(grep -m1 '^PV ' "$T/recipes-local/images/hdsatelit-image.bb")
DV=$(grep -m1 '^DISTRO_VERSION ' "$T/conf/distro/hdsatelit.conf")
echo "  enigma2-hdsatelit.bb: $PVE"; echo "  hdsatelit-image.bb:   $PVI"; echo "  hdsatelit.conf:       $DV"
[ "$PVE" = 'PV = "0.6.0+git${SRCPV}"' ] || problema "PV din enigma2-hdsatelit.bb nu e 0.6.0+git\${SRCPV}"
[ "$PVI" = 'PV = "0.6.0"' ] || problema "PV din hdsatelit-image.bb nu e 0.6.0"
[ "$(grep -c '^PV = ' "$T/recipes-local/images/hdsatelit-image.bb")" = 1 ] || problema "hdsatelit-image.bb nu are exact un rand PV"
[ "$DV" = 'DISTRO_VERSION = "0.6.0"' ] || problema "DISTRO_VERSION nu e 0.6.0 (zip-ul si imageversion ar spune alta versiune)"
# lotul imagine-060-v10: alt model cu alta versiune (V10: 0.6.6, versiunea codului si a skinului de mai sus): numai in
# copia din WSL, ca SRCREV, cele trei randuri cu 0.6.0 devin versiunea modelului; nimic altceva din ele
if [ "$HDS_VERSIUNE" != 0.6.0 ]; then
  for pv in "recipes-local/enigma2-hdsatelit/enigma2-hdsatelit.bb|PV = \"0.6.0+git\${SRCPV}\"|PV = \"$HDS_VERSIUNE+git\${SRCPV}\"" \
            "recipes-local/images/hdsatelit-image.bb|PV = \"0.6.0\"|PV = \"$HDS_VERSIUNE\"" \
            "conf/distro/hdsatelit.conf|DISTRO_VERSION = \"0.6.0\"|DISTRO_VERSION = \"$HDS_VERSIUNE\""; do
    pf=${pv%%|*}; rest=${pv#*|}; vechi=${rest%%|*}; nou=${rest#*|}
    if [ "$(grep -cxF "$vechi" "$T/$pf")" = 1 ]; then
      cp "$T/$pf" "$T/$pf.inainte"
      awk -v v="$vechi" -v n="$nou" '$0 == v { print n; next } { print }' "$T/$pf.inainte" > "$T/$pf"
      d=$(diff "$T/$pf.inainte" "$T/$pf" | grep -c '^[<>]')
      rm -f "$T/$pf.inainte"
      [ "$d" = 2 ] && [ "$(grep -cxF "$nou" "$T/$pf")" = 1 ] && echo "  $HDS_MODEL: $pf: $nou (numai in copia din WSL)" \
        || problema "$pf: schimbarea versiunii in $HDS_VERSIUNE nu a iesit un singur rand"
    else
      problema "$pf nu are exact un rand: $vechi"
    fi
  done
fi

echo "=== 4. reteta enigma2-hdsatelit.bb: ramura si comiterea fixate"
RB=$T/recipes-local/enigma2-hdsatelit/enigma2-hdsatelit.bb
L1='SRC_URI = "git:///hds/hdsatelit-image;protocol=file;branch=main"'
L2='SRCREV = "${AUTOREV}"'
c1=$(grep -cxF "$L1" "$RB"); c2=$(grep -cxF "$L2" "$RB")
if [ "$c1" != 1 ] || [ "$c2" != 1 ]; then
  problema "in reteta, SRC_URI cu branch=main apare de $c1 ori si SRCREV=AUTOREV de $c2 ori (astept 1 si 1)"
else
  awk -v l1="$L1" -v l2="$L2" -v r="$RAMURA" -v s="$SI" -v su="$SU" '
    $0 == l1 { print "# meta-local-060 (constructia 0.6.0): ramura si comiterea FIXATE, numai in WSL, nu se comite;"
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
    echo "# PROBA (pregateste-meta-local-060.sh --petic, numai in copia din WSL, nu se comite): peticul de mai jos se pune"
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

echo "=== 5. fisierele urmarite de depozitul openATV (din git-ul lui, ca in 0.1.4-0.5.0)"
mapfile -t OA < <(git -C "$OA_GIT" ls-files meta-local | sed 's#^meta-local/##')
[ ${#OA[@]} -gt 0 ] || problema "depozitul openATV nu urmareste niciun fisier din meta-local"
for f in "${OA[@]}"; do
  if [ -e "$T/$f" ]; then echo "  exista deja in strat: $f"; continue; fi
  mkdir -p "$T/$(dirname "$f")"
  git -C "$OA_GIT" show "HEAD:meta-local/$f" > "$T/$f" || problema "nu pot lua $f din git-ul openATV"
  if cmp -s "$T/$f" "$REF/$f"; then echo "  din git-ul openATV: $f (= meta-local-050)"
  else problema "$f din git-ul openATV difera de copia din meta-local-050"; fi
done

echo "=== 6. tabelul md5 fata de $REF"
lista() { ( cd "$1" && find . -path '*/__pycache__' -prune -o -type f ! -name '*.pyc' -print | sed 's#^\./##' | sort ); }
declare -A MN=() MV=() GITSCH=()
while read -r m p; do MN[$p]=$m; done < <(cd "$T" && lista . | tr '\n' '\0' | xargs -0 md5sum)
while read -r m p; do MV[$p]=$m; done < <(cd "$REF" && lista . | tr '\n' '\0' | xargs -0 md5sum)
if [ -n "$LISTA_REL" ]; then
  # stratul actualizarii plus fisierele modelului: ce s-a schimbat in git pana la ea si fisierele din lista
  while IFS= read -r p; do GITSCH[${p#"$PM"/}]=1; done < <("${GU[@]}" diff --name-only "$SU50" "$SB" -- "$PM"; printf '%s\n' "$LISTA_TXT" | grep "^$PM/")
  echo "  schimbate in git intre $SU50 si ${SB:0:10} plus lista modelului: ${#GITSCH[@]}"
elif [ "$ARBORE" = 1 ]; then
  # arborele de lucru fata de comiterea 0.5.0: cele schimbate (urmarite) si cele noi neignorate
  GW=(git -c core.autocrlf=true -c safe.directory="$RU" -C "$RU")
  if [ -n "${HDS_ARBORE_NUMAI:-}" ]; then
    # numai ce s-a schimbat in git pana la <sha-unelte> si caile date (celelalte raman ca la <sha-unelte>)
    while IFS= read -r p; do GITSCH[${p#"$PM"/}]=1; done < <("${GU[@]}" diff --name-only "$SU50" "$SU" -- "$PM"; grep "^$PM/" "$HDS_ARBORE_NUMAI")
  else
    while IFS= read -r p; do GITSCH[${p#"$PM"/}]=1; done < <("${GW[@]}" diff --name-only "$SU50" -- "$PM"; "${GW[@]}" ls-files -o --exclude-standard -- "$PM")
  fi
  echo "  schimbate intre $SU50 si arborele de lucru: ${#GITSCH[@]}"
else
  while IFS= read -r p; do GITSCH[${p#"$PM"/}]=1; done < <("${GU[@]}" diff --name-only "$SU50" "$SU" -- "$PM")
  echo "  schimbate in git intre $SU50 si $SU: ${#GITSCH[@]}"
fi
# peticul de proba sta numai in copia din WSL
[ -n "$PETIC" ] && GITSCH[recipes-local/enigma2-hdsatelit/files/$(basename "$PETIC")]=1
printf '%s\n' "${!GITSCH[@]}" | sort | sed 's/^/    /'
TAB=$T/TABEL-MD5-060.txt
declare -A NR
{
  printf '%-78s %-8s %-8s %-11s %s\n' "fisier" "060" "050" "stare" "verdict"
  while IFS= read -r p; do
    a=${MN[$p]:-}; b=${MV[$p]:-}
    if [ -n "$a" ] && [ -n "$b" ]; then [ "$a" = "$b" ] && s=egal || s=diferit
    elif [ -n "$a" ]; then s=numai-060; else s=numai-050; fi
    case "$s:$p" in
      egal:*) v=bun ;;
      numai-050:SURSA-050.txt|numai-050:TABEL-MD5-050.txt) v=bun ;;
      *) if [ -n "${GITSCH[$p]:-}" ]; then v=bun; else v=NEASTEPTAT; fi ;;
    esac
    NR[$v]=$(( ${NR[$v]:-0} + 1 ))
    printf '%-78s %-8s %-8s %-11s %s\n' "$p" "${a:0:8}" "${b:0:8}" "$s" "$v"
  done < <( (printf '%s\n' "${!MN[@]}"; printf '%s\n' "${!MV[@]}") | sort -u )
} > "$TAB"
for s in egal diferit numai-060 numai-050; do
  echo "  $s: $(awk -v s="$s" 'NR>1 && $(NF-1)==s' "$TAB" | wc -l)"
done
grep ' NEASTEPTAT$' "$TAB" | sed 's/^/  /'
echo "  (tot tabelul: $TAB)"
for v in "${!NR[@]}"; do echo "  $v: ${NR[$v]}"; done
grep -q ' NEASTEPTAT$' "$TAB" && problema "fisiere cu diferente neasteptate fata de meta-local-050 (vezi tabelul)"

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
# revizia r4: hdsatelit-ssh e pachet de sistem al actualizarii 11 (r2: comanda pune pentru parola aleasa); PR-ul ei
SSH_PR=${ACT_PR[hdsatelit-ssh]:-r1}
are "$SB" "^PR = \"$SSH_PR\"\$" "hdsatelit-ssh: PR $SSH_PR (r1: hds-ssh-parola schimbat la 0.1.7$( [ "$SSH_PR" != r1 ] && echo "; $SSH_PR al actualizarii $HDS_ACTUALIZARE"))"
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
# 0.6.0: reperul e stratul 0.5.0 (meta-local-050), iar hdsatelit-base nu s-a schimbat de atunci (lista de mai sus e a
# lui 0.5.0 fata de 0.4.0): nimic adaugat, nimic scos.
ADD_ASTEPTAT=""
# revizia r4 (V10, SF8008, MINI din 0.6.11): serverul FTP (vsftpd, lotul acces-ftp) e in hdsatelit-base.bb al stratului
# actualizarii 11; actualizarea din meniu nu-l poate aduce (pachet nou), imaginea intreaga da
[[ "${HDS_REVIZIE:-}" =~ ^(r[45]|o13|diag)$ ]] && ADD_ASTEPTAT="vsftpd"
echo "  hdsatelit-base.bb fata de 0.5.0: adaugate: [$(echo $ADD)] (asteptat: [$ADD_ASTEPTAT]); scoase: [$(echo $DEL)]"
[ "$(printf '%s
' $ADD | LC_ALL=C sort | tr '
' ' ')" = "$(printf '%s
' $ADD_ASTEPTAT | LC_ALL=C sort | tr '
' ' ')" ] || problema "hdsatelit-base.bb adauga fata de 0.5.0 altceva decat [$ADD_ASTEPTAT]: [$(echo $ADD)]"
[ -n "$DEL" ] && problema "hdsatelit-base.bb scoate pachete fata de 0.5.0: $(echo $DEL)"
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
# lotul imagine-060-v40: si pe tipul de imagine al masinii u571 (V40), altfel zip-ul ar iesi fara marcaj
are "$IB" '^IMAGE_CMD:dinobotemmc:append = " hds_marcaj_model_zip; "$' "imaginea: marcajul de model in zip si pe dinobotemmc (u571)"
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
# 0.6.0: reteta ffmpeg_8.0.3.bb (copia retetei OE, securitate-0503, pe .122 din 0.5.3) are definitia optiunii
# PACKAGECONFIG[fdk-aac] (oprita: nu e in PACKAGECONFIG, iar bbappend-ul nostru pune --disable-nonfree si opreste
# constructia la orice licenta nonfree): numai acel rand are voie; orice alt rand cu faad sau fdk-aac cade
FDK_DEF='^PACKAGECONFIG\[fdk-aac\] = "--enable-libfdk-aac --enable-nonfree,--disable-libfdk-aac,fdk-aac"$'
fr=$(grep -rlE 'faad|fdk-aac' "$T" --include='*.bb' --include='*.bbappend' --include='*.conf' --include='*.inc' | while read -r x; do
  grep -iE 'faad|fdk-aac' "$x" | grep -vE "$FDK_DEF" | grep -q . && echo "$x"; done | wc -l)
grep -rqiE '^[^#]*PACKAGECONFIG[^[]*(\+=|:append|=).*fdk-aac' "$T/recipes-local/ffmpeg" && problema "ffmpeg: fdk-aac pus in PACKAGECONFIG"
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
# r5: maparea esuata a lui showiframe; r6 (lotul cod-0425): firul de redare care se trezeste nu mai e socotit blocat;
# r7 (0.6.0, lotul memorie-0509, venit pe .122 prin actualizarea 0.5.9): lipsa memoriei pozelor crezuta numai cu un canal
# pornit de 30 s, fara alarma falsa la trezirea din standby
# lotul imagine-060-sf8008: la un model legat de o actualizare care aduce paznicul (0.6.7: r8), PR-ul ei
WD_PR=${ACT_PR[hdsatelit-watchdog]:-r7}
are "$T/recipes-local/hdsatelit-watchdog/hdsatelit-watchdog.bb" "^PR = \"$WD_PR\"\$" "paznicul: $WD_PR (r5 maparea esuata a lui showiframe, r6 firul de redare, r7 memoria pozelor dupa standby$( [ "$WD_PR" != r7 ] && echo "; $WD_PR al actualizarii $HDS_ACTUALIZARE"))"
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
echo "  diferentele fata de 0.5.0 in retete si conf (diff -u, numai randurile schimbate, cel mult 30 pe fisier):"
for p in $(printf '%s\n' "${!GITSCH[@]}" | sort); do
  case "$p" in *.bb|*.bbappend|*.conf|*.bbclass|*.inc) ;; *) continue ;; esac
  if [ ! -f "$REF/$p" ] || [ ! -f "$T/$p" ]; then echo "    $(basename "$p"): numai intr-unul din straturi (nou sau scos)"; continue; fi
  diff -u "$REF/$p" "$T/$p" | sed -n '3,$p' | grep -E '^[-+]' | head -n 30 | cut -c1-150 | sed "s#^#    $(basename "$p"): #"
done
cr=$(grep -rlI $'\r' "$T" | sed "s#^$T/##" || true)
[ -n "$cr" ] && problema "fisiere text cu CR: $cr"
os=$(find "$T" -iname '*oscam*' | wc -l); [ "$os" = 0 ] && echo "  bun: 0 fisiere oscam" || problema "$os fisiere oscam in strat"
grep -rqE 'hdswebcontrol\.token *=' "$T" && problema "un jeton hdswebcontrol in strat"

# ---- 0.6.0: retetele de sistem venite pe .122 prin actualizarile 0.5.3-0.5.9 (--sistem), acum in imagine
echo "=== 7b. 0.6.0: retetele de sistem ale actualizarilor 0.5.x"
NB=$T/recipes-local/hds-navigator/hds-navigator.bb
# lotul imagine-060-sf8008: la un model legat de o actualizare care aduce navigatorul (0.6.7: r3), PR-ul ei
NAV_PR=${ACT_PR[hds-navigator]:-r2}
are "$NB" "^PR = \"$NAV_PR\"\$" "hds-navigator: PR $NAV_PR (r2: lotul hbbtv-20 si ard-0507, pe .122 din 0.5.4$( [ "$NAV_PR" != r2 ] && echo "; $NAV_PR al actualizarii $HDS_ACTUALIZARE"))"
for f in recipes-local/curl/curl_8.23.0.bb recipes-local/glib-2.0/glib-2.0_2.88.4.bb recipes-local/glib-2.0/glib-2.0-initial_2.88.4.bb \
         recipes-local/glib-2.0/glib.inc recipes-local/glib-2.0/files/CVE-2026-58016-1.patch recipes-local/glib-2.0/files/CVE-2026-58016-2.patch \
         recipes-local/gnutls/gnutls_3.8.13.bb recipes-local/libtasn1/libtasn1_4.21.0.bb recipes-local/ffmpeg/ffmpeg_8.0.3.bb \
         recipes-local/openssh/openssh_10.6p1.bb recipes-local/libsoup/libsoup_3.8.0.bb; do
  [ -f "$T/$f" ] && echo "  bun: exista $f" || problema "lipseste $f (pachetele de sistem din actualizarile 0.5.3-0.5.9)"
done
nf=$(grep -c '^CVE_STATUS\[CVE-2026-' "$T/recipes-local/libsoup/libsoup_3.8.0.bb")
[ "$nf" = 10 ] && echo "  bun: libsoup: cele 10 randuri CVE_STATUS (date pentru verificarea CVE, fara efect la rulare)" \
  || problema "libsoup: $nf randuri CVE_STATUS (astept 10)"
ncve=$(grep -o 'file://CVE-2026-[0-9_p]*\.patch' "$T/recipes-local/ffmpeg/ffmpeg_8.0.3.bb" | sort -u | wc -l)
nfis=$(find "$T/recipes-local/ffmpeg/ffmpeg" -name 'CVE-2026-*.patch' | wc -l)
[ "$ncve" -gt 0 ] && [ "$ncve" = "$nfis" ] && echo "  bun: ffmpeg 8.0.3: $ncve petice CVE in SRC_URI, toate in dosar" \
  || problema "ffmpeg 8.0.3: $ncve petice CVE in SRC_URI, $nfis in dosar"
# stratul de pe .122: fata de comiterea uneltelor actualizarii 9 (0.5.9, HDS_UNELTE_122), copia difera numai in
# versiunea 0.6.0, in schimbarile AMANATE, in comiterea fixata a retetei enigma2-hdsatelit (si peticul de proba) si in
# fisierele urmarite de depozitul openATV; orice alt fisier diferit ar aduce in imagine ceva ce nu ruleaza pe .122
U122=$("${GU[@]}" rev-parse --verify --quiet "${HDS_UNELTE_122:-ae221f4c02ee69109ed3b3ddc7ba8a79e324e4f8}^{commit}")
if [ -z "$U122" ]; then
  problema "comiterea uneltelor de pe .122 (HDS_UNELTE_122) nu exista"
else
  T122=$(mktemp -d)
  "${GU[@]}" archive --format=tar "$U122" -- "$PM" | tar -x -C "$T122" --strip-components=4
  ndif=0; nok=0
  while IFS= read -r p; do
    case "$p" in
      conf/distro/hdsatelit.conf|recipes-local/images/hdsatelit-image.bb|recipes-local/enigma2-hdsatelit/enigma2-hdsatelit.bb|\
      recipes-local/glibc/glibc_2.42.bbappend|recipes-local/enigma2-hdsatelit/files/*.patch|TABEL-MD5-060.txt|SURSA-060.txt) continue ;;
      # regulile pe model: date citite numai de reteta imaginii; pe V20 ies aceleasi randuri (pasul 3b le verifica)
      recipes-local/images/hdsatelit-modele/*) continue ;;
      # lotul imagine-060-v40: bbappend-urile masinii u571 (V40) nu se aplica pe u57 (pe V20 si V30 nu sunt citite de
      # nicio reteta din imagine); corpul lor e verificat mai jos fata de fratii u57
      recipes-local/dinobot-dvb-modules/dinobot-dvb-modules-u571.bbappend|recipes-local/dinobot-hihalt/dinobot-hihalt-u571.bbappend) continue ;;
      # lotul imagine-060-v10: bbappend-urile masinii viper4k (V10) nu se aplica pe u57 (pachetele amiko-* nu sunt in
      # imaginile V20 si V30); corpul lor e verificat mai jos (7d)
      recipes-local/amiko-partitions/amiko-partitions-viper4k.bbappend|recipes-local/amiko-tntfs/amiko-tntfs-3798mv200.bbappend) continue ;;
      # lotul imagine-060-sf8008: la fel bbappend-urile masinii sf8008 (pachetele octagon-*); corpul lor e verificat mai
      # jos (7e)
      recipes-local/octagon-partitions/octagon-partitions-sf8008.bbappend|recipes-local/octagon-tntfs/octagon-tntfs-3798mv200.bbappend) continue ;;
      # lotul imagine-060-sf8008m: la fel bbappend-ul masinii sf8008m; corpul lui e verificat mai jos (7f)
      recipes-local/octagon-partitions/octagon-partitions-sf8008m.bbappend) continue ;;
      # revizia r2 (echipa octagon-r1): bbappend-urile pachetelor octagon-reader-<masina>, octagon-dvb-modules-<masina>
      # si octagon-libreader-hisi3798mv200 (cu scriptul S05), numai pe masinile Octagon; verificate mai jos (7g)
      recipes-local/octagon-reader/*|recipes-local/octagon-dvb-modules/*|recipes-local/octagon-libreader/*) continue ;;
      # revizia r2: nucleul linux-octagon 4.4.35 al masinilor sf8008 si sf8008m (initramfs-ul nou si defconfig-ul lor);
      # verificat mai jos (7h)
      recipes-local/octagon-kernel/*) continue ;;
      # lotul imagine-060-sf8008: kernel-module-tun scos numai pe sf8008 (tun e in nucleul linux-octagon); verificat in 7e
      recipes-local/packagegroups/hdsatelit-base.bbappend) continue ;;
      # lotul wifi-sf8008: /etc/init.d/networking cu ifup -a in fundal, numai pe sf8008 si sf8008m (pe u57 reteta
      # init-ifupdown ramane neschimbata); verificat mai jos (7i)
      recipes-local/init-ifupdown/*) continue ;;
      # lotul wifi-sf8008: rt8188fu poarta driverele Wi-Fi noi spre receptoarele SF8008/MINI instalate (numai pe sf8008 si
      # sf8008m) si licentele firmware-urilor Wi-Fi in locul lui CLOSED (aceste retete nu sunt in imaginile V20/V30/V40);
      # verificate mai jos (7j)
      recipes-local/rt8188fu/*|recipes-local/firmware-mt7601u/*|recipes-local/firmware-rtl8192eu/*|      recipes-local/linux-firmware-8821cu/*|recipes-local/firmware-rtk8822cbtusb/*) continue ;;
      # lotul imagine-060-v10: sursa lui aio-grab si tuxbox-common fixata la comiterile din imaginea 0.6.0 (AUTOREV s-a
      # mutat dupa 24.10.2026); aceeasi sursa ca pe .122, verificata mai jos (7d)
      recipes-local/aio-grab/aio-grab.bbappend|recipes-local/tuxbox-common/tuxbox-common_%.bbappend) continue ;;
      # lotul imagine-060-v40: pachetele producatorului scrise cu ${MACHINE} in componente.json, inlocuit de
      # lista_licente.py cu masina (pe u57 aceleasi nume, deci aceeasi lista in imagine), si pachetul lipsa = eroare
      files/hds-licente/componente.json|files/hds-licente/lista_licente.py|classes/hds-licente.bbclass) continue ;;
    esac
    printf '%s\n' "${OA[@]}" | grep -qxF -- "$p" && continue
    # revizia r2 (echipa octagon-r1): hdsatelit-jurnal (urmarirea pornirii pe pornirile in dubiu) intra pe un model
    # legat de o actualizare numai prin lista lui (strat-<model>.txt); verificat mai jos (7g)
    case "$p" in recipes-local/hdsatelit-jurnal/*)
      if [ -n "$LISTA_REL" ] && printf '%s\n' "$LISTA_TXT" | grep -qxF -- "$PM/$p"; then
        echo "    $p: din lista modelului ($LISTA_REL)"; continue
      fi ;;
    esac
    # lotul imagine-060-sf8008: retetele pachetelor de sistem ale actualizarii modelului (ACT_PR, de pilda paznicul si
    # navigatorul la 0.6.7) vin din stratul ei ($AU), nu din cel de pe .122; trebuie sa fie exact cele de la $AU
    case "$p" in recipes-local/*/*) ar=${p#recipes-local/}; ar=${ar%%/*} ;; *) ar= ;; esac
    if [ -n "$ar" ] && [ -n "${ACT_PR[$ar]:-}" ]; then
      if [ -f "$T/$p" ] && "${GU[@]}" show "$AU:$PM/$p" 2>/dev/null | cmp -s - "$T/$p"; then
        echo "    $p: reteta pachetului de sistem $ar al actualizarii $HDS_ACTUALIZARE (= ${AU:0:10})"; continue
      fi
      ndif=$((ndif + 1)); problema "$p (pachetul de sistem $ar al actualizarii) nu e cel de la ${AU:0:10}"; continue
    fi
    # revizia r4: din stratul actualizarii 11 ($AU) vine si serverul FTP (recipes-local/vsftpd si randul vsftpd din
    # hdsatelit-base.bb, verificat mai sus); trebuie sa fie exact cele de la $AU (retetele nefolosite sunt scoase in 3)
    if [[ "${HDS_REVIZIE:-}" =~ ^(r[45]|o13|diag)$ ]] && [ -n "${AU:-}" ]; then
      case "$p" in recipes-local/vsftpd/*|recipes-local/packagegroups/hdsatelit-base.bb)
        if [ -f "$T/$p" ] && "${GU[@]}" show "$AU:$PM/$p" 2>/dev/null | cmp -s - "$T/$p"; then
          echo "    $p: din stratul actualizarii $HDS_ACTUALIZARE (revizia r4, = ${AU:0:10})"; continue
        fi
        ndif=$((ndif + 1)); problema "$p (revizia r4) nu e cel de la ${AU:0:10}"; continue ;;
      esac
    fi
    if [ -f "$T/$p" ] && [ -f "$T122/$p" ] && cmp -s "$T/$p" "$T122/$p"; then nok=$((nok + 1))
    else ndif=$((ndif + 1)); problema "stratul difera de cel de pe .122 (${U122:0:8}): $p"; fi
  done < <( (cd "$T" && find . -type f | sed 's#^\./##'; cd "$T122" && find . -type f | sed 's#^\./##') | sort -u)
  echo "  fata de stratul de pe .122 (${U122:0:8}): $nok fisiere egale, $ndif altfel (in afara versiunii, AMANATE, comiterii fixate si a celor openATV)"
  for p in conf/distro/hdsatelit.conf recipes-local/images/hdsatelit-image.bb; do
    diff "$T122/$p" "$T/$p" | grep -E '^[<>]' | cut -c1-140 | sed "s#^#    $(basename "$p") (${U122:0:8} < > 0.6.0): #" | head -20
  done
  rm -rf "$T122"
fi
grep -q 'meta-video' "$HOME/oe/build-enviroment/builds/hds060$HDS_SUF/$HDS_MASINA/conf/bblayers.conf" 2>/dev/null && problema "meta-video in bblayers.conf din hds060$HDS_SUF"
find "$T" -path '*meta-video*' | grep -q . && problema "fisiere meta-video in strat"

# ---- lotul imagine-060-v40: masina u571 (Amiko Viper 4K V40)
echo "=== 7c. masina u571 (V40): bbappend-urile, licentele pe masina, regulile"
# bbappend-urile u571 au acelasi corp ca fratii u57 (aceleasi pazele, aceleasi schimbari), afara de mesajele bbfatal
corp_bbappend() { grep -v '^[[:space:]]*#' "$1" | sed -E 's/bbfatal "[^"]*"/bbfatal/' | grep -v '^[[:space:]]*$'; }
for p in dinobot-dvb-modules/dinobot-dvb-modules dinobot-hihalt/dinobot-hihalt; do
  a57=$T/recipes-local/$p-u57.bbappend; a571=$T/recipes-local/$p-u571.bbappend
  if [ ! -f "$a571" ]; then
    problema "lipseste recipes-local/$p-u571.bbappend (V40: fara el pachetul u571 intra neschimbat)"
  elif [ ! -f "$a57" ]; then
    problema "lipseste recipes-local/$p-u57.bbappend"
  elif diff <(corp_bbappend "$a57") <(corp_bbappend "$a571") > /dev/null; then
    echo "  bun: $p-u571.bbappend are acelasi corp ca $p-u57.bbappend"
  else
    problema "$p-u571.bbappend s-a despartit de $p-u57.bbappend (alt corp, nu numai mesajele)"
  fi
done
# componente.json: pachetele producatorului Dinobot cu ${MACHINE} (12 intrari, numai pe u57 si u571: "masini"), cele
# Amiko numai pe viper4k (lotul imagine-060-v10), niciun nume de pachet cu masina scrisa de mana
if python3 - "$T/files/hds-licente/componente.json" <<'PYC'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
toate = d.get("componente", []) + d.get("liste", [])
din = [c for c in toate if (c.get("pachet") or "").startswith("dinobot-") and "${MACHINE}" in c["pachet"]]
am = [c for c in toate if (c.get("pachet") or "").startswith("amiko-")]
# lotul imagine-060-sf8008: intrarile Octagon (pachetele octagon-*) numai pe sf8008, cand sunt (un strat mai vechi nu le are)
oc = [c for c in toate if (c.get("pachet") or "").startswith("octagon-")]
cu = [c["pachet"] for c in din]
scrise = [c["pachet"] for c in toate if (c.get("pachet") or "").endswith(("-u57", "-u571", "-viper4k", "-sf8008", "-sf8008m"))]
straine = [c["nume"] for c in toate if c.get("masini") and c not in din and c not in am and c not in oc]
ok = (len(cu) == 12 and len(din) == 12 and not scrise and not straine
    and all(c.get("masini") == ["u57", "u571"] for c in din)
    and sorted(set(cu)) == ["dinobot-dvb-modules-${MACHINE}", "dinobot-hihalt-${MACHINE}", "dinobot-libs-${MACHINE}",
        "dinobot-showiframe-${MACHINE}"]
    and len(am) > 0 and all(c.get("masini") == ["viper4k"] for c in am)
    # lotul imagine-060-sf8008m: o intrare Octagon e a lui sf8008 sau a lui sf8008 si sf8008m (aceleasi retete)
    and all(c.get("masini") in (["sf8008"], ["sf8008", "sf8008m"]) for c in oc))
print("  componente.json: Dinobot %d (cu ${MACHINE} %d, masini u57 u571), Amiko %d (masini viper4k), Octagon %d (masini sf8008; %d si sf8008m), %d cu masina scrisa de mana"
    % (len(din), len(cu), len(am), len(oc), sum(1 for c in oc if "sf8008m" in c.get("masini")), len(scrise)))
sys.exit(0 if ok else 1)
PYC
then echo "  bun: licentele pe masina (componente.json)"
else problema "componente.json: pachetele producatorului nu sunt cum trebuie (Dinobot 12 cu \${MACHINE} pe u57/u571, Amiko pe viper4k, Octagon pe sf8008, fara masina scrisa de mana)"; fi
if [ "$HDS_MODEL" = sf8008 ]; then
  python3 -c 'import json,sys; d=json.load(open(sys.argv[1],encoding="utf-8")); sys.exit(0 if sum(1 for c in d["componente"] if "sf8008" in (c.get("masini") or []))>=14 else 1)' \
    "$T/files/hds-licente/componente.json" && echo "  bun: componente.json are intrarile Octagon (sf8008)" \
    || problema "componente.json fara intrarile Octagon pe sf8008 (licentele pachetelor producatorului)"
fi
if [ "$HDS_MODEL" = sf8008m ]; then
  python3 -c 'import json,sys; d=json.load(open(sys.argv[1],encoding="utf-8")); sys.exit(0 if sum(1 for c in d["componente"] if "sf8008m" in (c.get("masini") or []))>=13 else 1)' \
    "$T/files/hds-licente/componente.json" && echo "  bun: componente.json are intrarile Octagon (sf8008m)" \
    || problema "componente.json fara intrarile Octagon pe sf8008m (licentele pachetelor producatorului)"
fi
grep -q '^	masini = c.get("masini")$' "$T/files/hds-licente/lista_licente.py" && echo "  bun: lista_licente.py stie \"masini\"" \
  || problema "lista_licente.py nu stie campul masini din componente.json"
grep -q 'masina_oe=d.getVar("MACHINE")' "$T/classes/hds-licente.bbclass" && echo "  bun: hds-licente.bbclass da masina scriptului" \
  || problema "hds-licente.bbclass nu da masina (MACHINE) lui lista_licente.py"
grep -q '^SEMN_MASINA = "\${MACHINE}"$' "$T/files/hds-licente/lista_licente.py" && echo "  bun: lista_licente.py inlocuieste \${MACHINE}" \
  || problema "lista_licente.py nu inlocuieste \${MACHINE}"
if [ "$HDS_MODEL" = viper4kv40 ]; then
  RV=$T/recipes-local/images/hdsatelit-modele/viper4kv40
  grep -qx 'machine=u571' "$RV" || problema "hdsatelit-modele/viper4kv40 fara machine=u571"
  grep -qx 'upd_path=/e2/update' "$RV" || problema "hdsatelit-modele/viper4kv40 fara upd_path=/e2/update (ca imaginile publice pentru V40)"
  grep -qx 'boxtype=u57,u571' "$RV" || problema "hdsatelit-modele/viper4kv40: boxtype nu e u57,u571 (driverul V40 spune u57)"
  [ "$HDS_MASINA" = u571 ] || problema "HDS_MODEL=viper4kv40 cu HDS_MASINA=$HDS_MASINA (astept u571)"
  echo "  V40: reguli $(grep -E '^(machine|boxtype|upd_path|confirmat)=' "$RV" | tr '\n' ' ')"
fi

# ---- lotul imagine-060-v10: masina viper4k (primul Amiko Viper 4K, V10)
echo "=== 7d. masina viper4k (V10): bbappend-urile amiko, marcajul, regulile, paza memoriei video"
AP=$T/recipes-local/amiko-partitions/amiko-partitions-viper4k.bbappend
AT=$T/recipes-local/amiko-tntfs/amiko-tntfs-3798mv200.bbappend
# lotul imagine-060-sf8008: stratul altui model legat de o actualizare (SF8008: actualizarea 6 + strat-sf8008.txt) nu
# are bbappend-urile V10; ele se cer pe V10 si in stratul intreg (V20, V30, V40), iar unde sunt se verifica oricum
for f in "$AP" "$AT"; do
  if [ -f "$f" ]; then echo "  bun: exista ${f#$T/}"
  elif [ -n "$LISTA_REL" ] && [ "$HDS_MODEL" != viper4k ]; then echo "  sarit: ${f#$T/} (V10) nu e in stratul $HDS_MODEL ($LISTA_REL)"
  else problema "lipseste ${f#$T/} (V10)"; fi
done
# sursa fixata la comiterile din imaginea 0.6.0 (manifestul ei: aio-grab 2.0+git135+aea30840, tuxbox-common
# 1.0+git1030+194f4de0), pe toate modelele: altfel AUTOREV aduce ce e acum pe master
are "$T/recipes-local/aio-grab/aio-grab.bbappend" '^SRCREV:pn-aio-grab = "aea30841a8a15f534c57bb8474f2f26cd8cf48c8"$' "aio-grab: sursa fixata la comiterea din 0.6.0"
are "$T/recipes-local/tuxbox-common/tuxbox-common_%.bbappend" '^SRCREV:pn-tuxbox-common = "194f4de3c3e78d3f4823589f2f65dd0adf15fb32"$' "tuxbox-common: sursa fixata la comiterea din 0.6.0"
# /usr/bin/enigma2_pre_start.sh e al trusei de dupa flash (pregateste-imagine-060.sh, Regula 7): niciun pachet al
# stratului nu-l pune, nici pe V10 (pornirea lui libreader ramane la /etc/init.d/amiko-libreader, S05)
grep -rlE '^[^#]*enigma2_pre_start' "$T/recipes-local" "$T/classes" "$T/conf" >/dev/null 2>&1 && \
  problema "o reteta din strat pune /usr/bin/enigma2_pre_start.sh (carligul trusei)"
if [ -f "$AP" ]; then
  are "$AP" '^INHIBIT_UPDATERCD_BBCLASS = "1"$' "amiko-partitions-viper4k: fara legatura S90flash-apploader"
  are "$AP" 'rm -f \$\{D\}\$\{sysconfdir\}/init\.d/flash-apploader' "amiko-partitions-viper4k: flash-apploader scos"
  are "$AP" '^PR:append = "\.hds1"$' "amiko-partitions-viper4k: PR .hds1"
fi
if [ -f "$AT" ]; then
  are "$AT" 'rm -f "\$\{D\}/lib/modules/\$\{KV\}/extra/tntfs\.ko" "\$\{D\}\$\{sysconfdir\}/modules-load\.d/tntfs\.conf"' "amiko-tntfs-3798mv200: tntfs.ko si tntfs.conf scoase"
  are "$AT" '^RDEPENDS:\$\{PN\} \+= "ntfs-3g"$' "amiko-tntfs-3798mv200: cere ntfs-3g"
  are "$AT" '^ALLOW_EMPTY:\$\{PN\} = "1"$' "amiko-tntfs-3798mv200: pachet gol"
fi
are "$IB" '^IMAGE_CMD:amikoemmc:append = " hds_marcaj_model_zip; "$' "imaginea: marcajul de model in zip si pe amikoemmc (viper4k)"
are "$IB" '^BAD_RECOMMENDATIONS:remove:viper4k = "kernel-module-wireguard kernel-module-wireguard-4\.4\.35 wireguard-module"$' "imaginea: modulul WireGuard numai pe viper4k"
are "$RB" '^CXXFLAGS:append:viper4k = " -DHDS_FARA_MEMORIE_ES=1"$' "reteta enigma2: HDS_FARA_MEMORIE_ES numai pe viper4k"
nuare "$RB" '^CXXFLAGS(:append)? *[+.]?= .*HDS_FARA_MEMORIE_ES' "reteta enigma2: HDS_FARA_MEMORIE_ES nu e pus pe toate masinile"
# hds_reguli_model:viper4k = hds_reguli_model + randul care cere numele si cele doua randuri kernel_name/rootfs_name
if python3 - "$IB" <<'PYR'
import re, sys
s = open(sys.argv[1], encoding="utf-8").read()
def corp(nume):
    m = re.search(r"^%s\(\) \{\n(.*?)^\}\n" % re.escape(nume), s, re.M | re.S)
    return m.group(1).splitlines() if m else None
g, v = corp("hds_reguli_model"), corp("hds_reguli_model:viper4k")
if not g or not v:
    sys.exit(1)
plus = ['\t[ -n "${HDS_MODEL_KERNEL_NAME}" ] && [ -n "${HDS_MODEL_ROOTFS_NAME}" ] || bbfatal "paza de model: pe ${MACHINE} regulile trebuie sa aiba kernel_name= si rootfs_name="',
    '\t\t"kernel_name=${HDS_MODEL_KERNEL_NAME}" \\', '\t\t"rootfs_name=${HDS_MODEL_ROOTFS_NAME}" \\']
rest = [l for l in v if l not in plus]
sys.exit(0 if rest == g and len(v) == len(g) + 3 else 1)
PYR
then echo "  bun: hds_reguli_model:viper4k = hds_reguli_model + numele partitiilor"
else problema "hds_reguli_model:viper4k s-a despartit de hds_reguli_model (alt corp decat cele trei randuri ale V10)"; fi
if [ "$HDS_MODEL" = viper4k ]; then
  RV=$T/recipes-local/images/hdsatelit-modele/viper4k
  grep -qx 'machine=viper4k' "$RV" || problema "hdsatelit-modele/viper4k fara machine=viper4k"
  grep -qx 'boxtype=viper4k' "$RV" || problema "hdsatelit-modele/viper4k: boxtype nu e viper4k (hi-dvb.ko)"
  grep -qx 'hw=00000001' "$RV" || problema "hdsatelit-modele/viper4k: hw nu e 00000001 (deviceinfo.bin)"
  grep -qx 'kernel_kib=16384' "$RV" || problema "hdsatelit-modele/viper4k: kernel_kib nu e 16384 (linuxkernel1 de 16 MB)"
  [ "$HDS_MASINA" = viper4k ] || problema "HDS_MODEL=viper4k cu HDS_MASINA=$HDS_MASINA (astept viper4k)"
  [ "$HDS_VERSIUNE" != 0.6.0 ] || problema "HDS_MODEL=viper4k cu versiunea 0.6.0 (codul V10 e de la 0.6.3)"
  echo "  V10: reguli $(grep -E '^(machine|boxtype|hw|kernel_name|rootfs_name|kernel_part|rootfs_part|confirmat)=' "$RV" | tr '\n' ' ')"
fi

# ---- lotul imagine-060-sf8008: masina sf8008 (Octagon SF8008), geamanul lui V10 (aceleasi verificari, alte nume)
echo "=== 7e. masina sf8008 (SF8008): bbappend-urile octagon, marcajul, regulile, paza memoriei video"
OP=$T/recipes-local/octagon-partitions/octagon-partitions-sf8008.bbappend
OT=$T/recipes-local/octagon-tntfs/octagon-tntfs-3798mv200.bbappend
# cerute pe SF8008 si in stratul intreg; in stratul altui model legat de o actualizare (V10) pot lipsi
CERE_SF=1; [ -n "$LISTA_REL" ] && [ "$HDS_MODEL" != sf8008 ] && CERE_SF=0
for f in "$OP" "$OT"; do
  if [ -f "$f" ]; then echo "  bun: exista ${f#$T/}"
  elif [ "$CERE_SF" = 0 ]; then echo "  sarit: ${f#$T/} (SF8008) nu e in stratul $HDS_MODEL ($LISTA_REL)"
  else problema "lipseste ${f#$T/} (SF8008)"; fi
done
# acelasi corp ca bbappend-urile V10 (aceleasi retete in meta-amiko si meta-octagon), afara de comentarii
corp_fara_com() { grep -v '^[[:space:]]*#' "$1" | grep -v '^[[:space:]]*$'; }
if [ -f "$OP" ]; then
  are "$OP" '^INHIBIT_UPDATERCD_BBCLASS = "1"$' "octagon-partitions-sf8008: fara legatura S90flash-apploader"
  are "$OP" 'rm -f \$\{D\}\$\{sysconfdir\}/init\.d/flash-apploader' "octagon-partitions-sf8008: flash-apploader scos"
  are "$OP" '^PR:append = "\.hds1"$' "octagon-partitions-sf8008: PR .hds1"
  if [ -f "$AP" ]; then
    if diff <(corp_fara_com "$AP") <(corp_fara_com "$OP") > /dev/null; then
      echo "  bun: octagon-partitions-sf8008.bbappend are acelasi corp ca amiko-partitions-viper4k.bbappend"
    else problema "octagon-partitions-sf8008.bbappend s-a despartit de amiko-partitions-viper4k.bbappend"; fi
  fi
fi
if [ -f "$OT" ]; then
  are "$OT" 'rm -f "\$\{D\}/lib/modules/\$\{KV\}/extra/tntfs\.ko" "\$\{D\}\$\{sysconfdir\}/modules-load\.d/tntfs\.conf"' "octagon-tntfs-3798mv200: tntfs.ko si tntfs.conf scoase"
  are "$OT" '^RDEPENDS:\$\{PN\} \+= "ntfs-3g"$' "octagon-tntfs-3798mv200: cere ntfs-3g"
  are "$OT" '^ALLOW_EMPTY:\$\{PN\} = "1"$' "octagon-tntfs-3798mv200: pachet gol"
  if [ -f "$AT" ]; then
    if diff <(corp_fara_com "$AT") <(corp_fara_com "$OT") > /dev/null; then
      echo "  bun: octagon-tntfs-3798mv200.bbappend are acelasi corp ca amiko-tntfs-3798mv200.bbappend"
    else problema "octagon-tntfs-3798mv200.bbappend s-a despartit de amiko-tntfs-3798mv200.bbappend"; fi
  fi
fi
HBA=$T/recipes-local/packagegroups/hdsatelit-base.bbappend
if [ -f "$HBA" ]; then
  # numai randul care scoate kernel-module-tun pe sf8008 (nucleul linux-octagon are CONFIG_TUN=y) si, de la revizia r2,
  # randul care adauga firmware-ul cipului 8822C, tot numai pe sf8008; nimic altceva
  HBA_C=$(grep -v '^[[:space:]]*#' "$HBA" | grep -v '^[[:space:]]*$')
  if [ "$HBA_C" = 'RDEPENDS:${PN}:remove:sf8008 = "kernel-module-tun"' ]; then
    echo "  bun: hdsatelit-base.bbappend scoate numai kernel-module-tun, numai pe sf8008"
  elif [ "$HBA_C" = "$(printf '%s\n' 'RDEPENDS:${PN}:remove:sf8008 = "kernel-module-tun"' 'RDEPENDS:${PN}:append:sf8008 = " firmware-rtk8822cbtusb"')" ]; then
    echo "  bun: hdsatelit-base.bbappend scoate kernel-module-tun si adauga firmware-rtk8822cbtusb, numai pe sf8008"
  # Wi-Fi USB pe Octagon (ca oe-alliance-wifi.bb pe sf8008 si sf8008m): driverele rt8821cu, rtl8192eu, mt7601u, rt8822cu
  # cu firmware-urile lor, numai pe sf8008 si sf8008m
  elif [ "$HBA_C" = "$(printf '%s
' 'RDEPENDS:${PN}:remove:sf8008 = "kernel-module-tun"' 'RDEPENDS:${PN}:append:sf8008 = " firmware-rtk8822cbtusb"'       'HDS_WIFI_OCTAGON = "rt8821cu linux-firmware-8821cu rtl8192eu firmware-rtl8192eu kernel-module-mt7601u firmware-mt7601u rt8822cu"'       'RDEPENDS:${PN}:append:sf8008 = " ${HDS_WIFI_OCTAGON}"' 'RDEPENDS:${PN}:append:sf8008m = " ${HDS_WIFI_OCTAGON} firmware-rtk8822cbtusb"')" ]; then
    echo "  bun: hdsatelit-base.bbappend scoate kernel-module-tun, adauga firmware-rtk8822cbtusb (sf8008) si Wi-Fi USB (sf8008, sf8008m)"
  else problema "hdsatelit-base.bbappend face altceva decat RDEPENDS:\${PN}:remove:sf8008 = \"kernel-module-tun\""; fi
elif [ "$CERE_SF" = 1 ]; then problema "lipseste recipes-local/packagegroups/hdsatelit-base.bbappend (SF8008: tun e in nucleu)"
else echo "  sarit: recipes-local/packagegroups/hdsatelit-base.bbappend (SF8008) nu e in stratul $HDS_MODEL ($LISTA_REL)"; fi
# 7i. lotul wifi-sf8008: init-ifupdown pe sf8008 si sf8008m, numai scriptul networking schimbat (lo indata, ifup -a in
# fundal); orice alt rand al bbappend-ului sau un ifup -a ramas in fata = problema
IFB=$T/recipes-local/init-ifupdown/init-ifupdown_1.0.bbappend
IFS_N=$T/recipes-local/init-ifupdown/files/hds-networking
if [ -f "$IFB" ]; then
  IFB_C=$(grep -v '^[[:space:]]*#' "$IFB" | grep -v '^[[:space:]]*$')
  if [ "$IFB_C" = "$(cat <<'IFBASTEPT'
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:sf8008 = " file://hds-networking"
SRC_URI:append:sf8008m = " file://hds-networking"
PR:append:sf8008 = ".hds1"
PR:append:sf8008m = ".hds1"
do_install:append:sf8008() {
	install -m 0755 ${UNPACKDIR}/hds-networking ${D}${sysconfdir}/init.d/networking
}
do_install:append:sf8008m() {
	install -m 0755 ${UNPACKDIR}/hds-networking ${D}${sysconfdir}/init.d/networking
}
IFBASTEPT
)" ]; then
    echo "  bun: init-ifupdown_1.0.bbappend schimba numai /etc/init.d/networking, numai pe sf8008 si sf8008m"
  else problema "init-ifupdown_1.0.bbappend face altceva decat networking-ul din fundal pe sf8008 si sf8008m"; fi
  if [ -f "$IFS_N" ] && grep -qx '	ifup -a < /dev/null > /dev/null 2>&1 &' "$IFS_N" && grep -qx '	ifup lo > /dev/null 2>&1 || :' "$IFS_N"       && ! sed -n '/^start)/,/;;/p' "$IFS_N" | grep -qx '	ifup -a' && grep -q '^check_wol_enable()' "$IFS_N"; then
    echo "  bun: hds-networking: lo indata, ifup -a in fundal, check_wol_enable la oprire"
  else problema "hds-networking: lipseste ifup -a in fundal sau a ramas ifup -a in fata"; fi
fi
# 7j. lotul wifi-sf8008: rt8188fu cere driverele Wi-Fi noi numai pe sf8008 si sf8008m (PR .hds1 si postinst-ul acolo);
# firmware-urile Wi-Fi au licenta cu textul ei, nu CLOSED
RTB=$T/recipes-local/rt8188fu/rt8188fu_git.bbappend
if [ -f "$RTB" ]; then
  RTB_C=$(grep -v '^[[:space:]]*#' "$RTB" | grep -v '^[[:space:]]*$' | grep -v '^[[:space:]]' | grep -v '^}$' | grep -v '^if \|^fi$\|^exit 0$')
  if [ "$RTB_C" = "$(printf '%s
' 'HDS_WIFI_PURTAT = "rt8821cu rtl8192eu rt8822cu kernel-module-mt7601u-4.4.35 firmware-mt7601u firmware-rtl8192eu linux-firmware-8821cu"'       'PR:append:sf8008 = ".hds1"' 'PR:append:sf8008m = ".hds1"' 'RDEPENDS:${PN}:append:sf8008 = " ${HDS_WIFI_PURTAT}"'       'RDEPENDS:${PN}:append:sf8008m = " ${HDS_WIFI_PURTAT}"' 'pkg_postinst:${PN}:sf8008 () {' 'pkg_postinst:${PN}:sf8008m () {')" ]       && [ "$(grep -c 'modprobe -q "$(cat "$m")" 2>/dev/null || :' "$RTB")" = 2 ] && [ "$(grep -c '^if \[ -z "$D" \]; then$' "$RTB")" = 2 ]; then
    echo "  bun: rt8188fu_git.bbappend cere driverele Wi-Fi noi numai pe sf8008 si sf8008m, postinst-ul numai pe receptor"
  else problema "rt8188fu_git.bbappend face altceva decat driverele Wi-Fi pe sf8008 si sf8008m"; fi
fi
for fw in firmware-mt7601u firmware-rtl8192eu linux-firmware-8821cu firmware-rtk8822cbtusb; do
  FWB=$T/recipes-local/$fw/$fw.bbappend
  [ -f "$FWB" ] || continue
  if grep -q '^LICENSE = "Firmware-' "$FWB" && grep -q '^NO_GENERIC_LICENSE\[Firmware-' "$FWB"       && grep -q '^LIC_FILES_CHKSUM = "file://LICENCE\.[A-Za-z0-9_.]*;md5=[0-9a-f]\{32\}"$' "$FWB" && grep -qx 'PR:append = ".hds1"' "$FWB"; then
    echo "  bun: $fw.bbappend: licenta firmware-ului cu textul ei"
  else problema "$fw.bbappend: licenta fara text sau alt rand"; fi
done
if [ "$CERE_SF" = 1 ] || grep -q 'sf8008' "$IB"; then
  are "$IB" '^IMAGE_CMD:octagonemmc:append = " hds_marcaj_model_zip; "$' "imaginea: marcajul de model in zip si pe octagonemmc (sf8008)"
  are "$IB" '^BAD_RECOMMENDATIONS:remove:sf8008 = "kernel-module-wireguard kernel-module-wireguard-4\.4\.35 wireguard-module"$' "imaginea: modulul WireGuard si pe sf8008"
  are "$IB" '^BAD_RECOMMENDATIONS:append:sf8008 = " oem-info"$' "imaginea: fara oem-info pe sf8008 (imaginea nu are /usr/lib/enigma.info)"
  are "$RB" '^CXXFLAGS:append:sf8008 = " -DHDS_FARA_MEMORIE_ES=1"$' "reteta enigma2: HDS_FARA_MEMORIE_ES si pe sf8008"
  # hds_reguli_model:sf8008 = exact corpul lui hds_reguli_model:viper4k (aceleasi nume de partitii)
  if python3 - "$IB" <<'PYS'
import re, sys
s = open(sys.argv[1], encoding="utf-8").read()
def corp(nume):
    m = re.search(r"^%s\(\) \{\n(.*?)^\}\n" % re.escape(nume), s, re.M | re.S)
    return m.group(1) if m else None
v, o = corp("hds_reguli_model:viper4k"), corp("hds_reguli_model:sf8008")
sys.exit(0 if v and o and v == o else 1)
PYS
  then echo "  bun: hds_reguli_model:sf8008 = hds_reguli_model:viper4k"
  else problema "hds_reguli_model:sf8008 lipseste sau s-a despartit de hds_reguli_model:viper4k"; fi
fi
if [ "$HDS_MODEL" = sf8008 ]; then
  RS=$T/recipes-local/images/hdsatelit-modele/sf8008
  grep -qx 'machine=sf8008' "$RS" || problema "hdsatelit-modele/sf8008 fara machine=sf8008"
  grep -qx 'boxtype=sf8008' "$RS" || problema "hdsatelit-modele/sf8008: boxtype nu e sf8008 (hi-dvb.ko)"
  grep -qx 'hw=00000001' "$RS" || problema "hdsatelit-modele/sf8008: hw nu e 00000001 (deviceinfo.bin)"
  grep -qx 'kernel_kib=16384' "$RS" || problema "hdsatelit-modele/sf8008: kernel_kib nu e 16384 (linuxkernel1 de 16 MB)"
  [ "$HDS_MASINA" = sf8008 ] || problema "HDS_MODEL=sf8008 cu HDS_MASINA=$HDS_MASINA (astept sf8008)"
  [ "$HDS_VERSIUNE" != 0.6.0 ] || problema "HDS_MODEL=sf8008 cu versiunea 0.6.0 (codul platformei libreader e de la 0.6.3)"
  echo "  SF8008: reguli $(grep -E '^(machine|boxtype|hw|kernel_name|rootfs_name|kernel_part|rootfs_part|confirmat)=' "$RS" | tr '\n' ' ')"
fi

# ---- lotul imagine-060-sf8008m: masina sf8008m (Octagon SF8008 MINI 4K), aceleasi retete ale producatorului ca SF8008
echo "=== 7f. masina sf8008m (SF8008 MINI): bbappend-ul octagon-partitions, regulile, WireGuard, paza memoriei video"
OPM=$T/recipes-local/octagon-partitions/octagon-partitions-sf8008m.bbappend
# cerut pe Mini si in stratul intreg; in stratul altui model legat de o actualizare (V10, SF8008) poate lipsi
CERE_SFM=1; [ -n "$LISTA_REL" ] && [ "$HDS_MODEL" != sf8008m ] && CERE_SFM=0
if [ -f "$OPM" ]; then
  echo "  bun: exista ${OPM#$T/}"
  are "$OPM" '^INHIBIT_UPDATERCD_BBCLASS = "1"$' "octagon-partitions-sf8008m: fara legatura S90flash-apploader"
  are "$OPM" 'rm -f \$\{D\}\$\{sysconfdir\}/init\.d/flash-apploader' "octagon-partitions-sf8008m: flash-apploader scos"
  are "$OPM" '^PR:append = "\.hds1"$' "octagon-partitions-sf8008m: PR .hds1"
  if [ -f "$OP" ]; then
    if diff <(corp_fara_com "$OP") <(corp_fara_com "$OPM") > /dev/null; then
      echo "  bun: octagon-partitions-sf8008m.bbappend are acelasi corp ca octagon-partitions-sf8008.bbappend"
    else problema "octagon-partitions-sf8008m.bbappend s-a despartit de octagon-partitions-sf8008.bbappend"; fi
  elif [ -f "$AP" ]; then
    if diff <(corp_fara_com "$AP") <(corp_fara_com "$OPM") > /dev/null; then
      echo "  bun: octagon-partitions-sf8008m.bbappend are acelasi corp ca amiko-partitions-viper4k.bbappend"
    else problema "octagon-partitions-sf8008m.bbappend s-a despartit de amiko-partitions-viper4k.bbappend"; fi
  fi
elif [ "$CERE_SFM" = 0 ]; then echo "  sarit: ${OPM#$T/} (SF8008 MINI) nu e in stratul $HDS_MODEL ($LISTA_REL)"
else problema "lipseste ${OPM#$T/} (SF8008 MINI)"; fi
if [ "$HDS_MODEL" = sf8008m ] && [ ! -f "$OT" ]; then problema "lipseste ${OT#$T/} (SF8008 MINI: tntfs.ko scos, ca la SF8008)"; fi
if [ "$CERE_SFM" = 1 ] || grep -q 'sf8008m' "$IB"; then
  are "$IB" '^IMAGE_CMD:octagonemmc:append = " hds_marcaj_model_zip; "$' "imaginea: marcajul de model in zip si pe octagonemmc (sf8008m)"
  are "$IB" '^BAD_RECOMMENDATIONS:remove:sf8008m = "kernel-module-wireguard kernel-module-wireguard-4\.4\.35 wireguard-module"$' "imaginea: modulul WireGuard si pe sf8008m"
  are "$RB" '^CXXFLAGS:append:sf8008m = " -DHDS_FARA_MEMORIE_ES=1"$' "reteta enigma2: HDS_FARA_MEMORIE_ES si pe sf8008m"
  are "$RB" '^do_configure:append:sf8008m\(\) \{$' "reteta enigma2: paza do_configure si pe sf8008m"
  # hds_reguli_model:sf8008m = exact corpul lui hds_reguli_model:viper4k (aceleasi nume de partitii)
  if python3 - "$IB" <<'PYM'
import re, sys
s = open(sys.argv[1], encoding="utf-8").read()
def corp(nume):
    m = re.search(r"^%s\(\) \{\n(.*?)^\}\n" % re.escape(nume), s, re.M | re.S)
    return m.group(1) if m else None
v, o = corp("hds_reguli_model:viper4k"), corp("hds_reguli_model:sf8008m")
sys.exit(0 if v and o and v == o else 1)
PYM
  then echo "  bun: hds_reguli_model:sf8008m = hds_reguli_model:viper4k"
  else problema "hds_reguli_model:sf8008m lipseste sau s-a despartit de hds_reguli_model:viper4k"; fi
fi
if [ "$HDS_MODEL" = sf8008m ]; then
  RS=$T/recipes-local/images/hdsatelit-modele/sf8008m
  grep -qx 'machine=sf8008m' "$RS" || problema "hdsatelit-modele/sf8008m fara machine=sf8008m"
  grep -qx 'boxtype=sf8008m' "$RS" || problema "hdsatelit-modele/sf8008m: boxtype nu e sf8008m (hi-dvb.ko)"
  grep -qx 'hw=00000001' "$RS" || problema "hdsatelit-modele/sf8008m: hw nu e 00000001 (deviceinfo.bin)"
  grep -qx 'kernel_kib=16384' "$RS" || problema "hdsatelit-modele/sf8008m: kernel_kib nu e 16384 (linuxkernel1 de 16 MB)"
  grep -qx 'model=Octagon SF8008 MINI 4K' "$RS" || problema "hdsatelit-modele/sf8008m: model nu e Octagon SF8008 MINI 4K"
  [ "$HDS_MASINA" = sf8008m ] || problema "HDS_MODEL=sf8008m cu HDS_MASINA=$HDS_MASINA (astept sf8008m)"
  [ "$HDS_VERSIUNE" != 0.6.0 ] || problema "HDS_MODEL=sf8008m cu versiunea 0.6.0 (codul platformei libreader e de la 0.6.3)"
  echo "  SF8008 MINI: reguli $(grep -E '^(machine|boxtype|hw|kernel_name|rootfs_name|kernel_part|rootfs_part|confirmat)=' "$RS" | tr '\n' ' ')"
fi

# ---- revizia r2 (echipa octagon-r1): libreader, butoanele din fata, S05 si urmarirea pornirii pe Octagon
echo "=== 7g. revizia r2 pe Octagon: libreader, hisi_keys, S05, hdsatelit-jurnal"
for m_ in sf8008 sf8008m; do
  for f_ in octagon-reader/octagon-reader-$m_.bbappend octagon-dvb-modules/octagon-dvb-modules-$m_.bbappend; do
    b_=$T/recipes-local/$f_
    [ -f "$b_" ] || continue
    are "$b_" '^PR:append = "\.hds1"$' "${f_##*/}: PR .hds1"
    are "$b_" '^do_install:append\(\) \{$' "${f_##*/}: schimbarea in do_install"
    are "$b_" '^HDS_(LIBREADER|TASTE)_MD5_ARHIVA = "[0-9a-f]{32}"$' "${f_##*/}: md5-ul fisierului din arhiva producatorului"
    are "$b_" '^HDS_(LIBREADER|TASTE)_MD5_SCHIMBAT = "[0-9a-f]{32}"$' "${f_##*/}: md5-ul de dupa schimbare"
  done
done
LRB=$T/recipes-local/octagon-libreader/octagon-libreader-hisi3798mv200.bbappend
LRS=$T/recipes-local/octagon-libreader/files/octagon-libreader-hisi3798mv200.sh
if [ -f "$LRB" ] || [ -f "$LRS" ]; then
  [ -f "$LRB" ] && [ -f "$LRS" ] || problema "octagon-libreader-hisi3798mv200: bbappend-ul si scriptul S05 merg impreuna"
  if [ -f "$LRB" ]; then
    are "$LRB" '^FILESEXTRAPATHS:prepend := "\$\{THISDIR\}/files:"$' "octagon-libreader-hisi3798mv200: scriptul S05 din files/"
    are "$LRB" '^PR:append = "\.hds1"$' "octagon-libreader-hisi3798mv200: PR .hds1"
  fi
  if [ -f "$LRS" ]; then
    are "$LRS" '/usr/bin/libreader 720P_50 &$' "S05: libreader pornit in fundal"
    are "$LRS" '-lt 60' "S05: libreader asteptat cel mult 60 s"
    sh -n "$LRS" 2>/dev/null && echo "  bun: S05: sh -n" || problema "S05: octagon-libreader-hisi3798mv200.sh nu trece sh -n"
  fi
fi
HJB=$T/recipes-local/hdsatelit-jurnal/hdsatelit-jurnal.bb
if [ -n "$LISTA_REL" ] && printf '%s\n' "$LISTA_TXT" | grep -qxF -- "$PM/recipes-local/hdsatelit-jurnal/hdsatelit-jurnal.bb"; then
  # r1: urmarirea pornirii (hds-rezerva.sh); r2 (lotul raport-pornire): in plus pasii pornirii si raportul pornirii
  # ratate (hds-raport.sh urmareste, pornit numai daca imaginea are scriptul, deci merge si cu imaginile fara el)
  are "$HJB" '^PR = "r[12]"$' "hdsatelit-jurnal: PR r1 sau r2 (urmarirea pornirii)"
  are "$T/recipes-local/hdsatelit-jurnal/files/hds-jurnal" 'hds-rezerva\.sh\}" urmareste' "hds-jurnal: urmarirea pornirii din hds-rezerva.sh"
  if grep -q '^PR = "r2"$' "$HJB" 2>/dev/null; then
    are "$T/recipes-local/hdsatelit-jurnal/files/hds-jurnal" 'hds-raport\.sh\}" urmareste < /dev/null > /dev/null 2>&1 &$' \
      "hds-jurnal r2: raportul pornirii ratate (hds-raport.sh urmareste, in fundal)"
    are "$T/recipes-local/hdsatelit-jurnal/files/hds-jurnal" '^	if \[ -x "\$\{HDS_RAPORT_SINE:-/usr/bin/hds-raport\.sh\}" \]; then$' \
      "hds-jurnal r2: hds-raport.sh pornit numai cand imaginea il are"
  fi
fi

# ---- revizia r2: nucleul (initramfs-ul NewMB si defconfig-ul imaginilor pentru masinile Octagon)
echo "=== 7h. revizia r2 pe Octagon: nucleul linux-octagon 4.4.35"
KB=$T/recipes-local/octagon-kernel/linux-octagon_4.4.35.bbappend
KF=$T/recipes-local/octagon-kernel/files
case "$HDS_MASINA" in sf8008|sf8008m)
if [ -f "$KB" ] || [ -e "$KF" ]; then
  [ -f "$KB" ] && [ -f "$KF/initramfs-subdirboot.cpio.gz" ] || problema "octagon-kernel: bbappend-ul si initramfs-ul merg impreuna"
  if [ -f "$KB" ]; then
    are "$KB" '^FILESEXTRAPATHS:prepend := "\$\{THISDIR\}/files:"$' "linux-octagon: fisierele din files/"
    are "$KB" '^MACHINE_KERNEL_PR:append = "\.hds1"$' "linux-octagon: MACHINE_KERNEL_PR .hds1"
    are "$KB" '^HDS_INITRAMFS_MD5 = "d5d83a5003d0fdd83461d63f4f9b32c5"$' "linux-octagon: md5-ul initramfs-ului"
  fi
  if [ -f "$KF/initramfs-subdirboot.cpio.gz" ]; then
    [ "$(md5sum "$KF/initramfs-subdirboot.cpio.gz" | cut -d' ' -f1)" = d5d83a5003d0fdd83461d63f4f9b32c5 ]       && echo "  bun: initramfs-ul nucleului = d5d83a50 (OE-A 6.0, 1754365 o)" || problema "octagon-kernel: initramfs-ul nu are md5 d5d83a50"
  fi
  [ -f "$KF/$HDS_MASINA/defconfig" ] || problema "octagon-kernel: lipseste files/$HDS_MASINA/defconfig"
  for d_ in "$KF"/*/; do
    [ -d "$d_" ] || continue
    [ "$(basename "$d_")" = "$HDS_MASINA" ] && continue
    # revizia r4: stratul actualizarii 11 ($AU) are defconfig-urile ambelor masini Octagon; al celeilalte masini nu e
    # citit (FILESPATH cauta numai in dosarele suprascrierilor masinii) si trebuie sa fie exact cel de la $AU
    of_=recipes-local/octagon-kernel/files/$(basename "$d_")/defconfig
    if [[ "${HDS_REVIZIE:-}" =~ ^(r[45]|o13|diag)$ ]] && [ -n "${AU:-}" ] && [ "$(find "$d_" -type f | wc -l)" = 1 ] && [ -f "$T/$of_" ] \
       && "${GU[@]}" show "$AU:$PM/$of_" 2>/dev/null | cmp -s - "$T/$of_"; then
      echo "  bun: octagon-kernel: defconfig-ul masinii $(basename "$d_") din stratul actualizarii $HDS_ACTUALIZARE (= ${AU:0:10}), necitit pe $HDS_MASINA"
    else
      problema "octagon-kernel: defconfig-ul altei masini ($(basename "$d_")) in stratul $HDS_MASINA"
    fi
  done
  if [ -f "$KF/$HDS_MASINA/defconfig" ]; then
    are "$KF/$HDS_MASINA/defconfig" '^CONFIG_SATA_AHCI_PLATFORM=y$' "defconfig $HDS_MASINA: AHCI platform in nucleu"
    are "$KF/$HDS_MASINA/defconfig" '^CONFIG_INITRAMFS_SOURCE="initramfs-subdirboot\.cpio\.gz"$' "defconfig $HDS_MASINA: initramfs-ul din nucleu"
  fi
fi
esac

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
  echo "meta-local-060$HDS_SUF pentru build-ul $HDS_VERSIUNE (builds/hds060$HDS_SUF/$HDS_MASINA), facut de pregateste-meta-local-060.sh"
  echo "model: $HDS_MODEL ($HDS_NUME)"
  echo "versiunea: $HDS_VERSIUNE$( [ -n "$HDS_ACTUALIZARE" ] && echo " (codul si skinul actualizarii $HDS_ACTUALIZARE din feed-060)")"
  echo "data: $(date '+%Y-%m-%d %H:%M:%S %z')"
  echo "hdsatelit-unelte: $SU ($PM)"
  [ -n "$SKIN_ACT" ] && echo "skinul: $SKIN_ACT (al actualizarii $HDS_ACTUALIZARE; skinul de la hdsatelit-unelte e altul)"
  echo "hdsatelit-image (SRCREV, ramura $RAMURA): $SI"
  [ -n "${HDS_REVIZIE:-}" ] && echo "revizia: $HDS_REVIZIE (codul actualizarii $HDS_ACTUALIZARE, ${AI:-?}, plus comiterile ramurii $RAMURA pana la $SI)"
  echo "reperul tabelului: meta-local-050 (unelte $SU50)"
  # $AU, nu $SB: SB e folosit mai sus si pentru reteta hdsatelit-ssh (in SURSA-060.txt al constructiei V10 din 26.10 a
  # iesit calea retetei in locul comiterii actualizarii)
  [ -n "$LISTA_REL" ] && echo "stratul modelului: al actualizarii $HDS_ACTUALIZARE (unelte $AU) plus fisierele din $LISTA_REL"
  [ "$ARBORE" = 1 ] && echo "PROBA: stratul din arborele de lucru al uneltelor (necomis); imaginea nu se urca pe stick"
  [ -n "$PETIC" ] && echo "petic (PROBA): $(basename "$PETIC") md5 $(md5sum < "$PETIC" | cut -c1-32)"
  for a in "${AMANATE[@]}"; do echo "amanat: ${a%%|*} ${a#*|}" | sed 's/|/ (/; s/$/)/'; done
  echo "nepotriviri acceptate cu --forteaza: ${#PROBLEME[@]}"
  [ ${#PROBLEME[@]} -eq 0 ] || printf '  - %s\n' "${PROBLEME[@]}"
} > "$T/SURSA-060.txt"
mv "$T" "$FINAL"
echo "  gata: $FINAL (SURSA-060.txt si TABEL-MD5-060.txt in el)"
