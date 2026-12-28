/*
 * dvbfals.c - tunere DVB virtuale pentru enigma2 pe PC, fara modul de nucleu si fara root.
 * Autor: Monea Software (moneasoftware.com) pentru HD Satelit (hdsatelit.com)
 *
 * Se incarca cu LD_PRELOAD=dvbfals.so doar pentru procesul enigma2. Face:
 *  - /dev/dvb/adapter0/frontendN, demuxN, dvrN si /sys/class/dvb/dvb0.frontendN (dupa tunerele alese de pe receptor);
 *  - /proc/bus/nim_sockets cu blocurile venite de la receptor (altfel meniurile de tuner sunt goale);
 *  - demux in software: filtre de sectiuni (filter/mask/mode ca nucleul), TS, PES, mai multe deschideri pe acelasi tuner,
 *    DMX_SET_SOURCE (enigma2 imparte un demux doar daca sursa se potriveste), dvr scris (redare, timeshift);
 *  - frontend: acord, SEC (ton, tensiune, DiSEqC, burst), semnal din cache, evenimente pentru bucla principala.
 *
 * Fd-urile date aplicatiei sunt capete de socketpair adevarate: poll/select/read/blocant/neblocant merg din nucleu.
 * Sectiuni: SOCK_SEQPACKET (o sectiune la un read). TS/PES: SOCK_STREAM. Frontend: un octet pe eveniment.
 * Protocolul de retea e in legatura.c.
 *
 * Variabile (vezi si legatura.c): HDS_TUNER_LOG=1 (jurnal pe stderr), HDS_TUNER_JURNAL=/cale, HDS_TUNER_DEMUXURI (3).
 *
 * Cu HDS_DECODOR=/cale/socket (emulatorul pe PC, 15.09.2026, vezi decodor.c): si /dev/dvb/adapter0/video0 si audio0
 * virtuale (ioctl-urile VIDEO_* / AUDIO_* folosite de decoder.cpp), robinetul PID-urilor DMX_OUT_DECODER spre decodorul
 * din software, DMX_GET_STC din PCR si /proc/stb/vmpeg/... mutat in /dev/shm/hds-stb/vmpeg/... Fara variabila, nimic nou.
 *
 * HDS_DEMUX=1 (the Android application, 25.12.2026): demux and dvr exist without any tuner, for channels that come over HTTP and for recordings; video0 and audio0
 * are then those of the library after this one (ecran.so) and the packets go to them through robinet.c.
 */
#define _GNU_SOURCE
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <time.h>
#include <sys/syscall.h>
#include <poll.h>
#include <pthread.h>
#include <dlfcn.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/mman.h>
#include <linux/dvb/version.h>
#include <linux/dvb/frontend.h>
#include <linux/dvb/dmx.h>
#include <linux/dvb/video.h>
#include <linux/dvb/audio.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <arpa/inet.h>

#include "legatura.h"
#include "decodor.h"

#define MAX_FD 4096
#define MAX_DEMUX 8
#define MAX_PIDURI_FILTRU 128
#define TAMPON_IESIRE (188 * 348)   /* ~65 KB pe filtru TS, golit dupa fiecare bucata venita din retea */
#define EV_MAX 16

#ifndef DMX_SET_SOURCE
#define DMX_SET_SOURCE_NR 49        /* _IOW('o', 49, enum dmx_source), scos din nucleu la 4.14, folosit de enigma2 */
#endif
#define DMX_SOURCE_DVR0_V 16

/* ---------------------------------------------------------------- functiile adevarate */

static int (*r_open)(const char *, int, ...);
static int (*r_open64)(const char *, int, ...);
static int (*r_openat)(int, const char *, int, ...);
static int (*r_openat64)(int, const char *, int, ...);
static int (*r_ioctl)(int, unsigned long, ...);
static int (*r_ioctl64)(int, unsigned long, ...);
static int (*r_close)(int);
static int (*r_access)(const char *, int);
static int (*r_faccessat)(int, const char *, int, int);
static int (*r_euidaccess)(const char *, int);

static pid_t proprietar;          /* procesul care a deschis dispozitivele (paza la vfork/fork) */
static int jurnal_pornit = -1;
static FILE *jurnal_fisier;
static pthread_mutex_t jurnal_lacat = PTHREAD_MUTEX_INITIALIZER;

static void real_init(void)
{
	if (r_close) return;
	r_open = dlsym(RTLD_NEXT, "open");
	r_open64 = dlsym(RTLD_NEXT, "open64");
	r_openat = dlsym(RTLD_NEXT, "openat");
	r_openat64 = dlsym(RTLD_NEXT, "openat64");
	r_ioctl = dlsym(RTLD_NEXT, "ioctl");
	r_ioctl64 = dlsym(RTLD_NEXT, "__ioctl_time64");
	r_access = dlsym(RTLD_NEXT, "access");
	r_faccessat = dlsym(RTLD_NEXT, "faccessat");
	r_euidaccess = dlsym(RTLD_NEXT, "euidaccess");
	r_close = dlsym(RTLD_NEXT, "close");
}

void jurnal(const char *fmt, ...)
{
	if (jurnal_pornit < 0) {
		const char *f = getenv("HDS_TUNER_JURNAL");
		if (f && *f) {
			jurnal_fisier = fopen(f, "a");
			if (jurnal_fisier) setvbuf(jurnal_fisier, NULL, _IOLBF, 0);
		}
		jurnal_pornit = (jurnal_fisier || getenv("HDS_TUNER_LOG")) ? 1 : 0;
	}
	if (!jurnal_pornit) return;
	struct timespec t;
	clock_gettime(CLOCK_REALTIME, &t);
	struct tm tm;
	localtime_r(&t.tv_sec, &tm);
	pthread_mutex_lock(&jurnal_lacat);
	FILE *o = jurnal_fisier ? jurnal_fisier : stderr;
	/* pid+tid pe fiecare rand: 19.09.2026, gasirea cursei de reconectare (coordonator: "instrumenteaza cu gettid()") */
	fprintf(o, "[dvbfals] %02d:%02d:%02d.%03ld pid=%d tid=%ld ", tm.tm_hour, tm.tm_min, tm.tm_sec, t.tv_nsec / 1000000,
		(int)getpid(), (long)syscall(SYS_gettid));
	va_list ap;
	va_start(ap, fmt);
	vfprintf(o, fmt, ap);
	va_end(ap);
	fputc('\n', o);
	pthread_mutex_unlock(&jurnal_lacat);
}

static long long acum_ms(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1000LL + t.tv_nsec / 1000000;
}

/* ---------------------------------------------------------------- stare */

enum { K_NIMIC, K_FE, K_DMX, K_DVR, K_VIDEO, K_AUDIO };
#define EV_VIDEO_MAX 8
enum { F_NIMIC, F_SECT, F_PES };
enum { S_NESETAT, S_FRONT, S_DVR };

struct vfd {
	int fel;            /* K_* */
	int idx;            /* frontend / demux / dvr */
	int fd;             /* numarul dat aplicatiei */
	int intern;         /* capatul nostru */
	dev_t dev;
	ino_t ino;
	int flags;          /* O_ACCMODE la deschidere */

	/* filtru de demux */
	int ftip;           /* F_* */
	int activ;
	int bufsize;
	/* sectiuni */
	uint16_t pid;
	uint8_t fval[18], mam[18], manm[18];
	int doneq, crc, oneshot;
	uint8_t sec[4096 + 188];
	int seclen, secneed, cc;
	/* PES / TS */
	int iesire;         /* DMX_OUT_* */
	int pes_tip;
	uint16_t pids[MAX_PIDURI_FILTRU];
	int npids;
	int cc_pes;
	uint8_t *tampon;
	int tlen;
	long long pierdute;
	/* video0: evenimente in asteptare (VIDEO_GET_EVENT), semnalate cu un octet urgent TCP (POLLPRI) */
	struct video_event vev[EV_VIDEO_MAX];
	int vev_n;
};

struct tuner {
	struct info_tuner i;
	int deschise;                           /* fd-uri frontend deschise de aplicatie */
	uint32_t pcmd[64], pdata[64];           /* proprietati adunate de la DTV_CLEAR */
	int np;
	uint32_t acmd[64], adata[64];           /* ultimul acord trimis */
	int na;
	uint32_t delsys_curent;
	struct statistici st;
	int sesiune_ceruta;                     /* s-a incercat deschiderea pentru acordul curent */
	uint32_t ev[EV_MAX];
	int ev_prim, ev_n, ev_depasit;
	uint16_t pidref_ts[8192];               /* filtre TS/PES pe PID (spre "ts" din DMX_PIDURI) */
	uint16_t pidref_sect[8192];             /* filtre de sectiuni pe PID (spre "sectiuni") */
	long long inchide_la;                   /* 0 = nu se inchide */
	int tensiune, ton;                      /* ultimele valori trimise (pentru jurnal) */
	uint32_t prop_cache_cmd[32], prop_cache_data[32];
	int prop_cache_n;
	long long prop_cache_la;
	long long ultim_ev;                     /* ultimul eveniment explicit de la server */
};

struct demux {
	int sursa_tip;      /* S_* */
	int sursa_nr;
};

static pthread_mutex_t lacat = PTHREAD_MUTEX_INITIALIZER;
static pthread_once_t o_data = PTHREAD_ONCE_INIT;
static struct vfd *tabel[MAX_FD];
/* aceleasi intrari, intr-o lista scurta: pe fiecare pachet TS nu se trece prin tot tabelul */
#define MAX_DESCHISE 512
static struct vfd *lista[MAX_DESCHISE];
static int nlista;
#define PENTRU_FIECARE(v) for (int _i = 0; _i < nlista; _i++) for (struct vfd *v = lista[_i]; v; v = NULL)

static void lista_adauga(struct vfd *v)
{
	if (nlista < MAX_DESCHISE) lista[nlista++] = v;
}

static void lista_scoate(struct vfd *v)
{
	for (int i = 0; i < nlista; i++)
		if (lista[i] == v) { lista[i] = lista[--nlista]; return; }
}
static struct tuner tunere[LEG_MAX_TUNERE];
static int ntunere;
static struct demux demuxuri[MAX_DEMUX];
static int ndemux = 3;
static int nim_memfd_marime;
static int doar_demux;                          /* HDS_DEMUX: demux and dvr also without tuners */
static char av[MAX_FD];                         /* video0 (1) and audio0 (2) opened by the library after this one */
static char nim_text[8192];

/* fir pentru dvr scris (redare) */
static int dvr_trezire[2] = { -1, -1 };
static int dvr_fir_pornit;

/* decodorul din software (decodor.c) */
static void la_mesaj_decodor(const char *rand);
static void la_ceas_decodor(void);
static int video_latime, video_inaltime, video_aspect = -1, video_cadre, video_progresiv = -1;

