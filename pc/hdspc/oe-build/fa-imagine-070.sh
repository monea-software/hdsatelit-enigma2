#!/bin/bash
# fa-imagine-070.sh: imaginea completa 0.7.0 pe OE-Alliance 6.0 pentru Viper 4K V20 (u57), din comiterile date: exportul
# skinului, stratul refacut, bitbake hdsatelit-image desprins (ramane pornit si daca se intrerupe discutia).
# Scrie singur randurile "ocupat" si "liber" in receptor/ZAVOR-BITBAKE.txt.
# Folosire (WSL): bash fa-imagine-070.sh <sha-unelte> <sha-imagine> <ramura>
# Jurnalul: ~/oe/jurnale-60/hds070-imagine-<ora>.log, numele scris la sfarsit. Arhiva _mmc.zip iese in
# ~/oe/build-enviroment-60/builds/hds070/u57/tmp/deploy/images/u57/; dosarul de stick il face fa-stick-070.sh.
set -u
[ $# -eq 3 ] || { echo "folosire: $0 <sha-unelte> <sha-imagine> <ramura>"; exit 2; }
cd "$(dirname "$0")" || exit 1
Z=$HDS_RADACINA/hdsatelit-unelte/receptor/ZAVOR-BITBAKE.txt
tail -n 1 "$Z" | grep -q '^liber' || { echo "OPRIT: ZAVOR-BITBAKE nu e liber: $(tail -n 1 "$Z")"; exit 1; }
echo "ocupat de la $(date +%H:%M) ($(date +%d.%m.%Y); coordonatorul imaginii: hdsatelit-image 0.7.0 pentru V20, unelte $1, imagine $2)" >> "$Z"
bash exporta-skin-060.sh "$1" 2>&1 | tail -2
bash pregateste-strat-60.sh --unelte "$1" --imagine "$2" --ramura "$3" --din-nou 2>&1 | tail -3
if ! grep -q "$1" "$HOME/oe/build-enviroment-60/meta-local-hds/SURSA-60.txt"; then
	echo "liber de la $(date +%H:%M) ($(date +%d.%m.%Y); stratul nu e din $1, nu s-a construit nimic)" >> "$Z"
	echo "OPRIT: stratul nu e din $1"
	exit 1
fi
J=$HOME/oe/jurnale-60/hds070-imagine-$(date +%H%M).log
export Z
setsid -f nohup bash -c 'bash oe-60.sh ". ./env.source && bitbake hdsatelit-image"; c=$?; echo "liber de la $(date +%H:%M) ($(date +%d.%m.%Y); hdsatelit-image 0.7.0 pentru V20 terminat, cod $c)" >> "$Z"; echo "=== GATA cod $c"' > "$J" 2>&1 < /dev/null
echo "jurnal: $J"
