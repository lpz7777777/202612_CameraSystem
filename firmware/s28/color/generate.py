#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Apply pinned S21 calibration and S28 exact accelerations to a scratch .color.c."""
from pathlib import Path
import json
import re
import subprocess
import sys

here=Path(__file__).resolve().parent
root=here.parents[1]
target=Path(sys.argv[1])
subprocess.run([sys.executable,'-B',root/'s21/experiment/calibrate.py',target],check=True)
src=target.read_text()

def replace(old,new,n=1):
    global src
    if src.count(old)!=n:
        raise ValueError('Unexpected S21 source: '+old[:72])
    src=src.replace(old,new)

def asm(s):
    return ''.join(json.dumps(x)+'\n' for x in s.splitlines(keepends=True))

# At full width reuse the space normally occupied by vertical, nearline and
# farline. These are transient during sf_halo_line and can share the output
# row being regenerated. Never borrow the previous row: it is still needed.
replace('uint16_t *halo[2], *texture, *grey;', '''uint16_t *halo[2], *texture;
    union { uint16_t *grey; unsigned wide; };''')
replace('    f->coord=f->vertical+f->gw;', '''    f->coord=f->vertical+f->gw;
#ifdef SF21_FAST
    const unsigned wide = width>=4096 && !(width&7) && f->step==8 && b[20]<=66;
    if (wide) f->coord=f->vertical;
#endif''')

# A 17-bit halfword index avoids a multiply-by-three in every RGB pixel.
# 3 * (32+32*33+32*1089) = 107808 < 131072. The signed Q8 correction
# is below 3072 in magnitude even for nonstandard BINs. There is no
# carry from the sum of the three low fields into the high 15 bits.
replace('    f->local=(uint16_t *)(f->coord+3*256);','''#ifdef SF21_FAST
    /* Reclaim grey after mono map creation. The additional 4084 bytes
     * for widened sharp values fit inside 8*gw bytes of transient data. */
    f->texture=(uint16_t *)(f->coord+3*256);
    f->grey=f->texture;
    f->local=f->texture+512;
    f->sharpen=(int16_t *)(f->local+width+1021);
    f->sharp_ring=f->local+width+2042;
    if (wide) {
        f->sharpen=(int16_t *)(f->local+2042);
        f->local+=4084;
        f->sharp_ring=f->local+width;
    }
#else
    f->local=(uint16_t *)(f->coord+3*256);''')
replace('    f->sharp_ring=f->grey+256;', '    f->sharp_ring=f->grey+256;\n#endif')
line='    for (int i=0;i<256;++i) f->texture[i]=sf_grain[i]*b[20];'
replace(line,'''#ifdef SF21_FAST
    if (!f->mono) for (int i=0;i<768;++i) {
        unsigned code=f->coord[i];
        f->coord[i]=((code & 65535u)*3u)|((code & 0xffff0000u)<<1);
    }
    for (int i=0;i<256;++i) ((uint32_t *)f->texture)[i]=sf_grain[i]*b[20];
    f->wide=wide; /* f->grey no longer used */
#else
'''+line+'''
#endif''')
replace('        f->sharpen[i]=128+d;', '''#ifdef SF21_FAST
        if (wide) {
            int32_t *packed=(int32_t *)f->sharpen;
            packed[i]=(128+d)*65536+32768;
            packed[-i]=(128-d)*65536+32768;
            continue;
        }
#endif
        f->sharpen[i]=128+d;''')
replace('    f->tmp=f->farline+f->gw;', '''    f->tmp=f->farline+f->gw;
#ifdef SF21_FAST
    if (wide) f->tmp=f->nearline;
#endif''')
replace('    sf_halo_band(f,y,f->near,f->near,f->nearline);', '''#ifdef SF21_FAST
    if (f->wide) {
        /* 4*gw halfwords in a row of 8*gw. All three are dead before
         * interpolation. tmp and both masks remain outside both rows. */
        f->vertical=(uint32_t *)f->halo[y&1];
        f->nearline=(uint16_t *)(f->vertical+f->gw);
        f->farline=f->nearline+f->gw;
    }
#endif
    sf_halo_band(f,y,f->near,f->near,f->nearline);''')
replace('extern uint32_t sf21_detail(','''extern uint32_t sf26_detail(const uint8_t *,const uint16_t *,int *,int,
                            unsigned,uint32_t,const int16_t *,const uint16_t *);
extern uint32_t sf21_detail(''')
replace('    return sf21_detail(src,local,detail,count,scale,seed,f->sharpen,f->texture);','''    if (f->wide) return sf26_detail(src,local,detail,count,scale,seed,f->sharpen,f->texture);
    return sf21_detail(src,local,detail,count,scale,seed,f->sharpen,f->texture);''')
replace(asm('''    mov ip,ip,lsl #16
    mov ip,ip,lsr #16
    add ip,ip,ip,lsl #1
    add ip,r7,ip,lsl #1
'''),asm('''    mov ip,ip,lsl #15
    add ip,r7,ip,lsr #14
'''),2)
replace(asm('    addne lr,lr,\\offset,asr #16\n'),asm('    addne lr,lr,\\offset,asr #17\n'))
a=src.index(asm('sf21_detail:\n'))+len(asm('sf21_detail:\n'))
b=src.index(asm('.ltorg\n'),a)+len(asm('.ltorg\n'))
src=src[:a]+asm((here/'detail.S').read_text())+src[b:]

# Interleave peak and luma in aligned 32-bit loads. Both nonnegative
# Q12 terms fit in the signed 16-bit operands of ARMv5TE's SMLABT.
constants=(root/'s11/color/constants.h').read_text()
def table(name):
    a=constants.split('sf_'+name+'[256] = {')[1].split('}')[0]
    v=list(map(int,re.findall(r'\d+',a)))
    assert len(v)==256 and max(v)<=4096
    return v
