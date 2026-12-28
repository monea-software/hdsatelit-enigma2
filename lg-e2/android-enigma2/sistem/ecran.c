/* ecran.so (E2A2412A, 25.12.2026): the screen and the remote control that Enigma2 finds inside the Android application, in place of a receiver's board.
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * LD_PRELOAD library, before radacina.so. Enigma2 is not changed: it opens /dev/fb0 and /dev/input/event0 as on a receiver.
 * One local socket to the application (HDS_ECRAN = its name, abstract), messages of 32 bytes: struct mesaj below, little endian.
 *   to the application:   1 SCREEN  a=width b=height c=bytes in a row d=bytes in all; with it, as ancillary data, the descriptor of the shared memory (memfd)
 *                         2 FRAME   a=number of the frame b=first changed row c=row after the last changed one; the rows are already in the shared memory
 *   from the application: 10 KEY    a=Linux key code b=1 pressed, 2 held, 0 released
 *                         21 CLOCK  a=0 video 1 audio b,c=PTS now shown or heard (90 kHz, low and high half) d=1 it runs
 *                         22 SIZE   a=width b=height c=aspect (0 4:3, 1 16:9) d=frames a second x 1000 e=1 progressive
 *                         46 CODECS  a=picture b=sound: one bit for each codec this television can decode (numbers below); the other pictures are refused, as by
 *                                     a driver; a sound is never refused here, because gstreamer would then stop the picture too: the application says it (plugin)
 *   to the application:   30 DECODER a=0 video 1 audio b=number of the request (_IO('o', b)) c=its argument: play, freeze, speed ... as the driver of a receiver gets them
 * The decoder: /dev/dvb/adapter0/video0 and audio0, where gstreamer (dvbmediasink) and the demux write, are each a connection of their own to the socket
 * HDS_ECRAN + ".es". It begins with one message (40 STREAM a=0 video 1 audio b=codec, numbers of the contract: 1 H.264
 * 2 HEVC 3 MPEG-2 4 MPEG-4 5 VP9 6 AV1 7 VP8 | 1 MPEG L1/L2 2 MP3 3 AAC ADTS 4 AAC LATM 5 AC3 6 E-AC3 7 PCM 9 DTS, 0 unknown; c=the receiver's number); then come
 * the PES packets as they are. Every emptying of the decoder (a jump, another channel) closes the connection and opens a new one, on the same descriptor:
 * what was not decoded yet is thrown away with the old one. What the application has not read yet holds back who writes, like the full buffer of a board.
 * One byte sent back on it = everything received has been played (the end of a film).
 * The picture: 4 bytes a pixel, B G R A, alpha not multiplied, no header. Enigma2 draws in its own memory; at each finished drawing (FBIO_BLIT) only the rows
 * that differ are copied. Without the socket it works the same and shows nothing (tests: HDS_ECRAN_FISIER = write the picture in this file). */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <linux/input.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

#define LAT 1920
#define INALT 1080
#define TOT (LAT * INALT * 4)
struct mesaj { int32_t fel, a, b, c, d, e, f, g; };
/* what the kernel gives on 32 bits, whatever the size of time_t in the program */
struct tasta32 { uint32_t sec, usec; uint16_t type, code; int32_t value; };

static unsigned char *mem, *afara;		/* where Enigma2 draws; what the application sees */
static struct fb_var_screeninfo var;
static struct fb_fix_screeninfo fix;
static int fbfd = -1, afd = -1, sok = -1, cadru, nou;
static ino_t fbino;
static struct { int intern, extern_; ino_t ino; } intrari[8];
static pthread_mutex_t zavor = PTHREAD_MUTEX_INITIALIZER;

#define REAL(t, n, ...) static t (*real_##n)(__VA_ARGS__); if (!real_##n) real_##n = dlsym(RTLD_NEXT, #n)

/* the decoder: [0] video, [1] audio */
static struct { int fel; long long pts, la; int merge; } dec[2];
/* Every opening of video0 and audio0, found by its inode. Enigma2 opens them in more places at once: the sink of gstreamer writes, the volume, the check of the
 * first picture and others only ask. scrie: it writes, so it has (or had) a connection to the application. */
static struct { ino_t ino; int k, scrie, legat; unsigned vechi; } desch[64];
static unsigned nrDesch;
static int gaseste(ino_t i) { if (i) for (int d = 0; d < 64; d++) if (desch[d].ino == i) return d; return -1; }
static struct { int w, h, aspect, fps, progresiv; } marime;
static int stie[2] = {-1, -1};		/* codecs of the television, a bit for each; -1 = it has not said */
static int codec(int k, int fel);
static volatile int evenimente;		/* what VIDEO_GET_EVENT still has to tell: bit 0 size, 1 frame rate, 2 progressive */

