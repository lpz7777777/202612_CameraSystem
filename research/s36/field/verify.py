"""Offline S36 acceptance for the retained 700D.115 measurements. Never opens USB."""
from pathlib import Path
import json, hashlib, statistics as st, subprocess, sys

assert __debug__
root=Path(__file__).resolve().parents[3]
base=root/'private/organization'
def run(*args):
    subprocess.run([sys.executable,'-B','-X','utf8',*args],cwd=root,check=True)
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def check(tag,numbers):
    d=base/(tag+'-tests')
    run('firmware/'+tag+'/tests/verify.py')
    for n in numbers:
        run(d/'inspect_pair.py',str(n))
    run(d/'field.py')
    rows=read(d/'results.json')
    assert [r['photo'] for r in rows]==[f'IMG_{n}.JPG' for n in numbers]
    assert all(r['last_pages']==8 and not r['heap']['canon_done_to_idle'] for r in rows)
    for n,r in zip(numbers,rows):
        if 'header' not in r:continue
        h=r['header']
        assert h['ticks']==5000 and not h['drops'] and h['peak_us']<=350
        assert h['unstable']==(1 if n==3236 else 0) and r['complete']==(n!=3236)
        assert r['edge']['drops']==0 and r['edge']['unknown']==0
        assert bool(r['edge']['change'])==(n in (3230,3233))
        assert r['analysis']['raw']['on_holdout']['mae']<1
    return rows

if __name__=='__main__':
    old=read(base/'s35a-tests/results.json')
    rows=check('s36',range(3230,3233))+check('s36a',range(3233,3237))
    for n in [3163,3171,3200]:
        log=(base/f's36-tests/bridge{n}.log').read_text()
        r=json.loads(log[log.index('{'):])
        assert r['number']==n and r['hardware'] is False and r['rgb_different']==0
        assert r['rgb_channels']==53747712 and r['guards']==6916
        assert list(map(int,r['encoding'].split()))[1::2]==[1296,35831808]
        for tag in ('s36','s36a'):
            assert r['module']==hashlib.sha256((root/f'build/700D.115-{tag}/ML/FILM/JSTREAM.MO').read_bytes()).hexdigest()
    run('research/s36/field/timeline.py')
    run('research/s36/field/counts.py')
    run('research/s36/memory/audit.py','--s36')
    folder=base/'s36a-tests'
    samples=read(folder/'counts.json')
    assert [s['frame'] for s in samples]==[3233,3234,3236]
    assert all(s['inferred_old_preview'] and s['raw_matches'] and s['both_thumbnails_match'] and
               s['full_plus_header_matches'] and not s['irq_drained'] for s in samples)
    tr=read(folder/'timeline.json')
    assert all(not r['checks']['irq_disagreements'] and not r['proof_of_irqs_drained'] for r in tr)
    assert tr[0]['checks']['default_with_w22_callback']==[2457,2458]
    run(base/'s36-tests/field_report.py')
    for name in ('total','lut','rawms'):
        orig,latest=[[r[name] for r in q] for q in (old,rows)]
        print(name,'median',st.median(orig),st.median(latest),'mean',st.mean(orig),st.mean(latest))
    print('PASS archived pairs 3230-3236, 3 complete traces, 1 incomplete, 3 control windows with lengths')
