SUMMARY = "Interfata Perl originala pentru gettext"
HOMEPAGE = "https://metacpan.org/release/libintl-perl"
SECTION = "libs"
LICENSE = "GPL-3.0-or-later AND LGPL-2.0-or-later"
LIC_FILES_CHKSUM = "file://COPYING;md5=d32239bcb673463ab874e80d47fae504 file://lib/Locale/Messages.pm;md5=64c7b05da82473142ed4eb4e0ee56664 file://Makefile.PL;md5=3da470f548362b1defd32ced4d63545b"

SRC_URI = "https://cpan.metacpan.org/authors/id/G/GU/GUIDO/libintl-perl-${PV}.tar.gz"
SRC_URI[sha256sum] = "a49b08d56813789e5f03289a3f949459eafe9e40a1a9fc066c42c90009a322cf"
S = "${UNPACKDIR}/libintl-perl-${PV}"

inherit cpan pkgconfig

DEPENDS += "gettext"
RDEPENDS:${PN} += "perl-module-cwd perl-module-i18n-langinfo perl-module-base perl-module-bytes perl-module-constant perl-module-integer perl-module-file-spec perl-module-version perl-module-exporter perl-module-posix perl-module-locale perl-module-encode perl-module-encode-alias perl-module-encode-mime-name perl-module-carp perl-module-io-handle perl-module-fcntl"
BBCLASSEXTEND = "native"

# Proba upstream doar compileaza/leaga gettest.exe, nu il executa.
# Config target vine de la cpan; optiunile de legare se propaga si in XS.
EXTRA_CPANFLAGS += 'LDDLFLAGS="${LDFLAGS} -shared"'
# Fallbackul pur Perl ramane inclus, dar lipsa XS nu este acceptata tacit.
do_configure:append() {
    test -f xs_disabled || bbfatal "libintl-perl: xs_disabled lipseste"
    test "$(cat xs_disabled)" = "" || bbfatal "libintl-perl: proba gettext XS a esuat; vezi config.log"
}