static char numeSoclu[100];
/* only Enigma2 itself is the screen of the application: its children do not get the name, so a tool that opens /dev/fb0 does not take its place */
__attribute__((constructor)) static void ia_numele(void) { const char *n = getenv("HDS_ECRAN"); if (n) { snprintf(numeSoclu, sizeof numeSoclu, "%s", n); unsetenv("HDS_ECRAN"); } }

static ino_t inod(int fd) { struct stat64 s; return fd >= 0 && !fstat64(fd, &s) ? s.st_ino * 64 + (s.st_dev & 63) + 1 : 0; }		/* memfd and sockets are numbered apart */

static void trimite(struct mesaj m, int fd)
{
	if (sok < 0) return;
	struct iovec v = {&m, sizeof m};
	char c[CMSG_SPACE(sizeof(int))] = {0};
	struct msghdr h = {.msg_iov = &v, .msg_iovlen = 1};
	if (fd >= 0) {
		h.msg_control = c; h.msg_controllen = sizeof c;
		struct cmsghdr *x = CMSG_FIRSTHDR(&h);
		x->cmsg_level = SOL_SOCKET; x->cmsg_type = SCM_RIGHTS; x->cmsg_len = CMSG_LEN(sizeof(int));
		memcpy(CMSG_DATA(x), &fd, sizeof fd);
	}
	if (sendmsg(sok, &h, MSG_NOSIGNAL) < 0) fprintf(stderr, "[ecran] send: %m\n");
}

static void apasa(int cod, int val)
{
	struct timespec t; clock_gettime(CLOCK_REALTIME, &t);
	struct tasta32 e[2] = {{t.tv_sec, t.tv_nsec / 1000, EV_KEY, cod, val}, {t.tv_sec, t.tv_nsec / 1000, EV_SYN, SYN_REPORT, 0}};
	pthread_mutex_lock(&zavor);
	for (int i = 0; i < 8; i++)
		if (intrari[i].ino && send(intrari[i].intern, e, sizeof e, MSG_NOSIGNAL | MSG_DONTWAIT) < 0 && errno == EPIPE) { close(intrari[i].intern); intrari[i].ino = 0; }
	pthread_mutex_unlock(&zavor);
}

static long long acum_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000LL + t.tv_nsec / 1000000; }

static void scrie_stb(const char *n, const char *cum, int v)
{
	char c[64]; snprintf(c, sizeof c, "/proc/stb/vmpeg/0/%s", n);
	FILE *f = fopen(c, "w");
	if (f) { fprintf(f, cum, v); fputc('\n', f); fclose(f); }
}

static void *citeste(void *u)
{
	struct mesaj m;
	(void)u;
	while (recv(sok, &m, sizeof m, MSG_WAITALL) == sizeof m)
		if (m.fel == 10) apasa(m.a, m.b);
		else if (m.fel == 21 && (m.a & ~1) == 0) { dec[m.a].pts = (uint32_t)m.b | (long long)m.c << 32; dec[m.a].la = acum_ms(); dec[m.a].merge = m.d; }
		else if (m.fel == 22) {
			marime.w = m.a; marime.h = m.b; marime.aspect = m.c; marime.fps = m.d; marime.progresiv = m.e;
			/* as the driver writes them and servicemp3.cpp reads them: the shape 2 = 4:3, 3 = 16:9; the frame rate alone is decimal */
			scrie_stb("xres", "%x", m.a); scrie_stb("yres", "%x", m.b); scrie_stb("aspect", "%x", m.c ? 3 : 2); scrie_stb("framerate", "%d", m.d);
			scrie_stb("progressive", "%x", m.e); scrie_stb("gamma", "%x", 0);
			evenimente = 7;
		}
		else if (m.fel == 46) { stie[0] = m.a; stie[1] = m.b; }
	/* the application is gone: so is the television in front of this Enigma2 */
	fprintf(stderr, "[ecran] the application closed the socket\n");
	kill(getpid(), SIGTERM);
	return NULL;
}

static void leaga(void)
{
	const char *n = numeSoclu;
	struct sockaddr_un a = {.sun_family = AF_UNIX};
	if (sok >= 0 || !*n || strlen(n) > sizeof a.sun_path - 2) return;
	int s = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
	strcpy(a.sun_path + 1, n);
	if (connect(s, (void *)&a, offsetof(struct sockaddr_un, sun_path) + 1 + strlen(n))) { fprintf(stderr, "[ecran] connect %s: %m\n", n); close(s); return; }
	sok = s;
	pthread_t t; pthread_attr_t x; pthread_attr_init(&x); pthread_attr_setdetachstate(&x, PTHREAD_CREATE_DETACHED);
	pthread_attr_setstacksize(&x, 128 * 1024);
	pthread_create(&t, &x, citeste, NULL);
}

