/*
 * decodor.c - robinetul spre decodorul din software (emulatorul enigma2 pe PC) si ceasul din PCR.
 * Autor: Monea Software (moneasoftware.com) pentru HD Satelit (hdsatelit.com)
 *
 * Doar cand exista HDS_DECODOR=/cale/socket (interior.sh o pune cand punte.py are ffmpeg). Pachetele TS ale PID-urilor
 * cerute cu DMX_OUT_DECODER (video, audio, PCR) pleaca pe un socket unix SOCK_SEQPACKET, impreuna cu un PAT si un PMT
 * facute aici (un singur program), deci iesirea e un TS obisnuit pe care il poate reda orice decodor (ffmpeg, libmpv).
 *
 * Mesaje spre decodor (primul octet = felul):
 *   'T' + pachete TS de 188 octeti (PAT/PMT la fiecare 100 ms si la orice schimbare)
 *   'S' + "gen=N dmx=D vpid=V vtip=T apid=A atip=B ppid=P video=play|stop|freeze audio=play|stop|pause curatari=K"
 *       (starea intreaga, retrimisa la orice schimbare; gen creste cand se schimba programul)
 * Mesaje de la decodor (text, un rand pe mesaj): "marime L I aspect" (aspect ca in API DVB: 0 = 4:3, 1 = 16:9),
 *   "cadre N" (cadre in 1000 s), "progresiv 0|1". Le trateaza dvbfals.c (evenimente VIDEO si /proc/stb/vmpeg/0).
 * Totul e neblocant: fara decodor, sau cu un decodor lent, pachetele se arunca si enigma2 nu asteapta niciodata.
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <poll.h>
#include <time.h>
#include <pthread.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>

#include "decodor.h"

void jurnal(const char *fmt, ...);

#define MAX_PACHETE 348
#define PID_PMT 0x1FF0
#define DOSAR_STB "/dev/shm/hds-stb"

static int activ;
static char cale_socket[sizeof(((struct sockaddr_un *)0)->sun_path)];
static pthread_mutex_t dl = PTHREAD_MUTEX_INITIALIZER;
static int sock = -1;
static long long urmatoarea_incercare;
static int dmx = -1, vpid = -1, apid = -1, ppid = -1, vtip = -1, atip = -1;
static char video_st[12] = "stop", audio_st[12] = "stop";
static unsigned gen, curatari;
static int stare_de_trimis;
static uint8_t tampon[1 + 188 * MAX_PACHETE];
static int tlen;
static long long ultim_psi;
static uint8_t cc_pat, cc_pmt;
static uint64_t pcr_baza;
static long long pcr_la;
static int pcr_ok;
static long long trimisi, aruncati, ultim_raport;
static void (*cb_mesaj)(const char *);
static void (*cb_ceas)(void);

static long long acum(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1000LL + t.tv_nsec / 1000000;
}

int dec_activ(void)
{
	return activ;
}

int dec_robinet(void) { return activ; }
void dec_cerere(int k, int fd, int nr, int arg) { (void)k; (void)fd; (void)nr; (void)arg; }
void dec_inchis(int fd) { (void)fd; }
int dec_plin(void) { return 0; }

/* ---------------------------------------------------------------- /proc/stb/vmpeg virtual */

const char *dec_cale_stb(const char *p, char *b, int n)
{
	if (!activ || !p || strncmp(p, "/proc/stb/vmpeg", 15) || (p[15] && p[15] != '/')) return NULL;
	if (snprintf(b, n, DOSAR_STB "/vmpeg%s", p + 15) >= n) return NULL;
	return b;
}

void dec_scrie_stb(const char *nume, const char *valoare)
{
	char c[256], t[270];
	snprintf(c, sizeof(c), DOSAR_STB "/vmpeg/0/%s", nume);
	snprintf(t, sizeof(t), "%s.nou", c);
	FILE *f = fopen(t, "w");
	if (!f) return;
	fprintf(f, "%s\n", valoare);
	fclose(f);
	rename(t, c);
}

static void pregateste_stb(void)
{
	mkdir(DOSAR_STB, 0755);
	mkdir(DOSAR_STB "/vmpeg", 0755);
	mkdir(DOSAR_STB "/vmpeg/0", 0755);
	static const char *implicit[][2] = {
		{ "xres", "0" }, { "yres", "0" }, { "aspect", "3" }, { "framerate", "0" }, { "progressive", "0" },
		{ "dst_left", "0" }, { "dst_top", "0" }, { "dst_width", "2d0" }, { "dst_height", "240" }, { "dst_apply", "0" },
		{ "dst_all", "0" }, { "pep_apply", "0" },
	};
	for (unsigned i = 0; i < sizeof(implicit) / sizeof(implicit[0]); i++) dec_scrie_stb(implicit[i][0], implicit[i][1]);
}

