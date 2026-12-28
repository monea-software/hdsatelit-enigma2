/* robinet.c (TNR2512A, 25.12.2026): the picture and the sound of a DVB channel, from the demultiplexer of Enigma2 to the decoder of the Android application.
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * On a receiver the driver takes the packets of the picture and of the sound (DMX_OUT_DECODER) and gives them to the chip. Here ../../tuner-retea/pc/dvbfals/dvbfals.c is the
 * demultiplexer and this file, in the place of its decodor.c, is that wire: out of the TS packets it makes PES packets with ONE whole picture or ONE frame of sound each,
 * as gstreamer's sinks write them, and writes them in the connection that ecran.so has made for video0 and audio0 at PLAY. Broadcasters do otherwise: several frames of
 * sound in a packet, a frame cut between two, a packet for each field, no length.
 * The writers are two threads. What the decoder has not taken yet stands in a queue; while it is long, a recording or a stream of the network is not read further
 * (dec_plin); a tuner cannot wait, so its oldest packets are thrown away.
 * Nothing about Enigma2 or Android is needed here: proba-robinet.c gives it a file and compares what comes out with ffmpeg (proba-robinet.py). */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include "decodor.h"

void jurnal(const char *fmt, ...) __attribute__((format(printf, 1, 2)));

enum { H264 = 1, HEVC, MPEG2 };		/* the numbers of ecran.c */
enum { MPA = 1, MP3, AAC, LATM, AC3, EAC3, PCM, DTS = 9 };
#define MULT 45000		/* half a second in the queue: from here on who can wait must wait (the application itself has 2 s more) */
#define PREA (12 << 20)		/* bytes: more is never kept */
#define ORE 64

struct pes { struct pes *urm; int n; int64_t pts; uint8_t d[]; };
static struct flux {
	int pid, codec, cc, inceput;		/* inceput: a packet has begun, what comes belongs to it */
	uint8_t antet[9 + 255]; int na;		/* its header, as far as it has come */
	uint8_t *b; int n, cap, cautat;		/* the stream itself, not given out yet; looked at up to cautat */
	struct { int la; int64_t pts; } ore[ORE]; int no;		/* the times that came with it, and from which byte on */
	int64_t urmPts;		/* the sound: the time of the next frame, when the stream does not say it; in 1/300 of a tick */
	int delimitat, felii, campuri;		/* the picture: it has delimiters; MPEG-2: a slice was seen, one field was seen */
	long date, taiate, pierdute;
	/* towards the decoder, under rz */
	struct pes *prim, *ult; int octeti, bucati, fd; unsigned gen; int64_t pana;		/* pana: the last time that has come */
	pthread_cond_t c; int fir;
} fl[2] = {{.pid = -1, .fd = -1, .c = PTHREAD_COND_INITIALIZER}, {.pid = -1, .fd = -1, .c = PTHREAD_COND_INITIALIZER}};
static pthread_mutex_t rz = PTHREAD_MUTEX_INITIALIZER;
static int activ, dmx = -1, ppid = -1;
static uint64_t pcr; static int64_t pcrLa;

static int64_t acum_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000LL + t.tv_nsec / 1000000; }

/* ---------------------------------------------------------------- the queue and its writers */

static void goleste(struct flux *f)
{
	for (struct pes *p; (p = f->prim); ) { f->prim = p->urm; free(p); }
	f->ult = NULL; f->octeti = f->bucati = 0; f->pana = -1;
}

static void *scriitor(void *u)
{
	struct flux *f = u;
	pthread_mutex_lock(&rz);
	for (;;) {
		while (!f->prim || f->fd < 0) pthread_cond_wait(&f->c, &rz);
		struct pes *p = f->prim;
		if (!(f->prim = p->urm)) f->ult = NULL;
		int fd = fcntl(f->fd, F_DUPFD_CLOEXEC, 0);		/* ours, so that Enigma2 may close its own at any moment */
		unsigned gen = f->gen;
		pthread_mutex_unlock(&rz);
		int rupt = 0;
		for (int k = 0; fd >= 0 && k < p->n && !rupt; ) {
			ssize_t r = write(fd, p->d + k, p->n - k);
			if (r > 0) { k += r; continue; }
			if (r < 0 && errno == EINTR) continue;
			if (r < 0 && errno == EAGAIN) {
				struct pollfd q = {fd, POLLOUT, 0};
				poll(&q, 1, 100);
				pthread_mutex_lock(&rz); rupt = gen != f->gen; pthread_mutex_unlock(&rz);		/* another channel, or a jump: this one is not wanted any more */
			} else rupt = 2;
		}
		if (fd >= 0) close(fd);
		pthread_mutex_lock(&rz);
		if (gen == f->gen) { f->octeti -= p->n; f->bucati--; if (rupt == 2) f->fd = -1; }
		free(p);
	}
	return NULL;
}

