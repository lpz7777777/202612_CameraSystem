#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""S33 host-only regression. No firmware build and no camera access."""
import json

import re
import tarfile
from dcf import ROOT, JP, CTX, TRIALS, DcfTrial, word, PENDING
from jpeg import JpegTrial, MASK
from finish import Finish
from single import check as single, runs

def upstream():
    with tarfile.open(ROOT/'vendor/magiclantern-ed3e7c0df.tar.gz') as ar:
        files=[x for x in ar if x.name.endswith(('src/edmac.c','platform/700D.115/stubs.S'))]
        def get(name):return ar.extractfile(next(x for x in files if x.name.endswith(name))).read().decode()
        edmac=get('src/edmac.c')
        stubs=get('platform/700D.115/stubs.S')
    def channels(name):
        row=next(line for line in edmac.splitlines() if name+'_edmacs[]' in line)
        return [int(s,16) for s in re.findall(r'0x[0-9a-fA-F]+',row)]
    assert channels('read')[10]==28 and channels('read')[6]==24
    assert channels('write')[11:14]==[20,21,22]
    for address,name in [(0xff2c7064,'LockEngineResources'),(0xff2c7208,'UnLockEngineResources'),
                         (0x62d8,'take_semaphore'),(0x63c4,'give_semaphore')]:
        assert re.search(r'NSTUB\(\s*0x0*%x,\s*%s\)'%(address,name),stubs,re.I)
    from fixture import ROM
    assert ROM[0x35b0b0:0x35b0e0].split(b'\0')[0].endswith(b'(YuvToJpeg)')
    assert ROM[0x35bf80:0x35bfa0].split(b'\0')[0].endswith(b'(YuvToDcf)')

def dcf():
    h=DcfTrial()
    configs=set()
    for s in TRIALS:
        for v in (0,1,2,7):
            h.run(size=s,variant=v)
            assert h.read(JP+128,4)==((120<<16)|160,0x308,0x30201,0x111121)
            assert h.routes==[(28,3),(22,5)]
            assert h.code==0 and h.result==32768
            configs.add(h.t[0])
    assert len(configs)==9
    summary={}
    for name in ('normal','missing','lock_failure','unlock_failure','timeout','error',
                 'abort','input_abort','only_pop','only_jp','split','mixed','exact',
                 'zero','over','wrap','full_after_jp','cleanup_timeout','multiple'):
        blocks=(65536,32768,16384) if name=='multiple' else (131072,)
        h.run('wrap' if name=='multiple' else name,blocks=blocks)
        assert h.code=={'missing':7,'lock_failure':1,'unlock_failure':1}.get(name,0)
        expect={'normal':32768,'unlock_failure':32768,'only_jp':32768,'split':32768,
                'exact':131072,'zero':0,'over':131073,'wrap':135168,'full_after_jp':32768,
                'cleanup_timeout':32768,'multiple':sum(blocks)+4096}.get(name,PENDING)
        assert h.result==expect and not h.cbr and not h.event_mask and h.val(CTX)==0
        if name in ('lock_failure','missing'):
            assert not h.routes and not h.seen and not h.deadlines
        else:
            assert h.deadlines==[5000]*(2 if name in ('only_jp','split','full_after_jp') else 1)
            assert h.cleanup_waits==[1000] and h.resets==[28,22]
            assert h.actions[-3:]==['abort28','destroy','unlock']
        if name in ('wrap','multiple','full_after_jp'):
            assert h.seen==list(range(len(blocks)))+[0]
        summary[name]=[h.code,None if h.result==PENDING else h.result,h.seen,len(h.deadlines)]
    return dict(configs=32,resource_tables=9,jp=[160,120,'4:2:2'],
                fields=['return','length_or_null','block_indices','waits'],cases=summary)

