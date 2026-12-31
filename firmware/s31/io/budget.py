#!/usr/bin/env python3
"""Replay the aligned batch geometry for 3199 without an original CR2 backup.

Only file sizes, the published header, and an existing log are read. The old
RGB offset is unknown. Enumerate all possible dword-aligned sector offsets.
This is an operation-count model, not a timing or photo-integrity test.
"""
import json
from collections import Counter
from pathlib import Path
import struct

live=Path(__file__).resolve().parents[3]/'private/organization/s30b-tests/live'
log=json.loads((live/'postlogs.json').read_text(encoding='utf8'))['rows'][-1]
assert log['photo']=='IMG_3199.JPG' and log['raw']==1 and log['cr30']['trim_mask']==0
raw=live/'3199/IMG_3199.CR2'
total=raw.stat().st_size
with raw.open('rb') as f:
    header=f.read(71892)
start,size,rgb=(struct.unpack_from('<I',header,p)[0] for p in (98,122,71682))
jpg=raw.with_suffix('.JPG').stat().st_size
cap=log['chunk']
skip=jpg-size+2
assert (start+size+3)&~3==rgb and 0<skip<cap-512 and jpg==log['wr']

def count(pages,offset):
    groups=blocks=written=0
    for part,end in enumerate((start,jpg,total-rgb+offset)):
        off=offset if part==2 else 0
        lead=0
        while off<end:
            n=min(end-off,cap)
            cut=skip-2 if part==1 and not off else 0
            if part and n==cap:
                n-=(written-cut)&511
            ahead=0
            interior=part and not cut and not written&511
            if interior and not off&3 and off&511 and end-off>=cap:
                n=cap-512
                ahead=512-(off&511)
            if lead:
                n=min(n,cap-512)
            k=min(pages,(end-off)//n) if interior and (n==cap or ahead) else 1
            off+=k*n
            lead=ahead if end-off>=512 else 0
            written+=k*n-cut
            groups+=1
            blocks+=k
        if part==1: written=(written+3)&~3
    assert written==total
    return groups,blocks

def estimate(pages,offset):
    (build,n),(check,m)=count(pages,offset),count(pages-1,offset)
    assert n==m
    return build,check,n

if __name__=='__main__':
    prior=log['cr30']
    reference=(prior['build_runs'],prior['verify_runs'])
    allowed=[p for p in range(0,512,4) if estimate(prior['last_pages'],p)[:2]==reference]
    assert allowed
    print('Observed',reference,'bytes',total,'compatible original RGB offsets',len(allowed),'of 128')
    for pages in (2,4,6,8):
        counts=Counter(estimate(pages,p) for p in allowed)
        print(pages,'pages (build batches, verify batches, data blocks) x offsets',dict(counts))
