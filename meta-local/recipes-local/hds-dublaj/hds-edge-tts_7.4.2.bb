SUMMARY = "Motor de voce Microsoft pentru HD Satelit"
LICENSE = "LGPL-3.0-only & MIT"
LIC_FILES_CHKSUM = "file://LICENSE;md5=2ba9e0b9848caf22d1c24973d2594f5c"
SRC_URI = "https://files.pythonhosted.org/packages/e1/c9/f1320d79a9f39b80604c561dff171a1cd725d99c89a15b24ab98fec85a49/edge_tts-${PV}.tar.gz"
SRC_URI[sha256sum] = "5fbb9f94f1bcde2964776cd62640e652a1f8b437e3d1b853e81af252e1136492"
S = "${UNPACKDIR}/edge_tts-${PV}"
inherit python3-dir
RDEPENDS:${PN} = "python3-aiohttp python3-typing-extensions python3-certifi python3-asyncio python3-xml"
do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install() {
    install -d ${D}${PYTHON_SITEPACKAGES_DIR}/edge_tts
    cp -R --no-preserve=ownership ${S}/src/edge_tts/. ${D}${PYTHON_SITEPACKAGES_DIR}/edge_tts/
}
FILES:${PN} = "${PYTHON_SITEPACKAGES_DIR}/edge_tts"
