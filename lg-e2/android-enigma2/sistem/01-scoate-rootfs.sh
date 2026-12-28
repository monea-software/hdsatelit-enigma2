#!/bin/bash
# E2A2412A: takes the root filesystem of a finished armv7 receiver image (its .ext4, only read) and writes it as a tar for the Android application.
#   wsl -u root -e bash 01-scoate-rootfs.sh IMAGE.ext4 OUT.tar [folder inside the image, linuxrootfs1]
# Left out: what belongs to the board (kernel modules, firmware, boot loader files, GPU library) and the web browser, which draws on the board's own screen.
set -eu
IMG=$1; OUT=$2; SUB=${3-linuxrootfs1}
M=$(mktemp -d); mount -o loop,ro,noload "$IMG" "$M"; trap 'cd /; umount "$M"; rmdir "$M"' EXIT
cd "$M/$SUB"
tar --numeric-owner -cf "$OUT" \
  --exclude=./lib/modules --exclude=./lib/firmware --exclude=./boot --exclude=./usr/share/apploader.bin --exclude=./usr/lib/libMali.so \
  --exclude='./usr/lib/libWPEWebKit-2.0.so*' --exclude=./usr/lib/wpe-webkit-2.0 --exclude=./usr/libexec/wpe-webkit-2.0 --exclude=./usr/bin/hds-navigator \
  --exclude='./dev/*' --exclude='./proc/*' --exclude='./sys/*' .
ls -la "$OUT"; tar -tf "$OUT" | wc -l
