/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdstaste_proba.cpp (DIG1312A): proba pe PC a lui hdstaste.h. Evenimentele EV_KEY ale unei telecomenzi (apasari la
 * 50, 100 si 150 ms, cu si fara repetari, cifre la rand, cifre identice) trec prin acelasi drum ca pe receptor, fara
 * enigma2: hdstaste::Forma (rcinput.cpp), apasarea lunga dupa 4 repetari (keyEvent din main/enigma.cpp), filtrul primei
 * repetari si regula „repetare/eliberare fara apasarea vazuta nu conteaza” (lib/actions/action.cpp), apoi cifrele cu
 * flags="m" ale ecranului NumberZap (data/keymap.xml, SetupActions). Fiecare caz se ruleaza si pe drumul vechi (fara
 * Forma), ca sa se vada ce se pierdea. Iesirea: un rand pe caz, „caz vechi=... nou=... asteptat=... BUN|GRESIT”.
 * Compilare: g++ -std=c++11 -I lib/driver lib/driver/hdstaste_proba.cpp -o hdstaste_proba
 */
#include "hdstaste.h"

#include <cstdio>
#include <string>
#include <vector>

namespace
{
	enum { K0 = 11, K1 = 2, K2 = 3, K3 = 4, K4 = 5, K5 = 6, K6 = 7, K7 = 8, K8 = 9, K9 = 10 };
	enum { F_MAKE = 0, F_BREAK = 1, F_REPEAT = 2, F_LONG = 3 };

	int cifra(int cod)
	{
		if (cod == K0)
			return 0;
		if (cod >= K1 && cod <= K9)
			return cod - 1;
		return -1;
	}

	int codCifra(int c)
	{
		return c == 0 ? K0 : c + 1;
	}

	struct Ev
	{
		int ms, cod, valoare;
	};

	/* drumul de dupa dispozitiv: keyEvent (enigma.cpp) + eActionMap::keyPressed (action.cpp) + NumberZap */
	class Drum
	{
		int m_ultim, m_repetari;
		bool m_primaInAsteptare;
		int m_primaCod;
		int m_vazutaApasare;
		std::string m_cifre;

		void actiune(int cod, int steag)
		{
			/* action.cpp: filtrul primei repetari dupa fiecare apasare */
			if (steag == F_MAKE)
			{
				m_primaCod = cod;
				m_primaInAsteptare = true;
			}
			else if (steag == F_REPEAT)
			{
				if (m_primaInAsteptare && cod == m_primaCod)
				{
					m_primaInAsteptare = false;
					return;
				}
			}
			else if (steag == F_BREAK && cod == m_primaCod)
				m_primaInAsteptare = false;
			/* action.cpp: legarea vede numai repetarile si eliberarile tastei a carei apasare a vazut-o */
			if (steag == F_MAKE)
				m_vazutaApasare = cod;
			else if (m_vazutaApasare != cod)
				return;
			/* NumberZap: cifrele numai la apasare (flags="m") */
			if (steag == F_MAKE && cifra(cod) >= 0)
				m_cifre += char('0' + cifra(cod));
		}

	public:
		Drum() : m_ultim(-1), m_repetari(0), m_primaInAsteptare(false), m_primaCod(-1), m_vazutaApasare(-1) {}

		/* valoarea evdev de dupa rcinput: 0 eliberare, 1 apasare, 2 repetare */
		void tasta(int cod, int valoare)
		{
			int steag = valoare == 0 ? F_BREAK : valoare == 1 ? F_MAKE : F_REPEAT;
			/* keyEvent: apasarea lunga la a patra repetare a aceleiasi taste */
			if (cod == m_ultim && steag == F_REPEAT)
				++m_repetari;
			else
			{
				m_repetari = 0;
				m_ultim = cod;
			}
			if (m_repetari == 4)
			{
				actiune(cod, F_LONG);
				++m_repetari;
			}
			actiune(cod, steag);
		}

		const std::string &cifre() const { return m_cifre; }
	};

	std::string ruleaza(const std::vector<Ev> &evenimente, bool cuForma)
	{
		hdstaste::Forma forma;
		Drum drum;
		for (size_t i = 0; i < evenimente.size(); ++i)
		{
			int v = evenimente[i].valoare;
			if (cuForma)
				v = forma.valoare(evenimente[i].cod, v, evenimente[i].ms);
			drum.tasta(evenimente[i].cod, v);
		}
		return drum.cifre();
	}

	/* forma unei apasari: 'c' curata (apasare, eliberare), 'r' cu repetari (apasare, 2 repetari, eliberare),
	   'h' tinere fara apasare (repetare, eliberare: decodorul a crezut ca e aceeasi apasare), 'H' tinere fara apasare
	   si fara eliberare, 'p' apasarea urmatoarei inaintea eliberarii acesteia (eliberarea vine dupa apasarea urmatoare) */
	std::vector<Ev> secventa(const std::string &cifre, const std::string &forme, int pas)
	{
		std::vector<Ev> ev;
		int t = 0;
		int amanata = -1;
		for (size_t i = 0; i < cifre.size(); ++i)
		{
			int cod = codCifra(cifre[i] - '0');
			char f = forme[i % forme.size()];
			if (f == 'h' || f == 'H')
			{
				Ev e = { t, cod, 2 };
				ev.push_back(e);
			}
			else
			{
				Ev e = { t, cod, 1 };
				ev.push_back(e);
			}
			if (amanata >= 0)
			{
				Ev e = { t + 5, amanata, 0 };
				ev.push_back(e);
				amanata = -1;
			}
			if (f == 'r')
			{
				Ev e1 = { t + 20, cod, 2 }, e2 = { t + 35, cod, 2 };
				ev.push_back(e1);
				ev.push_back(e2);
			}
			if (f == 'p')
				amanata = cod;
			else if (f != 'H')
			{
				Ev e = { t + 40, cod, 0 };
				ev.push_back(e);
			}
			t += pas;
		}
		if (amanata >= 0)
		{
			Ev e = { t, amanata, 0 };
			ev.push_back(e);
		}
		return ev;
	}

