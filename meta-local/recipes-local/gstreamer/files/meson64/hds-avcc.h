/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 * Checked AVCDecoderConfigurationRecord (avcC) to Annex B conversion for dvbvideosink. */
#ifndef HDS_AVCC_H
#define HDS_AVCC_H
#include <stddef.h>
#include <stdint.h>
#include <string.h>

/* One group of parameter sets: count times (16-bit length, NAL of nal_type). Each length is checked before it is read.
 * *position <= size on entry and on return. */
static int hds_avcc_group(const uint8_t *data, size_t size, size_t *position,
    unsigned count, unsigned nal_type, uint8_t *output, size_t capacity, size_t *written)
{
    unsigned n;
    for (n = 0; n < count; ++n) {
        size_t length;
        if (size - *position < 2)
            return 0;
        length = ((size_t)data[*position] << 8) | data[*position + 1];
        *position += 2;
        if (!length || length > size - *position || (data[*position] & 31) != nal_type)
            return 0;
        if (*written > SIZE_MAX - length - 4)
            return 0;
        if (output) {
            if (*written > capacity || length + 4 > capacity - *written)
                return 0;
            memcpy(output + *written, "\0\0\0\1", 4);
            memcpy(output + *written + 4, data + *position, length);
            /* Level ceiling of the old sink, now on every SPS: header byte 0x67, baseline, main, extended or high,
             * level above 4.1 written as 4.1. Not for the Dream decoder of dreamone and dreamtwo (DREAMNEXTGEN,
             * Amlogic meson64; MES0412A): it sizes its buffers by the real level, as the sink upstream keeps it. */
#ifndef DREAMNEXTGEN
            if (nal_type == 7 && length >= 4 && data[*position] == 0x67) {
                uint8_t profile = data[*position + 1];
                if ((profile == 66 || profile == 77 || profile == 88 || profile == 100) &&
                    output[*written + 7] > 41)
                    output[*written + 7] = 41;
            }
#endif
        }
        *written += length + 4;
        *position += length;
    }
    return 1;
}

/* Every SPS and PPS of an avcC version 1 record, each behind a 4-byte start code. output=NULL only measures.
 * Returns 0 for a record shorter than 7 bytes, of another version, or with a truncated, empty or mistyped SPS/PPS.
 * Bytes after the PPS group (high profile fields, SPS extensions, padding) are ignored, as the old sink did.
 * avc3 records without parameter sets give 0 bytes and still return length_size (1 to 4, as written in the record). */
static int hds_avcc_decode(const uint8_t *data, size_t size, uint8_t *output,
    size_t capacity, size_t *written, unsigned *length_size)
{
    size_t position = 6;
    unsigned count;
    *written = 0;
    *length_size = 0;
    if (!data || size < 7 || data[0] != 1)
        return 0;
    if (!hds_avcc_group(data, size, &position, data[5] & 31, 7, output, capacity, written))
        return 0;
    if (position >= size)
        return 0;
    count = data[position++];
    if (!hds_avcc_group(data, size, &position, count, 8, output, capacity, written))
        return 0;
    *length_size = (data[4] & 3) + 1;
    return 1;
}
#endif
