# Vu+ Kexec Multiboot (github.com/oe-alliance/kexec-multiboot, the OE-Alliance files of meta-oe/recipes-kernel/kexec/
# kexec-multiboot.bb; built from github.com/BlackHole/kexec-multiboot): Linux as boot loader for the Vu+ 4K receivers,
# so that several images live in the flash (linuxrootfs1..3) and on USB/HDD, with Recovery in the flash root.
# Asked for on our forum (topic 1269: "multiple boot Vu+ Kexec installed from the image", Vu+ Uno 4K SE) and by two
# testers on Vu+ 4K. Inventory and decisions: hdsatelit-unelte/receptor/imagine-hdsatelit/lucru-sesiune/paralel-1111b/
# runda-0013/STADIU-KXC.md.
#
# This .inc is required by one small recipe per receiver, kexec-multiboot-<machine>.bb (KXC_MODEL), so every package
# has its own files under the same paths; they go into the external feed of the processor (as the other recipes of
# this layer: the build scripts take packages only from deploy/ipk/<processor>). Each installs what the OE-Alliance
# recipe installs: /usr/bin/kernel_auto.bin (kernel of the box with the 1st stage initramfs: busybox, kexec, init, the
# boot menu) and /usr/bin/STARTUP.cpio.gz (2nd stage initramfs), plus /usr/share/kexec-multiboot/model (the machine the
# files are for: the image checks it before it writes anything). Nothing runs at install: writing kernel_auto.bin into
# the kernel partition is done only by the image, from Power > "Pornire multipla Vu+ (Kexec)", after the checks and a
# question (Components/HdsPornireMultipla.py, kexecInstaleaza). kexec-multiboot-recovery of upstream (dd of the kernel
# partition at every start) is shipped next to the licence for the source, NOT as an init script.
#
# Licence: no LICENSE file in either repository; the sources say it: SPDX GPL-2.0 and MODULE_LICENSE("GPL") in the C
# files (bootmenu, vu_fb, vu_ir, vu_vfd, vu_tft), GPL-2.0-only in the recipes of the menu and drivers, MIT in the init
# scripts; the kernel, busybox and kexec-tools are GPL-2.0. The OE-Alliance recipe uses license-gplv2.inc.
#
# Pinned: SRCREV is main of 21.10.2026 ("add bootmenu for vuplus boxes", = BlackHole 6bd628ba7c84), checked with the
# GitHub API on 15.11.2026; do_configure checks the revision and the sha256 of every binary, so a changed file of the
# same revision stops the build. Our own build of the files from the BlackHole layer (Makefile-vumultiboot):
# runda-0013/KXC/construieste_kxc.sh (DE CONSTRUIT); which of the two goes into the feed waits for Eduard.

SUMMARY = "Vu+ Kexec Multiboot for ${KXC_MODEL} ${PKGV}"
DESCRIPTION = "Multiple images on Vu+ 4K receivers: Linux as boot loader (kexec), Recovery in the flash root, \
three slots in the flash and more on USB or HDD, boot menu on the TV.\n\
Authors: OE-Alliance, Eddi and the BlackHole team. License: GPL-2.0 (kernel, busybox, kexec, boot menu), MIT (init).\n\
Built from ${HOMEPAGE} revision ${SRCREV}, directory ${KXC_MODEL}; source of the binaries: https://github.com/BlackHole/kexec-multiboot."
HOMEPAGE = "https://github.com/oe-alliance/kexec-multiboot"
MAINTAINER = "OE-Alliance <https://github.com/oe-alliance/kexec-multiboot>"
SECTION = "base"
LICENSE = "GPL-2.0-only & MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6 \
                    file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

SRC_URI = "git://github.com/oe-alliance/kexec-multiboot.git;protocol=https;branch=main;destsuffix=kexec-multiboot"
# main of 21.10.2026 (the one commit after 28.04.2025); checked with the GitHub API on 15.11.2026
KXC_DATA = "20261021"
SRCREV = "c41b93307e86edb1d8c805838c2a8b4dc7b48aa1"
PV = "1.0+git${KXC_DATA}"
PKGV = "1.0+git${KXC_DATA}+c41b933"
PR = "r1"

S = "${UNPACKDIR}/kexec-multiboot"

python package_setup_pkgv() {
    pass
}

INHIBIT_DEFAULT_DEPS = "1"
do_compile[noexec] = "1"
INHIBIT_PACKAGE_STRIP = "1"
INHIBIT_PACKAGE_DEBUG_SPLIT = "1"
INHIBIT_SYSROOT_STRIP = "1"
deltask do_populate_sysroot

# the machines upstream has files for (README: VU Duo 4K, Duo 4K SE, Solo 4K, Ultimo 4K, Uno 4K, Uno 4K SE, Zero 4K;
# the dags* and sf4008/et1x000 directories are other receivers with their own multiboot: not packaged)
KXC_MODELE = "vuduo4k vuduo4kse vusolo4k vuultimo4k vuuno4k vuuno4kse vuzero4k"

