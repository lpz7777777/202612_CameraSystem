#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Arithmetic proof checks and independent ARM stress for S27."""
import sys
from struct import pack
from pathlib import Path
from random import Random
root=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(root/'firmware/s11/jpeg/tests'))
from arm import Arm, ARENA

# Half the absolute row: each entry is paired with a reflected input.
# DC and row 4 use exact quarter sums. The others use Q13 followed by
# the vertical shift by 15. Preserve the IJG integer asymmetries.
matrix=((8192,8192,8192,8192),
        (11363,9633,6437,2260),
        (10703,4433,4433,10703),
        (9633,2259,11362,6436),
        (8192,8192,8192,8192),
        (6437,11362,2261,9633),
        (4433,10704,10704,4433),
        (2260,6436,9633,11363))
for row in matrix:
    assert 2000*sum(k*k for k in row)<501*32768**2
    assert (255*sum(row)+1024)//2048<=4096
assert 8*4096**2 < 1<<31
for quant in range(1,65536):
    q=min(32,quant)
    cutoff=(8*q-1)**2*499//1000
    assert 0<cutoff<65536
    assert 4*cutoff*501 < (8*q-1)**2*1000
    for scale in (8,16):
        reciprocal=0xffffffff//(scale*quant)+2
        # The maximal guaranteed integral result maps exactly to zero
        # with the actual biased reciprocal, including the negative end.
        for value in (1-4*q,4*q-1):
            assert (value*reciprocal+(1<<31))>>32==0
print('PASS all 8 norms and 65535 quantizers, both table scales and signs')

rng=Random(7002701)
d=Path(sys.argv[1])
cpus=[Arm(d/(v+'.elf')) for v in ('s26','s27')]
rows,src,table,dst,threshold=(ARENA+4096*i for i in range(5))
guard=rng.randbytes(16)
for cpu in cpus:
    cpu.uc.mem_write(rows,pack('<8I',*(src+i*16 for i in range(8))))
for k in range(1024):
    # Flat regions, low gradients, very low quantization steps and
    # adversarial alternating chroma exercise both sides of the branch.
    q=1+k%32
    step=1+(k//32)%24
    col=k%5
    if k<896:
        raw=bytes(127+rng.randint(-step,step) for i in range(128))
    else:
        raw=bytes(255*rng.randrange(2) for i in range(128))
    quant=[min(q+rng.randrange(4),255) for _ in range(64)]
    scales=8 if k%3 else 16
    div=pack('<64i',*(0xffffffff//(scales*m)+2 for m in quant))
    bounds=pack('<6H',*((8*min(32,*quant[i:i+8])-1)**2*499//1000 for i in range(16,64,8)))
    results=[]
    for cpu,fn in zip(cpus,('s26_fused','s27_fused')):
        cpu.uc.mem_write(src,raw)
        cpu.uc.mem_write(table,div)
        cpu.uc.mem_write(threshold,bounds)
        cpu.uc.mem_write(dst-16,guard*10)
        cpu.call(fn,rows,col,table,dst,threshold)
        assert cpu.uc.mem_read(dst-16,16)==guard and cpu.uc.mem_read(dst+128,16)==guard
        results.append(cpu.uc.mem_read(dst,128))
    assert results[0]==results[1],k
print('PASS 1024 S26/S27 ARM transforms on low variations and extreme blocks')

src,y,cb,cr=(ARENA+32768*i for i in range(4))
for k in range(128):
    w=[16,32,48,160,320,5184][k%6]
    pix=rng.randbytes(w*3) if k%8 else bytes((0,255,0,255,0,255))*(w//2)
    results=[]
    for cpu in cpus:
        cpu.uc.mem_write(src+k%4,pix)
        for p,n in ((y,w),(cb,w//2),(cr,w//2)):
            cpu.uc.mem_write(p-16,guard+bytes(n)+guard)
        cpu.call('s14_422',src+k%4,y,cb,cr,w)
        result=[]
        for p,n in ((y,w),(cb,w//2),(cr,w//2)):
            assert cpu.uc.mem_read(p-16,16)==guard
            assert cpu.uc.mem_read(p+n,16)==guard
            result.append(cpu.uc.mem_read(p,n))
        results.append(result)
    assert results[0]==results[1],k
print('PASS 128 ARM RGB to 4:2:2 rows, unaligned source, Y/Cb/Cr guards')
