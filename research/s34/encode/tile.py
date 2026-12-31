#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline only. No device access, ROM patches, transport, or executable exports."""
from pathlib import Path
from contextlib import contextmanager
import sys
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'research/s33/driver'))
sys.path.insert(0,str(ROOT/'research/s32/encoder'))
from dcf import DcfTrial
import fixture as F
from fixture import BASE, JP, R, SP, INIT, IMAGE, OUTPUT, dma_count, word
sys.path.insert(0,str(ROOT/'research/s32/encoder'))
from verify import mapped, frame, check_cleanup
from reference import W, H, N
RES,QBUF=0x97000,0x98000
CAP=131072

def profile():
    ref=frame('post')
    return ref.q[1:65]+ref.q[66:],ref.ht

def routing():
    # Match the two JPEG ports shared with DCF but retain the rest of
    # Direct Print's pipeline. Verify resource names from local descriptions.
    d=DcfTrial().run()
    old=d.read(word(0x3c5d98)-900,25)
    new=d.read(*d.t[:2])
    assert d.t[18:22]==(28,4,0x20000000,3) and d.t[30:34]==(22,0,0x20000000,5)
    assert old[-4:]==(0x30003,0x20005,0x10007,9) and new[:4]==(0x1000a,13,0x30003,0x20005)
    alt=old[:-2]+new[:2]
    assert len(set(alt))==len(alt)
    return alt

@contextmanager
def ports(r,w):
    previous=F.READ,F.WRITE
    try:
        F.READ,F.WRITE=r,w
        yield
    finally:F.READ,F.WRITE=previous

class Denied(RuntimeError): pass

class Tile(F.Host):
    def __init__(self):
        self.alt=routing()
        self.quant,self.ht=profile()
        super().__init__()
        self.uc.mem_map(word(0x48141c),4096,F.UC_PROT_READ|F.UC_PROT_WRITE)
        self.uc.mem_map(0xc0f26000,4096,F.UC_PROT_READ|F.UC_PROT_WRITE)

    def run(self,*,route=True,custom=True,width=W,pitch=None,x=0,cap=CAP,case='normal',count=11244):
        self.route,self.custom,self.count=route,custom,count
        self.r,self.w=(28,22) if route else (25,18)
        self.uc.mem_write(word(0x48141c),bytes(4096))
        self.uc.mem_write(0xc0f26000,bytes(4096))
        self.starts=[]
        self.regs=[]
        self.lock_ok=False
        self.scaler=[]
        self.bound=0
        self.created=None
        self.selected=None
        with ports(self.r,self.w):
            return self.trial(width,H,cap,case=case,pitch=pitch,x=x)

    def enter(self,pc,*args,irq=False):
        if pc==BASE+0x406a54:
            self.uc.mem_write(QBUF,self.quant)
            if self.route:
                self.write(RES,*self.alt)
                self.write(INIT,RES)
        return super().enter(pc,*args,irq=irq)

    def event(self):
        if self.case=='normal':
            self.n=self.count
            for name in ('Rcomplete','JP','Wcomplete'):self.signal(name)
            return 0
        return super().event()

    def trace(self,u,pc,sz,ctx):
        a=pc-BASE
        if pc==0x11798:
            ch=u.reg_read(R)
            self.actions.append('start'+str(ch))
            self.starts.append((ch,u.reg_read(R+1)))
            if ch==self.r:self.capture()
        if pc==0x11480:
            assert u.reg_read(R)==self.w and u.reg_read(R+2)==u.reg_read(R+3)==0
            self.write_to=u.reg_read(R+1)
        if 0x1177c<=pc<0x118e4 or 0x1134c<=pc<0x1152c or 0x2c2aa0<=a<0x2c2b0c:
            return
        if a==0x2c7064:
            self.lock_ok=self.case!='lock_error'
        if a==0x2c6b9c:
            self.created=self.read(u.reg_read(R),u.reg_read(R+1))
            if self.route: assert self.created==self.alt
        if a==0x579754:
            # Model substituting the table pointer at the selector boundary.
            # This is an explicit synthetic adapter, not a public ROM option.
            self.selected=u.reg_read(R+1)
            if self.custom:u.reg_write(R+1,QBUF)
        if a==0x2c34cc:
            assert u.reg_read(R+3)==(QBUF if self.custom else self.selected)
            self.bound+=1
        if a==0x4072b4:
            self.scaler.append(tuple(u.reg_read(R+i) for i in range(4))+self.read(u.reg_read(SP),2))
        if (0x5f0468<=a<0x5f1b78 or 0x5f2310<=a<0x5f24c8 or
            0x4072b4<=a<0x4073a4 or 0x480a58<=a<0x480d90 or 0x480e20<=a<0x481410):
            return
        if a==0x2c2b0c and u.reg_read(R+2)!=8:
            addr,ptr,n=(u.reg_read(R+i) for i in range(3))
            assert 1<=n<=32 and 0xc0f00000<=addr<0xc0f80000
            for i,v in enumerate(self.read(ptr,n)):
                self.regs.append((addr+4*i,v))
            return self.ret()
        if a==0x2c29e8:
            self.regs.append((u.reg_read(R),u.reg_read(R+1)))
        return super().trace(u,pc,sz,ctx)

    def capture(self):
        assert len(self.cbr)==6
        for ch in (self.r,self.w):
            assert len({self.cbr[ch,i] for i in range(3)})==1
        assert self.routes[-2:]==[(self.w,5),(self.r,3)]
        assert self.write_to==OUTPUT
        assert self.actions[-2:]==['start'+str(self.w),'start'+str(self.r)]
        def channel(n):return self.val(self.edmac+4*(n>>4))+((n&15)<<8)
        src=self.address[channel(self.r)+8]
        rd,wr=[self.dma[channel(ch)+12] for ch in (self.r,self.w)]
        jp=self.val(JP+128)
        assert self.val(JP)==1 and self.val(JP+64)==0x600
        assert self.jp_reset==2*len(self.attempts)+2
        assert self.val(JP+8)&0xffffff==0x20001
        assert self.val(JP+140)==0x111121
        q=self.table(512,128)
        ht=b''.join(bytes([k])+self.table(addr,n) for k,addr,n in
                    [(0,1024,28),(1,1088,28),(16,1280,178),(17,1536,178)])
        assert ht==self.ht
        self.attempts.append(dict(width=jp&65535,height=jp>>16,
            offset=src-(IMAGE&~0x40000000),read=dma_count(rd),write=dma_count(wr),
            scale=self.val(JP+8)>>24,dqt_diff=sum(x!=y for x,y in zip(q,self.quant))))
        self.packets.append((rd,wr))

