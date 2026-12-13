/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdshbbtvpermis.h (HBC1112A): cand citeste nucleul AIT-ul HbbTV al canalului. O singura regula pentru servicedvb.cpp si
 * servicefcc.cpp, scrisa fara enigma2 (probele de pe PC o compileaza singure).
 *
 *   - modul sigur al interfetei (HDS_MOD_SIGUR=1, Components/HdsModSigur.py): niciodata; interfata care a cazut de 5 ori
 *     in 10 minute nu mai deschide niciun filtru de sectiuni pentru AIT;
 *   - setarea config.plugins.hdsnavigator.hbbtv citita din interfata ("False" = oprit): oprit;
 *   - cheia lipsa din interfata (pluginul HdsNavigator, care o creeaza, nu s-a incarcat: import care cade): se uita in
 *     fisierul settings, unde alegerea omului sta scrisa (config.plugins.hdsnavigator.hbbtv=false). Inainte, cheia
 *     lipsa insemna "pornit" chiar daca omul o oprise, iar AIT-ul se citea oricum;
 *   - altfel pornit, ca din fabrica.
 */

#ifndef __lib_dvb_hdshbbtvpermis_h
#define __lib_dvb_hdshbbtvpermis_h

#include <string>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

namespace hdshbbtvpermis
{
	/* valoarea unei setari boolene scrisa de enigma2 ("False"/"false"/"no"/"0"/"off" = oprit) */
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

	/* 1 = pornit, 0 = oprit, -1 = cheia nu apare in textul fisierului settings (ultima aparitie conteaza) */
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

	/* modul sigur: HDS_MOD_SIGUR=1 in mediul procesului */
	inline bool modSigur(const char *mediu)
	{
		return mediu && mediu[0] == '1' && mediu[1] == '\0';
	}

	/* decizia. interogareReusita: getConfigValue a dat valoarea (nu o eroare); settings: textul fisierului settings,
	   citit numai cand cheia lipseste din interfata (poate fi gol) */
	inline bool citesteAit(bool interogareReusita, const std::string &valoare, const std::string &settings, const char *mediuModSigur)
	{
		if (modSigur(mediuModSigur))
			return false;
		if (interogareReusita && !valoare.empty())
			return !esteOprit(valoare);
		return dinSettings(settings) != 0;
	}

	/* citeste fisierul settings numai cand trebuie (cheia lipseste din interfata); cel mult 2 MiB */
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