# sha256 of <machine>/kernel_auto.bin and of the common STARTUP_cpio.bin (the same file in every directory) at SRCREV
KXC_SHA_vuduo4k = "0d490a1c58d00717f042b17d18b4720eb8e310d3152669c2fd5560c3b3526b74"
KXC_SHA_vuduo4kse = "bdcc2bc1b9736e3d72c2f5a16cce293a60e7eccfa185d59ae679159bcc389984"
KXC_SHA_vusolo4k = "80e590f84121c92beaecff9e23a839c006836f8b5f199050a21505b8e975d9b5"
KXC_SHA_vuultimo4k = "14a0af5e71e24b291d3d9ac39b608db80ce2d15b5f75d8c67f09717c17fa4535"
KXC_SHA_vuuno4k = "7c41606dda45ac9ca24d82581870993003831d954d0eca8f4cc507e44349a9dc"
KXC_SHA_vuuno4kse = "dd64cd8ced08c844d020db4fff046f53f503785651f5f0ef4f29207d3a7a46fc"
KXC_SHA_vuzero4k = "0ec35445322d7e21c570a47bdaef831c13737a19063d4679fbe562e9e460d6d6"
KXC_SHA_STARTUP = "539152011d6a0f9ccf7d75284f9f043499702ee16c129d036c88ab0e166813bd"
KXC_SHA_RECOVERY = "636464a6d6075192de5e4b1620469f7c315006c994db3361bd98bf0a79b809e8"

do_configure() {
    cd ${S}
    echo " ${KXC_MODELE} " | grep -q " ${KXC_MODEL} " || bbfatal "no files upstream for ${KXC_MODEL}"
    r=$(git rev-parse HEAD)
    [ "$r" = "${SRCREV}" ] || bbfatal "the source is at $r, the recipe pins ${SRCREV}"
    for m in ${KXC_MODELE}; do
        case $m in
            vuduo4k) h=${KXC_SHA_vuduo4k} ;;
            vuduo4kse) h=${KXC_SHA_vuduo4kse} ;;
            vusolo4k) h=${KXC_SHA_vusolo4k} ;;
            vuultimo4k) h=${KXC_SHA_vuultimo4k} ;;
            vuuno4k) h=${KXC_SHA_vuuno4k} ;;
            vuuno4kse) h=${KXC_SHA_vuuno4kse} ;;
            vuzero4k) h=${KXC_SHA_vuzero4k} ;;
            *) bbfatal "no sha256 for $m" ;;
        esac
        [ "$(sha256sum $m/kernel_auto.bin | cut -d' ' -f1)" = "$h" ] || bbfatal "$m/kernel_auto.bin is not the pinned file"
        [ "$(sha256sum $m/STARTUP_cpio.bin | cut -d' ' -f1)" = "${KXC_SHA_STARTUP}" ] || bbfatal "$m/STARTUP_cpio.bin is not the pinned file"
        # ARM zImage magic at 0x24 (the image refuses anything else too)
        [ "$(od -An -tx4 -j36 -N4 $m/kernel_auto.bin | tr -d ' ')" = "016f2818" ] || bbfatal "$m/kernel_auto.bin is not an ARM zImage"
    done
    [ "$(sha256sum kexec-multiboot-recovery | cut -d' ' -f1)" = "${KXC_SHA_RECOVERY}" ] || bbfatal "kexec-multiboot-recovery is not the pinned file"
}

do_install() {
    m=${KXC_MODEL}
    install -d ${D}${bindir} ${D}${datadir}/kexec-multiboot ${D}${datadir}/licenses/${PN}
    install -m 0644 ${S}/$m/kernel_auto.bin ${D}${bindir}/kernel_auto.bin
    install -m 0644 ${S}/$m/STARTUP_cpio.bin ${D}${bindir}/STARTUP.cpio.gz
    echo $m > ${D}${datadir}/kexec-multiboot/model
    kernel_sha=$(sha256sum ${D}${bindir}/kernel_auto.bin | cut -d' ' -f1)
    initrd_sha=$(sha256sum ${D}${bindir}/STARTUP.cpio.gz | cut -d' ' -f1)
    printf '{"v":1,"model":"%s","revision":"%s","kernel_sha256":"%s","initrd_sha256":"%s"}\n' "$m" "${SRCREV}" "$kernel_sha" "$initrd_sha" > ${D}${datadir}/kexec-multiboot/payload.json
    L=${D}${datadir}/licenses/${PN}
    install -m 0644 ${COMMON_LICENSE_DIR}/GPL-2.0-only $L/GPL-2.0-only
    install -m 0644 ${COMMON_LICENSE_DIR}/MIT $L/MIT
    install -m 0644 ${S}/kexec-multiboot-recovery $L/kexec-multiboot-recovery
    printf '%s
revision %s, directory %s
source of kernel_auto.bin and STARTUP.cpio.gz: https://github.com/BlackHole/kexec-multiboot (revision 6bd628ba7c84be0c945786374eec6857a2c6f5cd)
not changed here
'         "${HOMEPAGE}" "${SRCREV}" "$m" > $L/SOURCE
}

# the same paths in every machine package: only one can be installed
RCONFLICTS:${PN} = "${@' '.join('kexec-multiboot-' + m for m in d.getVar('KXC_MODELE').split() if m != d.getVar('KXC_MODEL'))}"

PACKAGES = "${PN}"
FILES:${PN} = "${bindir}/kernel_auto.bin ${bindir}/STARTUP.cpio.gz ${datadir}/kexec-multiboot ${datadir}/licenses/${PN}"
# a kernel and an initramfs, not programs of the processor of the package
INSANE_SKIP:${PN} = "already-stripped ldflags arch"

PACKAGE_ARCH = "${TUNE_PKGARCH}"

OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'
