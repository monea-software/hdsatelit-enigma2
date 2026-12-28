/* bridge.c: the screen of Enigma2 in the page of the webOS application.
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * One static program, started by the service of the application before Enigma2. On one side it is the "application" of ecran.so (see
 * android-enigma2/sistem/ecran.c for the messages): the abstract sockets NAME (picture and keys), NAME.es (the packets of the decoder) and NAME.redare (the plugin).
 * On the other side it is a WebSocket on 127.0.0.1 for the page. It takes no decision: the lines of the plugin go to the page as they are, the keys come back.
 * Only the changed rectangles of the picture leave, one update at a time: while the page still draws, the changes are gathered and go out together.
 *
 * To the page, binary, 32 bit words, little endian: 1 number rectangles 0 | x+y<<16 w+h<<16 words | data. The data is a run (0x80000000+n pixel) or n pixels as they
 * are; a pixel is R G B A with the colours already multiplied by alpha, as a WebGL texture wants it.
 * To the page, text: "P line" from the plugin; "D k request argument" a request of Enigma2 for the decoder; "E k codec" a decoder stream opened, "E k -" closed.
 * "T number live first rate film" the packets of the decoder are ready to be played: the page opens http://127.0.0.1:PORT/es/number.ts, an ordinary transport stream made
 * here from them, without touching what is in them (film: Matroska); "T -" there is nothing to play any more; "X" the end of a film: nothing more comes.
 * From the page, text: "A number" drawn; "Q" all of it was played; "R" the player failed, another stream; "Y number" the television reads this film from its own address,
 * "N number" it could not, make the stream; "K code value" a key; "S line" a line for the plugin; "C k lo hi run" the clock; "Z w h aspect fps progressive" the size.
 * It ends when its standard input closes, so nothing stays behind the service. */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

#define W 1920
#define H 1080
#define BAND 24
static int screen = -1, plugin = -1, page = -1, resting, ready_;		/* ready_, for a page that comes later: 1 the session is there, 2 the interface was on the screen */
static int live = 1;		/* live: the channel comes at its own speed, so the player must not wait for more */
static uint32_t now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000u + t.tv_nsec / 1000000; }

/* ---- the page ---- */
static unsigned char *out;			/* one buffer for what waits to be sent: a socket that is full never stops the others */
static size_t outn, outp, outmax;
static void drop_page(void) { if (page >= 0) close(page); page = -1; outn = outp = 0; }
static unsigned char *room(size_t n)
{
	if (outp == outn) outp = outn = 0;
	if (outn + n > outmax) {
		if (outp) { memmove(out, out + outp, outn - outp); outn -= outp; outp = 0; }
		if (outn + n > outmax) { size_t m = outn + n + 65536; unsigned char *p = realloc(out, m); if (!p) exit(3); out = p; outmax = m; }
	}
	return out + outn;
}
static void flush_page(void)
{
	while (page >= 0 && outp < outn) {
		ssize_t r = send(page, out + outp, outn - outp, MSG_NOSIGNAL | MSG_DONTWAIT);
		if (r < 0) { if (errno == EINTR) continue; if (errno != EAGAIN) drop_page(); return; }
		outp += r;
	}
}
static int head(unsigned char *p, int op, size_t n)
{
	p[0] = 0x80 | op;
	if (n < 126) { p[1] = n; return 2; }
	if (n < 65536) { p[1] = 126; p[2] = n >> 8; p[3] = n; return 4; }
	p[1] = 127; memset(p + 2, 0, 4); p[6] = n >> 24; p[7] = n >> 16; p[8] = n >> 8; p[9] = n;
	return 10;
}
static void say(const char *fmt, ...)
{
	char b[8300]; va_list v; va_start(v, fmt); int n = vsnprintf(b, sizeof b, fmt, v); va_end(v);
	if (page < 0 || n <= 0 || n >= (int)sizeof b) return;
	unsigned char *p = room(n + 10); int h = head(p, 1, n);
	memcpy(p + h, b, n); outn += h + n; flush_page();
}

/* ---- the picture ---- */
static unsigned char *pixels;			/* the shared memory of ecran.so, or the picture of the demonstration */
static size_t bytes;
static uint32_t *shown;				/* what the page has */
static int flushed;		/* halves whose last packet is to be taken as it is */
static int full = 1, d0 = H, d1, waiting;		/* rows told as changed since the last update */
static uint32_t number, sent_at;
static uint32_t *enc; static size_t encmax;

static inline uint32_t colour(uint32_t p)
{
	uint32_t a = p >> 24;
	if (!a) return 0;
	if (a != 255) {
		uint32_t rb = (p & 0xff00ff) * a + 0x800080, g = (p >> 8 & 0xff) * a + 0x80;
		rb = (rb + (rb >> 8 & 0xff00ff)) >> 8 & 0xff00ff; g = (g + (g >> 8)) >> 8;
		return a << 24 | (rb & 0xff) << 16 | g << 8 | rb >> 16;
	}
	return (p & 0xff00ff00) | (p & 0xff) << 16 | (p >> 16 & 0xff);
}
static size_t encode(uint32_t *o, int x, int y, int w, int h)
{
	size_t n = 0, lit = 0;				/* lit: where the count of the open group of plain pixels is, +1 */
	uint32_t last = 0, run = 0;
#define PUT() do { if (run >= 6) { uint32_t c = colour(last); lit = 0; o[n++] = 0x80000000u | run; o[n++] = c; } else if (run) { \
		uint32_t c = colour(last); if (!lit) { lit = ++n; o[lit - 1] = 0; } o[lit - 1] += run; while (run--) o[n++] = c; } run = 0; } while (0)
	for (int j = y; j < y + h; j++) {
		const uint32_t *s = (const uint32_t *)pixels + j * W + x;
		uint32_t *k = shown + j * W + x;
		for (int i = 0; i < w; i++) {
			uint32_t p = s[i]; k[i] = p;
			if (run && p == last) { run++; continue; }
			PUT(); last = p; run = 1;
		}
	}
	PUT();
	return n;
}
static void update(void)
{
	if (page < 0 || waiting || !pixels || (!full && d0 >= d1)) return;
	int y0 = full ? 0 : d0, y1 = full ? H : d1, n = 0, x0 = 0, x1 = 0, from = 0, open_ = 0;
	struct { int x, y, w, h; } r[H / BAND + 2];
	uint32_t t = now();
	d0 = H; d1 = 0;
	if (full) { r[n].x = 0; r[n].y = 0; r[n].w = W; r[n++].h = H; full = 0; }
	else for (int y = y0; y < y1 + BAND; y += BAND) {
		int a = W, b = 0, e = y + BAND < y1 ? y + BAND : y1;
		for (int j = y; j < e; j++) {
			const uint64_t *s = (const uint64_t *)((uint32_t *)pixels + j * W), *k = (const uint64_t *)(shown + j * W);
			if (!memcmp(s, k, W * 4)) continue;
			int l = 0, m = W / 2;
			while (l < a / 2 && s[l] == k[l]) l++;
			while (m > b / 2 && s[m - 1] == k[m - 1]) m--;
			if (l * 2 < a) a = l * 2;
			if (m * 2 > b) b = m * 2;
		}
		/* neighbouring bands of about the same width are one rectangle */
		if (open_ && (a >= b || abs(a - x0) + abs(b - x1) > 320)) { r[n].x = x0; r[n].y = from; r[n].w = x1 - x0; r[n++].h = y - from; open_ = 0; }
		if (a < b) { if (!open_) { open_ = 1; from = y; x0 = a; x1 = b; } else { if (a < x0) x0 = a; if (b > x1) x1 = b; } }
	}
	if (open_) { r[n].x = x0; r[n].y = from; r[n].w = x1 - x0; r[n++].h = y1 - from; }
	if (!n) return;
	size_t need = 4; for (int i = 0; i < n; i++) need += 3 + 2 * (size_t)(r[i].w * r[i].h) + 2;
	if (need > encmax) { uint32_t *p = realloc(enc, need * 4); if (!p) exit(3); enc = p; encmax = need; }
	size_t m = 4; enc[0] = 1; enc[1] = ++number; enc[2] = n; enc[3] = now();
	for (int i = 0; i < n; i++) {
		enc[m] = r[i].x | r[i].y << 16; enc[m + 1] = r[i].w | r[i].h << 16;
		size_t k = encode(enc + m + 3, r[i].x, r[i].y, r[i].w, r[i].h);
		enc[m + 2] = k; m += 3 + k;
	}
	enc[3] = now() - t;
	unsigned char *p = room(m * 4 + 10); int h = head(p, 2, m * 4);
	memcpy(p + h, enc, m * 4); outn += h + m * 4;
	waiting = 1; sent_at = now(); flush_page();
}
static void changed(int a, int b) { if (a < 0) a = 0; if (b > H) b = H; if (a < d0) d0 = a; if (b > d1) d1 = b; }

