#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Summarize exact colour regressions from compare.sh."""
from pathlib import Path
import sys
import json
import hashlib
import re
from collections import Counter

base = Path(__file__).resolve().parent
path = Path(sys.argv[1]) if len(sys.argv) > 1 else base/'measurements'
total=[0,0,0,0]
elapsed=0
counts=[Counter(),Counter()]
card=base.parents[2]/'private/organization/s27-field/card'
archive=(card/'ML/FILM/S27.LOG').read_text().splitlines()
print('| 照片 | S27 实机 LUT（ms） | S27 调色指令 | S28 调色指令 | 调色降幅 | 整链降幅 |')
print('| --- | ---: | ---: | ---: | ---: | ---: |')
def report(title,t,millis):
    ca,cb,ta,tb=t
    print(f'| {title} | {millis:,} | {ca:,} | {cb:,} | {100*(1-cb/ca):.2f}% | {100*(1-tb/ta):.2f}% |')

for n in range(3163,3172):
    rows=[json.loads((path/f'{v}-{n}.json').read_text()) for v in ('ref','new')]
    frame=f'100CANON/IMG_{n}.JPG'
    film=1
    record,=[s for s in archive if f'IMG_{n}.JPG' in s and ' E00 ' in s]
    fields=dict(re.findall(r'(\w+)=([^ ]+)',record))
    assert int(fields['film'])==film and int(fields['lut'])==rows[0]['s27_ms']
    assert fields['alloc'].split('/')[0]=='3' and int(fields['kb'])==256
    assert rows[0]['jpg_sha256']==rows[1]['jpg_sha256']
    assert hashlib.sha256((card/'DCIM'/frame).read_bytes()).hexdigest()==rows[0]['jpg_sha256']
    for key,file in [('base_sha256',card/'ML/FILM/BACKUP'/frame),
                     ('bin_sha256',card/'ML/FILM'/f'{film:02d}.BIN')]:
        assert hashlib.sha256(file.read_bytes()).hexdigest()==rows[0][key]==rows[1][key]
    assert all(row['film']==film and row['arena_kib']==256 for row in rows)
    assert all(row['rgb_bytes']==3*(5184*3456+160*120) for row in rows)
    assert rows[0]['rgb_sha256']==rows[1]['rgb_sha256']
    assert rows[1]['functions']['sf26_detail']>0
    assert all(r['layers']==[11,11,11] for r in rows)
    terms=[sum(v for k,v in r['functions'].items() if k.startswith(('sf','film_'))) for r in rows]
    metrics=terms+[r['total'] for r in rows]
    assert rows[0]['s27_ms']==rows[1]['s27_ms']
    elapsed+=rows[0]['s27_ms']
    # One fewer radius-zero box call per band also saves a division.
    # Count the shared libgcc helper outside both colour totals.
    overhead=[r['total']-t-r['functions']['__udivsi3'] for r,t in zip(rows,terms)]
    assert overhead[0]==overhead[1], 'unrelated instruction count changed'
    assert rows[0]['functions']['__udivsi3']-rows[1]['functions']['__udivsi3']==864
    for c,r in zip(counts,rows):
        c.update(r['functions'])
    report(n,metrics,rows[0]["s27_ms"])
    total=[a+b for a,b in zip(total,metrics)]
report("合计",total,elapsed)

print()
print('| 九张合计 | S27 指令 | S28 指令 | 降幅 |')
print('| --- | ---: | ---: | ---: |')
for label,keys in [
    ('纵向累加和横向滤波',['sf28_accum','sf_halo_band','sf_box']),
    ('亮区上下行混合',['sf28_mix','sf_mix']),
    ('锐化和颗粒',['sf26_detail']),
    ('三页查表和光晕着色',['sf27_color_arm']),
    ('整链（固定 S27 JPEG）',[]),
]:
    a,b=([sum(c[k] for k in keys) for c in counts] if keys else total[2:])
    print(f'| {label} | {a:,} | {b:,} | {100*(1-b/a):.2f}% |')
