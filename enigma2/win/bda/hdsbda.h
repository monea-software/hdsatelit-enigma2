/* HD Satelit Windows (WIN1112C): API plat al hdsbda.dll (vezi hdsbda.cpp). Folosit si din Python (ctypes), structura are aceeasi forma. */
#ifndef HDSBDA_API_H
#define HDSBDA_API_H
#pragma pack(push, 4)
struct HdsBdaAcord {
	int retea;          /* 'S', 'T', 'C' */
	int frecventa_khz;  /* transponder (S: frecventa reala, nu FI) */
	int polarizare;     /* 'H', 'V', 'L', 'R' */
	int lof_jos_khz, lof_sus_khz, comutare_khz;
	int simbol_ksps;
	int modulatie;      /* S: 4 QPSK, 8 8PSK; 2 NBC-QPSK, 3 NBC-8PSK; C: 16/32/64/128/256 QAM */
	int fec;            /* 0 nesetat, 12 23 34 35 45 56 67 78 89 910 */
	int rolloff;        /* 20, 25, 35; 0 nesetat */
	int pilot;          /* 1 pornit, 0 oprit, -1 nesetat */
	int plp;
	int latime_mhz;
	int s2;             /* S: 1 = DVB-S2; T: 1 = DVB-T2 */
	int diseqc_port;    /* 1..4 = DiSEqC 1.0 prin locator (A..D); 0 = nu */
};
#pragma pack(pop)
#endif
