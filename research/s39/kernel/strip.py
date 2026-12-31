# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
def fix(path,old,new):
    p=Path(path)
    s=p.read_text()
    assert s.count(old)==1
    p.write_text(s.replace(old,new))
# A multiple of eight pixels is guaranteed in the IJG glue. Select
# one of four 8-pixel groups once, leaving the alternating bias unchanged.
fix('convert27.S','''1:  pair 0
    pair 1
    pair 0
    pair 1
''','''    sub lr,r0,r4
    movs lr,lr,lsl #27
    beq 1f
    cmp lr,#0x80000000
    beq 3f
    blo 4f
    b 2f
.irp n,1,2,3,4
\\n:
    pair 0
    pair 1
    pair 0
    pair 1
.endr
'''.replace('sub lr,r0,r4','ldr lr,[sp]\n    sub lr,r0,lr'))
# 3 bytes/pixel. -3*8 mod 32 == 8 hence low 5 distance bits encode the
# number of complete 8-pixel groups left in the 32-pixel residual strip.
fix('unpack26.S','''.Lnext:
    .rept 4
    decode_pair
    .endr
''','''    ldr lr,[sp,#44]
    sub lr,lr,r0
    movs lr,lr,lsl #27
    beq .Lnext
    cmp lr,#0x80000000
    beq .Ls39half
    blo .Ls39last
    b .Ls39three
.Lnext:
.rept 4
    decode_pair
.endr
.Ls39three:
.rept 4
    decode_pair
.endr
.Ls39half:
.rept 4
    decode_pair
.endr
.Ls39last:
.rept 4
    decode_pair
.endr
''')