static void pornire(void)
{
	real_init();
	proprietar = getpid();
	const char *d = getenv("HDS_DEMUX");
	doar_demux = d && *d == '1';
	d = getenv("HDS_TUNER_DEMUXURI");
	if (d && *d >= '1' && *d <= '8') ndemux = *d - '0';
	for (int i = 0; i < MAX_DEMUX; i++) demuxuri[i].sursa_tip = S_NESETAT;
	struct info_tuner lista[LEG_MAX_TUNERE];
	memset(lista, 0, sizeof(lista));
	int n = leg_pornire(lista, LEG_MAX_TUNERE);
	if (n < 0) n = 0;
	for (int k = 0; k < n; k++) {
		memset(&tunere[k], 0, sizeof(tunere[k]));
		tunere[k].i = lista[k];
		tunere[k].delsys_curent = lista[k].ndelsys ? lista[k].delsys[0] : SYS_UNDEFINED;
	}
	ntunere = n;
	if (ndemux < ntunere) ndemux = ntunere;
	if (ndemux > MAX_DEMUX) ndemux = MAX_DEMUX;
	/* /proc/bus/nim_sockets: blocurile receptorului, renumerotate dupa ordinea locala */
	int p = 0;
	for (int k = 0; k < ntunere && p < (int)sizeof(nim_text) - 64; k++) {
		p += snprintf(nim_text + p, sizeof(nim_text) - p, "NIM Socket %d:\n", k);
		const char *s = tunere[k].i.nim;
		while (*s && p < (int)sizeof(nim_text) - 64) {
			const char *e = strchr(s, '\n');
			int len = e ? (int)(e - s) : (int)strlen(s);
			const char *t = s;
			while (t < s + len && (*t == ' ' || *t == '\t')) t++;
			if (!strncmp(t, "NIM Socket", 10)) {
				/* antetul vine de la noi */
			} else if (!strncmp(t, "Frontend_Device:", 16)) {
				p += snprintf(nim_text + p, sizeof(nim_text) - p, "\tFrontend_Device: %d\n", k);
			} else if (len > 0) {
				if (t == s)
					p += snprintf(nim_text + p, sizeof(nim_text) - p, "\t%.*s\n", len, s);
				else
					p += snprintf(nim_text + p, sizeof(nim_text) - p, "%.*s\n", len, s);
			}
			s += len;
			if (*s == '\n') s++;
		}
	}
	nim_memfd_marime = p;
	jurnal("pornit in procesul %d: %d tunere, %d demuxuri", (int)proprietar, ntunere, ndemux);
	if (ntunere || doar_demux) dec_pornire(la_mesaj_decodor, la_ceas_decodor);
	for (int k = 0; k < ntunere; k++)
		jurnal("tuner %d = slot %d pe receptor: %s, tip %u, %d sisteme", k, tunere[k].i.slot, tunere[k].i.nume,
			tunere[k].i.tip, tunere[k].i.ndelsys);
}

static void asigura_pornire(void)
{
	pthread_once(&o_data, pornire);
}

/* ---------------------------------------------------------------- cai virtuale */

enum { C_NIMIC, C_DIR, C_FE, C_DMX, C_DVR, C_NIM, C_SYSFE, C_VIDEO, C_AUDIO };

static int numar_la_sfarsit(const char *s, int *n)
{
	if (*s < '0' || *s > '9') return 0;
	int v = 0;
	while (*s >= '0' && *s <= '9') v = v * 10 + (*s++ - '0');
	if (*s != 0) return 0;
	*n = v;
	return 1;
}

/* Cai recunoscute; pentru orice altceva C_NIMIC, fara nicio pornire. */
static int cale_virtuala(const char *p, int *idx)
{
	if (!p || p[0] != '/') return C_NIMIC;
	int n;
	if (!strncmp(p, "/dev/dvb", 8)) {
		asigura_pornire();
		if (!ntunere && !doar_demux) return C_NIMIC;
		const char *r = p + 8;
		if (!*r || !strcmp(r, "/")) return C_DIR;
		if (strncmp(r, "/adapter0", 9)) return C_NIMIC;
		r += 9;
		if (!*r || !strcmp(r, "/")) return C_DIR;
		if (!strncmp(r, "/frontend", 9) && numar_la_sfarsit(r + 9, &n) && n < ntunere) { *idx = n; return C_FE; }
		if (!strncmp(r, "/demux", 6) && numar_la_sfarsit(r + 6, &n) && n < ndemux) { *idx = n; return C_DMX; }
		if (!strncmp(r, "/dvr", 4) && numar_la_sfarsit(r + 4, &n) && n < ndemux) { *idx = n; return C_DVR; }
		if (dec_activ() && !strcmp(r, "/video0")) { *idx = 0; return C_VIDEO; }
		if (dec_activ() && !strcmp(r, "/audio0")) { *idx = 0; return C_AUDIO; }
		return C_NIMIC;
	}
	if (!strncmp(p, "/sys/class/dvb/dvb0.frontend", 28)) {
		asigura_pornire();
		if (numar_la_sfarsit(p + 28, &n) && n < ntunere) { *idx = n; return C_SYSFE; }
		return C_NIMIC;
	}
	if (!strcmp(p, "/proc/bus/nim_sockets")) {
		asigura_pornire();
		return ntunere ? C_NIM : C_NIMIC;
	}
	return C_NIMIC;
}

/* Pentru stat/access: o cale adevarata de acelasi fel (nu umblam in structuri, merge pe orice varianta). */
/* /proc/stb/vmpeg/... cand ruleaza decodorul din software: calea din /dev/shm (fisiere adevarate, citite si scrise) */
static const char *cale_stb(const char *p)
{
	static __thread char b[256];
	if (!p || strncmp(p, "/proc/stb/vmpeg", 15)) return NULL;
	asigura_pornire();
	return dec_cale_stb(p, b, sizeof(b));
}

const char *hds_cale_model(const char *p)
{
	int idx;
	const char *s = cale_stb(p);
	if (s) return s;
	switch (cale_virtuala(p, &idx)) {
	case C_DIR: case C_SYSFE: return "/";
	case C_FE: case C_DMX: case C_DVR: case C_VIDEO: case C_AUDIO: return "/dev/null";
	case C_NIM: return "/proc/version";
	default: return NULL;
	}
}

/* ---------------------------------------------------------------- tabelul de fd */

static int identitate(int fd, dev_t *dev, ino_t *ino)
{
	struct stat st;
	if (fstat(fd, &st) < 0) return -1;
	*dev = st.st_dev;
	*ino = st.st_ino;
	return 0;
}

/* intoarce intrarea doar daca fd-ul e inca al nostru (acelasi inode) si suntem in procesul proprietar */
static struct vfd *gaseste(int fd)
{
	if (fd < 0 || fd >= MAX_FD || !tabel[fd]) return NULL;
	if (getpid() != proprietar) return NULL;
	dev_t dev;
	ino_t ino;
	struct vfd *v = tabel[fd];
	if (identitate(fd, &dev, &ino) < 0 || dev != v->dev || ino != v->ino) return NULL;
	return v;
}

static int pereche(int tip, int nonblock, int cloexec, int *app, int *intern)
{
	int s[2];
	if (socketpair(AF_UNIX, tip | SOCK_CLOEXEC, 0, s) < 0) return -1;
	int fl = fcntl(s[1], F_GETFL);
	fcntl(s[1], F_SETFL, fl | O_NONBLOCK);
	if (nonblock) {
		fl = fcntl(s[0], F_GETFL);
		fcntl(s[0], F_SETFL, fl | O_NONBLOCK);
	}
	if (!cloexec) {
		fl = fcntl(s[0], F_GETFD);
		fcntl(s[0], F_SETFD, fl & ~FD_CLOEXEC);
	}
	*app = s[0];
	*intern = s[1];
	return 0;
}

static void marime_tampon(struct vfd *v, int octeti)
{
	if (octeti < 65536) octeti = 65536;
	if (octeti > 8 * 1024 * 1024) octeti = 8 * 1024 * 1024;
	/* SNDBUFFORCE merge ca root (container, chroot); altfel SNDBUF, limitat de wmem_max */
	if (setsockopt(v->intern, SOL_SOCKET, SO_SNDBUFFORCE, &octeti, sizeof(octeti)) < 0)
		setsockopt(v->intern, SOL_SOCKET, SO_SNDBUF, &octeti, sizeof(octeti));
	if (setsockopt(v->fd, SOL_SOCKET, SO_RCVBUFFORCE, &octeti, sizeof(octeti)) < 0)
		setsockopt(v->fd, SOL_SOCKET, SO_RCVBUF, &octeti, sizeof(octeti));
}

/* socket nou peste acelasi numar de fd: tip nou si tampon gol (ca nucleul la pornirea unui filtru) */
static int schimba_socket(struct vfd *v, int tip)
{
	int nb = (fcntl(v->fd, F_GETFL) & O_NONBLOCK) != 0;
	int ce = (fcntl(v->fd, F_GETFD) & FD_CLOEXEC) != 0;
	int app, intern;
	if (pereche(tip, nb, 1, &app, &intern) < 0) return -1;
	if (dup3(app, v->fd, ce ? O_CLOEXEC : 0) < 0) {
		r_close(app);
		r_close(intern);
		return -1;
	}
	r_close(app);
	r_close(v->intern);
	v->intern = intern;
	identitate(v->fd, &v->dev, &v->ino);
	marime_tampon(v, v->bufsize);
	return 0;
}

/* ---------------------------------------------------------------- PID-uri pe tuner */

/* tunerele al caror set de PID-uri s-a schimbat (bitii 0..LEG_MAX_TUNERE-1) */
struct lista_schimbari { unsigned n; };

static int tuner_sursa(int dmx)
{
	if (dmx < 0 || dmx >= ndemux) return -1;
	struct demux *d = &demuxuri[dmx];
	if (d->sursa_tip == S_FRONT) return d->sursa_nr < ntunere ? d->sursa_nr : -1;
	if (d->sursa_tip == S_NESETAT) return dmx < ntunere ? dmx : 0;
	return -1;
}

static void pid_ref(int k, uint16_t pid, int delta, struct lista_schimbari *ls, int sect)
{
	if (k < 0 || k >= ntunere || pid > 8191) return;
	struct tuner *t = &tunere[k];
	uint16_t *ref = sect ? t->pidref_sect : t->pidref_ts;
	if (delta > 0) {
		if (ref[pid]++ == 0) ls->n |= 1u << k;
	} else if (ref[pid] > 0) {
		if (--ref[pid] == 0) ls->n |= 1u << k;
	}
	t->inchide_la = 0;
}

/* dupa ce s-a eliberat lacatul */
static void aplica_schimbari(struct lista_schimbari *ls)
{
	for (int k = 0; k < ntunere; k++)
		if ((ls->n & (1u << k)) && leg_deschisa(k))
			leg_piduri_schimbate(k);
}

int dev_piduri(int k, uint16_t *ts, int *nts, int maxts, uint16_t *sect, int *nsect, int maxsect)
{
	*nts = *nsect = 0;
	if (k < 0 || k >= ntunere) return 0;
	pthread_mutex_lock(&lacat);
	for (int p = 0; p < 8192; p++) {
		if (tunere[k].pidref_ts[p] && *nts < maxts) ts[(*nts)++] = p;
		if (tunere[k].pidref_sect[p] && *nsect < maxsect) sect[(*nsect)++] = p;
	}
	pthread_mutex_unlock(&lacat);
	return 0;
}

static void filtru_opreste(struct vfd *v, struct lista_schimbari *ls)
{
	if (!v->activ) return;
	int k = tuner_sursa(v->idx);
	if (v->ftip == F_SECT) {
		pid_ref(k, v->pid, -1, ls, 1);
	} else if (v->ftip == F_PES) {
		for (int i = 0; i < v->npids; i++) pid_ref(k, v->pids[i], -1, ls, 0);
	}
	v->activ = 0;
	v->seclen = 0;
	v->tlen = 0;
}

