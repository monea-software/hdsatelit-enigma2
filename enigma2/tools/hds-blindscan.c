/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hds-blindscan: cautarea oarba pe satelit pe tunerul de satelit, cu transponderele gasite scrise pe iesirea
 * standard, cate unul pe rand. Program separat de enigma2, pornit la cerere de ecranul de cautare oarba si de
 * interfata web; ele vorbesc numai protocolul de mai jos si nu stiu ce e in spatele lui.
 *
 * Biblioteca platformei o incarcam la rulare (dlopen) si chemam numai functii exportate de ea. Nu avem antetele ei:
 * forma structurilor de mai jos am aflat-o din ce cere si ce citeste biblioteca insasi (codul ei binar livrat pe
 * receptor), iar valorile de pornire ale tunerului sunt cele cu care driverul DVB al platformei porneste acelasi
 * tuner (tabela lui de placi). Numele si comentariile sunt ale noastre.
 *
 * CUM CAUTA: cautarea o face CIPUL demodulator (cautarea lui de purtatoare pe toata fereastra data, la orice rata
 * intre 1 si 50 MSym/s), nu programul pas cu pas. Programul:
 *   1. verifica placa: portul cerut din /proc/msp/tuner trebuie sa fie exact unul din profilurile cunoscute (canal
 *      I2C, adresa demodulatorului, tunerul si adresa lui); altfel refuza si nu atinge nimic;
 *   2. asteapta ca enigma2 sa elibereze frontend-ul tunerului (nu porneste peste o inregistrare sau un canal deschis);
 *   3. opreste citirea starii de catre driverul DVB (tuner_used = 1), porneste tunerul cu valorile platformei
 *      (aceleasi ca la pornirea receptorului), pune LNB-ul si face TOATE trecerile cerute intr-un singur proces (o singura
 *      pornire a cipului), fiecare trecere taiata in felii, ca oprirea sa fie curata (TERM/INT opreste dupa felia
 *      curenta, fara sa lase cipul la jumatate);
 *   4. la orice iesire pune tuner_used inapoi pe 0 si inchide biblioteca. Dupa cautare, enigma2 acordeaza din nou la
 *      primul canal.
 *
 * PROTOCOL (o linie pe rand; mesajele pentru om vin din enigma2, traduse):
 *   PROFIL <port> <i2c> <adr_demod> <tuner> <adr_tuner> <gpio>   ce arata placa (gpio 0x0 = placa necunoscuta)
 *   PROFIL <port> hife <tuner>                                   placa cu /dev/hife (SF8008: Si2166, AVL62X1)
 *   PROFIL <port> pasi <driver>                                  nicio cautare a producatorului: acordari pe pasi prin
 *                                                                API-ul DVB (vezi calea "pasi"), rezerva pe orice tuner
 *                                                                de satelit
 *   PORNIT <nr_treceri> <latime_totala_khz>                      cautarea a pornit
 *   TRECERE <nr> <pol> <ton22k> <if_start_khz> <if_stop_khz>     incepe o trecere (numarate de la 1)
 *   PROGRES <procent> <gasite>                                   pe toata cautarea
 *   TP <frecventa_khz> <rata_ksym> <sistem> <pol> <if_khz> <calitate> [DRIVER <centru_if_khz>]
 *                                                                un transponder gasit, frecventa reala pe satelit;
 *                                                                sistem -1 = necunoscut (il afla scanarea obisnuita)
 *   JURNAL <cuvant> <valori...>                                  amanunte pentru jurnal (timpi, stari)
 *   GATA <gasite> <durata_ms>                                    s-a terminat singura
 *   OPRIT <gasite> <durata_ms>                                   oprita din afara (TERM/INT) sau de paznicul de timp
 *   EROARE <cod> <text-scurt>                                    nu a putut porni sau a cazut
 *   SONDA <cod> <text-scurt>                                     raspunsul la --sonda
 *   JURNAL pasi-asteptare-ms <ms> tuner <nume> sursa <s>          pe calea "pasi" (si la --sonda): termenul de pornire al
 *                                                                unei acordari (sursa: implicit, tuner, cerut, masurat)
 *
 * ARGUMENTE:
 *   --trecere POL,TON,START,STOP   o trecere: polarizarea H|V|L|R, tonul 22 kHz 0|1, banda IF in kHz
 *                                  (950000..2150000); se pot da mai multe, se fac in ordinea data
 *   --tuner N                      NIM slot (default 0)
 *   --usb                          require the bridge mapping for this slot
 *   --lo-jos MHZ --lo-sus MHZ      oscilatoarele LNB-ului (implicit 9750 si 10600); egale = LNB cu un oscilator;
 *   --lo-polarizare 0|1            explicit: LO jos pentru V, LO sus pentru H, independent de ton (implicit 0)
 *   --lo-circular 1                LO jos pentru V/R, LO sus pentru H/L, independent de ton
 *   --rata-max KS --pas-khz KHZ     plafonul ratei si pasul explicit al cautarii
 *                                  sub 7500 MHz = banda C (frecventa reala = LO - IF)
 *   --felie KHZ                    latimea unei felii (implicit 150000, masurat pe un V20; 0 = trecerea intreaga); pe
 *                                  AVL62X1 cel mult 36000, distanta dintre centrele ferestrelor de 80 MHz
 *   --timp-max S                   paznicul de timp: dupa atatea secunde se opreste curat (implicit 1200)
 *   --rata-min KSYM                numai pe calea hife: cea mai mica rata cautata, in kSym/s (implicit 1000); sub 1000
 *                                  coboara cel mult pana la minimul declarat de driverul tunerului (FE_GET_INFO)
 *                                  Pe Si2166, sub 1000 (BLS1912A): faza A cu podeaua 1000 pe toata banda, apoi faza B
 *                                  [podea, 1200] numai in golurile lasate libere de faza A (JURNAL sub1-*); fara nicio
 *                                  purtatoare in faza A, faza B se sare numai cu --sub1-sari-gol (JURNAL sub1-sarit
 *                                  nimic-peste-1000; interfata il da numai pe prima treapta, pe benzile intregi)
 *   --sub1-sari-gol                vezi --rata-min
 *   --asteapta-frontend S          cat asteapta sa se elibereze frontend-ul (implicit 15)
 *   --diseqc-port N                comutatorul DiSEqC 1.0 al satelitului cautat: 0..3 = A..D (AA, AB, BA, BB); inainte de
 *                                  fiecare trecere programul trimite e01038(F0|N<<2|H<<1|banda inalta), la prima si reset
 *                                  si power on, ca enigma2 la acordare (enigma2 a taiat tensiunea cand a inchis
 *                                  frontend-ul, iar comutatorul ramas fara curent porneste pe A)
 *   --diseqc-octet X               in loc de --diseqc-port: octetul comenzii (240..255), trimis asa cum e
 *   --toneburst A|B                mini DiSEqC dupa comanda (sau singur, la un comutator toneburst)
 *   --diseqc-necomis X             DiSEqC 1.1: comanda necomisa e01039XX (240..255 = intrarile 1..16), trimisa
 *                                  dupa (sau inaintea) comenzii comise, ca enigma2 (lib/dvb/sec.cpp)
 *   --diseqc-ordine O              ordinea din setarile LNB-ului: ct (implicit), tc, cut, tcu, uct, tuc
 *                                  (t = toneburst, c = comisa, u = necomisa; ca commandOrder din NimManager)
 *   --diseqc-repetari N            0..3: comenzile se trimit de 2^N ori (repetarile cu e1 in loc de e0), ca enigma2
 *   --diseqc-secventa-dubla        toata secventa (toneburst si comenzi) se trimite de doua ori
 *   --diseqc-pauza-<nume> MS       pauza config.sec, 0..9999 ms: intre-comenzi, dupa-comanda, dupa-toneburst,
 *                                 inainte-secventa, dupa-tensiune, dupa-alimentare, dupa-reset, dupa-pornire,
 *                                 dupa-ton-oprit, dupa-ton. Lipsa pastreaza pauzele de pana acum.
 *                                  (comutarea merge pe calea „hife”; pe calea bibliotecii se spune numai in JURNAL)
 *   --lib CALE                     alta cale pentru biblioteca platformei
 *   --cunoscut F_KHZ,RATA_KSYM,POL[,SIS,MOD,FEC[,ROLLOFF,PILOT]]
 *                                  numai pe calea "pasi": un transponder cunoscut al satelitului (frecventa reala, rata,
 *                                  polarizarea), incercat intai, la frecventa si rata lui; se pot da mai multe. Optional,
 *                                  parametrii din catalog in codurile enigma2 (sistemul 0 S / 1 S2, modulatia, FEC-ul,
 *                                  roll-off-ul, pilotul; -1 = nestiut): acordarea lor intai cu ei, ca enigma2, apoi automat
 *   --rate R1,R2,...               numai pe calea "pasi": ratele incercate din pas in pas, in kSym/s, in ordinea data
 *                                  (implicit 27000,21800,29200: fiecare prinde rate de la ea pana la ~3% peste)
 *   --pasi-ms MS                   numai pe calea "pasi": cat se asteapta blocarea unei acordari, fix (fara el: dupa
 *                                  tuner, vezi ASTEPTARE_TUNER, si dupa blocarile masurate in cautare)
 *   --masoara F_KHZ,RATA_KSYM,POL  numai pe calea "pasi", NU cauta: pe un transponder stiut masoara cum se blocheaza
 *                                  tunerul (timpul, cat de departe de rata si de frecventa mai prinde, ce citeste
 *                                  driverul dupa blocare, daca primeste o acordare oarba); randuri "JURNAL masoara ..."
 *   --pasi                         calea "pasi" si cand placa are alta cale (pentru masuratori)
 *   --fara-driver                  pe calea "pasi", fara cautarea oarba a driverului (vezi PASI_DRIVER_PAS_KHZ)
 *   --sonda                        NU porneste nimic: verifica placa, biblioteca si simbolurile, tuner_used si cine tine
 *                                  frontend-ul; scrie PROFIL si SONDA. Nu deschide tunerul. Pe o placa „hife”: numai
 *                                  dispozitivul, numele tunerului din /proc/bus/nim_sockets si cine tine frontend-ul.
 *                                  Fara biblioteca si fara /dev/hife, cu frontend de satelit: "SONDA 0 pasi".
 *   --versiune
 *
 * IESIRE: 0 = GATA/OPRIT/SONDA, 1 = eroare la pornire, 2 = argument gresit, 3 = oprit de paznicul de timp.
 */
#define _GNU_SOURCE
#include <ctype.h>
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <linux/dvb/frontend.h>
#include <time.h>
#include <unistd.h>

#ifndef HDS_BLINDSCAN_VERSIUNE
#define HDS_BLINDSCAN_VERSIUNE "0.0.0"
#endif

#define IF_MIN_KHZ 950000u
#define IF_MAX_KHZ 2150000u
#define MAX_TRECERI 64
#define MAX_GASITE 1024
#define SUPRAPUNERE_KHZ 8000u      /* feliile vecine se suprapun, ca un transponder de la margine sa nu cada */
#define FELIE_MIN_KHZ 20000u

#ifndef PROC_TUNER
#define PROC_TUNER "/proc/msp/tuner"
#endif
#ifndef TUNER_USED
#define TUNER_USED "/proc/stb/parameters/tuner_used"
#endif
#ifndef ZAVOR_PROCES
#define ZAVOR_PROCES "/tmp/hds-blindscan.lock"
#endif
#ifndef NIM_SOCKETS
#define NIM_SOCKETS "/proc/bus/nim_sockets"
#endif
#ifndef TUNERE_USB
#define TUNERE_USB "/tmp/hds_tunere_usb"
#endif
/* Calea /dev/hife (SF8008) e scrisa dupa interfata driverului citita din binare; pornita pentru toti (o functie din
 * imagine nu se ascunde in spatele unui semn: oamenii o probeaza si vedem daca merge). */

/* ---------------------------------------------------------------- structurile cerute de biblioteca */
/* Parametrul cautarii (7 cuvinte). Biblioteca citeste polarizarea, tonul, banda IF si raportul. */
typedef struct {
	uint32_t mod;          /* +0  1 = banda data de noi */
	uint32_t polarizare;   /* +4  0 H, 1 V, 2 L, 3 R */
	uint32_t ton22k;       /* +8  0 oprit, 1 pornit */
	uint32_t if_start_khz; /* +12 */
	uint32_t if_stop_khz;  /* +16 */
	void    *comutator;    /* +20 functie optionala de comutare; NULL = nu e */
	void   (*raport)(uint32_t tuner, uint32_t eveniment, void *notificare); /* +24 */
} ParamCautare;

/* Ce primeste raportul la evenimentul 2: un transponder (16 o). */
typedef struct {
	uint32_t frecventa_khz; /* frecventa reala pe satelit (biblioteca socoteste LO-ul din configurarea LNB) */
	uint32_t rata_baud;
	uint32_t polarizare;
	uint8_t  calitate;
	uint8_t  rezervat[3];
} TpGasit;

/* Atributele tunerului (32 o), aceleasi ca la pornirea receptorului. */
typedef struct {
	uint32_t semnal;      /* 2 = satelit */
	uint32_t tip_tuner;
	uint32_t adr_tuner;
	uint32_t tip_demod;
	uint32_t adr_demod;
	uint32_t iesire_ts;
	uint8_t  canal_i2c;
	uint8_t  rezervat[3];
	uint32_t gpio_reset;
} AtributTuner;

/* Atributele de satelit (40 o), aceleasi ca la pornirea receptorului. */
typedef struct {
	uint32_t ceas_demod_khz;
	uint16_t filtru_max_mhz;
	uint16_t ceas_i2c_khz;
	uint32_t c8, c12, c16, c20, c24, c28;
	uint32_t c32;
	uint16_t c36, c38;
} AtributSat;

/* Configurarea LNB-ului (32 o). */
typedef struct {
	uint32_t tip;        /* 0 un oscilator, 1 doua (universal) */
	uint32_t lo_jos_mhz;
	uint32_t lo_sus_mhz;
	uint32_t lo_trei_mhz;
	uint32_t banda;      /* 0 C, 1 Ku */
	uint8_t  scr;
	uint8_t  rezervat[3];
	uint32_t scr_if_mhz;
	uint32_t pozitie;
} ConfigLnb;

#if defined(__arm__)
typedef char verifica_param[sizeof(ParamCautare) == 28 ? 1 : -1];
#endif
typedef char verifica_tp[sizeof(TpGasit) == 16 ? 1 : -1];
typedef char verifica_atr[sizeof(AtributTuner) == 32 ? 1 : -1];
typedef char verifica_sat[sizeof(AtributSat) == 40 ? 1 : -1];
typedef char verifica_lnb[sizeof(ConfigLnb) == 32 ? 1 : -1];

/* Profilurile cunoscute: ce arata /proc/msp/tuner pentru port -> valorile de pornire din tabela platformei.
 * Numai combinatii unice in tabela; orice alta placa e refuzata. */
typedef struct {
	uint32_t port, i2c, adr_demod, adr_tuner;
	const char *nume_tuner;
	uint32_t tip_tuner, tip_demod, iesire_ts, gpio_reset;
} Profil;

static const Profil PROFILURI[] = {
	{ 0, 2, 0xc8, 0xc4, "AV2018", 0x1d, 0x11c, 3, 0x22 },  /* tunerul de satelit al placii u57/u571 */
	{ 1, 1, 0xc8, 0xc4, "AV2018", 0x1d, 0x11c, 3, 0x1d },  /* al doilea tuner de satelit, varianta cu doua */
};

/* Semnaturile functiilor folosite (rezolvate cu dlsym). */
typedef int (*fn_v)(void);
typedef int (*fn_u)(uint32_t);
typedef int (*fn_up)(uint32_t, const void *);
typedef int (*fn_uu)(uint32_t, uint32_t);
typedef void (*fn_proc)(uint32_t, const ParamCautare *);

static struct {
	void *lib;
	fn_v init, deinit;
	fn_u open, close;
	fn_up setattr, setsatattr, setlnbconfig;
	fn_uu setlnbpower;
	fn_proc cautare;
} B;

static volatile sig_atomic_t cerere_oprire = 0;
static volatile sig_atomic_t lucru_terminat = 0;

/* ---------------------------------------------------------------- iesirea */
static pthread_mutex_t m_iesire = PTHREAD_MUTEX_INITIALIZER;

static void linie(const char *fmt, ...) {
	va_list ap;
	pthread_mutex_lock(&m_iesire);
	va_start(ap, fmt);
	vprintf(fmt, ap);
	va_end(ap);
	putchar('\n');
	if (fflush(stdout) || ferror(stdout)) cerere_oprire = 1;   /* cititorul a plecat: oprim curat */
	pthread_mutex_unlock(&m_iesire);
}

static uint64_t ms_acum(void) {
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return (uint64_t)t.tv_sec * 1000u + (uint64_t)t.tv_nsec / 1000000u;
}

static int numar(const char *s, long *v) {
	if (!s || !*s) return -1;
	char *cap = NULL;
	errno = 0;
	long x = strtol(s, &cap, 0);
	if (errno || cap == s || *cap) return -1;
	*v = x;
	return 0;
}

/* ---------------------------------------------------------------- placa */
typedef struct {
	long port, i2c, adr_demod, adr_tuner;
	char nume_tuner[48];
	int gasit;
} RandProc;

/* Randul portului din /proc/msp/tuner: "N: stare i2c semnal frecventa rata qam <demod...> 0xDD <tuner...> 0xTT".
 * Numele demodului si al tunerului pot avea spatii; tunerul e intre cele doua adrese hexa. */
