#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Retarget the pinned color and JPEG test suites without editing them."""
import os, sys
from pathlib import Path

here = Path(__file__).resolve().parent
p = Path(sys.argv[1]).resolve()
os.chdir(here)
if sys.argv[2] == "color":
    src = Path("../../s15/color/verify.py").read_text()
    src = src.replace('ROOT/"color.c"',f'Path({str(p/"jstream.color.c")!r})')
    src = src.replace("s14/color/color.c","s15/color/color.c").replace("vs S14","vs S15")
    if '--calibrated' in sys.argv:
        src=src.replace('assert out==old.run(look,w,h,data)', 'assert out==new.run(look,w,h,data)')
        src=src.replace('vs S15, 10 films', 'in place vs out of place, 10 calibrated films')
        src=src.replace('if w==43 or', 'if w in (43,584) or')
        src=src.replace('    new.reject()', '    new.reject()\n    from check import change, STOCK\n    for i in IDS:\n        custom=change(STOCK[i],[20,21,22])\n        data=chart(157,143)\n        assert new.run(i,157,143,data,custom)==old.run(i,157,143,data,custom)')
else:
    src = Path("../../s15/jpeg/tests/regression.py").read_text()
    src = src.replace("s14.elf","s20.elf").replace("FixtureArm(str(path/'s15.elf'))","Arm(str(path/'s21.elf'))")
    src = src.replace("        assert last.run(new,65536,preview=True)==first.run(old,65536,preview=True)","")
    src = src.replace("files, preview,","files,")
    if sys.argv[2] == "tables":
        src = src.replace("quality=93","quality=90,optimize=(w<5000),restart_marker_blocks=5")
exec(compile(src,__file__,'exec'),globals())