/* ---------------------------------------------------------------- socket */

static void inchide_socket(int s, const char *motiv)
{
	/* cu dl luat */
	if (sock != s || s < 0) return;
	close(s);
	sock = -1;
	urmatoarea_incercare = acum() + 1000;
	jurnal("decodor: legatura inchisa (%s)", motiv);
}

static void conecteaza(void)
{
	int s = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
	if (s < 0) return;
	struct sockaddr_un a;
	memset(&a, 0, sizeof(a));
	a.sun_family = AF_UNIX;
	memcpy(a.sun_path, cale_socket, sizeof(a.sun_path) - 1);
	if (connect(s, (struct sockaddr *)&a, sizeof(a)) < 0) {
		close(s);
		urmatoarea_incercare = acum() + 1000;
		return;
	}
	int m = 4 * 1024 * 1024;
	if (setsockopt(s, SOL_SOCKET, SO_SNDBUFFORCE, &m, sizeof(m)) < 0)
		setsockopt(s, SOL_SOCKET, SO_SNDBUF, &m, sizeof(m));
	sock = s;
	stare_de_trimis = 1;
	ultim_psi = 0;
	jurnal("decodor: legat la %s", cale_socket);
}

static int trimite(const uint8_t *d, int n)
{
	if (sock < 0) return -1;
	if (send(sock, d, n, MSG_DONTWAIT | MSG_NOSIGNAL) == n) return 0;
	if (errno == EAGAIN || errno == EWOULDBLOCK || errno == ENOBUFS) return -2;
	inchide_socket(sock, strerror(errno));
	return -1;
}

static void trimite_stare(void)
{
	char s[256];
	int n = snprintf(s, sizeof(s), "Sgen=%u dmx=%d vpid=%d vtip=%d apid=%d atip=%d ppid=%d video=%s audio=%s curatari=%u",
		gen, dmx, vpid, vtip, apid, atip, ppid, video_st, audio_st, curatari);
	stare_de_trimis = trimite((uint8_t *)s, n) == 0 ? 0 : 1;
}

/* ---------------------------------------------------------------- PAT / PMT */

static uint32_t crc32_mpeg2(const uint8_t *d, int n)
{
	uint32_t c = 0xFFFFFFFFu;
	while (n--) {
		c ^= (uint32_t)*d++ << 24;
		for (int j = 0; j < 8; j++) c = (c & 0x80000000u) ? (c << 1) ^ 0x04C11DB7u : (c << 1);
	}
	return c;
}

static void pachet_psi(uint8_t *p, int pid, uint8_t *cc, const uint8_t *sect, int n)
{
	memset(p, 0xff, 188);
	p[0] = 0x47;
	p[1] = 0x40 | (pid >> 8);
	p[2] = pid & 0xff;
	p[3] = 0x10 | (*cc & 0x0f);
	*cc = (*cc + 1) & 0x0f;
	p[4] = 0;
	memcpy(p + 5, sect, n);
}

static int incheie_sectiune(uint8_t *s, int n)
{
	/* n = lungimea fara CRC; section_length acopera de dupa campul lungime pana la sfarsitul CRC-ului */
	int sl = n - 3 + 4;
	s[1] = (s[1] & 0xf0) | ((sl >> 8) & 0x0f);
	s[2] = sl & 0xff;
	uint32_t c = crc32_mpeg2(s, n);
	s[n] = c >> 24; s[n + 1] = c >> 16; s[n + 2] = c >> 8; s[n + 3] = c;
	return n + 4;
}

static int tip_video(void)
{
	switch (vtip) {
	case 0: return 0x02;
	case 1: return 0x1b;
	case 3: case 5: return 0xea;
	case 4: return 0x10;
	case 6: return 0x01;
	case 7: return 0x24;
	case 16: return 0x42;
	case 40: return 0xd2;
	default: return 0x1b;
	}
}

/* tipul din PMT si descriptorul (0 = fara) dupa valoarea AUDIO_SET_BYPASS_MODE din decoder.cpp */
static int tip_audio(int *descriptor)
{
	*descriptor = 0;
	switch (atip) {
	case 0: *descriptor = 0x6a; return 0x06;       /* AC3 */
	case 2: case 0x10: *descriptor = 0x7b; return 0x06; /* DTS */
	case 0x22: case 7: *descriptor = 0x7a; return 0x06; /* E-AC3 */
	case 8: return 0x0f;                           /* AAC ADTS */
	case 9: return 0x11;                           /* AAC LATM */
	default: return 0x03;                          /* MPEG */
	}
}

