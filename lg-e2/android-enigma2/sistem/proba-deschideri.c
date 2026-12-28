/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 * The test of the decoder in ecran.c: video0 opened by the sink that writes and, at the same time, by others that only ask (Enigma2 does it all the time: the
 * volume, the check of the first picture). Found on 25.12: only the last opening was known, so every picture was refused. This program is the application too.
 * Load ecran.so before it, with HDS_ECRAN = a name. Ends with "DECODER n of m". */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
static int bune, toate;
static void zi(int da, const char *ce) { toate++; bune += !!da; printf("%s  %s%s%s\n", da ? "OK" : "NO", ce, da ? "" : ": ", da ? "" : strerror(errno)); errno = 0; }
static int usa(const char *n, const char *z)
{
	struct sockaddr_un a = {.sun_family = AF_UNIX}; int s = socket(AF_UNIX, SOCK_STREAM, 0), l = snprintf(a.sun_path + 1, 100, "%s%s", n, z);
	return bind(s, (void *)&a, offsetof(struct sockaddr_un, sun_path) + 1 + l) || listen(s, 9) ? -1 : s;
}
static int vine(int s) { struct pollfd p = {s, POLLIN, 0}; return poll(&p, 1, 300) == 1 ? accept(s, NULL, NULL) : -1; }
#define PLAY 22
#define CLEAR 34
#define TYPE 36
int main(int c, char **v)
{
	(void)c; char b[64]; int m[8]; long long pts = -1;
	int e = usa(v[1], ""), es = usa(v[1], ".es"); zi(e >= 0 && es >= 0, "the application listens");
	int vol = open("/dev/dvb/adapter0/video0", O_RDWR), app = vine(e); zi(vol >= 0 && app >= 0, "the volume opens it first and keeps it");
	int a = open("/dev/dvb/adapter0/video0", O_RDWR | O_NONBLOCK), q = open("/dev/dvb/adapter0/video0", O_RDONLY | O_NONBLOCK); zi(a >= 0 && q >= 0, "the sink opens it, then one that asks");
	zi(!ioctl(a, _IO('o', TYPE), 1) && !ioctl(a, _IO('o', PLAY)), "the sink is understood after the other opening"); int f1 = vine(es);
	zi(f1 >= 0 && recv(f1, m, 32, MSG_WAITALL) == 32 && m[0] == 40 && m[1] == 0 && m[2] == 1, "a stream of H.264 begins");
	zi(!ioctl(q, _IOR('o', 57, long long), &pts) && pts == 0, "the other one asks for the time"); close(q);
	zi(write(a, "PACHET", 6) == 6 && read(f1, b, 64) == 6 && !memcmp(b, "PACHET", 6), "what the sink writes arrives");
	zi(!ioctl(vol, _IO('o', CLEAR)) && vine(es) < 0 && write(a, "INCA", 4) == 4 && read(f1, b, 64) == 4, "emptied by who does not write: the stream goes on");
	for (int i = 0; i < 200; i++) { q = open("/dev/dvb/adapter0/video0", O_RDONLY); ioctl(q, _IOR('o', 57, long long), &pts); close(q); }
	zi(!ioctl(a, _IO('o', 23)) && write(a, "TOT", 3) == 3 && read(f1, b, 64) == 3, "after 200 other openings the sink is still known");
	zi(!ioctl(a, _IO('o', CLEAR)), "a jump"); int f2 = vine(es); zi(f2 >= 0 && read(f1, b, 64) == 0, "a new stream, the old one closed");
	int s = open("/dev/dvb/adapter0/audio0", O_RDWR | O_NONBLOCK); zi(s >= 0 && !ioctl(s, _IO('o', 8), 11) && !ioctl(s, _IO('o', 2)), "the sound beside it"); int f3 = vine(es);
	zi(f3 >= 0 && recv(f3, m, 32, MSG_WAITALL) == 32 && m[1] == 1 && m[2] == 3, "a stream of AAC");
	int ce[8] = {46, 1 << 1, 1 << 3}; send(app, ce, 32, 0); usleep(100000);
	zi(ioctl(a, _IO('o', TYPE), 0) < 0, "MPEG-2 refused by a television without it"); errno = 0; zi(!ioctl(a, _IO('o', TYPE), 1), "H.264 still taken"); zi(!ioctl(s, _IO('o', 8), 0), "a sound is never refused here");
	int p = open("/dev/null", O_RDWR); zi(ioctl(p, _IO('o', PLAY)) < 0, "another file is not taken for the decoder"); printf("DECODER %d of %d\n", bune, toate); return bune != toate;
}
