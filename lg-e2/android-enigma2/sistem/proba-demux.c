/* proba-demux.c (TNR2512A): what Enigma2 asks from a driver to play a recording or a channel of the network, in its order (lib/dvb/decoder.cpp, demux.cpp, dvb.cpp), without Enigma2:
 * video0 and audio0 with the demultiplexer as their source, filters for the decoder, sections and teletext, and a file written in dvr0 as fast as it is taken.
 * SPDX-License-Identifier: GPL-2.0-only
 *   LD_PRELOAD=tuner.so:ecran.so HDS_DEMUX=1 HDS_ECRAN=NAME proba-demux FILE.ts SECONDS VPID STREAMTYPE APID BYPASS TXTPID      (proba-demux.sh) */
#include <errno.h>
#include <fcntl.h>
#include <linux/dvb/audio.h>
#include <linux/dvb/dmx.h>
#include <linux/dvb/video.h>
#include <poll.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

#define SURSA _IOW('o', 49, int)
static double t0;
static double acum(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9 - t0; }
static volatile long scrisi; static volatile int gata; static const char *fisier;

static void ok(const char *ce, int r) { printf("%s %s%s%s\n", r < 0 ? "WRONG" : "   ok", ce, r < 0 ? ": " : "", r < 0 ? strerror(errno) : ""); fflush(stdout); }

static void *scrie(void *u)
{
	int d = *(int *)u, f = open(fisier, O_RDONLY); static char b[188 * 1024]; ssize_t n;
	while (!gata && (n = read(f, b, sizeof b)) > 0) for (ssize_t k = 0; k < n && !gata; ) { ssize_t r = write(d, b + k, n - k); if (r <= 0) { if (errno == EINTR || errno == EAGAIN) { usleep(1000); continue; } perror("dvr"); return NULL; } k += r; scrisi += r; }
	return NULL;
}

static int filtru(int pid, int iesire, int tip)
{
	int d = open("/dev/dvb/adapter0/demux0", O_RDWR | O_CLOEXEC);
	struct dmx_pes_filter_params p = {.pid = pid, .input = DMX_IN_FRONTEND, .output = iesire, .pes_type = tip};
	if (d < 0 || ioctl(d, DMX_SET_PES_FILTER, &p) < 0 || ioctl(d, DMX_START) < 0) { perror("filter"); return -1; }
	return d;
}

static int sectiuni(int pid, int tabel)
{
	int d = open("/dev/dvb/adapter0/demux0", O_RDWR | O_CLOEXEC | O_NONBLOCK);
	struct dmx_sct_filter_params p = {.pid = pid, .flags = DMX_CHECK_CRC | DMX_IMMEDIATE_START};
	p.filter.filter[0] = tabel; p.filter.mask[0] = 0xFF;
	if (d < 0 || ioctl(d, DMX_SET_FILTER, &p) < 0) { perror("sections"); return -1; }
	return d;
}

