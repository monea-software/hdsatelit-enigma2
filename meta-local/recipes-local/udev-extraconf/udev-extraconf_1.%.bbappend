# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
HDS_MEDIA_FUNDAL = "0"
HDS_MEDIA_FUNDAL:vuduo4k = "1"
HDS_MEDIA_FUNDAL:vuduo4kse = "1"
HDS_MEDIA_FUNDAL:vuuno4kse = "1"
HDS_MEDIA_FUNDAL:vuzero4k = "1"
HDS_MEDIA_FUNDAL:vusolo4k = "1"
HDS_MEDIA_FUNDAL:vuuno4k = "1"
HDS_MEDIA_FUNDAL:vuultimo4k = "1"
HDS_MEDIA_FUNDAL:gbtrio4k = "1"
HDS_MEDIA_FUNDAL:gbtrio4kpro = "1"
SRC_URI:append = " ${@'file://hds-mount-udev' if d.getVar('HDS_MEDIA_FUNDAL') == '1' else ''}"
PR:append = ".hds36"
SRC_URI:append = " file://hds-check-mount"
RDEPENDS:${PN}-automount:append = " python3-core dosfstools e2fsprogs-e2fsck"
FILES:${PN}-automount:append = " ${sysconfdir}/udev/scripts/hds-check-mount"
PACKAGE_ARCH:vuduo4k = "${MACHINE_ARCH}"
PACKAGE_ARCH:vuduo4kse = "${MACHINE_ARCH}"
PACKAGE_ARCH:vuuno4kse = "${MACHINE_ARCH}"
PACKAGE_ARCH:vuzero4k = "${MACHINE_ARCH}"
PACKAGE_ARCH:vusolo4k = "${MACHINE_ARCH}"
PACKAGE_ARCH:vuuno4k = "${MACHINE_ARCH}"
PACKAGE_ARCH:vuultimo4k = "${MACHINE_ARCH}"
PACKAGE_ARCH:gbtrio4k = "${MACHINE_ARCH}"
PACKAGE_ARCH:gbtrio4kpro = "${MACHINE_ARCH}"

do_install:append() {
    if [ "${HDS_MEDIA_FUNDAL}" = 1 ]; then
        test -f ${D}${sysconfdir}/udev/scripts/mount.sh || bbfatal "media: lipseste mount.sh"
        mv ${D}${sysconfdir}/udev/scripts/mount.sh ${D}${sysconfdir}/udev/scripts/mount-sistem.sh
        install -m 0755 ${UNPACKDIR}/hds-mount-udev ${D}${sysconfdir}/udev/scripts/mount.sh
        sh -n ${D}${sysconfdir}/udev/scripts/mount.sh || bbfatal "media: sintaxa sh gresita"
    fi
}
FILES:${PN}-automount:append = " ${@d.getVar('sysconfdir') + '/udev/scripts/mount-sistem.sh' if d.getVar('HDS_MEDIA_FUNDAL') == '1' else ''}"

# A removable GPT rootfs must not replace the internal link on hotplug.
PR:append = ".ofg1"
hds_startup_filter() {
    f=${D}${sysconfdir}/udev/scripts/startup.sh
    test -f "$f" || bbfatal "Missing startup.sh"
    sed -i '1r ${UNPACKDIR}/hds-startup-filter.sh' "$f"
    grep -q 'device/type' "$f" || bbfatal "Missing eMMC startup filter"
    sh -n "$f" || bbfatal "Invalid startup.sh"
}
SRC_URI += "file://hds-startup-filter.sh"
do_install[postfuncs] += " hds_startup_filter"
# Wrap the final automatic mount only, after ignore lists, fstab and root checks.
do_install[postfuncs] += "hds_checked_mount"
hds_checked_mount() {
    scripts=${D}${sysconfdir}/udev/scripts
    install -m 0755 ${UNPACKDIR}/hds-check-mount "$scripts/hds-check-mount"
    script="$scripts/mount.sh"
    if [ "${HDS_MEDIA_FUNDAL}" = 1 ]; then
        script="$scripts/mount-sistem.sh"
    fi
    sed -i 's|if ! $MOUNT \(.*-t auto $DEVNAME \)|if ! /etc/udev/scripts/hds-check-mount $MOUNT \1|' "$script"
    grep -q 'hds-check-mount $MOUNT -t auto' "$script" || bbfatal "media: automatic mount hook missing"
    sh -n "$script" || bbfatal "media: invalid mount script"
}