static int citeste_proc_tuner(long port, RandProc *r) {
	memset(r, 0, sizeof *r);
	FILE *f = fopen(PROC_TUNER, "r");
	if (!f) return -1;
	char buf[512];
	while (fgets(buf, sizeof buf, f)) {
		char *tok[32];
		int n = 0;
		for (char *p = strtok(buf, " \t\r\n"); p && n < 32; p = strtok(NULL, " \t\r\n")) tok[n++] = p;
		if (n < 10) continue;
		size_t l = strlen(tok[0]);
		if (l < 2 || tok[0][l - 1] != ':') continue;
		tok[0][l - 1] = '\0';
		long p0;
		if (numar(tok[0], &p0) || p0 != port) continue;
		int h1 = -1, h2 = -1;
		for (int i = 7; i < n; i++) {
			if (!strncmp(tok[i], "0x", 2) || !strncmp(tok[i], "0X", 2)) { if (h1 < 0) h1 = i; else h2 = i; }
		}
		if (h1 < 0 || h2 < 0 || h2 <= h1 + 1) continue;
		if (numar(tok[2], &r->i2c) || numar(tok[h1], &r->adr_demod) || numar(tok[h2], &r->adr_tuner)) continue;
		r->nume_tuner[0] = '\0';
		for (int i = h1 + 1; i < h2; i++) {
			if (r->nume_tuner[0]) strncat(r->nume_tuner, "_", sizeof r->nume_tuner - strlen(r->nume_tuner) - 1);
			strncat(r->nume_tuner, tok[i], sizeof r->nume_tuner - strlen(r->nume_tuner) - 1);
		}
		r->port = port;
		r->gasit = 1;
		break;
	}
	fclose(f);
	return r->gasit ? 0 : -1;
}

static const Profil *profil_placa(long port, RandProc *r) {
	if (citeste_proc_tuner(port, r)) return NULL;
	for (size_t i = 0; i < sizeof PROFILURI / sizeof PROFILURI[0]; i++) {
		const Profil *p = &PROFILURI[i];
		if ((long)p->port == port && (long)p->i2c == r->i2c && (long)p->adr_demod == r->adr_demod &&
		    (long)p->adr_tuner == r->adr_tuner && !strcmp(p->nume_tuner, r->nume_tuner))
			return p;
	}
	return NULL;
}

/* Keep the NIM slot for SEC and chipset selection. The DVB device can have
 * another number, and vtuner maps its virtual frontend to a separate adapter. */
static char cale_frontend[64];
static char shared_input[64];

static int alege_frontend(long slot) {
	shared_input[0] = 0;
	long cur = -1, fe = -1;
	char buf[512];
	FILE *f = fopen(NIM_SOCKETS, "r");
	if (f) {
		while (fgets(buf, sizeof buf, f)) {
			long x;
			if (sscanf(buf, " NIM Socket %ld:", &x) == 1) cur = x;
			else if (cur == slot && sscanf(buf, " Frontend_Device: %ld", &x) == 1) {
				fe = x;
				break;
			}
		}
		fclose(f);
	}
	if (fe > 255) return -1;
	/* On legacy internal boards without Frontend_Device the slot is the
	 * fallback. It must never serve as a key into another tuner's USB map. */
	snprintf(cale_frontend, sizeof cale_frontend, "/dev/dvb/adapter0/frontend%ld", fe < 0 ? slot : fe);
	if (fe < 0) return 0;

	/* hdsvtuner::scrieLista writes virtual id, USB path, name and systems.
	 * Only accept a canonical DVB node, never an arbitrary path from /tmp. */
	f = fopen(TUNERE_USB, "r");
	if (!f) return 0;
	int usb = 0;
	while (fgets(buf, sizeof buf, f)) {
		char *path = strchr(buf, '\t');
		if (!path) continue;
		*path++ = 0;
		long id;
		if (numar(buf, &id) || id != fe) continue;
		char *end = strchr(path, '\t');
		unsigned adapter, index;
		if (usb || !end || sscanf(path, "/dev/dvb/adapter%3u/frontend%3u", &adapter, &index) != 2 ||
		    !adapter || adapter > 255 || index > 255) { usb = -1; break; }
		*end = 0;
		snprintf(cale_frontend, sizeof cale_frontend, "/dev/dvb/adapter%u/frontend%u", adapter, index);
		if (strcmp(path, cale_frontend)) { usb = -1; break; }
		/* The optional fifth field identifies the other input of the same
		 * demodulator. Satellite scans use it even if vtuner reports DVB-T2. */
		char *name_end = strchr(end + 1, '\t');
		char *sat = name_end ? strchr(name_end + 1, '\t') : NULL;
		if (sat) {
			*sat++ = 0;
			sat[strcspn(sat, "\r\n")] = 0;
			char *state = NULL;
			int dvbs2 = 0;
			for (char *s = strtok_r(name_end + 1, ",", &state); s; s = strtok_r(NULL, ",", &state))
				if (!strcmp(s, "DVB-S2")) dvbs2 = 1;
			snprintf(shared_input, sizeof shared_input, "/dev/dvb/adapter%u/frontend0", adapter);
			snprintf(cale_frontend, sizeof cale_frontend, "/dev/dvb/adapter%u/frontend1", adapter);
			if (index || !dvbs2 || strcmp(sat, cale_frontend)) { usb = -1; break; }
		}
		usb = 1;
	}
	fclose(f);
	return usb;
}

/* Return the first process holding the actual tuner, or zero. */
static int cine_tine_frontend(void) {
	DIR *proc = opendir("/proc");
	if (!proc) return 0;
	struct dirent *d;
	int gasit = 0;
	char cale[300], leg[400], tinta[256];
	while (!gasit && (d = readdir(proc))) {
		const char *c = d->d_name;
		if (!*c) continue;
		int cifre = 1;
		for (; *c; c++) if (!isdigit((unsigned char)*c)) { cifre = 0; break; }
		if (!cifre || atoi(d->d_name) == (int)getpid()) continue;
		snprintf(cale, sizeof cale, "/proc/%.64s/fd", d->d_name);
		DIR *fd = opendir(cale);
		if (!fd) continue;
		struct dirent *e;
		while ((e = readdir(fd))) {
			snprintf(leg, sizeof leg, "%.300s/%.64s", cale, e->d_name);
			ssize_t n = readlink(leg, tinta, sizeof tinta - 1);
			if (n <= 0) continue;
			tinta[n] = '\0';
			if (!strcmp(tinta, cale_frontend) || (shared_input[0] && !strcmp(tinta, shared_input))) {
				gasit = atoi(d->d_name);
				break;
			}
		}
		closedir(fd);
	}
	closedir(proc);
	return gasit;
}

static int citeste_tuner_used(void) {
	FILE *f = fopen(TUNER_USED, "r");
	if (!f) return -1;
	int v = -1;
	if (fscanf(f, "%d", &v) != 1) v = -1;
	fclose(f);
	return v;
}

static int scrie_tuner_used(int v) {
	int fd = open(TUNER_USED, O_WRONLY);
	if (fd < 0) return -1;
	char b[2] = { (char)('0' + (v ? 1 : 0)), '\n' };
	ssize_t n = write(fd, b, 2);
	close(fd);
	return n == 2 ? 0 : -1;
}

/* ---------------------------------------------------------------- biblioteca */
/* libhi_msp nu are scrise bibliotecile de care depinde: simbolurile din libm, libhi_common si libjpeg trebuie sa fie
 * deja incarcate global (in showiframe sunt, fiind legat de ele). Le incarcam noi intai; ce lipseste se vede la
 * libhi_msp, in randul JURNAL dlopen. */
static const char *DEPENDINTE[] = { "libm.so.6", "libhi_common.so", "libjpeg.so.62" };

static int incarca_biblioteca(const char *cale) {
	for (size_t i = 0; i < sizeof DEPENDINTE / sizeof DEPENDINTE[0]; i++)
		dlopen(DEPENDINTE[i], RTLD_NOW | RTLD_GLOBAL);   /* raman incarcate pana la iesire */
	const char *cai[] = { cale, "libhi_msp.so", "libhi_msp.so.0.0", "/usr/lib/libhi_msp.so" };
	const char *ultima_eroare = NULL;
	for (int i = 0; i < 4 && !B.lib; i++) {
		if (!cai[i]) continue;
		B.lib = dlopen(cai[i], RTLD_NOW | RTLD_GLOBAL);
		if (!B.lib) ultima_eroare = dlerror();
	}
	if (!B.lib) {
		if (ultima_eroare) linie("JURNAL dlopen %s", ultima_eroare);
		return 1;
	}
	B.init         = (fn_v)dlsym(B.lib, "HI_UNF_TUNER_Init");
	B.deinit       = (fn_v)dlsym(B.lib, "HI_UNF_TUNER_DeInit");
	B.open         = (fn_u)dlsym(B.lib, "HI_UNF_TUNER_Open");
	B.close        = (fn_u)dlsym(B.lib, "HI_UNF_TUNER_Close");
	B.setattr      = (fn_up)dlsym(B.lib, "HI_UNF_TUNER_SetAttr");
	B.setsatattr   = (fn_up)dlsym(B.lib, "HI_UNF_TUNER_SetSatAttr");
	B.setlnbconfig = (fn_up)dlsym(B.lib, "HI_UNF_TUNER_SetLNBConfig");
	B.setlnbpower  = (fn_uu)dlsym(B.lib, "HI_UNF_TUNER_SetLNBPower");
	B.cautare      = (fn_proc)dlsym(B.lib, "TUNER_BlindScanProcess");
	if (!B.init || !B.deinit || !B.open || !B.close || !B.setattr || !B.setsatattr || !B.setlnbconfig ||
	    !B.setlnbpower || !B.cautare)
		return 2;
	return 0;
}

/* ---------------------------------------------------------------- trecerile si rezultatele */
typedef struct {
	uint32_t polarizare, ton22k, if_start, if_stop;
	char eticheta;
} Trecere;

static Trecere treceri[MAX_TRECERI];
static int nr_treceri = 0;
static uint32_t lo_jos_mhz = 9750, lo_sus_mhz = 10600;
static int lo_polarizare = 0; /* explicit: jos = V, sus = H, independent de ton */
static uint32_t real_din_if(uint32_t if_khz, const Trecere *t);
static uint32_t felie_khz = 150000;
/* --rata-min: cea mai mica rata ceruta de om pe calea hife, in kSym/s; 0 = podeaua de pana acum (1000 kSym/s) */
static uint32_t rata_min_ceruta_ksym = 0;
static uint32_t rata_max_ceruta_ksym = 70000;
static int rata_max_explicit, limite_rf;
static uint32_t pas_cerut_khz = 0;
static long port_tuner = 0;
static const Profil *placa_aleasa = NULL;
/* comutatorul satelitului cautat (--diseqc-port, --diseqc-octet, --toneburst); -1 = nimic de trimis */
static int diseqc_port = -1;       /* 0..3 = A..D: comanda DiSEqC 1.0 „committed” AA, AB, BA, BB */
static int diseqc_octet = -1;      /* 0xF0..0xFF: octetul comenzii scris de om, trimis asa cum e */
static int toneburst = -1;         /* 0 = A, 1 = B (mini DiSEqC) */
/* DiSEqC 1.1 si ordinea (--diseqc-necomis, --diseqc-ordine, --diseqc-repetari, --diseqc-secventa-dubla) */
static int diseqc_necomis = -1;    /* 0xF0..0xFF: comanda necomisa (E0 10 39 XX); -1 = nimic */
static int diseqc_ordine = 0;      /* ordinea lui enigma2: 0 ct, 1 tc, 2 cut, 3 tcu, 4 uct, 5 tuc */
static int diseqc_repetari = 0;    /* 0..3 repetari ale comenzilor */
static int diseqc_secventa_dubla = 0; /* 1 = toata secventa de doua ori */
/* Defaults of this utility; order matches the CLI table in argument_diseqc. */
static long diseqc_pauze[] = { 120, 50, 50, 70, 20, 200, 50, 150, 0, 150 };

static struct {
	uint32_t frecventa_khz, rata_ksym, polarizare;
	uint32_t fereastra;             /* numai AVL62X1: ultima fereastra in care a fost vazut */
	uint16_t snr;                   /* numai pe pasi: SNR-ul blocarii (FE_READ_SNR), pentru scurgerea pe cealalta polarizare */
	uint8_t lista;                  /* numai pe pasi: cunoscuta din catalog, pe polarizarea ei */
	uint32_t driver_centru_if, driver_distanta; /* numai citiri sr0: felia cea mai apropiata */
} gasite[MAX_GASITE];
static int nr_gasite = 0;
static int cod_lucru = 0;          /* 0 bine, altceva = eroare de pornire (deja scrisa) */
static int oprit_de_paznic = 0;

/* progresul pe toata cautarea */
static uint64_t khz_total = 0, khz_facuti = 0;
static uint32_t khz_felie = 0;
static int ultimul_procent = -1;
static uint32_t stare_felie = 0;
static int trecere_curenta = 0;

static int e_dublura_filtrata(uint32_t f, uint32_t rata_ksym, uint32_t pol, int fara_driver) {
	for (int i = 0; i < nr_gasite; i++) {
		if (gasite[i].polarizare != pol) continue;
		if (fara_driver && gasite[i].driver_centru_if) continue;
		uint32_t r = gasite[i].rata_ksym < rata_ksym ? gasite[i].rata_ksym : rata_ksym;
		uint32_t dr = gasite[i].rata_ksym > rata_ksym ? gasite[i].rata_ksym - rata_ksym : rata_ksym - gasite[i].rata_ksym;
		if (dr > (r / 10u > 100u ? r / 10u : 100u)) continue;
		uint32_t tol = r / 4 > 1000 ? r / 4 : 1000;   /* kHz: un sfert din rata, cel putin 1 MHz */
		/* Vecinele inguste nu se unesc la rezolutia de 1 MHz a driverului. */
		if (r < 4000u) tol = r / 2u > 50u ? r / 2u : 50u;
		uint32_t d = gasite[i].frecventa_khz > f ? gasite[i].frecventa_khz - f : f - gasite[i].frecventa_khz;
		if (d <= tol) return 1;
	}
	return 0;
}

static int e_dublura(uint32_t f, uint32_t rata_ksym, uint32_t pol) {
	return e_dublura_filtrata(f, rata_ksym, pol, 0);
}

static uint32_t lo_trecere_mhz(const Trecere *t) {
	if (lo_polarizare) return (t->polarizare & 1u) ? lo_jos_mhz : lo_sus_mhz;
	if (lo_jos_mhz == lo_sus_mhz) return lo_jos_mhz;
	return t->ton22k ? lo_sus_mhz : lo_jos_mhz;
}

static uint32_t pas_felie(const Trecere *t) {
	uint32_t latime = t->if_stop - t->if_start;
	if (pas_cerut_khz) return pas_cerut_khz < latime ? pas_cerut_khz : latime;
	if (!felie_khz || felie_khz >= latime) return latime;
	return felie_khz < FELIE_MIN_KHZ ? FELIE_MIN_KHZ : felie_khz;
}

static void scrie_progres(uint32_t procent_felie) {
	if (!khz_total) return;
	uint64_t facut = khz_facuti + (uint64_t)khz_felie * (procent_felie > 100 ? 100 : procent_felie) / 100u;
	int p = (int)(facut * 100u / khz_total);
	if (p > 100) p = 100;
	if (p != ultimul_procent) {
		ultimul_procent = p;
		linie("PROGRES %d %d", p, nr_gasite);
	}
}

/* Raportul chemat de biblioteca din firul de lucru. notificare = pointer la pointerul datelor evenimentului:
 * 0 = starea (u32: 1 in curs, 2 gata, 3 oprita, 4 cadere), 1 = progresul feliei (u16, procent), 2 = transponder. */
static void raport(uint32_t tuner, uint32_t eveniment, void *notificare) {
	(void)tuner;
	void *date = notificare ? *(void **)notificare : NULL;
	if (!date) return;
	if (eveniment == 0) {
		stare_felie = *(const uint32_t *)date;
	} else if (eveniment == 1) {
		scrie_progres(*(const uint16_t *)date);
	} else if (eveniment == 2) {
		const TpGasit *t = (const TpGasit *)date;
		const uint8_t *o = (const uint8_t *)date;
		/* cei 16 octeti asa cum vin: daca sistemul (S/S2) sau modulatia stau in octetii de dupa calitate */
		linie("JURNAL tp-brut %02x%02x%02x%02x %02x%02x%02x%02x %02x%02x%02x%02x %02x%02x%02x%02x",
		      o[0], o[1], o[2], o[3], o[4], o[5], o[6], o[7], o[8], o[9], o[10], o[11], o[12], o[13], o[14], o[15]);
		uint32_t f = t->frecventa_khz, rata = t->rata_baud / 1000u, pol = t->polarizare;
		if (lo_polarizare == 1 && pol != treceri[trecere_curenta].polarizare) return;
		if (lo_polarizare == 2 && (pol & 1u) != (treceri[trecere_curenta].polarizare & 1u)) return;
		if (f < 1000000u || f > 30000000u || rata < (rata_min_ceruta_ksym ? rata_min_ceruta_ksym : 500u) || rata > rata_max_ceruta_ksym || pol > 3) {
			linie("JURNAL tp-respins %u %u %u", f, t->rata_baud, pol);
			return;
		}
		if (treceri[trecere_curenta].polarizare >= 2u && pol < 2u) pol += 2u;   /* trecerea L/R: eticheta ei */
		if (e_dublura(f, rata, pol) || nr_gasite >= MAX_GASITE) return;
		gasite[nr_gasite].frecventa_khz = f;
		gasite[nr_gasite].rata_ksym = rata;
		gasite[nr_gasite].polarizare = pol;
		nr_gasite++;
		uint32_t lo = lo_trecere_mhz(&treceri[trecere_curenta]) * 1000u;
		uint32_t fi = lo < 7500000u ? (lo > f ? lo - f : 0) : (f > lo ? f - lo : 0);
		linie("TP %u %u -1 %c %u %u", f, rata, "HVLR"[pol], fi, (unsigned)t->calitate);
	}
}

/* Firul de lucru: toata partea de placa. Semnalele sunt blocate aici (ioctl-urile bibliotecii nu sunt intrerupte);
 * firul principal le primeste si cere oprirea, care se face intre felii. */
