# SPDX-License-Identifier: GPL-2.0-only
# The restart into Android says so to amlgx-reboot-reason; any other restart of HD Satelit stays on the card.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:amlgx = " file://reboot-gx.sh"
PR:append:amlgx = ".hds1"

do_install:append:amlgx() {
    sh "${UNPACKDIR}/reboot-gx.sh" "${D}${sysconfdir}/init.d/amlx3sd-reboot"
}
