#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test return vs owner lifetime in the print client's synchronous-looking wrapper.
Unmodified ARM in a local guest. No live print service, USB, files or devices.
"""
from service import (Service,R,PLAY,WORKER,SUITE,OUTPUT,USER,LR,M,word,json)

CLIENT=0xff5a16c0
CALLBACK=0xff5a1668
OPEN,CLOSE=0xff5a2f5c,0xff5a2f24
TOKEN,REQUEST,SEMAPHORE,SOURCE,STATUS=[word(p) for p in
    [0x5a1660,0x5a1584,0x5a15fc,0x5a1aa0,0x5a1a44]]
DONE=0x900
ARGS=0x9b000

class Facade(Service):
    def trace(self,u,pc,sz,data):
        a,b,c=(u.reg_read(R+i) for i in range(3))
        if pc==CALLBACK:
            assert self.mutex and self.val(REQUEST) in self.alloc
            self.completed.append(b)
        if (0xff5a139c<=pc<0xff5a13d8 or CALLBACK<=pc<0xff5a1818
                or CLOSE<=pc<0xff5a2f84):
            return
        if pc==0xff240230:return self.ret()  # simulated trace logger
        if pc==0x1c190:
            assert c==68 and a-20 in self.alloc
            assert self.val(b)==SUITE and self.read(b+8,2)==(160,120)
            assert self.read(b+16,3)==(1,OUTPUT,160)
            u.mem_write(a,bytes(u.mem_read(b,c)))
            return self.ret(a)
        if pc==0x62d8 and u.reg_read(LR)==0xff5a180c:
            self.timeout=b
            assert a==DONE and b==15000 and self.val(REQUEST) in self.alloc
            assert self.pending==[self.val(REQUEST)]
            self.stop='wait'
            return u.emu_stop()
        # These two paths exercise disposal by the same worker inside the callback.
        # Model a recursive mutex only in that case. No other owner can acquire it.
        if pc==0x138a8 and a==M and self.mutex:
            assert self.completed and u.reg_read(LR)==0xff23b7c8 and not self.nested
            self.nested=True
            return self.ret()
        if pc==0x139bc and a==M and self.nested:
            self.nested=False
            return self.ret()
        return super().trace(u,pc,sz,data)

    def worker(self):
        # Dedicated second guest stack for the worker. In the suspended service
        # no peripheral is launched and no nested interrupts are permitted.
        self.enter(WORKER,irq=True)
        assert self.completed==[0] and self.sem[DONE]==1
        assert not self.val(REQUEST) and not self.alloc and not self.nested
        assert not self.mutex and self.opcodes==[1,9] and self.called==0

    def event(self):
        if self.late:return 9
        self.worker()
        self.sem[DONE]-=1
        return 0

    def submit(self):
        assert self.fault=='paused'
        self.opcode=1
        self.nested=False
        self.sem[DONE]=0
        self.write(SEMAPHORE,DONE)
        self.write(SOURCE,SUITE)
        self.write(USER+68,self.length,0,160,120)
        self.write(ARGS,1,OUTPUT,160,0,0,160,120,1,1,1,1,1,1)
        self.call34(OPEN)
        assert self.val(TOKEN)==PLAY+32
        result=self.call34(CLIENT,0,USER,ARGS,ARGS+28)
        assert result==self.val(STATUS)==(0xffffffff if self.late else 0)
        queued_at_return=len(self.pending)
        held_at_return=len(self.alloc)
        assert queued_at_return==held_at_return==int(self.late)
        if self.late:self.worker()
        assert self.val(STATUS)==0
        self.call34(CLOSE)
        assert not self.val(TOKEN) and not self.seen and not self.routes
        self.report=dict(case='timeout' if self.late else 'immediate',wait_parameter=self.timeout,
            status_at_return=-1 if result==0xffffffff else result,
            pending_at_return=queued_at_return,outstanding_at_return=held_at_return,
            status_after_callback=self.val(STATUS),late_signals=self.sem[DONE],
            callback=self.completed,ops=self.opcodes,decoder_calls=self.called)
    def test(self,late):
        self.late=late
        self.scenario('paused',size=15073,drain=False)
        return self.report

if __name__=='__main__':
    for late in (False,True):print(json.dumps(Facade().test(late)))
