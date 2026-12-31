#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline checks for the original S37.1 six 3244 Canon resize captures. No camera API."""
from hashlib import sha256
from pathlib import Path
from statistics import median
import json

import cv2
import numpy as np
from PIL import Image

assert __debug__
PRIVATE = Path(__file__).resolve().parents[3]/'private/organization'
ROOT = PRIVATE/'s38-tests/resize'
SOURCE = PRIVATE/'s37a-tests/post3244/IMG_3244.JPG'
# Pin these six captures. Later development runs should not alter the comparison.
RUNS = ['261226-'+r for r in ('154343-small','154404-large','154548-small',
                               '154552-large','154556-small','154612-large')]
MODES = {'small': (640,480,27,2**21), 'large': (1632,1088,0,2**22)}


def read(p):
    return json.loads(p.read_text('utf8'))


def sha(b):
    return sha256(b).hexdigest()


def score(y, ref):
    diff = y.astype(np.float64)-ref
    d = np.abs(diff)
    rmse = np.sqrt(np.mean(diff**2))
    def gray(x):
        return cv2.cvtColor(x,cv2.COLOR_RGB2GRAY).astype(np.float64)
    def kernel(x):
        return cv2.GaussianBlur(x,(11,11),1.5)
    a,b = gray(y),gray(ref)
    u,v = kernel(a),kernel(b)
    c1,c2 = 2.55**2,7.65**2
    ssim = ((2*u*v+c1)*(2*(kernel(a*b)-u*v)+c2) /
            ((u*u+v*v+c1)*(kernel(a*a)+kernel(b*b)-u*u-v*v+c2)))
    return dict(mae=round(float(d.mean()),5), rmse=round(float(rmse),5),
                p99=float(np.percentile(d,99)), max=int(d.max()),
                bias_rgb=np.round(diff.mean((0,1)),5).tolist(),
                psnr_db=round(float(20*np.log10(255/rmse)),4),
                ssim_y=round(float(ssim[5:-5,5:-5].mean()),6))


def compare(src, y, mode):
    w,h,border,_ = MODES[mode]
    assert y.shape == (h,w,3)
    # Estimate framing from per-row mean, not from the numerical error minimum.
    row = y.mean((1,2))
    content = np.flatnonzero(row>2)
    assert (content[0],content[-1]) == (border,h-border-1)
    actual = y[border:h-border]
    size = (w,h-2*border)
    def area(img,wh):
        return cv2.resize(img,wh,interpolation=cv2.INTER_AREA)
    intermediate = area(src,(1944,1296))
    fit = area(intermediate,size)
    refs = dict(area_via_1944=fit, area_direct=area(src,size),
                linear_via_1944=cv2.resize(intermediate,size,interpolation=cv2.INTER_LINEAR))
    bad = dict(flip_y=fit[::-1],swap_rb=fit[:,:,::-1],shift_right_1=np.roll(fit,1,axis=1))
    if border:
        bad['stretch_then_crop'] = area(intermediate,(w,h))[border:-border]
    metrics = {key:score(actual,value) for key,value in refs.items()}
    negative = {key:score(actual,value) for key,value in bad.items()}
    assert min(v['mae'] for v in negative.values()) > metrics['area_via_1944']['mae']
    return dict(frame=[w,h],active=list(size),border_per_side=border,
                max_border_row_mean=round(float(max(row[:border].max(),row[-border:].max())),4) if border else None,
                models=metrics,negative=negative)


def budget(dims):
    (nx,ny),(xb,yb),(xa,ya) = dims
    # For these terminal descriptors YA and YB agree or NX or NY is zero.
    return (nx*xa+xb)*(ny*(ya+1)+yb+1)


