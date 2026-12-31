#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Real row pipeline and exact comparison with S33, especially non-128 tails."""
from pathlib import Path
import sys
if not __debug__: raise RuntimeError('Assertions required')
root=Path(__file__).resolve().parents[3]
test=root/'firmware/s28/accel/films.py'
base=test.read_text()
for w,h in ((319,121),(4104,95),(5104,105),(5180,101)):
    source=base
    for a,b in [('w,h=319,121',f'w,h={w},{h}'),("('s27','s28')","('orig','s28')"),
                ('319 x 121 odd edges',f'{w} x {h} S33/S36')]:
        if source.count(a)!=1: raise RuntimeError(a)
        source=source.replace(a,b)
    exec(compile(source,str(test),'exec'),dict(__file__=str(test),__name__='__main__'))
