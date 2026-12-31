/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef S38_BRIDGE_H
#define S38_BRIDGE_H
#include <stdint.h>
enum { S38_PIXELS=5184, S38_ROWS=3456, S38_LINE=2*S38_PIXELS, S38_TILE=3*128 };
/* One freshly initialized film context must stay on this API until drain.
 * No I/O or waits. Each row has signed chroma U,Y0,V,Y1. Exactly one row is
 * consumed on non-NULL input. A return of 1 produces one output row, 0 only
 * fills lookahead and -1 rejects a call before it touches the running filter.
 * src and dst may be the same caller-owned row. Do not overlap work, LUT or
 * tile with either. All CPU buffers shall remain private, never in-flight.
 * A UYVY DMA lease must have been completed and CPU-visible before this call.
 */
int s38_row(void *work,const uint8_t *src,uint8_t *dst,uint8_t *tile,
            unsigned input_bytes,unsigned output_bytes,unsigned tile_bytes);
#endif
