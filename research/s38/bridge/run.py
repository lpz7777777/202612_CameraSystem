#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Build, replay and verify without accessing a camera or any external storage."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import json,subprocess,sys
from build import build,here,root
OUT=root/'private/organization/s38-tests/bridge'
NUMBERS=(3163,3171,3237,3239,3241,3243)
def summarize():
    def read(k):return json.loads((OUT/f'{k}.json').read_text())
    rows=[read(i) for i in NUMBERS]
    for n,r in zip(NUMBERS,rows):
        assert r['frame']==n and not r['raw_io_or_hardware'] and r['context_comparisons']==30
        assert r['direct']['views']==r['tiles']==1296
        assert r['lookahead']==43 and r['raster_samples']==5184*3456*2
    films=read('films')
    assert len(films)==10 and all(v['compared_rows']==64 for v in films.values())
    controls=read('controls')
    observed=sum(controls[str(n)][t]['pixels'] for n in NUMBERS[2:] for t in ('r28','w18'))
    assert observed==12288 and controls['combinations_per_position']==1<<24
    base=sum(r['reference']['slots'] for r in rows)
    actual=sum(r['direct']['slots'] for r in rows)
    result=dict(frames=list(NUMBERS),camera_sample_pixels=observed,uyvy_bytes=sum(r['raster_samples'] for r in rows),
                fragments=sum(r['tiles'] for r in rows),entropy_bytes=sum(r['entropy_matched'] for r in rows),
                reference_slots=base,candidate_slots=actual,slot_reduction_percent=round(100*(1-actual/base),4),
                hardware_executed=False)
    print(json.dumps(result),flush=True)
    result['sources']={p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(here.iterdir())
                       if p.is_file() and p.suffix in ('.c','.S','.h','.py')}
    (OUT/'summary.json').write_text(json.dumps(result,indent=2)+'\n')

def main():
    if not __debug__:raise RuntimeError('Run with Python assertions enabled')
    OUT.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix='s38-bridge-') as tmp:
        work=Path(tmp)
        build(work)
        def task(case):
            script=case if isinstance(case,str) else 'exercise'
            args=[] if isinstance(case,str) else [str(case)]
            subprocess.run([sys.executable,'-Bu',here/(script+'.py'),work,*args],check=True,timeout=900)
        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(task,['films','controls',*NUMBERS]))
        summarize()
if __name__=='__main__':main()