static void *lucru(void *arg) {
	(void)arg;
	int cod;
	AtributTuner a;
	AtributSat s;
	ConfigLnb l;
	uint64_t t0;
	/* driverul DVB nu mai citeste demodulatorul inainte ca noi sa-l resetam (fara trafic I2C in paralel) */
	if (scrie_tuner_used(1)) { linie("EROARE 1 tuner-used"); cod_lucru = 1; goto gata; }
	if ((cod = B.init()) != 0) { linie("EROARE %d init", cod); cod_lucru = 1; goto liber; }
	if ((cod = B.open((uint32_t)port_tuner)) != 0) { linie("EROARE %d deschidere", cod); cod_lucru = 1; goto deinit; }

	memset(&a, 0, sizeof a);
	a.semnal = 2;
	a.tip_tuner = placa_aleasa->tip_tuner;
	a.adr_tuner = placa_aleasa->adr_tuner;
	a.tip_demod = placa_aleasa->tip_demod;
	a.adr_demod = placa_aleasa->adr_demod;
	a.iesire_ts = placa_aleasa->iesire_ts;
	a.canal_i2c = (uint8_t)placa_aleasa->i2c;
	a.gpio_reset = placa_aleasa->gpio_reset;
	t0 = ms_acum();
	if ((cod = B.setattr((uint32_t)port_tuner, &a)) != 0) { linie("EROARE %d atribute", cod); cod_lucru = 1; goto inchide; }

	memset(&s, 0, sizeof s);
	s.ceas_demod_khz = 24000;
	s.filtru_max_mhz = 40;
	s.ceas_i2c_khz = 400;
	s.c32 = 1;
	if ((cod = B.setsatattr((uint32_t)port_tuner, &s)) != 0) { linie("EROARE %d atribute-satelit", cod); cod_lucru = 1; goto inchide; }

	memset(&l, 0, sizeof l);
	l.tip = lo_jos_mhz == lo_sus_mhz ? 0 : 1;
	l.lo_jos_mhz = lo_jos_mhz;
	l.lo_sus_mhz = lo_sus_mhz;
	l.banda = lo_jos_mhz < 7500 ? 0 : 1;
	if ((cod = B.setlnbconfig((uint32_t)port_tuner, &l)) != 0) { linie("EROARE %d lnb", cod); cod_lucru = 1; goto inchide; }
	if ((cod = B.setlnbpower((uint32_t)port_tuner, 1)) != 0) { linie("EROARE %d alimentare-lnb", cod); cod_lucru = 1; goto inchide; }
	linie("JURNAL pornire-tuner-ms %llu", (unsigned long long)(ms_acum() - t0));
	/* pe calea bibliotecii (V20/V30/V40) comutatorul nu e inca pus: biblioteca are campul `comutator`, dar forma functiei
	 * nu o stim; se spune in jurnal, ca sa se vada de ce o cautare cu comutator ramane pe portul A */
	if (diseqc_port >= 0 || diseqc_octet >= 0 || diseqc_necomis >= 0 || toneburst >= 0)
		linie("JURNAL diseqc nesuportat-biblioteca");

	linie("PORNIT %d %llu", nr_treceri, (unsigned long long)khz_total);
	for (int i = 0; i < nr_treceri && !cerere_oprire; i++) {
		Trecere *t = &treceri[i];
		trecere_curenta = i;
		if (lo_polarizare) {
			/* Biblioteca raporteaza RF: ambele campuri primesc LOF-ul trecerii, fara selectia ei dupa ton. */
			l.tip = 0;
			l.lo_jos_mhz = l.lo_sus_mhz = lo_trecere_mhz(t);
			l.banda = l.lo_jos_mhz < 7500 ? 0 : 1;
			if ((cod = B.setlnbconfig((uint32_t)port_tuner, &l)) != 0) { linie("EROARE %d lnb", cod); cod_lucru = 1; goto inchide; }
		}
		linie("TRECERE %d %c %u %u %u", i + 1, t->eticheta, t->ton22k, t->if_start, t->if_stop);
		uint64_t tt = ms_acum();
		uint32_t pas = pas_felie(t);
		for (uint32_t a0 = t->if_start; a0 < t->if_stop && !cerere_oprire; a0 += pas) {
			linie("FRECVENTA %u", real_din_if(a0, t));
			uint32_t a1 = a0 + pas + SUPRAPUNERE_KHZ;
			if (a1 > t->if_stop || t->if_stop - a1 < FELIE_MIN_KHZ) a1 = t->if_stop;
			ParamCautare p;
			memset(&p, 0, sizeof p);
			p.mod = 1;
			/* BSC0512A: biblioteca primeste perechea de aceeasi tensiune (L = H, R = V); 2/3 nu i-au fost date niciodata, iar
			 * eticheta L/R se pune la loc in raport() */
			p.polarizare = t->polarizare & 1u;
			p.ton22k = t->ton22k;
			p.if_start_khz = a0;
			p.if_stop_khz = a1;
			p.raport = raport;
			khz_felie = a1 - a0 > pas ? pas : a1 - a0;
			stare_felie = 0;
			uint64_t tf = ms_acum();
			B.cautare((uint32_t)port_tuner, &p);
			linie("JURNAL felie %u %u stare %u ms %llu", a0, a1, stare_felie, (unsigned long long)(ms_acum() - tf));
			khz_facuti += khz_felie;
			khz_felie = 0;
			scrie_progres(0);
			if (a1 >= t->if_stop) break;
		}
		linie("JURNAL trecere %d ms %llu gasite %d", i + 1, (unsigned long long)(ms_acum() - tt), nr_gasite);
	}
	if (!cerere_oprire) { khz_facuti = khz_total; scrie_progres(0); }

inchide:
	B.close((uint32_t)port_tuner);
deinit:
	B.deinit();
liber:
	scrie_tuner_used(0);
gata:
	lucru_terminat = 1;
	return NULL;
}

/* ---------------------------------------------------------------- calea „hife” (SF8008, NEPROBATA pe aparat)
 * Pe placile Octagon SF8008 driverul platformei (hi-dvb.ko) are propriile drivere de demodulator (Si2166, AVL62X1) si
 * cautarea oarba facuta de un fir in nucleu, pornita prin dispozitivul /dev/hife. Interfata, aflata din binarele
 * livrate (hi_fe_ioctl in hi-dvb.ko, unealta producatorului care il foloseste):
 *   0x40046f67  alege frontend-ul (int)
 *   0xc0146f65  porneste cautarea pe banda IF data (MHz) si ratele date (kSym/s la Si2166 si AVL62X1); toti parametrii
 *               0 = anuleaza
 *   0x6f66      fara tampon: numarul gasit cand e gata, -1 cat lucreaza; cu tampon: lista (frecventa IF in MHz,
 *               rata in kSym/s, apoi FEC, inversia, sistemul, modulatia, rolloff-ul si pilotul)
 * Tensiunea si tonul LNB-ului nu trec prin /dev/hife: le punem noi pe frontend-ul DVB al aceluiasi tuner. */
#define HIFE "/dev/hife"
#define HIFE_ALEGE    0x40046f67u
#define HIFE_PORNESTE 0xc0146f65u
#define HIFE_CITESTE  0x6f66u
#define HIFE_RATA_MIN 1000000u
#define HIFE_RATA_MAX 45000000u
#define HIFE_FELIE_MS_MAX 180000u
/* podeaua folosita, in kSym/s: HIFE_RATA_MIN, sau mai jos cu --rata-min, dar niciodata sub minimul declarat de driverul
 * tunerului (FE_GET_INFO, symbol_rate_min; pe SF8008 Si2166D: 100000 Sym/s, citit pe aparat 15.11.2026) */
static uint32_t hife_rata_jos_ksym = HIFE_RATA_MIN / 1000u;

typedef struct {
	uint32_t frecventa_start_mhz, frecventa_stop_mhz, rata_min, rata_max, numar;
} HifeParam;

typedef struct {
	uint32_t frecventa_mhz, rata_ksym, fec, inversiune, sistem, modulatie, rolloff, pilot;
} HifeTp;

typedef char verifica_hife_param[sizeof(HifeParam) == 20 ? 1 : -1];
typedef char verifica_hife_tp[sizeof(HifeTp) == 32 ? 1 : -1];

static int mod_hife = 0;
static char nume_nim[48];

/* /proc/bus/nim_sockets: numele tunerului de pe socketul cerut (de pilda „Si2166D”), 0 daca e gasit */
static int citeste_nim(long port, char *nume, size_t n) {
	FILE *f = fopen(NIM_SOCKETS, "r");
	if (!f) return -1;
	char buf[256];
	long cur = -1;
	int gasit = -1;
	while (fgets(buf, sizeof buf, f)) {
		long x;
		if (sscanf(buf, "NIM Socket %ld:", &x) == 1) { cur = x; continue; }
		const char *p = strstr(buf, "Name:");
		if (cur == port && p) {
			p += 5;
			while (*p == ' ' || *p == '\t') p++;
			snprintf(nume, n, "%s", p);
			nume[strcspn(nume, "\r\n")] = '\0';
			gasit = 0;
			break;
		}
	}
	fclose(f);
	return gasit;
}

/* placa cu /dev/hife si un demodulator cu cautare oarba in driver */
static int placa_hife(long port) {
	if (access(HIFE, R_OK | W_OK)) return 0;
	if (citeste_nim(port, nume_nim, sizeof nume_nim)) return 0;
	return strstr(nume_nim, "Si2166") != NULL || strstr(nume_nim, "AVL62X1") != NULL;
}

/* AVL62X1 (Octagon SF8008 Supreme si alte placi cu hi-dvb.ko). Citit in codul driverului livrat pe receptor
 * (avl62x1_set_blindscan, avl62x1_blindscan_thread, AVL62X1_BlindScan_Start):
 *   - firul asteapta intai 2000 ms, apoi cauta o fereastra in jurul frecventei de START, cu filtrul tunerului la maximum
 *     (+-40 MHz, deci 80 MHz); cipul spune cat sa sara, iar firul reia pana la STOP. O singura fereastra pe pornire se
 *     cere cu stop = centru + pasul nostru;
 *   - rata minima ajunge in cip trunchiata la 16 biti si citita ca kSym/s: data in Sym/s, 1000000 devenea 16960 kSym/s.
 *     Unealta producatorului da tot kSym/s;
 *   - firul nu schimba tonul, tensiunea sau comutatorul (un enigma2 care tine frontend-ul deschis reacordeaza insa in
 *     timpul cautarii: ton oprit, reset DiSEqC). Retrimitem oricum LNB-ul dupa fiecare pornire, in cele 2 s de asteptare ale firului (nu costa timp si nu cade peste
 *     esantionare), ca un driver de alta data sau un comutator care a pierdut comanda sa nu lase cautarea pe portul gresit;
 *   - dupa ce termina, firul sta pana i se cere oprirea (parametri 0), ca la unealta producatorului.
 * Pasul e de 36 MHz, nu 70-80: asa orice purtatoare de cel mult 44 MHz (32 MSym/s cu rolloff 0,35) incape INTREAGA
 * intr-o fereastra, oriunde ar cadea; la 70 MHz cele de la imbinare ar fi taiate de ambele ferestre. */
#define AVL_FEREASTRA_KHZ 80000u
#define AVL_PAS_KHZ       (AVL_FEREASTRA_KHZ - 44000u)
#define AVL_FIR_ASTEAPTA_MS 2000   /* asteptarea firului inainte de prima fereastra */
#define AVL_LNB_DUPA_MS   400      /* retrimiterea incepe la atat de la pornire: dupa orice ar face un alt driver la pornirea firului */
#define AVL_LNB_MS_MAX    (AVL_FIR_ASTEAPTA_MS - AVL_LNB_DUPA_MS - 300)   /* si numai daca incape sigur in asteptare */
#define AVL_FELIE_MS_MAX  120000u  /* o fereastra tine ~3 s, plus cel mult 1,5 s de confirmare pe purtatoare; peste = fara raspuns, se reia o data */
#define AVL_INCERCARI     2

static int mod_avl = 0;
static uint32_t fereastra_curenta = 0;

/* o trecere de cel mult 44 MHz (un gol, vecinatatea unui transponder cunoscut) incape intr-o fereastra, cu centrul la mijloc */
static uint32_t pas_avl(const Trecere *t) {
	uint32_t latime = t->if_stop - t->if_start;
	if (pas_cerut_khz) return pas_cerut_khz < latime ? pas_cerut_khz : latime;
	uint32_t pas = felie_khz && felie_khz < AVL_PAS_KHZ ? felie_khz : AVL_PAS_KHZ;
	if (pas == AVL_PAS_KHZ && latime <= AVL_FEREASTRA_KHZ - AVL_PAS_KHZ) return latime;
	return pas < FELIE_MIN_KHZ ? FELIE_MIN_KHZ : pas;
}

/* Ferestrele AVL62X1 se acopera pe jumatate, iar driverul rotunjeste la 1 MHz: aceeasi purtatoare, vazuta din doua
 * ferestre, poate iesi cu 1 MHz diferenta si o rata putin alta. O purtatoare stiuta se potriveste cu una singura din fereastra
 * de acum, intai cu cea de pe exact aceeasi frecventa (chemarea cu toleranta 0, inaintea listei): doua purtatoare inguste vecine
 * raman doua si cand marginea ferestrei dinainte a despartit-o pe una. */
static int e_dublura_avl(uint32_t f, uint32_t rata_ksym, uint32_t pol, uint32_t toleranta_khz) {
	for (int i = 0; i < nr_gasite; i++) {
		if (gasite[i].polarizare != pol || gasite[i].fereastra == fereastra_curenta) continue;
		uint32_t d = gasite[i].frecventa_khz > f ? gasite[i].frecventa_khz - f : f - gasite[i].frecventa_khz;
		uint32_t dr = gasite[i].rata_ksym > rata_ksym ? gasite[i].rata_ksym - rata_ksym : rata_ksym - gasite[i].rata_ksym;
		if (d > toleranta_khz || dr * 50u > gasite[i].rata_ksym) continue;
		gasite[i].fereastra = fereastra_curenta;
		return 1;
	}
	return 0;
}

static uint32_t sistem_din_linux(uint32_t s) {
	/* fe_delivery_system din Linux: SYS_DVBS 5, SYS_DVBS2 6 (sistemul nostru: 0 DVB-S, 1 DVB-S2) */
	return s == 5 ? 0u : s == 6 ? 1u : (uint32_t)-1;
}

static uint32_t frecventa_hife_khz(const HifeTp *t, const Trecere *tr) {
	uint32_t lo = lo_trecere_mhz(tr);
	return (lo < 7500 ? lo - t->frecventa_mhz : lo + t->frecventa_mhz) * 1000u;
}

static void tp_hife(const HifeTp *t, const Trecere *tr) {
	/* Respinge IF vechi sau nevalide inainte de scaderea fara semn pentru banda C. */
	if (t->frecventa_mhz < 950u || t->frecventa_mhz > 2150u ||
	    t->frecventa_mhz < tr->if_start / 1000u || t->frecventa_mhz > (tr->if_stop + 999u) / 1000u) return;
	uint32_t f = frecventa_hife_khz(t, tr), rata = t->rata_ksym, pol = tr->polarizare;
	/* ferestrele AVL62X1 vad de doua ori aceeasi purtatoare: in jurnal numai cea noua */
	int noua = !mod_avl || !(e_dublura(f, rata, pol) || e_dublura_avl(f, rata, pol, 1000u));
	if (noua)
		linie("JURNAL tp-hife %u %u %u %u %u %u %u %u", t->frecventa_mhz, t->rata_ksym, t->fec, t->inversiune, t->sistem,
		      t->modulatie, t->rolloff, t->pilot);
	/* sub jumatate din podeaua cautata e zgomot (implicit 500 kSym/s, ca pana acum) */
	if (f < 1000000u || f > 30000000u || rata < hife_rata_jos_ksym / 2u || rata > rata_max_ceruta_ksym) return;
	if (!noua || e_dublura(f, rata, pol) || nr_gasite >= MAX_GASITE) return;
	gasite[nr_gasite].frecventa_khz = f;
	gasite[nr_gasite].rata_ksym = rata;
	gasite[nr_gasite].polarizare = pol;
	gasite[nr_gasite].fereastra = fereastra_curenta;
	nr_gasite++;
	int sis = (int)sistem_din_linux(t->sistem);
	linie("TP %u %u %d %c %u 0", f, rata, sis, "HVLR"[pol], t->frecventa_mhz * 1000u);
}

static void dormi_ms(long ms) {
	struct timespec t = { ms / 1000, (ms % 1000) * 1000000L };
	while (nanosleep(&t, &t) && errno == EINTR) { }
}

/* la retrimiterea LNB-ului (AVL62X1, la fiecare fereastra) in jurnal intra numai comenzile cazute */
static int lnb_tacut = 0;

/* o comanda DiSEqC de 3 octeti (reset e00000, power on e00003) sau 4 (e01038xx); in jurnal: octetii si errno (0 = bine) */
static void trimite_diseqc(int fe, const uint8_t *m, int n) {
	if (cerere_oprire) return;
	struct dvb_diseqc_master_cmd cmd;
	memset(&cmd, 0, sizeof cmd);
	memcpy(cmd.msg, m, (size_t)n);
	cmd.msg_len = (uint8_t)n;
	int r = ioctl(fe, FE_DISEQC_SEND_MASTER_CMD, &cmd);
	char hex[16] = "";
	for (int k = 0; k < n; k++) snprintf(hex + 2 * k, sizeof hex - 2 * (size_t)k, "%02x", m[k]);
	int e = r < 0 ? errno : 0;
	if (e || !lnb_tacut) linie("JURNAL diseqc %s %d", hex, e);
}

/* Comenzile comutatorului pentru o trecere, ca enigma2 (lib/dvb/sec.cpp, ramura send_mask) cand comutatorul abia a
 * primit tensiune (toate valorile "schimbate"): toneburst intai daca ordinea il cere (tc, tcu, tuc), altfel la sfarsit;
 * comanda necomisa intai la uct si tuc, altfel cea comisa intai; cu repetari, fiecare comanda de 2^N ori, primul cadru
 * e0, urmatoarele e1; pauzele din config.sec, primite prin argumente (implicit 120 ms intre comenzi, 33 ms intre
 * comenzile alternate cu repetari, 50 dupa comanda si toneburst, 70 inaintea secventei repetate). O anulare
 * (cerere_oprire) opreste comenzile intre cadre. Fara necomisa, ordine, repetari si secventa dubla: comanda comisa,
 * apoi toneburst, exact ca inainte. */
