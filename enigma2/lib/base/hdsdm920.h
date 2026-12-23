/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 * DM900/DM920: native Silicon tuner units, selected by the running board.
 * Other boards and USB frontends keep their original values.
 *
 * Broadcom FBC tuners of DM900/DM920 (name "BCM45308X" in /proc/bus/nim_sockets, "BCM45208" from FE_GET_INFO):
 * the dm900 driver gives in FE_READ_SNR the Broadcom SNR estimate in 1/256 dB and always 0 in
 * FE_READ_SIGNAL_STRENGTH (no AGC reading). Without a formula the bar showed the raw SNR / 65536 (3 %) and 0 %.
 * Quality: raw * 100 / 256 hundredths of dB (same unit as the BCM4505/BCM4506 branch of frontend.cpp).
 * Level: when the driver gives no AGC (0..255), estimated from the quality percent with the usual three-segment
 * curve (under 35 % x1.8; under 70 % 63 + 0.8 per point; above 91 + 0.3 per point).
 *
 * Dreambox DM820 (Si2166D tuners, si2183 driver of the 3.4 kernel): FE_READ_SIGNAL_STRENGTH gives one byte, the AGC
 * gain, so it falls when the signal rises. Read on a receiver: 255 idle, 238-239 while tuning with no cable, 124 on a
 * locked transponder, 131-137 on the second tuner fed through the internal switch. Divided by 65535 the level bar stood
 * at 0 %; the level is (255 - raw) on the byte scale. Only the level, and only the measured tuner name ("Si2166D"): the
 * quality of this board stays the one given by the tuner name (lib/dvb/hdscalitate.h).
 *
 * Dreambox One and Two (meson64, /proc/stb/info/model "one" and "two"; LVD1712B, forum promise
 * P1712-MAUMIXIO-LIVELLO-DREAMTWO: level 0 % with 14.2 dB quality on Rai 1): the "Si2166D" tuners are driven by the
 * same si2183 driver code as on the DM820 (si2183_read_signal_strength disassembled in the meson64 modules of
 * OE-Alliance 4.9-20230404 and of Dreambox OS 20220224: DD_EXT_AGC_SAT, one byte, AGC 1 level), and the board wires
 * that AGC the same way (Si2183_L2_SAT_AGC with AGC 1 inverted, as in every DM820 configuration). Dreambox OS and
 * OpenPLi show the raw byte (0 %); OpenATV drops it and estimates the level from the quality. Here the level is the
 * DM820 one, (255 - raw), for the satellite tuner name only; the cable/terrestrial names (DD_EXT_AGC_TER) and the
 * quality stay as they were. Study: runda-0013/STUDIU-LVD1712B.md.
 */
#ifndef __lib_base_hdsdm920_h
#define __lib_base_hdsdm920_h

#include <stdio.h>
#include <string.h>
#include <time.h>

namespace hdsdm920
{
	inline bool esteModel()
	{
		static const bool nativ = []() {
			char model[32] = {0};
			FILE *f = fopen("/proc/stb/info/model", "r");
			if (!f)
				return false;
			bool valid = fscanf(f, "%31s", model) == 1;
			fclose(f);
			return valid && (!strcmp(model, "dm900") || !strcmp(model, "dm920"));
		}();
		return nativ;
	}

	/* DM820: the level byte is the AGC gain (see the header) */
	inline bool esteDm820()
	{
		static const bool da = []() {
			char model[32] = {0};
			FILE *f = fopen("/proc/stb/info/model", "r");
			if (!f)
				return false;
			bool valid = fscanf(f, "%31s", model) == 1;
			fclose(f);
			return valid && !strcmp(model, "dm820");
		}();
		return da;
	}

	/* Dreambox One/Two: the driver writes "one" / "two" in /proc/stb/info/model (receiver reports); the long names too */
	inline bool esteDreamMeson()
	{
		static const bool da = []() {
			char model[32] = {0};
			FILE *f = fopen("/proc/stb/info/model", "r");
			if (!f)
				return false;
			bool valid = fscanf(f, "%31s", model) == 1;
			fclose(f);
			return valid && (!strcmp(model, "one") || !strcmp(model, "two") ||
				!strcmp(model, "dreamone") || !strcmp(model, "dreamtwo"));
		}();
		return da;
	}

	/* AGC gain byte (255 = no signal) -> level on the 0..65535 scale */
	inline int nivelDinCastig(int raw)
	{
		return raw < 0 || raw > 255 ? 0 : (255 - raw) * 257;
	}

	inline bool tunerSilicon(const char *name)
	{
		return name && (!strcmp(name, "Si2166B") || !strcmp(name, "Si2166D") ||
			!strcmp(name, "Si2169C") ||
			!strcmp(name, "Si2169C DVB-C/MCNS") || !strcmp(name, "Si2169C DVB-T/DVB-T2") ||
			!strcmp(name, "Si2169D") ||
			!strcmp(name, "Si2169D DVB-C/MCNS") || !strcmp(name, "Si2169D DVB-T/DVB-T2"));
	}

	inline bool tunerBroadcom(const char *name)
	{
		return name && (strstr(name, "BCM45208") || strstr(name, "BCM45308"));
	}

	inline bool calitate(const char *name, int raw, int &db)
	{
		if (!esteModel())
			return false;
		if (tunerSilicon(name))
		{
			// si2166b/si2183: CNR quarter-dB byte multiplied by 25.
			db = raw;
			return true;
		}
		if (tunerBroadcom(name))
		{
			// BSAT SNR estimate, 1/256 dB -> hundredths of dB
			db = raw < 0 ? 0 : (raw * 100) >> 8;
			return true;
		}
		return false;
	}

	/* true when the level must be estimated from the quality: Broadcom tuner without an AGC reading */
	inline bool nivelEstimat(const char *name, int raw)
	{
		return esteModel() && tunerBroadcom(name) && raw >= 0 && raw <= 255;
	}

	/* quality on the 0..65536 scale -> estimated level on the 0..65535 scale */
	inline int nivelDinCalitate(int calitate16)
	{
		if (calitate16 <= 0)
			return 0;
		double p = calitate16 * 100.0 / 65535.0;
		double a = p < 35.0 ? p * 1.8 : (p < 70.0 ? 63.0 + (p - 35.0) * 0.8 : 91.0 + (p - 70.0) * 0.3);
		if (a > 100.0)
			a = 100.0;
		return (int)(a * 65535.0 / 100.0 + 0.5);
	}

	/* one raw-values log line per tuner and minute */
	inline bool jurnalAcum(int slot, time_t acum)
	{
		static time_t ultim[32];
		if (slot < 0 || slot >= 32)
			return false;
		if (ultim[slot] && acum >= ultim[slot] && acum - ultim[slot] < 60)
			return false;
		ultim[slot] = acum ? acum : 1;
		return true;
	}

	inline int nivel(const char *name, int raw)
	{
		if (esteDm820() && name && !strcmp(name, "Si2166D") && raw >= 0 && raw <= 255)
			return nivelDinCastig(raw);
		// Dreambox One/Two: same si2183 AGC byte as the DM820 (see the header)
		if (esteDreamMeson() && name && !strncmp(name, "Si2166D", 7) && raw >= 0 && raw <= 255)
			return nivelDinCastig(raw);
		// These drivers return one AGC byte through the uint16 DVB ioctl.
		return esteModel() && tunerSilicon(name) && raw >= 0 && raw <= 255 ? raw * 257 : raw;
	}
}
#endif
