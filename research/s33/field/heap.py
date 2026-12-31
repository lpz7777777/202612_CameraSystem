"""Measure camera-owned vs tracked small heap. Never issue USB commands."""
import sys,json
from pathlib import Path
from statistics import mean
def examine(folder):
    def load(file):return json.loads((folder/file).read_text('utf-8-sig'))
    before=load('before.json')
    h=load('heap.json')
    t=load('task.json')['task']
    head=h['header']
    phase=h['phases']
    assert before['build']=='S33' and head['seq']==before['lab_seq']+1
    assert before['file']==head['before'] and t['photo']==f"IMG_{head['file']:04d}.JPG"
    assert t['code']=='E00' and t['raw']==1 and t['pct']==100 and t['outcome']==1
    after=json.loads((folder/'progress.jsonl').read_text().splitlines()[-1])
    assert after['file']==head['file'] and not after['busy'] and not after['queued']
    tr=[('status',before['small']),('shutter-start',head['start_free']),('shutter-end',head['end_free'])]
    tr.extend((k,s['small']) for k,s in phase.items() if k!='handoff')
    tr.append(('done',after['small']))
    result=dict(number=head['file'],shot=tr,loss=before['small']-after['small'],stages=[])
    keys=list(phase)
    for a,b in zip(keys,keys[1:]):
        p,q=phase[a],phase[b]
        d={k:q[k]-p[k] for k in p}
        result['stages'].append(dict(start=a,end=b,**d))
    if {'handoff','start','log','idle'}<=phase.keys():
        a,b,c,d=(phase[k] for k in ['handoff','start','log','idle'])
        result.update(before_work=a['small']-b['small'],during_work=b['small']-c['small'],
                      after_work=c['small']-d['small'],native_blocks=d['used_count']-a['used_count'],
                      ml_delta=d['ml_bytes']-a['ml_bytes'],ml_blocks=d['ml_count']-a['ml_count'])
    return result
if __name__=='__main__':
    out=Path(__file__).resolve().parents[3]/'private/organization/s33-tests'
    rows=[examine(Path(s).parent) for s in sys.argv[1:]]
    assert rows and len({r['number'] for r in rows})==len(rows)
    for r in rows:
        print(r['number'],r['shot'])
        print({k:v for k,v in r.items() if type(v) is int})
    (out/'heap-summary.json').write_text(json.dumps(rows,indent=2)+'\n')
    print('mean loss',mean(r['loss'] for r in rows))
