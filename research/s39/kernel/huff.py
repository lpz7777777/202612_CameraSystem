# SPDX-License-Identifier: GPL-2.0-or-later
"""Experimental branch, ephemeral IJG workspace only. Never install this object."""
from pathlib import Path
import os,re,json
p=Path('jdhuff.c')
s=p.read_text()
bits=int(os.environ.get('READ_BITS','8'))
assert bits in (8,9)
s=s.replace('#define HUFF_LOOKAHEAD\t8','#define HUFF_LOOKAHEAD\t'+str(bits))
s=s.replace('n+l <= 8','n+l <= HUFF_LOOKAHEAD').replace('(8-n-l)','(HUFF_LOOKAHEAD-n-l)')
# Place the table first to allow direct shifted-index loads on ARMv5TE.
i=s.index('  /* Lookahead tables:')
j=s.index('}',i)
t=s[i:j]
s=s[:i]+s[j:]
s=s.replace('  /* Basic tables:',t+'\n  /* Basic tables:',1)
i=s.index('#define S15_AC')
j=s.index('    DROP_BITS((nb>>16) & 15);',i)
z=s[i:j]
z=z.replace('  if ((nb = htbl->look_nbits[look]) != 0) { \\','  nb = htbl->look_nbits[look]; \\')
z=z.replace('  look = PEEK_BITS(HUFF_LOOKAHEAD);','  look = ((unsigned)get_buffer << (32-bits_left)) >> (32-HUFF_LOOKAHEAD);')
s=s[:i]+z+'  if (nb) { \\\n'+s[j:]
p.write_text(s)
p=Path('jchuff.c')
s=p.read_text()
def a(t):return '\n'.join(json.dumps(v) for v in t.splitlines(keepends=True))
# Store pending buffer and count in a burst; all four working fields
# are immediately adjacent, and the existing shifts preserve r5/r6.
old=a('''    ldr r3,[r1]
    mov r6,r6,lsl r2
    ldr ip,[r1,#4]
    sub r3,r4,r3
    sub ip,ip,r3
    str r4,[r1]
    str ip,[r1,#4]
    str r6,[r1,#8]
    str r5,[r1,#12]
''')
new=a('''    ldmia r1,{r7,r8}
    mov r9,r6,lsl r2
    sub r7,r4,r7
    sub r8,r8,r7
    mov r10,r5
    stmia r1,{r4,r8-r10}
''')
assert s.count(old)==1
s=s.replace(old,new)
p.write_text(s)

if os.environ.get("STRIP"):
    import strip
