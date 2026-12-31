#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare offline slot counts. Original and locked builds remain untouched."""
from pathlib import Path
import json,os,re
root=Path(__file__).resolve().parents[3]
d=Path(os.environ.get('KERNEL_DIR',root/'private/organization/s39-tests/kernel')).resolve()
def record(label,n):
    p=d if label in ('orig','s28') else d/label
    key='orig' if label=='orig' else 's28'
    test=json.loads((p/f'{key}-{n}.json').read_text())
    log='shot.log' if d!=p and n==3245 else f'{key}-{n}.log'
    text=(p/log).read_text()
    assert 'PASS '+str(n) in text and test['jpg_sha256'] in text
    used=re.search(r'ARM main (\d+).*arena (\d+) / 262144 color workspace (\d+) stack (\d+) matches_host True',text)
    assert used
    f=test['functions']
    return dict(digest=test['jpg_sha256'],total=test['total'],jpeg_bytes=int(used[1]),
                arena=int(used[2]),work=int(used[3]),stack=int(used[4]),
                pieces={k:f[k] for k in ('decode_mcu','s21_pack','s14_422','s28_unpack','sf31_color_arm','s28_idct')})
def compare(x,y,n):
    a,b=record(x,n),record(y,n)
    assert a['digest']==b['digest']
    return dict(photo=n,base=x,candidate=y,original=a,trial=b,
                slot_decrease=round(100.0*(1-b['total']/a['total']),6))
result=dict(locked=[compare('orig','s28',n) for n in (3245,3243,3241,3163)],
            trials=[compare('s28',key,3245) for key in ('h8','h9','h8-strip')])
for n in [3163,3243]:
    if (d/f'h8/s28-{n}.json').exists():result['trials'].append(compare('s28','h8',n))
for x in result.values():
    for r in x:print(r['photo'],r['candidate'],r['slot_decrease'],r['trial']['arena'])
(d/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
