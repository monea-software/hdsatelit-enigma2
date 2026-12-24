SUMMARY = "Sursa si referintele ghidului TV maghiar"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"
PV = "1.0"
PR = "r0"
SRC_URI = "file://hds-hungary.sources.xml file://hds-hungary.channels.xml"
S = "${UNPACKDIR}"
inherit allarch

do_install() {
    install -d ${D}${sysconfdir}/epgimport
    install -m 0644 ${UNPACKDIR}/hds-hungary.sources.xml ${D}${sysconfdir}/epgimport/
    install -m 0644 ${UNPACKDIR}/hds-hungary.channels.xml ${D}${sysconfdir}/epgimport/
}

FILES:${PN} = "${sysconfdir}/epgimport/hds-hungary.*.xml"
