#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run from project root under the S38 WSL environment."""
import json
from hashlib import sha256
from first import ROOT,OUT,take
from bands import prove_bands
from play import Decode
from chain import Chain

def decoder_cases():
    paths=sorted((ROOT/'private/studio-link/samples').glob('*/source.JPG'))
    for path in paths:
        blob=path.read_bytes()
        for chunk in [262144,524288,1048576]:
            result=Decode().test(blob,(5184,3456),chunk=chunk,early=False)
            assert result['W18']==35831808 and result['output']==[5184,3456]
            assert result['chunks']==(len(blob)+chunk-1)//chunk
            yield dict(name=path.parent.name,**result)
    blob=(ROOT/'private/studio-link/samples/20261226-161324-423801/source.JPG').read_bytes()
    for scale in (1,2,4,8):
        for late in (False,True):
            w,h=5184//scale,3456//scale
            result=Decode().test(blob,(5184,3456),hints=(5184,56),early=late,
                                 scale=(scale,1,scale,1),pitch=w)
            assert result['W18']==w*h*2 and result['output']==[w,h]
            yield dict(name='3245-full-header-small-hint',**result)
    for chunk in (4096,32768,114688):
        for late in (False,True):
            result=Decode().test((OUT/'first.jpg').read_bytes(),(5184,56),chunk=chunk,early=late)
            assert result['W18']==580608 and result['R25']==114688
            assert result['output']==[5184,56]
            yield dict(name='3245-first',**result)

def record(name,rows):
    rows=list(rows)
    (OUT/(name+'.jsonl')).write_text(''.join(json.dumps(r)+'\n' for r in rows))
    print('PASS',name,len(rows),flush=True)

def compact_cases():
    for kind in (-1,0,1,2):
        result=Chain().chain(kind,chunk=147456,capacity=147456,cap=409600)
        assert result['n']==112376 and result['R25']==147456 and result['W18']==580608
        assert result['dispatch']==[18,1,9]+[7,9]*12 and result['callback']==[0]*13
        assert result['shutdowns']==1 and result['ref']==0 and result['suspend']==65536
        assert all(row['dma'][0][-1]==409600 and row['dma'][1][-1]==82944 for row in result['records'])
        print('PASS compact kind',kind,flush=True)
        yield result

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Assertions required')
    OUT.mkdir(parents=True,exist_ok=True)
    source=ROOT/'private/studio-link/samples/20261226-161324-423801/source.JPG'
    first,info=take(source)
    assert info['jpg_sha256']=='06aeed75f21f217a0355de22ef2375e9c5ef71f2143f63089c1c63bfe27deec1'
    (OUT/'first.jpg').write_bytes(first)
    (OUT/'first.json').write_text(json.dumps(info,indent=2))
    record('bands',prove_bands())
    assert sha256((OUT/'first.uyvy').read_bytes()).hexdigest()=='8671c8e09f2ecc9c841251ccb2b29b4979c5bbaf33bc6b7680b3b2dfe7b9eb02'
    record('arm',decoder_cases())
    record('chain',(Chain().chain(kind) for kind in (-1,0,1,2)))
    record('compact',compact_cases())
