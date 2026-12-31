#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline EOS 700D.115 ImagePlay: decode and encode in a single ARM guest."""
from pathlib import Path
import sys
import json
import subprocess
from hashlib import sha256

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'research/s37/decode'))
from service import (Service,WORKER,DISPOSE,NOTICE,USER,LOCK,UNLOCK,PLAY,
                     JP,JP_IRQ,SUITE,READ,WRITE,OUTPUT,word,R,Blocked,START,G,GUARD,synthetic)
from guest import INIT,BASE,TRY,FREE
from fixture import ENC,JP_RAM,PENDING,dma_count
from runpy import run_path
spans=run_path(str(ROOT/'research/s32/encoder/verify.py'))['spans']
from full import Trial

LENGTH=USER+100
DEST=0x48000000
CAPACITY=12*1024*1024
ENC_IDS=tuple(word(word(0x3c5d98)-BASE-900+4*i) for i in range(25))

class Roundtrip(Service):
    def trace(self,u,pc,sz,data):
        a,b,c,d=(u.reg_read(R+i) for i in range(4))
        if 0xff23b6f0<=pc<0xff23b708 or 0xff2c7064<=pc<0xff2c7208:
            return
        if self.opcode==7:
            if pc==0x6178 and b==0:
                name=0x900+2*len(self.sem)
                self.sem[name]=0
                return self.ret(name)
            if pc==0x1c378 and c==56:
                u.mem_write(a,bytes(u.mem_read(b,c)))
                return self.ret(a)
            if pc==0x1c190:
                assert c==64 and b==USER and a-20 in self.alloc
                u.mem_write(a,bytes(u.mem_read(b,c)))
                return self.ret(a)
            if pc in (0x11798,0x1152c,0x115f0):
                assert self.val(self.handle+4)==2 and self.busy34()==sorted(ENC_IDS)
                if pc!=0x11798:self.routes.append((a,b))
                return
        return super().trace(u,pc,sz,data)

    def session(self):
        super().session()
        self.idle=[self.read(PLAY,16)]
        self.decode=self.handle
        table=word(0x3c5d98)
        self.write(INIT,table-900,25,table,22,14,READ,WRITE,0,5,0)
        self.enter(0xff406a54,INIT)
        self.encode=self.val(ENC+40)
        assert self.read(self.val(self.encode+20),25)==ENC_IDS
        self.contexts=[]
        self.stuck=False
        if self.fault=='paused':assert self.val(PLAY+44)!=0
        assert self.read(ENC+56,2)==(READ,WRITE)

    def submit(self):
        w,h=self.w,self.h
        for op in self.requested:
            self.opcode=op
            token=self.call34(LOCK)
            if op==1:
                self.handle=self.decode
                self.write(USER,SUITE,self.length,w,h,1,OUTPUT,w,0,0,w,h,1,1,1,1,1,1)
                producer=0xff23b660
            else:
                self.handle=self.encode
                if self.fault=='encoder_busy':
                    self.contender=self.make([0x10007])
                    assert self.call34(TRY,self.contender)==0
                self.write(USER,1,OUTPUT,w,0,0,w,h,1,1,8,8,DEST,self.limit,self.table,2,LENGTH)
                self.write(LENGTH,PENDING)
                producer=0xff23b6f0
            assert token==PLAY+32 and self.val(token)==1
            self.msg=self.call34(producer,token,USER,NOTICE,USER)
            self.call34(UNLOCK,token)
            assert self.val(token)==0
            assert self.read(self.msg+4,4)==(op,0,NOTICE,USER)
            try:
                self.call34(WORKER)
            except Blocked:
                assert self.mutex
                self.stuck=True
                try:self.call34(DISPOSE,self.msg)
                except Blocked:pass
                assert self.contention and self.msg in self.alloc
                return
            assert not self.mutex and self.msg in self.alloc
            self.call34(DISPOSE,self.msg)
            self.call34(WORKER)
            assert not self.cbr and not self.bindings and not self.busy34()
            assert not self.alloc and not self.pending
            self.idle.append(self.read(PLAY,16))
            assert self.idle[-1][2:12]==self.idle[0][2:12]
    def event(self):
        if self.waiting:return Trial.event(self)
        assert self.mutex
        self.contexts.append(list(map(hex,self.read(JP_RAM+84,4))))
        if self.opcode==1:
            if len(self.deadlines)==1:
                assert self.channel(READ,1)==1
                self.write(JP,0x300)
                self.write(JP+0x44,0x200)
                self.write(JP+0x80,self.w|(self.h<<16),0x308,0,0x21)
            else:
                self.geometry(WRITE)
                if self.chart:self.model_decode()
                if self.fault!='missing_write':assert self.channel(WRITE,1)==1
                self.write(JP+0x44,0x400)
            self.invoke(JP_IRQ)
        else:
            self.geometry(READ)
            assert self.val(JP+128)==(self.w|(self.h<<16))
            if self.fault!='lost_input':assert self.channel(READ,1)==1
            self.write(JP+0x44,0x400)
            emitted=self.model_encode() if self.chart else 65536
            self.write(JP+0x20,0,0xa0000000|emitted)
            if self.fault!='lost_jp':self.invoke(JP_IRQ)
            if self.fault!='lost_output':assert self.channel(WRITE,1)==1
        return 0 if self.event_mask&self.mask else 9

    def geometry(self,ch):
        body=self.dma[self.hw[ch]+12]
        address=self.reg[self.hw[ch]+8]
        assert address==OUTPUT&~0x40000000
        assert dma_count(body)==2*self.w*self.h
        # Group the primitive runs by physical scanline. They arrive in
        # tiles, not in row order. Prove their exact disjoint union.
        stride=2*self.w
        cursor=[stride*i for i in range(self.h)]
        for left,right in spans(body,0):
            index=left//stride
            assert index<self.h and left==cursor[index] and right<=(index+1)*stride
            cursor[index]=right
        assert cursor==[stride*(i+1) for i in range(self.h)]
        self.coverage.append(dict(channel=ch,tile=body[2]&65535,tail=body[1]&65535,
                                  bytes=2*self.w*self.h,rows=self.h))
    def prepare_chart(self):
        # Fixed camera test pattern. The software decoder is independent
        # of the encoder and the packed-value oracle below.
        text=(ROOT/'firmware/s38/chart.h').read_text('ascii')
        self.chart=bytes(map(int,text.split('{')[1].split('}')[0].strip().rstrip(',').split(',')))
        assert len(self.chart)==1793
        self.expected=bytearray()
        for y in range(120):
            for x in range(0,160,2):
                i,j=x//16,y//8
                lum=48+16*((i+3*j)%10)
                self.expected.extend(((-32+8*((5*i+j)%9))&255,lum,
                                      (-28+8*((i+2*j)%8))&255,lum))
        frame=bytes(self.expected) if self.requested==(7,) else b'\xcc'*38400
        self.buffers=[(START[READ],self.chart.ljust(G,b'\0')),
                      (START[WRITE],frame),(DEST&~0x40000000,b'\xaa'*self.limit)]
        for ptr,data in self.buffers:
            self.uc.mem_map(ptr-G,(len(data)+3*G-1)&-G)
            self.uc.mem_write(ptr-G,GUARD+data+GUARD)

    def model_decode(self):
        assert self.seen==[(READ,0x50000,START[READ],G),(WRITE,0,START[WRITE],38400)]
        src=bytes(self.uc.mem_read(self.seen[0][2],self.seen[0][3]))
        pixels=synthetic(src)
        assert pixels==self.expected
        self.uc.mem_write(self.seen[1][2],pixels)
        self.model['decoded_bytes']=len(pixels)

    def model_encode(self):
        assert self.seen[-2:]==[(WRITE,0,DEST&~0x40000000,self.limit),(READ,0x50000,START[WRITE],38400)]
        pixels=bytes(self.uc.mem_read(self.seen[-1][2],38400))
        assert pixels==self.expected
        blob=subprocess.run([ROOT/'private/organization/s38-tests/decode/reference'],
                            input=pixels,capture_output=True,check=True,timeout=5).stdout
        assert len(blob)<self.limit and synthetic(blob)==pixels
        self.uc.mem_write(self.seen[-2][2],blob)
        self.model.update(encoded_bytes=len(blob),samples=38400,
                          packed_sha256=sha256(pixels).hexdigest())
        return len(blob)

    def run(self,case,w=5184,h=3456):
        self.w,self.h=w,h
        self.limit=196608 if w==160 else CAPACITY
        self.table=2
        self.opcode=1
        self.requested={'decode':(1,), 'encode':(7,)}.get(case,(1,7))
        self.coverage=[]
        self.chart=None
        self.model={}
        if (w,h)==(160,120):self.prepare_chart()
        self.scenario(case,size=len(self.chart) if self.chart else 6636418)
        if self.chart:
            for ptr,data in self.buffers:
                assert self.uc.mem_read(ptr-G,G)==GUARD and self.uc.mem_read(ptr+len(data),G)==GUARD
            assert self.uc.mem_read(START[READ],G)==self.buffers[0][1]
        return dict(case=case,shape=[w,h],model=self.model,table=self.table,callback=self.completed,events=self.events,length=self.val(LENGTH),
                    idle=self.idle,waits=self.takes,stuck=self.stuck,busy=len(self.busy34()),dma=self.seen,
                    contexts=self.contexts,routes=self.routes,coverage=self.coverage)

if __name__=='__main__':
    for case in sys.argv[1:]:
        print(json.dumps(Roundtrip().run(case,160,120)))
