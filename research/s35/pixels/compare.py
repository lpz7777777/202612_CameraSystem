#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""S35 offline sparse 4:2:2 comparison. Reads pixels.json only. No camera API."""
import argparse
import itertools
import json
from pathlib import Path

import numpy as np

# Field order is fixed prior to inspecting any shots. This is the sample at
# even X (not the second luminance in the packed pair).
ORDERS = {'UYVY':(1,0,2),'VYUY':(1,2,0),'YUYV':(0,1,3),'YVYU':(0,3,1)}
MATRICES = {'601':(.299,.114), '709':(.2126,.0722)}
PARAMS = list(itertools.product(ORDERS, ('signed','offset128'), ('full','legal'),
                                ('full','legal'), MATRICES))
NAMES = ['order','chroma_origin','luma_range','chroma_range','matrix']

def array(obj, shape, high, name):
    a=np.asarray(obj)
    if a.shape!=shape or a.dtype.kind not in 'iu' or a.min()<0 or a.max()>high:
        raise ValueError('Invalid '+name)
    return a.astype(np.int64)

def unpack(words):
    return ((words[:,None] >> np.arange(0,32,8))&255).astype(np.float64)

def convert(b, params):
    order,origin,yrange,crange,space=params
    y,u,v=b[:,ORDERS[order]].T
    if origin=='signed':
        u,v=(u+128)%256-128,(v+128)%256-128
    else:u,v=u-128,v-128
    if yrange=='legal':y=(y-16)*(255/219)
    if crange=='legal':u,v=u*(255/224),v*(255/224)
    kr,kb=MATRICES[space]
    r=y+2*(1-kr)*v
    blue=y+2*(1-kb)*u
    g=(y-kr*r-kb*blue)/(1-kr-kb)
    return np.clip(np.stack([r,g,blue],axis=1),0,255)

def num(v):
    return round(float(v),4)

def metrics(pred,ref):
    e=pred-ref
    labs=np.abs(e)
    per=labs.mean(axis=1)
    return dict(n=len(e),mae=num(per.mean()),rmse=num(np.sqrt(np.mean(e*e))),
                median_pixel_mae=num(np.median(per)),p95_pixel_mae=num(np.percentile(per,95)),
                max_channel_error=num(labs.max()),mae_rgb=list(map(num,labs.mean(axis=0))),
                bias_rgb=list(map(num,e.mean(axis=0))),
                spread_mae=num(np.abs((e[:,0]-e[:,1])).mean()/2+np.abs((e[:,2]-e[:,1])).mean()/2),
                within_8=int((labs.max(axis=1)<=8).sum()))

def settings(idx):return dict(zip(NAMES,PARAMS[int(idx)]))

