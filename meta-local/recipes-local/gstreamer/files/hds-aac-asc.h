/* Copyright (C) 2026 moneasoftware.com si hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 * AudioSpecificConfig: AOT, core rate, channels, then explicit SBR/PS extension.
 * ADTS describes the core AAC object, never the extension object 5 or 29.
 */
#ifndef HDS_AAC_ASC_H
#define HDS_AAC_ASC_H
#include <stddef.h>
#include <stdint.h>

struct hds_aac_bits {
    const uint8_t *bytes;
    size_t size;
    size_t bit;
};

static int hds_aac_read(struct hds_aac_bits *b, unsigned count, unsigned *value)
{
    unsigned n, out = 0;
    if (count > 24 || b->bit > b->size * 8 || count > b->size * 8 - b->bit)
        return 0;
    for (n = 0; n < count; ++n, ++b->bit)
        out = (out << 1) | ((b->bytes[b->bit / 8] >> (7 - b->bit % 8)) & 1);
    *value = out;
    return 1;
}

static int hds_aac_object(struct hds_aac_bits *b, unsigned *object)
{
    unsigned extra;
    if (!hds_aac_read(b, 5, object))
        return 0;
    if (*object != 31)
        return 1;
    if (!hds_aac_read(b, 6, &extra))
        return 0;
    *object = 32 + extra;
    return 1;
}

static int hds_aac_rate(struct hds_aac_bits *b, unsigned *index)
{
    static const unsigned rates[] = {96000, 88200, 64000, 48000, 44100, 32000, 24000, 22050, 16000, 12000, 11025, 8000, 7350};
    unsigned hz, n;
    if (!hds_aac_read(b, 4, index))
        return 0;
    if (*index < 13)
        return 1;
    if (*index != 15 || !hds_aac_read(b, 24, &hz))
        return 0;
    for (n = 0; n < sizeof(rates) / sizeof(rates[0]); ++n)
        if (rates[n] == hz) {
            *index = n;
            return 1;
        }
    return 0;
}

static int hds_aac_adts_config(const uint8_t *asc, size_t size, int mpeg2, uint8_t out[4])
{
    struct hds_aac_bits b = {asc, size, 0};
    unsigned object, rate, channels, extension_rate, ga_flags;
    if (!asc || !out || size < 2 || size > 64 ||
        !hds_aac_object(&b, &object) || !hds_aac_rate(&b, &rate) ||
        !hds_aac_read(&b, 4, &channels))
        return 0;
    if (object == 5 || object == 29) {
        if (!hds_aac_rate(&b, &extension_rate) || !hds_aac_object(&b, &object))
            return 0;
    }
    if (object < 1 || object > 4 || channels > 7 || !hds_aac_read(&b, 3, &ga_flags))
        return 0;
    out[0] = 0xff;
    out[1] = mpeg2 ? 0xf9 : 0xf1;
    out[2] = (uint8_t)(((object - 1) << 6) | (rate << 2) | (channels >> 2));
    out[3] = (uint8_t)((channels & 3) << 6);
    return 1;
}
#endif
