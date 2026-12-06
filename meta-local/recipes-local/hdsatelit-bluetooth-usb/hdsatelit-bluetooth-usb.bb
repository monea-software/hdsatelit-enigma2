SUMMARY = "Drivere Bluetooth si HID pentru adaptoarele USB"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"
PACKAGE_ARCH = "${MACHINE_ARCH}"
INHIBIT_DEFAULT_DEPS = "1"
do_configure[noexec] = "1"
do_compile[noexec] = "1"
ALLOW_EMPTY:${PN} = "1"
PR = "r4"
SRC_URI = "file://99-hds-bluetooth-taste.rules"
do_install() {
    install -d ${D}${sysconfdir}/udev/rules.d
    install -m 0644 ${UNPACKDIR}/99-hds-bluetooth-taste.rules ${D}${sysconfdir}/udev/rules.d/
}
FILES:${PN} += "${sysconfdir}/udev/rules.d/99-hds-bluetooth-taste.rules"
# BlueZ is required. Kernel drivers may already be built in, and UHID is
# unavailable on some vendor kernels that still support classic HIDP.
RDEPENDS:${PN} = "bluez5"
# Install both HID paths wherever their module packages exist. Missing UHID
# must not make the classic feature (or BlueZ itself) uninstallable.
RRECOMMENDS:${PN} = "kernel-module-btusb kernel-module-hidp kernel-module-uhid kernel-module-hid-generic kernel-module-btbcm kernel-module-btintel kernel-module-btrtl kernel-module-btmtk"
