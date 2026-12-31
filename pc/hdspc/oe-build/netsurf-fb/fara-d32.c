/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * fara-d32.c: __aeabi_d2lz si __aeabi_d2ulz (double -> intreg pe 64 de biti) fara registrele VFP d16-d31, NUMAI pentru
 * constructia fara bitbake fa-netsurf.sh armv7ahf (NSF0512A, 05.12.2026). Compilatorul OE luat din constructia SF8008
 * are libgcc facut pentru cortexa15hf-neon-vfpv4, iar exact aceste doua functii folosesc d16-d18; pe ZGEMMA H8.2H Plus
 * (Cortex-A7 cu VFPv4-D16, fara NEON) binarul cadea cu „Illegal instruction” (masurat pe .110). Reteta OE nu are
 * nevoie de fisier: acolo libgcc e al masinii. Scrise cu operatii pe intregi (bitii numarului IEEE 754), fara FPU.
 */
#include <stdint.h>
#include <string.h>

static uint64_t biti(double d)
{
    uint64_t u;
    memcpy(&u, &d, sizeof(u));
    return u;
}

unsigned long long __aeabi_d2ulz(double a);
long long __aeabi_d2lz(double a);

unsigned long long __aeabi_d2ulz(double a)
{
    uint64_t u = biti(a);
    int e = (int)((u >> 52) & 0x7FF);
    uint64_t m = (u & 0xFFFFFFFFFFFFFull) | 0x10000000000000ull;
    int sh;

    if ((u >> 63) != 0 || e < 1023)
        return 0;                       /* negativ sau sub 1 */
    sh = e - 1075;                      /* exponentul fata de mantisa de 52 de biti */
    if (sh >= 12)
        return ~0ull;                   /* peste 2^64 (si NaN/infinit): saturat */
    return sh >= 0 ? m << sh : m >> -sh;
}

long long __aeabi_d2lz(double a)
{
    uint64_t u = biti(a);
    int neg = (int)(u >> 63);
    int e = (int)((u >> 52) & 0x7FF);
    uint64_t m = (u & 0xFFFFFFFFFFFFFull) | 0x10000000000000ull;
    uint64_t r;
    int sh;

    if (e < 1023)
        return 0;
    sh = e - 1075;
    if (sh >= 11)
        return neg ? INT64_MIN : INT64_MAX;
    r = sh >= 0 ? m << sh : m >> -sh;
    return neg ? -(long long)r : (long long)r;
}
