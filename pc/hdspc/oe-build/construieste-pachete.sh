#!/bin/bash
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# construieste-pachete.sh: o versiune noua a imaginii prin pachete opkg, fara imagine noua (de pilda 0.3.2 pe baza
# 0.3.0), lotul actualizari-pachete, 11.10.2026 (cercetarea si regulile in
# lucru-sesiune/pilot-26-09/actualizari-pachete/cercetare.md); versiunile simple din lotul versiuni-simple (11.10.2026).
#
# Versiunea si baza: fiecare actualizare prin pachete primeste urmatorul numar de versiune (--versiune 0.3.1, 0.3.2,
# ...), singurul pe care il vede omul. Baza (--baza, imaginea scrisa de pe stick) da feedul si stratul. Numarul
# actualizarii (dosarul actualizare-<N>, stare.json "actualizare") e intern: implicit cel de dupa ultimul dosar facut.
# Regulile versiunii (feed_actualizare.py versiune): x.y.z cu una sau doua cifre pe parte, fara 0 in fata
# (/etc/image-version are 16 cifre cand fiecare parte are o cifra si 19 cand una are doua, 0.3.10; lotul
# versiuni-peste-9), x.y ale bazei (un x.y nou e al unei imagini noi), mai mare decat baza si decat versiunea
# actualizarii de dinainte (vechiul nume 0.3.0.N se citeste 0.3.N); in plus, aici: niciun strat sau build de imagine cu
# acelasi numar (o imagine 0.3.3 si o actualizare 0.3.3 ar fi doua lucruri cu acelasi nume) si, pentru o versiune cu
# doua cifre pe o parte, imaginea de la --imagine scrie si citeste forma de 19 cifre (feed_actualizare.py forma).
#
# Ce face, cu oprire la prima nepotrivire:
#   1. citeste baza din stratul ei: meta-local-<NR>/SURSA-<NR>.txt (comiterile din care s-a facut imaginea), ramura
#      din reteta enigma2-hdsatelit a stratului, manifestul imaginii din builds/hds<NR>/u57/tmp/deploy/images/u57;
#      <NR> e baza fara puncte (0.3.0 -> 030), ca la oe-030.sh; apoi regulile versiunii;
#   2. comiterea imaginii (--imagine): pe ramura bazei, dupa comiterea bazei, cu AC_INIT = versiunea in configure.ac
#      (/etc/image-version vine in pachetul enigma2-hdsatelit si da versiunea din "Despre" si "Ce e nou"; la o versiune
#      cu o parte de doua cifre, Makefile.am si Components/HdsJurnalVersiuni.py de la acea comitere tin forma de 19
#      cifre, feed_actualizare.py forma); jurnalul
#      versiunilor de la acea comitere (data/jurnal-versiuni.json, intr-un fisier temporar sters la iesire) trebuie sa
#      aiba versiunea data: noutatile versiunilor de dupa baza intra in stare.json ("versiuni", feed_actualizare.py
#      noutati), ca receptorul sa arate tot ce e nou de la versiunea lui (de la 0.3.2 la 0.3.5: 0.3.5, 0.3.4, 0.3.3);
#   3. comiterea uneltelor (--unelte, implicit cea din SURSA): stratul (oe-build/meta-local) neschimbat fata de baza
#      (o reteta schimbata = strat nou = imagine noua, nu actualizare; lasate, cu motivul: o reteta noua care nu e in
#      imaginea bazei si datele listei licentelor, citite numai la constructia imaginii; feed_actualizare.py strat);
#      skinul (receptor/skin/src/usr) schimbat sau nu;
#   4. confului de actualizare (builds/hds<NR>/actualizari/actualizare-<N>.conf, numai in WSL, citit de bitbake cu -R):
#        SRCREV:pn-enigma2-hdsatelit = <imagine>, PV:pn-enigma2-hdsatelit = "<versiune>+git${SRCPV}"
#      (versiunea creste la fiecare actualizare: fara ea, o comitere noua poate parea mai veche pentru opkg; probat cu
#      opkg compare-versions), iar daca skinul s-a schimbat: exportul lui (exporta-skin-<NR>.sh) copiat sub
#      builds/hds<NR>/actualizari/skin-<sha>/usr, SRC_URI si S ale lui hdsatelit-skin spre el si PKGR = r0.hds<N>;
#   4b. numai cu --sistem: pachetele de sistem, cu construieste-sistem.sh (build separat, vezi --sistem mai jos);
#   5. bitbake prin oe-<NR>.sh (pazele lui raman: un singur build pe PC, skinul montat = cel al stratului): numai
#      enigma2-hdsatelit si, daca e cazul, hdsatelit-skin;
#   6. feed_actualizare.py aduna: pachetele (fara -dbg, -dev, -staticdev) peste cele din actualizarea N-1 (feed
#      cumulativ), indexul opkg cu opkg-make-index din hds<NR>, stare.json, md5-feed.txt; verificat; abia apoi mutat
#      din .partial in locul final;
#   7. semnatura (lotul semnare-actualizari, 13.10.2026): stare.json.sig cu cheia principala din dosarul privat
#      (feed_actualizare.py semneaza, semnare_feed.py), verificata cu inelul de chei al imaginii de la --imagine
#      (Components/HdsSemnatura.py la acea comitere: chiar codul receptorului). Inca de la pasul 2 (si in --uscat) se
#      verifica faptul ca acea cheie e in inel: altfel receptoarele care instaleaza actualizarea n-ar mai primi
#      urmatoarele. publica_feed.py semneaza din nou copia publicata (pune canalul in stare.json).
#   8. gaurile de securitate cunoscute (CVE) ale pachetelor imaginii bazei (unelte/securitate/verifica_cve.py tot --baza
#      <baza>; pachetele de sistem sunt cele ale bazei, dar lista CVE creste in timp): raportul in
#      feed-<NR>/jurnale/cve-<versiune>. NUMAI raporteaza: codul de iesire se scrie in jurnal, actualizarea e oricum
#      gata (unealta nu are prag de oprire; iese cu cod diferit de 0 numai cand nu a putut face raportul); cel mult 90 de
#      minute. HDS_FARA_CVE=1 il sare.
# Iesirea: $HDS_RADACINA/copii-receptor-161/feed-<NR>/actualizare-<N> (langa imagini, in afara git-ului;
# HDS_FEEDURI muta radacina), jurnalele in feed-<NR>/jurnale.
# Atentie: dosarul de build e al imaginii bazei (hds<NR>). Dupa constructie, tmp/deploy/ipk are pachetele actualizarii
# in locul celor ale bazei (sstate le schimba la loc la urmatorul `bitbake hdsatelit-image` fara conf).
#
# Folosire (in WSL, cu `wsl -e sleep <secunde>` tinut deschis din Windows cat dureaza):
#   bash construieste-pachete.sh --baza 0.3.0 --versiune 0.3.2 --imagine <sha> [--actualizare <N>] [--unelte <sha>]
#        [--ce-e-nou <fisier>] [--imagine-minima 0.3.0] [--imagine-noua "<motiv>"] [--asteapta] [--uscat] [--desprins]
#   --actualizare  numarul intern; implicit 1 + cel mai mare actualizare-<N> din feed-<NR> (dat de mana: tot N-1 trebuie
#               sa existe)
#   --uscat     numai verificarile si ce ar face (confului ii arata textul); nu scrie nimic in ~/oe si nu porneste bitbake
#   --asteapta  daca ruleaza alt build, asteapta (verifica la un minut, cel mult 8 ore), in loc sa se opreasca
#   --desprins  dupa verificari se porneste din nou desprins de terminal (setsid nohup), cu jurnalul in feed-<NR>/jurnale
#               (uneltele agentilor opresc comenzile care trec de 2 ore); sfarsitul bun e randul "ACTUALIZARE GATA"
#   --imagine-noua "<motiv>"  stare.json spune ca trebuie imagine noua (receptorul nu instaleaza), cu motivul dat
#   --strat-imagine-urmatoare  stratul de la --unelte are si retetele imaginii urmatoare (de pilda 0.4.0 cat se fac
#               actualizari 0.3.x): proba stratului care cade se spune ca ATENTIE, nu opreste; bitbake foloseste oricum
#               copia stratului bazei ($ML), deci acele schimbari nu intra in actualizare (intra in imaginea urmatoare)
#   --sistem "<retete>"  pachete de sistem in actualizare (lotul securitate-0503): retetele date (dosarele lor
#               recipes-local/<reteta> de la --unelte, de pilda curl, glib-2.0, gnutls aduse la zi pentru gaurile de
#               securitate) se construiesc cu construieste-sistem.sh intr-un build separat (stratul bazei + numai acele
#               dosare), iar pachetele lor care sunt in imaginea bazei intra in feed langa enigma2-hdsatelit. Proba
#               stratului lasa schimbarile din acele dosare. Refuzate: nucleul, driverele si bibliotecile de baza
#               (glibc, openssl, busybox, opkg, python3 ...; aceeasi lista ca pe receptor). Un pachet cu aceeasi
#               versiune ca in actualizarea de dinainte nu se mai pune (feedul cumulativ il are deja). Pasul 8 (CVE)
#               verifica atunci si stratul pachetelor de sistem (builds/cve<NR>s).
set -u
RU=$HDS_RADACINA/hdsatelit-unelte
RI=$HDS_RADACINA/hdsatelit-image
O=$(cd "$(dirname "$0")" && pwd)
B=$HOME/oe/build-enviroment
RAD=${HDS_FEEDURI:-$HDS_RADACINA/copii-receptor-161}
GU=(git -c core.autocrlf=false -c safe.directory="$RU" -C "$RU")
GI=(git -c core.autocrlf=false -c safe.directory="$RI" -C "$RI")
PM=receptor/imagine-hdsatelit/oe-build/meta-local
PS=receptor/skin/src/usr

