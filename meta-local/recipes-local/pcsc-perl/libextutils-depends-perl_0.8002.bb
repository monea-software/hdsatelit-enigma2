SUMMARY = "Metadate de constructie pentru extensii Perl XS"
HOMEPAGE = "https://metacpan.org/release/ExtUtils-Depends"
SECTION = "libs"
LICENSE = "Artistic-1.0-Perl OR GPL-1.0-or-later"
LIC_FILES_CHKSUM = "file://README;md5=d48d93d721e3ba51a660a7549f6d8743"

SRC_URI = "https://cpan.metacpan.org/authors/id/E/ET/ETJ/ExtUtils-Depends-${PV}.tar.gz"
SRC_URI[sha256sum] = "02b9a46450050ce19b325b23e46bb4ec644229d7f2d95044f67a86d8efacdc29"
S = "${UNPACKDIR}/ExtUtils-Depends-${PV}"

inherit cpan pkgconfig

DEPENDS += ""
RDEPENDS:${PN} += "perl-module-carp perl-module-config perl-module-file-find perl-module-file-spec perl-module-data-dumper perl-module-io-file"
BBCLASSEXTEND = "native"
