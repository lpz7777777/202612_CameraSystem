#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Guest-only experiment. Move W22 and subsequent block between JP-ready and JP-start.
The ROM cannot be invoked this way on the camera. No executable emitted."""
import json
from admission import Reset, F, BASE, R, JP, Hold

class Late(Reset):
    def experiment(self,stage=2,delay=0,ready=0x1010000,defer=True):
        self.deferred=defer
        self.ready=ready
        self.saved=None
        self.pending=False
        self.failure=None
        self.order=[]
        self.check(stage,delay,False)
        return self
    def trace(self,u,pc,sz,d):
        if pc==BASE+0x2c30b4:
            self.order.append('reset')
        if pc==BASE+0x2c36e4:
            assert self.replies==[0,0]
            self.write(JP,self.ready)
        if pc==0x11798:
            ch=u.reg_read(R)
            if ch==22 and self.deferred and self.saved is None:
                assert not self.pending and not self.starts and self.replies==[0]
                assert u.reg_read(R+1)==0 and u.reg_read(F.LR)==BASE+0x40712c
                self.pending=True
                return u.reg_write(F.PC,BASE+0x407130)
            self.order.append(ch)
        if pc==BASE+0x2c3704 and self.pending and self.val(JP)==0x1010000:
            # Execute the original function at the chosen instruction boundary,
            # then restore registers and flags without rolling back guest RAM.
            assert self.deferred and self.replies==[0,0]
            assert not self.starts and self.val(JP)==self.ready
            self.pending=False
            self.saved=u.context_save()
            u.reg_write(R,22)
            u.reg_write(R+1,0)
            u.reg_write(F.LR,BASE+0x40712c)
            return u.reg_write(F.PC,0x11798)
        if pc==BASE+0x407130 and self.saved is not None:
            assert self.starts==[(22,0)] and self.values[self.io[22]]==1
            u.context_restore(self.saved)
            self.saved=None
            return u.reg_write(F.PC,BASE+0x2c3704)
        if pc in (BASE+0x2c36fc,BASE+0x2c371c) and self.ready!=0x1010000:
            # Unicorn can visit a conditional instruction even if it won't run.
            if pc==BASE+0x2c371c or not self.ready & (1<<16):
                self.failure=u.reg_read(R)
                assert self.failure==(32793 if self.ready==0x10000 else 32791)
                raise Hold('JP not ready')
        if pc==BASE+0x2c3710 and self.ready==0x1010000:
            assert self.starts==[(22,0)] and self.values[self.io[22]]==1
            self.order.append('JP')
        return super().trace(u,pc,sz,d)

def run():
    h=Late()
    def snap():
        return (h.regs,h.ops,h.packets,h.attempts,h.confirmed,h.actions,h.code,h.result)
    h.experiment(defer=False)
    baseline=snap()
    assert h.order==['reset',22,'reset','JP',28] and h.accepted()
    control=h.order
    h.experiment()
    assert h.order==['reset','reset',22,'JP',28] and h.accepted() and snap()==baseline
    candidate=h.order
    tests=[]
    for stage,delay,ready in ((1,9,0x1010000),(2,9,0x1010000),(1,10,0x1010000),
                              (2,10,0x1010000),(2,0,0x10000),(2,0,0x1000000),(2,0,0)):
        h.experiment(stage,delay,ready)
        tests.append(dict(phase=stage,delay=delay,ready=hex(ready),error=h.failure,
                         order=h.order,retained=bool(h.held),accepted=h.accepted()))
        if delay==9:
            assert h.accepted() and snap()==baseline
        else:
            assert h.held and not h.accepted() and not h.starts and h.actions==['lock']
            assert not any(a in h.io.values() and v==1 for a,v in h.ops)
            assert h.val(h.handle+4)==2 and h.val(F.ENC+4)==0
    h.experiment(delay=10,defer=False)
    assert h.held and h.starts==[(22,0)] and h.val(F.ENC+4)==0
    h.signal('cancel')
    assert h.actions==['lock','start22']
    h.enter(0x118e4,22,irq=True)
    assert h.actions==['lock','start22','abort22']
    assert h.ops[-1]==(h.io[22]+52,3) and h.val(h.slots[22])==1
    h.complete(22,0)
    assert h.confirmed==[(22,1)] and h.event_mask==0
    assert h.val(h.handle+4)==2 and not h.release34 and h.held
    return dict(model_only=True,camera_enabled=False,control=control,candidate=candidate,
                driver_writes_equal_except_direct_jp_sequence=True,tests=tests,
                single_abort_callback=h.confirmed,release_allowed=False)

if __name__=='__main__':print(json.dumps(run(),indent=2))
