/* radacina.so (E2A2412A, 25.12.2026): the root of HD Satelit inside the folder of an Android application, without root rights and without ptrace.
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * A library loaded before all others (ld.so --preload, HDS_PRE for the children; not LD_PRELOAD: the programs of Android itself would try to load it too, and
 * the emulator, which runs ARM through a program of its own, stops there). armv7 glibc. HDS_RAD = the folder with the root file system. For the programs in it:
 *  - an absolute path is a path in that folder, except /proc, /sys, /dev and the folders of Android itself (/data, /storage ...); what comes back from
 *    getcwd, readlink and realpath is without the folder;
 *  - a program or a script is started with the image's own loader (the kernel of Android would look for /lib/ld-linux-armhf.so.3 in its own root);
 *  - the calls that Android's filter kills (chmod, rmdir, symlink, link, chown ...) are asked for in the form it allows; see repara_libc.py for the rest.
 * Calls made inside glibc itself do not pass through here (it sees only calls between libraries): the name servers are given through fd 77, below. */
#define _GNU_SOURCE
#include <alloca.h>
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <ftw.h>
#include <glob.h>
#include <grp.h>
#include <mntent.h>
#include <pwd.h>
#include <stdio_ext.h>
#include <limits.h>
#include <spawn.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <poll.h>
#include <sys/inotify.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/statvfs.h>
#include <sys/syscall.h>
#include <sys/sysinfo.h>
#include <sys/time.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <sys/xattr.h>
#include <time.h>
#include <unistd.h>
#include "interzise.h"

extern char **environ;
#define P PATH_MAX
#define FD_DNS 77
static char RAD[200], LDSO[260], LIBP[1200], PRE[800];
static char EU[P];		/* this program, in the folder: for the kernel /proc/self/exe is always the loader */
static size_t NR;

#define REAL(t, n, ...) static t (*real_##n)(__VA_ARGS__); if (!real_##n) real_##n = dlsym(RTLD_NEXT, #n)

/* these are ours although they lie under /proc or /dev. Android 9 and later do not let applications read some of the /proc files: the application writes its own
 * in the folder; where it has not, the ones of the kernel are used */
static struct { const char *c; int da; } TOTUSI[] = {{"/dev/shm", 1}, {"/dev/dvb", 1}, {"/dev/misc", 1}, {"/dev/input", 1}, {"/dev/dbox", 1}, {"/dev/fb0", 1}, {"/dev/hi_tde", 1},
	{"/proc/stb", 1}, {"/proc/bus", 0}, {"/proc/mounts", 0}, {"/proc/partitions", 0}, {"/proc/net", 0}, {"/proc/stat", 0}, {"/proc/version", 0}, {"/proc/uptime", 0},
	{"/proc/loadavg", 0}, {"/proc/cmdline", 0}, {"/proc/diskstats", 0}, {"/proc/swaps", 0}, {"/proc/vmallocinfo", 0},
	{"/sys/class/net", 0}, {"/sys/block", 0}, {"/sys/class/block", 0}, {"/sys/class/thermal", 0}, {"/sys/bus/usb", 0}, {NULL, 0}};

static void ini(void)
{
	if (NR) return;
	const char *r = getenv("HDS_RAD");
	if (!r || !*r || strlen(r) >= sizeof RAD) return;
	strcpy(RAD, r);
	snprintf(LDSO, sizeof LDSO, "%s", getenv("HDS_LDSO") ?: "");
	if (!*LDSO) snprintf(LDSO, sizeof LDSO, "%s/lib/ld-linux-armhf.so.3", RAD);
	snprintf(LIBP, sizeof LIBP, "%s", getenv("HDS_LIBP") ?: "");
	snprintf(PRE, sizeof PRE, "%s", getenv("HDS_PRE") ?: "");
	static int (*acces)(int, const char *, int, int);
	if (!acces) acces = dlsym(RTLD_NEXT, "faccessat");
	for (int i = 0; TOTUSI[i].c; i++) if (!TOTUSI[i].da) {
		char b[300]; snprintf(b, sizeof b, "%s%s", RAD, TOTUSI[i].c);
		TOTUSI[i].da = !acces(AT_FDCWD, b, F_OK, 0);
	}
	NR = strlen(RAD);
	/* the command line made by comanda() or by the application: LOADER --library-path X [--preload Z] [--argv0 Y] PROGRAM ... */
	REAL(int, open64, const char *, int, ...);
	char b[4000]; ssize_t n = 0, k;
	int f = real_open64("/proc/self/cmdline", O_RDONLY | O_CLOEXEC);
	if (f < 0) return;
	while (n < (ssize_t)sizeof b - 1 && (k = read(f, b + n, sizeof b - 1 - n)) > 0) n += k;
	close(f); b[n] = 0;
	char *c = b + strlen(b) + 1;
	if (!strcmp(b, LDSO)) {
		while (c < b + n && c[0] == '-' && c[1] == '-') { c += strlen(c) + 1; if (c < b + n) c += strlen(c) + 1; }
		if (c < b + n) snprintf(EU, sizeof EU, "%s", c);
	}
}

