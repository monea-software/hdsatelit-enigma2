# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# hdsatelit-limbi-mari (PUB2112A, 22.12.2026): an empty package that recommends the native languages (HDS_LIMBI_NATIVE).
# Up to 0.8.0 their catalogs were files of enigma2-hdsatelit. Now each has a package of its own, which nothing asked for: the update
# from the menu, 0.8.0 -> 0.8.2, removed all 15 and the menus started in Arabic, the first one left (ZGEMMA H8.2H SE, .102).
# enigma2-hdsatelit recommends this package, so they all come in the same transaction, without another download.
# THE NAME must not end in "-native" (MOD2212A, the canary of 22.12 11:43): OE takes such a recipe for a tool of the build machine; do_recipe_qa
# stops it, and sstate.bbclass and sstatesig.py leave it out of the dependencies.
# THE VERSION STAYS 1.0-r0. opkg follows the recommendations of a package only when it installs it: with a new version at every update
# a language the user removed would come back each time (LRS0912A). A language that becomes native later gets a package of its own.
# Not on the models with a small internal memory (hdsflashmic): there the languages were separate packages from the start.
SUMMARY = "Native languages of the HD Satelit menus"
DESCRIPTION = "Empty package: brings the languages that were part of enigma2-hdsatelit up to 0.8.0. A removed language does not return."
LICENSE = "GPL-2.0-only"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/GPL-2.0-only;md5=801f80980d171dd6425610833a22dbe6"

PV = "1.0"
PR = "r0"

inherit allarch

PACKAGES = "${PN}"
ALLOW_EMPTY:${PN} = "1"
RRECOMMENDS:${PN} = "${@' '.join('enigma2-hdsatelit-po-' + l for l in (d.getVar('HDS_LIMBI_NATIVE') or '').split())}"

do_configure[noexec] = "1"
do_compile[noexec] = "1"
