/*
 * stat_cale.c - stat pe caile virtuale ale dvbfals: se cheama functia adevarata pe o cale model de acelasi fel
 * (/dev/null pentru dispozitive, / pentru dosare, /proc/version pentru nim_sockets).
 * Autor: Monea Software (moneasoftware.com) pentru HD Satelit (hdsatelit.com)
 *
 * Fisier separat, fara <sys/stat.h>: structurile difera intre variante (32/64 de biti, time64, __xstat vechi),
 * iar noi doar dam mai departe pointerul, fara sa-l citim. O functie care nu exista in libc-ul imaginii
 * (ex. __stat64_time64 pe x86_64, stat pe glibc < 2.33) nu e chemata niciodata de programele de acolo.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stddef.h>

const char *hds_cale_model(const char *p);

#define CALE(p) ({ const char *_m = hds_cale_model(p); _m ? _m : (p); })

#define STAT2(nume) \
	int nume(const char *p, void *b) \
	{ \
		static int (*r)(const char *, void *); \
		if (!r) r = dlsym(RTLD_NEXT, #nume); \
		if (!r) { errno = ENOSYS; return -1; } \
		return r(CALE(p), b); \
	}

#define XSTAT(nume) \
	int nume(int ver, const char *p, void *b) \
	{ \
		static int (*r)(int, const char *, void *); \
		if (!r) r = dlsym(RTLD_NEXT, #nume); \
		if (!r) { errno = ENOSYS; return -1; } \
		return r(ver, CALE(p), b); \
	}

#define STATAT(nume) \
	int nume(int d, const char *p, void *b, int fl) \
	{ \
		static int (*r)(int, const char *, void *, int); \
		if (!r) r = dlsym(RTLD_NEXT, #nume); \
		if (!r) { errno = ENOSYS; return -1; } \
		return r(d, CALE(p), b, fl); \
	}

#define FXSTATAT(nume) \
	int nume(int ver, int d, const char *p, void *b, int fl) \
	{ \
		static int (*r)(int, int, const char *, void *, int); \
		if (!r) r = dlsym(RTLD_NEXT, #nume); \
		if (!r) { errno = ENOSYS; return -1; } \
		return r(ver, d, CALE(p), b, fl); \
	}

STAT2(stat)
STAT2(stat64)
STAT2(lstat)
STAT2(lstat64)
STAT2(__stat64_time64)
STAT2(__lstat64_time64)
XSTAT(__xstat)
XSTAT(__xstat64)
XSTAT(__lxstat)
XSTAT(__lxstat64)
STATAT(fstatat)
STATAT(fstatat64)
STATAT(__fstatat64_time64)
FXSTATAT(__fxstatat)
FXSTATAT(__fxstatat64)

int statx(int d, const char *p, int fl, unsigned int masca, void *b)
{
	static int (*r)(int, const char *, int, unsigned int, void *);
	if (!r) r = dlsym(RTLD_NEXT, "statx");
	if (!r) { errno = ENOSYS; return -1; }
	return r(d, CALE(p), fl, masca, b);
}