static int incepe(const char *p, const char *cu)
{
	size_t n = strlen(cu);
	return !strncmp(p, cu, n) && (p[n] == 0 || p[n] == '/');
}

/* the path as the kernel must see it */
static const char *cale(const char *p, char *b)
{
	static const char *const ale_lui[] = {"/proc", "/sys", "/dev", "/data", "/storage", "/system", "/vendor", "/apex", "/linkerconfig", NULL};
	if (!NR) ini();
	if (!NR || !p || p[0] != '/') return p;
	if (*EU && !strcmp(p, "/proc/self/exe")) return EU;
	while (p[1] == '/') p++;
	if (!strncmp(p, RAD, NR) && (p[NR] == 0 || p[NR] == '/')) return p;
	for (int i = 0; TOTUSI[i].c; i++) if (TOTUSI[i].da && incepe(p, TOTUSI[i].c)) goto da;
	for (const char *const *a = ale_lui; *a; a++) if (incepe(p, *a)) return p;
da:
	if (NR + strlen(p) >= P) return p;
	memcpy(b, RAD, NR);
	strcpy(b + NR, p);
	return b;
}
#define C(p) char _b[P]; p = cale(p, _b)
#define C2(a, c) char _b[P], _d[P]; a = cale(a, _b); c = cale(c, _d)

/* the path as the program must see it */
static ssize_t inapoi(char *s, ssize_t n)
{
	if (NR && n >= (ssize_t)NR && !memcmp(s, RAD, NR) && (n == (ssize_t)NR || s[NR] == '/')) {
		if (n == (ssize_t)NR) { s[0] = '/'; return 1; }
		memmove(s, s + NR, n - NR);
		return n - NR;
	}
	return n;
}

/* the time since the start and the load of the system change all the time and Android does not let them be read: a file with what is true now, or -1 */
static int viu(const char *p)
{
	if (!p || strncmp(p, "/proc/", 6) || (strcmp(p + 6, "uptime") && strcmp(p + 6, "loadavg")) || (!NR && (ini(), !NR))) return -1;
	char b[96]; int n, f;
	if (p[6] == 'u') { struct timespec t; clock_gettime(CLOCK_BOOTTIME, &t); n = snprintf(b, sizeof b, "%ld.%02ld %ld.%02ld\n", (long)t.tv_sec, t.tv_nsec / 10000000, (long)t.tv_sec, t.tv_nsec / 10000000); }
	else { struct sysinfo s; sysinfo(&s); unsigned long l[3]; for (int i = 0; i < 3; i++) l[i] = (s.loads[i] * 100 + 32768) >> 16;
		n = snprintf(b, sizeof b, "%lu.%02lu %lu.%02lu %lu.%02lu 1/%d %d\n", l[0] / 100, l[0] % 100, l[1] / 100, l[1] % 100, l[2] / 100, l[2] % 100, s.procs, getpid()); }
	f = memfd_create("proc", MFD_CLOEXEC);
	if (f < 0) return -1;
	if (write(f, b, n) != n) { close(f); return -1; }
	lseek(f, 0, SEEK_SET);
	return f;
}

/* ------------------------------------------------------------------ files */
#define VIU(p) { int _f = viu(p); if (_f >= 0) return _f; }
#define MOD(f) mode_t m = 0; if ((f) & (O_CREAT | O_TMPFILE)) { va_list v; va_start(v, f); m = va_arg(v, mode_t); va_end(v); }
int open(const char *p, int f, ...) { VIU(p); REAL(int, open, const char *, int, ...); MOD(f); C(p); return real_open(p, f, m); }
int open64(const char *p, int f, ...) { VIU(p); REAL(int, open64, const char *, int, ...); MOD(f); C(p); return real_open64(p, f, m); }
int openat(int d, const char *p, int f, ...) { VIU(p); REAL(int, openat, int, const char *, int, ...); MOD(f); C(p); return real_openat(d, p, f, m); }
int openat64(int d, const char *p, int f, ...) { VIU(p); REAL(int, openat64, int, const char *, int, ...); MOD(f); C(p); return real_openat64(d, p, f, m); }
int __open_2(const char *p, int f) { return open(p, f); }
int __open64_2(const char *p, int f) { return open64(p, f); }
int __openat_2(int d, const char *p, int f) { return openat(d, p, f); }
int __openat64_2(int d, const char *p, int f) { return openat64(d, p, f); }
int creat(const char *p, mode_t m) { return open(p, O_WRONLY | O_CREAT | O_TRUNC, m); }
int creat64(const char *p, mode_t m) { return open64(p, O_WRONLY | O_CREAT | O_TRUNC, m); }
FILE *fopen(const char *p, const char *m) { int v = viu(p); if (v >= 0) return fdopen(v, "r"); REAL(FILE *, fopen, const char *, const char *); C(p); return real_fopen(p, m); }
FILE *fopen64(const char *p, const char *m) { int v = viu(p); if (v >= 0) return fdopen(v, "r"); REAL(FILE *, fopen64, const char *, const char *); C(p); return real_fopen64(p, m); }
FILE *freopen(const char *p, const char *m, FILE *s) { REAL(FILE *, freopen, const char *, const char *, FILE *); C(p); return real_freopen(p, m, s); }
FILE *freopen64(const char *p, const char *m, FILE *s) { REAL(FILE *, freopen64, const char *, const char *, FILE *); C(p); return real_freopen64(p, m, s); }
DIR *opendir(const char *p) { REAL(DIR *, opendir, const char *); C(p); return real_opendir(p); }

