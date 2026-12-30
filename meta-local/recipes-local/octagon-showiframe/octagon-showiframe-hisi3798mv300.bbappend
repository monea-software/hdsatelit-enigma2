# SPDX-License-Identifier: GPL-2.0-only
# The Octagon backdrop daemon can rewrite the deviceinfo label. Keep the
# machine dependency but leave all video initialization to our player.
PR:append:spiderx4k = ".spx1"
ALLOW_EMPTY:${PN}:spiderx4k = "1"
SRC_URI:spiderx4k = ""
python () {
    if d.getVar("MACHINEBUILD") == "spiderx4k":
        d.setVarFlag("do_install", "noexec", "1")
}
