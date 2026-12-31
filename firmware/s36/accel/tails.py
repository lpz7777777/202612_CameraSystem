#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent scalar oracles, real ARM functions, opposite page ends."""
from pathlib import Path
import random
import struct
import sys

if not __debug__: raise RuntimeError('Assertions required')
root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'firmware/s11/jpeg/tests'))
from arm import Arm
from unicorn import UC_PROT_NONE
rng=random.Random(0x700D0036)
cpu=Arm(Path(sys.argv[1])/'s28.elf')
mem=cpu.uc
guard=b'\x9e'*32
ends=(0x90000,0xa0000,0xb0000)
for stop in ends:
    mem.mem_protect(stop,4096,UC_PROT_NONE)

def load(data):
    dest=[]
    for stop,blob in zip(ends,data):
        addr=stop-len(blob)
        assert not (addr&3)
        mem.mem_write(addr-32,guard+blob)
        dest.append(addr)
    return dest

def verify(dest,expected):
    for addr,blob in zip(dest,expected):
        assert bytes(mem.mem_read(addr-32,len(blob)+32))==guard+blob

def pack(arr):
    return struct.pack('<%dH'%len(arr),*arr)

# Every width accepted by the seven-sample horizontal path. Zero, max,
# replicated-border and irregular inputs, including 4, 8 and 12 columns.
max_w=5184
y=[rng.randrange(256) for i in range(max_w+6)]
y[:4]=[0]*4
y[-4:]=[255]*4
rgb=bytearray(rng.randbytes(4*len(y)))
rgb[3::4]=bytes(y)
h=[sum(y[i:i+7]) for i in range(max_w)]
old=[rng.randrange(1786) for i in range(max_w)]
rest=[rng.randrange(10711) for i in range(max_w)]
rest[0:2]=[0,10710]
current=pack([a+b for a,b in zip(rest,old)])
expected=pack([a+b for a,b in zip(rest,h)])
source,earlier,horizontal=bytes(rgb),pack(old),pack(h)
for w in range(4,max_w+1,4):
    row=source[:4*(w+6)]
    ptrs=load([row,current[:w*2],earlier[:w*2]])
    cpu.call('sf21_sharp',*ptrs,w)
    verify(ptrs,[row,expected[:w*2],horizontal[:w*2]])
print('PASS sf21_sharp 1296 widths, old row and vertical sums, guard pages')

# All eight complementary odd weight pairs and every possible wide tail length.
mix_cases=0
for n in range(8,129,8):
    top=[0,4096,0,4096]+[rng.randrange(4097) for i in range(n-4)]
    bottom=[4096,0,0,4096]+[rng.randrange(4097) for i in range(n-4)]
    for k in range(1,16,2):
        out=[((16-k)*a+k*b+8)//16 for a,b in zip(top,bottom)]
        a,b=pack(top),pack(bottom)
        ptrs=load([a,b,b'\x9a'*(n*4)])
        cpu.call('sf28_mix',*ptrs,n,(16-k)+(k<<16))
        verify(ptrs,[a,b,struct.pack('<%dI'%n,*out)])
        mix_cases+=1
print('PASS sf28_mix',mix_cases,'length/phase pairs, independent rounding, guard pages')

# All 16 wide tile lengths in both packed-LUT and segmented-LUT addressing.
# Include negative corrections, exact clamped endpoints, and partial slopes.
for ver in ('sf31_color_arm','sf31p_color_arm'):
    split=ver=='sf31p_color_arm'
    coords,lut,planes=0xc0000,0xd0000,0xe0000
    coeff=[rng.randrange(-1000,1001) for _ in range(768)]
    mem.mem_write(coords,struct.pack('<768I',*[(v<<17)&0xffffffff for v in coeff]))
    mem.mem_write(planes,struct.pack('<I',lut)*256)
    light=cpu.syms['sf25_light']
    for case in ((0,32767,65535),(1,65534,12068),(1024,0,65535)):
        mem.mem_write(lut,pack(case))
        for n in range(8,129,8):
            src=rng.randbytes(4*n)
            detail=[rng.randrange(-16000,16001) for i in range(n)]
            terms=struct.pack('<%di'%n,*[d<<16 for d in detail])
            ptrs=load([src,terms,b'\xa5'*(3*n)])
            pixels=bytearray()
            for i in range(n):
                for c,node in enumerate(case):
                    q=node-(node>>8)
                    if q not in (0,65280): q+=coeff[256*c+src[4*i+c]]
                    pixels.append(max(0,min(255,(q+detail[i])>>8)))
            cpu.call(ver,ptrs[0],ptrs[2],ptrs[1],0,n,coords,planes if split else lut,523,light,light)
            verify(ptrs,[src,terms,bytes(pixels)])
    print('PASS',ver,'48 dark runs, endpoint slopes and guard pages')
