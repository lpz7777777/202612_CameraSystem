#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the raw ARM emitter independently, including uncommitted fallback."""
from pathlib import Path
from random import Random
from struct import pack
import sys
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here/'../../s11/jpeg/tests'))
from arm import Arm, ARENA

d=Path(sys.argv[1])
tests=((Arm(d/'s20.elf'),'s15_pack'),(Arm(d/'s21.elf'),'s21_pack'))
state,block,dc,ac,dst=(ARENA+i*4096 for i in range(5))
rng=Random(70021)
def table(width,ones=False):
    # Stress arbitrary lengths, including absent entries. No decoder needs
    # these artificial codes to form a prefix tree.
    codes=[(1<<n)-1 if ones else rng.randrange(1<<n) for n in width]
    pairs=[]
    for i in range(128):
        v=(i&15)-8
        n=abs(v).bit_length()
        symbol=(i&~15)+n
        value=(codes[symbol]<<n)|((v-(v<0))&((1<<n)-1))
        pairs.append((value<<5)|(width[symbol]+n) if v and width[symbol] else 0)
    return pack('<128I256H256B',*pairs,*codes,*width)

guard=bytes([0xa7])*432
passed=failed=0
for mode in range(12):
    width=([15]*256 if mode==0 else
           [16]*256 if mode==1 else
           [rng.randrange(mode%3,17) for _ in range(256)])
    for ptr in (dc,ac):
        data=table(width,mode==0)
        for cpu,_ in tests: cpu.uc.mem_write(ptr,data)
    for j in range(240):
        bits=j&7
        buf=rng.getrandbits(bits)<<(24-bits)
        init=pack('<IIII',dst,400,buf,bits)
        last=rng.randint(-1024,1023)
        coeff=[rng.randint(-1024,1023)]+[0]*63
        if j<128:
            if j%64: coeff[j%64]=rng.choice([1,-8,7,8,-9,-1023,1023])
        elif j==128:
            coeff=[1023]*64
            last=1023
        elif j==129:
            coeff[0]=-2048
            last=0
        elif j==130:
            coeff[63]=-1024
        else:
            for k in range(rng.randrange(1,64)):
                coeff[rng.randrange(1,64)]=rng.choice((rng.randint(-1023,1023),rng.randint(-8,7)))
        out=[]
        for cpu,fn in tests:
            m=cpu.uc
            m.mem_write(state,init)
            m.mem_write(block,pack('<64h',*coeff))
            m.mem_write(dst,guard)
            ok=cpu.call(fn,state,block,last&0xffffffff,dc,ac)
            status=m.mem_read(state,16)
            assert m.mem_read(dst+400,32)==guard[-32:]
            if not ok: assert status==init
            out.append((ok,status,m.mem_read(dst,400) if ok else None))
        assert out[0]==out[1],(mode,j,coeff)
        if out[1][0]: passed+=1
        else: failed+=1
assert passed>500 and failed>50
print("PASS identical ARM entropy code and guards",passed,"success,",failed,"uncommitted fallback")
