# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), Galaxy Innovations S 8120 (masina spark: SH4, musl). busybox 1.38 cu tc (CONFIG_TC=y): networking/tc.c include cbq_compat.h inaintea lui
# <linux/pkt_sched.h>, iar cbq_compat.h foloseste __u32/__u16/__s32 fara <linux/types.h>. Pe glibc tipurile vin pe ocolite din
# antetele lui libbb.h; pe musl nu, deci do_compile cadea cu „unknown type name '__u32'” (gis8120 si dm800-usb, 08.12 ~16:15).
# Peticul adauga numai #include <linux/types.h> in cbq_compat.h. Numai pe spark.
FILESEXTRAPATHS:prepend:spark := "${THISDIR}/files:"
SRC_URI:append:spark = " file://busybox-tc-cbq-linux-types.patch"
