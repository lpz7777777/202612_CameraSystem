#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated ARM test using a private LUT, never writes the original BIN."""
from pathlib import Path
from hashlib import sha256
import sys
src,out,mode=sys.argv[1:]
s=Path(src).read_text()
assert sha256(s.encode()).hexdigest()=='a56b1591fe4ce5890506819e33cef755112a204d1d0ebae7dab60755d4428ddb'
assert mode in {'adjacent','vertex'}
def ins(t):
    return ''.join('"'+q.replace('\\','\\\\')+'\\n"\n' for q in t.strip('\n').splitlines())
def region(t,a,b):return t[t.index(ins(a)):t.index(ins(b),t.index(ins(a)))]
v0=region(s,'sf31_color_arm:', '.size sf31_color_arm, .-sf31_color_arm')
v=v0
if mode=='vertex':
    s=s.replace('#include <stdint.h>', '''#include <stdint.h>
static uint16_t pre37[35937*4] __attribute__((aligned(8)));
''',1)
    s=s.replace('((code & 65535u)*3u)', '((code & 65535u)*(wide && !v?1u:3u))')
    s=s.replace('    f->wide=wide;', '''    if (wide && !v && !f->mono) {
        for (unsigned i=0;i<35937;i++) {
            unsigned end=0;
            for (unsigned c=0;c<3;c++) {
                unsigned a=f->lut[i*3+c];
                unsigned y=a-(a>>8);
                pre37[i*4+c]=y;
                end|=y==0 || y==65280;
            }
            pre37[i*4+3]=end;
        }
        f->lut=pre37;
    }
    f->wide=wide;''')
    v=v.replace('add ip,r7,ip,lsr #14','add ip,r7,ip,lsr #12')
    v=v.replace('subs lr,lr,lr,lsr #8','cmp lr,#0')
else:
    v=v.replace(ins('    adr r3,.Ls31_sf25clip+160'),ins('''    sub sp,sp,#16
    mov ip,#0
    str ip,[sp,#12]
    adr r3,.Ls31_sf25clip+160'''))
    v=v.replace(ins('    ldr ip,[sp]'),ins('    ldr ip,[sp,#16]'),1)
    v=v.replace(ins('    add sp,sp,#4'),ins('    add sp,sp,#20'),1)
def fast(clip):
    if mode=='adjacent':
        code='''    ldr lr,[sp,#12]
    cmp lr,ip
    beq 1f
    str ip,[sp,#12]
'''
        for i in range(3):
            code+=f'''    ldrh lr,[ip,#{2*i}]
    subs lr,lr,lr,lsr #8
    cmpne lr,#65280
    mov lr,lr,lsl #1
    orrne lr,lr,#1
    str lr,[sp,#{4*i}]
'''
        code+='1:\n'
    else:
        code='''    ldrh lr,[ip,#6]
    cmp lr,#0
    bne 1f
'''
    code+='    ldr r11,[r2],#4\n'
    for i in range(3):
        if mode=='adjacent':
            code+=f'''    ldr lr,[sp,#{4*i}]
    movs lr,lr,lsr #1
    addcs lr,lr,r{i+8},asr #17
'''
        else:
            code+=f'''    ldrh lr,[ip,#{2*i}]
    add lr,lr,r{i+8},asr #17
'''
        code+=f'''    add r{i+8},lr,r11,asr #16
    ldrb r{i+8},[{clip},r{i+8},asr #8]
'''
    code+='''    strb r8,[r1],#3
    strb r9,[r1,#-2]
    strb r10,[r1,#-1]
'''
    return ins(code)
dim=region(v,'.macro sf26dim','.Ls31_dim4:')
old=region(dim,'    ldrh lr,[ip]','.endm')
if mode=='vertex':
    for clip in ['r3','r4']:
        piece=old.replace('[r3,','['+clip+',')
        assert v.count(piece)==1
        v=v.replace(piece,fast(clip)+ins('    b 2f\n1:')+piece+ins('2:'))
else:
    v=v.replace(old,fast('r3'))
v=v.replace(ins('    adr r3,.Ls31_sf25clip+160'),ins('    ldr r3,=.Ls31_sf25clip+160'))
Path(out).write_text(s.replace(v0,v))