/* ---- Enigma2 ---- */
static void tell(int op, int a, int b, int c, int d, int e)
{
	int32_t v[8] = {op, a, b, c, d, e};
	if (screen >= 0) (void)!send(screen, v, sizeof v, MSG_NOSIGNAL);
}
static int listen_on(const char *id, const char *suffix)
{
	int s = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
	struct sockaddr_un a = {.sun_family = AF_UNIX};
	int n = snprintf(a.sun_path + 1, sizeof a.sun_path - 1, "%s%s", id, suffix);
	if (s < 0 || bind(s, (struct sockaddr *)&a, offsetof(struct sockaddr_un, sun_path) + 1 + n) || listen(s, 6)) { perror("listen"); exit(2); }
	return s;
}
static int from_screen(void)
{
	int32_t v[8]; struct iovec vec = {v, 32}; char aux[CMSG_SPACE(sizeof(int))];
	struct msghdr m = {.msg_iov = &vec, .msg_iovlen = 1, .msg_control = aux, .msg_controllen = sizeof aux};
	if (recvmsg(screen, &m, MSG_WAITALL | MSG_CMSG_CLOEXEC) != 32) return -1;
	int fd = -1; struct cmsghdr *a = CMSG_FIRSTHDR(&m);
	if (a && a->cmsg_level == SOL_SOCKET && a->cmsg_type == SCM_RIGHTS) memcpy(&fd, CMSG_DATA(a), sizeof fd);
	if (v[0] == 1 && fd >= 0) {
		struct stat st;
		if (pixels) munmap(pixels, bytes);
		pixels = NULL;
		/* Enigma2 opens a small screen first and asks for its own size when the skin is read: only the last one is shown */
		if (v[1] == W && v[2] == H && v[3] == W * 4 && !fstat(fd, &st) && st.st_size >= W * H * 4) {
			bytes = W * H * 4; pixels = mmap(NULL, bytes, PROT_READ, MAP_SHARED, fd, 0);
			if (pixels == MAP_FAILED) pixels = NULL;
			full = 1;
		}
		close(fd); say("O %d %d", v[1], v[2]);
	} else if (fd >= 0) close(fd);
	if (v[0] == 2) changed(v[2], v[3]);
	if (v[0] == 30) {
		/* the sinks of GStreamer ask for a flush when the film has ended: VIDEO_FLUSH 82, AUDIO_FLUSH 71 */
		if (v[2] == (v[1] ? 71 : 82)) flushed |= 1 << (v[1] & 1);
		say("D %d %d %d", v[1], v[2], v[3]);
	}
	return 0;
}
/* ---- the voice of Enigma2 (voice.c): samples that the page plays over the channel ---- */
static int voice = -1;
static struct { int32_t head[2]; int have; unsigned char odd[4]; int left; } said;
static void from_voice(void)
{
	unsigned char b[8 + 3 + 7680]; ssize_t r;
	if (said.have < 8) {
		r = recv(voice, (char *)said.head + said.have, 8 - said.have, 0);
		if (r <= 0) { close(voice); voice = -1; return; }
		if ((said.have += r) == 8) say("V %d %d", said.head[0], said.head[1]);
		return;
	}
	memcpy(b + 8, said.odd, said.left);
	r = recv(voice, b + 8 + said.left, 7680, 0);
	if (r <= 0) { close(voice); voice = -1; say("V 0 0"); return; }
	int n = r + said.left, whole = n & ~3;
	said.left = n - whole; memcpy(said.odd, b + 8 + whole, said.left);
	if (page < 0 || !whole || outn - outp > 4 << 20) return;
	memcpy(b, "HDSV", 4); memcpy(b + 4, &whole, 4);
	unsigned char *p = room(whole + 18); int h = head(p, 2, whole + 8);
	memcpy(p + h, b, whole + 8); outn += h + whole + 8; flush_page();
}
static void from_plugin(void)
{
	static char line[8192]; static size_t n; char b[2048];
	int l = recv(plugin, b, sizeof b, 0);
	if (l <= 0) { close(plugin); plugin = -1; n = 0; return; }
	for (int i = 0; i < l; i++) {
		if (b[i] != '\n') { if (n < sizeof line - 1) line[n++] = b[i]; continue; }
		line[n] = 0; n = 0;
		if (!strncmp(line, "KIND ", 5)) live = line[5] == 'l';
		if (!strcmp(line, "SESSION") && !ready_) ready_ = 1;
		if (!strncmp(line, "INTERFACE", 9) || !strncmp(line, "FRONT", 5)) ready_ = 2;
		say("P %s", line);
	}
}

/* ---- the demonstration: a menu drawn here, for measuring the way to the page without Enigma2 ---- */
static int demo, sel;
static void demo_draw(void)
{
	uint32_t *o = (uint32_t *)pixels;
	for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) {
		int in = x > 160 && x < 1100 && y > 120 && y < 960, row = (y - 140) / 80;
		uint32_t c = 0;
		if (in) {
			c = 0xd8000000u | (uint32_t)(12 + y / 60) << 16 | (uint32_t)(28 + y / 40) << 8 | (60 + y / 16);
			if (y > 140 && row == sel && y < 940) c = 0xff1f6fd0;
			if (y > 140 && (y - 140) % 80 > 24 && (y - 140) % 80 < 56 && x > 200 && x < 200 + 40 * 16 && ((x * 7 + (y / 4) * 13 + row * 31) % 11) < 5) c = 0xffffffffu;
		}
		o[y * W + x] = c;
	}
	changed(0, H);
}

/* ---- the packets of the decoder, for the player of the television ----
 * ecran.so gives the PES packets of the picture and of the sound, each on a connection of its own (ecran.c, message 40). The television plays by itself a transport
 * stream, with its own decoder and its own clock; so the packets are put back in one, in the order of their times. */
