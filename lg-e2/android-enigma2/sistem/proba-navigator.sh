# Inside proba-masina.sh with the engine and tmp/pagina.html from NAV2512A added to sistem.tar.
# No display, root privileges or network needed by the browser. The children inherit the same filter.
B=/bin/busybox
L=$R/lib/ld-linux-armhf.so.3
export HDS_RAD=$R HDS_LDSO=$L HDS_LIBP=$R/usr/lib:$R/lib:$R/usr/lib/pulseaudio HDS_PRE=$R/usr/lib/hds/radacina.so
export TMPDIR=/tmp XDG_RUNTIME_DIR=/tmp GIO_MODULE_DIR=$R/usr/lib/gio/modules GCONV_PATH=$R/usr/lib/gconv LOCPATH=$R/usr/lib/locale
export HOME=/home/root LANG=C.UTF-8 TZDIR=$R/usr/share/zoneinfo TZ=Europe/Bucharest MALLOC_ARENA_MAX=2 WPE_DISABLE_HARDWARE_ACCELERATION=1
$B mkdir -p $R/tmp $R/home/root $R/dev/shm $R/run
$B chown -R 10123:10123 $R/tmp $R/home $R/dev $R/run
cd $R/home/root
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
$B mkfifo /intrare
exec 3<>/intrare
failed=0
for api in 11 9; do
	F=/bin/filtru-android
	[ "$api" = 9 ] && F=$F-9
	echo "Android $api"
	$F $L --library-path "$HDS_LIBP" --preload "$HDS_PRE" --argv0 /usr/bin/hds-navigator $R/usr/bin/hds-navigator --cpu --efemer --latime 1280 --inaltime 720 --captura /rezultate/nav$api.ppm --captura-dupa-ms 5000 --iesire-dupa-s 90 file:///tmp/pagina.html <&3 > $R/rezultate/nav$api.log 2>&1
	rc=$?
	echo "exit $rc"
	[ "$rc" = 0 ] && $B grep -q '^filtru-android: .* calls allowed' "$R/rezultate/nav$api.log" && [ -s "$R/rezultate/nav$api.ppm" ] || failed=1
	$B tail -10 $R/rezultate/nav$api.log
	$B ls -l $R/rezultate/nav$api.ppm
done
exit "$failed"