static void secventa_diseqc(int fe, uint8_t comisa, int are_comisa) {
	int are_necomisa = diseqc_necomis >= 0;
	int burst_intai = toneburst >= 0 && (diseqc_ordine & 1);
	int burst_sfarsit = toneburst >= 0 && !(diseqc_ordine & 1);
	uint8_t necomisa = are_necomisa ? (uint8_t)diseqc_necomis : 0;
	for (int s = 0; s < (diseqc_secventa_dubla ? 2 : 1) && !cerere_oprire; s++) {
		if (burst_intai) {
			int r = ioctl(fe, FE_DISEQC_SEND_BURST, toneburst ? SEC_MINI_B : SEC_MINI_A);
			if (r < 0 || !lnb_tacut) linie("JURNAL toneburst %c %d", toneburst ? 'B' : 'A', r < 0 ? errno : 0);
			dormi_ms(diseqc_pauze[2]);
		}
		int cadre = ((are_comisa ? 1 : 0) + (are_necomisa ? 1 : 0)) << diseqc_repetari;
		for (int i = 0; i < cadre && !cerere_oprire; ) {
			uint8_t m[4] = { i ? 0xe1 : 0xe0, 0x10, 0x38, comisa };
			if (are_necomisa && ((diseqc_ordine & 4) || !are_comisa)) { m[2] = 0x39; m[3] = necomisa; }
			trimite_diseqc(fe, m, 4);
			i++;
			if (i >= cadre) { dormi_ms(diseqc_pauze[1]); break; }
			int alta = m[2] == 0x38 ? are_necomisa : are_comisa;
			if (!alta) { dormi_ms(diseqc_pauze[0]); continue; }
			long pauza = diseqc_repetari ? (diseqc_pauze[0] - 54) / 2 : diseqc_pauze[0];
			if (pauza < 0) pauza = 0;
			dormi_ms(pauza);
			if (cerere_oprire) break;
			if (m[2] == 0x38) { m[2] = 0x39; m[3] = necomisa; } else { m[2] = 0x38; m[3] = comisa; }
			trimite_diseqc(fe, m, 4);
			i++;
			dormi_ms(i < cadre ? pauza : diseqc_pauze[1]);
		}
		if (burst_sfarsit && !cerere_oprire) {
			int r = ioctl(fe, FE_DISEQC_SEND_BURST, toneburst ? SEC_MINI_B : SEC_MINI_A);
			if (r < 0 || !lnb_tacut) linie("JURNAL toneburst %c %d", toneburst ? 'B' : 'A', r < 0 ? errno : 0);
			dormi_ms(diseqc_pauze[2]);
		}
		if (diseqc_secventa_dubla && s == 0 && !cerere_oprire) dormi_ms(diseqc_pauze[3]);
	}
}

/* LNB-ul si comutatorul pentru o trecere, in ordinea si cu pauzele lui enigma2 (lib/dvb/sec.cpp, valorile din fabrica
 * ale config.sec, aceleasi ca in jurnalul unei acordari pe V10): tonul oprit, tensiunea (18 V la H si L, 13 V la V si
 * R, ca enigma2: (pol & 1) == 0), comenzile DiSEqC si toneburst (secventa_diseqc), apoi tonul benzii. Frontend-ul l-a
 * inchis enigma2 inainte (si i-a taiat tensiunea), deci la prima trecere comutatorul abia porneste: 200 ms, reset
 * (e00000), power on (e00003), apoi comenzile; la urmatoarele numai comenzile (octetul comis are si polarizarea si
 * banda, cel necomis nu, ca in sec.cpp). Fara --diseqc-* si --toneburst: numai tonul si tensiunea, ca inainte. */
static void pune_lnb(int fe, const Trecere *t, int prima) {
	int orizontal = (t->polarizare & 1u) == 0;
	int comisa = diseqc_port >= 0 || diseqc_octet >= 0;
	int diseqc = comisa || diseqc_necomis >= 0;
	ioctl(fe, FE_SET_TONE, SEC_TONE_OFF);
	if ((diseqc || toneburst >= 0) && diseqc_pauze[8]) dormi_ms(diseqc_pauze[8]);
	ioctl(fe, FE_SET_VOLTAGE, orizontal ? SEC_VOLTAGE_18 : SEC_VOLTAGE_13);
	if (diseqc || toneburst >= 0) {
		dormi_ms(prima ? diseqc_pauze[5] : diseqc_pauze[4]);
		if (diseqc && prima) {
			static const uint8_t reset[3] = { 0xe0, 0x00, 0x00 }, pornire[3] = { 0xe0, 0x00, 0x03 };
			trimite_diseqc(fe, reset, 3);
			dormi_ms(diseqc_pauze[6]);
			trimite_diseqc(fe, pornire, 3);
			dormi_ms(diseqc_pauze[7]);
		}
		uint8_t octet = diseqc_octet >= 0 ? (uint8_t)diseqc_octet :
			(uint8_t)(0xf0 | ((diseqc_port > 0 ? diseqc_port : 0) << 2) | (orizontal ? 2 : 0) | (t->ton22k ? 1 : 0));
		secventa_diseqc(fe, octet, comisa);
	}
	ioctl(fe, FE_SET_TONE, t->ton22k ? SEC_TONE_ON : SEC_TONE_OFF);
	dormi_ms(diseqc_pauze[9]);
}

/* Abia dupa ALEGE, descriptorul apartine tunerului cautat. La blocaj il
 * poate prelua paznicul, chiar daca firul de lucru nu iese din CITESTE. */
static int hife_ales = -1;

static void anuleaza_hife(int hf) {
	HifeParam zero = { 0 };
	if (ioctl(hf, HIFE_PORNESTE, &zero) < 0)
		linie("JURNAL hife-anulare %d", errno);
}

static void termina_hife(void) {
	int hf = __atomic_exchange_n(&hife_ales, -1, __ATOMIC_ACQ_REL);
	if (hf >= 0) {
		anuleaza_hife(hf);
		close(hf);
	}
}

/* BLS1912A: phase B of a search below 1 MSym/s on Si2166 (see doua_faze in lucru_hife). Carriers cannot overlap, so a
 * narrow carrier can only sit where phase A found nothing: phase B searches only those gaps, with the rate range limited
 * to [floor, SUB1_RATA_MAX_KSYM], in narrow slices, so a slow or stuck slice costs little time and loses little spectrum.
 * Nothing comes from a catalogue: the gaps are computed only from what the tuner found. */
#define SUB1_RATA_MAX_KSYM 1200u   /* overlaps phase A (it already finds ~940 kSym/s); duplicates are merged */
#define SUB1_GARDA_KHZ     150u    /* guard on each side of an occupied carrier */
#define SUB1_GOL_MIN_KHZ   500u    /* a 300 kSym/s carrier occupies ~405 kHz (rolloff 0.35) */
#define SUB1_FELIE_KHZ     30000u
#define SUB1_SUPRAPUNERE_KHZ 2000u   /* neighbouring slices overlap, so a carrier on the edge falls whole in one */
#define SUB1_FELIE_MS_MAX  60000u
#define SUB1_MAX_GOLURI    512

static int if_din_real(uint32_t f, const Trecere *t, uint32_t *if_khz);
/* --sub1-sari-gol: phase B is skipped when phase A found nothing. Only the interface knows when that is meaningful (its first
 * stage over whole bands); on the narrow windows of later stages phase A is usually empty and phase B must still run. */
static int sub1_sari_gol = 0;

typedef struct { uint32_t a, b; } IntervalIf;

static int compara_interval(const void *x, const void *y) {
	const IntervalIf *a = x, *b = y;
	return a->a < b->a ? -1 : a->a > b->a;
}

/* Free IF spectrum of pass t: everything not covered (rate x 1.35 plus a guard) by a carrier already found on the same
 * polarisation. Returns the number of gaps written in gol. */
static int goluri_sub1(const Trecere *t, IntervalIf *gol, int max) {
	static IntervalIf oc[MAX_GASITE];
	int n = 0;
	for (int k = 0; k < nr_gasite; k++) {
		uint32_t c;
		if (gasite[k].polarizare != t->polarizare || if_din_real(gasite[k].frecventa_khz, t, &c)) continue;
		uint32_t jum = gasite[k].rata_ksym * 675u / 1000u + SUB1_GARDA_KHZ;
		uint32_t a = c > jum ? c - jum : 0u, b = c + jum;
		if (b <= t->if_start || a >= t->if_stop) continue;
		oc[n].a = a;
		oc[n].b = b;
		n++;
	}
	qsort(oc, (size_t)n, sizeof oc[0], compara_interval);
	int g = 0;
	uint32_t cur = t->if_start;
	for (int k = 0; k <= n && g < max; k++) {
		uint32_t end = k < n ? oc[k].a : t->if_stop;
		if (end > t->if_stop) end = t->if_stop;
		if (end > cur && end - cur >= SUB1_GOL_MIN_KHZ) {
			gol[g].a = cur;
			gol[g].b = end;
			g++;
		}
		if (k < n && oc[k].b > cur) cur = oc[k].b;
	}
	return g;
}

static void hife_sub1(int hf, int fe) {
	static IntervalIf gol[SUB1_MAX_GOLURI];
	int gasite_a = nr_gasite;
	uint64_t t0 = ms_acum();
	if (!gasite_a && sub1_sari_gol) {
		/* Measured, not guessed: phase A found no carrier at or above 1 MSym/s on any pass of a whole-band call. The
		 * interface tells the user exactly that and does not spend minutes on narrow carriers where the tuner saw nothing. */
		linie("JURNAL sub1-sarit nimic-peste-1000");
		return;
	}
	for (int i = 0; i < nr_treceri && !cerere_oprire; i++) {
		Trecere *t = &treceri[i];
		trecere_curenta = i;
		uint32_t latime_trecere = t->if_stop - t->if_start;
		int ng = goluri_sub1(t, gol, SUB1_MAX_GOLURI);
		uint64_t latime_goluri = 0;
		for (int k = 0; k < ng; k++) latime_goluri += gol[k].b - gol[k].a;
		linie("JURNAL sub1-trecere %d goluri %d khz %llu din %u", i + 1, ng, (unsigned long long)latime_goluri,
		      latime_trecere);
		if (!ng) {
			khz_facuti += latime_trecere;
			scrie_progres(0);
			continue;
		}
		pune_lnb(fe, t, 0);
		uint64_t tt = ms_acum();
		for (int k = 0; k < ng && !cerere_oprire; k++) {
			for (uint32_t a0 = gol[k].a; a0 < gol[k].b && !cerere_oprire; a0 += SUB1_FELIE_KHZ - SUB1_SUPRAPUNERE_KHZ) {
				uint32_t a1 = gol[k].b - a0 > SUB1_FELIE_KHZ + SUB1_SUPRAPUNERE_KHZ ? a0 + SUB1_FELIE_KHZ : gol[k].b;
				HifeParam p = { a0 / 1000u, (a1 + 999u) / 1000u, hife_rata_jos_ksym, SUB1_RATA_MAX_KSYM, 0 };
				if (p.frecventa_stop_mhz <= p.frecventa_start_mhz) p.frecventa_stop_mhz = p.frecventa_start_mhz + 1u;
				/* progress: the gaps of this pass share the width of the pass */
				uint32_t avans = a1 - a0 > SUB1_FELIE_KHZ - SUB1_SUPRAPUNERE_KHZ && a1 < gol[k].b ? SUB1_FELIE_KHZ - SUB1_SUPRAPUNERE_KHZ : a1 - a0;
				khz_felie = (uint32_t)((uint64_t)avans * latime_trecere / latime_goluri);
				linie("FRECVENTA %u", real_din_if(a0, t));
				uint64_t tf = ms_acum();
				int n = -1;
				if (ioctl(hf, HIFE_PORNESTE, &p) < 0) {
					linie("JURNAL hife-pornire %d", errno);
				} else {
					while (!cerere_oprire && ms_acum() - tf < SUB1_FELIE_MS_MAX) {
						n = ioctl(hf, HIFE_CITESTE, 0);
						if (n >= 0) break;
						struct timespec astept = { 0, 50 * 1000 * 1000 };
						nanosleep(&astept, NULL);
						scrie_progres((uint32_t)((ms_acum() - tf) * 100u / 30000u));
					}
					if (n < 0) anuleaza_hife(hf);
				}
				if (n > 0) {
					HifeTp *lista = calloc((size_t)n, sizeof(HifeTp));
					if (lista && ioctl(hf, HIFE_CITESTE, lista) >= 0)
						for (int m = 0; m < n; m++) tp_hife(&lista[m], t);
					free(lista);
				}
				linie("JURNAL sub1-felie %u %u stare %d ms %llu", a0, a1, n, (unsigned long long)(ms_acum() - tf));
				khz_facuti += khz_felie;
				khz_felie = 0;
				scrie_progres(0);
				if (a1 >= gol[k].b) break;
			}
		}
		linie("JURNAL sub1-trecere-gata %d ms %llu gasite %d", i + 1, (unsigned long long)(ms_acum() - tt), nr_gasite);
	}
	linie("JURNAL sub1-gata ms %llu noi %d", (unsigned long long)(ms_acum() - t0), nr_gasite - gasite_a);
}

static void *lucru_hife(void *arg) {
	(void)arg;
	int hf = -1, fe;
	fe = open(cale_frontend, O_RDWR | O_NONBLOCK);
	if (fe < 0) { linie("EROARE 1 frontend-deschidere"); cod_lucru = 1; goto gata; }
	hf = open(HIFE, O_RDWR | O_NONBLOCK);
	if (hf < 0) { linie("EROARE 1 hife-deschidere"); cod_lucru = 1; goto gata; }
	int feid = (int)port_tuner;
	if (ioctl(hf, HIFE_ALEGE, &feid) < 0) {
		linie("EROARE %d hife-alege", errno);
		close(hf);
		cod_lucru = 1;
		goto gata;
	}
	__atomic_store_n(&hife_ales, hf, __ATOMIC_RELEASE);

	/* Si2166: firul din nucleu (si2166_blindscan_thread) inmulteste limitele cu 1000, deci cere kSym/s. Cu Sym/s, dupa depasire si
	 * impachetarea pe 16 biti, intervalul cautat iese 16960-18711 kSym/s si scapa transpondere care se prind la acordare directa.
	 * AVL62X1 cere tot kSym/s (vezi AVL_FEREASTRA_KHZ). */
	mod_avl = strstr(nume_nim, "AVL62X1") != NULL;
	uint32_t impartitor = strstr(nume_nim, "Si2166") || mod_avl ? 1000u : 1u;
	/* Podeaua ratei: 1000 kSym/s (masurata pe aparat), sau cea ceruta cu --rata-min. Sub 1000 numai pana la minimul pe care
	 * il declara driverul acestui tuner (FE_GET_INFO pe frontend-ul deschis mai sus); fara raspuns de la driver ramane 1000. */
	if (rata_min_ceruta_ksym && rata_min_ceruta_ksym < hife_rata_jos_ksym) {
		struct dvb_frontend_info info;
		memset(&info, 0, sizeof info);
		if (ioctl(fe, FE_GET_INFO, &info) == 0 && info.symbol_rate_min > 0) {
			uint32_t tuner_ksym = (info.symbol_rate_min + 999u) / 1000u;
			uint32_t jos = rata_min_ceruta_ksym > tuner_ksym ? rata_min_ceruta_ksym : tuner_ksym;
			if (jos < hife_rata_jos_ksym) hife_rata_jos_ksym = jos;
		}
		linie("JURNAL hife-tuner-min %u", (unsigned)info.symbol_rate_min);
	} else if (rata_min_ceruta_ksym > hife_rata_jos_ksym) {
		hife_rata_jos_ksym = rata_min_ceruta_ksym;
	}
	uint32_t rata_jos = hife_rata_jos_ksym * 1000u / impartitor;
	uint32_t rata_sus = rata_max_ceruta_ksym < HIFE_RATA_MAX / 1000u ? rata_max_ceruta_ksym * 1000u : HIFE_RATA_MAX;
	/* BLS1912A: on Si2166 a floor below 1 MSym/s is no longer searched in the same pass. Phase A keeps the 1 MSym/s floor
	 * over the whole band (as without the option); phase B (hife_sub1) looks for narrow carriers only in the spectrum phase A
	 * left free. Measured on Octagon .108 (Si2166D, 16.11.2026): with floor 100 in the same pass a 150 MHz slice took 4-180 s
	 * instead of ~4 s, and two slices hit the 180 s limit, losing every carrier in them (86 found instead of 88). */
	int doua_faze = !mod_avl && impartitor == 1000u && hife_rata_jos_ksym < HIFE_RATA_MIN / 1000u;
	if (doua_faze) rata_jos = HIFE_RATA_MIN / impartitor;
	linie("JURNAL hife-rate %u %u", rata_jos, rata_sus / impartitor);
	if (doua_faze) linie("JURNAL hife-sub1-faza-b %u %u", hife_rata_jos_ksym, (unsigned)SUB1_RATA_MAX_KSYM);
	linie("PORNIT %d %llu", nr_treceri, (unsigned long long)khz_total);
	if (doua_faze) khz_total *= 2u;   /* progress: phase A is the first half, phase B the second */
	for (int i = 0; i < nr_treceri && !cerere_oprire; i++) {
		Trecere *t = &treceri[i];
		trecere_curenta = i;
		uint64_t tl = ms_acum();
		pune_lnb(fe, t, i == 0);
		uint64_t lnb_ms = ms_acum() - tl;   /* cat tine LNB-ul acestei treceri, cu pauzele din setarile omului */
		int lnb_iar = mod_avl && lnb_ms < AVL_LNB_MS_MAX;
		if (mod_avl) linie("JURNAL hife-avl pas %u lnb-ms %llu dupa-pornire %d", pas_avl(t), (unsigned long long)lnb_ms, lnb_iar);
		linie("TRECERE %d %c %u %u %u", i + 1, t->eticheta, t->ton22k, t->if_start, t->if_stop);
		uint64_t tt = ms_acum();
		uint32_t pas = mod_avl ? pas_avl(t) : pas_felie(t);
		for (uint32_t a0 = t->if_start; a0 < t->if_stop && !cerere_oprire; a0 += pas) {
			linie("FRECVENTA %u", real_din_if(a0, t));
			uint32_t a1 = a0 + pas + SUPRAPUNERE_KHZ;
			if (a1 > t->if_stop || t->if_stop - a1 < FELIE_MIN_KHZ) a1 = t->if_stop;
			if (mod_avl) a1 = t->if_stop - a0 > pas ? a0 + pas : t->if_stop;   /* ferestrele se acopera deja */
			HifeParam p = { a0 / 1000u, (a1 + 999u) / 1000u, rata_jos, rata_sus / impartitor, 0 };
			if (mod_avl) {
				/* start = centrul ferestrei de 80 MHz; stop numai cat sa nu treaca la a doua */
				uint32_t centru = a0 + (a1 - a0) / 2u, stop = centru + AVL_PAS_KHZ;
				p.frecventa_start_mhz = centru / 1000u;
				p.frecventa_stop_mhz = (stop > IF_MAX_KHZ ? IF_MAX_KHZ : stop) / 1000u;
				fereastra_curenta++;
			}
			khz_felie = a1 - a0 > pas ? pas : a1 - a0;
			uint64_t tf = ms_acum();
			int n = -1;
			/* Si2166: o incercare, ca inainte; AVL62X1: felia refuzata sau fara raspuns se reia o data */
			for (int inc = 0; inc < (mod_avl ? AVL_INCERCARI : 1) && n < 0 && !cerere_oprire; inc++) {
				uint64_t ti = ms_acum();
				if (inc) linie("JURNAL hife-reia %u %u", p.frecventa_start_mhz, p.frecventa_stop_mhz);
				if (ioctl(hf, HIFE_PORNESTE, &p) < 0) {
					linie("JURNAL hife-pornire %d", errno);
					if (mod_avl) dormi_ms(200);
				} else {
					if (lnb_iar) {
						dormi_ms(AVL_LNB_DUPA_MS);
						lnb_tacut = 1;
						pune_lnb(fe, t, 0);
						lnb_tacut = 0;
					}
					while (!cerere_oprire && ms_acum() - ti < (mod_avl ? AVL_FELIE_MS_MAX : HIFE_FELIE_MS_MAX)) {
						n = ioctl(hf, HIFE_CITESTE, 0);
						if (n >= 0) break;
						struct timespec astept = { 0, 50 * 1000 * 1000 };
						nanosleep(&astept, NULL);
						/* ~30 s pe felie, estimat; ~3 s pe o fereastra AVL62X1 */
						scrie_progres((uint32_t)((ms_acum() - tf) * 100u / (mod_avl ? 3000u : 30000u)));
					}
					if (n < 0) anuleaza_hife(hf);
				}
			}
			if (n > 0) {
				HifeTp *lista = calloc((size_t)n, sizeof(HifeTp));
				if (lista && ioctl(hf, HIFE_CITESTE, lista) >= 0) {
					for (int k = 0; mod_avl && k < n; k++)
						e_dublura_avl(frecventa_hife_khz(&lista[k], t), lista[k].rata_ksym, t->polarizare, 0);
					for (int k = 0; k < n; k++) tp_hife(&lista[k], t);
				}
				free(lista);
			}
			linie("JURNAL felie %u %u stare %d ms %llu", a0, a1, n, (unsigned long long)(ms_acum() - tf));
			khz_facuti += khz_felie;
			khz_felie = 0;
			scrie_progres(0);
			if (a1 >= t->if_stop) break;
		}
		linie("JURNAL trecere %d ms %llu gasite %d", i + 1, (unsigned long long)(ms_acum() - tt), nr_gasite);
	}
	if (doua_faze && !cerere_oprire) {
		khz_facuti = khz_total / 2u;
		scrie_progres(0);
		hife_sub1(hf, fe);
	}
	if (!cerere_oprire) { khz_facuti = khz_total; scrie_progres(0); }
gata:
	/* Si2166 si AVL62X1 pot tine tunerul si dupa citirea ultimei felii. */
	termina_hife();
	if (fe >= 0) close(fe);
	lucru_terminat = 1;
	return NULL;
}

