#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Summarize exact colour regressions from compare.sh."""
from pathlib import Path
import sys
import json
import hashlib

base = Path(__file__).resolve().parent
path = Path(sys.argv[1]) if len(sys.argv) > 1 else base/'measurements'
total=[0,0,0,0]
def report(title,t):
    ca,cb,ta,tb=t
    print(f'| {title} | {ca:,} | {cb:,} | {100*(1-cb/ca):.2f}% | {100*(1-tb/ta):.2f}% |')

for n in range(3150,3158):
    rows=[json.loads((path/f'{v}-{n}.json').read_text()) for v in ('ref','new')]
    card=base.parents[2]/'private/organization/s25-field/card'
    frame=f'100CANON/IMG_{n}.JPG'
    film=9 if n<3152 else 1
    for key,file in [('jpg_sha256',card/'DCIM'/frame),
                     ('base_sha256',card/'ML/FILM/BACKUP'/frame),
                     ('bin_sha256',card/'ML/FILM'/f'{film:02d}.BIN')]:
        assert hashlib.sha256(file.read_bytes()).hexdigest()==rows[0][key]==rows[1][key]
    assert all(row['film']==film and row['arena_kib']==320 for row in rows)
    assert all(row['rgb_bytes']==3*(5184*3456+160*120) for row in rows)
    assert rows[0]['rgb_sha256']==rows[1]['rgb_sha256']
    assert rows[1]['functions']['sf26_detail']>0
    terms=[sum(v for k,v in r['functions'].items() if k.startswith(('sf','film_'))) for r in rows]
    metrics=terms+[r['total'] for r in rows]
    assert metrics[2]-metrics[0]==metrics[3]-metrics[1], 'non-colour instruction count changed'
    report(n,metrics)
    total=[a+b for a,b in zip(total,metrics)]
report("合计",total)