static void filtru_porneste(struct vfd *v, struct lista_schimbari *ls)
{
	if (v->activ || v->ftip == F_NIMIC) return;
	int k = tuner_sursa(v->idx);
	v->cc = -1;
	v->cc_pes = -1;
	v->seclen = 0;
	v->tlen = 0;
	if (v->ftip == F_SECT)
		pid_ref(k, v->pid, 1, ls, 1);
	else
		for (int i = 0; i < v->npids; i++) pid_ref(k, v->pids[i], 1, ls, 0);
	v->activ = 1;
}

/* ---------------------------------------------------------------- demux in software */

static const uint32_t *crc_tabel(void)
{
	static uint32_t t[256];
	static int gata;
	if (!gata) {
		for (uint32_t i = 0; i < 256; i++) {
			uint32_t c = i << 24;
			for (int j = 0; j < 8; j++) c = (c & 0x80000000u) ? (c << 1) ^ 0x04C11DB7u : (c << 1);
			t[i] = c;
		}
		gata = 1;
	}
	return t;
}

static uint32_t crc32_mpeg(const uint8_t *d, int n)
{
	const uint32_t *t = crc_tabel();
	uint32_t c = 0xFFFFFFFFu;
	while (n--) c = (c << 8) ^ t[((c >> 24) ^ *d++) & 0xff];
	return c;
}

static void trimite_sectiune(struct vfd *v, const uint8_t *s, int n, struct lista_schimbari *ls)
{
	if (send(v->intern, s, n, MSG_DONTWAIT | MSG_NOSIGNAL) < 0) {
		if (v->pierdute++ % 100 == 0)
			jurnal("demux%d fd %d: sectiune pierduta (pid %d, %s)", v->idx, v->fd, v->pid, strerror(errno));
	}
	if (v->oneshot) filtru_opreste(v, ls);
}

/* o sectiune intreaga trece prin filtrul v (filter/mask/mode ca nucleul, CRC daca e cerut) */
static void sectiune_filtreaza(struct vfd *v, const uint8_t *s, int n, struct lista_schimbari *ls)
{
	if (n < 3 || !v->activ) return;
	if (v->crc && (s[1] & 0x80) && crc32_mpeg(s, n) != 0) return;
	uint8_t cmp[18];
	memset(cmp, 0, sizeof(cmp));
	memcpy(cmp, s, n < 18 ? n : 18);
	uint8_t neq = 0;
	for (int i = 0; i < 18; i++) {
		uint8_t x = v->fval[i] ^ cmp[i];
		if (v->mam[i] & x) return;
		neq |= v->manm[i] & x;
	}
	if (v->doneq && !neq) return;
	trimite_sectiune(v, s, n, ls);
}

static void sectiune_gata(struct vfd *v, struct lista_schimbari *ls)
{
	sectiune_filtreaza(v, v->sec, v->seclen, ls);
}

static void sectiune_octeti(struct vfd *v, const uint8_t *d, int n, struct lista_schimbari *ls)
{
	while (n > 0 && v->activ) {
		if (v->seclen == 0 && d[0] == 0xff) return; /* umplutura */
		if (v->seclen < 3) {
			int k = 3 - v->seclen;
			if (k > n) k = n;
			memcpy(v->sec + v->seclen, d, k);
			v->seclen += k; d += k; n -= k;
			if (v->seclen < 3) return;
			v->secneed = 3 + (((v->sec[1] & 0x0f) << 8) | v->sec[2]);
			if (v->secneed > 4096) { v->seclen = 0; return; }
		}
		int k = v->secneed - v->seclen;
		if (k > n) k = n;
		memcpy(v->sec + v->seclen, d, k);
		v->seclen += k; d += k; n -= k;
		if (v->seclen == v->secneed) {
			sectiune_gata(v, ls);
			v->seclen = 0;
		}
	}
}

static void pachet_sectiune(struct vfd *v, const uint8_t *p, struct lista_schimbari *ls)
{
	if (p[1] & 0x80) { v->seclen = 0; return; }         /* transport_error_indicator */
	int afc = (p[3] >> 4) & 3;
	if (!(afc & 1)) return;
	int cc = p[3] & 0x0f;
	if (v->cc >= 0) {
		if (cc == v->cc) return;                        /* pachet dublat */
		if (((v->cc + 1) & 0x0f) != cc) v->seclen = 0;  /* pachet lipsa: sectiunea incompleta se arunca */
	}
	v->cc = cc;
	int off = 4;
	if (afc & 2) off += 1 + p[4];
	if (off >= 188) return;
	const uint8_t *d = p + off;
	int n = 188 - off;
	if (p[1] & 0x40) {
		int ptr = d[0];
		d++; n--;
		if (ptr > n) { v->seclen = 0; return; }
		if (v->seclen > 0) sectiune_octeti(v, d, ptr, ls);
		v->seclen = 0;
		sectiune_octeti(v, d + ptr, n - ptr, ls);
	} else if (v->seclen > 0) {
		sectiune_octeti(v, d, n, ls);
	}
}

static void iesire_adauga(struct vfd *v, const uint8_t *d, int n)
{
	if (!v->tampon) {
		v->tampon = malloc(TAMPON_IESIRE);
		if (!v->tampon) return;
	}
	if (v->tlen + n > TAMPON_IESIRE) {
		/* nu ar trebui: se goleste dupa fiecare bucata */
		v->pierdute += n;
		return;
	}
	memcpy(v->tampon + v->tlen, d, n);
	v->tlen += n;
}

static void iesire_goleste(struct vfd *v)
{
	int p = 0;
	while (p < v->tlen) {
		ssize_t w = send(v->intern, v->tampon + p, v->tlen - p, MSG_DONTWAIT | MSG_NOSIGNAL);
		if (w <= 0) {
			if (v->pierdute == 0 || v->pierdute / 1000000 != (v->pierdute + v->tlen - p) / 1000000)
				jurnal("demux%d fd %d: aplicatia nu citeste destul de repede, %d octeti aruncati", v->idx, v->fd, v->tlen - p);
			v->pierdute += v->tlen - p;
			break;
		}
		p += w;
	}
	v->tlen = 0;
}

static int are_pid(struct vfd *v, uint16_t pid)
{
	for (int i = 0; i < v->npids; i++)
		if (v->pids[i] == pid) return 1;
	return 0;
}

/* un pachet TS intra in demuxul d: fiecare filtru activ al demuxului il vede */
/* din_dvr: pachetul vine din dvr scris (redare); de la tuner filtrele de sectiuni primesc cadre SECTIUNE, nu TS */
static void pachet_in_demux(int d, const uint8_t *p, struct lista_schimbari *ls, int din_dvr)
{
	uint16_t pid = ((p[1] & 0x1f) << 8) | p[2];
	PENTRU_FIECARE(v) {
		if (v->fel != K_DMX || v->idx != d || !v->activ) continue;
		if (v->ftip == F_SECT) {
			if (din_dvr && v->pid == pid) pachet_sectiune(v, p, ls);
		} else if (v->ftip == F_PES && are_pid(v, pid)) {
			if (v->iesire == DMX_OUT_TSDEMUX_TAP) {
				iesire_adauga(v, p, 188);
			} else if (v->iesire == DMX_OUT_TS_TAP) {
				PENTRU_FIECARE(r) {
					if (r->fel == K_DVR && r->idx == d && (r->flags & O_ACCMODE) != O_WRONLY)
						iesire_adauga(r, p, 188);
				}
			} else if (v->iesire == DMX_OUT_TAP) {
				int afc = (p[3] >> 4) & 3;
				if (!(afc & 1)) continue;
				int off = 4;
				if (afc & 2) off += 1 + p[4];
				if (off >= 188) continue;
				v->cc_pes = p[3] & 0x0f;
				iesire_adauga(v, p + off, 188 - off);
			}
			/* DMX_OUT_DECODER: PID-ul e cerut de la tuner, nu se scrie nimic in fd */
		}
	}
}

static void goleste_toate(void)
{
	PENTRU_FIECARE(v) {
		if (v->tlen) iesire_goleste(v);
	}
	dec_goleste();
}

/* PID-urile cerute cu DMX_OUT_DECODER (filtre active) merg la robinetul decodorului. Cu lacatul luat. */
static void robinet_recalculeaza(void)
{
	if (!dec_robinet()) return;
	int d = -1, vp = -1, ap = -1, pp = -1;
	PENTRU_FIECARE(v) {
		if (v->fel != K_DMX || !v->activ || v->ftip != F_PES || v->iesire != DMX_OUT_DECODER || v->npids < 1) continue;
		if (v->pes_tip == DMX_PES_VIDEO0) { vp = v->pids[0]; d = v->idx; }
		else if (v->pes_tip == DMX_PES_AUDIO0) { ap = v->pids[0]; if (d < 0) d = v->idx; }
		else if (v->pes_tip == DMX_PES_PCR0) { pp = v->pids[0]; if (d < 0) d = v->idx; }
	}
	dec_piduri(d, vp, ap, pp);
}

/* TS de la tuner k: in toate demuxurile legate de el */
void dev_ts(int k, const uint8_t *pachete, int octeti)
{
	struct lista_schimbari ls;
	ls.n = 0;
	pthread_mutex_lock(&lacat);
	int ds[MAX_DEMUX], nd = 0;
	for (int d = 0; d < ndemux; d++)
		if (tuner_sursa(d) == k) ds[nd++] = d;
	for (int o = 0; o + 188 <= octeti; o += 188) {
		const uint8_t *p = pachete + o;
		if (p[0] != 0x47) continue;
		for (int i = 0; i < nd; i++) {
			pachet_in_demux(ds[i], p, &ls, 0);
			dec_pachet(ds[i], p);
		}
	}
	goleste_toate();
	pthread_mutex_unlock(&lacat);
	aplica_schimbari(&ls);
}

/* sectiune intreaga, nefiltrata, a PID-ului pid, de la tunerul k */
void dev_sectiune(int k, uint16_t pid, const uint8_t *s, int n)
{
	struct lista_schimbari ls;
	ls.n = 0;
	pthread_mutex_lock(&lacat);
	PENTRU_FIECARE(v) {
		if (v->fel == K_DMX && v->activ && v->ftip == F_SECT && v->pid == pid && tuner_sursa(v->idx) == k)
			sectiune_filtreaza(v, s, n, &ls);
	}
	pthread_mutex_unlock(&lacat);
	aplica_schimbari(&ls);
}

/* ---------------------------------------------------------------- frontend */

static void semnaleaza_fe(int k)
{
	PENTRU_FIECARE(v) {
		if (v->fel == K_FE && v->idx == k) {
			char b = 1;
			send(v->intern, &b, 1, MSG_DONTWAIT | MSG_NOSIGNAL);
		}
	}
}

static void pune_eveniment(int k, uint32_t status)
{
	struct tuner *t = &tunere[k];
	if (t->ev_n == EV_MAX) {
		t->ev_prim = (t->ev_prim + 1) % EV_MAX;
		t->ev_n--;
		t->ev_depasit = 1;
	}
	t->ev[(t->ev_prim + t->ev_n) % EV_MAX] = status;
	t->ev_n++;
	semnaleaza_fe(k);
}

void dev_eveniment(int k, uint32_t status)
{
	if (k < 0 || k >= ntunere) return;
	pthread_mutex_lock(&lacat);
	tunere[k].st.status = status;
	tunere[k].ultim_ev = acum_ms();
	pune_eveniment(k, status);
	pthread_mutex_unlock(&lacat);
	jurnal("tuner %d: eveniment status 0x%02x", k, status);
}