enum { VIDEO, AUDIO };
struct pes { struct pes *next; int n; int64_t when, shown; uint32_t at; unsigned char d[]; };
static struct { int fd, codec, was; unsigned char *b; size_t n, max, seen; struct pes *first, **last; size_t queued; int64_t when; uint32_t opened, stale; unsigned char cc; } es[2] = {{.fd = -1}, {.fd = -1}};
static int player = -1, number_ts, told, keyed, over;		/* the connection of the player; which stream it is */
static unsigned char *ts; static size_t tsn, tsp, tsmax;		/* what was made and how much of it has left */
static int64_t clock_ = -1, first_time = -1; static uint32_t opened_at, tables_at; static unsigned char cc[2];
static uint32_t crc(const unsigned char *p, int n) { uint32_t c = ~0u; while (n--) { c ^= (uint32_t)*p++ << 24; for (int i = 0; i < 8; i++) c = c << 1 ^ (c >> 31 ? 0x04c11db7 : 0); } return c; }
static int type_of(int k)
{
	static const unsigned char v[] = {0x1b, 0x1b, 0x24, 0x02, 0x10}, a[] = {0x03, 0x03, 0x03, 0x0f, 0x11, 0x81, 0x87, 0x80, 0x03, 0x82};
	return k ? a[es[k].was < 10 ? es[k].was : 0] : v[es[k].was < 5 ? es[k].was : 0];
}
static unsigned char *packet(void)
{
	if (tsn + 188 > tsmax) { size_t m = tsmax * 2 + (1 << 20); unsigned char *p = realloc(ts, m); if (!p) exit(3); ts = p; tsmax = m; }
	tsn += 188;
	return ts + tsn - 188;
}
static void table(int pid, unsigned char *count, const unsigned char *s, int n)
{
	unsigned char *p = packet(); uint32_t c = crc(s, n);
	memset(p, 0xff, 188);
	p[0] = 0x47; p[1] = 0x40 | pid >> 8; p[2] = pid; p[3] = 0x10 | (*count)++ % 16; p[4] = 0;
	memcpy(p + 5, s, n); p[5 + n] = c >> 24; p[6 + n] = c >> 16; p[7 + n] = c >> 8; p[8 + n] = c;
}
static void tables(void)
{
	static const unsigned char pat[] = {0, 0xb0, 13, 0, 1, 0xc1, 0, 0, 0, 1, 0xf0, 0};
	int v = es[VIDEO].was >= 0 && es[VIDEO].fd >= 0, a = es[AUDIO].was >= 0 && es[AUDIO].fd >= 0, n = 12;
	int pcm = a && es[AUDIO].was == 7;		/* the kind 0x80 is sound of a Blu-ray only when the programme says it is one */
	unsigned char m[40] = {2, 0xb0, 13 + 5 * (v + a) + 6 * pcm, 0, 1, 0xc1, 0, 0, 0xe1, v ? 0 : 1, 0xf0, 6 * pcm};
	if (pcm) { memcpy(m + n, "\5\4HDMV", 6); n += 6; }
	if (v) { m[n++] = type_of(VIDEO); m[n++] = 0xe1; m[n++] = 0; m[n++] = 0xf0; m[n++] = 0; }
	if (a) { m[n++] = type_of(AUDIO); m[n++] = 0xe1; m[n++] = 1; m[n++] = 0xf0; m[n++] = 0; }
	table(0, cc, pat, sizeof pat); table(0x1000, cc + 1, m, n); tables_at = now();
}
static void put_pes(int k, struct pes *q)
{
	int pid = 0x100 + k, at = 0, clocked = es[VIDEO].fd < 0 || k == VIDEO;
	if (now() - tables_at > 200 || !tsn) tables();
	while (at < q->n) {
		unsigned char *p = packet(); int left = q->n - at, head = 4;
		p[0] = 0x47; p[1] = (at ? 0 : 0x40) | pid >> 8; p[2] = pid; p[3] = 0x10 | es[k].cc++ % 16;
		if (!at && clocked) {		/* the clock runs a little before what is sent, and never back */
			int64_t c = q->when - 27000; if (c < 0) c = 0; if (c <= clock_ && clock_ - c < 90000) c = clock_ + 1; clock_ = c;
			p[3] |= 0x20; p[4] = 7; p[5] = 0x10; p[6] = c >> 25; p[7] = c >> 17; p[8] = c >> 9; p[9] = c >> 1; p[10] = (c & 1) << 7 | 0x7e; p[11] = 0; head = 12;
		}
		if (left < 188 - head) {		/* the last one is filled in its adaptation field */
			int fill = 188 - head - left;
			if (p[3] & 0x20) { p[4] += fill; memset(p + head, 0xff, fill); }
			else { p[3] |= 0x20; p[4] = fill - 1; if (fill > 1) { p[5] = 0; memset(p + 6, 0xff, fill - 2); } }
			head += fill;
		}
		memcpy(p + head, q->d + at, 188 - head); at += 188 - head;
	}
}
/* ---- MPEG-4 part 2 (the Xvid and DivX films) ----
 * The television has a decoder for it, but its player finds it only in the containers of films, not in a transport stream. So these packets go to it as Matroska, without
 * an index and without an end: header, tracks, then clusters with a block for each packet.
 * NOT SURE (28.12.2026, about 80 starts counted with captures): given like this, without a length, the sound and the clock go on but the picture is missing at random, in one start
 * out of three or more; the same with a Matroska made by ffmpeg. The same film as a file with a length always has its picture. Nothing that the page does brings it back. */
static int mkv;
static struct { unsigned char d[900]; int n; } vol;		/* what an MPEG-4 decoder must know before the first picture: it comes once, with the first packet of a film */
static int64_t cluster_at;
static int rate(void);
/* A film that the television reads by itself, from its own address ("Y number" of the page): the packets of Enigma2 are only counted here and thrown away at the pace of the
 * film, so that Enigma2 goes on as with any decoder: its position, the subtitles, a jump, the end. */
static int direct, told_rate;
static int64_t heard;		/* the clock of the page, -1 until it plays */
static void put(const void *b, size_t n)
{
	if (tsn + n > tsmax) { size_t m = tsmax * 2 + n + (1 << 20); unsigned char *p = realloc(ts, m); if (!p) exit(3); ts = p; tsmax = m; }
	memcpy(ts + tsn, b, n); tsn += n;
}
struct box { unsigned char d[2048]; int n; };		/* an element that holds others, made before its length is known */
static void ident(struct box *o, uint32_t id) { for (int i = 24; i >= 0; i -= 8) if (id >> i) o->d[o->n++] = id >> i; }
static void element(struct box *o, uint32_t id, const void *b, int n)
{
	ident(o, id); o->d[o->n++] = 0x40 | n >> 8; o->d[o->n++] = n;		/* two bytes of length are enough for everything here */
	memcpy(o->d + o->n, b, n); o->n += n;
}
static void number_(struct box *o, uint32_t id, uint32_t v) { unsigned char b[4] = {v >> 24, v >> 16, v >> 8, v}; element(o, id, b, 4); }
static void word(struct box *o, uint32_t id, const char *t) { element(o, id, t, strlen(t)); }
struct sound { int hz, channels, skip, frame, per; const char *name; unsigned char own[2]; int nown; };
/* one frame of sound: what it is, how long, how many samples */
static int sound_of(int codec, const unsigned char *d, int n, struct sound *o)
{
	static const int aac[] = {96000, 88200, 64000, 48000, 44100, 32000, 24000, 22050, 16000, 12000, 11025, 8000, 7350}, base[] = {44100, 48000, 32000};
	static const short l3[2][15] = {{0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320}, {0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160}},
		l2[] = {0, 32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384};
	static const unsigned char modes[] = {2, 1, 2, 3, 3, 4, 4, 5};
	memset(o, 0, sizeof *o); o->frame = n;
	if (codec == 7) {
		if (n < 22 || d[18] != 16) return 0;
		o->name = "A_PCM/INT/LIT"; o->channels = d[6]; o->hz = d[8] | d[9] << 8 | d[10] << 16; o->skip = 22; o->per = o->channels ? (n - 22) / 2 / o->channels : 0;
	} else if (codec == 3) {
		if (n < 7 || d[0] != 0xff || (d[1] & 0xf6) != 0xf0) return 0;
		int r = d[2] >> 2 & 15, object = (d[2] >> 6) + 1; if (r > 12) return 0;
		o->name = "A_AAC"; o->hz = aac[r]; o->channels = (d[2] & 1) << 2 | d[3] >> 6; o->skip = d[1] & 1 ? 7 : 9; o->frame = (d[3] & 3) << 11 | d[4] << 3 | d[5] >> 5; o->per = 1024;
		o->own[0] = object << 3 | r >> 1; o->own[1] = (r & 1) << 7 | o->channels << 3; o->nown = 2;
	} else if (codec == 5 || codec == 6) {
		if (n < 8 || d[0] != 0x0b || d[1] != 0x77) return 0;
		int e = d[5] >> 3 > 10, c = d[4] >> 6;
		o->name = e ? "A_EAC3" : "A_AC3"; o->hz = c == 0 ? 48000 : c == 1 ? 44100 : 32000; o->channels = modes[e ? d[4] >> 1 & 7 : d[6] >> 5]; o->per = 1536;
	} else if (codec == 1 || codec == 2) {
		if (n < 4 || d[0] != 0xff || (d[1] & 0xe0) != 0xe0) return 0;
		int v = d[1] >> 3 & 3, layer = 4 - (d[1] >> 1 & 3), b = d[2] >> 4, r = d[2] >> 2 & 3; if (v == 1 || layer < 2 || layer > 3 || b == 0 || b == 15 || r == 3) return 0;
		o->hz = base[r] >> (v == 3 ? 0 : v == 2 ? 1 : 2); o->channels = d[3] >> 6 == 3 ? 1 : 2; o->name = layer == 3 ? "A_MPEG/L3" : "A_MPEG/L2";
		int kb = v == 3 && layer == 2 ? l2[b] : l3[v != 3][b]; o->per = layer == 3 && v != 3 ? 576 : 1152; o->frame = o->per / 8 * kb * 1000 / o->hz + (d[2] >> 1 & 1);
	} else return 0;
	return o->hz > 0 && o->channels > 0 && o->frame > o->skip && o->frame <= n;
}
static int bits(const unsigned char *d, int n, int *at, int c) { int v = 0; while (c--) { v = v << 1 | (*at < n * 8 ? d[*at >> 3] >> (7 - (*at & 7)) & 1 : 0); ++*at; } return v; }
static int find(const unsigned char *d, int n, int low, int high) { for (int i = 0; i + 4 <= n; i++) if (!d[i] && !d[i + 1] && d[i + 2] == 1 && d[i + 3] >= low && d[i + 3] <= high) return i; return -1; }
static struct { int parts, bits; int64_t second, before, known, at; int any; } told_in;	/* the times written in the pictures: parts of a second, bits of a part; the last seconds; a picture with a time from GStreamer */
static void size_of(const unsigned char *d, int n, int *w, int *h)		/* ISO 14496-2, video_object_layer() */
{
	int i = find(d, n, 0x20, 0x2f), b = 0; *w = 640; *h = 480; told_in.parts = 0;
	if (i < 0) return;
	d += i + 4; n -= i + 4;
	bits(d, n, &b, 9); if (bits(d, n, &b, 1)) bits(d, n, &b, 7);
	if (bits(d, n, &b, 4) == 15) bits(d, n, &b, 16);
	if (bits(d, n, &b, 1)) { bits(d, n, &b, 3); if (bits(d, n, &b, 1)) for (int k = 0; k < 79; k++) bits(d, n, &b, 1); }
	if (bits(d, n, &b, 2)) return;
	bits(d, n, &b, 1); int r = bits(d, n, &b, 16), c = 1; bits(d, n, &b, 1);
	while (c < 16 && (r - 1) >> c) c++;
	told_in.parts = r; told_in.bits = c;
	if (bits(d, n, &b, 1)) bits(d, n, &b, c);
	bits(d, n, &b, 1); int x = bits(d, n, &b, 13); bits(d, n, &b, 1); int y = bits(d, n, &b, 13);
	if (x && y) { *w = x; *h = y; }
}
/* In an avi GStreamer knows the time of the whole pictures only, one every few seconds. Each picture says its own, against the last whole second (ISO 14496-2, 6.3.5):
 * counted from the last picture whose time was known. -1: not written. */