/* ---------------------------------------------------------------- calea "pasi" (rezerva pe orice tuner de satelit)
 * Pe tunerele fara cautarea oarba a producatorului (de pilda ZGEMMA H8.2H Plus: driverul hi3716; biblioteca platformei
 * e pe receptor, dar cautarea ei nu are cale pentru demodulatorul placii) cautam prin API-ul DVB obisnuit: acordari una
 * dupa alta, fiecare intrebata numai "s-a blocat?". Ce am masurat pe H8.2H Plus (25.11.2026, 19,2E, 89 de transpondere):
 *   - blocarea vine in 88-118 ms, starea sare direct din 0 in "blocat"; fara blocare in PASI_ASTEPTARE_MS = nimic acolo;
 *   - DVB-S sau DVB-S2 cerut nu conteaza (cipul il afla singur), deci o singura incercare pe loc si rata;
 *   - rata ceruta trebuie sa fie cel mult rata adevarata si nu mai mica decat ~97% din ea (22000 se prinde cerut intre
 *     21300 si 22000, nu la 22100); de aceea cerem fiecare rata a listei putin sub valoarea obisnuita;
 *   - frecventa se prinde pana la ~7 MHz de centru (22000: -8..+6, 27500: -8..+7), deci pas de cel mult 12 MHz;
 *   - fara blocare nu se poate citi nimic (puterea si SNR-ul sunt 0, frecventa citita e cea ceruta): nu exista o trecere
 *     larga dupa nivel, golurile se sar numai cu ce s-a gasit deja si cu transponderele cunoscute ale satelitului.
 * Ordinea pe fiecare trecere: (1) cunoscutele primite (--cunoscut), la frecventa si rata lor; (2) fiecare rata din lista
 * (--rate), din pas in pas, numai unde o purtatoare de rata aceea mai incape intre cele gasite; (3) la o purtatoare noua,
 * doua acordari langa ea pentru centru si una pentru rata. */
#define PASI_MAX_CUNOSCUTE 1024
#define PASI_MAX_RATE      64
#define PASI_ASTEPTARE_MS  200      /* cel mai lung lock masurat pe H8.2H Plus (hi3716): 118 ms */
#define PASI_ASTEPTARE_MAX_MS 2000  /* plafonul unei acordari, si la ratele mici */
#define PASI_CALIBRARE_MS  1500     /* primele cunoscute se asteapta atat: din ele se masoara cat ii trebuie tunerului */
#define PASI_CALIBRARI     3        /* cate cunoscute se incearca cu termenul lung pana la prima blocare masurata */
#define PASI_PRINDERE_KHZ  7000u    /* cat de departe de centru se mai prinde purtatoarea */
#define PASI_PAS_MAX_KHZ   12000u
#define PASI_RATA_JOS      990u     /* o rata stiuta se cere cu 1% sub ea (rata adevarata poate fi putin mai mica) */

/* BSC0512A (05.12.2026): cat se asteapta blocarea depinde de tuner. Pe Novaler Multibox 4K PRO (avl62x1, Renard, banda C pe
 * 3,0E, asistenta AS528) blocarea vine in 350-450 ms (3729 L 16833 pe tunerul B: la 200 si 350 ms nimic, de la 450 ms
 * gasit), iar cu 200 ms fixe cautarea pe pasi nu gasea nimic. De aceea termenul nu mai e fix:
 *   1. pragul tunerului, dupa numele lui din /proc/bus/nim_sockets (tabela de mai jos; necunoscut = PASI_ASTEPTARE_MS);
 *   2. primele cunoscute ale satelitului se asteapta PASI_CALIBRARE_MS: blocarea lor masoara tunerul;
 *   3. orice blocare la o rata de la 10 MS in sus (cunoscuta sau gasita din pas in pas) care vine aproape de termen il
 *      lungeste: termenul ramane cel putin 1,3 x cea mai lunga blocare masurata + 30 ms, niciodata mai scurt decat pragul
 *      si niciodata peste PASI_CRESTERE_MAX x pragul (interfata socoteste paznicul de timp cu aceeasi limita:
 *      HdsCautareOarba.PASI_CRESTERE_MAX). La ratele mici blocarea nu e masurata, deci nu lungeste termenul.
 * --pasi-ms da un termen fix, ca pana acum (masuratori, invelisul pus de asistenta). */
#define PASI_CRESTERE_MAX  3
static const struct { const char *tuner; long ms; } ASTEPTARE_TUNER[] = {
	{ "STV091", 600 },    /* Allow for demodulation and FEC acquisition before the first measured lock. */
	{ "avl62x1", 600 },   /* AS528: 350-450 ms masurat; 600 cu rezerva (Novaler 4K PRO / SE / 4K, Multibox) */
};

static int mod_pasi = 0, pasi_cerut = 0;
static long pasi_ms = PASI_ASTEPTARE_MS;
static int pasi_ms_cerut = 0;      /* --pasi-ms: termen fix, fara masurare */
static const char *sursa_asteptare = "implicit";
static char tuner_pasi[48] = "";
static long blocare_max_ms = 0;    /* cea mai lunga blocare masurata, la rate de la 10 MS in sus */
static long prag_pornire_ms = PASI_ASTEPTARE_MS;   /* pragul de la pornire (tunerul sau implicit), pentru plafonul cresterii */
static int blocari_masurate = 0, calibrari = 0;
/* parametrii unei acordari, in codurile enigma2 (eDVBFrontendParametersSatellite); -1 = nestiut (automat) */
typedef struct { int sistem, modulatie, fec, rolloff, pilot; } ParamAcord;
static struct { uint32_t f_khz, rata_ksym, pol; ParamAcord pa; int are_pa; } cunoscute[PASI_MAX_CUNOSCUTE];
static int nr_cunoscute = 0;
/* ratele cerute, in kSym/s, in ordinea data; din fabrica cele mai folosite in Europa (27500, 22000, 29700-30000),
 * fiecare putin sub valoarea obisnuita (vezi sus): 27000 prinde 27000-27800, 21800 prinde 21800-22400, 29200 prinde
 * 29200-30000 */
static uint32_t rate_pasi[PASI_MAX_RATE] = { 27000, 21800, 29200 };
static int nr_rate_pasi = 3;
static struct { uint32_t a, b; } ocupat[MAX_GASITE];
static int nr_ocupat = 0;
static uint64_t pasi_facute = 0;
static int pasi_caderi = 0;        /* FE_SET_PROPERTY cazut de atatea ori la rand */
static uint16_t ultimul_snr = 0;
/* ratele obisnuite: la o purtatoare noua se incearca o data cea mai mica dintre ele aflata intre rata blocata si ~3%
 * peste ea (unde poate fi rata adevarata); se spune numai daca se blocheaza si ea */
static const uint32_t RATE_OBISNUITE[] = { 20000, 22000, 23000, 23500, 24500, 25000, 26000, 27000, 27500, 28000, 28200,
	29500, 29700, 29900, 30000, 30500, 31000, 32000, 33000, 34000, 36000, 38000, 40000, 43000, 45000, 14400, 10000, 7200,
	6111, 5000, 4800, 3600 };

/* Probe the same device that will be tuned, even while Enigma2 owns it. */
static int frontend_satelit(char *nume, size_t n) {
	int fe = open(cale_frontend, O_RDONLY | O_NONBLOCK);
	if (fe < 0) return 0;
	struct dvb_frontend_info info;
	memset(&info, 0, sizeof info);
	int ok = ioctl(fe, FE_GET_INFO, &info) == 0 && info.type == FE_QPSK;
	close(fe);
	if (ok) {
		snprintf(nume, n, "%.40s", info.name);
		for (char *p = nume; *p; p++) if (*p == ' ' || *p == '\t') *p = '_';
		if (!*nume) snprintf(nume, n, "dvb");
	}
	return ok;
}

static uint32_t real_din_if(uint32_t if_khz, const Trecere *t) {
	uint32_t lo = lo_trecere_mhz(t) * 1000u;
	return lo < 7500000u ? lo - if_khz : lo + if_khz;
}

static int if_din_real(uint32_t f, const Trecere *t, uint32_t *if_khz) {
	uint32_t lo = lo_trecere_mhz(t) * 1000u;
	if (lo < 7500000u) { if (f >= lo) return -1; *if_khz = lo - f; }
	else { if (f <= lo) return -1; *if_khz = f - lo; }
	return 0;
}

/* cat de departe de centru se prinde o purtatoare de rata r (kHz): ~0,3 x rata, cel mult 7 MHz */
static uint32_t prindere_khz(uint32_t r) {
	uint32_t p = r * 3u / 10u;
	return p < PASI_PRINDERE_KHZ ? p : PASI_PRINDERE_KHZ;
}

/* pasul dintre acordari: de doua ori raza de prindere, minus 1 MHz de siguranta, cel mult 12 MHz */
static uint32_t pas_pasi(uint32_t r) {
	if (pas_cerut_khz) return pas_cerut_khz;
	uint32_t p = 2u * prindere_khz(r);
	p = p > 1500u ? p - 1000u : 500u;
	return p < PASI_PAS_MAX_KHZ ? p : PASI_PAS_MAX_KHZ;
}

/* termenul de baza (la 10 MS) scalat pentru rata r: la ratele mici blocarea tine mai mult (nemasurat: pe 19,2E si 13E nu
 * e nicio purtatoare mica blocata), cel mult `plafon` */
static long scalat_ms(long baza, uint32_t r, long plafon) {
	long ms = baza;
	if (r < 10000u) ms = baza * 10000L / (long)(r ? r : 1);
	return ms < plafon ? ms : plafon;
}

/* cat se asteapta blocarea unei acordari din pas in pas: termenul de acum (pragul tunerului sau ce s-a masurat) */
static long asteptare_ms(uint32_t r) {
	return scalat_ms(pasi_ms, r, PASI_ASTEPTARE_MAX_MS);
}

/* pragul tunerului (tabela ASTEPTARE_TUNER, dupa numele din nim_sockets, fara deosebire intre litere mari si mici) */
static void asteptare_dupa_tuner(long port) {
	if (!*tuner_pasi && citeste_nim(port, tuner_pasi, sizeof tuner_pasi)) tuner_pasi[0] = '\0';
	for (char *p = tuner_pasi; *p; p++) if (*p == ' ' || *p == '\t') *p = '_';
	if (pasi_ms_cerut) { sursa_asteptare = "cerut"; return; }
	for (size_t i = 0; i < sizeof ASTEPTARE_TUNER / sizeof ASTEPTARE_TUNER[0]; i++) {
		if (!*tuner_pasi || !strcasestr(tuner_pasi, ASTEPTARE_TUNER[i].tuner)) continue;
		if (ASTEPTARE_TUNER[i].ms > pasi_ms) pasi_ms = ASTEPTARE_TUNER[i].ms;
		sursa_asteptare = "tuner";
	}
	prag_pornire_ms = pasi_ms;
}

/* o blocare venita dupa t ms la rata r: termenul de baza ramane cel putin 1,3 x cea mai lunga blocare (de la 10 MS in sus)
 * + 30 ms, cel mult PASI_CRESTERE_MAX x pragul de pornire si PASI_ASTEPTARE_MAX_MS */
static void blocare_masurata(uint64_t t, uint32_t r) {
	long tn = (long)t;
	blocari_masurate++;
	if (r < 10000u || tn <= blocare_max_ms) return;
	blocare_max_ms = tn;
	if (pasi_ms_cerut) return;
	long nou = tn * 13 / 10 + 30;
	if (nou > prag_pornire_ms * PASI_CRESTERE_MAX) nou = prag_pornire_ms * PASI_CRESTERE_MAX;
	if (nou > PASI_ASTEPTARE_MAX_MS) nou = PASI_ASTEPTARE_MAX_MS;
	if (nou <= pasi_ms) return;
	linie("JURNAL pasi-asteptare-ms %ld masurat %ld rata %u", nou, tn, r);
	pasi_ms = nou;
	sursa_asteptare = "masurat";
}

/* termenul unei cunoscute: lung la primele (masoara tunerul), apoi ca la pasi, dar la ratele mici cu plafon dublu: sunt
 * putine si fiecare e o singura acordare, iar o purtatoare de 1-2 MS pe un tuner lent poate cere peste 2 s */
static long termen_cunoscuta(uint32_t r) {
	if (!pasi_ms_cerut && !blocari_masurate && calibrari < PASI_CALIBRARI) {
		calibrari++;
		return scalat_ms(PASI_CALIBRARE_MS, r, 2 * PASI_CALIBRARE_MS);
	}
	return pasi_ms_cerut ? asteptare_ms(r) : scalat_ms(pasi_ms, r, 2 * PASI_ASTEPTARE_MAX_MS);
}

/* purtatoarea gasita (centrul IF, rata) ocupa lobul principal, +-rata/2 */
static void ocupa(uint32_t centru, uint32_t rata_ksym) {
	if (nr_ocupat >= MAX_GASITE) return;
	uint32_t j = rata_ksym / 2u;
	ocupat[nr_ocupat].a = centru > j ? centru - j : 0;
	ocupat[nr_ocupat].b = centru + j;
	nr_ocupat++;
}

static int liber(uint32_t a, uint32_t b) {
	for (int i = 0; i < nr_ocupat; i++)
		if (ocupat[i].a < b && a < ocupat[i].b) return 0;
	return 1;
}

/* se merita o acordare la c pentru rata r: o purtatoare noua de rata r, cu centrul oriunde in raza de prindere a lui c
 * (si in trecere), mai incape intre cele gasite (90% din lobul ei: masuratorile nu sunt exacte) */
static int merita(uint32_t c, uint32_t r, const Trecere *t) {
	uint32_t p = prindere_khz(r), j = r * 9u / 20u;
	uint32_t x0 = c > p ? c - p : 0, x1 = c + p;
	if (x0 < t->if_start) x0 = t->if_start;
	if (x1 > t->if_stop) x1 = t->if_stop;
	for (uint32_t x = x0; x <= x1; x += 500u)
		if (liber(x > j ? x - j : 0, x + j)) return 1;
	return 0;
}

/* Fit one tuning point even in a window narrower than the normal step. */
static uint32_t primul_centru(const Trecere *t, uint32_t pas) {
	uint32_t latime = t->if_stop - t->if_start;
	return t->if_start + (limite_rf && latime < pas ? latime : pas) / 2u;
}

static uint32_t ultimul_centru(const Trecere *t, uint32_t pas) {
	/* Preserve the half-step overlap of automatic full-band scans. */
	uint32_t capat = t->if_stop + (limite_rf ? 0u : pas / 2u);
	return capat < IF_MAX_KHZ ? capat : IF_MAX_KHZ;
}

static uint32_t pas_urmator(const Trecere *t, uint32_t c, uint32_t pas) {
	if (limite_rf && c + pas > t->if_stop && c + pas / 2u < t->if_stop) return t->if_stop;
	return c + pas;
}

