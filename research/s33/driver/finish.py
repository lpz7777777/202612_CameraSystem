#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the complete ImagePlay decoder request including teardown.
All peripheral events, semaphores and header values are synthetic.
"""
from dcf import Decoder, BASE, JP, R
from decode import READ, WRITE, MESSAGE
from fixture import UNREG

RUN = [(BASE+a,BASE+b) for a,b in (
    (0x239378,0x239420),(0x239644,0x239670),(0x239808,0x2398c8),
    (0x23bf4c,0x23bf6c),(0x4006dc,0x40097c),(0x5f39d4,0x5f3ab4),
    (0x5f3c0c,0x5f3c50),(0x5f35c8,0x5f3638),(0x5f32a0,0x5f32b0))]
DONE=0xa0040

class Finish(Decoder):
    def trace(self,u,pc,sz,_):
        if any(lo<=pc<hi for lo,hi in RUN):return
        if pc==BASE+0x239510:
            self.write(MESSAGE+12,DONE,0x1234)
        if pc==BASE+0x2c7440:
            self.actions.append('lock-request')
            assert u.reg_read(R)==0x1337
            return self.ret(int(self.fault=='lock_failure'))
        if pc==BASE+0x2c7208:
            self.actions.append('unlock')
            assert u.reg_read(R)==0x1337
            return self.ret(int(self.fault=='unlock_failure'))
        if pc==0x62d8:
            self.semaphores.append(u.reg_read(R+1))
            return self.ret(int(self.fault=='cleanup_failure' and len(self.semaphores)>1))
        if pc==0x6220:return self.ret()
        if pc in UNREG and (u.reg_read(R),UNREG.index(pc)) not in self.cbr:
            self.unclaimed.append((u.reg_read(R),UNREG.index(pc)))
            return self.ret()
        if pc==0x12fd8:
            self.deadlines.append((u.reg_read(R+1),u.reg_read(R+2)))
            self.stop='wait'
            return u.emu_stop()
        if pc==DONE:
            assert u.reg_read(R)==0x1234 and self.code is None
            self.code=u.reg_read(R+1)
            self.actions.append('finished')
            return self.ret()
        return super().trace(u,pc,sz,_)

    def event(self):
        assert len(self.deadlines)<=2
        if len(self.deadlines)==1:
            assert self.routes==[(READ,5)]
            if self.fault=='header_timeout':return 9
            if self.fault!='read_pending':self.enter(self.cbr[READ,0],READ,irq=True)
            self.header(0x41 if self.fault=='header_error' else 0x21)
            return 0
        assert self.routes==[(READ,5),(WRITE,3)]
        order={'timeout':'','jp_only':'J','w_only':'W','abort_jp':'AJ',
               'jp_abort':'JA','jp_pop':'JP','jp_complete':'JW',
               'cleanup_failure':'J','jp_error':'E'}.get(self.fault,'WJ')
        for name in order:
            if name in 'JE':
                self.write(JP+0x44,0x400 if name=='J' else 0x200)
                self.enter(self.irq,irq=True)
            else:self.enter(self.cbr[WRITE,'WAP'.index(name)],0,irq=True)
        return 0 if self.event_mask else 9

    def enter(self,pc,*args,irq=False):
        # Decoder.request normally stops at header wait. We execute the
        # remainder here and skip only that intermediate postcondition.
        if pc==BASE+0x239510 and not self.started:
            self.started=True
            super().enter(pc,*args,irq=irq)
            raise Finished
        return super().enter(pc,*args,irq=irq)

    def test(self,case,size=11288):
        self.started=False
        self.fault=case
        self.semaphores=[]
        self.unclaimed=[]
        try:self.request(w=1728,h=8,size=size)
        except Finished:pass
        assert self.started and self.code is not None and not self.assertion
        return self

class Finished(Exception):pass

if __name__=='__main__':
    h=Finish().test('normal')
    print(h.actions,h.deadlines,h.code,h.cbr,h.semaphores)
