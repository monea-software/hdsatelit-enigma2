# Incarcatorul 89 ramane intrarea NFI a producatorului, numai prin do_deploy.
# Actualizarea pachetului pe sistemul pornit nu modifica partitia loader.
pkg_postinst:${PN}() {
    :
}
do_install:append() {
    rm -f ${D}/tmp/secondstage-*.bin
    rmdir ${D}/tmp 2>/dev/null || true
}
FILES:${PN} = ""
ALLOW_EMPTY:${PN} = "1"
RDEPENDS:${PN} = ""
