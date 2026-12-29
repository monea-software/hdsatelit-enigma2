/*
 * legatura.h - granita dintre dispozitivele DVB virtuale (dvbfals.c) si legatura prin retea cu receptorul (legatura.c).
 * Autor: Monea Software (moneasoftware.com) pentru HD Satelit (hdsatelit.com)
 *
 * dvbfals.c nu stie nimic despre protocol; legatura.c nu stie nimic despre enigma2.
 * Protocolul: CONTRACT-TUNER.md (HDS-TR versiunea 1).
 *
 * Reguli de fire:
 *  - leg_* se cheama din firele aplicatiei, FARA lacatul dispozitivelor tinut (pot astepta raspuns prin retea).
 *  - dev_* se cheama din firul de retea al legaturii; ele iau singure lacatul dispozitivelor si nu blocheaza.
 */
#ifndef HDS_LEGATURA_H
#define HDS_LEGATURA_H

#include <stdint.h>

#define LEG_MAX_TUNERE 8
#define LEG_MAX_DELSYS 16

struct info_tuner {
	int slot;                   /* numarul tunerului pe receptor */
	char nim[1024];             /* randurile din /proc/bus/nim_sockets ale tunerului, fara "NIM Socket N:" */
	char nume[128];             /* dvb_frontend_info.name */
	uint32_t tip;               /* fe_type_t */
	uint32_t fmin, fmax, fpas, ftol;
	uint32_t srmin, srmax, srtol;
	uint32_t notif, caps;
	uint8_t delsys[LEG_MAX_DELSYS];
	int ndelsys;
	uint32_t api;               /* DTV_API_VERSION, ex. 0x050b */
	int motor;                  /* 1 daca are motor */
};

struct statistici {
	uint32_t status, ber, ucb, frecventa;
	uint16_t snr, putere;
	uint8_t cnr_n, cnr_scala[4];
	int64_t cnr[4];
	uint8_t put_n, put_scala[4];
	int64_t put[4];
};

/* operatii SEC */
enum { SEC_TENSIUNE = 1, SEC_TON = 2, SEC_TENSIUNE_MARITA = 3, SEC_DISEQC = 4, SEC_BURST = 5 };

/* ---- chemate de dvbfals.c ---- */

/* Citeste configurarea (variabile de mediu) si lista de tunere. Intoarce numarul de tunere (0 daca nu merge). */
int leg_pornire(struct info_tuner *t, int max);
/* Imprumuta tunerul local k de la receptor (TUNER_CERE + conexiunea de date). 0 sau -errno. */
int leg_deschide(int k);
/* Elibereaza tunerul (TUNER_ELIBEREAZA). */
void leg_inchide(int k);
int leg_deschisa(int k);
/* Acord: perechi (cmd, data) exact cum le-a pus enigma2 intre DTV_CLEAR si DTV_TUNE (fara ele). */
int leg_acord(int k, const uint32_t *cmd, const uint32_t *data, int n);
/* Comanda SEC; pentru DiSEqC date/len, pentru restul val. 0 sau -errno; *motiv = codul de eroare din contract. */
int leg_sec(int k, int op, uint32_t val, const uint8_t *date, int len, int *motiv);
/* Setul de PID-uri al tunerului s-a schimbat: legatura il cere cu dev_piduri si il trimite (adunat 30 ms). */
void leg_piduri_schimbate(int k);
/* Citeste proprietati de pe tunerul real; data[] si rez[] se completeaza. 0 sau -errno. */
int leg_citeste_prop(int k, const uint32_t *cmd, uint32_t *data, int32_t *rez, int n);

/* ---- chemate de legatura.c, din firul de retea ---- */
void dev_ts(int k, const uint8_t *pachete, int octeti);
/* o sectiune intreaga a PID-ului pid, nefiltrata (filtrele filter/mask/mode si CRC le aplica dvbfals) */
void dev_sectiune(int k, uint16_t pid, const uint8_t *s, int n);
void dev_eveniment(int k, uint32_t status);
void dev_statistici(int k, const struct statistici *s);
void dev_pierdut(int k, int motiv);
void dev_ceas(void);
/* PID-urile dorite acum: ts[] (filtre TS/PES), sect[] (filtre de sectiuni). Intoarce 0. */
int dev_piduri(int k, uint16_t *ts, int *nts, int maxts, uint16_t *sect, int *nsect, int maxsect);

/* jurnal comun */
void jurnal(const char *fmt, ...) __attribute__((format(printf, 1, 2)));

#endif
