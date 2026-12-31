/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "bands.h"
_Static_assert(S38_ROWS%8==0 && S38_SEGMENT*3==S38_PIXELS, "band geometry");
int s38_open(struct s38_bands *s,void *work,uint8_t *band,unsigned bytes,uint32_t epoch)
{
    if (!s || s->state!=S38_NEW || !work || ((uintptr_t)work&3) ||
        !epoch || !band || ((uintptr_t)band&31) || bytes<S38_BAND) return -1;
    s->work=work;
    s->band=band;
    s->rows=0;
    s->serial=0;
    s->epoch=epoch;
    s->state=S38_FILL;
    return 0;
}
int s38_push(struct s38_bands *s,const uint8_t *src,unsigned bytes)
{
    if (!s || s->state!=S38_FILL || s->rows>=S38_ROWS) return -1;
    unsigned y=s->rows&7u;
    int r=s38_row(s->work,src,s->band+y*S38_PITCH,s->tile,bytes,S38_PITCH,S38_TILE);
    if (r!=1) return r;
    ++s->rows;
    if (y!=7) return 1;
    s->state=S38_READY;
    return 2;
}
int s38_take(struct s38_bands *s,struct s38_view *v)
{
    if (!s || !v || s->state!=S38_READY) return -1;
    unsigned x=(s->serial%3u)*S38_SEGMENT;
    *v=(struct s38_view){s->band+x*2,s->epoch,++s->serial,S38_PITCH,x,s->rows-8};
    s->state=S38_HELD;
    return 0;
}
int s38_finish(struct s38_bands *s,uint32_t epoch,uint32_t serial,int drained)
{
    if (!s || s->state!=S38_HELD || epoch!=s->epoch || serial!=s->serial)
        return -1;
    if (drained!=1) s->state=S38_QUARANTINE;
    else if (serial%3u) s->state=S38_READY;
    else s->state=s->rows==S38_ROWS?S38_DONE:S38_FILL;
    return s->state;
}
