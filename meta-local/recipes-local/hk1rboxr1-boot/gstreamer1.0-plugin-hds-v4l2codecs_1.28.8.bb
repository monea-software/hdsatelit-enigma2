# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RBX2212A (23.12.2026): the hardware video decoders of the HK1 RBOX R1 (Rockchip RK3318: rkvdec and Hantro, V4L2 stateless) for GStreamer.
# Without it every channel is decoded by the processor, which is too slow for HD: measured on the box, 60 s of 720p50 H.264 take 74 s with all
# four cores; with it 12 s, bit for bit the same picture. The kernel has had the drivers from the start.
# Only the v4l2codecs plugin, built apart from gstreamer1.0-plugins-bad: a new option there would change the hash of every recipe that
# depends on it, WebKit first (hours), and the plugins of the common aarch64 feed. Same source and version as gstreamer1.0-plugins-bad; its
# libgstcodecs and libgstcodecparsers come from there.
SUMMARY = "GStreamer plugin for the V4L2 stateless video decoders (HK1 RBOX R1)"
HOMEPAGE = "https://gstreamer.freedesktop.org/"
LICENSE = "LGPL-2.1-or-later"
LIC_FILES_CHKSUM = "file://COPYING;md5=4fbd65380cdd255951079008b364516c"

DEPENDS = "gstreamer1.0 gstreamer1.0-plugins-base gstreamer1.0-plugins-bad libgudev libdrm glib-2.0-native"

SRC_URI = "https://gstreamer.freedesktop.org/src/gst-plugins-bad/gst-plugins-bad-${PV}.tar.xz \
    file://0001-v4l2codecs-tell-downstream-about-interlaced-video.patch \
    file://0002-v4l2codecs-h264-mpeg2-a-damaged-picture-is-dropped-not-fatal.patch \
"
SRC_URI[sha256sum] = "670d888bde8242579b0d8e91f60cf337aa7be20ca7c315ebfbdd6e5a9218d104"
S = "${UNPACKDIR}/gst-plugins-bad-${PV}"

inherit meson pkgconfig gettext

COMPATIBLE_MACHINE = "^hk1rboxr1$"
PACKAGE_ARCH = "${MACHINE_ARCH}"

EXTRA_OEMESON = "-Dauto_features=disabled -Dv4l2codecs=enabled -Dvideoparsers=enabled -Dintrospection=disabled \
    -Dtests=disabled -Dexamples=disabled -Ddoc=disabled -Dnls=disabled -Dgpl=disabled"

# another version of plugins-bad in the build would bring a libgstcodecs this plugin was not made for
python () {
    alta = d.getVar('PREFERRED_VERSION_gstreamer1.0-plugins-bad')
    if alta and not alta.startswith(d.getVar('PV')):
        bb.warn('gstreamer1.0-plugin-hds-v4l2codecs %s: gstreamer1.0-plugins-bad is %s, bring this recipe to it' % (d.getVar('PV'), alta))
}

do_install:append() {
    # everything else belongs to gstreamer1.0-plugins-bad
    mv ${D}${libdir}/gstreamer-1.0/libgstv4l2codecs.so ${WORKDIR}/libgstv4l2codecs.so.gata
    rm -rf ${D}/*
    install -d ${D}${libdir}/gstreamer-1.0
    install -m 0755 ${WORKDIR}/libgstv4l2codecs.so.gata ${D}${libdir}/gstreamer-1.0/libgstv4l2codecs.so
}

FILES:${PN} = "${libdir}/gstreamer-1.0/libgstv4l2codecs.so"
