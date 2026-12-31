#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""S33. Preserve all four color kernel variants including custom BINs."""
from pathlib import Path
import json
import sys

p=Path(sys.argv[1])
s=p.read_text()
def edit(x,y,n):
    global s
    fmt=lambda v:''.join(json.dumps(k)+'\n' for k in v.splitlines(keepends=True))
    if s.count(fmt(x))!=n:raise ValueError(x)
    s=s.replace(fmt(x),fmt(y))
# Carry the sign and zero information of the final glow directly to
# BGT. On BLE the prior SUBS is still the active flags producer.
edit('    mov r11,r11,lsr #12\n','    movs r11,r11,lsr #12\n',4)
edit('    cmp r11,#0\n','',4)
# ARM logical instructions leave V untouched. The preceding CMP
# on unsigned bytes and the signed SUBS of two nonnegative Q12
# quantities both clear V. All intervening instructions preserve it.
p.write_text(s)
