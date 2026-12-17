/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsjurnaltuner.h: jurnalul tunerelor si al acordarii (/home/root/logs/hds-tuner.log, forma din lib/base/hdsjurnal.h).
 * Chemat din frontend.cpp (cate un rand in fiecare loc), ca sa se poata afla dupa o problema la un tester ce tunere are
 * receptorul, ce s-a cerut fiecaruia si ce a raspuns driverul.
 *
 * CE SE SCRIE (numai date tehnice: tunerul, sistemul, frecventa, polarizarea, rata de simboluri, FEC, pozitia orbitala,
 * comenzile LNB/DiSEqC/Unicable, semnalul, timpii; fara canal):
 *   [detectare] la prima deschidere a fiecarui tuner: litera, numele driverului, ce sisteme poate, multistream, API-ul;
 *               deschiderea cazuta (EROARE, cu errno).
 *   [acordare]  INFO la semnal prins: parametrii, comenzile LNB din secventa (tensiunea, tonul 22 kHz, DiSEqC 1.0/1.1,
 *               Unicable, toneburst, motorul), cat a durat pana la semnal, SNR-ul; AVERT la "fara semnal" dupa
 *               timpul de asteptare, cu bitii de stare ai driverului (semnal, purtatoare, viterbi, sincronizare) si nivelul
 *               semnalului in procente (deosebeste "nu vine nimic" de "vine, dar nu decodeaza");
 *               EROARE cand driverul refuza parametrii (FE_SET_PROPERTY / FE_SET_FRONTEND, errno).
 *   [semnal]    AVERT la semnalul pierdut dupa ce era prins; reacordarile dupa pierdere au frana (un rand la 30 s pe
 *               tuner, cele sarite numarate in randul urmator), ca o ploaie sa nu impinga din fisier restul.
 *   [sistem]    schimbarea sistemului pe un tuner combinat (DVB-C <-> DVB-T), reusita sau refuzata.
 * SCANAREA (/home/root/logs/hds-scanare.log, namespace hdsjscan, chemat din scan.cpp): pornirea (cate transpondere,
 * steagurile), fiecare transponder (parametrii; prins in cat timp, cate servicii noi, SNR-ul, nivelul semnalului si cat
 * a durat citirea lor, cand s-a terminat fiecare tabel: PAT, SDT, PMT, NIT, BAT, sau fara semnal dupa cat timp) si sfarsitul (cercetate, fara semnal, servicii gasite, durata). Fara
 * numele serviciilor gasite.
 * Exemplu: "2026-10-29T08:14:02Z [INFO] [acordare] A DVB-S2 8PSK 11054 H 27500 3/4 19.2E | lnb 18V 22k DiSEqC1.0
 *   port 2 | semnal in 412 ms snr 12.40 dB"
 *
 * Scris de la zero pentru imaginea HD Satelit.
 */
#ifndef __lib_dvb_hdsjurnaltuner_h
#define __lib_dvb_hdsjurnaltuner_h

#include <lib/base/hdsjurnal.h>
#include <lib/dvb/frontendparms.h>

class iDVBFrontendParameters;

namespace hdsjtuner
{

/* ce stie jurnalul despre acordarea de acum a unui tuner (membru in eDVBFrontend) */
struct Stare
{
	long long pornit_ms;    /* tune(): ceasul monoton, 0 = nicio acordare in asteptare */
	int reacordare;         /* acordarea vine dupa semnalul pierdut */
	int prins_o_data;       /* a fost semnal dupa ultima acordare (pentru "semnal pierdut") */
	char parametri[160];
	char lnb[160];
	char frecventa[96];     /* frecventa citita la prinderea unei acordari a cautarii, pentru randul "prins" (0.8.0) */
	hdsjurnal::Frana frana_reacordare;
	hdsjurnal::Frana frana_pierdut;
	Stare();
};

/* detectarea: prima deschidere a tunerului in procesul de acum (tipuri = bitii 1 << feSatellite/feCable/feTerrestrial) */
void deschis(int slot, int dvbid, const char *nume, int tipuri, int multistream, int api);
void deschidereCazuta(int slot, int dvbid, int err);

/* tune(): parametrii (reacordare = 1 cand starea era "semnal pierdut") */
void acordareSat(Stare &s, int slot, const eDVBFrontendParametersSatellite &p, int reacordare);
void acordareCablu(Stare &s, int slot, const eDVBFrontendParametersCable &p, int reacordare);
void acordareTerestru(Stare &s, int slot, const eDVBFrontendParametersTerrestrial &p, int reacordare);
void acordareAtsc(Stare &s, int slot, const eDVBFrontendParametersATSC &p, int reacordare);

/* textul parametrilor (si pentru randurile de esec ale zap-ului si ale scanarii) */
void textSat(char *buf, size_t n, const eDVBFrontendParametersSatellite &p);
void textCablu(char *buf, size_t n, const eDVBFrontendParametersCable &p);
void textTerestru(char *buf, size_t n, const eDVBFrontendParametersTerrestrial &p);
void textAtsc(char *buf, size_t n, const eDVBFrontendParametersATSC &p);

/* secventa SEC, pe masura ce se executa (tuneLoopInt) */
void tensiune(Stare &s, int voltaj);
void ton(Stare &s, int ton);
/* Unicable: standard, UB, frecventa comenzii, pozitie si prezenta PIN-ului.
   La EN50494, frecventa comenzii este suma cuantizata IF + UB. */
void diseqc(Stare &s, const unsigned char *d, int len);
void toneburst(Stare &s, int b);

/* rezultatul: semnal prins (snr_db100 = SNR in sutimi de dB, < 0 necunoscut), fara semnal dupa timpul de asteptare
   (status = bitii FE_READ_STATUS, < 0 necunoscuti; nivel = FE_READ_SIGNAL_STRENGTH, 0..65535, < 0 necunoscut), semnal
   pierdut, parametri refuzati de driver */
void prins(Stare &s, int slot, int snr_db100);
void faraSemnal(Stare &s, int slot, int status, int nivel = -1, int eroare_stare = 0);
void pierdut(Stare &s, int slot);
void refuzat(Stare &s, int slot, const char *apel, int err);
/* la prinderea unei acordari a cautarii (0.8.0, lib/dvb/hdsscanreguli.h): frecventa intermediara ceruta si cea citita de la
   driver (kHz, 0 = necitita), pragul, verdictul (PRINDERE_*); fara pierdere se scrie la coada randului "prins" urmator
   ("frecventa citita C kHz, ceruta R kHz, abatere A kHz, prag P: aproape / departe / necunoscuta"), cu pierdere un rand
   AVERT "prinsa departe de frecventa ceruta ... data pierduta" in locul lui */
void frecventaCitita(Stare &s, int slot, long ceruta_khz, long citita_khz, long prag_khz, int verdict, bool pierduta);

/* tunerul combinat: sistemul schimbat (spre = "DVB-C" / "DVB-T"), err = 0 reusit */
void sistem(int slot, const char *spre, int err);

/* textul oricaror parametri (satelit, cablu, terestru) */
void textParametri(char *buf, size_t n, iDVBFrontendParameters *p);

}

