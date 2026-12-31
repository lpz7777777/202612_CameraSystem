#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Cross-check the independent x86 host reference with both existing ARM renderers."""
import json
import tempfile
import sys
from results import ROOT,OUT,FIRST,LUTS,N,compile_tools,references,hashlib

sys.path.insert(0,str(ROOT/'research/s38/bridge'))
from exercise import Branch


def run():
    raw=FIRST.read_bytes()
    assert hashlib.sha256(raw).hexdigest()=='8671c8e09f2ecc9c841251ccb2b29b4979c5bbaf33bc6b7680b3b2dfe7b9eb02'
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        from pathlib import Path
        compile_tools(Path(tmp))
        baseline=references(Path(tmp),FIRST)
    records=[]
    for i,lut in enumerate(LUTS,1):
        for kind in ('reference','direct'):
            a=Branch(OUT,kind)
            a.start(lut.read_bytes(),1,3245,i)
            bands=[a.next(raw[j*10368:(j+1)*10368]) for j in range(51)]
            a.check(True)
            assert list(map(len,bands))==[0]*43+[10368]*8
            raster=b''.join(bands)
            assert len(raster)==N and raster==baseline[i-1]
            records.append(dict(film=i,branch=kind,sha256=hashlib.sha256(raster).hexdigest()))
    assert len({r['sha256'] for r in records})==10
    return dict(arm_runs=records,bytes=sum(N for _ in records),host_pixel_input=True)


if __name__=='__main__':
    (OUT/'cross.json').write_text(json.dumps(run(),indent=2)+'\n')
