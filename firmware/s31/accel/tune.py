#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""S31 exact final AC. Patch only the throwaway S30 JPEG build."""
import json
from pathlib import Path
def asm(src):
    return '\n'.join(json.dumps(k) for k in src.splitlines(keepends=True))
p=Path('jchuff.c')
s=p.read_text()
a=s.index(asm('    add r8,r1,#128\n'))
b=s.index(asm('    mov r2,r9\n    mvn r9,#15\n'),a)
s=s[:a]+asm("""    add r8,r1,#128
    mov r9,r8
    /* Consume exactly eight pairs of groups of four ACs. The
     * write-back pointer at a hit selects the lower word of its group. */
.rept 7
    ldmdb r8!,{r2,r3,ip,lr}
    orr r10,r2,r3
    orr r11,ip,lr
    orrs r10,r10,r11
    bne .Ls31last
.endr
    /* The DC amplitude has already been emitted. */
    ldmdb r8!,{r2,r3,ip,lr}
    orr r10,r3,r2,lsr #16
    orr r11,ip,lr
    orrs r10,r10,r11
    beq .Ls21eob
.Ls31last:
    cmp r11,#0
    moveq ip,r2
    moveq lr,r3
    addne r8,r8,#8
    cmp lr,#0
    moveq lr,ip
    addne r8,r8,#4
    movs lr,lr,lsr #16
    addeq r8,r8,#2
    addne r8,r8,#4
    add r1,r1,#2
""")+'\n'+s[b:]
p.write_text(s)
