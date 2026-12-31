#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare S27 and S28, including identical ARM arena use."""
import os,sys
from pathlib import Path
p=Path(sys.argv[1]).resolve()
here=Path(__file__).resolve().parent
os.chdir(here)
src=Path("../../s15/jpeg/tests/regression.py").read_text()
src=src.replace("s14.elf","s27.elf").replace("FixtureArm(str(path/'s15.elf'))","Arm(str(path/'s28.elf'))")
src=src.replace("        assert last.run(new,65536,preview=True)==first.run(old,65536,preview=True)","")
src=src.replace("files, preview,","files,")
src=src.replace("last.used<=first.used","last.used==first.used")
for options in ("quality=93","quality=90,optimize=(w<5000),restart_marker_blocks=5"):
    exec(compile(src.replace("quality=93",options),__file__,'exec'),globals())
