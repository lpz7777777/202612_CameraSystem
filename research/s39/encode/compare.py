#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Build and run the signed UYVY strip oracle against the six known frames."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess, sys, json, hashlib, os, math

from band import ROOT, HERE, OUT, IJG, LIB, sha

S30 = ROOT/'research/s30/stripes'
sys.path.insert(0,str(S30))
import tables


def make_headers():
    jpg=(ROOT/'private/organization/s37a-tests/post3244/IMG_3244.JPG').read_bytes()
    i=2
    core=b''
    while i+4<=len(jpg):
        assert jpg[i] == 255
        end=i+2+int.from_bytes(jpg[i+2:i+4],'big')
        if jpg[i+1] in (219,192,196,218):
            core+=jpg[i:end]
        if jpg[i+1]==218:
            break
        i=end
    tables.generate(core,OUT/'profile.h')
    assert len(core)==603
    q=core[5:69]+core[74:138]
    assert len(q)==128 and sum(q)==927
    arrays=[]
    def put(typ,name,items):
        arrays.append('static const '+typ+' '+name+'[] = {'+','.join(map(str,items))+'};')
    put('unsigned','inverse',[((1<<20)+v-1)//v for v in q])
    put('unsigned char','halves',[v//2 for v in q])
    for v in set(q):
        for x in range(1025):
            assert ((x+v//2)*(((1<<20)+v-1)//v))>>20==(x+v//2)//v
    i=0
    while i<len(core):
        end=i+2+int.from_bytes(core[i+2:i+4],'big')
        if core[i+1]==196 and core[i+4]>=16:
            k=core[i+4]
            code=0
            out=[0]*256
            syms=iter(core[i+21:end])
            for bits,count in enumerate(core[i+5:i+21],1):
                for j in range(count):
                    out[next(syms)]=(code<<5)|bits
                    code+=1
                code*=2
            put('unsigned','out_y' if k==16 else 'out_c',out)
        i=end
    (OUT/'codes.h').write_text('\n'.join(arrays)+'\n')


def build():
    OUT.mkdir(exist_ok=True,parents=True)
    assert sha(LIB)=='f7b049792053b29b482a9feaef13dbd7a3832b6e3cfe2e2c48fbb8606612eec9'
    make_headers()
    os.environ['TMPDIR']=str(OUT)
    flags=['-std=c11','-Wall','-Wextra','-Werror','-O3','-I',OUT,'-I',S30]
    subprocess.run(['gcc',*flags,'-fsanitize=undefined','-fno-sanitize-recover=all','-I',IJG,
                    HERE/'full.c',LIB,'-lm','-o',OUT/'full'],check=True,cwd=OUT)
    subprocess.run(['arm-none-eabi-gcc',*flags,'-ffreestanding','-mcpu=arm946e-s','-marm',
                    '-fno-stack-protector','-c',HERE/'requant.c','-o',OUT/'requant.o'],check=True,cwd=OUT)
    assert not subprocess.check_output(['arm-none-eabi-nm','-u',OUT/'requant.o'])


def test(n):
    expected=json.loads((ROOT/f'private/organization/s38a-tests/rate/{n}.json').read_text())
    src=OUT/f'{n}.uyvy'
    assert sha(src)==expected['graded_uyvy']
    p=json.loads(subprocess.check_output([OUT/'full',src],cwd=OUT,timeout=180))
    assert p['direct_q95']==expected['q95'] and p['direct_ones']==expected['observed_dqt']
    assert p['tests'][2]['scan_bytes']==p['tests'][3]['scan_bytes']
    p.update(frame=n,source=expected['source'],graded_uyvy=expected['graded_uyvy'])
    full=p['tests'][-1]
    for k in ('vs_q95','vs_uyvy','q95'):
        full[k+'_psnr']=round(10*math.log10(65025/full[k+'_mse']),5)
    (OUT/f'{n}.json').write_text(json.dumps(p,indent=2)+'\n')
    print(n,p['direct_q95'],p['direct_ones'],full['scan_bytes'],full['vs_q95_psnr'],flush=True)
    return p


if __name__=='__main__':
    assert __debug__
    build()
    frames=list(map(int,sys.argv[1:])) or [3163,3171,3237,3239,3241,3243]
    with ThreadPoolExecutor(max_workers=2) as pool:
        items=list(pool.map(test,frames))
    if len(items)==6:
        report=dict(frames=frames,q95=sum(x['direct_q95'] for x in items),ones=sum(x['direct_ones'] for x in items),
                    converted=sum(x['tests'][-1]['scan_bytes'] for x in items),
                    blocks_tied=sum(x['tests'][-1]['blocks_tied'] for x in items),
                    coeff_changes=sum(x['tests'][-1]['coef_diff'] for x in items),
                    coeff_total=sum(x['tests'][-1]['coef_total'] for x in items),
                    tests=sum(len(x['tests']) for x in items),
                    tiles=sum(t['tiles'] for x in items for t in x['tests']),
                    hardware_pixel_output=False)
        (OUT/'compare.json').write_text(json.dumps(report,indent=2)+'\n')
