#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Measure ARM IDCT stack traffic and compare integer and row edge cases."""
from pathlib import Path
from struct import pack
from random import Random
import sys
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R4 as R4

if not __debug__: raise RuntimeError('Assertions required')
root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'firmware/s11/jpeg/tests'))
from arm import Arm, ARENA, STACK

def main(d):
    cpus=[Arm(d/(name+'.elf')) for name in ('orig','s28')]
    src,tab,rows,dst,limit=(ARENA+0x1000*i for i in range(5))
    rng=Random(0x330700)
    before=rng.randbytes(32*8)
    test_range=rng.randbytes(1024)
    saved=[rng.getrandbits(32) for _ in range(8)]
    lanes=list(range(8))
    edges=[-32768,-32767,-1023,-1,0,1,1023,32766,32767]
    for cpu in cpus:
        cpu.uc.mem_write(limit,test_range)
        for i,v in enumerate(saved):
            cpu.uc.reg_write(R4+i,v)
    for i in range(4096):
        short=i&1
        wide=bool(i&2)
        off=i%23+1
        rng.shuffle(lanes)
        row_ptr=pack('<8I',*(dst+32*lane for lane in lanes))
        c=[0]*64
        for x in range(4 if short else 8):
            for y in range(4-x if short else 8):
                c[8*x+y]=rng.choice(edges) if i&4 else rng.randint(-32768,32767)
        data=pack('<64h',*c)
        weights=[rng.randint(1,65535 if wide else 32767) for _ in range(64)]
        weights[0]=65535 if wide else 32767
        q=pack('<64H',*weights)+pack('<4I',int(wide),0,0,0)*8
        out=[]
        counts=[]
        for cpu in cpus:
            m=cpu.uc
            m.mem_write(dst,before)
            m.mem_write(rows,row_ptr)
            m.mem_write(src,data)
            m.mem_write(tab,q)
            traffic=[]
            if i<8:
                hook=m.hook_add(UC_HOOK_MEM_READ|UC_HOOK_MEM_WRITE,
                    lambda uc,kind,addr,size,val,user:traffic.append(size),
                    begin=STACK-308,end=STACK-1)
            cpu.call('s28_idct',src,tab,rows,off,limit,short)
            if i<8:
                m.hook_del(hook)
                counts.append(sum(traffic))
            for j,v in enumerate(saved):
                assert m.reg_read(R4+j)==v
            assert m.mem_read(rows,len(row_ptr))==row_ptr
            assert m.mem_read(src,len(data))==data and m.mem_read(tab,len(q))==q
            buf=m.mem_read(dst,len(before))
            assert all(a==b for j,(a,b) in enumerate(zip(buf,before)) if not off<=j%32<off+8)
            out.append(buf)
        assert out[0]==out[1], (i,short,wide)
        if counts:
            print('stack read + write bytes',i,counts)
            # S33 already contains the register optimizations. Exact parity required.
            assert counts[0]==counts[1] and counts[0]>0
    print('PASS 4096 direct ARM IDCT blocks. Shuffled rows, 16-bit coefficient extremes, signed and unsigned DQT, ABI, guards')
if __name__=='__main__':
    main(Path(sys.argv[1]))