int main(int n, char **a)
{
	if (n < 8) return 2;
	sleep(1);		/* the television begins to listen */
	t0 = acum(); fisier = a[1];
	int sec = atoi(a[2]), vp = atoi(a[3]), vt = atoi(a[4]), ap = atoi(a[5]), at = atoi(a[6]), tx = atoi(a[7]);
	ok("the adapter is there", access("/dev/dvb/adapter0", F_OK) || access("/dev/dvb/adapter0/demux0", R_OK) ? -1 : 0);
	int s = DMX_IN_DVR, d = open("/dev/dvb/adapter0/demux0", O_RDWR); s = 16;		/* DMX_SOURCE_DVR0 */
	ok("the demultiplexer takes the dvr as its source", ioctl(d, SURSA, &s)); close(d);
	int v = open("/dev/dvb/adapter0/video0", O_RDWR | O_CLOEXEC), x = open("/dev/dvb/adapter0/audio0", O_RDWR | O_CLOEXEC);
	ok("video0 from the demultiplexer", ioctl(v, VIDEO_SELECT_SOURCE, VIDEO_SOURCE_DEMUX));
	ok("audio0 from the demultiplexer", ioctl(x, AUDIO_SELECT_SOURCE, AUDIO_SOURCE_DEMUX));
	ok("the kind of the picture", ioctl(v, VIDEO_SET_STREAMTYPE, vt));
	int fv = filtru(vp, DMX_OUT_DECODER, DMX_PES_VIDEO0);
	ioctl(v, VIDEO_FREEZE); ok("VIDEO_PLAY", ioctl(v, VIDEO_PLAY)); ioctl(v, VIDEO_CONTINUE);
	ok("the kind of the sound", ioctl(x, AUDIO_SET_BYPASS_MODE, at));
	int fa = filtru(ap, DMX_OUT_DECODER, DMX_PES_AUDIO0);
	ok("AUDIO_PLAY", ioctl(x, AUDIO_PLAY));
	struct pollfd q[4] = {{sectiuni(0, 0), POLLIN, 0}, {sectiuni(0x12, 0x4E), POLLIN, 0}, {filtru(tx, DMX_OUT_TAP, DMX_PES_OTHER), POLLIN, 0}, {sectiuni(0x11, 0x42), POLLIN, 0}};
	long nr[4] = {0}; static char b[65536];
	d = open("/dev/dvb/adapter0/dvr0", O_WRONLY | O_CLOEXEC); ok("dvr0", d);
	pthread_t t; pthread_create(&t, NULL, scrie, &d);
	double inceput = acum(), pauza = sec / 2.0; int stins = 0; long atunci = 0; long long p0 = 0, p1 = 0, p2 = 0;
	while (acum() - inceput < sec) {
		poll(q, 4, 100);
		for (int k = 0; k < 4; k++) if (q[k].revents & POLLIN) { ssize_t r = read(q[k].fd, b, sizeof b); if (r > 0) nr[k] += k == 2 ? r : 1; }
		double e = acum() - inceput;
		if (!p0 && e > pauza - 4) ioctl(v, VIDEO_GET_PTS, &p0);
		if (!stins && e > pauza) { ioctl(v, VIDEO_GET_PTS, &p1); ioctl(x, AUDIO_PAUSE); ioctl(v, VIDEO_FREEZE); stins = 1; atunci = scrisi; }
		if (stins == 1 && e > pauza + 4) { ioctl(v, VIDEO_GET_PTS, &p2); atunci = scrisi - atunci; ioctl(x, AUDIO_CONTINUE); ioctl(v, VIDEO_CONTINUE); stins = 2; }
	}
	long long p3 = 0; ioctl(v, VIDEO_GET_PTS, &p3);
	double mers = (p1 - p0) / 90000.0, dupa = (p3 - p2) / 90000.0;
	printf("PAT %ld, now/next %ld, teletext %ld bytes, SDT %ld; written %.1f MB\n", nr[0], nr[1], nr[2], nr[3], scrisi / 1e6);
	ok("sections and teletext come beside the picture", nr[0] > 5 && nr[1] > 0 && nr[2] > 1000 ? 0 : -1);
	printf("clock: %.2f s in the 4 s before the pause, %.2f s in the 4 s of the pause (%.1f MB written meanwhile), %.2f s in the %.1f s after it\n", mers, (p2 - p1) / 90000.0, atunci / 1e6, dupa, sec - pauza - 4);
	errno = ERANGE;
	ok("it plays at the speed of the channel, not of the file", mers > 3.6 && mers < 4.4 ? 0 : -1);
	ok("in the pause nothing runs away", (p2 - p1) < 45000 && atunci < 12000000 ? 0 : -1);
	ok("after the pause it goes on", dupa > (sec - pauza - 4) * 0.85 ? 0 : -1);
	gata = 1; ioctl(v, VIDEO_STOP); ioctl(x, AUDIO_STOP); close(fv); close(fa); close(v); close(x); close(d);
	usleep(300000);
	printf("[canal] DONE\n");
	return 0;
}
