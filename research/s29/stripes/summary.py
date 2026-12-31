#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Summarize measured geometry and an illustrative per-band time budget."""
import json, statistics
from stripes import W,H,SIZES,need,parse,u16
from bridge import HERE,ORG,archive

def marker_counts(frame):
    i=dht=dqt=0
    while i<len(frame.core):
        dht+=frame.core[i+1]==0xc4
        dqt+=frame.core[i+1]==0xdb
        i+=2+u16(frame.core,i+2)
    return dqt,dht

def main():
    result=json.loads((HERE/'measurements.json').read_text())
    need([r['frame'] for r in result]==list(range(3166,3178)),'coverage')
    for name in ('studio','source'):
        for metric in ('dqt_sha256','dht_sha256'):
            values={r[name][metric] for r in result}
            need(len(values)==1,'unexpected table change')
            print(name,metric,next(iter(values)))
    total=0
    for r in result:
        _,source,ref,_=archive(r['frame'])
        for key,data,counts in [('source',source,(1,1)),('studio',ref,(2,4))]:
            frame=parse(data)
            need(frame.info()==r[key] and marker_counts(frame)==counts,'marker packing')
        need(r['studio']['dqt_sha256']!=r['source']['dqt_sha256'] and
             r['studio']['dht_sha256']==r['source']['dht_sha256'],'table identities')
        need(r['arm_output_exact'] and r['full_rgb_exact'],'reference mismatch')
        for x in (r['source'],r['studio']):
            need((x['dri_mcus'],x['rst_markers'])==(0,0),'unexpected restart')
        need([c['rows'] for c in r['checks']]==list(SIZES),'height coverage')
        for c in r['checks']:
            need(c['changed_pixels_fancy']==c['changed_pixels_simple']==0 and
                 c['exact_full_dri'] and c['exact_app1'],'invalid check')
            total+=1
    print('PASS DQT/DHT segment counts source 1/1, Studio 2/4; normalized DHT definitions identical')
    print('PASS',len(result),'frames,',total,'checks,',total*W*H,'RGB comparisons per decode mode')
    for first in (3166,3172):
        samples=[r for r in result if r['frame']>=first]
        rates=[r['rounding_changed_pixels']*100/(W*H) for r in samples]
        print('Range',first,'through 3177, rounding control min/mean/max %',
              *(f'{x:.2f}' for x in [min(rates),statistics.mean(rates),max(rates)]))
        print('rows bands input_bytes largest_jpeg min_delta mean_delta max_delta')
        for i,h in enumerate(SIZES):
            tests=[r['checks'][i] for r in samples]
            delta=[c['change'] for c in tests]
            print(h,H//h,2*W*h,max(c['biggest_band_jpeg'] for c in tests),
                  min(delta),round(statistics.mean(delta)),max(delta))
    rows=[]
    for line in (ORG/'s28-field/card/ML/FILM/S28.LOG').read_text().splitlines():
        d=dict(kv.split('=',1) for kv in line.split() if '=' in kv)
        enc=int(d['enc'])/1000
        writes=int(d['tus'].split('/')[1])/1e6
        rows.append((enc,writes,enc-writes,int(d['max'])))
    need(len(rows)==6,'S28 logs')
    values=[statistics.mean(t) for t in zip(*rows)]
    print('S28 mean seconds enc, write and approximate difference',*(f'{x:.3f}' for x in values[:3]))
    print('S28 snapshots of maximum ordinary allocation',*[r[-1] for r in rows])
    print('Illustrative 3x non-write stage budget per stripe (ms), including conversion and handoffs')
    for h in SIZES:
        print(h,f'{values[2]*1000/3/(H//h):.2f}')

if __name__=='__main__': main()
