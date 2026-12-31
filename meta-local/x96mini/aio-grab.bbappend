# SPDX-License-Identifier: GPL-2.0-only
# The picture of the channel in a screenshot (/grab?mode=video answered 502 on the X96 mini). The pinned grab of the other
# receivers does not know the video device of the mainline kernel; aio-grab has read it since December 2026
# (DREAMVIDEO_GRAB: the picture on the screen as dma-buf). Only for this kernel, the other receivers keep their program.
# Our two patches for every receiver stay (a screen larger than HD, one reader at a time). Left out: the four for the
# Dreambox DM900, DM920, One and Two, and from 0.8.3 the commits for the SM1 boxes (all in this revision or for drivers
# this kernel does not have) and the time limit of the video reading (this device answers at once, it never waits).
SRCREV:pn-aio-grab:amlgx = "2bb658886a919eee040aae2507ada3959546b677"
SRC_URI:remove:amlgx = "file://grab-culori-iptv-dm900-dm920.patch file://grab-jurnal-fara-imagine.patch \
    file://grab-hevc-uhd-dm900-dm920.patch file://grab-hevc-intretesut-cu-termen.patch \
    file://grab-amlogic-sm1.patch file://grab-termen-video.patch"
PR:append:amlgx = ".gx1"