/* one picture or one frame: the first n bytes of the stream */
static void da(int k, int n, int64_t ora_)
{
	struct flux *f = &fl[k];
	int cu = ora_ >= 0, a = cu ? 14 : 9, l = n + a - 6;
	uint64_t pts = cu ? ora_ : 0;
	struct pes *p = n > 0 ? malloc(sizeof *p + a + n) : NULL;
	if (!p) return;
	uint8_t h[14] = {0, 0, 1, k ? 0xC0 : 0xE0, l > 65535 ? 0 : l >> 8, l > 65535 ? 0 : l, 0x80, cu ? 0x80 : 0, cu ? 5 : 0, 0x21 | (pts >> 29 & 14), pts >> 22, 1 | (pts >> 14 & 254), pts >> 7, 1 | (pts << 1 & 254)};
	memcpy(p->d, h, a); memcpy(p->d + a, f->b, n);
	p->n = a + n; p->urm = NULL;
	pthread_mutex_lock(&rz);
	p->pts = cu ? ora_ : f->pana;
	f->pana = p->pts;
	while (f->octeti > PREA && f->prim) { struct pes *v = f->prim; if (!(f->prim = v->urm)) f->ult = NULL; f->octeti -= v->n; f->bucati--; f->pierdute++; free(v); }
	if (f->ult) f->ult->urm = p; else f->prim = p;
	f->ult = p; f->octeti += p->n; f->bucati++;
	if (!f->fir) {
		pthread_t t; pthread_attr_t x; pthread_attr_init(&x); pthread_attr_setdetachstate(&x, PTHREAD_CREATE_DETACHED); pthread_attr_setstacksize(&x, 128 * 1024);
		f->fir = !pthread_create(&t, &x, scriitor, f);
	}
	pthread_cond_signal(&f->c);
	pthread_mutex_unlock(&rz);
	f->date++;
}

/* takes the first n bytes out; the times that stood in them now stand at the beginning, for what begins next */
static void scoate(struct flux *f, int n)
{
	memmove(f->b, f->b + n, f->n -= n);
	for (int i = 0; i < f->no; i++) f->ore[i].la = f->ore[i].la > n ? f->ore[i].la - n : 0;
	f->cautat = f->cautat > n ? f->cautat - n : 0;
}

/* the time of what begins at the first byte: the last one that has come up to there */
static int64_t ora(struct flux *f)
{
	int64_t p = -1; int i = 0, pana = f == &fl[0] ? 3 : 0;		/* the zero in front of a picture may have stood in the packet before */
	while (i < f->no && f->ore[i].la <= pana) p = f->ore[i++].pts;
	memmove(f->ore, f->ore + i, (f->no -= i) * sizeof f->ore[0]);
	return p;
}

/* ---------------------------------------------------------------- the picture */

/* gata: the packet of the broadcaster ends here */
static void taie_imaginea(struct flux *f, int gata)
{
	int k = f->cautat;
	for (; k + 4 <= f->n; k++) {
		const uint8_t *b = f->b + k;
		if (b[2] > 1) { k += 2; continue; }
		if (b[0] || b[1] || b[2] != 1) continue;
		int t = b[3], nou = 0;
		if (f->codec == H264) nou = (t & 0x1F) == 9;
		else if (f->codec == HEVC) nou = (t >> 1 & 0x3F) == 35;
		else if (f->codec == MPEG2) {
			if (t == 0xB5 && k + 7 > f->n) break;		/* the extension that says whether it is a field */
			if (t >= 1 && t <= 0xAF) f->felii = 1;
			else if (t == 0xB5 && b[4] >> 4 == 8 && (b[6] & 3) != 3) f->campuri++;
			else if (t == 0 || t == 0xB3 || t == 0xB8) {
				nou = f->felii && !(t == 0 && f->campuri == 1);		/* the second field belongs to the same picture */
				f->felii = 0;
				if (nou) f->campuri = 0;
			}
			if (f->campuri > 1) f->campuri = 2;
		}
		if (nou && f->codec != MPEG2) f->delimitat = 1;
		int z = k && !b[-1] && f->codec != MPEG2 ? k - 1 : k;		/* the zero in front of a delimiter goes with it */
		if (nou && z > 0) { int64_t p = ora(f); da(0, z, p); scoate(f, z); k -= z; }
		k += 3;
	}
	f->cautat = k < f->n ? k : f->n;
	/* a stream without delimiters: one picture in each packet, as the rules of DVB ask */
	if (gata && f->n && f->codec != MPEG2 && !f->delimitat) { int64_t p = ora(f); da(0, f->n, p); scoate(f, f->n); }
}

