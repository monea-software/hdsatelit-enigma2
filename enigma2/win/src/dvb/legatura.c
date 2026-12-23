/*
 * legatura.c - legatura prin retea dintre dvbfals si pluginul HdsTunerRetea de pe receptor.
 * Autor: Monea Software (moneasoftware.com) pentru HD Satelit (hdsatelit.com)
 *
 * Protocolul: CONTRACT-TUNER.md, HDS-TR versiunea 1.
 *  - o conexiune de CONTROL (SALUT, AUTENTIFICARE, apoi CERERE/RASPUNS/ANUNT in JSON, cu MAC pe fiecare cadru);
 *  - cate o conexiune de DATE pentru fiecare tuner imprumutat (TS, SECTIUNE, DATE_STARE; fara MAC).
 * Imperecherea (cod PIN, Diffie-Hellman) o face aplicatia de Windows; aici vine doar cheia rezultata.
 *
 * Variabile de mediu:
 *   HDS_TUNER=tcp:gazda[:port]           adresa receptorului (portul implicit 39715)
 *   HDS_TUNER_CHEIE_FISIER=/cale         JSON {"client_id":"32 hex","cheie":"64 hex","nume_client":"PC"} (drepturi 0600)
 *   HDS_TUNER_SLOTURI=0,1                tunerele receptorului folosite in emulator (implicit toate)
 *   HDS_TUNER_CACHE=/cale                copia raspunsului INFO (implicit /etc/enigma2/hdstunerretea-info.json)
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
#include <netdb.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <netinet/in.h>

#include "legatura.h"
#include "sha256.h"
#include "json.h"

/* tipuri de cadre (contract 3.2) */
enum {
	T_SALUT = 0x01, T_SALUT_RASPUNS = 0x02, T_AUTENTIFICARE = 0x07, T_AUTENTIFICARE_OK = 0x08, T_VIATA = 0x09,
	T_LA_REVEDERE = 0x0A, T_CERERE = 0x10, T_RASPUNS = 0x11, T_ANUNT = 0x12, T_EROARE = 0x13,
	T_DATE_SALUT = 0x20, T_DATE_SALUT_OK = 0x21, T_TS = 0x22, T_SECTIUNE = 0x23, T_DATE_STARE = 0x24,
};

#define ANTET 16
#define LMAC 16
#define MAX_CONTROL 262144
#define MAX_DATE 1048576
#define PORT_IMPLICIT "39715"
#define MAX_PROP 16                 /* contract 8.1, 8.2 */
#define STAT_MS 250                 /* citirea semnalului cat tunerul e imprumutat (contractul nu trimite singur) */
#define PIDURI_MS 30
#define OPRIRE_FLUX_MS 8000         /* contract 10.4.1: receptorul ia canalul inapoi in cel mult 6 s */
#define COD_CALE_8001_ACTIVA 54
#define COD_REPORNIRE_NECESARA 55   /* contorul 8001 al receptorului la prag (contract 10.4.2, plugin 0.1.2) */

struct tampon { uint8_t *b; size_t len, cap; };

struct legctl {
	int fd;
	int autentificat;
	uint32_t secv_out, secv_in;
	uint8_t k_ses[32];
	uint8_t sesiune[8];
	uint8_t server_id[16];
	pthread_mutex_t trimite;
	struct tampon rb;
	long long ultim_primit, ultim_trimis;
	int generatie;
};

struct legtun {
	int dfd;                    /* conexiunea de date */
	uint32_t dsecv_in;
	struct tampon rb;
	volatile int deschisa;
	pthread_mutex_t deschidere;
	long long stat_urm;         /* urmatoarea citire FE_READ_TOATE */
	int stat_id;                /* cererea in curs (0 = niciuna) */
	long long stat_trimis;
	volatile long long piduri_la;  /* 0 = nimic de trimis */
	long long ultim_date;
	int urmarire;               /* FE_URMARESTE acceptat: statisticile vin singure (contract 8.3) */
	char cale_ts[32];
	/* calea streamserver (contract 10.4.1): cat curge TS prin portul 8001 al receptorului, scrierile pe frontend sunt
	   refuzate (CALE_8001_ACTIVA). Inainte de acord/SEC se opreste fluxul (DMX_PIDURI fara ts), apoi setul intreg din nou. */
	volatile int ts_trimise;    /* cate PID-uri ts a primit receptorul la ultimul DMX_PIDURI */
	volatile int acord_in_curs; /* firul de retea nu trimite DMX_PIDURI intre oprirea fluxului si acord */
};

enum { A_ASTEAPTA = 1, A_STATISTICI, A_PIDURI, A_IGNORA };

struct asteptare {
	int folosit, gata, fel, k;
	uint32_t id;
	struct jv *raspuns;         /* RASPUNS intreg */
	long long trimis;
};

static struct legctl ctl = { .fd = -1 };
static struct legtun tun[LEG_MAX_TUNERE];
static int sloturi[LEG_MAX_TUNERE];
static int ntun;
static char gazda[200], port[16];
static uint8_t client_id[16], k_pereche[32];
static char client_id_hex[33], nume_client[64];
static int are_cheie;
static int versiune_plugin;         /* din SALUT_RASPUNS: 0.1.3 -> 103; 0 = necunoscuta */

#define MAX_AST 64
static pthread_mutex_t ast_lacat = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t ast_cond = PTHREAD_COND_INITIALIZER;
static struct asteptare ast[MAX_AST];
static uint32_t urm_id = 1;

static pthread_mutex_t inchis_lacat = PTHREAD_MUTEX_INITIALIZER;
static int de_inchis[64];
static int nde_inchis;

static int trezire[2] = { -1, -1 };
static int fir_pornit;

static long long ms(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1000LL + t.tv_nsec / 1000000;
}

static void pune32(uint8_t *p, uint32_t v) { p[0] = v >> 24; p[1] = v >> 16; p[2] = v >> 8; p[3] = v; }
static uint32_t ia32(const uint8_t *p) { return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3]; }
static uint16_t ia16(const uint8_t *p) { return (uint16_t)(p[0] << 8 | p[1]); }

static void hex(char *o, const uint8_t *d, int n)
{
	static const char h[] = "0123456789abcdef";
	for (int i = 0; i < n; i++) { o[2 * i] = h[d[i] >> 4]; o[2 * i + 1] = h[d[i] & 15]; }
	o[2 * n] = 0;
}

static int din_hex(const char *s, uint8_t *o, int n)
{
	if (!s || (int)strlen(s) != 2 * n) return -1;
	for (int i = 0; i < 2 * n; i++) {
		char ch = s[i];
		int v = ch >= '0' && ch <= '9' ? ch - '0' : ch >= 'a' && ch <= 'f' ? ch - 'a' + 10 :
			ch >= 'A' && ch <= 'F' ? ch - 'A' + 10 : -1;
		if (v < 0) return -1;
		if (i % 2 == 0) o[i / 2] = v << 4; else o[i / 2] |= v;
	}
	return 0;
}

static int egal_timp_constant(const uint8_t *a, const uint8_t *b, int n)
{
	uint8_t r = 0;
	for (int i = 0; i < n; i++) r |= a[i] ^ b[i];
	return r == 0;
}

static void aleator(uint8_t *d, int n)
{
	{ extern BOOLEAN NTAPI SystemFunction036(PVOID, ULONG); if (SystemFunction036(d, (ULONG)n)) return; }
	for (int i = 0; i < n; i++) d[i] = rand();
}

static void trezeste(void)
{
	char b = 1;
	if (trezire[1] >= 0 && write(trezire[1], &b, 1) < 0) {}
}

static void inchide_mai_tarziu(int fd)
{
	if (fd < 0) return;
	shutdown(fd, SHUT_RDWR);
	pthread_mutex_lock(&inchis_lacat);
	if (nde_inchis < 64) de_inchis[nde_inchis++] = fd;
	else close(fd);
	pthread_mutex_unlock(&inchis_lacat);
	trezeste();
}

static int local_din_slot(int slot)
{
	for (int k = 0; k < ntun; k++)
		if (sloturi[k] == slot) return k;
	return -1;
}

/* ---------------------------------------------------------------- socket */

static int scrie_tot(int fd, const uint8_t *d, size_t n)
{
	while (n) {
		ssize_t w = send(fd, d, n, MSG_NOSIGNAL);
		if (w < 0) {
			if (errno == EINTR) continue;
			return -errno;
		}
		d += w;
		n -= w;
	}
	return 0;
}

