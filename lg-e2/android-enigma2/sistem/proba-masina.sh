#!/bin/bash
# E2A2412A: tries the start of the system on a real ARM kernel, in a virtual machine (qemu-system-arm, no television): the root filesystem of the application
# lies in /data/data/com.hdsatelit.tv/r of a machine that has nothing else, the user is not root and the filter of Android's applications is on.
# Uses the machine made in September (receptor/emulator/imagine-arm/09-qemu-system.sh, ~/imgarm/qsys: qemu, the Debian kernel and its modules).
#   wsl -u root -e bash proba-masina.sh FOLDER SCRIPT.sh [seconds]      FOLDER: sistem.tar, bin/ (compileaza.sh); the results stay there too
# SCRIPT.sh runs inside with R= the root; what it writes in $R/rezultate comes out in FOLDER/rezultate
set -eu
W=$1; SCRIPT=$2; T=${3:-240}; Q=${HDS_HOME:?}/imgarm/qsys; D=${DISC:-${HDS_HOME:?}/e2a2412a/disc.ext4}; mkdir -p "$(dirname "$D")"; I=$(mktemp -d); trap 'rm -rf "$I"' EXIT
# the disk (under 1 GB, in WSL: on F: it takes 15 minutes) is made once; after that only our own files, WORK/ale-noastre, are put over the ones in it. DISC_NOU=1 makes it again
if [ -f "$D" ] && [ -z "${DISC_NOU:-}" ]; then
	(cd "$W/ale-noastre"; find . -type f | sed 's#^\./##' | while read -r f; do
		c=; for x in $(echo "$(dirname "$f")" | tr / ' '); do c=$c/$x; echo "mkdir $c"; done
		printf 'rm /%s\nwrite %s /%s\nsif /%s mode 0100755\nsif /%s uid 10123\nsif /%s gid 10123\n' "$f" "$f" "$f" "$f" "$f" "$f"
	done > "$I/comenzi"; debugfs -w -f "$I/comenzi" "$D" > "$I/iesire" 2>&1; grep -i "error\|denied\|corrupt" "$I/iesire" | head -5 || true; rm -f "$I/comenzi" "$I/iesire")
else rm -f "$D"; mkfs.ext4 -q -F -E root_owner=10123:10123 -O ^has_journal -d "$W/sistem.tar" "$D" 1500M; fi
mkdir -p $I/{bin,lib,dev,proc,sys,mod,data/data/com.hdsatelit.tv/r}
cp $Q/ird/bin/busybox $I/bin/; cp -L $Q/ird/lib/* $I/lib/; cp $W/bin/filtru-android $W/bin/filtru-android-9 $I/bin/; cp "$SCRIPT" $I/proba.sh; cp "$(dirname "$0")"/proba-*.sh $I/
M=$(ls -d $Q/kernel/x/usr/lib/modules/*/kernel | head -1); k=0
for n in virtio_mmio virtio_blk crc16 mbcache jbd2 crc32c_generic libcrc32c ext4 failover net_failover virtio_net; do
	k=$((k + 1)); f=$(find $M -name "$n.ko.xz" | head -1); [ -z "$f" ] || xz -dc "$f" > $I/mod/$(printf %02d $k)-$n.ko
done
cat > $I/init <<'EOI'
#!/bin/busybox sh
export PATH=/bin; B=/bin/busybox
$B mount -t proc proc /proc; $B mount -t sysfs sys /sys; $B mount -t devtmpfs dev /dev; $B ln -s /proc/self/fd /dev/fd
for i in 1 2; do for m in /mod/*.ko; do $B insmod $m 2>/dev/null; done; done; $B sleep 1
export R=/data/data/com.hdsatelit.tv/r
$B mount -t ext4 /dev/vda $R || { echo "FARA DISC"; $B poweroff -f; }
[ -e $R/.al-nostru ] || { $B chown -R 10123:10123 $R; $B touch $R/.al-nostru; }
$B chmod 711 /data /data/data /data/data/com.hdsatelit.tv
$B rm -rf $R/rezultate; $B mkdir -p $R/rezultate; $B chown 10123:10123 $R/rezultate
$B ip link set lo up; $B ip link set eth0 up; $B ip addr add 10.0.2.15/24 dev eth0; $B ip route add default via 10.0.2.2
echo "nameserver 10.0.2.3" > $R/etc/resolv.conf; $B chown 10123:10123 $R/etc/resolv.conf
$B chmod 666 /dev/null /dev/zero /dev/random /dev/urandom /dev/tty
echo "== kernel $($B uname -r)"; $B date -s "$($B sed 's/.*data=\([0-9]*\).*/@\1/' /proc/cmdline)" > /dev/null
$B sh /proba.sh; echo "== END $?"; $B dmesg | $B grep -i "audit\|seccomp\|segfault\|sig=" | $B tail -20
$B sync; $B umount $R; $B poweroff -f
EOI
chmod +x $I/init
python3 "$(dirname "$0")/../../emulator/imagine-arm/cpio.py" c $I $W/initrd.gz
S=$(date +%s)
LD_LIBRARY_PATH=$Q/root/usr/lib/x86_64-linux-gnu nice -n 15 timeout $T $Q/root/usr/bin/qemu-system-arm -L $Q/root/usr/share/qemu -M virt -cpu cortex-a15 -smp ${NUCLEE:-4} -m ${MEM:-1024} \
	-kernel $(ls $Q/kernel/x/boot/vmlinuz-* | head -1) -initrd $W/initrd.gz -append "console=ttyAMA0 rw data=$S" \
	-drive file=$D,if=none,format=raw,id=hd -device virtio-blk-device,drive=hd -netdev user,id=n -device virtio-net-device,netdev=n \
	-display none -monitor none -serial file:$W/masina.log -no-reboot </dev/null > $W/qemu.log 2>&1 || echo "machine: code $?"
echo "$(($(date +%s) - S)) s"
# rdump creates the directory itself. Do not mask a failed extraction or an unfinished guest.
rm -rf "$W/rezultate"
debugfs -R "rdump /rezultate $W" "$D"
test -d "$W/rezultate" && grep -q '^== END 0' "$W/masina.log" || exit 1
