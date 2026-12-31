#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify the local 912D responses against encoder tables. Never export pictures."""
from pathlib import Path
import sys
import json
from hashlib import sha256

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'research/s32/encoder'))
from fixture import Host
sys.path.insert(0,str(ROOT/'research/s31/accel'))
import strip_bound as sb

def inspect(data):
    assert data[:2]==b'\xff\xd8' and data[-2:]==b'\xff\xd9'
    pos=2
    blocks=[]
    for tag in (219,192,196,218):
        assert data[pos:pos+2]==bytes((255,tag))
        n=int.from_bytes(data[pos+2:pos+4],'big')
        blocks.append(data[pos+4:pos+2+n])
        pos+=n+2
    q,frame,h,scan=blocks
    assert pos==589
    assert len(q)==130 and len(h)==416
    assert frame[0]==8 and frame[5:]==bytes.fromhex('03012100021101031101')
    assert scan==bytes.fromhex('03010002110311003f00')
    assert b'\xff' not in data[pos:-2].replace(b'\xff\x00',b'\x00')
    return int.from_bytes(frame[3:5],'big'),int.from_bytes(frame[1:3],'big'),q,h

def bounds(core):
    """S31 max-plus bound for 4:2:2 and matching Huffman tables.

    Exponentiation is over path lengths. Missing edges must never become
    reachable. Every MCU contains Y,Y,Cb,Cr. Pad exactly once per image.
    """
    t=sb.tables(core)
    y,c=sb.matrix(t[0],t[16]),sb.matrix(t[1],t[17])
    def row(a,b):
        return [max((a[i]+v for i,v in enumerate(col) if a[i]>=0 and v>=0),default=-1)
                for col in zip(*b)]
    def mul(a,b):
        return [row(v,b) for v in a]
    steps=[mul(mul(y,y),mul(c,c))]
    def maximum(n):
        totals=[0]+[-1]*14
        for idx in range(n.bit_length()):
            if idx>=len(steps):
                steps.append(mul(steps[-1],steps[-1]))
            if n>>idx&1:
                totals=row(totals,steps[idx])
        return max(x+sb.advance(s,'1'*((-len(s))%8))[1] for x,s in zip(totals,sb.states) if x>=0)
    assert maximum(324)==383940
    result=[]
    for width,height in [(160,120),(640,480),(1632,1088),(5184,3456)]:
        entropy=maximum((width//16)*(height//8))
        result.append(dict(width=width,height=height,entropy=entropy,
                           jpeg=591+entropy,aligned4k=(591+entropy+4095)&~4095))
    return result

def check():
    core=sb.parse((ROOT/'private/organization/s30b-tests/live/3199/IMG_3199.JPG').read_bytes()).core
    assert sha256(core).hexdigest()==sb.CORE
    ht=sb.parse((ROOT/'private/organization/s30b-tests/live/3199/IMG_3199.JPG').read_bytes()).ht
    presets=[]
    for k in range(3):
        host=Host().trial(w=160,h=120,cap=196608,kind=k,q=2)
        dht=b''.join(bytes([i])+host.table(addr,n) for i,addr,n in
                     [(0,1024,28),(1,1088,28),(16,1280,178),(17,1536,178)])
        assert dht==ht
        presets.append(b'\x00'+host.table(512,64)+b'\x01'+host.table(576,64))
    matched=[]
    for file in sorted((ROOT/'private/organization/s38-tests/resize').glob('*/result.jpg')):
        w,h,q,dht=inspect(file.read_bytes())
        assert dht==ht
        assert (w,h) in [(640,480),(1632,1088)]
        matched.append(dict(width=w,height=h,table_diffs=[sum(x!=y for x,y in zip(q,p)) for p in presets],
                            all_one=(q==bytes(1)+bytes([1])*129)))
    assert len(matched)>=2
    return dict(resize=matched,limits=bounds(core))
if __name__=='__main__':
    print(json.dumps(check(),indent=2))
