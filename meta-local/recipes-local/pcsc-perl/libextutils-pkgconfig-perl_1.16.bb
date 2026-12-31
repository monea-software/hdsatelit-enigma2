SUMMARY = "Interfata Perl originala pentru pkg-config"
HOMEPAGE = "https://metacpan.org/release/ExtUtils-PkgConfig"
SECTION = "libs"
LICENSE = "LGPL-2.1-only"
LIC_FILES_CHKSUM = "file://README;md5=7a31a0f03209ca76e86eb9f19c7aa5c5"

SRC_URI = "https://cpan.metacpan.org/authors/id/X/XA/XAOC/ExtUtils-PkgConfig-${PV}.tar.gz"
SRC_URI[sha256sum] = "bbeaced995d7d8d10cfc51a3a5a66da41ceb2bc04fedcab50e10e6300e801c6e"
S = "${UNPACKDIR}/ExtUtils-PkgConfig-${PV}"

inherit cpan pkgconfig

DEPENDS += "pkgconfig-native"
RDEPENDS:${PN} += "pkgconfig perl-module-carp"
BBCLASSEXTEND = "native"

# META declara lgpl_2_1; POD nu contine o permisiune pentru versiuni ulterioare.
# Providerul executabilului este pkgconfig in snapshotul OE fixat.
