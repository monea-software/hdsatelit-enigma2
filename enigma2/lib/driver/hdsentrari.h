/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsentrari.h (PCX1112A, etapa 3): stratul comun de INTRARI al HD Satelit OS, HD Satelit Linux si HD Satelit Windows (Eduard 14:21:
 * telecomanda, tastatura, mouse, controlere de orice tip). Partea fara enigma2 si fara SDL: tabelul tastelor de pe tastatura (lista
 * care se arata din meniu), potrivirea butoanelor unui controler (SDL GameController: Xbox, PlayStation, Switch, generice USB/Bluetooth)
 * cu tastele telecomenzii si logica axelor (stick = sageti, tragaci = volum, cu histerezis). Valorile SDL sunt cele numerice din
 * SDL_gamecontroller.h (SDL2), ca fisierul sa se compileze si sa se probeze singur (teste/test_pcx1112a_intrari.py).
 * Codurile tastelor sunt cele din linux/input.h, aceleasi pe care le primeste eRCInput.
 */
#ifndef __lib_driver_hdsentrari_h
#define __lib_driver_hdsentrari_h

#include <linux/input.h>

namespace hdsentrari
{
	/* SDL_GameControllerButton (SDL2) */
	enum { B_A = 0, B_B = 1, B_X = 2, B_Y = 3, B_BACK = 4, B_GUIDE = 5, B_START = 6, B_STICK_ST = 7, B_STICK_DR = 8,
		B_UMAR_ST = 9, B_UMAR_DR = 10, B_SUS = 11, B_JOS = 12, B_STANGA = 13, B_DREAPTA = 14, B_MAX = 21 };
	/* SDL_GameControllerAxis (SDL2) */
	enum { A_STICK_ST_X = 0, A_STICK_ST_Y = 1, A_STICK_DR_X = 2, A_STICK_DR_Y = 3, A_TRAGACI_ST = 4, A_TRAGACI_DR = 5 };

	/* butonul controlerului -> tasta telecomenzii (0 = nepotrivit). Aceeasi potrivire pentru orice controler: SDL il normalizeaza
	   (A/B/X/Y sunt pozitiile Xbox; pe PlayStation Cruce/Cerc/Patrat/Triunghi, pe Switch B/A/Y/X dupa pozitie) */
	inline int butonTasta(int b)
	{
		switch (b)
		{
		case B_A: return KEY_OK;
		case B_B: return KEY_EXIT;
		case B_X: return KEY_MENU;
		case B_Y: return KEY_INFO;
		case B_BACK: return KEY_EPG;
		case B_GUIDE: return KEY_HOME;
		case B_START: return KEY_MENU;   /* WIN1112G: Start = Meniu (ca in comentariul din sdl.cpp si cererea lui Eduard), nu Play/Pauza */
		case B_STICK_ST: return KEY_RED;
		case B_STICK_DR: return KEY_GREEN;
		case B_UMAR_ST: return KEY_CHANNELDOWN;
		case B_UMAR_DR: return KEY_CHANNELUP;
		case B_SUS: return KEY_UP;
		case B_JOS: return KEY_DOWN;
		case B_STANGA: return KEY_LEFT;
		case B_DREAPTA: return KEY_RIGHT;
		}
		return 0;
	}

	/* starea unui stick/tragaci: ce tasta e apasata acum pe fiecare directie (0 = niciuna) */
	struct StareAxe
	{
		int orizontal = 0;   /* KEY_LEFT / KEY_RIGHT / 0 */
		int vertical = 0;    /* KEY_UP / KEY_DOWN / 0 */
		int tragaci_st = 0;  /* KEY_VOLUMEDOWN / 0 */
		int tragaci_dr = 0;  /* KEY_VOLUMEUP / 0 */
	};

	enum { PRAG_APASA = 16000, PRAG_ELIBEREAZA = 9000, PRAG_TRAGACI = 12000 }; /* valorile axei: -32768..32767 (tragaci 0..32767) */

