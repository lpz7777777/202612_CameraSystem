#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Kernel comparison with exact IJG 10 layouts of the S27/S28 ARM builds."""
from pathlib import Path
from random import Random
from struct import pack, unpack
import sys
root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'firmware/s11/jpeg/tests'))
from arm import Arm, ARENA

rng=Random(0x70025)
d=Path(sys.argv[1])
cpus=[Arm(d/(version+'.elf')) for version in ('s27','s28')]
ctx,comp,block,rows,values,limit,quant=(ARENA+i*4096 for i in range(7))
# IJG's signed output table starts 384 bytes before sample_range_limit.
# Use a non-clipped lookup permutation to expose incorrect descale even
# for inputs that would otherwise be lost to saturation.
table=rng.randbytes(1024)
canary=rng.randbytes(8*32)
for cpu in cpus:
    cpu.uc.mem_write(ctx+292,pack('<I',limit+384))
    cpu.uc.mem_write(comp+84,pack('<I',quant))
    cpu.uc.mem_write(limit,table)
    cpu.uc.mem_write(rows,pack('<8I',*(values+i*32 for i in range(8))))

zig=(0,1,8,16,9,2,3,10,17,24,32,25,18,11,4,5,12,19,26,33,40,48,41,34,27,20,13,
     6,7,14,21,28,35,42,49,56,57,50,43,36,29,22,15,23,30,37,44,51,58,59,52,45,
     38,31,39,46,53,60,61,54,47,55,62,63)
for i in range(1024):
    last=i%64
    coeff=[0]*64
    for j in zig[:last+1]:
        if rng.randrange(4) or j==zig[last]:
            coeff[j]=rng.randint(-1023,1023)
    q=pack('<64i',*(rng.randint(1,65535 if i//64%3==1 else 255) for _ in range(64)))
    mode=3 if last==0 else 2 if last<3 else 1 if last<10 else 0
    out=[]
    for cpu in cpus:
        cpu.uc.mem_write(ctx+113,bytes([mode]))
        if cpu==cpus[0]:
            weights,values_c=q,coeff
        else:
            tr=lambda a:[a[(j&7)*8+(j>>3)] for j in range(64)]
            vals=tr(unpack('<64i',q))
            weights=pack('<64H',*vals)+pack('<4I',int(max(vals)>32767),0,0,0)*8
            values_c=tr(coeff)
        cpu.uc.mem_write(quant,weights)
        cpu.uc.mem_write(values,canary)
        cpu.uc.mem_write(block,pack('<64h',*values_c))
        cpu.call('jpeg_idct_islow',ctx,comp,block,rows,8)
        y=cpu.uc.mem_read(values,256)
        assert all(a==b for j,(a,b) in enumerate(zip(canary,y)) if not 8<=j%32<16)
        out.append(y)
    assert out[0]==out[1],(i,mode)
    src=(rng.randbytes(256) if i%4 else bytes([i%256])*256)
    qs=[rng.randint(1,[255,10,3,6][i%4]) for _ in range(64)]
    div=pack('<64i', *((0xffffffff//(q*8))+2 for q in qs))
    bound=ctx+512
    cut=[(8*min(32,*qs[8*x:8*x+8])-1)**2*499//1000 for x in range(2,8)]
    dst=ctx+1024
    out=[]
    for cpu in cpus:
        cpu.uc.mem_write(values,src)
        cpu.uc.mem_write(quant,div)
        cpu.uc.mem_write(dst-8,canary)
        cpu.uc.mem_write(bound,pack('<6H',*cut))
        cpu.call("s27_fused" if cpu==cpus[0] else "s28_fused",rows,8,quant,dst,bound)
        out.append(unpack('<64h',cpu.uc.mem_read(dst,128)))
        assert cpu.uc.mem_read(dst-8,8)==canary[:8] and cpu.uc.mem_read(dst+128,120)==canary[136:]
    assert out[0]==out[1],(i,[(j,out[0][j],out[1][j]) for j in range(64) if out[0][j]!=out[1][j]])
print('PASS 1024 ARM ISLOW IDCT and 1024 fused FDCT/quant blocks, all 64 zigzag endpoints, canaries')
