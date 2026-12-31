/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hds-recodor-dm: recodarea unui canal in H.264 + AAC, intr-un flux TS, cu codorul placii Dreambox DM900 / DM920
 * (DMS0812A, 08.12.2026). Il cere pagina /tv a HdsWebControl pentru canalele HEVC intr-un browser fara HEVC
 * (Components/HdsTransmisie.py, TranscodareInTeava: GET /<referinta> pe 127.0.0.1:8002) si il poate cere orice player
 * din casa (http://<receptor>:8002/<referinta>). Componenta e scrisa de noi de la zero, libera (GPLv2).
 *
 * PORNIREA: ca transtreamproxy pe Vu+: serviciul hds-transcodare tine portul 8002 cu `busybox inetd`, iar
 * hds-transcodare-poarta (numai din reteaua de acasa) porneste acest program pentru fiecare legatura, cu socketul pe
 * fd 0 si 1. Un proces pe legatura; cand iese, nucleul inchide tot ce a deschis (codorul, decodorul, tunerul).
 *
 * DRUMUL:
 *  1. cererea: GET /<referinta>[?bitrate=..&width=..&height=..&framerate=..&sursa=live|fundal&decodor=N], cu
 *     Authorization (dat mai departe la /web/stream cand omul a pus parola interfetei in casa);
 *  2. locul: un singur codor pe placa (/dev/venc0). O cerere noua de la ACEEASI adresa (acelasi browser care schimba
 *     canalul, HdsTransmisie leaga fiecare loc de 127.0.0.11) opreste sesiunea veche si ii ia locul; de la alta adresa
 *     primeste pe loc 503 cu motivul;
 *  3. canalul: GET /web/stream?StreamService=<referinta> pe 127.0.0.1:80 (flux_transcodare_web.py): randul
 *     "+<demux>:<pid>:<tip>,..." si acordul tunerului, tinut cat sta legatura deschisa;
 *  4. PMT-ul serviciului, citit din demux (filtru de sectiune): codecul imaginii si al sunetului;
 *  5. codoarele: /dev/venc0 (H.264, 720p, 2,5 Mbit/s, fara cadre B) si /dev/aenc0 (AAC, 128 kbit/s), sursa "fundal"
 *     (decodorul codorului, nu televizorul), apoi pornite;
 *  6. decodorul codorului (implicit 2: video2, audio2): filtrele PCR / imagine / sunet pe demuxul canalului, spre el;
 *  7. bucla: descriptorii codoarelor (bucati din zona mmap) -> cadre H.264 si AAC ADTS -> TS (program 1: imaginea pe
 *     PID 0x100 cu PCR, sunetul pe 0x101, PAT/PMT la fiecare cadru de intrare) -> socket. Raspunsul 200 pleaca abia cu
 *     primul cadru de intrare (RAP), deci orice esec de pana atunci e un 503 cu motivul, iar /tv arata panoul VLC.
 *
 * "MAI BUN": elibereaza codorul cand browserul inchide (citirea socketului), cand tunerul e luat de televizor sau de
 * o inregistrare (/web/stream se inchide) si la orice semnal; un singur client, cu mesaj clar; timp limita la fiecare
 * pas si unul pentru tot inceputul (alarm, ca un pas blocat sa nu tina locul); nu vorbeste cu enigma2 decat prin
 * /web/stream si nu atinge decodoarele televizorului; memorie mica (un cadru si o coada de iesire de 2 MiB); daca
 * browserul nu tine pasul, cadrele se arunca pana la urmatorul cadru de intrare, codorul nu asteapta niciodata; daca
 * sunetul nu vine (codec pe care decodorul nu-l poate da codorului), pune cadre AAC de liniste, ca playerul din
 * browser sa porneasca totusi imaginea; jurnal scurt in /tmp/hds-recodor-dm.log (pasul care cade si errno).
 *
 * INTERFATA DRIVERULUI (bcm7439.ko, faptele de interfata sunt scrise in STADIU-DMS0812A, pasul 1): ioctl-uri de tip
 * 'v' cu argument prin pointer; citirea da un sir de descriptori, fiecare o bucata (deplasare + lungime) din zona
 * mmap a dispozitivului, cu timpii pe ceasul de 90 kHz; eliberarea = write() cu numarul descriptorilor folositi.
 *
 * Variabilele de mediu HDS_RDM_* sunt numai pentru probele de pe PC (dispozitive false, alt port pentru /web/stream).
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include <linux/dvb/dmx.h>
#include <linux/dvb/video.h>
#include <linux/dvb/audio.h>

/* ------------------------------------------------------------------ interfata codorului Dreambox */
#define RDM_TIP 'v'
#define RDM_PORNESTE      _IO(RDM_TIP, 128)
#define RDM_OPRESTE       _IO(RDM_TIP, 129)
#define RDM_DEBIT         _IOW(RDM_TIP, 130, unsigned int)   /* biti pe secunda */
#define RDM_REZOLUTIE     _IOW(RDM_TIP, 131, unsigned int)   /* 1 = 720x576, 2 = 1280x720, 3 = 1920x1080 */
#define RDM_CADRE_PE_S    _IOW(RDM_TIP, 132, unsigned int)   /* 1 = 25, 2 = 30, 3 = 50, 4 = 60 */
#define RDM_PROFIL        _IOW(RDM_TIP, 133, unsigned int)   /* 0 = main, 1 = high */
#define RDM_NIVEL         _IOW(RDM_TIP, 134, unsigned int)   /* 7 = 3.1, 8 = 3.2, 9 = 4.0 */
#define RDM_GOP_MS        _IOW(RDM_TIP, 135, unsigned int)   /* 0 = dupa cadrele B si P */
#define RDM_GOP_DESCHIS   _IOW(RDM_TIP, 136, unsigned int)
#define RDM_CADRE_B       _IOW(RDM_TIP, 137, unsigned int)
#define RDM_CADRE_P       _IOW(RDM_TIP, 138, unsigned int)
#define RDM_SURSA         _IOW(RDM_TIP, 140, unsigned int)   /* 0 = televizorul, 1 = intrarea HDMI, 2 = fundal */

#define SURSA_LIVE   0
#define SURSA_FUNDAL 2

#define ZONA_VIDEO (6u * 1024u * 1024u)
#define ZONA_SUNET (256u * 1024u)
#define CITIRE_DESCRIPTORI (72 * 224)  /* 16128: multiplu si de 72 (video), si de 64 (sunet) */

/* indicatorii descriptorului */
#define D_PTS_BUN       0x00000002u
#define D_INCEPUT_CADRU 0x00010000u
#define D_SFARSIT_CADRU 0x00080000u
#define D_METADATE      0x40000000u
#define DV_DTS_BUN      0x00000001u
#define DV_INTRARE      0x00010000u   /* cadru de intrare (RAP) */

struct bucata {                       /* 48 de octeti, ca pe ARM (size_t de 4) */
	uint32_t semne;
	uint32_t pts_original;
	uint64_t pts;                     /* 33 de biti, 90 kHz */
	uint64_t stc;
	uint32_t escr;
	uint16_t tic_pe_bit;
	int16_t shr;
	uint32_t loc;                     /* deplasarea in zona mmap */
	uint32_t lungime;
	uint32_t rezerva;
};

struct bucata_video {                 /* 72 de octeti */
	struct bucata c;
	uint32_t semne_video;
	uint64_t dts;
	uint8_t tip_unitate;
};

struct bucata_sunet {                 /* 64 de octeti */
	struct bucata c;
	uint32_t brut_loc;
	uint32_t brut_lungime;
	uint8_t tip_unitate;
};

_Static_assert(sizeof(struct bucata) == 48, "descriptorul comun are 48 de octeti");
_Static_assert(offsetof(struct bucata, pts) == 8, "pts la 8");
_Static_assert(offsetof(struct bucata, loc) == 32, "deplasarea la 32");
_Static_assert(offsetof(struct bucata, lungime) == 36, "lungimea la 36");
_Static_assert(sizeof(struct bucata_video) == 72, "descriptorul video are 72 de octeti");
_Static_assert(offsetof(struct bucata_video, dts) == 56, "dts la 56");
_Static_assert(sizeof(struct bucata_sunet) == 64, "descriptorul sunetului are 64 de octeti");

/* tipurile pentru driverul Dream (decoder.cpp al imaginii, masurat pe DM900: HEVC e 22, nu 7) */
#define TV_MPEG2 0
#define TV_H264 1
#define TV_MPEG4 4
#define TV_HEVC 22
#define TA_AC3 0
#define TA_MPEG 1
#define TA_DTS 2
#define TA_EAC3 7
#define TA_AAC 8
#define TA_AACHE 9

/* ------------------------------------------------------------------ TS */
#define PID_PMT 0x1000
#define PID_VIDEO 0x100
#define PID_SUNET 0x101
#define MASCA33 0x1FFFFFFFFull
#define PCR_IN_URMA 63000u            /* 0,7 s inaintea DTS-ului */
#define DURATA_AAC 1920u              /* 1024 de esantioane la 48 kHz, in 90 kHz */

/* ------------------------------------------------------------------ timpi (ms) */
#define CERERE_MS 3000
#define TERMEN_ANTET_MS 10000         /* HdsTransmisie asteapta 12 s (TERMEN_ANTET_TRANSCODARE_S) */
#define CANAL_MS 8000
#define PMT_MS 2500
#define FARA_IMAGINE_MS 5000
#define CLIENT_BLOCAT_MS 6000
#define LINISTE_DUPA 108000u          /* 1,2 s fara sunet (in 90 kHz) -> liniste */
#define PRELUARE_MS 6000

#define IESIRE_MAX (2u * 1024u * 1024u)
#define CADRU_MAX (2u * 1024u * 1024u)

/* ------------------------------------------------------------------ starea */
struct cadru {
	uint8_t *date;
	size_t n, cap;
	uint64_t pts, dts;
	int deschis, intrare;
};

static struct {
	/* cererea */
	char ref[160];
	char autorizare[512];
	char adresa[64];
	unsigned debit, rezolutie, cadre_pe_s, nivel, sursa, decodor;
	/* canalul */
	int web;                          /* legatura /web/stream */
	char web_linie[1024];
	size_t web_n;
	int web_antet_gata;
	int demux, pid_pmt, pid_video, pid_sunet, pid_pcr;
	int rand_web[5];                  /* ultimul rand "+": demux, PMT, imagine, sunet, PCR (pentru schimbari) */
	int tip_video, tip_sunet;
	const char *nume_video, *nume_sunet;
	unsigned sid;
	/* decodorul codorului */
	int fd_video, fd_sunet, fd_f_video, fd_f_sunet, fd_f_pcr;
	/* codoarele */
	int venc, aenc;
	uint8_t *zona_v, *zona_a;
	uint8_t *citire;
	/* iesirea */
	uint8_t *iesire;
	size_t i_inceput, i_sfarsit;
	int antet_trimis;
	uint8_t cc[3];
	struct cadru v;
	uint8_t sps[512];
	size_t sps_n;
	int sari_pana_la_intrare, plin_anuntat;
	uint64_t ultim_dts, prim_pts;
	int are_ultim_dts;
	uint64_t sunet_urmator;
	int sunet_vazut, liniste_pusa;
	uint8_t liniste[16];
	size_t liniste_n;
	/* timpi */
	long long pornit_ms, ultima_imagine_ms, ultima_scriere_ms;
	/* locul */
	int lacat;
	char motiv[400];
} S;

static volatile sig_atomic_t g_opreste;
static int g_teava[2] = {-1, -1};
static int g_jurnal = -1;

static long long acum_ms(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return (long long)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

/* a - b pentru timpii de 33 de biti (90 kHz), cu semn, si peste trecerea prin 2^33 */
static int64_t dif33(uint64_t a, uint64_t b)
{
	uint64_t d = (a - b) & MASCA33;
	return d >= (1ull << 32) ? (int64_t)d - (int64_t)(1ull << 33) : (int64_t)d;
}

static const char *mediu(const char *nume, const char *implicit)
{
	const char *v = getenv(nume);
	return v && *v ? v : implicit;
}

/* ------------------------------------------------------------------ jurnalul (scurt, in /tmp) */
static void jurnal_deschide(void)
{
	const char *cale = mediu("HDS_RDM_JURNAL", "/tmp/hds-recodor-dm.log");
	struct stat st;
	if (stat(cale, &st) == 0 && st.st_size > 64 * 1024) {
		char vechi[300];
		snprintf(vechi, sizeof(vechi), "%s.1", cale);
		rename(cale, vechi);
	}
	g_jurnal = open(cale, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
}

static void jurnal(const char *fmt, ...)
{
	char linie[600];
	time_t t = time(NULL);
	struct tm tm;
	localtime_r(&t, &tm);
	int n = snprintf(linie, sizeof(linie), "%02d.%02d %02d:%02d:%02d [%d] ", tm.tm_mday, tm.tm_mon + 1, tm.tm_hour,
		tm.tm_min, tm.tm_sec, (int)getpid());
	va_list a;
	va_start(a, fmt);
	n += vsnprintf(linie + n, sizeof(linie) - n - 1, fmt, a);
	va_end(a);
	if (n > (int)sizeof(linie) - 2)
		n = sizeof(linie) - 2;
	linie[n++] = '\n';
	if (g_jurnal >= 0 && write(g_jurnal, linie, n) < 0) {
		/* jurnalul nu e esential */
	}
}

/* ------------------------------------------------------------------ semnale */
static const char RASPUNS_TERMEN[] = "HTTP/1.0 503 Service Unavailable\r\nContent-Type: text/plain; charset=utf-8\r\n"
	"Connection: close\r\n\r\nRecodarea nu a pornit la timp pe receptor. / Transcoding did not start in time.\r\n";

static void la_semnal(int s)
{
	(void)s;
	g_opreste = 1;
	if (g_teava[1] >= 0) {
		char c = 1;
		if (write(g_teava[1], &c, 1) < 0) {
			/* teava plina: bucla a fost deja trezita */
		}
	}
}

static volatile sig_atomic_t g_in_curatenie;
static volatile sig_atomic_t g_antet_trimis;

static void la_alarma(int s)
{
	(void)s;
	/* un pas a ramas blocat: raspunsul 503 (daca n-a plecat 200) si iesirea; nucleul inchide dispozitivele */
	if (!g_antet_trimis && !g_in_curatenie && write(1, RASPUNS_TERMEN, sizeof(RASPUNS_TERMEN) - 1) < 0) {
		/* clientul a plecat */
	}
	_exit(2);
}

/* ------------------------------------------------------------------ raspunsuri de eroare */
static void raspunde_eroare(int cod, const char *ro, const char *en)
{
	if (!ro)
		ro = "";
	char t[900];
	const char *nume = cod == 400 ? "Bad Request" : cod == 404 ? "Not Found" : "Service Unavailable";
	int n = snprintf(t, sizeof(t), "HTTP/1.0 %d %s\r\nContent-Type: text/plain; charset=utf-8\r\nConnection: close\r\n"
		"Cache-Control: no-store\r\n\r\n%s / %s\r\n", cod, nume, ro, en);
	if (n > (int)sizeof(t))
		n = sizeof(t);
	size_t scris = 0;
	long long termen = acum_ms() + 2000;
	while (scris < (size_t)n && acum_ms() < termen) {
		ssize_t w = write(1, t + scris, n - scris);
		if (w > 0) {
			scris += w;
			continue;
		}
		if (w < 0 && (errno == EAGAIN || errno == EINTR)) {
			struct pollfd p = {1, POLLOUT, 0};
			poll(&p, 1, 200);
			continue;
		}
		break;
	}
	g_antet_trimis = 1;               /* alarma nu mai scrie peste el */
	jurnal("raspuns %d: %s", cod, ro);
}

static void raspunde_nu_porneste(void)
{
	char t[480];
	snprintf(t, sizeof(t), "Recodarea nu porneste pe receptor: %s", S.motiv);
	raspunde_eroare(503, t, "Transcoding does not start on the receiver");
}

/* ------------------------------------------------------------------ cererea clientului */
static int hex_cifra(int c)
{
	if (c >= '0' && c <= '9')
		return c - '0';
	c |= 0x20;
	return c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1;
}

static void decodeaza_url(char *s)
{
	char *d = s;
	for (; *s; s++) {
		if (*s == '%' && hex_cifra(s[1]) >= 0 && hex_cifra(s[2]) >= 0) {
			*d++ = (char)(hex_cifra(s[1]) * 16 + hex_cifra(s[2]));
			s += 2;
		} else
			*d++ = *s;
	}
	*d = 0;
}

/* referinta DVB: 10 campuri hexazecimale despartite de ':' (plus ':' la coada); -> 1 daca e buna */
static int ref_buna(char *ref, size_t cap)
{
	size_t n = strlen(ref);
	int campuri = 1;
	for (size_t i = 0; i < n; i++) {
		if (ref[i] == ':')
			campuri++;
		else if (hex_cifra((unsigned char)ref[i]) < 0)
			return 0;
	}
	if (campuri == 10 && n + 1 < cap) {
		ref[n] = ':';
		ref[n + 1] = 0;
		campuri++;
	}
	if (campuri != 11 || strncmp(ref, "1:0:", 4) != 0)
		return 0;
	return 1;
}

static unsigned rezolutie_pentru(int latime, int inaltime)
{
	if (latime <= 0 && inaltime <= 0)
		return 2;
	if (latime > 1280 || inaltime > 720)
		return 3;
	if (latime <= 720 && inaltime <= 576)
		return 1;
	return 2;
}

static unsigned cadre_pentru(int f)
{
	if (f >= 1000)
		f = (f + 500) / 1000;     /* 25000 -> 25, ca la parametrii serverului 8001 */
	switch (f) {
	case 30: case 29: return 2;
	case 50: return 3;
	case 60: case 59: return 4;
	default: return 1;
	}
}

static void parametru(const char *cheie, const char *val, int *latime, int *inaltime)
{
	long v = strtol(val, NULL, 10);
	if (!strcmp(cheie, "bitrate") && v > 0) {
		if (v < 100000)
			v *= 1000;            /* in kbit/s */
		if (v < 256000)
			v = 256000;
		if (v > 20000000)
			v = 20000000;
		S.debit = (unsigned)v;
	} else if (!strcmp(cheie, "width"))
		*latime = (int)v;
	else if (!strcmp(cheie, "height"))
		*inaltime = (int)v;
	else if (!strcmp(cheie, "framerate"))
		S.cadre_pe_s = cadre_pentru((int)v);
	else if (!strcmp(cheie, "sursa") || !strcmp(cheie, "source"))
		S.sursa = (!strcmp(val, "live") || !strcmp(val, "0")) ? SURSA_LIVE : SURSA_FUNDAL;
	else if (!strcmp(cheie, "decodor") && v >= 0 && v <= 3)
		S.decodor = (unsigned)v;
}

/* -> 0 cererea e buna; altfel a raspuns deja */
static int citeste_cererea(void)
{
	char c[8192];
	size_t n = 0;
	long long termen = acum_ms() + CERERE_MS;
	for (;;) {
		long long ramas = termen - acum_ms();
		if (ramas <= 0) {
			raspunde_eroare(400, "Cererea nu a venit la timp", "Request timeout");
			return -1;
		}
		struct pollfd p = {0, POLLIN, 0};
		if (poll(&p, 1, (int)ramas) <= 0)
			continue;
		ssize_t r = read(0, c + n, sizeof(c) - 1 - n);
		if (r <= 0) {
			jurnal("cererea: legatura inchisa inainte de cerere");
			return -1;
		}
		n += r;
		c[n] = 0;
		if (strstr(c, "\r\n\r\n") || strstr(c, "\n\n"))
			break;
		if (n >= sizeof(c) - 1) {
			raspunde_eroare(400, "Cererea e prea lunga", "Request too long");
			return -1;
		}
	}
	char metoda[8], tinta[2048];
	if (sscanf(c, "%7s %2047s", metoda, tinta) != 2 || strcmp(metoda, "GET") || tinta[0] != '/') {
		raspunde_eroare(400, "Cerere gresita (se asteapta GET /<referinta>)", "Bad request (GET /<service reference>)");
		return -1;
	}
	/* antetul Authorization, dat mai departe la /web/stream */
	for (char *l = strchr(c, '\n'); l && l[1]; l = strchr(l + 1, '\n')) {
		if (!strncasecmp(l + 1, "Authorization:", 14)) {
			char *v = l + 15;
			while (*v == ' ' || *v == '\t')
				v++;
			size_t k = strcspn(v, "\r\n");
			if (k < sizeof(S.autorizare)) {
				memcpy(S.autorizare, v, k);
				S.autorizare[k] = 0;
			}
		}
	}
	char *intrebare = strchr(tinta, '?');
	int latime = 0, inaltime = 0;
	if (intrebare) {
		*intrebare++ = 0;
		char *salv = NULL;
		for (char *p = strtok_r(intrebare, "&", &salv); p; p = strtok_r(NULL, "&", &salv)) {
			char *egal = strchr(p, '=');
			if (!egal)
				continue;
			*egal = 0;
			decodeaza_url(egal + 1);
			parametru(p, egal + 1, &latime, &inaltime);
		}
	}
	S.rezolutie = rezolutie_pentru(latime, inaltime);
	decodeaza_url(tinta + 1);
	if (strlen(tinta + 1) >= sizeof(S.ref) - 2) {
		raspunde_eroare(400, "Referinta e prea lunga", "Service reference too long");
		return -1;
	}
	strcpy(S.ref, tinta + 1);
	if (S.sursa != SURSA_LIVE && !ref_buna(S.ref, sizeof(S.ref))) {
		raspunde_eroare(400, "Referinta canalului e gresita", "Bad service reference");
		return -1;
	}
	if (S.sursa != SURSA_LIVE) {
		/* SID-ul (al patrulea camp) pentru filtrul PMT-ului */
		const char *p = S.ref;
		for (int i = 0; i < 3 && p; i++) {
			p = strchr(p, ':');
			if (p)
				p++;
		}
		S.sid = p ? (unsigned)strtoul(p, NULL, 16) : 0;
	}
	return 0;
}

static void adresa_clientului(void)
{
	struct sockaddr_storage a;
	socklen_t n = sizeof(a);
	strcpy(S.adresa, "?");
	if (getpeername(0, (struct sockaddr *)&a, &n) != 0)
		return;
	if (a.ss_family == AF_INET)
		inet_ntop(AF_INET, &((struct sockaddr_in *)&a)->sin_addr, S.adresa, sizeof(S.adresa));
	else if (a.ss_family == AF_INET6)
		inet_ntop(AF_INET6, &((struct sockaddr_in6 *)&a)->sin6_addr, S.adresa, sizeof(S.adresa));
	else if (a.ss_family == AF_UNIX)
		strcpy(S.adresa, "local");
}

/* ------------------------------------------------------------------ locul (un singur codor) */
/* "<pid> <adresa> <sosirea in ms, CLOCK_MONOTONIC>" din fisierul dat; pid 0 daca e gol */
struct cerere_loc {
	int pid;
	char adresa[64];
	long long sosire;
};

static void citeste_cererea_loc(int fd, struct cerere_loc *c)
{
	char t[160] = {0};
	memset(c, 0, sizeof(*c));
	ssize_t r = pread(fd, t, sizeof(t) - 1, 0);
	if (r > 0 && sscanf(t, "%d %63s %lld", &c->pid, c->adresa, &c->sosire) < 2)
		c->pid = 0;
}

static void scrie_cererea_loc(int fd)
{
	char t[160];
	int n = snprintf(t, sizeof(t), "%d %s %lld\n", (int)getpid(), S.adresa, S.pornit_ms);
	if (ftruncate(fd, 0) != 0 || pwrite(fd, t, n, 0) != n)
		jurnal("locul: nu pot scrie fisierul locului: %s", strerror(errno));
}

/* -> 1 daca cererea c a sosit dupa noi (cererea mai noua castiga) */
static int mai_noua(const struct cerere_loc *c)
{
	return c->sosire > S.pornit_ms || (c->sosire == S.pornit_ms && c->pid > (int)getpid());
}

/* -> 1 daca browserul a inchis legatura (fara sa consume ce a trimis) */
static int client_plecat(void)
{
	char c;
	ssize_t r = recv(0, &c, 1, MSG_PEEK | MSG_DONTWAIT);
	if (r == 0)
		return 1;
	if (r < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR && errno != ENOTSOCK)
		return 1;
	return 0;
}

/* Locul: flock pe fisierul locului, in care cel care il tine scrie pid, adresa si ora sosirii. Alta adresa = 503 pe loc.
   Aceeasi adresa (acelasi browser care schimba canalul): castiga cererea cea mai noua. Cea care asteapta se trece in
   fisierul "urmator" (numai daca e mai noua decat cine e acolo) si opreste sesiunea care tine locul, daca aceea e mai
   veche; renunta (503) cand vede o cerere mai noua, fie in locul ei, fie in "urmator" (browserul a cerut intre timp alt
   canal), sau cand browserul ei a plecat. -> 0 locul e al nostru; altfel a raspuns deja. */
static int ia_locul(void)
{
	const char *cale = mediu("HDS_RDM_LACAT", "/tmp/hds-recodor-dm.lock");
	S.lacat = open(cale, O_RDWR | O_CREAT | O_CLOEXEC, 0644);
	if (S.lacat < 0) {
		jurnal("locul: %s: %s", cale, strerror(errno));
		return 0;                 /* fara fisier se merge mai departe: codorul insusi refuza a doua deschidere */
	}
	if (flock(S.lacat, LOCK_EX | LOCK_NB) == 0) {
		scrie_cererea_loc(S.lacat);
		return 0;
	}
	char cale_urm[300];
	snprintf(cale_urm, sizeof(cale_urm), "%s.urmator", cale);
	int urm = -1, semnalat = 0, ucis = 0;
	long long inceput = acum_ms();
	for (;;) {
		struct cerere_loc t;
		citeste_cererea_loc(S.lacat, &t);
		if (t.pid > 1 && strcmp(t.adresa, S.adresa) != 0) {
			jurnal("locul: ocupat de %d (%s), cererea de la %s refuzata", t.pid, t.adresa, S.adresa);
			raspunde_eroare(503, "Codorul receptorului recodeaza acum alt canal pentru alt aparat",
				"The receiver's encoder is busy with another device");
			return -1;
		}
		if (t.pid > 1 && mai_noua(&t)) {
			jurnal("locul: l-a luat cererea %d a aceluiasi browser, mai noua", t.pid);
			raspunde_eroare(503, "Browserul a cerut intre timp alt canal", "A newer request of the same browser took the encoder");
			return -1;
		}
		if (urm < 0 && t.pid > 1) {
			urm = open(cale_urm, O_RDWR | O_CREAT | O_CLOEXEC, 0644);
			if (urm >= 0) {
				struct cerere_loc u;
				flock(urm, LOCK_EX);
				citeste_cererea_loc(urm, &u);
				if (u.pid <= 1 || !mai_noua(&u))
					scrie_cererea_loc(urm);
				flock(urm, LOCK_UN);
			}
		}
		if (urm >= 0) {
			struct cerere_loc u;
			citeste_cererea_loc(urm, &u);
			if (u.pid > 1 && u.pid != (int)getpid() && mai_noua(&u)) {
				jurnal("locul: cererea %d a aceluiasi browser e mai noua, renunt", u.pid);
				raspunde_eroare(503, "Browserul a cerut intre timp alt canal", "A newer request of the same browser is waiting");
				close(urm);
				return -1;
			}
		}
		if (t.pid > 1 && t.pid != semnalat) {
			/* acelasi browser schimba canalul: sesiunea veche se opreste, cea noua ii ia locul */
			jurnal("locul: preiau de la sesiunea %d (aceeasi adresa %s)", t.pid, t.adresa);
			kill(t.pid, SIGTERM);
			semnalat = t.pid;
			ucis = 0;
		}
		if (client_plecat()) {
			jurnal("locul: browserul a plecat cat asteptam locul");
			if (urm >= 0)
				close(urm);
			return -1;
		}
		long long dur = acum_ms() - inceput;
		if (dur > PRELUARE_MS) {
			jurnal("locul: sesiunea %d nu s-a oprit in %d ms", semnalat, PRELUARE_MS);
			raspunde_eroare(503, "Sesiunea veche de recodare nu se opreste", "The previous transcoding session does not stop");
			if (urm >= 0)
				close(urm);
			return -1;
		}
		if (semnalat && !ucis && t.pid == semnalat && dur > PRELUARE_MS - 2000) {
			kill(semnalat, SIGKILL);  /* numai pidul care tine chiar acum locul */
			ucis = 1;
		}
		usleep(50 * 1000);
		if (flock(S.lacat, LOCK_EX | LOCK_NB) == 0)
			break;
	}
	scrie_cererea_loc(S.lacat);
	if (urm >= 0)
		close(urm);
	return 0;
}

static void lasa_locul(void)
{
	if (S.lacat >= 0) {
		if (ftruncate(S.lacat, 0) != 0) {
			/* fisierul ramane cu pidul vechi; urmatorul il suprascrie */
		}
		close(S.lacat);           /* inchiderea elibereaza flock */
		S.lacat = -1;
	}
}

/* ------------------------------------------------------------------ canalul: /web/stream */
static int conecteaza_local(int port, int termen_ms)
{
	int s = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
	if (s < 0)
		return -1;
	struct sockaddr_in a;
	memset(&a, 0, sizeof(a));
	a.sin_family = AF_INET;
	a.sin_port = htons((uint16_t)port);
	a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
	if (connect(s, (struct sockaddr *)&a, sizeof(a)) != 0 && errno != EINPROGRESS) {
		close(s);
		return -1;
	}
	struct pollfd p = {s, POLLOUT, 0};
	int e = 0;
	socklen_t el = sizeof(e);
	if (poll(&p, 1, termen_ms) != 1 || getsockopt(s, SOL_SOCKET, SO_ERROR, &e, &el) != 0 || e) {
		close(s);
		errno = e ? e : ETIMEDOUT;
		return -1;
	}
	return s;
}

static int trimite_tot(int fd, const char *t, size_t n, int termen_ms)
{
	long long termen = acum_ms() + termen_ms;
	while (n) {
		ssize_t w = send(fd, t, n, MSG_NOSIGNAL);
		if (w > 0) {
			t += w;
			n -= w;
			continue;
		}
		if (w < 0 && (errno == EAGAIN || errno == EINTR) && acum_ms() < termen) {
			struct pollfd p = {fd, POLLOUT, 0};
			poll(&p, 1, 100);
			continue;
		}
		return -1;
	}
	return 0;
}

/* randul "+<demux>:<pid hex>:<tip>,..." -> 2 bun si altfel decat cel de dinainte, 1 bun si la fel, 0 gresit */
static int citeste_randul_pid(const char *r)
{
	if (r[0] != '+' || r[1] < '0' || r[1] > '9' || r[2] != ':')
		return 0;
	int demux = r[1] - '0', pmt = -1, video = -1, sunet = -1, pcr = -1;
	char copie[sizeof(S.web_linie)];
	size_t lung = strnlen(r + 3, sizeof(copie) - 1);
	memcpy(copie, r + 3, lung);
	copie[lung] = 0;
	char *salv = NULL;
	for (char *p = strtok_r(copie, ",", &salv); p; p = strtok_r(NULL, ",", &salv)) {
		char *dp = strchr(p, ':');
		if (!dp)
			continue;
		*dp = 0;
		int pid = (int)strtol(p, NULL, 16);
		const char *tip = dp + 1;
		if (pid < 0 || pid > 0x1fff)
			continue;
		if (!strcmp(tip, "pmt"))
			pmt = pid;
		else if (!strcmp(tip, "video") && video < 0)
			video = pid;
		else if (!strcmp(tip, "audio") && sunet < 0)
			sunet = pid;
		else if (!strcmp(tip, "pcr"))
			pcr = pid;
	}
	if (pmt < 0)
		return 0;
	int rand[5] = {demux, pmt, video, sunet, pcr};
	int schimbat = memcmp(rand, S.rand_web, sizeof(rand)) != 0;
	memcpy(S.rand_web, rand, sizeof(rand));
	S.demux = demux;
	S.pid_pmt = pmt;
	return schimbat ? 2 : 1;
}

/* citeste ce a venit pe /web/stream; -> 1 a venit un rand "+" nou, 0 nimic nou, -1 eroare / inchis (S.motiv) */
static int citeste_web(void)
{
	char b[2048];
	ssize_t r = recv(S.web, b, sizeof(b), MSG_DONTWAIT);
	if (r == 0) {
		snprintf(S.motiv, sizeof(S.motiv), "legatura /web/stream s-a inchis (tunerul a fost luat sau canalul s-a oprit)");
		return -1;
	}
	if (r < 0) {
		if (errno == EAGAIN || errno == EINTR)
			return 0;
		snprintf(S.motiv, sizeof(S.motiv), "legatura /web/stream: %s", strerror(errno));
		return -1;
	}
	int nou = 0;
	for (ssize_t i = 0; i < r; i++) {
		char c = b[i];
		if (c == '\r')
			continue;
		if (c != '\n') {
			if (S.web_n < sizeof(S.web_linie) - 1)
				S.web_linie[S.web_n++] = c;
			continue;
		}
		S.web_linie[S.web_n] = 0;
		S.web_n = 0;
		if (!S.web_antet_gata) {
			if (!strncmp(S.web_linie, "HTTP/", 5)) {
				const char *sp = strchr(S.web_linie, ' ');
				int cod = sp ? atoi(sp + 1) : 0;
				if (cod != 200) {
					snprintf(S.motiv, sizeof(S.motiv), "/web/stream a raspuns %d%s", cod,
						cod == 401 ? " (parola interfetei)" : "");
					return -1;
				}
			} else if (!S.web_linie[0])
				S.web_antet_gata = 1;
			continue;
		}
		if (S.web_linie[0] == '-') {
			snprintf(S.motiv, sizeof(S.motiv), "canalul nu porneste: %.150s", S.web_linie + 1);
			return -1;
		}
		if (S.web_linie[0] == '+' && citeste_randul_pid(S.web_linie) == 2)
			nou = 1;
	}
	return nou;
}

static int porneste_canalul(long long termen)
{
	int port = atoi(mediu("HDS_RDM_WEB", "80"));
	S.web = conecteaza_local(port, 2000);
	if (S.web < 0) {
		snprintf(S.motiv, sizeof(S.motiv), "interfata web (127.0.0.1:%d) nu raspunde: %s", port, strerror(errno));
		return -1;
	}
	char cerere[1200];
	int n = snprintf(cerere, sizeof(cerere), "GET /web/stream?StreamService=%s HTTP/1.0\r\nHost: 127.0.0.1\r\n"
		"User-Agent: hds-recodor-dm\r\n%s%s%sConnection: close\r\n\r\n", S.ref,
		S.autorizare[0] ? "Authorization: " : "", S.autorizare, S.autorizare[0] ? "\r\n" : "");
	if (n >= (int)sizeof(cerere) || trimite_tot(S.web, cerere, n, 2000) != 0) {
		snprintf(S.motiv, sizeof(S.motiv), "cererea /web/stream nu a plecat: %s", strerror(errno));
		return -1;
	}
	S.demux = S.pid_pmt = -1;
	for (int i = 0; i < 5; i++)
		S.rand_web[i] = -2;
	for (;;) {
		long long ramas = termen - acum_ms();
		if (ramas <= 0) {
			snprintf(S.motiv, sizeof(S.motiv), "canalul nu a dat PID-urile in timp (fara semnal sau tuner ocupat)");
			return -1;
		}
		struct pollfd p = {S.web, POLLIN, 0};
		int k = poll(&p, 1, (int)(ramas > 200 ? 200 : ramas));
		if (g_opreste) {
			snprintf(S.motiv, sizeof(S.motiv), "oprit la cerere");
			return -1;
		}
		if (client_plecat()) {
			/* sesiunea parasita (browserul a schimbat din nou canalul): tunerul se elibereaza pe loc */
			snprintf(S.motiv, sizeof(S.motiv), "browserul a plecat inainte de pornire");
			return -1;
		}
		if (k <= 0)
			continue;
		int r = citeste_web();
		if (r < 0)
			return -1;
		if (S.pid_pmt >= 0)
			return 0;
	}
}

/* ------------------------------------------------------------------ PMT-ul */
static void numeste_video(int st)
{
	switch (st) {
	case 0x01: case 0x02: S.tip_video = TV_MPEG2; S.nume_video = "MPEG-2"; break;
	case 0x1b: S.tip_video = TV_H264; S.nume_video = "H.264"; break;
	case 0x24: S.tip_video = TV_HEVC; S.nume_video = "HEVC"; break;
	case 0x10: S.tip_video = TV_MPEG4; S.nume_video = "MPEG-4"; break;
	default: S.tip_video = -1; break;
	}
}

/* tipul sunetului din stream_type si descriptori; -1 necunoscut */
static int tip_sunet(int st, const uint8_t *d, int n, const char **nume)
{
	switch (st) {
	case 0x03: case 0x04: *nume = "MPEG"; return TA_MPEG;
	case 0x0f: *nume = "AAC"; return TA_AAC;
	case 0x11: *nume = "HE-AAC"; return TA_AACHE;
	case 0x81: *nume = "AC-3"; return TA_AC3;
	case 0x87: *nume = "E-AC-3"; return TA_EAC3;
	case 0x82: *nume = "DTS"; return TA_DTS;
	case 0x06:
		for (int i = 0; i + 2 <= n; i += 2 + d[i + 1]) {
			if (d[i] == 0x6a) { *nume = "AC-3"; return TA_AC3; }
			if (d[i] == 0x7a) { *nume = "E-AC-3"; return TA_EAC3; }
			if (d[i] == 0x7b) { *nume = "DTS"; return TA_DTS; }
			if (d[i] == 0x7c) { *nume = "AAC"; return TA_AAC; }
		}
		return -1;
	default:
		return -1;
	}
}

static int citeste_pmt(void)
{
	char cale[200];
	snprintf(cale, sizeof(cale), "%s/demux%d", mediu("HDS_RDM_DVB", "/dev/dvb/adapter0"), S.demux);
	int fd = open(cale, O_RDWR | O_NONBLOCK | O_CLOEXEC);
	if (fd < 0) {
		snprintf(S.motiv, sizeof(S.motiv), "PMT: %s: %s", cale, strerror(errno));
		return -1;
	}
	struct dmx_sct_filter_params f;
	memset(&f, 0, sizeof(f));
	f.pid = (uint16_t)S.pid_pmt;
	f.filter.filter[0] = 0x02;
	f.filter.mask[0] = 0xff;
	if (S.sid) {
		f.filter.filter[1] = (uint8_t)(S.sid >> 8);
		f.filter.mask[1] = 0xff;
		f.filter.filter[2] = (uint8_t)S.sid;
		f.filter.mask[2] = 0xff;
	}
	f.timeout = PMT_MS;
	f.flags = DMX_IMMEDIATE_START | DMX_CHECK_CRC | DMX_ONESHOT;
	if (ioctl(fd, DMX_SET_FILTER, &f) != 0) {
		snprintf(S.motiv, sizeof(S.motiv), "PMT: DMX_SET_FILTER pe %s: %s", cale, strerror(errno));
		close(fd);
		return -1;
	}
	uint8_t s[4096];
	ssize_t n = -1;
	long long termen = acum_ms() + PMT_MS;
	while (acum_ms() < termen && !g_opreste) {
		struct pollfd p = {fd, POLLIN, 0};
		if (poll(&p, 1, 200) <= 0)
			continue;
		n = read(fd, s, sizeof(s));
		if (n > 0 || (errno != EAGAIN && errno != EINTR))
			break;
	}
	ioctl(fd, DMX_STOP);
	close(fd);
	if (n < 12) {
		snprintf(S.motiv, sizeof(S.motiv), "PMT-ul canalului (PID 0x%x) nu a venit in %d ms", S.pid_pmt, PMT_MS);
		return -1;
	}
	int lung = ((s[1] & 0x0f) << 8) | s[2];
	if (s[0] != 0x02 || lung + 3 > n || lung < 13) {
		snprintf(S.motiv, sizeof(S.motiv), "PMT gresit (tabel 0x%02x, %d octeti)", s[0], (int)n);
		return -1;
	}
	int sfarsit = 3 + lung - 4;                   /* fara CRC */
	int pcr = ((s[8] & 0x1f) << 8) | s[9];
	int info = ((s[10] & 0x0f) << 8) | s[11];
	S.tip_video = S.tip_sunet = -1;
	int video = -1, sunet = -1, st_video = -1;
	for (int i = 12 + info; i + 5 <= sfarsit;) {
		int st = s[i], pid = ((s[i + 1] & 0x1f) << 8) | s[i + 2];
		int es = ((s[i + 3] & 0x0f) << 8) | s[i + 4];
		if (i + 5 + es > sfarsit)
			break;
		if (video < 0) {
			numeste_video(st);
			if (S.tip_video >= 0) {
				video = pid;
				st_video = st;
			}
		}
		/* sunetul: pista "audio" data de /web/stream (prima, ca la transtreamproxy) daca decodorul ii stie tipul, altfel
		   prima pista cu tip stiut din PMT */
		const char *nume = NULL;
		int t = tip_sunet(st, s + i + 5, es, &nume);
		if (t >= 0 && (sunet < 0 || (pid == S.rand_web[3] && sunet != pid))) {
			sunet = pid;
			S.tip_sunet = t;
			S.nume_sunet = nume;
		}
		i += 5 + es;
	}
	if (video < 0) {
		snprintf(S.motiv, sizeof(S.motiv), "canalul nu are o imagine pe care decodorul s-o stie (PMT 0x%x)", S.pid_pmt);
		return -1;
	}
	numeste_video(st_video);
	S.pid_video = video;
	S.pid_sunet = sunet;
	S.pid_pcr = pcr != 0x1fff ? pcr : video;
	jurnal("canalul: demux %d, PMT 0x%x, imaginea 0x%x %s, sunetul 0x%x %s, PCR 0x%x", S.demux, S.pid_pmt, video,
		S.nume_video, sunet, sunet >= 0 ? S.nume_sunet : "-", S.pid_pcr);
	return 0;
}

/* ------------------------------------------------------------------ decodorul codorului */
static int tip_pes(int fel, unsigned idx)       /* fel: 0 sunet, 1 imagine, 2 PCR */
{
	static const int tabel[3][4] = {
		{DMX_PES_AUDIO0, DMX_PES_AUDIO1, DMX_PES_AUDIO2, DMX_PES_AUDIO3},
		{DMX_PES_VIDEO0, DMX_PES_VIDEO1, DMX_PES_VIDEO2, DMX_PES_VIDEO3},
		{DMX_PES_PCR0, DMX_PES_PCR1, DMX_PES_PCR2, DMX_PES_PCR3},
	};
	return tabel[fel][idx & 3];
}

static int filtru_decodor(int pid, int fel)
{
	char cale[200];
	snprintf(cale, sizeof(cale), "%s/demux%d", mediu("HDS_RDM_DVB", "/dev/dvb/adapter0"), S.demux);
	int fd = open(cale, O_RDWR | O_CLOEXEC);
	if (fd < 0) {
		snprintf(S.motiv, sizeof(S.motiv), "decodorul: %s: %s", cale, strerror(errno));
		return -1;
	}
	struct dmx_pes_filter_params p;
	memset(&p, 0, sizeof(p));
	p.pid = (uint16_t)pid;
	p.input = DMX_IN_FRONTEND;
	p.output = DMX_OUT_DECODER;
	p.pes_type = (dmx_pes_type_t)tip_pes(fel, S.decodor);
	p.flags = 0;
	if (ioctl(fd, DMX_SET_PES_FILTER, &p) != 0 || ioctl(fd, DMX_START) != 0) {
		snprintf(S.motiv, sizeof(S.motiv), "decodorul: filtrul %s 0x%x pe demux%d: %s",
			fel == 1 ? "imaginii" : fel == 0 ? "sunetului" : "PCR", pid, S.demux, strerror(errno));
		close(fd);
		return -1;
	}
	return fd;
}

static void opreste_decodorul(void)
{
	if (S.fd_sunet >= 0) {
		ioctl(S.fd_sunet, AUDIO_STOP);
		close(S.fd_sunet);
	}
	if (S.fd_video >= 0) {
		ioctl(S.fd_video, VIDEO_STOP, 1);
		close(S.fd_video);
	}
	int *f[3] = {&S.fd_f_sunet, &S.fd_f_video, &S.fd_f_pcr};
	for (int i = 0; i < 3; i++) {
		if (*f[i] >= 0) {
			ioctl(*f[i], DMX_STOP);
			close(*f[i]);
		}
		*f[i] = -1;
	}
	S.fd_sunet = S.fd_video = -1;
}

static int porneste_decodorul(void)
{
	const char *dvb = mediu("HDS_RDM_DVB", "/dev/dvb/adapter0");
	char cale[200];
	snprintf(cale, sizeof(cale), "%s/video%u", dvb, S.decodor);
	S.fd_video = open(cale, O_RDWR | O_CLOEXEC);
	if (S.fd_video < 0) {
		snprintf(S.motiv, sizeof(S.motiv), "decodorul codorului %s: %s%s", cale, strerror(errno),
			errno == EBUSY ? " (il foloseste alt program)" : "");
		return -1;
	}
	if (ioctl(S.fd_video, VIDEO_SELECT_SOURCE, VIDEO_SOURCE_DEMUX) != 0)
		jurnal("decodorul: VIDEO_SELECT_SOURCE: %s", strerror(errno));
	if (ioctl(S.fd_video, VIDEO_SET_STREAMTYPE, S.tip_video) != 0 && errno != ENOTTY && errno != EOPNOTSUPP) {
		snprintf(S.motiv, sizeof(S.motiv), "decodorul: VIDEO_SET_STREAMTYPE %d (%s): %s", S.tip_video, S.nume_video,
			strerror(errno));
		return -1;
	}
	if (S.pid_sunet >= 0) {
		snprintf(cale, sizeof(cale), "%s/audio%u", dvb, S.decodor);
		S.fd_sunet = open(cale, O_RDWR | O_CLOEXEC);
		if (S.fd_sunet < 0)
			jurnal("decodorul: %s: %s (merge fara sunet, cu liniste)", cale, strerror(errno));
		else {
			if (ioctl(S.fd_sunet, AUDIO_SELECT_SOURCE, AUDIO_SOURCE_DEMUX) != 0)
				jurnal("decodorul: AUDIO_SELECT_SOURCE: %s", strerror(errno));
			if (ioctl(S.fd_sunet, AUDIO_SET_BYPASS_MODE, S.tip_sunet) != 0)
				jurnal("decodorul: AUDIO_SET_BYPASS_MODE %d (%s): %s", S.tip_sunet, S.nume_sunet, strerror(errno));
		}
	}
	if (S.pid_pcr >= 0 && (S.fd_f_pcr = filtru_decodor(S.pid_pcr, 2)) < 0)
		jurnal("%s (merge fara PCR)", S.motiv);
	if ((S.fd_f_video = filtru_decodor(S.pid_video, 1)) < 0)
		return -1;
	if (ioctl(S.fd_video, VIDEO_PLAY) != 0) {
		snprintf(S.motiv, sizeof(S.motiv), "decodorul: VIDEO_PLAY: %s", strerror(errno));
		return -1;
	}
	if (S.fd_sunet >= 0) {
		if ((S.fd_f_sunet = filtru_decodor(S.pid_sunet, 0)) < 0)
			jurnal("%s (merge fara sunet, cu liniste)", S.motiv);
		else if (ioctl(S.fd_sunet, AUDIO_PLAY) != 0)
			jurnal("decodorul: AUDIO_PLAY: %s (merge fara sunet, cu liniste)", strerror(errno));
	}
	jurnal("decodorul %u pornit (imaginea %s pe tipul %d, sunetul %s)", S.decodor, S.nume_video, S.tip_video,
		S.fd_f_sunet >= 0 ? S.nume_sunet : "-");
	return 0;
}

/* ------------------------------------------------------------------ codoarele */
static void reglaj(int fd, unsigned long cod, unsigned val, const char *nume, int obligatoriu, int *rau)
{
	unsigned v = val;
	if (ioctl(fd, cod, &v) != 0) {
		jurnal("codorul: %s = %u: %s", nume, val, strerror(errno));
		if (obligatoriu)
			*rau = 1;
	}
}

static int deschide_codor(const char *nume, unsigned zona, uint8_t **harta)
{
	char cale[200];
	snprintf(cale, sizeof(cale), "%s/%s", mediu("HDS_RDM_DEV", "/dev"), nume);
	int fd = open(cale, O_RDWR | O_CLOEXEC);
	if (fd < 0) {
		snprintf(S.motiv, sizeof(S.motiv), "codorul %s: %s%s", cale, strerror(errno),
			errno == EBUSY ? " (il foloseste alt program de pe receptor)" : "");
		return -1;
	}
	void *h = mmap(NULL, zona, PROT_READ, MAP_PRIVATE, fd, 0);
	if (h == MAP_FAILED) {
		snprintf(S.motiv, sizeof(S.motiv), "codorul %s: mmap %u: %s", cale, zona, strerror(errno));
		close(fd);
		return -1;
	}
	*harta = h;
	return fd;
}

static int porneste_codoarele(void)
{
	S.venc = deschide_codor("venc0", ZONA_VIDEO, &S.zona_v);
	if (S.venc < 0)
		return -1;
	S.aenc = deschide_codor("aenc0", ZONA_SUNET, &S.zona_a);
	if (S.aenc < 0)
		jurnal("%s (merge fara sunet, cu liniste)", S.motiv);
	int rau = 0;
	reglaj(S.venc, RDM_DEBIT, S.debit, "debitul", 0, &rau);
	reglaj(S.venc, RDM_GOP_MS, 0, "GOP in ms", 0, &rau);
	/* fara cadre B: PTS = DTS si mai putina intarziere; 12 cadre P = un cadru de intrare la 13 (~0,5 s la 25/s) */
	reglaj(S.venc, RDM_CADRE_B, 0, "cadrele B", 0, &rau);
	reglaj(S.venc, RDM_CADRE_P, 12, "cadrele P", 0, &rau);
	reglaj(S.venc, RDM_GOP_DESCHIS, 0, "GOP deschis", 0, &rau);
	reglaj(S.venc, RDM_REZOLUTIE, S.rezolutie, "rezolutia", 0, &rau);
	reglaj(S.venc, RDM_CADRE_PE_S, S.cadre_pe_s, "cadrele pe secunda", 0, &rau);
	reglaj(S.venc, RDM_PROFIL, 0, "profilul", 0, &rau);
	reglaj(S.venc, RDM_NIVEL, S.rezolutie == 3 ? 9 : S.cadre_pe_s >= 3 ? 8 : 7, "nivelul", 0, &rau);
	reglaj(S.venc, RDM_SURSA, S.sursa, "sursa", 1, &rau);
	if (rau) {
		snprintf(S.motiv, sizeof(S.motiv), "codorul nu primeste sursa %s", S.sursa == SURSA_LIVE ? "live" : "fundal");
		return -1;
	}
	if (S.aenc >= 0) {
		int rau_a = 0;
		reglaj(S.aenc, RDM_DEBIT, 128000, "debitul sunetului", 0, &rau_a);
		reglaj(S.aenc, RDM_SURSA, S.sursa, "sursa sunetului", 1, &rau_a);
		if (rau_a || ioctl(S.aenc, RDM_PORNESTE) != 0) {
			jurnal("codorul sunetului nu porneste: %s (merge fara sunet, cu liniste)", strerror(errno));
			munmap(S.zona_a, ZONA_SUNET);
			close(S.aenc);
			S.aenc = -1;
			S.zona_a = NULL;
		}
	}
	if (ioctl(S.venc, RDM_PORNESTE) != 0) {
		snprintf(S.motiv, sizeof(S.motiv), "codorul video nu porneste: %s", strerror(errno));
		return -1;
	}
	jurnal("codoarele pornite: %u biti/s, rezolutia %u, cadrele %u, sursa %u, sunetul %s", S.debit, S.rezolutie,
		S.cadre_pe_s, S.sursa, S.aenc >= 0 ? "da" : "nu");
	return 0;
}

static void opreste_codoarele(void)
{
	if (S.venc >= 0) {
		ioctl(S.venc, RDM_OPRESTE);
		munmap(S.zona_v, ZONA_VIDEO);
		close(S.venc);
		S.venc = -1;
	}
	if (S.aenc >= 0) {
		ioctl(S.aenc, RDM_OPRESTE);
		munmap(S.zona_a, ZONA_SUNET);
		close(S.aenc);
		S.aenc = -1;
	}
}

/* ------------------------------------------------------------------ coada de iesire */
static uint8_t *loc_iesire(size_t n)
{
	if (IESIRE_MAX - S.i_sfarsit < n && S.i_inceput) {
		memmove(S.iesire, S.iesire + S.i_inceput, S.i_sfarsit - S.i_inceput);
		S.i_sfarsit -= S.i_inceput;
		S.i_inceput = 0;
	}
	if (IESIRE_MAX - S.i_sfarsit < n)
		return NULL;
	uint8_t *p = S.iesire + S.i_sfarsit;
	S.i_sfarsit += n;
	return p;
}

static size_t loc_liber(void)
{
	return IESIRE_MAX - (S.i_sfarsit - S.i_inceput);
}

/* ------------------------------------------------------------------ TS */
static uint32_t crc_mpeg(const uint8_t *d, size_t n)
{
	uint32_t c = 0xffffffffu;
	while (n--) {
		c ^= (uint32_t)*d++ << 24;
		for (int k = 0; k < 8; k++)
			c = (c & 0x80000000u) ? (c << 1) ^ 0x04c11db7u : c << 1;
	}
	return c;
}

static uint8_t *cc_pentru(uint16_t pid)
{
	return pid == PID_VIDEO ? &S.cc[0] : pid == PID_SUNET ? &S.cc[1] : &S.cc[2];
}

/* o sectiune PSI intr-un singur pachet (PAT si PMT incap) */
static void ts_sectiune(uint16_t pid, const uint8_t *sec, size_t n, uint8_t *cc)
{
	uint8_t *p = loc_iesire(188);
	if (!p)
		return;
	p[0] = 0x47;
	p[1] = 0x40 | (pid >> 8);
	p[2] = pid & 0xff;
	p[3] = 0x10 | ((*cc)++ & 0x0f);
	p[4] = 0;                         /* pointer_field */
	memcpy(p + 5, sec, n);
	memset(p + 5 + n, 0xff, 188 - 5 - n);
}

static void ts_psi(void)
{
	static uint8_t cc_pat, cc_pmt;
	uint8_t s[64];
	/* PAT: programul 1 -> PMT 0x1000 */
	s[0] = 0x00; s[1] = 0xb0; s[2] = 13; s[3] = 0; s[4] = 1; s[5] = 0xc1; s[6] = 0; s[7] = 0;
	s[8] = 0; s[9] = 1; s[10] = 0xe0 | (PID_PMT >> 8); s[11] = PID_PMT & 0xff;
	uint32_t c = crc_mpeg(s, 12);
	s[12] = c >> 24; s[13] = c >> 16; s[14] = c >> 8; s[15] = c;
	ts_sectiune(0, s, 16, &cc_pat);
	/* PMT: H.264 pe 0x100 (si PCR), AAC ADTS pe 0x101 */
	int i = 0;
	s[i++] = 0x02; s[i++] = 0xb0; s[i++] = 0; s[i++] = 0; s[i++] = 1; s[i++] = 0xc1; s[i++] = 0; s[i++] = 0;
	s[i++] = 0xe0 | (PID_VIDEO >> 8); s[i++] = PID_VIDEO & 0xff; s[i++] = 0xf0; s[i++] = 0;
	s[i++] = 0x1b; s[i++] = 0xe0 | (PID_VIDEO >> 8); s[i++] = PID_VIDEO & 0xff; s[i++] = 0xf0; s[i++] = 0;
	s[i++] = 0x0f; s[i++] = 0xe0 | (PID_SUNET >> 8); s[i++] = PID_SUNET & 0xff; s[i++] = 0xf0; s[i++] = 0;
	s[2] = (uint8_t)(i + 4 - 3);
	c = crc_mpeg(s, i);
	s[i++] = c >> 24; s[i++] = c >> 16; s[i++] = c >> 8; s[i++] = c;
	ts_sectiune(PID_PMT, s, i, &cc_pmt);
}

static void scrie_timp(uint8_t *p, unsigned prefix, uint64_t t)
{
	t &= MASCA33;
	p[0] = (uint8_t)((prefix << 4) | ((t >> 29) & 0x0e) | 1);
	p[1] = (uint8_t)(t >> 22);
	p[2] = (uint8_t)(((t >> 14) & 0xfe) | 1);
	p[3] = (uint8_t)(t >> 7);
	p[4] = (uint8_t)(((t << 1) & 0xfe) | 1);
}

/* un PES din pana la patru bucati (antetul PES si datele), impartit in pachete TS; PCR si semnul de intrare in primul
   pachet */
#define BUCATI_PES 4
static void ts_pes(uint16_t pid, const uint8_t *const *bucati, const size_t *lungimi, int cu_pcr, uint64_t pcr, int intrare)
{
	size_t total = 0;
	for (int j = 0; j < BUCATI_PES; j++)
		total += lungimi[j];
	int k = 0, primul = 1;
	size_t in_bucata = 0;
	uint8_t *cc = cc_pentru(pid);
	while (total > 0) {
		uint8_t *p = loc_iesire(188);
		if (!p)
			return;           /* loc_liber() a fost verificat inainte; nu se ajunge aici */
		size_t af = 0;        /* campul de adaptare, cu octetul lungimii */
		if (primul && (cu_pcr || intrare))
			af = 2 + (cu_pcr ? 6 : 0);
		size_t sarcina = 184 - af;
		if (total < sarcina) {
			af = 184 - total;
			sarcina = total;
		}
		p[0] = 0x47;
		p[1] = (uint8_t)((primul ? 0x40 : 0) | (pid >> 8));
		p[2] = pid & 0xff;
		p[3] = (uint8_t)((af ? 0x30 : 0x10) | ((*cc)++ & 0x0f));
		uint8_t *q = p + 4;
		if (af) {
			q[0] = (uint8_t)(af - 1);
			if (af >= 2) {
				int pcr_aici = primul && cu_pcr;
				q[1] = (uint8_t)((primul && intrare ? 0x40 : 0) | (pcr_aici ? 0x10 : 0));
				size_t j = 2;
				if (pcr_aici) {
					uint64_t baza = pcr & MASCA33;
					q[2] = (uint8_t)(baza >> 25);
					q[3] = (uint8_t)(baza >> 17);
					q[4] = (uint8_t)(baza >> 9);
					q[5] = (uint8_t)(baza >> 1);
					q[6] = (uint8_t)(((baza & 1) << 7) | 0x7e);
					q[7] = 0;
					j = 8;
				}
				memset(q + j, 0xff, af - j);
			}
			q += af;
		}
		size_t pus = 0;
		while (pus < sarcina) {
			size_t ramas = lungimi[k] - in_bucata;
			if (!ramas) {
				k++;
				in_bucata = 0;
				continue;
			}
			size_t ia = sarcina - pus < ramas ? sarcina - pus : ramas;
			memcpy(q + pus, bucati[k] + in_bucata, ia);
			pus += ia;
			in_bucata += ia;
		}
		total -= sarcina;
		primul = 0;
	}
}

/* ------------------------------------------------------------------ H.264: SPS/PPS la fiecare cadru de intrare */
/* urmatorul inceput de unitate NAL (00 00 01) de la i; -> pozitia primului octet dupa el, sau n */
static size_t nal_urmator(const uint8_t *d, size_t n, size_t i)
{
	for (; i + 3 <= n; i++)
		if (d[i] == 0 && d[i + 1] == 0 && d[i + 2] == 1)
			return i + 3;
	return n;
}

/* -> 1 daca cadrul are SPS inaintea primei felii; tine minte SPS + PPS cand le are */
static int sps_in_cadru(const uint8_t *d, size_t n)
{
	size_t i = nal_urmator(d, n, 0);
	size_t sps_inceput = 0, sps_sfarsit = 0;
	int are = 0;
	while (i < n) {
		size_t urm = nal_urmator(d, n, i);
		size_t sfarsit = urm < n ? urm - 3 : n;
		while (sfarsit > i && d[sfarsit - 1] == 0)
			sfarsit--;            /* zeroul de dinaintea inceputului urmator */
		int tip = d[i] & 0x1f;
		if (tip == 7 || tip == 8) {
			if (tip == 7) {
				are = 1;
				sps_inceput = i - 3;
			}
			if (are)
				sps_sfarsit = sfarsit;
		} else if (tip == 1 || tip == 5)
			break;
		i = urm;
	}
	if (are && sps_sfarsit > sps_inceput && sps_sfarsit - sps_inceput <= sizeof(S.sps)) {
		memcpy(S.sps, d + sps_inceput, sps_sfarsit - sps_inceput);
		S.sps_n = sps_sfarsit - sps_inceput;
	}
	return are;
}

/* ------------------------------------------------------------------ AAC: liniste (cadru AAC-LC stereo fara spectru) */
struct biti {
	uint8_t *d;
	size_t bit;
};

static void pune_biti(struct biti *b, unsigned val, int n)
{
	while (n--) {
		size_t o = b->bit >> 3;
		if ((b->bit & 7) == 0)
			b->d[o] = 0;
		if ((val >> n) & 1)
			b->d[o] |= (uint8_t)(0x80 >> (b->bit & 7));
		b->bit++;
	}
}

static void fa_liniste(void)
{
	uint8_t corp[8];
	struct biti b = {corp, 0};
	/* channel_pair_element cu fereastra comuna si max_sfb 0: nicio banda, deci niciun coeficient */
	pune_biti(&b, 1, 3);            /* ID_CPE */
	pune_biti(&b, 0, 4);            /* eticheta */
	pune_biti(&b, 1, 1);            /* fereastra comuna */
	pune_biti(&b, 0, 1);            /* ics_info: bit rezervat */
	pune_biti(&b, 0, 2);            /* fereastra lunga */
	pune_biti(&b, 0, 1);            /* forma ferestrei */
	pune_biti(&b, 0, 6);            /* max_sfb 0 */
	pune_biti(&b, 0, 1);            /* fara predictie */
	pune_biti(&b, 0, 2);            /* fara M/S */
	for (int canal = 0; canal < 2; canal++) {
		pune_biti(&b, 100, 8);      /* castigul global (fara benzi nu conteaza) */
		pune_biti(&b, 0, 3);        /* fara pulse, TNS, gain control */
	}
	pune_biti(&b, 7, 3);            /* ID_END */
	while (b.bit & 7)
		pune_biti(&b, 0, 1);
	size_t corp_n = b.bit >> 3;
	size_t total = 7 + corp_n;
	struct biti a = {S.liniste, 0};
	pune_biti(&a, 0xfff, 12);       /* sincronizarea ADTS */
	pune_biti(&a, 0, 1);            /* MPEG-4 */
	pune_biti(&a, 0, 2);            /* stratul */
	pune_biti(&a, 1, 1);            /* fara CRC */
	pune_biti(&a, 1, 2);            /* AAC LC */
	pune_biti(&a, 3, 4);            /* 48 kHz */
	pune_biti(&a, 0, 1);
	pune_biti(&a, 2, 3);            /* doua canale */
	pune_biti(&a, 0, 4);
	pune_biti(&a, (unsigned)total, 13);
	pune_biti(&a, 0x7ff, 11);       /* debit variabil */
	pune_biti(&a, 0, 2);            /* un bloc */
	memcpy(S.liniste + 7, corp, corp_n);
	S.liniste_n = total;
}

/* ------------------------------------------------------------------ cadrele -> TS */
static void trimite_antetul(void)
{
	static const char antet[] = "HTTP/1.0 200 OK\r\nContent-Type: video/mp2t\r\nCache-Control: no-cache\r\n"
		"Connection: close\r\n\r\n";
	uint8_t *p = loc_iesire(sizeof(antet) - 1);
	if (p)
		memcpy(p, antet, sizeof(antet) - 1);
	S.antet_trimis = 1;
	g_antet_trimis = 1;
	alarm(0);
	jurnal("primul cadru de intrare: raspunsul 200 pleaca (%lld ms de la cerere)", acum_ms() - S.pornit_ms);
}

static void pes_sunet(const uint8_t *d, size_t n, uint64_t pts)
{
	while (n) {
		size_t bucata = n > 60000 ? 60000 : n;
		if (loc_liber() < (bucata / 184 + 2) * 188)
			return;
		uint8_t h[14];
		size_t lung = 3 + 5 + bucata;
		h[0] = 0; h[1] = 0; h[2] = 1; h[3] = 0xc0;
		h[4] = (uint8_t)(lung >> 8); h[5] = (uint8_t)lung;
		h[6] = 0x84; h[7] = 0x80; h[8] = 5;
		scrie_timp(h + 9, 2, pts);
		const uint8_t *b[BUCATI_PES] = {h, d, NULL, NULL};
		size_t l[BUCATI_PES] = {14, bucata, 0, 0};
		ts_pes(PID_SUNET, b, l, 0, 0, 0);
		d += bucata;
		n -= bucata;
	}
}

static void inchide_cadrul(void)
{
	struct cadru *v = &S.v;
	if (!v->deschis)
		return;
	v->deschis = 0;
	if (!v->n)
		return;
	if (!S.antet_trimis || S.sari_pana_la_intrare) {
		if (!v->intrare)
			return;           /* se incepe numai de la un cadru de intrare */
	}
	const uint8_t *prefix = NULL;
	size_t prefix_n = 0;
	if (v->intrare && !sps_in_cadru(v->date, v->n) && S.sps_n) {
		prefix = S.sps;
		prefix_n = S.sps_n;
	}
	/* coada plina, sau mai mult de jumatate in asteptare (browserul a ramas in urma cu peste ~3 s; si mutarea cozii la
	   inceput ramane mica) */
	if (loc_liber() < ((v->n + prefix_n) / 176 + 6) * 188 + 512 || S.i_sfarsit - S.i_inceput > IESIRE_MAX / 2) {
		if (!S.plin_anuntat)
			jurnal("browserul nu tine pasul: cadre aruncate pana la urmatorul cadru de intrare");
		S.plin_anuntat = 1;
		S.sari_pana_la_intrare = 1;
		return;
	}
	if (!S.antet_trimis) {
		trimite_antetul();
		S.prim_pts = v->pts;
		S.sunet_urmator = v->pts;
	}
	S.sari_pana_la_intrare = 0;
	S.plin_anuntat = 0;
	if (v->intrare)
		ts_psi();
	uint8_t h[19];
	int cu_dts = v->dts != v->pts;
	h[0] = 0; h[1] = 0; h[2] = 1; h[3] = 0xe0; h[4] = 0; h[5] = 0;
	h[6] = 0x84; h[7] = cu_dts ? 0xc0 : 0x80; h[8] = cu_dts ? 10 : 5;
	scrie_timp(h + 9, cu_dts ? 3 : 2, v->pts);
	if (cu_dts)
		scrie_timp(h + 14, 1, v->dts);
	uint64_t pcr = ((v->dts & MASCA33) + (MASCA33 + 1) - PCR_IN_URMA) & MASCA33;
	/* SPS/PPS puse de noi vin dupa delimitatorul de cadru (AUD, tipul 9), cand cadrul incepe cu el */
	size_t aud = 0;
	if (prefix_n) {
		size_t i = nal_urmator(v->date, v->n, 0);
		if (i < v->n && i <= 4 && (v->date[i] & 0x1f) == 9) {
			size_t urm = nal_urmator(v->date, v->n, i);
			aud = urm < v->n ? urm - 3 : v->n;
			while (aud > i + 1 && v->date[aud - 1] == 0)
				aud--;
		}
	}
	const uint8_t *b[BUCATI_PES] = {h, v->date, prefix, v->date + aud};
	size_t l[BUCATI_PES] = {(size_t)(cu_dts ? 19 : 14), aud, prefix_n, v->n - aud};
	ts_pes(PID_VIDEO, b, l, 1, pcr, v->intrare);
	S.ultim_dts = v->dts;
	S.are_ultim_dts = 1;
}

static void adauga_la_cadru(const uint8_t *d, size_t n)
{
	struct cadru *v = &S.v;
	if (v->n + n > CADRU_MAX) {
		jurnal("cadru prea mare (%zu octeti), aruncat", v->n + n);
		v->deschis = 0;
		S.sari_pana_la_intrare = 1;
		return;
	}
	if (v->n + n > v->cap) {
		size_t cap = v->cap ? v->cap : 256 * 1024;
		while (cap < v->n + n)
			cap *= 2;
		uint8_t *nou = realloc(v->date, cap);
		if (!nou) {
			v->deschis = 0;
			S.sari_pana_la_intrare = 1;
			return;
		}
		v->date = nou;
		v->cap = cap;
	}
	memcpy(v->date + v->n, d, n);
	v->n += n;
}

/* -> -1 la eroare (S.motiv) */
static int citeste_video(void)
{
	ssize_t r = read(S.venc, S.citire, CITIRE_DESCRIPTORI);
	if (r < 0)
		return (errno == EAGAIN || errno == EINTR) ? 0 : (snprintf(S.motiv, sizeof(S.motiv),
			"codorul video: citirea: %s", strerror(errno)), -1);
	if (r == 0 || r % (ssize_t)sizeof(struct bucata_video)) {
		snprintf(S.motiv, sizeof(S.motiv), "codorul video: %zd octeti nu sunt descriptori de %zu", r,
			sizeof(struct bucata_video));
		return -1;
	}
	uint32_t numar = (uint32_t)(r / sizeof(struct bucata_video));
	S.ultima_imagine_ms = acum_ms();
	for (uint32_t i = 0; i < numar; i++) {
		struct bucata_video b;
		memcpy(&b, S.citire + i * sizeof(b), sizeof(b));
		if (b.c.semne & D_METADATE) {
			/* restul lotului e vechi; un cadru inceput inainte nu se mai poate completa */
			if (S.v.deschis) {
				S.v.deschis = 0;
				S.sari_pana_la_intrare = 1;
			}
			break;
		}
		if (b.c.semne & D_INCEPUT_CADRU) {
			inchide_cadrul();
			uint64_t pts = b.c.pts & MASCA33, dts = b.dts & MASCA33;
			int are_pts = (b.c.semne & D_PTS_BUN) != 0, are_dts = (b.semne_video & DV_DTS_BUN) != 0;
			if (!are_dts)
				dts = are_pts ? pts : (S.are_ultim_dts ? (S.ultim_dts + 3600) & MASCA33 : 0);
			if (!are_pts)
				pts = dts;
			S.v.deschis = 1;
			S.v.n = 0;
			S.v.pts = pts;
			S.v.dts = dts;
			S.v.intrare = (b.semne_video & DV_INTRARE) != 0;
		}
		if (S.v.deschis && b.c.lungime) {
			if ((uint64_t)b.c.loc + b.c.lungime > ZONA_VIDEO)
				jurnal("codorul video: bucata in afara zonei (%u + %u)", b.c.loc, b.c.lungime);
			else
				adauga_la_cadru(S.zona_v + b.c.loc, b.c.lungime);
		}
		if (b.c.semne & D_SFARSIT_CADRU)
			inchide_cadrul();
	}
	if (write(S.venc, &numar, sizeof(numar)) != sizeof(numar)) {
		snprintf(S.motiv, sizeof(S.motiv), "codorul video: eliberarea descriptorilor: %s", strerror(errno));
		return -1;
	}
	return 0;
}

/* cate cadre ADTS sunt in bucata (cel putin 1) */
static unsigned cadre_adts(const uint8_t *d, size_t n)
{
	unsigned k = 0;
	size_t i = 0;
	while (i + 7 <= n && d[i] == 0xff && (d[i + 1] & 0xf0) == 0xf0) {
		size_t l = ((size_t)(d[i + 3] & 3) << 11) | ((size_t)d[i + 4] << 3) | (d[i + 5] >> 5);
		if (l < 7)
			break;
		i += l;
		k++;
	}
	return k ? k : 1;
}

static int citeste_sunet(void)
{
	ssize_t r = read(S.aenc, S.citire, CITIRE_DESCRIPTORI);
	if (r < 0)
		return (errno == EAGAIN || errno == EINTR) ? 0 : (jurnal("codorul sunetului: %s", strerror(errno)), -1);
	if (r == 0 || r % (ssize_t)sizeof(struct bucata_sunet)) {
		jurnal("codorul sunetului: %zd octeti nu sunt descriptori de %zu", r, sizeof(struct bucata_sunet));
		return -1;
	}
	uint32_t numar = (uint32_t)(r / sizeof(struct bucata_sunet));
	for (uint32_t i = 0; i < numar; i++) {
		struct bucata_sunet b;
		memcpy(&b, S.citire + i * sizeof(b), sizeof(b));
		if (b.c.semne & D_METADATE)
			break;
		if (!b.c.lungime || (uint64_t)b.c.loc + b.c.lungime > ZONA_SUNET)
			continue;
		const uint8_t *d = S.zona_a + b.c.loc;
		uint64_t pts = (b.c.semne & D_PTS_BUN) ? (b.c.pts & MASCA33) : S.sunet_urmator;
		unsigned cadre = cadre_adts(d, b.c.lungime);
		if (!S.antet_trimis)
			continue;             /* sunetul incepe odata cu primul cadru de imagine */
		if (S.liniste_pusa && dif33(pts + DURATA_AAC, S.sunet_urmator) <= 0)
			continue;             /* acoperit deja de liniste */
		S.sunet_vazut = 1;
		pes_sunet(d, b.c.lungime, pts);
		S.sunet_urmator = (pts + (uint64_t)cadre * DURATA_AAC) & MASCA33;
	}
	if (write(S.aenc, &numar, sizeof(numar)) != sizeof(numar)) {
		jurnal("codorul sunetului: eliberarea descriptorilor: %s", strerror(errno));
		return -1;
	}
	return 0;
}

/* sunetul lipseste de peste 1,2 s (in timpii imaginii): cadre de liniste pana aproape de imagine */
static void pune_liniste(void)
{
	if (!S.antet_trimis || !S.are_ultim_dts)
		return;
	int64_t lipsa = dif33(S.ultim_dts, S.sunet_urmator);     /* cat e sunetul in urma imaginii, peste 2^33 */
	if (lipsa < (int64_t)LINISTE_DUPA || lipsa > 90000ll * 60)
		return;                       /* sunetul e la zi (sau timpii au sarit: nu umplem un minut de liniste) */
	if (!S.liniste_pusa)
		jurnal("sunetul nu vine de la codor: pun liniste ca playerul sa porneasca imaginea");
	S.liniste_pusa = 1;
	for (int k = 0; k < 64 && dif33(S.ultim_dts, S.sunet_urmator) > 9000; k++) {
		pes_sunet(S.liniste, S.liniste_n, S.sunet_urmator);
		S.sunet_urmator = (S.sunet_urmator + DURATA_AAC) & MASCA33;
	}
}

/* ------------------------------------------------------------------ bucla */
static int scrie_la_client(void)
{
	while (S.i_sfarsit > S.i_inceput) {
		ssize_t w = send(1, S.iesire + S.i_inceput, S.i_sfarsit - S.i_inceput, MSG_NOSIGNAL | MSG_DONTWAIT);
		if (w < 0 && errno == ENOTSOCK)
			w = write(1, S.iesire + S.i_inceput, S.i_sfarsit - S.i_inceput);
		if (w > 0) {
			S.i_inceput += w;
			S.ultima_scriere_ms = acum_ms();
			continue;
		}
		if (w < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR))
			return 0;
		snprintf(S.motiv, sizeof(S.motiv), "browserul a plecat (%s)", w < 0 ? strerror(errno) : "scriere 0");
		return -1;
	}
	S.i_inceput = S.i_sfarsit = 0;
	return 0;
}

static int bucla(void)
{
	long long termen_antet = S.pornit_ms + atoi(mediu("HDS_RDM_TERMEN_MS", "10000"));
	S.ultima_imagine_ms = S.ultima_scriere_ms = acum_ms();
	while (!g_opreste) {
		struct pollfd p[5];
		int n = 0, i_teava, i_client, i_v = -1, i_a = -1, i_w = -1;
		p[n].fd = g_teava[0]; p[n].events = POLLIN; i_teava = n++;
		p[n].fd = 0; p[n].events = POLLIN | POLLRDHUP | (S.i_sfarsit > S.i_inceput ? POLLOUT : 0); i_client = n++;
		p[n].fd = S.venc; p[n].events = POLLIN; i_v = n++;
		if (S.aenc >= 0) { p[n].fd = S.aenc; p[n].events = POLLIN; i_a = n++; }
		if (S.web >= 0) { p[n].fd = S.web; p[n].events = POLLIN | POLLRDHUP; i_w = n++; }
		for (int k = 0; k < n; k++)
			p[k].revents = 0;
		int k = poll(p, n, 100);
		if (k < 0 && errno != EINTR) {
			snprintf(S.motiv, sizeof(S.motiv), "poll: %s", strerror(errno));
			return -1;
		}
		long long t = acum_ms();
		if (p[i_teava].revents)
			break;
		if (p[i_client].revents & (POLLIN | POLLRDHUP | POLLHUP | POLLERR)) {
			char gunoi[512];
			ssize_t r = recv(0, gunoi, sizeof(gunoi), MSG_DONTWAIT);
			if (r < 0 && errno == ENOTSOCK)
				r = read(0, gunoi, sizeof(gunoi));
			if (r == 0 || (r < 0 && errno != EAGAIN && errno != EINTR) || (p[i_client].revents & (POLLHUP | POLLERR))) {
				snprintf(S.motiv, sizeof(S.motiv), "browserul a inchis legatura");
				return 0;
			}
		}
		if (i_w >= 0 && p[i_w].revents) {
			int r = citeste_web();
			if (r < 0)
				return -1;
			if (r > 0) {
				jurnal("PID-urile canalului s-au schimbat: decodorul porneste din nou");
				/* un ioctl agatat nu tine locul la nesfarsit; inainte de 200 ramane paza pornirii */
				if (S.antet_trimis)
					alarm(PMT_MS / 1000 + 4);
				opreste_decodorul();
				int rau = citeste_pmt() != 0 || porneste_decodorul() != 0;
				if (S.antet_trimis)
					alarm(0);
				if (rau)
					return -1;
			}
		}
		if (p[i_v].revents & (POLLERR | POLLNVAL)) {
			snprintf(S.motiv, sizeof(S.motiv), "codorul video: eroare la poll");
			return -1;
		}
		if ((p[i_v].revents & POLLIN) && citeste_video() != 0)
			return -1;
		if (i_a >= 0 && ((p[i_a].revents & (POLLERR | POLLHUP | POLLNVAL)) ||
				((p[i_a].revents & POLLIN) && citeste_sunet() != 0))) {
			munmap(S.zona_a, ZONA_SUNET);
			close(S.aenc);
			S.aenc = -1;              /* merge mai departe cu liniste */
		}
		pune_liniste();
		if (S.i_sfarsit > S.i_inceput && scrie_la_client() != 0)
			return 0;
		if (!S.antet_trimis && t > termen_antet) {
			snprintf(S.motiv, sizeof(S.motiv), "codorul nu a dat niciun cadru de intrare in %lld ms",
				termen_antet - S.pornit_ms);
			return -1;
		}
		if (S.antet_trimis && t - S.ultima_imagine_ms > FARA_IMAGINE_MS) {
			snprintf(S.motiv, sizeof(S.motiv), "codorul nu mai da imagine de %d ms", FARA_IMAGINE_MS);
			return -1;
		}
		if (S.i_sfarsit > S.i_inceput && t - S.ultima_scriere_ms > CLIENT_BLOCAT_MS) {
			snprintf(S.motiv, sizeof(S.motiv), "browserul nu mai primeste de %d ms", CLIENT_BLOCAT_MS);
			return 0;
		}
	}
	snprintf(S.motiv, sizeof(S.motiv), "oprit de un semnal (alta sesiune a aceluiasi browser sau oprirea serviciului)");
	return 0;
}

/* ------------------------------------------------------------------ curatenia */
static void curata(void)
{
	g_in_curatenie = 1;
	alarm(4);                         /* un ioctl blocat nu tine locul la nesfarsit */
	opreste_decodorul();
	opreste_codoarele();
	if (S.web >= 0) {
		close(S.web);             /* flux_transcodare_web opreste acordul tunerului */
		S.web = -1;
	}
	lasa_locul();
	shutdown(1, SHUT_RDWR);
	alarm(0);
}

int main(void)
{
	memset(&S, 0, sizeof(S));
	S.web = S.venc = S.aenc = S.lacat = -1;
	S.fd_video = S.fd_sunet = S.fd_f_video = S.fd_f_sunet = S.fd_f_pcr = -1;
	S.demux = S.pid_pmt = S.pid_video = S.pid_sunet = S.pid_pcr = -1;
	S.debit = 2500000;
	S.rezolutie = 2;
	S.cadre_pe_s = 1;
	S.sursa = SURSA_FUNDAL;
	S.decodor = 2;
	S.pornit_ms = acum_ms();
	jurnal_deschide();
	if (pipe2(g_teava, O_CLOEXEC | O_NONBLOCK) != 0)
		g_teava[0] = g_teava[1] = -1;
	struct sigaction sa;
	memset(&sa, 0, sizeof(sa));
	sa.sa_handler = la_semnal;
	sigaction(SIGTERM, &sa, NULL);
	sigaction(SIGINT, &sa, NULL);
	sigaction(SIGHUP, &sa, NULL);
	sa.sa_handler = la_alarma;
	sigaction(SIGALRM, &sa, NULL);
	signal(SIGPIPE, SIG_IGN);
	int termen_ms = atoi(mediu("HDS_RDM_TERMEN_MS", "10000"));
	alarm((unsigned)(termen_ms / 1000 + 2));     /* paza pentru tot inceputul */

	adresa_clientului();
	if (citeste_cererea() != 0)
		return 1;
	jurnal("cererea de la %s: %s (sursa %s, decodorul %u)", S.adresa, S.ref, S.sursa == SURSA_LIVE ? "live" : "fundal",
		S.decodor);
	if (ia_locul() != 0)
		return 1;
	S.iesire = malloc(IESIRE_MAX);
	S.citire = malloc(CITIRE_DESCRIPTORI);
	if (!S.iesire || !S.citire) {
		raspunde_eroare(503, "Receptorul nu are memorie pentru recodare", "Out of memory");
		curata();
		return 1;
	}
	fa_liniste();
	long long termen = S.pornit_ms + termen_ms;
	int bun = 0;
	if (S.sursa == SURSA_FUNDAL) {
		long long t_canal = acum_ms() + CANAL_MS;
		if (porneste_canalul(t_canal < termen ? t_canal : termen) == 0 && citeste_pmt() == 0 &&
			porneste_codoarele() == 0 && porneste_decodorul() == 0)
			bun = 1;
	} else if (porneste_codoarele() == 0)
		bun = 1;
	int rez = 1;
	if (bun) {
		rez = bucla();
		if (!S.antet_trimis)
			raspunde_nu_porneste();
		jurnal("sesiunea s-a incheiat: %s", S.motiv);
	} else {
		raspunde_nu_porneste();
		jurnal("nu porneste: %s", S.motiv);
	}
	if (S.antet_trimis && rez == 0)
		scrie_la_client();            /* ce a mai ramas in coada, fara asteptare */
	curata();
	return rez == 0 ? 0 : 1;
}
