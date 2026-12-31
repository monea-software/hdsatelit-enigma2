#!/bin/bash
# construieste-in-coada.sh: reteta netsurf-fb (navigatorul mic si pluginul HdsNavigatorMic) construita in bitbake pentru
# cate un model din fiecare arhitectura a feedului, ca pas `script` al cozii CNS0412A (unelte/stb/coada_constructii.sh).
# NSF0512A, 05.12.2026 (Eduard 22:09: navigatorul mic pe toate receptoarele, ca plugin optional in feed).
#
# Ia singur ambele zavoare (ZAVOR-BITBAKE.txt si ZAVOR-BITBAKE-2.txt), ca puntea TRP0312A; coduri pentru coada:
#   0 facut; 4 alt bitbake viu; 5 zavor ocupat; 6/7 zavorul luat de altcineva in acelasi timp; 20 sub 12 GiB pe D: sau E:;
#   altul = cazut (jurnalele in R/NSF0512A/coada/).
# Pentru fiecare cheie: dosarul builds/hds070/<cheie> (facut cu fa-dosar-build-60.sh daca lipseste), skinul si stratul din
# comiterea data (exporta-skin-060.sh, pregateste-strat-60.sh, ca pasul serviceapp al cozii), apoi NUMAI
# `bitbake netsurf-fb`. Pachetele netsurf-fb_*.ipk si enigma2-plugin-extensions-hdsnavigatormic_*.ipk se copiaza in
# R/NSF0512A/feed/<cheie>/ cu SHA256SUMS si CONTROL.txt (campurile control ale fiecarui pachet). Nimic publicat.
# Uneltele (oe-60.sh si celelalte) sunt cele din main de acum: ~/oe/nsf0512a-ob-<sha9> (git archive, ca ob_din din coada).
#
# Folosire: bash construieste-in-coada.sh <sha-strat> <sha-imagine> <ramura-imagine> [chei...]
#   cheile implicite: vusolose (mips32el), sf8008 (cortexa15hf-neon-vfpv4), zgemmah82hplus (armv7ahf, fara NEON)
set -uo pipefail
SU=${1:?sha strat}; SI=${2:?sha imagine}; RAM=${3:?ramura imaginii}; shift 3
CHEI=${*:-vusolose sf8008 zgemmah82hplus}
RU=$HDS_RADACINA/hdsatelit-unelte
RI=$HDS_RADACINA/hdsatelit-image
R=$RU/receptor/imagine-hdsatelit/lucru-sesiune/paralel-1111b/runda-0013
BE=$HOME/oe/build-enviroment-60
Z1=$RU/receptor/ZAVOR-BITBAKE.txt
Z2=$RU/receptor/ZAVOR-BITBAKE-2.txt
J=$R/NSF0512A/coada; OUT=$R/NSF0512A/feed
TOKEN=NSF0512A:$$:$(date +%s)
mkdir -p "$J" "$OUT"
GU=(git -c safe.directory='*' -C "$RU"); GI=(git -c safe.directory='*' -C "$RI")
log() { printf '%s %s\n' "$(date '+%d.%m %H:%M:%S')" "$*" | tee -a "$J/coada.log"; }
ultim() { tail -1 "$1" | tr -d '\r'; }
bitbake_viu() { pgrep -af 'bin/bitbak[e]|bitbake-serve[r]|bitbake-worke[r]' >/dev/null; }
disc_bun() {
	local d a
	for d in /mnt/d /mnt/e; do
		a=$(df -B1 --output=avail "$d" | tail -1 | tr -dc '0-9')
		[ "${a:-0}" -ge 12884901888 ] || return 1
	done
}

SUF=$("${GU[@]}" rev-parse --verify --quiet "$SU^{commit}") || { log "comiterea stratului $SU nu exista"; exit 2; }
SIF=$("${GI[@]}" rev-parse --verify --quiet "$SI^{commit}") || { log "comiterea imaginii $SI nu exista"; exit 2; }
"${GI[@]}" merge-base --is-ancestor "$SIF" "$RAM" || { log "$SIF nu e pe ramura $RAM"; exit 2; }
"${GU[@]}" cat-file -e "$SUF:receptor/imagine-hdsatelit/oe-build/meta-local/recipes-local/netsurf-fb/netsurf-fb_3.11.bb" \
	|| { log "stratul $SUF nu are reteta netsurf-fb"; exit 2; }