	/* o miscare de axa; da prin `elibereaza` tasta de lasat si prin `apasa` tasta de apasat (0 = nimic); intoarce true daca s-a schimbat ceva */
	inline bool axa(StareAxe &s, int axa, int valoare, int &elibereaza, int &apasa)
	{
		int *camp = 0, pozitiv = 0, negativ = 0, prag_ap = PRAG_APASA, prag_el = PRAG_ELIBEREAZA;
		elibereaza = apasa = 0;
		switch (axa)
		{
		case A_STICK_ST_X: camp = &s.orizontal; negativ = KEY_LEFT; pozitiv = KEY_RIGHT; break;
		case A_STICK_ST_Y: camp = &s.vertical; negativ = KEY_UP; pozitiv = KEY_DOWN; break;
		case A_TRAGACI_ST: camp = &s.tragaci_st; pozitiv = KEY_VOLUMEDOWN; prag_ap = PRAG_TRAGACI; prag_el = PRAG_TRAGACI / 2; break;
		case A_TRAGACI_DR: camp = &s.tragaci_dr; pozitiv = KEY_VOLUMEUP; prag_ap = PRAG_TRAGACI; prag_el = PRAG_TRAGACI / 2; break;
		default: return false;
		}
		int dorit = *camp;
		if (valoare >= prag_ap && pozitiv) dorit = pozitiv;
		else if (valoare <= -prag_ap && negativ) dorit = negativ;
		else if (*camp == pozitiv && valoare < prag_el) dorit = 0;
		else if (*camp == negativ && negativ && valoare > -prag_el) dorit = 0;
		if (dorit == *camp) return false;
		elibereaza = *camp;
		apasa = dorit;
		*camp = dorit;
		return true;
	}

	/* Tastatura: lista care se arata din meniu (Setari > Intrari > Taste) si se scrie in data/hds-taste-pc.json. grup, tasta, functie */
	struct TastaPc { const char *grup; const char *tasta; const char *functie; int cod; };
	static const TastaPc TASTE_PC[] = {
		{ "Navigare", "Sageti", "Sus / Jos / Stanga / Dreapta", KEY_UP },
		{ "Navigare", "Enter sau Spatiu", "OK", KEY_OK },
		{ "Navigare", "Esc sau Backspace", "Inapoi (EXIT)", KEY_EXIT },
		{ "Navigare", "M sau F12", "Meniu", KEY_MENU },
		{ "Navigare", "I sau F5", "Informatii (INFO)", KEY_INFO },
		{ "Navigare", "E sau F6", "Ghidul TV (EPG)", KEY_EPG },
		{ "Canale si volum", "Pagina sus / jos", "Canalul urmator / precedent", KEY_CHANNELUP },
		{ "Canale si volum", "+ si -", "Volum", KEY_VOLUMEUP },
		{ "Canale si volum", "Cifre 0-9", "Numarul canalului", KEY_0 },
		{ "Culori", "R / G / Y / B sau F1-F4", "Rosu / Verde / Galben / Albastru", KEY_RED },
		{ "Functii", "T", "Teletext", KEY_TEXT },
		{ "Functii", "A", "Audio", KEY_AUDIO },
		{ "Functii", "S", "Subtitrare", KEY_SUBTITLE },
		{ "Functii", "P", "Inregistrari (PVR)", KEY_PVR },
		{ "Functii", "H", "Ajutor", KEY_HELP },
		{ "Mouse", "Clic stanga", "Alege pe meniuri, liste si butoane", KEY_OK },
		{ "Mouse", "Clic dreapta", "Inapoi (EXIT)", KEY_EXIT },
		{ "Mouse", "Clic pe rotita", "Meniu", KEY_MENU },
		{ "Mouse", "Rotita", "Deruleaza listele; cu Ctrl sau pe imagine: volum", KEY_VOLUMEUP },
		{ "Controler", "A", "OK", KEY_OK },
		{ "Controler", "B", "Inapoi (EXIT)", KEY_EXIT },
		{ "Controler", "X / Y", "Meniu / Informatii", KEY_MENU },
		{ "Controler", "Sageti sau stick stang", "Sus / Jos / Stanga / Dreapta", KEY_UP },
		{ "Controler", "Umerii LB / RB", "Canalul precedent / urmator", KEY_CHANNELUP },
		{ "Controler", "Tragacii LT / RT", "Volum mai incet / mai tare", KEY_VOLUMEUP },
		{ "Controler", "Back / Start / Guide", "Ghid TV / Pauza / Acasa", KEY_EPG },
	};
	static const int NR_TASTE_PC = (int)(sizeof(TASTE_PC) / sizeof(TASTE_PC[0]));
}

#endif
