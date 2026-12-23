# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "Set privat FFmpeg ABI62/60/6 pentru extensii"
HOMEPAGE = "https://ffmpeg.org/"
LICENSE = "LGPL-3.0-or-later AND ISC AND MIT AND BSD-2-Clause AND BSD-3-Clause AND IJG"
LIC_FILES_CHKSUM = "file://COPYING.LGPLv3;md5=e6a600fd5e1d9cbde2d983680233ad02"
SRC_URI = "https://ffmpeg.org/releases/ffmpeg-${PV}.tar.xz"
SRC_URI[sha256sum] = "7138d28c96d9d3e3af4ee3d8cad72741f8ffb40da90c1112235dea3ecd3178a3"
S = "${UNPACKDIR}/ffmpeg-${PV}"
DEPENDS = "openssl zlib alsa-lib srt"
HDS_FFMPEG8_ARCH_ARGS = ""
HDS_FFMPEG8_ARCH_ARGS:h8 = "--disable-neon --disable-vfpv3"
inherit pkgconfig
# FAA1712C (17.12.2026): also aarch64 (Dreambox One/Two and the Amlogic boxes share the aarch64 feed directory; the
# feed gate asks this package on every receiver). Same private libraries and soname checks as on ARM.
COMPATIBLE_HOST = "(arm|aarch64).*-linux"

# Nu devine furnizorul global FFmpeg si nu suprascrie bibliotecile imaginii.
PRIVATE_LIBS = "libavcodec.so.62 libavformat.so.62 libavdevice.so.62 libavfilter.so.11 libavutil.so.60 libswresample.so.6 libswscale.so.9"
FILES:${PN} = "${libdir}/hds-ffmpeg8/*.so.* ${datadir}/licenses/${PN}"

do_configure() {
    ${S}/configure \
        --prefix=${prefix}/hds-ffmpeg8 --libdir=${libdir}/hds-ffmpeg8 --shlibdir=${libdir}/hds-ffmpeg8 \
        --enable-cross-compile --target-os=linux --arch=${TARGET_ARCH} \
        --cc="${CC}" --cxx="${CXX}" --ld="${CCLD}" \
        --ar="${AR}" --nm="${NM}" --ranlib="${RANLIB}" --strip="${STRIP}" \
        --host-cc="${BUILD_CC}" --host-ld="${BUILD_CC}" \
        --host-cflags="${BUILD_CFLAGS}" --host-ldflags="${BUILD_LDFLAGS}" \
        --extra-cflags="${CFLAGS} -fPIC" --extra-ldflags="${LDFLAGS}" \
        --sysroot=${STAGING_DIR_TARGET} --pkg-config=pkg-config \
        --enable-shared --disable-static --disable-doc --disable-debug \
        --disable-autodetect --disable-ffplay --disable-stripping \
        --disable-gpl --disable-nonfree --enable-version3 \
        --enable-openssl --enable-zlib --enable-libsrt --enable-alsa --enable-pthreads ${HDS_FFMPEG8_ARCH_ARGS}
    grep -q '^#define FFMPEG_LICENSE "LGPL version 3 or later"$' ${B}/config.h || \
        bbfatal "Bibliotecile media private8 nu au licenta LGPL3 asteptata"
}

do_compile() {
    oe_runmake
}

do_install() {
    oe_runmake install DESTDIR="${D}"
    rm -rf ${D}${prefix}/hds-ffmpeg8 ${D}${libdir}/hds-ffmpeg8/pkgconfig
    rm -f ${D}${libdir}/hds-ffmpeg8/*.so
    install -d ${D}${datadir}/licenses/${PN}
    install -m 0644 ${S}/COPYING.LGPLv3 ${S}/COPYING.LGPLv2.1 ${S}/LICENSE.md ${D}${datadir}/licenses/${PN}/
    for soname in ${PRIVATE_LIBS}; do
        test -L ${D}${libdir}/hds-ffmpeg8/$soname || bbfatal "Lipseste biblioteca privata $soname"
        ${READELF} -d ${D}${libdir}/hds-ffmpeg8/$soname | grep -F "Library soname: [$soname]" || \
            bbfatal "SONAME privat gresit: $soname"
    done
}
