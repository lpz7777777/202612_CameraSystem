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
version={'s29b':'old','s30':'s28'}
release=root/'build/700D.115-s29b/ML/FILM/JSTREAM.MO'
assert release.read_bytes()==(root/'build/700D.115-s28/ML/FILM/JSTREAM.MO').read_bytes()
hashes={'s29b':sha(release),'s30':sha(d/'jstream.merged')}
assert hashes['s30'] in (here/'lab_codec.h').read_text()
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
        if label=='s29b':frame['arena'],frame['color_workspace'],frame['stack']=memory
        assert [frame['arena'],frame['color_workspace'],frame['stack']]==memory
        f=raw['functions']
        frame[label]=dict(total=raw['total'],fdct=f['s28_fused'],rgb422=f['s14_422'],
                          color=sum(v for k,v in f.items() if k.startswith(('sf','film_'))))
    a,b=frame['s29b'],frame['s30']
    assert a['color']==b['color']
    assert a['total']-b['total']==a['fdct']-b['fdct']+a['rgb422']-b['rgb422']>0
    jobs.append(frame)
summary={}
for name in jobs[0]['s30']:
    row={label:sum(job[label][name] for job in jobs) for label in version}
    row['decrease_pct']=round(100*(1-row['s30']/row['s29b']),5)
    summary[name]=row
print(json.dumps(dict(modules=hashes,summary=summary,photos=jobs),indent=2))
