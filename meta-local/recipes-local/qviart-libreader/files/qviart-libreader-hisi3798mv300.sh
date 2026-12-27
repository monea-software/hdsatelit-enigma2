#!/bin/sh
# HD Satelit (Qviart OG 2S 4K, OGS1712A): the steps of the vendor script (rootfs grown, /boot mounted, libreader 720P_50),
# with one difference: libreader starts in the background and the boot waits at most 60 seconds for it to become a daemon
# (then the started program exits). On a board whose authorization check does not pass, libreader stays in its loop and
# rcS goes on (network, access, boot watch and diagnostics) instead of stopping at S05. Same body as
# octagon-libreader-hisi3798mv300.sh (the vendor scripts of both families are the same text).

echo extend rootfs to max size
resize2fs /dev/mmcblk0p16

echo "libreader start!!!"
mount /dev/mmcblk0p3 /boot/
/usr/bin/libreader 720P_50 &
hds_p=$!
hds_t=0
while kill -0 "$hds_p" 2>/dev/null && [ "$hds_t" -lt 60 ]; do
	sleep 1
	hds_t=$((hds_t + 1))
done
if kill -0 "$hds_p" 2>/dev/null; then
	echo "[hds-libreader] libreader did not become a daemon in ${hds_t} s (board check?): the start goes on"
	mkdir -p /home/root/logs 2>/dev/null
	echo "$(date '+%Y-%m-%d %H:%M:%S') S05: libreader nu a devenit demon in ${hds_t} s; pornirea a mers mai departe" \
		>> /home/root/logs/hds-libreader.log 2>/dev/null
fi
sleep 2
