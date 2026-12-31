#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""700D.115 YuvToJpeg guest. No device API, ROM export or physical DMA."""
from pathlib import Path
import sys
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 's35/field'))
import passes as p
from jpeg import CFG, RESULT, LOCK
from dcf import CTX
from tile import F
from fixture import JP, JP_RAM, BASE, R, OUTPUT, word, dma_count

assert __debug__, "checks are required"
SLOTS, FALLBACK = word(0xa6e240), word(0xa6e66c)
SUITE22 = word(0x5f3518) + 44 * 22
CHANS = (22, 21, 28)
ACTIVE = 0x20000001
RENEW = 0x20000003
POP_RENEW = 0x20000006

class Hold(Exception):
    """Keep all still-owned memory and callbacks quarantined in this guest."""

class Trial(p.Replay):
    def reset(self, case, blocks):
        self.starts = []
        self.regs = []
        self.dma = {}
        self.dispatch = {}
        self.shadow = {}
        self.segments = []
        self.deliveries = []
        self.cleanup = []
        self.pending = None
        self.released = False
        self.ack = None
        self.inject = None
        self.unsafe_baseline = False
        self.buffers = []
        next_addr = OUTPUT
        for n in blocks:
            assert n > 0 and n % 32 == 0
            self.buffers.append(next_addr)
            next_addr += ((n + 4095) & -4096) + 8192
        assert next_addr < 0x49000000
        super().reset(case, blocks)
        self.slots = {ch:SLOTS+32*ch for ch in CHANS}
        self.io = {ch:self.val(self.edmac+4)+(ch&15)*256 for ch in CHANS}
        for slot in self.slots.values():
            self.write(slot, 0, 0, FALLBACK, FALLBACK, FALLBACK, 0, 0, 0)

    def trace(self, u, pc, sz, ctx):
        a,b,c,d = (u.reg_read(R+i) for i in range(4))
        if BASE+0x424098 <= pc < BASE+0x4240a4 or BASE+0x15bc1c <= pc < BASE+0x15bc6c or BASE+0x15dc40 <= pc < BASE+0x15dc90:return
        if pc == 0x16564:
            assert self.val(u.reg_read(F.SP)) == p.TOP_DONE and c in (4,5)
            self.actions.append("notify"+str(c))
            return self.ret()
        if pc == 0x8900:
            return self.ret(self.buffers[self.chunks.index(a)])
        if pc in F.REG:
            key = a,F.REG.index(pc)
            assert key not in self.cbr
            self.cbr[key] = b
        if pc in F.UNREG:
            del self.cbr[a,F.UNREG.index(pc)]
        if pc == 0x13344 and b != 100:
            self.dispatch[d] = c
            return self.ret()
        if pc == 0x118e4:
            self.actions.append('abort'+str(a))
            self.pending = a
        if pc == 0x1192c:
            self.actions.append('partial'+str(a))
        if (0x10f90 <= pc < 0x11274 or 0x118e4 <= pc < 0x11b74
                or BASE+0x5f3914 <= pc < BASE+0x5f397c):
            return
        if pc == BASE+0x2c29e8:
            self.shadow[a] = b
            if hasattr(self,'io') and a == self.io[22] and b == 1:
                base = self.io[22]
                dest = self.shadow[base+8]
                index = [v & ~0x40000000 for v in self.buffers].index(dest)
                size = dma_count(self.dma[base+12])
                assert size == self.sizes[index]
                assert self.val(SUITE22+16) == self.chunks[index]
                assert self.shadow[base+4] == self.val(SUITE22)
                self.segments.append((index,size,self.shadow[base+4]))
        if pc in (BASE+0x2c2a08,BASE+0x2c2a84) and not JP <= a < JP+4096:
            return self.ret(self.shadow.get(a,0))
        if pc == 0x63c4 and a == 0x1020:
            assert a == 0x1020 and self.ack is None
            self.ack = self.current
            return self.ret()
        if pc == 0x62d8 and a == 0x1020:
            assert b == 1000 and self.pending in (28,21)
            self.stop = 'wait'
            return u.emu_stop()
        if pc == BASE+0x2c7208:
            self.released = True
        return super().trace(u,pc,sz,ctx)

    def deliver(self,ch,status):
        assert self.dispatch[ch] == (0x11144 if ch == 28 else 0x10f90)
        self.shadow[self.io[ch]+48] = status
        self.current = ch
        self.enter(self.dispatch[ch], ch, irq=True)
        assert self.assertion is None
        self.deliveries.append((ch,status))
        self.current = None

    def event(self):
        # Real guest cleanup paused in TakeSemaphore. Deterministically
        # inject IRQ(s), resume the task with the mocked OS return code.
        ch = self.pending
        assert ch in (28,21) and self.val(self.slots[ch]) == 1
        assert self.shadow[self.io[ch]+52] == 3
        self.ack = None
        for status in self.inject.get(ch,[0]):
            self.deliver(ch,status)
        self.cleanup.append((ch,self.ack))
        if self.ack != ch:
            if self.unsafe_baseline:
                return 9
            raise Hold('missing abort IRQ '+str(ch))
        assert self.shadow[self.io[ch]+52] == 0
        self.pending = None
        return 0

    def handoff(self):
        self.write(p.OV+48,p.SUITE)
        self.deliver(28,1)
        assert self.actions[-1] == 'notify5'
        for event in (p.TOP_DONE,p.YUV_READY):
            self.enter(BASE+0x15cabc,0x9a000,0,event)
        assert self.rear == p.BLOCK
        assert [k for k,v in self.starts if k==28] == [28,28]

    def jp(self,n):
        assert self.irq == BASE+0x2c3008 and self.val(JP_RAM+48) == BASE+0x2c2e64
        assert 0 <= n < 0x10000000
        self.write(JP+0x44,0x400)
        self.write(JP+0x20,0,0xa0000000|n)
        self.enter(self.irq,irq=True)
        assert self.val(CTX+56) == n
        assert self.val(SUITE22+4) == self.val(self.slots[22]) == 2

    def teardown(self, inject=None, baseline=False):
        self.inject = inject or {}
        self.unsafe_baseline = baseline
        self.enter(BASE+0x424c84,CFG)
        self.enter(BASE+0x424cbc,LOCK,CFG,RESULT)
        self.result = self.val(RESULT)
        assert not self.cbr and self.released and self.read(CTX+8,3) == (0,0,0)
        assert self.resets == [28,22,21]
        assert self.assertion is None
        return self.result
