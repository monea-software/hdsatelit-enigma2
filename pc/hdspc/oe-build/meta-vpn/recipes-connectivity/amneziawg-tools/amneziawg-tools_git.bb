SUMMARY = "AmneziaWG configuration utility"
HOMEPAGE = "https://github.com/amnezia-vpn/amneziawg-tools"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://COPYING;md5=b234ee4d69f5fce4486a80fdaf4a4263"
SRC_URI = "git://github.com/amnezia-vpn/amneziawg-tools.git;protocol=https;branch=master"
SRCREV = "ee0f0a9aa34ff0a0da4b3433b9512781cfe02843"
PV = "3.1.20260812+gitee0f0a9a"
EXTRA_OEMAKE = "'CC=${CC}' 'AR=${AR}' WITH_WGQUICK=no WITH_BASHCOMPLETION=no WITH_SYSTEMDUNITS=no"
do_compile() {
    oe_runmake -C ${S}/src
}
do_install() {
    install -d ${D}${bindir}
    install -m 0755 ${S}/src/wg ${D}${bindir}/awg
}
RDEPENDS:${PN} = "amneziawg-go"
