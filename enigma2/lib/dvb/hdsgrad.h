/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsgrad.h: provider added by scan to a satellite service found only in PAT (without SDT) and repairing the broken
 * degree sign in this provider, when reading lamedb. Pure functions only, without enigma2, to be self-tested on PC.
 * The file is written only with ASCII characters: bytes outside ASCII appear as \x sequences.
 *
 * Provider: of the form "DVB-S2 8PSK 12271H 39.0<degree>E", in UTF-8 (degree = bytes C2 B0), like all names in lamedb. It
 * is put in m_provider_name as is, without convertDVBUTF8 (which would take each byte as ISO-8859-1).
 *
 * The corruption it repairs: the degree was in the source byte 0xB0 from ISO-8859-1, then passed through convertDVBUTF8
 * (table 1, ISO-8859-1), which made it C2 B0. When the source file was saved as UTF-8, the byte 0xB0 (invalid in UTF-8)
 * became U+FFFD (EF BF BD), and convertDVBUTF8 took each of the three bytes as ISO-8859-1: C3 AF C2 BF C2
 * BD (GRAD_STRICAT). That is how it ended up in lamedb.
 *
 * The repair is narrow: only a full name of the form "DVB-S[2] <QPSK|8PSK> <digits><H|V> <digits>.<digit>"
 * + GRAD_STRICAT + "E" or "W" (exactly what the scan wrote), and only the 6 bytes are replaced in it with C2 B0. Any
 * other name remains untouched, even if it has the same sequence.
 */

#ifndef __lib_dvb_hdsgrad_h
#define __lib_dvb_hdsgrad_h

#include <stddef.h>
#include <stdio.h>
#include <string>

namespace hdsgrad
{
	/* degree sign in UTF-8 */
	static const char GRAD[] = "\xc2\xb0";
	/* U+FFFD in UTF-8 (EF BF BD), each byte passed once more through ISO-8859-1 */
	static const char GRAD_STRICAT[] = "\xc3\xaf\xc2\xbf\xc2\xbd";
	enum { GRAD_STRICAT_LUNG = 6 };

	/* Provider of a satellite service without SDT: system 0 "DVB-S", otherwise "DVB-S2"; modulation 1 "QPSK", otherwise
	   "8PSK"; frequency in kHz (written in MHz, attached to polarization); polarisation 0 "H", otherwise "V"; orbital_position
	   in tenths of a degree (0..3599, west as 3600 - x): up to 180.0 "E", over "W" with the western position (3300 ->
	   "30.0" + degree + "W", not "330.0...E"). 0 remains "0.0...W", as before. */
	inline std::string furnizorScanare(int system, int modulation, unsigned int frequency, int polarisation,
		int orbital_position)
	{
		char s[96];
		int pozitie = orbital_position;
		char directia = 'E';
		if (pozitie <= 0)
		{
			pozitie = 0;
			directia = 'W';
		}
		else if (pozitie > 1800)
		{
			pozitie = (3600 - pozitie % 3600) % 3600;
			directia = 'W';
		}
		snprintf(s, sizeof(s), "%s %s %u%c %d.%d%s%c",
			system ? "DVB-S2" : "DVB-S",
			modulation == 1 ? "QPSK" : "8PSK",
			frequency / 1000,
			polarisation ? 'V' : 'H',
			pozitie / 10,
			pozitie % 10,
			GRAD,
			directia);
		return std::string(s);
	}

	inline bool _cifra(char c)
	{
		return c >= '0' && c <= '9';
	}

	/* true if name is entirely a scan provider with the broken degree (header form) */
	inline bool furnizorStricat(const std::string &nume)
	{
		const size_t n = nume.size();
		if (n < 5 || nume.compare(0, 5, "DVB-S") != 0)
			return false;
		size_t i = 5;
		if (i < n && nume[i] == '2')
			++i;
		if (i >= n || nume[i] != ' ')
			return false;
		++i;
		if (n - i < 5 || (nume.compare(i, 5, "QPSK ") != 0 && nume.compare(i, 5, "8PSK ") != 0))
			return false;
		i += 5;
		/* frequency, attached to polarization, then a space */
		size_t inceput = i;
		while (i < n && _cifra(nume[i]))
			++i;
		if (i == inceput || i >= n || (nume[i] != 'H' && nume[i] != 'V'))
			return false;
		++i;
		if (i >= n || nume[i] != ' ')
			return false;
		++i;
		/* position: digits, dot, a digit */
		inceput = i;
		while (i < n && _cifra(nume[i]))
			++i;
		if (i == inceput || i >= n || nume[i] != '.')
			return false;
		++i;
		if (i >= n || !_cifra(nume[i]))
			return false;
		++i;
		/* broken degree, then E or W and end of name */
		if (n - i != (size_t)GRAD_STRICAT_LUNG + 1 || nume.compare(i, GRAD_STRICAT_LUNG, GRAD_STRICAT) != 0)
			return false;
		const char directia = nume[n - 1];
		return directia == 'E' || directia == 'W';
	}

	/* Repairs the broken degree in a scan provider on the spot (header form only). true if it changed it. */
	inline bool reparaGradStricat(std::string &nume)
	{
		if (!furnizorStricat(nume))
			return false;
		nume.replace(nume.size() - 1 - GRAD_STRICAT_LUNG, GRAD_STRICAT_LUNG, GRAD);
		return true;
	}
}

#endif
