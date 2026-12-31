#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fault and resource matrix. Run in WSL. Replay of ROM routines, no device I/O."""
import json
from engine import Engine,CASES,F,BASE,CAP,FREE,TRY,QUEUE,Dcf,JpegTrial,IDS,FALLBACK

def resource_matrix(h):
    others={'decode':IDS}
    q=Dcf().run()
    others['dcf']=q.read(*q.t[:2])
    for size in (0,1,2,5,6,15,16):
        q=JpegTrial().prepare(size=size)
        others['capture_'+str(size)]=q.read(*q.t[:2])
    for i,resource in enumerate(h.alt):
        others['id_'+str(i)]=(resource,)
    matched={}
    for name,resources in others.items():
        h.run35(contender=resources)
        assert h.rejected=='conflict' and not h.held and not h.cbr and not h.irq
        assert not h.regs and not h.actions and not h.starts and not h.dispatch
        assert h.call34(FREE,h.other)==0 and not h.busy34()
        assert h.call34(TRY,h.handle)==0
        assert h.call34(TRY,h.other)==13 and h.busy34()==sorted(h.alt)
        assert h.read(QUEUE,2)==(QUEUE,QUEUE)
        assert h.call34(FREE,h.handle)==0 and not h.busy34()
        matched[name]=[len(resources),len(set(resources)&set(h.alt))]
    # Confirm that an unrelated reservation is not silently released.
    independent=next(r for r in IDS if r not in h.alt)
    extra=h.make([independent])
    assert h.call34(TRY,extra)==0 and h.call34(TRY,h.handle)==0
    assert h.call34(FREE,h.handle)==0 and h.busy34()==[independent]
    assert h.call34(FREE,extra)==0 and not h.busy34()
    return matched

def snapshot(h):
    if h.held:
        assert h.val(h.handle+4)==2 and h.busy34()==sorted(h.alt)
        assert 'unlock' not in h.actions and not h.release34 and len(h.cbr)==6
    else:
        assert h.done and not h.cbr and not h.busy34()
        assert all(h.read(s+8,3)==(FALLBACK,)*3 for s in h.slots.values())
        assert h.release34==[(p,ch) for ch in (28,22) for p in (0x11480,0x11c70)]
    assert h.limit_wait==30000 and h.deadlines==[40 if h.protected else 30000]
    return dict(held=bool(h.held),result=h.code,length=h.result if h.done else None,
                control_accepted=h.accepted(),observed=h.confirmed,old_rejected=h.old,
                cancelled=h.cancelled,timeout=h.timeout)

def run():
    h=Engine()
    matrix=resource_matrix(h)
    tests={}
    for case in CASES:
        n=CAP if case in ('full','reverse_full') else 11244
        s=tests[case]=snapshot(h.run35(case=case,count=n))
        assert s['control_accepted']==(case=='normal')
    assert tests['old_request']['old_rejected']==2
    for n in (0,607,608,128587,128588,CAP):
        s=tests['length_'+str(n)]=snapshot(h.run35(count=n))
        assert s['control_accepted']==(607<n<=128587)
    plain={}
    for case in ('normal','missing_read','missing_write','timeout','cancel','cancel_no_irq','cancel_after_jp','full','old_irq'):
        h.run35(case=case,count=CAP if case=='full' else 11244,protected=False)
        plain[case]=snapshot(h)
    assert plain['missing_read']['result']==plain['cancel']['result']==plain['full']['result']==0
    assert tests['old_irq']['observed']==tests['normal']['observed'] and tests['old_irq']['held']
    return dict(physical=False,pixels_verified=False,cap=CAP,layout=[1728,8],
                requested_wait=30000,model_wait=40,lock_pairs=2*len(matrix),
                resource_counts_common=matrix,without_callback_tags=plain,
                simulated_drain_only=True,protected=tests)
if __name__=='__main__':
    print(json.dumps(run(),indent=2))
