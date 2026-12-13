# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Configuratia decodoarelor OE-Alliance, inclusiv peticul AC-4 al stratului comun.
# Citirea Blu-ray ramane activa in varianta completa a bibliotecilor.
# NAND mic: aceeasi ABI, configuratia restransa probata anterior. Construirea
# feedului seteaza HDS_FFMPEG_COMPLET=1 explicit; r14 inlocuieste r13.mic prin
# mecanismul obisnuit de actualizare, fara suprascriere manuala de biblioteci.
HDS_FFMPEG_COMPLET ?= "${@'0' if 'hdsflashmic' in (d.getVar('OVERRIDES') or '').split(':') else '1'}"
PR:append = "${@'.hds14.2' if d.getVar('HDS_FFMPEG_COMPLET') == '1' else '.hds13.mic'}"
LICENSE_FLAGS = ""
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append = "${@' file://0002-mpegh-stereo-implicit.patch file://0003-video-frame-cache.patch file://hdsframecache.h file://0004-mpegh-pts-numarat.patch' if d.getVar('HDS_FFMPEG_COMPLET') == '1' else ''}"

python do_patch:append() {
    import shutil
    if d.getVar('HDS_FFMPEG_COMPLET') == '1':
        shutil.copyfile(d.getVar('UNPACKDIR') + '/hdsframecache.h', d.getVar('S') + '/libavcodec/hdsframecache.h')
}
PACKAGECONFIG:remove = "dav1d"
PACKAGECONFIG[libuavs3d] = "--enable-libuavs3d,--disable-libuavs3d,uavs3d"
PACKAGECONFIG[libmpeghdec] = "--enable-libmpeghdec,--disable-libmpeghdec,mpeghdec"
# OE-Core 9 uses libdav1d; the old alias otherwise adds both enable and disable.
PACKAGECONFIG:append = "${@' libbluray libuavs3d libmpeghdec libdav1d' if d.getVar('HDS_FFMPEG_COMPLET') == '1' else ''}"
# r0 permits an executable stack and prints its banner into rawvideo stdout.
# An update from the small variant must also replace that already-installed decoder.
RDEPENDS:libavcodec:append = "${@' uavs3d (>= 1.2.0+git0+0e20d2c291-r2)' if d.getVar('HDS_FFMPEG_COMPLET') == '1' else ''}"
# MPEG-H este disponibil si aplicatiilor care folosesc libavcodec direct.
USE_NONFREE = "${@'yes' if d.getVar('HDS_FFMPEG_COMPLET') == '1' else ''}"
HDS_FFMPEG_LICENTA = "${@'GPL-3.0-or-later' if d.getVar('HDS_FFMPEG_COMPLET') == '1' else 'LGPL-2.1-or-later'}"
LICENSE:append = "${@' AND GPL-3.0-or-later' if d.getVar('HDS_FFMPEG_COMPLET') == '1' else ''}"
LICENSE:${PN} = "${HDS_FFMPEG_LICENTA}"
LICENSE:libavcodec = "${HDS_FFMPEG_LICENTA}"
LICENSE:libavdevice = "${HDS_FFMPEG_LICENTA}"
LICENSE:libavfilter = "${HDS_FFMPEG_LICENTA}"
LICENSE:libavformat = "${HDS_FFMPEG_LICENTA}"
LICENSE:libavutil = "${HDS_FFMPEG_LICENTA}"
LICENSE:libswresample = "${HDS_FFMPEG_LICENTA}"
LICENSE:libswscale = "${HDS_FFMPEG_LICENTA}"
# Stratului comun ii lipsesc codoarele folosite de recodarea proprie.
EXTRA_FFCONF:append = "${@' --enable-version3 --enable-nonfree --enable-encoder=ac3_fixed --enable-encoder=mpeg2video' if d.getVar('HDS_FFMPEG_COMPLET') == '1' else ''}"
# The ffmpeg program is installed with the base package group.

do_configure:append() {
    if [ "${HDS_FFMPEG_COMPLET}" = 1 ]; then
        for c in AC4 LIBUAVS3D LIBMPEGHDEC VVC LIBDAV1D; do
            grep -q "^#define CONFIG_${c}_DECODER 1$" ${B}/config_components.h || bbfatal "ffmpeg: missing decoder $c"
        done
    fi
}

do_install:append() {
    install -d ${D}${datadir}/hdsatelit
    if [ "${HDS_FFMPEG_COMPLET}" = 1 ]; then
        printf 'VVC AVS3\n' > ${D}${datadir}/hdsatelit/software-video-codecs
        printf 'complet\n' > ${D}${datadir}/hdsatelit/ffmpeg-varianta
    else
        printf 'mic\n' > ${D}${datadir}/hdsatelit/ffmpeg-varianta
    fi
}
FILES:libavcodec += "${datadir}/hdsatelit/software-video-codecs"
FILES:libavcodec += "${datadir}/hdsatelit/ffmpeg-varianta"

# Refresh cached decoder features after a library update.
pkg_postinst:libavcodec:append() {
	for home in /home/root /root; do
		rm -f "$D$home/.cache/gstreamer-1.0"/registry.*.bin
	done
}

include ${@'ffmpeg-mic.inc' if d.getVar('HDS_FFMPEG_COMPLET') != '1' else ''}