static int conecteaza(int timeout_ms)
{
	struct addrinfo h, *rez;
	memset(&h, 0, sizeof(h));
	h.ai_family = AF_INET;              /* contract 1: doar IPv4 */
	h.ai_socktype = SOCK_STREAM;
	if (getaddrinfo(gazda, port, &h, &rez) != 0) return -EHOSTUNREACH;
	int e = ECONNREFUSED, fd = -1;
	for (struct addrinfo *a = rez; a; a = a->ai_next) {
		fd = (int)socket(a->ai_family, SOCK_STREAM, 0);
		if (fd < 0) { e = EIO; continue; }
		{ u_long nb = 1; ioctlsocket((SOCKET)fd, FIONBIO, &nb); }
		int r = connect(fd, a->ai_addr, (int)a->ai_addrlen);
		if (r < 0 && WSAGetLastError() == WSAEWOULDBLOCK) {
			struct pollfd pf = { fd, POLLOUT, 0 };
			if (poll(&pf, 1, timeout_ms) == 1) {
				int err = 0;
				socklen_t l = sizeof(err);
				getsockopt((SOCKET)fd, SOL_SOCKET, SO_ERROR, (char *)&err, &l);
				if (err) err = ECONNREFUSED;
				r = err ? -1 : 0;
				if (err) errno = err;
			} else {
				errno = ETIMEDOUT;
				r = -1;
			}
		}
		if (r == 0) {
			int fl = fcntl(fd, F_GETFL);
			fcntl(fd, F_SETFL, fl & ~O_NONBLOCK);
			int unu = 1;
			setsockopt((SOCKET)fd, IPPROTO_TCP, TCP_NODELAY, (const char *)&unu, sizeof(unu));
			DWORD tv = 3000;
			setsockopt((SOCKET)fd, SOL_SOCKET, SO_SNDTIMEO, (const char *)&tv, sizeof(tv));
			freeaddrinfo(rez);
			return fd;
		}
		if (r < 0 && e == ECONNREFUSED && errno != ETIMEDOUT && errno != ECONNREFUSED) errno = ECONNREFUSED;
		e = errno ? errno : ECONNREFUSED;
		close(fd);
		fd = -1;
	}
	freeaddrinfo(rez);
	return -e;
}

/* ---------------------------------------------------------------- chei (contract 5.3, 10.1; verificate pe vectorii din 16) */

void hds_chei_autentificare(const uint8_t *kp, const uint8_t *cid, const uint8_t *sid, const uint8_t *nc, const uint8_t *ns,
	uint8_t *dovada_c, uint8_t *dovada_s, uint8_t *k_ses)
{
	uint8_t m[27 + 96];
	memcpy(m + 27, cid, 16);
	memcpy(m + 43, sid, 16);
	memcpy(m + 59, nc, 32);
	memcpy(m + 91, ns, 32);
	memcpy(m, "HDS-TR autentificare client", 27);
	hmac_sha256(kp, 32, m, sizeof(m), dovada_c);
	memcpy(m, "HDS-TR autentificare server", 27);
	hmac_sha256(kp, 32, m, sizeof(m), dovada_s);
	uint8_t s[14 + 64];
	memcpy(s, "HDS-TR sesiune", 14);
	memcpy(s + 14, nc, 32);
	memcpy(s + 46, ns, 32);
	hmac_sha256(kp, 32, s, sizeof(s), k_ses);
}

void hds_dovada_date(const uint8_t *k_ses, const uint8_t *sesiune, int tuner, uint8_t *dovada)
{
	uint8_t m[11 + 8 + 1];
	memcpy(m, "HDS-TR date", 11);
	memcpy(m + 11, sesiune, 8);
	m[19] = (uint8_t)tuner;
	hmac_sha256(k_ses, 32, m, sizeof(m), dovada);
}

/* ---------------------------------------------------------------- cadre */

void hds_mac(const uint8_t *cheie, uint8_t directie, const uint8_t *antet, const uint8_t *s, size_t n, uint8_t out[16]);
#define mac hds_mac
void hds_mac(const uint8_t *cheie, uint8_t directie, const uint8_t *antet, const uint8_t *s, size_t n, uint8_t out[16])
{
	const uint8_t *parti[3] = { &directie, antet, s };
	size_t lung[3] = { 1, ANTET, n };
	uint8_t h[32];
	hmac_sha256_parti(cheie, 32, parti, lung, 3, h);
	memcpy(out, h, 16);
}

static void pune_antet(uint8_t *a, int tip, int canal, int steaguri, uint32_t secv, uint32_t n)
{
	a[0] = 'H'; a[1] = 'T'; a[2] = 1; a[3] = tip; a[4] = canal; a[5] = steaguri; a[6] = 0; a[7] = 0;
	pune32(a + 8, secv);
	pune32(a + 12, n);
}

/* pe control; cu MAC dupa autentificare. Se cheama cu ctl.trimite tinut. */
static int ctl_trimite_nelacat(int tip, const char *s, size_t n)
{
	if (ctl.fd < 0) return -ENOTCONN;
	uint8_t a[ANTET], m[LMAC];
	int cu_mac = ctl.autentificat;
	pune_antet(a, tip, 0xFF, cu_mac ? 1 : 0, ++ctl.secv_out, (uint32_t)n);
	int r = scrie_tot(ctl.fd, a, ANTET);
	if (r == 0 && n) r = scrie_tot(ctl.fd, (const uint8_t *)s, n);
	if (r == 0 && cu_mac) {
		mac(ctl.k_ses, 'C', a, (const uint8_t *)s, n, m);
		r = scrie_tot(ctl.fd, m, LMAC);
	}
	if (r == 0) ctl.ultim_trimis = ms();
	return r;
}

static int ctl_trimite(int tip, const char *s, size_t n)
{
	pthread_mutex_lock(&ctl.trimite);
	int r = ctl_trimite_nelacat(tip, s, n);
	pthread_mutex_unlock(&ctl.trimite);
	return r;
}

/* Un cadru din tampon. 1 = cadru gata (tip, canal, sarcina, n), 0 = mai trebuie octeti, <0 = conexiune stricata.
   cheie != NULL: se cere si se verifica MAC-ul. Cadrul se scoate cu tampon_consuma(rb, *total). */
static int cadru_din_tampon(struct tampon *rb, uint32_t *secv_in, const uint8_t *cheie, uint32_t max,
	int *tip, int *canal, const uint8_t **s, uint32_t *n, size_t *total)
{
	if (rb->len < ANTET) return 0;
	const uint8_t *a = rb->b;
	if (a[0] != 'H' || a[1] != 'T' || a[2] != 1) return -EPROTO;
	uint32_t ln = ia32(a + 12);
	if (ln > max) return -EMSGSIZE;
	int are_mac = a[5] & 1;
	size_t tot = ANTET + ln + (are_mac ? LMAC : 0);
	if (rb->len < tot) return 0;
	uint32_t secv = ia32(a + 8);
	if (secv != *secv_in + 1) {
		jurnal("secventa %u in loc de %u", secv, *secv_in + 1);
		return -EPROTO;
	}
	*secv_in = secv;
	if (cheie) {
		uint8_t m[LMAC];
		if (!are_mac) return -EACCES;
		mac(cheie, 'R', a, a + ANTET, ln, m);
		if (!egal_timp_constant(m, a + ANTET + ln, LMAC)) {
			jurnal("MAC gresit de la receptor");
			return -EACCES;
		}
	}
	*tip = a[3];
	*canal = a[4];
	*s = a + ANTET;
	*n = ln;
	*total = tot;
	return 1;
}

static void tampon_consuma(struct tampon *rb, size_t n)
{
	if (n >= rb->len) { rb->len = 0; return; }
	memmove(rb->b, rb->b + n, rb->len - n);
	rb->len -= n;
}

static int tampon_loc(struct tampon *rb, size_t cat)
{
	if (rb->cap - rb->len >= cat) return 0;
	size_t cap = rb->cap ? rb->cap : 65536;
	while (cap - rb->len < cat) cap *= 2;
	uint8_t *nb = realloc(rb->b, cap);
	if (!nb) return -ENOMEM;
	rb->b = nb;
	rb->cap = cap;
	return 0;
}

/* citire sincrona a unui cadru (doar cand fd-ul nu e in firul de retea) */
static int citeste_cadru_sinc(int fd, struct tampon *rb, uint32_t *secv_in, const uint8_t *cheie, uint32_t max,
	int *tip, struct jv **j, int timeout_ms)
{
	long long pana = ms() + timeout_ms;
	for (;;) {
		const uint8_t *s;
		uint32_t n;
		size_t total;
		int canal;
		int r = cadru_din_tampon(rb, secv_in, cheie, max, tip, &canal, &s, &n, &total);
		if (r < 0) return r;
		if (r == 1) {
			*j = (*tip == T_TS || *tip == T_SECTIUNE) ? NULL : j_citeste((const char *)s, n);
			tampon_consuma(rb, total);
			if (*tip == T_VIATA) { j_elibereaza(*j); *j = NULL; continue; }
			return 0;
		}
		int ramas = (int)(pana - ms());
		if (ramas <= 0) return -ETIMEDOUT;
		if (tampon_loc(rb, 65536) < 0) return -ENOMEM;
		struct pollfd pf = { fd, POLLIN, 0 };
		int p = poll(&pf, 1, ramas);
		if (p < 0 && errno == EINTR) continue;
		if (p <= 0) return -ETIMEDOUT;
		ssize_t g = recv(fd, rb->b + rb->len, rb->cap - rb->len, 0);
		if (g == 0) return -ECONNRESET;
		if (g < 0) { if (errno == EINTR || errno == EAGAIN) continue; return -errno; }
		rb->len += g;
	}
}

/* ---------------------------------------------------------------- erori din contract */

