#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run independent full-width strips, preserving the original component planes."""
from first import prove,ROOT,OUT,take
from pathlib import Path
from hashlib import sha256
import json,subprocess,os
HERE=Path(__file__).resolve().parent
def run(*args,src=None):
    return subprocess.run(list(map(str,args)),input=src,stdout=subprocess.PIPE,
                          env=dict(os.environ,TMPDIR=str(OUT)),check=True,timeout=90).stdout
def compile_c():
    j=ROOT/'private/organization/s37-tests/decode/jpeg-10'
    ref,ht,_,_=prove.parse(prove.sample)
    prove.tables.generate(ref,OUT/'profile.h')
    for name in ('uyvy','bands'):
        run('gcc','-std=c11','-Wall','-Werror','-O3','-I',OUT,'-I',j,'-I',prove.s30,
            HERE/(name+'.c'),j/'.libs/libjpeg.a','-lm','-o',OUT/name)
    return ht

def pieces(clean,head,sof,rows):
    data=run(OUT/'bands',len(clean),head,sof,rows,src=clean)
    i=0
    for y in range(0,3456,rows):
        n=int.from_bytes(data[i:i+4],'little')+2
        i+=4
        frame=data[i:i+n]
        assert frame.startswith(b'\xff\xd8') and frame.endswith(b'\xff\xd9')
        assert frame[sof+5:sof+9]==min(rows,3456-y).to_bytes(2,'big')+b'\x14\x40'
        yield frame
        i+=n
    assert i==len(data)

def prove_bands():
    ht=compile_c()
    for path in sorted((ROOT/'private/studio-link/samples').glob('*/source.JPG')):
        core,h,clean,sof=prove.parse(path)
        assert ht==h
        for rows in [32,48,56,64,96]:
            bands=list(pieces(clean,len(core)+2,sof,rows))
            first,_=take(path,rows)
            assert first==bands[0]
            if rows==56 and path.parent.name=='20261226-161324-423801':
                assert first==(OUT/'first.jpg').read_bytes()
                truth=run(OUT/'uyvy',56,src=path.read_bytes())
                assert truth==run(OUT/'uyvy',src=first)
                (OUT/'first.uyvy').write_bytes(truth)
            sizes=list(map(len,bands))
            yield dict(name=path.parent.name,rows=rows,bands=len(bands),
                       decoded=5184*3456*2,restored=len(clean)-len(core)-4,
                       first=sizes[0],largest=max(sizes),
                       max_pages=(max(sizes)+4095)//4096,
                       count_over_128k=sum(n>131072 for n in sizes),
                       first_sha256=sha256(first).hexdigest())
if __name__=='__main__':
    for row in prove_bands(): print(json.dumps(row),flush=True)
