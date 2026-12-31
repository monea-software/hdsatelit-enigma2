# SPDX-License-Identifier: GPL-2.0-only
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:amlgx = " file://bootscript-gx.sh"
PR:append:amlgx = ".hds1"

do_deploy:append:amlgx() {
    sh "${UNPACKDIR}/bootscript-gx.sh" "${DEPLOYDIR}/amlx3sd-boot/aml_autoscript.cmd.in"
}
