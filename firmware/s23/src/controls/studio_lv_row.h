/* SPDX-License-Identifier: GPL-2.0-or-later
 * S19. Native signed UYVY. Same integer result as S16 for every pair.
 * In reduced mode write both lines directly. The DMA page is never read. */
#ifndef STUDIO_LV_ROW_H
#define STUDIO_LV_ROW_H
#include <stdint.h>

struct slv_map {
    uint8_t y[256];
    int8_t u[256],v[256];
    uint16_t gain[256];
    uint8_t clip[768];
    int gray;
};

static void slv_prepare(struct slv_map *m,const uint8_t *table)
{
    int gray=!table[768];
    for (int i=0;i<256;i++)
    {
        m->y[i]=table[i];
        m->u[i]=(int8_t)table[256+i];
        m->v[i]=(int8_t)table[512+i];
        gray &= !m->u[i] && !m->v[i];
        /* Signed gain in [-255,253] plus bias and [-128,127] tone.
         * Clip index is always in [1,764], including extreme tables. */
        m->gain[i]=(((i^128)-128)*table[768]+32832)/128+128;
    }
    m->gray=gray;
    for (int i=0;i<768;i++)
        m->clip[i]=(uint8_t)(i<256?-128:i>511?127:i-384);
}

static inline __attribute__((always_inline)) uint32_t slv_pair(
    uint32_t p, const struct slv_map *m, int gray)
{
    unsigned a=(p>>8)&255,b=p>>24,j=(a+b)>>1;
    uint32_t luma=((uint32_t)m->y[a]<<8)|((uint32_t)m->y[b]<<24);
    if (gray) return luma;
    unsigned u=m->clip[m->gain[p&255]+m->u[j]];
    unsigned v=m->clip[m->gain[(p>>16)&255]+m->v[j]];
    return luma | u | (v<<16);
}

static __attribute__((noinline,optimize("O3"))) void slv_line(
    const uint32_t *restrict src,uint32_t *restrict dst,const struct slv_map *restrict m,
    unsigned stride)
{
    /* Specialise once per row, not once per pixel pair. */
#define SLV_ROW(gray,dup) do { \
    for (int i=0;i<360;i++) { \
        uint32_t pixel=slv_pair(src[i],m,gray); \
        dst[i]=pixel; \
        if (dup) dst[i+360]=pixel; \
    } \
} while (0)
    if (m->gray)
    {
        if (stride==2) SLV_ROW(1,1);
        else SLV_ROW(1,0);
    }
    else
    {
        if (stride==2) SLV_ROW(0,1);
        else SLV_ROW(0,0);
    }
#undef SLV_ROW
}
#endif
