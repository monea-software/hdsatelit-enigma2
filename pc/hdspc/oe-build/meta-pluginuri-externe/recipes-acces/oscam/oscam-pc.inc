# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# HD Satelit OS/rootfs used also by the Linux desktop application.
# No receiver build or its options are changed by these machine overrides.
DEPENDS:append:hdspc = " pcsc-lite libusb1"
OSCAM_PORNITE:remove:hdspc = "WITH_ARM_NEON"
OSCAM_PORNITE_EXTRA:append:hdspc = " CARDREADER_PCSC"
EXTRA_OECMAKE:append:hdspc = " -DHAVE_PCSC=1 -DHAVE_LIBUSB=1"