static void mod(int w, int h)
{
	var.xres = var.xres_virtual = w; var.yres = var.yres_virtual = h; var.bits_per_pixel = 32;
	var.red.offset = 16; var.green.offset = 8; var.blue.offset = 0; var.transp.offset = 24;
	var.red.length = var.green.length = var.blue.length = var.transp.length = 8;
	var.xoffset = var.yoffset = 0;
	fix.line_length = w * 4;
	nou = 1;
}

/* a file in memory; on the old kernels without memfd (before 3.17) one in the folder of the application */
static int fisier_memorie(const char *nume, const char *cale)
{
	int f = memfd_create(nume, MFD_CLOEXEC);
	if (f < 0 && cale) { char c[300]; snprintf(c, sizeof c, "%s/tmp/.%s", getenv("HDS_RAD") ?: "", nume); f = open64(c, O_RDWR | O_CREAT | O_CLOEXEC, 0600); }
	if (f >= 0 && ftruncate64(f, TOT)) { close(f); f = -1; }
	return f;
}

/* /dev/fb0 is opened by several: Enigma2, the bar of the start, the pictures for the web page, showiframe. All get the same memory: one file of the size of the
 * screen, which each maps as it likes; the requests are recognised by the file (its inode), so any descriptor of it is good, however it came to be. */
static int deschide_fb(void)
{
	pthread_mutex_lock(&zavor);
	if (!mem) {
		const char *f = getenv("HDS_ECRAN_FISIER");
		fbfd = fisier_memorie("hds-fb0", "");
		afd = f ? open64(f, O_RDWR | O_CREAT | O_CLOEXEC, 0644) : fisier_memorie("hds-ecran", "");
		unsigned char *m = fbfd < 0 ? MAP_FAILED : mmap(NULL, TOT, PROT_READ | PROT_WRITE, MAP_SHARED, fbfd, 0);
		if (m == MAP_FAILED || afd < 0 || ftruncate64(afd, TOT) || (afara = mmap(NULL, TOT, PROT_READ | PROT_WRITE, MAP_SHARED, afd, 0)) == MAP_FAILED) {
			fprintf(stderr, "[ecran] memory: %m\n"); pthread_mutex_unlock(&zavor); return -1;
		}
		strcpy(fix.id, "hdsatelit"); fix.smem_len = TOT; fix.smem_start = (unsigned long)m; fix.type = FB_TYPE_PACKED_PIXELS; fix.visual = FB_VISUAL_TRUECOLOR;
		mod(1280, 720);
		fbino = inod(fbfd);
		mem = m;
		leaga();
	}
	pthread_mutex_unlock(&zavor);
	return fcntl(fbfd, F_DUPFD_CLOEXEC, 3);
}

/* one drawing is finished: called on the drawing thread of Enigma2 */
static void gata(void)
{
	static pthread_mutex_t unul = PTHREAD_MUTEX_INITIALIZER;
	int w = fix.line_length, h = var.yres, y0 = 0, y1 = h;
	pthread_mutex_lock(&unul);
	if (nou) { nou = 0; memcpy(afara, mem, w * h); trimite((struct mesaj){1, var.xres, h, w, TOT}, afd); }
	else {
		while (y0 < h && !memcmp(mem + y0 * w, afara + y0 * w, w)) y0++;
		if (y0 == h) { pthread_mutex_unlock(&unul); return; }
		while (!memcmp(mem + (y1 - 1) * w, afara + (y1 - 1) * w, w)) y1--;
		memcpy(afara + y0 * w, mem + y0 * w, (y1 - y0) * w);
	}
	trimite((struct mesaj){2, ++cadru, y0, y1}, -1);
	pthread_mutex_unlock(&unul);
}

static int deschide_taste(int fl)
{
	int p[2];
	if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC | (fl & O_NONBLOCK ? SOCK_NONBLOCK : 0), 0, p)) return -1;
	pthread_mutex_lock(&zavor);
	for (int i = 0; i < 8; i++) {
		/* a place whose reader has closed it: found by trying to write nothing on it */
		if (intrari[i].ino && send(intrari[i].intern, "", 0, MSG_NOSIGNAL | MSG_DONTWAIT) < 0 && errno == EPIPE) { close(intrari[i].intern); intrari[i].ino = 0; }
		if (!intrari[i].ino) { intrari[i].intern = p[0]; intrari[i].extern_ = p[1]; intrari[i].ino = inod(p[1]); pthread_mutex_unlock(&zavor); return p[1]; }
	}
	pthread_mutex_unlock(&zavor);
	close(p[0]); close(p[1]); errno = EMFILE;
	return -1;
}

