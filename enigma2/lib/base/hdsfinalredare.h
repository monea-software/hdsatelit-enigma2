/* HD Satelit (hdsatelit.com, moneasoftware.com), 2026 */
/*
 * Sfarsitul redarii din fisier (timeshift, inregistrari, filme), in eFilePushThread.
 *
 * La capatul fisierului firul asteapta ca driverul sa fi luat tot („wait for driver eof ok”) si trimitea imediat
 * evtEOF. Dar decodorul mai are in tampon cateva secunde de imagine si sunet: evtEOF inchide redarea (MoviePlayer
 * iese, timeshift trece pe direct), asa ca ultimele secunde nu se mai vedeau. Acum, dupa „eof ok”, firul mai citeste
 * fisierul o data pe secunda, de cel mult PASI_MAX ori (in timeshift fisierul inca poate creste), si trimite evtEOF
 * numai daca n-a venit nimic nou. Orice citire cu date o ia de la capat.
 *
 * Numai numaratoarea sta aici (fara enigma2, ca proba unitara sa o compileze singura: teste/test_final_redare_vu1_074.py);
 * pauza de o secunda o face filepush.cpp (nanosleep, oprita de SIGUSR1 din stop()). hdsFinalRedare e drumul fara
 * HiSilicon; hdsFinalRedareCrestere, mai jos, e drumul HiSilicon fara libreader.
 *
 * Idee din imaginea oficiala VU+ (depozitul open-vuplus, peticul e2-fix-inits-and-timeshift-eof al enigma2, GPLv2;
 * VU+ / Satco Europe GmbH); codul de aici e scris de noi.
 */
#ifndef __lib_base_hdsfinalredare_h
#define __lib_base_hdsfinalredare_h

struct hdsFinalRedare
{
	enum { PAS_MS = 1000, PASI_MAX = 5 };
	int pasi;

	hdsFinalRedare(): pasi(0) {}

	/* s-au citit date: sfarsitul nu mai e aproape, numaratoarea o ia de la capat */
	void dateNoi() { pasi = 0; }

	/* dupa „wait for driver eof ok”: true = mai asteapta un pas (PAS_MS) si citeste din nou; false = trimite evtEOF */
	bool maiAsteapta()
	{
		if (pasi < PASI_MAX)
		{
			++pasi;
			return true;
		}
		return false;
	}
};

/*
 * HiSilicon fara libreader (multibox, multiboxse, multiboxpro, h8, h9..., pulse4k si celelalte). Vazut pe Novaler
 * Multibox 4K PRO (jurnalul unui receptor) si pe ZGEMMA H8.2H Plus (proba), nu pe Octagon SF8008 (cu libreader):
 * driverul raspunde „eof ok” (POLLIN pe dvr) si cand decodorul mai tine secunde de imagine, chiar in pauza, cu
 * decodorul oprit. In timeshift cititorul sta la capatul fisierului (o intarziere de cateva secunde incape in
 * tampoanele driverului), deci un astfel de „eof ok” trimitea evtEOF, timeshift-ul trecea pe direct si intarzierea se
 * pierdea. Pe H8, timeshift cu pauza de 2 s: pe direct imediat dupa reluare, cu si fara sunet, fara nicio oprire a
 * inregistrarii; un film care creste: sfarsitul in redare, cu ~10 s de date inca in driver. Imaginea fara sunet merge
 * in timp real (1,0x, masurat pe H8).
 * Acum, dupa ce fisierul a crescut in timpul redarii (date noi dupa o citire care a gasit capatul), firul mai citeste
 * o data la PAS_MS, de cel mult PASI_MAX ori, si trimite evtEOF numai daca n-a venit nimic nou. Un fisier care nu
 * creste (un film terminat) primeste evtEOF dupa PASI_FARA_CRESTERE pasi (0,4 s). Pasul e scurt, ca o intarziere mica
 * (0,5 s) sa nu ramana fara date; PASI_MAX * PAS_MS = cat asteapta si cititorul inregistrarii (HISI_FAIL_MS,
 * filepush.cpp). La derulare (setTrickPlay, filepush.h) evtEOF vine ca inainte, ca timeshift-ul derulat pana la capat
 * sa treaca pe direct.
 * Asteptarea se pune pe toate placile fara libreader; pe una cu driverul cinstit schimba numai cazul in care decodorul
 * ajunge la capat fara derulare (inregistrarea a stat mai mult decat intarzierea): timeshift-ul ramane, in loc sa treaca
 * pe direct. Placile cu libreader (SF8008 si celelalte) raman cum erau: acolo „eof ok” vine numai cu decodorul golit
 * (probat pe SF8008, cu si fara decodor de sunet).
 */
struct hdsFinalRedareCrestere
{
	/* PASI_FARA_CRESTERE: la primul capat, inainte sa se fi vazut cresterea (redarea pornita direct, fara pauza), doi
	   pasi ajung ca o inregistrare in curs sa aduca date; un film terminat primeste evtEOF cu 0,4 s mai tarziu */
	enum { PAS_MS = 200, PASI_MAX = 50, PASI_FARA_CRESTERE = 2 };
	int pasi;
	bool la_capat; /* ultima citire a gasit capatul fisierului */
	bool creste;   /* fisierul a crescut de cand se reda (timeshift, inregistrare in curs) */

	hdsFinalRedareCrestere(): pasi(0), la_capat(false), creste(false) {}

	/* o citire a intors 0 octeti: capatul fisierului, deocamdata */
	void capat() { la_capat = true; }

	/* s-au citit date: dupa un capat inseamna ca fisierul creste; numaratoarea o ia de la capat */
	void dateNoi()
	{
		if (la_capat)
			creste = true;
		la_capat = false;
		pasi = 0;
	}

	/* dupa „wait for driver eof ok”: true = mai asteapta un pas (PAS_MS) si citeste din nou; false = trimite evtEOF */
	bool maiAsteapta()
	{
		if (pasi >= (creste ? (int)PASI_MAX : (int)PASI_FARA_CRESTERE))
			return false;
		++pasi;
		return true;
	}
};

#endif
