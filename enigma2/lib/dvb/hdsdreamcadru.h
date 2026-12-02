/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only */
#ifndef HDS_DREAM_CADRU_H
#define HDS_DREAM_CADRU_H
#include <vector>
#include <sys/ioctl.h>
#include <linux/dvb/video.h>

namespace hdsdreamcadru {
inline std::vector<unsigned char> pachet(const std::vector<unsigned char> &cadru)
{
    if (cadru.size() < 8 || cadru.size() > 131072 || cadru[0] || cadru[1] || cadru[2] != 1)
        return {};
    std::vector<unsigned char> rez;
    if (cadru[3] == 0xb3)
        rez = {0, 0, 1, 0xe0, 0, 0, 0x80, 0, 0};
    else if (cadru[3] < 0xe0 || cadru[3] > 0xef)
        return {};
    rez.insert(rez.end(), cadru.begin(), cadru.end());
    rez[4] = rez[5] = 0;
    rez.insert(rez.end(), {0, 0, 1, 0xb7});
    rez.resize(rez.size() + 8192, 0);
    return rez;
}

/* The caller owns the decoder throughout this operation. No deferred stop may
 * reach the next service. Every exit restores the live input, including errors. */
template<class Operatii> bool inlocuieste(const std::vector<unsigned char> &date, Operatii &op)
{
    if (date.empty())
        return false;
    bool pornit = false;
    bool bun = op.comanda(VIDEO_SELECT_SOURCE, VIDEO_SOURCE_MEMORY);
    if (bun) bun = op.comanda(VIDEO_SET_STREAMTYPE, 0);
    if (bun) bun = pornit = op.comanda(VIDEO_PLAY, 0);
    if (bun) bun = op.comanda(VIDEO_CONTINUE, 0);
    if (bun) bun = op.comanda(VIDEO_CLEAR_BUFFER, 0);
    if (bun) bun = op.scrie(date);
    if (bun) op.asteapta();
    if (pornit && !op.comanda(VIDEO_STOP, 0)) bun = false;
    if (!op.comanda(VIDEO_SELECT_SOURCE, VIDEO_SOURCE_DEMUX)) bun = false;
    return bun;
}
}
#endif
