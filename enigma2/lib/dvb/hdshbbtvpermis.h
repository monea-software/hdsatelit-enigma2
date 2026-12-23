/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdshbbtvpermis.h (HBC1112A): when the kernel reads the channel's HbbTV AIT. A single rule for servicedvb.cpp and
 * servicefcc.cpp, written without enigma2 (PC tests compile it on their own).
 *
 *   - safe interface mode (HDS_MOD_SIGUR=1, Components/HdsModSigur.py): never; an interface that has crashed 5 times
 *     in 10 minutes no longer opens any section filters for AIT;
 *   - config.plugins.hdsnavigator.hbbtv setting read from the interface ("False" = off): off;
 *   - missing key from the interface (the HdsNavigator plugin, which creates it, did not load: import crash): it looks in the
 *     settings file, where the user's choice is written (config.plugins.hdsnavigator.hbbtv=false). Previously, a missing
 *     key meant "on" even if the user had turned it off, and the AIT was read anyway;
 *   - otherwise on, as from the factory.
 */

#ifndef __lib_dvb_hdshbbtvpermis_h
#define __lib_dvb_hdshbbtvpermis_h

#include <string>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

namespace hdshbbtvpermis
{
	/* the value of a boolean setting written by enigma2 ("False"/"false"/"no"/"0"/"off" = off) */
	inline bool esteOprit(const std::string &v)
	{
		size_t b = 0, e = v.size();
		while (b < e && (v[b] == ' ' || v[b] == '\t' || v[b] == '\r' || v[b] == '\n'))
			++b;
		while (e > b && (v[e - 1] == ' ' || v[e - 1] == '\t' || v[e - 1] == '\r' || v[e - 1] == '\n'))
			--e;
		std::string s;
		for (size_t i = b; i < e; ++i)
			s += (char)((v[i] >= 'A' && v[i] <= 'Z') ? v[i] + 32 : v[i]);
		return s == "false" || s == "no" || s == "0" || s == "off";
	}

	/* 1 = on, 0 = off, -1 = the key does not appear in the settings file text (the last occurrence counts) */
	inline int dinSettings(const std::string &text, const char *cheie = "config.plugins.hdsnavigator.hbbtv")
	{
		const size_t n = strlen(cheie);
		int rez = -1;
		size_t poz = 0;
		while (poz < text.size())
		{
			size_t sf = text.find('\n', poz);
			if (sf == std::string::npos)
				sf = text.size();
			if (sf - poz > n && text.compare(poz, n, cheie) == 0 && text[poz + n] == '=')
				rez = esteOprit(text.substr(poz + n + 1, sf - poz - n - 1)) ? 0 : 1;
			poz = sf + 1;
		}
		return rez;
	}

	/* safe mode: HDS_MOD_SIGUR=1 in the process environment */
	inline bool modSigur(const char *mediu)
	{
		return mediu && mediu[0] == '1' && mediu[1] == '\0';
	}

	/* decision. interogareReusita: getConfigValue returned the value (not an error); settings: the text of the settings file,
	   read only when the key is missing from the interface (can be empty) */
	inline bool citesteAit(bool interogareReusita, const std::string &valoare, const std::string &settings, const char *mediuModSigur)
	{
		if (modSigur(mediuModSigur))
			return false;
		if (interogareReusita && !valoare.empty())
			return !esteOprit(valoare);
		return dinSettings(settings) != 0;
	}

	/* reads the settings file only when necessary (key missing from the interface); at most 2 MiB */
	inline std::string citesteSettings(const char *cale = "/etc/enigma2/settings")
	{
		std::string rez;
		FILE *f = fopen(cale, "rb");
		if (!f)
			return rez;
		char tampon[4096];
		size_t n;
		while (rez.size() < 2u * 1024 * 1024 && (n = fread(tampon, 1, sizeof(tampon), f)) > 0)
			rez.append(tampon, n);
		fclose(f);
		return rez;
	}
}

#endif