/* cate acordari mai sunt pe trecerea t, de la rata k (si de la frecventa de_la pe ea), cu ce e ocupat acum */
static uint64_t ramase(const Trecere *t, int k, uint32_t de_la) {
	uint64_t n = 0;
	for (; k < nr_rate_pasi; k++) {
		uint32_t r = rate_pasi[k], pas = pas_pasi(r);
		for (uint32_t c = de_la ? de_la : primul_centru(t, pas); c <= ultimul_centru(t, pas); c = pas_urmator(t, c, pas))
			if (merita(c, r, t)) n++;
		de_la = 0;
	}
	return n;
}

static int cunoscuta_pe_trecere(int k, const Trecere *t, uint32_t *if_khz) {
	return cunoscute[k].pol == t->polarizare && !if_din_real(cunoscute[k].f_khz, t, if_khz) && *if_khz >= t->if_start &&
	       *if_khz <= t->if_stop;
}

static int cunoscute_pe_trecere(const Trecere *t) {
	int n = 0;
	uint32_t i;
	for (int k = 0; k < nr_cunoscute; k++) n += cunoscuta_pe_trecere(k, t, &i);
	return n;
}

/* acordarile pe rate ale trecerii t, socotite inainte, cu cunoscutele ei presupuse active (ocupa loc, ca dupa pasul 1):
 * planul cinstit pentru progres si pentru cat mai tine (aceeasi socoteala ca estimarea de pe ecran) */
static uint64_t ramase_plan(const Trecere *t) {
	int vechi = nr_ocupat;
	uint32_t ik;
	for (int k = 0; k < nr_cunoscute; k++)
		if (cunoscuta_pe_trecere(k, t, &ik)) ocupa(ik, cunoscute[k].rata_ksym);
	uint64_t n = ramase(t, 0, 0);
	nr_ocupat = vechi;
	return n;
}

/* progresul: acordarile facute din cele facute + cele ramase (ramasele scad cand o purtatoare noua ocupa loc) */
static void progres_pasi(uint64_t ramas) {
	uint64_t total = pasi_facute + ramas;
	if (!total) total = 1;
	/* o cunoscuta stinsa nu ocupa locul socotit in plan: ramasele pot creste putin; procentul nu se intoarce */
	if ((int)(pasi_facute * 100u / total) < ultimul_procent) return;
	khz_facuti = pasi_facute;
	khz_total = total;
	scrie_progres(0);
}

/* „fara filtru de flux" trebuie spus anume driverului? Aceeasi regula ca lib/dvb/hdsmultistream.h (fluxImplicitDeTrimis):
 * pe un tuner cu multistream (FE_CAN_MULTISTREAM) si un nucleu cu DVB API mai vechi de 5.9, DTV_CLEAR lasa DTV_STREAM_ID
 * pe 0, iar driverul il citeste ca „fluxul 0, PLS Root 0" si nu se mai blocheaza pe nicio purtatoare DVB-S2 (Dreambox
 * DM820: nucleu 3.4, API 5.5). Citit o data, la prima acordare; la orice eroare ramane ca pana acum (nimic trimis). */
static int flux_implicit(int fe) {
	static int stiut = -1;
	if (stiut < 0) {
		struct dvb_frontend_info info;
		struct dtv_property v;
		struct dtv_properties vs = { 1, &v };
		memset(&info, 0, sizeof info);
		memset(&v, 0, sizeof v);
		v.cmd = DTV_API_VERSION;
		stiut = 0;
		if (ioctl(fe, FE_GET_INFO, &info) == 0 && ((uint32_t)info.caps & 0x4000000u) && ioctl(fe, FE_GET_PROPERTY, &vs) == 0) {
			uint32_t api = v.u.data & 0xFFFFu;
			stiut = api > 0 && api < 0x0509u;
		}
		if (stiut) linie("JURNAL pasi-flux-implicit DTV_STREAM_ID fara filtru trimis anume");
	}
	return stiut;
}

static uint64_t ultima_blocare_ms = 0;   /* cat a tinut ultima blocare (pentru --masoara) */
static void citeste_acordarea(int fe, uint32_t *f, uint32_t *sr);

/* BSC0512A: cautarea oarba a DRIVERULUI pe calea pasi. Pe Novaler 4K PRO (avl62x1, AS554) acordarea obisnuita cu rata 0 se
 * blocheaza in ~850 ms si driverul citeste apoi frecventa si rata ADEVARATE (3729 L: IF 1422306 kHz, 16831836 Sym/s), pe cand
 * pe pasi fereastra ratei e numai 99-101%. Poarta: socketul tunerului are „Supports_Blind_Scan: yes” si e de satelit
 * (DVB-S) in /proc/bus/nim_sockets (pe H8.2H Plus randul e pe socketul DVB-T2, deci nu). O proba pe prima cunoscuta
 * blocata a cautarii (rata 0 la IF-ul ei) se blocheaza si citeste rata ei +-3% si frecventa ei +-r/2. Atunci, dupa
 * cunoscute, banda se strabate din PASI_DRIVER_PAS_KHZ in PASI_DRIVER_PAS_KHZ cu rata 0, iar purtatoarea citita se spune cu
 * frecventa si rata ei. Fara cunoscuta blocata se incearca direct feliile benzii, cu aceeasi validare a citirii.
 * Fara rezultat valid raman ratele din pas in pas. --fara-driver opreste calea. Raza in care driverul cauta
 * in jurul frecventei date nu e masurata: pasul de 8 MHz e mic, iar dublurile le scoate gasita(). */
#define PASI_DRIVER_PAS_KHZ (pas_cerut_khz ? pas_cerut_khz : 8000u)
#define PASI_DRIVER_MS      2500
static int driver_oarba = 0;          /* 0 neincercat, 1 merge, -1 nu (sau oprit) */
static int driver_poate = 0;          /* poarta din nim_sockets */
static uint32_t ik_proba = 0, rata_proba = 0;   /* prima cunoscuta blocata: IF si rata, pentru proba */

/* socketul `port` din nim_sockets e de satelit si spune „Supports_Blind_Scan: yes” */
static int nim_cautare_oarba(long port) {
	FILE *f = fopen(NIM_SOCKETS, "r");
	if (!f) return 0;
	char buf[256];
	long cur = -1;
	int sat = 0, oarba = 0;
	while (fgets(buf, sizeof buf, f)) {
		long x;
		if (sscanf(buf, "NIM Socket %ld:", &x) == 1) { cur = x; continue; }
		if (cur != port) continue;
		if (strstr(buf, "Type:") && strstr(buf, "DVB-S")) sat = 1;
		if (strstr(buf, "Supports_Blind_Scan:") && strstr(buf, "yes")) oarba = 1;
	}
	fclose(f);
	return sat && oarba;
}

/* o acordare: frecventa IF (kHz) si rata (kSym/s); 1 = blocat in termen (ms; 0 = termenul de acum al pasilor, vezi
 * asteptare_ms). Blocarea se citeste la 10 ms, iar timpul ei intra in masurarea tunerului (blocare_masurata). */
/* codurile enigma2 -> Linux DVB (frontend.h); -1 sau necunoscut = automat */
static uint32_t fec_linux(int f) {
	static const uint32_t t[] = { FEC_AUTO, FEC_1_2, FEC_2_3, FEC_3_4, FEC_5_6, FEC_7_8, FEC_8_9, FEC_3_5, FEC_4_5, FEC_9_10,
		FEC_6_7 };
	if (f == 15) return FEC_NONE;
	return f >= 0 && f < (int)(sizeof t / sizeof t[0]) ? t[f] : FEC_AUTO;
}
static int modulatie_linux(int m) {
	return m == 1 ? QPSK : m == 2 ? PSK_8 : m == 4 ? APSK_16 : m == 5 ? APSK_32 : -1;
}
static uint32_t rolloff_linux(int r) { return r == 0 ? ROLLOFF_35 : r == 1 ? ROLLOFF_25 : r == 2 ? ROLLOFF_20 : ROLLOFF_AUTO; }
static uint32_t pilot_linux(int p) { return p == 0 ? PILOT_OFF : p == 1 ? PILOT_ON : PILOT_AUTO; }

static int acordeaza(int fe, uint32_t if_khz, uint32_t rata_ksym, long termen, uint32_t sr_sym, const ParamAcord *pa) {
	struct dtv_property p[10];
	memset(p, 0, sizeof p);
	int n = 0;
	int mod = pa ? modulatie_linux(pa->modulatie) : -1;
	p[n++].cmd = DTV_CLEAR;
	p[n].cmd = DTV_DELIVERY_SYSTEM; p[n++].u.data = pa && pa->sistem == 0 ? SYS_DVBS : SYS_DVBS2;
	p[n].cmd = DTV_FREQUENCY; p[n++].u.data = if_khz;
	p[n].cmd = DTV_SYMBOL_RATE; p[n++].u.data = sr_sym;
	p[n].cmd = DTV_INNER_FEC; p[n++].u.data = pa ? fec_linux(pa->fec) : FEC_AUTO;
	/* BSC0512A: cu parametrii din catalog modulatia ia locul inversiunii (DTV_CLEAR o lasa oricum pe automat) */
	if (mod >= 0) { p[n].cmd = DTV_MODULATION; p[n++].u.data = (uint32_t)mod; }
	else { p[n].cmd = DTV_INVERSION; p[n++].u.data = INVERSION_AUTO; }
	p[n].cmd = DTV_ROLLOFF; p[n++].u.data = pa ? rolloff_linux(pa->rolloff) : ROLLOFF_AUTO;
	p[n].cmd = DTV_PILOT; p[n++].u.data = pa ? pilot_linux(pa->pilot) : PILOT_AUTO;
	if (flux_implicit(fe)) { p[n].cmd = DTV_STREAM_ID; p[n++].u.data = 0x04000000u; }   /* AS236: fluxul 0, PLS Gold 0 (pe DM820 0xFFFFFFFF dadea tune timeout) */
	p[n++].cmd = DTV_TUNE;
	struct dtv_properties ps = { (uint32_t)n, p };
	struct dvb_frontend_event ev;
	while (ioctl(fe, FE_GET_EVENT, &ev) == 0) { }
	pasi_facute++;
	if (ioctl(fe, FE_SET_PROPERTY, &ps) < 0) {
		linie("JURNAL pasi-acordare %u %u %d", if_khz, rata_ksym, errno);
		if (++pasi_caderi >= 3 && !cerere_oprire) { linie("EROARE 1 frontend-acordare"); cerere_oprire = 1; }
		return 0;
	}
	pasi_caderi = 0;
	ultima_blocare_ms = 0;
	uint64_t t0 = ms_acum();
	long ms = termen > 0 ? termen : asteptare_ms(rata_ksym);
	while (!cerere_oprire) {
		fe_status_t st = 0;
		if (ioctl(fe, FE_READ_STATUS, &st) == 0 && (st & FE_HAS_LOCK)) {
			ultima_blocare_ms = ms_acum() - t0;
			ultimul_snr = 0;
			ioctl(fe, FE_READ_SNR, &ultimul_snr);
			if (rata_ksym) blocare_masurata(ultima_blocare_ms, rata_ksym);
			return 1;
		}
		if (ms_acum() - t0 >= (uint64_t)ms) break;
		dormi_ms(10);
	}
	return 0;
}

/* o acordare din pas in pas: rata ceruta, termenul de acum */
static int acordeaza_pas(int fe, uint32_t if_khz, uint32_t rata_ksym) {
	return acordeaza(fe, if_khz, rata_ksym, 0, rata_ksym * 1000u, NULL);
}

static uint32_t rata_obisnuita_peste(uint32_t r) {
	uint32_t ales = 0;
	for (size_t i = 0; i < sizeof RATE_OBISNUITE / sizeof RATE_OBISNUITE[0]; i++) {
		uint32_t o = RATE_OBISNUITE[i];
		if (o > r && o <= r * 103u / 100u && (!ales || o < ales)) ales = o;
	}
	return ales;
}

/* BSC0512A (AS554, Novaler 4K PRO, 3,0E C): avl62x1 se blocheaza pe o purtatoare de la -9 la +12 MHz de centrul ei, mult
 * peste raza presupusa de pasi, deci aceeasi purtatoare iesea de doua ori pe aceeasi polarizare (3722 R si 3733 R, 10,9 MHz
 * departe, la 16,9 MS) si o data pe polarizarea pereche (3729 L vazut si pe R: scanarea a pus 56 de canale in plus).
 * Pe aceeasi polarizare: doua purtatoare reale nu pot avea centrele mai apropiate de (r1 + r2) / 2 (fiecare ocupa r x
 * (1 + rolloff)); cu rezerva pentru centrele masurate din pasi (+-3,5 MHz), una mai apropiata de 0,8 x (r1 + r2) / 2 e
 * aceeasi. Pe polarizarea circulara pereche (L-R): la +-r/2 si rata +-2% e scurgerea celei gasite deja, daca SNR-ul ei nu
 * e clar mai bun (PASI_SCURGERE_SNR, pe 0-255); una clar mai buna se spune si ea, iar interfata o tine pe cea mai buna.
 * Numai L-R: la H-V (Ku liniar) exista transpondere reale pe aceeasi frecventa si rata pe ambele polarizari, iar un LNB
 * liniar nu lasa scurgeri care sa se blocheze. O cunoscuta din catalog pe polarizarea ei se spune mereu. */
#define PASI_SCURGERE_SNR 24

static int dublura_fizica(uint32_t f, uint32_t rata, uint32_t pol) {
	for (int i = 0; i < nr_gasite; i++) {
		if (gasite[i].polarizare != pol) continue;
		uint32_t d = gasite[i].frecventa_khz > f ? gasite[i].frecventa_khz - f : f - gasite[i].frecventa_khz;
		if (10u * d < 4u * (rata + gasite[i].rata_ksym)) return i + 1;   /* d < 0,8 x (r1 + r2) / 2 */
	}
	return 0;
}

static int scurgere_pol(uint32_t f, uint32_t rata, uint32_t pol, unsigned snr) {
	if (lo_polarizare == 2) return 0;
	if (pol < 2u) return 0;           /* numai circulara (L-R) */
	uint32_t pereche = pol ^ 1u;
	for (int i = 0; i < nr_gasite; i++) {
		if (gasite[i].polarizare != pereche) continue;
		uint32_t r = gasite[i].rata_ksym > rata ? gasite[i].rata_ksym : rata;
		uint32_t d = gasite[i].frecventa_khz > f ? gasite[i].frecventa_khz - f : f - gasite[i].frecventa_khz;
		uint32_t dr = gasite[i].rata_ksym > rata ? gasite[i].rata_ksym - rata : rata - gasite[i].rata_ksym;
		if (2u * d <= r && dr * 50u <= r && snr < (unsigned)gasite[i].snr + PASI_SCURGERE_SNR) return i + 1;
	}
	return 0;
}

/* o purtatoare blocata la (if_khz, rata): o spune o data (si cand o trecere vecina, peste pragul benzii, a vazut-o) */
static void gasita(const Trecere *t, uint32_t if_khz, uint32_t rata, int din_lista) {
	if (rata < rata_min_ceruta_ksym || rata > rata_max_ceruta_ksym) return;
	uint32_t f = real_din_if(if_khz, t);
	unsigned snr = (unsigned)(ultimul_snr >> 8);
	int k;
	ocupa(if_khz, rata);
	if (e_dublura(f, rata, t->polarizare) || nr_gasite >= MAX_GASITE) return;
	if (!din_lista && (k = dublura_fizica(f, rata, t->polarizare))) {
		linie("JURNAL pasi-dublura %u %u %c aceeasi-cu %u %u", f, rata, "HVLR"[t->polarizare], gasite[k - 1].frecventa_khz,
		      gasite[k - 1].rata_ksym);
		return;
	}
	if (!din_lista && (k = scurgere_pol(f, rata, t->polarizare, snr))) {
		linie("JURNAL pasi-scurgere %u %u %c snr %u din %u %c snr %u", f, rata, "HVLR"[t->polarizare], snr,
		      gasite[k - 1].frecventa_khz, "HVLR"[gasite[k - 1].polarizare], (unsigned)gasite[k - 1].snr);
		return;
	}
	gasite[nr_gasite].frecventa_khz = f;
	gasite[nr_gasite].rata_ksym = rata;
	gasite[nr_gasite].polarizare = t->polarizare;
	gasite[nr_gasite].snr = (uint16_t)snr;
	gasite[nr_gasite].lista = (uint8_t)(din_lista ? 1 : 0);
	nr_gasite++;
	linie("JURNAL pasi-gasit %u %u %s", f, rata, din_lista ? "lista" : "noua");
	linie("TP %u %u -1 %c %u %u", f, rata, "HVLR"[t->polarizare], if_khz, snr);
}

/* Citirile sr0 din felii vecine pot deplasa aceeasi purtatoare. Criteriul larg
 * este numai al acestei cai; catalogul si acordarile pe rate isi pastreaza toleranta. */
static void gasita_driver(const Trecere *t, uint32_t if_khz, uint32_t rata, uint32_t centru) {
	if (rata_max_explicit && (rata < rata_min_ceruta_ksym || rata > rata_max_ceruta_ksym)) return;
	uint32_t f = real_din_if(if_khz, t);
	uint32_t dist = if_khz > centru ? if_khz - centru : centru - if_khz;
	int ales = -1;
	ocupa(if_khz, rata);
	for (int i = 0; i < nr_gasite; i++) {
		if (gasite[i].polarizare != t->polarizare || !gasite[i].driver_centru_if) continue;
		uint32_t r = rata < gasite[i].rata_ksym ? rata : gasite[i].rata_ksym;
		uint32_t dr = rata > gasite[i].rata_ksym ? rata - gasite[i].rata_ksym : gasite[i].rata_ksym - rata;
		uint32_t d = f > gasite[i].frecventa_khz ? f - gasite[i].frecventa_khz : gasite[i].frecventa_khz - f;
		if (r && (uint64_t)dr * 100u <= r && (uint64_t)d * 100u < (uint64_t)r * 135u) {
			if (dist >= gasite[i].driver_distanta) return;
			ales = i;
			break;
		}
	}
	unsigned snr = (unsigned)(ultimul_snr >> 8);
	if (ales < 0) {
		if (e_dublura_filtrata(f, rata, t->polarizare, 1) || scurgere_pol(f, rata, t->polarizare, snr) || nr_gasite >= MAX_GASITE) return;
		ales = nr_gasite++;
	}
	gasite[ales].frecventa_khz = f;
	gasite[ales].rata_ksym = rata;
	gasite[ales].polarizare = t->polarizare;
	gasite[ales].snr = (uint16_t)snr;
	gasite[ales].driver_centru_if = centru;
	gasite[ales].driver_distanta = dist;
	linie("TP %u %u -1 %c %u %u DRIVER %u", f, rata, "HVLR"[t->polarizare], if_khz, snr, centru);
}

