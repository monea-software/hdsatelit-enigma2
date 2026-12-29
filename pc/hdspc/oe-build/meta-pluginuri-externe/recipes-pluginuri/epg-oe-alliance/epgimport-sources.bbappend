# epgimport-sources (https://github.com/oe-alliance/EPGImport-Sources, GPL-2.0): the lists of XMLTV EPG sources EPGImport
# offers (/etc/epgimport/*.sources.xml: rytec, Poland, Russia, Spain, Turkey), recommended by EPGImport. Common part and
# audit: oea-pluginuri-fixate.inc.
require oea-pluginuri-fixate.inc

# upstream main of 15.04.2026, checked with git ls-remote on 12.11.2026; tag 20260415 + 2 commits
SRCREV = "4eaaa70fca633b7d5c76c53cbb968da4138a7c78"
PKGV = "20260415-git12+4eaaa70"
PR = "r1"

# Stays allarch (Architecture: all; only XML lists, opkg takes "all" on every processor): allarch.bbclass sets
# PACKAGE_ARCH = "all" from an event handler after this file, which also drops PACKAGE_ARCH:forcevariable (tried on
# 12.11.2026), so the PACKAGE_ARCH of oea-pluginuri-fixate.inc does not apply here. It is built as RRECOMMENDS of EPGImport;
# lucru-sesiune/oe-60/pluginuri-epg-px/construieste_px.sh takes it from deploy/ipk/all. The source has no licence file: the
# package gets GPL-2.0-only from common-licenses.

# TODO 26.11 AS230: upgrade retained configuration only at the two retired mirror hosts.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI += "file://hds-epgimport-surse.py"
do_install:append() {
    install -d ${D}${datadir}/hds-epgimport-surse ${D}${libexecdir}
    for source in ${S}/*.sources.xml; do
        install -m 0644 "$source" ${D}${datadir}/hds-epgimport-surse/
    done
    install -m 0644 ${UNPACKDIR}/hds-epgimport-surse.py ${D}${libexecdir}/hds-epgimport-surse.py
}
FILES:${PN} += "${datadir}/hds-epgimport-surse ${libexecdir}/hds-epgimport-surse.py"
RDEPENDS:${PN} += "python3-core python3-xml"
pkg_postinst:${PN}:append() {
    if [ -z "$D" ]; then
        /usr/bin/python3 ${libexecdir}/hds-epgimport-surse.py
    fi
}
