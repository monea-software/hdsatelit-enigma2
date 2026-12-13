/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * RST0812A (09.12.2026), Galaxy Innovations S 8120 (spark): prima treapta a lui /bin/devinit, FARA libc.
 * Jurnalul serial al primei alfa (Wlad, 09.12): nucleul monteaza radacina JFFS2, "Freeing unused kernel memory", apoi nimic:
 * nici "Failed to execute", nici panica, nici "INIT:", nici ce scrie ustslave. Deci PID 1 (scriptul /bin/devinit, rulat de
 * bash pe musl) a stat inainte sa scrie ceva. Programul acesta e static, fara libc si fara incarcator (numai apeluri de
 * sistem prin trapa, ca glibc pe SH), deci porneste chiar daca biblioteca sau incarcatorul musl n-ar merge pe nucleul
 * 2.6.32. Scrie fiecare pas pe consola (fd 1), pe /dev/ttyAS0 (deschis fara blocare) si in jurnalul nucleului (/dev/kmsg,
 * nivelul 1, care apare pe consola sigur), apoi incearca, fiecare in alt proces si cu timp limita (oprit cu SIGKILL):
 *   1. /bin/hds-salut-static (musl static: libc fara incarcator);
 *   2. /bin/busybox.nosuid echo (musl dinamic, cu incarcatorul /lib/ld-musl-sh.so.1);
 *   3. /bin/bash.bash -c echo (interpretorul de pana acum al lui /bin/devinit);
 * si la sfarsit, in PID 1, execve pe treapta a doua (/bin/devinit.sh, cu busybox sh daca a mers, altfel cu bash), care
 * incarca firmware-ul ST231 cu ustslave (cu timp limita) si face exec /sbin/init.
 * La urmatoarea proba jurnalul serial arata pana unde se ajunge.
 * PREFIX (numai pentru proba de pe PC): radacina in care se cauta programele.
 */
#ifndef PREFIX
#define PREFIX ""
#endif

#define SYS_exit 1
#define SYS_fork 2
#define SYS_write 4
#define SYS_open 5
#define SYS_close 6
#define SYS_execve 11
#define SYS_kill 37
#define SYS_wait4 114
#define SYS_nanosleep 162

#define O_WRONLY 01
#define O_NOCTTY 0400
#define O_NONBLOCK 04000
#define WNOHANG 1
#define SIGKILL 9

/* apel de sistem pe SH: numarul in r3, argumentele in r4-r7, rezultatul in r0 (ca INTERNAL_SYSCALL din glibc pentru sh) */
static long sc(long n, long a, long b, long c, long d)
{
	register long r3 __asm__("r3") = n;
	register long r4 __asm__("r4") = a;
	register long r5 __asm__("r5") = b;
	register long r6 __asm__("r6") = c;
	register long r7 __asm__("r7") = d;
	long r0;
	__asm__ __volatile__ ("trapa #0x14\n\tor r0,r0\n\tor r0,r0\n\tor r0,r0\n\tor r0,r0\n\tor r0,r0"
		: "=z"(r0) : "r"(r3), "r"(r4), "r"(r5), "r"(r6), "r"(r7) : "memory", "t");
	return r0;
}

static long fd_tty = -1, fd_kmsg = -1;

static unsigned long lungime(const char *s)
{
	unsigned long n = 0;
	while (s[n])
		n++;
	return n;
}

static void pune(char *buf, unsigned long *poz, unsigned long max, const char *s)
{
	while (*s && *poz + 1 < max)
		buf[(*poz)++] = *s++;
	buf[*poz] = 0;
}

static void numar(char *buf, unsigned long *poz, unsigned long max, long v)
{
	char t[16];
	int i = 0;
	unsigned long u;
	if (v < 0) {
		pune(buf, poz, max, "-");
		u = (unsigned long)(-v);
	} else
		u = (unsigned long)v;
	do {
		t[i++] = (char)('0' + u % 10);
		u /= 10;
	} while (u && i < 15);
	while (i > 0 && *poz + 1 < max)
		buf[(*poz)++] = t[--i];
	buf[*poz] = 0;
}

/* "HDS devinit: <a><b>[ <v>]\n" pe consola, pe ttyAS0 si in jurnalul nucleului */
static void spune(const char *a, const char *b, long v, int cu_v)
{
	char buf[300];
	unsigned long p = 0;
	pune(buf, &p, sizeof(buf), "<1>HDS devinit: ");
	pune(buf, &p, sizeof(buf), a);
	pune(buf, &p, sizeof(buf), b);
	if (cu_v) {
		pune(buf, &p, sizeof(buf), " ");
		numar(buf, &p, sizeof(buf), v);
	}
	pune(buf, &p, sizeof(buf), "\n");
	sc(SYS_write, 1, (long)(buf + 3), (long)(p - 3), 0);
	if (fd_tty >= 0)
		sc(SYS_write, fd_tty, (long)(buf + 3), (long)(p - 3), 0);
	if (fd_kmsg >= 0)
		sc(SYS_write, fd_kmsg, (long)buf, (long)p, 0);
}

static void doarme_ms(long ms)
{
	long ts[2];
	ts[0] = ms / 1000;
	ts[1] = (ms % 1000) * 1000000;
	sc(SYS_nanosleep, (long)ts, 0, 0, 0);
}