def compare_grid(words,refs,mask,rm,target,swap=False):
    aligned=np.roll(words,64) if swap else words
    ok=np.roll(mask,64) if swap else mask.copy()
    keep=ok & rm[target]
    y,x=np.divmod(np.arange(128),8)
    # Hold out alternate 2x2 patches, not isolated adjacent pixels.
    train=((x//2+y//2)%2==0) & keep
    valid=keep & ~train
    row=dict(usable=int(keep.sum()),fit_points=int(train.sum()),held_out=int(valid.sum()),
             primary_ref=target,swapped=swap)
    if min(train.sum(),valid.sum())<8:
        return dict(row,status='insufficient',supported=False)
    truth=refs[target]
    rgb=np.array([convert(unpack(aligned),p) for p in PARAMS])
    # Bound the influence of saturated edges on candidate selection.
    error=np.minimum(np.abs(rgb-truth),48).mean(axis=2)
    fit=error[:,train].mean(axis=1)
    test=error[:,valid].mean(axis=1)
    k=int(fit.argmin())
    pred=rgb[k]
    row.update(candidate=settings(k),fit_loss=num(fit[k]),held_loss=num(test[k]),
               on_holdout=metrics(pred[valid],truth[valid]),
               reference_metrics=[metrics(pred[ok & r],ref[ok & r]) if (ok & r).any() else None
                                  for r,ref in zip(rm,refs)])
    # Rotation control never mixes points from the fit half into the holdout.
    correct=np.abs(pred[valid]-truth[valid]).mean()
    shifted=[np.abs(pred[valid]-np.roll(truth[valid],i,axis=0)).mean()
             for i in range(1,int(valid.sum()))]
    median=float(np.median(shifted))
    spread=np.ptp(truth[valid],axis=1)
    colourful=int((spread>=20).sum())
    row.update(colourful=colourful,shifted_median_mae=num(median),shifted_best_mae=num(min(shifted)),
               margin_over_best_shift=num(min(shifted)-correct))
    relation=bool(min(train.sum(),valid.sum())>=16 and median>=12 and
                  correct<.55*median and correct<=18 and correct+2<min(shifted))
    row.update(supported=relation,status='spatial_match' if relation else 'inconclusive')
    alternatives={}
    for j,name in enumerate(NAMES):
        inds=[i for i,p in enumerate(PARAMS) if p[j]!=PARAMS[k][j]]
        # Conservative. Stronger than comparing just the runner-up selected on fit.
        alt=min(inds,key=lambda i:test[i])
        diff=error[alt,valid]-error[k,valid]
        extra=diff.mean()
        fit_gap=float(np.min(fit[inds])-fit[k])
        good=bool(relation and fit_gap>=1 and extra>=1 and
                  extra>2*diff.std()/np.sqrt(len(diff)) and
                  (name=='luma_range' or colourful>=8))
        alternatives[name]=dict(alternative=PARAMS[alt][j],fit_gap=num(fit_gap),
                                 held_gap=num(extra),distinguished=good)
    row['discrimination']=alternatives
    return row

def analyze(obj):
    masks=array(obj['mask'],(3,),255,'mask')
    rmask=array(obj['refmask'],(2,),65535,'refmask')
    yuv=array(obj['yuv'],(256,),2**32-1,'yuv')
    ref=array(obj['ref'],(2,128,3),255,'ref').astype(float)
    live=np.concatenate([np.repeat((m>>np.arange(8))&1,n) for m,n in zip(masks,(8,8,16))]).astype(bool)
    rm=np.repeat(((rmask[:,None]>>np.arange(16))&1),8,axis=1).astype(bool)
    raw=compare_grid(yuv[:128],ref,live[:128],rm,0)
    wrong=compare_grid(yuv[:128],ref,live[:128],rm,0,True)
    reduced=compare_grid(yuv[128:],ref,live[128:],rm,1)
    # Layout is fixed, never choose whichever sample grid looks more similar.
    raw['half_layout_supported']=bool(raw['supported'] and wrong.get('held_loss',-1)>raw['held_loss']+4
                                      and raw['held_out']==wrong['held_out'] and live[:128].all())
    return dict(method='s35-sparse-v1',mask=obj['mask'],refmask=obj['refmask'],
                raw=raw,reduced=reduced,swapped_control=wrong,
                exact_pixels_proven=False,device_acceleration_qualified=False)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pixels',type=Path)
    args=parser.parse_args()
    p=args.pixels
    if p.name.lower()!='pixels.json':parser.error('input must be pixels.json')
    out=analyze(json.loads(p.read_text(encoding='utf-8-sig')))
    path=p.with_name('comparison35.json')
    path.write_text(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
    for key in ('raw','reduced','swapped_control'):
        r=out[key]
        print(key,r['status'],r['usable'],'points',r.get('candidate',{}),
              'held MAE',r.get('on_holdout',{}).get('mae'),'shift',r.get('shifted_median_mae'),
              'supported fields',[k for k,v in r.get('discrimination',{}).items() if v['distinguished']])
    print('Raw upper/lower alignment supported:',out['raw']['half_layout_supported'])

if __name__=='__main__':main()