static int64_t written(const unsigned char *d, int n)
{
	int64_t first = -1; int w, h;
	if (!told_in.parts && vol.n) size_of(vol.d, vol.n, &w, &h);
	if (!told_in.parts) return -1;
	for (int i = 0; i + 8 < n; i++) {
		if (d[i] || d[i + 1] || d[i + 2] != 1) continue;
		const unsigned char *p = d + i + 4; int b = 0, left = n - i - 4;
		if (d[i + 3] == 0xb3) { int hour = bits(p, left, &b, 5), minute = bits(p, left, &b, 6); bits(p, left, &b, 1); told_in.second = hour * 3600 + minute * 60 + bits(p, left, &b, 6); }
		else if (d[i + 3] == 0xb6) {
			int kind = bits(p, left, &b, 2), more = 0; int64_t s;
			while (more < 60 && bits(p, left, &b, 1)) more++;
			bits(p, left, &b, 1); int part = bits(p, left, &b, told_in.bits);
			if (kind == 2) s = told_in.before + more; else { told_in.before = told_in.second; s = told_in.second += more; }
			if (first < 0) first = s * 90000 + (int64_t)part * 90000 / told_in.parts;
		}
		i += 3;
	}
	return first;
}
static int64_t time_of(const unsigned char *d, int n, int64_t given)		/* given: -1 when GStreamer did not know */
{
	int64_t w = written(d, n), t;
	if (w < 0 || !told_in.any) { if (w >= 0 && given >= 0) { told_in.any = 1; told_in.known = given; told_in.at = w; } return given; }
	t = told_in.known + w - told_in.at;
	if (given < 0) return t;
	if (llabs(given - t) < 45000) return t;		/* the time of a whole picture in an avi is its place in the file: up to a few pictures away */
	told_in.known = given; told_in.at = w;
	return given;
}
static void film_header(const struct pes *a)
{
	struct box e = {.n = 0}, i = {.n = 0}, t = {.n = 0}, one = {.n = 0}, in = {.n = 0}, all = {.n = 0}; int w, h, r = rate();
	struct sound s;
	number_(&e, 0x4286, 1); number_(&e, 0x42f7, 1); number_(&e, 0x42f2, 4); number_(&e, 0x42f3, 8); word(&e, 0x4282, "matroska"); number_(&e, 0x4287, 4); number_(&e, 0x4285, 2);
	element(&all, 0x1a45dfa3, e.d, e.n); ident(&all, 0x18538067); memcpy(all.d + all.n, "\1\377\377\377\377\377\377\377", 8); all.n += 8;
	number_(&i, 0x2ad7b1, 1000000); word(&i, 0x4d80, "HD Satelit"); word(&i, 0x5741, "HD Satelit"); element(&all, 0x1549a966, i.d, i.n);
	size_of(vol.d, vol.n, &w, &h);
	number_(&one, 0xd7, 1); number_(&one, 0x73c5, 1); number_(&one, 0x83, 1); number_(&one, 0x9c, 0); word(&one, 0x86, "V_MPEG4/ISO/ASP"); element(&one, 0x63a2, vol.d, vol.n);
	if (r) number_(&one, 0x23e383, 1000000000000ll / r);
	number_(&in, 0xb0, w); number_(&in, 0xba, h); element(&one, 0xe0, in.d, in.n); element(&t, 0xae, one.d, one.n);
	if (a && sound_of(es[AUDIO].was, a->d + 9 + a->d[8], a->n - 9 - a->d[8], &s)) {
		union { float f; uint32_t u; } hz = {.f = s.hz};
		one.n = in.n = 0; number_(&one, 0xd7, 2); number_(&one, 0x73c5, 2); number_(&one, 0x83, 2); number_(&one, 0x9c, 0); word(&one, 0x86, s.name); if (s.nown) element(&one, 0x63a2, s.own, s.nown);
		number_(&in, 0xb5, hz.u); number_(&in, 0x9f, s.channels); if (es[AUDIO].was == 7) number_(&in, 0x6264, 16);
		element(&one, 0xe1, in.d, in.n); element(&t, 0xae, one.d, one.n);
	}
	element(&all, 0x1654ae6b, t.d, t.n); put(all.d, all.n); cluster_at = -1;
	fprintf(stderr, "[film] MPEG-4 %dx%d, %s\n", w, h, a ? s.name ? s.name : "sound of another kind" : "no sound");
}
static void block(int track, int64_t ms, int key, const unsigned char *d, int n)
{
	if (cluster_at < 0 || ms - cluster_at > 4000 || ms - cluster_at < -4000 || (key && track == 1 && ms > cluster_at)) {
		unsigned char c[] = {0x1f, 0x43, 0xb6, 0x75, 1, 255, 255, 255, 255, 255, 255, 255, 0xe7, 0x84, ms >> 24, ms >> 16, ms >> 8, ms};
		put(c, sizeof c); cluster_at = ms;
	}
	int t = ms - cluster_at, l = n + 4;
	unsigned char b[] = {0xa3, 0x10 | l >> 24, l >> 16, l >> 8, l, 0x80 | track, t >> 8, t, key ? 0x80 : 0};
	put(b, sizeof b); put(d, n);
}
static void put_film(int k, struct pes *q)
{
	const unsigned char *d = q->d + 9 + q->d[8]; int n = q->n - 9 - q->d[8]; int64_t ms = (q->shown - first_time) / 90;
	if (ms < 0) ms = 0;
	if (k == VIDEO) {
		int i = find(d, n, 0xb6, 0xb6), layer = find(d, n, 0x20, 0x2f), group = find(d, n, 0xb3, 0xb3);
		/* what describes the film is in the header of the tracks: where an encoder repeats it before each whole picture it is left out, as other makers of Matroska do */
		if (layer >= 0 && i > layer) { int from = group > layer && group < i ? group : i; d += from; n -= from; i -= from; }
		block(1, ms, i >= 0 && i + 4 < n && !(d[i + 4] >> 6), d, n); return;
	}
	struct sound s; double at = ms;
	while (n > 0 && sound_of(es[AUDIO].was, d, n, &s)) { block(2, (int64_t)at, 1, d + s.skip, s.frame - s.skip); d += s.frame; n -= s.frame; at += 1000.0 * s.per / s.hz; }
}
static void drop(int k)
{
	while (es[k].first) { struct pes *q = es[k].first; es[k].first = q->next; free(q); }
	es[k].last = &es[k].first; es[k].queued = 0; es[k].n = es[k].seen = 0;
}
static void drop_player(void) { if (player >= 0) { close(player); fprintf(stderr, "[player] closed after %u kB\n", (unsigned)(tsp >> 10)); } player = -1; }
static void fresh(void)		/* a jump, another channel: the player starts again with a new stream */
{
	drop_player(); tsn = tsp = 0; told = keyed = over = direct = 0; heard = clock_ = first_time = -1; number_ts++; opened_at = now();
}
static int64_t stamp(const unsigned char *p) { return (int64_t)(p[0] >> 1 & 7) << 30 | p[1] << 22 | (p[2] & 254) << 14 | p[3] << 7 | p[4] >> 1; }
static unsigned golomb(const unsigned char *d, int n, int *bit)
{
	int zeros = 0; unsigned v = 0;
	while (*bit < n * 8 && !(d[*bit >> 3] >> (7 - (*bit & 7)) & 1)) { zeros++; ++*bit; }
	++*bit;
	for (int i = 0; i < zeros && *bit < n * 8; i++, ++*bit) v = v << 1 | (d[*bit >> 3] >> (7 - (*bit & 7)) & 1);
	return (1u << (zeros & 31)) - 1 + v;
}
/* May the player begin with this packet? 2: it has the headers of the stream and a picture that needs no other one; 1: the headers, but the picture is not
 * known to be whole (GStreamer puts them in front of any picture after a jump); 0: no headers */