void dev_statistici(int k, const struct statistici *s)
{
	if (k < 0 || k >= ntunere) return;
	pthread_mutex_lock(&lacat);
	uint32_t vechi = tunere[k].st.status;
	tunere[k].st = *s;
	/* o schimbare de stare venita doar prin statistici devine si eveniment (ca firul frontend-ului din nucleu),
	   dar numai daca serverul nu a trimis el evenimente de curand (altfel ar veni dublate) */
	if ((vechi & 0x1f) != (s->status & 0x1f) && acum_ms() - tunere[k].ultim_ev > 2000)
		pune_eveniment(k, s->status);
	pthread_mutex_unlock(&lacat);
}

void dev_pierdut(int k, int motiv)
{
	if (k < 0 || k >= ntunere) return;
	pthread_mutex_lock(&lacat);
	tunere[k].st.status = 0;
	tunere[k].sesiune_ceruta = 0;
	pune_eveniment(k, 0);
	pthread_mutex_unlock(&lacat);
	jurnal("tuner %d: sesiunea s-a pierdut (motiv %d)", k, motiv);
}

/* inchiderea amanata a sesiunilor nefolosite */
void dev_ceas(void)
{
	int de_inchis[LEG_MAX_TUNERE], n = 0;
	long long t = acum_ms();
	pthread_mutex_lock(&lacat);
	for (int k = 0; k < ntunere; k++) {
		struct tuner *tu = &tunere[k];
		if (!tu->inchide_la || t < tu->inchide_la) continue;
		tu->inchide_la = 0;
		int folosit = tu->deschise > 0;
		for (int p = 0; p < 8192 && !folosit; p++)
			if (tu->pidref_ts[p] || tu->pidref_sect[p]) folosit = 1;
		PENTRU_FIECARE(v) {
			if (v->fel == K_DMX && v->activ && tuner_sursa(v->idx) == k) folosit = 1;
		}
		if (!folosit) {
			de_inchis[n++] = k;
			tu->sesiune_ceruta = 0;
			tu->st.status = 0;
		}
	}
	pthread_mutex_unlock(&lacat);
	for (int i = 0; i < n; i++) {
		if (leg_deschisa(de_inchis[i])) {
			jurnal("tuner %d: nefolosit, inchid sesiunea (tunerul se elibereaza pe receptor)", de_inchis[i]);
			leg_inchide(de_inchis[i]);
		}
	}
}

static void programeaza_inchidere(int k)
{
	if (k >= 0 && k < ntunere) tunere[k].inchide_la = acum_ms() + 5000;
}

/* deschide sesiunea daca trebuie; apoi retrimite PID-urile cerute deja. Fara lacat. */
static int asigura_sesiune(int k)
{
	if (leg_deschisa(k)) return 0;
	int r = leg_deschide(k);
	if (r < 0) {
		jurnal("tuner %d: nu pot deschide sesiunea: %s", k, strerror(-r));
		return r;
	}
	leg_piduri_schimbate(k);
	return 0;
}

static uint32_t tip_dupa_delsys(uint32_t ds, uint32_t implicit)
{
	switch (ds) {
	case SYS_DVBS: case SYS_DVBS2: case SYS_TURBO: case SYS_DSS: return FE_QPSK;
	case SYS_DVBC_ANNEX_A: case SYS_DVBC_ANNEX_B: case SYS_DVBC_ANNEX_C: case SYS_ISDBC: return FE_QAM;
	case SYS_DVBT: case SYS_DVBT2: case SYS_ISDBT: case SYS_DTMB: return FE_OFDM;
	case SYS_ATSC: case SYS_ATSCMH: return FE_ATSC;
	default: return implicit;
	}
}

static int valoare_acord(struct tuner *t, uint32_t cmd, uint32_t *data)
{
	for (int i = 0; i < t->na; i++)
		if (t->acmd[i] == cmd) { *data = t->adata[i]; return 1; }
	return 0;
}

static void stat_in_prop(struct dtv_property *p, uint8_t n, const uint8_t *scala, const int64_t *val)
{
	memset(&p->u.st, 0, sizeof(p->u.st));
	if (n > 4) n = 4;
	p->u.st.len = n;
	for (int i = 0; i < n; i++) {
		p->u.st.stat[i].scale = scala[i];
		p->u.st.stat[i].svalue = val[i];
	}
}

static int fe_get_property(int k, struct dtv_properties *ps)
{
	if (!ps || !ps->props || ps->num > 64) { errno = EINVAL; return -1; }
	struct tuner *t = &tunere[k];
	uint32_t cer[64];
	int ncer = 0;
	int idx_cer[64];
	pthread_mutex_lock(&lacat);
	for (unsigned i = 0; i < ps->num; i++) {
		struct dtv_property *p = &ps->props[i];
		p->result = 0;
		switch (p->cmd) {
		case DTV_API_VERSION:
			p->u.data = t->i.api ? t->i.api : ((DVB_API_VERSION << 8) | DVB_API_VERSION_MINOR);
			break;
		case DTV_ENUM_DELSYS:
			memset(p->u.buffer.data, 0, sizeof(p->u.buffer.data));
			for (int j = 0; j < t->i.ndelsys && j < 32; j++) p->u.buffer.data[j] = t->i.delsys[j];
			p->u.buffer.len = t->i.ndelsys;
			break;
		case DTV_STAT_CNR:
			stat_in_prop(p, t->st.cnr_n, t->st.cnr_scala, t->st.cnr);
			break;
		case DTV_STAT_SIGNAL_STRENGTH:
			stat_in_prop(p, t->st.put_n, t->st.put_scala, t->st.put);
			break;
		case DTV_STAT_PRE_ERROR_BIT_COUNT: case DTV_STAT_PRE_TOTAL_BIT_COUNT:
		case DTV_STAT_POST_ERROR_BIT_COUNT: case DTV_STAT_POST_TOTAL_BIT_COUNT:
		case DTV_STAT_ERROR_BLOCK_COUNT: case DTV_STAT_TOTAL_BLOCK_COUNT:
			memset(&p->u.st, 0, sizeof(p->u.st));
			break;
		case DTV_FREQUENCY:
			if (t->st.frecventa) { p->u.data = t->st.frecventa; break; }
			/* fallthrough */
		default: {
			uint32_t dval;
			if (p->cmd == DTV_DELIVERY_SYSTEM && !leg_deschisa(k)) { p->u.data = t->delsys_curent; break; }
			/* parametrii reali ai acordului: de la receptor (cache 1 s), altfel ce am trimis */
			int gasit = 0;
			if (acum_ms() - t->prop_cache_la < 1000) {
				for (int j = 0; j < t->prop_cache_n; j++)
					if (t->prop_cache_cmd[j] == p->cmd) { p->u.data = t->prop_cache_data[j]; gasit = 1; break; }
			}
			if (gasit) break;
			if (leg_deschisa(k) && ncer < 64) {
				idx_cer[ncer] = i;
				cer[ncer++] = p->cmd;
			} else if (valoare_acord(t, p->cmd, &dval)) {
				p->u.data = dval;
			} else if (p->cmd == DTV_DELIVERY_SYSTEM) {
				p->u.data = t->delsys_curent;
			} else {
				p->u.data = 0;
			}
		}
		}
	}
	pthread_mutex_unlock(&lacat);
	if (ncer) {
		uint32_t data[64];
		int32_t rez[64];
		int r = leg_citeste_prop(k, cer, data, rez, ncer);
		pthread_mutex_lock(&lacat);
		t->prop_cache_n = 0;
		for (int j = 0; j < ncer; j++) {
			struct dtv_property *p = &ps->props[idx_cer[j]];
			uint32_t dval;
			if (r == 0 && rez[j] == 0) {
				p->u.data = data[j];
				if (t->prop_cache_n < 32) {
					t->prop_cache_cmd[t->prop_cache_n] = cer[j];
					t->prop_cache_data[t->prop_cache_n++] = data[j];
				}
			} else if (valoare_acord(t, p->cmd, &dval)) {
				p->u.data = dval;
			} else if (p->cmd == DTV_DELIVERY_SYSTEM) {
				p->u.data = t->delsys_curent;
			} else {
				p->u.data = 0;
			}
		}
		t->prop_cache_la = acum_ms();
		pthread_mutex_unlock(&lacat);
	}
	return 0;
}

static int fe_set_property(int k, struct dtv_properties *ps)
{
	if (!ps || !ps->props || ps->num > 64) { errno = EINVAL; return -1; }
	struct tuner *t = &tunere[k];
	for (unsigned i = 0; i < ps->num; i++) {
		struct dtv_property *p = &ps->props[i];
		p->result = 0;
		if (p->cmd == DTV_CLEAR) {
			pthread_mutex_lock(&lacat);
			t->np = 0;
			pthread_mutex_unlock(&lacat);
			continue;
		}
		if (p->cmd == DTV_TUNE) {
			uint32_t cmd[64], data[64];
			int n;
			pthread_mutex_lock(&lacat);
			n = t->np;
			memcpy(cmd, t->pcmd, n * sizeof(uint32_t));
			memcpy(data, t->pdata, n * sizeof(uint32_t));
			memcpy(t->acmd, cmd, n * sizeof(uint32_t));
			memcpy(t->adata, data, n * sizeof(uint32_t));
			t->na = n;
			t->ev_n = 0;           /* ca dvb_frontend_clear_events */
			t->st.status = 0;
			t->st.frecventa = 0;
			t->prop_cache_n = 0;
			t->inchide_la = 0;
			pthread_mutex_unlock(&lacat);
			int r = asigura_sesiune(k);
			if (r == 0) r = leg_acord(k, cmd, data, n);
			if (r < 0) {
				jurnal("tuner %d: acord esuat (%s), dau FE_TIMEDOUT", k, strerror(-r));
				pthread_mutex_lock(&lacat);
				pune_eveniment(k, FE_TIMEDOUT);
				pthread_mutex_unlock(&lacat);
			} else {
				uint32_t f = 0;
				for (int j = 0; j < n; j++) if (cmd[j] == DTV_FREQUENCY) f = data[j];
				jurnal("tuner %d: acord trimis, %d proprietati, frecventa %u", k, n, f);
			}
			continue;
		}
		if (p->cmd == DTV_VOLTAGE || p->cmd == DTV_TONE) {
			int motiv = 0;
			if (asigura_sesiune(k) == 0)
				leg_sec(k, p->cmd == DTV_VOLTAGE ? SEC_TENSIUNE : SEC_TON, p->u.data, NULL, 0, &motiv);
			continue;
		}
		pthread_mutex_lock(&lacat);
		if (p->cmd == DTV_DELIVERY_SYSTEM) t->delsys_curent = p->u.data;
		int j;
		for (j = 0; j < t->np; j++)
			if (t->pcmd[j] == p->cmd) break;
		if (j == t->np && t->np < 64) t->np++;
		if (j < 64) {
			t->pcmd[j] = p->cmd;
			t->pdata[j] = p->u.data;
		}
		pthread_mutex_unlock(&lacat);
	}
	return 0;
}

