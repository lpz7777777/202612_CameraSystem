#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reconcile passive JP byte counters, segment capacities and original streams.

WSL only. The isolated ARM guest sees simulated notifications and observed
lengths. It cannot read or write camera memory or consume the image data.
"""
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / 'research/s36/encode'), str(ROOT / 'tools')]
from segmented import Trial, ACTIVE, RENEW
from check_s21_preview import parse, stream

assert __debug__
HISTORY = ('20261223-002122-281526', '20261223-002238-400577', '20261223-002540-696302')
FULL = [[8, 215], [1152, 7], [1152, 7]]
SMALL = [[32, 431], [48, 2], [120, 2]]


def capacity(dims):
    a, b, c = dims
    assert a == c == [0, 0] and b[0] > 0 and b[1] >= 0
    return b[0] * (b[1] + 1)


def check_phase(rows, edge, lo, hi, length, payload=None):
    stages = sorted((r for r in rows if r['read'] == 28 and r['write'] == 22
                     and r['read_dims'] == FULL and lo < r['first_tick'] < hi),
                    key=lambda r: r['first_tick'])
    assert stages and all(r['rflags'] == 0x20040000 and r['last_tick'] <= hi for r in stages)
    assert all(a['last_tick'] < b['first_tick'] for a, b in zip(stages, stages[1:]))
    caps = [capacity(r['write_dims']) for r in stages]
    assert sum(caps[:-1]) < length < sum(caps)
    assert [r['wflags'] for r in stages] == [ACTIVE] + [RENEW] * (len(caps) - 1)
    # Build the chronological input/output timeline from independent traces.
    active = False
    starts = []
    for row in edge['events']:
        if not lo < row['tick'] < hi:
            continue
        now = {'R28', 'W22', 'W21', 'encode_cb'} <= set(row['names'])
        if now and not active:
            starts.append(row['tick'])
        active = now
    assert len(starts) == 2 and starts[0] == stages[0]['first_tick']
    renew = [r['first_tick'] for r in stages[1:]]
    assert starts[1] not in renew
    h = Trial().prepare(blocks=tuple(caps))
    for tick in sorted(renew + starts[1:]):
        if tick == starts[1]:
            h.handoff()
        else:
            h.deliver(22, 1)
    h.jp(length)
    h.deliver(22, 4)
    assert h.actions.count('notify4') == 1 and not h.val(h.slots[22] + 4)
    reported = h.teardown()
    assert reported == length and not h.cbr and h.cleanup == [(28, 28), (21, 21)]
    assert h.segments == [(i, cap, stages[i]['wflags']) for i, cap in enumerate(caps)]
    used = caps[:-1] + [length - sum(caps[:-1])]
    splits = []
    if payload is not None:
        assert len(payload) == reported
        # Length and byte identity come from the matching local file. No
        # segment contents were read back from the camera's DMA buffers.
        cursor = 0
        for size in used:
            splits.append(payload[cursor:cursor + size])
            cursor += size
        assert cursor == len(payload) and b''.join(splits) == payload
    return dict(w22_caps=caps, predicted_used=used, r28_edges=starts, w22_renew=renew,
                counter_tick=hi, observed_length=length, guest_returned=reported,
                payload_sha256=sha256(payload).hexdigest() if payload else None,
                segmented=len(caps) > 1, sampled_payload_bytes=False, all_vectors_simulated=True)


def run(name):
    root = ROOT / 'private/studio-link/samples' / name
    edge, digic, pix, job = [json.loads((root / (k + '.json')).read_text('utf-8-sig'))
                             for k in ('edges', 'digic', 'pixels', 'task')]
    assert edge['seq'] == digic['header']['seq'] == pix['seq']
    assert not edge['counter_drops'] and not edge['summary']['drops'] and not digic['header']['drops']
    rows = [r for r in digic['rows'] if r['rd'] and r['wr']]
    (a, raw_len), (b, jpeg_len), (c, thumb1), (d, preview_len), (e, thumb2) = edge['counters']
    assert a < b < c < d < e and thumb1 == thumb2
    payload = preview = None
    if name not in HISTORY:
        raw = (root / 'source.CR2').read_bytes()
        jpg = (root / 'source.JPG').read_bytes()
        assert job['task']['rd'] == len(jpg)
        payload = stream(jpg)
        spans, _ = parse(raw)
        preview = raw[slice(*spans[0])]
        assert spans[3][1] - spans[3][0] == raw_len and spans[1][1] - spans[1][0] == thumb1
        assert len(payload) == jpeg_len and len(preview) == preview_len
    first = check_phase(rows, edge, a, b, jpeg_len, payload)
    second = check_phase(rows, edge, c, d, preview_len, preview)
    later = sorted((r for r in rows if r['read'] == 25 and r['write'] == 18
                    and r['write_dims'] == SMALL and r['first_tick'] > e),
                   key=lambda r: r['first_tick'])
    rd = [capacity(r['read_dims']) for r in later]
    caps = second['w22_caps']
    assert rd and rd[:-1] == caps[:-1] and 0 < rd[-1] <= caps[-1]
    assert sum(rd[:-1]) < preview_len <= sum(rd)
    alternatives = [k for k in (32, 128, 512, 1024, 2048, 4096, 8192, 16384, 32768, 65536)
                    if (preview_len + k - 1) // k * k == sum(rd)]
    return dict(file=pix['file'], history=name in HISTORY, unstable=digic['header']['unstable'],
                full=first, preview=second, r25_segments=rd, apparent_padding=sum(rd) - preview_len,
                compatible_alignments=alternatives, controller_only=True)


if __name__ == '__main__':
    results = [run(n) for n in HISTORY + tuple(sys.argv[1:])]
    print(json.dumps(results, indent=2))
