#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reproduce S35 evidence on isolated copies of the original 700D.115 ARM control flow."""
import itertools
import json
from admission import Small,Full,contention
from fence import Fence,STOP,GOOD,EVENTS,WORK_LIMIT,DRAIN_LIMIT,U32

def rom():
    result={}
    for model,label in [(Small,'thumb160'),(Full,'imageplay1728')]:
        rows=result[label]={}
        for case in ('normal','stuck_reset','drop_read','drop_write','wait_error','cross','duplicate','cancel_pixels'):
            r=rows[case]=model().run(case).result()
            assert r['started']==[25,18]
            if case.startswith('drop'):
                assert r['blocked'] and r['code'] is None and r['handle']==2 and r['armed']==6
                assert r['cleanup_waits'][-1]==(25 if case=='drop_read' else 18,0)
            else:
                assert r['handle']==3 and r['armed']==0 and not r['blocked']
                if case in ('normal','stuck_reset','cancel_pixels'):
                    assert r['code']==0
                    if case=='stuck_reset':
                        assert r['reset_code']==[29] and r['reset_spins']==10
                    else:assert r['reset_code']==[0]
                elif case in ('cross','duplicate'):
                    assert r['cleanup_flags']==[[0,1]] and r['drain_notifications']==[25,25]
                    assert r['cleanup_waits'][-1]==(18,int(case=='duplicate'))
                else:
                    assert case=='wait_error' and r['cleanup_flags']==[[0,0]]
    pair=Small().run('normal')
    second=pair.again('normal').result()
    late=pair.again('late_write').result()
    assert second==late and second['code']==0
    result['previous_write_callback']=dict(new_write_delivered=False,previous_write_delivered=True,
            same_handler_and_argument=True,indistinguishable_observations=True,observed=late)
    return result

def lease(start=0):
    h=Fence()
    for k in sorted(GOOD):
        assert not h.begin(start,1,GOOD-{k}) and h.state=='free'
    assert h.begin(start,1,GOOD) and not h.begin(start,2,GOOD)
    return h

def emit(h,events,t=1,cookie=1):
    for e in events:
        h.event(t,cookie,e)
        assert h.state!='accepted'
    return h

def property_tests():
    normal=['read_complete','header','write_complete','jpeg_complete']
    positive=0
    for order in itertools.permutations(normal):
        f=emit(lease(),order)
        emit(f,STOP,2)
        good=order.index('header')<min(order.index('write_complete'),order.index('jpeg_complete'))
        assert f.check_pixels(1,True,True)==good
        assert f.state==('accepted' if good else 'discarded')
        positive+=good
    assert positive==8
    # Every dropped, repeated, cross-delivered or premature stop step.
    n=0
    for i in range(len(STOP)):
        for j in range(len(STOP)):
            if i==j:continue
            h=emit(emit(lease(),normal),STOP[:i]+(STOP[j],)+STOP[i+1:])
            assert h.state=='quarantined' and not h.begin(4,2,GOOD)
            n+=1
        for bad in (STOP[:i]+STOP[i+1:],STOP[:i]+(STOP[i],)+STOP[i:]):
            h=emit(emit(lease(),normal),bad)
            h.timer(1+DRAIN_LIMIT)
            assert h.state=='quarantined' and not h.begin(1+DRAIN_LIMIT,2,GOOD)
            n+=1
    for name in ('reset_failed','guard_fault','lost_owner','unbind_failed','unknown_writer'):
        for i in range(len(STOP)):
            h=emit(emit(lease(),normal),STOP[:i]+(name,)+STOP[i:])
            assert h.state=='quarantined' and not h.begin(5,2,GOOD)
            n+=1
    for i in range(len(STOP)+1):
        h=emit(emit(lease(),normal),STOP[:i]+('cancel',)+STOP[i:])
        assert not h.check_pixels(1,True,True) and h.state=='discarded'
    c=0
    for i in range(4):
        for name in ('cancel','abort','pop','bad-header','service-error'):
            h=emit(lease(),normal[:i]+[name]+normal[i:])
            emit(h,STOP)
            assert h.state=='discarded' and not h.check_pixels(1,True,True)
            c+=1
    for i in range(4):
        h=emit(lease(),normal[:i]+normal[i+1:])
        if i==1:
            assert h.note=='early-data'
        else:h.timer(WORK_LIMIT)
        assert h.state=='stopping'
        emit(h,STOP,(h.start+1)&U32)
        assert h.state=='discarded' and not h.check_pixels(1,True,True)
    # Callbacks from a previous generation do not complete or extend current work.
    f=lease()
    emit(emit(f,normal),STOP)
    assert f.check_pixels(1,True,True)
    assert not f.begin(2,1,GOOD)
    assert f.begin(2,2,GOOD)
    emit(f,['header','read_complete','jpeg_complete'],3,2)
    emit(f,['write_complete']+list(STOP),4,1)
    assert f.state=='decoding' and f.stale==len(STOP)+1 and 'write_complete' not in f.observed
    f.timer(WORK_LIMIT+2)
    assert f.state=='stopping'
    emit(f,STOP,WORK_LIMIT+3,2)
    assert f.state=='discarded' and not f.check_pixels(2,True,True)
    assert f.begin(500,U32,GOOD)
    emit(emit(f,normal,501,U32),STOP,502,U32)
    assert f.check_pixels(U32,True,True) and not f.begin(505,1,GOOD)
    for complete,verified in itertools.product((True,False),repeat=2):
        f=emit(emit(lease(),normal),STOP)
        assert not f.check_pixels(2,True,True)
        assert f.check_pixels(1,complete,verified)==(complete and verified)
    for start in [0,1,U32-12,U32-WORK_LIMIT,U32]:
        f=lease(start)
        for elapsed,state in ((WORK_LIMIT-1,'decoding'),(WORK_LIMIT,'stopping'),
                       (WORK_LIMIT+DRAIN_LIMIT-1,'stopping'),(WORK_LIMIT+DRAIN_LIMIT,'quarantined')):
            f.event((start+elapsed)&U32,0,'header')
            assert f.state==state
        f=lease(start)
        f.timer((start+WORK_LIMIT+DRAIN_LIMIT)&U32)
        assert f.state=='quarantined'
    return dict(preconditions=len(GOOD),event_orders=24,legal_orders=positive,stop_steps=len(STOP),
                stop_faults=n,cancel_positions=len(STOP)+1,early_errors=c,
                ignored_old_events=len(STOP)+1,clock_origins=5,rollover=True,
                real_dma_control=False,physical_stop_proven=False)

if __name__=='__main__':
    assert __debug__
    print(json.dumps(dict(simulation_only=True,hardware_pixels_verified=False,
                    active_request_allowed=False,outer_admission=contention(),
                    native=rom(),monitor=property_tests()),indent=2))