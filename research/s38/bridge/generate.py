#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reuse a pinned S36 color core in an independent, offline build."""
from pathlib import Path
from hashlib import sha256
here=Path(__file__).resolve().parent
root=here.parents[2]
s36=root/'private/organization/s36-tests/grade'
s35=root/'research/s35/bridge'
def once(s,x,y):
    if s.count(x)!=1:raise ValueError(x)
    return s.replace(x,y)
def generate(out):
    c=(s36/'jstream.color.c').read_bytes()
    if sha256(c).hexdigest()!='a56b1591fe4ce5890506819e33cef755112a204d1d0ebae7dab60755d4428ddb':
        raise ValueError('Unknown S36 color source')
    s=c.decode()
    # This is an independent second entry, smaller RGB images (thumbnails)
    # continue to use film_row. Keep every clamp, accumulation and delay.
    start=s.index('static __attribute__((noinline)) void sf_store(')
    render=s.index('static void sf_render(')
    stop=s.index('int film_row(')
    store=s[start:s.index('    int i=0;',start)]
    store=once(store,'sf_store(','sf38_store(')
    store+="""
    if (!j) for (int t=0;t<w/8;t++) f->accum[t]=0;
    s38_store(src,first,first+w,f->accum,sf25_light);
    row+=w;
"""
    store+=s[s.index('    for (int k=1;k<=r;++k) first',start):s.index('/* Horizontally clamped',start)]
    output=once(s[render:stop],'sf_render(struct sf_ctx *f, uint8_t *dst)',
               'sf38_render(struct sf_ctx *f, uint8_t *dst, uint8_t *tile)')
    left=output.index('#ifdef SF21_FAST\n            sf_tint')
    right=output.index('            lit>>=',left)
    output=output[:left]+"""            sf_tint(f,p+4*xx,tile,detail+off,use?spread:(f->mono==1?dark:0),length);
            /* xx and length are multiples of 32. Each local horizontal
             * 4:2:2 rounding phase is identical to the full-width phase. */
            s38_pack(tile,dst+2*xx,length);
"""+output[right:]
    h="""
#include "bridge.h"
_Static_assert(SF_TILE*3==S38_TILE, "tile length");
extern void s38_store(const uint8_t*,uint32_t*,const uint32_t*,uint32_t*,const uint32_t*);
extern void s38_pack(const uint8_t *,uint8_t *,unsigned);
"""
    tail="""
int s38_row(void *work,const uint8_t *src,uint8_t *dst,uint8_t *tile,
            unsigned in,unsigned out,unsigned scratch)
{
    if (!work || !dst || !tile || ((uintptr_t)work&3) || out<S38_LINE ||
        in!=(src?S38_LINE:0u) || scratch<S38_TILE) return -1;
    struct sf_ctx *f=sf_ctx_ptr(work);
    if (f->magic!=SF_MAGIC || f->w!=S38_PIXELS || f->h!=S38_ROWS ||
        f->step!=8 || f->gw!=S38_PIXELS/8 || f->next_out>=f->h ||
        ((src!=0)!=(f->next_in<f->h))) return -1;
    if (src) {
        sf38_store(f,src);
        if (f->next_in<=f->delay) return 0;
    }
    sf38_render(f,dst,tile);
    return 1;
}
"""
    (out/'candidate.c').write_text(s+h+store+output+tail)
    probe=(s35/'encode.c').read_text()
    probe=once(probe,'rgb[W*3], ','')
    i=probe.index('        for(unsigned row=0;row<8;row++){')
    j=probe.index('        for(unsigned t=0;t<3;t++){',i)
    probe=probe[:i]+'        assert(fread(band,1,sizeof(band),in)==sizeof(band));\n'+probe[j:]
    (out/'tiles.c').write_text(probe)
if __name__=='__main__':
    import sys
    generate(Path(sys.argv[1]))
