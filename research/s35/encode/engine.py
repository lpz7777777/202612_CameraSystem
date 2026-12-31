#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline only. Original lock/check/dispatch instructions; no image MMIO or physical DMA."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
for folder in ('decode','encode'):
    sys.path.insert(0,str(HERE.parents[1]/'s34'/folder))
from gate import Gate,Denied,CAP,F,word,R,BASE,INIT,JP
from manager import Manager,MAKE,TRY,QUEUE,FREE,IDS
from bus import SLOTS,FALLBACK
from flags import Dcf
from jpeg import JpegTrial

class Hold(Exception): pass
class Refuse(Exception): pass
class Engine(Manager,Gate):
    def reset35(self):
        self.prepare()
        self.slots={ch:SLOTS+32*ch for ch in (22,28)}
        self.io={ch:self.val(self.edmac+4)+256*(ch&15) for ch in self.slots}
        self.values={}
        self.ops=[]
        self.handled=[]
        self.dispatch={}
        self.confirmed=[]
        self.manager_start=0
        self.generation=17
        self.old=0
        self.fence=False
        self.timeout=False
        self.idles=(False,False)
        self.cancelled=False
        self.start_window=False
        self.limit_wait=0
        for ch,p in self.slots.items():
            self.write(p,0,0,*([FALLBACK]*3),0,0,0)
        if self.contender:
            self.other=self.make(self.contender)
            assert self.call34(TRY,self.other)==0
        self.manager_start=1

    def enter(self,pc,*args,irq=False):
        if pc==BASE+0x406a54:
            self.reset35()
        return super().enter(pc,*args,irq=irq)

    def run35(self,case='normal',contender=None,protected=True,count=11244):
        self.contender=contender
        self.protected=protected
        self.held=self.rejected=None
        self.done=False
        try:
            self.run(case=case,count=count)
            self.done=True
        except Hold as e:
            self.held=str(e)
        except Refuse as e:
            self.rejected=str(e)
        return self

    def trace(self,u,pc,sz,data):
        a,b,c,d=(u.reg_read(R+i) for i in range(4))
        if pc==MAKE and self.manager_start and self.created is None:
            self.created=self.read(a,b)
            assert self.created==self.alt
        if pc==BASE+0x2c7064:
            # The control model substitutes the existing try primitive.
            # Never call the native blocking lock from the isolated path.
            self.handle=a
            assert self.read(self.val(a+20),self.val(a+24))==self.alt
            assert self.val(a+4)==0 and self.read(QUEUE,2)==(QUEUE,QUEUE)
            return u.reg_write(F.PC,TRY)
        if pc==BASE+0x406d84:
            if a:
                assert a==13 and self.busy34()==sorted(self.contender)
                assert self.val(self.handle+4)==0 and self.read(QUEUE,2)==(QUEUE,QUEUE)
                raise Refuse('conflict')
            self.lock_ok=True
            self.actions.append('lock')
        if pc==FREE and self.manager_start and a==self.handle:
            assert self.val(self.handle+4)==2
            self.actions.append('unlock')
            assert not self.cbr
        if pc==BASE+0x40716c and self.protected:
            # Simulated external supervisor, not a replacement firmware routine.
            if not self.stopped():
                raise Hold('missing drain acknowledgement')
        if pc==0x12fd8:
            self.limit_wait=c
            if self.protected:
                u.reg_write(R+2,40)  # Synthetic bounded substitute, NOT ms timing evidence
            self.start_window=True
        if pc in F.REG:
            self.cbr[a,F.REG.index(pc)]=b
        if pc in F.UNREG:
            del self.cbr[a,F.UNREG.index(pc)]
        if pc in F.REG and self.protected:
            # Attach six distinct context arguments at registration; the
            # original ARM dispatch routine retrieves the correct one from RAM.
            u.reg_write(R+2,self.cookie(a,F.REG.index(pc)))
        if pc==BASE+0x2c3858 and self.protected:
            u.reg_write(R+1,self.cookie(0,1))
            u.reg_write(R+3,self.cookie(0,0))
        if pc in (BASE+0x406c6c,BASE+0x406c2c,BASE+0x406c7c,BASE+0x406cec):
            ch={BASE+0x406c6c:28,BASE+0x406c2c:22}.get(pc,0)
            if self.protected:
                if (a>>8)!=self.generation or ((a>>2)&63)!=ch:
                    self.old+=1
                    return self.ret()
                self.confirmed.append((ch,a&3))
            else:
                self.confirmed.append((ch,None))
        if 0x11984<=pc<0x11b74 or 0x10f90<=pc<0x11274:return
        if pc==0x13344 and b!=100:
            self.dispatch[d]=c
            return self.ret()
        if pc==0x1152c or pc==0x115f0:
            self.routes.append((a,b))
        if 0x1152c<=pc<0x116d8:return
        if pc==BASE+0x2c29e8:
            self.ops.append((a,b))
            self.values[a]=b
        if pc in (BASE+0x2c2a08,BASE+0x2c2a84) and not JP<=a<JP+4096:
            return self.ret(self.values.get(a,0))
        if pc==0x11798:
            assert self.busy34()==sorted(self.alt)
        return super().trace(u,pc,sz,data)

    def complete(self,ch,status):
        key=self.dispatch[ch]
        assert key==(0x11144 if ch==28 else 0x10f90)
        self.values[self.io[ch]+48]=status
        self.enter(key,ch,irq=True)
        self.handled.append((ch,status,self.event_mask))

    def cookie(self,ch,idx):
        return (self.generation<<8)|(ch<<2)|idx

    def event(self):
        assert self.starts==[(22,0),(28,5)]
        for ch,slot in self.slots.items():
            assert self.read(slot+8,3)==tuple(self.cbr[ch,i] for i in range(3))
            if self.protected:
                assert self.read(slot+20,3)==tuple(self.cookie(ch,i) for i in range(3))
            else:
                assert self.read(slot+20,3)==(0,0,0)
        self.n=self.count
        # Simulate peripheral status changes, not completed memory traffic.
        c=self.case
        seq=CASES[c]
        if c=='old_request':
            for ch in (28,22):
                self.enter(self.cbr[ch,0],self.cookie(ch,0)-256,irq=True)
            assert self.old==2 and not self.confirmed
        for token in seq.split():
            if token in ('R','W','P','A','B','M'):
                ch=28 if token in ('R','A') else 22
                status=dict(R=1,W=1,P=4,A=0,B=0,M=5)[token]
                self.complete(ch,status)
            elif token=='X':
                self.cancelled=True
                self.signal('cancel')
            elif token in ('JP','JPerr'):self.signal(token)
            else:raise AssertionError(token)
        self.timeout=not self.event_mask
        self.idles=(c!='active',c not in ('active','bounce'))
        self.fence=c not in ('old_irq','no_fence')
        return 0 if self.event_mask else 9

    def stopped(self):
        # Model two independently acquired idle readings and a drained
        # interrupt queue. The physical system has not provided these yet.
        if not self.start_window:return True
        drained={ch for ch,_ in self.confirmed if ch}
        return self.fence and all(self.idles) and drained==set(self.slots)

    def accepted(self):
        return bool(self.protected and self.done and not self.timeout and
                    not self.old and not self.cancelled and self.code==0 and
                    self.confirmed==[(28,0),(0,0),(22,2)] and
                    self.actions==['lock','start22','start28','partial22','unlock'] and
                    self.stopped() and 607<self.result<=128587 and self.result==self.count and
                    not self.cbr and not self.busy34() and not self.event_mask and
                    self.val(self.handle+4)==3 and self.val(F.ENC+4)==0)

CASES={
 'normal':'R JP P', 'full':'R JP W','mixed':'R JP M','early':'R W JP',
 'early_pop':'R W JP P','missing_read':'JP P','missing_write':'R JP','timeout':'',
 'active':'R JP P','bounce':'R JP P','no_fence':'R JP P','old_irq':'R JP P',
 'old_request':'R JP P','jp_error':'R JPerr W','missing_jp':'R W',
 'cancel':'X A B','cancel_read':'R X B','cancel_write':'W X A',
 'cancel_after_jp':'R JP X B','r_late':'JP P R','jp_repeat':'R JP JP P',
 'r_repeat':'R R JP P','w_repeat':'R JP P P','reverse_full':'W JP R',
 'cancelled_full':'R W X','cancel_no_irq':'X','cancel_early':'X R W',
 'cancel_retry':'X R W A B','pop_before_jp':'R P JP',
}
if __name__=='__main__':
    h=Engine()
    for c in CASES:
        h.run35(case=c,count=CAP if c in ('full','reverse_full') else 11244)
        print(c,h.confirmed,h.code,h.held,h.accepted(),h.release34)