/* struct stat has several forms on a 32 bit system (_TIME_BITS): they are only passed on */
#define STAT(n) int n(const char *p, void *s) { REAL(int, n, const char *, void *); C(p); return real_##n(p, s); }
STAT(__stat64_time64) STAT(__lstat64_time64)
#define STATAT(n) int n(int d, const char *p, void *s, int f) { REAL(int, n, int, const char *, void *, int); C(p); return real_##n(d, p, s, f); }
STATAT(__fstatat64_time64)
int stat(const char *p, struct stat *s) { REAL(int, stat, const char *, void *); C(p); return real_stat(p, s); }
int lstat(const char *p, struct stat *s) { REAL(int, lstat, const char *, void *); C(p); return real_lstat(p, s); }
int stat64(const char *p, struct stat64 *s) { REAL(int, stat64, const char *, void *); C(p); return real_stat64(p, s); }
int lstat64(const char *p, struct stat64 *s) { REAL(int, lstat64, const char *, void *); C(p); return real_lstat64(p, s); }
int fstatat(int d, const char *p, struct stat *s, int f) { REAL(int, fstatat, int, const char *, void *, int); C(p); return real_fstatat(d, p, s, f); }
int fstatat64(int d, const char *p, struct stat64 *s, int f) { REAL(int, fstatat64, int, const char *, void *, int); C(p); return real_fstatat64(d, p, s, f); }
int statx(int d, const char *p, int f, unsigned m, struct statx *s) { REAL(int, statx, int, const char *, int, unsigned, struct statx *); C(p); return real_statx(d, p, f, m, s); }
int statfs(const char *p, struct statfs *s) { REAL(int, statfs, const char *, struct statfs *); C(p); return real_statfs(p, s); }
int statfs64(const char *p, struct statfs64 *s) { REAL(int, statfs64, const char *, struct statfs64 *); C(p); return real_statfs64(p, s); }
int statvfs(const char *p, struct statvfs *s) { REAL(int, statvfs, const char *, struct statvfs *); C(p); return real_statvfs(p, s); }
int statvfs64(const char *p, struct statvfs64 *s) { REAL(int, statvfs64, const char *, struct statvfs64 *); C(p); return real_statvfs64(p, s); }

