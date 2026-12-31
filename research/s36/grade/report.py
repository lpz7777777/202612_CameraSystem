#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check replay integrity and report bounded hit rates. Does not read images."""
from pathlib import Path
import json,sys
root=Path(__file__).resolve().parents[3]
p=Path(sys.argv[1])
expected={x['number']:x['jpeg_sha256'] for x in json.loads((root/'firmware/s36/accel/measurements.json').read_text())['photos']}
expected[3200]=json.loads((root/'firmware/s36/accel/frame3200.json').read_text())['s36']['sha256']
groups=['rgb','rgb_halo','rgb_halo_detail']
results={}
for n in (3200,3163,3171):
    rows=(p/f'probe-{n}.log').read_text().replace('\\n','\n').splitlines()
    assert any('matches_host True' in row for row in rows)
    assert 'expected '+expected[n] in rows
    w=next(line.split() for line in rows if line.startswith('FRAME'))
    target=results[n]=dict(zip(w[2::2],map(int,w[3::2])))
    count=target['pixels']
    assert count==5184*3456
    def rate(k): return round(100*k/count,5)
    for row in rows:
        if row.startswith('CACHE'):
            t,k,prev,dm,lru=map(int,row.split()[1:])
            g=target.setdefault(groups[t],dict(neighbor_pct=rate(prev)))
            g[k]=dict(direct_pct=rate(dm),lru_pct=rate(lru))
        elif row.startswith('XOR'):
            k,hits=map(int,row.split()[1:])
            target['rgb'][k]['xor_pct']=rate(hits)
        elif row.startswith('ORACLE'):
            t,k,opt,unique=map(int,row.split()[1:])
            g=target[groups[t]]
            if t==0: assert unique==target['distinct_rgb']
            g.update(infinite_pct=rate(count-unique))
            g[k].update(max_pct=rate(opt))
            assert max(g[k]['direct_pct'],g[k]['lru_pct'],g[k].get('xor_pct',0))<=rate(opt)<=g['infinite_pct']
    for name in groups:
        assert target[name][8]['max_pct']<=target[name][16]['max_pct']<=target[name][32]['max_pct']
print(json.dumps(results,indent=2))
