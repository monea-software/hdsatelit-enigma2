# Novaler Multibox 4K SE, PRO si 4K (meta-maxytec, MBX0412A 04.12.2026): maxytec-libs.inc cere RDEPENDS libbluray si
# openssl10. libbluray nu intra in imaginea HD Satelit (SKIP_RECIPE si politica discurilor din hdsatelit.conf; FFmpeg-ul
# nostru nu il foloseste), deci do_rootfs cadea: "maxytec-libs-3798mv200 requires libbluray". Ca la ZGEMMA H8 SE
# (airdigital-libs-3798mv200.bbappend), dependinta se scoate; fisierele OEM raman exact cele din catalogul vendor.
# Numai pluginurile FFmpeg private ale SDK (libffmpegformat, HA.AUDIO.FFMPEG_ADEC/WMAPRO, HV.VIDEO.FFMPEG_VDEC,
# libavformat.so.57) cer libbluray.so.1; imaginea reda prin GStreamer. PR neschimbat (versiunea din catalog ramane).
RDEPENDS:${PN}:remove = "libbluray"