int access(const char *p, int m) { REAL(int, access, const char *, int); C(p); return real_access(p, m); }
int faccessat(int d, const char *p, int m, int f) { REAL(int, faccessat, int, const char *, int, int); C(p); return real_faccessat(d, p, m, f); }
int euidaccess(const char *p, int m) { return access(p, m); }
int eaccess(const char *p, int m) { return access(p, m); }
int mkdir(const char *p, mode_t m) { REAL(int, mkdir, const char *, mode_t); C(p); return real_mkdir(p, m); }
int mkdirat(int d, const char *p, mode_t m) { REAL(int, mkdirat, int, const char *, mode_t); C(p); return real_mkdirat(d, p, m); }
int unlink(const char *p) { REAL(int, unlink, const char *); C(p); return real_unlink(p); }
int unlinkat(int d, const char *p, int f) { REAL(int, unlinkat, int, const char *, int); C(p); return real_unlinkat(d, p, f); }
int rmdir(const char *p) { return unlinkat(AT_FDCWD, p, AT_REMOVEDIR); }
int remove(const char *p) { int r = unlink(p); return r && (errno == EISDIR || errno == EPERM) ? rmdir(p) : r; }
int chdir(const char *p) { REAL(int, chdir, const char *); C(p); return real_chdir(p); }
int fchmodat(int d, const char *p, mode_t m, int f) { REAL(int, fchmodat, int, const char *, mode_t, int); C(p); return real_fchmodat(d, p, m, f); }
int chmod(const char *p, mode_t m) { return fchmodat(AT_FDCWD, p, m, 0); }
int lchmod(const char *p, mode_t m) { return fchmodat(AT_FDCWD, p, m, 0); }
/* every file belongs to the user of the application, and only to it */
int chown(const char *p, uid_t u, gid_t g) { (void)u; (void)g; return access(p, F_OK); }
int lchown(const char *p, uid_t u, gid_t g) { (void)p; (void)u; (void)g; return 0; }
int fchown(int d, uid_t u, gid_t g) { (void)d; (void)u; (void)g; return 0; }
int fchownat(int d, const char *p, uid_t u, gid_t g, int f) { (void)d; (void)p; (void)u; (void)g; (void)f; return 0; }
int truncate(const char *p, off_t l) { REAL(int, truncate, const char *, off_t); C(p); return real_truncate(p, l); }
int truncate64(const char *p, off64_t l) { REAL(int, truncate64, const char *, off64_t); C(p); return real_truncate64(p, l); }
int renameat(int d, const char *a, int e, const char *c) { REAL(int, renameat, int, const char *, int, const char *); C2(a, c); return real_renameat(d, a, e, c); }
int rename(const char *a, const char *c) { REAL(int, rename, const char *, const char *); C2(a, c); return real_rename(a, c); }
int renameat2(int d, const char *a, int e, const char *c, unsigned f) { REAL(int, renameat2, int, const char *, int, const char *, unsigned); C2(a, c); return real_renameat2(d, a, e, c, f); }
/* Android gives applications no hard links (SELinux): a copy of the name is a symbolic link there; nothing in the image counts on the number of links */
int linkat(int d, const char *a, int e, const char *c, int f)
{
	REAL(int, linkat, int, const char *, int, const char *, int); C2(a, c);
	int r = real_linkat(d, a, e, c, f);
	return r && (errno == EACCES || errno == EPERM) ? symlinkat(a, e, c) : r;
}
int link(const char *a, const char *c) { return linkat(AT_FDCWD, a, AT_FDCWD, c, 0); }
/* the target of a link is written with the folder: the kernel follows it in the root of Android */
int symlinkat(const char *t, int d, const char *p) { REAL(int, symlinkat, const char *, int, const char *); C2(t, p); return real_symlinkat(t, d, p); }
int symlink(const char *t, const char *p) { return symlinkat(t, AT_FDCWD, p); }
ssize_t readlinkat(int d, const char *p, char *s, size_t n)
{
	REAL(ssize_t, readlinkat, int, const char *, char *, size_t);
	char t[P], _b[P];
	ini();
	ssize_t r = *EU && !strcmp(p, "/proc/self/exe") ? snprintf(t, sizeof t, "%s", EU) : real_readlinkat(d, cale(p, _b), t, sizeof t);
	if (r <= 0) return r;
	r = inapoi(t, r);
	if (r > (ssize_t)n) r = n;
	memcpy(s, t, r);
	return r;
}
ssize_t readlink(const char *p, char *s, size_t n) { return readlinkat(AT_FDCWD, p, s, n); }
ssize_t __readlink_chk(const char *p, char *s, size_t n, size_t z) { (void)z; return readlink(p, s, n); }
char *realpath(const char *p, char *r)
{
	REAL(char *, realpath, const char *, char *); C(p);
	char *x = real_realpath(p, r);
	if (x) x[inapoi(x, strlen(x))] = 0;
	return x;
}
char *__realpath_chk(const char *p, char *r, size_t n) { (void)n; return realpath(p, r); }
char *canonicalize_file_name(const char *p) { return realpath(p, NULL); }
char *getcwd(char *s, size_t n)
{
	REAL(char *, getcwd, char *, size_t);
	char *x = real_getcwd(s, n);
	if (x) x[inapoi(x, strlen(x))] = 0;
	return x;
}
char *__getcwd_chk(char *s, size_t n, size_t z) { (void)z; return getcwd(s, n); }
#define TIMP(n) int n(const char *p, const void *t) { REAL(int, n, const char *, const void *); C(p); return real_##n(p, t); }
TIMP(__utime64) TIMP(__utimes64) TIMP(__lutimes64)
int utimes(const char *p, const struct timeval t[2]) { REAL(int, utimes, const char *, const struct timeval *); C(p); return real_utimes(p, t); }
int utimensat(int d, const char *p, const struct timespec t[2], int f) { REAL(int, utimensat, int, const char *, const struct timespec *, int); C(p); return real_utimensat(d, p, t, f); }
int __utimensat64(int d, const char *p, const void *t, int f) { REAL(int, __utimensat64, int, const char *, const void *, int); C(p); return real___utimensat64(d, p, t, f); }
int mknodat(int, const char *, mode_t, dev_t);
int mknod(const char *p, mode_t m, dev_t v) { return mknodat(AT_FDCWD, p, m, v); }
int mkfifo(const char *p, mode_t m) { return mknod(p, m | S_IFIFO, 0); }
long pathconf(const char *p, int n) { REAL(long, pathconf, const char *, int); C(p); return real_pathconf(p, n); }
int inotify_add_watch(int d, const char *p, uint32_t m) { REAL(int, inotify_add_watch, int, const char *, uint32_t); C(p); return real_inotify_add_watch(d, p, m); }
ssize_t getxattr(const char *p, const char *n, void *b, size_t z) { REAL(ssize_t, getxattr, const char *, const char *, void *, size_t); C(p); return real_getxattr(p, n, b, z); }
ssize_t lgetxattr(const char *p, const char *n, void *b, size_t z) { REAL(ssize_t, lgetxattr, const char *, const char *, void *, size_t); C(p); return real_lgetxattr(p, n, b, z); }
ssize_t listxattr(const char *p, char *b, size_t n) { REAL(ssize_t, listxattr, const char *, char *, size_t); C(p); return real_listxattr(p, b, n); }
ssize_t llistxattr(const char *p, char *b, size_t n) { REAL(ssize_t, llistxattr, const char *, char *, size_t); C(p); return real_llistxattr(p, b, n); }

