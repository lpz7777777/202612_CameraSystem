#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Separate asynchronous YuvToJpeg caller test using the same isolated mocks as dcf.py."""
from dcf import (DcfTrial, BASE, SUITE, R, RESULT, LOCK, IMAGE, READ,
                 JP, JP_RAM, word, PENDING, dma_count)

RUN=[(BASE+lo,BASE+hi) for lo,hi in (
    (0x15d904,0x15db80),(0x15dc04,0x15dc40),(0x15dc90,0x15dfc0),
    (0x35a948,0x35ae60),(0x35b7d8,0x35b804),
    (0x423b88,0x423bf4),(0x423c68,0x423c78),(0x424ba4,0x424d14))]
OWNER=word(0x15db80)
CFG=word(0x15e010)
META=0x95000
PARAM=0x96000
AUX=0x49000000  # symbolic, unmapped
MASK={0:4,1:2,2:1,5:512,6:1024,15:1<<30,16:1<<31}

class JpegTrial(DcfTrial):
    def trace(self,u,pc,sz,_):
        a,b,c=(u.reg_read(R+i) for i in range(3))
        if pc==BASE+0x424ba4:
            self.t=self.read(CFG,42)
            assert a in (0,LOCK) and b==CFG
            assert self.t[18:22]==(28,4,0x20000000,3)
            assert self.t[30:34]==(22,0,0x20000000,5)
            assert self.t[36:40]==(21,0,0x20000000,3)
        if pc==BASE+0x424c4c:self.actions.append('start-requested')
        if any(lo<=pc<hi for lo,hi in RUN):return
        if pc==BASE+0x22ff40:return self.ret(META)
        if pc==BASE+0x22b704:return self.ret(1)
        if pc in (0x11480,0x1134c) and a in (READ,21):
            assert not c
            if b:
                index=18 if a==READ else 36
                assert b==self.t[index+4]+self.t[index+5]
            else:self.resets.append(a)
            return self.ret()
        if pc==word(0x15e070):
            # The async caller hands completion to another task. Do not execute it.
            self.actions.append('notify')
            return self.ret()
        return super().trace(u,pc,sz,_)

    def prepare(self,case='normal',size=0,variant=0,blocks=(131072,),geometry=(5184,3456)):
        self.reset(case,blocks)
        self.write(OWNER+56,*([0 if case=='missing' else LOCK]*7))
        self.write(OWNER+96,PARAM)
        self.write(META+380,variant)
        self.write(META+492,8,8)
        self.write(word(0x15e038),AUX)
        # Synthetic size metadata supplied by the caller's database.
        # Exercise the real dispatcher. Geometry is not inferred by this script.
        for off in (96,104,112,120,128,*range(524,656,8)):
            self.write(PARAM+off,*geometry)
        return self.submit(size)

    def submit(self,size):
        self.write(RESULT,PENDING)
        self.enter(BASE+0x15dc90,IMAGE,SUITE,MASK[size],0)
        assert self.assertion is None
        self.code=self.uc.reg_read(R)
        self.jp_shape=self.read(JP+128,4)
        return self

    def finish(self,signals=()):
        # Synthesize callback order and run the two observed cleanup steps only.
        # No claim that a real asynchronous owner would cancel or exit this way.
        for name in signals:
            if name in ('JP','E'):
                assert self.irq==BASE+0x2c3008 and self.val(JP_RAM+48)==BASE+0x2c2e64
                self.write(JP+0x44,0x400 if name=='JP' else 0x200)
                self.write(JP+0x20,0 if name=='JP' else 3,0xa0008000)
                self.enter(self.irq,irq=True)
            else:
                ch,idx={'R':(28,0),'P':(22,2),'C':(22,0),'W':(21,0),'A':(22,1)}[name]
                self.enter(self.cbr[ch,idx],ch,irq=True)
        self.enter(BASE+0x424c84,CFG)
        self.enter(BASE+0x424cbc,LOCK,CFG,RESULT)
        self.result=self.val(RESULT)
        return self

    def geometry(self,ch):
        p=self.val(self.edmac+4*(ch>>4))+((ch&15)<<8)
        table=self.scripts[0]
        if p+12 not in table:return None
        packet=tuple(table[p+12+4*i] for i in range(8))
        return packet

    def packet(self,ch):
        packet=self.geometry(ch)
        if not packet:return None
        return [packet[0]&65535,packet[0]>>16,packet[1]&65535,1+(packet[1]>>16),dma_count(packet)]

if __name__=='__main__':
    h=JpegTrial().prepare()
    print(h.actions,h.routes,h.code,h.jp_shape,h.packet(28),h.packet(21))
    h.finish(['R','W','JP','P'])
    print(h.actions,h.resets,h.result,h.cbr)
