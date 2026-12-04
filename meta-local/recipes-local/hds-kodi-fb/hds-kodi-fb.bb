SUMMARY = "Media Center software EGL presentation on HiFB"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
SRC_URI = "file://hds-kodi-fb.c file://hds-kodi-size.h file://hds-kodi-higo.h file://hds-kodi-tde.h"
S = "${UNPACKDIR}"
DEPENDS = "virtual/egl virtual/libgles2"
RDEPENDS:${PN} = "airdigital-libs-3716mv430"
COMPATIBLE_MACHINE = "^h8$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
PR = "r0.kod9"

do_compile() {
    ${CC} ${CFLAGS} -fPIC -shared -Wall -Wextra -Werror \
        ${S}/hds-kodi-fb.c -o libhds-kodi-fb.so ${LDFLAGS} -ldl -lEGL -lGLESv2
}
do_install() {
    install -d ${D}${libdir}/kodi
    install -m 0755 libhds-kodi-fb.so ${D}${libdir}/kodi/
}
FILES:${PN} = "${libdir}/kodi/libhds-kodi-fb.so"