static int fe_set_frontend(int k, const struct dvb_frontend_parameters *p)
{
	if (!p) { errno = EINVAL; return -1; }
	struct tuner *t = &tunere[k];
	uint32_t cmd[64], data[64];
	int n = 0;

	uint32_t ds = t->delsys_curent;
	if (ds == 0) {
		if (t->i.tip == FE_QAM) ds = SYS_DVBC_ANNEX_A;
		else if (t->i.tip == FE_OFDM) ds = SYS_DVBT;
		else if (t->i.tip == FE_QPSK) ds = SYS_DVBS;
		else ds = SYS_DVBC_ANNEX_A;
	}

	cmd[n] = DTV_DELIVERY_SYSTEM; data[n++] = ds;
	cmd[n] = DTV_FREQUENCY; data[n++] = p->frequency;
	cmd[n] = DTV_INVERSION; data[n++] = p->inversion;

	uint32_t tip = tip_dupa_delsys(ds, t->i.tip);
	if (tip == FE_QAM) {
		cmd[n] = DTV_SYMBOL_RATE; data[n++] = p->u.qam.symbol_rate;
		cmd[n] = DTV_INNER_FEC; data[n++] = p->u.qam.fec_inner;
		cmd[n] = DTV_MODULATION; data[n++] = p->u.qam.modulation;
	} else if (tip == FE_OFDM) {
		uint32_t bw = 8000000;
		switch (p->u.ofdm.bandwidth) {
		case BANDWIDTH_8_MHZ: bw = 8000000; break;
		case BANDWIDTH_7_MHZ: bw = 7000000; break;
		case BANDWIDTH_6_MHZ: bw = 6000000; break;
		case BANDWIDTH_5_MHZ: bw = 5000000; break;
		case BANDWIDTH_10_MHZ: bw = 10000000; break;
		case BANDWIDTH_1_712_MHZ: bw = 1712000; break;
		default: bw = 8000000; break;
		}
		cmd[n] = DTV_BANDWIDTH_HZ; data[n++] = bw;
		cmd[n] = DTV_CODE_RATE_HP; data[n++] = p->u.ofdm.code_rate_HP;
		cmd[n] = DTV_CODE_RATE_LP; data[n++] = p->u.ofdm.code_rate_LP;
		cmd[n] = DTV_MODULATION; data[n++] = p->u.ofdm.constellation;
		cmd[n] = DTV_TRANSMISSION_MODE; data[n++] = p->u.ofdm.transmission_mode;
		cmd[n] = DTV_GUARD_INTERVAL; data[n++] = p->u.ofdm.guard_interval;
		cmd[n] = DTV_HIERARCHY; data[n++] = p->u.ofdm.hierarchy_information;
	} else if (tip == FE_QPSK) {
		cmd[n] = DTV_SYMBOL_RATE; data[n++] = p->u.qpsk.symbol_rate;
		cmd[n] = DTV_INNER_FEC; data[n++] = p->u.qpsk.fec_inner;
	}

	pthread_mutex_lock(&lacat);
	t->delsys_curent = ds;
	memcpy(t->pcmd, cmd, n * sizeof(uint32_t));
	memcpy(t->pdata, data, n * sizeof(uint32_t));
	t->np = n;
	memcpy(t->acmd, cmd, n * sizeof(uint32_t));
	memcpy(t->adata, data, n * sizeof(uint32_t));
	t->na = n;
	t->ev_n = 0;           /* ca dvb_frontend_clear_events */
	t->st.status = 0;
	t->st.frecventa = 0;
	t->prop_cache_n = 0;
	t->inchide_la = 0;
	pthread_mutex_unlock(&lacat);

	int r = asigura_sesiune(k);
	if (r == 0) r = leg_acord(k, cmd, data, n);
	if (r < 0) {
		jurnal("tuner %d: FE_SET_FRONTEND esuat (%s), dau FE_TIMEDOUT", k, strerror(-r));
		pthread_mutex_lock(&lacat);
		pune_eveniment(k, FE_TIMEDOUT);
		pthread_mutex_unlock(&lacat);
		errno = -r;
		return -1;
	}
	uint32_t f = 0;
	for (int j = 0; j < n; j++) if (cmd[j] == DTV_FREQUENCY) f = data[j];
	jurnal("tuner %d: FE_SET_FRONTEND trimis, %d proprietati, frecventa %u", k, n, f);
	return 0;
}

static int fe_get_frontend(int k, struct dvb_frontend_parameters *p)
{
	if (!p) { errno = EINVAL; return -1; }
	struct tuner *t = &tunere[k];
	pthread_mutex_lock(&lacat);
	memset(p, 0, sizeof(*p));
	uint32_t d;
	if (t->st.frecventa) p->frequency = t->st.frecventa;
	else if (valoare_acord(t, DTV_FREQUENCY, &d)) p->frequency = d;
	p->inversion = valoare_acord(t, DTV_INVERSION, &d) ? (fe_spectral_inversion_t)d : INVERSION_AUTO;
	uint32_t tip = tip_dupa_delsys(t->delsys_curent, t->i.tip);
	if (tip == FE_QAM) {
		p->u.qam.symbol_rate = valoare_acord(t, DTV_SYMBOL_RATE, &d) ? d : 0;
		p->u.qam.fec_inner = valoare_acord(t, DTV_INNER_FEC, &d) ? (fe_code_rate_t)d : FEC_AUTO;
		p->u.qam.modulation = valoare_acord(t, DTV_MODULATION, &d) ? (fe_modulation_t)d : QAM_AUTO;
	} else if (tip == FE_OFDM) {
		uint32_t bw = valoare_acord(t, DTV_BANDWIDTH_HZ, &d) ? d : 8000000;
		if (bw <= 6000000) p->u.ofdm.bandwidth = BANDWIDTH_6_MHZ;
		else if (bw <= 7000000) p->u.ofdm.bandwidth = BANDWIDTH_7_MHZ;
		else p->u.ofdm.bandwidth = BANDWIDTH_8_MHZ;
		p->u.ofdm.code_rate_HP = valoare_acord(t, DTV_CODE_RATE_HP, &d) ? (fe_code_rate_t)d : FEC_AUTO;
		p->u.ofdm.code_rate_LP = valoare_acord(t, DTV_CODE_RATE_LP, &d) ? (fe_code_rate_t)d : FEC_AUTO;
		p->u.ofdm.constellation = valoare_acord(t, DTV_MODULATION, &d) ? (fe_modulation_t)d : QAM_AUTO;
		p->u.ofdm.transmission_mode = valoare_acord(t, DTV_TRANSMISSION_MODE, &d) ? (fe_transmit_mode_t)d : TRANSMISSION_MODE_AUTO;
		p->u.ofdm.guard_interval = valoare_acord(t, DTV_GUARD_INTERVAL, &d) ? (fe_guard_interval_t)d : GUARD_INTERVAL_AUTO;
		p->u.ofdm.hierarchy_information = valoare_acord(t, DTV_HIERARCHY, &d) ? (fe_hierarchy_t)d : HIERARCHY_AUTO;
	} else if (tip == FE_QPSK) {
		p->u.qpsk.symbol_rate = valoare_acord(t, DTV_SYMBOL_RATE, &d) ? d : 0;
		p->u.qpsk.fec_inner = valoare_acord(t, DTV_INNER_FEC, &d) ? (fe_code_rate_t)d : FEC_AUTO;
	}
	pthread_mutex_unlock(&lacat);
	return 0;
}

static int fe_sec(int k, int op, uint32_t val, const uint8_t *date, int len)
{
	/* "oprit" fara sesiune: nu luam tunerul de la receptor doar ca sa-l oprim (enigma2 face asta la inchidere) */
	int oprire = (op == SEC_TENSIUNE && val == SEC_VOLTAGE_OFF) || (op == SEC_TON && val == SEC_TONE_OFF) ||
		(op == SEC_TENSIUNE_MARITA && val == 0);
	if (!leg_deschisa(k)) {
		if (oprire) return 0;
		int r = asigura_sesiune(k);
		if (r < 0) { errno = -r; return -1; }
	}
	int motiv = 0;
	int r = leg_sec(k, op, val, date, len, &motiv);
	if (r < 0) {
		if (op == SEC_DISEQC)
			jurnal("tuner %d: DiSEqC %02x %02x %02x refuzat (%s, motiv %d)", k, len > 0 ? date[0] : 0,
				len > 1 ? date[1] : 0, len > 2 ? date[2] : 0, strerror(-r), motiv);
		errno = -r;
		return -1;
	}
	return 0;
}

static int ioctl_fe(struct vfd *v, unsigned long req, void *arg)
{
	int k = v->idx;
	struct tuner *t = &tunere[k];
	int nr = _IOC_NR(req);
	switch (nr) {
	case 61: { /* FE_GET_INFO */
		struct dvb_frontend_info *fi = arg;
		memset(fi, 0, sizeof(*fi));
		pthread_mutex_lock(&lacat);
		snprintf(fi->name, sizeof(fi->name), "%s", t->i.nume);
		fi->type = tip_dupa_delsys(t->delsys_curent, t->i.tip);
		fi->frequency_min = t->i.fmin;
		fi->frequency_max = t->i.fmax;
		fi->frequency_stepsize = t->i.fpas;
		fi->frequency_tolerance = t->i.ftol;
		fi->symbol_rate_min = t->i.srmin;
		fi->symbol_rate_max = t->i.srmax;
		fi->symbol_rate_tolerance = t->i.srtol;
		fi->notifier_delay = t->i.notif;
		fi->caps = t->i.caps;
		/* tuner cu mai multe feluri (C si T): intervalele de satelit sunt in kHz, restul in Hz */
		if (fi->type == FE_QPSK && t->i.tip != FE_QPSK) {
			fi->frequency_min = 950000;
			fi->frequency_max = 2150000;
		} else if (fi->type != FE_QPSK && t->i.tip == FE_QPSK) {
			fi->frequency_min = 42000000;
			fi->frequency_max = 870000000;
		}
		pthread_mutex_unlock(&lacat);
		return 0;
	}
	case 82: return fe_set_property(k, arg);
	case 83: return fe_get_property(k, arg);
	case 69: { /* FE_READ_STATUS */
		pthread_mutex_lock(&lacat);
		*(fe_status_t *)arg = leg_deschisa(k) ? (fe_status_t)t->st.status : 0;
		pthread_mutex_unlock(&lacat);
		return 0;
	}
	case 70: pthread_mutex_lock(&lacat); *(uint32_t *)arg = t->st.ber; pthread_mutex_unlock(&lacat); return 0;
	case 71: pthread_mutex_lock(&lacat); *(uint16_t *)arg = t->st.putere; pthread_mutex_unlock(&lacat); return 0;
	case 72: pthread_mutex_lock(&lacat); *(uint16_t *)arg = t->st.snr; pthread_mutex_unlock(&lacat); return 0;
	case 73: pthread_mutex_lock(&lacat); *(uint32_t *)arg = t->st.ucb; pthread_mutex_unlock(&lacat); return 0;
	case 78: { /* FE_GET_EVENT */
		struct dvb_frontend_event *ev = arg;
		char b;
		pthread_mutex_lock(&lacat);
		if (t->ev_depasit) {
			t->ev_depasit = 0;
			pthread_mutex_unlock(&lacat);
			errno = EOVERFLOW;
			return -1;
		}
		if (t->ev_n == 0) {
			while (recv(v->fd, &b, 1, MSG_DONTWAIT) == 1) {}
			pthread_mutex_unlock(&lacat);
			if (!(fcntl(v->fd, F_GETFL) & O_NONBLOCK)) {
				/* deschis blocant: asteapta un eveniment (rar in enigma2) */
				struct pollfd pf = { v->fd, POLLIN, 0 };
				poll(&pf, 1, 5000);
				pthread_mutex_lock(&lacat);
				if (t->ev_n == 0) { pthread_mutex_unlock(&lacat); errno = EAGAIN; return -1; }
			} else {
				errno = EWOULDBLOCK;
				return -1;
			}
		}
		recv(v->fd, &b, 1, MSG_DONTWAIT);
		memset(ev, 0, sizeof(*ev));
		ev->status = t->ev[t->ev_prim];
		t->ev_prim = (t->ev_prim + 1) % EV_MAX;
		t->ev_n--;
		uint32_t d;
		if (valoare_acord(t, DTV_FREQUENCY, &d)) ev->parameters.frequency = d;
		ev->parameters.inversion = valoare_acord(t, DTV_INVERSION, &d) ? d : INVERSION_AUTO;
		if (valoare_acord(t, DTV_SYMBOL_RATE, &d)) ev->parameters.u.qpsk.symbol_rate = d;
		if (valoare_acord(t, DTV_INNER_FEC, &d)) ev->parameters.u.qpsk.fec_inner = d;
		pthread_mutex_unlock(&lacat);
		return 0;
	}
	case 66: return fe_sec(k, SEC_TON, (unsigned long)arg, NULL, 0);            /* FE_SET_TONE */
	case 67: return fe_sec(k, SEC_TENSIUNE, (unsigned long)arg, NULL, 0);       /* FE_SET_VOLTAGE */
	case 68: return fe_sec(k, SEC_TENSIUNE_MARITA, (unsigned long)arg, NULL, 0); /* FE_ENABLE_HIGH_LNB_VOLTAGE */
	case 63: { /* FE_DISEQC_SEND_MASTER_CMD */
		struct dvb_diseqc_master_cmd *c = arg;
		int len = c->msg_len > 6 ? 6 : c->msg_len;
		return fe_sec(k, SEC_DISEQC, 0, c->msg, len);
	}
	case 65: return fe_sec(k, SEC_BURST, (unsigned long)arg, NULL, 0);          /* FE_DISEQC_SEND_BURST */
	case 62: return 0;                                                          /* FE_DISEQC_RESET_OVERLOAD */
	case 81: return 0;                                                          /* FE_SET_FRONTEND_TUNE_MODE */
	case 76: return fe_set_frontend(k, arg);                                    /* FE_SET_FRONTEND */
	case 77: return fe_get_frontend(k, arg);                                    /* FE_GET_FRONTEND */
	default:
		jurnal("frontend%d: ioctl necunoscut 0x%lx (nr %d) -> ENOTTY", k, req, nr);
		errno = ENOTTY;
		return -1;
	}
}