static int errno_din_cod(int cod, const struct jv *raspuns)
{
	switch (cod) {
	case 21: case 23: case 24: case 10: return -EBUSY;
	case 22: case 25: return -ENOTCONN;
	case 20: return -ENODEV;
	case 31: case 32: return -EINVAL;
	case 33: {
		int e = (int)j_int(j_cheie(raspuns, "detalii"), "errno", EIO);
		return e > 0 ? -e : -EIO;
	}
	case 34: return -EOPNOTSUPP;
	case 35: return -ETIMEDOUT;
	case 40: case 41: case 42: return -EPERM;
	case 50: return -ENOSPC;
	case 3: case 4: case 5: case 9: case 12: return -EACCES;
	default: return -EIO;
	}
}

/* ---------------------------------------------------------------- conexiunea de control: salut si autentificare */

static int citeste_cheia(void)
{
	const char *cf = getenv("HDS_TUNER_CHEIE_FISIER");
	if (!cf || !*cf) { jurnal("HDS_TUNER_CHEIE_FISIER nu e pus: receptorul cere imperechere din aplicatie"); return -1; }
	FILE *f = fopen(cf, "r");
	if (!f) { jurnal("nu pot citi cheia din %s: %s", cf, strerror(errno)); return -1; }
	char buf[1024];
	size_t l = fread(buf, 1, sizeof(buf) - 1, f);
	fclose(f);
	buf[l] = 0;
	struct jv *j = j_citeste(buf, l);
	int r = -1;
	if (j && din_hex(j_text(j, "client_id"), client_id, 16) == 0 && din_hex(j_text(j, "cheie"), k_pereche, 32) == 0) {
		hex(client_id_hex, client_id, 16);
		const char *nc = j_text(j, "nume_client");
		snprintf(nume_client, sizeof(nume_client), "%s", nc ? nc : "PC");
		r = 0;
	} else {
		jurnal("fisierul de cheie %s nu are client_id (32 hex) si cheie (64 hex)", cf);
	}
	j_elibereaza(j);
	memset(buf, 0, sizeof(buf));
	return r;
}

/* conexiune noua de control, gata autentificata; nu atinge ctl.fd (se pune de apelant) */
static int control_nou(int *fd_out, uint8_t *k_ses, uint8_t *sesiune, uint8_t *server_id, uint32_t *so, uint32_t *si,
	struct tampon *rb)
{
	int fd = conecteaza(3000);
	if (fd < 0) return fd;
	uint8_t nonce_c[32], nonce_s[32];
	aleator(nonce_c, 32);
	char nch[65], cid[33];
	hex(nch, nonce_c, 32);
	hex(cid, client_id, 16);
	char s[512], numej[140];
	j_scrie_text(numej, sizeof(numej), nume_client);
	int n = snprintf(s, sizeof(s), "{\"client_id\":\"%s\",\"nonce\":\"%s\",\"nume_client\":%s,"
		"\"program\":\"Receptor virtual HDSatelit 0.1\",\"proto\":[1,1]}", cid, nch, numej);
	uint8_t a[ANTET];
	*so = 0;
	*si = 0;
	pune_antet(a, T_SALUT, 0xFF, 0, ++*so, n);
	int r = scrie_tot(fd, a, ANTET);
	if (r == 0) r = scrie_tot(fd, (uint8_t *)s, n);
	int tip;
	struct jv *j = NULL;
	if (r == 0) r = citeste_cadru_sinc(fd, rb, si, NULL, MAX_CONTROL, &tip, &j, 5000);
	if (r == 0 && tip == T_EROARE) {
		jurnal("receptorul refuza salutul: %s (%d)", j_text(j, "eroare") ? j_text(j, "eroare") : "?", (int)j_int(j, "cod", 0));
		r = -EACCES;
	} else if (r == 0 && (tip != T_SALUT_RASPUNS || !j)) {
		r = -EPROTO;
	}
	if (r == 0) {
		if (din_hex(j_text(j, "nonce"), nonce_s, 32) < 0 || din_hex(j_text(j, "server_id"), server_id, 16) < 0) r = -EPROTO;
		else if (!j_bool(j, "imperecheat", 1))
			jurnal("receptorul %s nu cunoaste acest PC: imperecherea se face din aplicatie", j_text(j, "nume") ? j_text(j, "nume") : "");
	}
	if (r == 0) {
		const char *v = j_text(j, "versiune");
		int va = 0, vb = 0, vc = 0;
		if (v && sscanf(v, "%d.%d.%d", &va, &vb, &vc) >= 2) versiune_plugin = va * 10000 + vb * 100 + vc;
	}
	j_elibereaza(j);
	j = NULL;
	uint8_t dovada_s[32];
	if (r == 0) {
		uint8_t dovada_c[32];
		hds_chei_autentificare(k_pereche, client_id, server_id, nonce_c, nonce_s, dovada_c, dovada_s, k_ses);
		char dh[65];
		hex(dh, dovada_c, 32);
		n = snprintf(s, sizeof(s), "{\"dovada\":\"%s\"}", dh);
		pune_antet(a, T_AUTENTIFICARE, 0xFF, 0, ++*so, n);
		r = scrie_tot(fd, a, ANTET);
		if (r == 0) r = scrie_tot(fd, (uint8_t *)s, n);
		if (r == 0) r = citeste_cadru_sinc(fd, rb, si, NULL, MAX_CONTROL, &tip, &j, 5000);
		if (r == 0 && tip == T_EROARE) {
			const char *e = j_text(j, "eroare");
			jurnal("autentificarea refuzata: %s (%d)", e ? e : "?", (int)j_int(j, "cod", 0));
			r = -EACCES;
		} else if (r == 0 && (tip != T_AUTENTIFICARE_OK || !j)) {
			r = -EPROTO;
		}
	}
	if (r == 0) {
		uint8_t ds[32];
		if (din_hex(j_text(j, "dovada"), ds, 32) < 0 || !egal_timp_constant(ds, dovada_s, 32)) {
			jurnal("receptorul nu a dovedit ca stie cheia: legatura refuzata");
			r = -EACCES;
		} else if (din_hex(j_text(j, "sesiune"), sesiune, 8) < 0) {
			r = -EPROTO;
		}
	}
	j_elibereaza(j);
	if (r < 0) {
		close(fd);
		return r;
	}
	*fd_out = fd;
	return 0;
}

static int control_leaga(void)
{
	int fd;
	uint8_t k[32], ses[8], sid[16];
	uint32_t so, si;
	struct tampon rb = { 0 };
	int r = control_nou(&fd, k, ses, sid, &so, &si, &rb);
	if (r < 0) { free(rb.b); return r; }
	pthread_mutex_lock(&ctl.trimite);
	ctl.fd = fd;
	memcpy(ctl.k_ses, k, 32);
	memcpy(ctl.sesiune, ses, 8);
	memcpy(ctl.server_id, sid, 16);
	ctl.secv_out = so;
	ctl.secv_in = si;
	free(ctl.rb.b);
	ctl.rb = rb;              /* ce a venit dupa AUTENTIFICARE_OK ramane */
	ctl.autentificat = 1;
	ctl.ultim_primit = ctl.ultim_trimis = ms();
	ctl.generatie++;
	pthread_mutex_unlock(&ctl.trimite);
	memset(k, 0, sizeof(k));
	trezeste();
	jurnal("legat si autentificat la %s:%s", gazda, port);
	return 0;
}

/* ---------------------------------------------------------------- cereri si raspunsuri */

static int ast_nou(int fel, int k, uint32_t *id)
{
	pthread_mutex_lock(&ast_lacat);
	for (int i = 0; i < MAX_AST; i++)
		if (!ast[i].folosit) {
			ast[i].folosit = 1;
			ast[i].gata = 0;
			ast[i].fel = fel;
			ast[i].k = k;
			ast[i].raspuns = NULL;
			ast[i].id = urm_id++;
			if (urm_id > 2000000000u) urm_id = 1;
			ast[i].trimis = ms();
			*id = ast[i].id;
			pthread_mutex_unlock(&ast_lacat);
			return i;
		}
	pthread_mutex_unlock(&ast_lacat);
	return -1;
}

static void ast_elibereaza(int i)
{
	pthread_mutex_lock(&ast_lacat);
	j_elibereaza(ast[i].raspuns);
	ast[i].raspuns = NULL;
	ast[i].folosit = 0;
	pthread_mutex_unlock(&ast_lacat);
}

/* trimite {"id":N,<corp>} ; corp fara acolade de inceput, cu cea de sfarsit, ex. "\"op\":\"INFO\"}" */
static int trimite_cerere(uint32_t id, const char *corp)
{
	size_t lc = strlen(corp);
	char *s = malloc(lc + 32);
	if (!s) return -ENOMEM;
	int n = snprintf(s, lc + 32, "{\"id\":%u,%s", id, corp);
	int r = ctl_trimite(T_CERERE, s, n);
	free(s);
	return r;
}

