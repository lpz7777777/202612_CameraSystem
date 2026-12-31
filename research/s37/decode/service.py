#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated 700D.115 JPEG thumbnail service; ARM queue client, worker and reaper.
RTOS objects, peripheral status, IDCT and final copy are host simulations.
No camera, no ROM modifications and no integration with a firmware build.
"""
from pathlib import Path
import sys
import json
import subprocess
from functools import lru_cache

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'research/s36/decode'))
from guest import (Stock,START,CAP,G,GUARD,JP,JP_IRQ,STATE,SUITE,R,READ,WRITE,
                   OUTPUT,word,decoder,compare)
from fixture import LR
from full import Finished,Blocked,Trial

PLAY=word(0x239200)
assert PLAY==word(0x23b814)
WORKER=word(0x23b7fc)
assert WORKER==0xff23b230
CALL=0xff23bbb4
LOCK,UNLOCK=0xff23bb38,0xff23bb5c
DISPOSE=0xff23b774
TASK_SETUP=0xff23b5b0
NOTICE,USER=0xa0090,0x99000
COPY=0x47000000
Q,E,M=0x700,0x701,0x702
# Only the original dedicated request producer, dispatcher, selector 13 and ordinary
# zero-rotation post-processing. All other firmware control paths remain disallowed.
PATHS=[
 (0xff23b660,0xff23b678),(0xff239510,0xff239670),
 (0xff23906c,0xff239074),(0xff239180,0xff239200),(0xff239310,0xff239358),
 (0xff23b230,0xff23b524),(0xff23b5b0,0xff23b648),(0xff23b708,0xff23b7fc),
 (0xff23bb38,0xff23bbcc),(0xff23bcdc,0xff23bd98),(0xff23bf08,0xff23bf4c),
 (0xff23bfa0,0xff23c02c),(0xff3f96f8,0xff3f97cc),(0xff3f98c8,0xff3f9920),
 (0xff3f9b04,0xff3f9c30),(0xff3f9e34,0xff3f9f84),
]

@lru_cache(maxsize=2)
def synthetic(payload):
    return decoder(payload)

class Service(Stock):
    def trace(self,u,pc,sz,data):
        a,b,c,d=(u.reg_read(R+i) for i in range(4))
        lr=u.reg_read(LR)
        if pc==0xff23b2b0:
            self.opcodes.append(self.val(a+4))
        if pc in (0xff3f9e34,0xff239510):
            assert self.mutex and self.opcodes[-1]==self.opcode
            self.called+=1
        if any(lo<=pc<hi for lo,hi in PATHS):return
        if pc==0x9f14:
            assert b==16
            return self.ret(Q)
        if pc==0x9f5c and lr==0xff23b5e0:return self.ret(E)
        if pc==0xa0fc:return self.ret(M)
        if pc==0x9eb4:
            assert (b,c,d)==(18,4096,WORKER)
            return self.ret(1)
        if pc==0x9fa4 and b==1:
            ident=0x800+len(self.sem)
            self.sem[ident]=1
            return self.ret(ident)
        if pc==0xa194:
            assert a==128
            self.mem+=a
            self.alloc.add(self.mem)
            return self.ret(self.mem)
        if pc==0x7a94 and a in self.alloc:
            assert self.val(a)==0 and self.mutex
            self.alloc.remove(a)
            return self.ret()
        if pc==0x1c190:
            assert c==(36 if self.opcode==13 else 68) and b==USER and a-20 in self.alloc
            u.mem_write(a,bytes(u.mem_read(b,c)))
            return self.ret(a)
        if pc==0x136b8:
            assert a==Q and b in self.alloc and c==0 and len(self.pending)<16
            self.pending.append(b)
            return self.ret()
        if pc==0x13570:
            assert a==Q and not self.mutex and c==0
            if not self.pending:
                self.stop='queued'
                return u.emu_stop()
            self.write(b,self.pending.pop(0))
            return self.ret()
        if pc==0x138a8 and a==M:
            assert b==0
            self.lock_sites.append(hex(lr))
            if self.mutex:
                self.contention=True
                raise Blocked
            self.mutex=True
            return self.ret()
        if pc==0x139bc and a==M:
            assert self.mutex
            self.mutex=False
            return self.ret()
        if pc==0x13198 and a==E:
            assert self.mutex and b in (0,1,2,3,0xffffffff)
            self.event_mask&=~b
            return self.ret()
        if pc==0x62d8 and lr==0xff3f97bc:
            assert a==self.val(STATE+4) and b==1000 and self.mutex
            self.wait_copy=True
            if self.fault=='copy_timeout':return self.ret(9)
            assert self.sem[a]==1
            self.sem[a]-=1
            return self.ret()
        # The separate post-copy engine is NOT the JPEG peripheral.
        if pc==0xff40e048:
            self.copy_binding=a
            return self.ret()
        if pc==0xff40d434:
            assert (b,c,d)==(0,0,160)
            assert self.read(a+8,7)==(1,OUTPUT,160,0,0,160,120)
            assert self.read(a+36,7)==(1,COPY,160,0,0,160,120)
            return self.ret()
        if pc==0xff40de04:
            assert (a,b)==(OUTPUT,COPY)
            assert not self.busy34() and not self.bindings
            self.copy_start=True
            if self.fault!='copy_timeout':
                n=CAP[WRITE]-(320 if self.fault=='short_copy' else 0)
                u.mem_write(COPY & ~0x40000000,bytes(u.mem_read(START[WRITE],n)))
                self.sem[self.val(STATE+4)]+=1
            return self.ret()
        if pc in (0xff40dee4,0xff40e058):
            assert self.wait_copy
            return self.ret()
        if pc==NOTICE:
            assert a==USER and self.mutex and self.val(self.msg+4)==0
            self.completed.append(b)
            return self.ret()
        return super().trace(u,pc,sz,data)

    def event(self):
        if self.waiting:
            return Trial.event(self)
        if self.opcode==1:
            if len(self.deadlines)==1:
                assert self.mask==2 and self.channel(READ,1)==1
                self.write(JP,0x300)
                self.write(JP+0x44,0x200)
                self.write(JP+0x80,160|(120<<16),0x308,0,0x21)
            else:
                assert self.mask==3 and len(self.deadlines)==2
                if self.fault!='missing_write':
                    self.emit()
                    assert self.channel(WRITE,1)==1
                self.write(JP+0x44,0x400)
            self.invoke(JP_IRQ)
            return 0 if self.event_mask&self.mask else 9
        if self.phase==0xff3fa15c:
            assert self.seen[-1][0]==WRITE and self.seen[-1][-1]==CAP[WRITE]
            assert self.seen[0][0]==READ and self.seen[0][-1]==CAP[READ]
            if self.fault=='missing_write':
                self.phase=None
                self.write(JP+0x44,0x400)
                self.invoke(JP_IRQ)
                self.sem[self.val(STATE+4)]-=1
                return 0
            self.emit()
        return super().event()

    def emit(self):
        assert self.seen==[(READ,0x50000,START[READ],CAP[READ]),(WRITE,0,START[WRITE],CAP[WRITE])]
        image=synthetic(bytes(self.uc.mem_read(self.seen[0][2],self.seen[0][3])))
        self.uc.mem_write(self.seen[-1][2],image)

    def enter(self,pc,*args,irq=False):
        if pc!=0xff239510:return super().enter(pc,*args,irq=irq)
        self.session()
        self.submit()
        self.code=0
        raise Finished

    def session(self):
        self.started=True
        self.opcodes=[]
        self.alloc=set()
        self.pending=[]
        self.mutex=False
        self.completed=[]
        self.contention=False
        self.lock_sites=[]
        self.called=0
        self.copy_start=self.wait_copy=False
        self.mem=0xc0000
        self.call34(TASK_SETUP)
        assert self.val(PLAY+44)==65536
        if self.fault!='paused':
            # Normal OEM startup message, never write or override the admission flag.
            self.call34(0xff23bd38)
            self.call34(WORKER)
            assert self.val(PLAY+44)==0 and self.opcodes==[18] and not self.alloc

    def submit(self):
        token=self.call34(LOCK)
        assert token==PLAY+32
        if self.opcode==13:
            self.write(USER,0,1,SUITE,self.length,0,1,COPY,OUTPUT,0)
            producer=CALL
        else:
            self.write(USER,SUITE,self.length,160,120,1,OUTPUT,160,0,0,160,120,1,1,1,1,1,1)
            producer=0xff23b660
        self.msg=self.call34(producer,token,USER,NOTICE,USER)
        self.call34(UNLOCK,token)
        assert self.read(self.msg+4,4)==(self.opcode,0,NOTICE,USER)
        if self.fault=='pause_race':self.call34(0xff23bcdc)
        if self.fault=='cancel':self.call34(0xff23b708,self.msg)
        if self.fault=='release_pending':self.call34(DISPOSE,self.msg)
        try:
            self.call34(WORKER)
        except Blocked:
            assert self.mutex and not self.completed
            self.stuck=True
            try:self.call34(DISPOSE,self.msg)
            except Blocked:pass
            assert self.contention and self.msg in self.alloc
        else:
            self.stuck=False
            assert not self.mutex
            if self.fault!='release_pending':
                assert self.msg in self.alloc
                self.call34(DISPOSE,self.msg)
                self.call34(WORKER)
            assert not self.alloc and not self.pending
    def run(self,jpeg,truth,case,opcode=13):
        assert opcode in (1,13)
        self.opcode=opcode
        self.width,self.height=160,120
        final=COPY & ~0x40000000
        for p,n,s in [(START[READ],CAP[READ],jpeg.ljust(CAP[READ],b'\0')),
                      (START[WRITE],CAP[WRITE],b'\xcc'*CAP[WRITE]),
                      (final,CAP[WRITE],b'\x57'*CAP[WRITE])]:
            self.uc.mem_map(p-G,(n+3*G-1)&-G)
            self.uc.mem_write(p-G,GUARD+s+GUARD)
        self.scenario(case,size=len(jpeg),drain=False)
        for p,n in [(START[READ],CAP[READ]),(START[WRITE],CAP[WRITE]),(final,CAP[WRITE])]:
            assert self.uc.mem_read(p-G,G)==GUARD and self.uc.mem_read(p+n,G)==GUARD
        assert self.uc.mem_read(START[READ],CAP[READ])==jpeg.ljust(CAP[READ],b'\0')
        diffs=compare(bytes(self.uc.mem_read(final if opcode==13 else START[WRITE],CAP[WRITE])),truth)
        good=all(d['maximum']<=1 for d in diffs.values())
        if not self.stuck:
            assert not self.bindings and not self.busy34() and not self.cbr
        return dict(case=case,requested=opcode,opcodes=self.opcodes,decoder_calls=self.called,callback=self.completed,
                    blocked=self.stuck,dispose_waits=self.contention,copy=self.copy_start,
                    valid=good,held_messages=len(self.alloc),max_errors={k:v['maximum'] for k,v in diffs.items()},
                    lock_returns=self.lock_sites,waits=self.takes,phases=self.deadlines)

def vector():
    from vector import prove,W,H,N
    core,_,_,sof=prove.parse(prove.sample)
    header=bytearray(b'\xff\xd8'+core)
    header[sof+5:sof+9]=H.to_bytes(2,'big')+W.to_bytes(2,'big')
    helper=ROOT/'private/organization/s37-tests/decode/synthetic'
    v=subprocess.run([helper],input=header,check=True,capture_output=True,timeout=5).stdout
    assert len(v)==2*N+15073 and v[2*N:].startswith(header)
    return v[N:2*N],v[2*N:]

def run_tests():
    truth,jpeg=vector()
    for opcode in (1,13):
        cases=['normal','paused','pause_race','cancel','release_pending','busy','busy_release','missing_write']
        if opcode==13:cases+=['copy_timeout','short_copy']
        for case in cases:
            row=Service().run(jpeg,truth,case,opcode)
            assert row['valid']==(case in ('normal','busy_release'))
            assert row['blocked']==row['dispose_waits']==bool(row['held_messages'])==(case in ('busy','missing_write'))
            assert row['decoder_calls']==int(case not in ('paused','pause_race','cancel','release_pending'))
            assert row['callback']==([] if case in ('busy','missing_write','cancel','release_pending') else [0])
            assert row['copy']==(opcode==13 and case in ('normal','busy_release','copy_timeout','short_copy'))
            print(json.dumps(row),flush=True)
if __name__=='__main__':
    run_tests()