/* ---------------------------------------------------------------- ioctl demux */

static int ioctl_dmx(struct vfd *v, unsigned long req, void *arg)
{
	int nr = _IOC_NR(req);
	struct lista_schimbari ls;
	ls.n = 0;
	int rez = 0;

	switch (nr) {
	case 49: { /* DMX_SET_SOURCE */
		int s = *(int *)arg;
		pthread_mutex_lock(&lacat);
		struct demux *d = &demuxuri[v->idx];
		if (s >= DMX_SOURCE_DVR0_V) { d->sursa_tip = S_DVR; d->sursa_nr = s - DMX_SOURCE_DVR0_V; }
		else { d->sursa_tip = S_FRONT; d->sursa_nr = s; }
		pthread_mutex_unlock(&lacat);
		jurnal("demux%d: sursa %s%d", v->idx, s >= DMX_SOURCE_DVR0_V ? "dvr" : "frontend",
			s >= DMX_SOURCE_DVR0_V ? s - DMX_SOURCE_DVR0_V : s);
		return 0;
	}
	case 45: /* DMX_SET_BUFFER_SIZE */
		pthread_mutex_lock(&lacat);
		v->bufsize = (int)(unsigned long)arg;
		marime_tampon(v, v->bufsize);
		pthread_mutex_unlock(&lacat);
		return 0;
	case 43: { /* DMX_SET_FILTER */
		struct dmx_sct_filter_params *p = arg;
		pthread_mutex_lock(&lacat);
		filtru_opreste(v, &ls);
		if (schimba_socket(v, SOCK_SEQPACKET) < 0) {
			pthread_mutex_unlock(&lacat);
			rez = -1;
			break;
		}
		v->ftip = F_SECT;
		v->pid = p->pid & 0x1fff;
		memset(v->fval, 0, 18);
		memset(v->mam, 0, 18);
		memset(v->manm, 0, 18);
		v->doneq = 0;
		for (int i = 0; i < DMX_FILTER_SIZE; i++) {
			int j = i ? i + 2 : 0;
			uint8_t mod = p->filter.mode[i] ^ 0xff;   /* ca dmxdev.c */
			v->fval[j] = p->filter.filter[i];
			v->mam[j] = p->filter.mask[i] & mod;
			v->manm[j] = p->filter.mask[i] & ~mod;
			if (v->manm[j]) v->doneq = 1;
		}
		v->crc = (p->flags & DMX_CHECK_CRC) != 0;
		v->oneshot = (p->flags & DMX_ONESHOT) != 0;
		if (p->timeout) jurnal("demux%d: timeout %u ms la filtru ignorat", v->idx, p->timeout);
		if (p->flags & DMX_IMMEDIATE_START) filtru_porneste(v, &ls);
		pthread_mutex_unlock(&lacat);
		break;
	}
	case 44: { /* DMX_SET_PES_FILTER */
		struct dmx_pes_filter_params *p = arg;
		pthread_mutex_lock(&lacat);
		filtru_opreste(v, &ls);
		if (schimba_socket(v, SOCK_STREAM) < 0) {
			pthread_mutex_unlock(&lacat);
			rez = -1;
			break;
		}
		v->ftip = F_PES;
		v->npids = 1;
		v->pids[0] = p->pid & 0x1fff;
		v->iesire = p->output;
		v->pes_tip = p->pes_type;
		if (p->input == DMX_IN_DVR) {
			demuxuri[v->idx].sursa_tip = S_DVR;
		}
		if (p->flags & DMX_IMMEDIATE_START) filtru_porneste(v, &ls);
		pthread_mutex_unlock(&lacat);
		break;
	}
	case 41: /* DMX_START */
		pthread_mutex_lock(&lacat);
		if (v->ftip == F_NIMIC) { pthread_mutex_unlock(&lacat); errno = EINVAL; return -1; }
		filtru_porneste(v, &ls);
		pthread_mutex_unlock(&lacat);
		break;
	case 42: /* DMX_STOP */
		pthread_mutex_lock(&lacat);
		filtru_opreste(v, &ls);
		pthread_mutex_unlock(&lacat);
		break;
	case 51: case 52: { /* DMX_ADD_PID, DMX_REMOVE_PID */
		uint16_t pid = *(uint16_t *)arg & 0x1fff;
		pthread_mutex_lock(&lacat);
		if (v->ftip != F_PES) { pthread_mutex_unlock(&lacat); errno = EINVAL; return -1; }
		int k = tuner_sursa(v->idx);
		if (nr == 51) {
			if (!are_pid(v, pid)) {
				if (v->npids >= MAX_PIDURI_FILTRU) { pthread_mutex_unlock(&lacat); errno = ENOSPC; return -1; }
				v->pids[v->npids++] = pid;
				if (v->activ) pid_ref(k, pid, 1, &ls, 0);
			}
		} else {
			for (int i = 0; i < v->npids; i++)
				if (v->pids[i] == pid) {
					v->pids[i] = v->pids[--v->npids];
					if (v->activ) pid_ref(k, pid, -1, &ls, 0);
					break;
				}
		}
		pthread_mutex_unlock(&lacat);
		break;
	}
	case 47: { /* DMX_GET_PES_PIDS */
		uint16_t *pp = arg;
		for (int i = 0; i < 5; i++) pp[i] = 0xffff;
		return 0;
	}
	case 50: { /* DMX_GET_STC: din PCR-ul vazut de robinetul decodorului; fara decodor nu avem ceas */
		struct dmx_stc *s = arg;
		uint64_t stc;
		if (dec_stc(&stc) < 0) { errno = EINVAL; return -1; }
		s->base = 1;
		s->stc = stc;
		return 0;
	}
	default:
		jurnal("demux%d: ioctl necunoscut 0x%lx (nr %d) -> ENOTTY", v->idx, req, nr);
		errno = ENOTTY;
		return -1;
	}
	if (dec_robinet()) {
		pthread_mutex_lock(&lacat);
		robinet_recalculeaza();
		pthread_mutex_unlock(&lacat);
	}
	int k = tuner_sursa(v->idx);
	if (k >= 0 && ls.n) {
		/* PID-uri cerute pe un tuner deja acordat, dar eliberat intre timp (ex. EPG): se imprumuta din nou si se
		   repeta ultimul acord */
		int are = 0;
		pthread_mutex_lock(&lacat);
		for (int p = 0; p < 8192 && !are; p++) if (tunere[k].pidref_ts[p] || tunere[k].pidref_sect[p]) are = 1;
		int na = tunere[k].na;
		pthread_mutex_unlock(&lacat);
		if (are && !leg_deschisa(k) && na > 0 && asigura_sesiune(k) == 0) {
			uint32_t cmd[64], data[64];
			pthread_mutex_lock(&lacat);
			na = tunere[k].na;
			memcpy(cmd, tunere[k].acmd, na * sizeof(uint32_t));
			memcpy(data, tunere[k].adata, na * sizeof(uint32_t));
			pthread_mutex_unlock(&lacat);
			leg_acord(k, cmd, data, na);
		}
	}
	aplica_schimbari(&ls);
	if (k >= 0) {
		pthread_mutex_lock(&lacat);
		programeaza_inchidere(k);
		pthread_mutex_unlock(&lacat);
	}
	return rez;
}

/* ---------------------------------------------------------------- dvr scris: redare */

static void *fir_dvr(void *u)
{
	(void)u;
	uint8_t *buf = malloc(188 * 513);
	for (;;) {
		struct pollfd pf[64];
		int idx[64];
		int n = 0;
		pf[n].fd = dvr_trezire[0];
		pf[n].events = POLLIN;
		idx[n++] = -1;
		pthread_mutex_lock(&lacat);
		PENTRU_FIECARE(v) {
			if (n < 64 && v->fel == K_DVR && (v->flags & O_ACCMODE) != O_RDONLY) {
				pf[n].fd = v->intern;
				pf[n].events = POLLIN;
				idx[n++] = v->fd;
			}
		}
		pthread_mutex_unlock(&lacat);
		if (poll(pf, n, 1000) <= 0) continue;
		if (pf[0].revents & POLLIN) {
			char b[16];
			while (read(dvr_trezire[0], b, sizeof(b)) > 0) {}
		}
		for (int i = 1; i < n; i++) {
			if (!(pf[i].revents & (POLLIN | POLLHUP))) continue;
			if (dec_plin()) { nanosleep(&(struct timespec){0, 5000000}, NULL); continue; }     /* who writes in the dvr waits, as in front of a full board */
			/* a socket gives any number of bytes: the packet cut at the end of the last read stands in v->sec, and goes on here */
			ssize_t rest = 0;
			pthread_mutex_lock(&lacat);
			struct vfd *v = tabel[idx[i]];
			if (v && v->fel == K_DVR && v->intern == pf[i].fd) { rest = v->seclen; memcpy(buf, v->sec, rest); }
			pthread_mutex_unlock(&lacat);
			ssize_t r = recv(pf[i].fd, buf + rest, 188 * 512, MSG_DONTWAIT);
			if (r <= 0) continue;
			r += rest;
			struct lista_schimbari ls;
			ls.n = 0;
			pthread_mutex_lock(&lacat);
			v = tabel[idx[i]];
			if (v && v->fel == K_DVR && v->intern == pf[i].fd) {
				int d = v->idx;
				/* aliniere: se cauta 0x47 la inceput de pachet */
				ssize_t o = 0;
				for (; o < r; o += 188) {
					while (o < r && buf[o] != 0x47) o++;
					if (o + 188 > r) break;
					if (demuxuri[d].sursa_tip == S_DVR) {
						pachet_in_demux(d, buf + o, &ls, 1);
						dec_pachet(d, buf + o);
					}
				}
				v->seclen = o < r ? r - o : 0;
				memcpy(v->sec, buf + o, v->seclen);
				goleste_toate();
			}
			pthread_mutex_unlock(&lacat);
		}
	}
	return NULL;
}

