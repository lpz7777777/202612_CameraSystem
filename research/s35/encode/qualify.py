#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Host-only. Compile in a temporary tree and output counts only."""
from pathlib import Path
import json,subprocess,tempfile,sys
from hashlib import sha256
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parents[1]/'s34/encode'))
from pictures import frame,prove,runs,ROOT
assert __debug__
a=ROOT/'firmware/s11/jpeg/jpegsrc.v10.tar.gz'
assert sha256(a.read_bytes()).hexdigest()=='8b9eaa13242690ebd03e1728ab1edf97a81a78ed6e83624d493655f31ac95ab5'
with tempfile.TemporaryDirectory(prefix='s35-out-') as temp:
    work=Path(temp)
    def run(args,where=work):
        return subprocess.run(args,check=True,cwd=where,stdout=subprocess.PIPE,timeout=120).stdout
    run(['tar','-xzf',a,'--no-same-owner'])
    j=work/'jpeg-10'
    runs(work)
    run(['bash','configure','--disable-shared','--enable-static'],j)
    run(['make','-j4','libjpeg.la'],j)
    prove.tables.generate(frame('post').core,work/'profile.h')
    run(['gcc','-O2','-std=c11','-Wall','-Werror','-no-pie','-fsanitize=address,undefined','-fno-sanitize-recover=all',
         '-I',j,'-I',work,'-I',prove.s30,here/'qualify.c',j/'.libs/libjpeg.a','-lm','-o','qualify'])
    lens=list(map(int,run([work/'qualify']).split()))
    assert len(lens)==8 and lens[6]==32768
    print(json.dumps(dict(software_only=True,profile=[1728,8],streams=lens[:4],rejected_headers=lens[4],
                 shortened_streams=lens[5],padding_changes=lens[6],invalid_sizes=lens[7],
                 wrong_chroma_valid_jpeg_rejected=True),indent=2))
