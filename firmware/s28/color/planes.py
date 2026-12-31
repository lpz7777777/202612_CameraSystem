# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate an optional split-plane colour path without per-pixel dispatch."""
from pathlib import Path

def build(src,asm):
    def edit(a,b):
        nonlocal src
        if src.count(a)!=1: raise ValueError(a)
        src=src.replace(a,b)

    abi=(Path(__file__).resolve().parent.parent/'src/lab/lut_abi.inc').read_text()
    edit('static int sf_valid(const uint8_t *b, unsigned id)',abi+'''
static int sf27_overlap(uintptr_t a,unsigned n,uintptr_t b,unsigned m)
{
    return a<=b ? b-a<n : a-b<m;
}
static int sf27_layout(const struct sf27_view *v,uintptr_t work,unsigned bytes)
{
    if (v->magic!=SF27_MAGIC || !v->count || v->count>SF27_MAX) return 0;
    unsigned layer=0,blue=0;
    for (unsigned i=0;i<v->count;i++) {
        unsigned planes=v->planes[i];
        uintptr_t p=(uintptr_t)v->page[i];
        if (!p || (p&1) || !planes || planes>33-layer) return 0;
        unsigned n=planes*SF27_PLANE;
        if (p>UINTPTR_MAX-n || sf27_overlap(work,bytes,p,n) ||
            sf27_overlap((uintptr_t)v,sizeof(*v),p,n)) return 0;
        for (unsigned j=0;j<i;j++)
            if (sf27_overlap((uintptr_t)v->page[j],v->planes[j]*SF27_PLANE,p,n)) return 0;
        for (;blue<256 && ((blue+4)>>3)<layer+planes;blue++)
            if ((uintptr_t)v->blue[blue]!=p+(((blue+4)>>3)-layer)*SF27_PLANE) return 0;
        layer+=planes;
    }
    return layer==33 && blue==256;
}
static unsigned sf27_grey(const uint16_t *lut,const struct sf27_view *v,unsigned cell)
{
    if (!v) return lut[3369*cell];
    const uint16_t *line=(const uint16_t *)v->blue[cell<32 ? 8*cell : 255];
    return line[102*cell];
}
static int sf_valid(const uint8_t *b, unsigned id,const struct sf27_view *v)''')
    edit('''    for (unsigned i=0; i<FILM_BIN_SIZE; ++i)
        if (i<16 || i>=20) hash=(hash^b[i])*16777619u;''','''    for (unsigned i=0;i<64;i++)
        if (i<16 || i>=20) hash=(hash^b[i])*16777619u;
    for (unsigned i=0;i<(v?v->count:1u);i++) {
        const uint8_t *p=v?v->page[i]:b+64;
        unsigned n=v?v->planes[i]*SF27_PLANE:FILM_BIN_SIZE-64;
        for (unsigned j=0;j<n;j++) hash=(hash^p[j])*16777619u;
    }''')
    edit('len!=FILM_BIN_SIZE || bytes<sizeof','(len!=FILM_BIN_SIZE && len!=SF27_TAG) || bytes<sizeof')
    edit('    if (a<=d ? d-a<bytes : a-d<len) return 0;', '''    const struct sf27_view *v=len==SF27_TAG?(const struct sf27_view *)bin:0;
    unsigned span=v?sizeof(*v):FILM_BIN_SIZE;
    if (a>UINTPTR_MAX-bytes || d>UINTPTR_MAX-span || sf27_overlap(a,bytes,d,span)) return 0;
    if (v && (d%__alignof__(*v) || !sf27_layout(v,a,bytes))) return 0;''')
    edit('!sf_valid(b,id)','!sf_valid(b,id,v)')
    edit('    f->lut=(const uint16_t *)(b+64);','    f->lut=v?(const uint16_t *)v->blue:(const uint16_t *)(b+64);')
    edit('        const uint16_t *diagonal=f->lut+3369*(i>>3);','        unsigned cell=(unsigned)i>>3;')
    edit('diagonal[0]*(255-t)+diagonal[3369]*t','sf27_grey(f->lut,v,cell)*(255-t)+sf27_grey(f->lut,v,cell+1)*t')
    edit('                const uint16_t *p=f->lut+3369*cell;','')
    edit('p[0]*(2550-t)+p[3369]*t','sf27_grey(f->lut,v,cell)*(2550-t)+sf27_grey(f->lut,v,cell+1)*t')
    edit('    f->magic=SF_MAGIC;\n    return 1;\n}\n\nunsigned film_context_bytes',
         '    if (v && !f->mono) f->mono=2; /* 0 RGB, 1 mono, 2 split RGB */\n    f->magic=SF_MAGIC;\n    return 1;\n}\n\nunsigned film_context_bytes')
    edit('    if (f->mono)\n    {\n        for (int i=0;i<count;', '    if (f->mono==1)\n    {\n        for (int i=0;i<count;')
    edit('(f->mono?dark:0)','(f->mono==1?dark:0)')
    start=src.index('extern void sf_color_arm(')
    stop=src.index(');\n\n#endif',start)+3
    orig=src[start:stop]
    # The split variant exchanges one dependent ADD for a blue-plane load.
    # Both lookups are issued early and independently, with no new branch.
    split=orig.replace('sf_color_arm','sf27_color_arm').replace('.L','.Ls27')
    pattern=asm('''    ldr r10,[r6,r10,lsl #2]
    add ip,r8,r9
    add ip,ip,r10
    mov ip,ip,lsl #15
    add ip,r7,ip,lsr #14
''')
    assert split.count(pattern)==2
    split=split.replace(pattern,asm('''    ldr ip,[r7,r10,lsl #2]
    ldr r10,[r6,r10,lsl #2]
    add lr,r8,r9
    mov lr,lr,lsl #15
    add ip,ip,lr,lsr #14
'''))
    src=src[:stop]+split+src[stop:]
    edit('    sf_color_arm(src,dst,details,spreads,count,f->coord,f->lut,',
         '''    if (f->mono==2) sf27_color_arm(src,dst,details,spreads,count,f->coord,f->lut,
                 f->halo_gain,(const uint16_t *)sf25_light,(const uint16_t *)sf25_light);
    else sf_color_arm(src,dst,details,spreads,count,f->coord,f->lut,''')
    edit('        const uint16_t *p=lut+3*((r+g+b)&65535);',
         '''        const uint16_t *p=f->mono==2
            ? (const uint16_t *)((const unsigned char *const *)lut)[src[2]]+3*((r+g)&65535)
            : lut+3*((r+g+b)&65535);''')
    return src