/* cerere cu asteptare; *raspuns primeste RASPUNS-ul (de eliberat cu j_elibereaza). 0 = ok true, <0 = eroare */
static int cere(const char *corp, struct jv **raspuns, int timeout_ms)
{
	if (raspuns) *raspuns = NULL;
	if (ctl.fd < 0) return -ENOTCONN;
	uint32_t id;
	int i = ast_nou(A_ASTEAPTA, -1, &id);
	if (i < 0) return -EBUSY;
	int r = trimite_cerere(id, corp);
	if (r < 0) { ast_elibereaza(i); return r; }
	pthread_mutex_lock(&ast_lacat);
	struct timespec pana;
	clock_gettime(CLOCK_REALTIME, &pana);
	pana.tv_sec += timeout_ms / 1000;
	pana.tv_nsec += (timeout_ms % 1000) * 1000000L;
	if (pana.tv_nsec >= 1000000000L) { pana.tv_sec++; pana.tv_nsec -= 1000000000L; }
	while (!ast[i].gata)
		if (pthread_cond_timedwait(&ast_cond, &ast_lacat, &pana) == ETIMEDOUT) break;
	struct jv *j = ast[i].raspuns;
	int gata = ast[i].gata;
	ast[i].raspuns = NULL;
	ast[i].folosit = 0;
	pthread_mutex_unlock(&ast_lacat);
	if (!gata) { jurnal("fara raspuns in %d ms la: %.80s", timeout_ms, corp); return -ETIMEDOUT; }
	if (!j) return -ECONNRESET;
	if (j_bool(j, "ok", 0)) r = 0;
	else {
		int cod = (int)j_int(j, "cod", 60);
		const char *e = j_text(j, "eroare");
		jurnal("receptorul: %s (cod %d) la %.80s", e ? e : "?", cod, corp);
		r = errno_din_cod(cod, j);
	}
	if (raspuns) *raspuns = j; else j_elibereaza(j);
	return r;
}

/* cerere fara asteptare; raspunsul il trateaza firul de retea dupa fel */
static int cere_async(int fel, int k, const char *corp)
{
	if (ctl.fd < 0) return -ENOTCONN;
	uint32_t id;
	int i = ast_nou(fel, k, &id);
	if (i < 0) return -EBUSY;
	int r = trimite_cerere(id, corp);
	if (r < 0) { ast_elibereaza(i); return r; }
	return (int)id;
}

/* ---------------------------------------------------------------- informatii la pornire */

static void nim_bloc(const char *text, int slot, char *o, int max)
{
	o[0] = 0;
	char antet[32];
	snprintf(antet, sizeof(antet), "NIM Socket %d:", slot);
	const char *p = text;
	while ((p = strstr(p, antet))) {
		if (p == text || p[-1] == '\n') break;
		p++;
	}
	if (!p) return;
	p += strlen(antet);
	if (*p == '\n') p++;
	const char *e = strstr(p, "NIM Socket ");
	while (e && e[-1] != '\n') e = strstr(e + 1, "NIM Socket ");
	int n = e ? (int)(e - p) : (int)strlen(p);
	if (n >= max) n = max - 1;
	memcpy(o, p, n);
	o[n] = 0;
}

static int alese(int slot)
{
	const char *sl = getenv("HDS_TUNER_SLOTURI");
	if (!sl || !*sl) return 1;
	for (const char *q = sl; *q; ) {
		int v = 0, are = 0;
		while (*q >= '0' && *q <= '9') { v = v * 10 + (*q++ - '0'); are = 1; }
		if (are && v == slot) return 1;
		while (*q && (*q < '0' || *q > '9')) q++;
	}
	return 0;
}

static int parseaza_info(const struct jv *j, struct info_tuner *t, int max)
{
	const char *nim = j_text(j, "nim_sockets");
	struct jv *lt = j_cheie(j, "tunere");
	if (!lt || lt->tip != J_LISTA) return -1;
	int iesit = 0;
	for (int i = 0; i < lt->n && iesit < max; i++) {
		struct jv *u = j_elem(lt, i);
		struct info_tuner x;
		memset(&x, 0, sizeof(x));
		x.slot = (int)j_int(u, "slot", i);
		if (!alese(x.slot)) continue;
		x.motor = j_bool(u, "motor", 0);
		struct jv *fi = j_cheie(u, "fe_info");
		const char *nume = j_text(fi, "name");
		if (!nume) nume = j_text(u, "nume");
		snprintf(x.nume, sizeof(x.nume), "%s", nume ? nume : "DVB tuner");
		x.tip = (uint32_t)j_int(fi, "type", 0);
		x.fmin = (uint32_t)j_int(fi, "frequency_min", 0);
		x.fmax = (uint32_t)j_int(fi, "frequency_max", 0);
		x.fpas = (uint32_t)j_int(fi, "frequency_stepsize", 0);
		x.ftol = (uint32_t)j_int(fi, "frequency_tolerance", 0);
		x.srmin = (uint32_t)j_int(fi, "symbol_rate_min", 0);
		x.srmax = (uint32_t)j_int(fi, "symbol_rate_max", 0);
		x.srtol = (uint32_t)j_int(fi, "symbol_rate_tolerance", 0);
		x.notif = (uint32_t)j_int(fi, "notifier_delay", 0);
		x.caps = (uint32_t)j_int(fi, "caps", 0);
		struct jv *ds = j_cheie(u, "delsys");
		for (int d = 0; ds && ds->tip == J_LISTA && d < ds->n && x.ndelsys < LEG_MAX_DELSYS; d++)
			x.delsys[x.ndelsys++] = (uint8_t)j_elem(ds, d)->numar;
		struct jv *api = j_cheie(u, "api");
		if (api && api->tip == J_LISTA && api->n >= 2)
			x.api = (uint32_t)(j_elem(api, 0)->numar << 8 | j_elem(api, 1)->numar);
		if (nim) nim_bloc(nim, x.slot, x.nim, sizeof(x.nim));
		if (!x.nim[0]) {
			const char *tipn = j_text(u, "tip");
			snprintf(x.nim, sizeof(x.nim), "\tType: %s\n\tName: %s\n\tFrontend_Device: %d\n", tipn ? tipn : "DVB-S2",
				x.nume, (int)j_int(u, "frontend", x.slot));
		}
		t[iesit++] = x;
	}
	return iesit;
}

int leg_pornire(struct info_tuner *t, int max)
{
	const char *a = getenv("HDS_TUNER");
	if (!a || !*a) {
		jurnal("HDS_TUNER nu e pus: fara tunere prin retea");
		return 0;
	}
	if (!strncmp(a, "tcp:", 4)) a += 4;
	snprintf(gazda, sizeof(gazda), "%s", a);
	snprintf(port, sizeof(port), "%s", PORT_IMPLICIT);
	char *dp = strrchr(gazda, ':');
	if (dp) { *dp = 0; snprintf(port, sizeof(port), "%s", dp + 1); }
	pthread_mutex_init(&ctl.trimite, NULL);
	for (int i = 0; i < LEG_MAX_TUNERE; i++) {
		tun[i].dfd = -1;
		pthread_mutex_init(&tun[i].deschidere, NULL);
	}
	are_cheie = citeste_cheia() == 0;
	const char *cache = getenv("HDS_TUNER_CACHE");
	if (!cache || !*cache) cache = "/etc/enigma2/hdstunerretea-info.json";

	struct jv *info = NULL;
	char *text_info = NULL;
	size_t lung_info = 0;
	if (are_cheie && control_leaga() == 0) {
		if (pipe2(trezire, O_CLOEXEC | O_NONBLOCK) == 0) {
			extern void *hds_fir_retea(void *);
			pthread_t th;
			pthread_attr_t at;
			pthread_attr_init(&at);
			pthread_attr_setdetachstate(&at, PTHREAD_CREATE_DETACHED);
			if (pthread_create(&th, &at, hds_fir_retea, NULL) == 0) fir_pornit = 1;
		}
		struct jv *rasp = NULL;
		if (fir_pornit && cere("\"op\":\"INFO\"}", &rasp, 5000) == 0) {
			info = rasp;
			/* copia pentru pornirile fara receptor: doar ce trebuie pentru tunere */
			FILE *f = fopen(cache, "w");
			if (f) {
				fprintf(f, "{\"nim_sockets\":");
				const char *nim = j_text(info, "nim_sockets");
				size_t ln = nim ? strlen(nim) * 6 + 8 : 8;
				char *b = malloc(ln);
				if (b) { j_scrie_text(b, (int)ln, nim ? nim : ""); fputs(b, f); free(b); }
				fprintf(f, ",\"tunere\":[");
				struct jv *lt = j_cheie(info, "tunere");
				for (int i = 0; lt && i < lt->n; i++) {
					struct jv *u = j_elem(lt, i), *fi = j_cheie(u, "fe_info"), *ds = j_cheie(u, "delsys"), *api = j_cheie(u, "api");
					char nume[300];
					j_scrie_text(nume, sizeof(nume), j_text(fi, "name") ? j_text(fi, "name") : "");
					fprintf(f, "%s{\"slot\":%d,\"motor\":%s,\"fe_info\":{\"name\":%s,\"type\":%d,\"frequency_min\":%lld,"
						"\"frequency_max\":%lld,\"frequency_stepsize\":%lld,\"frequency_tolerance\":%lld,\"symbol_rate_min\":%lld,"
						"\"symbol_rate_max\":%lld,\"symbol_rate_tolerance\":%lld,\"notifier_delay\":%lld,\"caps\":%lld},\"delsys\":[",
						i ? "," : "", (int)j_int(u, "slot", i), j_bool(u, "motor", 0) ? "true" : "false", nume,
						(int)j_int(fi, "type", 0), (long long)j_int(fi, "frequency_min", 0), (long long)j_int(fi, "frequency_max", 0),
						(long long)j_int(fi, "frequency_stepsize", 0), (long long)j_int(fi, "frequency_tolerance", 0),
						(long long)j_int(fi, "symbol_rate_min", 0), (long long)j_int(fi, "symbol_rate_max", 0),
						(long long)j_int(fi, "symbol_rate_tolerance", 0), (long long)j_int(fi, "notifier_delay", 0),
						(long long)j_int(fi, "caps", 0));
					for (int d = 0; ds && ds->tip == J_LISTA && d < ds->n; d++) fprintf(f, "%s%lld", d ? "," : "", (long long)j_elem(ds, d)->numar);
					fprintf(f, "],\"api\":[%lld,%lld]}", api && api->n > 0 ? (long long)j_elem(api, 0)->numar : 5LL,
						api && api->n > 1 ? (long long)j_elem(api, 1)->numar : 11LL);
				}
				fprintf(f, "]}\n");
				fclose(f);
			}
		} else {
			j_elibereaza(rasp);
		}
	} else if (are_cheie) {
		jurnal("receptorul %s:%s nu raspunde acum", gazda, port);
	}
	if (!info) {
		FILE *f = fopen(cache, "r");
		if (f) {
			text_info = malloc(262144);
			if (text_info) {
				lung_info = fread(text_info, 1, 262143, f);
				info = j_citeste(text_info, lung_info);
			}
			fclose(f);
			if (info) jurnal("folosesc lista de tunere salvata in %s", cache);
		}
	}
	int cate = info ? parseaza_info(info, t, max) : 0;
	if (cate < 0) cate = 0;
	j_elibereaza(info);
	free(text_info);
	for (int i = 0; i < cate; i++) sloturi[i] = t[i].slot;
	ntun = cate;
	/* fara receptor la pornire: firul porneste oricum si incearca din 2 in 2 secunde */
	if (!fir_pornit && are_cheie && cate > 0 && pipe2(trezire, O_CLOEXEC | O_NONBLOCK) == 0) {
		extern void *hds_fir_retea(void *);
		pthread_t th;
		pthread_attr_t at;
		pthread_attr_init(&at);
		pthread_attr_setdetachstate(&at, PTHREAD_CREATE_DETACHED);
		if (pthread_create(&th, &at, hds_fir_retea, NULL) == 0) fir_pornit = 1;
	}
	return cate;
}

