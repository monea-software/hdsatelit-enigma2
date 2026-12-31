/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdscalculator.h (LNX3112A, 31.12.2026): HDS_CALCULATOR is 1 only in HD Satelit Windows, HD Satelit Linux and HD Satelit OS (x86-64, --with-boxtype=hdspc),
 * where the tuner is a card of the computer or the virtual one. HAVE_HDS_PCDEC alone is not enough: the HK1 RBOX R1 (aarch64) decodes in software too, and it
 * is a receiver. Included by the headers whose classes change with it, so every source sees the same layout.
 */
#ifndef __lib_base_hdscalculator_h
#define __lib_base_hdscalculator_h

#if HAVE_HDS_PCDEC && defined(__x86_64__)
#define HDS_CALCULATOR 1
#else
#define HDS_CALCULATOR 0
#endif

#endif
