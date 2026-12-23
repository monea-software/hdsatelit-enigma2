SUMMARY = "HD Satelit: proces separat pentru recunoasterea locala"
# r1: "flux", "kroko" and "nemo" (PRP2112A) came with the version of 0.8.1; who had taken it from there kept a program that refuses them.
PR = "r1"
LICENSE = "Apache-2.0"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/Apache-2.0;md5=89aea4e17d99a7cacdbeed46a0096b10"
SRC_URI = "file://hds-vorbire.c"
S = "${UNPACKDIR}"
DEPENDS = "hds-vorbire-runtime"
RDEPENDS:${PN} = "hds-vorbire-runtime"
COMPATIBLE_HOST = "(arm|aarch64).*-linux"
do_configure[noexec] = "1"
do_compile() {
    ${CC} ${CPPFLAGS} ${CFLAGS} -I${STAGING_INCDIR}/hds-vorbire \
        ${S}/hds-vorbire.c -L${STAGING_LIBDIR}/hds-vorbire \
        -lsherpa-onnx-c-api ${LDFLAGS} -Wl,-rpath,${libdir}/hds-vorbire -o hds-vorbire
}
do_install() {
    install -d ${D}${bindir}
    install -m 0755 ${B}/hds-vorbire ${D}${bindir}/
}
