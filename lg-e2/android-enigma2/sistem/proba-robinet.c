/* proba-robinet.c (TNR2512A): gives a TS file to robinet.c, packet by packet, and writes what would go to the decoder in two files: proba-robinet.py compares them with ffmpeg.
 * SPDX-License-Identifier: GPL-2.0-only
 *   proba-robinet FILE.ts VIDEO_PID STREAMTYPE AUDIO_PID BYPASS_MODE OUT      -> OUT.v and OUT.a */
#include <fcntl.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>
#include "decodor.h"

void jurnal(const char *f, ...) { va_list v; va_start(v, f); vfprintf(stderr, f, v); va_end(v); fputc('\n', stderr); }

int main(int n, char **a)
{
	if (n < 7) return 2;
	FILE *f = fopen(a[1], "rb");
	uint8_t p[188]; char c[600]; long pachete = 0;
	dec_pornire(NULL, NULL);
	for (int k = 0; k < 2; k++) {
		snprintf(c, sizeof c, "%s.%c", a[6], "va"[k]);
		int fd = open(c, O_WRONLY | O_CREAT | O_TRUNC, 0644);
		dec_cerere(k, fd, k ? 8 : 36, atoi(a[k ? 5 : 3]));
		dec_cerere(k, fd, k ? 2 : 22, 0);
	}
	dec_piduri(0, atoi(a[2]), atoi(a[4]), atoi(a[2]));
	struct timespec t0, t1; clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t0);
	while (f && fread(p, 1, 188, f) == 188) {
		if (p[0] != 0x47) { fseek(f, -187, SEEK_CUR); continue; }
		while (dec_plin()) usleep(200);
		dec_pachet(0, p); pachete++;
	}
	clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t1);
	usleep(500000);
	dec_piduri(-1, -1, -1, -1);
	fprintf(stderr, "%ld packets, %.0f ms of processor\n", pachete, (t1.tv_sec - t0.tv_sec) * 1e3 + (t1.tv_nsec - t0.tv_nsec) / 1e6);
	return 0;
}
