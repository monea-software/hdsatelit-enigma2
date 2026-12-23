/* HD Satelit (moneasoftware.com si hdsatelit.com, 2026): dispozitivul /dev/dvb/adapter0/caN care primeste cheia CI+
   (Content Control) data de modul. In enigma2 OE-Alliance dispozitivul e ca<demuxul canalului>, sau ca<demux+1> cu
   „Descrambling options” 2/3 (config.ci.N.alternative_ca_handling), implicit 0 pe toate placile. Pe unele placi (AX HD51,
   Broadcom: forumul 479, 13.11.2026) driverul refuza cheia si PID-urile pe ca<demux> („set key failed”): modulul da
   imaginea in clar ~2 s, trece pe cheia CI+, iar imaginea sta. Aici, cu „Automat” (implicit), receptorul incearca singur
   dispozitivele potrivite canalului si il pastreaza pe cel care primeste cheia. Fara nimic de la enigma2: se probeaza pe PC
   (teste/test_ci_dispozitiv_ca_075.py).
   CIP0812A (Zgemma H7, forumul 850 #7171, 08.12.2026): driverele Broadcom ale Zgemma H7 (airdigital 20250706) si AX HD51
   (gfutures 20250429) au un dispozitiv separat pentru descifrarea CI+, /dev/ciplus_ca0 (il face driverul; pe H7 se vede
   langa /dev/ci0). Neutrino (sursele GPL neutrino-images/ni-libstb-hal, libdvbci/descrambler.cpp si dvbci_ccmgr.cpp, pe
   toate placile ARM/MIPS, cu aceleasi drivere) scrie acolo cheia si PID-urile, cu aceeasi forma a cererilor ca enigma2
   OE-Alliance (index = slotul, PID-urile cu 0x80|0x40|0x20), PID-urile inaintea cheii. enigma2 OE-Alliance scrie numai pe
   caN, unde aceste drivere refuza cheia. Aici /dev/ciplus_ca0 e felul HDS_CA_CIPLUS, incercat cu „Automat” inaintea
   caN-urilor cand exista; unde nu exista, nimic schimbat. */
#ifndef __hdscica_h
#define __hdscica_h

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* felurile dispozitivului, fata de demuxul canalului (acelasi numar se tine minte pe disc) */
enum
{
	HDS_CA_DATE = 0,         /* ca<demuxul de date al canalului>, ca in OE-Alliance cu optiunea 0 */
	HDS_CA_DATE_PLUS1 = 1,   /* ca<demux+1>, ca in OE-Alliance cu optiunea 2 („Offset CA device index”) */
	HDS_CA_DECODOR = 2,      /* ca<demuxul decodorului>, cand e altul decat cel de date */
	HDS_CA_CIPLUS = 3,       /* /dev/ciplus_ca0, descifratorul CI+ separat al driverului (CIP0812A), cand exista */
	HDS_CA_FELURI = 4
};

/* numarul folosit in locul lui N pentru /dev/ciplus_ca0 (caN adevarate: 0-15) */
#define HDS_CA_NR_CIPLUS 100
#define HDS_CA_CALE_CIPLUS "/dev/ciplus_ca0"
/* Identificatori locali sesiunii, fara schimbarea valorilor memorate 0..3. */
#define HDS_CA_NR_SLOT 101

/* calea dispozitivului: /dev/ciplus_ca0 sau /dev/dvb/adapter0/caN */
static inline const char *hdsCaCale(int ca, char *buf, size_t marime)
{
	if (ca == HDS_CA_NR_CIPLUS)
		snprintf(buf, marime, "%s", HDS_CA_CALE_CIPLUS);
	else if (ca >= HDS_CA_NR_SLOT)
		snprintf(buf, marime, "/dev/ciplus%d", ca - HDS_CA_NR_SLOT);
	else
		snprintf(buf, marime, "/dev/dvb/adapter0/ca%d", ca);
	return buf;
}

/* numele scurt pentru jurnal: ciplus_ca0 sau caN */
static inline const char *hdsCaNume(int ca, char *buf, size_t marime)
{
	if (ca == HDS_CA_NR_CIPLUS)
		snprintf(buf, marime, "ciplus_ca0");
	else if (ca >= HDS_CA_NR_SLOT)
		/* slot ids are 0..3; the bound keeps gcc -Werror=format-truncation quiet on 16-byte buffers */
		snprintf(buf, marime, "ciplus%u", (unsigned)(ca - HDS_CA_NR_SLOT) % 1000u);
	else
		snprintf(buf, marime, "ca%d", ca);
	return buf;
}

