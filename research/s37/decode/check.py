#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare eight read-only camera samples with the original JPEG in 4:2:2 space."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from struct import unpack_from
import subprocess

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
DEFAULT = ROOT / 'private/organization/s37-tests/decode/rawref'
W,H=1944,1296
COORDS=[(112+240*k,40+160*k) for k in range(8)]
ORDERS={'UYVY':(1,3,0,2), 'VYUY':(1,3,2,0), 'YUYV':(0,2,1,3), 'YVYU':(0,2,3,1)}
PRIMARY='UYVY_signed_full'
NAMES=('Y','Cb','Cr')

def validate(ok, text):
    if not ok:
        raise ValueError(text)

def preview(data):
    meta={}
    if data[:2]==b'II':
        validate(data[:4]==b'II*\0' and data[8:12]==b'CR\x02\0','expected unmodified Canon CR2')
        p=unpack_from('<I',data,4)[0]
        n=unpack_from('<H',data,p)[0]
        validate(0<n<=1024,'IFD0 length')
        entries={}
        for i in range(n):
            tag,t,c,v=unpack_from('<HHII',data,p+2+12*i)
            if tag in (0x111,0x117):
                validate(t==4 and c==1 and tag not in entries,'IFD0 strip type')
                entries[tag]=v
        validate(len(entries)==2,'missing IFD0 preview')
        offset,size=entries[0x111],entries[0x117]
        validate(offset>=p+2+12*n+4 and offset+size<=len(data),'IFD0 strip bounds')
        data=data[offset:offset+size]
        meta['ifd0_offset']=offset
    validate(data[:2]==b'\xff\xd8' and data[-2:]==b'\xff\xd9','JPEG SOI or EOI')
    with Image.open(BytesIO(data)) as im:
        validate(im.format=='JPEG' and im.size==(5184,3456),'wrong JPEG dimensions')
        validate([t[1:3] for t in im.layer]==[(2,1),(1,1),(1,1)],'wrong sampling')
        validate(not im.info.get('progressive'),'unsupported progressive scan')
        meta.update(size=list(im.size),sampling='422',qy_row=im.quantization[0][:8],
                    bytes=len(data),sha256=sha256(data).hexdigest())
    return data,meta

