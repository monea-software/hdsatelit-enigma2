SUMMARY = "Decodor RDS cu iesire JSON pentru radioul FM"
HOMEPAGE = "https://github.com/windytan/redsea"
LICENSE = "MIT AND ISC AND BSD-3-Clause"
LIC_FILES_CHKSUM = "file://LICENSE;md5=884926124e31c67b8c1bdaa062802dec \
                    file://src/text/rdsstring.cc;beginline=1;endline=16;md5=ab3b76ea50aa56effc08e2b089d33e76 \
                    file://ext/iconvpp/iconv.hpp;beginline=1;endline=27;md5=77dbd6b4f0083e650e464673e0e0913e"

# Versiunea care accepta --show-partial (-p), MPX S16LE mono la 171 kHz.
SRC_URI = "git://github.com/windytan/redsea.git;protocol=https;branch=master;destsuffix=redsea"
SRCREV = "4cc27df9939798e800c4ff7cb484be6d9bf68b4d"
PV = "1.3.1"
PR = "r0"
S = "${UNPACKDIR}/redsea"

DEPENDS = "libsndfile1 liquid-dsp nlohmann-json virtual/libiconv"
inherit meson pkgconfig
EXTRA_OEMESON = "-Dbuild_tests=false --wrap-mode=nodownload"

do_install:append() {
    install -d ${D}${datadir}/licenses/${PN}
    install -m 0644 ${S}/LICENSE ${D}${datadir}/licenses/${PN}/LICENSE
    head -n 27 ${S}/ext/iconvpp/iconv.hpp > ${D}${datadir}/licenses/${PN}/LICENSE.iconvpp
    head -n 16 ${S}/src/text/rdsstring.cc > ${D}${datadir}/licenses/${PN}/LICENSE.ISC
}
FILES:${PN} += "${datadir}/licenses/${PN}"
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'
