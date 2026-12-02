# DNS for wg-quick and external VPN screens, on every receiver model.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRCREV = "6489889ce5631364ad2f17d391e1a3ad969619f2"
PV = "3.17.4"
PKGV = "${PV}"
SRC_URI += "file://wireguard-dns-header.patch file://hds-resolvconf-initialise"
PR = "r5.hds1"
CONFFILES:${PN} += "${sysconfdir}/resolvconf.conf"

do_install:append() {
    # The image and VPN screen use this resolver, also on receivers without a symlink.
    printf 'resolv_conf=%s\n' '${sysconfdir}/resolv.conf' > ${D}${sysconfdir}/resolvconf.conf
    install -d ${D}${libexecdir}
    install -m 0755 ${UNPACKDIR}/hds-resolvconf-initialise ${D}${libexecdir}/hds-resolvconf-initialise
}

pkg_postinst:${PN}:append() {
    if [ -z "$D" ]; then
        ${libexecdir}/hds-resolvconf-initialise
    fi
}