namespace hdsjscan
{

/* tabelele unui transponder prins, in ordinea din randul de jurnal (SC2, 15.11.2026); VCT-ul ATSC (0.8.0) apare numai
   cand transponderul are PSIP, deci in Europa randul ramane cum era */
enum Tabel { TABEL_PAT, TABEL_SDT, TABEL_PMT, TABEL_NIT, TABEL_BAT, TABEL_VCT, NR_TABELE };

/* starea jurnalului unei scanari (membru in eDVBScan) */
struct Stare
{
	long long pornit_ms, tp_ms;
	size_t servicii_inainte;
	int fara_citiri;        /* o citire de semnal a durat prea mult: scanarea asta nu mai citeste semnalul */
	char tp[160];
	/* ceasul tabelelor pe transponderul de acum, in ms de la acordare (tp_ms); -1 = nimic inca */
	long semnal_ms;                 /* starea "ok" a canalului: de aici pornesc filtrele */
	long tabel_ms[NR_TABELE];       /* tabelul terminat (cu toate sectiunile) sau renuntat */
	int tabel_err[NR_TABELE];       /* 0 terminat, altfel renuntat (plafon, retras de SDT) */
	long nit_prima_ms;              /* prima sectiune NIT primita */
	int nit_retea, nit_versiune, nit_sectiuni;  /* din prima sectiune NIT: network_id, version_number, cate sectiuni */
	int pmt_lipsa;                  /* PMT-uri renuntate (plafonul de 4 s al fiecaruia sau scoase de SDT) */
	Stare();
};

void pornita(Stare &s, size_t transpondere, int steaguri);
void transponder(Stare &s, iDVBFrontendParameters *p, size_t servicii);
/* scanarea cu jurnal (nu cautarea din fundal de la zap) si fara o citire lenta pana acum: se poate citi semnalul */
bool citesteSemnal(const Stare &s);
/* snr_db100 si nivel ca la hdsjtuner; citire_ms = cat au durat cele doua citiri, < 0 cand nu s-au facut */
void prins(Stare &s, size_t servicii, int snr_db100 = -1, int nivel = -1, long citire_ms = -1);
/* ceasul tabelelor (numai la scanarea cu jurnal, pe transponderul de acum): canalul a ajuns "ok", un tabel s-a terminat
   (err ca la tableReady: 0 intreg, altfel renuntat), prima sectiune NIT (network_id, versiunea, cate sectiuni are).
   Prins scrie la coada randului, dupa SNR, "pe tabele: semnal X ms, PAT ... ms, SDT ... ms, PMT ... ms, NIT ... ms
   (prima sectiune la ... ms, retea N v V, S sectiuni)"; un tabel renuntat are "fara" dupa timp. Fara ceas, randul ramane
   cum era. */
void semnalPrins(Stare &s);
void tabel(Stare &s, Tabel t, int err);
void sectiuneNit(Stare &s, int retea, int versiune, int sectiuni);
/* un PMT renuntat; randul scrie "PMT ... ms (N fara)" */
void pmtLipsa(Stare &s);
/* Refuzul comenzii nu este o masuratoare RF. Apelurile vechi pastreaza timeout-ul. */
void faraSemnal(Stare &s, bool comanda_refuzata = false);
/* un transponder din lista sarit fara acordare: alta varianta (rata, sistem, FEC) a unei purtatori deja prinse */
void variantaSarita(Stare &s, iDVBFrontendParameters *sarit, iDVBFrontendParameters *prins);
void gata(Stare &s, size_t cercetate, size_t fara_semnal, size_t servicii);

}

#endif
