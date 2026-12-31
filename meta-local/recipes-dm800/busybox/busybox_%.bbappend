# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), DM800HD (masina dm800: mips32el-nf, musl). busybox 1.38 cu tc (CONFIG_TC=y): networking/tc.c include cbq_compat.h inaintea lui
# <linux/pkt_sched.h>, iar cbq_compat.h foloseste __u32/__u16/__s32 fara <linux/types.h>. Pe glibc tipurile vin pe ocolite din
# antetele lui libbb.h; pe musl nu, deci do_compile cadea cu „unknown type name '__u32'” (gis8120 si dm800-usb, 08.12 ~16:15).
# Peticul adauga numai #include <linux/types.h> in cbq_compat.h. Numai pe dm800.
FILESEXTRAPATHS:prepend:dm800 := "${THISDIR}/files:"
SRC_URI:append:dm800 = " file://busybox-tc-cbq-linux-types.patch"