/* ---------------------------------------------------------------- tunere: imprumut, date */

static int date_leaga(int k)
{
	int fd = conecteaza(3000);
	if (fd < 0) return fd;
	uint8_t dov[32];
	pthread_mutex_lock(&ctl.trimite);
	hds_dovada_date(ctl.k_ses, ctl.sesiune, sloturi[k], dov);
	char sh[17], dh[65];
	hex(sh, ctl.sesiune, 8);
	pthread_mutex_unlock(&ctl.trimite);
	hex(dh, dov, 32);
	char s[200];
	int n = snprintf(s, sizeof(s), "{\"dovada\":\"%s\",\"sesiune\":\"%s\",\"tuner\":%d}", dh, sh, sloturi[k]);
	uint8_t a[ANTET];
	pune_antet(a, T_DATE_SALUT, sloturi[k], 0, 1, n);
	int r = scrie_tot(fd, a, ANTET);
	if (r == 0) r = scrie_tot(fd, (uint8_t *)s, n);
	struct tampon rb = { 0 };
	uint32_t si = 0;
	int tip;
	struct jv *j = NULL;
	if (r == 0) r = citeste_cadru_sinc(fd, &rb, &si, NULL, MAX_DATE, &tip, &j, 5000);
	if (r == 0 && tip == T_EROARE) {
		jurnal("tuner %d: conexiunea de date refuzata: %s", k, j_text(j, "eroare") ? j_text(j, "eroare") : "?");
		r = -EACCES;
	} else if (r == 0 && tip != T_DATE_SALUT_OK) {
		r = -EPROTO;
	}
	j_elibereaza(j);
	if (r < 0) { close(fd); free(rb.b); return r; }
	int rbuf = 4 * 1024 * 1024;
	setsockopt((SOCKET)fd, SOL_SOCKET, SO_RCVBUF, (const char *)&rbuf, sizeof(rbuf));
	struct legtun *t = &tun[k];
	t->dsecv_in = si;
	free(t->rb.b);
	t->rb = rb;
	t->ultim_date = ms();
	t->dfd = fd;
	return 0;
}

static void stare_sesiuni_8001(int k, const struct jv *j, int refuz);

int leg_deschide(int k)
{
	if (k < 0 || k >= ntun) return -ENODEV;
	struct legtun *t = &tun[k];
	pthread_mutex_lock(&t->deschidere);
	if (t->deschisa) { pthread_mutex_unlock(&t->deschidere); return 0; }
	char corp[80];
	snprintf(corp, sizeof(corp), "\"op\":\"TUNER_CERE\",\"tuner\":%d}", sloturi[k]);
	struct jv *j = NULL;
	int r = cere(corp, &j, 10000);
	if (r == 0) {
		const char *c = j_text(j, "cale_ts");
		snprintf(t->cale_ts, sizeof(t->cale_ts), "%s", c ? c : "?");
		jurnal("tuner %d: imprumutat slotul %d (demux %d pe receptor, cale_ts %s)", k, sloturi[k],
			(int)j_int(j, "demux", -1), t->cale_ts);
		struct jv *s8 = j_cheie(j, "sesiuni_8001");
		if (s8 && s8->tip == J_OBIECT) stare_sesiuni_8001(k, s8, 0);
	} else if (j) {
		struct jv *d = j_cheie(j, "detalii");
		if (d) jurnal("tuner %d: refuzat, ocupat_de=%s client=%s", k, j_text(d, "ocupat_de") ? j_text(d, "ocupat_de") : "-",
			j_text(d, "client") ? j_text(d, "client") : "-");
	}
	j_elibereaza(j);
	if (r == 0) {
		r = date_leaga(k);
		if (r < 0) {
			jurnal("tuner %d: conexiunea de date nu merge (%s), eliberez tunerul", k, strerror(-r));
			snprintf(corp, sizeof(corp), "\"op\":\"TUNER_ELIBEREAZA\",\"tuner\":%d}", sloturi[k]);
			cere_async(A_IGNORA, k, corp);
		}
	}
	if (r == 0) {
		t->stat_urm = ms() + 100;
		t->stat_id = 0;
		t->urmarire = 0;
		t->ts_trimise = 0;
		t->acord_in_curs = 0;
		t->deschisa = 1;
		trezeste();
		/* statisticile trimise singure; fara ele (server vechi) firul de retea cere FE_READ_TOATE la 250 ms */
		snprintf(corp, sizeof(corp), "\"interval_ms\":%d,\"op\":\"FE_URMARESTE\",\"tuner\":%d}", STAT_MS, sloturi[k]);
		if (cere(corp, NULL, 3000) == 0) t->urmarire = 1;
		else jurnal("tuner %d: FE_URMARESTE nu merge, citesc semnalul la %d ms", k, STAT_MS);
	}
	pthread_mutex_unlock(&t->deschidere);
	return r;
}

/* fara blocare: se poate chema si din firul de retea */
void leg_inchide(int k)
{
	if (k < 0 || k >= ntun) return;
	struct legtun *t = &tun[k];
	if (!t->deschisa) return;
	t->deschisa = 0;
	int fd = t->dfd;
	t->dfd = -1;
	t->piduri_la = 0;
	inchide_mai_tarziu(fd);
	char corp[80];
	snprintf(corp, sizeof(corp), "\"op\":\"TUNER_ELIBEREAZA\",\"tuner\":%d}", sloturi[k]);
	cere_async(A_IGNORA, k, corp);
	jurnal("tuner %d: eliberat", k);
}

int leg_deschisa(int k) { return k >= 0 && k < ntun && tun[k].deschisa; }

static int rezultate_ok(const struct jv *j)
{
	struct jv *l = j_cheie(j, "rezultate");
	for (int i = 0; l && l->tip == J_LISTA && i < l->n; i++) {
		int64_t v = j_elem(l, i)->numar;
		if (v != 0) return v < 0 ? (int)v : -(int)v;
	}
	return 0;
}

/* Trebuie oprit fluxul 8001 inainte de o scriere pe frontend? Doar la pluginul 0.1.1 (scrierile refuzate cu
   CALE_8001_ACTIVA). De la 0.1.2 receptorul hotaraste singur (acelasi transponder: nimic; altul sau DiSEqC: inchide
   sesiunea), iar o oprire in plus ar tine degeaba bucla enigma2; raspunsul 54 ramane rezerva mai jos. */
static int flux_8001(int k)
{
	if (versiune_plugin >= 102) return 0;
	return !strcmp(tun[k].cale_ts, "streamserver") && tun[k].ts_trimise > 0;
}

/* DMX_PIDURI doar cu sectiunile, sincron: receptorul iese din fluxul 8001 si da frontend-ul inapoi (contract 10.4.1).
   Chemat din firul enigma2, inainte de o scriere pe frontend; poate tine bucla enigma2 pana la cateva secunde. */
