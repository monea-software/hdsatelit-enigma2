# Utilitarele originale 1.7.5, inclusiv parserul apelat de pcsc_scan.
SRCREV = "fbd5649502ebcc2d4d0ad1a88c5ae2cde7ecc39f"
PV = "1.7.5"
PKGV = "${PV}"
PR = "r0.hds5"
LICENSE = "GPL-2.0-or-later"

EXTRA_OECONF:remove = "--disable-ATRparser"
EXTRA_OECONF += "--enable-ATRparser=${bindir}/ATR_analysis"

# Pachetul principal contine scanarea, analiza ATR si scriptor. Interfata
# grafica originala foloseste Gtk3/Glib, nu Tk, si are dependinte separate.
PACKAGES =+ "${PN}-gscriptor"
FILES:${PN} = "${bindir}/pcsc_scan ${bindir}/ATR_analysis ${bindir}/scriptor ${datadir}/pcsc/smartcard_list.txt"
FILES:${PN}-gscriptor = "${bindir}/gscriptor ${datadir}/pcsc/gscriptor.png ${datadir}/applications/gscriptor.desktop"

RDEPENDS:${PN} += "libpcsc-perl libintl-perl perl-module-getopt-std perl-module-file-stat perl-module-posix perl-module-io-handle wget ca-certificates"
RDEPENDS:${PN}-gscriptor = "${PN} (= ${EXTENDPKGV}) libgtk3-perl libglib-perl gdk-pixbuf-loader-png perl-module-file-basename perl-module-carp"

# Profilul text nu trage inchiderea GTK in cache-ul de dependinte OE.
# Profilul grafic se integreaza din hds-pcsc-gtk.inc la nivel de configuratie.
inherit gobject-introspection-data
PACKAGECONFIG ??= ""
PACKAGECONFIG[gscriptor] = ",,,"

python __anonymous() {
    gui = d.getVar('PN') + '-gscriptor'
    if 'gscriptor' not in (d.getVar('PACKAGECONFIG') or '').split():
        d.setVar('PACKAGES', ' '.join(p for p in d.getVar('PACKAGES').split() if p != gui))
        d.delVar('RDEPENDS:' + gui)
    else:
        backend = d.getVar('HDS_PCSC_GTK_BACKEND') or ''
        features = (d.getVar('DISTRO_FEATURES') or '').split()
        if backend not in ('x11', 'wayland') or backend not in features or d.getVar('GI_DATA_ENABLED') != 'True':
            bb.fatal('gscriptor necesita profil GTK3 X11/Wayland si date GI target; vezi hds-pcsc-gtk.inc')
}

# Selectie prin variabilele Automake originale, fara stergerea programelor
# sau modificarea surselor. gscriptor ramane disponibil in profilul GTK3.
EXTRA_OEMAKE += "${@'' if 'gscriptor' in (d.getVar('PACKAGECONFIG') or '').split() else "PERL_BINS='ATR_analysis.in scriptor' PERL_MANPAGES='ATR_analysis.1p.in scriptor.1' pcsc_DATA='smartcard_list.txt' desktop_DATA=''"}"

# Un split grafic cerut trebuie sa contina chiar programul si resursele lui.
do_install:append() {
    if ${@'true' if 'gscriptor' in (d.getVar('PACKAGECONFIG') or '').split() else 'false'}; then
        for item in ${bindir}/gscriptor ${datadir}/pcsc/gscriptor.png ${datadir}/applications/gscriptor.desktop; do
            test -s "${D}$item" || bbfatal "Pachet gscriptor incomplet: $item"
        done
    fi
}