static void trimite_psi(void)
{
	uint8_t m[1 + 2 * 188];
	uint8_t s[184];
	int pid_pmt = PID_PMT;
	while (pid_pmt == vpid || pid_pmt == apid || pid_pmt == ppid) pid_pmt--;
	m[0] = 'T';
	/* PAT */
	int n = 0;
	s[n++] = 0x00; s[n++] = 0xb0; s[n++] = 0;
	s[n++] = 0x00; s[n++] = 0x01;                       /* transport_stream_id */
	s[n++] = 0xc1 | ((gen & 0x1f) << 1);                /* versiune, current_next */
	s[n++] = 0; s[n++] = 0;
	s[n++] = 0x00; s[n++] = 0x01;                       /* program 1 */
	s[n++] = 0xe0 | (pid_pmt >> 8); s[n++] = pid_pmt & 0xff;
	n = incheie_sectiune(s, n);
	pachet_psi(m + 1, 0, &cc_pat, s, n);
	/* PMT */
	int pcr = ppid >= 0 ? ppid : vpid >= 0 ? vpid : 0x1fff;
	n = 0;
	s[n++] = 0x02; s[n++] = 0xb0; s[n++] = 0;
	s[n++] = 0x00; s[n++] = 0x01;
	s[n++] = 0xc1 | ((gen & 0x1f) << 1);
	s[n++] = 0; s[n++] = 0;
	s[n++] = 0xe0 | (pcr >> 8); s[n++] = pcr & 0xff;
	s[n++] = 0xf0; s[n++] = 0x00;                       /* program_info_length 0 */
	if (vpid >= 0) {
		s[n++] = tip_video();
		s[n++] = 0xe0 | (vpid >> 8); s[n++] = vpid & 0xff;
		s[n++] = 0xf0; s[n++] = 0x00;
	}
	if (apid >= 0) {
		int desc;
		s[n++] = tip_audio(&desc);
		s[n++] = 0xe0 | (apid >> 8); s[n++] = apid & 0xff;
		if (desc) {
			s[n++] = 0xf0; s[n++] = 0x02;
			s[n++] = desc; s[n++] = 0x00;
		} else {
			s[n++] = 0xf0; s[n++] = 0x00;
		}
	}
	n = incheie_sectiune(s, n);
	pachet_psi(m + 1 + 188, pid_pmt, &cc_pmt, s, n);
	if (trimite(m, sizeof(m)) == 0) ultim_psi = acum();
}

/* ---------------------------------------------------------------- intrari din dvbfals.c */

static void schimbat(void)
{
	gen++;
	stare_de_trimis = 1;
	ultim_psi = 0;
}

void dec_piduri(int d, int v, int a, int p)
{
	if (!activ) return;
	pthread_mutex_lock(&dl);
	if (d != dmx || v != vpid || a != apid || p != ppid) {
		if (p != ppid) pcr_ok = 0;
		dmx = d; vpid = v; apid = a; ppid = p;
		tlen = 0;
		schimbat();
		jurnal("decodor: demux%d video %d audio %d pcr %d (gen %u)", d, v, a, p, gen);
		if (sock < 0 && (vpid >= 0 || apid >= 0) && acum() >= urmatoarea_incercare) conecteaza();
		if (sock >= 0 && stare_de_trimis) trimite_stare();
	}
	pthread_mutex_unlock(&dl);
}

void dec_video_tip(int t)
{
	if (!activ) return;
	pthread_mutex_lock(&dl);
	if (t != vtip) { vtip = t; schimbat(); }
	pthread_mutex_unlock(&dl);
}

void dec_audio_tip(int b)
{
	if (!activ) return;
	pthread_mutex_lock(&dl);
	if (b != atip) { atip = b; schimbat(); }
	pthread_mutex_unlock(&dl);
}

static void pune_stare(char *unde, const char *st)
{
	if (!strcmp(st, "clear")) {
		curatari++;
		stare_de_trimis = 1;
		return;
	}
	if (strcmp(unde, st)) {
		snprintf(unde, 12, "%s", st);
		stare_de_trimis = 1;
	}
}

void dec_video(const char *st)
{
	if (!activ) return;
	pthread_mutex_lock(&dl);
	pune_stare(video_st, st);
	pthread_mutex_unlock(&dl);
}

void dec_audio(const char *st)
{
	if (!activ) return;
	pthread_mutex_lock(&dl);
	pune_stare(audio_st, st);
	pthread_mutex_unlock(&dl);
}