BAZA=; V=; N=; SI=; SU=; CEN=; IMIN=; INOUA=; ASTEAPTA=0; USCAT=0; DESPRINS=0; STRATURM=0; SISTEM=
ARGV=("$@")
while [ $# -gt 0 ]; do
  case "$1" in
    --baza) BAZA=${2:-}; shift 2 ;;
    --versiune) V=${2:-}; shift 2 ;;
    --actualizare) N=${2:-}; shift 2 ;;
    --imagine) SI=${2:-}; shift 2 ;;
    --unelte) SU=${2:-}; shift 2 ;;
    --ce-e-nou) CEN=${2:-}; shift 2 ;;
    --imagine-minima) IMIN=${2:-}; shift 2 ;;
    --imagine-noua) INOUA=${2:-}; shift 2 ;;
    --asteapta) ASTEAPTA=1; shift ;;
    --uscat) USCAT=1; shift ;;
    --desprins) DESPRINS=1; shift ;;
    --strat-imagine-urmatoare) STRATURM=1; shift ;;
    --sistem) SISTEM=${2:-}; shift 2 ;;
    *) echo "argument necunoscut: $1"; exit 2 ;;
  esac
done
[ -n "$BAZA" ] && [ -n "$V" ] && [ -n "$SI" ] || {
  echo "folosire: $0 --baza <x.y.z> --versiune <x.y.z> --imagine <sha> [--actualizare <N>] [--unelte <sha>] [--ce-e-nou <fisier>] [--asteapta] [--uscat] [--desprins] [--strat-imagine-urmatoare] [--sistem \"<retete>\"]"; exit 2; }
