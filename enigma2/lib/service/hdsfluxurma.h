/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com */
#ifndef HDS_FLUX_URMA_H
#define HDS_FLUX_URMA_H

#include <stdint.h>
#include <limits.h>

namespace hdsfluxurma
{
inline int trecutMs(int64_t acum, int64_t atunci)
{
    if (atunci < 0 || acum < atunci) return -1;
    int64_t ms = (acum - atunci) / 1000;
    return ms > INT_MAX ? INT_MAX : (int)ms;
}

struct Cronologie
{
    int64_t inceput, salt;
    Cronologie() : inceput(-1), salt(-1) {}
    void porneste(int64_t acum) { inceput = acum; salt = -1; }
    void cauta(int64_t acum) { salt = acum; }
};
}
#endif
