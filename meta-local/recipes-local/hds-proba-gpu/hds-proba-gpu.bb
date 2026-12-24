# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "Probă EGL și OpenGL ES în memorie pe Mali-G31"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
COMPATIBLE_MACHINE = "^gtmedia-combo$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
SRC_URI = "file://hds-proba-gpu.c"
S = "${UNPACKDIR}"
DEPENDS = "virtual/egl virtual/libgles2"
# gtx-mali furnizează și modules-load.d/mali_kbase.conf.
RDEPENDS:${PN} = "gtx-mali-fbdev kernel-module-mali-kbase"

do_compile() {
    ${CC} ${CPPFLAGS} ${CFLAGS} ${S}/hds-proba-gpu.c ${LDFLAGS} -o hds-proba-gpu -lEGL -lGLESv2
}

do_install() {
    install -Dm0755 ${B}/hds-proba-gpu ${D}${bindir}/hds-proba-gpu
}
