/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef ML_STUDIO_FILM_COLOR_H
#define ML_STUDIO_FILM_COLOR_H

#define FILM_BIN_SIZE 215686u
#define FILM_MAX_EDGE 5184u

/* The RGB888 processor has no global mutable state. One active stream
 * needs two distinct, 4-byte-aligned buffers owned by its caller:
 * work (size from film_workspace) and the immutable 01.BIN..10.BIN. */
unsigned film_workspace(unsigned width, unsigned height); /* 0 = invalid */
int film_init(void *work, unsigned bytes, const void *bin, unsigned len,
              unsigned id, unsigned width, unsigned height); /* 1 = success */

/* Send exactly height scanlines in order, then NULL to flush.
 * Each src and dst must have room for width * 3 bytes and must not
 * overlap work or bin. They may be the same scanline buffer.
 * Return 1 = produced a complete line, 0 = filling lookahead, -1 = error.
 * Stop once height lines have been produced. */
int film_row(void *work, const unsigned char *src, unsigned char *dst);

#endif
