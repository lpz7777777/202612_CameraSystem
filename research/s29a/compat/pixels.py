#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent host decodes. No exports, only local reference data."""
from cases import *
from PIL import Image
import io
sys.path.insert(0,str(ORG/'s28-field/.deps'))
import simplejpeg

def decode(data,wh):
    with Image.open(io.BytesIO(data)) as image:
        need(image.size==wh and image.mode=='RGB','geometry')
        a=sha(image.tobytes())
    b=simplejpeg.decode_jpeg(data,colorspace='RGB',fastdct=False,fastupsample=False)
    need(b.shape==(wh[1],wh[0],3),'decoder output')
    return a,sha(b.tobytes())

def inspect(jpg,raw):
    with Image.open(io.BytesIO(jpg)) as img:
        ifd=img.getexif().get_ifd(-1)
        exif=img.info['exif']
        thumbnail=exif[6+ifd[513]:6+ifd[513]+ifd[514]]
        need(thumbnail.endswith(EOI),'thumbnail end')
    (start,stop)=parse(raw)[0][0]
    preview=raw[start:stop]
    return (decode(jpg,(5184,3456)),decode(thumbnail,(160,120)),decode(preview,(5184,3456)))

if __name__=='__main__':
    data=inputs()
    a=inspect(*data['studio'])
    b=inspect(*data['compact'])
    need(a==b and a[0]==a[2],'JPEG, thumbnail or IFD0 mismatch')
    print('PASS studio and compact main, thumbnail and CR2 IFD0 pixel digests equal with both decoders')
    j,r=data['compact']
    pos,n,checksum=verify(data['base'][1],j,r)
    print('PASS original sensor, RGB, thumbnail and all metadata outside the changed fields')
    print('compact IFD0 byte offset',pos,'length',n,'sensor SHA256',checksum)
    need(inspect(*data['base'])[0]!=a[0],'base and studio controls did not differ')
    print('PASS distinct base control')
