#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run with local Windows Python. Read only. No metadata or image bytes exported."""
from pathlib import Path
import json,io,sys,struct
from hashlib import sha256
from PIL import Image
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT/'tools'))
from cr2_preview_probe import parse,jpeg_frame

def folder(num,pre=False):
    return ROOT/'private/organization'/('s31-tests' if num==3200 else 's34-tests')/f'{"pre" if pre else "post"}{num}'

def exif_thumb(b):
    assert b[:4]==b'\xff\xd8\xff\xe1' and b[6:12]==b'Exif\0\0'
    t=b[12:4+int.from_bytes(b[4:6],'big')]
    assert t[:4]==b'II*\0'
    def u16(i):return struct.unpack_from('<H',t,i)[0]
    def u32(i):return struct.unpack_from('<I',t,i)[0]
    p=u32(4)
    q=u32(p+2+12*u16(p))
    fields={u16(i):u32(i+8) for i in range(q+2,q+2+12*u16(q),12) if u16(i+2)==4 and u32(i+4)==1}
    offset,size=fields[0x201],fields[0x202]
    assert offset+size<=len(t)
    return t[offset:offset+size],offset+12

def get(num,pre=False):
    p=folder(num,pre)/f'IMG_{num}.CR2'
    raw=p.read_bytes()
    native=raw[slice(*parse(raw)[0][1])]
    thumb,offset=exif_thumb(p.with_suffix('.JPG').read_bytes())
    assert jpeg_frame(thumb)[0]==jpeg_frame(native)[0]==(192,160,120,8,(33,17,17))
    return native,thumb,offset

def run():
    native,exif,off=get(3200,True)
    assert native==exif and off==11160
    meta=dict(original_identical=True,original_frame=3200,exif_offset=off,
              thumbnail_bytes=len(native),header_sha256=sha256(native[:589]).hexdigest(),
              can_infer_source_address=False)
    rows=[]
    for n in [3200,*range(3215,3221)]:
        a,b,off=get(n)
        if n==3200:assert a==native
        assert a!=b and jpeg_frame(a)[1]==589 and jpeg_frame(b)[1]==605
        assert a[:589]==native[:589]
        im=Image.open(io.BytesIO(a)).convert('YCbCr').getchannel(0)
        bars=[im.crop((0,y,160,y+6)).getextrema()[1] for y in (0,114)]
        assert max(bars)<=3
        def mean(y):return sum(im.crop((0,y,160,y+1)).tobytes())/160
        fraction=[mean(6)/mean(7),mean(113)/mean(112)]
        assert all(abs(x-1/3)<0.015 for x in fraction)
        rows.append(dict(number=n,ifd1=len(a),developed_exif=len(b),max_y=bars,
                   edge_ratio=[round(x,5) for x in fraction]))
    meta['observations']=rows
    print(json.dumps(meta,indent=2))

if __name__=='__main__':run()
