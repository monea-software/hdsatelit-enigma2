/* Copyright (C) 2026 moneasoftware.com si hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 * AudioSpecificConfig: AOT, core rate, channels, then explicit SBR/PS extension.
 * ADTS describes the core AAC object, never the extension object 5 or 29.
 */
#ifndef HDS_AAC_ASC_H
#define HDS_AAC_ASC_H
#include <stddef.h>
#include <stdint.h>
#include <string.h>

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

/* Channel configuration 0: the channels stand in a program config element (ISO/IEC 14496-3, 4.4.1.1), which an MP4 file
 * keeps in its header only. FFmpeg writes 5.1 and more this way since version 9. An ADTS header can only carry the number
 * of a standard configuration, and with 0 there no decoder knows the channels: no sound at all (X96 mini, a film with 5.1,
 * 30.12.2026). A decoder that knows the configuration takes the elements of each frame by their kind and order, so when
 * the element lists the same ones in the same order the header names that configuration. Returns 0 for any other layout.
 */
static unsigned hds_aac_pce_channels(struct hds_aac_bits *b)
{
    /* S = single channel, P = channel pair, L = low frequency, in the order of the frame */
    static const char *const standard[] = {"", "S", "P", "SP", "SPS", "SPP", "SPPL", "SPPPL"};
    char order[8];
    unsigned count[3], lfe, assoc, coupling, value, group, n, length = 0;
    if (!hds_aac_read(b, 4 + 2 + 4, &value))        /* instance tag, object, rate */
        return 0;
    for (group = 0; group < 3; ++group)             /* front, side, back */
        if (!hds_aac_read(b, 4, &count[group]))
            return 0;
    if (!hds_aac_read(b, 2, &lfe) || !hds_aac_read(b, 3, &assoc) || !hds_aac_read(b, 4, &coupling))
        return 0;
    if (!hds_aac_read(b, 1, &value) || (value && !hds_aac_read(b, 4, &value)) ||    /* mono mixdown */
        !hds_aac_read(b, 1, &value) || (value && !hds_aac_read(b, 4, &value)) ||    /* stereo mixdown */
        !hds_aac_read(b, 1, &value) || (value && !hds_aac_read(b, 3, &value)))      /* matrix mixdown */
        return 0;
    if (assoc || coupling)
        return 0;
    for (group = 0; group < 3; ++group)
        for (n = 0; n < count[group]; ++n) {
            if (length >= 6 || !hds_aac_read(b, 1, &value))
                return 0;
            order[length++] = value ? 'P' : 'S';
            if (!hds_aac_read(b, 4, &value))
                return 0;
        }
    for (n = 0; n < lfe; ++n) {
        if (length >= 6)
            return 0;
        order[length++] = 'L';
    }
    order[length] = 0;
    for (n = 1; n < sizeof(standard) / sizeof(standard[0]); ++n)
        if (!strcmp(order, standard[n]))
            return n;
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
    /* 12 is 7.1 with the pairs at the side and at the back: the elements of 7, the only one of the two ADTS can name */
    if (channels == 12)
        channels = 7;
    if (object < 1 || object > 4 || channels > 7 || !hds_aac_read(&b, 3, &ga_flags))
        return 0;
    /* frame length flag, depends on core coder (with a delay of 14 bits), extension flag */
    if (!channels && !(ga_flags & 2))
        channels = hds_aac_pce_channels(&b);
    out[0] = 0xff;
    out[1] = mpeg2 ? 0xf9 : 0xf1;
    out[2] = (uint8_t)(((object - 1) << 6) | (rate << 2) | (channels >> 2));
    out[3] = (uint8_t)((channels & 3) << 6);
    return 1;
}
#endif
