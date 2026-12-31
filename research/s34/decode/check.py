#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reproduce S34 isolated decoder evidence. No camera code or USB interaction."""
import json
from thumb import *
from vector import reference,sha256

MAIN={'normal':0,'busy':None,'busy_release':0,'busy_abort':None,'busy_abort_release':None,
      'jp_complete':0,'jp_only':9,'w_only':9,'jp_abort':9,'jp_pop':0,'abort_jp':0,
      'timeout':9,'header_timeout':9,'header_error':3,'jp_error':11,'read_pending':0,
      'cancel_header':None,'cancel_pixels':0}
SMALL={'normal':0,'cancel_stale':0,'busy_abort_release':17,'busy_abort':None,'busy':None,'busy_release':0,'header_timeout':17,'header_error':17,
       'wrong_width':17,'wrong_height':17,'jp_complete':0,'jp_only':17,'w_only':17,
       'jp_abort':17,'jp_pop':0,'abort_jp':0,'timeout':17,'jp_error':17,
       'cancel_header':17,'cancel_pixels':0}

def measure(kind,case,size,drain,expected):
    h=kind().scenario(case,size,drain)
    state=h.val(h.handle+4)
    assert h.code==expected,(case,h.code,expected)
    if h.assertion:
        assert case in ('cancel_header','busy_abort_release') and state==2
        assert h.zero==('0xff400f10',0,(0,0))
    if h.block:
        assert h.takes[-1][1:]==[0,0]
        assert state==(1 if case.startswith('busy') else 2)
    if h.code is not None:
        assert state==3 and not h.busy34() and not h.cbr and h.read(QUEUE,2)==(QUEUE,QUEUE)
        for ch in (READ,WRITE):
            assert h.read(SLOTS+ch*32+8,3)==(FALLBACK,)*3
    if h.seen:
        assert h.seen[0]==(25,0x50000,IMAGE&~0x40000000,(size+4095)&-4096)
        assert h.log.index((0xc0f05034,7))<h.log.index((0xc0f26900,1))
        assert h.reg[0xc0f26904]==0x50000
    if len(h.seen)==2:
        assert h.seen[1]==(18,0,OUTPUT&~0x40000000,38400 if kind==Thumb else 27648)
        assert h.log.index((0xc0f05204,3))<h.log.index((0xc0f26200,1))
    if case=='cancel_stale':assert len(h.seen)==1 and not h.stage
    if case in ('normal','jp_complete','busy_release'):
        assert len(h.seen)==2 and not h.drained and not h.assertion
    return dict(code=h.code,stage=getattr(h,'stage',None),resources=state,
                waits=h.takes,deadlines=h.deadlines,drained=h.drained,
                assert_line=h.assertion,divide_by_zero=h.zero,
                blocked=h.block,starts=h.seen,armed=len(h.cbr))

def matrix(kind,expect,size):
    results={}
    for name,expected in expect.items():
        results[name]=r=measure(kind,name,size,True,expected)
        if r['drained']:
            results[name+'_lost_drain']=missing=measure(kind,name,size,False,None)
            assert missing['blocked'] and missing['armed']
    return results
from single import runs

class Guarded(Thumb):
    """Reference bytes are visible to host DMA simulation only. No fake JP output."""
    def run_vector(self,jpeg):
        assert len(jpeg)==15073
        self.blob=jpeg
        self.inp=IMAGE&~0x40000000
        self.out=OUTPUT&~0x40000000
        self.guards=[]
        for base,span in [(self.inp,16384),(self.out,40960)]:
            start=base-4096
            self.uc.mem_map(start,span+8192)
            self.uc.mem_write(start,b'\xa5'*(span+8192))
            if base==self.inp:self.uc.mem_write(base,jpeg+bytes(span-len(jpeg)))
            self.guards.append((start,bytes(self.uc.mem_read(start,span+8192))))
        self.scenario('normal',size=len(jpeg))
        assert self.code==0
        for start,data in self.guards:assert self.uc.mem_read(start,len(data))==data
        return self
    def event(self):
        if self.phase:
            ch,flags,base,span=self.seen[-1]
            bank=next(a for a,v in self.base.items() if v==ch)
            packet=self.dma[bank+12]
            shape=runs(packet,span)
            assert shape and not runs(packet,span-1)
            if ch==READ:
                assert base==self.inp and span==16384 and self.val(JP+36)==len(self.blob)
                data=b''.join(bytes(self.uc.mem_read(base+lo,hi-lo)) for lo,hi in shape)
                assert data==self.blob+bytes(span-len(self.blob))
                at=data.index(b'\xff\xc0')
                assert data[at+4:at+19].hex()=='08007800a003012100021101031101'
                self.width=int.from_bytes(data[at+7:at+9],'big')
                self.height=int.from_bytes(data[at+5:at+7],'big')
                self.reader_spans=len(shape)
            else:
                assert ch==WRITE and base==self.out and span==38400
                self.writer_spans=len(shape)
        return super().event()

def proof():
    source,decoded,jpeg=reference()
    assert sha256(jpeg).hexdigest()=='6f9e63e67431895ad6a87eb92a2b536a4db648ef4395281c6d14d728b1165a6f'
    h=Guarded().run_vector(jpeg)
    packets=[[hex(x) for x in h.dma[ch+12]] for ch in (0xc0f26900,0xc0f26200)]
    assert packets==[['0x0','0x1ff0020']+['0x0']*6,['0xe0000','0x70140','0x70140']+['0x0']*5]
    main=matrix(Bus,MAIN,11244)
    small=matrix(Thumb,SMALL,len(jpeg))
    return dict(rom="700D.115",hardware_pixels_verified=False,camera_enabled=False,
                method="ARM control path only, mock RTOS, JP and EDMAC events",
                resource_manager=Locks().check(),cases=len(main)+len(small),
                vector=dict(source_sha256=sha256(source).hexdigest(),
                            ijg_pixels_sha256=sha256(decoded).hexdigest(),
                            jpeg_sha256=sha256(jpeg).hexdigest(),jpeg_bytes=len(jpeg),
                            logical_size=[h.width,h.height],read_spans=h.reader_spans,
                            write_spans=h.writer_spans,output_untouched=True,packet_r25_w18=packets,
                            idle_flags=[hex(h.reg[a]) for a in (0xc0f26904,0xc0f26204)]),
                imageplay=main,thumbnail=small)

if __name__=='__main__':
    print(json.dumps(proof(),indent=2))