def trace(folder, mode):
    e = read(folder/'edges.json')
    d = read(folder/'digic.json')
    a = d['header']
    assert a['seq'] == e['seq'] and a['ticks'] == e['ticks'] == 5000
    assert a['period'] == 1000 and a['drops'] == e['summary']['drops'] == 0
    assert all(a[key] == 0 for key in ('rd28','wr22','wr21'))
    assert e['summary']['encode_cb'] == 0
    if mode == 'idle':
        assert not d['rows'] and not a['rd25'] and not a['wr18']
        return dict(ms=5000,channels=0)
    w,h,b,cap = MODES[mode]
    last = d['rows'][-1]
    assert last['rd'] and last['wr'] and (last['read'],last['write']) == (25,18)
    assert budget(last['read_dims']) == 2*w*h and budget(last['write_dims']) == cap
    rows = [x for x in d['rows'] if x['read_dims'][1] == [3888,1295] and x['wr']]
    assert len(rows) == 1 and rows[0]['write_dims'][1] == [w*2,h-2*b-1]
    overlap = rows[0]
    first,end = last['first_tick'],last['last_tick']
    flags = {'R25','W18','r25_irq','w18_irq','jp_irq','warm_defaults'}
    on = [x for x in e['events'] if flags.issubset(x['names'])]
    assert [x['tick'] for x in on] == [first] and e['events'][-1]['tick'] == end+1
    assert last['samples'] == end-first+1
    return dict(tick_us=a['period'],first_r25=d['rows'][0]['first_tick'],
                resize_pair_ticks=[overlap['first_tick'],overlap['last_tick']],
                terminal_pair_ticks=[first,end],terminal_pair_ms=last['samples'],
                sampled_span_ms=end-d['rows'][0]['first_tick']+1,
                read_bytes=budget(last['read_dims']),write_capacity=budget(last['write_dims']),
                state_flags=on[0]['names'],decode_cb_samples=e['summary']['decode_cb'],
                encode_cb_samples=e['summary']['encode_cb'],probe_cpu_us=a['total_us'])


def run():
    source_sha = sha(SOURCE.read_bytes())
    with Image.open(SOURCE) as im:
        src = np.asarray(im.convert('RGB'))
    assert src.shape == (3456,5184,3)
    result = dict(source_sha256=source_sha,source_size=SOURCE.stat().st_size,
                  idle=trace(ROOT/'261226-154323-idle','idle'),groups={})
    for mode in MODES:
        tests = []
        for name in RUNS:
            if not name.endswith(mode):
                continue
            folder = ROOT/name
            report = read(folder/'report.json')
            assert report['mode'] == mode and report['source'] == source_sha
            assert report['release']['1003'] == report['reply']['1003'] == 0x2001
            path = folder/'result.jpg'
            buf = path.read_bytes()
            assert report['bytes'] == len(buf) and buf[:2] == b'\xff\xd8' and buf[-2:] == b'\xff\xd9'
            assert sha(buf) == report['sha256']
            with Image.open(path) as im:
                assert im.format == 'JPEG' and im.mode == 'RGB'
                assert im.layer == [(1,2,1,0),(2,1,1,1),(3,1,1,1)]
                assert report['reply']['1004'] == [*im.size,len(buf)]
                pixels = np.array(im)
                assert sha(pixels.tobytes()) == report['pixel_sha256']
            mem = [report[k]['small'] for k in ('before','after')]
            assert mem[0] == mem[1]
            for k in ('before','after'):
                s = report[k]
                assert s['file'] == 3244 and not any(s[x] for x in ('state','busy','error','queued','io'))
            item = {k:report[k] for k in ('sha256','pixel_sha256','bytes','submit_ms','transfer_ms',
                                          'release_ms','roundtrip_ms')}
            tests.append(dict(name=name,heap=mem,trace=trace(folder,mode) if report['trace'] else None,**item))
        assert len(tests) == 3 and sum(bool(t['trace']) for t in tests) == 2
        assert len({t['sha256'] for t in tests}) == len({t['pixel_sha256'] for t in tests}) == 1
        med = {key:median(t[key] for t in tests) for key in ('submit_ms','transfer_ms','release_ms','roundtrip_ms')}
        result['groups'][mode] = dict(runs=tests,medians=med,measurement=compare(src,pixels,mode))
    (ROOT/'quality.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')


if __name__ == '__main__':
    run()
