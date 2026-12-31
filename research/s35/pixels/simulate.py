#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Local synthetic probe values from the verified Canon 3200 image.
Never connect to a device, render an image or retain any sampled picture content.
"""
import sys,subprocess,json
from pathlib import Path
import numpy as np
from compare import analyze
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]

def points():
    if sys.platform=='win32':
        args=['wsl.exe','-d','Ubuntu','-e','bash','-lc',
              'source ~/ml700d-work/env.sh; python3 -B research/s35/pixels/source.py --private-pipe']
        raw=subprocess.run(args,cwd=ROOT,check=True,stdout=subprocess.PIPE,timeout=160).stdout
    else:
        from source import oracle
        raw=oracle()
    assert len(raw)==1792
    words=np.frombuffer(raw[:1024],dtype='<u4').reshape(2,128)
    refs=np.frombuffer(raw[1024:],dtype='u1').reshape(2,128,3)
    return words,refs

def run():
    assert __debug__
    words,refs=points()
    def test(w):
        return analyze(dict(mask=[255]*3,refmask=[65535]*2,yuv=w.flatten().tolist(),ref=refs.tolist()))
    actual=test(words)
    rng=np.random.default_rng(700115)
    controls={}
    for label,bad in [
        ('shift_columns',np.roll(words.reshape(32,8),1,axis=1)),
        ('different_location',np.stack([rng.permutation(w) for w in words])),
        ('opposite_chroma_origin',words^0x00800080),
        ('swap_half',np.stack([np.roll(words[0],64),words[1]])),
        ('byte_order',words.byteswap())]:
        control=test(bad)
        controls[label]={}
        for layer in ('raw','reduced','swapped_control'):
            r=control[layer]
            controls[label][layer]=dict(spatial_relation=r['supported'],candidate=r['candidate'],
                held_mae=r['on_holdout']['mae'],distinguished=[k for k,v in r['discrimination'].items() if v['distinguished']])
    # Golden expectations only apply to this fixed, hash-checked input.
    assert actual['raw']['half_layout_supported'] and not actual['swapped_control']['supported']
    assert not controls['swap_half']['raw']['spatial_relation']
    assert controls['swap_half']['swapped_control']['spatial_relation']
    for layer,threshold in [('raw',.4),('reduced',2)]:
        r=actual[layer]
        assert r['supported'] and r['on_holdout']['mae']<threshold
        assert r['candidate']['order']=='UYVY' and r['candidate']['chroma_origin']=='signed'
        assert r['candidate']['luma_range']=='full'
        assert [k for k,v in r['discrimination'].items() if v['distinguished']]==['order','chroma_origin','luma_range']
        assert not controls['shift_columns'][layer]['spatial_relation']
        assert not controls['different_location'][layer]['spatial_relation']
        alt=controls['opposite_chroma_origin'][layer]
        assert alt['spatial_relation'] and alt['candidate']['chroma_origin']=='offset128'
        assert 'chroma_origin' in alt['distinguished']
        assert controls['byte_order'][layer]['candidate']['order']=='YVYU'
    return dict(real_hardware=False,source='pre3200',pixel_source='Simulated signed UYVY. IJG 10 full and 3/8 scale.',
                simulated=actual,controls=controls)
if __name__=='__main__':
    if not __debug__:raise SystemExit('Run with assertions')
    result=run()
    for key in ('raw','reduced','swapped_control'):
        r=result['simulated'][key]
        print(key,r['supported'],r['candidate'],r['on_holdout'],r['discrimination'])
    for key,c in result['controls'].items():
        print(key,[(k,v['spatial_relation'],v['candidate']['order'],v['candidate']['chroma_origin'],v['held_mae']) for k,v in c.items()])
    (HERE/'simulation.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')