SUMMARY = "Cloudflare WARP WireGuard profile utility"
HOMEPAGE = "https://github.com/ViRb3/wgcf"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://src/${GO_IMPORT}/LICENSE;md5=b613b21eebfa4c6ea0a6fd1e452b4050"
SRC_URI = "git://github.com/ViRb3/wgcf.git;protocol=https;branch=master;destsuffix=${GO_SRCURI_DESTSUFFIX}"
SRCREV = "de6bba7147dc965a1b8e4de113a709750697ccea"
PV = "2.3.1"
# Include the exact input sources in the extensions feed source archive.
COPYLEFT_LICENSE_INCLUDE:append = " MIT"
GO_IMPORT = "github.com/ViRb3/wgcf/v2"
GO_INSTALL = "${GO_IMPORT}"
GO_LINKSHARED = ""
GO_LINUXLOADER = ""
GO_EXTRA_LDFLAGS = "-s -w"
export CGO_ENABLED = "0"
export GOTOOLCHAIN = "local"
inherit go-mod
require wgcf-go-mods.inc
require wgcf-licenses.inc

do_compile() {
    cd ${B}/src/${GO_IMPORT}
    ${GO} build ${GOBUILDFLAGS} -o ${B}/wgcf .
}

do_install() {
    install -d ${D}${bindir}
    install -m 0755 ${B}/wgcf ${D}${bindir}/wgcf
    # Keep upstream and linked modules' notices in separate directories.
    for rel in ${@' '.join(x.split(';')[0][7:] for x in d.getVar('LIC_FILES_CHKSUM').split())}; do
        install -D -m 0644 "${S}/$rel" "${D}${datadir}/wgcf/licenses/$rel"
    done
}
RDEPENDS:${PN} = "ca-certificates wireguard-tools"
