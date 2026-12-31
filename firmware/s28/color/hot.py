# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate S28 integer-identical vertical and halation kernels."""
from pathlib import Path

def prepare(src,asm):
    here=Path(__file__).resolve().parent
    def edit(a,b):
        nonlocal src
        if src.count(a)!=1:raise ValueError(a)
        src=src.replace(a,b)
    start=src.index(asm('.Lnextpixel:\n'))
    end=src.index(asm('.purgem grade\n'),start)
    src=src[:start]+asm((here/'light.S').read_text())+src[end:]
    edit('extern void sf21_sharp(','''extern void sf28_accum(uint32_t *,const uint16_t *,int,unsigned);
extern void sf28_mix(const uint16_t *,const uint16_t *,int *,int,unsigned);
__asm__(
'''+asm((here/'vertical.S').read_text())+''');
extern void sf21_sharp(''')
    edit('        for (int x=0;x<width;++x) f->vertical[x]+=gain*src[x];','''#ifdef SF21_FAST
        if (!(width&7) && !((uintptr_t)src&3)) sf28_accum(f->vertical,src,width,gain);
        else
#endif
        for (int x=0;x<width;++x) f->vertical[x]+=gain*src[x];''')
    edit('''    for (int x=0;x<width;++x)
        out[x]=(uint16_t)((f->vertical[x]*scale+(1u<<17))>>18);
    sf_box(out,f->tmp,width,a);
    sf_box(f->tmp,out,width,b);''','''    uint16_t *first=b ? out : f->tmp;
    for (int x=0;x<width;++x)
        first[x]=(uint16_t)((f->vertical[x]*scale+(1u<<17))>>18);
    if (!b) sf_box(f->tmp,out,width,a);
    else {
        sf_box(out,f->tmp,width,a);
        sf_box(f->tmp,out,width,b);
    }''')
    edit('            if (use) sf_mix(top+xx,bottom+xx,spread,length,s*2-mix,mix,s,shift);','''            if (use) {
#ifdef SF21_FAST
                if (s==8 && !(f->w&7))
                    sf28_mix(top+xx,bottom+xx,spread,length,(16-mix)|(mix<<16));
                else
#endif
                sf_mix(top+xx,bottom+xx,spread,length,s*2-mix,mix,s,shift);
            }''')
    return src