def raw(jpeg,n,ref=DEFAULT):
    """Unexpanded planes, integer slow scaled IDCT. No decoded data stored on disk."""
    path=str(ref.resolve())
    cmd=[]
    if os.name=='nt':
        validate(len(path)>3 and path[1]==':','rawref must be on a local drive')
        cmd=['wsl.exe','--distribution','Ubuntu','--exec']
        path='/mnt/'+path[0].lower()+path[2:].replace('\\','/')
    r=subprocess.run(cmd+[path,str(n)],input=jpeg,capture_output=True,timeout=35)
    if r.returncode:
        raise RuntimeError('rawref failed: '+r.stderr[-400:].decode('utf8',errors='replace'))
    a=np.frombuffer(r.stdout,dtype=np.uint8)
    w,h=648*n,432*n
    validate(len(a)==w*h*2,'IJG planes truncated')
    return tuple(z.reshape(h,-1) for z in np.split(a,[w*h,w*h*3//2]))

def models(jpeg,ref=DEFAULT):
    yield 'idct3',raw(jpeg,3,ref)
    for n in (4,8,2):
        planes=raw(jpeg,n,ref)
        for mode in ('AREA','LINEAR','NEAREST','CUBIC'):
            if n==2 and mode=='AREA': continue
            yield f'idct{n}_{mode.lower()}',tuple(cv2.resize(p,(W if i==0 else W//2,H),
               interpolation=getattr(cv2,'INTER_'+mode)) for i,p in enumerate(planes))

def samples(obj):
    validate(type(obj.get('file')) is int and 0<obj['file']<=9999,'invalid file number')
    validate(isinstance(obj.get('blocks'),list) and len(obj['blocks'])==8,'need all eight blocks')
    buf=[]
    for k,b in enumerate(obj['blocks']):
        validate((b.get('x'),b.get('y'))==COORDS[k],f'unexpected block position at {k}')
        s=b.get('uyvy')
        validate(isinstance(s,str) and len(s)==512,f'bad byte count at {k}')
        buf.append(bytes.fromhex(s))
    return np.frombuffer(b''.join(buf),np.uint8).reshape(8,8,8,4)

def partial(obj,jpeg,ref=DEFAULT):
    """Diagnostic only. Never invent a missing position or emit a success verdict."""
    validate(type(obj.get('file')) is int and 0<obj['file']<=9999,'invalid file number')
    blocks=obj.get('blocks')
    validate(isinstance(blocks,list) and 0<len(blocks)<8,'need 1-7 blocks for partial diagnostics')
    ids=[COORDS.index((b['x'],b['y'])) for b in blocks]
    validate(ids==sorted(set(ids)),'duplicate or reordered positions')
    validate(all(len(b['uyvy'])==512 for b in blocks),'bad block length')
    digest=b''.join(bytes.fromhex(b['uyvy']) for b in blocks)
    b=np.frombuffer(digest,np.uint8).reshape(len(ids),8,8,4)
    evidence=unpack(b,'UYVY','signed','full')
    truth=tuple(v[ids] for v in swatches(raw(jpeg,3,ref)))
    return dict(sample_sha256=sha256(digest).hexdigest(),observed=ids,
                reference_error=metrics(evidence,truth),
                blocks_mae=[num(x) for x in errors(evidence,truth)],
                verdict='inconclusive_partial')

def unpack(b,order,origin,scale):
    i,j,u,v=ORDERS[order]
    y=b[:,:,:,[i,j]].reshape(len(b),8,16).astype(float)
    uv=[b[:,:,:,k].astype(float) for k in (u,v)]
    if origin=='signed':
        uv=[(z+128)%256-128 for z in uv]
    else:
        uv=[z-128 for z in uv]
    if scale=='legal':
        y=(y-16)*255/219
        uv=[z*255/224 for z in uv]
    return (y,uv[0]+128,uv[1]+128)

def swatches(planes):
    return tuple(np.stack([p[y:y+8,x//d:(x+16)//d] for x,y in COORDS]).astype(float)
                 for d,p in zip((1,2,2),planes))

def num(x):
    return round(float(x),5)

def stats(a,b):
    e=(a-b).ravel()
    z=np.abs(e)
    rmse=np.sqrt(np.mean(e*e))
    return dict(samples=z.size,mae=num(z.mean()),bias=num(e.mean()),rmse=num(rmse),
                p95=num(np.percentile(z,95)),maximum=num(z.max()),exact=int((z==0).sum()),
                within1=int((z<=1).sum()),psnr_db=num(20*np.log10(255/rmse)) if rmse else None)

def metrics(a,b):
    return {key:stats(x,y) for key,x,y in zip(NAMES,a,b)}

def errors(a,b):
    # All colour sample positions count once. Each of eight blocks has 256 values.
    return sum(np.abs(x-y).sum(axis=(1,2)) for x,y in zip(a,b))/256

def score(a,b):
    v=errors(a,b)
    return dict(even=num(v[::2].mean()),odd=num(v[1::2].mean()),all=num(v.mean()))

def compare(b,refs):
    signal={o+'_'+c+'_'+r:unpack(b,o,c,r) for o in ORDERS
            for c in ('signed','offset') for r in ('full','legal')}
    main=signal[PRIMARY]
    grid={};direct=None
    for key,planes in refs:
        if key=='idct3': direct=planes
        truth=swatches(planes)
        grid[key]={layout:score(v,truth) for layout,v in signal.items()}
    truth=swatches(direct)
    detail=metrics(main,truth)
    # Selection uses k=0,2,4,6 only. k=1,3,5,7 is held out.
    chosen=min(((v['even'],key,layout) for key,layouts in grid.items()
                for layout,v in layouts.items()),key=lambda item:item[0])
    _,key,layout=chosen
    negative={}
    for name,axes in [('horizontal',(1,)),('vertical',(0,)),('180',(0,1))]:
        negative[name]=score(main,swatches(tuple(np.flip(p,axis=axes) for p in direct)))
    for m in range(1,8):
        negative['shift'+str(m)]=score(main,tuple(np.roll(z,m,axis=0) for z in truth))
    for shift in (-1,1):
        negative['line'+str(shift)]=score(main,swatches(tuple(np.roll(p,shift,axis=0) for p in direct)))
    wrong={key:row for key,row in grid['idct3'].items() if key!=PRIMARY}
    alternate={key:row[PRIMARY] for key,row in grid.items() if key!='idct3'}
    e=grid['idct3'][PRIMARY]
    def separates(others,gap):
        return bool(others and all(e[k]+gap<min(v[k] for v in others.values()) for k in ('even','odd')))
    evidence=dict(direction=separates({k:v for k,v in negative.items() if not k.startswith('line')},2),
                  row_registration=separates({k:v for k,v in negative.items() if k.startswith('line')},.25),
                  packing=separates(wrong,.25),scaling=separates(alternate,.1),
                  low_error=bool(max(v['mae'] for v in detail.values())<=2 and
                                 max(v['p95'] for v in detail.values())<=4 and
                                 max(errors(main,truth))<=3))
    return dict(fixed_reference='IJG10 integer IDCT 3/8 YCbCr 422',fixed_layout=PRIMARY,
                reference_error=detail,reference_mae=e,
                blocks_mae=[num(x) for x in errors(main,truth)],
                controls=negative,packing=grid['idct3'],scaling={k:v[PRIMARY] for k,v in grid.items()},
                best_even_candidate=dict(model=key,layout=layout,**grid[key][layout]),
                checks=evidence,verdict='supported_on_samples' if all(evidence.values()) else 'inconclusive')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sample', type=Path)
    parser.add_argument('preview', type=Path)
    parser.add_argument('--ref', type=Path,default=DEFAULT)
    parser.add_argument('--partial',action='store_true',help='Allow 1-7 blocks for diagnostics only')
    parser.add_argument('--out',type=Path)
    args=parser.parse_args()
    obj=json.loads(args.sample.read_text(encoding='utf-8-sig'))
    jpeg,meta=preview(args.preview.read_bytes())
    if args.partial and len(obj['blocks'])<8:
        result=dict(file=obj['file'],preview=meta,**partial(obj,jpeg,args.ref))
    else:
        b=samples(obj)
        result=dict(file=obj['file'],preview=meta,sample_sha256=sha256(b.tobytes()).hexdigest(),
                    **compare(b,models(jpeg,args.ref)))
    if args.out:
        validate(args.out.resolve() not in (args.sample.resolve(),args.preview.resolve()),'output equals input')
        args.out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('packing','scaling','controls')},indent=2))
if __name__=='__main__':
    main()