static int codec(int k, int fel)
{
	static const signed char v[][2] = {{0, 3}, {6, 3}, {1, 1}, {7, 2}, {22, 2}, {4, 4}, {10, 4}, {13, 4}, {14, 4}, {15, 4}, {23, 5}, {20, 7}, {-1, 0}},
		s[][2] = {{0, 5}, {1, 1}, {2, 9}, {16, 9}, {6, 7}, {15, 7}, {0x30, 7}, {7, 6}, {0x22, 6}, {8, 3}, {11, 3}, {9, 4}, {10, 2}, {-1, 0}};
	for (const signed char (*x)[2] = k ? s : v; (*x)[0] >= 0; x++) if ((*x)[0] == fel) return (*x)[1];
	return 0;
}

/* MPEG layer 1 and 2, the sound of most television channels, has no decoder on many televisions (the TCL of 25.12 among them). Then it is decoded here, on the way
 * to the application, with libmpg123 of the image (LGPL-2.1), and goes on as PCM, in the form in which dvbaudiosink writes it: 22 bytes of header (length, format),
 * samples of 16 bits. One thread for each stream; it ends when one of the two sides closes. */
struct releu { int din, catre; };
static struct {
	int stare;		/* 0 not looked for, 1 here, -1 none */
	void *(*nou)(const char *, int *); void (*gata)(void *); int (*parametru)(void *, int, long, double); int (*deschide)(void *);
	int (*decodeaza)(void *, const unsigned char *, size_t, unsigned char *, size_t, size_t *); int (*format)(void *, long *, int *, int *);
} mpg;

static int are_mpg(void)
{
	if (!mpg.stare) {
		void *l = dlopen("libmpg123.so.0", RTLD_NOW); int (*init)(void) = l ? dlsym(l, "mpg123_init") : NULL;
		if (l) {
			mpg.nou = dlsym(l, "mpg123_new"); mpg.gata = dlsym(l, "mpg123_delete"); mpg.parametru = dlsym(l, "mpg123_param"); mpg.deschide = dlsym(l, "mpg123_open_feed");
			mpg.decodeaza = dlsym(l, "mpg123_decode"); mpg.format = dlsym(l, "mpg123_getformat");
		}
		mpg.stare = init && mpg.nou && mpg.gata && mpg.parametru && mpg.deschide && mpg.decodeaza && mpg.format && !init() ? 1 : -1;
		if (mpg.stare < 0) fprintf(stderr, "[ecran] no libmpg123: %s\n", dlerror());
	}
	return mpg.stare > 0;
}
static int tot(int fd, void *b, size_t n, int scrie)
{
	for (size_t k = 0; k < n; ) { ssize_t r = scrie ? send(fd, (char *)b + k, n - k, MSG_NOSIGNAL) : recv(fd, (char *)b + k, n - k, 0); if (r <= 0) { if (r < 0 && errno == EINTR) continue; return 0; } k += r; }
	return 1;
}

static void *releu(void *u)
{
	struct releu r = *(struct releu *)u; free(u);
	unsigned char *b = malloc(65536 + 6), *o = malloc(14 + 22 + 16384); void *h = mpg.nou(NULL, NULL);
	unsigned long long ore[64]; unsigned puse = 0, luate = 0; long hz = 0; int canale = 0, fel = 0, cadru_ = 1152;		/* the times of the frames given in and not come out yet */
	if (b && o && h && (mpg.parametru(h, 2, 0x20, 0), !mpg.deschide(h)))		/* add flags: quiet */
		while (tot(r.din, b, 9, 0)) {
			size_t n = b[4] << 8 | b[5], date = 3 + b[8];		/* a packet of sound always says its length */
			if (memcmp(b, "\0\0\1\xc0", 4) || n < date || !tot(r.din, b + 9, n - 3, 0)) break;
			if (b[7] & 0x80) ore[puse++ & 63] = (unsigned long long)(b[9] >> 1 & 7) << 30 | b[10] << 22 | (b[11] & 254) << 14 | b[12] << 7 | b[13] >> 1;
			size_t iesit = 0; const unsigned char *in = b + 6 + date; size_t cat = n - date; int x, bun = 1;
			if (cat > 4 && in[0] == 0xff) cadru_ = (in[1] >> 1 & 3) == 3 ? 384 : 1152;		/* samples of a frame: layer 1, layer 2 */
			do {
				x = mpg.decodeaza(h, in, cat, o + 36, 16384, &iesit); in = NULL; cat = 0;
				if (x == -11) mpg.format(h, &hz, &canale, &fel);		/* MPG123_NEW_FORMAT */
				if (!iesit) continue;
				if (!hz) mpg.format(h, &hz, &canale, &fel);
				if (fel != 0xD0) { fprintf(stderr, "[ecran] MPEG sound: samples of kind %x\n", fel); bun = 0; break; }
				unsigned c = iesit / (cadru_ * canale * 2); int are = (int)(puse - luate) > 0;		/* the first time two frames come out together */
				unsigned long long p = are ? ore[luate & 63] : 0; size_t l = 8 + 22 + iesit, oct_ = hz * canale * 2; luate += c ? c : 1;
				unsigned char a[36] = {0, 0, 1, 0xc0, l >> 8, l, 0x81, are ? 0x80 : 0, 5, 0x21 | (p >> 29 & 14), p >> 22, 1 | (p >> 14 & 254), p >> 7, 1 | (p << 1 & 254),
					iesit >> 24, iesit >> 16, iesit >> 8, iesit, 1, 0, canale, 0, hz, hz >> 8, hz >> 16, 0, oct_, oct_ >> 8, oct_ >> 16, 0, canale * 2, 0, 16, 0, 0, 0};
				memcpy(o, a, 36); bun = tot(r.catre, o, 36 + iesit, 1);
			} while (bun && x != -10 && x != -1 && x != -12);		/* MPG123_NEED_MORE, ERR, DONE */
			if (!bun) break;
		}
	if (h) mpg.gata(h);
	free(b); free(o); close(r.din); close(r.catre);
	return NULL;
}