echo "$BAZA" | grep -Eq '^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$' || { echo "OPRIT: baza trebuie sa fie x.y.z, nu $BAZA"; exit 2; }
echo "$V" | grep -Eq '^(0|[1-9][0-9]?)\.(0|[1-9][0-9]?)\.(0|[1-9][0-9]?)$' || {
  echo "OPRIT: versiunea trebuie sa fie x.y.z cu una sau doua cifre pe parte, fara 0 in fata (/etc/image-version), nu $V"; exit 2; }
[ -z "$N" ] || echo "$N" | grep -Eq '^[1-9][0-9]{0,2}$' || { echo "OPRIT: actualizarea trebuie sa fie un numar de la 1 la 999, nu $N"; exit 2; }
[ -z "$IMIN" ] || echo "$IMIN" | grep -Eq '^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$' || { echo "OPRIT: --imagine-minima trebuie sa fie x.y.z"; exit 2; }
case "$INOUA" in *$'\n'*) echo "OPRIT: motivul de la --imagine-noua are un singur rand"; exit 2 ;; esac
# retetele de sistem despartite printr-un singur spatiu (fara expandarea numelor de fisiere)
SISTEM=$(printf '%s' "$SISTEM" | tr -s ' \t\n' '   ' | sed 's/^ //; s/ $//')
NR=$(echo "$BAZA" | tr -d .)
NRV=$(echo "$V" | tr -d .)
FR=$RAD/feed-$NR
if [ -z "$N" ]; then
  # numarul intern: dupa cel mai mare dosar actualizare-<N> facut (cu stare.json) al bazei
  ULT=$(for d in "$FR"/actualizare-*; do [ -f "$d/stare.json" ] && basename "$d"; done 2>/dev/null \
    | sed -n 's/^actualizare-\([1-9][0-9]*\)$/\1/p' | sort -n | tail -1)
  N=$(( ${ULT:-0} + 1 ))
fi
OE=$O/oe-$NR.sh
EXP=$O/exporta-skin-$NR.sh
ML=$B/meta-local-$NR
SURSA=$ML/SURSA-$NR.txt
BD=$B/builds/hds$NR/u57
CD=$B/builds/hds$NR/actualizari
CDC=/oe/build-enviroment/builds/hds$NR/actualizari
CONF=$CD/actualizare-$N.conf
CONFC=$CDC/actualizare-$N.conf
FD=$FR/actualizare-$N
J=$FR/jurnale
IDX=$BD/tmp/sysroots-components/x86_64/opkg-utils-native/usr/bin/opkg-make-index
ANT=
[ "$N" -gt 1 ] && ANT=$FR/actualizare-$((N - 1))

echo "=== 1. baza $BAZA (strat meta-local-$NR, build hds$NR); versiunea $V (actualizarea interna $N)"
for f in "$OE" "$SURSA" "$O/feed_actualizare.py"; do [ -f "$f" ] || { echo "OPRIT: lipseste $f"; exit 1; }; done
ARGV2=(versiune --baza "$BAZA" --versiune "$V")
if [ -n "$ANT" ]; then
  [ -f "$ANT/stare.json" ] || { echo "OPRIT: lipseste $ANT (feedul e cumulativ: N se face peste N-1)"; exit 1; }
  ARGV2+=(--anterioara "$ANT")
