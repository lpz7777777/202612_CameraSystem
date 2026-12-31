/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef STUDIO_RUNTIME_H
#define STUDIO_RUNTIME_H

#include "mem.h"

/* One owner per wait channel. Notifications may coalesce. The state
 * machines, never the number of wakes, determine the next action. */
enum studio_channel { ST_CH_WATCH, ST_CH_WORK, ST_CH_FILM_APPLY, ST_CH_COUNT };
void studio_event_listen(unsigned channel);
void studio_event_signal(unsigned channel);
void studio_event_wait(unsigned channel, unsigned ms);
enum studio_event {
    ST_EV_STATE=1, ST_EV_INPUT, ST_EV_PARAM_REQ, ST_EV_PARAM_DONE, ST_EV_FILM,
    ST_EV_CAPTURE, ST_EV_QUEUE, ST_EV_BEGIN, ST_EV_PAUSE, ST_EV_RELEASE,
    ST_EV_END, ST_EV_ALLOC, ST_EV_STOP, ST_EV_RETRY, ST_EV_SKIPPED, ST_EV_CARD
};
void studio_latency_record(unsigned lane,unsigned elapsed_us);
void studio_rt_trace(unsigned kind,unsigned a,unsigned b);
extern volatile unsigned studio_rt_live_bytes,studio_rt_spare_bytes;
unsigned studio_rt_photo_peak(void);
unsigned studio_rt_block_count(void);
extern volatile unsigned studio_rt_peak,studio_rt_denied;
extern volatile unsigned studio_paint_reuses,studio_paint_repairs;

enum studio_rt_role {
    ST_RT_CANON, ST_RT_DASH, ST_RT_MENU, ST_RT_POP, ST_RT_LIVE,
    ST_RT_LAB, ST_RT_COUNT
};
/* Query only. Do not spin or wait on these predicates. */
int studio_rt_can(int role);
int studio_rt_owner(void);
/* Incremented on the display task only, including A -> B -> A swaps. */
extern volatile unsigned studio_rt_flips;
extern volatile unsigned studio_rt_epoch;
extern volatile unsigned studio_rt_drops;
int studio_rt_commit(int role,unsigned epoch,unsigned flips,const void *page);
/* Task context only. Optional buffers use only the regular heap.
 * Failure is always possible; release the pointer exactly once. */
void *studio_rt_alloc(int role,unsigned bytes,int flags);
void studio_rt_free(void *ptr);

#endif
