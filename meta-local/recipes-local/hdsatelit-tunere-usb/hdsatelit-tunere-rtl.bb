SUMMARY = "Drivers for the Realtek RTL2832U DVB-T USB sticks on Dreambox One/Two"
DESCRIPTION = "Pulls the in-tree kernel modules of the RTL2832U sticks (rtl28xxu with its demodulators and tuners) and \
turns off the stick's own remote polling."
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"
PACKAGE_ARCH = "${MACHINE_ARCH}"
PR = "r0"

# RTL2012A (20.12.2026): asked by a Dreambox Two user for a third tuner (stick 0bda:2838, RTL2832U + R820T2). The
# modules come from linux-meson64 (xbox-usb-meson64.cfg: DVB_USB_RTL28XXU=m and the selects of MEDIA_SUBDRV_AUTOSELECT).
# The demodulators and tuners are loaded through dvb_attach/i2c by rtl28xxu, so they are not in its Depends: they are
# listed here. SI2157 is built in on this kernel (no package); SDR (rtl2832_sdr) is off (MEDIA_SDR_SUPPORT not set).
COMPATIBLE_MACHINE = "^(dreamone|dreamtwo)$"
SRC_URI = "file://hds-tunere-rtl.conf"
S = "${UNPACKDIR}"

do_install() {
    install -d ${D}${sysconfdir}/modprobe.d
    install -m 0644 ${UNPACKDIR}/hds-tunere-rtl.conf ${D}${sysconfdir}/modprobe.d/hds-tunere-rtl.conf
}

FILES:${PN} = "${sysconfdir}/modprobe.d/hds-tunere-rtl.conf"
CONFFILES:${PN} = "${sysconfdir}/modprobe.d/hds-tunere-rtl.conf"
RDEPENDS:${PN} = "kernel-module-dvb-usb-rtl28xxu kernel-module-dvb-usb-v2 kernel-module-rtl2832 kernel-module-rtl2830 \
    kernel-module-r820t kernel-module-e4000 kernel-module-fc0012 kernel-module-fc0013 kernel-module-fc2580 \
    kernel-module-mt2060 kernel-module-mxl5005s kernel-module-qt1010 kernel-module-tua9001 kernel-module-si2168 \
    kernel-module-mn88473 kernel-module-mn88472"