fi
VER=$(python3 "$O/feed_actualizare.py" "${ARGV2[@]}" 2>&1); COD=$?
echo "$VER" | sed 's/^/  /'
[ "$COD" = 0 ] || { echo "OPRIT: versiunea $V nu se poate da acestei actualizari"; exit 1; }
for x in "$B/meta-local-$NRV" "$B/builds/hds$NRV"; do
  [ ! -e "$x" ] || { echo "OPRIT: exista $x: versiunea $V e deja a unei imagini (alt numar, sau imagine noua)"; exit 1; }
done
[ -d "$BD/conf" ] || { echo "OPRIT: lipseste $BD/conf"; exit 1; }
SU0=$(sed -n 's/^hdsatelit-unelte: \([0-9a-f]\{40\}\) .*/\1/p' "$SURSA")
SI0=$(sed -n 's/^hdsatelit-image .*: \([0-9a-f]\{40\}\)$/\1/p' "$SURSA")
[ -n "$SU0" ] && [ -n "$SI0" ] || { echo "OPRIT: $SURSA nu are comiterile bazei"; exit 1; }
RB=$ML/recipes-local/enigma2-hdsatelit/enigma2-hdsatelit.bb
RAMURA=$(sed -n 's/^SRC_URI = "git:\/\/\/hds\/hdsatelit-image;protocol=file;branch=\([^";]*\)"$/\1/p' "$RB")
[ -n "$RAMURA" ] || { echo "OPRIT: nu gasesc ramura in $RB"; exit 1; }
grep -qxF "SRCREV = \"$SI0\"" "$RB" || { echo "OPRIT: reteta din strat nu e fixata pe $SI0"; exit 1; }
MAN=$(ls -t "$BD"/tmp/deploy/images/u57/hdsatelit-"$BAZA"-*.manifest 2>/dev/null | head -1)
[ -n "$MAN" ] || { echo "OPRIT: lipseste manifestul imaginii $BAZA in $BD/tmp/deploy/images/u57"; exit 1; }
PVB=$(awk '$1 == "enigma2-hdsatelit" { print $3 }' "$MAN")
echo "  imaginea: $SI0 (ramura $RAMURA), unelte $SU0"
echo "  manifest: $MAN ($(wc -l < "$MAN") pachete; enigma2-hdsatelit $PVB)"

echo "=== 2. comiterea imaginii"
SI=$("${GI[@]}" rev-parse --verify --quiet "$SI^{commit}") || { echo "OPRIT: $SI nu exista in hdsatelit-image"; exit 1; }
"${GI[@]}" merge-base --is-ancestor "$SI" "refs/heads/$RAMURA" || { echo "OPRIT: $SI nu e pe ramura $RAMURA (bitbake ar cadea la fetch)"; exit 1; }
"${GI[@]}" merge-base --is-ancestor "$SI0" "$SI" || { echo "OPRIT: $SI nu vine dupa comiterea bazei $SI0"; exit 1; }
[ "$SI" != "$SI0" ] || { echo "OPRIT: $SI e chiar comiterea bazei; nimic de actualizat in enigma2-hdsatelit"; exit 1; }
AC=$("${GI[@]}" show "$SI:configure.ac" | grep -m1 '^AC_INIT')
# AC_INIT = versiunea: /etc/image-version (in pachetul enigma2-hdsatelit) da versiunea din "Despre" si "Ce e nou"
echo "$AC" | grep -qF "[$V]" || { echo "OPRIT: la $SI, configure.ac are $AC; versiunea $V cere AC_INIT [$V]"; exit 1; }
NC=$("${GI[@]}" rev-list --count "$SI0..$SI")
echo "  $SI: $("${GI[@]}" show -s --format='%ci %s' "$SI" | cut -c1-120)"
echo "  $NC comiteri dupa baza; $AC"
CFG=$("${GI[@]}" diff --name-only "$SI0" "$SI" -- configure.ac | wc -l)
[ "$CFG" = 0 ] || echo "  ATENTIE: configure.ac s-a schimbat dupa baza; dependintele noi le verifica feed_actualizare.py din pachet"
# "Ce e nou" pe versiuni (stare.json "versiuni"): din jurnalul imaginii de la $SI, versiunile de dupa baza pana la $V
JV=$(mktemp /tmp/hds-jurnal-versiuni.XXXXXX) || { echo "OPRIT: nu pot face un fisier temporar pentru jurnal"; exit 1; }
trap 'rm -f "$JV"' EXIT
# o versiune cu o parte de doua cifre (0.3.10): imaginea de la $SI scrie version= de 19 cifre (Makefile.am) si il citeste
# (Components/HdsJurnalVersiuni.py); altfel /etc/image-version ar iesi cu 17 cifre, necitit de nimeni. Un fisier lipsa
# la $SI ajunge gol la feed_actualizare.py, care atunci opreste versiunea de doua cifre.
FORMA=$(python3 "$O/feed_actualizare.py" forma --versiune "$V" --makefile <("${GI[@]}" show "$SI:Makefile.am" 2> /dev/null) \
  --cititor <("${GI[@]}" show "$SI:lib/python/Components/HdsJurnalVersiuni.py" 2> /dev/null) 2>&1); COD=$?
