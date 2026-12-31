"""Summarize paired ARM replay. Only hashes, counters and byte counts leave RAM."""
from pathlib import Path
import hashlib
import re
import sys
import json

here=Path(__file__).resolve().parent
root=here.parents[2]
d=Path(sys.argv[1])
if not __debug__: raise RuntimeError('assertions required')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
version={'s33':'orig','s36':'s28'}
release=root/'build/700D.115-s33/ML/FILM/JSTREAM.MO'
hashes={'s33':sha(release),'s36':sha(d/'jstream.merged')}
assert hashes['s36'] in (here/'lab_codec.h').read_text()
assert hashes['s33'] in (here/'../../s33/accel/lab_codec.h').read_text()
assert all(h in (d/'modules.sha256').read_text() for h in hashes.values())
jobs=[]
for n in range(3163,3172):
    expected=root/f'private/organization/s27-field/card/DCIM/100CANON/IMG_{n}.JPG'
    frame=dict(number=n,jpeg_sha256=sha(expected),bytes=expected.stat().st_size)
    for label,key in version.items():
        raw=json.loads((d/f'{key}-{n}.json').read_bytes())
        assert raw['jpg_sha256']==frame['jpeg_sha256']
        log=(d/f'{key}-{n}.log').read_text()
        m=re.search(r'ARM main (\d+).*arena (\d+) / 262144 color workspace (\d+) stack (\d+) matches_host True',log)
        assert m and int(m[1])==frame['bytes']
        memory=[int(m[i]) for i in (2,3,4)]
        if label=='s33':frame['arena'],frame['color_workspace'],frame['stack']=memory
        assert [frame['arena'],frame['color_workspace'],frame['stack']]==memory
        f=raw['functions']
        frame[label]=dict(total=raw['total'],idct=f['s28_idct'],fdct=f['s28_fused'],
                          pack=f["s21_pack"],sharp=f["sf21_sharp"],mix=f["sf28_mix"],
                          rgb=f["sf31_color_arm"],detail=f["sf26_detail"],store=f["sf21_store"],
                          color=sum(v for k,v in f.items() if k.startswith(('sf','film_'))))
    a,b=frame['s33'],frame['s36']
    assert all(a[k]==b[k] for k in ('idct','fdct','pack','detail','store'))
    assert a['total']-b['total']==a['color']-b['color']>0
    assert all(a[k]>b[k] for k in ('sharp','mix','rgb'))
    jobs.append(frame)
summary={}
for name in jobs[0]['s36']:
    row={label:sum(job[label][name] for job in jobs) for label in version}
    row['decrease_pct']=round(100*(1-row['s36']/row['s33']),5)
    summary[name]=row
print(json.dumps(dict(modules=hashes,summary=summary,photos=jobs),indent=2))
