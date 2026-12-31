#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Create a reproducible test vector. No photo data leaves the host."""
from pathlib import Path
import sys, subprocess, tempfile
from hashlib import sha256
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT/'research/s32/decoder'))
import prove
W,H,N=160,120,38400

def reference():
    a=ROOT/'firmware/s11/jpeg/jpegsrc.v10.tar.gz'
    assert sha256(a.read_bytes()).hexdigest()=='8b9eaa13242690ebd03e1728ab1edf97a81a78ed6e83624d493655f31ac95ab5'
    core,_,_,sof=prove.parse(prove.sample)
    header=bytearray(b'\xff\xd8'+core)
    header[sof+5:sof+9]=H.to_bytes(2,'big')+W.to_bytes(2,'big')
    with tempfile.TemporaryDirectory(prefix='s34-jp-') as temp:
        work=Path(temp)
        def run(args,where=work,**kw):
            return subprocess.run(args,check=True,cwd=where,stdout=subprocess.PIPE,timeout=90,**kw).stdout
        run(['tar','-xzf',a,'--no-same-owner'])
        j=work/'jpeg-10'
        run(['bash','configure','--disable-shared','--enable-static'],j)
        run(['make','-j4','libjpeg.la'],j)
        run(['gcc','-O2','-std=c11','-Wall','-Werror','-I',j,HERE/'thumb_ref.c',
             j/'.libs/libjpeg.a','-lm','-o','color'])
        result=run([work/'color'],input=header)
        assert result==run([work/'color'],input=header)
    source,raw,jpeg=result[:N],result[N:2*N],result[2*N:]
    assert len(jpeg)<131072 and jpeg.startswith(header) and jpeg.endswith(b'\xff\xd9')
    return source,raw,jpeg
if __name__=='__main__':
    source,raw,jpeg=reference()
    print(len(jpeg),*[sha256(x).hexdigest() for x in (source,raw,jpeg)])