static void porneste_fir_dvr(void)
{
	if (dvr_fir_pornit) {
		char b = 1;
		if (write(dvr_trezire[1], &b, 1) < 0) {}
		return;
	}
	if (pipe2(dvr_trezire, O_CLOEXEC | O_NONBLOCK) < 0) return;
	pthread_t th;
	pthread_attr_t a;
	pthread_attr_init(&a);
	pthread_attr_setdetachstate(&a, PTHREAD_CREATE_DETACHED);
	if (pthread_create(&th, &a, fir_dvr, NULL) == 0) dvr_fir_pornit = 1;
}

/* ---------------------------------------------------------------- video0 / audio0 (decodorul din software) */

/* Pereche TCP pe 127.0.0.1: eDVBVideo asculta video0 cu POLLPRI (eSocketNotifier::Priority), iar un socket unix nu da
   niciodata POLLPRI. Pe TCP un octet urgent (MSG_OOB) il da, pana cand aplicatia il citeste. */
static int pereche_tcp(int nonblock, int cloexec, int *app, int *intern)
{
	int l = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC, 0);
	if (l < 0) return -1;
	struct sockaddr_in a;
	memset(&a, 0, sizeof(a));
	a.sin_family = AF_INET;
	a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
	socklen_t al = sizeof(a);
	int c = -1, s = -1;
	if (bind(l, (struct sockaddr *)&a, sizeof(a)) < 0 || listen(l, 1) < 0 || getsockname(l, (struct sockaddr *)&a, &al) < 0)
		goto gresit;
	c = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC, 0);
	if (c < 0 || connect(c, (struct sockaddr *)&a, sizeof(a)) < 0) goto gresit;
	s = accept4(l, NULL, NULL, SOCK_CLOEXEC | SOCK_NONBLOCK);
	if (s < 0) goto gresit;
	r_close(l);
	int unu = 1;
	setsockopt(s, IPPROTO_TCP, TCP_NODELAY, &unu, sizeof(unu));
	setsockopt(c, IPPROTO_TCP, TCP_NODELAY, &unu, sizeof(unu));
	int m = 1024 * 1024;
	setsockopt(s, SOL_SOCKET, SO_RCVBUF, &m, sizeof(m));
	if (nonblock) fcntl(c, F_SETFL, fcntl(c, F_GETFL) | O_NONBLOCK);
	if (!cloexec) fcntl(c, F_SETFD, fcntl(c, F_GETFD) & ~FD_CLOEXEC);
	*app = c;
	*intern = s;
	return 0;
gresit:
	if (c >= 0) r_close(c);
	r_close(l);
	return -1;
}

/* un eveniment pentru fiecare video0 deschis. Cu lacatul luat. */
static void video_eveniment(const struct video_event *e)
{
	PENTRU_FIECARE(v) {
		if (v->fel != K_VIDEO) continue;
		if (v->vev_n == EV_VIDEO_MAX) {
			memmove(v->vev, v->vev + 1, (EV_VIDEO_MAX - 1) * sizeof(v->vev[0]));
			v->vev_n--;
		}
		v->vev[v->vev_n++] = *e;
		char b = '!';
		send(v->intern, &b, 1, MSG_OOB | MSG_DONTWAIT | MSG_NOSIGNAL);
	}
}

static void stb_hex(const char *nume, int val)
{
	char b[32];
	snprintf(b, sizeof(b), "%x", val);
	dec_scrie_stb(nume, b);
}

/* randurile venite de la decodor (firul din decodor.c, fara lacat) */
static void la_mesaj_decodor(const char *r)
{
	int a, b, c;
	struct video_event e;
	memset(&e, 0, sizeof(e));
	if (sscanf(r, "marime %d %d %d", &a, &b, &c) == 3 && a > 0 && b > 0) {
		pthread_mutex_lock(&lacat);
		int nou = a != video_latime || b != video_inaltime || c != video_aspect;
		video_latime = a;
		video_inaltime = b;
		video_aspect = c;
		/* evenimentul pleaca si la aceeasi marime: un video0 nou (dupa zap) nu stie inca marimea */
		e.type = VIDEO_EVENT_SIZE_CHANGED;
		e.u.size.w = a;
		e.u.size.h = b;
		e.u.size.aspect_ratio = c;
		video_eveniment(&e);
		pthread_mutex_unlock(&lacat);
		stb_hex("xres", a);
		stb_hex("yres", b);
		stb_hex("aspect", c == 0 ? 2 : 3);
		if (nou) jurnal("decodor: imagine %dx%d, aspect %s", a, b, c == 0 ? "4:3" : "16:9");
	} else if (sscanf(r, "cadre %d", &a) == 1 && a > 0) {
		pthread_mutex_lock(&lacat);
		video_cadre = a;
		e.type = VIDEO_EVENT_FRAME_RATE_CHANGED;
		e.u.frame_rate = a;
		video_eveniment(&e);
		pthread_mutex_unlock(&lacat);
		char t[32];
		snprintf(t, sizeof(t), "%d", a);
		dec_scrie_stb("framerate", t);
	} else if (sscanf(r, "progresiv %d", &a) == 1) {
		pthread_mutex_lock(&lacat);
		video_progresiv = a ? 1 : 0;
		e.type = 16;   /* VIDEO_EVENT_PROGRESSIVE_CHANGED (enigma2) */
		e.u.frame_rate = video_progresiv;
		video_eveniment(&e);
		pthread_mutex_unlock(&lacat);
		stb_hex("progressive", video_progresiv);
	} else {
		jurnal("decodor: rand necunoscut: %.80s", r);
	}
}

/* ce scrie enigma2 in video0 (imaginea de fundal la radio, VIDEO_SOURCE_MEMORY) se arunca, ca scrierea sa nu astepte */
static void la_ceas_decodor(void)
{
	uint8_t b[16384];
	pthread_mutex_lock(&lacat);
	PENTRU_FIECARE(v) {
		if (v->fel == K_VIDEO || v->fel == K_AUDIO)
			while (recv(v->intern, b, sizeof(b), MSG_DONTWAIT) > 0) {}
	}
	pthread_mutex_unlock(&lacat);
}

static int ioctl_video(struct vfd *v, unsigned long req, void *arg)
{
	int nr = _IOC_NR(req);
	switch (nr) {
	case 21: dec_video("stop"); return 0;                        /* VIDEO_STOP */
	case 22: dec_video("play"); return 0;                        /* VIDEO_PLAY */
	case 23: dec_video("freeze"); return 0;                      /* VIDEO_FREEZE */
	case 24: dec_video("play"); return 0;                        /* VIDEO_CONTINUE */
	case 25: case 26: case 29: case 31: case 32: case 37: return 0; /* SELECT_SOURCE, SET_BLANK, DISPLAY_FORMAT, FF, SLOWMOTION, SET_FORMAT */
	case 27: memset(arg, 0, sizeof(struct video_status)); return 0; /* VIDEO_GET_STATUS */
	case 33: *(unsigned int *)arg = 0x3f; return 0;              /* VIDEO_GET_CAPABILITIES */
	case 34: dec_video("clear"); return 0;                       /* VIDEO_CLEAR_BUFFER */
	case 36: dec_video_tip((int)(unsigned long)arg); return 0;   /* VIDEO_SET_STREAMTYPE */
	case 28: { /* VIDEO_GET_EVENT */
		pthread_mutex_lock(&lacat);
		char b;
		/* octetul urgent se citeste (POLLPRI se stinge); daca mai sunt evenimente, se trimite altul */
		recv(v->fd, &b, 1, MSG_OOB | MSG_DONTWAIT);
		if (v->vev_n == 0) {
			pthread_mutex_unlock(&lacat);
			errno = EWOULDBLOCK;
			return -1;
		}
		memcpy(arg, &v->vev[0], sizeof(struct video_event));
		memmove(v->vev, v->vev + 1, (EV_VIDEO_MAX - 1) * sizeof(v->vev[0]));
		v->vev_n--;
		if (v->vev_n > 0) {
			b = '!';
			send(v->intern, &b, 1, MSG_OOB | MSG_DONTWAIT | MSG_NOSIGNAL);
		}
		pthread_mutex_unlock(&lacat);
		return 0;
	}
	case 55: { /* VIDEO_GET_SIZE: doar dupa ce decodorul a vazut imaginea (altfel enigma2 asteapta evenimentul) */
		video_size_t *s = arg;
		pthread_mutex_lock(&lacat);
		int ok = video_latime > 0;
		if (ok) { s->w = video_latime; s->h = video_inaltime; s->aspect_ratio = video_aspect; }
		pthread_mutex_unlock(&lacat);
		if (!ok) { errno = EINVAL; return -1; }
		return 0;
	}
	case 56: /* VIDEO_GET_FRAME_RATE */
		if (video_cadre <= 0) { errno = EINVAL; return -1; }
		*(unsigned int *)arg = video_cadre;
		return 0;
	case 57: { /* VIDEO_GET_PTS: ceasul din PCR (imaginea se arata cand vine) */
		uint64_t stc;
		if (dec_stc(&stc) < 0) { errno = EINVAL; return -1; }
		*(uint64_t *)arg = stc;
		return 0;
	}
	default:
		jurnal("video0: ioctl necunoscut 0x%lx (nr %d) -> 0", req, nr);
		return 0;
	}
}

static int ioctl_audio(struct vfd *v, unsigned long req, void *arg)
{
	int nr = _IOC_NR(req);
	switch (nr) {
	case 1: dec_audio("stop"); return 0;                         /* AUDIO_STOP */
	case 2: dec_audio("play"); return 0;                         /* AUDIO_PLAY */
	case 3: dec_audio("pause"); return 0;                        /* AUDIO_PAUSE */
	case 4: dec_audio("play"); return 0;                         /* AUDIO_CONTINUE */
	case 8: dec_audio_tip((int)(unsigned long)arg); return 0;    /* AUDIO_SET_BYPASS_MODE */
	case 10: memset(arg, 0, sizeof(struct audio_status)); return 0; /* AUDIO_GET_STATUS */
	case 11: *(unsigned int *)arg = 0xffff; return 0;           /* AUDIO_GET_CAPABILITIES */
	case 12: dec_audio("clear"); return 0;                       /* AUDIO_CLEAR_BUFFER */
	case 19: { /* AUDIO_GET_PTS */
		uint64_t stc;
		if (dec_stc(&stc) < 0) { errno = EINVAL; return -1; }
		*(uint64_t *)arg = stc;
		return 0;
	}
	default: /* SELECT_SOURCE, SET_MUTE, AV_SYNC, CHANNEL_SELECT, SET_ID, SET_MIXER, SET_STREAMTYPE...: volumul e in PulseAudio */
		return 0;
	}
}

/* ---------------------------------------------------------------- open / close / ioctl */

static const char *nume_fel(int fel)
{
	switch (fel) {
	case K_FE: return "frontend";
	case K_DMX: return "demux";
	case K_VIDEO: return "video";
	case K_AUDIO: return "audio";
	default: return "dvr";
	}
}