peak=table('peak')
luma=table('luma')
assert not any(peak[:185]) and not any(luma[:116])
packed=','.join(str(x+y*65536)+'u' for x,y in zip(peak,luma))
replace('#define SF21_FAST','#define SF21_FAST\nstatic const uint32_t sf25_light[256]={'+packed+'};')
replace('    return (sf_peak[peak]*sf_luma[y]+2048)>>12;','''#ifdef SF21_FAST
    return ((sf25_light[peak]&65535u)*(sf25_light[y]>>16)+2048)>>12;
#else
    return (sf_peak[peak]*sf_luma[y]+2048)>>12;
#endif''')
replace('sf_peak,sf_luma);','(const uint16_t *)sf25_light,(const uint16_t *)sf25_light);',2)
# Exact luma as Q12 instead of Q10. The existing highlight bias is also
# the rounding term for the first SMLABB. Each coefficient fits 16 bits.
replace(asm('    ldr r5,[sp,#40]\n    ldr r6,=218 | (732 << 16)\n    mov r7,#74\n'),
        asm('    mov r5,#2048\n    ldr r6,=872 | (2928 << 16)\n    mov r7,#296\n'))
replace(asm('    smulbb ip,r8,r6\n'),asm('    smlabb ip,r8,r6,r5\n'))
replace(asm('    add ip,ip,#512\n    mov ip,ip,lsr #10\n'),asm('    mov ip,ip,lsr #12\n'))
replace(asm('''    add r8,r8,r8
    add ip,ip,ip
    ldrh r8,[r4,r8]
    ldrh ip,[r5,ip]
    mov lr,#2048
    smlabb ip,r8,ip,lr
'''),asm('''    ldr r8,[r4,r8,lsl #2]
    ldr ip,[r4,ip,lsl #2]
    smlabt ip,r8,ip,r5
'''))
replace(asm('''    push {r4,r5}
    ldr r4,[sp,#64]
    ldr r5,[sp,#68]
    add ip,ip,ip
    add lr,lr,lr
    ldrh ip,[r4,ip]
    ldrh lr,[r5,lr]
    mov r4,#2048
    mla lr,ip,lr,r4
    pop {r4,r5}
    subs r11,r11,lr,lsr #12
'''),asm('''    ldr r11,[sp,#56]
    ldr ip,[r11,ip,lsl #2]
    ldr lr,[r11,lr,lsl #2]
    mov r11,#2048
    smlabt lr,ip,lr,r11
    ldr r11,[r3,#-4]
    subs r11,r11,lr,lsr #12
'''))
# The four-instruction test establishes a zero peak without building
# max(R,G,B). For bright pixels with low luminance, the merged table
# itself contains the zero luma coefficient.
replace(asm('''    cmp ip,#116
    str lr,[r1],#4
    blo 1f
    cmp r8,r9
    movlo r8,r9
    cmp r8,r10
    movlo r8,r10
    cmp r8,#185
    blo 1f
'''),asm('''    cmp r8,#185
    cmplo r9,#185
    cmplo r10,#185
    str lr,[r1],#4
    blo 1f
    cmp r8,r9
    movlo r8,r9
    cmp r8,r10
    movlo r8,r10
'''))
# Both positive Q12 inputs and the first halo gain fit signed halfwords.
replace(asm('    mla r11,lr,r11,ip\n'),asm('    smlabb r11,lr,r11,ip\n'))
# The full-width multiplication in the bright colour branch is unchanged.
replace(asm('    mla r5,r3,r5,r4\n'), asm('    smlabb r5,r3,r5,r4\n'),2)

# The no-halo path can safely clamp by a table. Upper bounds are 3072
# coordinate correction, 17335 sharp, 18449 noise and 128 rounding.
# The most extreme scaled sum stays in [-38860,104264].
assert max(map(int,re.findall(r'\d+',constants.split('sf_grain[256] = {')[1].split('}')[0])))<=492
assert max(map(int,re.findall(r'\d+',constants.split('sf_sharp[1021] = {')[1].split('}')[0])))<=7879
a=src.index(asm('    ldr r3,[sp,#40]\n.Lsf21dim:\n'))
b=src.index(asm('.Lnextpixel:\n'),a)
src=src[:a]+asm((here/'dim.S').read_text())+src[b:]
# Preserve original edge and partial tile behavior. Skip interpolation
# only if its upper bound is provably below one Q12 rounding threshold.
a=src.index('    int s=f->step;',src.index('static void sf_halo_line('))
b=src.index('    f->halo_index=y;',a)
src=src[:a]+(here/'halo.inc').read_text()+src[b:]
a=src.index('        if (lit) sf_mix(')
b=src.index('    }\n    f->seed=seed;',a)
src=src[:a]+'''        for (int off=0;off<count;) {
            unsigned use=lit&1u;
            int end=count;
            if (lit && lit!=15u) {
                end=off+32;
                while (end<count && ((lit>>((end-off)>>5))&1u)==use) end+=32;
                end=SF_MIN(end,count);
            }
            int length=end-off, xx=x+off;
            if (use) sf_mix(top+xx,bottom+xx,spread,length,s*2-mix,mix,s,shift);
#ifdef SF21_FAST
            sf_tint(f,p+4*xx,dst+3*xx,detail+off,use?spread:(f->mono?dark:0),length);
#else
            sf_tint(f,p+4*xx,dst+3*xx,detail+off,use?spread:dark,length);
#endif
            lit>>=length>>5;
            off=end;
        }
'''+src[b:]
from hot import prepare
src=prepare(src,asm)
from planes import build
target.write_text(build(src,asm))
