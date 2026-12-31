#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare 700D natural R28 16×8 samples to the matching original Canon JPEG.

Input {"file":3237,"blocks":[{"x":320,"y":104,"uyvy":"<512 hex digits>"},...]}.
Coordinates are absolute, unrotated, zero-based. This code never reads a camera.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

import numpy as np

if __package__:
    from .baseline import DCT, check, parse, app_bytes
else:
    from baseline import DCT, check, parse, app_bytes

SIZE = (5184, 3456)
CHANNELS = ('Y0', 'Y1', 'Cb', 'Cr')


def num(a):
    return round(float(a), 6)


def unpack(data):
    check(isinstance(data, dict) and type(data.get('file')) is int and
          1 <= data['file'] <= 9999, 'invalid shot number')
    items = data.get('blocks')
    check(type(items) is list and 1 <= len(items) <= 128, 'expected 1..128 measured blocks')
    coordinates, groups = [], []
    for item in items:
        check(type(item) is dict and 'x' in item and 'y' in item and
              type(item.get('uyvy')) is str and re.fullmatch(r'[0-9a-fA-F]{512}', item['uyvy']),
              'expected x, y, and exactly 256 hex-encoded UYVY bytes per sample')
        coordinates.append((item['x'], item['y']))
        groups.append(bytes.fromhex(item['uyvy']))
    packed = np.frombuffer(b''.join(groups), dtype=np.uint8).reshape((-1, 8, 32))
    y = packed[:, :, 1::2]
    cb, cr = packed[:, :, 0::4] ^ 128, packed[:, :, 2::4] ^ 128
    source = np.stack([y[:, :, :8], y[:, :, 8:], cb, cr], axis=1).astype(float)
    return coordinates, source


def predicted(planes, qt):
    return (DCT @ (planes - 128.) @ DCT.T) / qt


def nearest(v):
    # Symmetric ties away from zero. Guard tiny floating error at exact half steps.
    return np.copysign(np.floor(np.abs(v) + 0.50000000001), v).astype(np.int32)


def pixels(coeff, qt):
    return np.clip(np.floor(128.5 + DCT.T @ (coeff * qt) @ DCT), 0, 255)


def errors(source, target):
    return np.abs(source - target)


def score(vals, coeff, residual):
    rounded = nearest(vals)
    delta = np.abs(rounded - coeff)
    active = ((coeff != 0) | (rounded != 0))
    active[..., 0, 0] = False
    ac = delta[active]
    dc = delta[..., 0, 0]
    ok = int(np.count_nonzero(delta == 0))
    return dict(
        coefficients=int(delta.size), exact=ok, exact_ratio=num(ok / delta.size),
        within_one=int((delta <= 1).sum()), max_quant_delta=int(delta.max()),
        dc_count=int(dc.size), dc_exact=int((dc == 0).sum()), dc_max=int(dc.max()),
        active_ac=int(ac.size), active_ac_exact=int((ac == 0).sum()),
        active_ac_beyond_one=int((ac > 1).sum()),
        inside_quant_cell=int((np.abs(vals - coeff) <= .50000001).sum()),
        mae=num(residual.mean()), rmse=num(np.sqrt(np.mean(residual**2))),
        p95=num(np.percentile(residual, 95)), max_pixel_error=int(residual.max()))