int setxattr(const char *p, const char *n, const void *b, size_t z, int f) { REAL(int, setxattr, const char *, const char *, const void *, size_t, int); C(p); return real_setxattr(p, n, b, z, f); }
int lsetxattr(const char *p, const char *n, const void *b, size_t z, int f) { REAL(int, lsetxattr, const char *, const char *, const void *, size_t, int); C(p); return real_lsetxattr(p, n, b, z, f); }
int removexattr(const char *p, const char *n) { REAL(int, removexattr, const char *, const char *); C(p); return real_removexattr(p, n); }
int lremovexattr(const char *p, const char *n) { REAL(int, lremovexattr, const char *, const char *); C(p); return real_lremovexattr(p, n); }
int mknodat(int d, const char *p, mode_t m, dev_t v) { REAL(int, mknodat, int, const char *, mode_t, dev_t); C(p); return real_mknodat(d, p, m, v); }
int mkfifoat(int d, const char *p, mode_t m) { return mknodat(d, p, m | S_IFIFO, 0); }
char *get_current_dir_name(void) { return getcwd(NULL, 0); }
/* these open their files inside glibc: they are given the folder itself */
int scandir64(const char *p, struct dirent64 ***l, int (*s)(const struct dirent64 *), int (*c)(const struct dirent64 **, const struct dirent64 **))
{ REAL(int, scandir64, const char *, void *, void *, void *); C(p); return real_scandir64(p, l, s, c); }
int scandir(const char *p, struct dirent ***l, int (*s)(const struct dirent *), int (*c)(const struct dirent **, const struct dirent **))
{ REAL(int, scandir, const char *, void *, void *, void *); C(p); return real_scandir(p, l, s, c); }
char *bindtextdomain(const char *n, const char *p) { REAL(char *, bindtextdomain, const char *, const char *); char b[P]; return real_bindtextdomain(n, p ? cale(p, b) : p); }
FILE *setmntent(const char *p, const char *m) { FILE *f = fopen(p, m); if (f) __fsetlocking(f, FSETLOCKING_BYCALLER); return f; }
#define GLOB(n) int n(const char *p, int f, int (*e)(const char *, int), void *g) { REAL(int, n, const char *, int, void *, void *); C(p); int r = real_##n(p, f, e, g); \
	if (!r) { glob_t *x = g; for (size_t i = 0; i < x->gl_pathc; i++) { char *s = x->gl_pathv[x->gl_offs * !!(f & GLOB_DOOFFS) + i]; if (s) s[inapoi(s, strlen(s))] = 0; } } return r; }
GLOB(__glob64_time64)
int nftw64(const char *p, int (*f)(const char *, const struct stat64 *, int, struct FTW *), int d, int g) { REAL(int, nftw64, const char *, void *, int, int); C(p); return real_nftw64(p, f, d, g); }
int __nftw64_time64(const char *p, void *f, int d, int g) { REAL(int, __nftw64_time64, const char *, void *, int, int); C(p); return real___nftw64_time64(p, f, d, g); }

/* the only user of the system; glibc would look for him in /etc/passwd of Android, which is not there */
static struct passwd *radacinaPw(void) { static struct passwd w = {"root", "x", 0, 0, "root", "/home/root", "/bin/sh"}; return &w; }
static struct group *radacinaGr(void) { static char *gol[] = {NULL}; static struct group g = {"root", "x", 0, gol}; return &g; }
struct passwd *getpwuid(uid_t u) { return u ? NULL : radacinaPw(); }
struct passwd *getpwnam(const char *n) { return strcmp(n, "root") ? NULL : radacinaPw(); }
struct group *getgrgid(gid_t g) { return g ? NULL : radacinaGr(); }
struct group *getgrnam(const char *n) { return strcmp(n, "root") ? NULL : radacinaGr(); }
int getpwuid_r(uid_t u, struct passwd *w, char *b, size_t n, struct passwd **r) { (void)b; (void)n; if (!u) *w = *radacinaPw(); *r = u ? NULL : w; return 0; }
int getpwnam_r(const char *c, struct passwd *w, char *b, size_t n, struct passwd **r) { return getpwuid_r(strcmp(c, "root"), w, b, n, r); }
int getgrgid_r(gid_t u, struct group *w, char *b, size_t n, struct group **r) { (void)b; (void)n; if (!u) *w = *radacinaGr(); *r = u ? NULL : w; return 0; }
int getgrnam_r(const char *c, struct group *w, char *b, size_t n, struct group **r) { return getgrgid_r(strcmp(c, "root"), w, b, n, r); }
int getgrouplist(const char *u, gid_t g, gid_t *l, int *n) { (void)u; if (*n > 0) l[0] = g; int r = *n > 0 ? 1 : -1; *n = 1; return r; }

