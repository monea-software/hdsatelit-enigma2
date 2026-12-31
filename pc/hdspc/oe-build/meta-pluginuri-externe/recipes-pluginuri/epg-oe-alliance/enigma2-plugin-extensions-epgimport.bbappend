# EPGImport (https://github.com/oe-alliance/XMLTV-Import, GPL-2.0-only): imports XMLTV EPG files (downloaded from the
# sources the user ticks) into the EPG of the receiver. Has a small C part (dreamcrc), so it is built per processor.
# Common part and audit: oea-pluginuri-fixate.inc. Asked for by Gpiupiu (forum 801: "where can I add EPG Import
# plugin?"), recommended by IPTV Dream (TODO 08.11 19:40).
require oea-pluginuri-fixate.inc

# upstream master of 02.11.2026, checked with git ls-remote on 12.11.2026; 316 commits (PKGV as the OE-Alliance recipe:
# 1.1+git<commits>+<sha7>)
SRCREV = "764ec3a4b52d4285d9536e8ae3935cd3ec5db36d"
# meta-oe-alliance conf/distro/include/unstable-versions.inc sets SRCREV:pn-enigma2-plugin-extensions-epgimport ?= AUTOREV,
# which wins over a plain SRCREV
SRCREV:pn-enigma2-plugin-extensions-epgimport = "764ec3a4b52d4285d9536e8ae3935cd3ec5db36d"
PKGV = "1.1+git316+764ec3a"
PR = "r5"
OEA_PKGV_PREFIX = "1.1+git"
OEA_PKGV_TAG = "0"

# python3-pkgutil: nothing in the plugin imports pkgutil, and the images do not have it (opkg would refuse the install)
# python3-backports-lzma (r1, 12.11.2026): the plugin uses the lzma module of the Python 3 standard library ("import lzma"
# in EPGImport.py and EPGConfig.py of 764ec3a, never "backports"); the images have it in python3-compression, which the
# recipe already asks for. The extra package had to be downloaded at install time, and on receivers whose image feed
# also carries it, opkg took it from there: one receiver that could not reach that feed could not install EPGImport
# (HD Satelit forum 768, 12.11.2026).
RDEPENDS:${PN}:remove = "python3-pkgutil python3-backports-lzma"

# r2 (21.11.2026): with automatic start on boot (or the daily timer, the repeat timer, run after standby) turned on and
# no EPG source ticked yet (no /etc/enigma2/epgimport.conf, or an empty selection), every automatic run opened the dialog
# "No source file found !" on the TV, for example after each interface restart (TODO 20.11 02:34, receiver vuuno4kse
# 0.7.7). An automatic run without any selected source now only writes one line to the plugin log; a manual import keeps
# its explanation, and selected sources that cannot be found still show the dialog. No setting added, the defaults of the
# plugin unchanged: files/0001-auto-import-numai-cu-surse.patch (shipped in the package, with the licence).
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI += "file://0001-auto-import-numai-cu-surse.patch"

# r3 (26.11.2026, EPG1): the channel filter kept every reference for which the simulated recording gave -7 (no tuner can
# take it), so a programme of the rytec channels file was copied onto up to ~70 references (other satellites, cable, DTT)
# the receiver does not have, and with many sources the EPG of the image filled up before the wanted channels (TODO
# 26.11 15:30, AS230, SF8008 in Italy). A -7 now counts only for services in lamedb; without a readable lamedb, as before.
# The effect on the number of imported events was not measured on a receiver. files/0002-7-numai-pentru-servicii-cunoscute.patch
SRC_URI += "file://0002-7-numai-pentru-servicii-cunoscute.patch"

# TODO 26.11 AS230: retry empty channel maps and reject HTML mirrors.
SRC_URI += "file://0003-channel-retry-html.patch"
# The installed package name is case-sensitive (AS230 local package inventory).
RCONFLICTS:${PN} += "epgimport-mod-dorik1972 enigma2-plugin-extensions-epgimport-mod-dorik1972 enigma2-plugin-extensions-EPGImport-mod-dorik1972"
