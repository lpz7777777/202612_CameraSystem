#!/usr/bin/env python3
"""Only use authorized frame 3200 in the PC archive. No USB or card access."""
from pathlib import Path
import sys,hashlib,json,subprocess,os,re
from concurrent.futures import ProcessPoolExecutor
from tempfile import TemporaryDirectory
from contextlib import redirect_stdout
from io import StringIO
here=Path(__file__).resolve().parent
root=here.parents[2]
old=root/'firmware/s28/accel'
sys.path.insert(0,str(old))
archive=root/'private/organization/s31-tests'
sha=lambda b:hashlib.sha256(b).hexdigest()

def run(job):
    d,key=job
    src=(archive/'pre3200/IMG_3200.JPG').read_bytes()
    expected=(archive/'post3200/IMG_3200.JPG').read_bytes()
    stock=(root/'build/700D.115-s33/ML/FILM/08.BIN').read_bytes()
    assert stock==(root/'build/700D.115-s30b/ML/FILM/08.BIN').read_bytes()
    assert sha(src)=='d53f45b013997e959b36d4cd39a5cbcfc24b11467704d6d15fba5a170421d85d'
    assert sha(expected)=='1fca5cb98d672aabb3e3b940b41a0c793c50e7e35d1b8d45d03cfc66391dcb1d'
    if key=='split':
        from segments import Camera,pages,tests,UC_PROT_NONE
        tests.LUT_ID=8
        target=tests.Target.__new__(tests.Target)
        target.size=256*1024
        a=target.a=Camera(d/'s28.elf',3200)
        a.uc.mem_map(target.WORK,0x200000)
        a.uc.mem_map(0x600000,0x100000)
        desc,guards=pages(a.uc,stock,[11]*3,0x600000,seed=3200)
        a.uc.mem_protect(target.BIN+4096,0x35000,UC_PROT_NONE)
        with redirect_stdout(StringIO()) as log:target.run(src,desc,expected)
        a.finish_checks()
        assert a.out.getvalue()==expected
        assert a.uc.mem_read(target.BIN,len(desc))==desc
        assert all(a.uc.mem_read(addr,len(page))==page for addr,page in guards)
        return dict(exact=True,bytes=len(expected),sha256=sha(expected),thumbnail_bytes=tests.verify_metadata(src,expected),checks=a.checks,peak=a.peak)
    profile=old/'profile.py'
    s=profile.read_text()
    i=s.index("tests.LUT_ID=1")
    j=s.index("lib=c.CDLL",i)
    s=s[:i]+'tests.LUT_ID=8\norig=src\nexpect=expected\n'+s[j:]
    sys.argv=[str(profile),str(d),'3200',key]
    scope=dict(__file__=str(profile),__name__='__main__',src=src,expected=expected,stock=stock)
    with redirect_stdout(StringIO()) as log:exec(compile(s,str(profile),'exec'),scope)
    stats=json.loads((d/f'{key}-3200.json').read_text())
    assert stats['jpg_sha256']==sha(expected)
    assert scope['a'].out.getvalue()==expected
    m=re.search(r'ARM main (\d+).*arena (\d+) / 262144 color workspace (\d+) stack (\d+) matches_host True',log.getvalue())
    assert m
    fn=stats['functions']
    return dict(exact=True,bytes=int(m[1]),sha256=stats['jpg_sha256'],arena=int(m[2]),workspace=int(m[3]),stack=int(m[4]),
        total=stats['total'],idct=fn['s28_idct'],fdct=fn['s28_fused'],color=sum(v for k,v in fn.items() if k.startswith(('sf','film_'))))

if __name__=='__main__':
    assert sys.flags.optimize==0
    with TemporaryDirectory(dir=Path(sys.argv[1]).resolve().parent,prefix='s36-velvia-') as t:
        d=Path(t)
        report=dict(frame=3200,film=8,input=sha((archive/'pre3200/IMG_3200.JPG').read_bytes()),modules={})
        for ver in ('s33','s36'):
            data=(root/f'build/700D.115-{ver}/ML/FILM/JSTREAM.MO').read_bytes() if ver=='s33' else Path(sys.argv[1]).read_bytes()
            assert sha(data) in (root/'firmware'/ver/'accel/lab_codec.h').read_text()
            report['modules'][ver]=sha(data)
            (d/'jstream.merged').write_bytes(data)
            subprocess.run(['bash',root/'firmware/s30/accel/link.sh',str(d)],cwd=root,check=True,stdout=sys.stderr)
            if ver=='s33':(d/'orig.elf').write_bytes((d/'s28.elf').read_bytes())
        with ProcessPoolExecutor(3) as pool:
            a,b,c=pool.map(run,[(d,key) for key in ('orig','s28','split')])
        assert a['sha256']==b['sha256']==c['sha256']
        pct={k:round(100*(1-b[k]/a[k]),6) for k in ('total','idct','fdct','color')}
        report.update(s33=a,s36=b,s36_split=c,decrease_pct=pct)
        print(json.dumps(report,indent=2))