echo "$FORMA" | sed 's/^/  /'
[ "$COD" = 0 ] || { echo "OPRIT: imaginea de la $SI nu tine versiunea $V in /etc/image-version"; exit 1; }
"${GI[@]}" show "$SI:data/jurnal-versiuni.json" > "$JV" 2> /dev/null || { echo "OPRIT: la $SI lipseste data/jurnal-versiuni.json"; exit 1; }
NOU=$(python3 "$O/feed_actualizare.py" noutati --jurnal "$JV" --baza "$BAZA" --versiune "$V" 2>&1); COD=$?
echo "$NOU" | sed 's/^/  /'
[ "$COD" = 0 ] || { echo "OPRIT: jurnalul versiunilor de la $SI nu da noutatile versiunii $V pentru stare.json"; exit 1; }
# build-ul versiunii $V din jurnal nu poate fi mai nou decat cel scris in /etc/image-version (data comiterii $SI, ca in
# Makefile.am): "Ce e nou" alege versiunea instalata dupa el (HdsJurnalVersiuni.versiunea_care_ruleaza), deci un
# build din jurnal de dupa comitere ar arata pe receptor versiunea de dinainte ca instalata
DC=$("${GI[@]}" log -1 --format=%cd --date=format:%Y%m%d%H%M "$SI")
JB=$(python3 -c 'import json, sys; j = json.load(open(sys.argv[1], encoding="utf-8")); print(next((v.get("build", "") for v in j["versiuni"] if v.get("versiune") == sys.argv[2]), ""))' "$JV" "$V")
[ -n "$JB" ] || { echo "OPRIT: jurnalul versiunilor de la $SI nu are build pentru $V"; exit 1; }
[ "${JB: -12}" -le "$DC" ] || { echo "OPRIT: build-ul lui $V din jurnal ($JB) e de dupa comiterea $SI ($DC, data din /etc/image-version)"; exit 1; }
echo "  build-ul lui $V din jurnal ($JB) nu e de dupa comiterea imaginii ($DC)"
# inelul de chei al imaginii de la $SI (Components/HdsSemnatura.py; gol la o comitere de dinainte de semnare): cheia
# principala din dosarul privat trebuie sa fie in el, altfel receptoarele care instaleaza actualizarea n-ar mai primi
# urmatoarele (semnate cu ea)
INEL=$(mktemp /tmp/hds-inel.XXXXXX) || { echo "OPRIT: nu pot face un fisier temporar pentru inelul de chei"; exit 1; }
trap 'rm -f "$JV" "$INEL"' EXIT
"${GI[@]}" show "$SI:lib/python/Components/HdsSemnatura.py" > "$INEL" 2> /dev/null || : > "$INEL"
CH=$(python3 "$O/feed_actualizare.py" cheie --inel "$INEL" 2>&1); COD=$?
echo "$CH" | sed 's/^/  /'
[ "$COD" = 0 ] || { echo "OPRIT: cheia de semnare nu e buna pentru imaginea de la $SI"; exit 1; }

echo "=== 3. comiterea uneltelor (strat si skin)"
[ -n "$SU" ] || SU=$SU0
SU=$("${GU[@]}" rev-parse --verify --quiet "$SU^{commit}") || { echo "OPRIT: comiterea uneltelor nu exista"; exit 1; }
"${GU[@]}" merge-base --is-ancestor "$SU0" "$SU" || { echo "OPRIT: $SU nu vine dupa comiterea uneltelor a bazei $SU0"; exit 1; }
# bitbake foloseste copia stratului din WSL ($ML, facuta din $SU0); de la $SU se ia numai skinul. Proba stratului
# (feed_actualizare.py strat) lasa, spuse cu motivul, doua schimbari care nu ating pachetele actualizarii: o reteta
# noua care nu e in imaginea bazei (hdsatelit-feed) si datele listei licentelor (files/hds-licente, citite numai la
# constructia imaginii); orice alta schimbare a stratului opreste.
STRAT=$(python3 "$O/feed_actualizare.py" strat --depozit "$RU" --baza-unelte "$SU0" --unelte "$SU" --manifest "$MAN" \
  --strat "$PM" --sistem "$SISTEM" 2>&1); COD=$?