/* DTS, the sound of many films, has no decoder on some televisions (the LG of 28.12 among them): it is decoded here with libdca of the image (GPL-2.0-or-later) and
 * goes on as samples too, two channels made from all of them. Of the richer kinds (DTS-HD) the core is taken, which every one of them has. */
static struct {
	int stare; void *(*nou)(uint32_t); void (*gata)(void *); int (*antet)(void *, uint8_t *, int *, int *, int *, int *); int (*cadru)(void *, uint8_t *, int *, float *, float);
	int (*cate)(void *); int (*bloc)(void *); float *(*esantioane)(void *);
} dts;

static int are_dts(void)
{
	if (!dts.stare) {
		void *l = dlopen("libdca.so.0", RTLD_NOW);
		if (l) {
			dts.nou = dlsym(l, "dca_init"); dts.gata = dlsym(l, "dca_free"); dts.antet = dlsym(l, "dca_syncinfo"); dts.cadru = dlsym(l, "dca_frame");
			dts.cate = dlsym(l, "dca_blocks_num"); dts.bloc = dlsym(l, "dca_block"); dts.esantioane = dlsym(l, "dca_samples");
		}
		dts.stare = dts.nou && dts.gata && dts.antet && dts.cadru && dts.cate && dts.bloc && dts.esantioane ? 1 : -1;
		if (dts.stare < 0) fprintf(stderr, "[ecran] no libdca: %s\n", dlerror());
	}
	return dts.stare > 0;
}

static void *releuDts(void *u)
{
	struct releu r = *(struct releu *)u; free(u);
	enum { INTRA = 131072 }; unsigned char *b = malloc(65536 + 6), *in = malloc(INTRA), *o = malloc(36 + 16 * 256 * 4); void *h = dts.nou(0); size_t are = 0; long long ora = 0; int bun = b && in && o && h;
	while (bun && tot(r.din, b, 9, 0)) {
		size_t n = b[4] << 8 | b[5], date = 3 + b[8], la = 0;
		if (b[0] || b[1] || b[2] != 1 || n < date || !tot(r.din, b + 9, n - 3, 0)) break;
		if (b[7] & 0x80 && !are) ora = (long long)(b[9] >> 1 & 7) << 30 | b[10] << 22 | (b[11] & 254) << 14 | b[12] << 7 | b[13] >> 1;
		n -= date; if (are + n > INTRA) are = 0;
		memcpy(in + are, b + 6 + date, n); are += n;
		while (bun && are - la >= 16) {
			int fel = 0, hz = 0, biti = 0, lung = 0, l = dts.antet(h, in + la, &fel, &hz, &biti, &lung);
			if (l <= 0) { la++; continue; }
			if ((size_t)l > are - la) break;
			float nivel = 1; int cum = 2 | 0x100;		/* DCA_STEREO, DCA_ADJUST_LEVEL */
			if (!dts.cadru(h, in + la, &cum, &nivel, 0) && hz > 0) {
				int k = dts.cate(h), c = 0; int16_t *s = (int16_t *)(o + 36);
				if (k > 16) k = 16;
				for (int i = 0; i < k && !dts.bloc(h); i++) {
					float *e = dts.esantioane(h);
					for (int j = 0; j < 256; j++) for (int q = 0; q < 2; q++) { float x = e[j + 256 * q] * 32767; s[c++] = x > 32767 ? 32767 : x < -32768 ? -32768 : x; }
				}
				size_t iesit = c * 2, p = 8 + 22 + iesit; unsigned oct_ = hz * 4;
				unsigned char a[36] = {0, 0, 1, 0xc0, p >> 8, p, 0x81, 0x80, 5, 0x21 | (ora >> 29 & 14), ora >> 22, 1 | (ora >> 14 & 254), ora >> 7, 1 | (ora << 1 & 254),
					iesit >> 24, iesit >> 16, iesit >> 8, iesit, 1, 0, 2, 0, hz, hz >> 8, hz >> 16, 0, oct_, oct_ >> 8, oct_ >> 16, 0, 4, 0, 16, 0, 0, 0};
				memcpy(o, a, 36); bun = !iesit || tot(r.catre, o, 36 + iesit, 1); ora += (long long)c / 2 * 90000 / hz;
			}
			la += l;
		}
		memmove(in, in + la, are - la); are -= la;
	}
	if (h) dts.gata(h);
	free(b); free(in); free(o); close(r.din); close(r.catre);
	return NULL;
}

