SUMMARY = "Comutare automata pentru adaptoare Wi-Fi USB cu disc de instalare"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"
SRC_URI = "file://zz-hds-realtek-zerocd.rules"
S = "${UNPACKDIR}"
inherit allarch

do_install() {
    install -d ${D}${sysconfdir}/udev/rules.d
    install -m 0644 ${UNPACKDIR}/zz-hds-realtek-zerocd.rules ${D}${sysconfdir}/udev/rules.d/
}
RDEPENDS:${PN} = "usb-modeswitch usb-modeswitch-data util-linux-eject"
FILES:${PN} = "${sysconfdir}/udev/rules.d/zz-hds-realtek-zerocd.rules"
