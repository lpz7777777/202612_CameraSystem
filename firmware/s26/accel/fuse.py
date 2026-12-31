# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate the fused ARM vertical transform, quantizer and scan output."""
from pathlib import Path

def generate(fdct,zig,constants):
    # Keep the proven 32-bit horizontal butterfly, including its rounding.
    # The columns are contiguous on our private 256-byte tile. LDM pops
    # each completed column, making r0 a free scratch register for SMULL.
    start=fdct[:fdct.index('    sub r0,r0,#32')]
    start=start.replace('jpeg_fdct_islow','s26_fused').replace(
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
        for y in range(8):
            slot=x*8+y
            chunk=chunk.replace(f'@Q{y}@',str(4*slot)).replace(f'@Z{y}@',str(zig[slot]))
        assert '@' not in chunk
        start+=chunk
    Path("fdct26.S").write_text(start+'''
    add sp,sp,#8
    pop {r4-r11,pc}
.size s26_fused,.-s26_fused
.ltorg
''')
