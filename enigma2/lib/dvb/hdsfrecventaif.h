/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsfrecventaif.h (RPA0612A, 06.12.2026): satellite frequency from the intermediate frequency (IF) read from the tuner
 * after lock. Pure functions only, without enigma2, to be self-tested on PC. Used by sec.cpp (FREQ_OFFSET and
 * FREQ_INVERSAT at each satellite tuning without Unicable) and by frontend.cpp (getTransponderData(dict, false)).
 *
 * Why (AS562, support 923184, Novaler 4K PRO with avl62x1, C-band on 3.0E, LNB 5150): after a blind scan, the OE-A Blindscan
 * plugin read 6237 instead of 4063 MHz. The old formula was requested + (IF read - IF requested), i.e., LO + IF: good when
 * the signal is above the oscillator (Ku), but in C-band the signal is BELOW the oscillator (f = LO - IF). The plugin
 * requests the slice in two ways, depending on the LNB: with "C-Band" in true frequencies (3350-4200, below oscillator), with
 * "user-defined" LNB 5150/5150 mirrored (6100-7300 = LO + 950..2150, as requested on Renard's receiver at 09:23, session
 * log 3caf1a45). In both, after lock, the true frequency is LO - IF read.
 *
 * What remains as before: Ku and Ka with the signal above the oscillator (old formula, untouched), Unicable/JESS (sec.cpp does
 * not pass through here) and any tuning where IF read = IF requested with the request below the oscillator (zap, list search):
 * then the result is exactly the requested frequency. An old list written in mirror (6237) tunes the same (the IF is the same);
 * only the reading after lock tells the true frequency.
 *
 * Units: kHz.
 */

#ifndef __lib_dvb_hdsfrecventaif_h
#define __lib_dvb_hdsfrecventaif_h

namespace hdsfrecventaif
{

/* an oscillator up to 7 GHz belongs to a C-band (5150, 5750, 5950) or S-band (3650) LNB: there the signal is always below it */
enum { LO_BANDA_C_MAX_KHZ = 7000000 };

/* inverted spectrum: the signal is below the oscillator (request below LO or C-band LNB, even with the request written in mirror) */
inline bool inversat(long lof_khz, long frecventa_khz)
{
	return lof_khz > 0 && (lof_khz > frecventa_khz || lof_khz <= LO_BANDA_C_MAX_KHZ);
}

/* what sec.cpp puts in FREQ_OFFSET for the IF requested to the tuner:
   - non-inverted: frequency - IF (formula used until now);
   - inverted, request below oscillator: frequency + IF (= LO with IF rounding to 125 kHz kept, so IF read = IF requested gives exactly
     the requested frequency);
   - inverted, request in mirror above oscillator ("user-defined" C-band LNB): LO */
inline long deplasare(long lof_khz, long frecventa_khz, long if_ceruta_khz, bool inv)
{
	if (!inv)
		return frecventa_khz - if_ceruta_khz;
	return lof_khz > frecventa_khz ? frecventa_khz + if_ceruta_khz : lof_khz;
}

/* satellite frequency from the IF read from the driver: non-inverted = IF + offset (as until now), inverted = offset - IF */
inline long frecventa(long if_citita_khz, long deplasare_khz, bool inv)
{
	return inv ? deplasare_khz - if_citita_khz : if_citita_khz + deplasare_khz;
}

}

#endif
