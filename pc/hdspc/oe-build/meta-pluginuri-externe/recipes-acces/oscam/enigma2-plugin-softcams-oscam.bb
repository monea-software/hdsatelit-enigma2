# OSCam from the official upstream repository, with the public emulator patch of the OSCam-Emu project for this upstream
# revision (Eduard, 06.12.2026: the OSCam of the image reads SoftCam.Key too, so a user who keeps OSCam selected gets the
# emulator with the update, with the same package name, program, start script and configuration directory).
# OSCam-emu (enigma2-plugin-softcams-oscam-emu, the emulator tree on its own upstream revision) stays a separate module.
# Built without the SoftCam.Key option: no key of any kind is linked into the program or put into the package.
CAMNAME = "oscam"
OSCAM_TITLU = "OSCam (with emulator)"
OSCAM_GIT = "https://git.streamboard.tv/common/oscam.git"
MAINTAINER = "OSCam project <https://git.streamboard.tv/common/oscam>"

SRC_URI = "gitsm://git.streamboard.tv/common/oscam.git;protocol=https;branch=master"
# upstream 12052 plus emulator 802. files/emulatorul-oscam-emu.patch is made for exactly this revision, so
# oscam_actualizare.py builds the revision written in the head of the patch, not the head of the upstream branch; a newer
# upstream revision needs the patch made again with receptor/imagine-hdsatelit/unelte/oscam_petic_emu.py
SRCREV = "326d1bf4a423e67a60177447dd6240fa1a3dfa85"
# the version OSCam prints: config.sh adds the emulator version when the emulator patch is in the source
OSCAM_VERSIUNE = "2.26.12-12052-802"
PV = "2.26.12.12052.802"
# STU2112A: r2 = the start script and the importer of the image (FAU1612T, FAI16122, FAG16123), the same recipe in the image layer and in
# the external feed. The daily build (oscam_actualizare.py) gives its own PR, one more than the last one it published (r1).
PR = "r5"

OSCAM_PORNITE_EXTRA = "WITH_EMU"

# Two changes to the upstream source, in this order:
#   1. files/emulatorul-oscam-emu.patch: the emulator of the OSCam-Emu project (https://github.com/oscam-mirror/oscam-emu,
#      GPL-3.0-or-later like OSCam), made from that public tree for this upstream revision the way the project makes its
#      own patch (the header of the file says how and from which revisions);
#   2. files/softcam-key-locuri.patch (the same one as OSCam-emu): the emulator looks for SoftCam.Key in the
#      configuration directory, then in /etc/tuxbox/config/, /usr/keys/ and /var/keys/ (the name in any case); the first
#      one with keys is used and the log says which file was read. No key file is part of the package.
SRC_URI += "file://emulatorul-oscam-emu.patch file://softcam-key-locuri.patch"
OSCAM_SURSA = "Built from the upstream source with the public emulator patch of the OSCam-Emu project (https://github.com/oscam-mirror/oscam-emu, emulator 802, made for this revision) and one change (SoftCam.Key looked for in the configuration directory, /etc/tuxbox/config/, /usr/keys/ and /var/keys/; the first one with keys is used)"

require oscam-comun.inc

do_compile:append() {
    [ "$(cd ${S} && ./config.sh --enabled WITH_SOFTCAM)" = "N" ] || bbfatal "WITH_SOFTCAM must stay disabled"
    [ "$(cd ${S} && ./config.sh --enabled WITH_EMU)" = "Y" ] || bbfatal "WITH_EMU is not enabled"
}

# The information file of the image (module screen and web page) says the module has the emulator: the image no longer
# offers another module for SoftCam.Key when this OSCam is selected, and names it "with emulator" in the list.
do_install:append() {
    f=${D}${datadir}/hdsatelit/cam/${CAMNAME}.json
    sed -i 's|^\( *\)"modul": "${CAMNAME}",$|&\n\1"emulator": true,|' "$f"
    grep -q '"emulator": true,' "$f" || bbfatal "no emulator field in ${CAMNAME}.json"
}
