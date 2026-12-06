/* HD Satelit (hdsatelit.com, moneasoftware.com), 2026 */
/*
 * backtrace() pentru stiva din jurnal (lib/base/ebase.cpp, hdsStivaInJurnal) si din jurnalul de cadere (main/bsod.cpp).
 *
 * Cu glibc (toate receptoarele de pana acum) si cu orice biblioteca C care are <execinfo.h> (musl cu libexecinfo, cum il
 * pune reteta enigma2 pe musl), aici se include numai <execinfo.h>: nimic nu se schimba.
 * Fara <execinfo.h> (musl fara libexecinfo: linia veche cu nucleele 2.6.x, Dreambox DM800 si GI S8120) stiva se ia cu
 * _Unwind_Backtrace din libgcc, aceeasi derulare pe care o foloseste si backtrace() din glibc. Primul cadru e functia
 * care cheama backtrace() (de aceea functia de mai jos e mereu pusa in linie), ca la glibc, unde ebase.cpp si bsod.cpp
 * sar peste el.
 *
 * SPK0512B, 05.12.2026.
 *
 * SPK0512C, 05.12.2026: pe musl calea _Unwind_Backtrace se ia si cand <execinfo.h> exista. libexecinfo (pus de reteta
 * enigma2 pe musl) urca stiva cu __builtin_return_address(N), iar GCC 16.2 pe sh4 nu stie N > 0 („unsupported argument
 * to __builtin_return_address”, intoarce 0; pe mips nedovedit): stiva din jurnalul de cadere ar avea un singur cadru. Proba de rulare
 * in qemu-sh4 (oe-build/sh4-musl/fa-proba-rulare-musl.sh): prin _Unwind_Backtrace cadrele 0, 1, 2 sunt chiar f3, f2, f1.
 * Pe glibc nimic nu se schimba (backtrace() al glibc e tot _Unwind_Backtrace).
 */
#ifndef __lib_base_hdsstiva_h
#define __lib_base_hdsstiva_h

/* <stdint.h> intai: pe glibc aduce <features.h>, care defineste __GLIBC__ pentru intrebarea de mai jos */
#include <stdint.h>
#if defined(__GLIBC__) && __has_include(<execinfo.h>)
#include <execinfo.h>
#else
#include <unwind.h>

struct hdsStivaStare
{
	void **cadre;
	int numar;
	int maxim;
};

static inline _Unwind_Reason_Code hdsStivaPas(struct _Unwind_Context *context, void *arg)
{
	hdsStivaStare *s = static_cast<hdsStivaStare *>(arg);
	if (s->numar >= s->maxim)
		return _URC_END_OF_STACK;
	uintptr_t ip = _Unwind_GetIP(context);
	if (!ip)
		return _URC_END_OF_STACK;
	s->cadre[s->numar++] = reinterpret_cast<void *>(ip);
	return _URC_NO_REASON;
}

static inline __attribute__((always_inline)) int backtrace(void **cadre, int maxim)
{
	if (maxim <= 0)
		return 0;
	hdsStivaStare s = { cadre, 0, maxim };
	_Unwind_Backtrace(hdsStivaPas, &s);
	return s.numar;
}
#endif

#endif
