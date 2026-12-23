/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdstipales.h: type chosen in Python for a tuner with multiple systems without /proc/stb/frontend/N/mode (Dreambox
 * DM900/DM920/DM7080 with Si2169C/D: satellite, cable and terrestrial on the same frontend, chosen by kernel based on
 * channel). Kernel says each tuner can receive any system (DTV_ENUM_DELSYS), so for a terrestrial channel isCompatibleWith
 * gave the same score to all, and allocateFrontend took the first: tuner A, set to satellite, instead of B, set to
 * terrestrial (DMV6, DM900, support 507366). Pure functions only, no enigma2, for self-testing on PC.
 *
 * chosen: bits of types chosen by user (1 << feSatellite, 1 << feCable, 1 << feTerrestrial), as m_delsys_types; negative
 * = Python said nothing (all other receivers): score remains exactly the old one.
 */

#ifndef __lib_dvb_hdstipales_h
#define __lib_dvb_hdstipales_h

namespace hdstip
{
	enum { SATELIT = 0, CABLU = 1, TERESTRU = 2, NESPUS = -1 };

	/* Score of a tuner for a cable or terrestrial channel (type), starting from the current score (old):
	   - unspoken: old, unchanged;
	   - channel type is the chosen one: old + 1, tuner chosen for it moves ahead of others;
	   - tuner is chosen only for satellite: 0, does not receive the channel (its input is at the satellite dish; and the
	     preferred tuner from Settings, which wins any positive score, bypasses it);
	   - other chosen cable/terrestrial type (DVB-C when channel is DVB-T, or vice versa): old, as before (on Si2169C cable
	     and terrestrial enter the same jack). */
	inline int scor(int tip, int ales, int vechi)
	{
		if (ales < 0 || (tip != CABLU && tip != TERESTRU) || vechi <= 0)
			return vechi;
		if (ales & (1 << tip))
			return vechi + 1;
		if (!(ales & ((1 << CABLU) | (1 << TERESTRU))))
			return 0;
		return vechi;
	}
}

#endif
