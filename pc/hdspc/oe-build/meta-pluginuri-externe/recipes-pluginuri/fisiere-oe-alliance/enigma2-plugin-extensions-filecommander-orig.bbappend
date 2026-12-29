# File Commander (https://github.com/oe-alliance-plugins/FileCommander, GPL-3.0): the two-panel file manager. Asked for by
# people through AIO Panel (tamiciav7, LinuxSat 164122 #970162, 13.11.2026): AIO Panel installs it with
# "opkg install enigma2-plugin-extensions-filecommander", which was not in our feeds ("Unknown package").
# Common part (pinned revision, gzip packages, licence and SOURCE in the package): ../epg-oe-alliance/oea-pluginuri-fixate.inc.
require ../epg-oe-alliance/oea-pluginuri-fixate.inc

# upstream main of 12.09.2026, checked with git ls-remote on 13.11.2026; tag v1.0 + 14 commits
SRCREV = "63f07d8c0e420a51d9ce8a46cabc9f2763afd032"
PKGV = "V1.0-git221+63f07d8"
PR = "r3"
OEA_PKGV_PREFIX = "V"

# The OE-Alliance recipe is the stand-alone plugin, named -orig because in their images
# enigma2-plugin-extensions-filecommander is a package split from their enigma2. Our enigma2 has no File Commander, so
# the stand-alone plugin takes the name the panels and the people ask for.
PKG:${PN} = "enigma2-plugin-extensions-filecommander"
RPROVIDES:${PN} += "enigma2-plugin-extensions-filecommander-orig"

# OK on an empty list ended with AttributeError in addons/key_actions.py onFileAction (None.endswith; report 445686,
# Ustym 4K PRO, 15.11.2026): files/filecommander-lista-goala.patch (shipped in the package, with the licence).
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI += "file://filecommander-lista-goala.patch"

# Match the original license at the pinned revision.
LICENSE = "GPL-3.0-only"
LIC_FILES_CHKSUM = "file://../LICENSE.txt;md5=1ebbd3e34237af26da5dc08a4e440464"

# Keep help aligned with the existing navigation setting.
SRC_URI += "file://filecommander-redenumire.patch"

SRC_URI += "file://filecommander-selectie-sigura.patch"
RDEPENDS:${PN} += "python3-ctypes python3-threading python3-twisted-core"
