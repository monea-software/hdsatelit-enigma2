SUMMARY = "Completarea automata a imaginii NFI mici DM800SE V2"
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"
PV = "1.0"
# PYC1512A (15.12.2026): r1 cu .pyc facute aici (hds-pyc-pornire.py, data fixa), ca dupa actualizarea din feed
# Python sa nu compileze plugin.py/__init__.py pe receptor (pachetul le avea fara .pyc)
PR = "r4.val2812"
# VAL2712A (28.12.2026): r4 because -continut no longer asks for the writer of images: it is in the image (packagegroups/hdsatelit-base.bbappend)
# CAN2212A (22.12.2026): r3 because -continut no longer asks for enigma2-hdsatelit-oaweather-compat, now empty; the hard dependency
# did not let the OAWeather plugin take its place.
# GIS2012 (20.12.2026): r2 because -continut now also brings Edge TTS and PyGObject/pycairo.
COMPATIBLE_MACHINE = "^dm800sev2$"
PACKAGE_ARCH = "${MACHINE_ARCH}"
SRC_URI = "file://plugin.py"
S = "${UNPACKDIR}"
inherit python3native
FILESEXTRAPATHS:prepend := "${THISDIR}/../../recipes-local/enigma2-hdsatelit/files:"
SRC_URI += " file://hds-pyc-pornire.py"
PACKAGES =+ "${PN}-continut"
ALLOW_EMPTY:${PN}-continut = "1"
FILES:${PN}-continut = ""
FILES:${PN} = "${libdir}/enigma2/python/Plugins/SystemPlugins/HdsDm800sev2Completari"
RDEPENDS:${PN} = "enigma2-hdsatelit"

# Toate functiile iesite din transportul initial sunt aduse automat din feed.
RDEPENDS:${PN}-continut = "ffmpeg hds-software-video gstreamer1.0-libav gstreamer1.0-plugin-hds-mpegh \
    gstreamer1.0-plugin-hds-dts-ac3 gstreamer1.0-plugins-base gstreamer1.0-plugins-good \
    gstreamer1.0-plugins-ugly-asf gstreamer1.0-plugins-ugly-dvdsub \
    gstreamer1.0-plugins-bad-mpegpsdemux gstreamer1.0-plugins-bad-mpegtsdemux \
    gstreamer1.0-plugins-bad-opusparse gstreamer1.0-plugins-bad-videoparsersbad \
    gstreamer1.0-plugins-bad-dash gstreamer1.0-plugins-bad-hls \
    libdvdread libdvdnav libdreamdvd python3-tmdbsimple python3-mutagen \
    python3-backports-lzma python3-sqlite3 python3-xmlrpc python3-zoneinfo \
    openvpn parted mtools exfatprogs \
    python3-future python3-pillow python3-image python3-trio python3-treq \
    python3-puremagic python3-pexpect python3-pyusb \
    enigma2-hdsatelit-youtube hdsatelit-opensubtitles \
    enigma2-hdsatelit-po-toate hds-calibration-assets hdsatelit-ajutor hdsatelit-cauta-dictionar \
    hds-edge-tts python3-pygobject python3-pycairo"
# GIS2012 (20.12.2026): Edge TTS (DUB1612A) and PyGObject/pycairo (FAM1612F) left the web NFI for its 120 MiB budget.
include ecrane.inc

do_configure[noexec] = "1"
do_compile[noexec] = "1"
do_install() {
    install -d ${D}${libdir}/enigma2/python/Plugins/SystemPlugins/HdsDm800sev2Completari
    install -m 0644 ${S}/plugin.py ${D}${libdir}/enigma2/python/Plugins/SystemPlugins/HdsDm800sev2Completari/plugin.py
    touch ${D}${libdir}/enigma2/python/Plugins/SystemPlugins/HdsDm800sev2Completari/__init__.py
}
do_install:append() {
    ${PYTHON} ${UNPACKDIR}/hds-pyc-pornire.py ${D} ${libdir}/enigma2/python/Plugins/SystemPlugins/HdsDm800sev2Completari ${SOURCE_DATE_EPOCH_FALLBACK} ${PYTHON_BASEVERSION}
}
