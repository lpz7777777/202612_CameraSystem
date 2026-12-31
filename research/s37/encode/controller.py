#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""700D.115 DCF request and IRQ replay. Isolated Unicorn only, no device API.

The ARM service remains unmodified. OS services, property values, completion
events and byte counts are synthetic. SHA-256 ties the generated JPEG header
to the thumbnail checked by evidence.py. No ARM pixel generation is assumed.
"""
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / 'research' / stage / 'encode') for stage in ('s36', 's35')]
from segmented import Trial, Hold
from native import Profile, F, header, collect
from dcf import DcfTrial

assert __debug__
TEMPLATE = F.ROM[0x86f5e0:0x86f5e0 + 970]
assert len(TEMPLATE) == 970 and TEMPLATE[:2] == b'\xff\xd8' and TEMPLATE[-2:] == b'\xff\xd9'


class Thumb(Trial, Profile):
    def __init__(self, count, plan, inject):
        # The full-frame replay parent also maps a scratch page that DCF never uses.
        Profile.__init__(self, TEMPLATE)
        self.plan = list(plan)
        self.count = count
        self.scheduled = inject
        self.seen_events = []

    def event(self):
        if self.pending is not None:
            self.inject = self.scheduled
            return super().event()
        assert self.starts == [(22, 0), (28, 4)] and self.segments == [(0, 65536, 0x20000001)]
        assert len(self.deadlines) < 4
        for key in self.plan.pop(0) if self.plan else []:
            if key == 'J':
                self.jp(self.count)
            else:
                channel, code = {'R': (28, 1), 'P': (22, 4), 'W': (22, 1), 'A': (28, 0)}[key]
                self.deliver(channel, code)
            self.seen_events.append((key, self.event_mask))
        return 0 if self.event_mask else 9


def replay(count=13082, plan=('RJP',), case='normal', inject=None):
    h = Thumb(count, plan, inject or {})
    held = False
    try:
        DcfTrial.run(h, case=case, blocks=(65536,))
    except Hold:
        held = True
    return h, held



def trial(name, count=13082, **options):
    h, held = replay(count=count, **options)
    code, result = (None, None) if held else (h.code, h.result)
    if not h.starts:
        assert code == 1 and h.actions == ['resource', 'lock']
        assert not held and not h.cbr and not h.deadlines
    else:
        assert h.routes == [(28, 3), (22, 5)]
        profile = collect(h)
        assert profile['28']['bytes'] == 174960 and profile['22']['bytes'] == 65536
        assert h.sources == [0x30003, 0x30004, 0x30007, 0x30005, 0x30006]
        assert header(h) == TEMPLATE[:589]
        if held:
            assert not h.released and h.cbr and h.cleanup == [(28, None)]
        else:
            assert not h.cbr and h.released and h.resets == [28, 22]
            assert h.cleanup == [(28, 28)]
    complete = bool(not held and code == 0 and count == result and 589 + 2 < count < 65536
                    and h.actions == ['resource', 'lock', 'create', 'start22', 'start28',
                                      'partial22', 'abort28', 'destroy', 'unlock']
                    and h.deliveries == [(28, 1), (22, 4), (28, 0)]
                    and [k for k, _ in h.seen_events] == ['R', 'J', 'P']
                    and h.deadlines in ([5000], [5000, 5000]))
    return dict(name=name, controlled_sequence=complete, code=code, result=result,
                consumed_events=''.join(k for k, _ in h.seen_events), waits=h.deadlines,
                starts=[k for k, _ in h.starts], quarantined=held, cleanup=h.cleanup,
                unlock_called=h.released, registered_remaining=len(h.cbr))


def verify():
    names = {'normal': {}, 'split': dict(plan=('RJ', 'P')),
             'lock_denied': dict(case='lock_failure'), 'unlock_denied': dict(case='unlock_failure'),
             'no_read': dict(plan=('JP',)), 'no_drain': dict(plan=('RJ',)),
             'timeout': dict(plan=()), 'no_jp': dict(plan=('R',)), 'only_jp': dict(plan=('J',)),
             'late_read': dict(plan=('JPR',)), 'double_jp': dict(plan=('RJJ',)),
             'double_drain': dict(plan=('RJPP',)), 'late_full': dict(plan=('RJPW',)),
             'missing_abort': dict(inject={28: []}), 'wrong_abort': dict(inject={28: [1]}),
             'no_bytes': dict(count=0), 'too_short': dict(count=591),
             'capacity': dict(count=65536), 'overflow': dict(count=65537)}
    cases = [trial(k, **opts) for k, opts in names.items()]
    assert [r['name'] for r in cases if r['controlled_sequence']] == ['normal', 'split']
    assert [r['name'] for r in cases if r['quarantined']] == ['missing_abort', 'wrong_abort']
    nd = next(v for v in cases if v['name'] == 'no_drain')
    assert nd['waits'] == [5000, 5000] and nd['code'] == 0 and nd['result'] == 13082
    novel = next(v for v in cases if v['name'] == 'late_full')
    assert novel['starts'] == [22, 28, 22]
    h, _ = replay()
    return dict(source='isolated ARM guest, modeled properties, count and events',
                profile=collect(h), header_sha256=sha256(header(h)).hexdigest(),
                cases=cases, count=len(cases), real_pixel_generation=False,
                device_acceleration_qualified=False)


if __name__ == '__main__':
    print(json.dumps(verify(), indent=2))
