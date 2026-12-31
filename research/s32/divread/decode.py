#!/usr/bin/env python3
"""Run isolated 700D JPEG decode control code with synthetic JP header fields.
No actual image decoding, no external processes, no contact with any devices.
"""
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'encoder'))
from fixture import Host, BASE, JP, JP_RAM, IMAGE, OUTPUT, RET, INIT, MESSAGE, READ, WRITE, SP, R, LR, PC, RAM, start, end, word, dma_count

DEC=word(0x40021c)
P=word(0x239678)
SUITE=0x97000
ON_DATA=0xa0010
RUN=[(BASE+a,BASE+b) for a,b in [
    (0x239510,0x239644),(0x239358,0x239368),(0x2397fc,0x239808),
    (0x3fffd8,0x4001f8),(0x400280,0x400498),(0x4005e0,0x4006dc),
    (0x400ac8,0x400d24),(0x400e74,0x401178),(0x40124c,0x401278),
    (0x4013e8,0x401464),(0x4014cc,0x4016b8),(0x401758,0x4017b0),
    (0x2c2f20,0x2c2fc0),(0x2c3144,0x2c3178),(0x2c3668,0x2c36c4),
    (0x2c37a8,0x2c3858),(0x2c38b0,0x2c38ec),(0x2c55e8,0x2c56a0),
    (0x579688,0x579724),(0x5f0500,0x5f2400),
    (0x5f32b0,0x5f34bc),(0x5f3690,0x5f37ec),(0x5f3c50,0x5f3c70),
    (0x5f397c,0x5f39d4),(0x5f3a18,0x5f3a70),(0x5f3ab4,0x5f3b0c)]]
STUB={BASE+x for x in (0x5f266c,0x5f2724,0x5f27c4,0x5f26cc,0x5f27a4,0x5f2808,0x5f268c,0x480c70)}

