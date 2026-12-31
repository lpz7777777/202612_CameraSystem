#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Standalone 700D.115 ARM ImagePlay decode, including real chunk walks.
No camera, wire protocol, real peripheral, or timing estimates used here.
"""
from pathlib import Path
import sys,json,hashlib
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'private/organization/s39-tests/decode'
sys.path.insert(0,str(ROOT/'research/s38/decode'))
from power import Power,REF
from roundtrip import (READ,WRITE,JP,JP_IRQ,R,START,G,GUARD,SUITE,PLAY,WORKER,USER,
                       LOCK,UNLOCK,NOTICE,OUTPUT,DISPOSE,Trial,spans,dma_count)
from fixture import IMAGE
from guest import SLOTS36
from decode import P

class Decode(Power):
    def trace(self,u,pc,sz,data):
        if any(lo<=pc<hi for lo,hi in [(0x8b7c,0x8c08),(0x835c,0x83c0),
                  (0x8f28,0x8fa0),(0x8900,0x8970),(0x88a0,0x8900),(0x96c4,0x9750),
                  (0x8e58,0x8f28),(0xff5f34bc,0xff5f34fc)]):
            return
        if pc==0xff0c82e8:
            n=u.reg_read(R)
            assert n in (24,40)
            self.allocs+=64
            assert self.allocs<SUITE+4096
            return self.ret(self.allocs-64)
        return super().trace(u,pc,sz,data)

    def suite(self):
        self.allocs=SUITE
        self.source=[]
        pos=0
        # Intentionally non-contiguous address ranges with separate guards.
        while pos<self.length:
            n=min(self.chunk,self.length-pos)
            cap=self.capacity39 or ((n+G-1)&-G)
            assert cap>=n and cap%G==0
            addr=(IMAGE&~0x40000000)+len(self.source)*(self.chunk+2*G)
            assert addr+cap+G<START[WRITE]-G
            self.uc.mem_map(addr-G,cap+2*G)
            self.uc.mem_write(addr-G,GUARD+self.source_jpg[pos:pos+n]+bytes(cap-n)+GUARD)
            part=self.call34(0x835c if pos else 0x8b7c,addr|0x40000000,cap,0)
            if pos:self.call34(0x8e58,SUITE,part)
            else:assert part==SUITE
            self.source.append((addr,cap))
            pos+=n
        assert self.read(SUITE+4,2)==(sum(n for _,n in self.source),len(self.source))

    def submit(self):
        self.open()
        self.dispatch()
        self.suite()
        self.msg_token=self.call34(LOCK)
        assert self.msg_token==PLAY+32
        self.write(USER,SUITE,self.length,*self.hints,1,OUTPUT,self.pitch,0,0,*self.hints,1,1,*self.scale)
        self.msg=self.call34(0xff23b660,self.msg_token,USER,NOTICE,USER)
        self.call34(UNLOCK,self.msg_token)
        self.call34(WORKER)
        assert self.completed==[0] and not self.mutex
        self.call34(DISPOSE,self.msg)
        self.dispatch()
        assert not self.busy34() and not self.pending and not self.alloc and not self.bindings
        assert self.opcodes==[18,1,9]
        self.after_decode()
        self.close()
        assert self.shutdowns==1
        assert (self.val(REF),self.val(PLAY+44))==(0,65536)

    def after_decode(self):
        pass

    def before_complete(self):
        pass

    def consume(self):
        i=len(self.reads)
        addr,n=self.source[i]
        ch,mode,actual,total=[s for s in self.seen if s[0]==READ][-1]
        assert (ch,actual,total)==(READ,addr,n),self.seen
        geom=self.dma[self.hw[ch]+12]
        p=0
        for l,r in spans(geom,0):
            assert l==p<r<=n
            p=r
        assert p==n
        self.reads.append(bytes(self.uc.mem_read(addr,n)))
        assert bytes(self.uc.mem_read(addr-G,G))==GUARD and bytes(self.uc.mem_read(addr+n,G))==GUARD
        assert self.channel(READ,1,clear=i+1==len(self.source))==1

    def event(self):
        if self.waiting:return Trial.event(self)
        assert self.mutex and self.val(JP+36)==self.length
        if len(self.deadlines)==1:
            if self.early:
                while len(self.reads)<len(self.source):self.consume()
            self.write(JP,0x300)
            self.write(JP+0x44,0x200)
            self.write(JP+0x80,self.w|(self.h<<16),0x308,0,0x21)
            self.invoke(JP_IRQ)
        else:
            assert self.seen[-1][0]==WRITE
            self.dest=self.seen[-1]
            assert self.dest[2]==START[WRITE]
            t=self.dma[self.hw[WRITE]+12]
            assert dma_count(t)==self.dest[3]
            stride=2*self.pitch
            rows={}
            for left,right in spans(t,0):
                row=left//stride
                assert left==rows.get(row,row*stride)<right<=(row+1)*stride
                rows[row]=right
            assert len(rows)==max(rows)+1
            widths={v-k*stride for k,v in rows.items()}
            assert len(widths)==1
            self.geometry_out=[widths.pop()//2,len(rows)]
            assert self.dest[3]==self.geometry_out[0]*self.geometry_out[1]*2
            while len(self.reads)<len(self.source):self.consume()
            stream=b''.join(self.reads)
            assert stream[:self.length]==self.source_jpg and not any(stream[self.length:])
            self.before_complete()
            assert self.channel(WRITE,1)==1
            self.write(JP+0x44,0x400)
            self.invoke(JP_IRQ)
        return 0 if self.event_mask&self.mask else 9

    def test(self,src,shape,chunk=524288,hints=None,scale=(1,1,1,1),early=True,pitch=None,capacity=0):
        self.capacity39=capacity
        if capacity:assert capacity>=len(src)
        self.opcode=1
        self.source_jpg=src
        self.chunk=chunk
        self.w,self.h=shape
        self.pitch=pitch or self.w
        self.hints=hints or shape
        self.scale=scale
        self.early=early
        self.reads=[]
        self.scenario('normal',size=len(src))
        assert len(self.reads)==len(self.source) and self.completed==[0]*(1+getattr(self,"count",0))
        return dict(shape=shape,n=len(src),chunk=chunk,hints=self.hints,scale=scale,header_late=early,
                    chunks=len(self.source),R25=sum(n for addr,n in self.source),W18=self.dest[3],
                    output=self.geometry_out,pitch=self.pitch,routes=self.routes,
                    dispatch=self.opcodes,callback=self.completed,events=self.events)
if __name__=='__main__':
    p=sorted((ROOT/'private/studio-link/samples').glob('*/source.JPG'))[-1]
    print(json.dumps(Decode().test(p.read_bytes(),(5184,3456))))
