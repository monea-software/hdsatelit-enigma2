SUMMARY = "Interfata Perl XS originala pentru GObject Introspection"
HOMEPAGE = "https://metacpan.org/release/Glib-Object-Introspection"
SECTION = "libs"
LICENSE = "LGPL-2.1-or-later"
LIC_FILES_CHKSUM = "file://README.md;md5=0dfec1a49c4f3bc83b174fe381615a88 file://LICENSE;md5=19daaacafeea75b77c7339352d6605eb"

SRC_URI = "https://cpan.metacpan.org/authors/id/X/XA/XAOC/Glib-Object-Introspection-${PV}.tar.gz"
SRC_URI[sha256sum] = "555b4f1308939bb3141ea4570ad12e04e27c23329c302c9dc8725409e1049111"
S = "${UNPACKDIR}/Glib-Object-Introspection-${PV}"

inherit cpan pkgconfig

DEPENDS += "glib-2.0 libffi gobject-introspection libglib-perl libglib-perl-native libextutils-depends-perl-native libextutils-pkgconfig-perl-native"
RDEPENDS:${PN} += "perl-module-xsloader libglib-perl gobject-introspection libffi perl-module-dynaloader perl-module-carp perl-module-scalar-util perl-module-exporter"
BBCLASSEXTEND = "native"
PR = "r1"

EXTRA_CPANFLAGS += 'LDDLFLAGS="${LDFLAGS} -shared"'

HDS_TARGET_INFO = "Glib"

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
FILES:${PN}-dev += "${libdir}/perl5/*/Glib/Object/Introspection/Install ${libdir}/perl5/*/*/Glib/Object/Introspection/Install ${libdir}/perl5/*/*/*/Glib/Object/Introspection/Install ${libdir}/perl5/*/*/*/*/Glib/Object/Introspection/Install"
RDEPENDS:${PN}-dev += "libextutils-depends-perl libextutils-pkgconfig-perl"

# Probele GI optionale folosesc gcc si g-ir-scanner fara cross wrapper.
# Uneltele de proba sunt refuzate local: upstream continua fara biblioteci
# de test. Compilatorul real al XS ramane CC din configuratia OE.
do_configure[prefuncs] += "hds_gi_guard"
python hds_gi_guard() {
    import pathlib
    tools = pathlib.Path(d.getVar('B')) / 'hds-no-test-tools'
    tools.mkdir(exist_ok=True)
    for name in ('gcc', 'g-ir-scanner', 'g-ir-compiler'):
        f = tools / name
        f.write_text('#!/bin/sh\necho "Proba GI optionala exclusa din cross: $0" >&2\nexit 1\n')
        f.chmod(0o755)
}
do_configure:prepend() {
    export PATH="${B}/hds-no-test-tools:$PATH"
}
# perli11ndoc este unealta reala upstream, ambalata separat.
PACKAGES =+ "${PN}-tools"
FILES:${PN}-tools = "${bindir}/perli11ndoc"
RDEPENDS:${PN}-tools = "${PN} (= ${EXTENDPKGV}) libxml-libxml-perl glib-2.0-dev gobject-introspection-dev perl-module-config perl-module-file-find perl-module-file-spec perl-module-open perl-module-utf8"
