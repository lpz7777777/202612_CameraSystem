#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Can an outer non-blocking lease make the stock call non-blocking?"""
from native import *

class Contention(Small):
    def enter(self,pc,*args,irq=False):
        if pc==BASE+0x239510:
            assert self.val(self.handle+4)==0 and not self.busy34()
            if self.case35=='double':
                assert self.call34(TRY,self.handle)==0
            elif self.case35=='race':
                assert self.call34(TRY,self.handle)==0
                assert self.call34(FREE,self.handle)==0
                owner=self.make([0x10007])
                assert self.call34(TRY,owner)==0
            elif self.case35=='separate':
                owner=self.make(IDS)
                assert self.call34(TRY,owner)==0
        super().enter(pc,*args,irq=irq)

    def trace(self,u,pc,sz,data):
        if pc==0xff4003f0:self.submit=u.reg_read(R)
        if pc==0x62d8 and u.reg_read(LR)==0xff400430:
            assert not self.sem[u.reg_read(R)]
            # The real wait is unbounded. Stop here also for the held
            # case, where S34's reference emulator expects a queued handle.
            self.wakes.append([hex(u.reg_read(LR)),u.reg_read(R+1),0])
            raise Blocked
        return super().trace(u,pc,sz,data)

def contention():
    out={}
    for c in ('double','race','separate'):
        t=Contention().run(c)
        assert t.block and not t.seen and t.code is None
        assert t.submit==(1 if c=='double' else 0)
        assert t.val(t.handle+4)==(2 if c=='double' else 1)
        assert t.wakes==[['0xff400430',0,0]]
        out[c]=dict(submit=t.submit,state=t.val(t.handle+4),started=False,blocked=True)
    return out

if __name__=='__main__':print(contention())
