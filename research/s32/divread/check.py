#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay ARM-side control only. No JP pixels, timing, device or real DMA."""
import array, json, sys
from decode import Decoder, HERE, P, DEC, READ, WRITE, BASE, JP, IMAGE, dma_count
from fixture import ROM, RAM, start
sys.path.insert(0,str(HERE.parent/'encoder'))
from verify import mapped

W,H=5184,3456

def calls():
    # A32 direct B/BL candidates only. No claims about references through tables.
    targets=[0x4006a4,0x400f9c,0x4010e0,0x401610,0x4014cc,0x401694,0x401758]
    sites={BASE+i:[] for i in targets}
    for source,addr in ((ROM,BASE),(RAM,start)):
        words=array.array("I",source)
        if sys.byteorder!='little':words.byteswap()
        for i,x in enumerate(words):
            if (x>>24)&15 in (10,11) and x>>28!=15:
                t=(addr+i*4+8+4*((x&0xffffff)-(0x1000000 if x&0x800000 else 0)))&0xffffffff
                if t in sites:sites[t].append(hex(addr+i*4))
    assert sites[BASE+0x400f9c]==['0xff239800','0xff3fa144']
    assert sites[BASE+0x4010e0]==['0xff239804','0xff3fa148']
    return {hex(k):v for k,v in sites.items()}

def read_done(h):
    assert h.cbr[READ,0]==BASE+0x5f3360
    h.enter(h.cbr[READ,0],READ,irq=True)
    assert h.val(DEC+8)==1

def write_events(h,order,kind=0):
    events=[]
    for name in order:
        if name=='W':h.enter(h.cbr[WRITE,kind],0,irq=True)
        else:
            assert name=='J'
            h.write(JP+0x44,0x400)
            h.enter(h.irq,irq=True)
        events.append(list(h.callbacks))
        assert h.assertion is None
    return events

def inputs(h):
    # Check all 4 KiB slots within the S31 full-width budget.
    for n in range(4096,385024+1,4096):
        code,rd=h.pack(n)
        assert code==0 and dma_count(rd)==n and all(mapped(rd,0,n))
    assert h.pack(262240)[0]==1 and 262240%32==0
    return dict(step=4096,passed=385024//4096,largest=385024,failed_32_aligned=262240)

def tiles(h,records):
    out=[]
    for row in records:
        w,n=row['width'],row['maximum']
        assert w in (5184,2592,1728,1296) and W%w==0 and w%16==0
        assert row['tiles']==(H//8)*(W//w)
        raw=h.pack(n)[0]
        short=(n+31)&-32
        status,rd=h.pack(short)
        assert status==0 and all(mapped(rd,0,short))
        count=0
        for compact in [True,False]:
            pitch=w if compact else W
            for i in range(W//w):
                x=0 if compact else i*w
                # Stack compact tiles vertically or scatter into the last
                # full-width band, including the last byte of a full image.
                y=i*8 if compact else H-8
                h.request(w=w,size=n,pitch=pitch,x=x,y=y)
                assert h.val(JP+36)==n and all(mapped(h.rd,0,h.capacity))
                assert h.routes==[(READ,5)]
                read_done(h)
                h.header().output()
                assert h.val(DEC+84)==1 and h.callbacks==[2]
                assert h.info==[(1,(w+159)//160,160,(w-1)%160+1,8)]
                assert h.bytes==w*16 and h.offset==(pitch*y+x)*2
                mask=mapped(h.packet,h.offset,pitch*16,pitch*y*2)
                assert mask==(bytes(x*2)+bytes([1])*(w*2)+bytes((pitch-w-x)*2))*8
                assert write_events(h,'WJ' if i%2==0 else 'JW')==[[2],[2,1]]
                count+=1
        out.append(dict(name=row['name'],width=w,height=8,max_tile_jpeg=n,
                    pack_raw_ok=not raw,pack_32=short,physical_read=h.capacity,
                    write=h.bytes,geometry=h.info[0],passed=count))
    return out

def split(h):
    stages=[]
    for prefix in (4096,8192,11288):
        h.request(size=11288,first=prefix)
        assert h.val(JP+36)==11288
        remain=11288-prefix
        steps=[]
        while True:
            read_done(h)
            assert h.val(DEC+108)==remain
            steps.append(remain)
            if not remain:break
            assert h.actions.count('refill')==len(steps)
            # Synthetic bookkeeping only. The routine never submits the next
            # DMA. Subsequent completion is an intentional stimulus by host.
            advance=min(remain,4096)
            h.enter(BASE+0x401758,IMAGE,advance)
            remain-=advance
            assert h.val(DEC+8)==0 and h.val(DEC+108)==remain
        assert h.actions.count('refill')==len(steps)-1
        assert h.actions.count('read_start')==1
        h.header()
        assert h.callbacks==[] and h.val(P+4)==0
        h.output()
        assert write_events(h,'WJ')==[[],[]] and h.bytes==27648
        packet=h.packet
        stages.append(dict(initial_bytes=prefix,remaining=steps,
                           actions=h.actions,callbacks=h.callbacks,write=h.bytes))
        h.request(size=11288).header().output()
        assert h.packet==packet and h.callbacks==[2]
    return stages

def limits(h):
    # Compare the real computed DMA writes, not only the reported dimensions.
    runs=[]
    for sx,sy in ((1,1),(2,1),(1,2),(2,2)):
        kw=dict(pitch=W,scale=(sx,1,sy,1))
        h.request(w=W,h=H,**kw).header().output()
        ref=h.packet
        for first in (None,4096):
            h.request(w=1728,h=8,first=first,**kw)
            h.width,h.height=W,H # a full SOF despite the small caller hints
            h.header().output()
            assert ref==h.packet and h.bytes==(W//sx)*(H//sy)*2
            runs.append(dict(path='Dec' if first is None else 'DivRead',
                             scale=[sx,1,sy,1],header=[W,H],caller=[1728,8],write=h.bytes))
    h.request().header(0x22).output()
    assert h.bytes==55296 and h.info[0][-1]==16
    h.request().header(0x41)
    assert h.val(P+4)==3
    completion={}
    for code,kind in enumerate(('complete','abort','pop')):
        for order in ('WJ','JW'):
            h.request().header().output()
            completion[kind+'_'+order]=write_events(h,order,code)
    assert completion['abort_WJ']==[[2],[2,1]] and completion['abort_JW']==[[2],[2]]
    return dict(oversized_sof=runs,sample22_write=55296,sample41_status=3,completion=completion)

def main():
    records=json.loads((HERE.parent/'decoder'/'results.json').read_text(encoding='utf8'))
    assert any(r['name']=='Canon 3200' and r['width']==1728 and r['maximum']==11288 for r in records)
    h=Decoder().request()
    out=dict(scope='700D.115 ARM control only, synthetic JP and EDmac events, no device',
             direct_branches=calls(),pack=inputs(h),tiles=tiles(h,records),
             divread=split(h),limits=limits(h))
    print(json.dumps(out,indent=2))
if __name__=='__main__':main()