static int temporar(int dosar, char *t, int s, int fl)
{
	REAL(int, mkostemps64, char *, int, int); REAL(char *, mkdtemp, char *);
	char b[P]; const char *m = cale(t, b); char *x = m == t ? t : b;
	int r = dosar ? (real_mkdtemp(x) ? 0 : -1) : real_mkostemps64(x, s, fl);
	if (x != t) memcpy(t, x + strlen(x) - strlen(t), strlen(t));
	return r;
}
int mkstemp(char *t) { return temporar(0, t, 0, 0); }
int mkstemp64(char *t) { return temporar(0, t, 0, 0); }
int mkostemp(char *t, int f) { return temporar(0, t, 0, f); }
int mkostemp64(char *t, int f) { return temporar(0, t, 0, f); }
int mkstemps(char *t, int s) { return temporar(0, t, s, 0); }
int mkstemps64(char *t, int s) { return temporar(0, t, s, 0); }
int mkostemps(char *t, int s, int f) { return temporar(0, t, s, f); }
char *mkdtemp(char *t) { return temporar(1, t, 0, 0) ? NULL : t; }
FILE *tmpfile64(void) { char t[] = "/tmp/hdsXXXXXX"; int f = mkostemp64(t, O_CLOEXEC); if (f < 0) return NULL; unlink(t); return fdopen(f, "w+"); }
FILE *tmpfile(void) { return tmpfile64(); }

void *dlopen(const char *p, int f) { REAL(void *, dlopen, const char *, int); char b[P]; if (p) p = cale(p, b); return real_dlopen(p, f); }
int shm_open(const char *n, int f, mode_t m) { char t[P]; snprintf(t, sizeof t, "/dev/shm/%s", n + (*n == '/')); return open64(t, f | O_CLOEXEC | O_NOFOLLOW, m); }
int shm_unlink(const char *n) { char t[P]; snprintf(t, sizeof t, "/dev/shm/%s", n + (*n == '/')); return unlink(t); }

/* local sockets have their path in the address */
static const struct sockaddr *adresa(const struct sockaddr *a, socklen_t *l, struct sockaddr_un *u)
{
	const struct sockaddr_un *x = (const void *)a;
	if (!a || a->sa_family != AF_UNIX || *l <= sizeof(sa_family_t) || x->sun_path[0] != '/') return a;
	char p[120], b[P]; size_t n = *l - sizeof(sa_family_t);
	if (n > sizeof x->sun_path) n = sizeof x->sun_path;
	memcpy(p, x->sun_path, n); p[n] = 0;
	const char *m = cale(p, b);
	if (m == p) return a;
	if (strlen(m) >= sizeof u->sun_path) { errno = ENAMETOOLONG; return NULL; }
	u->sun_family = AF_UNIX; strcpy(u->sun_path, m); *l = sizeof(sa_family_t) + strlen(m) + 1;
	return (void *)u;
}
int bind(int s, const struct sockaddr *a, socklen_t l) { REAL(int, bind, int, const struct sockaddr *, socklen_t); struct sockaddr_un u; a = adresa(a, &l, &u); return a ? real_bind(s, a, l) : -1; }
int connect(int s, const struct sockaddr *a, socklen_t l) { REAL(int, connect, int, const struct sockaddr *, socklen_t); struct sockaddr_un u; a = adresa(a, &l, &u); return a ? real_connect(s, a, l) : -1; }

