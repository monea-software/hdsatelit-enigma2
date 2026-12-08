# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RST0812A (08.12.2026), Galaxy Innovations S 8120 (masina spark: SH4). dvbmediasink (meta-oe-alliance, ramura de dezvoltare) are
# cod pentru playerul ST pe SH4: gstdvbaudiosink.c si gstdvbvideosink.c fac `#ifdef __sh__ #include <linux/dvb/stm_ioctls.h>`.
# Antetul vine din spark-driver-antete (${includedir}/spark-driver/linux/dvb/stm_ioctls.h, fara alte #include); reteta
# OE-Alliance nu-l cere, deci pe spark compilarea ar cadea la antetul lipsa. Numai pe spark (bbappend-ul din recipes-local
# ramane neschimbat).
DEPENDS:append:spark = " spark-driver-antete"
CFLAGS:append:spark = " -I${STAGING_INCDIR}/spark-driver"
