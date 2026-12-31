#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""ImagePlay opcode 7. Observe the native client, worker, IRQ chain and reaper in Unicorn."""
from hashlib import sha256
import sys
import json
from pathlib import Path
from sizing import ceiling

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'research/s38/decode'))
from roundtrip import Roundtrip, NOTICE, R, JP, JP_IRQ, ENC, PLAY, LENGTH, PENDING, Blocked, READ, WRITE
from fixture import ROM, LR, dma_count

assert __debug__
REF = ROM[0x86f5e0:0x86f5e0+589]
BOUND = ceiling(REF)
PER_MCU = (BOUND['ceiling_bytes']-591)//150
assert PER_MCU == 1536


class Probe(Roundtrip):
    def trace(self,u,pc,sz,data):
        lr = u.reg_read(LR)
        if pc == 0x6178 and lr == 0xff2c7140:
            self.sem[0x960] = 0
            return self.ret(0x960)
        if pc == 0x62d8 and lr == 0xff2c7160:
            # The conflicting resource owner is deliberately not released.
            assert self.val(self.handle+4) == 1 and self.val(PLAY+8) == 8
            assert self.mutex and u.reg_read(R+1) == 0
            self.waiting_for_owner = True
            raise Blocked()
        if pc == NOTICE:
            assert self.mutex and not self.val(PLAY+8) and not self.val(ENC+4)
            assert lr == (0xff23b330 if self.fault == 'paused' else 0xff23abfc)
        return super().trace(u,pc,sz,data)

    def invoke(self,irq):
        if irq == JP_IRQ:
            value = self.counts.pop(0)
            assert 0 <= value < 0x10000000
            self.write(JP+0x24,0xa0000000|value)
        return super().invoke(irq)

    def event(self):
        if not self.waiting:
            def reg(off,n):
                return bytes(self.uc.mem_read(JP+off,n))
            assert reg(16,6) == bytes.fromhex("d8 db c0 c4 da d9")
            assert reg(132,3)[:2] == b'\x08\x03'
            assert reg(136,3) == b'\1\2\3' and reg(140,3) == b'\x21\x11\x11'
            assert reg(144,3) == b'\0\1\1' and reg(148,4) == b'\3\0\x3f\0'
            assert reg(152,3) == b'\1\2\3' and reg(156,3) == b'\0\x11\x11'
            for offset,n,i in ((1024,28,160),(1088,28,189),(1280,178,218),(1536,178,397)):
                assert reg(offset,n) == REF[i:i+n]
            assert dma_count(self.dma[self.hw[WRITE]+12]) == self.limit
            self.scales.append(self.val(JP+8)>>24)
            self.qtables.append(sha256(reg(512,128)).hexdigest())
        return super().event()

    def check(self,case,counts=(13083,),width=160,kind=0):
        self.w,self.h = width, width*3//4
        self.limit = {160:262144,640:4194304}[width]
        self.table = kind
        self.opcode = 1
        self.requested = (7,)
        self.coverage = []
        self.qtables = []
        self.scales = []
        self.chart = None
        self.model = {}
        self.counts = list(counts)
        self.waiting_for_owner = False
        self.scenario(case,size=15073)
        assert self.stuck == self.waiting_for_owner == (case == 'encoder_busy')
        assert all(wait == (3,30000) for wait in self.deadlines)
        n = self.val(LENGTH)
        if case == 'encoder_busy':
            assert self.mutex and self.alloc and self.contention
            assert not self.completed and not self.deadlines and n == PENDING
        else:
            assert not self.alloc and not self.mutex and not self.busy34() and not self.val(ENC+4)
            if case == 'paused':
                assert self.completed == [0] and n == PENDING and not self.seen
            elif case in ('lost_output','lost_jp'):
                assert self.completed == [9] and n == PENDING
            elif case == 'exhaust':
                assert self.completed == [13] and n == PENDING and len(self.deadlines) == 50
            else:
                assert self.completed == [0] and n == counts[-1]
                assert all(a['bytes'] == 2*self.w*self.h and a['channel'] == READ for a in self.coverage)
                assert len(self.deadlines) == len(self.coverage) == len(counts)
        bound = (self.w//16)*(self.h//8)*PER_MCU+591
        assert bound < self.limit
        return dict(case=case,table=kind,w=width,h=self.h,capacity=self.limit,ceiling=bound,
                    callback=self.completed,actual_count=None if n == PENDING else n,
                    waiting_for_owner=self.waiting_for_owner,attempts=len(self.deadlines),
                    qtable_sha256=self.qtables[:2],scales=self.scales,first_events=self.events[:2])


def verify():
    cases = [Probe().check('encode',width=w,kind=k) for w in (160,640) for k in range(3)]
    assert len({v['qtable_sha256'][0] for v in cases}) == 3
    cases.extend(Probe().check(name) for name in ('paused','encoder_busy','lost_input','lost_output','lost_jp'))
    cases.extend(Probe().check('length',[n]) for n in (0,1,591,262144))
    cases.append(Probe().check('retry',[262145,13083]))
    cases.append(Probe().check('exhaust',[262145]*50))
    assert cases[-1]["scales"] == [(5000//i) & 255 for i in range(50,0,-1)]
    return dict(arm_only=True,pixel_output=False,observations=cases)


if __name__ == '__main__':
    print(json.dumps(verify(),indent=2))
