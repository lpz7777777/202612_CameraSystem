/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef S38_BANDS_H
#define S38_BANDS_H
#include "bridge.h"
enum { S38_PITCH=S38_LINE, S38_BAND=8*S38_PITCH, S38_SEGMENT=S38_PIXELS/3 };
enum s38_state { S38_NEW, S38_FILL, S38_READY, S38_HELD, S38_DONE, S38_QUARANTINE };
struct s38_bands {
    void *work;
    uint8_t *band;
    uint32_t epoch, rows, serial, state;
    uint8_t tile[S38_TILE];
};
struct s38_view {
    const uint8_t *data;       /* first U of this segment, not the full row */
    uint32_t epoch, serial;    /* nonzero epoch per job, serial from 1 to 1296 */
    uint32_t pitch, x, y;      /* access 3456 bytes at each of 8 row starts */
};
/* One owner, serialized calls. No interrupt, DMA, queue or cache operations.
 * Start with zero-initialized state, a freshly initialized full image context,
 * and 32-byte aligned caller-owned output storage of at least S38_BAND bytes.
 * State, band, work (including LUT), source rows and views must be disjoint. */
int s38_open(struct s38_bands *,void *work,uint8_t *band,unsigned bytes,uint32_t epoch);
/* 0 for lookahead, 1 for an output row, 2 when a band is pending, -1 rejected.
 * While pending, call take + finish exactly three times before new input. */
int s38_push(struct s38_bands *,const uint8_t *src,unsigned bytes);
int s38_take(struct s38_bands *,struct s38_view *out);
/* drained=1 is a guarantee by the owner of complete release, never merely
 * a timeout, a callback, a queued cancellation, or the last byte observed.
 * drained=0 permanently pins this band. No reset or recovery by this API.
 * Return value is the resulting enum s38_state or -1 for a stale token. */
int s38_finish(struct s38_bands *,uint32_t epoch,uint32_t serial,int drained);
#endif
