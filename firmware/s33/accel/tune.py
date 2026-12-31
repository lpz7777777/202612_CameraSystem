#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""S33 ARMv5TE. Rewrite only ephemeral, pinned JPEG sources."""
from pathlib import Path
import json

def replace(a,b,n=1):
    global s
    if s.count(a)!=n:
        raise ValueError(a)
    s=s.replace(a,b)

# At the row stage the column source and DQT spills are dead. Keep the
# input cursor live across calc (which never uses r2), and reload the
# output column, range table and JSAMPARRAY in one burst after calc.
p=Path('idct26.S')
s=p.read_text()
assert 'r2' not in s[s.index('.macro calc'):s.index('.macro store')]
replace('''    add r0,sp,#16
    ldr r1,[sp,#308]
    ldr r2,[sp,#8]
    str r1,[sp,#4]''','''    add r2,sp,#16
    ldr r0,[sp,#12]
    ldr r1,[sp,#308]
    stmia sp,{r0,r1}''',2)
replace('''    ldmia r0,{r4-r7}
    add r0,r0,#32''','''    ldmia r2,{r4-r7}
    add r2,r2,#32''')
replace('    ldmia r0!,{r4-r11}','    ldmia r2!,{r4-r11}')
replace('''    ldr r3,[sp,#12]
    ldr ip,[r2],#4
    stmia sp,{r0-r2}
    add r2,ip,r3
''','',2)
replace('    ldr r1,[sp,#4]','''    ldmia sp,{r0,r1,r3}
    ldr ip,[r3],#4
    str r3,[sp,#8]
    add r0,ip,r0''',2)
replace('''    ldmia sp,{r0-r2}
    add ip,sp,#272
    cmp r0,ip''','''    add ip,sp,#272
    cmp r2,ip''',2)
replace(r'    strb ip,[r2,#\i]',r'    strb ip,[r0,#\i]')
replace(r'    strb lr,[r2,#(7-\i)]',r'    strb lr,[r0,#(7-\i)]')
# The short matrix has an independent load slot between MUL and MLA.
# Feed the last coefficient from PC without a writeback dependency on
# r3, now a temporary. Rm never aliases Rd on this pre-v6 core.
# Do not assume operand-dependent multiply times on ARM9E-S.
replace(r'''    ldmia r3!,{r0,r1,r8-r11,ip,lr}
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
    mul lr,r6,r1''', r'''    ldmia r3,{r0,r1,r8-r11,ip,lr}
    mul r3,r9,r5
    mul r9,r11,r5
    mla r11,lr,r7,r9
    mla r9,ip,r7,r3
    mul ip,r8,r5
    mul r5,r10,r5
    ldr lr,.Ls33last\preshift
    mla r5,r8,r7,r5
    mla r7,lr,r7,ip
    mul ip,r0,r6
    mul lr,r1,r6''')
replace(r'''    .word 10703 << \shift,4433 << \shift,9633 << \shift,-11362 << \shift
    .word 11363 << \shift,-6436 << \shift,6437 << \shift,2260 << \shift,-2259 << \shift''',
        r'''    .word 10703 << \shift,4433 << \shift,9633 << \shift,6437 << \shift
    .word 11363 << \shift,2260 << \shift,-11362 << \shift,-6436 << \shift
.Ls33last\shift:
    .word -2259 << \shift''')
p.write_text(s)

# Bias r3 to the code table once. Form the JPEG negative amplitude
# by adding 2^category to signed (v-1) as part of the Huffman code.
def asm(x):
    return '\n'.join(json.dumps(row) for row in x.splitlines(keepends=True))
p=Path('jchuff.c')
s=p.read_text()
replace(asm('    mov r3,r7\n'),asm('    add r3,r7,#512\n'))
replace(asm('''    mvn ip,#0
    bic r10,r10,ip,lsl r11
    orr r6,r6,lr,lsl r11
    orr r6,r6,r10
'''),asm('''    add lr,lr,r10,lsr #31
    add r10,r10,lr,lsl r11
    orr r6,r6,r10
'''))
replace(asm('    ldrb ip,[ip,#1024]\n'),asm('    ldrb ip,[ip,#512]\n'))
replace(asm('    add lr,lr,#512\n')+'\n','')
replace(asm('    mov lr,r11\n'),asm('    mov lr,r11\n    add r3,r3,#512\n'))
replace(asm('    mov r9,r8\n')+'\n','')
replace(asm('    mov r2,r9\n'),asm('    add r2,r1,#126\n'))
replace(asm('    cmp r10,#0\n    rsbmi lr,r10,#0\n    movpl lr,r10\n'),asm('    eor lr,r10,r10,asr #31\n    sub lr,lr,r10,asr #31\n'))
p.write_text(s)