[ -z "$STRAT" ] || echo "$STRAT" | sed 's/^/  /'
STRATTXT="stratul fara schimbari care cer imagine noua"
if [ "$COD" != 0 ]; then
  if [ "$STRATURM" = 1 ]; then
    STRATTXT="stratul are schimbari pentru imaginea urmatoare, lasate (--strat-imagine-urmatoare; bitbake ia stratul bazei)"
    echo "  ATENTIE: schimbarile de mai sus din strat (GRESEALA) nu intra in actualizare (--strat-imagine-urmatoare): bitbake foloseste copia stratului bazei $ML$([ -n "$SISTEM" ] && echo "; intra numai dosarele retetelor de sistem ($SISTEM), prin construieste-sistem.sh")"
  else
    echo "OPRIT: stratul s-a schimbat fata de baza (strat nou = imagine noua, nu actualizare prin pachete; daca sunt retetele imaginii urmatoare: --strat-imagine-urmatoare)"; exit 1
  fi
fi
SKIN=0
[ -z "$("${GU[@]}" diff --name-only "$SU0" "$SU" -- "$PS")" ] || SKIN=1
echo "  unelte $SU; $STRATTXT; skinul $([ $SKIN = 1 ] && echo SCHIMBAT || echo neschimbat)"

echo "=== 3b. fara numele altor imagini"
# unelte/stb/verifica_fara_concurenti.py: niciun nume de imagine, interfata, plugin sau skin concurent in imagine si
# in pachetul skinului la $SI / $SU (exceptiile legale in teste/fara_concurenti_exceptii.txt, comise la $SU)
FC=$(python3 "$RU/unelte/stb/verifica_fara_concurenti.py" --imagine "$RI" --rev-imagine "$SI" \
  --unelte "$RU" --rev-unelte "$SU" 2>&1); COD=$?
echo "$FC" | tail -n 40 | sed 's/^/  /'
[ "$COD" = 0 ] || { echo "OPRIT: $SI / $SU poarta numele altor imagini (vezi mai sus)"; exit 1; }

echo "=== 3c. limbile complete au toate textele"
# unelte/stb/verifica_limbi_complete.py: fiecare limba din LIMBI_COMPLETE (Components/Language.py) are, la $SI, orice
# text activ din po/ro.po, tradus, fara fuzzy; altfel omul ar vedea romana in meniurile limbii lui
LC=$(python3 "$RU/unelte/stb/verifica_limbi_complete.py" --imagine "$RI" --rev-imagine "$SI" 2>&1); COD=$?
echo "$LC" | tail -n 40 | sed 's/^/  /'
[ "$COD" = 0 ] || { echo "OPRIT: la $SI, limbile complete nu au toate textele din ro.po (vezi mai sus)"; exit 1; }

echo "=== 4. iesirea si conful"
[ ! -e "$FD" ] || { echo "OPRIT: $FD exista deja; nu scriu peste o actualizare facuta"; exit 1; }
if [ -n "$CEN" ]; then
  [ -f "$CEN" ] || { echo "OPRIT: lipseste fisierul Ce e nou $CEN"; exit 1; }
  iconv -f utf-8 -t utf-8 "$CEN" > /dev/null 2>&1 || { echo "OPRIT: $CEN nu e UTF-8"; exit 1; }
fi
RETETE=enigma2-hdsatelit
TEXT="# versiunea $V (actualizarea interna $N a bazei $BAZA), scris de construieste-pachete.sh $(date '+%Y-%m-%d %H:%M:%S'); citit cu bitbake -R
# imaginea $SI ($NC comiteri dupa $SI0), unelte $SU
SRCREV:pn-enigma2-hdsatelit = \"$SI\"
PV:pn-enigma2-hdsatelit = \"$V+git\${SRCPV}\""
if [ "$SKIN" = 1 ]; then
  RETETE="$RETETE hdsatelit-skin"
  SKD=$CD/skin-$SU
  SKC=$CDC/skin-$SU
  TEXT="$TEXT
SRC_URI:pn-hdsatelit-skin = \"file://$SKC/usr;subdir=skin\"
S:pn-hdsatelit-skin = \"\${UNPACKDIR}/skin$SKC/usr\"
PKGR:pn-hdsatelit-skin = \"r0.hds$N\""
fi
echo "  retete: $RETETE"
if [ -n "$SISTEM" ]; then
  echo "  pachete de sistem (construieste-sistem.sh, din stratul de la $SU): $SISTEM"
  ARGS_SIS=(--baza "$BAZA" --retete "$SISTEM" --unelte "$SU" --lista "$J/sistem-$N.txt")
  [ -n "$ANT" ] && ARGS_SIS+=(--anterioara "$ANT")
  bash "$O/construieste-sistem.sh" "${ARGS_SIS[@]}" --uscat 2>&1 | grep -v '^=== MOD' | sed 's/^/  | /'
  [ "${PIPESTATUS[0]}" = 0 ] || { echo "OPRIT: pachetele de sistem nu se pot face (vezi mai sus)"; exit 1; }
