SUMMARY = "Firmware Si2165 si XC3028 pentru tunerele USB"
require conf/license/license-close.inc
PV = "1.0"
PR = "r0"
SRC_URI = "file://dvb-demod-si2165.fw file://xc3028-v27.fw file://xc3028L-v36.fw file://PROVENIENTA.txt"
S = "${UNPACKDIR}"
inherit allarch
RPROVIDES:${PN} = "firmware-xc3028-v27 firmware-xc3028l-v36"
RREPLACES:${PN} = "firmware-xc3028-v27 firmware-xc3028l-v36"
RCONFLICTS:${PN} = "firmware-xc3028-v27 firmware-xc3028l-v36"

do_install() {
    install -d ${D}${nonarch_base_libdir}/firmware ${D}${docdir}/${PN}
    install -m 0644 ${UNPACKDIR}/*.fw ${D}${nonarch_base_libdir}/firmware/
    install -m 0644 ${UNPACKDIR}/PROVENIENTA.txt ${D}${docdir}/${PN}/
}
FILES:${PN} = "${nonarch_base_libdir}/firmware ${docdir}/${PN}"
