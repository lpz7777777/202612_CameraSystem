#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Preserve exact signed Q16 until the consumer's ARM barrel shifter."""
from pathlib import Path
import re
import sys
p=Path(sys.argv[1])
s=p.read_text()
def change(a,b):
    global s
    if s.count(a)!=1: raise RuntimeError(a)
    s=s.replace(a,b)

# sf26_detail is selected only for wide frames. Its SMLABB result
# already has the required bias, including round-to-nearest grain.
change('"    mov r10,r10,asr #16\\n"\n','')
# Untouched integer branch for small/odd frames and custom strengths.
# Avoid extra scratch buffers and keep sf21_detail without a 16-bit cap.
a=s.index("extern void sf_color_arm(")
b=s.index('\n#endif',a)
wide=s[a:b].replace('sf_color_arm','sf31_color_arm').replace('sf27_color_arm','sf31p_color_arm')
wide=wide.replace('.L','.Ls31_')
wide,n=re.subn(r'    add (r8|r9|lr),lr,r11\\n',lambda m:'    add '+m[1]+',lr,r11,asr #16\\n',wide)
assert n==16
s=s[:b]+wide+s[b:]
change('    if (f->mono==2) sf27_color_arm(','''    if (f->wide && f->mono==2) sf31p_color_arm(src,dst,details,spreads,count,f->coord,f->lut,
                 f->halo_gain,(const uint16_t *)sf25_light,(const uint16_t *)sf25_light);
    else if (f->wide) sf31_color_arm(src,dst,details,spreads,count,f->coord,f->lut,
                 f->halo_gain,(const uint16_t *)sf25_light,(const uint16_t *)sf25_light);
    else if (f->mono==2) sf27_color_arm(''')
change('            int value=mapped+details[i];','''#ifdef SF21_FAST
            int value=mapped+(f->wide ? details[i]>>16 : details[i]);
#else
            int value=mapped+details[i];
#endif''')
p.write_text(s)
