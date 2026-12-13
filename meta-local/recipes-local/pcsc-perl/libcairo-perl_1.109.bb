SUMMARY = "Interfata Perl XS originala pentru Cairo"
HOMEPAGE = "https://metacpan.org/release/Cairo"
SECTION = "libs"
LICENSE = "LGPL-2.1-or-later"
LIC_FILES_CHKSUM = "file://README;md5=2c04449a8792551ec782bc91e9c46e81 file://LICENSE;md5=b0581a48127dff7d194ec2d8ca73994b"

SRC_URI = "https://cpan.metacpan.org/authors/id/X/XA/XAOC/Cairo-${PV}.tar.gz"
SRC_URI[sha256sum] = "8219736e401c2311da5f515775de43fd87e6384b504da36a192f2b217643077f"
S = "${UNPACKDIR}/Cairo-${PV}"

inherit cpan pkgconfig

DEPENDS += "cairo libextutils-depends-perl-native libextutils-pkgconfig-perl-native"
RDEPENDS:${PN} += "cairo perl-module-dynaloader perl-module-carp"
BBCLASSEXTEND = "native"

EXTRA_CPANFLAGS += 'LDDLFLAGS="${LDFLAGS} -shared"'

# Normalizam numai metadatele generate, nu sursele originale CPAN.
do_install[postfuncs] += "${@'' if bb.data.inherits_class('native', d) else 'hds_normalize_info'}"
python hds_normalize_info() {
    import pathlib
    root = pathlib.Path(d.getVar('D'))
    for f in root.glob('**/Install/Files.pm'):
        text = f.read_text().replace(d.getVar('RECIPE_SYSROOT'), '')
        mode = f.stat().st_mode
        f.chmod(mode | 0o200)
        f.write_text(text)
        f.chmod(mode)
}

# Antete, typemap si Files.pm pentru consumatori XS, separate de runtime.
FILES:${PN}-dev += "${libdir}/perl5/*/Cairo/Install ${libdir}/perl5/*/*/Cairo/Install ${libdir}/perl5/*/*/*/Cairo/Install ${libdir}/perl5/*/*/*/*/Cairo/Install"
RDEPENDS:${PN}-dev += "libextutils-depends-perl libextutils-pkgconfig-perl"
