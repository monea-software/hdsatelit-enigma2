/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdscalitate.h: signal quality (signal-to-noise ratio) for tuners on HiSilicon boards with libreader (Octagon
 * SF8008, SF8008 MINI, original Amiko Viper 4K). Pure standalone function, independent of enigma2, allowing unit testing
 * on PC.
 *
 * The driver for these boards (hi-dvb.ko) reports the ratio in FE_READ_SNR in tenths or hundredths of a dB, not on the
 * 0..65535 scale: without the tuner formula, the percentage mapped to snr / 65536, yielding 0-2% despite a good picture. The
 * formula is the standard one used for these tuner names (the name from /proc/bus/nim_sockets,
 *   written by the driver): "Si2166D..." DVB-S/S2, hundredths of a dB;
 *   100% = 16.2 dB; "ATBM7821 DVB-T2/C" DVB-T/T2 and DVB-C, tenths of a dB;
 *   100% = 42 dB; "AVL62X1" DVB-S/S2 (SF8008 Supreme), hundredths of a dB; 100% = caller's satellite maximum (16 dB). Other
 * names remain unchanged (the function touches nothing): Amiko Viper 4K V20, V30, and V40 tuners are named "DVB-S2 NIM",
 * "DVB-C NIM", "DVB-C,T/T2 NIM", "HISI 3136 DVB-S", or "Philips dvbc DVB-C".
 */

#ifndef __lib_dvb_hdscalitate_h
#define __lib_dvb_hdscalitate_h

#include <string.h>

namespace hdscal
{
	/* ret: hundredths of a dB; sat_max, ter_max, cab_max: 100% value, also in hundredths of a dB.
	 * Returns true when the name matches a tuner known here (and has populated the values), false otherwise (nothing modified). */
	inline bool calitateTuner(const char *descriere, int snr, int &ret, int &sat_max, int &ter_max, int &cab_max)
	{
		if (!descriere)
			return false;
		if (!strcmp(descriere, "rs6060"))
		{
			/* The raw 16-bit value spans 2016 hundredths of dB. */
			ret = snr * 2 / 65;
			return true;
		}
		if (!strncmp(descriere, "Si2166D", 7))
		{
			ret = snr;
			sat_max = 1620;
			return true;
		}
		if (!strcmp(descriere, "ATBM7821 DVB-T2/C"))
		{
			ret = snr * 10;
			ter_max = 4200;
			cab_max = 4200;
			return true;
		}
		if (!strcmp(descriere, "AVL62X1"))
		{
			ret = snr;
			return true;
		}
		/* HDSatelit (0.7.5, 15.11.2026, TNB): Broadcom FBC tuners (GigaBlue UHD Quad 4K Pro and Vu+ 4K:
		 * "DVB-S2X NIM(45308X FBC)", "DVB-S2 NIM(45308 FBC)", "DVB-S2 NIM(45208 FBC)") report FE_READ_SNR on the 0..65535 scale.
		 * Without a formula, quality in dB remained 0x12345678 ("unknown"): the motor loop compared two identical values
		 * (the 5-step stability test was blind) and screens showed no dB. The piecewise formula is taken from
		 * OE-Alliance enigma2 (lib/dvb/frontend.cpp, same three names, GPL-2.0), in hundredths of a dB; 65535 = ~16.4 dB. */
		if (strstr(descriere, "NIM(45308X FBC)") || strstr(descriere, "NIM(45308 FBC)") || strstr(descriere, "NIM(45208 FBC)"))
		{
			ret = (int)(snr < 57500 ? (snr < 52500 ? (snr < 32200 ? 0.02640 * snr + 0.0 : 0.02604 * snr + 11.55125)
				: 0.01310 * snr + 661.55172) : 0.02826 * snr - 210.);
			return true;
		}
		/* HDSatelit (DBB7, 22.11.2026; forum 795 #3396, Vu+ Solo4K 0.7.7): the Vu+ Solo4K FBC tuner is named "Vuplus DVB-S
		 * NIM(7376 FBC)" (vusolo4k tester configuration log) and reports FE_READ_SNR on the 0..65535 scale. Without a formula, quality
		 * in dB remained 0x12345678: the bar displayed no dB, and the percentage reflected raw SNR. The linear formula is the
		 * vendor's, taken from their public enigma2 (GPL-2.0, lib/dvb/frontend.cpp, calculateSignalQuality, same name): dB
		 * = snr / 655.36 * 0.185 - 0.35, here in hundredths of a dB (65535 = ~18.1 dB). The percentage is now calculated
		 * from dB relative to sat_max (16 dB = 100%), as with the other formula-driven tuners. */
		if (!strcmp(descriere, "Vuplus DVB-S NIM(7376 FBC)"))
		{
			ret = (int)(snr * 18.5 / 655.36 - 35.0);
			if (ret < 0)
				ret = 0; /* under ~0,35 dB the line goes below 0: 0 dB, not a negative percent */
			return true;
		}
		return false;
	}
}

#endif
