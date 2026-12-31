#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare S14 against S15 on synthetic images. Use Pillow on either host."""
from pathlib import Path
import sys
import struct
import subprocess
import shutil

sys.path.insert(0, '../../s11/jpeg/tests')
from arm import Arm, ARENA, ROW

fixtures = '''
from PIL import Image
from io import BytesIO
from random import Random
import sys,struct
random=Random(700)
for dim in ((1,1),(16,8),(157,143),(160,120),(5184,16)):
    for ss in (0,1,2):
        for kind in ('constant','noise','detail'):
            w,h=dim
            if kind=='constant':
                rgb=bytes([128,128,128])*w*h
            elif kind=='noise':
                rgb=random.randbytes(w*h*3)
            else:
                rgb=bytes((i*5//7^(i//(w*3)))&255 for i in range(w*h*3))
            b=BytesIO()
            Image.frombytes('RGB',dim,rgb).save(b,'JPEG',quality=93,subsampling=ss)
            data=b.getvalue()
            sys.stdout.buffer.write(struct.pack('<I',len(data))+data)
'''

class FixtureArm(Arm):
    """All synthetic fixture dimensions fall outside the LCD fast path."""
    def call(self,name,*args):
        result=super().call(name,*args)
        if result and name=='js_write':
            assert not super().call('js_screen',ARENA,ROW)
        return result

def compare(path):
    try:
        import PIL
        python=sys.executable
    except ImportError:
        python=shutil.which('python.exe')
        if not python:
            raise SystemExit('Pillow required for synthetic fixtures')
    raw = subprocess.check_output([python,'-B','-c',fixtures])
    first=Arm(str(path/'s14.elf'))
    last=FixtureArm(str(path/'s15.elf'))
    n=0
    while raw:
        length,=struct.unpack_from('<I',raw)
        src=raw[4:4+length]
        raw=raw[4+length:]
        n+=1
        old=first.run(src,512*1024)
        new=last.run(src,512*1024)
        if n==42: small,baseline = src,old
        assert old and new==old and last.used<=first.used, (n,last.used,first.used)
        assert last.run(new,65536,preview=True)==first.run(old,65536,preview=True)
    assert n==45
    # Full-width 4:2:2 fits the optional compact workspace. Full-width
    # 4:2:0 needs more memory and must return failure without overrunning.
    assert last.run(small,256*1024)==baseline
    assert last.run(src,256*1024) is None
    assert last.run(src,256*1024-1) is None
    assert last.run(src,256*1024+1) is None
    assert last.run(small,320*1024)==baseline
    assert last.run(src,512*1024,short=True) is None
    assert last.run(src[:-3],512*1024) is None
    assert last.run(b'no image',512*1024) is None
    assert last.run(src,512*1024)==old
    print('PASS',n,'synthetic JPEG files, preview, errors and reuse',flush=True)

if __name__=='__main__':
    compare(Path(sys.argv[1]))
