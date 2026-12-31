# python3-cheetah (Cheetah3, the template engine OpenWebif needs) for the external plugin feed: the recipe of the
# OE-Alliance layer unchanged (its version and revision); here only the description of the feed, the license text in
# the package and gzip. Only the target package: the native build stays as it is.
# The OE-Alliance version (PV, kept for the package so it orders like theirs) is older than the code at that revision:
# CHEETAH_VERSIUNE is the version the source itself states (Cheetah/Version.py), checked in do_configure.
CHEETAH_GIT = "https://github.com/CheetahTemplate3/cheetah3"
CHEETAH_VERSIUNE = "3.3.4a4"

SUMMARY:class-target = "Cheetah3 ${CHEETAH_VERSIUNE}"
DESCRIPTION:class-target = "Template engine for Python, needed by OpenWebif.\n\
License: MIT, text in /usr/share/licenses/${PN}/LICENSE.\n\
Built from the upstream source: ${CHEETAH_GIT} revision ${SRCREV}.\n\
Source archive: Cheetah3-${CHEETAH_VERSIUNE}.tar.gz, next to this package in the feed."
HOMEPAGE:class-target = "${CHEETAH_GIT}"
MAINTAINER:class-target = "Cheetah3 project <${CHEETAH_GIT}>"

do_configure:prepend:class-target() {
    v=$(sed -n "s/^Version = '\(.*\)'$/\1/p" ${S}/Cheetah/Version.py)
    [ "$v" = "${CHEETAH_VERSIUNE}" ] || bbfatal "the source at ${SRCREV} is Cheetah3 '$v', the append expects '${CHEETAH_VERSIUNE}'"
}

do_install:append:class-target() {
    install -d ${D}${datadir}/licenses/${PN}
    install -m 0644 ${S}/LICENSE ${D}${datadir}/licenses/${PN}/LICENSE
}
FILES:${PN}:append:class-target = " ${datadir}/licenses/${PN}"

# gzip instead of the zstd default: older opkg versions do not unpack zstd
OPKGBUILDCMD:class-target = 'opkg-build -Z gzip -a "-9n"'