/* ------------------------------------------------------------------ calls the filter kills */
int setuid(uid_t u) { (void)u; return 0; }
int seteuid(uid_t u) { (void)u; return 0; }
int setreuid(uid_t a, uid_t b) { (void)a; (void)b; return 0; }
int setresuid(uid_t a, uid_t b, uid_t c) { (void)a; (void)b; (void)c; return 0; }
int setgid(gid_t u) { (void)u; return 0; }
int setegid(gid_t u) { (void)u; return 0; }
int setregid(gid_t a, gid_t b) { (void)a; (void)b; return 0; }
int setresgid(gid_t a, gid_t b, gid_t c) { (void)a; (void)b; (void)c; return 0; }
int setgroups(size_t n, const gid_t *g) { (void)n; (void)g; return 0; }
int initgroups(const char *u, gid_t g) { (void)u; (void)g; return 0; }
/* the programs of the image ask whether they are root, as on a receiver */
uid_t getuid(void) { return 0; }
uid_t geteuid(void) { return 0; }
gid_t getgid(void) { return 0; }
gid_t getegid(void) { return 0; }
int ftruncate(int f, off_t l) { return ftruncate64(f, l); }
pid_t getpgrp(void) { return getpgid(0); }
int pause(void) { return poll(NULL, 0, -1); }
/* syscall() with a number made for another kernel: "not implemented" instead of the end of the program */
long syscall(long n, ...)
{
	REAL(long, syscall, long, ...);
	va_list v; va_start(v, n); long a[6]; for (int i = 0; i < 6; i++) a[i] = va_arg(v, long); va_end(v);
	/* from 394 up: memory keys, statx, the calls with a 64 bit time, processes and files of newer kernels: all of them have an older way */
	if (n >= 394 ? n < 0xF0000 : n >= 0 && INTERZISE[n >> 5] >> (n & 31) & 1) { errno = ENOSYS; return -1; }
	return real_syscall(n, a[0], a[1], a[2], a[3], a[4], a[5]);
}

/* ------------------------------------------------------------------ programs */
static void scoate_urma(char *c) { for (char *e = c + strlen(c); e > c && (e[-1] == '\n' || e[-1] == ' ' || e[-1] == '\r'); ) *--e = 0; }

/* the environment of the child always has what it needs to find the root again (some programs start their children with an empty one) */
static char **mediu(char *const e[], char **v, char *x)
{
	static const char *const chei[] = {"HDS_RAD=", "HDS_LDSO=", "HDS_LIBP=", "HDS_PRE=", NULL};
	const char *val[] = {RAD, LDSO, LIBP, PRE};
	int k = 0;
	for (int i = 0; chei[i]; i++) { v[k++] = x; x += sprintf(x, "%s%s", chei[i], val[i]) + 1; }
	for (int i = 0; e && e[i]; i++) {
		int al = 0;
		for (int j = 0; chei[j]; j++) al |= !strncmp(e[i], chei[j], strlen(chei[j]));
		if (!al) v[k++] = e[i];
	}
	v[k] = NULL;
	return v;
}
static int numara(char *const a[]) { int n = 0; while (a && a[n]) n++; return n; }

/* writes in v the command that starts the program p; 0 = it can not be started, with errno; no malloc: also called between vfork and exec */
static int comanda(const char *p, char *const a[], const char **v, char *t)
{
	REAL(int, open64, const char *, int, ...);
	int k = 0, n = numara(a);
	const char *m = cale(p, t); t += P;
	if (m[0] != '/' || !strncmp(m, RAD, NR)) {
		if (access(p, X_OK)) return 0;
		int f = real_open64(m, O_RDONLY | O_CLOEXEC);
		if (f < 0) return 0;
		ssize_t c = read(f, t, 255); close(f);
		if (c < 0) return 0;
		t[c] = 0;
		if (!strcmp(m, LDSO)) { v[k++] = m; for (int i = 1; i < n; i++) v[k++] = a[i]; v[k] = NULL; return k; }
		v[k++] = LDSO; v[k++] = "--library-path"; v[k++] = LIBP;
		if (*PRE) { v[k++] = "--preload"; v[k++] = PRE; }
		if (c > 2 && t[0] == '#' && t[1] == '!') {
			char *l = strchr(t, '\n'); if (l) *l = 0;
			char *s = t + 2; while (*s == ' ' || *s == '\t') s++;
			scoate_urma(s);
			char *x = strpbrk(s, " \t"); if (x) { *x++ = 0; while (*x == ' ' || *x == '\t') x++; }
			t += 256;
			v[k++] = "--argv0"; v[k++] = s; v[k++] = cale(s, t);
			if (x && *x) v[k++] = x;
			v[k++] = p;
		} else if (c > 3 && !memcmp(t, "\177ELF", 4)) {
			v[k++] = "--argv0"; v[k++] = n ? a[0] : p; v[k++] = m;
		} else { v[k++] = "--argv0"; v[k++] = "sh"; v[k++] = cale("/bin/sh", t + 256); v[k++] = p; }
		for (int i = 1; i < n; i++) v[k++] = a[i];
	} else { v[k++] = m; for (int i = 1; i < n; i++) v[k++] = a[i]; }
	v[k] = NULL;
	return k;
}
#define PREGATESTE(p, a, e) ini(); const char **v = alloca(sizeof(char *) * (numara(a) + 16)); char *t = alloca(3 * P); \
	char **me = alloca(sizeof(char *) * (numara(e) + 6)); char *x = alloca(sizeof RAD + sizeof LDSO + sizeof LIBP + sizeof PRE + 64); \
	int k = comanda(p, a, v, t); mediu(e, me, x)

