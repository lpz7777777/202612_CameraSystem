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
version={'s32':'orig','s33':'s28'}
release=root/'build/700D.115-s32/ML/FILM/JSTREAM.MO'
hashes={'s32':sha(release),'s33':sha(d/'jstream.merged')}
assert hashes['s33'] in (here/'lab_codec.h').read_text()
assert hashes['s32'] in (here/'../../s32/accel/lab_codec.h').read_text()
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
        if label=='s32':frame['arena'],frame['color_workspace'],frame['stack']=memory
        assert [frame['arena'],frame['color_workspace'],frame['stack']]==memory
        f=raw['functions']
        frame[label]=dict(total=raw['total'],idct=f['s28_idct'],fdct=f['s28_fused'],
                          pack=f["s21_pack"],color=sum(v for k,v in f.items() if k.startswith(('sf','film_'))))
    a,b=frame['s32'],frame['s33']
    assert all(a[k]>b[k] for k in ('total','idct'))
    assert a['total']-b['total']==sum(a[k]-b[k] for k in ('idct','fdct','pack','color'))>0
    # Each invocation of s28_idct has eight rows, each two slots
    # shorter. All earlier low-band bypasses use a different symbol.
    count,residue=divmod(a['idct']-b['idct'],16)
    assert not residue and count>0
    frame['idct_blocks']=count
    frame['stack_traffic_reduction_bytes']=count*124
    jobs.append(frame)
summary={}
for name in jobs[0]['s33']:
    row={label:sum(job[label][name] for job in jobs) for label in version}
    row['decrease_pct']=round(100*(1-row['s33']/row['s32']),5)
    summary[name]=row
print(json.dumps(dict(modules=hashes,summary=summary,photos=jobs),indent=2))
