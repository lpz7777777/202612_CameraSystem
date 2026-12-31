#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bound baseline JPEG strip writes with exact FF stuffing. No camera API."""
from pathlib import Path
from hashlib import sha256
import json,sys
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'research/s29/stripes'))
from stripes import parse
CORE='57dc763b33912ed21975520e18fe4536bd3ae65b6d493b11264aa08b8f1b7d6e'

def tables(core):
    assert sha256(core).hexdigest()==CORE
    p=0
    result={}
    while p<len(core):
        end=p+2+int.from_bytes(core[p+2:p+4],'big')
        if core[p+1]==196:
            ident=core[p+4]
            counts=core[p+5:p+21]
            codes=result[ident]={}
            symbols=iter(core[p+21:end])
            val=0
            for bits,count in enumerate(counts,1):
                for _ in range(count):
                    token=next(symbols)
                    n=token&15
                    codes[token]=format(val,'0%db'%bits)+'1'*n
                    val+=1
                val<<=1
            assert next(symbols,None) is None
        p=end
    assert p==len(core) and sorted(result)==[0,1,16,17]
    for ident,codes in result.items():
        if ident>=16:
            assert set(codes)=={0,240}|{16*i+j for i in range(16) for j in range(1,11)}
        else: assert set(codes)==set(range(12))
    return result

# An incomplete output byte can become FF only when all partial bits are one.
# Set all amplitude bits to one. This never shortens the encoded byte sequence.
states=['']+[v*n for n in range(1,8) for v in '01']
def advance(prefix,s):
    x=prefix+s
    k=len(x)//8
    out=k+sum(x[i:i+8]=='11111111' for i in range(0,8*k,8))
    rest=x[8*k:]
    dst='1'*len(rest) if '0' not in rest else '0'*len(rest)
    return states.index(dst),out

def matrix(dc,ac):
    # Maximum emitted bytes per incoming and outgoing partial byte state.
    dtable=[[advance(s,c) for c in dc.values()] for s in states]
    acts=[[(16 if k==240 else ((k>>4)+1),*advance(s,c)) for k,c in ac.items() if k]
          for s in states]
    eob=[advance(s,ac[0]) for s in states]
    rows=[]
    for d in dtable:
        dp=[[-1]*15 for _ in range(64)]
        for k,v in d:
            dp[0][k]=max(dp[0][k],v)
        for pos in range(63):
            for z,n in enumerate(dp[pos]):
                if n<0: continue
                k,c=eob[z]
                dp[63][k]=max(dp[63][k],n+c)
                for slots,k,c in acts[z]:
                    if pos+slots<=63:
                        row=dp[pos+slots]
                        if row[k]<n+c: row[k]=n+c
        rows.append(dp[63])
    return rows

def total(core):
    t=tables(core)
    y,c=matrix(t[0],t[16]),matrix(t[1],t[17])
    sizes=[]
    costs=[0]+[-1]*14
    tail=[advance(s,'1'*((-len(s))%8))[1] for s in states]
    for n in range(1,324*4+1):
        for m in (y,y,c,c):
            costs=[max(costs[a]+m[a][b] for a in range(15) if costs[a]>=0 and m[a][b]>=0)
                   for b in range(15)]
        if n%324==0:
            body=max(v+t for v,t in zip(costs,tail))
            size=body+len(core)+4
            sizes.append(dict(height=n//324*8,entropy_cap=body,without_APP=size,aligned_4k=(size+4095)&~4095))
    return sizes

if __name__=='__main__':
    if not __debug__: raise ValueError('run with assertions')
    files=[ROOT/'private/organization/s29a-field/card/DCIM/100CANON/IMG_3178.JPG',
           ROOT/'private/organization/s30b-tests/live/3199/IMG_3199.JPG']
    data=[parse(p.read_bytes()) for p in files if p.is_file()]
    core=data[0].core
    assert all(x.core==core for x in data)
    # Independent concatenation check, including partial FF stuffing.
    import random
    r=random.Random(31)
    for _ in range(2048):
        state=0
        count=0
        bits=''
        for _ in range(7):
            n=r.randrange(1,27)
            part=format(r.getrandbits(n),'0%db'%n)
            state,v=advance(states[state],part)
            count+=v
            bits+=part
        bits+='1'*((-len(bits))%8)
        count+=advance(states[state],'1'*((-len(states[state]))%8))[1]
        out=int(bits,2).to_bytes(len(bits)//8,'big')
        assert count==len(out)+out.count(b'\xff')
    print(json.dumps(dict(profile=CORE,inputs=len(data),prefix_and_EOI=len(core)+4,bounds=total(core)),indent=2))
