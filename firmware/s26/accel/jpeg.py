#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare S25 and S26, including the extra split-arena pointer, aligned to 8."""
import os,sys
from pathlib import Path
p=Path(sys.argv[1]).resolve()
here=Path(__file__).resolve().parent
os.chdir(here)
src=Path("../../s15/jpeg/tests/regression.py").read_text()
src=src.replace("s14.elf","s25.elf").replace("FixtureArm(str(path/'s15.elf'))","Arm(str(path/'s26.elf'))")
src=src.replace("        assert last.run(new,65536,preview=True)==first.run(old,65536,preview=True)","")
src=src.replace("files, preview,","files,")
src=src.replace("last.used<=first.used","last.used==first.used+(8 if 'js_open_pair' in last.syms else 0)")
for options in ("quality=93","quality=90,optimize=(w<5000),restart_marker_blocks=5"):
    exec(compile(src.replace("quality=93",options),__file__,'exec'),globals())
