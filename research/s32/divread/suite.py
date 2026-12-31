#!/usr/bin/env python3
"""Bounded Develop JPEG output MemorySuite experiment. No real DMA or hardware."""
import json
from decode import Decoder,BASE,R,PC,RET,word,dma_count,OUTPUT,SUITE
from fixture import RAM,start
W20=20

class Suite(Decoder):
    def trace(self,u,pc,sz,_):
        a,b,c,d=(u.reg_read(R+i) for i in range(4))
        if BASE+0x42647c<=pc<BASE+0x4264ac or BASE+0x426660<=pc<BASE+0x42666c:return
        if pc in (BASE+0x4264ac,BASE+0x42666c):return u.reg_write(PC,RET)
        if pc==word(0x426714):
            self.pop+=1
            return self.ret()
        if BASE+0x5f35c8<=pc<BASE+0x5f3690 or BASE+0x5f34bc<=pc<BASE+0x5f34fc:return
        if pc in (BASE+0x5f3690,BASE+0x5f3a18):
            assert a==W20
            return
        if pc==0x96c4:
            assert a==SUITE and b in self.chunks
            i=self.chunks.index(b)
            return self.ret(0 if i+1==len(self.chunks) else self.chunks[i+1])
        if pc==0x88d0:return self.ret(self.sizes[self.chunks.index(a)])
        if pc==0x8900:return self.ret(OUTPUT+0x100000*self.chunks.index(a))
        if pc in (0x11480,0x1134c):
            assert a==W20
            packet=self.pack_info(c)
            self.seen.append(dict(index=(b-OUTPUT)//0x100000,bytes=dma_count(packet),flags=hex(d)))
            return self.ret()
        if pc==0x11798:
            assert a==W20
            self.started+=1
            return self.ret()
        return super().trace(u,pc,sz,_)
    def test(self,sizes):
        self.uc.mem_write(start,RAM)
        self.sizes=sizes
        self.chunks=[SUITE+64*(i+1) for i in range(len(sizes))]
        self.seen=[]
        self.started=self.pop=0
        self.cbr={}
        self.routes=[]
        ctx=0x95000
        obj=0x96000
        self.enter(BASE+0x5f3638)
        self.write(ctx+40,obj)
        self.write(obj+44,SUITE)
        self.write(ctx+64,W20,0,0)
        self.uc.reg_write(R+4,ctx)
        self.enter(BASE+0x42647c)
        self.enter(BASE+0x426660)
        assert self.routes==[(20,5)] and self.started==1
        for _ in sizes:
            self.enter(self.cbr[20,0],20,irq=True)
        self.enter(self.cbr[20,2],20,irq=True)
        assert [e['index'] for e in self.seen]==list(range(len(sizes)))+[0]
        assert [e['bytes'] for e in self.seen]==sizes+[sizes[0]]
        assert self.started==len(sizes)+1 and self.pop==1
        return dict(sizes=sizes,seen=self.seen,starts=self.started,pop=self.pop)
if __name__=='__main__':
    print(json.dumps([Suite().test(s) for s in ([131072],[65536,32768,16384])],indent=2))

