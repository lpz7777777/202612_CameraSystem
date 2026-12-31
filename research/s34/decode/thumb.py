#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native dedicated 160 x 120 JPEG pair, isolated guest only."""
from bus import *
from decode import SUITE
HEADER=BASE+0x3f97cc
PIXELS=BASE+0x3fa0e4
STATE=word(0x3f9920)
CALLER=BASE+0x3f9e34
LOCAL=0xf0000-144+12
class Thumb(Bus):
    def trace(self,u,pc,sz,data):
        if CALLER<=pc<BASE+0x3f9f38 or BASE+0x3f9f78<=pc<BASE+0x3f9f84:
            if pc==BASE+0x3f9f14:
                self.stage=u.reg_read(R)
                if self.stage==0:
                    assert self.val(self.handle+4)==2 and self.read(LOCAL+8,2)==(160,120)
            return
        if pc==BASE+0x3f9f38:
            # Stop before post-decode orientation, display and buffer copies.
            assert self.val(self.handle+4)==3
            return u.reg_write(PC,BASE+0x3f9f78)
        if HEADER<=pc<BASE+0x3f98c8 or PIXELS<=pc<BASE+0x3fa1d0 or BASE+0x3f96ec<=pc<BASE+0x3f96f8:return
        if pc==0x62d8 and u.reg_read(R)==self.val(STATE+4):
            assert u.reg_read(R+1)==1000
            self.phase=u.reg_read(LR)
            self.deadlines.append((hex(self.phase),1000))
            self.stop='wait'
            return u.emu_stop()
        return super().trace(u,pc,sz,data)
    def event(self):
        if not self.phase:return super().event()
        f=self.fault
        phase=self.phase;self.phase=None
        if phase==BASE+0x3f9848:
            if f=='header_timeout':return 9
            if f=='busy_abort_release':pass
            elif f in ('cancel_header','cancel_stale'):self.enter(ABORT,irq=True)
            else:
                self.enter(self.cbr[READ,0],READ,irq=True)
                self.header(0x41 if f=='header_error' else 0x21)
        else:
            assert phase==BASE+0x3fa15c
            order={'timeout':'','cancel_stale':'','jp_only':'J','w_only':'W','abort_jp':'AJ',
                   'jp_abort':'JA','jp_pop':'JP','jp_complete':'JW',
                   'cancel_pixels':'C','jp_error':'E'}.get(f,'WJ')
            for name in order:
                if name=='C':self.enter(ABORT,irq=True)
                elif name in 'JE':
                    self.write(JP+0x44,0x400 if name=='J' else 0x200)
                    self.enter(self.irq,irq=True)
                else:self.enter(self.cbr[WRITE,'WAP'.index(name)],0,irq=True)
        if not self.sem[self.val(STATE+4)]:return 9
        self.sem[self.val(STATE+4)]-=1
        return 0
    def enter(self,pc,*args,irq=False):
        if pc!=BASE+0x239510:
            return super().enter(pc,*args,irq=irq)
        self.started=True
        assert not self.val(STATE)
        self.phase=None
        self.width=1728 if self.fault=='wrong_width' else 160
        self.height=8 if self.fault=='wrong_height' else 120
        self.write(0xf0000,self.length,0,OUTPUT,0)
        self.uc.mem_write(LOCAL,bytes(80))
        if self.fault=="cancel_stale":self.write(LOCAL+8,160,120)
        self.code=self.call34(CALLER,0,0,1,SUITE)
        raise Finished
    def header(self,sample):
        assert self.val(DEC+24)==LOCAL
        self.write(JP,0x300)
        self.write(JP+0x44,0x200)
        self.write(JP+0x80,self.width|(self.height<<16),0x308,0,sample)
        self.enter(self.irq,irq=True)
        assert self.read(LOCAL+8,2)==(self.width,self.height) and self.val(DEC+64)==1
    def scenario(self,case,size=11244,drain=False):
        self.length=size
        self.phase=None
        self.stage=None
        return super().scenario(case,size,drain)
if __name__=='__main__':
    for case in ('normal','busy','busy_release','header_timeout','header_error','wrong_width','wrong_height','jp_complete','jp_only','jp_abort','jp_pop','abort_jp','timeout','jp_error','cancel_header','cancel_pixels','busy_abort_release','cancel_stale'):
        b=Thumb().scenario(case,drain=True)
        print(case,b.stage,b.code,b.drained,b.seen,b.val(b.handle+4),b.cbr)