static int find(const unsigned char *d, int n, int low, int high);
static int64_t time_of(const unsigned char *d, int n, int64_t given);
static int starts4(const unsigned char *d, int n)
{
	int picture = find(d, n, 0xb6, 0xb6), layer = find(d, n, 0x20, 0x2f), from = find(d, n, 0xb0, 0xb0);
	if (from < 0) from = find(d, n, 0, 0x1f);
	if (from < 0 || from > layer) from = layer;
	if (layer >= 0 && (picture < 0 ? n : picture) - from <= (int)sizeof vol.d && (picture < 0 || picture > layer)) { vol.n = (picture < 0 ? n : picture) - from; memcpy(vol.d, d + from, vol.n); }
	return picture >= 0 && picture + 4 < n && !(d[picture + 4] >> 6) && vol.n ? 2 : 0;
}
static int starts(const unsigned char *d, int n)
{
	int headers = 0, codec = es[VIDEO].codec;
	if (codec == 4) return starts4(d, n);
	for (int i = 0; i + 6 < n; i++) {
		if (d[i + 2] > 1) { i += 2; continue; }
		if (d[i] || d[i + 1] || d[i + 2] != 1) continue;
		int c = d[i + 3], type = codec == 2 ? c >> 1 & 63 : c & 31;
		if (codec == 3) { if (c == 0xb3) return 2; }
		else if (codec == 2) {
			if (type >= 32 && type <= 34) headers = 1;
			else if (type < 32) return headers ? type >= 16 && type <= 23 ? 2 : 1 : 0;
		}
		else if (type == 7) headers = 1;
		else if (type == 5) return headers ? 2 : 0;
		else if (type == 1) { int bit = 0; golomb(d + i + 4, n - i - 4, &bit); return headers ? golomb(d + i + 4, n - i - 4, &bit) % 5 == 2 ? 2 : 1 : 0; }
		i += 3;
	}
	return headers;
}
static void queue(int k, const unsigned char *p, int n, int64_t t, int64_t shown)
{
	struct pes *q = malloc(sizeof *q + n); if (!q) exit(3);
	q->next = NULL; q->n = n; q->when = t; q->shown = shown; q->at = now(); memcpy(q->d, p, n);
	if (!es[k].last) es[k].last = &es[k].first;
	*es[k].last = q; es[k].last = &q->next; es[k].queued += n;
}
/* Sound that the television cannot decode and GStreamer has (FLAC, Opus, Vorbis ...) comes as samples, with 22 bytes of header (ecran.c, releu). In a transport stream
 * the television takes them as on a Blu-ray: frames of 5 ms, 48000 a second, big endian, one or two channels as two and 5.1 with the bass at the end. */
