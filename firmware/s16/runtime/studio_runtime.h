/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef STUDIO_RUNTIME_H
#define STUDIO_RUNTIME_H

#include "mem.h"

enum studio_rt_role {
    ST_RT_CANON, ST_RT_DASH, ST_RT_MENU, ST_RT_POP, ST_RT_LIVE, ST_RT_VIEW,
    ST_RT_LAB, ST_RT_PRELOAD, ST_RT_COUNT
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
