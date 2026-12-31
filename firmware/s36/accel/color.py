#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exact ARMv5TE updates to the S33 production kernel. Refuse unknown inputs."""
from pathlib import Path
import sys

p=Path(sys.argv[1])
s=p.read_text()
def ins(t):
    return ''.join('"'+q+'\\n"\n' for q in t.strip('\n').splitlines())

def change(old,new,count=1):
    global s
    if s.count(old)!=count:
        raise ValueError((old[:90],s.count(old),count))
    s=s.replace(old,new)

def body(a,b):
    i=s.index(ins(a))
    j=s.index(ins(b),i)
    return s[i:j]

# Horizontal/vertical rolling box. Reuse the dead source registers for
# two contiguous words of the outgoing row and both accumulator words.
# Preserve 4-pixel tails by entering a four-way strip at its remaining
# length. All read and write pointers stay inside the old guarded spans.
change(body('.Ls21sharp:','    pop {r4-r11,pc}'),ins("""
    sub ip,r3,r0
    movs ip,ip,lsl #26
    beq .Ls36x16
    cmp ip,#0x80000000
    beq .Ls36x8
    blo .Ls36x4
    b .Ls36x12
.macro s36four
    ldmia r0!,{r6-r9}
    ldmia r5!,{r10-r12,lr}
    add r4,r4,r10,lsr #24
    mov r10,r4
    sub r4,r4,r6,lsr #24
    add r4,r4,r11,lsr #24
    orr r10,r10,r4,lsl #16
    sub r4,r4,r7,lsr #24
    ldmia r1,{r6,r7}
    add r4,r4,r12,lsr #24
    mov r11,r4
    sub r4,r4,r8,lsr #24
    add r4,r4,lr,lsr #24
    orr r11,r11,r4,lsl #16
    sub r4,r4,r9,lsr #24
    ldmia r2,{r8,r9}
    add r6,r6,r10
    add r7,r7,r11
    sub r6,r6,r8
    sub r7,r7,r9
    stmia r1!,{r6,r7}
    stmia r2!,{r10,r11}
.endm
.Ls36x16:
    s36four
.Ls36x12:
    s36four
.Ls36x8:
    s36four
.Ls36x4:
    s36four
.purgem s36four
    cmp r0,r3
    blo .Ls36x16
"""))
# The caller requires a width divisible by eight, and all splits are
# multiples of 32. No remainder path, no new stack slot, same Q12 sums.
old=body('.L28mix:','    bgt .L28mix')
change(old,ins('.L28mix:\n.rept 2')+old.split('\n',1)[1].replace(ins('    subs r3,r3,#4'),'')+
       ins('.endr\n    subs r3,r3,#8'))


# Both wide variants consume complete octets only: the width, every
# 128-pixel tile and the 32-pixel halo subtiles are multiples of eight.
# The narrow kernels retain exact dispatch for arbitrary small tails.
for label,fn in [('.Ls31_','sf31_color_arm'),('.Ls31_s27','sf31p_color_arm')]:
    i=s.index(ins(fn+':'))
    block=s[i:]
    start=block.index(ins('    ldr ip,[sp,#40]'))
    stop=block.index(ins('.macro sf26dim'),start)
    change(block[start:stop],'')
    entry=label+'dim4:'
    change(body(entry,'.purgem sf26dim'),
           ins(entry+'\n.rept 8\n    sf26dim\n.endr'))
# Offset lookup already retires in R8/R9/R10 order. Give the final load
# a full independent issue slot before the first R/B comparison.
change(ins("""
    ldr r11,[r3],#4
    ldrb r8,[r0],#4
    ldrb r9,[r0,#-3]
    ldrb r10,[r0,#-2]
"""),ins("""
    ldrb r8,[r0],#4
    ldrb r9,[r0,#-3]
    ldrb r10,[r0,#-2]
    ldr r11,[r3],#4
"""),4)
p.write_text(s)
