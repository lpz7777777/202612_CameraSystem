#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise all ten film IDs, including monochrome, with nonphotographic rows."""
from pathlib import Path
from hashlib import sha256
from random import Random
from io import BytesIO
import sys,json
from exercise import root,OUT,Branch,W,WORK
from bandcheck import Bands

def run(work):
    assert __debug__
    report={}
    rng=Random(380013)
    rows=[bytes([0,0,0,255])*(W//2),
          bytes([127,254,128,1])*(W//2),
          bytes([0,255,0,255])*(W//2),
          bytes([0,0,0,0])*(W//2)]
    rows.extend(rng.randbytes(W*2) for i in range(124))
    for film in range(1,11):
        lut=(root/f'build/700D.115-s37a/ML/FILM/{film:02d}.BIN').read_bytes()
        ref,direct=[Branch(work,k) for k in ('reference','direct')]
        parts=1 if film%2 else 3
        for branch in (ref,direct):branch.start(lut,parts,film,film)
        variant=film in (1,2)
        if variant:bands=Bands(direct,film,negatives=True)
        output=BytesIO()
        for y,row in enumerate(rows):
            a=ref.next(row)
            b=bands.next(direct,row) if variant else direct.next(row,alias=y%2==0)
            assert a==b,(film,y)
            if not b:continue
            if variant:
                if bands.rows%8==0:
                    bands.consume(output,quarantine=bands.rows==64)
                if bands.rows==64:break
            else:
                output.write(b)
                if output.tell()==64*W*2:break
        else:raise ValueError('Incomplete exercise')
        assert ref.vm.mem_read(WORK,ref.workbytes)==direct.vm.mem_read(WORK,direct.workbytes)
        for b in (ref,direct):b.check(True)
        report[film]=dict(lut=sha256(lut).hexdigest(),parts=parts,rows_in=y+1,compared_rows=64,
                          quarantine_tested=variant,in_place_tested=not variant,
                          delivered_rows=output.tell()//(W*2),retired=sha256(output.getvalue()).hexdigest())
    (OUT/'films.json').write_text(json.dumps(report,indent=2)+'\n')
    print('PASS 10 film prefixes, state, aliasing and quarantine',flush=True)
if __name__=='__main__':run(Path(sys.argv[1]).resolve())