static void opreste_flux_8001(int k, const char *motiv)
{
	uint16_t *ts = malloc(8192 * sizeof(uint16_t)), *sect = malloc(8192 * sizeof(uint16_t));
	char *corp = malloc(8192 * 6 + 200);
	if (!ts || !sect || !corp) { free(ts); free(sect); free(corp); return; }
	int nts = 0, nsect = 0;
	dev_piduri(k, ts, &nts, 8192, sect, &nsect, 8192);
	int o = snprintf(corp, 200, "\"op\":\"DMX_PIDURI\",\"sectiuni\":[");
	for (int i = 0; i < nsect; i++) o += sprintf(corp + o, "%s%u", i ? "," : "", sect[i]);
	sprintf(corp + o, "],\"ts\":[],\"tuner\":%d}", sloturi[k]);
	long long t0 = ms();
	int r = cere(corp, NULL, OPRIRE_FLUX_MS);
	tun[k].ts_trimise = 0;
	jurnal("tuner %d: opresc fluxul 8001 inainte de %s (%d sectiuni raman): %s in %lld ms", k, motiv, nsect,
		r == 0 ? "gata" : strerror(-r), ms() - t0);
	free(ts); free(sect); free(corp);
}

/* dupa o scriere pe frontend care a oprit fluxul: setul intreg pleaca o singura data, acum */
static void reia_piduri(int k, int oprit)
{
	tun[k].acord_in_curs = 0;
	if (oprit && tun[k].deschisa) {
		tun[k].piduri_la = ms();
		trezeste();
	}
}

int leg_acord(int k, const uint32_t *cmd, const uint32_t *data, int n)
{
	if (!leg_deschisa(k)) return -ENOTCONN;
	struct legtun *t = &tun[k];
	t->acord_in_curs = 1;
	int oprit = 0;
	if (flux_8001(k)) { opreste_flux_8001(k, "acord"); oprit = 1; }
	/* [DTV_CLEAR, proprietati..., DTV_TUNE] in bucati de cel mult 16 (nucleul le aduna pana la DTV_TUNE) */
	uint32_t c[70], d[70];
	int m = 0;
	c[m] = 2; d[m++] = 0;
	for (int i = 0; i < n && m < 68; i++) { c[m] = cmd[i]; d[m++] = data[i]; }
	c[m] = 1; d[m++] = 0;
	for (int p = 0; p < m; p += MAX_PROP) {
		char corp[1200];
		int o = snprintf(corp, sizeof(corp), "\"op\":\"FE_SET_PROPERTY\",\"tuner\":%d,\"props\":[", sloturi[k]);
		for (int i = p; i < m && i < p + MAX_PROP; i++)
			o += snprintf(corp + o, sizeof(corp) - o, "%s[%u,%u]", i > p ? "," : "", c[i], d[i]);
		snprintf(corp + o, sizeof(corp) - o, "]}");
		struct jv *j = NULL;
		int r = cere(corp, &j, 5000);
		int cod = r < 0 ? (int)j_int(j, "cod", 0) : 0;
		if (r == 0) r = rezultate_ok(j);
		j_elibereaza(j);
		if (r < 0 && cod == COD_CALE_8001_ACTIVA && !oprit) {
			/* fluxul curgea fara sa stim (de ex. calea aflata abia acum): il oprim si reluam acordul de la inceput */
			opreste_flux_8001(k, "acord refuzat cu CALE_8001_ACTIVA");
			oprit = 1;
			p = -MAX_PROP;
			continue;
		}
		if (r < 0) { reia_piduri(k, oprit); return r; }
	}
	t->stat_urm = ms() + 50;
	reia_piduri(k, oprit);
	trezeste();
	return 0;
}

int leg_sec(int k, int op, uint32_t val, const uint8_t *date, int len, int *motiv)
{
	if (!leg_deschisa(k)) return -ENOTCONN;
	char corp[200];
	int s = sloturi[k];
	switch (op) {
	case SEC_TENSIUNE: snprintf(corp, sizeof(corp), "\"op\":\"FE_SET_VOLTAGE\",\"tuner\":%d,\"voltage\":%u}", s, val); break;
	case SEC_TON: snprintf(corp, sizeof(corp), "\"op\":\"FE_SET_TONE\",\"tone\":%u,\"tuner\":%d}", val, s); break;
	case SEC_TENSIUNE_MARITA: snprintf(corp, sizeof(corp), "\"high\":%u,\"op\":\"FE_ENABLE_HIGH_LNB_VOLTAGE\",\"tuner\":%d}", val, s); break;
	case SEC_BURST: snprintf(corp, sizeof(corp), "\"burst\":%u,\"op\":\"FE_DISEQC_SEND_BURST\",\"tuner\":%d}", val, s); break;
	case SEC_DISEQC: {
		int o = snprintf(corp, sizeof(corp), "\"msg\":[");
		for (int i = 0; i < len && i < 6; i++) o += snprintf(corp + o, sizeof(corp) - o, "%s%u", i ? "," : "", date[i]);
		snprintf(corp + o, sizeof(corp) - o, "],\"op\":\"FE_DISEQC_SEND_MASTER_CMD\",\"tuner\":%d}", s);
		break;
	}
	default: return -EINVAL;
	}
	tun[k].acord_in_curs = 1;
	int oprit = 0;
	if (flux_8001(k)) { opreste_flux_8001(k, "SEC"); oprit = 1; }
	struct jv *j = NULL;
	int r = cere(corp, &j, 3000);
	if (r < 0 && !oprit && (int)j_int(j, "cod", 0) == COD_CALE_8001_ACTIVA) {
		j_elibereaza(j);
		opreste_flux_8001(k, "SEC refuzat cu CALE_8001_ACTIVA");
		oprit = 1;
		r = cere(corp, &j, 3000);
	}
	if (r < 0 && motiv) *motiv = (int)j_int(j, "cod", 0);
	j_elibereaza(j);
	reia_piduri(k, oprit);
	return r;
}

void leg_piduri_schimbate(int k)
{
	if (k < 0 || k >= ntun || !tun[k].deschisa) return;
	if (!tun[k].piduri_la) {
		tun[k].piduri_la = ms() + PIDURI_MS;
		trezeste();
	}
}

int leg_citeste_prop(int k, const uint32_t *cmd, uint32_t *data, int32_t *rez, int n)
{
	for (int i = 0; i < n; i++) { rez[i] = -1; data[i] = 0; }
	if (k < 0 || k >= ntun) return -ENODEV;
	for (int p = 0; p < n; p += MAX_PROP) {
		char corp[400];
		int o = snprintf(corp, sizeof(corp), "\"op\":\"FE_GET_PROPERTY\",\"props\":[");
		for (int i = p; i < n && i < p + MAX_PROP; i++) o += snprintf(corp + o, sizeof(corp) - o, "%s%u", i > p ? "," : "", cmd[i]);
		snprintf(corp + o, sizeof(corp) - o, "],\"tuner\":%d}", sloturi[k]);
		struct jv *j = NULL;
		int r = cere(corp, &j, 3000);
		if (r < 0) { j_elibereaza(j); return r; }
		struct jv *l = j_cheie(j, "props");
		for (int e = 0; l && l->tip == J_LISTA && e < l->n; e++) {
			struct jv *u = j_elem(l, e);
			uint32_t c = (uint32_t)j_int(u, "cmd", -1);
			for (int i = p; i < n && i < p + MAX_PROP; i++)
				if (cmd[i] == c) {
					rez[i] = (int32_t)j_int(u, "result", -1);
					data[i] = (uint32_t)j_int(u, "data", 0);
				}
		}
		j_elibereaza(j);
	}
	return 0;
}

/* ---------------------------------------------------------------- firul de retea */

static void statistici_din(int k, const struct jv *j)
{
	struct statistici st;
	memset(&st, 0, sizeof(st));
	st.status = (uint32_t)j_int(j, "status", 0);
	st.ber = (uint32_t)j_int(j, "ber", 0);
	st.snr = (uint16_t)j_int(j, "snr", 0);
	st.putere = (uint16_t)j_int(j, "signal", 0);
	st.ucb = (uint32_t)j_int(j, "ucb", 0);
	/* "stats": lista de {"cmd":62|63,"stats":[[scale,value],...]} (ca FE_GET_PROPERTY) sau obiect {"62":[[..]]} */
	struct jv *s = j_cheie(j, "stats");
	for (int i = 0; s && (s->tip == J_LISTA || s->tip == J_OBIECT) && i < s->n; i++) {
		struct jv *u = j_elem(s, i), *l;
		long cmd;
		if (s->tip == J_LISTA) { cmd = (long)j_int(u, "cmd", 0); l = j_cheie(u, "stats"); }
		else { cmd = atol(s->chei[i]); l = u; }
		uint8_t *nn, *sc;
		int64_t *v;
		if (cmd == 63) { nn = &st.cnr_n; sc = st.cnr_scala; v = st.cnr; }
		else if (cmd == 62) { nn = &st.put_n; sc = st.put_scala; v = st.put; }
		else continue;
		for (int e = 0; l && l->tip == J_LISTA && e < l->n && e < 4; e++) {
			struct jv *p = j_elem(l, e);
			if (!p || p->tip != J_LISTA || p->n < 2) continue;
			sc[e] = (uint8_t)j_elem(p, 0)->numar;
			v[e] = j_elem(p, 1)->numar;
			*nn = e + 1;
		}
	}
	dev_statistici(k, &st);
}