def jpeg():
    h=JpegTrial()
    data=[]
    gate=[]
    for size in MASK:
        for variant in (0,1,2,7):
            h.prepare(size=size,variant=variant,geometry=(1728,8))
            assert h.jp_shape==((8<<16)|1728,0x308,0x30201,0x111121)
            assert h.routes==[(28,3),(22,5),(21,3)]
            assert h.read(h.t[0],6)==(0x1000a,13,12,0x30003,0x20005,0x20003)
            assert h.actions==['lock','start-requested','start22','start21','start28']
            assert h.code==0
            r,w=h.packet(28),h.packet(21)
            if r:
                assert r[-1]>27648 and not runs(h.geometry(28),27648)
                gate.append('too-large')
            else:
                assert size in (5,6)
                gate.append('unknown')
            if not variant:data.append([size,h.t[1],r,w])
            h.finish(('R','W','JP','P'))
            assert not h.cbr and h.result==32768 and h.resets==[28,22,21]
            assert h.cleanup_waits==[1000,1000]
    assert gate.count('too-large')==20 and gate.count('unknown')==8
    for fault in ('lock_failure','missing'):
        h.prepare(fault)
        assert h.code==0 and not h.routes
        assert h.actions[-4:]==['start-requested','start22','start21','start28']
    h.prepare('cleanup_timeout').finish(('JP','P'))
    assert h.cleanup_waits==[1000,1000] and h.result==32768
    h.prepare().finish(('R','W','JP','P'))
    assert h.result==32768
    h.submit(0).finish(('E',))
    assert h.result==32768 and not h.cbr
    h.prepare().finish(('C',))
    assert h.seen==[0,0]
    h.prepare(geometry=(5184,3456))
    assert h.jp_shape[0]==(3456<<16)|5184
    src=h.geometry(28)
    aux=h.geometry(21)
    w20=tuple(word(i) for i in range(0x90822c,0x90826c,8))
    for i in range(8):
        assert word(0x908228+8*i)==h.val(h.edmac+4)+(4<<8)+12+4*i
    wr20=runs(w20,17915904)
    rd28=runs(src,17915904)
    wr21=runs(aux,155520)
    assert len(wr20)==31104 and len(rd28)==15552 and len(wr21)==3888
    assert all(b-a==576 for a,b in wr20) and all(b-a==1152 for a,b in rd28)
    assert all(b-a==40 for a,b in wr21)
    def raw(packet):return [[v&65535,v>>16] for v in packet[:3]]
    assert h.t[41]==9720
    return dict(configs=28,fields=['selector','resources','R28','W21'],
                geometry_fields=['nx','ny','xb','yb_plus_one','total_bytes'],
                variant_zero=data,read_too_large=20,read_unknown=8,
                lock_failure_start_requested=True,stale_length_after_error=32768,
                full_block_indices=[0,0],coverage_segments=dict(W20=len(wr20),R28=len(rd28),W21=len(wr21)),
                observed_shape_candidates=dict(W20=raw(w20),R28=raw(src),W21=raw(aux)),
                W21_relative_offset=h.t[41])

def decode():
    h=Finish()
    report={}
    for name in ('normal','lock_failure','unlock_failure','header_timeout','header_error',
                 'timeout','jp_only','w_only','abort_jp','jp_abort','jp_pop','jp_complete',
                 'cleanup_failure','read_pending','jp_error'):
        h.test(name)
        assert not h.cbr and h.actions[-2:]==['unlock','finished']
        assert h.deadlines==([(2,30000)] if name.startswith('header') else [(2,30000),(3,30000)])
        assert h.code=={'header_timeout':9,'header_error':3,'timeout':9,'jp_only':9,'w_only':9,
                        'jp_abort':9,'cleanup_failure':9,'jp_error':11}.get(name,0)
        assert h.semaphores and all(n==0 for n in h.semaphores)
        report[name]=[h.code,len(h.semaphores),h.callbacks,len(h.unclaimed)]
    return dict(fields=['callback_code','semaphore_waits','event_bits','unmatched_unreg'],cases=report)

if __name__=='__main__':
    upstream()
    out=dict(scope='700D.115 isolated ARM control, simulated devices and OS, IJG 10 pixels only',
             yuv_to_dcf=dcf(),yuv_to_jpeg=jpeg(),image_play=decode(),single=single())
    print(json.dumps(out,indent=2))
