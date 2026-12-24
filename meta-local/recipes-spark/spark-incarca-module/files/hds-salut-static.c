/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 * RST0812A (09.12.2026), S 8120: treapta de proba a lui /bin/devinit pentru biblioteca musl FARA incarcator (legat static).
 * Daca asta merge si busybox/bash (musl dinamic) nu, problema e la incarcatorul /lib/ld-musl-sh.so.1 sau la legarea dinamica;
 * daca nici asta nu merge, e chiar in pornirea bibliotecii musl pe nucleul 2.6.32 al placii. */
#include <stdio.h>
#include <unistd.h>
int main(void)
{
	static const char m[] = "HDS devinit: musl static (fara incarcator) a pornit\n";
	write(1, m, sizeof(m) - 1);
	printf("HDS devinit: musl static: printf merge\n");
	fflush(stdout);
	return 0;
}