/* Contorul 8001 al receptorului (contract 10.4.2): pe HiSilicon fiecare sesiune 8001 lasa memorie ocupata pana la
   repornirea completa. Se scrie in jurnal si intr-un fisier de stare pe care il citeste puntea si il arata fereastra
   de pe Windows (meniul „Receptoare”). Plugin 0.1.3: starea vine si in raspunsul la TUNER_CERE si in DATE_FLUX, deci
   fisierul are numarul si sub pragul de avertisment. */
#define CALE_STARE_8001 "/dev/shm/hds/sesiuni-8001.json"
static void stare_sesiuni_8001(int k, const struct jv *j, int refuz)
{
	static int ultim_n = -2, ultim_rep = -1;
	int n = (int)j_int(j, "sesiuni", -1), prag = (int)j_int(j, "refuz", 35), avert = (int)j_int(j, "avertisment", 25);
	if (n < 0) return;
	int repornire = refuz || j_bool(j, "repornire_necesara", 0);
	const char *mesaj = j_text(j, "mesaj");
	for (const char *c = mesaj; c && *c; c++)
		if (!((*c >= 'a' && *c <= 'z') || (*c >= '0' && *c <= '9') || *c == '_')) { mesaj = NULL; break; }
	if (!mesaj) mesaj = repornire ? "repornire_completa_necesara" : n >= avert ? "sesiuni_8001_multe" : "";
	const char *nivel = repornire ? "repornire" : n >= avert ? "avertisment" : "bine";
	if (n != ultim_n || repornire != ultim_rep)
		jurnal("tuner %d: receptorul a dat %d sesiuni pe portul 8001 de la pornire (avertisment la %d, refuz la %d)%s", k, n,
			avert, prag, repornire ? ": TREBUIE REPORNIT COMPLET (nu doar interfata; cu motor, dupa ce se opreste antena)" : "");
	ultim_n = n;
	ultim_rep = repornire;
	FILE *f = fopen(CALE_STARE_8001 ".tmp", "w");
	if (!f) return;
	fprintf(f, "{\"sesiuni\":%d,\"avertisment\":%d,\"refuz\":%d,\"nivel\":\"%s\",\"repornire_necesara\":%s,\"mesaj\":\"%s\","
		"\"receptor\":\"%s\",\"plugin\":%d}\n", n, avert, prag, nivel, repornire ? "true" : "false", mesaj, gazda, versiune_plugin);
	fclose(f);
	rename(CALE_STARE_8001 ".tmp", CALE_STARE_8001);
}

static void trateaza_raspuns(struct jv *j)
{
	uint32_t id = (uint32_t)j_int(j, "id", 0);
	pthread_mutex_lock(&ast_lacat);
	int i;
	for (i = 0; i < MAX_AST; i++)
		if (ast[i].folosit && !ast[i].gata && ast[i].id == id) break;
	if (i == MAX_AST) { pthread_mutex_unlock(&ast_lacat); j_elibereaza(j); return; }
	int fel = ast[i].fel, k = ast[i].k;
	if (fel == A_ASTEAPTA) {
		ast[i].raspuns = j;
		ast[i].gata = 1;
		pthread_cond_broadcast(&ast_cond);
		pthread_mutex_unlock(&ast_lacat);
		return;
	}
	ast[i].folosit = 0;
	pthread_mutex_unlock(&ast_lacat);
	int ok = j_bool(j, "ok", 0);
	if (fel == A_STATISTICI && k >= 0 && k < ntun) {
		if (tun[k].stat_id == (int)id) tun[k].stat_id = 0;
		if (ok && tun[k].deschisa) statistici_din(k, j);
	} else if (fel == A_PIDURI && k >= 0 && k < ntun) {
		struct jv *rs = j_cheie(j, "respinse");
		for (int e = 0; rs && rs->tip == J_LISTA && e < rs->n; e++) {
			struct jv *u = j_elem(rs, e);
			jurnal("tuner %d: PID %d respins: %s", k, (int)j_int(u, "pid", -1), j_text(u, "eroare") ? j_text(u, "eroare") : "?");
			if ((int)j_int(u, "cod", 0) == COD_REPORNIRE_NECESARA && e == 0) stare_sesiuni_8001(k, j_cheie(u, "detalii"), 1);
		}
		/* plugin 0.1.2: PID-uri cerute care nu sunt in sesiunea 8001 (receptorul redeschide singur, rar) */
		struct jv *nc = j_cheie(j, "neacoperite");
		if (nc && nc->tip == J_LISTA && nc->n) jurnal("tuner %d: %d PID-uri inca in afara sesiunii 8001", k, nc->n);
		const char *c = j_text(j, "cale_ts");
		if (c && strcmp(c, tun[k].cale_ts)) {
			snprintf(tun[k].cale_ts, sizeof(tun[k].cale_ts), "%s", c);
			jurnal("tuner %d: cale_ts = %s", k, c);
		}
		/* PID-urile ts primite de receptor (in 8001 cel mult 16 impreuna cu sectiunile; receptorul taie, noi doar notam) */
		struct jv *lts = j_cheie(j, "ts");
		if (ok && lts && lts->tip == J_LISTA) tun[k].ts_trimise = lts->n;
		if (!ok) jurnal("tuner %d: DMX_PIDURI refuzat: %s", k, j_text(j, "eroare") ? j_text(j, "eroare") : "?");
	} else if (!ok) {
		jurnal("receptorul: %s la o cerere fara asteptare", j_text(j, "eroare") ? j_text(j, "eroare") : "?");
	}
	j_elibereaza(j);
}

static void trateaza_anunt(struct jv *j)
{
	const char *a = j_text(j, "anunt");
	if (!a) { j_elibereaza(j); return; }
	int k = local_din_slot((int)j_int(j, "tuner", -1));
	if (!strcmp(a, "TUNER_PIERDUT")) {
		const char *mo = j_text(j, "motiv");
		jurnal("tuner %d: receptorul a luat tunerul inapoi (%s)", k, mo ? mo : "?");
		if (k >= 0) {
			struct legtun *t = &tun[k];
			t->deschisa = 0;
			int fd = t->dfd;
			t->dfd = -1;
			inchide_mai_tarziu(fd);
			dev_pierdut(k, 25);
		}
	} else if (!strcmp(a, "FE_STATISTICI")) {
		if (k >= 0 && tun[k].deschisa) {
			if (j_bool(j, "schimbare", 0)) dev_eveniment(k, (uint32_t)j_int(j, "status", 0));
			statistici_din(k, j);
		}
	} else if (!strcmp(a, "DATE_CALE")) {
		const char *c = j_text(j, "cale_ts");
		struct jv *lim = j_cheie(j, "limite");
		jurnal("tuner %d: cale_ts = %s%s", k, c ? c : "?", lim ? " (cu limita de PID-uri)" : "");
		if (k >= 0 && c) snprintf(tun[k].cale_ts, sizeof(tun[k].cale_ts), "%s", c);
	} else if (!strcmp(a, "DATE_FLUX")) {
		const char *mo = j_text(j, "motiv");
		jurnal("tuner %d: fluxul 8001 %s%s%s%s (sesiuni in acest imprumut: %d)", k, j_bool(j, "curge", 0) ? "curge" : "s-a oprit",
			mo ? ": " : "", mo ? mo : "", j_bool(j, "renuntat", 0) ? " (receptorul renunta pana la alt acord)" : "",
			(int)j_int(j, "sesiuni_imprumut", -1));
		struct jv *c8 = j_cheie(j, "contor_8001");
		if (k >= 0 && c8 && c8->tip == J_OBIECT) stare_sesiuni_8001(k, c8, 0);
	} else if (!strcmp(a, "SESIUNI_8001")) {
		stare_sesiuni_8001(k, j, 0);
	} else if (!strcmp(a, "INREGISTRARE_APROPIATA")) {
		jurnal("tuner %d: pe receptor incepe o inregistrare in %d s", k, (int)j_int(j, "secunde", 0));
	} else {
		jurnal("anunt de la receptor: %s", a);
	}
	j_elibereaza(j);
}

static void control_cazut(const char *motiv)
{
	pthread_mutex_lock(&ctl.trimite);
	int fd = ctl.fd;
	ctl.fd = -1;
	ctl.autentificat = 0;
	ctl.rb.len = 0;
	pthread_mutex_unlock(&ctl.trimite);
	if (fd < 0) return;
	jurnal("legatura de control cu receptorul a cazut (%s)", motiv);
	close(fd);
	/* toate asteptarile se termina; tunerele se pierd (receptorul le elibereaza singur, contract 4) */
	pthread_mutex_lock(&ast_lacat);
	for (int i = 0; i < MAX_AST; i++)
		if (ast[i].folosit) {
			if (ast[i].fel == A_ASTEAPTA) { ast[i].gata = 1; ast[i].raspuns = NULL; }
			else ast[i].folosit = 0;
		}
	pthread_cond_broadcast(&ast_cond);
	pthread_mutex_unlock(&ast_lacat);
	for (int k = 0; k < ntun; k++) {
		if (!tun[k].deschisa) continue;
		tun[k].deschisa = 0;
		int dfd = tun[k].dfd;
		tun[k].dfd = -1;
		if (dfd >= 0) close(dfd);
		tun[k].stat_id = 0;
		dev_pierdut(k, -1);
	}
}

