# astra-sm (Astra Slonik Mod, https://gitlab.com/berdyansk/astra-sm, GPL-3.0): streamer for the DVB tuners of the receiver
# (UDP/HTTP output, T2-MI decapsulation with t2mi_decap). Asked for by people on the forum (12.11.2026) for the external
# plugin feed, ARM and mips32el. The OE-Alliance 6.0 recipe (meta-oe/recipes-extended/astra-sm) is unchanged except for
# what is set here. It pulls libaio1, which no 0.7.x image has: the feed gets it next to astra-sm.
# The service starts at boot with /etc/astra/astra.conf of the recipe, which only sets the log (no stream until the person
# writes a configuration).

# upstream master, checked with git ls-remote on 12.11.2026 (the OE-Alliance recipe uses AUTOREV)
SRCREV = "450d4ec79dcb9f267784a42484fcf65b36230b78"
PKGV = "0.2+git450d4ec"
# PKGV already names the revision (as in recipes-pluginuri/epg-oe-alliance/oea-pluginuri-fixate.inc)
python package_setup_pkgv() {
    pass
}

# the external feed has one directory per processor; gzip instead of zstd (as the other recipes of this layer)
PACKAGE_ARCH = "${TUNE_PKGARCH}"
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'

# Lansator propriu: identifica procesul dupa executabil si argumentele NUL.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI += " file://hds-astra-sm.init"
PR:append = ".hds1"
RDEPENDS:${PN} += "busybox"

do_install:append() {
    install -m 0755 ${UNPACKDIR}/hds-astra-sm.init ${D}${sysconfdir}/init.d/astra-sm
}
