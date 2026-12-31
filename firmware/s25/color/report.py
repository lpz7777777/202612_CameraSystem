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

for n in range(3145,3150):
    rows=[json.loads((path/f'{v}-{n}.json').read_text()) for v in ('ref','new')]
    photo=base.parents[2]/'private/organization/s24-field/card/DCIM/100CANON'/f'IMG_{n}.JPG'
    assert hashlib.sha256(photo.read_bytes()).hexdigest()==rows[0]['jpg_sha256']==rows[1]['jpg_sha256']
    terms=[sum(v for k,v in r['functions'].items() if k.startswith(('sf','film_'))) for r in rows]
    metrics=terms+[r['total'] for r in rows]
    report(n,metrics)
    total=[a+b for a,b in zip(total,metrics)]
report("合计",total)