/* purtatoare noua, blocata la c cu rata ceruta r: centrul din doua acordari la +-4/7 din raza de prindere (fiecare
 * spune de ce parte e centrul). Rata adevarata e intre r si ~1,03 r, iar o rata ceruta PESTE cea adevarata nu se mai
 * blocheaza: se spune numai o rata la care s-a blocat (r sau r x 1,015), ori valoarea obisnuita de deasupra ei, daca se
 * blocheaza si ea (scanarea acordeaza apoi cu rata spusa) */
static void masoara_noua(int fe, const Trecere *t, uint32_t c, uint32_t r) {
	uint16_t snr = ultimul_snr;
	uint32_t p = prindere_khz(r), d = p * 4u / 7u;
	int sus = c + d <= IF_MAX_KHZ ? !cerere_oprire && acordeaza_pas(fe, c + d, r) : 1;
	int jos = c >= IF_MIN_KHZ + d ? !cerere_oprire && acordeaza_pas(fe, c - d, r) : 1;
	uint32_t centru = c;
	if (sus && !jos) centru = c + p - d / 2u;
	else if (jos && !sus) centru = c - p + d / 2u;
	if (centru < IF_MIN_KHZ) centru = IF_MIN_KHZ;
	if (centru > IF_MAX_KHZ) centru = IF_MAX_KHZ;
	if (limite_rf && (centru < t->if_start || centru > t->if_stop)) return;
	uint32_t rata = r, sus_r = r * 1015u / 1000u;
	if (!cerere_oprire && acordeaza_pas(fe, centru, sus_r)) rata = sus_r;
	uint32_t o = rata_obisnuita_peste(rata);
	if (o && !cerere_oprire && acordeaza_pas(fe, centru, o)) rata = o;
	ultimul_snr = snr;
	gasita(t, centru, rata, 0);
}

/* Count the partial last slice too, even if it is the entire requested window. */
static uint32_t felii_driver(const Trecere *t) {
	return (t->if_stop - t->if_start + PASI_DRIVER_PAS_KHZ - 1u) / PASI_DRIVER_PAS_KHZ;
}

static uint64_t plan_trecere(const Trecere *t) {
	if (driver_oarba > 0) return felii_driver(t);
	return ramase_plan(t);
}

static void *lucru_pasi(void *arg) {
	(void)arg;
	int fe = open(cale_frontend, O_RDWR | O_NONBLOCK);
	if (fe < 0) { linie("EROARE 1 frontend-deschidere"); cod_lucru = 1; lucru_terminat = 1; return NULL; }
	uint64_t total = 0;
	for (int i = 0; i < nr_treceri; i++) total += (uint64_t)cunoscute_pe_trecere(&treceri[i]) + ramase_plan(&treceri[i]);
	if (driver_poate && driver_oarba == 0) linie("JURNAL pasi-driver poarta deschisa (nim_sockets: Supports_Blind_Scan)");
	linie("JURNAL pasi rate %d cunoscute %d asteptare-ms %ld acordari %llu", nr_rate_pasi, nr_cunoscute, pasi_ms,
	      (unsigned long long)total);
	linie("JURNAL pasi-tuner %s sursa %s", *tuner_pasi ? tuner_pasi : "-", sursa_asteptare);
	khz_total = total ? total : 1;
	linie("PORNIT %d %llu", nr_treceri, (unsigned long long)khz_total);
	uint64_t ramas_altele = total;
	int driver_probat = 0;
	for (int i = 0; i < nr_treceri && !cerere_oprire; i++) {
		Trecere *t = &treceri[i];
		trecere_curenta = i;
		nr_ocupat = 0;
		uint64_t tt = ms_acum(), facute0 = pasi_facute;
		int n_cun = cunoscute_pe_trecere(t);
		uint64_t plan_t = plan_trecere(t);
		ramas_altele = 0;
		for (int j = i + 1; j < nr_treceri; j++)
			ramas_altele += (uint64_t)cunoscute_pe_trecere(&treceri[j]) + plan_trecere(&treceri[j]);
		pune_lnb(fe, t, i == 0);
		linie("TRECERE %d %c %u %u %u", i + 1, t->eticheta, t->ton22k, t->if_start, t->if_stop);
		/* (1) cunoscutele satelitului, la frecventa si rata lor */
		for (int k = 0; k < nr_cunoscute && !cerere_oprire; k++) {
			uint32_t ik;
			if (!cunoscuta_pe_trecere(k, t, &ik)) continue;
			n_cun--;
			if (!e_dublura(cunoscute[k].f_khz, cunoscute[k].rata_ksym, t->polarizare) && liber(ik, ik + 1)) {
				uint32_t rc = cunoscute[k].rata_ksym * PASI_RATA_JOS / 1000u;
				/* BSC0512A: cu parametrii din catalog (ca enigma2) si rata exacta; apoi, daca nu s-a blocat, automat */
				int b = 0;
				if (cunoscute[k].are_pa)
					b = acordeaza(fe, ik, cunoscute[k].rata_ksym, termen_cunoscuta(rc), cunoscute[k].rata_ksym * 1000u,
						&cunoscute[k].pa);
				if (!b && !cerere_oprire)
					b = acordeaza(fe, ik, rc, cunoscute[k].are_pa ? asteptare_ms(rc) : termen_cunoscuta(rc), rc * 1000u, NULL);
				if (b) {
					gasita(t, ik, cunoscute[k].rata_ksym, 1);
					if (ik_proba == 0) { ik_proba = ik; rata_proba = cunoscute[k].rata_ksym; }
				}
			}
			progres_pasi(ramas_altele + (uint64_t)n_cun + plan_t);
		}
		/* (2a) BSC0512A: proba cautarii oarbe a driverului, o data, pe prima cunoscuta blocata */
		if (driver_poate && driver_oarba == 0 && ik_proba && !cerere_oprire) {
			uint32_t fc = 0, src = 0;
			int b = acordeaza(fe, ik_proba, 0, PASI_DRIVER_MS, 0, NULL);
			if (b) citeste_acordarea(fe, &fc, &src);
			uint32_t rk = src / 1000u;
			uint32_t dr = rk > rata_proba ? rk - rata_proba : rata_proba - rk;
			uint32_t df = fc > ik_proba ? fc - ik_proba : ik_proba - fc;
			driver_oarba = b && rk && dr * 100u <= 3u * rata_proba && 2u * df <= rata_proba ? 1 : -1;
			linie("JURNAL pasi-driver proba %u %u blocat %d citit %u %u %s", ik_proba, rata_proba, b, fc, src,
			      driver_oarba > 0 ? "merge" : "nu");
			if (driver_oarba > 0) {
				plan_t = plan_trecere(t);
				ramas_altele = 0;
				for (int j = i + 1; j < nr_treceri; j++)
					ramas_altele += (uint64_t)cunoscute_pe_trecere(&treceri[j]) + plan_trecere(&treceri[j]);
			}
		}
		/* Without a known lock, probe each slice at SR=0. Only valid readback
		 * confirms the driver. Keep the fixed-rate fallback in the plan until then. */
		if (driver_oarba > 0 || (driver_poate && driver_oarba == 0 && !ik_proba)) {
			const uint32_t pas = PASI_DRIVER_PAS_KHZ, pasi_t = felii_driver(t);
			for (uint32_t k = 0; k < pasi_t && !cerere_oprire; k++) {
				uint32_t start = t->if_start + k * pas;
				uint32_t ramas = t->if_stop - start;
				uint32_t c = start + (ramas < pas ? ramas : pas) / 2u;
				linie("FRECVENTA %u", real_din_if(c, t));
				if (liber(c, c + 1)) {
					uint32_t fc = 0, src = 0;
					int proba = driver_oarba == 0;
					if (proba) pasi_caderi = 0;
					driver_probat = 1;
					int b = acordeaza(fe, c, 0, PASI_DRIVER_MS, 0, NULL);
					if (proba && pasi_caderi) {
						/* Un ioctl sr0 refuzat nu este o eroare a acordarilor obisnuite. */
						driver_oarba = -1;
						pasi_caderi = 0;
						linie("JURNAL pasi-driver proba-fara-catalog refuzata, continui pe rate");
						break;
					}
					if (b) {
						citeste_acordarea(fe, &fc, &src);
						uint32_t rk = src / 1000u;
						if (fc >= t->if_start && fc <= t->if_stop && rk >= (rata_max_explicit ? 100u : 500u) &&
							rk <= (rata_max_explicit ? 70000u : 45000u)) {
							if (driver_oarba == 0) {
								driver_oarba = 1;
								linie("JURNAL pasi-driver proba-fara-catalog %u %u merge", fc, rk);
								ramas_altele = 0;
								for (int j = i + 1; j < nr_treceri; j++)
									ramas_altele += (uint64_t)cunoscute_pe_trecere(&treceri[j]) + plan_trecere(&treceri[j]);
							}
							linie("JURNAL pasi-driver gasit %u %u la %u", fc, rk, c);
							gasita_driver(t, fc, rk, c);
							/* Skip full slices covered by the carrier, including roll-off. */
							uint32_t sfarsit = fc + rk * 7u / 10u;
							if (sfarsit > start + pas)
								k += (sfarsit - start - pas) / pas;
						} else {
							linie("JURNAL pasi-driver citire-respinsa %u %u la %u", fc, src, c);
						}
					}
				}
				progres_pasi(ramas_altele + (k + 1u < pasi_t ? pasi_t - k - 1u : 0) + (driver_oarba ? 0 : plan_t));
			}
			if (driver_oarba > 0 || cerere_oprire) {
				linie("JURNAL trecere %d ms %llu gasite %d acordari %llu", i + 1, (unsigned long long)(ms_acum() - tt), nr_gasite,
				      (unsigned long long)(pasi_facute - facute0));
				continue;
			}
		}
		/* (2) ratele, din pas in pas, numai unde mai incape o purtatoare */
		for (int k = 0; k < nr_rate_pasi && !cerere_oprire; k++) {
			uint32_t r = rate_pasi[k], pas = pas_pasi(r);
			for (uint32_t c = primul_centru(t, pas); c <= ultimul_centru(t, pas) && !cerere_oprire; c = pas_urmator(t, c, pas)) {
				linie("FRECVENTA %u", real_din_if(c, t));
				if (!merita(c, r, t)) continue;
				if (acordeaza_pas(fe, c, r)) masoara_noua(fe, t, c, r);
				progres_pasi(ramas_altele + ramase(t, k, pas_urmator(t, c, pas)));
			}
		}
		linie("JURNAL trecere %d ms %llu gasite %d acordari %llu", i + 1, (unsigned long long)(ms_acum() - tt), nr_gasite,
		      (unsigned long long)(pasi_facute - facute0));
	}
	if (!cerere_oprire) { khz_facuti = khz_total; scrie_progres(0); }
	linie("JURNAL pasi-sfarsit asteptare-ms %ld blocari %d cea-mai-lunga-ms %ld sursa %s driver %s", pasi_ms, blocari_masurate,
	      blocare_max_ms, sursa_asteptare, driver_oarba > 0 ? "da" : driver_oarba < 0 ? "nu" :
	      driver_probat ? "neconfirmat" : driver_poate ? "neprobat" : "fara");
	close(fe);
	lucru_terminat = 1;
	return NULL;
}

/* ---------------------------------------------------------------- --masoara (calea "pasi", fara cautare)
 * Pe un transponder stiut si prins (frecventa reala, rata, polarizarea), masoara purtarea tunerului, ca sa stim ce sa-i
 * cerem la cautare fara sa ghicim (BSC0512A: pragurile de pe H8.2H Plus nu se potriveau pe avl62x1):
 *   blocarea   timpul de blocare la frecventa si rata stiute (termen 3 s), de trei ori;
 *   citit      ce spune driverul dupa blocare (DTV_FREQUENCY, DTV_SYMBOL_RATE): frecventa si rata reale sau cele cerute;
 *   rata       blocarea cu rata ceruta intre 70% si 120% din cea adevarata (cat de lata e fereastra ratei);
 *   frecventa  blocarea cu frecventa mutata cu 0,5-12 MHz (cat de departe de centru mai prinde);
 *   oarba      acordari "oarbe": rata 0, apoi rata = latimea ferestrei / 1000 cu frecventa la marginea ei (cum cer unele
 *              drivere cautarea lor), cu frecventa si rata citite dupa blocare.
 * Randuri: "JURNAL masoara <fel> <valoare> <blocat 0/1> <ms> <frecventa_citita_khz> <rata_citita_sym>". */
static void citeste_acordarea(int fe, uint32_t *f, uint32_t *sr) {
	struct dtv_property p[2];
	struct dtv_properties ps = { 2, p };
	memset(p, 0, sizeof p);
	p[0].cmd = DTV_FREQUENCY;
	p[1].cmd = DTV_SYMBOL_RATE;
	*f = *sr = 0;
	if (ioctl(fe, FE_GET_PROPERTY, &ps) == 0) { *f = p[0].u.data; *sr = p[1].u.data; }
}

static struct { uint32_t f_khz, rata_ksym, pol; int cerut; } masurat = { 0, 0, 0, 0 };   /* cerut = --masoara dat */

static void masoara_un(int fe, const char *fel, long valoare, uint32_t if_khz, uint32_t rata_ksym, uint32_t sr_sym, long termen) {
	uint32_t f = 0, sr = 0;
	pasi_caderi = 0;   /* o acordare refuzata de driver (rata 0, rata mica) e un raspuns, nu o cadere care opreste */
	int b = !cerere_oprire && acordeaza(fe, if_khz, rata_ksym, termen, sr_sym, NULL);
	if (b) citeste_acordarea(fe, &f, &sr);
	linie("JURNAL masoara %s %ld %d %llu %u %u", fel, valoare, b, b ? (unsigned long long)ultima_blocare_ms : 0ull, f, sr);
}

static void *lucru_masoara(void *arg) {
	(void)arg;
	int fe = open(cale_frontend, O_RDWR | O_NONBLOCK);
	if (fe < 0) { linie("EROARE 1 frontend-deschidere"); cod_lucru = 1; lucru_terminat = 1; return NULL; }
	Trecere t;
	memset(&t, 0, sizeof t);
	t.polarizare = masurat.pol;
	t.eticheta = "HVLR"[masurat.pol];
	/* banda: un oscilator = una; doua (universal) = inalta de la 11,7 GHz */
	t.ton22k = lo_jos_mhz != lo_sus_mhz && masurat.f_khz >= 11700000u;
	t.if_start = IF_MIN_KHZ;
	t.if_stop = IF_MAX_KHZ;
	treceri[0] = t;
	trecere_curenta = 0;
	uint32_t ik = 0, r = masurat.rata_ksym;
	if (if_din_real(masurat.f_khz, &t, &ik) || ik < IF_MIN_KHZ || ik > IF_MAX_KHZ) {
		linie("EROARE 2 masoara-in-afara-benzii");
		cod_lucru = 1;
		close(fe);
		lucru_terminat = 1;
		return NULL;
	}
	pasi_ms_cerut = 1;   /* masuratorile nu schimba termenul */
	linie("PORNIT 1 1");
	pune_lnb(fe, &t, 1);
	linie("JURNAL masoara-tinta %u %u %c if %u tuner %s", masurat.f_khz, r, t.eticheta, ik, *tuner_pasi ? tuner_pasi : "-");
	long t0 = 0;
	for (int k = 0; k < 3 && !cerere_oprire; k++) {
		masoara_un(fe, "blocarea", k + 1, ik, r, r * 1000u, 3000);
		if (ultima_blocare_ms && (long)ultima_blocare_ms > t0) t0 = (long)ultima_blocare_ms;
	}
	if (!t0) {
		/* fara blocare la frecventa si rata stiute (stins, alt satelit, semnal slab): restul n-ar masura nimic */
		linie("JURNAL masoara fara-blocare");
		close(fe);
		lucru_terminat = 1;
		return NULL;
	}
	long termen = t0 * 3 > 1000 ? t0 * 3 : 1000;
	static const int procente[] = { 70, 80, 85, 90, 94, 97, 99, 101, 103, 106, 110, 120 };
	for (size_t k = 0; k < sizeof procente / sizeof procente[0] && !cerere_oprire; k++) {
		uint32_t rc = r * (uint32_t)procente[k] / 100u;
		masoara_un(fe, "rata", procente[k], ik, rc, rc * 1000u, scalat_ms(termen, rc, 6000));
	}
	static const int abateri[] = { 500, 1000, 2000, 3000, 5000, 7000, 9000, 12000 };
	for (size_t k = 0; k < sizeof abateri / sizeof abateri[0] && !cerere_oprire; k++) {
		for (int semn = -1; semn <= 1 && !cerere_oprire; semn += 2) {
			long a = semn * abateri[k];
			uint32_t fc = (uint32_t)((long)ik + a);
			if (fc < IF_MIN_KHZ || fc > IF_MAX_KHZ) continue;
			masoara_un(fe, "frecventa", a, fc, r, r * 1000u, scalat_ms(termen, r, 6000));
		}
	}
	/* acordarile oarbe: rata 0 la frecventa stiuta; rata = latimea ferestrei / 1000 (40 MHz -> 40), frecventa la marginea
	 * de jos sau de sus a ferestrei; termen lung (o cautare a driverului poate tine secunde) */
	masoara_un(fe, "oarba-rata-0", 0, ik, 0, 0, 8000);
	if (ik >= IF_MIN_KHZ + 20000u) masoara_un(fe, "oarba-latime-jos", 40, ik - 20000u, 0, 40, 8000);
	if (ik + 20000u <= IF_MAX_KHZ) masoara_un(fe, "oarba-latime-sus", 40, ik + 20000u, 0, 40, 8000);
	masoara_un(fe, "oarba-rata-mica", 1000, ik, 0, 1000000u, 8000);
	masoara_un(fe, "blocarea", 4, ik, r, r * 1000u, 3000);
	close(fe);
	lucru_terminat = 1;
	return NULL;
}

