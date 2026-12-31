#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay the unchanged release against an actual film source and its camera JPEG."""
from pathlib import Path
import sys,hashlib,json
here=Path(__file__).resolve().parent
root=here.parents[2]
sys.path.insert(0,str(root/'research/s38/bridge'))
from exercise import source
assert __debug__ and len(sys.argv)==4
d=Path(sys.argv[1]).resolve()
num=int(sys.argv[2]);ver=sys.argv[3]
if num==3245:
    folder=root/'private/studio-link/samples/20261226-161324-423801'
    job=json.loads((folder/'task.json').read_text())['task']
    assert job['photo']=='IMG_3245.JPG' and job['film']==8 and job['code']=='E00'
    src=folder/'source.JPG'
    target=root/'private/organization/s39-tests/post3245/IMG_3245.JPG'
    assert hashlib.sha256(src.read_bytes()).hexdigest()=='73e74f59c5ff4dbf3a825363b84e79bc02dac0702a6acea65db85bb115fc4c70'
    assert hashlib.sha256(target.read_bytes()).hexdigest()=='a613874cf8879799dc342c8f062d68908dbbe0ec5329969e9e7f4c8f9d00e4ae'
    stock=(root/'build/700D.115-s38a/ML/FILM/08.BIN').read_bytes()
    assert hashlib.sha256(stock).hexdigest()=='d4763f401c109b12c84dfca0b366b03a11413f2d742db30f08a0979bc6652aba'
    film=8
elif num in (3247,3249,3251):
    f,=[f for f in (root/'private/studio-link/samples').glob('*/task.json')
        if json.loads(f.read_text(encoding='utf8'))['task']['photo']==f'IMG_{num:04d}.JPG']
    job=json.loads(f.read_text(encoding='utf8'))['task']
    src=f.with_name('source.JPG')
    target=root/f'private/organization/s39-tests/post{num}/IMG_{num}.JPG'
    assert job['film']==8 and job['code']=='E00' and job['rd']==src.stat().st_size
    assert hashlib.sha256(target.read_bytes()).hexdigest()==json.loads(f.with_name('jpeg.json').read_text(encoding='utf8'))['sha256']
    stock=(root/'build/700D.115-s38a/ML/FILM/08.BIN').read_bytes()
    assert hashlib.sha256(stock).hexdigest()=='d4763f401c109b12c84dfca0b366b03a11413f2d742db30f08a0979bc6652aba'
    film=8
else:
    src,target,stock,film,parts=source(num)
profile=root/'firmware/s28/accel/profile.py'
text=profile.read_text()
i=text.index('tests.LUT_ID=1')
j=text.index('lib=c.CDLL',i)
text=text[:i]+'tests.LUT_ID=film\n'+text[j:]
scope=dict(__file__=str(profile),__name__='__main__',film=film,orig=src.read_bytes(),expect=target.read_bytes(),stock=stock)
exec(compile(text,str(profile),'exec'),scope)
assert scope['a'].out.getvalue()==scope['expect']
print('PASS',num,ver,target.stat().st_size,hashlib.sha256(scope['expect']).hexdigest())
