FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:h8 = " file://0001-romblock-refuse-negative-mapped-offset.patch"

inherit hds-xbox-kernel

# H8: a flag in defconfig did not supply the missing Linux tuner sources.
SRC_URI:append:h8 = " file://xbox-linux-44-h8.patch file://xbox-usb-h8.cfg"
HDS_XBOX_CONFIG_FRAGMENT:h8 = "xbox-usb-h8.cfg"
MACHINE_KERNEL_PR:append:h8 = ".xbd3"

# DVBv5 strength/CNR/counters share the tested Linux statistics backport.
FILESEXTRAPATHS:append := ":${THISDIR}/../linux-vuplus/files"
SRC_URI:append:h8 = " file://mn88472-dvbv5-statistici.patch"
HDS_H8_MN88472_PKGR = "hdsstat1"
do_package[vardeps] += "HDS_H8_MN88472_PKGR"
PKGR:kernel-module-mn88472-4.4.176:h8 = "${PR}.${HDS_H8_MN88472_PKGR}"

# Same compressed-swap contract as the older H8 BSP.
require hds-zram-h8.inc
