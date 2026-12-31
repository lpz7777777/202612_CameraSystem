# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate the fused ARM vertical transform, quantizer and scan output."""
from pathlib import Path

def generate(fdct,zig,constants):
    # Keep the proven 32-bit horizontal butterfly, including its rounding.
    # The columns are contiguous on our private 256-byte tile. LDM pops
    # each completed column, making r0 a free scratch register for SMULL.
    start=fdct[:fdct.index('    sub r0,r0,#32')]
    start=start.replace('jpeg_fdct_islow','s27_fused').replace(
        '    push {r4-r11, lr}', '''    push {r2-r11,lr}
    sub sp,sp,#256
    mov r2,r1
    mov r1,r0
    mov r0,sp''')
    assert 'push {r2-r11,lr}' in start
    start+='''    add r0,sp,#256
    ldmia r0,{r1,r2}
'''
    # Each emit is SMULL + round from bit 31, exactly as in S16.
    # r1 divisors, r2 16-bit output, r0 and r3 scratch. Keep r12 free
    # as a product destination, including when it is also the short Rs.
    template=Path(__file__).with_name('column.S.in').read_text()
    for x in range(8):
        chunk=template.replace('@X@',str(x)).replace('@ODD@',','.join(constants))
        if x>=3:
            # SP points immediately beyond this vector (the private tile
            # is popped in 32-byte steps). r3 reads the 5th argument.
            pre=f'''    ldr r3,[sp,#{44+32*(7-x)}]
    smulbb ip,r4,r4
    smulbb lr,r5,r5
    smlabb ip,r6,r6,ip
    smlabb lr,r7,r7,lr
    ldrh r3,[r3,#{2*(x-2)}]
    smlabb ip,r8,r8,ip
    smlabb lr,r9,r9,lr
    smlabb ip,r10,r10,ip
    smlabb lr,r11,r11,lr
    add ip,ip,lr
    cmp ip,r3
    bhs .Lwork{x}
    mov r4,#0
'''
            pre+=''.join(f'    strh r4,[r2,#@Z{y}@]\n' for y in range(8))
            pre+=f'    b .Ldone{x}\n.Lwork{x}:\n'
            chunk=chunk.replace('    sub ip,r4,r11',pre+'    sub ip,r4,r11')
        for y in range(8):
            slot=x*8+y
            chunk=chunk.replace(f'@Q{y}@',str(4*slot)).replace(f'@Z{y}@',str(zig[slot]))
        assert '@' not in chunk
        start+=chunk
    Path("fdct26.S").write_text(start+'''
    add sp,sp,#8
    pop {r4-r11,pc}
.size s27_fused,.-s27_fused
.ltorg
''')
