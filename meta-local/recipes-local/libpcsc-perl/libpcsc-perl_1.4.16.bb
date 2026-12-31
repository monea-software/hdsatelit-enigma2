SUMMARY = "Interfata Perl originala pentru PC/SC"
DESCRIPTION = "Modulele Chipcard::PCSC si Chipcard::PCSC::Card, cu extensia XS compilata pentru Perl si arhitectura destinatie."
HOMEPAGE = "https://github.com/LudovicRousseau/pcsc-perl"
SECTION = "libs"
LICENSE = "GPL-2.0-or-later"
LIC_FILES_CHKSUM = "file://LICENCE;md5=b234ee4d69f5fce4486a80fdaf4a4263"

SRC_URI = "https://cpan.metacpan.org/authors/id/W/WH/WHOM/Chipcard-PCSC-v${PV}.tar.gz"
SRC_URI[sha256sum] = "3b5e29d634435f1426ecdcdf79ba351b4e2658f36c3c22be37b1d31e36ca8fa9"
S = "${UNPACKDIR}/Chipcard-PCSC-v${PV}"

inherit cpan pkgconfig

DEPENDS += "pcsc-lite"

# Makefile.PL suprascrie LDDLFLAGS cu sirul gol pe Linux. Pastram legarea
# partajata si optiunile OE; -ldl este necesar si pe libc anterioare glibc2.34.
EXTRA_CPANFLAGS += 'LDDLFLAGS="${LDFLAGS} -shared" LIBS="-ldl"'

# PCSCperl.h deschide libpcsclite.so.1 cu dlopen: nu exista DT_NEEDED pentru
# aceasta biblioteca, deci detectarea automata shlib nu poate adauga dependinta.
RDEPENDS:${PN} += "pcsc-lite-lib perl-module-carp perl-module-exporter perl-module-dynaloader"

# Nicio executie a test.pl: testul upstream cere cititor si card fizic.
# cpan foloseste configuratia Perl target si directoarele vendor versionate;
# pachetul ramane specific arhitecturii (contine auto/Chipcard/PCSC/PCSC.so).
BBCLASSEXTEND = "native"
