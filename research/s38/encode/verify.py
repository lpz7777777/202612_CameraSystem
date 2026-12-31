#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Repeatable positive and failure-injection tests for the private encoder."""
from stages import (BASE, CTX, LIMIT, CAP, CFG, SUITE22, JP, R, RESULT, TRY, FREE,
                    OTHER, NORMAL, Boundary, instance, started, word, header)
import json


def check():
    h = instance()
    assert h.managed(h.call34, TRY, h.other) == 0
    assert h.managed(h.call34, TRY, h.handle) == 13
    assert not h.cbr and not h.starts and not h.scripts
    assert h.managed(h.call34, FREE, h.other) == 0
    h.lock()
    assert h.managed(h.call34, TRY, h.other) == 13
    for test in ('internal-mutex','develop-config-after-denial'):
        h = instance()
        try:
            if test == 'internal-mutex':
                h.mutex_wait = True
                h.lock()
            else:
                h.develop = True
                h.write(word(0x4262a8)+44,h.handle)
                h.enter(BASE+0x426390)
        except Boundary as ex:
            assert str(ex) == test
        else:
            raise AssertionError(test)
        assert not h.starts

    failures = []
    for order in ('wrapper','split'):
        for stage,ready in ((1,0x1010000),(2,0x1010000),(0,0),(0,0x10000),(0,0x1000000)):
            h = instance()
            h.lock()
            h.reset_stall,h.ready = stage,ready
            code = h.configure(order=='split') or h.launch(order)
            assert h.polls == (10 if stage else 0)
            starts = [a for a,_ in h.starts]
            if order == 'wrapper':
                assert code == 0 and starts == ([22,28] if stage==1 else [22])
            else:
                assert code & 1 and starts == []
            assert h.busy34() == h.owner
            failures.append(dict(order=order,stall=stage,ready=ready,code=code,dma=starts))

    def snap(h):
        return h.routes,h.starts,h.scripts,h.dma,header(h),h.segments,h.shadow,h.address

    ref = started(order='wrapper',own_abort=False)
    h = started()
    assert snap(h) == snap(ref) and h.regs != ref.regs
    ctx = h.read(CTX,16)
    rounds = []
    for i in range(4):
        if i:
            for key in 'notices starts segments routes actions resets scripts'.split():
                getattr(h,key).clear()  # test instrumentation only, no guest reset
            h.lock()
            assert h.configure() == h.launch() == 0
        h.count += 1
        h.inject_events('RJP')
        assert h.complete() and h.drain_and_stop()
        assert h.read(CTX,16) == ctx and not h.cbr and h.busy34() == []
        assert len(h.scripts)==4
        rounds.append(h.call_cb('candidate'))
    assert rounds == list(range(13083,13087))

    ref.inject_events('RJP')
    ref.scheduled = {28:[]}
    ref.unsafe_baseline = True
    ref.enter(BASE+0x424c84,CFG)
    ref.finish()
    assert ref.cleanup == [(28,None)] and ref.val(RESULT) == ref.count
    assert not ref.busy34()

    bad = ('','R','J','RJ','RP','JP','JRP','JPR','RRJP','RJJPP','RJPP','RWJP','RJWP')
    for seq in bad:
        h = started()
        h.inject_events(seq)
        assert not h.complete()
        if 'W' in seq:
            assert h.val(SUITE22) != 0x20000001
        assert h.busy34() == h.owner and h.cbr
    for n in (0,591,LIMIT['ceiling_bytes']+1,CAP):
        h = started(n)
        h.inject_events('RJP')
        assert not h.complete() and h.ticket()[2]&64
    h = started()
    h.write(JP+0x44,0)
    h.enter(h.irq,irq=True)
    assert h.ticket()[2]&32 and not h.complete()

    for ack in ((),(1,),(4,),(0,0),(1,0)):
        h = started()
        h.inject_events('RJP')
        ok = h.drain_and_stop(ack)
        assert ok == (ack == (1,0))
        assert (not ok) == bool(h.busy34() and h.cbr)
    h = started(order='wrapper',own_abort=False)
    h.inject_events('RXJP')
    assert h.notices == [NORMAL[0],(OTHER,0x78)]
    h = started()
    h.inject_events('RXJP')
    assert h.complete() and h.drain_and_stop() and h.val(CTX+36) == OTHER

    h = started(order='wrapper',own_abort=False)
    h.enter(BASE+0x5f3914,22)
    h.jp(13082)
    assert h.val(SUITE22+4) == h.val(h.slots[22]) == 2
    for seq in ('R','RJ'):
        h = started()
        h.inject_events(seq)
        assert h.call_cb('cancel') == int(seq=='RJ')
        h.enter(BASE+0x5f3914,22)
        h.jp(h.count)
        assert h.val(SUITE22+4) == h.val(h.slots[22]) == 1
        h.deliver(22,4)
        assert h.ticket()[7] == 1   # a late pop aliases abort
        h.deliver(22,0)
        assert h.ticket()[7] == 2 and h.ticket()[2]&16
        assert not h.call_cb('candidate') and h.cbr and h.busy34() == h.owner

    return dict(guest_only=True,real_pixels=False,active_device=False,capacity=CAP,entropy=LIMIT,
                private_ticket_rounds=rounds,rejected_event_orders=bad,startup_faults=failures,
                owner_conflict=13,resource_count=24,register_state_equal=True,write_order_equal=False,
                native_timeout_can_release=True,private_late_jp_suppressed=True,
                abort_alias_requires_physical_evidence=True)


if __name__ == '__main__':
    print(json.dumps(check(),indent=2))
