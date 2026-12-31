#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Join production trial.inc to the original 700D.115 ARM ImagePlay driver in RAM.
Synthetic environment only. No camera access, real DMA, or elapsed-time estimates.
"""
import sys
import json
import subprocess
from roundtrip import (Roundtrip,ROOT,PLAY,LOCK,WORKER,DISPOSE,SUITE,JP,JP_IRQ,R,READ,
                       WRITE,Blocked,Trial,synthetic,G,GUARD,spans,dma_count)
from unicorn.arm_const import UC_ARM_REG_CPSR
from fixture import SP,LR,PC,RET
from hashlib import sha256

BUILD=ROOT/'private/organization/s38-tests/decode'
AREA=0x41000000
SRC=AREA+G
OUT_Y=SRC+5*G
IN_Y=OUT_Y+38400+G
DST=IN_Y+38400+G
CAP=262144
SIZE=DST+CAP+G-AREA
MASK=~0x40000000

class Linked(Roundtrip):
    build=BUILD
    words=24
    def trace(self,u,pc,sz,data):
        if 0x200000<=pc<0x210000:
            if pc==self.sym['j38_notify']:
                assert self.mutex and self.val(self.msg+4)==0
                assert u.reg_read(R)==self.sym['j38_e']+(0 if self.opcode==1 else 12)
                self.completed.append(u.reg_read(R+1))
            return
        if pc==0x220000:return self.ret(self.clock)
        a,b,c,d=(u.reg_read(R+i) for i in range(4))
        if pc==0x220004:
            self.stop='yield'
            return u.emu_stop()
        if pc==0x220008:
            assert a==SIZE+255
            return self.ret(AREA)
        if pc in (0x22000c,0x220010):
            if pc==0x22000c:blob=bytes(u.mem_read(b,c))
            else:blob=bytes([b&255])*c
            u.mem_write(a,blob)
            return self.ret(a)
        if pc==0x8b7c:
            assert (a,b,c)==(SRC,16384,0)
        if any(lo<=pc<hi for lo,hi in [(0x8b7c,0x8c08),(0x835c,0x83c0),
                  (0x8f28,0x8fa0),(0x8900,0x8970),(0x88d0,0x8900),(0x96c4,0x9750)]):
            return
        if pc==0xff0c82e8:
            assert a in (24,40)
            return self.ret(SUITE if a==24 else SUITE+64)
        if pc in (0xff23b660,0xff23b6f0):
            self.opcode=1 if pc==0xff23b660 else 7
            self.handle=self.decode if self.opcode==1 else self.encode
            assert a==PLAY+32 and self.val(a)==1
            assert c==self.sym['j38_notify']
            self.user=b
            expected=(SUITE,1793,160,120,1,OUT_Y,160,0,0,160,120,1,1,1,1,1,1) if self.opcode==1 else (
                        1,IN_Y,160,0,0,160,120,1,1,8,8,DST,CAP,0,2,self.sym['j38_len'])
            assert self.read(b,len(expected))==expected
            self.requests.append(self.opcode)
        if pc==0x1c190 and self.opcode in (1,7) and b==self.user:
            assert c==(68 if self.opcode==1 else 64) and a-20 in self.alloc
            self.msg=a-20
            u.mem_write(a,bytes(u.mem_read(b,c)))
            return self.ret(a)
        if pc==DISPOSE:
            assert self.completed and not self.mutex and a==self.msg
            self.reaps+=1
        return super().trace(u,pc,sz,data)

    def check_geometry(self,ch,base,n):
        assert self.reg[self.hw[ch]+8]==base&MASK
        words=self.dma[self.hw[ch]+12]
        assert dma_count(words)==n
        last=0
        for left,right in sorted(spans(words,0)):
            assert left==last<right<=n
            last=right
        assert last==n

    def ready(self):
        return True

    def submit(self):
        self.requests=[]
        self.user=None
        self.reaps=0
        self.clock=0
        self.checked=[]
        self.digest=None
        if self.fault=="token":self.call34(LOCK)
        if self.fault=="active":self.write(PLAY+8,8)
        u=self.uc
        u.mem_map(0x200000,0x60000)
        u.mem_write(0x200000,(self.build/'trial.bin').read_bytes())
        self.sym={name:int(p,16) for p,kind,name in (line.split() for line in (self.build/'trial.nm').read_text().splitlines())}
        u.mem_map(AREA,0x60000)
        u.reg_write(SP,0x260000)
        u.reg_write(LR,RET)
        pc=self.sym['drive']
        for _ in range(300):
            self.stop=''
            u.emu_start(pc,RET,count=5000000)
            if u.reg_read(PC)==RET:break
            assert self.stop=='yield',(hex(u.reg_read(PC)),self.stop)
            ms=u.reg_read(R)
            self.clock+=1000*ms
            if self.pending and self.ready():
                ctx=u.context_save()
                if self.fault=='race' and self.requests and not self.completed:self.call34(0xff23bcdc)
                if self.fault=='encode_race' and self.requests==[1,7] and len(self.completed)==1:
                    self.call34(0xff23bcdc)
                try:self.call34(WORKER)
                except Blocked:self.stuck=True
                u.context_restore(ctx)
            self.ret()
            pc=u.reg_read(PC)|((u.reg_read(UC_ARM_REG_CPSR)>>5)&1)
        else:raise RuntimeError('guest execution budget')
        assert u.reg_read(R)!=0
        self.fields=self.read(u.reg_read(R),self.words)
        assert self.fields==self.read(self.sym['j38'],self.words)
        assert self.fields[:2]==(0x38334a49,77)
        if not self.fields[3]:
            assert u.mem_read(0x230000,38400)==u.mem_read(OUT_Y,38400)
            assert u.mem_read(0x240000,self.fields[14])==u.mem_read(DST,self.fields[14])
        assert self.fields[15]==1 and self.fields[23]==len(self.requests)
        if self.requests:
            assert self.uc.mem_read(SRC,4*G)==self.uc.mem_read(self.sym['chart38'],1793)+bytes(4*G-1793)
            if self.fault!='guard':
                for p in (AREA,SRC+4*G,OUT_Y+38400,IN_Y+38400,DST+CAP):
                    assert u.mem_read(p,G)==GUARD
        if not self.stuck:
            assert not self.alloc and not self.pending and not self.bindings and not self.cbr

    def event(self):
        if self.waiting:return Trial.event(self)
        assert self.mutex
        if self.opcode==1:
            if len(self.deadlines)==1:
                assert self.val(SUITE+4)==4*G and self.val(SUITE+8)==1
                assert self.val(SUITE+64+24)==SRC
                assert self.val(JP+36)==1793
                assert self.seen==[(READ,0x50000,SRC&MASK,4*G)]
                self.check_geometry(READ,SRC,16384)
                assert self.channel(READ,1)==1
                self.write(JP,0x300)
                self.write(JP+0x44,0x200)
                self.write(JP+0x80,160|(120<<16),0x308,0,0x21)
            else:
                assert self.seen[-1]==(WRITE,0,OUT_Y&MASK,38400)
                self.check_geometry(WRITE,OUT_Y,38400)
                src=bytes(self.uc.mem_read(SRC,4*G))
                pixels=synthetic(src)
                self.uc.mem_write(OUT_Y,pixels)
                if self.fault=='guard':self.uc.mem_write(OUT_Y+38400,b'\0')
                if self.fault=='color':self.uc.mem_write(OUT_Y+38399,b'\0')
                if self.fault!='missing_write':assert self.channel(WRITE,1)==1
                self.write(JP+0x44,0x400)
            self.invoke(JP_IRQ)
        else:
            assert self.seen[-2:]==[(WRITE,0,DST&MASK,CAP),(READ,0x50000,IN_Y&MASK,38400)]
            self.check_geometry(WRITE,DST,CAP)
            self.check_geometry(READ,IN_Y,38400)
            if self.fault!='lost_input':assert self.channel(READ,1)==1
            before=bytes(self.uc.mem_read(OUT_Y,38400))
            after=bytes(self.uc.mem_read(IN_Y,38400))
            assert after==bytes((x+(-5,8,5,8)[i%4])%256 for i,x in enumerate(before))
            blob=subprocess.run([self.build/'reference'],input=after,capture_output=True,check=True,timeout=5).stdout
            assert len(blob)<CAP and synthetic(blob)==after
            self.digest=sha256(after).hexdigest()
            self.uc.mem_write(DST,blob)
            if self.fault=='eoi':self.uc.mem_write(DST+len(blob)-1,b'\0')
            self.write(JP+0x44,0x400)
            self.write(JP+0x20,0,0xa0000000|len(blob))
            self.invoke(JP_IRQ)
            if self.fault!='lost_output':assert self.channel(WRITE,1)==1
        return 0 if self.event_mask&self.mask else 9

    def run(self,case):
        self.opcode=1
        self.scenario(case,size=1793)
        return dict(case=case,fields=self.fields,requests=self.requests,returns=self.completed,
                    graded_sha256=self.digest,reaps=self.reaps,events=self.events,dma=self.seen,waiting=self.stuck)
if __name__=='__main__':
    for case in sys.argv[1:]:
        print(json.dumps(Linked().run(case)))
