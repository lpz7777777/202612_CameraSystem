#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Patch only the private ARM946E-S build. Retain the IJG 10 rounding rules."""
from pathlib import Path
import re

def edit(old,new,count=1):
    global s
    if s.count(old)!=count:
        raise RuntimeError(old)
    s=s.replace(old,new)

# The row fast exit on reflection symmetry and the matching column exits
# are rare in grained images. For a symmetric row each of the four odd
# accumulators is exactly the rounding bias; its shifted value is zero.
# Columns with energy below the proven S28 threshold still exit early.
p=Path('fdct26.S')
s=p.read_text()
edit('    orrs r4,r8,r9\n    orrseq r4,r10,r11\n    beq 1f\n','')
i=s.index('    b 2f\n1:')
j=s.index('.endm',i)
s=s[:i]+s[j:]
edit('    orrs r4,r8,r9\n    orrseq r4,r10,r11\n','',8)
for x in range(8):
    edit(f'    beq .Lz{x}\n','')
    i=s.index(f'.Lz{x}:\n')
    j=s.index(f'.Ldone{x}:',i)
    s=s[:i]+s[j:]
# The second half of each loaded column can keep the four differences
# in reverse order. (a+b)-2*b == a-b, including modular arithmetic.
edit('''    sub ip,r4,r11
    add r4,r4,r11
    sub lr,r5,r10
    add r5,r5,r10
    sub r10,r6,r9
    add r6,r6,r9
    sub r11,r7,r8
    add r7,r7,r8
    mov r8,ip
    mov r9,lr''','''    add r4,r4,r11
    add r5,r5,r10
    sub r11,r4,r11,lsl #1
    sub r10,r5,r10,lsl #1
    add r6,r6,r9
    add r7,r7,r8
    sub r9,r6,r9,lsl #1
    sub r8,r7,r8,lsl #1''',8)
for x in range(8):
    a=s.index(f'    adr r4,.Lodd{x}\n')
    b=s.index(f'    b .Ldone{x}\n',a)
    s=s[:a]+re.sub(r'\br(8|9|10|11)\b',lambda m:'r'+str(19-int(m[1])),s[a:b])+s[b:]
# Inline the odd part. Load all constants from the data preceding the
# column instead of jumping over them. Use the exact signed second
# even coefficient instead of negating an input and applying a fixup.
edit('    sub r7, r7,r5\n    rsb r5,r5,#0\n    smlabb r7, r5,r6,r7',
     '    ldr r4,=-10704\n    smlabb r7, r5,r4,r7')
edit('    sub r7,r7,r5,lsl #1\n    rsb r5,r5,#0\n    smlabb r7,r5,r6,r7',
     '    ldr r4,.Lminus\n    smlabb r7,r5,r4,r7',8)
edit('.Lmatrix:\n','.Lminus:\n    .word -21408\n.Lmatrix:\n')
for x in range(8):
    # Keep ADR within range. For x>=3 place the constants between the
    # early exit and the work label. Columns 0/1 and 2/3 share tables.
    a=s.index(f'    b .Ldone{x}\n.Leven{x}:')
    b=s.index(f'.Ldone{x}:',a)
    lines=s[a:b].splitlines()
    if x==0:table='\n'.join(lines[1:])+'\n'
    else:assert table=='\n'.join(lines[1:]).replace(f'even{x}:','even0:').replace(f'odd{x}:','odd0:')+'\n'
    s=s[:a]+s[b:]
    if x>=3:
        edit(f'.Lwork{x}:',table.replace('even0:',f'even{x}:').replace('odd0:',f'odd{x}:')+f'.Lwork{x}:')
    elif x:
        edit(f'.Leven{x}', '.Leven0')
        edit(f'.Lodd{x}', '.Lodd0' if x==1 else '.Lodd3')
edit('.Lminus:\n',table+'.Lminus:\n')
p.write_text(s)

# Short vertical/horizontal IDCT. All 32 bits of each product matter.
# r0,r1 are saved at entry, r3 is dead after the AC test. Load the
# small integer matrix as two sequential bursts. No branch over data
# in the loop. No assumption about quantizer or coefficient width.
p=Path('idct26.S')
s=p.read_text()
edit(r'''    ldr lr,=(10703 << \preshift)
    mul r8,lr,r6
    ldr lr,=(4433 << \preshift)
    mla r8,lr,r10,r8
    mul r6,lr,r6
    ldr lr,=(-10704 << \preshift)
    mla r6,lr,r10,r6''',r'''    adr r3,.Lmatrix\preshift
    ldmia r3,{r0,r1,lr}
    mul r8,r0,r6
    mla r8,r1,r10,r8
    mul r6,r1,r6
    mla r6,lr,r10,r6''')
edit('''    sub ip,r4,r6
    add r6,r4,r6
    mov r4,ip''','''    add r6,r4,r6
    rsb r4,r6,r4,lsl #1''')
i=s.index(r'.Lshort\@:')
j=s.index(r'.Lemit\@:',i)
s=s[:i]+r'''.Lshort\@:
    adr r3,.Lshortmatrix\preshift
    ldmia r3!,{r0,r1,r8-r11,ip,lr}
    mul ip,r5,ip
    mul lr,r5,lr
    mla r9,r7,r9,ip
    mla r11,r7,r11,lr
    mul ip,r5,r8
    mul r5,r10,r5
    mla r5,r8,r7,r5
    ldr lr,[r3]
    mla r7,lr,r7,ip
    mul ip,r6,r0
    mul lr,r6,r1
    add r8,r4,ip
    sub r10,r4,ip
    add r6,r4,lr
    sub r4,r4,lr
'''+s[j:]
edit('    b .Lrows\n.Lsmall:',r'''    b .Lrows
.irp shift,0,4
.Lmatrix\shift:
    .word 10703 << \shift,4433 << \shift,-10704 << \shift
.Lshortmatrix\shift:
    .word 10703 << \shift,4433 << \shift,9633 << \shift,-11362 << \shift
    .word 11363 << \shift,-6436 << \shift,6437 << \shift,2260 << \shift,-2259 << \shift
.endr
.Lsmall:''')
# The 4x4 low-band path executes only 3 columns and one scalar DC.
# Handle 16-bit unsigned quantization tables without a signed narrowing.
edit('''    ldrsh r4,[r0]
    ldrsh r5,[r0,#2]
    ldrsh r6,[r0,#4]
    ldrsh r7,[r0,#6]
    deq 0,r4
    deq 1,r5
    deq 2,r6
    deq 3,r7''','''    ldr ip,[r1,#128]
    ldmia r0,{r5,r7}
    cmp ip,#0
    bne .Lshwide
    ldmia r1,{r6,r8}
    smulbb r4,r6,r5
    smultt r5,r6,r5
    smulbb r6,r8,r7
    smultt r7,r8,r7
.Lshsmall:''')
edit('.Lwide:', '''.Lshwide:
    ldrsh r4,[r0]
    ldrsh r5,[r0,#2]
    ldrsh r6,[r0,#4]
    ldrsh r7,[r0,#6]
    deq 0,r4
    deq 1,r5
    deq 2,r6
    deq 3,r7
    b .Lshsmall
.Lwide:''')
p.write_text(s)
