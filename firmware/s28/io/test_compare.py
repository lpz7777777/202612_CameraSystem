#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Execute both real 700D compare functions on a virtual ARM core.
Use the build's own ELF including ARM/Thumb and libc. No SD access.
"""
import argparse
from pathlib import Path
import random

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC,
                               UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_SP, UC_ARM_REG_R4, UC_ARM_REG_R11)

ROOT=Path.home()/'ml700d-work'
A,B=0x400000,0x500000
SP,RETURN=0x600000,0x700000


def check(ok, msg):
    if not ok:
        raise AssertionError(msg)


def run(tree, label, arm):
    binary = tree/'platform/700D.115/build/magiclantern'
    u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    u.mem_map(0,0x300000)
    with binary.open('rb') as f:
        elf=ELFFile(f)
        for seg in elf.iter_segments():
            if seg['p_type']=='PT_LOAD' and seg['p_filesz']:
                u.mem_write(seg['p_vaddr'],seg.data())
        symbol,=elf.get_section_by_name('.symtab').get_symbol_by_name('cr_equal')
        start=symbol['st_value']
        size=symbol['st_size']
    check((start&1)==int(not arm),'unexpected ISA')
    # Leave holes after the two DMA pages and after the stack.
    for end in (A,B,SP): u.mem_map(end-65536,65536)
    u.mem_map(RETURN,4096)
    pattern=random.Random(700).randbytes(65536)
    u.mem_write(A-65536,pattern)
    u.mem_write(B-65536,pattern)
    for reg in range(UC_ARM_REG_R4,UC_ARM_REG_R11+1):
        u.reg_write(reg,0xa0+reg)
    trials=0
    def compare(n,corrupt=None):
        nonlocal trials
        trials+=1
        off=(n+3)&~3
        if corrupt is not None:
            u.mem_write(B-off+corrupt,bytes([pattern[-off+corrupt]^0x20]))
        u.reg_write(UC_ARM_REG_SP,SP)
        u.reg_write(UC_ARM_REG_LR,RETURN)
        u.reg_write(UC_ARM_REG_R0,A-off)
        u.reg_write(UC_ARM_REG_R1,B-off)
        u.reg_write(UC_ARM_REG_R2,n)
        u.emu_start(start,RETURN,count=300000)
        check(u.reg_read(UC_ARM_REG_PC)==RETURN and u.reg_read(UC_ARM_REG_SP)==SP,
              (label,"return",n,corrupt))
        check(bool(u.reg_read(UC_ARM_REG_R0))==(corrupt is None),
              (label,"result",n,corrupt))
        for reg in range(UC_ARM_REG_R4,UC_ARM_REG_R11+1):
            check(u.reg_read(reg)==0xa0+reg, (label,"saved register",reg))
        if corrupt is not None:
            u.mem_write(B-off+corrupt,bytes([pattern[-off+corrupt]]))
    count=0
    def counted(uc,address,length,_):
        nonlocal count
        # On an exact multiple of 16 only count instructions within cr_equal.
        # This excludes the common final memcmp(.,.,0) and any ELF veneer.
        if (start&~1)<=address<(start&~1)+size:
            count+=1
    hook=u.hook_add(UC_HOOK_CODE,counted)
    compare(65536)
    u.hook_del(hook)
    for n in (*range(65),127,128,129,508,511,512,513,8192,16384,32768,65024,65535,65536):
        compare(n)
        for bad in (range(n) if n<65 else {0,1,3,4,15,16,31,n//2,n-4,n-2,n-1}):
            compare(n,bad)
    check(count>=16000,(label,count))
    print(f"PASS {label} {trials} cases, size {size}, 64 KiB equal {count} instructions")
    return count


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--old',type=Path)
    p.add_argument('--new',type=Path)
    args=p.parse_args()
    before=run(args.old or Path((ROOT/'s24.path').read_text().strip()),"S24",False)
    after=run(args.new or Path((ROOT/'s28.path').read_text().strip()),"S28",True)
    check(after<before,'comparison cost')
    print(f'Equal 64 KiB instruction reduction {100*(1-after/before):.2f}%')


if __name__=='__main__':
    main()
