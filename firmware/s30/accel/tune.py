# SPDX-License-Identifier: GPL-2.0-or-later
"""S30 ARMv5TE, exact ISLOW and chroma rounding in the IJG scratch tree."""
from pathlib import Path
import re

fdct=Path("fdct26.S")
horizontal, vertical=fdct.read_text().split("    add r0,sp,#256\n")

def edit(src,old,new,n):
    if src.count(old)!=n: raise ValueError(old)
    return src.replace(old,new)

# The pass-one horizontal outputs have magnitude <= 4096. The vertical
# weighted sums fit signed 32 bits even with all coefficients doubled.
# Q14 instead of Q13 puts rounded AC in the *upper* signed halfword.
# The butterfly for coefficient 6 used -10703*r5 - r5, hence -2*r5.
vertical=edit(vertical,'10703 | (4433 << 16)','21406 | (8866 << 16)',8)
vertical=edit(vertical,'    sub r7,r7,r5','    sub r7,r7,r5,lsl #1',8)
vertical=edit(vertical,'    mov lr,#16384\n','',8)
vertical=edit(vertical,'    mov r6,r6,asr #2','    mov lr,#32768\n    mov r6,r6,asr #2',8)
constants=((11363,9633),(6437,2260),(-11362,-6436),(-2259,2261))
matrix=','.join(hex((2*x & 65535) | ((2*y & 65535)<<16)) for x,y in constants)
vertical,n=re.subn(r'(\.Lodd[0-7]:\n    \.word )[^\n]+',lambda m:m[1]+matrix,vertical)
assert n==8

# For d=reciprocal and x=rounded transform, use
# floor((floor(d*x/2^16)+32768)/2^16) == floor((d*x+2^31)/2^32).
# SMLAWB/T holds the first floor plus rounding. The integer upper
# bound of each product divided by 65536 is well below INT32_MAX.
for reg in ('ip','r7'):
    old=f'    mov {reg},{reg},asr #15\n    smull ip,r0,r3,{reg}'
    vertical=edit(vertical,old,f'    smlawt r0,r3,{reg},lr',40 if reg=='ip' else 8)
for reg in ('r6','r7'):
    vertical=edit(vertical,f'    smull ip,r0,r3,{reg}',f'    smlawb r0,r3,{reg},lr',8)
vertical=edit(vertical,'    add r0,r0,ip,lsr #31','    mov r0,r0,asr #16',64)
fdct.write_text(horizontal+"    add r0,sp,#256\n"+vertical)

# Preserve the alternating IJG chroma bias. Both first-pixel MACs on
# odd pairs can use the same pre-biased accumulator in a dead register.
p=Path('convert27.S')
convert=edit(p.read_text(),'''    smlabb r11,r5,r9,r10
    smlabt r12,r7,r9,r10''',r'''.if \bias
    add r6,r10,#65536
    smlabb r11,r5,r9,r6
    smlabt r12,r7,r9,r6
.else
    smlabb r11,r5,r9,r10
    smlabt r12,r7,r9,r10
.endif''',1)
convert=edit(convert,r'''.if \bias
    add r11,r11,#65536
    add r12,r12,#65536
.endif''','',1)
p.write_text(convert)
