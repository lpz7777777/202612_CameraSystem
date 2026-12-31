#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Every Cb/Cr pair, deterministic luma, signed green carry and unaligned RGB."""
from pathlib import Path
from random import Random
from struct import pack
import sys
root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'firmware/s11/jpeg/tests'))
from arm import Arm, ARENA

arm=Arm(Path(sys.argv[1])/'s26.elf')
m=arm.uc
rng=Random(70026)
tables=ARENA
rngtab=ARENA+0x800
base=rngtab+256
crr,cbb,crg,cbg=[ARENA+4096+i*1024 for i in range(4)]
y,cb,cr,rgb=[ARENA+0x4000+i*0x4000 for i in range(4)]
m.mem_write(tables,pack('<4I',crr,cbb,crg,cbg))
limit=rng.randbytes(768)  # do not hide addressing errors by clipping
m.mem_write(rngtab,limit)
a=[base+rng.randrange(-185,186) for _ in range(256)]
b=[base+rng.randrange(-228,229) for _ in range(256)]
c=[rng.randrange(-94<<16,94<<16) for _ in range(256)]
d=[rng.randrange(-45<<16,45<<16) for _ in range(256)]
for addr,values in [(crr,a),(cbb,b),(crg,c),(cbg,d)]:
    m.mem_write(addr,pack('<256i',*values))
guard=b'\x98'*32
for step in range(32):
    w=4096
    sy,scb,scr,out=y+step%4,cb+(step//4)%4,cr+step%2,rgb+step%4
    p=rng.randbytes(w)
    q=bytes(range(256))*8
    r=bytes((step*8+i//256 for i in range(w//2)))
    m.mem_write(sy,p)
    m.mem_write(scb,q)
    m.mem_write(scr,r)
    m.mem_write(out-32,guard+bytes(3*w)+guard)
    arm.call('s26_unpack',sy,scb,scr,out,tables,base,sy+w)
    expect=bytearray(guard)
    for i in range(w):
        x,z=q[i//2],r[i//2]
        green=base+((c[z]+d[x])>>16)
        expect.extend(limit[ptr+p[i]-rngtab] for ptr in (a[z],green,b[x]))
    expect.extend(guard)
    assert m.mem_read(out-32,len(expect))==expect
print('PASS ARM 422, all 65536 Cb/Cr pairs, signed G, RGB offsets 0..3, guards')