MAIN=$("${GU[@]}" rev-parse main)
OB=$HOME/oe/nsf0512a-ob-${MAIN:0:9}
if [ ! -f "$OB/oe-60.sh" ]; then
	mkdir -p "$OB" && "${GU[@]}" archive "$MAIN" receptor/imagine-hdsatelit/oe-build | tar -x --strip-components=3 -C "$OB" \
		|| { log "nu pot face uneltele $OB"; exit 2; }
	echo "$MAIN" > "$OB/COMITERE-MAIN"
fi

disc_bun || { log "sub 12 GiB pe D: sau E:, nu pornesc"; exit 20; }
for z in "$Z1" "$Z2"; do [[ "$(ultim "$z")" == liber* ]] || { log "zavor ocupat: $(ultim "$z" | cut -c1-120)"; exit 5; }; done
! bitbake_viu || { log "alt bitbake viu"; exit 4; }
for z in "$Z1" "$Z2"; do
	printf 'ocupat de la %s (%s: bitbake netsurf-fb (navigatorul mic) pe %s, numai reteta, fara imagine si fara flash; scriu liber la sfarsit)\n' \
		"$(date '+%H:%M:%S %d.%m.%Y')" "$TOKEN" "$CHEI" >> "$z"
done
fin() {
	local rc=$?
	for z in "$Z1" "$Z2"; do
		[[ "$(ultim "$z")" != *"$TOKEN"* ]] || printf 'liber de la %s (%s: netsurf-fb cod %s)\n' "$(date '+%H:%M:%S %d.%m.%Y')" "$TOKEN" "$rc" >> "$z"
	done
	log "sfarsit cod $rc"
}
trap fin EXIT
sleep 15
for z in "$Z1" "$Z2"; do [[ "$(ultim "$z")" == *"$TOKEN"* ]] || exit 6; done
! bitbake_viu || exit 7

cazut=""
for k in $CHEI; do
	jf=$J/$k-$(date +%m%d-%H%M).log
	disc_bun || { log "$k: sub 12 GiB, ma opresc"; exit 20; }
	log "$k: pregatesc (strat ${SUF:0:9}, imagine ${SIF:0:9} $RAM, unelte ${MAIN:0:9})"
	(
		set -e
		export HDS_MASINA_60="$k" HDS_IMAGINE_REPO="$RI"
		. "$OB/model-60.sh" > /dev/null
		[ -d "$BE/builds/hds070/$HDS_60_CHEIE/conf" ] || bash "$OB/fa-dosar-build-60.sh"
		bash "$OB/exporta-skin-060.sh" "$SUF"
		bash "$OB/pregateste-strat-60.sh" --unelte "$SUF" --imagine "$SIF" --ramura "$RAM" --versiune 0.8.0 --din-nou
		exec env OE_CPUS=12 OE_MEM=28g BB_NUMBER_THREADS=4 PARALLEL_MAKE='-j 8' bash "$OB/oe-60.sh" ". ./env.source && bitbake netsurf-fb"
	) > "$jf" 2>&1 < /dev/null
	rc=$?
	if [ "$rc" != 0 ]; then log "$k: CAZUT cod $rc (jurnal $(basename "$jf"))"; cazut="$cazut $k"; continue; fi
	c=$(export HDS_MASINA_60="$k"; . "$OB/model-60.sh" > /dev/null 2>&1; echo "$HDS_60_CHEIE")
	d=$OUT/$k; rm -rf "$d"; mkdir -p "$d"
	find "$BE/builds/hds070/$c/tmp/deploy/ipk" \( -name 'netsurf-fb_*.ipk' -o -name 'enigma2-plugin-extensions-hdsnavigatormic_*.ipk' \) -exec cp -t "$d/" '{}' +
	n=$(ls "$d"/*.ipk 2>/dev/null | wc -l)
	if [ "$n" -lt 2 ]; then log "$k: bitbake bun, dar am gasit $n pachete"; cazut="$cazut $k(pachete)"; continue; fi
	( cd "$d" && sha256sum ./*.ipk > SHA256SUMS && for p in ./*.ipk; do echo "== $p"; ar p "$p" control.tar.gz 2>/dev/null | tar -xzO ./control 2>/dev/null \
		|| ar p "$p" control.tar.xz 2>/dev/null | tar -xJO ./control 2>/dev/null; done > CONTROL.txt )
	log "$k: GATA, $n pachete in R/NSF0512A/feed/$k/ ($(grep -h '^Architecture:' "$d/CONTROL.txt" | sort -u | tr '\n' ' '))"
done
[ -z "$cazut" ] || { log "cazut pe:$cazut"; exit 1; }
log "netsurf-fb construit pe $CHEI; pachetele in R/NSF0512A/feed/<cheie>/ cu SHA256SUMS si CONTROL.txt; nimic publicat"
exit 0
