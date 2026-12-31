# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
#
# HD Satelit OS (hdspc) only: the live start of the .iso finds its own medium through the automatic mount of udev-extraconf. That one mounts every
# partition of the computer for writing: the EFI partition, the Windows disk, and an ext4 disk also gets its journal replayed, all before the person
# has chosen anything. Here the script is replaced with ours, which mounts only the medium the system starts from, and read-only.
# It also needs no python3, so hds-check-mount (whose modules are not in this initramfs) is not called any more.
do_rootfs[file-checksums] += "${THISDIR}/files/hdspc-initramfs-mount.sh:True"
HDS_INITRAMFS_MOUNT := "${THISDIR}/files/hdspc-initramfs-mount.sh"
hds_initramfs_only_own_medium() {
    f=${IMAGE_ROOTFS}${sysconfdir}/udev/scripts/mount.sh
    [ -f "$f" ] || bbfatal "hdspc initramfs: no mount.sh to replace, the mounting moved elsewhere"
    install -m 0755 "${HDS_INITRAMFS_MOUNT}" "$f"
    sed -i 's/\r$//' "$f"
    sh -n "$f" || bbfatal "hdspc initramfs: mount.sh is not valid shell"
    grep -q 'mount -o ro ' "$f" || bbfatal "hdspc initramfs: mount.sh is not the read-only one"
}
ROOTFS_POSTPROCESS_COMMAND:append:hdspc = " hds_initramfs_only_own_medium"