static struct { int16_t s[8 * 1024], last[6]; int n, hz, ch; double at; int64_t pts, made; } pcm;		/* last: the end of the packet before, number -1 of this one */
static void samples(const unsigned char *d, int n, int64_t t)
{
	if (n < 22) return;
	int ch = d[6], hz = d[8] | d[9] << 8 | d[10] << 16, out_ = ch > 2 ? 6 : 2, total = (n - 22) / 2 / (ch ? ch : 1);
	if (ch < 1 || ch > 6 || (ch > 2 && ch < 6) || hz < 8000 || hz > 192000 || d[18] != 16) { static int said; if (!said++) fprintf(stderr, "[sound] samples of %d channels, %d Hz, %d bits\n", ch, hz, d[18]); return; }
	int64_t due = pcm.pts + (pcm.made + pcm.n / out_) * 90 / 48;
	if (hz != pcm.hz || ch != pcm.ch || t - due > 4500 || due - t > 4500) { pcm.hz = hz; pcm.ch = ch; pcm.n = 0; pcm.at = 0; pcm.pts = t; pcm.made = 0; }
	const unsigned char *s = d + 22; double step = hz / 48000.0;
	static const unsigned char order[] = {0, 1, 2, 4, 5, 3};
#define SAMPLE(i, c) ((i) < 0 ? pcm.last[c] : (int16_t)(s[((i) * ch + (c)) * 2] | s[((i) * ch + (c)) * 2 + 1] << 8))
	while (pcm.at < total - 1 || (step == 1 && pcm.at < total)) {
		int i = pcm.at < 0 ? -1 : (int)pcm.at; double f = pcm.at - i;
		for (int c = 0; c < out_; c++) {
			int from = ch == 1 ? 0 : ch == 6 ? order[c] : c;
			int a = SAMPLE(i, from), b = step == 1 ? a : SAMPLE(i + 1, from);
			pcm.s[pcm.n++] = a + (b - a) * f;
		}
		pcm.at += step;
		if (pcm.n == 240 * out_) {
			unsigned char o[14 + 4 + 2 * 240 * 6]; int bytes = pcm.n * 2, l = 8 + 4 + bytes; int64_t p = pcm.pts + pcm.made * 90 / 48;
			unsigned char h[] = {0, 0, 1, 0xbd, l >> 8, l, 0x84, 0x80, 5, 0x21 | (p >> 29 & 14), p >> 22, 1 | (p >> 14 & 254), p >> 7, 1 | (p << 1 & 254), bytes >> 8, bytes, (out_ == 6 ? 9 : 3) << 4 | 1, 0x40};
			memcpy(o, h, 18); for (int x = 0; x < pcm.n; x++) { o[18 + 2 * x] = pcm.s[x] >> 8; o[19 + 2 * x] = pcm.s[x]; }
			queue(AUDIO, o, 18 + bytes, p, p); pcm.made += 240; pcm.n = 0;
		}
	}
	pcm.at -= total;
	if (total) for (int c = 0; c < ch; c++) pcm.last[c] = SAMPLE(total - 1, c);
}
static void got(int k, const unsigned char *p, int n)
{
	int64_t t = es[k].when;
	if (n < 9 || n < 9 + p[8]) return;
	if (p[7] & 0x80 && p[8] >= 5) t = p[7] & 0x40 && p[8] >= 10 ? stamp(p + 14) : stamp(p + 9);
	if (k == VIDEO && !keyed) {
		int s = starts(p + 9 + p[8], n - 9 - p[8]);
		if (s < 2 && !(s && now() - es[k].opened > 3000)) return;
		keyed = 1;
	}
	int64_t seen = p[7] & 0x80 && p[8] >= 5 ? stamp(p + 9) : -1;
	if (k == VIDEO && es[k].codec == 4) { int none = seen < 0; seen = time_of(p + 9 + p[8], n - 9 - p[8], seen); if (none && seen > t) t = seen; }
	es[k].when = t;
	if (k == AUDIO && es[k].codec == 7 && !(es[VIDEO].fd >= 0 && es[VIDEO].was == 4)) { samples(p + 9 + p[8], n - 9 - p[8], t); return; }
	queue(k, p, n, t, seen < 0 ? t : seen);
}
static int begins(const unsigned char *p, int k) { return !p[0] && !p[1] && p[2] == 1 && (k ? (p[3] & 0xe0) == 0xc0 || p[3] == 0xbd : (p[3] & 0xf0) == 0xe0); }
static void cut(int k)		/* whole packets out of what has arrived; the picture's have no length, so the next one shows where they end */
{
	unsigned char *b = es[k].b; size_t at = 0, n = es[k].n;
	for (;;) {
		while (at + 4 <= n && !begins(b + at, k)) { at++; es[k].seen = 0; }
		if (at + 9 > n) break;
		size_t l = b[at + 4] << 8 | b[at + 5];
		if (l) { l += 6; if (at + l > n) break; }
		else {
			size_t i = es[k].seen > 9 ? es[k].seen : 9;
			while (at + i + 4 <= n && !begins(b + at + i, k)) i++;
			if (at + i + 4 > n) { es[k].seen = i; break; }
			l = i;
		}
		got(k, b + at, l); at += l; es[k].seen = 0;
	}
	if (at) { memmove(b, b + at, n - at); es[k].n = n - at; }
}
static void last(int k)		/* nothing more comes on this half (the end of a film): what is left is its last packet */
{
	if (es[k].n > 9 && begins(es[k].b, k)) got(k, es[k].b, es[k].n);
	es[k].n = es[k].seen = 0; over |= 1 << k;
}
static void end_es(int k, int why)
{
	if (es[k].fd >= 0) close(es[k].fd);
	es[k].fd = -1;
	if (!why) drop(k);
	say("E %d -", k);
	if (es[0].fd < 0 && es[1].fd < 0) { fresh(); say("T -"); }
}
static void from_es(int k)
{
	if (es[k].n + 65536 > es[k].max) { size_t m = es[k].max * 2 + 262144; unsigned char *p = realloc(es[k].b, m); if (!p) exit(3); es[k].b = p; es[k].max = m; }
	ssize_t r = recv(es[k].fd, es[k].b + es[k].n, es[k].max - es[k].n, MSG_DONTWAIT);
	if (r < 0 && (errno == EAGAIN || errno == EINTR)) return;
	if (r <= 0) { end_es(k, 0); return; }
	es[k].n += r; cut(k);
}
static void open_es(int l)
{
	int s = accept4(l, NULL, NULL, SOCK_CLOEXEC); int32_t h[8]; struct timeval limit = {.tv_usec = 250000};
	if (s < 0) return;
	setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &limit, sizeof limit);
	if (recv(s, h, 32, MSG_WAITALL) != 32 || h[0] != 40 || (h[1] & ~1)) { close(s); return; }
	int k = h[1], had = es[k].fd >= 0, same = had && es[k].was == h[2]; uint32_t t = now();
	if (had) close(es[k].fd);
	drop(k); es[k].fd = s; es[k].codec = es[k].was = h[2]; es[k].when = 0; es[k].opened = t; es[k].stale = 0; over &= ~(1 << k);
	fcntl(s, F_SETFL, O_NONBLOCK);
	if (k == AUDIO) { pcm.hz = 0; if (h[2] == 9 && plugin >= 0) (void)!send(plugin, "SOUND 9\n", 8, MSG_NOSIGNAL); }		/* DTS: another track of the film, or the person is told */
	say("E %d %d", k, h[2]);
	if (k == VIDEO) memset(&told_in, 0, sizeof told_in);
	if (direct && k == AUDIO) return;		/* another sound of the film: the page chooses it in the file */
	if (!told) { if (k == VIDEO) keyed = 0; if (es[!k].fd < 0) opened_at = t; return; }		/* the other half of a stream that is only beginning */
	if (k == AUDIO && same && t - es[VIDEO].opened > 1000) return;		/* another sound of the same kind goes on in the same stream */
	fresh();
	/* at a jump each half is opened again, one after the other: what the other one still holds is from before */
	if (es[!k].fd >= 0) { drop(!k); es[!k].stale = t; over = 0; }
}
static int rate(void)		/* pictures in 1000 seconds, from the smallest distance between the times of the first ones */
{
	int64_t least = 90000, t[24]; int n = 0;
	for (struct pes *q = es[VIDEO].first; q && n < 24; q = q->next) t[n++] = q->shown;
	for (int i = 0; i < n; i++) for (int j = 0; j < i; j++) { int64_t d = t[i] > t[j] ? t[i] - t[j] : t[j] - t[i]; if (d > 700 && d < least) least = d; }
	static const int usual[] = {23976, 24000, 25000, 29970, 30000, 50000, 59940, 60000}; int r = 90000000 / least, best = 25000;
	if (n < 4) return 0;
	for (unsigned i = 0; i < sizeof usual / sizeof *usual; i++) if (abs(usual[i] - r) < abs(best - r)) best = usual[i];
	return best;
}
static void mix(void)
{
	uint32_t t = now();
	if (es[0].fd < 0 && es[1].fd < 0) return;
	if (direct) {
		for (int k = 0; k < 2 && heard >= 0; k++) while (es[k].first && es[k].first->when <= heard + 135000) {		/* 1.5 s, as much as a decoder holds */
			struct pes *q = es[k].first; es[k].first = q->next; if (!q->next) es[k].last = &es[k].first;
			es[k].queued -= q->n; free(q);
		}
		return;
	}
	while (tsn - tsp < 4 << 20) {
		struct pes *v = es[VIDEO].first, *a = es[AUDIO].first, *q; int k;
		if (!told) {
			/* the player reads once what is in the stream: it is told after both halves are there, or one of them is known to be alone */
			if (es[VIDEO].fd >= 0 ? !v : !a) return;
			/* at a jump GStreamer opens its two halves again up to three times in a few hundredths of a second: only the last ones count */
			for (int j = 0; j < 2; j++) if (es[j].fd >= 0 && t - es[j].opened < 100) return;
			if (v && !rate() && t - v->at < 400) return;
			for (int j = 0; j < 2; j++) if (es[j].fd >= 0 && es[j].stale) { if (t - es[j].stale < 400) return; es[j].stale = 0; }
			if ((es[VIDEO].fd < 0 || es[AUDIO].fd < 0) && t - opened_at < (es[VIDEO].fd < 0 ? 1200u : 500u)) return;
			told = 1; first_time = v ? v->when : a->when;
			while (v && es[AUDIO].first && es[AUDIO].first->when < first_time - 27000 && first_time - es[AUDIO].first->when < 900000) {		/* sound of before the first picture */
				struct pes *x = es[AUDIO].first; es[AUDIO].first = x->next; if (!x->next) es[AUDIO].last = &es[AUDIO].first; es[AUDIO].queued -= x->n; free(x);
			}
			a = es[AUDIO].first; mkv = v && es[VIDEO].was == 4;
			/* Matroska says at its beginning what sound it has: its first packet is waited for, or the film would stay without */
			if (mkv && !a && es[AUDIO].fd >= 0 && !(over >> AUDIO & 1) && t - v->at < 2000) { told = 0; return; }
			if (mkv) { first_time = v->shown; film_header(a); }
		told_rate = rate(); say("T %d %d %lld %d %d", number_ts, live, (long long)first_time, told_rate, mkv);
		}
		if (v && a) k = a->when < v->when ? AUDIO : VIDEO;
		else if (v || a) { k = v ? VIDEO : AUDIO; if (es[!k].fd >= 0 && t - (v ? v : a)->at < 150 && !(over >> !k & 1)) return; }
		else return;
		q = es[k].first; es[k].first = q->next; if (!q->next) es[k].last = &es[k].first;
		es[k].queued -= q->n; if (mkv) put_film(k, q); else put_pes(k, q);
		free(q);
	}
}
static void flush_player(void)
{
	while (player >= 0 && tsp < tsn) {
		ssize_t r = send(player, ts + tsp, tsn - tsp, MSG_NOSIGNAL | MSG_DONTWAIT);
		if (r < 0) { if (errno == EINTR) continue; if (errno != EAGAIN) drop_player(); break; }
		tsp += r;
	}
	/* the end of a film: the player plays what it has and tells the page */
	if (player >= 0 && over && tsp == tsn && (es[0].fd < 0 || over & 1) && (es[1].fd < 0 || over & 2) && !es[0].first && !es[1].first) drop_player();
	/* the beginning is kept for a while: a player may ask for it twice before it plays */
	if (tsp > 6 << 20) { memmove(ts, ts + tsp, tsn - tsp); tsn -= tsp; tsp = 0; }
}
static void new_player(int s, int n)
{
	static const char film[] = "HTTP/1.1 200 OK\r\nContent-Type: video/x-matroska\r\nAccess-Control-Allow-Origin: *\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n", ok[] = "HTTP/1.1 200 OK\r\nContent-Type: video/mp2t\r\nAccess-Control-Allow-Origin: *\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n", no[] = "HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n";
	fprintf(stderr, "[player] asks for %d, now %d, %u kB are ready\n", n, number_ts, (unsigned)(tsn >> 10));
	if (n != number_ts) { (void)!send(s, no, sizeof no - 1, MSG_NOSIGNAL); close(s); return; }
	drop_player(); (void)!send(s, mkv ? film : ok, (mkv ? sizeof film : sizeof ok) - 1, MSG_NOSIGNAL); player = s; tsp = 0; flush_player();
}

