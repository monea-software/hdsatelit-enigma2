# TODO 30.11 03:55: plugin autonom, din sursele proprii, fara dependenta de imaginea HD Satelit.
SUMMARY = "HD Satelit DVB-I pentru Enigma2 cu Python 3"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
SRC_URI = "git:///hds/hdsatelit-image;protocol=file;nobranch=1;destsuffix=imagine"
SRCREV = "572bb94250a8f7653b857fdb6d3e6d2c220357b7"
PV = "1.1.5"
PR = "r0"
S = "${UNPACKDIR}/imagine/pluginuri-feed/HdsDvbIIndependent"
INHIBIT_DEFAULT_DEPS = "1"
inherit allarch
RDEPENDS:${PN} = "enigma2 python3-core python3-json python3-xml python3-netclient python3-io python3-crypt python3-threading python3-twisted-web"
do_configure[noexec] = "1"
do_compile[noexec] = "1"
PLUGINDIR = "${libdir}/enigma2/python/Plugins/Extensions/HdsDvbIIndependent"
do_install() {
    install -d ${D}${PLUGINDIR}
    for f in __init__ parser registru italia motor plugin ecran web limba sigle cache_sigle validare_sigla legare; do
        install -m 0644 ${S}/$f.py ${D}${PLUGINDIR}/$f.py
    done
    install -m 0644 ${S}/italia-locali.json ${D}${PLUGINDIR}/italia-locali.json
    install -m 0644 ${S}/ZAPPR-LICENSE.txt ${D}${PLUGINDIR}/ZAPPR-LICENSE.txt
    install -d ${D}${PLUGINDIR}/sigle-svg
    install -m 0644 ${S}/sigle-svg/* ${D}${PLUGINDIR}/sigle-svg/
}
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'
FILES:${PN} = "${PLUGINDIR}"
