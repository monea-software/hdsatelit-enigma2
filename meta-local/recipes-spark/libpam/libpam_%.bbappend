# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# ACD2212A (23.12.2026): GCC 16.2 for sh4 loses the T bit when it fills a delay slot (see recipes-spark/musl, patch 0003).
# Here: get_option: the value of an option of a PAM module kept its "=".
CFLAGS:append:spark = " -fno-delayed-branch"
PR:append:spark = ".hds1"
