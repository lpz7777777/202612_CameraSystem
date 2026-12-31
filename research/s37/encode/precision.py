#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""S37 real R28 samples, scored against two independently parsed original JPEGs.

No coefficient or camera payload leaves this process. The integer model is
fixed after shot 3237. Subsequent captures are a prospective check, no fitting.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

if __package__:
    from . import baseline, evidence, match
else:
    import baseline, evidence, match

check = baseline.check
num = match.num


def limits(coeff, q):
    """Closed integer numerator intervals for signed round-half-away division."""
    center = coeff.astype(np.int32) * q
    return (center - np.where(coeff > 0, q // 2, (q - 1) // 2),
            center + np.where(coeff < 0, q // 2, (q - 1) // 2))


def tally(prediction, target):
    err = prediction - target
    ac = np.logical_or(prediction != 0, target != 0)
    ac[:, :, 0, 0] = False
    return dict(n=int(err.size), exact=int(np.count_nonzero(err == 0)),
                within_one=int(np.count_nonzero(abs(err) <= 1)),
                max_delta=int(abs(err).max()), positive=int(np.sum(err > 0)),
                negative=int(np.sum(err < 0)), dc_exact=int((err[:, :, 0, 0] == 0).sum()),
                dc_total=int(err[:, :, 0, 0].size), active_ac=int(ac.sum()),
                active_ac_exact=int((err[ac] == 0).sum()),
                by_plane_wrong=[int(v) for v in (err != 0).sum(axis=(0, 2, 3))])


def compare(x, q, target):
    first = np.floor(x + 0.50000000001)
    direct, double = match.nearest(x / q), match.nearest(first / q)
    wrong_0, wrong_1 = direct != target, double != target
    even = np.broadcast_to(q % 2 == 0, x.shape)
    lo, hi = limits(target, q)
    check(np.array_equal((first >= lo) & (first <= hi), ~wrong_1), 'rounding interval logic')
    return dict(
        table_sha256=sha256(q.astype(np.uint8).tobytes()).hexdigest(),
        q_range=[int(q.min()), int(q.max())],
        conventional=tally(direct, target), integer=tally(double, target),
        fixed=int((wrong_0 & ~wrong_1).sum()), added=int((wrong_1 & ~wrong_0).sum()),
        conventional_even_errors=int((wrong_0 & even).sum()),
        conventional_even_outward=int((wrong_0 & even & (abs(target) > abs(direct))).sum()),
        conventional_odd_errors=int((wrong_0 & ~even).sum()),
        conventional_odd_outward=int((wrong_0 & ~even & (abs(target) > abs(direct))).sum()),
        integer_wrong_near_half=int((wrong_1 & (abs(first - x) >= 0.4 - 1e-9)).sum()),
        integer_wrong_by_mcu=[int(v) for v in wrong_1.sum(axis=(1, 2, 3))])


def paired(x, pairs):
    lo0, hi0 = limits(*pairs[0])
    lo1, hi1 = limits(*pairs[1])
    lo, hi = np.maximum(lo0, lo1), np.minimum(hi0, hi1)
    possible = hi >= lo
    first = np.floor(x + 0.50000000001)
    misses = np.maximum(np.maximum(lo - first, first - hi), 0)
    return dict(n=int(first.size), compatible=int(possible.sum()),
                contradictory=int((~possible).sum()), unique_solution=int((hi == lo).sum()),
                compatible_with_first_round=int((misses == 0).sum()),
                within_one_of_first_round=int((possible & (misses <= 1)).sum()),
                max_integer_correction=int(misses[possible].max()) if possible.any() else None,
                dc_compatible=int((misses[:, :, 0, 0] == 0).sum()))


def run(directory):
    read = evidence.read
    data = read(directory / 'r28.json')
    loc, src = match.unpack(data)
    raw = (directory / 'source.CR2').read_bytes()
    jpg = (directory / 'source.JPG').read_bytes()
    trace = read(directory / 'blocks.json')
    pix = read(directory / 'pixels.json')
    check(data['file'] == trace['file'] == pix['file'] and trace['seq'] == pix['seq']
          and trace['serial'] == pix['serial'] and trace['jpg'] == len(jpg)
          and trace['raw'] == len(raw) and not trace['mask'] & trace['fail'], 'shot ID mismatch')
    positions = {(320 + 640 * (i % 8), 104 + 216 * i): i
                 for i in range(16) if (trace['mask'] >> i) & 1}
    check(set(loc) == positions.keys() and len(loc) == len(positions), 'R28 coordinates differ')
    for xy, b in zip(loc, data['blocks']):
        i = positions[xy]
        check(pix['mask'][i // 8] & (1 << (i % 8)) and
              int.from_bytes(bytes.fromhex(b['uyvy'][:8]), 'little') == pix['yuv'][i * 8 + i % 8],
              'independent first word differs')
    preview = raw[slice(*evidence.cr2(raw)[0][0])]
    freq = baseline.DCT @ (src - 128) @ baseline.DCT.T
    # DC has a simpler exact independent expression. Check the transform's normalization.
    check(np.max(abs(freq[:, :, 0, 0] - (src - 128).sum(axis=(-2, -1)) / 8)) < 1e-8,
          'incorrect DC normalization')
    records, pairs = {}, []
    for key, payload in [('external', jpg), ('embedded', preview)]:
        frame = baseline.parse(payload, match.SIZE)
        coeff = frame.coefficients(loc)
        q = frame.qt.astype(np.int32)
        pairs.append((coeff, q))
        records[key] = compare(freq, q, coeff)
        records[key]['jpeg_sha256'] = sha256(payload).hexdigest()
    check(records['external']['table_sha256'] != records['embedded']['table_sha256'],
          'same quantizers')
    return dict(method='s37-paired-integer-v1', file=data['file'], fit_shot=3237,
                holdout=data['file'] != 3237, samples=len(loc), **records,
                integer_intersection=paired(freq, pairs), implements_hardware=False,
                identical_coefficients_proven=False, full_frame_proven=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = run(args.folder)
    body = json.dumps(result, indent=2) + '\n'
    if not args.output:
        print(body, end='')
        return
    check(args.output.suffix.lower() == '.json', 'new JSON path required')
    with args.output.open('x', encoding='utf-8') as f:
        f.write(body)
    for key in ('external', 'embedded'):
        print(key, result[key]['conventional']['exact'], result[key]['integer']['exact'])
    print(result['integer_intersection'])


if __name__ == '__main__':
    main()
