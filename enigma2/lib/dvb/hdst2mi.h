/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdst2mi.h: tuner selection for a DVB-S2 transponder with T2-MI (t2mi_plp_id / t2mi_pid fields written by bouquets made
 * on other images) on receivers with mixed tuners: some decapsulate T2-MI in the driver (HiSilicon:
 * /proc/stb/frontend/N/t2mi), others do not (a USB or other tuner next to them). frontend.cpp sends the PID and PLP to the
 * driver upon tuning (DTV_ISDBT_SB_SEGMENT_IDX), but only the driver with T2-MI uses them: on the other tuner, the channel
 * would output only the T2-MI PID played as audio. Therefore, when the receiver has at least one tuner with T2-MI,
 * isCompatibleWith does not assign the T2-MI transponder to the one without (like OE-Alliance, isT2MI); if the T2-MI tuner
 * is busy or fails to lock the satellite, Python (Hds/DabT2/pornire.py, _t2mi_direct_acum) routes the channel through our
 * relay, which tunes the transponder without T2-MI fields and works on any tuner. On receivers without any T2-MI tuner
 * (Vu+, Broadcom) and on those with all tuners supporting T2-MI (SF8008), nothing changes.
 *
 * Index N in /proc/stb/frontend/N is m_dvbid (the DVB frontend, Frontend_Device from /proc/bus/nim_sockets), same in
 * Python (Hds/DabT2/straine.py, tunere_t2mi). procfs does not change while enigma2 runs: read once, remembered.
 */

#ifndef __lib_dvb_hdst2mi_h
#define __lib_dvb_hdst2mi_h

#include <stdio.h>
#include <unistd.h>

namespace hdst2mi
{
	enum { MAX_FE = 16 };

	/* The raw stream and each PLP/PID pair are different multiplexes on the same carrier. Without an
	 * active PLP, the remaining default PID does not change the transponder identity. */
	inline bool aceeasiSelectie(int plp_a, int pid_a, int plp_b, int pid_b)
	{
		const bool activ_a = plp_a >= 0 && plp_a <= 255;
		const bool activ_b = plp_b >= 0 && plp_b <= 255;
		return activ_a == activ_b && (!activ_a || (plp_a == plp_b && pid_a == pid_b));
	}

	/* Transponder T2-MI fields reach the driver (same gateway as in setFrontend: PLP 0..255, PID 1..0x1FFE, only
	 * for DVB-S2). Pure function. */
	inline bool areT2mi(bool dvbs2, int t2mi_plp_id, int t2mi_pid)
	{
		return dvbs2 && t2mi_plp_id >= 0 && t2mi_plp_id <= 255 && t2mi_pid > 0 && t2mi_pid <= 0x1FFE;
	}

	/* Can the tuner receive the transponder? Without T2-MI on transponder: yes. With T2-MI: the tuner with T2-MI in the driver gives
	 * yes; the one without, only if the receiver has no T2-MI tuner at all (there Python routes the channel through the relay before
	 * tuning, and an existing allocation is not disrupted from how it was). Pure function. */
	inline bool tunerPrimeste(bool transponder_t2mi, bool tuner_t2mi, bool receptor_t2mi)
	{
		return !transponder_t2mi || tuner_t2mi || !receptor_t2mi;
	}

	/* /proc/stb/frontend/<fe>/t2mi exists (driver decapsulates T2-MI). Remembered on the frontend. */
	inline bool tunerCuT2mi(int fe)
	{
		static signed char tinut[MAX_FE];		// 0 unread, 1 no, 2 yes
		if (fe < 0 || fe >= MAX_FE)
			return false;
		if (!tinut[fe])
		{
			char cale[48];
			snprintf(cale, sizeof(cale), "/proc/stb/frontend/%d/t2mi", fe);
			tinut[fe] = ::access(cale, F_OK) == 0 ? 2 : 1;
		}
		return tinut[fe] == 2;
	}

	/* At least one receiver frontend decapsulates T2-MI. */
	inline bool receptorCuT2mi()
	{
		static signed char tinut;			// 0 unread, 1 no, 2 yes
		if (!tinut)
		{
			tinut = 1;
			for (int fe = 0; fe < MAX_FE; ++fe)
				if (tunerCuT2mi(fe))
				{
					tinut = 2;
					break;
				}
		}
		return tinut == 2;
	}
}

#endif
