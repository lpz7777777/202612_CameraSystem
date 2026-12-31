#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline full-resolution comparison on archived outdoor C200 captures."""
from pathlib import Path
import tempfile, subprocess, json, sys, hashlib

here=Path(__file__).resolve().parent
root=here.parents[2]
old=root/'private/organization/s21-inspect/grade'
tools=root/'private/organization/s20-inspect/replay'
natives=root/'private/camera/s21-new/DCIM/100CANON'
backup=root/'private/backups/before-s21-20261221-1532/ML/FILM'
stock=backup/'06.BIN'
assert stock.read_bytes()==(root/'firmware/s11/color/pack/06.BIN').read_bytes()
def run(*a):
    subprocess.run(a,cwd=root,check=True,stdout=subprocess.DEVNULL)
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
with tempfile.TemporaryDirectory() as folder:
    d=Path(folder)
    js=d/'js.so'
    color=d/'js.color.c'
    run('bash',here/'../accel/build.sh',js,'--host')
    run(sys.executable,'-B',here/'calibrate.py',color)
    opts=['gcc','-std=gnu99','-O2','-fwrapv','-fno-strict-aliasing',
          '-Ifirmware/s15/jpeg','-Ifirmware/s11/color','-Ifirmware/s12/color']
    run(*opts,tools/'replay.c',color,js,'-o',d/'run')
    template=(tools/'lut.c').read_text()
    assert template.count('#include "color.c"')==1
    for ver,src in (('s20',root/'firmware/s15/color/color.c'),('s21',color)):
        (d/'tint.c').write_text(template.replace('#include "color.c"',f'#include "{src}"'))
        run(*opts,d/'tint.c','-o',d/ver)
    for n in (sys.argv[1:] or ['3121','3122','3123','3124']):
        assert n in ('3121','3122','3123','3124')
        src=(backup/'BACKUP/100CANON' if n=='3121' else natives)/f'IMG_{n}.JPG'
        run(d/'run',src,stock,'6',d/'s21')
        run('cmp',old/f'{n}-input.rgb',d/'s21-input.rgb')
        if n=='3121': run('cmp',old/f'{n}-replayed.jpg',natives/'IMG_3121.JPG')
        for ver in ['s20','s21']:
            run(d/ver,d/'s21-input.rgb',stock,'6',d/f'{ver}-tint.rgb')
        result=json.loads(subprocess.check_output([
            'node',here/'outdoor.cjs',d,old/f'{n}-camera.rgb'],cwd=root))
        print(json.dumps(dict(frame=n,input_sha256=digest(src),**result)),flush=True)