/* ---------------------------------------------------------------- the sound */

/* The frame at b: its length and how long it is heard (1/300 of a tick of 90 kHz); 0 = more bytes are needed, -1 = none begins here */
static int cadru(int codec, const uint8_t *b, int n, int64_t *cat)
{
	static const short L2[] = {0, 32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384}, L1[] = {0, 32, 64, 96, 128, 160, 192, 224, 256, 288, 320, 352, 384, 416, 448},
		L3[] = {0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320}, J1[] = {0, 32, 48, 56, 64, 80, 96, 112, 128, 144, 160, 176, 192, 224, 256}, J2[] = {0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160},
		D[] = {32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384, 448, 512, 576, 640};
	static const int HZ[] = {44100, 48000, 32000}, AH[] = {96000, 88200, 64000, 48000, 44100, 32000, 24000, 22050, 16000, 12000, 11025, 8000, 7350}, DH[] = {48000, 44100, 32000};
	int l, esant, hz;
	if (n < 7) return 0;
	switch (codec) {
	case MPA: case MP3: {
		int v = b[1] >> 3 & 3, s = 4 - (b[1] >> 1 & 3), r = b[2] >> 4, h = b[2] >> 2 & 3, plin = b[2] >> 1 & 1;
		if (b[0] != 0xFF || (b[1] & 0xE0) != 0xE0 || v == 1 || s == 4 || r == 0 || r == 15 || h == 3) return -1;
		hz = HZ[h] >> (v == 3 ? 0 : v == 2 ? 1 : 2);
		int k = (v == 3 ? s == 1 ? L1 : s == 2 ? L2 : L3 : s == 1 ? J1 : J2)[r] * 1000;
		esant = s == 1 ? 384 : s == 3 && v != 3 ? 576 : 1152;
		l = s == 1 ? (12 * k / hz + plin) * 4 : esant / 8 * k / hz + plin;
		break; }
	case AC3: case EAC3:
		if (b[0] != 0x0B || b[1] != 0x77) return -1;
		if (b[5] >> 3 <= 10) {
			int h = b[4] >> 6, r = (b[4] & 63) >> 1;
			if (h == 3 || r > 18) return -1;
			hz = DH[h] >> (b[5] >> 3 > 8 ? (b[5] >> 3) - 8 : 0); esant = 1536;
			l = 2 * (h == 0 ? 2 * D[r] : h == 2 ? 3 * D[r] : D[r] * 1000 * 96 / 44100 + (b[4] & 1));
		} else {
			int h = b[4] >> 6, x = b[4] >> 4 & 3;
			l = 2 * (((b[2] & 7) << 8 | b[3]) + 1);
			if (h == 3) { if (x == 3) return -1; hz = DH[x] / 2; esant = 1536; } else { hz = DH[h]; esant = x == 3 ? 1536 : 256 * (x + 1); }
			/* what follows may be the other channels of the same moment (a dependent stream): they are one frame */
			for (;;) {
				if (n < l + 3) return 0;
				if (b[l] != 0x0B || b[l + 1] != 0x77 || b[l + 2] >> 6 != 1) break;
				if (n < l + 4) return 0;
				l += 2 * (((b[l + 2] & 7) << 8 | b[l + 3]) + 1);
			}
		}
		break;
	case AAC:
		if (b[0] != 0xFF || (b[1] & 0xF6) != 0xF0 || (b[2] >> 2 & 15) > 12) return -1;
		l = (b[3] & 3) << 11 | b[4] << 3 | b[5] >> 5; hz = AH[b[2] >> 2 & 15]; esant = 1024 * ((b[6] & 3) + 1);
		if (l < 8) return -1;
		break;
	case LATM:
		if (b[0] != 0x56 || (b[1] & 0xE0) != 0xE0) return -1;
		*cat = -1;		/* how long it is stands deeper, in its configuration */
		l = ((b[1] & 31) << 8 | b[2]) + 3;
		return n < l ? 0 : l;
	default: return -1;
	}
	*cat = esant * 27000000LL / hz;
	return n < l ? 0 : l;
}

