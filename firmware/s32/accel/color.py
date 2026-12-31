#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""S32 ARM: fewer branches in lit bands, unchanged endpoint handling."""
from pathlib import Path
import re
import sys

p=Path(sys.argv[1])
s=p.read_text()
table=[int(x) for x in re.findall(r'(\d+)u',s.split('sf25_light[256]={')[1].split('}')[0])]
assert len(table)==256 and all(v>>16==0 for v in table[:116])
assert all((v&65535)<=4096 and (v>>16)<=4096 for v in table)

def edit(old,new,n=4):
    global s
    assert s.count(old)==n,old
    s=s.replace(old,new)

# sf25_light already includes a zero luma tap for Y < 116. The peak
# test can run before fetching Y. Zero spread can take the ordinary
# path too, since zero minus even the brightest light is never >0.
# Negative residuals are not multiplied; only positive ones enter glow.
for name in ('','.Ls27','.Ls31_','.Ls31_s27'):
    t=name or '.L'
    old=r'''"    cmp r11,#0\n"
"    beq @lookup\n"
"    ldrb lr,[r0,#-1]\n"
"    cmp lr,#116\n"
"    blo @glow\n"
'''.replace('@',t)
    edit(old,'',1)
    edit(f'"    bls {t}lookup\\n"',f'"    ble {t}lookup\\n"',1)
    edit(f'"    bne {t}bright\\n"',f'"    bgt {t}bright\\n"',1)
edit(r'''"    ldr r11,[sp,#56]\n"''',r'''"    ldr r11,[sp,#56]\n"
"    ldrb lr,[r0,#-1]\n"''')
edit(r'''"    movls r11,#0\n"
''','')
p.write_text(s)
