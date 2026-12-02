# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
SUMMARY = "Media Center: legaturi spre FFmpeg-ul complet al imaginii"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
inherit allarch
PR = "r2.kod1.uni1"
# Pastreaza caile lansatorului si inlocuieste copiile vechi la opkg upgrade.
# Setul complet include zlib/PNG si JPEG, pastrand reparatia KOD1.
# Toate bibliotecile se actualizeaza impreuna, inclusiv pe NAND mic.
RDEPENDS:${PN} = "ffmpeg (>= 9.0.2-r0.hds14) libavcodec (>= 9.0.2-r0.hds14) libavdevice (>= 9.0.2-r0.hds14) libavfilter (>= 9.0.2-r0.hds14) libavformat (>= 9.0.2-r0.hds14) libavutil (>= 9.0.2-r0.hds14) libswresample (>= 9.0.2-r0.hds14) libswscale (>= 9.0.2-r0.hds14)"
do_install() {
    install -d ${D}${libdir}/kodi/ffmpeg
    for lib in avcodec.so.63 avfilter.so.12 avformat.so.63 avutil.so.61 swresample.so.7 swscale.so.10; do
        ln -s ../../lib$lib ${D}${libdir}/kodi/ffmpeg/lib$lib
    done
}
FILES:${PN} = "${libdir}/kodi/ffmpeg"
