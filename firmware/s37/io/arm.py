#!/usr/bin/env python3
"""Verify S37's ARM slide kernel from the built object without rebuilding firmware."""
from pathlib import Path
import random,sys
from elftools.elf.elffile import ELFFile
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM
from unicorn.arm_const import (UC_ARM_REG_PC,UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,
    UC_ARM_REG_R4,UC_ARM_REG_R11,UC_ARM_REG_SP,UC_ARM_REG_LR)


def verify(obj):
    with obj.open('rb') as f:
        elf=ELFFile(f)
        symtab=elf.get_section_by_name('.symtab')
        s,=symtab.get_symbol_by_name('cr_slide')
        for name,state in [('cr_slide',0),('cr_equal',0),('cr_copy',1)]:
            symbol,=symtab.get_symbol_by_name(name)
            assert symbol['st_value']&1==state
            print(name,'Thumb' if state else 'ARM',symbol['st_size'])
        section=elf.get_section(s['st_shndx'])
        off=s['st_value']-section['sh_addr']
        code=section.data()[off:off+s['st_size']]
    page,stack,entry,ret=0x10000,0x40000,0x50000,0x60000
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    cpu.mem_map(page,131072)
    for p in (stack-4096,entry,ret):cpu.mem_map(p,4096)
    cpu.mem_write(entry,code)
    for reg in range(UC_ARM_REG_R4,UC_ARM_REG_R11+1):cpu.reg_write(reg,0xa0+reg)
    b=random.Random(700).randbytes(131072)
    trials=0
    for delta in range(4,512,4):
        for cap in (8192,16384,32768,57344,65536):
            body=(cap-512)*2
            for n in [body,body-delta]+([cap-delta,2*cap-delta] if cap==65536 else []):
                start=page+131072-2*cap
                cpu.mem_write(start,b[:2*cap])
                for reg,x in [(UC_ARM_REG_R0,start),(UC_ARM_REG_R1,n),(UC_ARM_REG_R2,delta),
                              (UC_ARM_REG_SP,stack),(UC_ARM_REG_LR,ret)]:cpu.reg_write(reg,x)
                cpu.emu_start(entry,ret,count=25000)
                assert cpu.reg_read(UC_ARM_REG_PC)==ret and cpu.reg_read(UC_ARM_REG_SP)==stack
                assert cpu.mem_read(start,2*cap)==b[:delta]+b[:n]+b[n+delta:2*cap]
                assert n+delta<=2*cap
                assert all(cpu.reg_read(r)==0xa0+r for r in range(UC_ARM_REG_R4,UC_ARM_REG_R11+1))
                trials+=1
    print('PASS',trials,'ARM pair moves, 127 displacements, 5 page sizes, including exact-fill S37 shifts')

if __name__=='__main__':
    tr=Path((Path.home()/'ml700d-work/s37.path').read_text().strip())
    verify(Path(sys.argv[1]) if len(sys.argv)>1 else tr/'platform/700D.115/build/menu.o')
