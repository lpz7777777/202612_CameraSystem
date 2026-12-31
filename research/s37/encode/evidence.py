#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Connect five sampled JP sizes to the same 700D exposure. No device access."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

if __package__:
    from . import match
    from .baseline import check, parse, app_bytes
else:
    import match
    from baseline import check, parse, app_bytes

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
from cr2_preview_probe import parse as cr2

# Header recovered independently from the local S35 DCF property model.
HEADER = '09845025b01a04473201a3ca249d7b44f4becfe0833f358e5889261d4e12a734'
HISTORY = {3233: '20261223-002122-281526', 3234: '20261223-002238-400577',
           3236: '20261223-002540-696302'}


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def thumbnail(thumb):
    frame = parse(thumb, (160, 120))
    coeff = frame.coefficients()
    rebuilt = frame.header + frame.repack(coeff) + b'\xff\xd9'
    y = match.pixels(coeff, frame.qt)[:, :2].reshape((15, 20, 8, 8))
    y = y.transpose((0, 2, 1, 3)).reshape((120, 160))
    with Image.open(BytesIO(thumb)) as image:
        image.draft('YCbCr', image.size)
        check(image.mode == 'YCbCr', 'Pillow native YCbCr unavailable')
        decoded = np.asarray(image)
    diff = np.abs(y - decoded[:, :, 0])
    header_match = len(frame.header) == 589 and sha256(frame.header).hexdigest() == HEADER
    return dict(bytes=len(thumb), mcu_count=len(coeff), coefficients=int(coeff.size),
                sha256=sha256(thumb).hexdigest(), header_sha256=sha256(frame.header).hexdigest(),
                header_matches_arm=header_match, entropy_bytes=len(frame.scan),
                repacked_exactly=rebuilt == thumb, pillow_luma_max=int(diff.max()),
                pillow_luma_mae=match.num(diff.mean()), pillow_luma_equal=int((diff == 0).sum()),
                consistent=bool(header_match and rebuilt == thumb and diff.max() <= 1))


def dcf_trace(rows, events, counters):
    found = [r for r in rows if r['rd'] and r['wr'] and r['read'] == 28 and r['write'] == 22
             and r['read_dims'] == [[0, 0], [360, 485], [0, 0]]
             and r['write_dims'] == [[0, 0], [32, 2047], [0, 0]]
             and r['rflags'] == 0x20040000 and r['wflags'] == 0x20000001]
    out = dict(rows=len(found), supported=False)
    if len(found) != 1 or len(counters) != 5:
        return out
    row = found[0]
    starts = [row['first_tick'], row['last_tick']]
    ends = [counters[i][0] for i in (2, 4)]
    checks = []
    for start, end in zip(starts, ends):
        at = [z for z in events if z['tick'] <= start]
        before = [z for z in events if z['tick'] < start]
        after = [z for z in events if end <= z['tick'] <= end + 2]
        checks.append(dict(
            armed=bool(before and 'encode_cb' in before[-1]['names']),
            paired=bool(at and {'R28', 'W22', 'encode_cb', 'jp_irq'} <= set(at[-1]['names'])
                        and 'W21' not in at[-1]['names']),
            until_count=end - start,
            default_after=any('jp_defaults' in z['names'] and
                              not {'R28', 'W22', 'encode_cb'}.intersection(z['names']) for z in after)))
    out.update(samples=row['samples'], start_ticks=starts, counter_ticks=ends, checks=checks)
    out['supported'] = bool(row['samples'] >= 2 and starts[0] < ends[0] < starts[1] < ends[1]
                            and all(v['paired'] and v['default_after'] and v['until_count'] <= 3
                                    for v in checks))
    return out


