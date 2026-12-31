"""Replay full ARM JPEG, thumbnail and color stages with split workspaces."""
from concurrent.futures import ProcessPoolExecutor
from contextlib import redirect_stdout
from pathlib import Path
from io import StringIO
from hashlib import sha256
import sys
import json
import os
import re

here=Path(__file__).resolve().parent
root=here.parents[2]
sys.path.insert(0,str(root/'firmware/s28/accel'))
from segments import Camera, pages, tests, UC_PROT_NONE


def replay(job):
    d,prefix,n=job
    card=root/f'private/organization/{prefix}-field/card'
    film=card/'ML/FILM'
    table=film/((prefix.upper() if prefix!='s29a' else 'S28')+'.LOG')
    loc=f'100CANON/IMG_{n}.JPG'
    entry,=[r for r in table.read_text().splitlines() if loc in r and ' E00 ' in r]
    look=tests.LUT_ID=int(re.search(r'film=(\d+)',entry)[1])
    src=(film/'BACKUP'/loc).read_bytes()
    expected=(card/'DCIM'/loc).read_bytes()
    name=f'{look:02d}.BIN'
    stock=(root/'build/700D.115-s29b/ML/FILM'/name).read_bytes()
    assert stock==(film/name).read_bytes()
    assert tests.fnv(stock)==int(re.search(r'recipe=(0x\w+)',entry)[1],0)
    target=tests.Target.__new__(tests.Target)
    target.size=256*1024
    a=target.a=Camera(d/'s28.elf',n)
    a.uc.mem_map(target.WORK,0x200000)
    a.uc.mem_map(0x600000,0x100000)
    layers=([11]*3,[6]*5+[3],[3]*11)[(n-3163)%3]
    desc,guards=pages(a.uc,stock,layers,0x600000,seed=n)
    a.uc.mem_protect(target.BIN+4096,0x35000,UC_PROT_NONE)
    with redirect_stdout(StringIO()) as log:
        target.run(src,desc,expected)
    a.finish_checks()
    assert a.uc.mem_read(target.BIN,len(desc))==desc
    assert all(a.uc.mem_read(addr,len(page))==page for addr,page in guards)
    assert a.out.getvalue()==expected
    result=dict(source=prefix,frame=n,film=look,lut_pages=len(layers),exact=True,
                bytes=len(expected),thumbnail=tests.verify_metadata(src,expected),
                sha256=sha256(expected).hexdigest(),peak=a.peak,checks=a.checks)
    print('PASS',n,'look',look,'bytes',len(expected),'peak',a.peak,flush=True)
    return result

if __name__=='__main__':
    if not __debug__: raise RuntimeError('assertions required')
    d=Path(sys.argv[1]).resolve()
    digest=sha256((d/'jstream.merged').read_bytes()).hexdigest()
    assert digest in (here/'lab_codec.h').read_text()
    jobs=[(d,p,n) for p,start,stop in [('s24',3145,3150),('s25',3150,3158),
                                        ('s27',3163,3172),('s29a',3178,3183)]
          for n in range(start,stop)]
    with ProcessPoolExecutor(max_workers=int(os.environ.get('JOBS','4'))) as pool:
        records=list(pool.map(replay,jobs))
    assert len(records)==27
    (d/'field.json').write_text(json.dumps(dict(module=digest,results=records),indent=2)+'\n')
    print('PASS',len(records),'photos',sum(r['bytes'] for r in records),
          'bytes',sum(r['checks'] for r in records),'states',max(r['peak'] for r in records),'max')
