#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Validate a passive field observation using isolated 700D.115 code."""
import json
from bus import *
from single import runs
SAMPLE=ROOT/'private/studio-link/samples/20261222-222508-546411'
def load(name):return json.loads((SAMPLE/(name+'.json')).read_text('utf-8-sig'))
def packet(d,row,ch,side):
    return tuple([x|(y<<16) for x,y in row[side+'_dims']]+d['details'][str(ch)]['raw'])
class Replay(Bus):
    def request(self,**kwargs):
        return super().request(w=5184,h=3456,size=496*4096,pitch=1944,scale=(8,3,8,3))
    def prepare(self):
        super().prepare()
        self.reg.update({0xc0f0502c:10,0xc0f05034:7,0xc0f05038:7})
    def enter(self,pc,*args,irq=False):
        if pc==BASE+0x239510 and not self.started:
            self.setting=True
            self.call34(0x115f0,25,6)
            self.call34(0x1152c,18,6)
            self.setting=False
            self.sample=self.route()
        return super().enter(pc,*args,irq=irq)
    def route(self):return [self.reg.get(k) for k in (0xc0f0502c,0xc0f05034,0xc0f05038,0xc0f05204)]
    def trace(self,u,pc,sz,data):
        if pc in (0x1152c,0x115f0) and getattr(self,'setting',False):return
        return super().trace(u,pc,sz,data)
from decode import SUITE

class Chain(Replay):
    """Test equal-sized segments. A mock changes addresses but not widths."""
    def request(self,**kwargs):
        return Decoder.request(self,w=5184,h=3456,size=6636418,pitch=1944,scale=(8,3,8,3))
    def trace(self,u,pc,sz,data):
        if BASE+0x5f34bc<=pc<BASE+0x5f34fc:return
        if pc in (0x96c4,0x88d0,0x8900):
            ptr=u.reg_read(R+1 if pc==0x96c4 else R)
            index=(ptr-SUITE)//64
            assert 1<=index<=4
            if pc==0x96c4:return self.ret(ptr+64 if index<4 else 0)
            if pc==0x8900:return self.ret(IMAGE+0x200000*(index-1))
            return self.ret(2031616)
        return super().trace(u,pc,sz,data)
    def event(self):
        if not self.waiting and len(self.deadlines)==2:
            for i in range(3):self.enter(self.cbr[READ,0],READ,irq=True)
        return super().event()
def prove():
    d=load('digic')
    task=load('task')['task']
    assert task['photo']=='IMG_3216.JPG' and task['rd']==6636418
    obs=[row for row in d['rows'] if (row['read'],row['write'])==(READ,WRITE)]
    prior,lead,active,later=[next(x for x in obs if x['first_tick']==t) for t in (3508,3546,3554,3682)]
    assert d['details']['18']['tick']==d['details']['25']['tick']==active['first_tick']
    assert (prior['shadow'],active['shadow'])==([10,7,7,6],[10,7,7,3])
    assert lead['read_dims']==active['read_dims'] and lead['rd'] and not lead['wr']
    assert active['rd'] and active['wr'] and not active['edge_links']
    assert active['rflags']==d['details']['25']['flags']==0x50000
    assert active['wflags']==d['details']['18']['flags']==0
    rd=packet(d,active,READ,'read')
    wr=packet(d,active,WRITE,'write')
    assert later['read_dims']==[[0,0],[3888,1295],[0,0]]
    assert prior['read_dims']==prior['write_dims']==[[0,0],[3840,1078],[0,0]]
    assert dma_count(rd)==2031616 and dma_count(wr)==5038848
    h=Replay().scenario('normal')
    assert h.code==0 and not h.busy34()
    assert h.dma[0xc0f2690c]==rd and h.dma[0xc0f2620c]==wr
    assert h.sample==prior['shadow'] and h.route()==active['shadow']
    assert [x[1] for x in h.seen]==[active['rflags'],active['wflags']]
    history=[(hex(a),v) for a,v in h.log if 0xc0f05000<=a<0xc0f05300]
    assert history==[('0xc0f05038',7),('0xc0f05204',6),('0xc0f05034',7),('0xc0f05204',3)]
    assert runs(rd,2031616) and runs(wr,5038848)
    cases=[]
    for total,first in [(2031616,None),(task['rd'],None),(task['rd'],2031616),(task['wr'],2031616)]:
        dec=Decoder().request(w=5184,h=3456,size=total,first=first,pitch=1944,scale=(8,3,8,3)).header().output()
        assert dec.packet==wr and (dec.rd==rd)==bool(first or total==2031616)
        assert dec.val(JP+36)==total
        if first:assert dec.val(DEC+108)==total-first
        cases.append(dict(logical=total,first=first,read_match=dec.rd==rd,read_bytes=dma_count(dec.rd),
                          remaining=total-first if first else 0,write_match=dec.packet==wr))
    for sx,sy,pitch in ((8,1,1944),(4,1,1944),(2,1,2592),(8,3,1952)):
        dec=Decoder().request(w=5184,h=3456,size=2031616,pitch=pitch,scale=(sx,sy,sx,sy)).header().output()
        assert dec.packet!=wr
    multi=Chain().scenario('normal')
    chain=[(hex(flags),count) for channel,flags,address,count in multi.seen if channel==25]
    assert multi.code==0 and chain==[('0x50000',2031616)]+[('0x50002',2031616)]*3
    assert active['samples']==active['last_tick']-active['first_tick']+1
    assert not any(r['rflags']==0x50002 for r in obs)
    return dict(photo=3216,synthetic_chain=chain,observed_continuation_flags=False,sample=SAMPLE.name,observed_ticks=[active['first_tick'],active['last_tick']],
                samples=active['samples'],read_packet=list(map(hex,rd)),write_packet=list(map(hex,wr)),
                replay_writes=history,mirror_before=h.sample,mirror_after=h.route(),
                input_shape=[5184,3456],subsampling='4:2:2',scale=[3,8],pitch=1944,
                output_shape=[1944,1296],output_bytes=dma_count(wr),read_bytes=dma_count(rd),
                output_spans=len(runs(wr,5038848)),read_spans=len(runs(rd,2031616)),
                later_read_bytes=3888*1296,input_hypotheses=cases,
                input_identified=False,route_unique=False,hardware_pixels_verified=False)
if __name__=='__main__':
    print(json.dumps(prove(),indent=2))
