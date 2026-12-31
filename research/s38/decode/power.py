#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay both Canon ImagePlay reference operations and selected schedules.
No direct changes to guest reference count, task flags or queue state.
"""
from roundtrip import Roundtrip,PLAY,WORKER,LOCK,UNLOCK,word,BASE,R
from fixture import PC,LR,RET
import sys
import json

OPEN, CLOSE=0xff3fb664,0xff3fb680
CACHE=word(0x3faadc)
REF=CACHE+28
SLOTS=word(0x572c00)
assert REF==0x38fac and SLOTS==word(0x57483c)==0x431b4
PATHS=((OPEN,0xff3fb6fc),(0xff23bebc,0xff23bec8),
       (0xff574d40,0xff574da4),(0xff57282c,0xff572914))

class Power(Roundtrip):
    def trace(self,u,pc,sz,data):
        if any(lo<=pc<hi for lo,hi in PATHS):
            if pc==0xff574d40:
                self.shutdowns+=1
                assert self.mutex and (self.val(REF)==0 or self.fault=="release_race")
            if pc==0xff57282c:
                assert not self.val(SLOTS+44)
                assert self.read(SLOTS,9)==(7,)*9
            if pc==self.breakpoint:
                self.breakpoint=None
                self.stop='queued'
                return u.emu_stop()
            return
        return super().trace(u,pc,sz,data)

    def session(self):
        self.breakpoint=None
        self.shutdowns=0
        self.history=[]
        f=self.fault
        self.fault='paused'
        super().session()
        self.fault=f
        assert (self.val(REF),self.val(PLAY+44))==(0,65536)
        self.note('boot')

    def note(self,where):
        self.history.append([where,self.val(REF),self.val(PLAY+44),len(self.pending)])

    def open(self):
        self.call34(OPEN)
        self.note('open')

    def dispatch(self):
        self.call34(WORKER)
        self.note('dispatch')

    def close(self):
        self.call34(CLOSE)
        self.note('close')

    def interleave(self,pc,breakpoint):
        # Interrupt a foreground instruction boundary. The second client
        # uses the guest's other stack. No task writes a reference directly.
        self.breakpoint=breakpoint
        self.call34(pc)
        assert self.breakpoint is None and self.uc.reg_read(PC)==breakpoint
        self.note("preempted")
        saved=self.uc.context_save()
        self.enter(OPEN,irq=True)
        self.enter(WORKER,irq=True)
        self.note("peer_opened")
        self.uc.context_restore(saved)
        self.uc.emu_start(breakpoint,RET,count=20000)
        assert self.uc.reg_read(PC)==RET
        self.note("resumed")

    def submit(self):
        if self.fault=='lost_increment':
            self.interleave(OPEN,0xff3fb674)
            assert self.val(REF)==1 and self.opcodes==[18,18]
            return
        self.open()
        assert self.val(REF)==1 and self.val(PLAY+44)==65536 and len(self.pending)==1
        if self.fault=='too_early':
            self.close()
            return self.dispatch()
        self.dispatch()
        assert self.val(PLAY+44)==0 and not self.alloc
        if self.fault=='release_race':
            self.interleave(CLOSE,0xff3fb6a4)
            assert self.val(REF)==1 and self.val(PLAY+44)==65536
            return
        if self.fault=='nested':
            self.open()
            self.dispatch()
            assert self.val(REF)==2
            self.close()
            assert self.val(REF)==1 and not self.shutdowns
        if self.fault=='normal':
            self.idle=[self.read(PLAY,16)]
            super().submit()
            self.note('decoded_encoded_reaped')
        self.close()
        assert self.val(REF)==0 and self.val(PLAY+44)==65536
        assert self.shutdowns==1 and not self.alloc and not self.pending
        assert not self.mutex and not self.val(PLAY+32)

    def run(self,case):
        data=super().run(case,160,120)
        return dict(case=case,history=self.history,shutdowns=self.shutdowns,
                    commands=self.opcodes,callback=data['callback'])

if __name__=='__main__':
    for name in sys.argv[1:]:
        print(json.dumps(Power().run(name)))
