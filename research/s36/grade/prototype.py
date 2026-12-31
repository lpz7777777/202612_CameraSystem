#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Single-film offline experiment. No device loader, packaging or release seal."""
from pathlib import Path
import sys
source,out=map(Path,sys.argv[1:3])
s=source.read_text()
s=s.replace('#include <stdint.h>','#include <stdint.h>\nstatic uint32_t sf36_cache[2048] __attribute__((used,aligned(32)));')
s=s.replace('    f->magic=SF_MAGIC;', """
    /* Black has zero luma; RGB=0 with luma=1 is not a valid key. */
    for(int j=0;j<2048;j+=4) sf36_cache[j]=0x01000000u;
    f->magic=SF_MAGIC;""")

def ins(t):
    return ''.join('"'+q.replace('\\','\\\\')+'\\n"\n' for q in t.strip('\n').splitlines())
a=s.index(ins('sf31_color_arm:'))
b=s.index(ins('.size sf31_color_arm, .-sf31_color_arm'),a)
v=s[a:b]
def replace(a,b,x):
    global v
    i=v.index(ins(a))
    j=v.index(ins(b),i)
    v=v[:i]+ins(x)+v[j:]

def final(clip):
    return f"""
    ldr r11,[r2],#4
    add r8,r8,r11,asr #16
    add r9,r9,r11,asr #16
    add r10,r10,r11,asr #16
    ldrb r8,[{clip},r8,asr #8]
    ldrb r9,[{clip},r9,asr #8]
    ldrb r10,[{clip},r10,asr #8]
    strb r8,[r1],#3
    strb r9,[r1,#-2]
    strb r10,[r1,#-1]
"""

def lookup(dim):
    slot='r11' if dim else 'r6'
    entry='    ldr ip,[r0],#4' if dim else '    ldr ip,[r0,#-4]'
    raw="""
    ldrb r8,[r0,#-4]
    ldrb r9,[r0,#-3]
    ldrb r10,[r0,#-2]
""" if dim else ''
    body=f"""
{entry}
    eor lr,ip,ip,lsr #11
    eor lr,lr,lr,lsr #17
    mov lr,lr,lsl #23
    add {slot},r6,lr,lsr #19
    ldr lr,[{slot}]
    cmp lr,ip
    ldmibeq {slot},{{r8-r10}}
    beq 1f
    str ip,[{slot}]{raw}
    add lr,r5,#1024
    ldr r8,[r4,r8,lsl #2]
    ldr r9,[r5,r9,lsl #2]
    ldr r10,[lr,r10,lsl #2]
    add ip,r8,r9
    add ip,ip,r10
    mov ip,ip,lsl #15
    add ip,r7,ip,lsr #14
"""
    for i in range(3):
        body+=f"""    ldrh lr,[ip,#{2*i}]
    subs lr,lr,lr,lsr #8
    cmpne lr,#65280
    addne r{i+8},lr,r{i+8},asr #17
    moveq r{i+8},lr
"""
    return body+f"""    stmib {slot},{{r8-r10}}
1:
"""

v=v.replace(ins('    add r6,r4,#2048'),ins('    ldr r6,=sf36_cache'))
replace('.macro sf26dim','.Ls31_dim4:', '.macro sf26dim\n'+lookup(True)+final('r3')+'.endm')
replace('.Ls31_lookup:','.Ls31_advance:', '.Ls31_lookup:\n'+lookup(False)+"""
    adr r4,.Ls31_sf25clip+160
    cmp r11,#0
    bgt .Ls31_bright
"""+final('r4'))
v=v.replace(ins('    sub r4,r5,#1024'),ins('    ldr r6,=sf36_cache\n    sub r4,r5,#1024'))
v=v.replace(ins('    add r6,r5,#2048'),'')
replace('.macro bright offset, shift, weight','.Ls31_bright:',r"""
.macro bright offset, shift, weight
    rsb lr,\offset,#65280
    mla lr,\weight,lr,r5
    add \offset,\offset,r11,asr #16
    add \offset,\offset,lr,asr #12
    ldrb lr,[r4,\offset,asr #8]
    strb lr,[r1],#1
.endm
""")
if sys.argv[3:]==['dark']:
    marker=ins('.Ls31_nextpixel:')
    v=v[:v.index(marker)]+s[a:b][s[a:b].index(marker):]
    v=v.replace(ins('    ldr r6,=sf36_cache'),ins('    add r6,r4,#2048'),1)
    v=v.replace(ins('    adr r3,.Ls31_sf25clip+160'),ins('    ldr r6,=sf36_cache\n    adr r3,.Ls31_sf25clip+160'))
out.write_text(s[:a]+v+s[b:])
