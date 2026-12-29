SUMMARY = "AmneziaWG userspace tunnel"
HOMEPAGE = "https://github.com/amnezia-vpn/amneziawg-go"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://src/${GO_IMPORT}/LICENSE;md5=2bdc2bf2dddddc5c5676362dc7a6b252"
SRC_URI = "git://github.com/amnezia-vpn/amneziawg-go.git;protocol=https;branch=master;destsuffix=${GO_SRCURI_DESTSUFFIX}"
SRCREV = "08fe3d33bbb116be09a6183d02609311b8b0c9e8"
PV = "3.1+git08fe3d33"
GO_IMPORT = "github.com/amnezia-vpn/amneziawg-go/v3"
GO_INSTALL = "${GO_IMPORT}"
GO_LINKSHARED = ""
GO_LINUXLOADER = ""
GO_EXTRA_LDFLAGS = "-s -w"
export CGO_ENABLED = "0"
export GOTOOLCHAIN = "local"
inherit go-mod
require amneziawg-go-go-mods.inc
require amneziawg-go-licenses.inc

do_compile() {
    cd ${B}/src/${GO_IMPORT}
    ${GO} build ${GOBUILDFLAGS} -o ${B}/amneziawg-go .
}
do_install() {
    install -d ${D}${bindir}
    install -m 0755 ${B}/amneziawg-go ${D}${bindir}/amneziawg-go
}
RDEPENDS:${PN} = "hds-vpn-nucleu-tun"
