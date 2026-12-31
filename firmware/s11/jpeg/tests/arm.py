# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the exact ARM object against memory streams using Unicorn."""
import struct
from io import BytesIO
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_R0 as R0, UC_ARM_REG_R1 as R1, UC_ARM_REG_R2 as R2,
    UC_ARM_REG_PC as PC, UC_ARM_REG_LR as LR, UC_ARM_REG_SP as SP)

ARENA, DIMS, ROW = 0x80000, 0x1c0000, 0x1d0000
READ, WRITE, END = 0x200000, 0x200100, 0x200200
STACK = 0x300000

class Arm:
    def __init__(self, elf_path):
        self.uc = m = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        m.mem_map(0x10000, 0x300000)
        with open(elf_path, 'rb') as f:
            elf = ELFFile(f)
            for s in elf.iter_segments():
                if s.header.p_type == 'PT_LOAD':
                    addr = s.header.p_vaddr
                    assert addr >= 0x10000 and addr+s.header.p_memsz < ARENA
                    m.mem_write(addr, s.data())
            self.syms = {s.name:s.entry.st_value for s in
                         elf.get_section_by_name('.symtab').iter_symbols()}
        m.hook_add(UC_HOOK_CODE, self.read, begin=READ, end=READ)
        m.hook_add(UC_HOOK_CODE, self.write, begin=WRITE, end=WRITE)
        m.mem_write(STACK-16384, b'\xa7'*16384)

    def read(self, m, addr, size, data):
        buf = self.src.read(m.reg_read(R2))
        m.mem_write(m.reg_read(R1), buf)
        m.reg_write(R0, len(buf))
        m.reg_write(PC, m.reg_read(LR))

    def write(self, m, addr, size, data):
        n = m.reg_read(R2)
        self.out.write(m.mem_read(m.reg_read(R1), n))
        m.reg_write(R0, n-self.short)
        m.reg_write(PC, m.reg_read(LR))

    def call(self, name, *args):
        m = self.uc
        for i, arg in enumerate(args):
            if i<4:
                m.reg_write(R0+i, arg)
            else:
                m.mem_write(STACK+4*(i-4), struct.pack('<I', arg))
        m.reg_write(LR, END)
        m.reg_write(SP, STACK)
        m.emu_start(self.syms[name], END, timeout=10_000_000)
        assert m.reg_read(PC)==END and m.reg_read(SP)==STACK
        return m.reg_read(R0)

    def run(self, src, length, preview=False, short=False, thumb=False):
        m = self.uc
        self.src, self.out, self.short = BytesIO(src), BytesIO(), short
        canary = b'\x83'*32
        m.mem_write(ARENA+length, canary)
        try:
            if preview:
                if not self.call('js_preview_open', ARENA, length, READ, 0, DIMS, DIMS+4):
                    return None
            elif not self.call('js_open', ARENA, length, READ, WRITE, 0, DIMS, DIMS+4):
                return None
            w,h = struct.unpack('<II', m.mem_read(DIMS, 8))
            assert 0<w<=5184 and 0<h<=5184
            assert self.out.tell()==0
            if thumb:
                if not self.call('js_thumbnail_read', ARENA, ROW):
                    return None
                assert any(m.mem_read(ROW,160*120*3))
                m.mem_write(ROW,bytes([110])*160*120*3)
                if not self.call('js_thumbnail', ARENA, ROW,160,120,480):
                    return None
                assert self.out.tell()==0
            for y in range(h):
                if not self.call('js_read', ARENA, ROW):
                    return None
                if preview:
                    self.out.write(m.mem_read(ROW,w*3))
                elif not self.call('js_write', ARENA, ROW):
                    return None
            if not self.call('js_finish', ARENA):
                return None
            self.used = length - struct.unpack('<I', m.mem_read(ARENA+4,4))[0]
            return self.out.getvalue()
        finally:
            assert m.mem_read(ARENA+length, len(canary)) == canary


def test_arm(native, path, size, psize, sample, fixture):
    arm = Arm(path)
    for subsampling in [1,2,0]:
        for dims in [(5184,16), (157,143)]:
            src = sample(*dims, subsampling, exif_kb=60)
            result = arm.run(src, size)
            assert result and result == native.process(src)
            a = arm.used
            result = arm.run(src, psize, preview=True)
            assert result and result == native.preview(src)[1]
            print('ARM',dims,subsampling,'full + preview identical, used',a,arm.used)
    assert arm.run(src[:-2], size) is None
    assert arm.run(src, size, short=True) is None
    assert arm.run(src[:-2], psize, preview=True) is None
    assert arm.run(b'', psize, preview=True) is None
    assert arm.run(b'\xff\xd8', size) is None
    assert arm.run(sample(33,16,2,True), size) is None
    assert arm.run(src, size)==native.process(src)
    updated = arm.run(fixture,size,thumb=True)
    assert updated and updated == native.process(fixture,thumb=True)
    print('ARM IFD1 decode, rewrite and main JPEG identical to host.')
    stack = bytes(arm.uc.mem_read(STACK-16384,16384))
    print('ARM bad input, short write, reuse OK. Stack high water (bytes):', len(stack.lstrip(b'\xa7')))