	int gresite = 0;

	void caz(const char *nume, const std::vector<Ev> &ev, const std::string &asteptat, const char *vechiAsteptat)
	{
		std::string vechi = ruleaza(ev, false), nou = ruleaza(ev, true);
		bool bun = nou == asteptat && (vechiAsteptat == NULL || vechi == vechiAsteptat);
		if (!bun)
			++gresite;
		std::printf("%s vechi=%s nou=%s asteptat=%s %s\n", nume, vechi.c_str(), nou.c_str(), asteptat.c_str(),
			bun ? "BUN" : "GRESIT");
	}
}

int main()
{
	static const int pasi[] = { 50, 100, 150 };
	for (int i = 0; i < 3; ++i)
	{
		int p = pasi[i];
		char nume[96];
		/* telecomanda receptorului: apasari curate, cu repetari, apasarea urmatoarei inaintea eliberarii */
		std::snprintf(nume, sizeof(nume), "curat-210-%dms", p);
		caz(nume, secventa("210", "c", p), "210", "210");
		std::snprintf(nume, sizeof(nume), "repetari-3123-%dms", p);
		caz(nume, secventa("3123", "r", p), "3123", "3123");
		std::snprintf(nume, sizeof(nume), "suprapuse-210-%dms", p);
		caz(nume, secventa("210", "p", p), "210", "210");
		std::snprintf(nume, sizeof(nume), "identice-733-%dms", p);
		caz(nume, secventa("733", "c", p), "733", "733");
		/* Samsung (Emi2027): a doua apasare vine ca tinere fara apasare */
		std::snprintf(nume, sizeof(nume), "samsung-210-%dms", p);
		caz(nume, secventa("210", "ch", p), "210", "20");
		std::snprintf(nume, sizeof(nume), "samsung-405-%dms", p);
		caz(nume, secventa("405", "ch", p), "405", "45");
		std::snprintf(nume, sizeof(nume), "samsung-703-%dms", p);
		caz(nume, secventa("703", "ch", p), "703", "73");
		std::snprintf(nume, sizeof(nume), "samsung-733-%dms", p);
		caz(nume, secventa("733", "ch", p), "733", "73");
		std::snprintf(nume, sizeof(nume), "samsung-3123-%dms", p);
		caz(nume, secventa("3123", "ch", p), "3123", "32");
		std::snprintf(nume, sizeof(nume), "samsung-909-%dms", p);
		caz(nume, secventa("909", "cch", p), "909", "90");
		/* toate dupa prima ca tinere, si tineri fara eliberare intre cifre diferite */
		std::snprintf(nume, sizeof(nume), "tinere-toate-210-%dms", p);
		caz(nume, secventa("210", "chh", p), "210", "2");
		std::snprintf(nume, sizeof(nume), "tinere-fara-eliberare-210-%dms", p);
		caz(nume, secventa("210", "cHH", p), "210", "2");
	}
	/* o tasta tinuta mult (apasare, 8 repetari, eliberare): o singura cifra, ca inainte */
	{
		std::vector<Ev> ev;
		Ev a = { 0, K5, 1 };
		ev.push_back(a);
		for (int i = 1; i <= 8; ++i)
		{
			Ev r = { 100 * i, K5, 2 };
			ev.push_back(r);
		}
		Ev b = { 900, K5, 0 };
		ev.push_back(b);
		caz("tinuta-5", ev, "5", "5");
	}
	/* pornirea: primul eveniment al dispozitivului e repetarea unei taste tinute de dinainte: nicio cifra, ca inainte */
	{
		std::vector<Ev> ev;
		Ev r1 = { 0, K5, 2 }, r2 = { 110, K5, 2 }, r3 = { 220, K5, 2 }, b = { 300, K5, 0 };
		ev.push_back(r1);
		ev.push_back(r2);
		ev.push_back(r3);
		ev.push_back(b);
		caz("pornire-tasta-tinuta", ev, "", "");
	}
	/* dupa blocarea tastelor (navigatorul): 7 vazut, apoi 3 s nimic (blocat), apoi repetarile lui 5 tinut de cand era
	   blocat: ramane tinere, nicio cifra noua; apoi 2 apasat normal */
	{
		std::vector<Ev> ev;
		Ev a = { 0, K7, 1 }, b = { 40, K7, 0 };
		ev.push_back(a);
		ev.push_back(b);
		for (int i = 0; i < 4; ++i)
		{
			Ev r = { 3000 + 110 * i, K5, 2 };
			ev.push_back(r);
		}
		Ev e5 = { 3500, K5, 0 }, m2 = { 3700, K2, 1 }, e2 = { 3740, K2, 0 };
		ev.push_back(e5);
		ev.push_back(m2);
		ev.push_back(e2);
		caz("dupa-blocare", ev, "72", "72");
	}
	/* limita cunoscuta: aceeasi cifra de doua ori ca tinere, fara nicio eliberare intre ele, nu se poate desparti de o
	   tasta tinuta; ramane o singura cifra (cum era) */
	{
		std::vector<Ev> ev;
		Ev a = { 0, K3, 1 }, r = { 100, K3, 2 }, b = { 140, K3, 0 };
		ev.push_back(a);
		ev.push_back(r);
		ev.push_back(b);
		caz("limita-33-fara-eliberare", ev, "3", "3");
	}
	std::printf("%s %d\n", gresite ? "GRESITE" : "TOATE BUNE", gresite);
	return gresite ? 1 : 0;
}