static int deschide_virtual(int fel, int idx, int flags)
{
	if (fel == C_NIM) {
		int fd = memfd_create("nim_sockets", (flags & O_CLOEXEC) ? MFD_CLOEXEC : 0);
		if (fd < 0) return -1;
		if (write(fd, nim_text, nim_memfd_marime) != nim_memfd_marime) {}
		lseek(fd, 0, SEEK_SET);
		return fd;
	}
	if (fel == C_DIR || fel == C_SYSFE) {
		errno = EISDIR;
		return -1;
	}
	if (getpid() != proprietar) {
		errno = ENODEV;
		return -1;
	}
	struct vfd *v = calloc(1, sizeof(*v));
	if (!v) { errno = ENOMEM; return -1; }
	int app, intern;
	int tip = (fel == C_DMX) ? SOCK_SEQPACKET : SOCK_STREAM;
	int rp = fel == C_VIDEO ? pereche_tcp((flags & O_NONBLOCK) != 0, (flags & O_CLOEXEC) != 0, &app, &intern)
		: pereche(tip, (flags & O_NONBLOCK) != 0, (flags & O_CLOEXEC) != 0, &app, &intern);
	if (rp < 0) {
		free(v);
		return -1;
	}
	if (app >= MAX_FD) {
		r_close(app);
		r_close(intern);
		free(v);
		errno = EMFILE;
		return -1;
	}
	v->fel = fel == C_FE ? K_FE : fel == C_DMX ? K_DMX : fel == C_VIDEO ? K_VIDEO : fel == C_AUDIO ? K_AUDIO : K_DVR;
	v->idx = idx;
	v->fd = app;
	v->intern = intern;
	v->flags = flags;
	v->bufsize = 8192 * 8;
	identitate(app, &v->dev, &v->ino);
	pthread_mutex_lock(&lacat);
	if (tabel[app]) {                   /* ramas de la un fd inchis pe alta cale (close_range, dup2) */
		struct vfd *vechi = tabel[app];
		lista_scoate(vechi);
		r_close(vechi->intern);
		free(vechi->tampon);
		free(vechi);
	}
	tabel[app] = v;
	lista_adauga(v);
	if (v->fel == K_FE) {
		tunere[idx].deschise++;
		tunere[idx].inchide_la = 0;
		/* evenimente ramase: fd-ul nou trebuie sa fie gata de citit */
		if (tunere[idx].ev_n) {
			char b = 1;
			send(intern, &b, 1, MSG_DONTWAIT | MSG_NOSIGNAL);
		}
	}
	if (v->fel == K_DVR && (flags & O_ACCMODE) != O_WRONLY) marime_tampon(v, 1024 * 1024);
	pthread_mutex_unlock(&lacat);
	if (v->fel == K_DVR && (flags & O_ACCMODE) != O_RDONLY) porneste_fir_dvr();
	jurnal("%s%d deschis ca fd %d (flags 0x%x)", nume_fel(v->fel), idx, app, flags);
	return app;
}

static int open_comun(const char *p, int fl)
{
	int idx = 0;
	int fel = cale_virtuala(p, &idx);
	if (fel == C_NIMIC) return -2;
	return deschide_virtual(fel, idx, fl);
}

/* what the library after this one has opened: only looked at */
static int av_deschis(const char *p, int r)
{
	if (r >= 0 && r < MAX_FD && doar_demux && getpid() == proprietar && p && !strncmp(p, "/dev/dvb/adapter0/", 18))
		av[r] = !strcmp(p + 18, "video0") ? 1 : !strcmp(p + 18, "audio0") ? 2 : 0;
	return r;
}

static int av_cerere(int fd, unsigned long req, void *arg, int r)
{
	if (r < 0 || fd < 0 || fd >= MAX_FD || !av[fd] || _IOC_TYPE(req) != 'o' || getpid() != proprietar) return r;
	int e = errno;
	pthread_mutex_lock(&lacat);
	dec_cerere(av[fd] - 1, fd, _IOC_NR(req), _IOC_SIZE(req) ? 0 : (int)(unsigned long)arg);
	pthread_mutex_unlock(&lacat);
	errno = e;
	return r;
}

/* /proc/stb/vmpeg/... cu decodorul din software: fisierele din /dev/shm (O_CREAT nu se da: pe receptor nu se pot crea) */
#define STB(p) ({ const char *_s = cale_stb(p); _s ? _s : (p); })

int open(const char *p, int fl, ...)
{
	real_init();
	mode_t m = 0;
	if (fl & (O_CREAT | O_TMPFILE)) { va_list ap; va_start(ap, fl); m = va_arg(ap, int); va_end(ap); }
	int r = open_comun(p, fl);
	if (r != -2) return r;
	return av_deschis(p, r_open(STB(p), fl, m));
}

int open64(const char *p, int fl, ...)
{
	real_init();
	mode_t m = 0;
	if (fl & (O_CREAT | O_TMPFILE)) { va_list ap; va_start(ap, fl); m = va_arg(ap, int); va_end(ap); }
	int r = open_comun(p, fl);
	if (r != -2) return r;
	const char *cerut = p;
	p = STB(p);
	return av_deschis(cerut, r_open64 ? r_open64(p, fl, m) : r_open(p, fl | O_LARGEFILE, m));
}

/* fopen din glibc nu trece prin open-ul de mai sus (CFile::parseInt / writeIntHex din enigma2 folosesc fopen) */
FILE *fopen(const char *p, const char *mod)
{
	static FILE *(*r)(const char *, const char *);
	if (!r) r = dlsym(RTLD_NEXT, "fopen");
	return r(STB(p), mod);
}

FILE *fopen64(const char *p, const char *mod)
{
	static FILE *(*r)(const char *, const char *);
	if (!r) r = dlsym(RTLD_NEXT, "fopen64");
	if (!r) return fopen(p, mod);
	return r(STB(p), mod);
}

int __open_2(const char *p, int fl) { return open(p, fl); }
int __open64_2(const char *p, int fl) { return open64(p, fl); }

int openat(int d, const char *p, int fl, ...)
{
	real_init();
	mode_t m = 0;
	if (fl & (O_CREAT | O_TMPFILE)) { va_list ap; va_start(ap, fl); m = va_arg(ap, int); va_end(ap); }
	int r = open_comun(p, fl);
	if (r != -2) return r;
	return r_openat(d, STB(p), fl, m);
}

int openat64(int d, const char *p, int fl, ...)
{
	real_init();
	mode_t m = 0;
	if (fl & (O_CREAT | O_TMPFILE)) { va_list ap; va_start(ap, fl); m = va_arg(ap, int); va_end(ap); }
	int r = open_comun(p, fl);
	if (r != -2) return r;
	p = STB(p);
	return r_openat64 ? r_openat64(d, p, fl, m) : r_openat(d, p, fl | O_LARGEFILE, m);
}

int __openat_2(int d, const char *p, int fl) { return openat(d, p, fl); }
int __openat64_2(int d, const char *p, int fl) { return openat64(d, p, fl); }

int access(const char *p, int mod)
{
	real_init();
	const char *m = hds_cale_model(p);
	return r_access(m ? m : p, m ? F_OK : mod);
}

int euidaccess(const char *p, int mod)
{
	real_init();
	const char *m = hds_cale_model(p);
	if (!r_euidaccess) return access(p, mod);
	return r_euidaccess(m ? m : p, m ? F_OK : mod);
}
int eaccess(const char *p, int mod) { return euidaccess(p, mod); }

int faccessat(int d, const char *p, int mod, int fl)
{
	real_init();
	const char *m = hds_cale_model(p);
	return r_faccessat(d, m ? m : p, m ? F_OK : mod, fl);
}

int close(int fd)
{
	real_init();
	if (fd >= 0 && fd < MAX_FD && av[fd] && getpid() == proprietar) { av[fd] = 0; dec_inchis(fd); }
	/* paza: copilul unui vfork/fork nu atinge starea parintelui */
	if (fd < 0 || fd >= MAX_FD || !tabel[fd] || getpid() != proprietar)
		return r_close(fd);
	struct lista_schimbari ls;
	ls.n = 0;
	int k_fe = -1;
	pthread_mutex_lock(&lacat);
	struct vfd *v = tabel[fd];
	dev_t dev;
	ino_t ino;
	if (v && identitate(fd, &dev, &ino) == 0 && dev == v->dev && ino == v->ino) {
		tabel[fd] = NULL;
		lista_scoate(v);
		if (v->fel == K_DMX) {
			filtru_opreste(v, &ls);
			robinet_recalculeaza();
			int k = tuner_sursa(v->idx);
			if (k >= 0) programeaza_inchidere(k);
		} else if (v->fel == K_FE) {
			k_fe = v->idx;
			if (tunere[k_fe].deschise > 0) tunere[k_fe].deschise--;
			if (tunere[k_fe].deschise == 0) programeaza_inchidere(k_fe);
		}
		r_close(v->intern);
		free(v->tampon);
		jurnal("%s%d fd %d inchis", nume_fel(v->fel), v->idx, fd);
		free(v);
	} else if (v) {
		/* numarul a fost refolosit fara close prin noi (dup2 peste el): intrarea veche nu mai e valabila */
		tabel[fd] = NULL;
		lista_scoate(v);
		if (v->fel == K_FE && tunere[v->idx].deschise > 0) tunere[v->idx].deschise--;
		r_close(v->intern);
		free(v->tampon);
		free(v);
	}
	pthread_mutex_unlock(&lacat);
	aplica_schimbari(&ls);
	return r_close(fd);
}

static int ioctl_comun(int fd, unsigned long req, void *arg, int *tratat)
{
	*tratat = 0;
	if (fd < 0 || fd >= MAX_FD || !tabel[fd]) return 0;
	struct vfd *v = gaseste(fd);
	if (!v) return 0;
	if (_IOC_TYPE(req) != 'o') {
		*tratat = 1;
		errno = ENOTTY;
		return -1;
	}
	*tratat = 1;
	if (v->fel == K_FE) return ioctl_fe(v, req, arg);
	if (v->fel == K_DMX) return ioctl_dmx(v, req, arg);
	if (v->fel == K_VIDEO) return ioctl_video(v, req, arg);
	if (v->fel == K_AUDIO) return ioctl_audio(v, req, arg);
	/* dvr: DMX_SET_BUFFER_SIZE e singurul folosit */
	if (_IOC_NR(req) == 45) {
		pthread_mutex_lock(&lacat);
		marime_tampon(v, (int)(unsigned long)arg);
		pthread_mutex_unlock(&lacat);
		return 0;
	}
	errno = ENOTTY;
	return -1;
}

int ioctl(int fd, unsigned long req, ...)
{
	real_init();
	va_list ap;
	va_start(ap, req);
	void *arg = va_arg(ap, void *);
	va_end(ap);
	int tratat;
	int r = ioctl_comun(fd, req, arg, &tratat);
	if (tratat) return r;
	return av_cerere(fd, req, arg, r_ioctl(fd, req, arg));
}

/* imaginile ARM pe 32 de biti cu time_t pe 64 de biti cheama __ioctl_time64 */
int __ioctl_time64(int fd, unsigned long req, ...)
{
	real_init();
	va_list ap;
	va_start(ap, req);
	void *arg = va_arg(ap, void *);
	va_end(ap);
	int tratat;
	int r = ioctl_comun(fd, req, arg, &tratat);
	if (tratat) return r;
	return av_cerere(fd, req, arg, r_ioctl64 ? r_ioctl64(fd, req, arg) : r_ioctl(fd, req, arg));
}
