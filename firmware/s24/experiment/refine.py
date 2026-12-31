#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Emit offline, instrumented photo-replay sources. No release writes."""
from pathlib import Path
import sys

root=Path(__file__).resolve().parents[3]
out=Path(sys.argv[1])
width=int(sys.argv[2])
if width not in (16,32,64,128):
    raise ValueError('Subtile must divide 128, fit in an 8-bit mask and align with cells')
def replace(source,old,new):
    if source.count(old)!=1:
        raise ValueError('Unexpected reference source '+old[:40])
    return source.replace(old,new)

src=(out/'js.color.c').read_text()
src=replace(src,'#define SF_TILE 128',f'''#define SF_TILE 128
#define SF_SUB {width}
static unsigned long long full,coarse,fine,runs,blocks;
#include <stdio.h>
void report(void) {{
    printf("photo_pixels=%llu original_mix=%llu candidate_mix=%llu tiles=%llu runs=%llu\\n",
           full,coarse,fine,blocks,runs);
}}
''')
# Keep the original one-byte-per-tile layout. One bit for each subtile.
a=src.index('    int cells=SF_TILE>>f->bits;')
b=src.index('    f->halo_index=y;',a)
src=src[:a]+'''    int cells=SF_SUB>>f->bits;
    for (int x=0,k=0;x<f->gw;x+=cells,k++)
    {
        int end=SF_MIN(x+cells,f->gw-1);
        unsigned peak=0;
        for (int j=SF_MAX(0,x-1);j<=end;++j)
            if (peak<f->tmp[j]) peak=f->tmp[j];
        int i=k/(SF_TILE/SF_SUB),bit=k%(SF_TILE/SF_SUB);
        if (!bit) active[i]=0;
        if (peak*f->halo_gain>=2048) active[i]|=1u<<bit;
    }
'''+src[b:]
a=src.index('        if (lit) sf_mix(')
b=src.index('    }\n    f->seed=seed;',a)
src=src[:a]+'''        /* Benchmark counter for the unmodified 128-pixel decision, reconstructed
         * conservatively from the same source sums by preserved OR flags. */
        if (f->w==5184) {
            full+=count;blocks++;
            if (legacy[lo&1][x/SF_TILE]|legacy[hi&1][x/SF_TILE]) coarse+=count;
        }
        for (int off=0;off<count;)
        {
            unsigned use=(lit>>(off/SF_SUB))&1u;
            int end=off+SF_SUB;
            while (end<count && ((lit>>(end/SF_SUB))&1u)==use) end+=SF_SUB;
            end=SF_MIN(end,count);
            int length=end-off, xx=x+off;
            if (f->w==5184) {runs++;if (use) fine+=length;}
            if (use) sf_mix(top+xx,bottom+xx,spread,length,s*2-mix,mix,s,shift);
#ifdef SF21_FAST
            sf_tint(f,p+4*xx,dst+3*xx,detail+off,use?spread:(f->mono?dark:0),length);
#else
            sf_tint(f,p+4*xx,dst+3*xx,detail+off,use?spread:dark,length);
#endif
            off=end;
        }
'''+src[b:]
# Reference flags for the single-image counter only. No effect on arithmetic.
src=replace(src,'    int cells=SF_SUB>>f->bits;', '''    int oldcells=SF_TILE>>f->bits;
    for (int x=0,i=0;x<f->gw;x+=oldcells,i++) {
        unsigned any=0;
        int end=SF_MIN(x+oldcells,f->gw-1);
        for (int j=SF_MAX(0,x-1);j<=end;++j) any|=f->tmp[j];
        legacy[y&1][i]=any*f->halo_gain>=2048;
    }
    int cells=SF_SUB>>f->bits;''')
src=replace(src,'static void sf_halo_line(','''static unsigned char legacy[2][SF_TILES];
static void sf_halo_line(''')
if width==128:
    # Independent control test. Do not change the original mask decision.
    # For full-size images only, step centres are 8 pixels apart. In the
    # interior, x=4+8*i+j gives t=2*j+1 and endpoints a[i],a[i+1].
    src=(out/'js.color.c').read_text()
    src=replace(src,'static void sf_halo_line(','''#include <stdio.h>
static unsigned long long positions,flat;
void report(void) {
    printf("halo_positions=%llu constant=%llu\\n",positions,flat);
}
static void sf_halo_line(''')
    src=replace(src,'''    int s=f->step;
    for (int x=0;x<f->w;++x)
    {
        int u=x+s/2;''','''    int s=f->step;
    if (s==8 && f->w>=8 && !(f->w&7)) {
        positions+=f->w;
        flat+=8;
        for (int j=0;j<4;j++) {
            out[j]=f->tmp[0];
            out[f->w-1-j]=f->tmp[f->gw-1];
        }
        for (int i=0;i<f->gw-1;i++) {
            int a=f->tmp[i],b=f->tmp[i+1];
            uint16_t *row=out+4+8*i;
            if (a==b) {
                flat+=8;
                for (int j=0;j<8;j++) row[j]=(uint16_t)a;
            } else {
                int v=15*a+b+8,delta=2*(b-a);
                for (int j=0;j<8;j++,v+=delta)
                    row[j]=(uint16_t)(v>>4);
            }
        }
    } else for (int x=0;x<f->w;++x)
    {
        int u=x+s/2;''')
(out/'refined.c').write_text(src)
# Avoid the historical harness's two 52 MiB RGB dumps.
replay=(root/'private/organization/s20-inspect/replay/replay.c').read_text()
for old in ('FILE *src=output(argv[4],"input.rgb"),*dst=output(argv[4],"camera.rgb");',
            'assert(fwrite(data,1,n,src)==n);','assert(fwrite(data,1,n,dst)==n);',
            'assert(fclose(src)==0);assert(fclose(dst)==0);'):
    replay=replace(replay,old,'')
replay=replace(replay,'    return 0;','    extern void report(void); report(); return 0;')
(out/'check.c').write_text(replay)
