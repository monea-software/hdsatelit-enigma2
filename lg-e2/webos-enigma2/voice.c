/* aplay of HD Satelit E2 on webOS: there is no sound card here, so what Enigma2 says (the voice that reads the subtitles, the screen reader; Components/HdsSunetVoce.py)
 * goes to the page, which plays it over the channel (web/app.js, voice()).
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 * Takes S16_LE samples of one or two channels from its input as a sound card would: at their own speed, at most --buffer-time ahead of what is heard. Enigma2 counts on this:
 * it takes back from the pipe what was not read yet.
 * To the bridge (abstract socket HDS_VOICE): rate, channels (two numbers of 32 bits), then the samples. */
#include <errno.h>
#include <poll.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }

int main(int argc, char **argv)
{
	int32_t head[2] = {48000, 1}; double ahead = .2, begun = 0, sent = 0; const char *name = getenv("HDS_VOICE");
	for (int i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "-r") && i + 1 < argc) head[0] = atoi(argv[++i]);
		else if (!strcmp(argv[i], "-c") && i + 1 < argc) head[1] = atoi(argv[++i]);
		else if (!strncmp(argv[i], "--buffer-time=", 14)) ahead = atof(argv[i] + 14) / 1e6;
	}
	struct sockaddr_un a = {.sun_family = AF_UNIX}; int s = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
	if (!name || strlen(name) > sizeof a.sun_path - 2 || head[0] < 8000 || head[0] > 192000 || head[1] < 1 || head[1] > 2) return 1;
	strcpy(a.sun_path + 1, name);
	if (connect(s, (struct sockaddr *)&a, offsetof(struct sockaddr_un, sun_path) + 1 + strlen(name)) || write(s, head, sizeof head) != sizeof head) return 1;
	double speed = head[0] * 2.0 * head[1]; char b[7680]; size_t have = 0, piece = (size_t)(speed / 50) & ~3u;		/* 20 ms */
	if (piece > sizeof b) piece = sizeof b;
	for (;;) {
		struct pollfd p[2] = {{0, POLLIN, 0}, {s, 0, 0}};
		if (poll(p, 2, -1) < 0 && errno != EINTR) return 1;
		if (p[1].revents) return 1;		/* the page is gone */
		if (!p[0].revents) continue;
		ssize_t n = read(0, b + have, piece - have);
		if (n < 0) { if (errno == EINTR || errno == EAGAIN) continue; return 1; }
		if (!n) break;
		have += n;
		if (have < piece) { struct pollfd more = {0, POLLIN, 0}; if (poll(&more, 1, 20) > 0) continue; have &= ~(size_t)(2 * head[1] - 1); if (!have) continue; }
		double t = now(), played = t - begun;
		if (!begun || played > sent) { begun = t; sent = 0; played = 0; }		/* the first, or nothing came for a while: the card has run dry */
		if (send(s, b, have, MSG_NOSIGNAL) != (ssize_t)have) return 1;
		sent += have / speed; have = 0;
		if (sent - played > ahead) usleep((sent - played - ahead) * 1e6);
	}
	double rest = begun ? sent - (now() - begun) : 0;		/* a card is closed after its last sound was heard */
	if (rest > 0 && rest < 2) usleep(rest * 1e6);
	return 0;
}