static void taie_sunetul(struct flux *f, int gata)
{
	if (f->codec < MPA || f->codec > EAC3) {		/* what is not known goes as it came */
		if (gata && f->n) { int64_t p = ora(f); da(1, f->n, p); scoate(f, f->n); }
		return;
	}
	while (f->n) {
		int64_t cat = 0, p, x; int l = cadru(f->codec, f->b, f->n, &cat);
		/* the same two bytes may stand inside a frame: until the first good one, another must follow it */
		if (l > 0 && !f->delimitat) {
			int64_t y; int u = f->n > l ? cadru(f->codec, f->b + l, f->n - l, &y) : 0;
			if (!u) return;
			if (u < 0) l = -1; else f->delimitat = 1;
		}
		if (!l) return;
		if (l < 0) { f->delimitat = 0; f->taiate++; scoate(f, 1); continue; }
		p = ora(f);
		x = p >= 0 ? p * 300 : f->urmPts;
		da(1, l, x < 0 ? -1 : x / 300 & 0x1FFFFFFFFLL);
		f->urmPts = x < 0 || cat < 0 ? -1 : x + cat;
		scoate(f, l);
	}
}

/* ---------------------------------------------------------------- from TS packets to the stream */

static void taie(int k, int gata) { if (k) taie_sunetul(&fl[1], gata); else taie_imaginea(&fl[0], gata); }

static void uita(struct flux *f)
{
	f->cc = -1; f->inceput = f->na = f->n = f->cautat = f->no = f->delimitat = f->felii = f->campuri = 0; f->urmPts = -1;
}

static void pune(struct flux *f, const uint8_t *d, int n)
{
	if (f->n + n > f->cap) {
		int c = f->cap ? f->cap * 2 : 1 << 17; uint8_t *b = c <= 1 << 24 ? realloc(f->b, c) : NULL;
		if (!b) { uita(f); return; }
		f->b = b; f->cap = c;
	}
	memcpy(f->b + f->n, d, n); f->n += n;
}

static void pachet(int k, const uint8_t *p)
{
	struct flux *f = &fl[k];
	int nou = p[1] >> 6 & 1, de = 4, cc = p[3] & 15;
	if (p[1] & 0x80 || p[3] & 0xC0 || !(p[3] & 0x10) || !f->codec) return;		/* broken, scrambled, without data; the kind of the stream is not known yet */
	if (p[3] & 0x20) de += 1 + p[4];
	if (de >= 188) return;
	if (f->cc >= 0 && cc == f->cc) return;		/* sent twice */
	if (f->cc >= 0 && cc != ((f->cc + 1) & 15)) {		/* something is missing: what is not whole is not given out */
		int d = f->delimitat; f->pierdute++; uita(f); f->delimitat = k ? 0 : d;
	}
	f->cc = cc;
	const uint8_t *d = p + de; int n = 188 - de;
	if (nou) {
		if (f->inceput) taie(k, 1);
		f->inceput = 1; f->na = 0;
	}
	if (!f->inceput) return;
	/* the header of the packet, which may be cut too */
	while (n && (f->na < 9 || f->na < 9 + f->antet[8])) {
		f->antet[f->na++] = *d++; n--;
		if (f->na == 3 && (f->antet[0] || f->antet[1] || f->antet[2] != 1)) { f->inceput = 0; return; }
		if (f->na >= 9 && f->na == 9 + f->antet[8] && f->antet[7] & 0x80 && f->antet[8] >= 5) {
			const uint8_t *h = f->antet + 9;
			if (f->no == ORE) memmove(f->ore, f->ore + 1, --f->no * sizeof f->ore[0]);
			f->ore[f->no].la = f->n;
			f->ore[f->no++].pts = (int64_t)(h[0] >> 1 & 7) << 30 | h[1] << 22 | (h[2] & 254) << 14 | h[3] << 7 | h[4] >> 1;
		}
	}
	if (n) { pune(f, d, n); taie(k, 0); }
}

/* ---------------------------------------------------------------- what dvbfals.c asks (decodor.h) */

void dec_pornire(void (*la_mesaj)(const char *), void (*la_ceas)(void)) { (void)la_mesaj; (void)la_ceas; activ = 1; for (int k = 0; k < 2; k++) uita(&fl[k]); }
int dec_activ(void) { return 0; }		/* video0 and audio0 are those of ecran.so */
int dec_robinet(void) { return activ; }
const char *dec_cale_stb(const char *p, char *b, int n) { (void)p; (void)b; (void)n; return NULL; }
void dec_scrie_stb(const char *n, const char *v) { (void)n; (void)v; }
void dec_video_tip(int t) { (void)t; }
void dec_audio_tip(int t) { (void)t; }
void dec_video(const char *s) { (void)s; }
void dec_audio(const char *s) { (void)s; }

