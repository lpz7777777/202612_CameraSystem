/* Offline DIGIC V experiment. No camera hooks. SPDX-License-Identifier: GPL-2.0-or-later */
#include <stdint.h>

/* Packed LUT: 256 Y bytes, 256 signed U offsets, 256 signed V offsets,
 * unsigned Q1.7 chroma gain. No signed-char or negative-shift assumptions. */
static int signed8(unsigned x) { return (int)(x ^ 128u) - 128; }

static uint8_t color(uint8_t byte, unsigned gain, int tint)
{
    /* Bias into the nonnegative range before round-to-nearest. */
    int value = (signed8(byte) * (int)gain + 32768 + 64) / 128 - 256 + tint;
    return (uint8_t)(value < -128 ? -128 : value > 127 ? 127 : value);
}

/* Process ONE active row, not pitch/padding. Caller supplies a separate
 * 769-byte LUT and two buffers of the requested size. No in-place use. */
int lv_row(const uint8_t *src, uint8_t *dst, unsigned bytes, const uint8_t *table)
{
    if (!src || !dst || !table || (bytes & 3u)) return 0;
    uintptr_t a = (uintptr_t)src, b = (uintptr_t)dst;
    if ((a < b ? b - a : a - b) < bytes) return 0;
    unsigned gain = table[768];
    for (; bytes; bytes -= 4, src += 4, dst += 4)
    {
        unsigned y0 = src[1], y1 = src[3], avg = (y0 + y1) >> 1;
        dst[0] = color(src[0], gain, signed8(table[256 + avg]));
        dst[1] = table[y0];
        dst[2] = color(src[2], gain, signed8(table[512 + avg]));
        dst[3] = table[y1];
    }
    return 1;
}