def analyze(folder, jpg, raw, data=None, archived=False):
    """Archived records have developed JPEG/CR2 files, so slots 2 and 4 need special handling."""
    edge, digic, pix, job = (read(folder / (k + '.json')) for k in ('edges', 'digic', 'pixels', 'task'))
    task = job['task']
    n = pix['file']
    check(edge['seq'] == digic['header']['seq'] == pix['seq'], 'trace ID differs')
    check(task['photo'].upper() in (f'IMG_{n:04}.JPG', f'_MG_{n:04}.JPG') and task['code'] == 'E00',
          'task shot differs or incomplete')
    if data is not None:
        check(data.get('file') == n and data.get('seq', pix['seq']) == pix['seq'] and
              data.get('serial', pix['serial']) == pix['serial'], 'R28 evidence ID differs')
    sample_match = None
    if data is not None and (folder / 'blocks.json').is_file():
        state = read(folder / 'blocks.json')
        check(all(state[key] == pix[key] for key in ('seq', 'serial', 'file'))
              and state['jpg'] == len(jpg) and state['raw'] == len(raw), 'block identity differs')
        check(not (state['mask'] & state['fail']), 'invalid block state')
        expected = {(320 + 640 * (i % 8), 104 + 216 * i): i
                    for i in range(16) if state['mask'] & (1 << i)}
        measured = {(v['x'], v['y']): v for v in data['blocks']}
        check(expected.keys() == measured.keys() and len(expected) == len(data['blocks']),
              'fixed capture and MCU map differ')
        same = []
        for pos, i in expected.items():
            valid = (pix['mask'][i // 8] >> (i % 8)) & 1
            word = int.from_bytes(bytes.fromhex(measured[pos]['uyvy'][:8]), 'little')
            same.append(bool(valid and word == pix['yuv'][i * 8 + i % 8]))
        sample_match = dict(count=len(same), equal=sum(same), all_equal=bool(same and all(same)))
    spans, _ = cr2(raw)
    check(len(spans) == 4, 'expected 4 CR2 image spans')
    preview, thumb, _, lossless = [raw[slice(*s)] for s in spans]
    check(lossless[:2] == b'\xff\xd8' and lossless[-2:] == b'\xff\xd9', 'RAW boundaries')
    app = app_bytes(jpg)
    proper = task['rd'] if archived else len(jpg)
    same_thumb = thumb in jpg[2:2 + app] if not archived else None
    slot = [len(lossless), proper - app, len(thumb), None if archived else len(preview), len(thumb)]
    counters = edge['counters']
    observed = [v[1] for v in counters]
    labels = ['CR2_RAW', 'JPEG_non_APP', 'DCF_1', 'CR2_preview', 'DCF_2']
    matches = [None if v is None else i < len(observed) and observed[i] == v
               for i, v in enumerate(slot)]
    times = [v[0] for v in counters]
    clean = bool(len(observed) == 5 and len(set(times)) == 5 and times == sorted(times)
                 and not edge['counter_drops'] and not edge['summary']['drops'] and
                 not digic['header']['drops'] and task['rd'] == proper)
    dcf = dcf_trace(digic['rows'], edge['events'], counters)
    check_thumb = thumbnail(thumb)
    out = dict(
        method='s37-jp-binding-v1', file=n, seq=pix['seq'], archived=archived,
        labels=labels, observed=observed, expected=slot, matches=matches,
        ticks=times, trace_complete=clean, full_jpeg_bytes=proper, app_bytes=app,
        jpeg_thumb_matches_cr2=same_thumb, thumbnail=check_thumb, dcf_trace=dcf,
        prior_sample_words=sample_match,
        all_five_lengths_match=bool(not archived and clean and all(matches)),
        raw_sha256=sha256(lossless).hexdigest(), sampled_ownership_proven=False,
        autonomous_encode_proven=False, device_acceleration_qualified=False)
    if data is not None and data['blocks']:
        check(not archived, 'R28 must be compared to original files')
        out['external'] = match.compare(data, jpg)
        out['embedded'] = match.compare(data, preview)
        out['distinct_tables'] = out['external']['table_sha256'] != out['embedded']['table_sha256']
        out['both_sample_sets_supported'] = bool(out['distinct_tables'] and
                                                 (sample_match is None or sample_match['all_equal']) and
                                                 out['external']['supported'] and out['embedded']['supported'])
    return out


def historical():
    reports = []
    for n, name in HISTORY.items():
        folder = ROOT / 'private/studio-link/samples' / name
        stage = ROOT / 'private/organization/s36a-tests' / f'post{n}'
        jpg, raw = ((stage / f'IMG_{n}.{ext}').read_bytes() for ext in ('JPG', 'CR2'))
        reports.append(analyze(folder, jpg, raw, archived=True))
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?')
    parser.add_argument('jpeg', type=Path, nargs='?')
    parser.add_argument('raw', type=Path, nargs='?')
    parser.add_argument('--samples', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--history', action='store_true')
    args = parser.parse_args()
    if args.history:
        check(not any((args.folder, args.jpeg, args.raw, args.samples)), 'use historical inputs only')
        rows = historical()
    else:
        check(args.folder and args.folder.is_dir(), 'specify a trace folder')
        jpg = args.jpeg or args.folder / 'source.JPG'
        raw = args.raw or args.folder / 'source.CR2'
        samples = args.samples or args.folder / 'r28.json'
        data = read(samples) if args.samples or samples.exists() else None
        rows = [analyze(args.folder, jpg.read_bytes(), raw.read_bytes(), data)]
    body = json.dumps(rows if args.history else rows[0], indent=2) + '\n'
    if not args.output:
        print(body, end='')
        return
    output = args.output.resolve()
    check(output.suffix.lower() == '.json' and not output.exists(), 'use a new JSON output path')
    with output.open('x', encoding='utf-8') as target:
        target.write(body)
    for r in rows:
        print(r['file'], r['matches'], 'thumb', r['thumbnail']['consistent'],
              'timing', r['dcf_trace']['supported'])
        for key in ('external', 'embedded'):
            if key in r:
                print(key, r[key]['status'], r[key]['overall'])


if __name__ == '__main__':
    main()
