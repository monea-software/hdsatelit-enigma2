DESCRIPTION = "Linux kernel for ${MACHINE}"
SECTION = "kernel"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://COPYING;md5=d7810fab7487fb0aad327b76f1be7cd7"

KERNEL_RELEASE = "4.4.176"

SRCDATE = "20210920"

COMPATIBLE_MACHINE = "^(pulse4k|pulse4kmini)$"

inherit kernel machine_kernel_pr kernel-fixups

MACHINE_KERNEL_PR:append = "12"

SRC_URI[md5sum] = "261fd4b3d11cf2e593abb1706033fe1c"
SRC_URI[sha256sum] = "6448ea7093cea5e30fcd9ceea357eee3ad98d1b3e7a2367a41fae990f39468e8"

SRC_URI = "https://source.mynonpublic.com/abcom/abcom-linux-${PV}-${SRCDATE}-${ARCH}.tar.gz \
	file://defconfig \
	file://initramfs-subdirboot.cpio.gz;unpack=0 \
	file://findkerneldevice.sh \
	${KERNEL_PATCH_BINUTILS241_V3} \
	${KERNEL_PATCH_WIFI_CFG80211} \
	file://block2mtd.patch \
	${KERNEL_PATCH_WIFI_EXTAUTH_44} \
	${KERNEL_PATCH_WIFI_MT7601U_MFP} \
	${KERNEL_PATCH_WIFI_RT2800_MFP_44} \
	"

S = "${UNPACKDIR}/linux-${PV}"
B = "${WORKDIR}/build"

export OS = "Linux"
KERNEL_OBJECT_SUFFIX = "ko"
KERNEL_IMAGEDEST = "tmp"
KERNEL_IMAGETYPE = "uImage"
KERNEL_OUTPUT = "arch/${ARCH}/boot/${KERNEL_IMAGETYPE}"

KERNEL_EXTRA_ARGS = "EXTRA_CFLAGS=-Wno-attribute-alias"

FILES:${KERNEL_PACKAGE_NAME}-image = "/${KERNEL_IMAGEDEST}/findkerneldevice.sh"

kernel_do_configure:prepend() {
    install -d ${B}/usr
    install -m 0644 ${UNPACKDIR}/initramfs-subdirboot.cpio.gz ${B}/
}
kernel_do_install:append() {
	install -d ${D}/${KERNEL_IMAGEDEST}
	install -m 0755 ${UNPACKDIR}/findkerneldevice.sh ${D}/${KERNEL_IMAGEDEST}
}

pkg_postinst:kernel-image() {
	if [ "x$D" == "x" ]; then
		if [ -f /${KERNEL_IMAGEDEST}/${KERNEL_IMAGETYPE} ] ; then
			/${KERNEL_IMAGEDEST}/./findkerneldevice.sh
			dd if=/${KERNEL_IMAGEDEST}/${KERNEL_IMAGETYPE} of=/dev/kernel
		fi
	fi
	true
}

do_rm_work() {
}

# PXB2012 (20.12.2026): ZGK1612A moved pulse4k and pulse4kmini from 4.4.35 to this 4.4.176 MV200 tree, which has no TDA18250
# driver (no drivers/media/tuners/tda18250.c, no Kconfig symbol), so do_hds_xbox_config stopped the 0.8.1 series
# (unr1712s-pulse4k, 20.12 13:19). Same tuner sources and fragment as the 4.4.176 airdigital kernels (de6e73cf02): the H8 patch
# applies with no fuzz on abcom-linux-4.4.176-20210920 (patch -p1 --dry-run -F0 on the pulse4k kernel source), TDA18250 comes
# out as a module, so both machines join HDS_XBOX_TDA_MODUL (conf/distro/include/hds-tunere-usb.inc). No kernel PR bump, like
# de6e73cf02 (a new kernel PR would rewrite /dev/kernel from the feed); kernel-module-tda18250 is a new package.
FILESEXTRAPATHS:prepend := "${THISDIR}/../linux-airdigital/files:"
SRC_URI:append = " file://xbox-linux-44-h8.patch file://xbox-usb-h8.cfg"
HDS_XBOX_CONFIG_FRAGMENT = "xbox-usb-h8.cfg"

# Extensia HDS pentru configuratia tunerelor USB, ca la reteta precedenta.
inherit hds-xbox-kernel
