# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
#
# PCF1812A 18.12.2026, HD Satelit OS (hdspc) only: the initramfs of the .iso mounts the DVD and the HDS-DATE stick with the
# automatic mount of udev-extraconf, which since FAQ1612E goes through /etc/udev/scripts/hds-check-mount (a python3 script).
# This initramfs gets only python3-core, which here holds no single-file modules (os, stat, subprocess are in python3-misc):
# the script fails, nothing is mounted under /run/media and the live start drops to a shell ("Cannot find rootfs.img file in
# /run/media/*"; QEMU probe of fe72236ed4, UEFI and BIOS). In this initramfs the mount is done directly, as before 0.8.1;
# the installed system and the receivers keep the check (their python3 is complete).
hds_initramfs_montare_directa() {
    f=${IMAGE_ROOTFS}${sysconfdir}/udev/scripts/mount.sh
    [ -f "$f" ] || return 0
    sed -i 's|/etc/udev/scripts/hds-check-mount \$MOUNT|$MOUNT|g' "$f"
    ! grep -q 'hds-check-mount' "$f" || bbfatal "hdspc initramfs: hds-check-mount is still called in mount.sh"
    sh -n "$f" || bbfatal "hdspc initramfs: mount.sh is not valid shell"
}
ROOTFS_POSTPROCESS_COMMAND:append:hdspc = " hds_initramfs_montare_directa"
