SUMMARY = "Integrarea originala Cairo GObject pentru Perl"
HOMEPAGE = "https://metacpan.org/release/Cairo-GObject"
SECTION = "libs"
LICENSE = "LGPL-2.1-or-later"
LIC_FILES_CHKSUM = "file://README;md5=c478de322e5b4028a54bcc997ca2b4bf file://LICENSE;md5=4474796e8f9755c9ee94eb42ac1bb396"

SRC_URI = "https://cpan.metacpan.org/authors/id/X/XA/XAOC/Cairo-GObject-${PV}.tar.gz"
SRC_URI[sha256sum] = "8d896444d71e1d0bca3d24e31e5d82bd0d9542aaed91d1fb7eab367bce675c50"
S = "${UNPACKDIR}/Cairo-GObject-${PV}"

inherit cpan pkgconfig

DEPENDS += "cairo libglib-perl libcairo-perl libglib-perl-native libcairo-perl-native libextutils-depends-perl-native libextutils-pkgconfig-perl-native"
RDEPENDS:${PN} += "cairo-gobject perl-module-xsloader libglib-perl libcairo-perl perl-module-dynaloader"
BBCLASSEXTEND = "native"

EXTRA_CPANFLAGS += 'LDDLFLAGS="${LDFLAGS} -shared"'

HDS_TARGET_INFO = "Cairo Glib"

# Gazda importa XS nativ; ExtUtils::Depends citeste exclusiv metadate target.
EXTRA_PERLFLAGS:append:class-target = " -I${B}/hds-target-info"
do_configure[prefuncs] += "${@'' if bb.data.inherits_class('native', d) else 'hds_target_info'}"
python hds_target_info() {
    import pathlib, shutil, re
    root = pathlib.Path(d.getVar('RECIPE_SYSROOT'))
    view = pathlib.Path(d.getVar('B')) / 'hds-target-info'
    for module in d.getVar('HDS_TARGET_INFO').split():
        rel = module.replace('::', '/') + '/Install'
        hits = list((root / d.getVar('libdir').lstrip('/') / 'perl5').glob('**/' + rel + '/Files.pm'))
        if len(hits) != 1:
            bb.fatal('Metadate target lipsa sau ambigue: ' + module)
        dest = view / rel
        # O noua configurare poate suprascrie copii instalate read-only.
        for old in dest.glob('**/*'):
            if old.is_file():
                old.chmod(0o644)
        shutil.copytree(hits[0].parent, dest, dirs_exist_ok=True)
        f = dest / 'Files.pm'
        f.chmod(0o644)
        text = f.read_text()
        # Files.pm instalat are cai finale; numai vederea de configurare
        # primeste prefixul sysroot al consumatorului.
        text = re.sub(r'(-[IL])(/[^\s\'";]+)', lambda m: m[1] + str(root) + m[2], text)
        f.write_text(text)
}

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
FILES:${PN}-dev += "${libdir}/perl5/*/Cairo/GObject/Install ${libdir}/perl5/*/*/Cairo/GObject/Install ${libdir}/perl5/*/*/*/Cairo/GObject/Install ${libdir}/perl5/*/*/*/*/Cairo/GObject/Install"
RDEPENDS:${PN}-dev += "libextutils-depends-perl libextutils-pkgconfig-perl"
