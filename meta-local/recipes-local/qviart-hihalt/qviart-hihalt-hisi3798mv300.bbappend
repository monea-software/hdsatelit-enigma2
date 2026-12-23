# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# Qviart OG 2S 4K (machine og2s4k, OGS1712A 17.12.2026): the vendor suspend.sh of meta-qviart is the same text as the
# meta-octagon one. Its line "runlevel=runlevel | cut ..." runs in a subshell of the pipeline, so the test uses the runlevel
# exported by rc. As on the SF8008 (octagon-hihalt-hisi3798mv200.bbappend) our script checks the same exported value and
# logs the shutdown path (a diagnostic, not a fix); the vendor hihalt binary stays untouched.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append = " file://hds-og2s4k-suspend"
PR:append = ".hdsdiag1"

do_install:append() {
    install -m 0755 ${UNPACKDIR}/hds-og2s4k-suspend ${D}${sysconfdir}/init.d/suspend
}
