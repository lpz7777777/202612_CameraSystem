"""Read-only offline release verification. No device opening or camera APIs."""
from pathlib import Path
from hashlib import sha256
import sys,json
here=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(here))
from transition import plan,tests,root,ids
assert __debug__
def js(p):return json.loads(p.read_text(encoding='utf-8-sig'))
a,b,payload=plan()
assert len(a)==len(b)==37 and {i for i in a if a[i]!=b[i]}==set(ids)
assert (here/'release.sha256').read_bytes()==(tests/'repro.sha256').read_bytes()
digest=sha256(b[1000]).hexdigest()
suite=tests/'suite'/digest[:12]
s=js(suite/'summary.json')
assert s['autoexec']==digest and s['passed'] and len(s['tests'])==13
assert all(v['status']==0 for v in s['tests'].values())
sha=sha256(payload).hexdigest()
assert sha in (suite/'upgrade.log').read_text()
assert payload[-32:-26].hex() in (suite/'upgrade.log').read_text()
assert payload==(tests/'S34-to-S35.bundle').read_bytes()
assert 'PASS fixed 128-point grids' in (tests/'host3.log').read_text()
assert (tests/'grid.log').read_text().count('PASS')==2
assert 'PASS isolated s35' in (tests/'cache.log').read_text()
assert '85 tests' in (tests/'desktop-final.log').read_text() and (tests/'desktop-final.log').read_text().rstrip().endswith('OK')
assert (tests/'photo3200.json').read_bytes()==(root/'firmware/s33/accel/frame3200.json').read_bytes()
print('PASS',digest,'release and reproduction',len(payload),'payload bytes',sha)
print('PASS 37 accessible files, 3 changes, 13 virtual cases, offline checks only')

for number in (3163,3171,3200):
    v=js(tests/f'ab{number}.json')
    assert v['number']==number and v['simulated_codec'] and not v['hardware']
    assert v['rgb_channels']==5184*3456*3 and v['rgb_different']==0 and v['guards']==6916
    assert v['module']==sha256((root/'build/700D.115-s35/ML/FILM/JSTREAM.MO').read_bytes()).hexdigest()
    file=(root/'private/organization/s31-tests/post3200/IMG_3200.JPG' if number==3200 else
          root/f'private/organization/s27-field/card/DCIM/100CANON/IMG_{number}.JPG')
    assert sha256(file.read_bytes()).hexdigest()==v['arm_result']
    n,blocks,hi,planes=map(int,v['encoding'].split())
    assert n>0 and blocks==1296 and hi<131072 and planes==2*5184*3456
    c=v['conversion']
    for name in ('pack','unpack'):
        x,y=c['s35_'+name],c['s35_fast_'+name]
        assert x['rows']==y['rows']==3456 and x['sha256']==y['sha256']
        assert (x['slots']<y['slots'])==(name=='pack')
    print('PASS planar software oracle, ARM render, stitched image, conversion cost',number)
