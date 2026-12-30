# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RBX2212A: rt8188fu is an out-of-tree driver for the 4.x kernels of the receivers and does not compile on the 6.18 kernel of the
# HK1 RBOX R1 (as on HD Satelit OS, PCP1312A 15.12); the USB Wi-Fi adapters come from the kernel (linux-hk1rboxr1/files/wifi-usb.cfg,
# the module list in conf/machine/hk1rboxr1.conf).
# RBX2212A (23.12.2026): dvbvideosink and dvbaudiosink write to the DVB decoder devices of a receiver, which this box does not have; playbin
# chose them by rank and no film or network channel had picture or sound (seen on the box). lib/service/servicemp3.cpp leaves them out too.
RDEPENDS:${PN}:remove:hk1rboxr1 = "rt8188fu firmware-rt8188fu gstreamer1.0-plugin-dvbmediasink"
