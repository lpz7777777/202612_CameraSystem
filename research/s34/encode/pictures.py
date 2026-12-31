#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Local JPEG oracle. Build only in a separate disposable temporary tree."""
from tile import *
from verify import spans
import json, subprocess, tempfile
from hashlib import sha256
import prove
HERE=Path(__file__).resolve().parent

def runs(work):
    packets=[]
    host=Tile()
    for x in (0,W,2*W):
        t=host.run(pitch=3*W,x=x)
        (r,w),=t.packets
        packets.append([(a,b-a) for a,b in spans(r,x*2)])
    writes=[(a,b-a) for a,b in spans(w,0)]
    assert all(len(p)==112 for p in packets)
    def fmt(p):return '{'+','.join('{%d,%d}'%v for v in p)+'}'
    (work/'runs.h').write_text('#define RUNS 112\n#define WRITES %d\n'%len(writes)+
        'static const unsigned reads[3][RUNS][2]={'+','.join(map(fmt,packets))+'};\n'+
        'static const unsigned writes[WRITES][2]='+fmt(writes)+';\n')

def main():
    a=ROOT/'firmware/s11/jpeg/jpegsrc.v10.tar.gz'
    assert sha256(a.read_bytes()).hexdigest()=='8b9eaa13242690ebd03e1728ab1edf97a81a78ed6e83624d493655f31ac95ab5'
    with tempfile.TemporaryDirectory(prefix='s34-jp-') as temp:
        work=Path(temp)
        def run(args,where=work,**kw):
            return subprocess.run(args,check=True,cwd=where,stdout=subprocess.PIPE,timeout=90,**kw).stdout
        run(['tar','-xzf',a,'--no-same-owner'])
        j=work/'jpeg-10'
        runs(work)
        run(['bash','configure','--disable-shared','--enable-static'],j)
        run(['make','-j4','libjpeg.la'],j)
        core=frame('post').core
        prove.tables.generate(core,work/'profile.h')
        run(['gcc','-O2','-std=c11','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all',
             '-I',j,'-I',work,'-I',prove.s30,HERE/'replay.c',j/'.libs/libjpeg.a','-lm','-o','replay'])
        results=[]
        for version,number in [(31,3200)]+[(33,n) for n in range(3210,3215)]:
            p=ROOT/f'private/organization/s{version}-tests/post{number}/IMG_{number}.JPG'
            core2,_,jpeg,_=prove.parse(p)
            assert core2==core
            out=run([work/'replay'],input=jpeg)
            size,tiles,maximum,samples=map(int,out.split())
            assert tiles==1296 and samples==35831808
            results.append(dict(number=number,reference_bytes=size,tiles=tiles,
                                max_tile_bytes=maximum,raw_samples=samples,ijg_identical=True))
            print(results[-1],flush=True)
        (HERE/'pictures.json').write_text(json.dumps(results,indent=2)+'\n')

if __name__=='__main__':main()

