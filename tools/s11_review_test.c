/* SPDX-License-Identifier: GPL-2.0-or-later
 * From project root:
 * gcc -std=gnu11 -O2 -Wall -Wextra -Werror tools/s11_review_test.c \
 *     firmware/s11/color/color.c -o /tmp/s11-review && /tmp/s11-review
 * Exercise review.inc and the production color engine, with a simulated
 * DIGIC V display and local LUT files. No actual LCD or memory addresses.
 */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "../firmware/s11/color/color.h"

enum { N = 720 * 480 / 2, EPOCH = 14 };
static struct {
    uint32_t left, image[N], right;
} screen;
static uint32_t original[N], other[N];
static struct vram_info {
    uint8_t *vram;
    int width, pitch, height;
} view;
static int on, ready, active_epoch, ticks, loads, allocations, remaining, delay;
static uintptr_t displayed;
enum fault { NORMAL, OFF, MOVED, STALE, REPLACED, BAD_TABLE, NO_TABLE, INVALID_LAYOUT };
static enum fault fault;

#define DISPLAY_IS_ON on
#define DISPLAY_STATEOBJ ready
#define YUV422_LV_BUFFER_DISPLAY_ADDR displayed
#define YUV422_LV_BUFFER_1 ((uintptr_t)screen.image)
#define YUV422_LV_BUFFER_2 ((uintptr_t)other)
#define YUV422_LV_BUFFER_3 ((uintptr_t)original)
#define CACHEABLE(p) ((void *)(p))
#define UNCACHEABLE(p) ((void *)(p))

static struct vram_info *get_yuv422_vram(void) { return &view; }
static void msleep(int n) { delay += n; }

static int lab_qr_valid(unsigned epoch)
{
    if (++ticks == 11) /* While grading the private snapshot */
    {
        if (fault == OFF) on = 0;
        if (fault == MOVED) displayed = YUV422_LV_BUFFER_2;
        if (fault == STALE) ++active_epoch;
        if (fault == REPLACED) screen.image[N-9] ^= 0x4000;
        if (fault == INVALID_LAYOUT) view.pitch += 16;
    }
    return epoch == (unsigned)active_epoch;
}

static void *lab_alloc(unsigned n)
{
    if (allocations == remaining) return NULL;
    ++allocations;
    return malloc(n);
}

static void *lab_load_lut(unsigned id)
{
    ++loads;
    if (fault == NO_TABLE) return NULL;
    char path[80];
    snprintf(path, sizeof(path), "firmware/s11/color/pack/%02u.BIN", id);
    FILE *f = fopen(path, "rb");
    assert(f);
    uint8_t *bin = malloc(FILM_BIN_SIZE);
    assert(bin && fread(bin, 1, FILM_BIN_SIZE, f) == FILM_BIN_SIZE);
    fclose(f);
    if (fault == BAD_TABLE) bin[310] ^= 1;
    return bin;
}

#include "../firmware/s11/review.inc"

static void reset(void)
{
    memcpy(screen.image, original, sizeof(original));
    displayed = YUV422_LV_BUFFER_1;
    screen.left = 0x13579bdf;
    screen.right = 0xfdb97531;
    view = (struct vram_info){(uint8_t *)screen.image, 720, 1440, 480};
    ready = on = 1;
    active_epoch = EPOCH;
    ticks = loads = allocations = delay = 0;
    remaining = 2;
    fault = NORMAL;
}

static void pristine(void)
{
    assert(screen.left == 0x13579bdf && screen.right == 0xfdb97531);
    assert(!memcmp(screen.image, original, sizeof(original)));
}

int main(void)
{
    /* Vary both pixel positions of each UYVY pair and alternate rows. */
    for (int i = 0; i < N; ++i)
    {
        unsigned y = 70 + i % 95;
        uint32_t u = (uint8_t)((i / 8) % 49 - 24);
        uint32_t v = (uint8_t)((i / 31) % 55 - 27);
        original[i] = u | (y << 8) | (v << 16) | ((y+23) << 24);
    }
    reset();
    assert(!lab_review(0, EPOCH) && !lab_review(11, EPOCH) && !lab_review(1, 0));
    view.pitch = 1472;
    assert(!lab_review(1, EPOCH));
    view.pitch = 1440;
    displayed = (uintptr_t)(screen.image+1);
    assert(!lab_review(1, EPOCH));
    displayed = YUV422_LV_BUFFER_2;
    assert(!lab_review(1, EPOCH));
    displayed = YUV422_LV_BUFFER_1;
    ready = 0;
    assert(!lab_review(1, EPOCH) && !loads);
    pristine();
    for (int f = OFF; f <= INVALID_LAYOUT; ++f)
    {
        reset();
        fault = (enum fault)f;
        int ret = lab_review(1, EPOCH);
        if (f == REPLACED) screen.image[N-9] ^= 0x4000;
        assert(ret == ((f == BAD_TABLE || f == NO_TABLE) ? -1 : 0));
        pristine();
    }
    for (int available = 0; available <= 1; ++available)
    {
        reset();
        remaining = available;
        assert(lab_review(1, EPOCH) < 0);
        pristine();
    }
    puts("PASS display guards, replaced frame, cancelled review, bad LUT, low memory");
    reset();
    uint8_t rgb[3*QR_PIXELS];
    qr_decode(screen.image, rgb);
    /* First pair contains signed chroma and different lumas. */
    int u = qr_chroma(original[0], original[QR_PIXELS]);
    int v = qr_chroma(original[0] >> 16, original[QR_PIXELS] >> 16);
    int y = qr_luma(original[0], original[QR_PIXELS]);
    assert(abs((int)rgb[0] - (int)(y+1.5748*v+.5)) <= 1);
    assert(abs((int)rgb[1] - (int)(y-.1873*u-.4681*v+.5)) <= 1);
    assert(abs((int)rgb[2] - (int)(y+1.8556*u+.5)) <= 1);
    qr_encode(screen.image, rgb, 0);
    for (int i = 0; i < QR_LCD_W; ++i)
        for (int k = 0; k < 32; k += 8)
        {
            int d = (int8_t)((screen.image[i] >> k) - (original[i] >> k));
            assert(abs(d) <= 2);
        }
    puts("PASS Rec.709 UYVY round-trip and two distinct luma positions");
    uint32_t checks[10];
    clock_t start = clock();
    for (unsigned id = 1; id <= 10; ++id)
    {
        reset();
        assert(lab_review(id, EPOCH) == 1 && delay >= 180 && delay <= 300);
        assert(screen.left == 0x13579bdf && screen.right == 0xfdb97531);
        assert(memcmp(screen.image, original, sizeof(original)));
        uint32_t digest = qr_digest(screen.image);
        for (unsigned j = 0; j < id-1; ++j) assert(checks[j] != digest);
        checks[id-1] = digest;
        int detail = 0, chromatic = 0;
        for (int i = 0; i < N; ++i)
        {
            uint32_t t = screen.image[i];
            detail += (t >> 24) == (((t >> 8) & 255) + 23);
            chromatic += (t & 0x00ff00ff) != 0;
        }
        assert(detail > N * 9/10 && (id == 10 ? !chromatic : chromatic > N / 2));
    }
    printf("PASS 10 looks, monochrome, luma detail, LCD bounds. Scratch %u bytes. "
           "Host CPU %.2f ms/frame (not camera timing).\n",
           (unsigned)(FILM_BIN_SIZE + 4*N + 3*QR_PIXELS + film_workspace(QR_PIXELS, QR_ROWS)),
           (clock() - start) * 100.0 / CLOCKS_PER_SEC);
    return 0;
}
