/* SPDX-License-Identifier: GPL-2.0-or-later
 * Aligned little-endian UYVY specialization of s10/experiments/lv_row.c.
 * Input is Canon's own 1x LV page. Never transform an earlier output. */
#ifndef STUDIO_LV_ROW_H
#define STUDIO_LV_ROW_H
#include <stdint.h>

struct slv_map {
    uint8_t y[256];
    int8_t u[256],v[256];
    int16_t gain[256];
};

static void slv_prepare(struct slv_map *m,const uint8_t *table)
{
    for (unsigned i=0;i<256;i++)
    {
        m->y[i]=table[i];
        m->u[i]=(int8_t)table[256+i];
        m->v[i]=(int8_t)table[512+i];
        /* Division of a nonnegative number preserves S10 rounding. */
        m->gain[i]=(((int)(i^128)-128)*table[768]+32832)/128-256;
    }
}

static inline uint32_t slv_clamp(int v)
{
    if ((unsigned)(v+128)>255u) v=(v<0)?-128:127;
    return (uint8_t)v;
}

static __attribute__((noinline,optimize("O3"))) void slv_line(
    const uint32_t *restrict src,uint32_t *restrict dst,const struct slv_map *restrict m)
{
    for (int i=0;i<360;i++)
    {
        uint32_t p=src[i];
        unsigned a=(p>>8)&255,b=p>>24,j=(a+b)>>1;
        unsigned u=slv_clamp(m->gain[p&255]+m->u[j]);
        unsigned v=slv_clamp(m->gain[(p>>16)&255]+m->v[j]);
        dst[i]=u|((unsigned)m->y[a]<<8)|(v<<16)|((unsigned)m->y[b]<<24);
    }
}
#endif
