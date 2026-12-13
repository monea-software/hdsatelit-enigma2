SUMMARY = "Interfata Perl originala pentru GTK3"
HOMEPAGE = "https://metacpan.org/release/Gtk3"
SECTION = "libs"
LICENSE = "LGPL-2.1-or-later"
LIC_FILES_CHKSUM = "file://README;md5=875a3c2a8d523167d28b457f549985a4 file://LICENSE;md5=0ac75ceb3b3d940edccf0217d70146c5"

SRC_URI = "https://cpan.metacpan.org/authors/id/X/XA/XAOC/Gtk3-${PV}.tar.gz"
SRC_URI[sha256sum] = "70dc4bf2aa74981c79e15fd298d998e05a92eba4811f1ad5c9f1f4de37737acc"
S = "${UNPACKDIR}/Gtk3-${PV}"

inherit cpan pkgconfig

DEPENDS += "glib-2.0 cairo pango harfbuzz at-spi2-core gdk-pixbuf gobject-introspection libcairo-gobject-perl-native libglib-object-introspection-perl-native gtk+3 libcairo-gobject-perl libglib-object-introspection-perl"
RDEPENDS:${PN} += "glib-2.0 cairo-gobject pango harfbuzz harfbuzz-gobject at-spi2-core gdk-pixbuf gobject-introspection gtk+3 libcairo-gobject-perl libglib-object-introspection-perl perl-module-carp perl-module-exporter perl-module-scalar-util perl-module-overload"
BBCLASSEXTEND = "native"
PR = "r1"

inherit features_check gobject-introspection-data
# Nu activam niciun backend comun. DirectFB singur nu ofera GTK3.
ANY_OF_DISTRO_FEATURES:class-target = "x11 wayland"
REQUIRED_DISTRO_FEATURES:class-target = "gobject-introspection-data"
python __anonymous() {
    if not bb.data.inherits_class('native', d) and d.getVar('GI_DATA_ENABLED') != 'True':
        raise bb.parse.SkipRecipe('Gtk3 Perl necesita typelib target: gobject-introspection-data si qemu-usermode')
}
# Gtk3 este Perl pur, dar pachetul este legat de ABI/GI al destinatiei.
# Nu folosim allarch si nu importam Gtk3 target la configurare.
do_configure:prepend:class-target() {
    case "${HDS_PCSC_GTK_BACKEND}" in
        x11|wayland)
            test -s "${STAGING_LIBDIR}/pkgconfig/gdk-${HDS_PCSC_GTK_BACKEND}-3.0.pc" || bbfatal "Backend GTK3 lipsa din sysroot: ${HDS_PCSC_GTK_BACKEND}"
            ;;
        *) bbfatal "Profil GTK3 neintegrat: HDS_PCSC_GTK_BACKEND trebuie sa fie x11 sau wayland" ;;
    esac
    for namespace in GLib-2.0 GObject-2.0 Gio-2.0 GModule-2.0 cairo-1.0 xlib-2.0 freetype2-2.0 HarfBuzz-0.0 Pango-1.0 PangoCairo-1.0 GdkPixbuf-2.0 GdkPixdata-2.0 Atk-1.0 Gdk-3.0 Gtk-3.0; do
        test -s ${STAGING_LIBDIR}/girepository-1.0/$namespace.typelib || bbfatal "Lipseste typelib target: $namespace"
    done
}
