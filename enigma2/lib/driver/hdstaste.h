/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdstaste.h (DIG1312A, Emi2027, forum 683 #8467): forma apasarilor care vin de la un dispozitiv de intrare, inainte de
 * eActionMap. O telecomanda universala (de pilda a televizorului, cu un profil „Octagon”) poate trimite o apasare noua
 * cu acelasi bit de comutare (toggle) ca apasarea dinainte; un decodor care da starea lui „tinuta” direct ca evenimentul
 * de intrare o da atunci ca REPETARE (valoarea 2) a tastei noi, fara apasarea ei (valoarea 1). eActionMap
 * nu ia in seama o repetare fara apasarea vazuta (lib/actions/action.cpp, m_prev_seen_make_key), iar cifrele merg numai
 * la apasare (flags="m"): cifra se pierde (210 -> 20). Aici, pe fiecare dispozitiv, o repetare a unei taste care nu e
 * tinuta acum (nicio apasare de la ultima ei eliberare) devine apasare, NUMAI daca acelasi dispozitiv a dat alt
 * eveniment cu cel mult FEREASTRA_MS inainte (ora nucleului): la pornire, la redeschiderea dispozitivului si dupa ce
 * tastele au stat blocate (navigatorul, eRCInput::lock, nu le da lui handleCode) o tasta inca tinuta ramane tinere, ca
 * inainte, pana la eliberarea ei. Repetarile unei taste tinute raman repetari, eliberarile raman eliberari.
 * Pe SF8008 (hisi-ir.ko peste rc-core: rc_keydown/rc_repeat/rc_keyup) forma asta nu apare: rc-core da o tasta noua
 * mereu ca eliberare + apasare. Ajuta drumurile care dau starea „tinuta” a decodorului direct ca valoarea 2.
 * Fara enigma2 si fara linux/input.h, ca proba de pe PC sa compileze fisierul singur (lib/driver/hdstaste_proba.cpp,
 * teste/test_dig1312a_cifre_repetare.py).
 */
#ifndef __lib_driver_hdstaste_h
#define __lib_driver_hdstaste_h

#include <set>

namespace hdstaste
{
	enum { ELIBERARE = 0, APASARE = 1, REPETARE = 2 };

	/* cat poate fi de departe evenimentul dinainte al dispozitivului ca o repetare fara apasare sa fie o apasare noua */
	static const long long FEREASTRA_MS = 1000;

	class Forma
	{
		std::set<int> m_tinute;
		unsigned m_refacute;
		long long m_ultimMs;
		bool m_areUltim;
	public:
		Forma() : m_refacute(0), m_ultimMs(0), m_areUltim(false) {}

		/* valoarea evenimentului EV_KEY de dat mai departe (0 eliberare, 1 apasare, 2 repetare); ms = ora nucleului */
		int valoare(int cod, int valoare, long long ms)
		{
			bool aproape = m_areUltim && ms >= m_ultimMs && ms - m_ultimMs <= FEREASTRA_MS;
			m_ultimMs = ms;
			m_areUltim = true;
			switch (valoare)
			{
			case APASARE:
				m_tinute.insert(cod);
				return APASARE;
			case ELIBERARE:
				m_tinute.erase(cod);
				return ELIBERARE;
			case REPETARE:
				/* tasta se socoteste tinuta de aici pana la eliberare, si cand repetarea ramane repetare */
				if (m_tinute.insert(cod).second && aproape)
				{
					/* apasarea acestei taste n-a venit, chiar dupa alt eveniment: o apasare noua */
					++m_refacute;
					return APASARE;
				}
				return REPETARE;
			default:
				return valoare;
			}
		}

		bool tinuta(int cod) const { return m_tinute.count(cod) != 0; }
		/* cate repetari fara apasare au fost date ca apasari (pentru hds-taste.log) */
		unsigned refacute() const { return m_refacute; }
		/* dispozitivul redeschis: nicio tasta nu se mai socoteste tinuta */
		void uita() { m_tinute.clear(); }
	};
}

#endif
