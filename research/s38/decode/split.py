#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Alternative split decoder frontend, inside an isolated ARM guest only."""
from direct import (Direct,RC,WC,CTRL,JOB,USER,SUITE,FREE,JP_IRQ,JP,IRQ_ENABLED,
                    VECTOR_BASE,TRY,ASYNC,QUEUE,ABORT,CAP,START,READ,WRITE,word,
                    RID,synthetic,vector)
from manager import STAMP
import json
import sys
EV=USER+32
HEADER,PIXELS=0xff42c9a4,0xff42cb3c
JP_INIT=0xff2c37e8
STOP=0xff42cc20

class Split(Direct):
    def start(self):
        # Let the OEM initializer allocate its usual semaphore. Keep callbacks
        # on private guest storage beyond the lifetime of an individual call.
        self.write(EV,self.call34(0x9f5c,0,0))
        self.enter(0xff42cfe4,word(0x42d250),EV)
        self.enter(0xff42d004,word(0x42d254),EV)
        assert self.read(CTRL+56,2)==(EV,EV)
        self.enter(0xff42c59c,USER)
        self.enter(0xff480e20,*self.read(CTRL+68,2))
        self.enter(0xff480e90,15)
        self.write(0xf0000,word(0x42c990),0)
        self.enter(JP_INIT,word(0x42c998),0,word(0x42c994),0)
        self.enter(0xff2c3144)
        self.enter(0xff5f3690,RC,SUITE,0)
        self.enter(0x115f0,RC,5)
        for pc,where in [(0xff5f397c,0x42c99c),(0xff5f3ab4,0x42c99c),(0xff5f3a18,0x42c9a0)]:
            self.enter(pc,RC,word(where),0)
        self.enter(0xff480c70)
        self.enter(0xff2c3668,self.length)
        self.enter(0xff5f37a4,RC,self.val(CTRL+88))
        self.write(CTRL+32,1)
        assert self.seen==[(RC,0x40000,START[READ],CAP[READ])]

    def submit(self):
        self.play_rc=None
        self.held=None
        self.use=False
        if self.call34(TRY,self.handle)!=0:
            assert not self.seen and self.read(QUEUE,2)==(QUEUE,QUEUE)
            self.rc=13
            self.held=len(self.busy34())
            return
        assert self.busy34()==sorted(RID)
        self.start()
        assert self.call34(ASYNC,self.play,STAMP,0)==0
        assert self.val(self.play+4)==1 and not self.callbacks34
        if self.fault.startswith("cancel_header"):
            self.enter(ABORT)
            if self.fault=='cancel_header_lost':return self.refuse_release()
            assert self.channel(RC,0)==1
            assert self.val(CTRL+8)==1
            return self.finish()
        if self.fault=='early':assert self.channel(RC,1)==1
        self.write(JP,0x300)
        self.write(JP+0x44,0x200)
        self.write(JP+0x80,160|(120<<16),0x308,0,0x21)
        self.invoke(JP_IRQ)
        if self.fault not in ('early','cancel_both'):assert self.channel(RC,1)==1
        if self.fault=='early':return self.finish()

        assert self.read(JOB+4,4)==(0,160,120,1)
        self.enter(HEADER)
        self.enter(PIXELS)
        assert self.seen[-1]==(WC,0,START[WRITE],CAP[WRITE])
        if self.fault.startswith('cancel'):
            self.enter(ABORT)
            if self.fault=='cancel_pixels_lost':return self.refuse_release()
            if self.fault=='cancel_both':assert self.channel(RC,0)==1
            assert self.channel(WC,0)==1
            assert self.read(CTRL+4,2)==(1,1)
            return self.finish()
        image=synthetic(bytes(self.uc.mem_read(START[READ],CAP[READ])))
        self.uc.mem_write(START[WRITE],image)
        assert self.channel(WC,1)==1
        self.write(JP+0x44,0x400)
        self.invoke(JP_IRQ)

        self.use=True
        self.finish()

    def refuse_release(self):
        # There is deliberately no "unlock anyway" path: a waiter stays queued.
        self.held=len(self.busy34())
        assert self.held==29 and self.val(self.play+4)==1 and not self.callbacks34
        self.play_rc=13 if self.call34(TRY,self.make([0x30005]))==13 else 0
        assert self.play_rc==13 and not self.takes
        self.stuck=True

    def finish(self):
        assert self.val(CTRL+8)==1
        assert not self.val(CTRL+20) or self.val(CTRL+4)==1
        assert self.reg[self.hw[RC]]==0
        if self.val(CTRL+20):assert self.reg[self.hw[WC]]==0
        self.enter(0xff42cff4)
        self.enter(0xff42d014)
        self.enter(0xff2c381c)
        assert not self.val(CTRL+36) and not self.val(CTRL+40)
        assert not self.val(VECTOR_BASE+JP_IRQ*4)
        self.enter(STOP)
        assert not self.bindings and not self.cbr
        for irq in self.registration:
            assert not self.val(VECTOR_BASE+4*irq) and not self.uc.mem_read(IRQ_ENABLED+irq,1)[0]
        assert self.callbacks34==[(self.play,0)]
        assert self.val(self.play+4)==2
        assert self.call34(FREE,self.play)==0
        assert not self.busy34() and not self.takes
        self.held=0
        self.play_rc=0
        self.rc=0 if self.use else 1

    def run(self,*args):
        return super().run(*args)

if __name__=='__main__':
    truth,jpeg=vector()
    for case in sys.argv[1:]:
        print(json.dumps(Split().run(jpeg,truth,case)))
