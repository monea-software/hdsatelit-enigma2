# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "HD Satelit MPEG-H stereo decoder for GStreamer"
LICENSE = "BSD-3-Clause"
LIC_FILES_CHKSUM = "file://gsthdsmpegh.c;beginline=1;endline=3;md5=1fb1f3b5c6aa4899cca1d29f85d0d8b9"
SRC_URI = "file://gsthdsmpegh.c"
S = "${UNPACKDIR}"
DEPENDS = "gstreamer1.0 gstreamer1.0-plugins-base mpeghdec"
inherit pkgconfig
do_configure[noexec] = "1"
do_compile() {
    ${CC} ${CFLAGS} ${LDFLAGS} -shared -fPIC -std=gnu11 -Wall -Wextra -Werror=implicit-function-declaration \
        -o ${B}/libgsthdsmpegh.so ${S}/gsthdsmpegh.c \
        $(pkg-config --cflags --libs gstreamer-audio-1.0 mpeghdec)
}
do_install() {
    install -d ${D}${libdir}/gstreamer-1.0
    install -m 0755 ${B}/libgsthdsmpegh.so ${D}${libdir}/gstreamer-1.0/libgsthdsmpegh.so
}
FILES:${PN} = "${libdir}/gstreamer-1.0/libgsthdsmpegh.so"