static int citeste_din(int fd, struct tampon *rb, size_t max)
{
	if (tampon_loc(rb, 262144) < 0) return -ENOMEM;
	size_t cat = rb->cap - rb->len;
	if (cat > max) cat = max;
	ssize_t g = recv(fd, rb->b + rb->len, cat, MSG_DONTWAIT);
	if (g == 0) return -ECONNRESET;
	if (g < 0) return (errno == EAGAIN || errno == EINTR) ? 0 : -errno;
	rb->len += g;
	return (int)g;
}

static void control_citeste(void)
{
	int r = citeste_din(ctl.fd, &ctl.rb, 1 << 20);
	if (r < 0) { control_cazut(r == -ECONNRESET ? "inchisa de receptor" : strerror(-r)); return; }
	if (r > 0) ctl.ultim_primit = ms();
	for (;;) {
		int tip, canal;
		const uint8_t *s;
		uint32_t n;
		size_t total;
		int c = cadru_din_tampon(&ctl.rb, &ctl.secv_in, ctl.k_ses, MAX_CONTROL, &tip, &canal, &s, &n, &total);
		if (c < 0) { control_cazut(c == -EACCES ? "MAC gresit" : "cadru stricat"); return; }
		if (c == 0) return;
		struct jv *j = (tip == T_VIATA) ? NULL : j_citeste((const char *)s, n);
		tampon_consuma(&ctl.rb, total);
		switch (tip) {
		case T_RASPUNS: if (j) trateaza_raspuns(j); j = NULL; break;
		case T_ANUNT: if (j) trateaza_anunt(j); j = NULL; break;
		case T_EROARE:
			jurnal("EROARE de la receptor: %s (cod %d)", j_text(j, "eroare") ? j_text(j, "eroare") : "?", (int)j_int(j, "cod", 0));
			break;
		case T_LA_REVEDERE:
			jurnal("receptorul inchide legatura: %s", j_text(j, "motiv") ? j_text(j, "motiv") : "?");
			j_elibereaza(j);
			control_cazut("la revedere");
			return;
		default: break;           /* VIATA si tipuri necunoscute: se ignora (contract 3.2) */
		}
		j_elibereaza(j);
		if (ctl.fd < 0) return;
	}
}

static void date_cazute(int k, const char *motiv)
{
	struct legtun *t = &tun[k];
	if (t->dfd >= 0) close(t->dfd);
	t->dfd = -1;
	t->rb.len = 0;
	if (!t->deschisa) return;
	jurnal("tuner %d: conexiunea de date a cazut (%s), o refac", k, motiv);
	/* tunerul ramane imprumutat (contract 10.5); se reface in firul asta */
	if (date_leaga(k) < 0) {
		jurnal("tuner %d: nu pot reface conexiunea de date, eliberez", k);
		leg_inchide(k);
		dev_pierdut(k, -3);
	} else {
		tun[k].piduri_la = ms();
	}
}

static void date_citeste(int k)
{
	struct legtun *t = &tun[k];
	int r = citeste_din(t->dfd, &t->rb, 4 << 20);
	if (r < 0) { date_cazute(k, r == -ECONNRESET ? "inchisa" : strerror(-r)); return; }
	if (r > 0) t->ultim_date = ms();
	for (;;) {
		int tip, canal;
		const uint8_t *s;
		uint32_t n;
		size_t total;
		int c = cadru_din_tampon(&t->rb, &t->dsecv_in, NULL, MAX_DATE, &tip, &canal, &s, &n, &total);
		if (c < 0) { date_cazute(k, "cadru stricat"); return; }
		if (c == 0) break;
		if (tip == T_TS) {
			dev_ts(k, s, (int)(n - n % 188));
		} else if (tip == T_SECTIUNE && n >= 7) {
			dev_sectiune(k, ia16(s) & 0x1fff, s + 4, (int)n - 4);
		} else if (tip == T_DATE_STARE) {
			struct jv *j = j_citeste((const char *)s, n);
			int64_t at = j_int(j, "aruncat_ts_octeti", 0), as = j_int(j, "aruncat_sectiuni", 0);
			if (at || as) jurnal("tuner %d: receptorul a aruncat %lld octeti TS si %lld sectiuni (PC-ul nu citeste destul)", k,
				(long long)at, (long long)as);
			j_elibereaza(j);
		}
		tampon_consuma(&t->rb, total);
	}
}

void *hds_fir_retea(void *u)
{
	(void)u;
	long long ultim_ceas = 0, ultima_legare = 0;
	uint16_t *ts = malloc(8192 * sizeof(uint16_t)), *sect = malloc(8192 * sizeof(uint16_t));
	char *corp = malloc(8192 * 12 + 200);
	for (;;) {
		pthread_mutex_lock(&inchis_lacat);
		for (int i = 0; i < nde_inchis; i++) close(de_inchis[i]);
		nde_inchis = 0;
		pthread_mutex_unlock(&inchis_lacat);

		long long t = ms();
		if (ctl.fd < 0 && t - ultima_legare >= 2000) {
			ultima_legare = t;
			control_leaga();
			t = ms();
		}

		struct pollfd pf[LEG_MAX_TUNERE + 2];
		int kk[LEG_MAX_TUNERE + 2];
		int n = 0;
		pf[n].fd = trezire[0]; pf[n].events = POLLIN; kk[n++] = -2;
		if (ctl.fd >= 0) { pf[n].fd = ctl.fd; pf[n].events = POLLIN; kk[n++] = -1; }
		for (int k = 0; k < ntun; k++)
			if (tun[k].deschisa && tun[k].dfd >= 0) { pf[n].fd = tun[k].dfd; pf[n].events = POLLIN; kk[n++] = k; }
		int r = poll(pf, n, 50);
		t = ms();
		for (int i = 0; r > 0 && i < n; i++) {
			if (!pf[i].revents) continue;
			if (kk[i] == -2) { char b[64]; while (hds_pipe_citeste_nb(trezire[0], b, sizeof(b)) > 0) {} }
			else if (kk[i] == -1) { if (ctl.fd == pf[i].fd) control_citeste(); }
			else if (tun[kk[i]].dfd == pf[i].fd && tun[kk[i]].deschisa) date_citeste(kk[i]);
		}
		if (ctl.fd >= 0) {
			if (t - ctl.ultim_primit > 5000) control_cazut("5 s fara niciun cadru");
			else if (t - ctl.ultim_trimis >= 1000) {
				char v[40];
				int ln = snprintf(v, sizeof(v), "{\"t\":%lld}", t);
				ctl_trimite(T_VIATA, v, ln);
			}
		}
		for (int k = 0; k < ntun && ctl.fd >= 0; k++) {
			struct legtun *tu = &tun[k];
			if (!tu->deschisa) continue;
			if (tu->dfd >= 0 && t - tu->ultim_date > 15000) date_cazute(k, "15 s fara date");
			if (tu->stat_id && t - tu->stat_trimis > 3000) tu->stat_id = 0;
			if (!tu->urmarire && !tu->stat_id && t >= tu->stat_urm) {
				char c[80];
				snprintf(c, sizeof(c), "\"op\":\"FE_READ_TOATE\",\"tuner\":%d}", sloturi[k]);
				int id = cere_async(A_STATISTICI, k, c);
				if (id > 0) { tu->stat_id = id; tu->stat_trimis = t; }
				tu->stat_urm = t + STAT_MS;
			}
			/* cat enigma2 opreste fluxul 8001 si acordeaza, lotul asteapta; dupa acord pleaca o singura data */
			if (tu->piduri_la && t >= tu->piduri_la && !tu->acord_in_curs && ts && sect && corp) {
				tu->piduri_la = 0;
				int nts, nsect;
				dev_piduri(k, ts, &nts, 8192, sect, &nsect, 8192);
				tu->ts_trimise = nts;
				int o = snprintf(corp, 200, "\"op\":\"DMX_PIDURI\",\"sectiuni\":[");
				for (int i = 0; i < nsect; i++) o += sprintf(corp + o, "%s%u", i ? "," : "", sect[i]);
				o += sprintf(corp + o, "],\"ts\":[");
				for (int i = 0; i < nts; i++) o += sprintf(corp + o, "%s%u", i ? "," : "", ts[i]);
				sprintf(corp + o, "],\"tuner\":%d}", sloturi[k]);
				cere_async(A_PIDURI, k, corp);
				{ char lst[200]; int lp = 0; lst[0] = 0; for (int i = 0; i < nsect && lp < 170; i++) lp += sprintf(lst + lp, "%s0x%x", i ? "," : "", sect[i]);
				  char lt[200]; int lq = 0; lt[0] = 0; for (int i = 0; i < nts && lq < 170; i++) lq += sprintf(lt + lq, "%s%u", i ? "," : "", ts[i]);
				  jurnal("tuner %d: DMX_PIDURI %d ts [%s], %d sectiuni [%s]", k, nts, lt, nsect, lst); }
			}
		}
		/* asteptarile fara raspuns de 15 s se sterg */
		pthread_mutex_lock(&ast_lacat);
		for (int i = 0; i < MAX_AST; i++)
			if (ast[i].folosit && ast[i].fel != A_ASTEAPTA && t - ast[i].trimis > 15000) ast[i].folosit = 0;
		pthread_mutex_unlock(&ast_lacat);
		if (t - ultim_ceas >= 200) {
			ultim_ceas = t;
			dev_ceas();
		}
	}
	return NULL;
}
