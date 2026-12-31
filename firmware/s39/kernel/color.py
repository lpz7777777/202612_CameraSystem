#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Apply only to the exact generated S36 kernel. ARM946E-S and unchanged ABI."""
from pathlib import Path
from hashlib import sha256
import sys,json
p=Path(sys.argv[1])
assert sha256(p.read_bytes()).hexdigest()=='a56b1591fe4ce5890506819e33cef755112a204d1d0ebae7dab60755d4428ddb'
s=p.read_text()
def asm(text):
    return ''.join(json.dumps(row+'\n')+'\n' for row in text.strip('\n').splitlines())
def patch(a,b,n=1):
    global s
    a,b=asm(a),asm(b)
    if s.count(a)!=n:raise ValueError((a,s.count(a)))
    s=s.replace(a,b)
# Interleave scalar peak comparisons with the luma MACs. This removes
# a serial dependency from LDRB -> SMLA -> shift -> ORR -> STR.
patch('''    smlabb ip,r8,r6,r5
    orr lr,r8,r9,lsl #8
    smlabt ip,r9,r6,ip
    orr lr,lr,r10,lsl #16
    smlabb ip,r10,r7,ip
    mov ip,ip,lsr #12
    orr lr,lr,ip,lsl #24
    cmp r8,#185
    cmplo r9,#185
    cmplo r10,#185
    str lr,[r1],#4''','''    smlabb ip,r8,r6,r5
    orr lr,r8,r9,lsl #8
    smlabt ip,r9,r6,ip
    orr lr,lr,r10,lsl #16
    smlabb ip,r10,r7,ip
    cmp r8,#185
    cmplo r9,#185
    mov ip,ip,lsr #12
    cmplo r10,#185
    orr lr,lr,ip,lsl #24
    str lr,[r1],#4''')
# In the original unrolled noise calculation only one independent
# instruction separates each pair of 32-bit MLAs. Give the middle MLA
# useful work before its result is consumed; the three draws are identical.
patch('''    mla r10,r5,r8,r9
    ldrh r11,[r1],#2
    mla ip,r10,r8,r9
    smlawb r11,r4,r11,r3
    rsb r10,lr,r10,lsr #18
    mla r5,ip,r8,r9
    add r10,r10,ip,lsr #18
    ldrb ip,[r0],#4
    mov r11,r11,lsr #7''','''    ldrh r11,[r1],#2
    mla r10,r5,r8,r9
    smlawb r11,r4,r11,r3
    mov r11,r11,lsr #7
    mla ip,r10,r8,r9
    rsb r10,lr,r10,lsr #18
    add r10,r10,ip,lsr #18
    mla r5,ip,r8,r9
    ldrb ip,[r0],#4''')
# Glow requires just one packed pair of constants for G and B.
for name in ('sf31_color_arm','sf31p_color_arm'):
    i=s.index(asm(name+':'))
    j=s.index(asm('.size '+name+', .-'+name),i)
    z=s[i:j]
    def update(a,b):
        global z
        aa=asm(a)
        if z.count(aa)!=1:raise ValueError((name,aa))
        z=z.replace(aa,asm(b))
    # Keep the bases and the stopping address in one burst at the same
    # offset. On the bright path this replaces two scalar loads, three
    # adds and a taken branch with one LDM. Dim tiles never take this path.
    tag='.Ls31_s27' if name.startswith('sf31p') else '.Ls31_'
    update('    push {ip}', '    push {r4-r6,ip}')
    z=z.replace('[sp,#56]', '[sp,#68]').replace('[sp,#52]', '[sp,#64]')
    update('    ldr ip,[sp]', '    ldr ip,[sp,#12]')
    update('    ldr lr,[sp]', '    ldr lr,[sp,#12]')
    z=z.replace('add sp,sp,#4', 'add sp,sp,#16')
    update(f"""    ldr r5,[sp,#44]
    add r6,r5,#2048
    add r5,r5,#1024
    b {tag}advance""",f"""    ldmia sp,{{r4-r6,lr}}
    cmp r0,lr
    bne {tag}nextpixel
    add sp,sp,#16
    pop {{r4-r11,pc}}""")
    update('''    ldr r8,=1229
    smlabb r8,r6,r8,r5
    mov r8,r8,lsr #12
    bright r9,1,r8
    ldr r8,=532
    smlabb r8,r6,r8,r5
    mov r8,r8,lsr #12''','''    ldr r8,=1229 | (532<<16)
    smlabb lr,r6,r8,r5
    smlabt r6,r6,r8,r5
    mov r8,lr,lsr #12
    bright r9,1,r8
    mov r8,r6,lsr #12''')
    s=s[:i]+z+s[j:]
p.write_text(s)
