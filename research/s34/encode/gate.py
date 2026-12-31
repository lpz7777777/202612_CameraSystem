#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Two-phase fault injection. Offline test model only, never releases any device work."""
import json
from tile import *
from verify import spans, capacity

class Gate(Tile):
    fault=''
    def trace(self,u,pc,sz,ctx):
        if pc==0x11798 and u.reg_read(R)==self.w:
            self.before_start()
        return super().trace(u,pc,sz,ctx)

    def before_start(self):
        def channel(n):return self.val(self.edmac+4*(n>>4))+((n&15)<<8)
        def need(ok,name):
            if not ok:raise Denied(name)
        need(self.created==self.alt and self.lock_ok,'resource')
        need(self.actions==['lock'] and self.bound==1,'repeat')
        need((self.r,self.w)==(28,22) and self.routes==[(22,5),(28,3)],'route')
        need(self.scaler==[(128,64,13,8,8,0)],'scaler')
        need(self.val(JP+128)==(H<<16|W) and self.val(JP+140)==0x111121,'format')
        need(self.table(512,128)==self.quant and self.val(JP+8)==0x64020001,'quant')
        ht=b''.join(bytes([k])+self.table(addr,n) for k,addr,n in
                    [(0,1024,28),(1,1088,28),(16,1280,178),(17,1536,178)])
        need(ht==self.ht,'huffman')
        need(self.cap==CAP and self.write_to==OUTPUT,'capacity')
        need(self.address[channel(28)+8]==(IMAGE&~0x40000000),'source')
        need(set(self.dma)=={channel(c)+12 for c in (22,28)},'channels')
        r,w=[list(self.dma[channel(ch)+12]) for ch in (28,22)]
        if self.fault=='pitch':r[5]+=32
        if self.fault=='backstep':r[4]-=32
        if self.fault=='tail':r[1]-=1
        if self.fault=='loop':r[0]=0xffffffff
        if self.fault=='alias':w[5]=0x7ffff
        if self.fault=='overlap':w[4]=0xfffffffe
        if self.fault=='oversize':w[1]+=1
        # Reject loop count corruption before expanding signed offsets.
        need(r[:3]==[13,7<<16|128,256] and w[:3]==[2,15<<16|4,4094],'loops')
        expected=[(y*W*2+2*x,y*W*2+2*min(W,x+128))
                  for x in range(0,W,128) for y in range(H)]
        need(list(spans(r,0))==expected,'read')
        off=0
        for lo,hi in spans(w,0):
            need(off==lo<hi<=CAP,'write')
            off=hi
        need(off==CAP,'end')

def acceptable(h):
    # Require independent positive evidence. Canon callbacks alone cannot
    # supply this identity: complete, pop and abort share the same address.
    return (h.lock_ok and h.code==0 and 607<h.result<=128587 and
            h.signals==[('Rcomplete',0),('JP',0),('Wcomplete',1)] and
            h.actions==['lock','start22','start28','partial22','unlock'] and
            len(h.attempts)==1 and h.attempts[0]['scale']==100 and
            h.attempts[0]['dqt_diff']==0 and not h.cbr and not h.event_mask)

class Stalled(Tile):
    def event(self):
        self.signal('cancel')
        if self.case=='stall':
            # The OS wait never returns in this model; stop the emulator
            # externally, without resuming the interrupted guest call.
            raise TimeoutError('mock wait stopped externally')
        return 9

def main():
    h=Tile()
    summary={'device':False,'model_only':True}
    comparisons=[]
    for route in (False,True):
        for custom in (False,True):
            h.run(route=route,custom=custom)
            check_cleanup(h)
            row,=h.attempts
            assert row['dqt_diff']==(0 if custom else 118)
            assert row['read']==N and row['write']==CAP
            comparisons.append(dict(ports=[h.r,h.w],selector_adapter=custom,**row))
    summary['reference']=comparisons
    sizes=capacity(frame('post').core)
    assert sizes[3]==(127980,128587,131072)
    candidates=[]
    for parts,(entropy,size,cap) in sorted(sizes.items()):
        w=5184//parts
        for pitch in (w,5184):
            mask=bytearray(16*pitch)
            for x in range(0,pitch,w):
                h.run(width=w,pitch=pitch,x=x,cap=cap)
                check_cleanup(h)
                a,=h.attempts
                assert a['read']==16*w and a['write']==cap and a['offset']==2*x
                assert a['width']==w and a['height']==8 and a['dqt_diff']==0
                rd,wr=h.packets[0]
                actual=mapped(rd,x*2,16*pitch)
                assert list(spans(rd,2*x))==[(2*(y*pitch+col),2*(y*pitch+min(x+w,col+128)))
                                        for col in range(x,x+w,128) for y in range(8)]
                assert all(mapped(wr,0,cap))
                for y in range(8):
                    lo=(y*pitch+x)*2
                    assert all(actual[lo:lo+2*w]) and not any(mask[lo:lo+2*w])
                    mask[lo:lo+2*w]=actual[lo:lo+2*w]
            assert all(mask)
        candidates.append(dict(parts=parts,width=w,calls=432*parts,read_bytes=w*16,
                               entropy_limit=entropy,jpeg_limit=size,write_bytes=cap,
                               packed_payload=w*16+cap,band_payload=5184*16+cap))
    summary['candidates']=candidates
    faults={}
    for c in ('normal','exact','reverse','reverse_pop','reverse_full','timeout','jp_error',
              'early','write_pop','write_abort','tiny','retry','cancel','cancel_R',
              'cancel_W','cancel_both','cancel_core','lock_error'):
        h.run(case=c)
        check_cleanup(h)
        assert acceptable(h)==(c=='normal')
        faults[c]=dict(code=h.code,size=None if h.result==F.PENDING else h.result,
                       attempts=len(h.attempts),model_accept=acceptable(h))
    summary['control']=faults
    h=Stalled()
    h.run(case='missing_callback')
    assert h.code==9 and not acceptable(h)
    check_cleanup(h)
    summary['cancel_no_irq']=dict(mock_timeout_code=h.code,actions=h.actions)
    try:h.run(case='stall')
    except TimeoutError:
        assert len(h.cbr)==6 and h.code is None and 'unlock' not in h.actions
        summary['blocked_wait']=dict(callbacks_held=len(h.cbr),actions=h.actions,
                                     external_stop=True,allow_release=False)
    else:raise AssertionError('nonreturning wait')
    g=Gate()
    g.run()
    assert acceptable(g)
    rejected={}
    for name,kwargs in [('dqt',dict(custom=False)),('lock',dict(case='lock_error')),
                        ('source',dict(pitch=5184,x=1728)),('unaligned',dict(cap=CAP-1)),
                        ('rounded',dict(cap=CAP+1)),('narrow',dict(width=1296))]+[
                        (s,{}) for s in ('pitch','backstep','tail','loop','alias','overlap','oversize')]:
        g.fault=name
        try:g.run(**kwargs)
        except Denied as e:
            assert g.actions==['lock'] and not g.attempts
            rejected[name]=str(e)
        else:raise AssertionError(name)
    summary['denied_before_port_start']=rejected
    print('PASS',len(comparisons),'profiles',len(candidates),'layouts',len(faults),'control cases',len(rejected),'pre-start denials')
    Path(__file__).with_name('gate.json').write_text(json.dumps(summary,indent=2)+'\n')
if __name__=='__main__':main()

