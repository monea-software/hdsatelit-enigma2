SUMMARY = "Sincronizarea orei inainte de pornirea interfetei"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${OE-ALLIANCE_BASE}/LICENSE;md5=b234ee4d69f5fce4486a80fdaf4a4263"
PV = "1.0"
SRC_URI = "file://hds-ceas-pornire file://ceas-pornire.py"
S = "${UNPACKDIR}"
inherit allarch update-rc.d
INITSCRIPT_NAME = "hds-ceas-pornire"
INITSCRIPT_PARAMS = "start 11 2 3 4 5 . stop 20 0 1 6 ."
RDEPENDS:${PN} = "python3-core python3-fcntl python3-json enigma2-hdsatelit"
do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install() {
    install -d ${D}${sysconfdir}/init.d ${D}${libexecdir}
    install -m 0755 ${S}/hds-ceas-pornire ${D}${sysconfdir}/init.d/hds-ceas-pornire
    install -m 0755 ${S}/ceas-pornire.py ${D}${libexecdir}/hds-ceas-pornire.py
}
