#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated 700D.115 JPEG service execution. No camera, ROM patches, or deployment."""
import sys
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'research/s37/decode'))
from service import Service,vector,synthetic,START,CAP,G,GUARD,JP,JP_IRQ,SUITE,R,READ,WRITE,OUTPUT,word,compare,Blocked
from guest import Stock,IDS,TRY,ASYNC,FREE,BASE,QUEUE,SLOTS,IRQS,IRQ_ENABLED,VECTOR_BASE,SLOTS36
from fixture import LR

CTRL=word(0x42bfb8)
JOB=word(0x42bfbc)
USER=0x99000
ARGS=(word(0x35ee0c),29,word(0x35ee10),17,14,13,20,4,0)
RID=tuple(word(ARGS[0]-BASE+4*i) for i in range(29))
RC,WC=ARGS[5:7]
assert len(set(RID)&set(IDS))==23
assert word(word(0x2c7054)-BASE+11*4)==WC
assert word(word(0x2c7058)-BASE+5*4)==RC
E=0x702
ABORT=0xff42ceb4
REQUEST=0xff42d07c

class Direct(Service):
    def prepare(self):
        super().prepare()
        from guest import FALLBACK
        self.base={self.val(self.edmac+4*(n//16))+(n&15)*256:n for n in (RC,WC)}
        for n in self.base.values():
            self.write(SLOTS+n*32+8,*([FALLBACK]*3))
        self.hw={v:k for k,v in self.base.items()}

    def trace(self,u,pc,sz,data):
        a,b,c,d=(u.reg_read(R+i) for i in range(4))
        if 0xff480ca8<=pc<0xff480cb4 or 0xff5f0468<=pc<0xff5f0500 or 0xff42bd64<=pc<0xff42d398:return
        if pc==0x1900:
            self.arm_assert=[c,hex(u.reg_read(LR))]
            self.stop='assert'
            return u.emu_stop()
        if pc==0x13164:
            self.signals.append([self.active,a,b])
        if pc==0x8c08:
            assert a==SUITE
            return self.ret(self.length)
        if pc==0x9f5c:
            self.active=True
            return self.ret(E)
        if pc==0x12ef4:
            assert a==E
            self.active=False
            return self.ret()
        if pc==0x13198:
            assert a==E
            self.event_mask&=~b
            return self.ret()
        if pc in (0x11798,0x1152c,0x115f0):
            assert self.busy34()==sorted(RID) and self.val(self.handle+4)==2
            if pc!=0x11798:self.routes.append((a,b))
            return
        if pc in (0xff5f3690,0xff5f397c,0xff5f3ab4,0xff5f3a18):
            assert a==RC
            return
        return Stock.trace(self,u,pc,sz,data)

    def session(self):
        self.started=True
        self.play=self.handle
        if self.fault.startswith("busy"):
            self.call34(FREE,self.owner)
            self.owner=self.make([0xb])
            assert self.call34(TRY,self.owner)==0
        self.arm_assert=None
        self.signals=[]
        self.fail=None
        self.write(USER,*ARGS)
        self.call34(0xff42c538,USER)
        self.handle=self.val(CTRL+64)
        assert self.read(self.val(self.handle+20),29)==RID
        self.write(USER,SUITE,OUTPUT,160,120)
        self.stuck=False
        self.rc=None
        self.active=False

    def submit(self):
        try:self.rc=self.call34(REQUEST,USER)
        except Blocked:self.stuck=True
        self.held=len(self.busy34())
        if self.fault=="normal":
            assert self.val(CTRL+56)==self.val(CTRL+60)==0xf0000-32
        if self.fault.startswith('late'):
            self.write(JP+0x44,0x400 if self.fault=='late' else 0x200)
            self.invoke(JP_IRQ)
        if self.arm_assert:self.rc=None
        self.play_rc=self.call34(TRY,self.play)
        if self.play_rc==0:assert self.call34(FREE,self.play)==0

    def channel(self,ch,status):
        assert ch in (RC,WC)
        irq=next(key for key,(fn,p) in self.bindings.items() if p==ch)
        assert ch not in IRQS and ch not in SLOTS36
        IRQS[ch]=irq
        SLOTS36[ch]=SLOTS+ch*32
        try:return super().channel(ch,status)
        finally:
            del IRQS[ch]
            del SLOTS36[ch]

    def event(self):
        if not self.waiting and len(self.deadlines)==1:
            if self.fault=="busy_abort_release":return 0 if self.event_mask&self.mask else 9
            if self.fault.startswith('header_timeout'):return 9
            if self.fault.startswith('cancel_header'):
                self.enter(ABORT,irq=True)
                return 0 if self.event_mask&self.mask else 9
            if self.fault=="early":assert self.channel(RC,1)==1
            self.write(JP,0x300)
            self.write(JP+0x44,0x200)
            self.write(JP+0x80,160|(120<<16),0x308,0,0x21)
            self.invoke(JP_IRQ)
            if self.fault!="early" and not self.fault.startswith("missing_read"):assert self.channel(RC,1)==1
            return 0 if self.event_mask&self.mask else 9
        if not self.waiting:
            assert len(self.deadlines)==2 and self.mask==3
            if len(self.seen)<2:return 0 if self.event_mask&self.mask else 9
            if self.seen[1][-1]!=CAP[WRITE]:
                self.fail=self.seen
                raise Blocked
            assert self.seen==[(RC,0x40000,START[READ],CAP[READ]),(WC,0,START[WRITE],CAP[WRITE])]
            if self.fault.startswith("cancel_pixels"):
                self.enter(ABORT,irq=True)
                return 0 if self.event_mask&self.mask else 9
            if self.fault.startswith("timeout"):return 9
            if not self.fault.startswith('missing_write'):
                image=synthetic(bytes(self.uc.mem_read(START[READ],CAP[READ])))
                self.uc.mem_write(START[WRITE],image)
                assert self.channel(WC,1)==1
            if self.fault=="missing_jp":return 9
            self.write(JP+0x44,0x400)
            self.invoke(JP_IRQ)
            return 0 if self.event_mask&self.mask else 9
        sem=self.waiting
        self.waiting=None
        if sem==self.val(CTRL+24):
            assert self.val(self.handle+4)==1
            if "abort" in self.fault:self.enter(ABORT,irq=True)
            if "release" in self.fault:self.enter(FREE,self.owner,irq=True)
        else:
            assert sem==self.val(CTRL+48)
            ch=RC if self.takes[-1][0]=='0xff42ccb4' else WC
            if 'abort' in self.fault:self.enter(ABORT,irq=True)
            if 'drain' in self.fault:
                assert self.channel(ch,4)==1
                self.drained.append(ch)
        if self.sem[sem]:
            self.sem[sem]-=1
            return 0
        raise Blocked

    def run(self,jpeg,truth,case):
        for p,n,s in [(START[READ],CAP[READ],jpeg.ljust(CAP[READ],b'\0')),
                      (START[WRITE],CAP[WRITE],b'\xcc'*CAP[WRITE])]:
            self.uc.mem_map(p-G,(n+3*G-1)&-G)
            self.uc.mem_write(p-G,GUARD+s+GUARD)
        self.scenario(case,size=len(jpeg),drain=False)
        for p,n in [(START[READ],CAP[READ]),(START[WRITE],CAP[WRITE])]:
            assert self.uc.mem_read(p-G,G)==GUARD and self.uc.mem_read(p+n,G)==GUARD
        assert self.uc.mem_read(START[READ],CAP[READ])==jpeg.ljust(CAP[READ],b'\0')
        diffs=compare(bytes(self.uc.mem_read(START[WRITE],CAP[WRITE])),truth)
        good=all(d['maximum']<=1 for d in diffs.values())
        return dict(case=case,blocked=self.stuck,code=self.rc,active=self.active,valid=good,
                    maximum={k:d["maximum"] for k,d in diffs.items()},
                    held=self.held,waits=self.takes,play=self.play_rc,drain=self.drained,
                    failure=self.fail,irqs=list(self.bindings),assertion=self.arm_assert,
                    stale_event=sum(not active for active,_,_ in self.signals))
if __name__=='__main__':
    truth,jpeg=vector()
    for case in sys.argv[1:]:
        print(json.dumps(Direct().run(jpeg,truth,case)))