def compare(data, jpeg_bytes):
    loc, src = unpack(data)
    frame = parse(jpeg_bytes, SIZE)
    qt = frame.qt
    # Dimensions and alignment are checked for all positions by coefficients().
    check(all(type(x) is type(y) is int for x, y in loc), 'invalid MCU coordinates')
    check(len(loc) == len(set(loc)), 'duplicate sampled MCU')
    n = len(loc)
    controls = {
        'horizontal_mcu': [((x + 16) % SIZE[0], y) for x, y in loc],
        'vertical_mcu': [(x, (y + 8) % SIZE[1]) for x, y in loc],
        'opposite_half': [(x, (y + SIZE[1] // 2) % SIZE[1]) for x, y in loc],
    }
    idx = dict.fromkeys(loc + [p for group in controls.values() for p in group])
    count = len(idx)
    all_coeff = frame.coefficients(list(idx))
    idx = dict(zip(idx, range(count)))
    coeff = all_coeff[:n]
    pix = pixels(all_coeff, qt)
    ref = pix[:n]
    vals = predicted(src, qt)
    err = errors(src, ref)
    overall = score(vals, coeff, err)
    components = {key: score(vals[:, c], coeff[:, c], err[:, c])
                  for c, key in enumerate(CHANNELS)}
    by_mcu = [dict(x=x, y=y, **score(vals[i], coeff[i], err[i])) for i, (x, y) in enumerate(loc)]

    def alt(a, b, obs):
        d = np.abs(nearest(predicted(a, qt)) - obs)
        return dict(mae=num(errors(a, b).mean()), exact=int((d == 0).sum()),
                    beyond_one=int((d > 1).sum()))

    other = {}
    for key, positions in controls.items():
        keys = [idx[p] for p in positions]
        other[key] = alt(src, pix[keys], all_coeff[keys])
    other['swap_cbcr'] = alt(src[:, [0, 1, 3, 2]], ref, coeff)
    unsigned = src.copy()
    unsigned[:, 2:] = (unsigned[:, 2:] + 128) % 256
    other['unsigned'] = alt(unsigned, ref, coeff)
    swapped = src.copy()
    swapped[:, :2] = src[:, :2, :, np.arange(8) ^ 1]
    other['swap_y_pair'] = alt(swapped, ref, coeff)
    other['upside_down'] = alt(src[:, :, ::-1], ref, coeff)
    rotated = [errors(np.roll(src, i, axis=0), ref).mean() for i in range(1, n)]
    med = float(np.median(rotated)) if rotated else 0.
    best = float(min(rotated)) if rotated else 0.
    half = np.array([y >= SIZE[1] // 2 for x, y in loc])
    halves = [dict(count=int(m.sum()), **score(vals[m], coeff[m], err[m]))
              if m.any() else dict(count=0) for m in (~half, half)]
    worst = max(b['mae'] for b in by_mcu)
    # These thresholds are fixed before field capture. Flat scenes remain inconclusive.
    coverage = min(row['count'] for row in halves) >= 4
    spatial = bool(coverage and med >= 8 and overall['mae'] * 2 < med and
                   overall['mae'] + 2 < best and overall['mae'] + 2 < other['opposite_half']['mae']
                   and overall['mae'] <= 6 and worst <= 10)
    color = bool(spatial and other['swap_cbcr']['mae'] - overall['mae'] >= 1 and
                 other['unsigned']['mae'] - overall['mae'] >= 8)
    quant = bool(spatial and overall['dc_max'] <= 2 and overall['active_ac'] >= n * 4
                 and overall['active_ac_beyond_one'] * 100 <= overall['active_ac']
                 and max(b['active_ac_beyond_one'] for b in by_mcu) <= 4)
    consistent = bool(quant and color)
    return dict(
        method='s37-r28-422-v1', file=data['file'], jpeg_sha256=sha256(jpeg_bytes).hexdigest(),
        jpeg_bytes=len(jpeg_bytes), jpeg_size=list(SIZE), jpeg_scan_bytes=len(frame.scan),
        app_bytes=app_bytes(jpeg_bytes), non_app_bytes=len(jpeg_bytes) - app_bytes(jpeg_bytes),
        sample_count=n, sample_bytes=n * 256, sample_format='UYVY signed Cb/Cr, full Y',
        table_sha256=sha256(qt.astype(np.uint8).tobytes()).hexdigest(),
        overall=overall, components=components, halves=halves, blocks=by_mcu,
        controls=other, rotation_median_mae=num(med) if rotated else None,
        rotation_best_mae=num(best) if rotated else None,
        coverage_sufficient=coverage, spatial_supported=spatial, chroma_order_supported=color,
        quantization_supported=quant, supported=consistent,
        status='sample_match' if consistent else 'inconclusive',
        exact_sample_quantization=overall['exact'] == overall['coefficients'],
        nearby_supported=bool(consistent and overall['mae'] + 1 < min(
            other[k]['mae'] for k in ('horizontal_mcu', 'vertical_mcu'))),
        y_order_supported=bool(consistent and overall['mae'] + .25 < other['swap_y_pair']['mae']),
        full_image_proven=False, autonomous_encode_proven=False, device_acceleration_qualified=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('samples', type=Path)
    parser.add_argument('jpeg', type=Path)
    parser.add_argument('output', type=Path, nargs='?')
    args = parser.parse_args()
    data = json.loads(args.samples.read_text(encoding='utf-8-sig'))
    m = re.fullmatch(r'(?:IMG_|_MG_)(\d{4})\.(?:JPG|JPEG)', args.jpeg.name, re.I)
    if m:
        check(isinstance(data, dict) and data.get('file') == int(m[1]), 'shot ID differs from JPEG name')
    report = compare(data, args.jpeg.read_bytes())
    body = json.dumps(report, indent=2) + '\n'
    if args.output:
        check(args.output.suffix.lower() == '.json', 'choose a new JSON output path')
        with args.output.open('x', encoding='utf-8') as f:
            f.write(body)
        print(report['status'], report['sample_count'], report['overall'])
    else:
        print(body, end='')


if __name__ == '__main__':
    main()
