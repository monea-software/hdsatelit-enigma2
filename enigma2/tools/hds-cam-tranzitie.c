/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hds-cam-tranzitie (NCI1812A, 18.12.2026): every start, stop and restart of an access module that the image runs goes
 * through here, for ANY module (ours, from another feed, compiled by the user, a /usr/camscript adapter):
 *   1. one module change at a time: the same lock and the same wait as hds-cam-transition.py of our NCam and OSCam-SMOD
 *      packages (BTR1212F): flock, retried every 50 ms for 25 s, then exit code 1 without running anything. The lock
 *      is GLOBAL (/var/run/hds-cam-tranzitie.lock), not per module: stopping the old module and starting the new one
 *      are two different modules, and they must not hold the CA device together. It is always taken BEFORE the
 *      per-module lock of our packages (<pidfile>.hds-transition), and those packages never ask for this one, so the
 *      two locks cannot wait on each other;
 *   2. the IPv4 resolver library (tools/hds-rezolvare-ipv4.c) appended to LD_PRELOAD of the script and of the program
 *      it starts, when the library is on the receiver.
 * The lock is held by this process (descriptor closed on exec), never by the script: a foreign script does not close
 * an inherited descriptor, so the module it starts would keep the lock for its whole life. This process waits for the
 * script, forwards SIGTERM, SIGINT and SIGHUP to it and exits with its code (128 + signal when it was killed), so the
 * callers (HdsModuleAcces.Operatie, the clock executor) see exactly what the script answered; its output goes straight
 * to the caller. A script still running after HOLD_S seconds (a module run in the foreground) gets the lock released,
 * so it cannot block every later stop; this process keeps waiting for it.
 * Re-entry: the script of a module may call the image short command (/usr/bin/oscam, /usr/bin/ncam) from its own start;
 * HDS_CAM_ZAVOR holds the pid of the lock owner and a call whose ancestor is that pid runs the script directly.
 *
 * Usage:
 *   hds-cam-tranzitie /etc/init.d/softcam.<x> start|stop|restart [more arguments]
 *   as the rc link S50softcam or S95cardserver (tools/enigma2.sh.in, --nivel3): rc runs "/etc/rc3.d/S50softcam start";
 *   the script is /etc/init.d/<name without S or K and the two digits>.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#ifndef LOCK_FILE
#define LOCK_FILE "/var/run/hds-cam-tranzitie.lock"
#endif
#ifndef RESOLVER_LIB
#define RESOLVER_LIB "/usr/lib/libhdsrezolvare.so.0"
#endif
#ifndef INIT_DIR
#define INIT_DIR "/etc/init.d"
#endif
#ifndef WAIT_MS
#define WAIT_MS 25000
#endif
#ifndef STEP_MS
#define STEP_MS 50
#endif
#ifndef HOLD_S
#define HOLD_S 60
#endif
#define OWNER_ENV "HDS_CAM_ZAVOR"
#define NAME "hds-cam-tranzitie"

static volatile sig_atomic_t lock_fd = -1;
static volatile pid_t child = -1;

static void forward(int sig)
{
	pid_t c = child;
	if (c > 0)
		kill(c, sig);
}

static void release(int sig)
{
	int fd = lock_fd;
	(void)sig;
	lock_fd = -1;
	if (fd >= 0)
		close(fd);
}

static pid_t parent_of(pid_t pid)
{
	char path[64], buf[512], state;
	ssize_t n;
	int fd, ppid;
	char *end;

	snprintf(path, sizeof(path), "/proc/%d/stat", (int)pid);
	fd = open(path, O_RDONLY | O_CLOEXEC);
	if (fd < 0)
		return 0;
	n = read(fd, buf, sizeof(buf) - 1);
	close(fd);
	if (n <= 0)
		return 0;
	buf[n] = 0;
	/* the command name may hold spaces and parentheses: the fields start after the last ')' */
	end = strrchr(buf, ')');
	if (!end || sscanf(end + 1, " %c %d", &state, &ppid) != 2)
		return 0;
	return ppid;
}

static int owner_is_ancestor(void)
{
	const char *v = getenv(OWNER_ENV);
	char *end;
	long owner;
	pid_t p;
	int i;

	if (!v || !*v)
		return 0;
	errno = 0;
	owner = strtol(v, &end, 10);
	if (errno || *end || owner <= 1)
		return 0;
	for (p = getppid(), i = 0; p > 1 && i < 64; p = parent_of(p), i++)
		if (p == (pid_t)owner)
			return 1;
	return 0;
}

static void add_resolver(void)
{
	const char *old = getenv("LD_PRELOAD");
	size_t n;
	char *value;

	if (access(RESOLVER_LIB, R_OK))
		return;
	if (old && strstr(old, RESOLVER_LIB))
		return;
	if (!old || !*old) {
		setenv("LD_PRELOAD", RESOLVER_LIB, 1);
		return;
	}
	n = strlen(old) + 1 + strlen(RESOLVER_LIB) + 1;
	value = malloc(n);
	if (!value)
		return;
	snprintf(value, n, "%s %s", old, RESOLVER_LIB);
	setenv("LD_PRELOAD", value, 1);
	free(value);
}