fi
echo "  conf: $CONF"
echo "$TEXT" | sed 's/^/    | /'
echo "  iesire: $FD$([ -n "$ANT" ] && echo " (peste $ANT)")"
[ -f "$IDX" ] || { echo "OPRIT: lipseste $IDX (opkg-utils-native din hds$NR)"; exit 1; }
if [ "$USCAT" = 1 ]; then
  echo "=== MOD USCAT: nimic scris, bitbake nepornit"; exit 0
fi

if [ "$DESPRINS" = 1 ]; then
  mkdir -p "$J" || { echo "OPRIT: nu pot face $J"; exit 1; }
  JL=$J/construieste-pachete-$N.log
  ARG=()
  for a in "${ARGV[@]}"; do [ "$a" = "--desprins" ] || ARG+=("$a"); done
  # numarul intern ales acum ramane acelasi in rularea desprinsa
  case " ${ARGV[*]} " in *" --actualizare "*) ;; *) ARG+=(--actualizare "$N") ;; esac
  setsid -f nohup bash "$O/$(basename "$0")" "${ARG[@]}" > "$JL" 2>&1 < /dev/null
  sleep 2
  echo "pornit desprins (setsid -f nohup); jurnalul $JL (sfarsitul bun: ACTUALIZARE GATA)"
  exit 0
fi

ocupat() {
  if [ "${OE##*/}" = oe-060.sh ]; then
    # cel mult doua constructii odata, niciodata in acelasi dosar (paza-build-060.sh, hotarat 26.10.2026)
    . "$O/paza-build-060.sh"
    alt_build_in "$(dosar_build_060)"
    return
  fi
  [ -n "$(docker ps -q --filter ancestor=hdsatelit/oe-build:5.6)" ] && return 0
  pgrep -f 'bin/bitbake|bitbake-server|bitbake-worker' > /dev/null 2>&1
}
if ocupat; then
  if [ "$ASTEAPTA" = 1 ]; then
    T0=$(date +%s)
    while ocupat; do
      [ $(( $(date +%s) - T0 )) -lt 28800 ] || { echo "OPRIT: alt build ruleaza de peste 8 ore"; exit 1; }
      echo "  $(date '+%H:%M:%S') ruleaza alt build; astept"
      sleep 60
    done
  else
    echo "OPRIT: ruleaza deja un build in acelasi dosar sau doua pe PC; --asteapta asteapta sa se termine"; exit 1
  fi
fi

mkdir -p "$CD" "$J" "$FR" || { echo "OPRIT: nu pot face dosarele"; exit 1; }
if [ "$SKIN" = 1 ]; then
  echo "=== skinul la $SU"
  bash "$EXP" "$SU" || { echo "OPRIT: exportul skinului a cazut"; exit 1; }
  if [ ! -d "$SKD/usr" ]; then
    rm -rf "$SKD.partial"; mkdir -p "$SKD.partial"
    cp -a "$HOME/hds/skin-$NR/$SU/usr" "$SKD.partial/" && cp -p "$HOME/hds/skin-$NR/$SU/md5.txt" "$SKD.partial/" \
      && mv "$SKD.partial" "$SKD" || { echo "OPRIT: copia skinului in $SKD a cazut"; exit 1; }
  fi
  ( cd "$SKD" && md5sum -c --quiet md5.txt ) || { echo "OPRIT: copia skinului din $SKD nu se potriveste cu md5.txt"; exit 1; }
fi
printf '%s\n' "$TEXT" > "$CONF.nou" && mv "$CONF.nou" "$CONF" || { echo "OPRIT: nu pot scrie $CONF"; exit 1; }

PSIS=()
if [ -n "$SISTEM" ]; then
  echo "=== 4b. $(date '+%H:%M:%S') pachetele de sistem: $SISTEM (jurnalul $J/sistem-$N.log)"
  bash "$O/construieste-sistem.sh" "${ARGS_SIS[@]}" > "$J/sistem-$N.log" 2>&1
  COD=$?
  sed -n '/^=== 6/,$p' "$J/sistem-$N.log" | sed 's/^/  /'
  [ $COD -eq 0 ] || { tail -20 "$J/sistem-$N.log"; echo "OPRIT la pachetele de sistem (vezi $J/sistem-$N.log)"; exit 1; }
  mapfile -t PSIS < "$J/sistem-$N.txt"
fi

echo "=== 5. $(date '+%H:%M:%S') bitbake $RETETE (jurnalul $J/bitbake-actualizare-$N.log)"
HDS_SKIN_SHA=$SU0 bash "$OE" ". ./env.source && bitbake -R $CONFC $RETETE" > "$J/bitbake-actualizare-$N.log" 2>&1
COD=$?
echo "=== $(date '+%H:%M:%S') bitbake gata, cod $COD"
tail -5 "$J/bitbake-actualizare-$N.log"
grep -E '^(WARNING|ERROR)' "$J/bitbake-actualizare-$N.log" | cut -c1-220 | sed 's/^/   /'
[ $COD -eq 0 ] || { echo "OPRIT la bitbake"; exit $COD; }

