# Common part of the bbappends in this directory: OE-Alliance plugins (oe-alliance-plugins/* and oe-alliance/XMLTV-Import)
# built from their upstream source for the external plugin feed, with the OE-Alliance 6.0 recipes from meta-oe-alliance
# (recipes-oe-alliance/enigma2-plugins) unchanged except for what is set here and in each bbappend. Asked for by people
# on the HD Satelit forum and by e-mail (EPG Import, AutoTimer, EPG Refresh, EPG Search, CacheFlush; 11-12.11.2026).
# Audit of exactly the pinned revisions:
# hdsatelit-unelte/receptor/imagine-hdsatelit/lucru-sesiune/oe-60/pluginuri-epg-px/AUDIT-PLUGINURI-EPG.md
#
# Why bbappends and not own recipes (as OAWeather in this layer): these OE-Alliance recipes ask for nothing the image
# lacks except one Python module (see AutoTimer), and do not depend on the "enigma2" package (removed from parsing by
# BBMASK in the distro), so only the version and the feed details change.
#
# Each bbappend sets SRCREV (the OE-Alliance recipes use AUTOREV), PKGV in the form the OE-Alliance recipe would give for
# that revision, and OEA_PKGV_PREFIX / OEA_PKGV_TAG for the check below. A newer upstream revision is a change of SRCREV
# and PKGV, a new audit and a new probe on a receiver.

# PKGV already names the revision; package_setup_pkgv of package.bbclass would append the git revision again to a PKGV
# with "+", duplicating the revision already named above.
python package_setup_pkgv() {
    pass
}

# the external feed has one directory per processor and the build scripts take packages only from
# deploy/ipk/<processor>
PACKAGE_ARCH = "${TUNE_PKGARCH}"

# gzip instead of the zstd default: older opkg versions do not unpack zstd (as the other recipes of this layer)
OPKGBUILDCMD = 'opkg-build -Z gzip -a "-9n"'

# the source is the revision the version names. OEA_PKGV_TAG = "1": <prefix><tag>-git<commits>+<sha7> (gittag.bbclass,
# GITPKGVTAG); "0": <prefix><commits>+<sha7> (GITPKGV)
OEA_PKGV_PREFIX ??= ""
OEA_PKGV_TAG ??= "1"
do_configure:prepend() {
    r=$(git -C ${S} rev-parse HEAD)
    [ "$r" = "${SRCREV}" ] || bbfatal "the source is at $r, the recipe pins ${SRCREV}"
    n=$(git -C ${S} rev-list --count ${SRCREV})
    h=$(echo ${SRCREV} | cut -c1-7)
    if [ "${OEA_PKGV_TAG}" = 1 ]; then
        t=$(git -C ${S} describe --tags ${SRCREV} 2>/dev/null | sed -e 's/^ver//' -e 's/^v//' -e 's/^\([0-9].*\)-[^-]*-g[0-9a-f]*$/\1/')
        v="${OEA_PKGV_PREFIX}$t-git$n+$h"
    else
        v="${OEA_PKGV_PREFIX}$n+$h"
    fi
    [ "$v" = "${PKGV}" ] || bbfatal "the source at ${SRCREV} is version '$v', the recipe expects '${PKGV}'"
}

# the licence text, the upstream address and revision, and every patch applied here (*.patch in SRC_URI): with the
# upstream revision they make the corresponding source
OEA_LICENTA ??= "LICENSE.txt"
do_install:append() {
    install -d ${D}${datadir}/licenses/${PN}
    if [ -f ${S}/../${OEA_LICENTA} ]; then
        install -m 0644 ${S}/../${OEA_LICENTA} ${D}${datadir}/licenses/${PN}/LICENSE
    else
        install -m 0644 ${COMMON_LICENSE_DIR}/GPL-2.0-only ${D}${datadir}/licenses/${PN}/LICENSE
    fi
    echo "${SRC_URI}" | tr ' ' '\n' | grep '^git://' | sed 's/;.*//' > ${D}${datadir}/licenses/${PN}/SOURCE
    echo "revision ${SRCREV}" >> ${D}${datadir}/licenses/${PN}/SOURCE
    for p in ${UNPACKDIR}/*.patch; do
        if [ -f "$p" ]; then install -m 0644 "$p" ${D}${datadir}/licenses/${PN}/; fi
    done
}
FILES:${PN} += "${datadir}/licenses/${PN}"
