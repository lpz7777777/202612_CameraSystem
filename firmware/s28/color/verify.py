#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exact S27-to-S28 colour comparison on host and emulated ARM."""
from pathlib import Path
import os
import sys
import tempfile
import subprocess

here=Path(__file__).resolve().parent
firmware=here.parents[1]
harness=firmware/'s15/color/verify.py'
source=harness.read_text()
def replace(old,new):
    global source
    if source.count(old)!=1:
        raise RuntimeError(old)
    source=source.replace(old,new)

with tempfile.TemporaryDirectory() as tmp:
    tmp=Path(tmp)
    os.environ["SANITIZE"]="1"
    os.environ["PHOTO"]="0"
    for name,calibration in [('old',firmware/'s27/color/generate.py'),('new',here/'generate.py')]:
        subprocess.run([sys.executable,'-B',firmware/'s21/accel/prepare_color.py',tmp/(name+'.o')],check=True)
        subprocess.run([sys.executable,'-B',calibration,tmp/(name+'.color.c')],check=True)
    # The worker reads the actual ten BIN fixtures and only mocks FIO and
    # the two allocator classes. Exercise the production loader under ASan.
    exe=tmp/'loader'
    subprocess.run(['gcc','-std=c11','-Wall','-Wextra','-Werror','-no-pie','-O2',
                    '-fsanitize=address,undefined','-fno-sanitize-recover=all',
                    '-I',firmware/'s11/color','-I',firmware/'s12/color',
                    '-I',here.parent/'src/lab',tmp/'new.color.c',here/'test_loader.c',
                    '-o',exe],check=True)
    subprocess.run([exe],cwd=firmware/'s11/color',check=True)
    replace('ROOT=Path(__file__).resolve().parent',f'ROOT=Path({str(harness.parent)!r})')
    replace('ROOT/"../../s14/color/color.c"',f'Path({str(tmp/"old.color.c")!r})')
    source=source.replace('ROOT/"color.c"',f'Path({str(tmp/"new.color.c")!r})')
    replace('if w==43 or','if w in (43,584,1365,2925,4096,5184) or')
    replace('(5184,1),(5184,107)', '(8,2926),(64,2981),(4096,15),(5184,1),(5184,107)')
    replace('vs S14, 10 films','vs S27, 10 films')
    # Use deliberately extreme, but valid, custom film coefficients to test
    # fixed-point ranges, fully clipped channels, odd tile tails and glow masks.
    replace('    new.reject()', '''    new.reject()
    from bounds import verify
    verify(arm,old)
    from pages import verify as verify_pages
    verify_pages(arm,old)
    from compat import verify as verify_moves
    verify_moves(arm,old,opts,S27_SOURCE,temp)
    from check import STOCK
    from struct import pack
    for look in (6,10):
        standard=STOCK[look]
        try:
            for halo in (0,1,100):
                data=bytearray(standard)
                data[20]=data[22]=100
                data[21]=halo
                data[26]=255
                checksum=2166136261
                for v in data[:16]+data[20:]:
                    checksum=((checksum^v)*16777619)&0xffffffff
                data[16:20]=pack("<I",checksum)
                custom=STOCK[look]=bytes(data)
                for w,h in ((31,49),(40,3150),(2976,11),(5184,31)):
                    samples=chart(w,h)
                    expected=old.run(look,w,h,samples,custom)
                    assert expected==new.run(look,w,h,samples,custom)
                    assert expected==arm.run(look,w,h,samples)
        finally:
            STOCK[look]=standard
    print("PASS 24 custom-stock boundaries, zero/low/max glow, max grain, max sharpness, max saturation")''')
    exec(compile(source,str(harness),'exec'),{'__name__':'__main__','__file__':str(harness),'S27_SOURCE':tmp/'old.color.c'})

