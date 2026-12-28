# E2A2412A, inside proba-masina.sh: proba-1; then Enigma2 under the filter, with its screen and keys going to aplicatia-proba.py; then once more, to see
# what it keeps in memory (masoara/sitecustomize.py)
B=/bin/busybox
$B sh /proba-1-pornire.sh > /p1.log 2>&1; $B cat /p1.log; $B cp /p1.log $R/rezultate/
F=/bin/filtru-android-9; L="$R/lib/ld-linux-armhf.so.3"; LP="$R/usr/lib:$R/lib:$R/usr/lib/pulseaudio"
export HDS_RAD=$R HDS_LIBP="$LP" PATH=/usr/bin:/bin:/usr/sbin:/sbin HOME=/home/root LANG=C.UTF-8 MALLOC_ARENA_MAX=2 GCONV_PATH=$R/usr/lib/gconv LOCPATH=$R/usr/lib/locale
for d in tmp run var/volatile/tmp var/volatile/log home/root/logs media/hdd dev/input dev/shm dev/dvb/adapter0 proc/stb rezultate/m; do $B mkdir -p $R/$d; done
for x in input/event0 dvb/adapter0/video0 dvb/adapter0/audio0; do $B ln -sf /dev/null $R/dev/$x; done
$B chown -R 10123:10123 $R/dev $R/proc $R/run $R/var/volatile $R/home $R/media $R/rezultate
run() {		# NAME KEYS SECONDS [VAR=VALUE ...]
	N=$1; K=$2; D=$3; shift 3
	FILTRU_PRELOAD=$R/usr/lib/hds/radacina.so $F $L --library-path "$LP" --argv0 python3 $R/usr/bin/python3 /usr/lib/hds/aplicatia-proba.py $N /rezultate "$K" 6 > $R/rezultate/aplicatia-$N.log 2>&1 &
	A=$!; $B sleep 5
	$B env "$@" HDS_ECRAN=$N FILTRU_PRELOAD=$R/usr/lib/hds/ecran.so:$R/usr/lib/hds/radacina.so $F $L --library-path "$LP" --argv0 /usr/bin/enigma2 $R/usr/bin/enigma2 > $R/rezultate/enigma2-$N.log 2>&1 &
	P=$!; i=0
	while [ $i -lt $D ]; do
		$B sleep 5; i=$((i + 5))
		[ -d /proc/$P ] || { wait $P; echo "ENIGMA2 $N ENDED BY ITSELF, code $? after $i s"; break; }
		case $((i % 60)) in 0) echo "$N $i s: $($B grep 'VmRSS\|RssAnon\|RssFile\|Threads' /proc/$P/status | $B tr -s '\t\n' '  ')";; esac
		if [ $N = m ]; then $B grep -q "masoara. written" $R/rezultate/enigma2-$N.log && break; else $B grep -q " done$" $R/rezultate/aplicatia-$N.log && break; fi
	done
	$B kill $P $A 2>/dev/null; $B sleep 3; $B kill -9 $P $A 2>/dev/null
	echo "=== $N: the application"; $B tail -45 $R/rezultate/aplicatia-$N.log; echo "=== $N: enigma2"; $B head -c 5000 $R/rezultate/enigma2-$N.log; echo; echo ...; $B tail -c 4000 $R/rezultate/enigma2-$N.log
}
run ecran "${TASTE:-139,108,108,352,174,352,108,174}" ${DURATA:-420}
$B grep -q "frame" $R/rezultate/aplicatia-ecran.log && run m "" ${DURATA2:-480} HDS_MASOARA=/rezultate/m HDS_MASOARA_LA=${MAS_LA:-300}
