#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Host-only one-shot protocol. All JP pixel data comes from the IJG oracle.
No device access or transport. A successful replay cannot unlock a real request.
"""
from dataclasses import dataclass
from hashlib import sha256
import itertools, sys
from reference import reference, ROOT, W, H, N
from finish import Finish
from dcf import Host, JP, OUTPUT, dma_count
from jpeg import JpegTrial
sys.path.insert(0,str(ROOT/'research/s32/encoder'))
from verify import spans, frame

PAGE=4096
MAX_JPEG=131072
GUARD=b'\xa5'*PAGE
def sha(x):return sha256(x).hexdigest()
def ceil_page(n):return (n+PAGE-1)&-PAGE

def runs(packet,capacity):
    # Refuse any overrun, duplicate or hole before modelling a transfer.
    n,b,a=packet[:3]
    if dma_count(packet)!=capacity:return None
    # Limit even zero-width or corrupt packets before enumerating any runs.
    if (1+(n&65535))*(1+(n>>16))*(1+max(b>>16,a>>16))>capacity:return None
    spans_checked=tuple(spans(packet,0))
    cursor=0
    for lo,hi in sorted(spans_checked):
        if lo!=cursor or hi<=lo or hi>capacity:return None
        cursor=hi
    return spans_checked if cursor==capacity else None

@dataclass
class Segment:
    n:int
    def __post_init__(self):
        assert self.n in (12288,N,MAX_JPEG)
        self.storage=bytearray(GUARD+bytes(ceil_page(self.n))+GUARD)
        self.data=memoryview(self.storage)[PAGE:PAGE+self.n]
    def intact(self):
        return (self.storage[:PAGE]==GUARD and self.storage[-PAGE:]==GUARD
                and not any(self.storage[PAGE+self.n:-PAGE]))
    def replay(self,packet,reference):
        # Exercise physical byte ranges in the driver's order. The reference
        # supplies destination-order bytes; no mock JP colour conversion.
        proof=runs(packet,self.n)
        assert proof and len(reference)<=self.n
        padded=reference.ljust(self.n,b'\0')
        for lo,hi in proof:self.data[lo:hi]=padded[lo:hi]
        assert self.intact() and self.data==padded
        return len(proof)

class OneShot:
    """A logical deadline is not a way to cancel a blocking Canon call.
    Model only an independently observed, bounded, nonblocking driver.
    """
    def __init__(self):
        self.closed=False
    def consume(self,events,expected,payload,segments):
        if self.closed:return 'closed'
        self.closed=True
        got=set()
        previous=-1
        for i,(tick,token,event) in enumerate(events):
            if i>=8 or tick<=previous or tick>12:return 'quarantine'
            previous=tick
            if token!=1 or event in got:return 'quarantine'
            if event=='lock' and not got:pass
            elif event in ('read','write','jp') and 'lock' in got:pass
            elif event=='stopped' and got=={'lock','read','write','jp'}:pass
            elif event=='synced' and 'stopped' in got:pass
            elif event=='release' and 'synced' in got:pass
            else:return 'quarantine'
            got.add(event)
        if 'release' not in got:return 'quarantine'
        if not all(s.intact() for s in segments):return 'quarantine'
        return 'verified-model' if len(payload)==len(expected) and payload==expected else 'quarantine'

def failures(expected,segments):
    def batch(order):
        return [(idx,1,name) for idx,name in enumerate(('lock',*order,'stopped','synced','release'))]
    nominal=batch(('read','jp','write'))
    rejected=0
    def reject(seq,payload=expected):
        nonlocal rejected
        g=OneShot()
        assert g.consume(seq,expected,payload,segments)=='quarantine'
        assert g.consume(nominal,expected,expected,segments)=='closed'
        rejected+=1
    for perm in itertools.permutations(('read','write','jp')):
        g=OneShot()
        assert g.consume(batch(perm),expected,expected,segments)=='verified-model'
        assert g.consume(nominal,expected,expected,segments)=='closed'
    for i in range(len(nominal)):
        reject(nominal[:i]+nominal[i+1:])
    for name in ('abort','cancel','timeout','error','busy','pop','read'):
        reject(nominal[:2]+[(2,1,name)]+nominal[3:])
    reject(nominal[:2]+[(2,0,'jp')]+nominal[3:])
    reject(nominal[:-1]+[(13,1,'release')])
    reject(nominal+[(7,1,'write')])
    reject(nominal,expected[:-1])
    reject(nominal,expected+b'\0')
    reject(nominal,bytes([expected[0]^1])+expected[1:])
    for s in segments:
        for i in (PAGE-1,PAGE+s.n):
            s.storage[i]^=1
            reject(nominal)
            s.storage[i]^=1
    return rejected

def check():
    source,raw,jpeg=reference()
    assert len(jpeg)==11244 and sha(jpeg)=='0616c63c54d5986c70cfae5659c5be0c561002252068f64fc908fb7729910d36'
    assert sha(raw)=='49112b85cfa8c5614a971e689145d2c64df017f84778dc0d3ec506f45114c6a2'
    assert len(source)==len(raw)==W*H*2==N
    dec=Finish().test('normal',len(jpeg))
    assert dec.code==0 and dec.routes==[(25,5),(18,3)] and not dec.cbr
    assert dec.capacity==ceil_page(len(jpeg))
    target=dec.val(dec.edmac+4)+2*256
    assert dec.address[target+8]==(OUTPUT&~0x40000000)
    inp=Segment(dec.capacity)
    dst=Segment(N)
    dr=inp.replay(dec.rd,jpeg)
    dw=dst.replay(dec.dma[target+12],raw)
    assert not any(inp.data[len(jpeg):])
    # S32 Direct Print control check only. Do not use the synthetic counter
    # or claim the test JPEG came from this simulated encoder.
    enc=Host().trial(w=W,h=H,cap=MAX_JPEG)
    assert enc.routes==[(18,5),(25,3)] and enc.code==0 and not enc.cbr
    assert enc.attempts==[dict(width=W,height=H,read=N,write=MAX_JPEG,offset=0,scale=100)]
    assert enc.val(JP+140)==0x111121
    q=frame('post').q
    mismatch=sum(a!=b for a,b in zip(q[1:65]+q[66:],enc.table(512,128)))
    assert mismatch>0
    erd,ewr=enc.packets[0]
    er=Segment(N).replay(erd,source)
    encoded=Segment(MAX_JPEG)
    ew=encoded.replay(ewr,jpeg)
    assert runs(ewr,MAX_JPEG-1) is None
    assert runs(dec.rd,len(jpeg)) is None
    bad=list(erd)
    bad[5]+=1
    assert runs(tuple(bad),N) is None
    bad=list(dec.dma[target+12])
    bad[3]-=1
    assert runs(tuple(bad),N) is None
    jp=JpegTrial().prepare(geometry=(W,H))
    assert jp.jp_shape[0]==(H<<16)|W
    assert runs(jp.geometry(28),N) is None
    assert dma_count(jp.geometry(28))==N*648
    n=failures(raw,(inp,dst))
    return dict(geometry=[W,H],raw_bytes=N,reference_bytes=len(jpeg),jpeg_sha256=sha(jpeg),
                raw_sha256=sha(raw),source_sha256=sha(source),
                decode=dict(logical=len(jpeg),padded=dec.capacity,write=N,
                            read_segments=dr,write_segments=dw,guarded_storage=len(inp.storage)+len(dst.storage)),
                direct_print=dict(read=N,write_capacity=MAX_JPEG,read_segments=er,
                                  write_segments=ew,dqt_bytes_different=mismatch),
                rejected_bad_maps=5,model_event_orders=6,model_negative_tests=n,
                image_engine='host IJG 10 only',real_driver_authorized=False)

if __name__=='__main__':
    import json
    print(json.dumps(check(),indent=2))
