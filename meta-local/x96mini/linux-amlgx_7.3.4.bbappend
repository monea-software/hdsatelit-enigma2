# SPDX-License-Identifier: GPL-2.0-only
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:amlgx = " file://cma-1gb.cfg"
PR:append:amlgx = ".hds1"

# The recipe merges amlgx.cfg into the configuration in its own prepend, which runs after this one.
do_configure:prepend:amlgx() {
    grep -q '^CONFIG_CMA_SIZE_SEL_MIN=y$' ${UNPACKDIR}/amlgx.cfg || cat ${UNPACKDIR}/cma-1gb.cfg >> ${UNPACKDIR}/amlgx.cfg
}
