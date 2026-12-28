/*
 * proba_dvr.c (TNR2512A, 25.12.2026) - what is written in dvr0 (a recording, a stream of the network, timeshift) must come out of demux0 whole, however the bytes are cut on the way.
 * Autor: Monea Software (moneasoftware.com) pentru HD Satelit (hdsatelit.com)
 *
 *   gcc -O2 -o proba_dvr proba_dvr.c && ./proba_dvr ./dvbfals.so          no receiver, no enigma2; under 5 seconds; ends with 0 when no packet is missing
 * The list of tuners comes from a file, as when the receiver is off. enigma2 writes blocks of whole packets, but a socket gives them back cut anywhere.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/dvb/dmx.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

#define PACHETE 20000
#define BUCATA 1000		/* not a multiple of 188 */
#define PID 100

static long venite, bune, ultimul = -1;		/* bune: whole ones, in their order */

static void citeste(int d, int ms)
{
	static uint8_t b[188 * 700];
	struct pollfd p = {d, POLLIN, 0};
	while (poll(&p, 1, ms) > 0) {
		ssize_t r = read(d, b, sizeof b);
		if (r <= 0) return;
		for (ssize_t o = 0; o + 188 <= r; o += 188) {
			long nr = b[o + 4] | b[o + 5] << 7 | b[o + 6] << 14;
			venite++;
			if (b[o] == 0x47 && nr > ultimul && nr < PACHETE) { bune++; ultimul = nr; }
		}
	}
}

int main(int n, char **a)
{
	if (n > 1) {
		char c[] = "/tmp/proba_dvr_XXXXXX";
		int f = mkstemp(c);
		dprintf(f, "{\"tunere\":[{\"slot\":0,\"tip\":\"DVB-S2\",\"fe_info\":{\"name\":\"proba\"},\"delsys\":[6],\"api\":[5,11]}]}\n");
		close(f);
		setenv("HDS_TUNER", "tcp:127.0.0.1:1", 1);
		setenv("HDS_TUNER_CACHE", c, 1);
		setenv("LD_PRELOAD", realpath(a[1], NULL), 1);
		execl("/proc/self/exe", a[0], (char *)NULL);
		return 2;
	}
	int d = open("/dev/dvb/adapter0/demux0", O_RDWR | O_NONBLOCK), w = open("/dev/dvb/adapter0/dvr0", O_WRONLY), s = 16;		/* DMX_SOURCE_DVR0 */
	unlink(getenv("HDS_TUNER_CACHE") ? getenv("HDS_TUNER_CACHE") : "");
	struct dmx_pes_filter_params p = {.pid = PID, .input = DMX_IN_FRONTEND, .output = DMX_OUT_TSDEMUX_TAP, .pes_type = DMX_PES_OTHER, .flags = 0};
	if (d < 0 || w < 0 || ioctl(d, _IOW('o', 49, int), &s) < 0 || ioctl(d, DMX_SET_BUFFER_SIZE, 1 << 20) < 0 || ioctl(d, DMX_SET_PES_FILTER, &p) < 0 || ioctl(d, DMX_START) < 0) {
		perror("demux0 / dvr0");
		return 2;
	}
	static uint8_t ts[PACHETE * 188];
	for (long i = 0; i < PACHETE; i++) {
		uint8_t *q = ts + i * 188;
		memset(q, 0x11, 188);
		q[0] = 0x47; q[1] = PID >> 8; q[2] = PID & 255; q[3] = 0x10 | (i & 15);
		q[4] = i & 127; q[5] = i >> 7 & 127; q[6] = i >> 14 & 127;
	}
	for (long k = 0; k < (long)sizeof ts; ) {
		ssize_t r = write(w, ts + k, sizeof ts - k < BUCATA ? sizeof ts - k : BUCATA);
		if (r < 0) { if (errno == EINTR || errno == EAGAIN) continue; perror("write"); return 2; }
		k += r;
		if (k / BUCATA % 50 == 0) citeste(d, 20);		/* never more than 50 KB on the way: who reads too slowly loses packets on a receiver too, that is not asked here */
	}
	citeste(d, 500);
	int bine = bune == PACHETE && venite == PACHETE;
	printf("%d packets written in dvr0, %ld came out of demux0 whole and in order: %s\n", PACHETE, bune, bine ? "ok" : "WRONG");
	return !bine;
}