int execve(const char *p, char *const a[], char *const e[])
{
	REAL(int, execve, const char *, char *const *, char *const *);
	PREGATESTE(p, a, e);
	return k ? real_execve(v[0], (char **)v, me) : -1;
}
int execv(const char *p, char *const a[]) { return execve(p, a, environ); }

static int cauta(const char *f, char *o)
{
	if (strchr(f, '/')) { snprintf(o, P, "%s", f); return 1; }
	const char *c = getenv("PATH") ?: "/usr/sbin:/usr/bin:/sbin:/bin";
	while (*c) {
		size_t n = strcspn(c, ":");
		if (n && n + strlen(f) + 2 < P) { memcpy(o, c, n); o[n] = '/'; strcpy(o + n + 1, f); if (!access(o, X_OK)) return 1; }
		c += n; if (*c) c++;
	}
	errno = ENOENT;
	return 0;
}
int execvpe(const char *f, char *const a[], char *const e[]) { char p[P]; return cauta(f, p) ? execve(p, a, e) : -1; }
int execvp(const char *f, char *const a[]) { return execvpe(f, a, environ); }
#define LISTA(ap, a0) int n = 1; va_list ap, aq; va_start(ap, a0); va_copy(aq, ap); while (va_arg(aq, char *)) n++; va_end(aq); \
	char **a = alloca(sizeof(char *) * (n + 1)); a[0] = (char *)a0; for (int i = 1; i <= n; i++) a[i] = va_arg(ap, char *)
int execl(const char *p, const char *a0, ...) { LISTA(ap, a0); va_end(ap); return execve(p, a, environ); }
int execlp(const char *p, const char *a0, ...) { LISTA(ap, a0); va_end(ap); return execvp(p, a); }
int execle(const char *p, const char *a0, ...) { LISTA(ap, a0); char **e = va_arg(ap, char **); va_end(ap); return execve(p, a, e); }

int posix_spawn(pid_t *pid, const char *p, const posix_spawn_file_actions_t *fa, const posix_spawnattr_t *at, char *const a[], char *const e[])
{
	REAL(int, posix_spawn, pid_t *, const char *, const posix_spawn_file_actions_t *, const posix_spawnattr_t *, char *const *, char *const *);
	PREGATESTE(p, a, e);
	return k ? real_posix_spawn(pid, v[0], fa, at, (char **)v, me) : errno;
}
int posix_spawnp(pid_t *pid, const char *f, const posix_spawn_file_actions_t *fa, const posix_spawnattr_t *at, char *const a[], char *const e[])
{
	char p[P];
	return cauta(f, p) ? posix_spawn(pid, p, fa, at, a, e) : ENOENT;
}
int system(const char *c)
{
	if (!c) return 1;
	pid_t pid; int st; char *a[] = {"sh", "-c", (char *)c, NULL};
	if (posix_spawn(&pid, "/bin/sh", NULL, NULL, a, environ)) return -1;
	while (waitpid(pid, &st, 0) < 0) if (errno != EINTR) return -1;
	return st;
}
static struct copil { FILE *f; pid_t pid; } copii[64];
FILE *popen(const char *c, const char *m)
{
	int rd = m[0] == 'r', fd[2]; pid_t pid; char *a[] = {"sh", "-c", (char *)c, NULL};
	if (pipe2(fd, O_CLOEXEC)) return NULL;
	posix_spawn_file_actions_t fa; posix_spawn_file_actions_init(&fa);
	posix_spawn_file_actions_adddup2(&fa, fd[rd], rd);
	int r = posix_spawn(&pid, "/bin/sh", &fa, NULL, a, environ);
	posix_spawn_file_actions_destroy(&fa);
	close(fd[rd]);
	if (r) { close(fd[!rd]); errno = r; return NULL; }
	FILE *f = fdopen(fd[!rd], rd ? "r" : "w");
	for (int i = 0; i < 64; i++) if (__sync_bool_compare_and_swap(&copii[i].f, NULL, f)) { copii[i].pid = pid; break; }
	return f;
}
int pclose(FILE *f)
{
	int st = -1;
	for (int i = 0; i < 64; i++) if (copii[i].f == f) {
		pid_t pid = copii[i].pid; copii[i].f = NULL; fclose(f);
		while (waitpid(pid, &st, 0) < 0) if (errno != EINTR) return -1;
		return st;
	}
	fclose(f);
	return -1;
}

/* glibc reads /etc/resolv.conf by itself; repara_libc.py writes there /proc/self/fd/77, a name of the same length */
__attribute__((constructor)) static void incepe_program(void)
{
	ini();
	if (!NR || fcntl(FD_DNS, F_GETFD) >= 0) return;
	int f = open64("/etc/resolv.conf", O_RDONLY | O_CLOEXEC);
	if (f >= 0) { dup3(f, FD_DNS, O_CLOEXEC); close(f); }
}
