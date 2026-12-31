#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline 700D.115 resource manager. Never linked into a camera build."""
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT/'research/s33/driver'))
from finish import Finish
from decode import DEC, P, Decoder, BASE, word, READ, WRITE, R, LR, SP, PC, RAM, start, end, JP, INIT
from fixture import Host, RET

TABLE=word(0x3c5d94)
IDS=tuple(word(TABLE-BASE+4*i) for i in range(33))
assert len(set(IDS))==len(IDS)==33
assert IDS[-4:]==(0x30005,0x20003,0x10007,9)
assert word(word(0x2c7054)-BASE+9*4)==WRITE
assert word(word(0x2c7058)-BASE+7*4)==READ
HEAD=word(0x2c6d00)
QUEUE=word(0x2c6d14)
assert QUEUE==HEAD+8
WAKE=word(0x400520)
assert WAKE==0xff400340
BEGIN=BASE+0x2c6ac0
MAKE=BASE+0x2c6b9c
ASYNC=BASE+0x2c7440
TRY=BASE+0x2c7578
FREE=BASE+0x2c7208
STAMP=0xa0080
LOCK_PATHS=[(BASE+a,BASE+b) for a,b in (
    (0x2c6ac0,0x2c6b3c),(0x2c6b9c,0x2c6cf0),(0x2c6e14,0x2c7018),
    (0x2c7208,0x2c737c),(0x2c7440,0x2c763c),(0x400340,0x40034c))]

class Manager:
    """Invoke real lock algorithms over real relocated tables, heap and RTOS are models."""
    def prepare(self):
        self.active_mgr=True
        self.pool=0xb0000
        self.hold=0
        self.takes=[]
        self.callbacks34=[]
        self.release34=[]
        self.changes=[]
        self.sem={}
        self.fail_malloc=0
        self.allocated={}
        self.enter(BEGIN)
        assert self.read(QUEUE,2)==(QUEUE,QUEUE)
        assert self.val(HEAD+4)==0xb0000
    def make(self,items):
        self.write(0x93000,*items)
        h=self.call34(MAKE,0x93000,len(items))
        if h:
            assert self.read(self.val(h+20),len(items))==tuple(items)
            assert self.val(h+24)==len(items) and self.val(h+4)==0
        return h
    def call34(self,pc,*args):
        self.enter(pc,*args)
        assert not self.hold
        return self.uc.reg_read(R)
    def nodes34(self):
        pool=self.val(HEAD+4)
        nodes={}
        for i in range(55):
            head=pool+8*i
            ptr=self.val(head+4)
            while ptr!=head:
                tag,prev,nxt,num,state=self.read(ptr-4,5)
                assert self.val(prev+4)==ptr and self.val(nxt)==ptr
                assert tag==self.val(word(0x2c6d48)) and num>>16==i
                assert num not in nodes
                nodes[num]=state
                ptr=nxt
        return nodes
    def busy34(self):
        return sorted(k for k,v in self.nodes34().items() if v)
    def trace(self,u,pc,sz,data):
        if any(lo<=pc<hi for lo,hi in LOCK_PATHS):
            if pc in (ASYNC,TRY,FREE):
                self.changes.append((pc,u.reg_read(R)))
            return
        a,b,c,d=(u.reg_read(R+i) for i in range(4))
        if pc==0x6178:
            assert b==1
            return self.ret(0x606)
        if pc==0x6460:
            assert self.hold==0
            self.hold=1;return self.ret()
        if pc==0x6800:
            assert self.hold==1
            self.hold=0;return self.ret()
        if pc==0x76f8:
            assert a<=1024 and (self.hold or not self.allocated), (a,self.hold,hex(u.reg_read(LR)))
            if self.fail_malloc and len(self.allocated)+1==self.fail_malloc:return self.ret(0)
            base=self.pool;self.pool+=(a+7)&~7
            assert self.pool<0xc0000
            self.allocated[base]=a
            return self.ret(base)
        if pc==0x7a94:
            del self.allocated[a]
            return self.ret()
        if pc==0x1c378 and self.hold:
            assert self.allocated[a]==c
            u.mem_write(a,bytes(u.mem_read(b,c)))
            return self.ret(a)
        if pc==0x69f0:return self.ret(0x2a)
        if pc==0x6a38:
            assert a==0x2a
            self.write(b,0x24000)
            return self.ret()
        if pc in (0xff2c5f48,0xff2c6274):
            assert self.hold
            return self.ret()
        if pc in (0x11480,0x11c70) and self.hold:
            self.release34.append((pc,a))
            if pc==0x11480:assert b==c==d==0
            return self.ret()
        if pc==STAMP:
            assert self.hold and self.val(a+4)==2
            self.callbacks34.append((a,b))
            return self.ret()
        return super().trace(u,pc,sz,data)

class Locks(Manager,Host):
    def reset(self):
        self.uc.mem_write(start,RAM)
        self.uc.mem_write(end,bytes(0xd0000-end))
        self.prepare()
        return self
    def check(self):
        self.reset()
        primary=self.make(IDS)
        assert len(self.allocated)==36 and self.busy34()==[]
        assert self.call34(TRY,primary)==0 and self.busy34()==sorted(IDS)
        assert self.call34(TRY,primary)==1
        assert self.call34(FREE,primary)==0 and not self.busy34()
        assert self.release34==[(pc,chan) for chan in [READ,WRITE] for pc in [0x11480,0x11c70]]
        assert self.call34(FREE,primary)==1
        base_alloc=len(self.allocated)
        for n in IDS:
            owner=self.make([n])
            assert self.call34(TRY,owner)==0
            assert self.call34(TRY,primary)==13
            assert self.busy34()==[n] and self.read(QUEUE,2)==(QUEUE,QUEUE)
            assert self.call34(FREE,owner)==0 and not self.busy34()
            assert self.call34(TRY,primary)==0
            assert self.call34(TRY,owner)==13
            assert self.call34(FREE,primary)==0 and not self.busy34()
        assert len(self.allocated)==base_alloc+66
        other=self.make([0x1000a])
        assert self.call34(TRY,other)==self.call34(TRY,primary)==0
        assert self.call34(FREE,primary)==self.call34(FREE,other)==0
        # Holding a private lease does NOT grant use of the native shared handle.
        replay=self.make(IDS)
        assert self.call34(TRY,primary)==0
        assert self.call34(ASYNC,replay,STAMP,91)==0
        assert self.val(replay+4)==1 and self.read(QUEUE,2)==(replay+12,replay+12)
        assert not self.callbacks34 and self.call34(FREE,replay)==1
        assert self.call34(FREE,primary)==0
        assert self.callbacks34==[(replay,91)] and self.val(replay+4)==2
        assert self.read(QUEUE,2)==(QUEUE,QUEUE)
        assert self.call34(FREE,replay)==0 and not self.busy34()
        assert self.call34(ASYNC,replay,STAMP,92)==0
        assert self.callbacks34[-1]==(replay,92) and self.val(replay+4)==2
        assert self.call34(FREE,replay)==0
        return dict(resources=[hex(i) for i in IDS],conflicts_tested=66,try_busy=13,
                    immediate_grant=0,deferred_enqueue=0,busy_release=1,
                    contention_callbacks=len(self.callbacks34),
                    cleared_edmac=[READ,WRITE],constructor_allocations=base_alloc-1)
if __name__=='__main__':
    print(Locks().check())
