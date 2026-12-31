#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify the exact S26 ARM946E-S overlapping copy against an immutable slice.
Use the standalone cross compiler, or --elf FILENAME for a built release.
"""
import argparse
from pathlib import Path
import random
import subprocess
import tempfile

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP, UC_ARM_REG_R4, UC_ARM_REG_R11)

SRC=Path(__file__).resolve().parents[1]/'src/storage/stream.inc'
PAGE,STACK,RET,ENTRY=0x10000,0x30000,0x40000,0x50000

def require(test,detail):
    if not test:
        raise AssertionError(detail)

def code():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--elf',type=Path)
    opts=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='s26-slide-') as tmp:
        binary=opts.elf
        if not binary:
            binary=Path(tmp)/'slide.o'
            source=SRC.read_text()
            begin=source.index('static __attribute__',source.index('Right-shift a word-aligned'))
            fragment=source[begin:source.index('#else',begin)].replace('static __attribute__','__attribute__')
            subprocess.run(['arm-none-eabi-gcc','-mcpu=arm946e-s','-mthumb',
                '-Os','-Wall','-Werror','-fomit-frame-pointer','-xc','-','-c','-o',binary],
                input=fragment,text=True,check=True)
        with binary.open('rb') as f:
            elf=ELFFile(f)
            sym,=elf.get_section_by_name('.symtab').get_symbol_by_name('cr_slide')
            section=elf.get_section(sym['st_shndx'])
            start=sym['st_value']-section['sh_addr']
            require(not start%4,'expected ARM code')
            return section.data()[start:start+sym['st_size']]

def main():
    executable=code()
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    cpu.mem_map(PAGE,65536)
    cpu.mem_map(STACK-4096,4096)
    cpu.mem_map(RET,4096)
    cpu.mem_map(ENTRY,4096)
    cpu.mem_write(ENTRY,executable)
    data=random.Random(700).randbytes(65536)
    trials=0
    for i in range(UC_ARM_REG_R4,UC_ARM_REG_R11+1):
        cpu.reg_write(i,0xa0+i)
    for shift in range(4,512,4):
        for length in (*range(36),63,64,65,511,512,513,
                       *(n-512 for n in (8192,16384,32768,65536)),
                       65536-shift,65535-shift):
            size=min(65536,length+shift+64)
            original=data[:size]
            expected=original[:shift]+original[:length]+original[length+shift:]
            cpu.mem_write(PAGE,original)
            for reg,val in ((UC_ARM_REG_R0,PAGE),(UC_ARM_REG_R1,length),
                            (UC_ARM_REG_R2,shift),(UC_ARM_REG_LR,RET),(UC_ARM_REG_SP,STACK)):
                cpu.reg_write(reg,val)
            cpu.emu_start(ENTRY,RET,count=20000)
            require(cpu.reg_read(UC_ARM_REG_PC)==RET,'return address')
            require(cpu.reg_read(UC_ARM_REG_SP)==STACK,'stack balance')
            require(cpu.mem_read(PAGE,size)==expected,(shift,length))
            for i in range(UC_ARM_REG_R4,UC_ARM_REG_R11+1):
                require(cpu.reg_read(i)==0xa0+i,('register',i))
            trials+=1
    print(f'PASS {trials} overlapping moves, all 127 word-aligned skews, '
          f'four page sizes, tails, both guard pages, saved registers. ARM code {len(executable)} bytes.')

if __name__=='__main__':
    main()
