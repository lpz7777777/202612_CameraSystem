#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Drive the complete ARM row pipeline of both releases on the same test JPEG."""
from pathlib import Path
import shutil, struct, subprocess, sys
root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'firmware/s11/jpeg/tests'))
from arm import Arm, ARENA, DIMS, ROW

class Pipeline(Arm):
    work, stock = 0x400000, 0x180000
    guard = bytes(range(32))
    def __init__(self,folder,version):
        super().__init__(folder/(version+'.elf'))
        self.uc.mem_map(self.work,0x200000)
        self.films=root/"build"/"700D.115-s25"/"ML/FILM"

    def call(self,name,*args):
        run=super().call
        if name=='js_open':
            assert run(name,*args)
            width,self.height=struct.unpack('<II',self.uc.mem_read(DIMS,8))
            self.n=run('film_workspace',width,self.height)
            assert 0<self.n<=1048576
            blob=(self.films/('%02d.BIN'%self.film)).read_bytes()
            self.uc.mem_write(self.stock,blob)
            self.uc.mem_write(self.work+self.n,self.guard)
            self.rows=0
            return run('film_init',self.work,self.n,self.stock,len(blob),self.film,width,self.height)
        if name in ('js_write','js_finish'):
            for _ in range(self.height+1):
                if self.rows==self.height: break
                ready=run('film_row',self.work,ROW if name=='js_write' else 0,ROW)
                assert ready in (0,1)
                if ready:
                    assert run('js_write',ARENA,ROW)
                    self.rows+=1
                if name=='js_write': return 1
            assert name=='js_finish' and self.rows==self.height
            assert bytes(self.uc.mem_read(self.work+self.n,32))==self.guard
        return run(name,*args)

try:
    import PIL
    python=sys.executable
except ImportError:
    python=shutil.which('python.exe')
    if not python: raise SystemExit('Pillow required')
data=subprocess.check_output([python,'-B','-c',"""
from PIL import Image
from random import Random
import io,sys
out=io.BytesIO()
w,h=319,121
rgb=Random(70025).randbytes(w*h*3)
Image.frombytes('RGB',(w,h),rgb).save(out,'JPEG',quality=93,subsampling=1)
sys.stdout.buffer.write(out.getvalue())
"""])
a,b=(Pipeline(Path(sys.argv[1]),v) for v in ('s25','s26'))
for i in range(1,11):
    a.film=b.film=i
    ref=a.run(data,256*1024)
    assert ref and b.run(data,256*1024)==ref and b.used==a.used+(8 if 'js_open_pair' in b.syms else 0),i
print("PASS 10 films, ARM JPEG + film rows + JPEG, 319 x 121 odd edges, guards, byte equality")
