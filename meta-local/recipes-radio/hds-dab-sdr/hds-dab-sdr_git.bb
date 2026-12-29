# hds-dab-sdr: programul de receptie DAB/DAB+ al pluginului „Radio DAB+ prin USB”: stick RTL-SDR -> demodulare si corectie de erori -> sunet
# comprimat (LOAS la DAB+, cadre MP2 la DAB) + evenimente JSON. Tinta proprie (files/hds-dab-sdr: main.cpp, CMakeLists.txt) peste nucleul
# welle.io; interfata welle.io si welle-cli nu se construiesc. Proces separat, pornit de plugin numai cat omul cauta sau asculta.
#
# Fara decodoare de sunet, deci fara faad2, mpg123, lame si alsa (regula imaginii: numai cai sigure legal; AAC-ul il decodeaza placa, prin
# licenta cipului, ca la DAB+ din satelit). Peticul 0001 scoate decodorul AAC din DABlin (DABLIN_AAC_NONE), lasa sunetul neatins in
# DecoderAdapter si lasa CRTL_SDR sa deschida stickul ales. Peticul se face cu lucru-sesiune/oe-60/dab-rtlsdr/unelte/fa-petic-welle.sh.
#
# Licente, citite in sursa la comiterea de mai jos (inventarul fisier cu fisier: LICENTE-INVENTAR.txt):
#   main.cpp, CMakeLists.txt: GPL-3.0-or-later (Monea Software & HD Satelit);
#   src/backend/{dabplus_decoder,pad_decoder,mot_manager,tools}*, subchannel_sink.h: GPL-3.0-or-later (Stefan Poeschel, DABlin), deci
#   programul intreg se distribuie GPL-3.0-or-later, nu GPL-2.0-only cum ar lasa de inteles COPYING-ul proiectului;
#   restul welle.io: GPL-2.0-or-later (Albrecht Lohofener, Matthias P. Braendli, Jan van Katwijk si altii);
#   src/libs/fec: LGPL-2.1 (Phil Karn); src/various/ringbuffer.h: MIT (Ross Bencina, Phil Burk).
# Bibliotecile: rtl-sdr GPL-2.0-or-later, fftw GPL-2.0-or-later, libusb LGPL-2.1-or-later: toate merg cu GPL-3.0-or-later.

SUMMARY = "Program de receptie DAB/DAB+ printr-un stick RTL-SDR"
DESCRIPTION = "Demodulare DAB/DAB+ in proces separat, cu iesire de sunet comprimat, pentru pluginul Radio DAB+ prin USB. \
Numai pentru imaginea HD Satelit."
HOMEPAGE = "https://moneasoftware.com"
SECTION = "multimedia"
LICENSE = "GPL-3.0-or-later AND GPL-2.0-or-later AND LGPL-2.1-only AND MIT"
LIC_FILES_CHKSUM = "file://COPYING;md5=211626514f1461d76feb728b8caf0a9c \
                    file://src/libs/fec/LICENSE;md5=64e57bd01e1bf2a1350b7689ce33983c \
                    file://${COMMON_LICENSE_DIR}/GPL-3.0-or-later;md5=1c76c4cc354acaac30ed4d5eefea7245"

SRCREV = "512558d1f8ac4c524d3c63e97510ea36c1bd7a70"
PV = "0.1.0+git"
PR = "r2"

SRC_URI = "git://github.com/AlbrechtL/welle.io.git;protocol=https;branch=master;destsuffix=welle \
           file://0001-sunet-comprimat-fara-decodoare.patch \
           file://hds-dab-sdr;subdir=welle \
           file://hds-pantasat-sdr \
"
S = "${UNPACKDIR}/welle"
OECMAKE_SOURCEPATH = "${S}/hds-dab-sdr"

DEPENDS = "fftw rtl-sdr libusb1"

# The original extension can already be installed with only Enigma2 declared.
# Installing its PCM provider must also supply the FM decoder it checks at startup.
PACKAGES =+ "hds-pantasat-sdr"
RDEPENDS:${PN} += "rtl-sdr"
RDEPENDS:hds-pantasat-sdr = "${PN} (= ${EXTENDPKGV}) redsea ffmpeg python3-core python3-ctypes python3-io python3-json python3-threading"
RPROVIDES:hds-pantasat-sdr = "dab-cmdline-sdgradio-pcm"
RCONFLICTS:hds-pantasat-sdr = "dab-cmdline-sdgradio-pcm"
FILES:hds-pantasat-sdr = "${bindir}/hds-pantasat-sdr ${bindir}/dab-rtlsdr-sdgradio-pcm"

inherit cmake pkgconfig

EXTRA_OECMAKE = "-DHDS_RTLSDR=ON -DHDS_KISSFFT=OFF -DCMAKE_POLICY_VERSION_MINIMUM=3.5"

# gzip instead of the zstd default, as the other recipes of this layer
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'

# textele licentelor programului stau langa el, pe receptor
do_install:append() {
    install -m 0755 ${UNPACKDIR}/hds-pantasat-sdr ${D}${bindir}/hds-pantasat-sdr
    ln -s hds-pantasat-sdr ${D}${bindir}/dab-rtlsdr-sdgradio-pcm
    install -d ${D}${datadir}/licenses/${PN}
    install -m 0644 ${S}/COPYING ${D}${datadir}/licenses/${PN}/COPYING
    install -m 0644 ${S}/src/libs/fec/LICENSE ${D}${datadir}/licenses/${PN}/LICENSE.fec
    install -m 0644 ${COMMON_LICENSE_DIR}/GPL-3.0-or-later ${D}${datadir}/licenses/${PN}/GPL-3.0-or-later
    install -m 0644 ${S}/hds-dab-sdr/README.md ${D}${datadir}/licenses/${PN}/README.md
}

FILES:${PN} = "${bindir}/hds-dab-sdr ${datadir}/licenses/${PN}"
