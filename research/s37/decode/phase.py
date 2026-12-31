#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""S37 origin-aligned 3/8 hypothesis. Calibrated only on 3237, no fitting per input."""
from check import (Path,argparse,json,np,sha256,validate,preview,samples,unpack,models,score,errors,
                   metrics,num,swatches,ORDERS,PRIMARY,COORDS,DEFAULT,raw)

FROZEN='s37-origin-xy-v1'
DISCOVERY=3237

def crop(planes,dx=0,dy=0,method='xy',phase_x=0,phase_y=0):
    """Read just the requested 8 blocks, preserving each component's native 4:2:2 grid."""
    out=[]
    for plane,d in zip(planes,(1,2,2)):
        assert plane.shape==(3456,5184//d)
        x0,y0=np.array(COORDS).T
        x=(x0[:,None,None]+dx)//d+np.arange(16//d)[None,None,:]
        y=y0[:,None,None]+dy+np.arange(8)[None,:,None]
        ix,rx=np.divmod(8*x+phase_x,3)
        iy,ry=np.divmod(8*y+phase_y,3)
        a,b,c,e=[plane[iy+j,ix+i].astype(np.int32) for j in range(2) for i in range(2)]
        def mix(a,b,t):
            return (a*(3-t)+b*t+1)//3
        if method=='xy':
            r=mix(mix(a,b,rx),mix(c,e,rx),ry)
        elif method=='yx':
            r=mix(mix(a,c,ry),mix(b,e,ry),rx)
        elif method=='single':
            r=((a*(3-rx)+b*rx)*(3-ry)+(c*(3-rx)+e*rx)*ry+4)//9
        elif method=='nearest':
            r=plane[iy+(ry>=2),ix+(rx>=2)]
        else:raise ValueError(method)
        out.append(r.astype(float))
    return tuple(out)

def evaluate(b,planes,legacy):
    truth=crop(planes)
    packed={o+'_'+c+'_'+r:unpack(b,o,c,r) for o in ORDERS
            for c in ('signed','offset') for r in ('full','legal')}
    observed=packed[PRIMARY]
    row=score(observed,truth)
    signal=metrics(observed,truth)
    layout={k:score(v,truth) for k,v in packed.items()}
    scale={k:score(observed,v) for k,v in legacy.items()}
    negative={}
    for name,axes in [('horizontal',(1,)),('vertical',(0,)),('180',(0,1))]:
        negative[name]=score(observed,crop(tuple(np.flip(p,axis=axes) for p in planes)))
    for m in range(1,8):
        negative['shift'+str(m)]=score(observed,tuple(np.roll(z,m,axis=0) for z in truth))
    lines={f'line_{dy}':score(observed,crop(planes,dy=dy)) for dy in (-1,1)}
    nearest=score(observed,crop(planes,method='nearest'))
    scale['origin_nearest']=nearest
    other={name:score(observed,crop(planes,method=name)) for name in ('yx','single')}
    for axis in ('x','y'):
        for offset in (-1,1):
            other[f'{axis}_{offset}/3']=score(observed,crop(planes,**{'phase_'+axis:offset}))
    def wins(controls,margin):
        return bool(controls and all(row[k]+margin<min(v[k] for v in controls.values()) for k in ('even','odd')))
    # Same separation tests as check.py, plus a stricter absolute sample tolerance.
    # Variants of within-axis rounding are diagnostics, not competing scale families.
    checks=dict(direction=wins(negative,2),row_registration=wins(lines,.25),
                packing=wins({k:v for k,v in layout.items() if k!=PRIMARY},.25),scaling=wins(scale,.1),
                low_error=all(v['mae']<=.5 and v['p95']<=1 and v['maximum']<=2 for v in signal.values())
                          and bool(max(errors(observed,truth))<=.5))
    return dict(layout=PRIMARY,mae=row,channels=signal,
                exact=sum(v['exact'] for v in signal.values()),within1=sum(v['within1'] for v in signal.values()),
                blocks_mae=[num(z) for z in errors(observed,truth)],controls={**negative,**lines},
                packing=layout,scaling=scale,rounding_and_phase=other,checks=checks,
                verdict='supported_on_samples' if all(checks.values()) else 'inconclusive')

def analyze(obj,source,ref=DEFAULT):
    b=samples(obj)
    jpeg,meta=preview(source)
    legacy={k:swatches(p) for k,p in models(jpeg,ref)}
    role='discovery' if obj['file']==DISCOVERY else 'replication_candidate'
    return dict(model=FROZEN,file=obj['file'],role=role,preview=meta,
                sample_sha256=sha256(b.tobytes()).hexdigest(),**evaluate(b,raw(jpeg,8,ref),legacy))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sample',type=Path)
    parser.add_argument('source',type=Path)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--ref',type=Path,default=DEFAULT)
    args=parser.parse_args()
    result=analyze(json.loads(args.sample.read_text(encoding='utf-8-sig')),
                   args.source.read_bytes(),args.ref)
    if args.out:
        validate(args.out.resolve() not in (args.sample.resolve(),args.source.resolve()),'output equals input')
        args.out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('controls','packing','scaling')},indent=2))

if __name__=='__main__':main()