/* ---- the requests of the page ---- */
static void line_from_page(char *l)
{
	int a, b, c, d, e;
	if (l[0] == 'A') { waiting = 0; return; }
	if (sscanf(l, "K %d %d", &a, &b) == 2) {
		tell(10, a, b, 0, 0, 0);
		if (demo && b) { sel = (sel + (a == 103 ? 9 : 1)) % 10; demo_draw(); }
	}
	else if (l[0] == 'S' && plugin >= 0) { strcat(l, "\n"); (void)!send(plugin, l + 2, strlen(l + 2), MSG_NOSIGNAL); }
	else if (sscanf(l, "C %d %d %d %d", &a, &b, &c, &d) == 4) { tell(21, a, b, c, d, 0); if (direct && !a) { heard = (int64_t)c << 32 | (uint32_t)b; tsn = tsp = 0; } }
	else if (sscanf(l, "Y %d", &a) == 1) { if (a == number_ts && told) { direct = 1; heard = -1; drop_player(); } }		/* what is made of the stream stays until the file plays */
	else if (sscanf(l, "N %d", &a) == 1) { if (a == number_ts && direct && heard < 0) { direct = 0; fprintf(stderr, "[film] not by its address\n"); say("T %d %d %lld %d %d", number_ts, live, (long long)first_time, told_rate, mkv); } }
	else if (sscanf(l, "Z %d %d %d %d %d", &a, &b, &c, &d, &e) == 5) tell(22, a, b, c, d, e);
	else if (l[0] == 'F') { full = 1; waiting = 0; }
	else if (l[0] == 'R') { fresh(); drop(0); drop(1); }
	else if (l[0] == 'Q') { for (int k = 0; k < 2; k++) if (es[k].fd >= 0) (void)!send(es[k].fd, "", 1, MSG_NOSIGNAL | MSG_DONTWAIT); }
	else if (l[0] == 'L') { fprintf(stderr, "[page] %s\n", l + 2); }
}
static void from_page(void)
{
	static unsigned char b[65536]; static size_t n;
	ssize_t r = recv(page, b + n, sizeof b - n, 0);
	if (r <= 0) { drop_page(); n = 0; return; }
	n += r;
	for (;;) {			/* what comes from a browser is always masked and short here */
		if (n < 6) return;
		size_t l = b[1] & 127, h = 2;
		if (l == 126) { if (n < 8) return; l = b[2] << 8 | b[3]; h = 4; } else if (l == 127) { drop_page(); n = 0; return; }
		if (h + 4 + l > sizeof b) { drop_page(); n = 0; return; }
		if (n < h + 4 + l) return;
		unsigned char *m = b + h, *p = m + 4, keep = 0; int op = b[0] & 15;
		for (size_t i = 0; i < l; i++) p[i] ^= m[i & 3];
		if (op == 8) { drop_page(); n = 0; return; }
		if (op == 1) { static char t[65540]; memcpy(t, p, l); t[l] = 0; line_from_page(t); }
		(void)keep;
		n -= h + 4 + l; memmove(b, p + l, n);
	}
}
/* SHA-1 and base64, only for the answer that opens a WebSocket (RFC 6455) */
static void accept_key(const char *key, char *o)
{
	unsigned char m[128] = {0}; uint32_t h[5] = {0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476, 0xc3d2e1f0};
	int n = snprintf((char *)m, 100, "%s258EAFA5-E914-47DA-95CA-C5AB0DC85B11", key), blocks = n > 55 ? 2 : 1;
	m[n] = 0x80; m[blocks * 64 - 2] = n * 8 >> 8; m[blocks * 64 - 1] = n * 8;
	for (int k = 0; k < blocks; k++) {
		uint32_t w[80], a = h[0], b = h[1], c = h[2], d = h[3], e = h[4];
		for (int i = 0; i < 16; i++) { unsigned char *q = m + k * 64 + i * 4; w[i] = (uint32_t)q[0] << 24 | q[1] << 16 | q[2] << 8 | q[3]; }
#define ROL(x, s) ((x) << (s) | (x) >> (32 - (s)))
		for (int i = 16; i < 80; i++) { uint32_t x = w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16]; w[i] = ROL(x, 1); }
		for (int i = 0; i < 80; i++) {
			uint32_t f = i < 20 ? (b & c) | (~b & d) : i < 40 ? b ^ c ^ d : i < 60 ? (b & c) | (b & d) | (c & d) : b ^ c ^ d;
			uint32_t t = ROL(a, 5) + f + e + w[i] + (i < 20 ? 0x5a827999 : i < 40 ? 0x6ed9eba1 : i < 60 ? 0x8f1bbcdc : 0xca62c1d6);
			e = d; d = c; c = ROL(b, 30); b = a; a = t;
		}
		h[0] += a; h[1] += b; h[2] += c; h[3] += d; h[4] += e;
	}
	unsigned char s[21] = {0}; for (int i = 0; i < 20; i++) s[i] = h[i / 4] >> (24 - i % 4 * 8);
	static const char t[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
	for (int i = 0; i < 21; i += 3) { uint32_t v = s[i] << 16 | s[i + 1] << 8 | s[i + 2]; for (int j = 0; j < 4; j++) *o++ = t[v >> (18 - 6 * j) & 63]; }
	o[-1] = '='; *o = 0;
}
/* Nobody looks any more, but may come back in a few minutes ("rest" from the service): Enigma2 goes to standby, as a receiver, and what is only for a page is given back. */
static void rest(void)
{
	if (page >= 0 || resting) return;
	resting = 1; drop_player(); fresh();
	free(ts); ts = NULL; tsmax = 0; free(out); out = NULL; outmax = outn = outp = 0; free(shown); shown = NULL;
	if (plugin >= 0) (void)!send(plugin, "BACKGROUND 1\n", 13, MSG_NOSIGNAL);
	fprintf(stderr, "[bridge] resting\n");
}
static void from_web(int l)
{
	char b[4096], k[64] = "", a[40], *p; size_t n = 0; ssize_t r;
	int s = accept4(l, NULL, NULL, SOCK_CLOEXEC), one = 1;
	struct timeval limit = {.tv_sec = 1};
	if (s < 0) return;
	setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &limit, sizeof limit); setsockopt(s, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
	while (n < sizeof b - 1 && (r = recv(s, b + n, sizeof b - 1 - n, 0)) > 0) { n += r; b[n] = 0; if (strstr(b, "\r\n\r\n")) break; }
	b[n] = 0;
	for (p = b; (p = strchr(p, '\n')); ) if (!strncasecmp(++p, "Sec-WebSocket-Key:", 18)) sscanf(p + 18, " %60[^\r\n ]", k);
	int want; if (!*k && sscanf(b, "GET /es/%d.ts", &want) == 1) { new_player(s, want); return; }
	if (!*k) { close(s); return; }
	accept_key(k, a);
	n = snprintf(b, sizeof b, "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: %s\r\n\r\n", a);
	if (send(s, b, n, MSG_NOSIGNAL) != (ssize_t)n) { close(s); return; }
	n = 4 << 20; setsockopt(s, SOL_SOCKET, SO_SNDBUF, &n, sizeof(int));
	drop_page(); page = s; full = 1; waiting = 0;
	say("B %d", screen >= 0);
	if (!shown && !(shown = calloc(W * H, 4))) exit(3);
	if (ready_) say(ready_ > 1 ? "P INTERFACE 0" : "P SESSION");
	if (resting) { resting = 0; fprintf(stderr, "[bridge] a page came back\n"); if (plugin >= 0) (void)!send(plugin, "BACKGROUND 0\n", 13, MSG_NOSIGNAL); }
}