/* ---------------------------------------------------------------- argumente */
static int citeste_trecere(const char *s) {
	if (nr_treceri >= MAX_TRECERI || !s) return -1;
	char pol = 0, rest = 0;
	unsigned ton = 0, a = 0, b = 0;
	if (sscanf(s, "%c,%u,%u,%u%c", &pol, &ton, &a, &b, &rest) != 4) return -1;
	const char *p = pol ? strchr("HVLR", toupper((unsigned char)pol)) : NULL;
	if (!p || ton > 1 || a < IF_MIN_KHZ || b > IF_MAX_KHZ || a >= b) return -1;
	Trecere *t = &treceri[nr_treceri++];
	t->polarizare = (uint32_t)(p - "HVLR");
	t->eticheta = *p;
	t->ton22k = ton;
	t->if_start = a;
	t->if_stop = b;
	return 0;
}

/* Argumentele comutatorului: 0 = nu e al lui, 1 = argument fara valoare, 2 = cu valoare (consumata), -1 = valoare
 * gresita (refuzata cu "argument-gresit", ca inainte). */
static int argument_diseqc(const char *a, const char *v) {
	static const char *const ordini[] = { "ct", "tc", "cut", "tcu", "uct", "tuc" };
	static const char *const pauze[] = {
		"--diseqc-pauza-intre-comenzi", "--diseqc-pauza-dupa-comanda", "--diseqc-pauza-dupa-toneburst",
		"--diseqc-pauza-inainte-secventa", "--diseqc-pauza-dupa-tensiune", "--diseqc-pauza-dupa-alimentare",
		"--diseqc-pauza-dupa-reset", "--diseqc-pauza-dupa-pornire", "--diseqc-pauza-dupa-ton-oprit",
		"--diseqc-pauza-dupa-ton"
	};
	long x;
	for (int k = 0; k < (int)(sizeof pauze / sizeof pauze[0]); k++) {
		if (strcmp(a, pauze[k])) continue;
		if (numar(v, &x) || x < 0 || x > 9999) return -1;
		diseqc_pauze[k] = x;
		return 2;
	}
	if (!strcmp(a, "--diseqc-port")) {
		if (numar(v, &x) || x < 0 || x > 3) return -1;
		diseqc_port = (int)x;
		return 2;
	}
	if (!strcmp(a, "--diseqc-octet")) {
		if (numar(v, &x) || x < 0xf0 || x > 0xff) return -1;
		diseqc_octet = (int)x;
		return 2;
	}
	if (!strcmp(a, "--toneburst")) {
		if (!v || (strcmp(v, "A") && strcmp(v, "B"))) return -1;
		toneburst = v[0] == 'B';
		return 2;
	}
	if (!strcmp(a, "--diseqc-necomis")) {
		if (numar(v, &x) || x < 0xf0 || x > 0xff) return -1;
		diseqc_necomis = (int)x;
		return 2;
	}
	if (!strcmp(a, "--diseqc-ordine")) {
		for (int k = 0; v && k < (int)(sizeof ordini / sizeof ordini[0]); k++)
			if (!strcmp(v, ordini[k])) { diseqc_ordine = k; return 2; }
		return -1;
	}
	if (!strcmp(a, "--diseqc-repetari")) {
		if (numar(v, &x) || x < 0 || x > 3) return -1;
		diseqc_repetari = (int)x;
		return 2;
	}
	if (!strcmp(a, "--diseqc-secventa-dubla")) { diseqc_secventa_dubla = 1; return 1; }
	return 0;
}

/* --cunoscut F_KHZ,RATA_KSYM,POL (POL H|V|L|R) si --rate R1,R2,... (kSym/s): numai pentru calea "pasi" */
static int citeste_cunoscut(const char *s) {
	unsigned f = 0, r = 0;
	char pol = 0, rest = 0;
	int sis = -1, mod = -1, fec = -1, rol = -1, pil = -1;
	if (!s || nr_cunoscute >= PASI_MAX_CUNOSCUTE) return -1;
	int n = sscanf(s, "%u,%u,%c,%d,%d,%d,%d,%d%c", &f, &r, &pol, &sis, &mod, &fec, &rol, &pil, &rest);
	if (n != 3 && n != 6 && n != 8) return -1;
	const char *p = strchr("HVLR", toupper((unsigned char)pol));
	if (!p || !pol || f < 1000000u || f > 30000000u || r < 100u || r > 70000u) return -1;
	if (n >= 6 && (sis < -1 || sis > 1 || mod < -1 || mod > 5 || fec < -1 || fec > 15 || rol < -1 || rol > 3 || pil < -1 || pil > 2))
		return -1;
	cunoscute[nr_cunoscute].f_khz = f;
	cunoscute[nr_cunoscute].rata_ksym = r;
	cunoscute[nr_cunoscute].pol = (uint32_t)(p - "HVLR");
	cunoscute[nr_cunoscute].are_pa = n >= 6 && sis >= 0;
	cunoscute[nr_cunoscute].pa.sistem = sis;
	cunoscute[nr_cunoscute].pa.modulatie = mod;
	cunoscute[nr_cunoscute].pa.fec = fec;
	cunoscute[nr_cunoscute].pa.rolloff = rol;
	cunoscute[nr_cunoscute].pa.pilot = pil;
	nr_cunoscute++;
	return 0;
}

/* --masoara F_KHZ,RATA_KSYM,POL: transponderul pe care se masoara tunerul (aceeasi forma ca --cunoscut) */
static int citeste_masurat(const char *s) {
	unsigned f = 0, r = 0;
	char pol = 0, rest = 0;
	if (!s || sscanf(s, "%u,%u,%c%c", &f, &r, &pol, &rest) != 3) return -1;
	const char *p = strchr("HVLR", toupper((unsigned char)pol));
	if (!p || !pol || f < 1000000u || f > 30000000u || r < 500u || r > 70000u) return -1;
	masurat.f_khz = f;
	masurat.rata_ksym = r;
	masurat.pol = (uint32_t)(p - "HVLR");
	masurat.cerut = 1;
	return 0;
}

static int citeste_rate(const char *s) {
	if (!s || !*s) return -1;
	int n = 0;
	const char *p = s;
	while (*p) {
		char *cap = NULL;
		errno = 0;
		long r = strtol(p, &cap, 10);
		if (errno || cap == p || r < 100 || r > 70000 || n >= PASI_MAX_RATE) return -1;
		rate_pasi[n++] = (uint32_t)r;
		if (*cap == ',') cap++;
		else if (*cap) return -1;
		p = cap;
	}
	nr_rate_pasi = n;
	return 0;
}

static int zavor_proces(void) {
	int fd = open(ZAVOR_PROCES, O_RDWR | O_CREAT | O_CLOEXEC, 0644);
	if (fd < 0) return -1;
	if (flock(fd, LOCK_EX | LOCK_NB)) { close(fd); return -1; }
	return fd;   /* ramane deschis pana la iesire */
}

int main(int argc, char **argv) {
	int sonda = 0, cere_usb = 0;
	long timp_max = 1200, asteapta_fe = 15;
	const char *cale_lib = NULL;

	for (int i = 1; i < argc; i++) {
		const char *a = argv[i];
		const char *v = (i + 1 < argc) ? argv[i + 1] : NULL;
		long x;
		if (!strcmp(a, "--versiune")) { linie("hds-blindscan %s", HDS_BLINDSCAN_VERSIUNE); return 0; }
		else if (!strcmp(a, "--sonda")) sonda = 1;
		else if (!strcmp(a, "--usb")) cere_usb = 1;
		else if (!strcmp(a, "--trecere")) { if (citeste_trecere(v)) { linie("EROARE 2 trecere-gresita"); return 2; } i++; }
		else if (!strcmp(a, "--tuner") && !numar(v, &x) && x >= 0 && x <= 255) { port_tuner = x; i++; }
		else if (!strcmp(a, "--lo-jos") && !numar(v, &x) && x > 0 && x < 30000) { lo_jos_mhz = (uint32_t)x; i++; }
		else if (!strcmp(a, "--lo-sus") && !numar(v, &x) && x > 0 && x < 30000) { lo_sus_mhz = (uint32_t)x; i++; }
		else if (!strcmp(a, "--lo-polarizare") && !numar(v, &x) && (x == 0 || x == 1)) { lo_polarizare = (int)x; i++; }
		else if (!strcmp(a, "--lo-circular") && !numar(v, &x) && x == 1) { lo_polarizare = 2; i++; }
		else if (!strcmp(a, "--felie") && !numar(v, &x) && x >= 0 && x <= 1200000) { felie_khz = (uint32_t)x; i++; }
		else if (!strcmp(a, "--timp-max") && !numar(v, &x) && x > 0 && x < 86400) { timp_max = x; i++; }
		else if (!strcmp(a, "--rata-min") && !numar(v, &x) && x >= 1 && x <= 45000) { rata_min_ceruta_ksym = (uint32_t)x; i++; }
		else if (!strcmp(a, "--sub1-sari-gol")) sub1_sari_gol = 1;
		else if (!strcmp(a, "--rata-max") && !numar(v, &x) && x >= 100 && x <= 70000) { rata_max_ceruta_ksym = (uint32_t)x; rata_max_explicit = 1; i++; }
		else if (!strcmp(a, "--pas-khz") && !numar(v, &x) && x >= 1000 && x <= 100000) { pas_cerut_khz = felie_khz = (uint32_t)x; i++; }
		else if (!strcmp(a, "--asteapta-frontend") && !numar(v, &x) && x >= 0 && x < 600) { asteapta_fe = x; i++; }
		else if (!strcmp(a, "--lib") && v) { cale_lib = v; i++; }
		else if (!strcmp(a, "--limite-rf")) limite_rf = 1;
		else if (!strcmp(a, "--pasi")) pasi_cerut = 1;
		else if (!strcmp(a, "--fara-driver")) driver_oarba = -1;
		else if (!strcmp(a, "--pasi-ms") && !numar(v, &x) && x >= 50 && x <= 2000) { pasi_ms = x; pasi_ms_cerut = 1; i++; }
		else if (!strcmp(a, "--masoara")) { if (citeste_masurat(v)) { linie("EROARE 2 masoara-gresit"); return 2; } i++; }
		else if (!strcmp(a, "--cunoscut")) { if (citeste_cunoscut(v)) { linie("EROARE 2 cunoscut-gresit"); return 2; } i++; }
		else if (!strcmp(a, "--rate")) { if (citeste_rate(v)) { linie("EROARE 2 rate-gresite"); return 2; } i++; }
		else if ((x = argument_diseqc(a, v)) > 0) i += (int)x - 1;
		else { linie("EROARE 2 argument-gresit"); return 2; }
	}
	if (diseqc_port >= 0 && diseqc_octet >= 0) { linie("EROARE 2 diseqc-dublu"); return 2; }
	if ((lo_jos_mhz < 7500) != (lo_sus_mhz < 7500)) { linie("EROARE 2 lo-amestecat"); return 2; }
	if (lo_polarizare == 1) for (int i = 0; i < nr_treceri; i++)
		if (treceri[i].polarizare > 1) { linie("EROARE 2 trecere-gresita"); return 2; }

	int usb = alege_frontend(port_tuner);
	if (usb < 0 || (cere_usb && !usb)) {
		linie("%s 1 frontend-deschidere", sonda ? "SONDA" : "EROARE");
		return sonda ? 0 : 1;
	}
	if (usb) {
		pasi_cerut = 1;
		linie("JURNAL frontend-usb %ld %s", port_tuner, cale_frontend);
	}
	RandProc r = {0};
	placa_aleasa = usb ? NULL : profil_placa(port_tuner, &r);
	if (r.gasit)
		linie("PROFIL %ld %ld 0x%lx %s 0x%lx 0x%x", r.port, r.i2c, r.adr_demod, r.nume_tuner, r.adr_tuner,
		      placa_aleasa ? placa_aleasa->gpio_reset : 0u);
	if (!pasi_cerut && !placa_aleasa && placa_hife(port_tuner)) {
		mod_hife = 1;
		linie("PROFIL %ld hife %s", port_tuner, nume_nim);
	}
	/* calea bibliotecii: placa cunoscuta, biblioteca cu simbolurile ei, tuner_used; ce lipseste = motivul, iar atunci (si
	 * cu --pasi) cautarea merge pe pasi, daca frontend-ul e de satelit */
	const char *motiv_lib = NULL;
	if (!mod_hife) {
		int lib = (r.gasit && placa_aleasa && !pasi_cerut) ? incarca_biblioteca(cale_lib) : 0;
		if (usb)                     motiv_lib = "frontend-deschidere";
		else if (pasi_cerut)         motiv_lib = "cerut";
		else if (!r.gasit)           motiv_lib = "proc-tuner-lipsa";
		else if (!placa_aleasa)      motiv_lib = "placa-necunoscuta";
		else if (lib == 1)           motiv_lib = "biblioteca-lipsa";
		else if (lib == 2)           motiv_lib = "simboluri-lipsa";
		else if (citeste_tuner_used() < 0) motiv_lib = "tuner-used-lipsa";
		char nume_fe[64] = "";
		if (motiv_lib && frontend_satelit(nume_fe, sizeof nume_fe)) {
			mod_pasi = 1;
			if (usb) snprintf(tuner_pasi, sizeof tuner_pasi, "%.40s", nume_fe);
			if (B.lib) { dlclose(B.lib); B.lib = NULL; }
			linie("PROFIL %ld pasi %s", port_tuner, nume_fe);
			linie("JURNAL pasi-motiv %s", usb ? "usb" : motiv_lib);
		}
	}

	if (mod_pasi) {
		asteptare_dupa_tuner(port_tuner);
		driver_poate = driver_oarba == 0 && nim_cautare_oarba(port_tuner);
		linie("JURNAL pasi-driver-capabil %d", driver_poate);
		/* BSC0512A: termenul de pornire al pasilor (pragul tunerului); interfata isi socoteste din el durata cautarii */
		linie("JURNAL pasi-asteptare-ms %ld tuner %s sursa %s", pasi_ms, *tuner_pasi ? tuner_pasi : "-", sursa_asteptare);
	}
	if (sonda && mod_pasi) {
		linie("JURNAL frontend-tinut %d", cine_tine_frontend());
		linie("SONDA 0 pasi");
		return 0;
	}
	if (sonda && mod_hife) {
		/* numai citiri: dispozitivul, numele tunerului, cine tine frontend-ul */
		linie("JURNAL frontend-tinut %d", cine_tine_frontend());
		linie("SONDA 0 hife");
		return 0;
	}
	if (sonda) {
		int tu = citeste_tuner_used();
		int fe = cine_tine_frontend();
		linie("JURNAL tuner-used %d frontend-tinut %d", tu, fe);
		if (motiv_lib) linie("SONDA 1 %s", motiv_lib);
		else           linie("SONDA 0 gata");
		if (B.lib) dlclose(B.lib);
		return 0;
	}

	if (masurat.cerut && !mod_pasi) { linie("EROARE 1 masoara-numai-pe-pasi"); return 1; }
	if (!nr_treceri && !masurat.cerut) { linie("EROARE 2 fara-treceri"); return 2; }
	if (!mod_hife && !mod_pasi && motiv_lib) { linie("EROARE 1 %s", motiv_lib); return 1; }
	if (zavor_proces() < 0) { linie("EROARE 1 alt-proces"); return 1; }

	/* enigma2 elibereaza frontend-ul la cateva secunde dupa oprirea canalului; peste o inregistrare nu pornim */
	int fe = cine_tine_frontend();
	if (fe) linie("JURNAL asteapta-frontend %d", fe);
	for (long n = 0; fe && n < asteapta_fe * 2; n++) {
		struct timespec ts = { 0, 500 * 1000 * 1000 };
		nanosleep(&ts, NULL);
		fe = cine_tine_frontend();
	}
	if (fe) { linie("EROARE 1 frontend-ocupat"); return 1; }

	if (!mod_pasi) for (int i = 0; i < nr_treceri; i++) khz_total += treceri[i].if_stop - treceri[i].if_start;

	sigset_t semnale;
	sigemptyset(&semnale);
	sigaddset(&semnale, SIGTERM);
	sigaddset(&semnale, SIGINT);
	sigaddset(&semnale, SIGHUP);
	sigaddset(&semnale, SIGPIPE);
	pthread_sigmask(SIG_BLOCK, &semnale, NULL);   /* mostenit de firul de lucru */

	uint64_t t0 = ms_acum();
	pthread_t fir;
	if (pthread_create(&fir, NULL, masurat.cerut ? lucru_masoara : mod_pasi ? lucru_pasi : mod_hife ? lucru_hife : lucru, NULL)) {
		linie("EROARE 1 fir");
		return 1;
	}

	while (!lucru_terminat) {
		struct timespec astept = { 0, 250 * 1000 * 1000 };
		int s = sigtimedwait(&semnale, NULL, &astept);
		if (s == SIGTERM || s == SIGINT || s == SIGHUP || s == SIGPIPE) cerere_oprire = 1;
		uint64_t trecut = ms_acum() - t0;
		if (!cerere_oprire && trecut > (uint64_t)timp_max * 1000u) { cerere_oprire = 1; oprit_de_paznic = 1; }
		if (trecut > ((uint64_t)timp_max + 300u) * 1000u) {
			/* biblioteca nu s-a intors nici dupa marja: tuner_used inapoi si iesim (ioctl-ul in curs se termina
			 * in nucleu inainte ca procesul sa dispara) */
			scrie_tuner_used(0);
			linie("EROARE 4 blocat");
			if (mod_hife) {
				alarm(2);  /* daca insusi ioctl-ul de anulare se blocheaza */
				termina_hife();
			}
			_exit(4);
		}
	}
	pthread_join(fir, NULL);
	if (cod_lucru) return 1;
	unsigned long long durata = (unsigned long long)(ms_acum() - t0);
	if (B.lib) dlclose(B.lib);
	if (cerere_oprire) {
		if (oprit_de_paznic) linie("JURNAL timp-depasit %ld", timp_max);
		linie("OPRIT %d %llu", nr_gasite, durata);
		return oprit_de_paznic ? 3 : 0;
	}
	linie("GATA %d %llu", nr_gasite, durata);
	return 0;
}
