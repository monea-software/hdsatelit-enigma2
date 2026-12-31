# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Configuratia decodoarelor OE-Alliance, inclusiv peticul AC-4 al stratului comun.
# Citirea Blu-ray ramane activa in varianta completa a bibliotecilor.
# NAND mic: aceeasi ABI, configuratia restransa probata anterior. Construirea
# feedului seteaza HDS_FFMPEG_COMPLET=1 explicit; r14 inlocuieste r13.mic prin
# mecanismul obisnuit de actualizare, fara suprascriere manuala de biblioteci.
HDS_FFMPEG_COMPLET ?= "${@'0' if 'hdsflashmic' in (d.getVar('OVERRIDES') or '').split(':') else '1'}"
# .hds14.3 (RPC1812A, 18.12.2026): the muxers s16le and hls, so receivers with .hds14.2 take the fix from the feed.
PR:append = "${@'.hds14.3' if d.getVar('HDS_FFMPEG_COMPLET') == '1' else '.hds13.mic'}"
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
# PCP1312A 15.12: HDS_FFMPEG_UAVS3D = 0 scoate AVS3 (nefolosit acum: Eduard 12:43, si HD Satelit OS il are)
HDS_FFMPEG_UAVS3D ?= "1"
PACKAGECONFIG:append = "${@(' libbluray libuavs3d libmpeghdec libdav1d' if d.getVar('HDS_FFMPEG_UAVS3D') == '1' else ' libbluray libmpeghdec libdav1d') if d.getVar('HDS_FFMPEG_COMPLET') == '1' else ''}"
# r0 permits an executable stack and prints its banner into rawvideo stdout.
# An update from the small variant must also replace that already-installed decoder.
RDEPENDS:libavcodec:append = "${@' uavs3d (>= 1.2.0+git0+0e20d2c291-r2)' if d.getVar('HDS_FFMPEG_COMPLET') == '1' and d.getVar('HDS_FFMPEG_UAVS3D') == '1' else ''}"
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
# The image's own ffmpeg command lines (RPC1812A, 18.12.2026). The OE-Alliance bbappend builds with --disable-muxers and
# --disable-encoders and keeps only its list, which has neither the raw s16le muxer nor hls; the voice dubbing and the
# screen reader then failed on every receiver with exit code 234 (Requested output format 's16le' is not known):
#   Components/HdsDublajAudio.pcm: pipe:0 with MP3 (edge, azure, google, openai, elevenlabs), WAV (piper, casa) or
#     -f s16le (gemini), -af atempo, -t 18 -ar 48000 -ac 1 -f s16le pipe:1 (aplay plays it);
#   Components/HdsVorbire.converteste: -f aac/loas/ac3/eac3/mp3 pipe:0, -t, -ac 1 -ar 16000 -f s16le pipe:1;
#   Tools/HdsFluxProxy.py: http(s)/hls input, -c copy -f hls with mpegts segments in files, -progress pipe:2.
# In configure the raw muxer is named pcm_s16le (format name s16le); hls also selects the mov, mpegts and webvtt muxers.
# pcm_s16le is in the OE-Alliance encoder list already; it is named here too so the dubbing does not depend on that list.
EXTRA_FFCONF:append = "${@' --enable-muxer=pcm_s16le --enable-encoder=pcm_s16le --enable-muxer=hls' if d.getVar('HDS_FFMPEG_COMPLET') == '1' else ''}"
# The ffmpeg program is installed with the base package group.

do_configure:append() {
    if [ "${HDS_FFMPEG_COMPLET}" = 1 ]; then
        for c in AC4 ${@'LIBUAVS3D ' if d.getVar('HDS_FFMPEG_UAVS3D') == '1' else ''}LIBMPEGHDEC VVC LIBDAV1D; do
            grep -q "^#define CONFIG_${c}_DECODER 1$" ${B}/config_components.h || bbfatal "ffmpeg: missing decoder $c"
        done
        # Every component of the image's own command lines above (RPC1812A); abuffer and abuffersink are always built.
        for c in PIPE_PROTOCOL FILE_PROTOCOL HTTP_PROTOCOL HTTPS_PROTOCOL \
                MP3_DEMUXER WAV_DEMUXER PCM_S16LE_DEMUXER AAC_DEMUXER LOAS_DEMUXER AC3_DEMUXER EAC3_DEMUXER HLS_DEMUXER \
                MP2_DECODER MP2FLOAT_DECODER MP3_DECODER MP3FLOAT_DECODER PCM_S16LE_DECODER AAC_DECODER AAC_LATM_DECODER \
                AC3_DECODER EAC3_DECODER MPEGAUDIO_PARSER AAC_PARSER AAC_LATM_PARSER AC3_PARSER \
                ATEMPO_FILTER ARESAMPLE_FILTER AFORMAT_FILTER ATRIM_FILTER ANULL_FILTER \
                PCM_S16LE_ENCODER PCM_S16LE_MUXER HLS_MUXER MPEGTS_MUXER; do
            grep -q "^#define CONFIG_${c} 1$" ${B}/config_components.h || bbfatal "ffmpeg: missing $c (image command lines)"
        done
    fi
}

do_install:append() {
    install -d ${D}${datadir}/hdsatelit
    if [ "${HDS_FFMPEG_COMPLET}" = 1 ]; then
        printf '${@'VVC AVS3' if d.getVar('HDS_FFMPEG_UAVS3D') == '1' else 'VVC'}\n' > ${D}${datadir}/hdsatelit/software-video-codecs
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
