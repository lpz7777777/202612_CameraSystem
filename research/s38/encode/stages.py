#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""700D.115 offline staged JPEG transaction over original ARM service entry points.
The camera is never opened. Modelled RTOS calls and interrupts, no pixel output.
"""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/'research/s37/encode'))
from controller import Thumb, F, header, collect, TEMPLATE
from sizing import ceiling
from ticket import CODE, DATA, compile_handlers
from segmented import SUITE22, BASE, R, word, JP, JP_RAM
from dcf import CTX, CFG, RESULT, SUITE, IMAGE
from unicorn import UC_PROT_READ, UC_PROT_WRITE
sys.path.insert(0, str(ROOT/'research/s34/decode'))
from manager import Manager, TRY, FREE, QUEUE, IDS

assert __debug__
R_NOTICE, P_NOTICE, OTHER = range(0xa0300,0xa030c,4)
LIMIT = ceiling(TEMPLATE[:589])
CAP = 256*1024
assert 65536 < LIMIT['ceiling_bytes'] < CAP
BASELINE = [(22,0),(28,4)]
NORMAL = [(R_NOTICE,0x1234),(P_NOTICE,0x5678)]
IDLE_CB = BASE+0x4239f8


class Boundary(Exception):
    """No physical time or scheduler model past this boundary."""



class Stage(Manager, Thumb):
    mgr = False
    develop = False
    mutex_wait = False
    denied = False
    resets_seen = 0
    reset_stall = 0
    def managed(self, fn, *args):
        self.mgr = True
        try:
            return fn(*args)
        finally:
            self.mgr = False

    def trace(self,u,pc,sz,data):
        if CODE <= pc < CODE+4096:
            return
        if self.develop:
            if BASE+0x426390 <= pc < BASE+0x426414:
                return
            if pc == BASE+0x2c7064:
                self.denied = True
                return self.ret(13)
            if pc == BASE+0x2c3858:
                assert self.denied
                raise Boundary("develop-config-after-denial")
        if pc == 0x6460 and self.mgr and self.mutex_wait:
            raise Boundary("internal-mutex")
        if pc == BASE+0x2c30b4:
            self.resets_seen += 1
        if pc == BASE+0x2c30cc and self.reset_stall == self.resets_seen:
            self.polls += 1
            return
        if pc == BASE+0x4e33b0 and self.reset_stall:
            return self.ret()
        if pc == BASE + 0x2c36e4:
            self.write(JP, self.ready)
        if BASE+0x480c44 <= pc < BASE+0x480c70:
            return
        if pc == BASE+0x2c2d00:
            addr = u.reg_read(R)
            assert addr in self.t[2:9]
            table = {}
            for i in range(512):
                reg, val = self.read(addr+8*i, 2)
                if reg == 0xffffffff:
                    break
                assert 0xc0f00000 <= reg < 0xc0f40000 and reg % 4 == 0
                table[reg] = val
            else:
                raise AssertionError('table sentinel missing')
            self.scripts.append(table)
        if BASE+0x2c2d00 <= pc < BASE+0x2c2d40:
            if pc == BASE+0x2c2d3c:
                for reg,val in self.scripts[-1].items():
                    assert self.val(reg) == self.val(0x50000000+(reg & 0x3ffff)) == val
            return
        if BASE+0x423b88 <= pc < BASE+0x423c78 or BASE+0x424c14 <= pc < BASE+0x424c84:
            return
        if pc in (R_NOTICE,P_NOTICE,OTHER):
            self.notices.append((pc,u.reg_read(R)))
            return self.ret()
        assert pc not in (BASE+0x2c7064,0x12fd8,BASE+0x42492c,BASE+0x424ba4)
        if self.mgr:
            return Manager.trace(self,u,pc,sz,data)
        return Thumb.trace(self,u,pc,sz,data)

    def init(self):
        self.reset('normal',(CAP,))
        self.ready = 0x1010000
        # Only the guest's isolated register pages and synthetic mirror.
        rw = UC_PROT_READ | UC_PROT_WRITE
        reg = 0xc0f00000
        for off in range(0,0x40000,4096):
            if not any(a <= reg+off <= b for a,b,_ in self.uc.mem_regions()):
                self.uc.mem_map(reg+off,4096,rw)
        self.uc.mem_map(0x50000000,0x40000,rw)
        self.write(word(0x2c2bac)+8,0x50000000)
        code,self.cb = compile_handlers()
        self.uc.mem_write(CODE,code)
        self.notices = []
        self.polls = 0
        self.managed(self.prepare)
        self.other = self.managed(self.make,IDS)
        self.uc.mem_write(CFG,bytes(256))
        self.enter(BASE+0x35b8ac,0,CFG,0,0)
        self.t = self.read(CFG,42)
        assert self.t[14:17] == (0x00a0ffff,120,0)
        self.write(CFG+68,8)
        self.write(CFG+88,IMAGE)
        self.write(CFG+136,SUITE)
        self.handle = self.managed(self.call34, BASE+0x423b28, CFG)
        assert self.handle and self.val(self.handle+24) == 24
        self.alloc = self.allocated.copy()
        self.owner = sorted(self.read(*self.t[:2]))

    def lock(self):
        assert self.managed(self.call34,TRY,self.handle) == 0
        assert self.busy34() == sorted(self.read(*self.t[:2]))
        assert self.val(self.handle+4)==2
        assert self.read(QUEUE,2)==(QUEUE,QUEUE)

    def configure(self, own_abort=True):
        assert self.read(CTX,2) == (0,1)
        assert self.read(CTX+20,8) == (IDLE_CB,0)*4
        assert not self.cbr and self.busy34() == self.owner
        self.private = own_abort
        if own_abort:
            # Only the fixed thumbnail profile. Keep reset and suite error returns.
            assert not any(self.t[7:14]) and not self.t[3]
            self.write(DATA,BASE+0x5f38ac,LIMIT['ceiling_bytes'],*([0]*8))
            self.enter(BASE+0x2c3858,self.cb['jp_error'],DATA,self.cb['jp_end'],DATA)
            quality = self.uc.mem_read(self.val(CTX+64)+8,1)[0]
            self.write(0xf0000,quality)   # Host.enter's first stack argument
            table = word(0x423cec)
            self.enter(BASE+0x2c34cc,160,120,table-648,table)
            if self.uc.reg_read(R):
                return self.uc.reg_read(R)
            self.enter(0x115f0,28,self.t[21])
            self.enter(0x11984,28,self.cb['read_done'],DATA)
            self.enter(0x11a6c,28,self.cb['abort_read'],DATA)
            self.enter(0x11480,28,IMAGE,0,self.t[20])
            self.enter(0x1152c,22,self.t[33])
            self.enter(BASE+0x5f3a18,22,self.cb['pop_done'],DATA)
            self.enter(BASE+0x5f3ab4,22,self.cb['abort_write'],DATA)
            self.enter(BASE+0x5f3690,22,SUITE,self.t[32])
            if self.uc.reg_read(R):
                return self.uc.reg_read(R)
            self.enter(BASE+0x2c2d00,self.t[2])
            assert self.uc.reg_read(R) > 0
        else:
            self.enter(BASE+0x423b88,0,R_NOTICE,0x1234)
            self.enter(BASE+0x423b88,4,P_NOTICE,0x5678)
            self.enter(BASE+0x424c14,CFG)
            assert self.uc.reg_read(R) == 0
        assert not self.starts
        assert self.routes == [(28,3),(22,5)]
        assert self.sources == [0x30003,0x30004,0x30007,0x30005,0x30006]
        assert header(self) == TEMPLATE[:589]
        assert self.cbr[28,1] == (self.cb['abort_read'] if own_abort else BASE+0x424168)
        self.cb_before = self.owners()
        return 0

    def launch(self, order='split'):
        if order == 'wrapper':
            self.enter(BASE+0x424c4c, CFG)
            return self.uc.reg_read(R)
        # The split order is a guest-only experiment. These are function entries,
        # never patches or branch redirection. The guest has no JP output FIFO.
        assert order == 'split'
        self.enter(BASE+0x2c2d00,self.val(CFG+16))
        self.enter(BASE+0x480c44)
        self.enter(BASE+0x2c36c4)
        code = self.uc.reg_read(R)
        if code:
            return code
        self.enter(BASE+0x5f37a4,22,0)
        code = self.uc.reg_read(R)
        if code:
            return code
        self.enter(BASE+0x2c2d00,self.val(CFG+20))
        self.enter(0x11798,28,4)
        return 0

    def owners(self):
        return (self.read(SUITE22+20,6), self.cbr.copy(), self.read(JP_RAM+84,4),
                self.val(JP_RAM+8), self.val(JP_RAM+20))

    def owned(self):
        return self.cb_before == self.owners()

    def ticket(self):
        return self.read(DATA+8,8)

    def call_cb(self,fn):
        self.enter(self.cb[fn],DATA)
        return self.uc.reg_read(R)

    def jp(self,n):
        if not self.private:
            return super().jp(n)
        assert self.irq == BASE+0x2c3008 and self.val(JP_RAM+48) == BASE+0x2c2e64
        assert 0 <= n < 0x10000000
        self.write(JP+0x44,0x400)
        self.write(JP+0x20,0,0xa0000000|n)
        self.enter(self.irq, irq=True)


    def inject_events(self, seq):
        for key in seq:
            if key == 'J':
                self.jp(self.count)
            elif key == 'X':
                # A different software caller registers while our hardware lock is held.
                self.enter(BASE+0x423b88,4,OTHER,0x78)
            else:
                self.deliver(*{'R':(28,1),'P':(22,4),'W':(22,1)}[key])

    def complete(self):
        # The one-chunk write driver preserves its renewal flag even after pop.
        # The action history is an additional test oracle, unavailable on camera.
        return (self.owned() and self.ticket() == (2,self.count,0,1,1,1,0,0)
                and self.val(SUITE22) == 0x20000001 and self.starts == BASELINE
                and self.actions == ['start22','start28','partial22']
                and self.val(SUITE22+4) == self.val(self.slots[22]) == 2
                and self.val(self.slots[28]+4) == self.val(self.slots[22]+4) == 0
                and 591 < self.count <= LIMIT['ceiling_bytes'])

    def finish(self):
        if not self.private:
            self.enter(BASE+0x423bf4,0)
            self.enter(BASE+0x423bf4,4)
            assert self.read(CTX+20,8) == (IDLE_CB,0)*4
        assert not self.cbr and self.resets == [28,22]
        assert self.val(JP_RAM+84) == word(0x2c354c) and self.val(JP_RAM+96) == word(0x2c3558)
        if self.private:
            assert self.managed(self.call34,FREE,self.handle) == 0
        else:
            assert self.managed(self.call34,BASE+0x424cbc,self.handle,CFG,RESULT) == 0
        assert self.allocated == self.alloc   # long-lived manager handles retained
        assert self.busy34() == [] and self.val(self.handle+4) == 3
        assert self.read(QUEUE,2) == (QUEUE,QUEUE)
        assert self.release34[-4:] == [(pc,ch) for ch in (28,22) for pc in (0x11480,0x11c70)]

    def drain_and_stop(self, ack=(0,)):
        assert self.complete() and self.call_cb("close_request") == 1
        # Same cleanup table as the DCF routine, only after drain is acknowledged.
        self.enter(BASE+0x2c2d00,self.val(CFG+24))
        self.enter(0x11480,28,0,0,0)
        self.enter(0x118e4,28)
        assert self.pending == 28
        for status in ack:
            self.deliver(28,status)
        # The injected status is ground truth only in Unicorn.
        if (not self.owned() or self.call_cb("candidate") != self.count
                or self.shadow[self.io[28]+52] or not ack or ack[-1] != 0):
            return False
        self.pending = None
        self.enter(0x119c0,28)
        self.enter(0x11aa8,28)
        self.enter(0x11480,22,0,0,0)
        for off in (0x5f39d4,0x5f3c0c,0x5f3a70):
            self.enter(BASE+off,22)
        self.enter(BASE+0x2c3880)
        self.finish()
        return True


def instance(count=13082):
    h = Stage(count, [], {})
    h.init()
    return h


def started(count=13082, order='split', own_abort=True):
    h = instance(count)
    h.lock()
    assert h.configure(own_abort) == 0
    assert h.launch(order) == 0
    assert h.starts == BASELINE and h.segments == [(0,CAP,0x20000001)]
    profile = collect(h)
    assert profile['28']['bytes'] == 174960 and profile['22']['bytes'] == CAP
    return h
