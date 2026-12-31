#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""EOS 700D.115 YuvToDcf control flow. Isolated guest, no hardware or image I/O.
Only allow selected code in a hashed local image. No device I/O, tasks, physical DMA,
camera addresses or data in the report. DMA buffers are intentionally unmapped.
"""
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/'research/s32/divread'))
from decode import Decoder, BASE, SUITE, STUB
from fixture import (Host, JP, JP_RAM, IMAGE, OUTPUT, RAM, R,
                     start, end, word, dma_count, PENDING)
from unicorn import UC_PROT_READ, UC_PROT_WRITE

CTX = word(0x423cd4)
CFG = 0x93000
RESULT = 0x94000
LOCK = 0x1001
FLAG = 0x1002
READ, WRITE = 28,22
TRIALS = (0,1,2,4,5,6,15,16)
# 700D.115 JPEG control and MemorySuite code, with no lower-level driver access.
RUN = [(BASE+lo,BASE+hi) for lo,hi in (
    (0x35b8ac,0x35bcf8),(0x35c008,0x35c034),
    (0x4239f8,0x423ad8),(0x423b28,0x423b88),(0x423c78,0x423cd4),
    (0x423dd4,0x424030),(0x4240a4,0x4242cc),(0x4243e0,0x424790),
    (0x42488c,0x424a9c),(0x2c3880,0x2c39a8),(0x2c55a4,0x2c55e8),
    (0x5f32a0,0x5f34fc),(0x5f35c8,0x5f3914),(0x5f397c,0x5f3b0c),
    (0x5f3c0c,0x5f3c70))]

class DcfTrial(Decoder):
    def __init__(self):
        super().__init__()
        # Timeout diagnostic reads a status pair. It sees only mock zeros.
        self.uc.mem_map(word(0x424b60),4096,UC_PROT_READ|UC_PROT_WRITE)

    def reset(self,case,blocks):
        self.uc.mem_write(start,RAM)
        self.uc.mem_write(end,bytes(0xa1000-end))
        self.uc.mem_write(JP,bytes(4096))
        self.actions=[]
        self.address={}
        self.routes=[]
        self.cbr={}
        self.attempts=[]
        self.event_mask=0
        self.callbacks=[]
        self.deadlines=[]
        self.jp_reset=0
        self.irq=None
        self.sizes=blocks
        self.chunks=[SUITE+64*(i+1) for i in range(len(blocks))]
        self.seen=[]
        self.scripts=[]
        self.case=case
        self.events=[]
        self.resets=[]
        self.cleanup_waits=[]
        self.assertion=None
        self.enter(BASE+0x5f3638)
        self.enter(BASE+0x4239fc)
        self.write(RESULT,PENDING)

    def run(self,case='normal',size=0,variant=0,blocks=(131072,)):
        assert size in TRIALS and variant in (0,1,2,7)
        self.reset(case,blocks)
        self.enter(BASE+0x35b8ac,0,CFG,size,variant)
        self.t=self.read(CFG,42)
        assert self.t[14:17]==(0x00a0ffff,120,0)
        self.write(CFG+68,8)
        self.write(CFG+88,IMAGE)
        self.write(CFG+136,SUITE)
        self.enter(BASE+0x423b28,CFG)
        token=self.uc.reg_read(R)
        assert token==(0 if case=='missing' else LOCK)
        self.enter(BASE+0x42492c,token,CFG,RESULT)
        assert self.stop=='' and self.assertion is None
        self.code=self.uc.reg_read(R)
        self.result=self.val(RESULT)
        return self

    def event(self):
        assert len(self.deadlines)<4
        self.n=sum(self.sizes)//4
        seq=['R','JP','P']
        if self.case=='timeout':seq=[]
        if self.case=='error':seq=['E']
        if self.case=='abort':seq=['A']
        if self.case=='input_abort':seq=['I']
        if self.case=='only_pop':seq=['P']
        if self.case=='only_jp':seq=['JP']
        if self.case=='split':seq=['JP'] if len(self.deadlines)==1 else ['P']
        if self.case=='mixed':seq=['JP','E','P']
        if self.case=='exact':self.n=sum(self.sizes)
        if self.case=='zero':self.n=0
        if self.case=='over':self.n=sum(self.sizes)+1
        if self.case=='wrap':
            self.n=sum(self.sizes)+4096
            seq=['C']*len(self.sizes)+['JP','P']
        if self.case=='full_after_jp':seq=['JP','C']
        if len(self.deadlines)>1 and self.case!='split':seq=[]
        for name in seq:
            if name in ('JP','E'):
                assert self.irq==BASE+0x2c3008
                assert self.val(JP_RAM+48)==BASE+0x2c2e64
                self.write(JP+0x44,0x400 if name=='JP' else 0x200)
                self.write(JP+0x20,0 if name=='JP' else 3,0xa0000000|self.n)
                self.enter(self.irq,irq=True)
            else:
                ch,idx={'C':(WRITE,0),'P':(WRITE,2),'A':(WRITE,1),
                        'R':(READ,0),'I':(READ,1)}[name]
                self.enter(self.cbr[ch,idx],ch,irq=True)
            self.events.append([name,self.event_mask])
        return 0 if self.event_mask else 9

    def trace(self,u,pc,sz,_):
        if any(lo<=pc<hi for lo,hi in RUN):return
        a,b,c,d=(u.reg_read(R+i) for i in range(4))
        if pc==BASE+0x1210c0:
            # No camera database. Placeholder quality mapping and tables.
            assert 0x30003<=a<=0x30007
            buf=0x98000+0x400*(a-0x30003)
            u.mem_write(buf,bytes([100])*512)
            self.write(b,buf)
            self.write(c,512)
            return self.ret()
        if pc==BASE+0x2c6b9c:
            assert (a,b)==self.read(CFG,2)
            assert self.read(a,4)==(0x1000a,13,0x30003,0x20005)
            self.actions.append('resource')
            return self.ret(0 if self.case=='missing' else LOCK)
        if pc in (BASE+0x2c7064,BASE+0x2c7208):
            assert a==LOCK
            what='lock' if pc==BASE+0x2c7064 else 'unlock'
            self.actions.append(what)
            return self.ret(1 if self.case==what+'_failure' else 0)
        if pc==0x12ea8:
            self.actions.append('create')
            return self.ret(FLAG)
        if pc==0x12ef4:
            assert a==FLAG
            self.actions.append('destroy')
            return self.ret()
        if pc==0x12fd8:
            assert a==FLAG and b==7
            self.deadlines.append(c)
            self.stop='wait'
            return u.emu_stop()
        if pc==0x131d0:
            assert a==FLAG
            self.write(b,self.event_mask)
            return self.ret()
        if pc==BASE+0x2c2d00:
            assert a in self.t[2:9]
            # Static parameter data only. No register script executed.
            items={}
            for n in range(512):
                address,v=self.read(a+8*n,2)
                if address==0xffffffff:break
                items[address]=v
            else:raise AssertionError('missing table sentinel')
            self.scripts.append(items)
            return self.ret(n)
        if pc==0x1177c:return self.ret(0)
        if pc==0x6178:return self.ret(0x1020)
        if pc==0x6220:return self.ret()
        if pc==0x62d8 and a==0x1020:
            self.cleanup_waits.append(b)
            return self.ret(9 if self.case=='cleanup_timeout' else 0)
        if pc==0x8f28:
            assert a==SUITE
            return self.ret(self.chunks[0])
        if pc==0x96c4:
            assert a==SUITE and b in self.chunks
            i=self.chunks.index(b)
            return self.ret(0 if i+1==len(self.chunks) else self.chunks[i+1])
        if pc==0x88d0:return self.ret(self.sizes[self.chunks.index(a)])
        if pc==0x8900:return self.ret(OUTPUT+0x100000*self.chunks.index(a))
        if pc in (0x11480,0x1134c):
            if b==0 and c==0:self.resets.append(a)
            if a==READ:assert b in (0,IMAGE) and not c
            else:
                assert a==WRITE
                if c:
                    packet=self.pack_info(c)
                    i=(b-OUTPUT)//0x100000
                    assert 0<=i<len(self.chunks)
                    assert dma_count(packet)==self.sizes[i]
                    self.seen.append(i)
            return self.ret()
        if pc==0x11798:
            self.actions.append('start'+str(a))
            return self.ret()
        if pc==0x1c45c:
            assert b==44
            u.mem_write(a,bytes(b))
            return self.ret(a)
        if pc in STUB:return self.ret()
        return Host.trace(self,u,pc,sz,_)

if __name__=='__main__':
    h=DcfTrial().run()
    print(h.actions,h.deadlines,h.routes,h.events,h.seen,h.code,h.result,h.cbr)
