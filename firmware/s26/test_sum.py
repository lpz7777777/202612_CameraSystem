#!/usr/bin/env python3
"""Checksums from the actual linked ARM binaries including unaligned short tails."""
from pathlib import Path
import random
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_BLOCK
from unicorn.arm_const import (UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC,UC_ARM_REG_R0,
    UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R4,UC_ARM_REG_R11)

def check(version):
    u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    root=Path((Path.home()/f'ml700d-work/{version}.path').read_text().strip())
    u.mem_map(0,0x300000)
    with (root/'platform/700D.115/build/magiclantern').open('rb') as fp:
        e=ELFFile(fp)
        for s in e.iter_segments():
            if s['p_type']=='PT_LOAD' and s['p_filesz']:
                u.mem_write(s['p_vaddr'],s.data())
        name,=e.get_section_by_name('.symtab').get_symbol_by_name('lab_sum')
        entry=name['st_value']
    assert entry%4==0
    stop=0x700000
    u.mem_map(stop,4096)
    u.mem_map(0x4f0000,65536)
    u.mem_map(0x5f0000,65536)
    data=random.Random(11525).randbytes(65536)
    u.mem_write(0x4f0000,data)
    for r in range(UC_ARM_REG_R4,UC_ARM_REG_R11+1): u.reg_write(r,0x2400+r)
    def run(n,off,seed):
        assert n+off<=65536
        for r,v in [(UC_ARM_REG_LR,stop),(UC_ARM_REG_SP,0x600000),(UC_ARM_REG_R0,seed),
                (UC_ARM_REG_R1,0x500000-n-off),(UC_ARM_REG_R2,n)]:
            u.reg_write(r,v)
        u.emu_start(entry,stop,count=1_000_000)
        assert u.reg_read(UC_ARM_REG_PC)==stop and u.reg_read(UC_ARM_REG_SP)==0x600000
        for r in range(UC_ARM_REG_R4,UC_ARM_REG_R11+1):assert u.reg_read(r)==0x2400+r
        for x in data[65536-n-off:65536-off]:seed=((seed^x)*16777619)&0xffffffff
        assert u.reg_read(UC_ARM_REG_R0)==seed,(version,n,off,hex(seed))
    lengths=[*range(96),255,256,511,512,513,4095,4096,8192,16384,65532]
    steps=[]
    u.hook_add(UC_HOOK_BLOCK,lambda uc,addr,n,ctx:steps.append(n//4))
    for n in lengths:
        for off in range(4):run(n,off,(2166136261^n) if off else 0)
    steps.clear()
    run(65536,0,2166136261)
    print("PASS",version,len(lengths)*4+1,"FNV spans. 64 KiB ARM instructions",sum(steps))
    return sum(steps)

old,new=check('s24'),check('s26')
assert 0<new<old
