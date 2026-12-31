FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:h8 = " file://0001-romblock-refuse-negative-mapped-offset.patch"

inherit hds-xbox-kernel

# H8: a flag in defconfig did not supply the missing Linux tuner sources.
SRC_URI:append:h8 = " file://xbox-linux-44-h8.patch file://xbox-usb-h8.cfg"
HDS_XBOX_CONFIG_FRAGMENT:h8 = "xbox-usb-h8.cfg"
MACHINE_KERNEL_PR:append:h8 = ".xbd3"

# ZGK1612A moved these Xbox-list machines from 4.4.35 to 4.4.176, whose tree has no TDA18250 driver:
# same tuner sources and fragment as H8 (TDA18250 as a module, so they join HDS_XBOX_TDA_MODUL).
SRC_URI:append:h8se = " file://xbox-linux-44-h8.patch file://xbox-usb-h8.cfg"
HDS_XBOX_CONFIG_FRAGMENT:h8se = "xbox-usb-h8.cfg"
SRC_URI:append:h9se = " file://xbox-linux-44-h8.patch file://xbox-usb-h8.cfg"
HDS_XBOX_CONFIG_FRAGMENT:h9se = "xbox-usb-h8.cfg"
SRC_URI:append:h9combo = " file://xbox-linux-44-h8.patch file://xbox-usb-h8.cfg"
HDS_XBOX_CONFIG_FRAGMENT:h9combo = "xbox-usb-h8.cfg"
SRC_URI:append:h9combose = " file://xbox-linux-44-h8.patch file://xbox-usb-h8.cfg"
HDS_XBOX_CONFIG_FRAGMENT:h9combose = "xbox-usb-h8.cfg"
# MDL2412A: h11 (Hi3798MV310) was born on 4.4.176, from the same source archive (linux-4.4.176-20210920-arm).
SRC_URI:append:h11 = " file://xbox-linux-44-h8.patch file://xbox-usb-h8.cfg"
HDS_XBOX_CONFIG_FRAGMENT:h11 = "xbox-usb-h8.cfg"

# DVBv5 strength/CNR/counters share the tested Linux statistics backport.
FILESEXTRAPATHS:append := ":${THISDIR}/../linux-vuplus/files"
SRC_URI:append:h8 = " file://mn88472-dvbv5-statistici.patch"
HDS_H8_MN88472_PKGR = "hdsstat1"
do_package[vardeps] += "HDS_H8_MN88472_PKGR"
PKGR:kernel-module-mn88472-4.4.176:h8 = "${PR}.${HDS_H8_MN88472_PKGR}"

# Same compressed-swap contract as the older H8 BSP.
require hds-zram-h8.inc

# Extindem reteta deja existenta fara sa schimbam defconfig sau postinst pe H8 Plus.
FILESEXTRAPATHS:prepend := "${THISDIR}/linux-airdigital-4.4.176:"
COMPATIBLE_MACHINE = "^(h8|hzero|h11|h8se|h9|h9se|h9combo|h9combose|h10|i55plus|i55se)$"
SRC_URI:append:h8se = " file://0001-romblock-refuse-negative-mapped-offset.patch"
SRC_URI:append:h8se = " ${KERNEL_PATCH_BRCM_MMC_18V}"
SRC_URI:append:h9 = " ${KERNEL_PATCH_BRCM_MMC_18V}"
SRC_URI:append:h9se = " ${KERNEL_PATCH_BRCM_MMC_18V}"
SRC_URI:append:i55plus = " ${KERNEL_PATCH_BRCM_MMC_18V}"
SRC_URI:append:i55se = " ${KERNEL_PATCH_BRCM_MMC_18V}"

hds_nand_initramfs() {
    install -m 0644 ${UNPACKDIR}/initramfs-nand-arm.cpio.xz ${B}/
}

hds_emmc_kernel() {
    install -d ${D}/${KERNEL_IMAGEDEST}
    install -m 0755 ${UNPACKDIR}/findkerneldevice.sh ${D}/${KERNEL_IMAGEDEST}
}

SRC_URI:append:h8se = " file://initramfs-nand-arm.cpio.xz;unpack=0"
FILES:${KERNEL_PACKAGE_NAME}-image:h8se = " "
kernel_do_configure:append:h8se() {
    hds_nand_initramfs
}
pkg_postinst:kernel-image:h8se() {
    if [ "x$D" == "x" ]; then
        if [ -f /${KERNEL_IMAGEDEST}/${KERNEL_IMAGETYPE} ] ; then
            flash_erase /dev/${MTD_KERNEL} 0 0
            nandwrite -p /dev/${MTD_KERNEL} /${KERNEL_IMAGEDEST}/${KERNEL_IMAGETYPE}
        fi
    fi
    true
}

SRC_URI:append:h9 = " file://initramfs-nand-arm.cpio.xz;unpack=0"
FILES:${KERNEL_PACKAGE_NAME}-image:h9 = " "
kernel_do_configure:append:h9() {
    hds_nand_initramfs
}
pkg_postinst:kernel-image:h9() {
    if [ "x$D" == "x" ]; then
        if [ -f /${KERNEL_IMAGEDEST}/${KERNEL_IMAGETYPE} ] ; then
            flash_erase /dev/${MTD_KERNEL} 0 0
            nandwrite -p /dev/${MTD_KERNEL} /${KERNEL_IMAGEDEST}/${KERNEL_IMAGETYPE}
        fi
    fi
    true
}

kernel_do_install:append:h9se() {
    hds_emmc_kernel
}

kernel_do_install:append:h9combo() {
    hds_emmc_kernel
}

kernel_do_install:append:h9combose() {
    hds_emmc_kernel
}

kernel_do_install:append:h10() {
    hds_emmc_kernel
}

# MDL2412A: h11 is an eMMC board too. The recipe names /tmp/findkerneldevice.sh in the package of the kernel, but nothing installed it there,
# so on h11 the postinst (dd of=/dev/kernel) had no /dev/kernel to write to and a kernel update stayed in the file /tmp/uImage.
kernel_do_install:append:h11() {
    hds_emmc_kernel
}

SRC_URI:append:i55plus = " file://initramfs-nand-arm.cpio.xz;unpack=0"
FILES:${KERNEL_PACKAGE_NAME}-image:i55plus = " "
kernel_do_configure:append:i55plus() {
    hds_nand_initramfs
}
pkg_postinst:kernel-image:i55plus() {
    if [ "x$D" == "x" ]; then
        if [ -f /${KERNEL_IMAGEDEST}/${KERNEL_IMAGETYPE} ] ; then
            flash_erase /dev/${MTD_KERNEL} 0 0
            nandwrite -p /dev/${MTD_KERNEL} /${KERNEL_IMAGEDEST}/${KERNEL_IMAGETYPE}
        fi
    fi
    true
}

kernel_do_install:append:i55se() {
    hds_emmc_kernel
}