/* a new connection for the opening d, on the same descriptor fd */
static int leaga_dec(int d, int fd)
{
	int k = desch[d].k;
	const char *n = numeSoclu;
	struct sockaddr_un a = {.sun_family = AF_UNIX};
	if (!*n || strlen(n) > sizeof a.sun_path - 6) { errno = ENODEV; return -1; }
	int s = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0), l = snprintf(a.sun_path + 1, sizeof a.sun_path - 1, "%s.es", n);
	struct mesaj m = {40, k, codec(k, dec[k].fel), dec[k].fel};
	int aici = k == 1 && m.b == 1 && !(stie[1] >> 1 & 1) && are_mpg(), dtsAici = k == 1 && m.b == 9 && !(stie[1] >> 9 & 1) && are_dts();
	aici |= dtsAici;
	if (aici) m.b = 7;
	if (s < 0 || connect(s, (void *)&a, offsetof(struct sockaddr_un, sun_path) + 1 + l) || send(s, &m, sizeof m, MSG_NOSIGNAL) != sizeof m) {
		fprintf(stderr, "[ecran] decoder: %m\n"); if (s >= 0) close(s); return -1;
	}
	if (aici) {
		int p[2]; struct releu *r = malloc(sizeof *r); pthread_t t; pthread_attr_t x;
		if (!r || socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, p)) { free(r); close(s); return -1; }
		*r = (struct releu){p[1], s}; s = p[0];
		pthread_attr_init(&x); pthread_attr_setdetachstate(&x, PTHREAD_CREATE_DETACHED); pthread_attr_setstacksize(&x, 256 * 1024);
		if (pthread_create(&t, &x, dtsAici ? releuDts : releu, r)) { close(p[0]); close(p[1]); close(r->catre); free(r); return -1; }
		fprintf(stderr, "[ecran] %s sound decoded here: this television has no decoder for it\n", dtsAici ? "DTS" : "MPEG");
	}
	fcntl(s, F_SETFL, O_NONBLOCK);
	if (dup3(s, fd, O_CLOEXEC) < 0) { close(s); return -1; }
	close(s);
	desch[d].ino = inod(fd); desch[d].legat = desch[d].scrie = 1; dec[k].pts = 0; dec[k].merge = 0;
	return 0;
}
static int deschide_dec(int k)
{
	leaga();		/* the clock and the size come back on it, also when nothing is drawn (tests) */
	int s = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0), loc = 0;
	if (s < 0) return -1;
	/* what was closed is not known: the oldest place is taken, first of those that only asked, so the one that writes now is never forgotten */
	pthread_mutex_lock(&zavor);
	for (int d = 1; d < 64; d++) if (desch[d].ino == 0 ? desch[loc].ino != 0 : desch[loc].ino && (desch[d].scrie != desch[loc].scrie ? !desch[d].scrie : (int)(desch[d].vechi - desch[loc].vechi) < 0)) loc = d;
	desch[loc].k = k; desch[loc].scrie = desch[loc].legat = 0; desch[loc].vechi = ++nrDesch; desch[loc].ino = inod(s);
	pthread_mutex_unlock(&zavor);
	return s;
}
/* requests of linux/dvb/video.h and audio.h, by number: they are the same on all receivers */
static int dec_ioctl(int d, int fd, unsigned long c, void *a)
{
	int nr = _IOC_NR(c), k = desch[d].k;
	if ((k == 0 && nr == 57) || (k == 1 && nr == 19)) {		/* VIDEO_GET_PTS, AUDIO_GET_PTS */
		long long p = dec[k].pts;
		if (p && dec[k].merge) p += (acum_ms() - dec[k].la) * 90;
		memcpy(a, &p, 8);
		return 0;
	}
	if (k == 0 && nr == 28) {		/* VIDEO_GET_EVENT: struct video_event, 20 bytes (24 with a 64 bit time) */
		int v[6] = {0}, z = _IOC_SIZE(c) > 20 ? 4 : 2, e = evenimente;
		if (!e) { errno = EAGAIN; return -1; }
		if (e & 1) { v[0] = 1; v[z] = marime.w; v[z + 1] = marime.h; v[z + 2] = marime.aspect; evenimente = e & ~1; }
		else if (e & 2) { v[0] = 2; v[z] = marime.fps; evenimente = e & ~2; }
		else { v[0] = 16; v[z] = marime.progresiv; evenimente = 0; }
		memcpy(a, v, _IOC_SIZE(c) < sizeof v ? _IOC_SIZE(c) : sizeof v);
		return 0;
	}
	if (k == 0 && nr == 55) { int v[3] = {marime.w, marime.h, marime.aspect}; memcpy(a, v, sizeof v); return marime.w ? 0 : -1; }		/* VIDEO_GET_SIZE */
	if (k == 0 && nr == 56) { memcpy(a, &marime.fps, 4); return marime.fps ? 0 : -1; }		/* VIDEO_GET_FRAME_RATE */
	if (_IOC_DIR(c) & _IOC_READ) { errno = EOPNOTSUPP; return -1; }
	if ((k == 0 && nr == 36) || (k == 1 && nr == 8)) {
		/* VIDEO_SET_STREAMTYPE, AUDIO_SET_BYPASS_MODE. Refused: Enigma2 tells the person which codec it is (servicemp3.cpp, evUser+11) */
		int x = codec(k, (int)(long)a);
		if ((!(stie[k] >> x & 1) || !x) && !(k == 1 && x == 1 && are_mpg())) { fprintf(stderr, "[ecran] this television does not decode %s type %d\n", k ? "sound" : "picture", (int)(long)a); if (stie[k] != -1 && !k) { errno = EINVAL; return -1; } }
		/* another track of a film: the decoder was emptied, and connected again, before its new kind was known */
		if (desch[d].scrie && codec(k, dec[k].fel) != x) desch[d].legat = 0;
		dec[k].fel = (int)(long)a;
	}
	/* VIDEO_CLEAR_BUFFER, AUDIO_CLEAR_BUFFER: the next packets begin anew. Asked by who does not write (the old channel, a tool): nothing of the running one is lost */
	if ((k == 0 && nr == 34) || (k == 1 && nr == 12)) { if (!desch[d].scrie) return 0; desch[d].legat = 0; }
	if ((k == 0 && (nr == 34 || nr == 22)) || (k == 1 && (nr == 12 || nr == 2))) if (!desch[d].legat && leaga_dec(d, fd)) return -1;
	/* AUDIO_SET_MIXER: 0 is the loudest, 63 silence; the voice that reads the subtitles lowers the channel with it */
	trimite((struct mesaj){30, k, nr, k == 1 && nr == 14 && a ? *(int *)a : _IOC_SIZE(c) ? 0 : (int)(long)a}, -1);
	return 0;
}

