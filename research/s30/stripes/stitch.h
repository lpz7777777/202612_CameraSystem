/* SPDX-License-Identifier: GPL-2.0-or-later
 * Research only. No hardware or file operations. A sink must accept exactly
 * n bytes or report failure. Nonzero means all n were accepted. A writer
 * returning a byte count must be wrapped with an exact-length comparison.
 * Discard the whole candidate on any error.
 * Caller writes SOI + verified APP metadata first. This emits DQT through EOI.
 */
#ifndef STUDIO_STITCH_H
#define STUDIO_STITCH_H
typedef int (*st_sink)(void *opaque, const unsigned char *p, unsigned n);
struct stitch {
    st_sink sink;
    void *opaque;
    unsigned rows, next, word, bits, pos, state;
    int dc[3];
    unsigned char buffer[1024];
};

unsigned st_size(void);
int st_start(struct stitch *s, unsigned rows, st_sink sink, void *opaque);
int st_band(struct stitch *s, unsigned number, const unsigned char *jpeg, unsigned len);
/* Experimental trusted-encoder path. last is exactly the matching final 16x8
 * UYVY MCU, tightly packed. Requires bit-exact Q95 ISLOW and complete input!
 * Returns 2 for fast copy, 1 for checked fallback, 0 for fatal error. */
int st_band_trusted(struct stitch *s, unsigned number, const unsigned char *jpeg,
                    unsigned len, const unsigned char last[256]);
int st_finish(struct stitch *s);
#endif