echo "=== 6. pachetele si feedul"
D=$BD/tmp/deploy/ipk
PK=()
alege() {
  local gasite=("$@")
  [ ${#gasite[@]} -eq 1 ] && [ -f "${gasite[0]}" ] || { echo "OPRIT: astept un singur fisier, gasit: ${gasite[*]}"; exit 1; }
  PK+=("${gasite[0]}")
}
shopt -s nullglob
alege "$D"/*/enigma2-hdsatelit_"$V"+git*_*.ipk
# enigma2-plugin-extensions-hdssubtitledownloader nu mai intra: din 0.3.2 codul e in enigma2-hdsatelit, iar
# feed_actualizare.py il scoate din feedul cumulativ (PACHETE_DESFIINTATE) si refuza un pachet nou cu numele lui
[ "$SKIN" = 1 ] && alege "$D"/*/hdsatelit-skin_*-*.hds"$N"_*.ipk
TOATE=("$D"/*/enigma2-hdsatelit_*.ipk)
echo "  enigma2-hdsatelit in deploy: ${#TOATE[@]} fisier(e): $(for f in "${TOATE[@]}"; do basename "$f"; done | tr '\n' ' ')"
shopt -u nullglob
for f in "${PSIS[@]}"; do
  [ -f "$f" ] || { echo "OPRIT: lipseste pachetul de sistem $f"; exit 1; }
  PK+=("$f")
done
for f in "${PK[@]}"; do echo "  $(basename "$f")"; done
ARGF=(aduna --baza "$BAZA" --versiune "$V" --actualizare "$N" --manifest "$MAN" --iesire "$FD" --index "$IDX" --imagine "$SI" --unelte "$SU")
[ -n "$ANT" ] && ARGF+=(--anterioara "$ANT")
ARGF+=(--jurnal "$JV")
[ -n "$CEN" ] && ARGF+=(--ce-e-nou "$CEN")
[ -n "$IMIN" ] && ARGF+=(--imagine-minima "$IMIN")
[ -n "$INOUA" ] && ARGF+=(--imagine-noua "$INOUA")
python3 "$O/feed_actualizare.py" "${ARGF[@]}" "${PK[@]}" || { echo "OPRIT: feedul nu s-a facut"; exit 1; }
python3 "$O/feed_actualizare.py" verifica "$FD" || { echo "OPRIT: verificarea feedului a cazut"; exit 1; }
# fara nume interne (unealta de lucru, ramura git de lucru) in pachetele care ajung pe receptoare: executabile,
# scripturi, metadate; zstd-ul build-ului pentru data.tar.zst cand python3 nu-l stie singur
HDS_ZSTD=$BD/tmp/sysroots-components/x86_64/zstd-native/usr/bin/zstd python3 "$O/feed_actualizare.py" nume-interne "$FD" \
  || { echo "OPRIT: pachetele actualizarii au nume interne (vezi mai sus)"; exit 1; }
echo "=== 7. semnatura"
python3 "$O/feed_actualizare.py" semneaza "$FD" --inel "$INEL" || { echo "OPRIT: semnatura feedului a cazut"; exit 1; }
cp -p "$CONF" "$FD/../jurnale/actualizare-$N.conf"
if [ "${HDS_FARA_CVE:-0}" = 1 ]; then
  echo "=== 8. CVE: sarit (HDS_FARA_CVE=1)"
else
  echo "=== 8. $(date '+%H:%M:%S') gaurile de securitate cunoscute (CVE), numai raport (nu opreste): $J/cve-$V"
  ARGC=()
  # cu pachete de sistem: stratul lor (build-ul construieste-sistem.sh), verificat in builds/cve<NR>s
  [ -n "$SISTEM" ] && ARGC+=(--build-sursa "$B/builds/hds$NR/actualizari/sistem/u57" --build-cve "cve${NR}s")
  timeout 5400 python3 "$RU/unelte/securitate/verifica_cve.py" tot --baza "$BAZA" --iesire "$J/cve-$V" "${ARGC[@]}"
  COD=$?
  echo "=== $(date '+%H:%M:%S') CVE: cod $COD$( [ $COD -ne 0 ] && echo ' (ATENTIE: raportul n-a iesit intreg; actualizarea e gata oricum)')"
  grep -h -m1 'CVE nepatchuite' "$J/cve-$V"/raport-cve-*.md 2>/dev/null | tail -1 | sed 's/^/    /'
fi
echo "=== $(date '+%H:%M:%S') ACTUALIZARE GATA: versiunea $V, $FD"
cat "$FD/md5-feed.txt"