static int al_nostru(const char *p, int fl, int *fd)
{
	if (!p || strncmp(p, "/dev/", 5)) return 0;
	if (!strcmp(p + 5, "fb0")) { *fd = deschide_fb(); return 1; }
	if (!strcmp(p + 5, "dvb/adapter0/video0")) { *fd = deschide_dec(0); return 1; }
	if (!strcmp(p + 5, "dvb/adapter0/audio0")) { *fd = deschide_dec(1); return 1; }
	if (!strcmp(p + 5, "input/event0")) { *fd = deschide_taste(fl); return 1; }
	return 0;
}
#define MOD(f) mode_t m = 0; if ((f) & (O_CREAT | O_TMPFILE)) { va_list v; va_start(v, f); m = va_arg(v, mode_t); va_end(v); }
int open(const char *p, int f, ...) { REAL(int, open, const char *, int, ...); int d; if (al_nostru(p, f, &d)) return d; MOD(f); return real_open(p, f, m); }
int open64(const char *p, int f, ...) { REAL(int, open64, const char *, int, ...); int d; if (al_nostru(p, f, &d)) return d; MOD(f); return real_open64(p, f, m); }
int __open_2(const char *p, int f) { return open(p, f); }
int __open64_2(const char *p, int f) { return open64(p, f); }

static int fb_ioctl(unsigned long c, void *a)
{
	switch (c) {
	case FBIOGET_VSCREENINFO: memcpy(a, &var, sizeof var); return 0;
	case FBIOGET_FSCREENINFO: memcpy(a, &fix, sizeof fix); return 0;
	case FBIOPUT_VSCREENINFO: {
		struct fb_var_screeninfo *v = a;
		/* one page: each finished drawing is copied whole, so a second page would only be more memory */
		if (v->xres > LAT || v->yres > INALT || v->bits_per_pixel != 32 || v->yres_virtual > v->yres) { errno = EINVAL; return -1; }
		if (v->xres != var.xres || v->yres != var.yres) mod(v->xres, v->yres);
		memcpy(a, &var, sizeof var);
		return 0; }
	case FBIOPUTCMAP: case FBIOGETCMAP: case FBIOBLANK: return 0;
	case FBIOPAN_DISPLAY: gata(); return 0;
	}
	if ((c >> 8 & 0xff) == 'F' || c < 0x100)
		switch (c & 0xff) {
		case 0x20: case 0x21: return 0;		/* FBIO_WAITFORVSYNC, FBIO_SET_MANUAL_BLIT */
		case 0x22: gata(); return 0;		/* FBIO_BLIT */
		}
	errno = ENOTTY;
	return -1;
}