/* config.ci.N.alternative_ca_handling = „auto”: dispozitivul il alege receptorul */
#define HDS_CA_AUTOMAT (-1)

/* felul care a primit cheia ultima data, pe slot (un rand: 0, 1, 2 sau 3) */
#define HDS_CA_FISIER "/etc/enigma2/hdsatelit/ci%d-dispozitiv-ca"

/* felul incercat intai pe placa (configure.ac: HDS_CI_CA_INTAI, dupa masina); altfel ca in OE-Alliance */
#ifdef HDS_CI_CA_INTAI
#define HDS_CA_INTAI_PLACA HDS_CI_CA_INTAI
#else
#define HDS_CA_INTAI_PLACA HDS_CA_DATE
#endif

/* textul setarii -> optiunea: „0”-„3” alese de mana (ca in OE-Alliance), orice altceva (auto, lipsa) = automat */
static inline int hdsCaOptiune(const char *text)
{
	if (text && text[0] >= '0' && text[0] <= '3' && text[1] == '\0')
		return text[0] - '0';
	return HDS_CA_AUTOMAT;
}

/* felul tinut minte pe disc: „0”-„3”, altfel -1 (necunoscut) */
static inline int hdsCaFel(const char *text)
{
	if (text && text[0] >= '0' && text[0] < '0' + HDS_CA_FELURI && (text[1] == '\0' || text[1] == '\n'))
		return text[0] - '0';
	return -1;
}

/* Dispozitivele de incercat, in ordine, fara dubluri: ca[] numerele caN, fel[] felul fiecaruia; intoarce cate sunt.
   optiune: hdsCaOptiune (alese de mana = un singur dispozitiv, exact ca in OE-Alliance); ales: felul care a primit
   cheia ultima data (-1 necunoscut); intai: felul placii (HDS_CA_INTAI_PLACA); demux, decodor: demuxul de date si al
   decodorului canalului (-1 necunoscut); ciplus: exista /dev/ciplus_ca0 (in ca[] apare ca HDS_CA_NR_CIPLUS). Fara demux
   de date nu e nimic de incercat. */
static inline int hdsCaCandidatiCu(int optiune, int ales, int intai, int demux, int decodor, bool ciplus, int *ca, int *fel,
	int max)
{
	if (demux < 0 || max <= 0)
		return 0;
	if (optiune != HDS_CA_AUTOMAT)
	{
		ca[0] = optiune > 1 ? demux + 1 : demux;
		fel[0] = optiune > 1 ? HDS_CA_DATE_PLUS1 : HDS_CA_DATE;
		return 1;
	}
	/* CIP0812A: /dev/ciplus_ca0, cand exista, dupa felul tinut minte si inaintea caN-urilor (ca in neutrino); fara el, ca
	   inainte */
	const int ordine[6] = { ales, ciplus ? HDS_CA_CIPLUS : -1, intai, HDS_CA_DATE, HDS_CA_DECODOR, HDS_CA_DATE_PLUS1 };
	int n = 0;
	for (int i = 0; i < 6 && n < max; i++)
	{
		int d;
		switch (ordine[i])
		{
		case HDS_CA_DATE: d = demux; break;
		case HDS_CA_DATE_PLUS1: d = demux + 1; break;
		case HDS_CA_DECODOR: d = decodor; break;
		case HDS_CA_CIPLUS:
			if (!ciplus)
				continue;
			d = HDS_CA_NR_CIPLUS;
			break;
		default: continue;
		}
		if (d < 0 || (d > 15 && d != HDS_CA_NR_CIPLUS))
			continue;
		bool dublu = false;
		for (int j = 0; j < n; j++)
			if (ca[j] == d)
				dublu = true;
		if (dublu)
			continue;
		ca[n] = d;
		fel[n] = ordine[i];
		n++;
	}
	return n;
}

/* forma de dinainte (fara /dev/ciplus_ca0), pentru cine nu stie de el */
static inline int hdsCaCandidati(int optiune, int ales, int intai, int demux, int decodor, int *ca, int *fel, int max)
{
	return hdsCaCandidatiCu(optiune, ales, intai, demux, decodor, false, ca, fel, max);
}

#endif