class Decoder(Host):
    def pack(self,n):
        addr=SUITE+0x200
        self.enter(BASE+0x5f32b0,addr,n)
        return self.uc.reg_read(R),self.pack_info(addr)
    def pack_info(self,addr):
        t=self.read(addr,11)
        return (t[9]|t[10]<<16,t[6]|t[8]<<16,t[5]|t[7]<<16,t[1],t[3],t[0],t[2],t[4])
    def request(self,w=1728,h=8,size=7280,first=None,pitch=None,x=0,y=0,scale=(1,1,1,1),align=4096):
        self.uc.mem_write(start,RAM)
        self.uc.mem_write(end,bytes(0xa1000-end))
        self.uc.mem_write(JP,bytes(4096))
        self.actions=[]
        self.dma={}
        self.address={}
        self.event_mask=0
        self.code=None
        self.cbr={}
        self.attempts=[]
        self.notices=[]
        self.routes=[]
        self.case='normal'
        self.deadlines=[]
        self.callbacks=[]
        self.assertion=None
        self.irq=None
        self.jp_reset=0
        self.reader={}
        self.scales=[]
        self.info=[]
        self.width=w
        self.height=h
        self.first=first
        assert align in (32,64,4096)
        assert first is None or 0<first<=size
        self.capacity=((first or size)+align-1)&-align
        self.rd=None
        self.write(INIT,word(0x3c5d94),33,word(0x3c5d98),22,14,READ,WRITE,0,5,0)
        self.enter(BASE+0x400044,INIT)
        assert self.read(DEC+128,2)==(READ,WRITE)
        # Synthetic ImagePlayDriver payload. Only the normal path is known
        # to use message 1. DivRead is called independently with same geometry.
        self.write(MESSAGE,0,1,1,0,0, SUITE,size,w,h,1,OUTPUT,pitch or w,x,y,w,h,1,1,*scale)
        self.enter(BASE+0x239510,MESSAGE)
        if self.first is not None:
            self.enter(BASE+0x401694,ON_DATA,0)
            self.enter(BASE+0x401610,self.first)
        assert self.val(DEC+24)==P
        assert self.val(P)==1 and self.read(P+20,4)==(SUITE,size,w,h)
        assert self.read(P+36,5)==(1,OUTPUT,pitch or w,x,y)
        assert self.read(P+56,6)==(1,1,*scale)
        assert self.val(JP)==1 and self.val(JP+36)==size and self.irq==BASE+0x2c3008
        assert self.val(JP_RAM+48)==BASE+0x2c2f20
        assert self.routes==[(READ,5)]
        assert self.rd and dma_count(self.rd)==self.capacity
        if first is not None:
            assert self.val(DEC+108)==size-first
        return self
    def header(self,sample=0x21):
        # Mock the JPEG unit's header-ready interrupt; the ARM side executes
        # its original handler and decides the sampling and dimensions.
        self.write(JP,0x300)
        self.write(JP+0x44,0x200)
        self.write(JP+0x80,self.width|(self.height<<16),0x308,0,sample)
        self.enter(self.irq,irq=True)
        assert self.read(P+8,2)==(self.width,self.height)
        assert self.val(DEC+64)==1
        return self
    def output(self):
        assert self.val(P+4)==0
        self.enter(BASE+0x2397fc)
        assert self.routes==[(READ,5),(WRITE,3)]
        assert self.val(JP)==2 and self.val(DEC+20)==1
        addr=self.val(self.edmac+4)+((WRITE&15)<<8)
        self.offset=self.address[addr+8]-(OUTPUT&~0x40000000)
        self.packet=self.dma[addr+12]
        self.bytes=dma_count(self.packet)
        return self
    def trace(self,u,pc,sz,_):
        if pc==BASE+0x239640:
            # Stop before the ordinary call to test DivRead independently.
            if self.first is not None:
                return u.reg_write(PC,RET)
            return
        if pc in (BASE+0x239644,BASE+0x239808):
            # The test controls waits and interrupt ordering on the host.
            return u.reg_write(PC,RET)
        if pc==BASE+0x2c3668:
            # Ready after the previous reset.
            self.write(JP,0x01010000)
        if pc==BASE+0x401024:
            a,b,c,d=(u.reg_read(R+i) for i in range(4))
            self.info.append((a,b,c,d,self.val(u.reg_read(SP))))
        if pc==BASE+0x5f3690:
            a,b,c=(u.reg_read(R+i) for i in range(3))
            assert a==READ and b==SUITE and c==0
            self.actions.append('input_suite')
        if pc in (BASE+0x5f397c,BASE+0x5f3ab4,BASE+0x5f3a18):
            assert u.reg_read(R)==READ
            self.reader[pc-BASE]=u.reg_read(R+1)
        if any(lo<=pc<hi for lo,hi in RUN):return
        if pc in STUB:return self.ret()
        a,b,c,d=(u.reg_read(R+i) for i in range(4))
        if pc==0x9fa4:return self.ret(0x618)
        if pc==BASE+0x2c6b9c:
            assert b==33
            return self.ret(0x1337)
        if pc==BASE+0x2c7440:
            assert a==0x1337
            self.actions.append('deferred_lock')
            return self.ret()
        if pc==0x8f28:
            assert a==SUITE
            return self.ret(SUITE+64)
        if pc==0x8900:
            assert a==SUITE+64
            return self.ret(IMAGE)
        if pc==0x88d0:
            assert a==SUITE+64
            return self.ret(self.capacity)
        if pc==0x96c4:
            assert a==SUITE and b==SUITE+64
            return self.ret(0)
        if pc==0x1c45c:
            assert b==44
            u.mem_write(a,bytes(b))
            return self.ret(a)
        if pc==0x1c378:
            assert c in (20,24)
            u.mem_write(a,bytes(u.mem_read(b,c)))
            return self.ret(a)
        if pc==BASE+0x480948:return self.ret()
        if pc==BASE+0x2c2b0c:
            self.dma[a]=self.read(b,c)
            return self.ret()
        if pc==0x11480:
            if a==READ:
                assert b==IMAGE and d==0
                self.rd=self.pack_info(c)
                return self.ret()
            assert a==WRITE and b==c==d==0
            self.actions.append('write_set')
            return self.ret()
        if pc==0x11798:
            if a==READ:
                assert b==5
                self.actions.append('read_start')
                return self.ret()
            assert a==WRITE and b==0
            self.actions.append('write_start')
            return self.ret()
        if pc==ON_DATA:
            self.actions.append('refill')
            return self.ret()
        if pc==0x395c:
            if 0xff400d74<=c<0xff400e73:
                self.scales.append((d,*self.read(u.reg_read(SP),5)))
            return self.ret()
        return super().trace(u,pc,sz,_)
if __name__=='__main__':
    h=Decoder().request().header().output()
    print(h.info,h.scales,h.actions,h.bytes,h.offset,h.packet)

