#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay S36 in RAM and inspect the pre-colour input, never a device."""
import ctypes as c
import hashlib
import sys
import struct
from pathlib import Path
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0 as R0,UC_ARM_REG_SP as SP
root=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(root/'private/organization'),str(root/'firmware/s11/jpeg/tests')]
import diagnose_s12_jpeg as tests
from arm import Arm

d=Path(sys.argv[1])
num=int(sys.argv[2])
org=root/'private/organization'
if num==3200:
    tests.LUT_ID=8
    orig=(org/'s31-tests/pre3200/IMG_3200.JPG').read_bytes()
    expect=(org/'s31-tests/post3200/IMG_3200.JPG').read_bytes()
else:
    assert 3163<=num<=3171
    tests.LUT_ID=1
    base=org/'s27-field/card'
    orig=(base/'ML/FILM/BACKUP/100CANON'/f'IMG_{num}.JPG').read_bytes()
    expect=(base/'DCIM/100CANON'/f'IMG_{num}.JPG').read_bytes()
stock=(root/'build/700D.115-s33/ML/FILM'/f'{tests.LUT_ID:02d}.BIN').read_bytes()
assert hashlib.sha256((d/'jstream.merged').read_bytes()).hexdigest()=='8253dcee6afb9f93c71b0d401612e85c383bc083a18011d9acca4f601696ea42'
target=tests.Target.__new__(tests.Target)
target.size=256*1024
target.a=a=Arm(d/'s28.elf')
a.uc.mem_map(target.WORK,0x200000)
lib=c.CDLL(str(d/'probe.so'))
light=bytes(a.uc.mem_read(a.syms['sf25_light'],1024))
def probe(m,address,size,user):
    src,det,spread,sp=(m.reg_read(reg) for reg in (R0,R0+2,R0+3,SP))
    n,_,_,gain=struct.unpack('<4I',m.mem_read(sp,16))
    assert 0<n<=128 and n%8==0
    lib.ingest(bytes(m.mem_read(src,n*4)),bytes(m.mem_read(det,n*4)),
               bytes(m.mem_read(spread,n*4)) if spread else None,n,gain,light)
fn=a.syms['sf31_color_arm']
a.uc.hook_add(UC_HOOK_CODE,probe,begin=fn,end=fn)
target.run(orig,stock,expect)
assert a.out.getvalue()==expect
assert lib.finish(num)==5184*3456
print('expected',hashlib.sha256(expect).hexdigest())
