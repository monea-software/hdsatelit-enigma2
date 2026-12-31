#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Usage: bash proba-qemu.sh before|after CARD.img ALPINE_VIRT_DIR NEW_OUTPUT_DIR [SSH_PACKAGES.cpio.gz]
# Requires cpio, python3, mtools, qemu-img and qemu-system-aarch64.
# ALPINE_VIRT_DIR contains boot and lib/modules from linux-virt-6.12.123-r0 (aarch64).
set -euo pipefail
mode=$1
case "$mode" in before|after) ;; *) exit 2 ;; esac
card=$(realpath "$2")
virt=$(realpath "$3")
src=$(realpath "$(dirname "$0")/files")
ssh_archive=/dev/null
if [ "$#" -gt 4 ]; then ssh_archive=$(realpath "$5"); fi
mkdir "$4"
cd "$4"
umask 077
mkdir hw fix
python3 - "$card" "$virt" <<'PY'
from pathlib import Path
import gzip, struct, sys, zlib
card, virt = map(Path, sys.argv[1:])
with card.open("rb") as f:
    mbr = f.read(512)
    starts = [struct.unpack_from("<I", mbr, 454 + 16*i)[0] for i in range(3)]
    assert starts == [2048, 526336, 657408], starts
    base = starts[1]*512
    f.seek(base)
    header = f.read(2048)
    assert header[:8] == b"ANDROID!"
    kernel, _, size, _, _, _, _, page = struct.unpack_from("<8I", header, 8)
    assert page == 2048 and kernel + size < 64*1024**2
    f.seek(base + page + ((kernel + page - 1)//page)*page)
    Path("card.gz").write_bytes(f.read(size))
k = (virt/"boot/vmlinuz-virt").read_bytes()
offset = struct.unpack_from("<I", k, 8)[0]
Path("Image").write_bytes(zlib.decompress(k[offset:], 31))
root, = (virt/"lib/modules").glob("*/kernel")
modules = """drivers/block/virtio_blk net/core/failover drivers/net/net_failover drivers/net/virtio_net
net/packet/af_packet fs/fat/fat fs/fat/vfat fs/nls/nls_cp437 fs/nls/nls_iso8859-1 fs/nls/nls_utf8
fs/jbd2/jbd2 fs/mbcache crypto/crc32c_generic crypto/crc32_generic lib/crc16 fs/ext4/ext4"""
with open("hw/qemu-init", "w") as out:
    print("#!/bin/sh\nset -e", file=out)
    for module in modules.split():
        name = Path(module).name + ".ko"
        (Path("hw")/name).write_bytes(gzip.decompress((root/(module+".ko.gz")).read_bytes()))
        print("/sbin/insmod /"+name, file=out)
    print("exec /init", file=out)
PY
chmod +x hw/qemu-init
(cd hw; printf '%s\n' * | cpio -o -H newc -R 0:0 | gzip -1) > hw.gz
cat card.gz hw.gz > test.gz
if [ "$mode" = after ]; then
    mkdir -p fix/usr/lib/amlx3sd
    gzip -dc card.gz | cpio -i --to-stdout init > fix/init
    chmod +x fix/init
    sh "$src/install-x96.sh" fix/usr/lib/amlx3sd fix/init
    cat "$ssh_archive" >> test.gz
    (cd fix; printf '%s\n' init usr/lib/amlx3sd/x96* | cpio -o -H newc -R 0:0 | gzip -1) >> test.gz
fi

qemu-img create -f qcow2 -F raw -b "$card" disk.qcow2
# Leave the real slot's /sbin/init intact. Limit VM lifetime after the handoff.
rc=0
timeout -k 4 45 qemu-system-aarch64 ${QEMU_DATA:+-L "$QEMU_DATA"} \
    -M virt -cpu cortex-a53 -m 875 -smp 2 -display none -nic none -serial stdio \
    -monitor none -no-reboot -kernel Image -initrd test.gz \
    -append 'console=ttyAMA0 rdinit=/qemu-init loglevel=5' \
    -device virtio-blk-pci,drive=card -drive if=none,id=card,file=disk.qcow2,format=qcow2 \
    </dev/null >serial.log 2>&1 || rc=$?
[ "$rc" = 124 ] || [ "$rc" = 0 ] || exit "$rc"
qemu-img dd -f qcow2 -O raw if=disk.qcow2 of=fat.img bs=1M skip=1 count=257
mdir -i fat.img ::amlx3sd/ > fat.list
if [ "$mode" = before ]; then
    grep -aq 'Could not open the HDMI framebuffer' serial.log
    test "$(grep -ac 'menu ended without a choice' serial.log)" -ge 2
    if grep -aq 'AMLX3SD: starting' serial.log || grep -qi 'jurnal-' fat.list; then exit 1; fi
    echo "Reproduced framebuffer failure and recovery loop"
else
    grep -aq 'AMLX3SD: starting linuxrootfs1 from /dev/vda3' serial.log
    grep -aq 'INIT: version .* booting' serial.log
    mtype -i fat.img ::amlx3sd/jurnal-1.txt > journal.txt
    for marker in before-menu 'after-menu choice=1' 'switch_root pending linuxrootfs1' \
                  'menu.log' 'ir.log' 'Linux version' 'X96: automatic choice 1'; do
        grep -Fq "$marker" journal.txt
    done
    if grep -Eq '^--- (udhcpc|network|ssh)\.log' journal.txt; then exit 1; fi
    echo "Slot init running, FAT journal verified"
fi