void dec_pachet(int d, const uint8_t *p)
{
	if (!activ) return;
	uint16_t pid = ((p[1] & 0x1f) << 8) | p[2];
	pthread_mutex_lock(&dl);
	if (d != dmx || (pid != vpid && pid != apid && pid != ppid)) {
		pthread_mutex_unlock(&dl);
		return;
	}
	if (pid == ppid && (p[3] & 0x20) && p[4] >= 7 && (p[5] & 0x10)) {
		pcr_baza = ((uint64_t)p[6] << 25) | ((uint64_t)p[7] << 17) | ((uint64_t)p[8] << 9) | ((uint64_t)p[9] << 1) | (p[10] >> 7);
		pcr_la = acum();
		pcr_ok = 1;
	}
	if (sock < 0 && (vpid >= 0 || apid >= 0) && acum() >= urmatoarea_incercare) conecteaza();
	if (sock >= 0 && (pid == vpid || pid == apid || (pid == ppid && (p[3] & 0x20)))) {
		if (tlen == 0) tampon[tlen++] = 'T';
		memcpy(tampon + tlen, p, 188);
		tlen += 188;
		if (tlen + 188 > (int)sizeof(tampon)) {
			int r = trimite(tampon, tlen);
			if (r == 0) trimisi += (tlen - 1) / 188; else aruncati += (tlen - 1) / 188;
			tlen = 0;
		}
	}
	pthread_mutex_unlock(&dl);
}

void dec_goleste(void)
{
	if (!activ) return;
	pthread_mutex_lock(&dl);
	long long t = acum();
	if (sock < 0 && (vpid >= 0 || apid >= 0) && t >= urmatoarea_incercare) conecteaza();
	if (sock >= 0) {
		if (stare_de_trimis) trimite_stare();
		if ((vpid >= 0 || apid >= 0) && t - ultim_psi >= 100) trimite_psi();
		if (tlen > 1) {
			int r = trimite(tampon, tlen);
			if (r == 0) trimisi += (tlen - 1) / 188; else aruncati += (tlen - 1) / 188;
		}
		if (t - ultim_raport > 30000 && (trimisi || aruncati)) {
			jurnal("decodor: %lld pachete trimise, %lld aruncate in ultimele 30 s", trimisi, aruncati);
			trimisi = aruncati = 0;
			ultim_raport = t;
		}
	}
	tlen = 0;
	pthread_mutex_unlock(&dl);
}

int dec_stc(uint64_t *stc)
{
	if (!activ) return -1;
	pthread_mutex_lock(&dl);
	int ok = pcr_ok;
	if (ok) *stc = (pcr_baza + (uint64_t)((acum() - pcr_la) * 90)) & ((1ULL << 33) - 1);
	pthread_mutex_unlock(&dl);
	return ok ? 0 : -1;
}

/* ---------------------------------------------------------------- firul de citire */

static void *fir(void *u)
{
	(void)u;
	char b[512];
	long long ultim_ceas = 0;
	for (;;) {
		pthread_mutex_lock(&dl);
		int s = sock;
		/* starea ramasa netrimisa (socket plin) pleaca si fara pachete noi */
		if (s >= 0 && stare_de_trimis) trimite_stare();
		pthread_mutex_unlock(&dl);
		long long t = acum();
		if (cb_ceas && t - ultim_ceas >= 200) {
			ultim_ceas = t;
			cb_ceas();
		}
		if (s < 0) {
			usleep(200000);
			continue;
		}
		struct pollfd pf = { s, POLLIN, 0 };
		if (poll(&pf, 1, 200) <= 0) continue;
		if (pf.revents & POLLNVAL) continue;
		ssize_t r = recv(s, b, sizeof(b) - 1, MSG_DONTWAIT);
		if (r < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR)) continue;
		if (r <= 0) {
			pthread_mutex_lock(&dl);
			inchide_socket(s, r == 0 ? "decodorul a inchis" : strerror(errno));
			pthread_mutex_unlock(&dl);
			continue;
		}
		b[r] = 0;
		while (r > 0 && (b[r - 1] == '\n' || b[r - 1] == '\r')) b[--r] = 0;
		if (cb_mesaj) cb_mesaj(b);
	}
	return NULL;
}

void dec_pornire(void (*la_mesaj)(const char *), void (*la_ceas)(void))
{
	const char *c = getenv("HDS_DECODOR");
	if (!c || !*c || strlen(c) >= sizeof(cale_socket)) return;
	snprintf(cale_socket, sizeof(cale_socket), "%s", c);
	cb_mesaj = la_mesaj;
	cb_ceas = la_ceas;
	activ = 1;
	pregateste_stb();
	pthread_t th;
	pthread_attr_t a;
	pthread_attr_init(&a);
	pthread_attr_setdetachstate(&a, PTHREAD_CREATE_DETACHED);
	if (pthread_create(&th, &a, fir, NULL) != 0) {
		activ = 0;
		return;
	}
	jurnal("decodor: robinet pornit spre %s (video0/audio0 virtuale, /proc/stb/vmpeg in " DOSAR_STB ")", cale_socket);
}