/* ruleaza cale/argv intr-un proces copil, cel mult `secunde`; intoarce starea (ca wait4) sau -1 (fork), -2 (oprit) */
static long incearca(const char *nume, const char *cale, char *const argv[], char *const envp[], long secunde)
{
	long pid, r, i, stare = 0;
	spune("incerc ", nume, 0, 0);
	pid = sc(SYS_fork, 0, 0, 0, 0);
	if (pid == 0) {
		sc(SYS_execve, (long)cale, (long)argv, (long)envp, 0);
		spune("execve a esuat: ", cale, 0, 0);
		sc(SYS_exit, 127, 0, 0, 0);
		for (;;)
			;
	}
	if (pid < 0) {
		spune("fork a esuat pentru ", nume, pid, 1);
		return -1;
	}
	for (i = 0; i < secunde * 10; i++) {
		r = sc(SYS_wait4, pid, (long)&stare, WNOHANG, 0);
		if (r == pid) {
			if ((stare & 0x7f) == 0)
				spune(nume, ": a iesit cu codul", (stare >> 8) & 0xff, 1);
			else
				spune(nume, ": oprit de semnalul", stare & 0x7f, 1);
			return stare;
		}
		doarme_ms(100);
	}
	sc(SYS_kill, pid, SIGKILL, 0, 0);
	spune(nume, ": BLOCAT, oprit cu SIGKILL dupa secunde:", secunde, 1);
	for (i = 0; i < 20; i++) {
		if (sc(SYS_wait4, pid, (long)&stare, WNOHANG, 0) == pid)
			break;
		doarme_ms(100);
	}
	return -2;
}

void intrare(long *sp) __attribute__((used, noreturn));
void intrare(long *sp)
{
	long argc = sp[0], i, n;
	char **argv = (char **)(sp + 1);
	char **envp = argv + argc + 1;
	char *a_salut[2], *a_bb[4], *a_bash[4], *a_final[24];
	long st_bb, st_bash;
	const char *interp, *interp0;

	fd_tty = sc(SYS_open, (long)"/dev/ttyAS0", O_WRONLY | O_NOCTTY | O_NONBLOCK, 0, 0);
	fd_kmsg = sc(SYS_open, (long)"/dev/kmsg", O_WRONLY | O_NOCTTY | O_NONBLOCK, 0, 0);
	spune("start (nucleul a pornit /bin/devinit; treapta fara libc merge), argumente:", "", argc, 1);
	spune("ttyAS0 deschis:", "", fd_tty, 1);
	spune("kmsg deschis:", "", fd_kmsg, 1);
	/* RST0812A (09.12.2026, strat7): AT_HWCAP si AT_PLATFORM de la nucleu (dupa envp vine auxv, perechi tip/valoare). Pe
	 * nucleul STLinux 2.6.32 bitul 0x0400 inseamna icbi; musl-ul nepeticit il lua drept cas.l (vezi recipes-spark/musl). */
	{
		char **e = envp;
		long *aux;
		while (*e)
			e++;
		for (aux = (long *)(e + 1); aux[0]; aux += 2) {
			if (aux[0] == 16)
				spune("AT_HWCAP (zecimal):", "", aux[1], 1);
			else if (aux[0] == 15 && aux[1])
				spune("AT_PLATFORM: ", (const char *)aux[1], 0, 0);
		}
	}

	a_salut[0] = (char *)"hds-salut-static";
	a_salut[1] = 0;
	incearca("musl static (hds-salut-static)", PREFIX "/bin/hds-salut-static", a_salut, envp, 20);

	a_bb[0] = (char *)"echo";
	a_bb[1] = (char *)"HDS devinit: busybox (musl dinamic) a pornit";
	a_bb[2] = 0;
	st_bb = incearca("busybox (musl dinamic)", PREFIX "/bin/busybox.nosuid", a_bb, envp, 20);

	a_bash[0] = (char *)"bash";
	a_bash[1] = (char *)"-c";
	a_bash[2] = (char *)"echo 'HDS devinit: bash (musl dinamic) a pornit'";
	a_bash[3] = 0;
	st_bash = incearca("bash (musl dinamic)", PREFIX "/bin/bash.bash", a_bash, envp, 20);

	if (st_bb == 0 || st_bash != 0) {
		interp = PREFIX "/bin/busybox.nosuid";
		interp0 = "sh";
	} else {
		interp = PREFIX "/bin/bash.bash";
		interp0 = "bash";
	}
	n = 0;
	a_final[n++] = (char *)interp0;
	a_final[n++] = (char *)PREFIX "/bin/devinit.sh";
	for (i = 1; i < argc && n < 23; i++)
		a_final[n++] = argv[i];
	a_final[n] = 0;
	spune("execve in PID 1: treapta a doua /bin/devinit.sh cu ", interp, 0, 0);
	sc(SYS_execve, (long)interp, (long)a_final, (long)envp, 0);
	spune("execve /bin/devinit.sh a esuat; incerc direct /sbin/init", "", 0, 0);
	a_final[0] = (char *)"init";
	a_final[1] = 0;
	sc(SYS_execve, (long)(PREFIX "/sbin/init"), (long)a_final, (long)envp, 0);
	spune("execve /sbin/init a esuat; stau aici", "", 0, 0);
	for (;;)
		doarme_ms(60000);
}

/* intrarea: la pornire r15 arata spre argc, argv[], NULL, envp[], NULL (ELF ABI pe SH) */
__asm__(
	"	.text\n"
	"	.global _start\n"
	"	.type _start, @function\n"
	"_start:\n"
	"	mov r15, r4\n"
	"	mov.l 1f, r0\n"
	"	jsr @r0\n"
	"	nop\n"
	"	.align 2\n"
	"1:	.long intrare\n");