/* The folder of a session (RAM): the root that Enigma2 sees, made of links to the package. A shell needed 2.7 s for it on the television, a process for each command. */
static char *path_(const char *a, const char *b) { static char p[4][512]; static int i; i = (i + 1) & 3; snprintf(p[i], sizeof p[i], "%s/%s", a, b); return p[i]; }
static void folders(const char *root, const char *path)
{
	char p[1024]; int n = snprintf(p, sizeof p, "%s/%s", root, path);
	for (int i = strlen(root) + 1; i <= n && n < (int)sizeof p; i++) if (p[i] == '/' || !p[i]) { char c = p[i]; p[i] = 0; mkdir(p, 0700); p[i] = c; }
}
static void session(const char *dir, const char *home)
{
	static const char *const own[] = {"tmp", "run/hds-bara-pornire", "var/volatile/tmp", "var/volatile/log", "var/cache", "home/root/logs", "media/hdd/movie", "dev/input", "dev/shm", "dev/dvb/adapter0", "proc", "etc"},
		*const links[][2] = {{"../run", "var/run"}, {"volatile/tmp", "var/tmp"}, {"volatile/log", "var/log"}, {"/dev/null", "dev/input/event0"}, {"/dev/null", "dev/dvb/adapter0/video0"}, {"/dev/null", "dev/dvb/adapter0/audio0"}},
		*const system_[] = {"bin", "sbin", "usr", "lib", "var/lib"};
	char root[512], state[512], b[4096]; int bad = 0, n = 0; FILE *f; DIR *d; struct dirent *e;
	snprintf(root, sizeof root, "%s/root", home); snprintf(state, sizeof state, "%s/state", home);
	for (unsigned i = 0; i < sizeof own / sizeof *own; i++) folders(dir, own[i]);
	/* the paths of the installation, as the kernel tells them, are found in the root of the session too; without the second, settings written beside the real file were lost */
	folders(dir, home + 1); bad += !!symlink(root, path_(dir, root + 1)); bad += !!symlink(state, path_(dir, state + 1));
	for (unsigned i = 0; i < sizeof system_ / sizeof *system_; i++) bad += !!symlink(path_(root, system_[i]), path_(dir, system_[i]));
	for (unsigned i = 0; i < sizeof links / sizeof *links; i++) bad += !!symlink(links[i][0], path_(dir, links[i][1]));
	if ((d = opendir(path_(root, "etc")))) {
		while ((e = readdir(d))) if (e->d_name[0] != '.' && strcmp(e->d_name, "resolv.conf") && strcmp(e->d_name, "enigma2")) { char to[800], at[800]; snprintf(to, sizeof to, "%s/etc/%s", root, e->d_name); snprintf(at, sizeof at, "%s/etc/%s", dir, e->d_name); bad += !!symlink(to, at); n++; }
		closedir(d);
	}
	bad += !!symlink(path_(state, "enigma2"), path_(dir, "etc/enigma2"));
	if ((f = fopen(path_(dir, "proc/vmallocinfo"), "w"))) { fputs("0xf0000000-0xf2102000 34611200 application\n", f); fclose(f); }
	int in = open("/etc/resolv.conf", O_RDONLY | O_CLOEXEC), out = open(path_(dir, "etc/resolv.conf"), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600); ssize_t r;
	if (in >= 0 && out >= 0) while ((r = read(in, b, sizeof b)) > 0) if (write(out, b, r) != r) break;
	if (in >= 0) close(in);
	if (out >= 0) close(out);
	fprintf(stderr, "[bridge] the session is ready, %d links in etc, %d failed\n", n, bad);
}
int main(int argc, char **argv)
{
	if (argc < 2) { fprintf(stderr, "bridge NAME [demo | FOLDER HOME]\n"); return 1; }
	if (argc > 3) session(argv[2], argv[3]);
	signal(SIGPIPE, SIG_IGN);
	int ls[5] = {listen_on(argv[1], ""), listen_on(argv[1], ".es"), listen_on(argv[1], ".redare"), socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC, 0), listen_on(argv[1], ".voice")};
	struct sockaddr_in a = {.sin_family = AF_INET, .sin_addr.s_addr = htonl(INADDR_LOOPBACK)}; socklen_t al = sizeof a;
	if (bind(ls[3], (struct sockaddr *)&a, sizeof a) || listen(ls[3], 4) || getsockname(ls[3], (struct sockaddr *)&a, &al)) { perror("port"); return 2; }
	printf("PORT %d\n", ntohs(a.sin_port)); fflush(stdout);
	if (!(shown = calloc(W * H, 4))) return 3;
	demo = argc > 2 && !strcmp(argv[2], "demo");
	if (demo) { pixels = calloc(W * H, 4); demo_draw(); }
	for (;;) {
		struct pollfd f[] = {{0, POLLIN, 0}, {ls[0], POLLIN, 0}, {ls[1], POLLIN, 0}, {ls[2], POLLIN, 0}, {ls[3], POLLIN, 0}, {screen, POLLIN, 0}, {plugin, POLLIN, 0},
			{page, POLLIN | (outp < outn ? POLLOUT : 0), 0},
			{es[0].queued < 6 << 20 && tsn - tsp < 4 << 20 ? es[0].fd : -1, POLLIN, 0}, {es[1].queued < 2 << 20 && tsn - tsp < 4 << 20 ? es[1].fd : -1, POLLIN, 0}, {player, tsp < tsn ? POLLOUT : POLLIN, 0},
			{ls[4], POLLIN, 0}, {voice, POLLIN, 0}};
		if (poll(f, 13, es[0].first || es[1].first || (!told && (es[0].fd >= 0 || es[1].fd >= 0)) ? 40 : waiting ? 500 : -1) < 0) { if (errno == EINTR) continue; return 4; }
		if (f[0].revents) {
			char c[64]; if (read(0, c, sizeof c) > 0) { if (c[0] == 'r') rest(); continue; }
			/* the application is closed: Enigma2 writes its settings and ends by itself; it has a few seconds for this */
			if (plugin >= 0 && send(plugin, "QUIT\n", 5, MSG_NOSIGNAL) == 5) {
				struct pollfd q[2] = {{screen, 0, 0}, {plugin, 0, 0}}; uint32_t from = now(); char w[4096];
				while (now() - from < 6000) { q[0].events = q[1].events = POLLIN; if (poll(q, 2, 200) > 0 && ((q[0].revents && recv(screen, w, sizeof w, MSG_DONTWAIT) == 0) || (q[1].revents && recv(plugin, w, sizeof w, MSG_DONTWAIT) == 0))) break; }
				fprintf(stderr, "[bridge] Enigma2 ended in %u ms\n", now() - from);
			}
			return 0;
		}
		if (f[1].revents) { int s = accept4(ls[0], NULL, NULL, SOCK_CLOEXEC); if (s >= 0) { if (screen >= 0) close(screen); screen = s; tell(46, 14 | 16, 254, 0, 0, 0); say("B 1"); f[5].revents = 0; } }
		if (f[8].revents && es[0].fd == f[8].fd) from_es(0);
		if (f[9].revents && es[1].fd == f[9].fd) from_es(1);
		if (f[2].revents) open_es(ls[1]);
		if (f[12].revents && voice >= 0) from_voice();
		if (f[11].revents) { int s = accept4(ls[4], NULL, NULL, SOCK_CLOEXEC); if (s >= 0) { if (voice >= 0) close(voice); voice = s; memset(&said, 0, sizeof said); } }
		if (f[10].revents & (POLLIN | POLLHUP | POLLERR) && player == f[10].fd) { char c[512]; if (recv(player, c, sizeof c, MSG_DONTWAIT) <= 0) drop_player(); }
		if (flushed) { struct pollfd g[2] = {{es[0].fd, POLLIN, 0}, {es[1].fd, POLLIN, 0}}; poll(g, 2, 0); for (int k = 0; k < 2; k++) if (flushed >> k & 1 && (es[k].fd < 0 || !(g[k].revents & POLLIN))) { flushed &= ~(1 << k); if (es[k].fd >= 0) last(k); } }
		mix(); flush_player();
		if (f[3].revents) { int s = accept4(ls[2], NULL, NULL, SOCK_CLOEXEC); if (s >= 0) { if (plugin >= 0) close(plugin); plugin = s; f[6].revents = 0; } }
		if (f[4].revents) { from_web(ls[3]); f[7].revents = 0; }
		if (f[5].revents && screen >= 0) for (int i = 0; i < 64; i++) {
			if (from_screen()) { close(screen); screen = -1; say("B 0"); break; }
			struct pollfd g = {screen, POLLIN, 0}; if (poll(&g, 1, 0) <= 0) break;
		}
		if (f[6].revents && plugin >= 0) from_plugin();
		if (f[7].revents & POLLOUT) flush_page();
		if (f[7].revents & ~POLLOUT && page >= 0) from_page();
		if (waiting && now() - sent_at > 4000) waiting = 0;		/* a page that lost an answer is not left with an old picture */
		update();
	}
}
