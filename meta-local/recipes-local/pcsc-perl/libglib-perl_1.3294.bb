SUMMARY = "Interfata Perl XS originala pentru GLib"
HOMEPAGE = "https://metacpan.org/release/Glib"
SECTION = "libs"
LICENSE = "LGPL-2.1-or-later"
LIC_FILES_CHKSUM = "file://README;md5=3e88e2b4af5509a6ae3c77e9a72db7bf file://LICENSE;md5=48c48cc2141500a0e822ab3ca80ee365"

SRC_URI = "https://cpan.metacpan.org/authors/id/X/XA/XAOC/Glib-${PV}.tar.gz"
SRC_URI[sha256sum] = "d715f5a86bcc187075de85e7ae5bc07b0714d6edc196a92da43986efa44e5cbb"
S = "${UNPACKDIR}/Glib-${PV}"

inherit cpan pkgconfig

DEPENDS += "glib-2.0 libextutils-depends-perl-native libextutils-pkgconfig-perl-native"
RDEPENDS:${PN} += "glib-2.0 perl-module-exporter perl-module-dynaloader perl-module-constant perl-module-overload perl-module-carp"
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
FILES:${PN}-dev += "${libdir}/perl5/*/Glib/Install ${libdir}/perl5/*/*/Glib/Install ${libdir}/perl5/*/*/*/Glib/Install ${libdir}/perl5/*/*/*/*/Glib/Install"
RDEPENDS:${PN}-dev += "libextutils-depends-perl libextutils-pkgconfig-perl"

# Generarea POD upstream importa Glib din blib, deci ar executa XS target.
# Scoatem doar regula din Makefile generat; modulele/sursele sunt intacte.
do_configure[postfuncs] += "${@'' if bb.data.inherits_class('native', d) else 'hds_disable_target_pod'}"
python hds_disable_target_pod() {
    import pathlib, re
    f = pathlib.Path(d.getVar('B')) / 'Makefile'
    text, count = re.subn(r'(?m)^manifypods\s*:[\s\S]*?\n\n', 'manifypods :\n\n', f.read_text(), count=1)
    if count != 1:
        bb.fatal('Regula manifypods nu a fost identificata exact')
    f.write_text(text)
}
FILES:${PN}-dev += "${libdir}/perl5/*/Glib/CodeGen.pm ${libdir}/perl5/*/*/Glib/CodeGen.pm ${libdir}/perl5/*/*/*/Glib/CodeGen.pm ${libdir}/perl5/*/*/*/*/Glib/CodeGen.pm"
FILES:${PN}-dev += "${libdir}/perl5/*/Glib/GenPod.pm ${libdir}/perl5/*/*/Glib/GenPod.pm ${libdir}/perl5/*/*/*/Glib/GenPod.pm ${libdir}/perl5/*/*/*/*/Glib/GenPod.pm"
FILES:${PN}-dev += "${libdir}/perl5/*/Glib/MakeHelper.pm ${libdir}/perl5/*/*/Glib/MakeHelper.pm ${libdir}/perl5/*/*/*/Glib/MakeHelper.pm ${libdir}/perl5/*/*/*/*/Glib/MakeHelper.pm"
FILES:${PN}-dev += "${libdir}/perl5/*/Glib/ParseXSDoc.pm ${libdir}/perl5/*/*/Glib/ParseXSDoc.pm ${libdir}/perl5/*/*/*/Glib/ParseXSDoc.pm ${libdir}/perl5/*/*/*/*/Glib/ParseXSDoc.pm"
RDEPENDS:${PN}-dev += "perl-module-io-file perl-module-file-spec perl-module-data-dumper perl-module-posix perl-module-storable perl-module-cwd"
