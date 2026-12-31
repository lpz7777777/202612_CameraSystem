"""A second real sample. Compare only records that survived aggregation.
Run with python3 -B repeat.py encode and python3 -B repeat.py decode separately.
"""
from pathlib import Path
import json,sys
assert __debug__ and len(sys.argv)==2 and sys.argv[1] in ('encode','decode')
here=Path(__file__).resolve().parent
root=here.parents[2]
sys.path.insert(0,str(here.parent/sys.argv[1]))
import field as ref
home=root/'private/studio-link/samples/20261222-223014-568092'
d=json.loads((home/'digic.json').read_text())
job=json.loads((home/'task.json').read_text())['task']
assert job['photo']=='IMG_3220.JPG' and job['code']=='E00'
h=d['header']
assert h['loss']==[0,24,0,0] and h['unstable']==2 and h['details']==31
if sys.argv[1]=='encode':
    rows=[r for r in d['rows'] if r['read']==28 and r['rd'] and r['wr']]
    first,dcf,second=[r for r in rows if r['write']==22]
    side,=[r for r in rows if r['write']==21]
    assert first['first_tick']==side['first_tick']
    for r in (first,dcf,second):
        n=ref.capacity(r['write_dims'])
        model=ref.model(n,dcf=r==dcf)
        ref.check(r,model,d['details'],r==first)
        if r==first:ref.check(side,model,d['details'],True)
        print('PASS retained row',r['first_tick'],n,'bytes as input')
    assert side['samples']<h['triple']
    print('Incomplete W21 history',side['samples'],h['triple'])
else:
    active,=[r for r in d['rows'] if r['read']==25 and r['rd'] and r['wr']
              and r['first_tick']==d['details']['18']['tick']==d['details']['25']['tick']]
    assert active['shadow']==[10,7,7,3] and active['rflags']==0x50000 and active['wflags']==0
    rd=ref.packet(d,active,25,'read')
    wr=ref.packet(d,active,18,'write')
    n=ref.dma_count(rd)
    assert n==1982464 and ref.dma_count(wr)==5038848
    for pitch in (1944,1952):
        job_model=ref.Decoder().request(w=5184,h=3456,size=job['rd'],first=n,
                      pitch=pitch,scale=(8,3,8,3)).header().output()
        assert job_model.rd==rd and (job_model.packet==wr)==(pitch==1944)
    assert ref.runs(rd,n) and ref.runs(wr,5038848)
    print('PASS R25 first-segment hypothesis',n,'W18 matches pitch 1944, rejects 1952')
print('PARTIAL 3220. No proof of image identity, timing or pixel equality.')
