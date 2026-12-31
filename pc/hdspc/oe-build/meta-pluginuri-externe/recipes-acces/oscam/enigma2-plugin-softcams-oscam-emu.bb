# OSCam with the public emulator patch (oscam-emu tree), as a separate module that can be installed next to OSCam.
# Built without the SoftCam.Key option: no key of any kind is linked into the program or put into the package.
CAMNAME = "oscam-emu"
OSCAM_TITLU = "OSCam-emu"
OSCAM_GIT = "https://github.com/oscam-mirror/oscam-emu.git"
MAINTAINER = "OSCam-emu project <https://github.com/oscam-mirror/oscam-emu>"

SRC_URI = "gitsm://github.com/oscam-mirror/oscam-emu.git;protocol=https;branch=master"
# oscam-emu 802 on upstream 12049, the revision published in the external feed on 20.12.2026 (construieste-pluginuri-externe.sh gives
# the newest one)
SRCREV = "bcce1a42dc589f5abec2f1433cc1a771ce6131e6"
OSCAM_VERSIUNE = "2.26.12-12049-802"
PV = "2.26.12.12049.802"
# STU2112A: r2 = as for OSCam (enigma2-plugin-softcams-oscam.bb)
PR = "r5"

OSCAM_PORNITE_EXTRA = "WITH_EMU"

# One change to the upstream source: the emulator looks for SoftCam.Key in the configuration directory, then in
# /etc/tuxbox/config/, /usr/keys/ and /var/keys/ (the name in any case); the first one with keys is used and the log says
# which file was read. No key file is part of the package.
SRC_URI += "file://softcam-key-locuri.patch"
OSCAM_SURSA = "Built from the upstream source with one change (SoftCam.Key looked for in the configuration directory, /etc/tuxbox/config/, /usr/keys/ and /var/keys/; the first one with keys is used)"

require oscam-comun.inc

do_compile:append() {
    [ "$(cd ${S} && ./config.sh --enabled WITH_SOFTCAM)" = "N" ] || bbfatal "WITH_SOFTCAM must stay disabled"
    [ "$(cd ${S} && ./config.sh --enabled WITH_EMU)" = "Y" ] || bbfatal "WITH_EMU is not enabled"
}
