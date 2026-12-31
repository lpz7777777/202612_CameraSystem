#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Recreate six known full-frame Studio UYVY streams using the original ARM renderer."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT/'private/organization/s39-tests/encode'
sys.path.insert(0,str(ROOT/'research/s38/bridge'))
from exercise import Branch, read, digest, W, H
from build import build

FRAMES = (3243,3163,3237,3239,3241,3171)


def case(n):
    old = read(ROOT/f'private/organization/s38-tests/bridge/{n}.json')
    if n in (3163,3171):
        src = ROOT/f'private/organization/s27-field/card/ML/FILM/BACKUP/100CANON/IMG_{n}.JPG'
        label = 's37a'
    else:
        rec = read(ROOT/f'research/s37/color/replay-{n}.json')
        src = ROOT/'private/studio-link/samples'/rec['sample']/'source.JPG'
        label = 's37a' if rec['version']=='S37.1' else 's37'
    assert digest(src) == old['source']
    film = old['film']
    lut = (ROOT/f'build/700D.115-{label}/ML/FILM/{film:02d}.BIN').read_bytes()
    raw, graded = OUT/f'{n}.src',OUT/f'{n}.uyvy'
    if graded.is_file() and digest(graded) == old['graded_uyvy']:
        return
    subprocess.run([OUT/'decode',src,'/dev/null',raw],check=True,cwd=OUT)
    direct = Branch(OUT,'direct')
    direct.start(lut,old['lut_parts'],n,film)
    with raw.open('rb') as src, graded.open('wb') as dest:
        for y in range(H+old['lookahead']):
            dest.write(direct.next(src.read(2*W) if y<H else b''))
    direct.check(True)
    assert graded.stat().st_size==2*W*H and digest(graded)==old['graded_uyvy']
    raw.unlink()
    print('ARM graded',n,flush=True)


if __name__=='__main__':
    assert __debug__
    OUT.mkdir(exist_ok=True,parents=True)
    os.environ['TMPDIR']=str(OUT)
    build(OUT)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(case,FRAMES))