/* "S50softcam" -> INIT_DIR "/softcam"; 0 when argv[0] is not an rc link name */
static int rc_script(const char *argv0, char *out, size_t size)
{
	const char *base = strrchr(argv0, '/');
	const char *p;

	base = base ? base + 1 : argv0;
	if ((base[0] != 'S' && base[0] != 'K') || base[1] < '0' || base[1] > '9' || base[2] < '0' || base[2] > '9' || !base[3])
		return 0;
	for (p = base + 3; *p; p++)
		if (!((*p >= 'a' && *p <= 'z') || (*p >= 'A' && *p <= 'Z') || (*p >= '0' && *p <= '9') ||
				*p == '.' || *p == '_' || *p == '-' || *p == '+'))
			return 0;
	return (size_t)snprintf(out, size, "%s/%s", INIT_DIR, base + 3) < size;
}

static void sleep_ms(long ms)
{
	struct timespec t = { ms / 1000, (ms % 1000) * 1000000L };
	while (nanosleep(&t, &t) && errno == EINTR)
		;
}

static long now_ms(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1000L + t.tv_nsec / 1000000L;
}

static int take_lock(void)
{
	long until;
	int fd = open(LOCK_FILE, O_RDWR | O_CREAT | O_CLOEXEC, 0600);

	if (fd < 0) {
		/* nothing to serialize with (no /var/run): the module still starts, as before the lock existed */
		fprintf(stderr, NAME ": %s: %s; running without the lock\n", LOCK_FILE, strerror(errno));
		return 0;
	}
	until = now_ms() + WAIT_MS;
	while (flock(fd, LOCK_EX | LOCK_NB)) {
		if ((errno != EWOULDBLOCK && errno != EINTR) || now_ms() >= until) {
			if (errno == EWOULDBLOCK || errno == EINTR)
				fprintf(stderr, NAME ": another module change is still running after %d s\n", WAIT_MS / 1000);
			else
				fprintf(stderr, NAME ": %s: %s\n", LOCK_FILE, strerror(errno));
			close(fd);
			return -1;
		}
		sleep_ms(STEP_MS);
	}
	lock_fd = fd;
	return 0;
}

int main(int argc, char **argv)
{
	char rc_path[512], owner[32];
	char **args;
	sigset_t block, old;
	struct sigaction sa, old_chld;
	int status, i;
	pid_t pid;
	static const int forwarded[] = { SIGTERM, SIGINT, SIGHUP };

	if (argc >= 2 && rc_script(argv[0], rc_path, sizeof(rc_path))) {
		/* rc link: script = INIT_DIR/<name>, arguments as rc gave them */
		args = calloc((size_t)argc + 1, sizeof(char *));
		if (!args)
			return 1;
		args[0] = rc_path;
		for (i = 1; i < argc; i++)
			args[i] = argv[i];
	} else if (argc >= 3 && argv[1][0] == '/') {
		args = argv + 1;
	} else {
		fprintf(stderr, "usage: " NAME " /etc/init.d/<script> start|stop|restart\n");
		return 1;
	}
	add_resolver();
	if (owner_is_ancestor()) {
		/* called again from the script that holds the lock: no second wait */
		execvp(args[0], args);
		fprintf(stderr, NAME ": %s: %s\n", args[0], strerror(errno));
		return errno == ENOENT ? 127 : 126;
	}
	if (take_lock())
		return 1;
	snprintf(owner, sizeof(owner), "%d", (int)getpid());
	setenv(OWNER_ENV, owner, 1);

	sigemptyset(&block);
	for (i = 0; i < (int)(sizeof(forwarded) / sizeof(forwarded[0])); i++)
		sigaddset(&block, forwarded[i]);
	sigaddset(&block, SIGALRM);
	sigprocmask(SIG_BLOCK, &block, &old);
	memset(&sa, 0, sizeof(sa));
	sigemptyset(&sa.sa_mask);
	sa.sa_handler = forward;
	for (i = 0; i < (int)(sizeof(forwarded) / sizeof(forwarded[0])); i++)
		sigaction(forwarded[i], &sa, NULL);
	sa.sa_handler = release;
	sigaction(SIGALRM, &sa, NULL);
	/* an inherited SIGCHLD ignore would reap the script before waitpid could read its code */
	sa.sa_handler = SIG_DFL;
	sigaction(SIGCHLD, &sa, &old_chld);

	pid = fork();
	if (pid == 0) {
		/* the script gets the dispositions and the mask this process was started with */
		sa.sa_handler = SIG_DFL;
		for (i = 0; i < (int)(sizeof(forwarded) / sizeof(forwarded[0])); i++)
			sigaction(forwarded[i], &sa, NULL);
		sigaction(SIGALRM, &sa, NULL);
		sigaction(SIGCHLD, &old_chld, NULL);
		sigprocmask(SIG_SETMASK, &old, NULL);
		execvp(args[0], args);
		fprintf(stderr, NAME ": %s: %s\n", args[0], strerror(errno));
		_exit(errno == ENOENT ? 127 : 126);
	}
	if (pid < 0) {
		fprintf(stderr, NAME ": fork: %s\n", strerror(errno));
		release(0);
		return 1;
	}
	child = pid;
	alarm(HOLD_S);
	/* only our own signals are unblocked here: an inherited mask could hold SIGALRM and keep the lock forever */
	sigprocmask(SIG_UNBLOCK, &block, NULL);
	while (waitpid(pid, &status, 0) < 0) {
		if (errno != EINTR) {
			release(0);
			return 1;
		}
	}
	alarm(0);
	release(0);
	if (WIFEXITED(status))
		return WEXITSTATUS(status);
	if (WIFSIGNALED(status))
		return 128 + WTERMSIG(status);
	return 1;
}
