#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline decoded 5184x56 + twelve independent 5184x8 encodes.
Real 700D.115 ARM lifecycle. The encoder only signals simulated lengths.
"""
from play import *
from roundtrip import LENGTH
from fixture import PENDING
import subprocess
YUV=5184*8*2
CAP=524288

def reserve(g,ptr,size):
    assert ptr%G==0
    g.uc.mem_map(ptr-G,2*G+((size+G-1)&-G))
    g.uc.mem_write(ptr-G,GUARD+b'\x5a'*size+GUARD)

def check(g,ptr,n):
    assert g.uc.mem_read(ptr-G,G)==GUARD and g.uc.mem_read(ptr+n,G)==GUARD

class Chain(Decode):
    count=12
    def before_complete(self):
        ptr,n=self.dest[2:]
        reserve(self,ptr,n)
        self.reference=(OUT/'first.uyvy').read_bytes()
        assert len(self.reference)==n==7*YUV
        self.uc.mem_write(ptr,self.reference)

    def after_decode(self):
        check(self,START[WRITE],7*YUV)
        assert self.val(REF)==1 and not self.val(PLAY+44)
        self.records=[]
        self.opcode=7
        self.handle=self.encode
        for i in range(self.count):
            self.i=i
            self.src=0x46000000+0x100000*i
            self.dst=0x48000000+0x100000*i
            self.kind=(i%3 if self.table==-1 else self.table)
            self.strip=self.reference[(i%7)*YUV:(i%7+1)*YUV]
            reserve(self,self.src&~0x40000000,YUV)
            reserve(self,self.dst&~0x40000000,self.cap)
            self.uc.mem_write(self.src&~0x40000000,self.strip)
            token=self.call34(LOCK)
            assert token==PLAY+32 and self.val(token)==1
            self.write(USER,1,self.src,5184,0,0,5184,8,1,1,8,8,self.dst,self.cap,self.kind,2,LENGTH)
            self.write(LENGTH,PENDING)
            self.msg=self.call34(0xff23b6f0,token,USER,NOTICE,USER)
            self.call34(UNLOCK,token)
            assert self.read(self.msg+4,4)==(7,0,NOTICE,USER)
            self.call34(WORKER)
            assert self.completed==[0]*(i+2) and not self.mutex
            assert self.val(LENGTH)==self.mock_n
            assert self.msg in self.alloc
            self.call34(DISPOSE,self.msg)
            self.dispatch()
            assert not self.val(PLAY+8) and not self.val(PLAY+32)
            assert not self.cbr and not self.bindings and not self.busy34()
            assert not self.alloc and not self.pending
            assert self.val(REF)==1 and not self.val(PLAY+44)
            self.records.append(dict(i=i,kind=self.kind,src=self.src,dst=self.dst,
                                     simu_len=self.val(LENGTH),dma=self.seen[-2:]))
        for row in self.records:
            check(self,row['src']&~0x40000000,YUV)
            check(self,row['dst']&~0x40000000,self.cap)
        check(self,START[WRITE],7*YUV)
        assert self.uc.mem_read(START[WRITE],7*YUV)==self.reference
        assert self.opcodes==[18,1,9]+[7,9]*self.count

    def event(self):
        if self.opcode!=7 or self.waiting:return super().event()
        assert self.mutex
        assert self.seen[-2:]==[(WRITE,0,self.dst&~0x40000000,self.cap),
                                (READ,0x50000,self.src&~0x40000000,YUV)],self.seen
        assert self.val(JP+128)==(5184|(8<<16))
        for ch,n in [(READ,YUV),(WRITE,self.cap)]:
            geom=self.dma[self.hw[ch]+12]
            assert dma_count(geom)==n
            p=0
            for l,r in sorted(spans(geom,0)):
                assert p==l<r<=n
                p=r
            assert p==n
        assert self.uc.mem_read(self.src&~0x40000000,YUV)==self.strip
        assert self.channel(READ,1)==1
        self.mock_n=20000+13*self.i+self.kind
        self.write(JP+0x44,0x400)
        self.write(JP+0x20,0,0xa0000000|self.mock_n)
        self.invoke(JP_IRQ)
        assert self.channel(WRITE,1)==1
        return 0 if self.event_mask&self.mask else 9

    def chain(self,kind,chunk=114688,early=False,cap=CAP,capacity=0):
        self.cap=cap
        self.table=kind
        result=self.test((OUT/'first.jpg').read_bytes(),(5184,56),chunk=chunk,early=early,capacity=capacity)
        assert self.shutdowns==1 and len(self.records)==12
        result.update(cap=cap,records=self.records,shutdowns=self.shutdowns,ref=self.val(REF),suspend=self.val(PLAY+44))
        return result

if __name__=='__main__':
    for kind in (map(int,sys.argv[1:]) if len(sys.argv)>1 else (-1,0,1,2)):
        print(json.dumps(Chain().chain(kind)),flush=True)
