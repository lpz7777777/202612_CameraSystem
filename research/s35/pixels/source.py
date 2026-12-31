#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Local IJG 10 simulation. Never export a frame to the project or terminal."""
from pathlib import Path
import subprocess,sys,tempfile
from hashlib import sha256
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]

def oracle():
    a=ROOT/'firmware/s11/jpeg/jpegsrc.v10.tar.gz'
    photo=ROOT/'private/organization/s31-tests/pre3200/IMG_3200.JPG'
    assert __debug__
    assert sha256(a.read_bytes()).hexdigest()=='8b9eaa13242690ebd03e1728ab1edf97a81a78ed6e83624d493655f31ac95ab5'
    data=photo.read_bytes()
    assert sha256(data).hexdigest()=='d53f45b013997e959b36d4cd39a5cbcfc24b11467704d6d15fba5a170421d85d'
    with tempfile.TemporaryDirectory(prefix='s35-points-') as folder:
        work=Path(folder)
        def run(*args,where=work,**kwargs):
            return subprocess.run(args,check=True,cwd=where,stdout=subprocess.PIPE,timeout=120,**kwargs).stdout
        run('tar','-xzf',a,'--no-same-owner')
        j=work/'jpeg-10'
        run('bash','configure','--disable-shared','--enable-static',where=j)
        run('make','-j4','libjpeg.la',where=j)
        run('gcc','-std=c11','-O2','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all',
              '-I',j,HERE/'source.c',j/'.libs/libjpeg.a','-lm','-o','points')
        out=run(work/'points',input=data)
        assert len(out)==1792
        assert out==run(work/'points',input=data)
        return out
if __name__=='__main__':
    if sys.argv[1:]!=['--private-pipe'] or not __debug__ or sys.stdout.isatty():
        raise SystemExit('Use simulate.py')
    sys.stdout.buffer.write(oracle())