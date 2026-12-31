#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native resource arbitration + original header/data/abort paths. Guest only."""
from manager import *
from fixture import OUTPUT, IMAGE, dma_count, REG, UNREG
from finish import Finished

ABORT=BASE+0x401278
class Blocked(Exception):pass
class Trial(Manager,Finish):
    def enter(self,pc,*args,irq=False):
        if pc==BASE+0x400044:self.prepare()
        super().enter(pc,*args,irq=irq)
        if pc==BASE+0x400044:
            self.handle=h=self.val(DEC+112)
            assert self.read(self.val(h+20),33)==IDS
            if self.fault.startswith('busy'):
                self.owner=self.make([0x10007])
                assert self.call34(TRY,self.owner)==0

    def trace(self,u,pc,sz,data):
        if pc==0xff0c28b0:
            self.zero=(hex(self.val(u.reg_read(SP)+4)),self.event_mask,self.read(P+8,2))
        if 0xff0c28b0<=pc<0xff0c28cc:return
        if pc==0x12fd8:self.mask=u.reg_read(R+1)
        if pc==0x12f48:
            self.write(u.reg_read(R+2),u.reg_read(R+1)&self.event_mask)
            return self.ret()
        if ABORT<=pc<BASE+0x4013e8 or BASE+0x5f3914<=pc<BASE+0x5f397c:return
        a,b=u.reg_read(R),u.reg_read(R+1)
        if pc==0x9fa4:
            h=0x618+len(self.sem)
            self.sem[h]=0
            return self.ret(h)
        if pc==0x63c4:
            self.sem[a]+=1
            return self.ret()
        if pc==0x62d8:
            site=u.reg_read(LR)
            self.takes.append([hex(site),b,self.sem[a]])
            if self.sem[a]:
                self.sem[a]-=1
                return self.ret()
            self.waiting=a
            self.stop='wait'
            return u.emu_stop()
        if pc in (0x11798,0x1152c,0x115f0):
            assert self.busy34()==sorted(IDS)
            assert self.val(self.handle+4)==2
        return super().trace(u,pc,sz,data)
    def event(self):
        if self.waiting:
            sem=self.waiting;self.waiting=None
            if sem==self.val(DEC+28):
                assert self.val(self.handle+4)==1
                if self.fault.startswith('busy_abort'):
                    self.enter(ABORT,irq=True)
                    assert self.val(DEC+76)
                if self.fault.endswith('release'):
                    self.enter(FREE,self.owner,irq=True)
            elif self.drain and sem==self.val(DEC+104):
                ch=READ if self.takes[-1][0]=='0xff4007f8' else WRITE
                self.enter(self.cbr[ch,2],ch if ch==READ else 0,irq=True)
                self.drained.append(ch)
                assert self.sem[sem]==1
            if not self.sem[sem]:raise Blocked
            self.sem[sem]-=1
            return 0
        if (self.fault=='cancel_header' and len(self.deadlines)==1) or (self.fault=='cancel_pixels' and len(self.deadlines)==2):
            self.enter(ABORT,irq=True)
            return 0 if self.event_mask&self.mask else 9
        if self.fault=="busy_abort_release":return 0 if self.event_mask&self.mask else 9
        return super().event()
    def scenario(self,case,size=11244,drain=False):
        self.zero=None
        self.drained=[]
        self.drain=drain
        self.started=False
        self.fault=case
        self.waiting=None
        self.unclaimed=[]
        self.block=False
        try:self.request(w=1728,h=8,size=size)
        except Finished:pass
        except Blocked:self.block=True
        assert self.started and (not self.assertion or (self.assertion==29 and self.zero)), self.assertion
        assert (self.code is None)==bool(self.block or self.assertion)
        return self
if __name__=='__main__':
    for case in ('normal','busy','busy_release','busy_abort','busy_abort_release','jp_complete','jp_only','jp_abort','jp_pop','abort_jp','timeout','header_timeout','header_error','jp_error','read_pending','cancel_header','cancel_pixels'):
        h=Trial().scenario(case,drain=True)
        print(case,h.code,h.drained,h.zero,h.val(h.handle+4),h.callbacks)