void dec_piduri(int d, int vpid, int apid, int pp)
{
	int noi[2] = {vpid, apid};
	for (int k = 0; k < 2; k++) if (noi[k] != fl[k].pid || d != dmx) {
		struct flux *f = &fl[k];
		if (f->pid >= 0) jurnal("robinet: %s pid %d ends: %ld given out, %ld lost, %ld bytes skipped", k ? "sound" : "picture", f->pid, f->date, f->pierdute, f->taiate);
		uita(f);
		f->pid = noi[k]; f->date = f->pierdute = f->taiate = 0;
		pthread_mutex_lock(&rz); goleste(f); f->gen++; pthread_mutex_unlock(&rz);
		if (f->pid >= 0) jurnal("robinet: %s pid %d of demux%d, codec %d", k ? "sound" : "picture", f->pid, d, f->codec);
	}
	dmx = d; ppid = pp;
}

/* a request to video0 or audio0 that has succeeded; fd is Enigma2's */
void dec_cerere(int k, int fd, int nr, int arg)
{
	static const signed char v[][2] = {{0, MPEG2}, {6, MPEG2}, {1, H264}, {7, HEVC}, {22, HEVC}, {4, 4}, {-1, 0}},
		s[][2] = {{0, AC3}, {1, MPA}, {2, DTS}, {16, DTS}, {6, PCM}, {7, EAC3}, {0x22, EAC3}, {8, AAC}, {9, LATM}, {-1, 0}};
	struct flux *f = &fl[k];
	if (nr == (k ? 8 : 36)) {		/* AUDIO_SET_BYPASS_MODE, VIDEO_SET_STREAMTYPE */
		int c = 0;
		for (const signed char (*x)[2] = k ? s : v; (*x)[0] >= 0; x++) if ((*x)[0] == arg) c = (*x)[1];
		if (c != f->codec) { uita(f); f->codec = c; }
	} else if (nr == (k ? 2 : 22) || nr == (k ? 12 : 34)) {		/* PLAY, CLEAR_BUFFER: from here on the connection is this one */
		pthread_mutex_lock(&rz);
		if (nr == (k ? 12 : 34)) { goleste(f); f->gen++; }
		f->fd = fd;
		pthread_cond_signal(&f->c);
		pthread_mutex_unlock(&rz);
	}
}

void dec_inchis(int fd)
{
	pthread_mutex_lock(&rz);
	for (int k = 0; k < 2; k++) if (fl[k].fd == fd) { fl[k].fd = -1; fl[k].gen++; goleste(&fl[k]); }
	pthread_mutex_unlock(&rz);
}

void dec_pachet(int d, const uint8_t *p)
{
	if (d != dmx) return;
	int pid = (p[1] & 31) << 8 | p[2];
	if (pid == ppid && p[3] & 0x20 && p[4] >= 7 && p[5] & 0x10) { pcr = (uint64_t)p[6] << 25 | p[7] << 17 | p[8] << 9 | p[9] << 1 | p[10] >> 7; pcrLa = acum_ms(); }
	if (pid == fl[0].pid) pachet(0, p);
	if (pid == fl[1].pid) pachet(1, p);
}

void dec_goleste(void) { }

/* how much later a is than b, in ticks of 90 kHz */
static int64_t fata(int64_t a, int64_t b) { int64_t d = (a - b) & 0x1FFFFFFFFLL; return d >> 32 ? d - (1LL << 33) : d; }

/* The decoder has enough: who can wait (a file, the network) waits. They come mixed, and the decoder cannot go on with only one of them: what stands first in this queue is ~2 s
 * ahead of what is seen, so while the other stream has not come up to a second before it, more must be read. */
int dec_plin(void)
{
	int r = 0;
	pthread_mutex_lock(&rz);
	for (int k = 0; k < 2; k++) {
		struct flux *f = &fl[k], *g = &fl[!k];
		if (!f->prim) continue;
		int64_t in = f->pana >= 0 && f->prim->pts >= 0 ? fata(f->pana, f->prim->pts) : 0;
		int lipsa = g->pid >= 0 && (g->pana < 0 || (f->prim->pts >= 0 && fata(f->prim->pts, g->pana) > 90000 && fata(f->prim->pts, g->pana) < 900000));
		if (f->octeti > PREA / 2 || ((in > MULT || in < 0) && !lipsa)) r = 1;
	}
	pthread_mutex_unlock(&rz);
	return r;
}

int dec_stc(uint64_t *stc)
{
	if (!pcrLa) return -1;
	*stc = (pcr + (acum_ms() - pcrLa) * 90) & 0x1FFFFFFFFULL;
	return 0;
}
