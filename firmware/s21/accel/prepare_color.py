#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Build S21 from the unchanged S15 C reference in a scratch directory."""
from pathlib import Path
import sys,json
here=Path(__file__).resolve().parent
old=here/'../../s15/color'
src=(old/'color.c').read_text()
def edit(before,after):
    global src
    if src.count(before)!=1:raise RuntimeError(before[:64])
    src=src.replace(before,after)
asm=(here/'rows.S').read_text()
edit('#include "resume.h"','#include "resume.h"\n'+r'''
#if defined(__arm__) && !defined(__thumb__)
#define SF21_FAST
extern void sf21_store(const uint8_t *,uint32_t *,const uint32_t *,uint32_t *,
                       const uint16_t *,const uint16_t *);
__asm__(
'''+'\n'.join(json.dumps(s) for s in asm.splitlines(keepends=True))+'\n);\n#endif')
edit('    if (s==8)\n    {','''#ifdef SF21_FAST
    if (s==8 && w>=8 && !(w&7)) {
        if (!j) for (int t=0;t<w/8;t++) f->accum[t]=0;
        sf21_store(src,first,first+w,f->accum,sf_peak,sf_luma);
        row+=w;
        i=w/8;
    } else
#endif
    if (s==8)
    {''')
edit('#include "tint.inc"',(old/'tint.inc').read_text())
edit('extern void sf21_store(','''extern void sf21_sharp(const uint32_t *,uint16_t *,uint16_t *,int);
extern uint32_t sf21_detail(const uint8_t *,const uint16_t *,int *,int,
                            unsigned,uint32_t,const int16_t *,const uint16_t *);
extern void sf21_store(''')
edit('    uint16_t *local=f->local;', '''    uint16_t *local=f->local;
#ifdef SF21_FAST
    if (!(w&3) && n==7) {
        sf21_sharp(src,local,slot,w);
        return;
    }
#endif''')
edit('    const int16_t *sharpen=f->sharpen;', '''#ifdef SF21_FAST
    return sf21_detail(src,local,detail,count,scale,seed,f->sharpen,f->texture);
#else
    const int16_t *sharpen=f->sharpen;''')
edit('    return seed;','    return seed;\n#endif')
# Do not even load spread samples for a dark tile. The shared S15
# assembly macro still performs the identical lookup, clip and rounding.
edit(r'"    strb lr,[r1,#\\shift]\n"',r'"    strb lr,[r1],#1\n"')
edit(r'"    add r1,r1,#3\n"'+'\n','')
def emit(asm):
    return '\n'.join(json.dumps(s) for s in asm.splitlines(keepends=True))+'\n'
edit(r'".Lnextpixel:\n"',emit('''    cmp r3,#0
    bne .Lnextpixel
    ldr r3,[sp,#40]
.Lsf21dim:
    ldrb r8,[r0],#4
    ldrb r9,[r0,#-3]
    ldrb r10,[r0,#-2]
    ldr r8,[r4,r8,lsl #2]
    ldr r9,[r5,r9,lsl #2]
    ldr r10,[r6,r10,lsl #2]
    add ip,r8,r9
    add ip,ip,r10
    mov ip,ip,lsl #16
    mov ip,ip,lsr #16
    add ip,ip,ip,lsl #1
    add ip,r7,ip,lsl #1
    ldr r11,[r2],#4
    grade r8,0,0
    grade r9,1,0
    grade r10,2,0
    subs r3,r3,#1
    bne .Lsf21dim
    add sp,sp,#4
    pop {r4-r11,pc}
.Lnextpixel:
'''))
edit('        sf_tint(f,p+4*x,dst+3*x,detail,lit?spread:dark,count);','''#ifdef SF21_FAST
        sf_tint(f,p+4*x,dst+3*x,detail,lit?spread:(f->mono ? dark : 0),count);
#else
        sf_tint(f,p+4*x,dst+3*x,detail,lit?spread:dark,count);
#endif''')
Path(sys.argv[1]).with_suffix('.color.c').write_text(src)
