#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Track ARM data-side instructions and byte counts on exact synthetic IDCT vectors."""
from pathlib import Path
import sys
from struct import pack
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_PC
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'s11/jpeg/tests'))
from arm import Arm, ARENA

d=Path(sys.argv[1])
ctx,comp,block,quant,rows,values,limit=(ARENA+4096*j for j in range(7))
cpus=[Arm(d/f's{v}.elf') for v in (27,28)]
def observe(uc,access,addr,size,value,events):
    events.append((uc.reg_read(UC_ARM_REG_PC),addr,size))

for cpu in cpus:
    cpu.uc.mem_write(ctx+292,pack('<I',limit+384))
    cpu.uc.mem_write(comp+84,pack('<I',quant))
    cpu.uc.mem_write(limit,bytes(range(256))*4)
    cpu.uc.mem_write(rows,pack('<8I',*(values+i*16 for i in range(8))))
    cpu.events=[]
    cpu.uc.hook_add(UC_HOOK_CODE,lambda *args:None,None,0x10000,ARENA-1)
    cpu.uc.hook_add(UC_HOOK_MEM_READ,observe,cpu.events,block,block+127)
    cpu.uc.hook_add(UC_HOOK_MEM_READ,observe,cpu.events,quant,quant+255)
for height in [1,4,8]:
    # Explicitly exercise full 8x8 entry (mode zero) with each possible
    # per-column support. All ordinary 8-bit precision multipliers.
    coeff=[(k+1)*(-1 if k%3 else 1) if k<8*height else 0 for k in range(64)]
    q=[(5*j+7)%253+1 for j in range(64)]
    pairs=[]
    outputs=[]
    for version,cpu in enumerate(cpus):
        transpose=lambda a:[a[(i&7)*8+(i>>3)] for i in range(64)]
        c=transpose(coeff) if version else coeff
        weights=pack('<64H',*transpose(q))+bytes(128) if version else pack('<64i',*q)
        cpu.uc.mem_write(block,pack('<64h',*c))
        cpu.uc.mem_write(quant,weights)
        cpu.uc.mem_write(values,b'\xab'*128)
        cpu.events.clear()
        cpu.call('jpeg_idct_islow',ctx,comp,block,rows,8)
        outputs.append(cpu.uc.mem_read(values,128))
        # One LDM triggers one callback per word at the same instruction
        # address. Each column reads both arrays, so two runs of an LDM
        # are always separated by another instruction's memory event.
        op=sum(i==0 or cpu.events[i-1][0]!=pc for i,(pc,addr,size) in enumerate(cpu.events))
        data=sum(size for pc,addr,size in cpu.events)
        pairs.append((op,data))
    assert outputs[0]==outputs[1]
    assert pairs[1][0]<pairs[0][0],pairs
    print(f'PASS IDCT rows {height}, ARM loads / requested bytes, coefficients + quantizers only, S27 {pairs[0]}, S28 {pairs[1]}')
for delta in range(0,32,4):
    p=block+delta
    cpu=cpus[1]
    cpu.uc.mem_write(p-32,b'\x97'*576)
    cpu.call('s28_zero4',p)
    assert cpu.uc.mem_read(p-32,576)==b'\x97'*32+bytes(512)+b'\x97'*32
print('PASS four-block zeroing, every word alignment within 32 bytes, 512 cleared bytes, canaries')

