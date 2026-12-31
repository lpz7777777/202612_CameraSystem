#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify local hashes, coverage and counters without an encoder or a camera."""
import json
from experiment import HERE,ROOT,parse,sample,digest,need,H,SIZES


def check():
    results=json.loads((HERE/'comparison.json').read_text())
    frames=[3178,3179,3180,3181,3182,3166,3172]
    need([r['frame'] for r in results]==frames,'field coverage')
    previous={m['frame']:m for m in json.loads((ROOT/'research/s29/stripes/measurements.json').read_text())}
    for r in results:
        num=r['frame']
        _,base,reference,_=sample(num)
        need(r['base']==parse(base).info() and r['reference']==parse(reference).info(),'profile mismatch')
        need(r['arm_replay_exact'] and not r['base']['dri_mcus'] and
             not r['base']['rst_markers'],'source alignment')
        need(digest(reference)==r['reference_sha256'],'reference mismatch')
        need([x['rows'] for x in r['checks']]==list(SIZES),'missing row case')
        for i,c in enumerate(r['checks']):
            need(c['count']==H//c['rows']==c['fast']+c['fallback'],'missing strip')
            need(c['trusted_exact'] and c['continuous_exact'] and
                 c['continuous_sha256']==r['reference_sha256'] and
                 c['continuous_bytes']==len(reference) and
                 not c['dri_rgb_diff'] and not c['continuous_rgb_diff'] and
                 c['continuous_cr_scan'] and not c['dri_cr_scan'],'bad comparison')
            if num in previous:
                need(c['dri_sha256']==previous[num]['checks'][i]['jpeg_sha256'],'DRI reference changed')
    for i,rows in enumerate(SIZES):
        cases=[r['checks'][i] for r in results]
        print(rows,'rows',sum(c['fast'] for c in cases),'fast',
              sum(c['fallback'] for c in cases),'fallback',
              max(c['largest_band'] for c in cases),'max encoded strip bytes')
    arm=(HERE/'arm.log').read_text()
    for k in ('1519312104','1188868117','190924916'):
        need(k in arm,'ARM measurement changed')
    controls=(HERE/'controls.log').read_text()
    need(controls.count('all bytes exact')==4 and 'PASS 31' in controls and
         'PASS negative control' in controls,'control coverage')
    print('PASS seven immutable field JPEGs, 28 continuous and 28 DRI controls, two prior DRI references')


if __name__=='__main__':
    check()
