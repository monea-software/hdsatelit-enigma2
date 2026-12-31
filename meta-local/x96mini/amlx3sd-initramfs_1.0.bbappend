# SPDX-License-Identifier: GPL-2.0-only
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:amlgx = " file://install-x96.sh file://x96-boot.py file://x96-journal file://x96-rescue \
    file://amlgx-ethaddr file://amlx3sd-owner.py"
PR:append:amlgx = ".hds2"
DEPENDS:append:amlgx = " amlgx-reboot-reason"
RDEPENDS:${PN}:append:amlgx = " kernel-module-amlgx-reboot-reason"

do_install:append:amlgx() {
    sh "${UNPACKDIR}/install-x96.sh" "${D}${libdir}/amlx3sd" "${D}/init"
}
