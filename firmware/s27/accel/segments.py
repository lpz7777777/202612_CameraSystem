#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Full S27 release with both JPEG and LUT non-contiguous. Requires local files."""
import sys,io,json,contextlib,hashlib,concurrent.futures
from pathlib import Path
here=Path(__file__).resolve().parent
root=here.parents[2]
sys.path[:0]=[str(root/'private/organization/s26-tests'),str(here.parent/'color')]
from replay import SplitARM, tests
from pages import pages
from unicorn import UC_PROT_NONE

class Camera(SplitARM):
    def call(self,name,*args):
        if name=='film_init':
            assert args[3]==1184
            args=(*args[:3],args[3]|0x80000000,*args[4:])
        return super().call(name,*args)

def run(job):
    d,n=job
    card=root/'private/organization/s26-field/card'
    name=f'IMG_{n}.JPG'
    src=(card/('ML/FILM/BACKUP' if n<=3162 else 'DCIM')/'100CANON'/name).read_bytes()
    expected=((card/'DCIM/100CANON'/name) if n<=3162 else (card.parent/'offline'/name)).read_bytes()
    tests.LUT_ID=1
    stock=(root/'build/700D.115-s27/ML/FILM/01.BIN').read_bytes()
    assert stock==(card/'ML/FILM/01.BIN').read_bytes()
    target=tests.Target.__new__(tests.Target)
    target.size=256*1024
    a=target.a=Camera(d/'s27.elf',n)
    a.uc.mem_map(target.WORK,0x200000)
    a.uc.mem_map(0x600000,0x100000)
    layers=([11]*3,[6]*5+[3],[3]*11)[(n-3158)%3]
    desc,guards=pages(a.uc,stock,layers,0x600000,seed=n)
    # Neither the engine nor any accidental fallback may silently consume
    # the legacy contiguous LUT following the 1184-byte descriptor.
    a.uc.mem_protect(target.BIN+4096,0x35000,UC_PROT_NONE)
    with contextlib.redirect_stdout(io.StringIO()) as log:
        target.run(src,desc,expected)
    a.finish_checks()
    assert a.uc.mem_read(target.BIN,len(desc))==desc
    assert all(a.uc.mem_read(addr,len(page))==page for addr,page in guards)
    assert a.out.getvalue()==expected
    return dict(frame=n,layers=layers,exact=True,jpeg_bytes=len(expected),
                thumbnail_bytes=tests.verify_metadata(src,expected),jpeg_sha256=hashlib.sha256(expected).hexdigest(),
                budget_used=a.peak,spare=target.size-a.peak,checks=a.checks,arm=log.getvalue().splitlines()[-1])

if __name__=='__main__':
    d=Path(sys.argv[1]).resolve()
    digest=hashlib.sha256((root/'build/700D.115-s27/ML/FILM/JSTREAM.MO').read_bytes()).hexdigest()
    assert digest+'  build/700D.115-s27/ML/FILM/JSTREAM.MO' in (d/'modules.sha256').read_text().splitlines()
    with concurrent.futures.ProcessPoolExecutor(max_workers=4) as pool:
        rows=list(pool.map(run,[(d,n) for n in range(3158,3166)]))
    print(json.dumps(dict(module=digest,rows=rows),indent=2))