static int taste_ioctl(unsigned long c, void *a)
{
	unsigned n = _IOC_SIZE(c), nr = _IOC_NR(c);
	if (_IOC_TYPE(c) != 'E') { errno = ENOTTY; return -1; }
	if (nr == 0x06) { static const char nume[] = "dreambox advanced remote control (native)"; memset(a, 0, n); strncpy(a, nume, n - 1); return strlen(nume) + 1; }
	if (nr == 0x02) { memset(a, 0, n); return 0; }
	if (nr >= 0x20 && nr < 0x40) {
		unsigned char *b = a; memset(b, 0, n);
		if (nr == 0x20) b[0] = 1 << EV_SYN | 1 << EV_KEY;
		/* no letters and no space: a device with them would be taken for a keyboard */
		else if (nr == 0x20 + EV_KEY) for (unsigned k = 1; k < 0x1e0 && k / 8 < n; k++) if ((k < 0x100 || k >= 0x160) && (k < 16 || k > 57 || k == KEY_ENTER)) b[k / 8] |= 1 << k % 8;
		return n;
	}
	if (nr == 0x03) { if (_IOC_DIR(c) & _IOC_READ) { unsigned r[2] = {500, 100}; memcpy(a, r, n < 8 ? n : 8); } return 0; }
	if (nr == 0x90) return 0;		/* EVIOCGRAB */
	if (nr == 0x01) { int v = EV_VERSION; memcpy(a, &v, 4); return 0; }
	memset(a, 0, _IOC_DIR(c) & _IOC_READ ? n : 0);
	return 0;
}

static int al_nostru_ioctl(int fd, unsigned long c, void *a, int *r)
{
	if (fd < 0) return 0;
	unsigned t = _IOC_TYPE(c);
	if (t != 'F' && t != 'E' && t != 'o' && c >= 0x100) return 0;
	ino_t i = inod(fd);
	if (t == 'o') { int d = gaseste(i); if (d >= 0) { *r = dec_ioctl(d, fd, c, a); return 1; } return 0; }
	if (i && i == fbino) { *r = fb_ioctl(c, a); return 1; }
	for (int k = 0; k < 8; k++) if (i && intrari[k].ino == i) { *r = taste_ioctl(c, a); return 1; }
	return 0;
}
#define ARG va_list v; va_start(v, c); void *a = va_arg(v, void *); va_end(v); int r; if (al_nostru_ioctl(fd, c, a, &r)) return r
int ioctl(int fd, unsigned long c, ...) { REAL(int, ioctl, int, unsigned long, ...); ARG; return real_ioctl(fd, c, a); }
int __ioctl_time64(int fd, unsigned long c, ...) { REAL(int, __ioctl_time64, int, unsigned long, ...); ARG; return real___ioctl_time64(fd, c, a); }
/* the events of the picture (its size) come as POLLPRI from a driver; a local socket has nothing like it */
int poll(struct pollfd *f, nfds_t n, int ms)
{
	REAL(int, poll, struct pollfd *, nfds_t, int);
	int ale = -1;
	if (evenimente) for (nfds_t i = 0; i < n; i++) if (f[i].events & POLLPRI) { int d = gaseste(inod(f[i].fd)); if (d >= 0 && desch[d].k == 0) ale = i; }
	int r = real_poll(f, n, ale >= 0 ? 0 : ms);
	if (ale >= 0 && r >= 0) { r += !f[ale].revents; f[ale].revents |= POLLPRI; }
	return r;
}
/* After another sound track is chosen in a film, input-selector of gstreamer begins its stream with a segment whose "position" is the present one, and both the sink and
 * servicemp3.cpp take (start - position) for a difference of the times: the position told by Enigma2 jumped ahead by as much as had been played (12 s -> 31 s, 25.12).
 * A segment begins at its start: so it is told here, until the image has it in its own code. GstSegment on 32 bits: format at 24, start at 48, position at 72. */
void *gst_event_new_segment(const void *seg)
{
	REAL(void *, gst_event_new_segment, const void *);
	unsigned char s[256]; uint64_t inceput, pozitie; int32_t format;
	memcpy(s, seg, 88 + 4 * sizeof(void *)); memcpy(&format, s + 24, 4); memcpy(&inceput, s + 48, 8); memcpy(&pozitie, s + 72, 8);
	if (format != 3 || pozitie == inceput) return real_gst_event_new_segment(seg);
	memcpy(s + 72, &inceput, 8);
	return real_gst_event_new_segment(s);
}
